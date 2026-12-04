import { describe, expect, it } from 'vitest'
import { Context } from '@deepseek-ai/cordis'
import { createUserMessage } from '@deepseek-ai/dsh-llm'
import { SessionId, type SessionEvent } from '@deepseek-ai/dsh-session'
import type { Agent } from '@deepseek-ai/dsh-agent'
import AgentLoop from '@deepseek-ai/dsh-agent-loop'
import { defineContentToolFixture } from '@deepseek-ai/dsh-tools'
import { mountAgentLoopTestDependencies } from '@deepseek-ai/dsh-agent-loop-testkit'
import * as LportGates from '../src/index.ts'
import type { Config as LportGatesConfig } from '../src/index.ts'
import { buildConditionText } from '../src/index.ts'
import { detectIntents, checkRequiredSlots, detectQueryIntent } from '../src/gate-core.ts'
import { MockAdapter, textResponse, toolCallResponse } from '../../../core/agent-loop/tests/mock-adapter.ts'

/**
 * P1-a acceptance (memory/plans/DSH_GATES_TS_PORT_PLAN.md):
 *   - HIT: slot-incomplete request => enter with injected ::clarify user
 *     message; model still called afterwards
 *   - PASS: complete / pure-listing / ir-confirm-exempt requests flow through
 * Unit level: gate-core parity spot checks against the Python baseline.
 */

type MockResponse = ConstructorParameters<typeof MockAdapter>[0]

async function harness(
  config: LportGatesConfig = {},
  responses: MockResponse = [],
): Promise<Context> {
  const ctx = new Context()
  await mountAgentLoopTestDependencies(ctx)
  await ctx.plugin(AgentLoop, { agents: [] })
  await ctx.plugin(LportGates, config)
  ctx.llm.registerAdapter(['mock'], new MockAdapter(responses))
  return ctx
}

function waitForIdle(ctx: Context, agent: Agent): Promise<void> {
  return new Promise((resolve) => {
    const dispose = ctx.on('agent/status', ({ agent: s, status: st }) => {
      if (s === agent && st === 'idle') {
        dispose()
        resolve()
      }
    })
  })
}

function send(agent: Agent, text: string) {
  agent.followup(createUserMessage({ content: [{ type: 'text', text }], source: { kind: 'user' } }))
}

function userMessages(agent: Agent): Array<{ text: string; sourceKind: unknown }> {
  return [...agent.session.events]
    .filter((e): e is SessionEvent<'user/message'> => e.type === 'user/message')
    .map(e => ({
      text: e.data.content.map(b => (b.type === 'text' ? b.text : '')).join(''),
      sourceKind: e.data.source?.kind,
    }))
}

describe('lport-gates G2 slot gate (pre-step enter+clarify)', () => {
  it('HIT: vague prompt-writing request gets ::clarify injected and model still runs', async () => {
    const ctx = await harness({}, [textResponse('好的，请补充角色信息')])
    const agent = ctx.agentLoop.create(SessionId('g2-hit'), { provider: 'mock', model: 'mock' })

    send(agent, '帮我写提示词')
    await waitForIdle(ctx, agent)

    const users = userMessages(agent)
    expect(users).toHaveLength(2)
    expect(users[0]!.text).toBe('帮我写提示词')
    expect(users[1]!.text).toContain('::clarify')
    expect(users[1]!.text).toContain('生成提示词前需要确认')
    expect(users[1]!.sourceKind).toBe('plugin')
  })

  it('PASS: complete creative request flows through without injection', async () => {
    const ctx = await harness({}, [textResponse('ok-anima')])
    const agent = ctx.agentLoop.create(SessionId('g2-pass'), { provider: 'mock', model: 'mock' })

    send(agent, '用 Anima 帮我写初音未来的提示词，画师 @kantoku')
    await waitForIdle(ctx, agent)

    // gate not fired: only original + G5 condition snapshot, no slot ::clarify
    const users = userMessages(agent)
    expect(users.some(u => u.text.includes('生成提示词前需要确认'))).toBe(false)
    expect(users.filter(u => u.sourceKind === 'plugin')).toHaveLength(1)
  })

  it('PASS: pure template listing is exempt from the slot gate', async () => {
    const ctx = await harness({}, [textResponse('listing')])
    const agent = ctx.agentLoop.create(SessionId('g2-listing'), { provider: 'mock', model: 'mock' })

    send(agent, '有哪些模板')
    await waitForIdle(ctx, agent)

    expect(userMessages(agent).some(u => u.text.includes('请告知要切换到哪个模型'))).toBe(false)
  })

  it('EXEMPT: IR-confirm marker bypasses the gate (/draw granted)', async () => {
    const ctx = await harness({}, [textResponse('ir-ok')])
    const agent = ctx.agentLoop.create(SessionId('g2-irexempt'), { provider: 'mock', model: 'mock' })

    send(agent, '[IR 意图创作器已生成]\n帮我写提示词')
    await waitForIdle(ctx, agent)

    expect(userMessages(agent).some(u => u.text.includes('生成提示词前需要确认'))).toBe(false)
  })

  it('slotGate=false disables the gate entirely', async () => {
    const ctx = await harness({ slotGate: false }, [textResponse('raw')])
    const agent = ctx.agentLoop.create(SessionId('g2-disabled'), { provider: 'mock', model: 'mock' })

    send(agent, '帮我写提示词')
    await waitForIdle(ctx, agent)

    expect(userMessages(agent).some(u => u.text.includes('生成提示词前需要确认'))).toBe(false)
  })
})

describe('lport-gates G5 condition blocks (P1-b)', () => {
  it('HIT: topology intent injects topology + always-on clarify blocks', async () => {
    const ctx = await harness({}, [textResponse('blueprint-ok')])
    const agent = ctx.agentLoop.create(SessionId('g5-topology'), { provider: 'mock', model: 'mock' })

    send(agent, '把第三个节点断开')
    await waitForIdle(ctx, agent)

    const pluginMsgs = userMessages(agent).filter(u => u.sourceKind === 'plugin')
    expect(pluginMsgs).toHaveLength(1)
    expect(pluginMsgs[0]!.text).toContain('[拓扑变更提案')
    expect(pluginMsgs[0]!.text).toContain('[澄清可点击选项')
    expect(pluginMsgs[0]!.text.startsWith('[L-Port 意图条件块]')).toBe(true)
  })

  it('NEUTRAL: message without intents injects only the always-on blocks', async () => {
    const ctx = await harness({}, [textResponse('hi')])
    const agent = ctx.agentLoop.create(SessionId('g5-neutral'), { provider: 'mock', model: 'mock' })

    send(agent, '你好')
    await waitForIdle(ctx, agent)

    const pluginMsgs = userMessages(agent).filter(u => u.sourceKind === 'plugin')
    expect(pluginMsgs).toHaveLength(1)
    expect(pluginMsgs[0]!.text).toContain('[澄清可点击选项')
    expect(pluginMsgs[0]!.text).not.toContain('[拓扑变更提案')
  })

  it('IR-GRANTED: special IR block replaces the standard ir_confirm condition', async () => {
    const ctx = await harness({}, [textResponse('ir')])
    const agent = ctx.agentLoop.create(SessionId('g5-ir'), { provider: 'mock', model: 'mock' })

    send(agent, '[IR 意图创作器已生成]\n继续')
    await waitForIdle(ctx, agent)

    const pluginText = userMessages(agent).filter(u => u.sourceKind === 'plugin').map(u => u.text).join('')
    expect(pluginText).toContain('[IR 意图创作器已生成]')
    expect(pluginText).not.toContain('[IR 意图创作器确认规则]')
  })

  it('conditionBlocks=false disables injection', async () => {
    const ctx = await harness({ conditionBlocks: false }, [textResponse('raw')])
    const agent = ctx.agentLoop.create(SessionId('g5-disabled'), { provider: 'mock', model: 'mock' })

    send(agent, '把第三个节点断开')
    await waitForIdle(ctx, agent)

    expect(userMessages(agent).filter(u => u.sourceKind === 'plugin')).toHaveLength(0)
  })
})

describe('buildConditionText unit (gates.py:_build_condition_messages parity)', () => {
  it('maps intents through INTENT_TO_CONDITION with sorted deterministic output', () => {
    const text = buildConditionText(new Set(['clarify', 'web_search', 'topology']), false)
    expect(text).not.toBeNull()
    const topoIdx = text!.indexOf('[拓扑变更提案')
    const webIdx = text!.indexOf('[联网')
    expect(topoIdx).toBeGreaterThan(-1)
    expect(webIdx).toBeGreaterThan(topoIdx) // sorted order
  })

  it('empty mapping result yields null', () => {
    expect(buildConditionText(new Set(), false, {})).toBeNull()
  })
})

describe('lport-gates G3 web gate (P1-c)', () => {
  async function webHarness(config: LportGatesConfig, userText: string, responses: Parameters<typeof MockAdapter>[0]) {
    const ctx = new Context()
    await mountAgentLoopTestDependencies(ctx)
    await ctx.plugin(AgentLoop, { agents: [] })
    await ctx.plugin(LportGates, config)
    ctx.llm.registerAdapter(['mock'], new MockAdapter(responses))
    ctx.tools.register(defineContentToolFixture({
      name: 'web_search',
      description: 'search the web',
      parameters: { query: { type: 'string', required: true } },
      execute: async () => [{ type: 'text', text: 'SEARCH-HIT' }],
    }))
    const agent = ctx.agentLoop.create(SessionId(`g3-${Math.random().toString(36).slice(2, 8)}`), { provider: 'mock', model: 'mock' })
    send(agent, userText)
    await waitForIdle(ctx, agent)
    return agent
  }

  function toolResults(agent: Agent): Array<{ callId: string; isError: boolean; text: string }> {
    return [...agent.session.events]
      .filter((e): e is SessionEvent<'tool/result'> => e.type === 'tool/result')
      .map(e => {
        const block = e.data.message.content[0]!
        return {
          callId: String(block.toolCallId),
          isError: block.isError === true || e.data.error !== undefined,
          text: block.content.map(b => (b.type === 'text' ? b.text : '')).join(''),
        }
      })
  }

  it('DENY: toggle off (default) — web_search call is denied with the disabled note', async () => {
    const agent = await webHarness({}, '搜一下最新模型', [
      toolCallResponse('c1', 'web_search', { query: '最新模型' }),
      textResponse('done'),
    ])
    const results = toolResults(agent)
    expect(results).toHaveLength(1)
    expect(results[0]!.callId).toBe('c1')
    expect(results[0]!.isError).toBe(true)
    expect(results[0]!.text).toContain('[联网限制]')
  })

  it('ALLOW: context marker enables web_search and the call executes', async () => {
    const agent = await webHarness(
      {},
      '[LPORT-GATE-CONTEXT] {"web_search_enabled":true}\n搜一下最新模型',
      [
        toolCallResponse('c1', 'web_search', { query: '最新模型' }),
        textResponse('done'),
      ],
    )
    const results = toolResults(agent)
    expect(results).toHaveLength(1)
    expect(results[0]!.isError).toBe(false)
    expect(results[0]!.text).toContain('SEARCH-HIT')
  })

  it('condition bundle carries the disabled note only when toggle off', () => {
    expect(buildConditionText(new Set(['clarify']), false, undefined, true)).toContain('[联网限制]')
    expect(buildConditionText(new Set(['clarify']), false, undefined, false)).not.toContain('[联网限制]')
  })
})

describe('lport-gates G1 param-listing short-circuit (P1-d)', () => {
  const MARKER_CTX = JSON.stringify({
    domain: 'creative',
    template_id: 't1',
    param_count: 2,
    template_name: 'Anima 模板',
    params: [
      { key: 'cfg', label: 'CFG', type: 'number', min: 1, max: 30, options: [4, 7, 9], description: '引导强度' },
      { key: 'steps', label: '步数', type: 'number' },
    ],
    values_summary: '{"cfg":7}',
  })

  async function runG1(text: string, responses: Parameters<typeof MockAdapter>[0], config: LportGatesConfig = {}) {
    const ctx = new Context()
    await mountAgentLoopTestDependencies(ctx)
    await ctx.plugin(AgentLoop, { agents: [] })
    await ctx.plugin(LportGates, config)
    const adapter = new MockAdapter(responses)
    ctx.llm.registerAdapter(['mock'], adapter)
    const agent = ctx.agentLoop.create(SessionId(`g1-${Math.random().toString(36).slice(2, 8)}`), { provider: 'mock', model: 'mock' })
    send(agent, text)
    await waitForIdle(ctx, agent)
    return agent
  }

  function assistantTexts(agent: Agent): string[] {
    return [...agent.session.events]
      .filter((e): e is SessionEvent<'assistant/message'> => e.type === 'assistant/message')
      .map(e => e.data.message.content
        .map(b => (b.type === 'text' ? b.text ?? '' : '')).join(''))
  }

  it('HIT: pure listing + template context => deterministic sheet, zero model calls', async () => {
    const agent = await runG1(`[LPORT-GATE-CONTEXT] ${MARKER_CTX}\n列出当前参数`, [])
    const texts = assistantTexts(agent)
    expect(texts).toHaveLength(1)
    expect(texts[0]).toContain('当前模板「Anima 模板」共 2 个参数')
    expect(texts[0]).toContain('当前值: `7`')
    expect(texts[0]).toContain('范围 1–30')
    expect([...agent.session.events].some(e => e.type === 'agent/error')).toBe(false)
  })

  it('FALL: reasoning wording escapes the short-circuit to the LLM', async () => {
    const agent = await runG1(`[LPORT-GATE-CONTEXT] ${MARKER_CTX}\n哪个参数最好`, [textResponse('llm-reply')])
    const texts = assistantTexts(agent)
    expect(texts).toHaveLength(1)
    expect(texts[0]).toBe('llm-reply')
  })

  it('FALL: absent template context passes through', async () => {
    const agent = await runG1('列出当前参数', [textResponse('llm-fallback')])
    expect(assistantTexts(agent)).toEqual(['llm-fallback'])
  })

  it('paramListing=false disables the short-circuit', async () => {
    const agent = await runG1(
      `[LPORT-GATE-CONTEXT] ${MARKER_CTX}\n列出当前参数`,
      [textResponse('llm-reply')],
      { paramListing: false },
    )
    expect(assistantTexts(agent)).toEqual(['llm-reply'])
  })
})

describe('lport-gates G4 query-intent hint (收尾)', () => {
  it('HIT: 资料库查询措辞注入 Query 模式指引', async () => {
    const ctx = await harness({}, [textResponse('query-ok')])
    const agent = ctx.agentLoop.create(SessionId('g4-hit'), { provider: 'mock', model: 'mock' })

    send(agent, '白发标签叫什么')
    await waitForIdle(ctx, agent)

    const pluginText = userMessages(agent).filter(u => u.sourceKind === 'plugin').map(u => u.text).join('')
    expect(pluginText).toContain('[Query 查询模式]')
  })

  it('NEGATIVE: 普通消息不含指引', async () => {
    const ctx = await harness({}, [textResponse('hi')])
    const agent = ctx.agentLoop.create(SessionId('g4-neg'), { provider: 'mock', model: 'mock' })

    send(agent, '你好')
    await waitForIdle(ctx, agent)

    const pluginText = userMessages(agent).filter(u => u.sourceKind === 'plugin').map(u => u.text).join('')
    expect(pluginText).not.toContain('[Query 查询模式]')
  })

  it('parity: 正反语序与强信号对拍 Python 基线', () => {
    expect(detectQueryIntent('库里有没有角色初音')).toBe(true)
    expect(detectQueryIntent('查一下画师 kantoku')).toBe(true)
    expect(detectQueryIntent('X是什么标签')).toBe(true)
    expect(detectQueryIntent('帮我写一个角色的提示词')).toBe(false)
    expect(detectQueryIntent('把步数调到30')).toBe(false)
  })
})

describe('gate-core parity spot checks vs slot_gate.py baseline', () => {
  it('detectIntents matches Python semantics on golden messages', () => {
    expect(detectIntents('把第三个节点断开').has('topology')).toBe(true)
    expect(detectIntents('切换模板').has('template_switch')).toBe(true)
    expect(detectIntents('切换模板').has('model_family')).toBe(false)
    expect(detectIntents('切换模板').has('param_modify')).toBe(true)
    expect(detectIntents('推荐一个画师').has('asset_recommend')).toBe(true)
    expect(detectIntents('随便聊聊').has('clarify')).toBe(true)
  })

  it('checkRequiredSlots: param_modify vague triggers, explicit value passes', () => {
    const hit = checkRequiredSlots('帮我调整一下参数', {}, detectIntents('帮我调整一下参数'))
    expect(hit?.task).toBe('param_modify')

    const pass = checkRequiredSlots('把 CFG 改成 7', {}, detectIntents('把 CFG 改成 7'))
    expect(pass).toBeNull()
  })

  it('checkRequiredSlots: template context fills family, missing character/artist still intercepts at min_slots=2', () => {
    const result = checkRequiredSlots(
      '帮我写提示词',
      { template_name: 'Anima 二次元模板' },
      detectIntents('帮我写提示词'),
    )
    expect(result?.task).toBe('prompt_writing')
  })

  it('checkRequiredSlots: family via template + explicit artist refusal satisfies 2/3 => pass', () => {
    const pass = checkRequiredSlots(
      '写提示词, 不要画师',
      { template_name: 'anima-template' },
      detectIntents('写提示词'),
    )
    expect(pass).toBeNull()
  })
})
