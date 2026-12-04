/**
 * lport-gates — L-Port 0-LLM deterministic gates as a native dsh plugin.
 *
 * P1-a scope: G2 slot gate — intercept slot-incomplete creative requests at
 * `agent/pre-step`, return `enter` with an injected ::clarify UserMessage
 * instead of bare reject (bare reject carries no text — see
 * memory/plans/DSH_P1_VERIFICATION_01_PRESTEP_REJECTION.md).
 *
 * P1-b scope: G5 condition blocks — on steps carrying fresh user input,
 * inject the intent-selected CONDITION block bundle as a plugin-sourced user
 * snapshot (faithful port of gates.py:_build_condition_messages; templates
 * extracted verbatim from pipeline_chat_system.md).
 *
 * Interception semantics: `{kind:'enter', messages:[...original, injected]}`.
 */

import type { Context } from '@deepseek-ai/cordis'
import z from '@deepseek-ai/schemastery'
import { createUserMessage, createAssistantMessage, type MessageSource } from '@deepseek-ai/dsh-llm'
import type { PreStepDecision } from '@deepseek-ai/dsh-agent'
import type { UserMessage } from '@deepseek-ai/dsh-session'
import type { PreToolDecision, ToolExecution } from '@deepseek-ai/dsh-tools'
import {
  ALWAYS_INJECT_CONDITIONS,
  INTENT_TO_CONDITION,
  QUERY_MODE_HINT,
  checkRequiredSlots,
  detectIntents,
  detectQueryIntent,
  isPureParamListing,
  renderParamSheet,
  renderSlotClarify,
  type ParamField,
} from './gate-core.ts'
import { PIPELINE_CONDITION_BLOCKS } from './condition-blocks.pipeline.generated.ts'

export const name = 'lport-gates'

export interface Config {
  /** Master switch for the G2 slot gate (mirrors FEATURE_SLOT_GATE). */
  slotGate?: boolean
  /** Master switch for G5 intent→condition-block injection. */
  conditionBlocks?: boolean
  /** Master switch for the G3 web-search gate (deny when toggle off). */
  webGate?: boolean
  /** Master switch for the G1 param-listing short-circuit. */
  paramListing?: boolean
  /** Master switch for the G4 query-intent hint injection. */
  queryHint?: boolean
}

export const Config: z<Config> = z.object({
  slotGate: z.boolean().default(true),
  conditionBlocks: z.boolean().default(true),
  webGate: z.boolean().default(true),
  paramListing: z.boolean().default(true),
  queryHint: z.boolean().default(true),
})

/**
 * Load-bearing source stamp (unlabeled context would render as user prompt
 * in derived history — mirror of repeat-tool-reminder PLUGIN_SOURCE).
 */
const PLUGIN_SOURCE: MessageSource = { kind: 'plugin', plugin: 'lport-gates' }

/** Marker injected by L-Port condition blocks when /draw already granted IR. */
const IR_CONFIRM_MARKER = '[IR 意图创作器已生成]'

function messageText(message: UserMessage): string {
  return (message.content ?? [])
    .map(b => (b.type === 'text' ? b.text : ''))
    .join('')
}

function lastUserText(messages: readonly UserMessage[]): string {
  for (let i = messages.length - 1; i >= 0; i--) {
    const m = messages[i]!
    if (m.source?.kind === 'user') return messageText(m)
  }
  return ''
}

function irConfirmGranted(messages: readonly UserMessage[]): boolean {
  return messages.some(m => messageText(m).includes(IR_CONFIRM_MARKER))
}

/**
 * Special replacement block injected when /draw already granted IR
 * (verbatim port of gates.py:212-222).
 */
const IR_GRANTED_BLOCK = [
  '[IR 意图创作器已生成]',
  '当前会话已通过 /draw 命令生成 IR 意图创作器蓝图。',
  '- 用户要求修改特定维度 (如光影/风格/构图) → 分析需求, 给出具体修改建议',
  '- 用户要求生成提示词 → 调用 craft_sdxl_prompt 或 craft_flux_prompt',
  '- 用户要求大幅重新创作 → 告知用户重新使用 /draw 命令',
  '- 遵守 [防编造铁律]: 角色/画师/标签引用仍需工具查证',
].join('\n')

/**
 * G5: intent → condition blocks. Faithful port of gates.py:_build_condition_messages:
 * always-injected conditions first (clarify, ir_confirm — with the IR-granted
 * replacement), then intent-triggered conditions in deterministic sorted order.
 * Empty/absent template entries (e.g. model_list) contribute nothing.
 */
export function buildConditionText(
  intents: ReadonlySet<string>,
  irGranted: boolean,
  blocks: Readonly<Record<string, string>> = PIPELINE_CONDITION_BLOCKS,
  webDisabled = false,
): string | null {
  const sections: string[] = []
  for (const name of [...ALWAYS_INJECT_CONDITIONS].sort()) {
    if (name === 'ir_confirm' && irGranted) {
      sections.push(IR_GRANTED_BLOCK)
      continue
    }
    const content = blocks[name]
    if (content) sections.push(content)
  }
  for (const intentName of [...intents].filter(i => !ALWAYS_INJECT_CONDITIONS.has(i)).sort()) {
    const condName = INTENT_TO_CONDITION[intentName]
    if (!condName) continue
    const content = blocks[condName]
    if (content) sections.push(content)
  }
  // G3 companion note (gates.py:_apply_web_search_gate injects this when off)
  if (webDisabled) sections.push(WEB_SEARCH_DISABLED_NOTE)
  if (sections.length === 0) return null
  return ['[L-Port 意图条件块]', ...sections].join('\n\n')
}

function hasNewUserMessage(messages: readonly UserMessage[]): boolean {
  return messages.some(m => m.source?.kind === 'user')
}

/**
 * G3 web gate: verbatim port of slot_gate.py:_WEB_SEARCH_DISABLED_NOTE.
 * Injected into the condition bundle and used as the deny reason when the
 * model attempts web_search while the toggle is off.
 */
export const WEB_SEARCH_DISABLED_NOTE = [
  '[联网限制] 本轮未启用联网搜索 (web_search 工具不可用)。',
  '如果本地工具 (lookup_character / search_artists / search_danbooru_tags 等)',
  '查询后未找到用户需要的信息，请在回复中明确告知用户：',
  '"本地未找到相关信息。请开启联网搜索按钮后重试。"',
  '—— 不要假装本地已查到，不要凭记忆编造。',
].join('')

/**
 * Provisional gate-context extraction (port plan D-2): the runtime injects a
 * JSON context block tagged with this marker via LAYER:2; until that wiring
 * lands, absent marker => empty context and gates run on message text only.
 */
const GATE_CONTEXT_MARKER = '[LPORT-GATE-CONTEXT]'

function extractGateContext(messages: readonly UserMessage[]): Record<string, unknown> {
  for (let i = messages.length - 1; i >= 0; i--) {
    const text = messageText(messages[i]!)
    const idx = text.indexOf(GATE_CONTEXT_MARKER)
    if (idx === -1) continue
    const rest = text.slice(idx + GATE_CONTEXT_MARKER.length)
    const braceMatch = rest.match(/\{[\s\S]*\}/)
    if (!braceMatch) return {}
    try {
      return JSON.parse(braceMatch[0]) as Record<string, unknown>
    } catch {
      return {}
    }
  }
  return {}
}

/**
 * Per-agent last-seen web toggle. Updated by the pre-step listener from the
 * gate-context marker; read by tools/pre-execute at veto time. Default off —
 * L-Port's web toggle defaults to disabled (local-first).
 */
const webAllowedByAgent = new WeakMap<object, boolean>()

export function apply(ctx: Context, config: Config): void {
  const slotGateEnabled = config.slotGate as boolean
  const conditionBlocksEnabled = config.conditionBlocks as boolean
  const webGateEnabled = config.webGate as boolean
  const paramListingEnabled = config.paramListing as boolean
  const queryHintEnabled = config.queryHint as boolean

  ctx.on('agent/pre-step', async ({ agent, messages, turn, step }, next): Promise<PreStepDecision> => {
    const userText = lastUserText(messages)
    const gateContext = extractGateContext(messages)

    // refresh per-agent web toggle for the pre-execute veto
    webAllowedByAgent.set(agent, gateContext['web_search_enabled'] === true)

    const irGranted = irConfirmGranted(messages)

    // ── G1 param-listing short-circuit (P1-d) — first in gate order, mirrors _run_pre_gates.
    // Verified mechanism (spike): plugin-authored AssistantMessage + enter([])
    // completes the turn with zero model calls.
    if (paramListingEnabled && userText && isPureParamListing(userText)) {
      const domain = String(gateContext['domain'] ?? '')
      const templateId = String(gateContext['template_id'] ?? '')
      const paramCount = Number(gateContext['param_count'] ?? 0)
      const params = Array.isArray(gateContext['params']) ? (gateContext['params'] as ParamField[]) : null
      if (
        (domain === 'creative' || domain === 'creative_lite') &&
        templateId !== '' && paramCount >= 1 && params !== null && params.length > 0
      ) {
        try {
          let currentValues: Record<string, unknown> = {}
          const valuesRaw = gateContext['values_summary']
          if (valuesRaw && valuesRaw !== '无') currentValues = JSON.parse(String(valuesRaw)) as Record<string, unknown>
          const sheet = renderParamSheet(
            String(gateContext['template_name'] ?? '未知'),
            params,
            currentValues,
          )
          agent.session.append(
            'assistant/message',
            {
              turn,
              step,
              message: createAssistantMessage({
                content: [{ type: 'text', text: sheet }],
                source: { provider: 'lport-gates', model: 'deterministic-param-sheet' },
              }),
            },
            { surfaceOp: 'append' },
          )
          return { kind: 'enter', messages: [] }
        } catch {
          // fall through to LLM path on any rendering failure (mirror Python except)
        }
      }
    }

    // ── G2 slot gate (P1-a) ──
    if (slotGateEnabled && userText && !irGranted) {
      const intents = detectIntents(userText)
      const result = checkRequiredSlots(userText, gateContext, intents)
      if (result) {
        const clarify = renderSlotClarify(result)
        const clarification = createUserMessage({
          content: [{ type: 'text', text: clarify }],
          source: PLUGIN_SOURCE,
        })
        return { kind: 'enter', messages: [...messages, clarification] }
      }
    }

    // ── G5 condition blocks (P1-b) + G3 disabled-note ──
    if (conditionBlocksEnabled && hasNewUserMessage(messages) && userText) {
      const intents = detectIntents(userText)
      let conditionText = buildConditionText(
        intents,
        irGranted,
        PIPELINE_CONDITION_BLOCKS,
        gateContext['web_search_enabled'] !== true,
      )
      // ── G4 query-intent hint (P1 收尾) ──
      if (conditionText !== null && queryHintEnabled && detectQueryIntent(userText)) {
        conditionText = `${conditionText}\n\n${QUERY_MODE_HINT}`
      }
      if (conditionText) {
        const conditions = createUserMessage({
          content: [{ type: 'text', text: conditionText }],
          source: PLUGIN_SOURCE,
        })
        return { kind: 'enter', messages: [...messages, conditions] }
      }
    }

    return next()
  })

  // ── G3 web gate veto (P1-c): surface-invisibility is not supported by the
  // additive toolProviders registry, so denial happens at execution time —
  // the model cannot obtain results while the toggle is off.
  ctx.on('tools/pre-execute', async (exec: ToolExecution, next): Promise<PreToolDecision> => {
    if (!webGateEnabled || exec.name !== 'web_search') return next()
    const allowed = exec.agent ? (webAllowedByAgent.get(exec.agent) ?? false) : false
    if (allowed) return next()
    return { kind: 'deny', reason: WEB_SEARCH_DISABLED_NOTE }
  })
}
