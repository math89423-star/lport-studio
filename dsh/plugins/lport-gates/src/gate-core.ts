/**
 * lport-gates core — faithful TypeScript port of L-Port 0-LLM gates.
 *
 * Source of truth (port baseline 2026-08-25):
 *   app/backend/src/services/ai/copilot/slot_gate.py  (889 lines)
 *   app/backend/src/services/ai/copilot/gates.py      (_run_pre_gates order)
 *
 * Port rules:
 *   - Regexes are character-for-character translations; JS regex dialect
 *     differences are guarded by golden parity fixtures (see tests).
 *   - The Python `domain` filler parameter is dropped: verified unused by
 *     every slot filler body in the baseline source.
 *   - Conservative fall-through semantics preserved: uncertain => pass.
 */

// ── intent → CONDITION block mapping (consumed fully in P1-b) ──

export const INTENT_TO_CONDITION: Record<string, string> = {
  topology: 'topology',
  param_modify: 'param_modify',
  model_family: 'model_family',
  web_search: 'web_search',
  asset_recommend: 'asset_rules',
  generation_history: 'generation_history',
  model_list: 'model_list',
  template_switch: 'template_switch',
  param_knowledge: 'param_knowledge',
  prompt_craft: 'prompt_craft',
}

export const ALWAYS_INJECT_CONDITIONS: Set<string> = new Set(['clarify', 'ir_confirm'])

// ── intent patterns (slot_gate.py:46-101, priority high→low) ──

const INTENT_PATTERNS: Array<[string, RegExp]> = [
  ['topology', /加.*节点|添加.*节点|连[接到线]|删除.*节点|断点|设断点|取消断点|去掉.*节点|接线|连线|断开|连接.*节点|节点.*连接|新增.*节点|连上|接上/],
  ['generation_history', /之前生成|历史.*图|复原.*参数|对比.*调优|生图.*记录|上次.*参数|上一张|以前.*生成|最近.*生成|历史记录|回顾.*图|查.*生成/],
  ['template_switch', /切换.*模[板版]|模[板版].*切换|换.*模[板版]|模[板版].*换|改.*模[板版]|模[板版].*改|用.*模[板版]|选择.*模[板版]|加载.*模[板版]|模[板版].*[有几哪些多少]|[有几哪些多少].*模[板版]|列出.*模[板版]|可用模[板版]|模[板版].*列表|切换(?!.*模型)/],
  ['param_modify', /修改参数|修改\s*$|修改.{0,2}(?:一下|看看|瞧瞧)|改.*参数|调整.*参数|设置.*参数|改成|换成|设为|调到|调整|把.*[改调换]|调高|调低|增加.*步数|减少.*步数/],
  ['model_family', /画师|模型族|@[a-zA-Z]|Pony.*模型|Anima.*模型|Anima|Pony|Illustrious|NoobAI|SDXL|SD1\.?5|Flux|Animagine/],
  ['asset_recommend', /推荐.*模型|换.*模型|适合.*模型|用什么模型|哪个模型|VAE|搭配|兼容|checkpoint.*推荐|LoRA.*推荐|推荐.*checkpoint|推荐.*LoRA|模型.*组合|组合.*模型|有没有.*适合|帮我选|帮我找.*模型|换.*checkpoint|换.*LoRA|换个|找个|找一个|推荐|求推荐/],
  ['web_search', /联网|搜索|查.*最新|找.*模型|社区.*实践|Civitai|HuggingFace|Hugging[ -]?Face|HF model|查一下|帮我查|搜一下/],
  ['prompt_craft', /提示词.*写|给.*提示词|要.*提示词|怎么写.*提示|提示词.*格式|提示词.*结构|换装|换衣服|换背景|换姿态|换表情|改.*prompt|修改.*提示|加.*光影|加.*构图|加.*色彩|风格.*转换|转绘|负向词|负面.*提示|过饱和|画面.*太|颜色.*太|光影.*怎么|构图.*怎么|强调.*光影|强调.*构图|色彩.*搭配|配色|权重|强调|emphasis|Anima.*提示|Pony.*提示|SDXL.*提示|Illustrious.*提示|Flux.*提示|画师.*搭配|混搭|融合.*风格|风格.*融合|赛璐璐|水彩|厚涂|线稿|视觉小说|动画截图|轻小说|多角色.*prompt|区域.*提示|regional|采样器|调度器|CFG|步数|Steps|分辨率|宽高|排错/],
  ['param_knowledge', /采样器|调度器|CFG|步数|Steps|分辨率|宽高|VAE|CLIP.*[Ss]kip|Hires.*[Ff]ix|高清修复|放大算法|降噪|推荐.*参数|用什么.*采样|怎么.*设置|参数.*推荐|崩图|模糊.*修|手.*畸形|颜色.*不对|过饱和|伪影|Anima.*参数|Pony.*参数|Animagine.*参数|Illustrious.*参数|NoobAI.*参数|二次元.*参数/],
]

/** slot_gate.py:130 — bare model keyword scan feeding model_list. */
const MODEL_KEYWORD_RE = /模型|checkpoint|LoRA|VAE|资产库|可用模型/

export function detectIntents(userMessage: string): Set<string> {
  const intents = new Set<string>()
  for (const [name, pattern] of INTENT_PATTERNS) {
    if (pattern.test(userMessage)) intents.add(name)
  }
  // slot_gate.py:121-123 — template_switch implies param_modify, suppresses model_family
  if (intents.has('template_switch')) {
    intents.add('param_modify')
    intents.delete('model_family')
  }
  // slot_gate.py:126-127
  if (intents.has('asset_recommend') || intents.has('model_family')) intents.add('model_list')
  // slot_gate.py:130-131
  if (MODEL_KEYWORD_RE.test(userMessage)) intents.add('model_list')
  // slot_gate.py:134 — clarify always injected
  intents.add('clarify')
  return intents
}

// ── listing guards (slot_gate.py:674-780) ──

const REASONING_TRIGGERS = /哪个|为什么|怎么|如何|影响|建议|推荐|改|调|换|选|比较|对比|区别|最好|更快|质量|速度|效果|优化|提升|降低|减少|增加/

const TEMPLATE_LISTING_RE = /(?:查|列|看|显示|展示|列出|浏览|瞧瞧|看看|找找|找一下).{0,6}模[板版]|模[板版].{0,4}(?:列表|有哪些|是什么|多少|介绍|说明|怎么样)|有哪些.{0,4}模[板版]|可用.{0,4}模[板版]|什么.{0,4}模[板版]|哪个.{0,4}模[板版]|多少个.{0,4}模[板版]/

const MODEL_LISTING_RE = /(?:查|列|看|显示|展示|列出|浏览|瞧瞧|看看|找找|找一下).{0,6}(?:模型|checkpoint|LoRA|VAE)|(?:模型|checkpoint).{0,4}(?:列表|有哪些|是什么|多少|介绍|说明|怎么样)|有哪些.{0,4}(?:模型|checkpoint|LoRA)|可用.{0,4}(?:模型|checkpoint|LoRA)/

const TEMPLATE_PARAM_LISTING_RE = /模[板版].{0,4}参数|查.{0,4}(?:模[板版]|模型).{0,4}参数|参数.{0,4}模[板版]/

const SWITCH_ACTION_RE = /换|切换|改成|换成|更换|改为|设为|调到|修改/

export function isPureTemplateOrModelListing(message: string): boolean {
  const msg = message?.trim() ?? ''
  if (!msg) return false
  const hit =
    TEMPLATE_LISTING_RE.test(msg) ||
    MODEL_LISTING_RE.test(msg) ||
    TEMPLATE_PARAM_LISTING_RE.test(msg)
  if (!hit) return false
  if (SWITCH_ACTION_RE.test(msg)) return false
  if (REASONING_TRIGGERS.test(msg)) return false
  return true
}

// ── task trigger regexes (slot_gate.py:188-205) ──

const PROMPT_WRITING_RE = /写.*提示词|生成.*提示词|提示词.*写|帮我写|帮.*写.*提示|创作.*提示词|写.*prompt|生成.*prompt/

const PARAM_MODIFY_VAGUE_RE = /(?:改|调|换|设置|修改|调整|更换).*(?:一下|看看|瞧瞧)|(?:改|调|换|设置|修改|调整|更换)\s*$|把.*[改调换]\s*$/

const MODEL_SWITCH_VAGUE_RE = /(?:换|切换|改|更换).{0,10}(?:模型|checkpoint|LoRA|模[板版])(?!.*[是为到改成])/

// ── slot table (slot_gate.py:159-185, declarative) ──

interface SlotTaskDef {
  triggerIntents: Set<string>
  slots: Record<string, string>
  minSlots: number
}

const SLOT_TABLE: Record<string, SlotTaskDef> = {
  prompt_writing: {
    triggerIntents: new Set(['model_family']),
    slots: {
      model_family: '模型族 — 决定提示词格式 (Anima/Pony/SDXL/Illustrious/Animagine)',
      character: '角色 — 生成提示词的目标角色',
      artist: '画师 — 风格锚定, 或用户显式说\'不要画师\'',
    },
    minSlots: 2,
  },
  param_modify: {
    triggerIntents: new Set(['param_modify']),
    slots: {
      target_param: '目标参数 — 要修改哪个参数',
      target_value: '目标值 — 改成什么值',
    },
    minSlots: 2,
  },
  model_switch: {
    triggerIntents: new Set(['template_switch', 'asset_recommend']),
    slots: {
      target: '目标模型/模板 — 要换成哪个',
    },
    minSlots: 1,
  },
}

// ── slot check result ──

export interface SlotCheckResult {
  task: string
  filled: Record<string, string>
  missing: Record<string, string>
  clarifyCandidates: Record<string, string[]>
}

interface SlotFillResult {
  isFilled: boolean
  value?: string
  candidates?: string[]
}

// ── creative-signal guard (slot_gate.py:323-331) ──

function hasCreativeSignal(message: string): boolean {
  return (
    /写|生成|创作|画|出图|生图|提示词|prompt|帮我/.test(message) &&
    !/换.*模型|切换.*模型|换成|切换到/.test(message)
  )
}

// ── slot fillers (slot_gate.py:337-478) ──

type GateContext = Record<string, unknown>

const FAMILY_HINTS: Array<[string, string]> = [
  ['anima', 'Anima'],
  ['pony', 'Pony'],
  ['sdxl', 'SDXL'],
  ['illustrious', 'Illustrious'],
  ['noobai', 'NoobAI'],
  ['animagine', 'Animagine'],
  ['flux', 'Flux'],
]

function fillModelFamily(message: string, context: GateContext): SlotFillResult {
  const templateName = String(context['template_name'] ?? '')
  for (const [hint, family] of FAMILY_HINTS) {
    if (templateName.toLowerCase().includes(hint)) return { isFilled: true, value: family }
  }
  for (const [hint, family] of FAMILY_HINTS) {
    if (message.toLowerCase().includes(hint)) return { isFilled: true, value: family }
  }
  return { isFilled: false, candidates: ['Anima', 'SDXL / Illustrious', 'Pony', 'Animagine'] }
}

function fillCharacter(message: string, context: GateContext): SlotFillResult {
  // values_summary JSON arrives via LAYER:2 injection (D-2 of port plan)
  const valuesRaw = String(context['values_summary'] ?? '')
  const charNames: string[] = []
  if (valuesRaw && valuesRaw !== '无') {
    try {
      const valuesDict = JSON.parse(valuesRaw) as Record<string, unknown>
      const prompt = String(valuesDict['prompt'] ?? valuesDict['positive_prompt'] ?? '')
      if (prompt) {
        const cnMatches = prompt.match(/[一-鿿]{2,4}/g) ?? []
        charNames.push(...cnMatches.slice(0, 3))
      }
    } catch {
      // safe degrade, mirror Python except-pass
    }
  }
  const quoted = message.match(/[“”]([^“”]{1,20})[“”]/g) ?? []
  for (const q of quoted) charNames.push(q.slice(1, -1))
  if (charNames.length > 0) return { isFilled: true, value: charNames[0]! }
  return { isFilled: false }
}

function fillArtist(message: string): SlotFillResult {
  if (/不要画师|不加画师|没有画师|不需要画师|免画师|无画师/.test(message)) {
    return { isFilled: true, value: '无画师 (用户指定)' }
  }
  const atMatch = message.match(/@([a-zA-Z_][a-zA-Z0-9_ ]{1,30})/)
  if (atMatch) return { isFilled: true, value: atMatch[1]! }
  const byMatch = message.match(/by\s+([a-zA-Z_][a-zA-Z0-9_ ]{1,30})/i)
  if (byMatch) return { isFilled: true, value: byMatch[1]! }
  return { isFilled: false }
}

const PARAM_HINTS: Array<[string, string[]]> = [
  ['cfg', ['cfg', 'CFG', '引导强度', 'CFG Scale']],
  ['steps', ['步数', 'steps', '采样步数']],
  ['sampler_name', ['采样器', 'sampler', '调度器', 'scheduler']],
  ['width', ['宽度', '宽', 'width']],
  ['height', ['高度', '高', 'height']],
  ['seed', ['种子', 'seed']],
  ['denoising', ['降噪', 'denoising', '降噪强度']],
  ['batch_size', ['批次', 'batch', '批量']],
  ['clip_skip', ['clip skip', 'clip_skip', 'CLIP']],
]

function fillTargetParam(message: string): SlotFillResult {
  const lower = message.toLowerCase()
  for (const [key, hints] of PARAM_HINTS) {
    for (const hint of hints) {
      if (lower.includes(hint.toLowerCase())) return { isFilled: true, value: key }
    }
  }
  return { isFilled: false }
}

function fillTargetValue(message: string): SlotFillResult {
  const numMatch = message.match(/(?:改成|换成|设为|调到|调整为?|改为|修改为?|设置为?|调整到)\s*(\d+\.?\d*)/)
  if (numMatch) return { isFilled: true, value: numMatch[1]! }
  const enumMatch = message.match(/(?:改成|换成|设为|调到|调整为?|改为|修改为?|设置为?|调整到)\s*([A-Za-z][A-Za-z0-9_ +]{2,30})/)
  if (enumMatch) return { isFilled: true, value: enumMatch[1]!.trim() }
  return { isFilled: false }
}

function fillTarget(message: string): SlotFillResult {
  const quoted = [...message.matchAll(/[“”]([^“”]{2,40})[“”]/g)].map(m => m[1]!)
  if (quoted.length > 0) return { isFilled: true, value: quoted[0]! }
  const bracketed = message.match(/《([^》]{2,40})》/)
  if (bracketed) return { isFilled: true, value: bracketed[1]! }
  const switchMatch = message.match(/(?:换成|切换到|切换成|改为|改成|更换为)\s*([A-Za-z一-鿿][A-Za-z0-9_一-鿿 ]{1,40})/)
  if (switchMatch) return { isFilled: true, value: switchMatch[1]!.trim() }
  return { isFilled: false }
}

function inferSlotFromContext(slotName: string, _message: string, context: GateContext): string | null {
  if (slotName === 'model_family') {
    const template = String(context['template_name'] ?? '').toLowerCase()
    for (const [hint, family] of FAMILY_HINTS) {
      if (template.includes(hint)) return family
    }
  }
  return null
}

const SLOT_FILLERS: Record<string, (message: string, context: GateContext) => SlotFillResult> = {
  model_family: fillModelFamily,
  character: fillCharacter,
  artist: fillArtist,
  target_param: fillTargetParam,
  target_value: fillTargetValue,
  target: fillTarget,
}

function tryFillSlot(
  slotName: string,
  slotDesc: string,
  message: string,
  context: GateContext,
): { isFilled: boolean; value: string; missDesc: string; candidates: string[] } {
  const filler = SLOT_FILLERS[slotName]
  if (!filler) {
    const inferred = inferSlotFromContext(slotName, message, context)
    if (inferred) return { isFilled: true, value: inferred, missDesc: '', candidates: [] }
    return { isFilled: false, value: '', missDesc: slotDesc, candidates: [] }
  }
  const result = filler(message, context)
  if (result.isFilled) return { isFilled: true, value: result.value!, missDesc: '', candidates: [] }
  if (result.candidates && result.candidates.length > 0) {
    return { isFilled: false, value: '', missDesc: slotDesc, candidates: result.candidates }
  }
  return { isFilled: false, value: '', missDesc: slotDesc, candidates: [] }
}

// ── main entry: mirrors slot_gate.py:_check_required_slots ──

export function checkRequiredSlots(
  message: string,
  context: GateContext,
  intents: Set<string>,
): SlotCheckResult | null {
  // defensive depth: pure listing never triggers the gate (slot_gate.py:223)
  if (isPureTemplateOrModelListing(message)) return null

  let triggeredTask: string | null = null
  if (
    (intents.has('template_switch') || intents.has('asset_recommend')) &&
    MODEL_SWITCH_VAGUE_RE.test(message)
  ) {
    triggeredTask = 'model_switch'
  } else if (intents.has('param_modify') && PARAM_MODIFY_VAGUE_RE.test(message)) {
    triggeredTask = 'param_modify'
  } else if (PROMPT_WRITING_RE.test(message) || (intents.has('model_family') && hasCreativeSignal(message))) {
    triggeredTask = 'prompt_writing'
  }

  if (!triggeredTask) return null

  const taskDef = SLOT_TABLE[triggeredTask]!
  const requiredSlots = Object.entries(taskDef.slots)
  const minSlots = taskDef.minSlots

  const filled: Record<string, string> = {}
  const missing: Record<string, string> = {}
  const candidates: Record<string, string[]> = {}

  for (const [slotName, slotDesc] of requiredSlots) {
    const r = tryFillSlot(slotName, slotDesc, message, context)
    if (r.isFilled) filled[slotName] = r.value
    else {
      missing[slotName] = r.missDesc
      if (r.candidates.length > 0) candidates[slotName] = r.candidates
    }
  }

  if (Object.keys(filled).length >= minSlots) return null

  return { task: triggeredTask, filled, missing, clarifyCandidates: candidates }
}

// ── deterministic ::clarify renderers (slot_gate.py:504-614) ──

const PARAM_OPTIONS_HINTS: Record<string, string> = {
  cfg: 'CFG 通常范围 1~30, 常用值 4~9 (Anima 族 4~7, SDXL 族 7~9)',
  steps: '步数通常 20~50, 常用值 20~30',
  sampler_name: '常用采样器: Euler a, DPM++ 2M Karras, UniPC, DDIM',
  width: '宽度通常 512~2048, 需为 64 的整数倍',
  height: '高度通常 512~2048, 需为 64 的整数倍',
  seed: '种子: -1 (随机) 或任意正整数',
  denoising: '降噪强度 0.0~1.0, 图生图常用 0.5~0.8',
  batch_size: '批量大小通常 1~8',
  clip_skip: 'CLIP skip 通常 1~3',
}

function renderPromptWritingClarify(result: SlotCheckResult): string {
  const lines: string[] = ['生成提示词前需要确认以下信息：', '']
  if ('model_family' in result.missing) {
    const cands = result.clarifyCandidates['model_family'] ?? []
    if (cands.length > 0) {
      lines.push('**模型族** (决定提示词格式):')
      for (const c of cands) lines.push(`- ${c}`)
    } else {
      lines.push('**模型族**: 请告知目标模型族 (Anima / Pony / SDXL / Illustrious / Animagine)')
    }
  }
  if ('character' in result.missing) {
    lines.push('**角色**: 请告知要生成哪个角色的提示词')
  }
  if ('artist' in result.missing) {
    lines.push('**画师**: 请指定画师风格 (如 `@kantoku` / `by kantoku` / 裸名 `kantoku`), 或说"不要画师"')
  }
  lines.push('')
  lines.push('::clarify')
  for (const c of (result.clarifyCandidates['model_family'] ?? []).slice(0, 3)) {
    lines.push(`- 使用 ${c} 模型族`)
  }
  if ('artist' in result.missing && 'model_family' in result.filled) {
    lines.push('- 不加画师 (仅角色+质量词)')
  }
  lines.push('::end')
  return lines.join('\n')
}

function renderParamModifyClarify(result: SlotCheckResult): string {
  const lines: string[] = []
  if ('target_param' in result.missing) {
    lines.push(
      '请告知要修改哪个参数，例如：',
      '',
      '::clarify',
      '- 修改 CFG (引导强度)',
      '- 修改步数 (steps)',
      '- 修改采样器 (sampler)',
      '- 修改尺寸 (width/height)',
      '::end',
    )
  } else if ('target_value' in result.missing && 'target_param' in result.filled) {
    const param = result.filled['target_param']!
    lines.push(`请告知要将 \`${param}\` 调整为什么值。`)
    lines.push('')
    const hint = PARAM_OPTIONS_HINTS[param]
    if (hint) lines.push(hint)
    lines.push('')
    lines.push('::clarify', '- 使用默认值', '- 稍后再说', '::end')
  } else {
    lines.push('请确认你要修改的参数和目标值。')
  }
  return lines.join('\n')
}

function renderModelSwitchClarify(): string {
  return [
    '请告知要切换到哪个模型/模板。',
    '',
    '::clarify',
    '- 列出可用模型',
    '- 列出可用模板',
    '::end',
  ].join('\n')
}

export function renderSlotClarify(result: SlotCheckResult): string {
  if (result.task === 'prompt_writing') return renderPromptWritingClarify(result)
  if (result.task === 'param_modify') return renderParamModifyClarify(result)
  if (result.task === 'model_switch') return renderModelSwitchClarify()
  return ''
}

// ═════════════════════════════════════════════════════════════════════
// G1: 纯参数列举短路 (slot_gate.py:674-712 判定 + gates.py:49-119 渲染)
// ═════════════════════════════════════════════════════════════════════

const LISTING_TRIGGERS = /讲解.*参数|列出.*参数|查看.*参数|有哪些.*参数|参数.*列表|参数.*说明|介绍.*参数|展示.*参数|列.*参数|看.*参数|参数.*有哪些|有哪些参数|当前.*参数|参数单.*讲解|讲解.*参数单|都有.*参数|参数.*介绍|帮我.*讲解|帮我.*看.*参数|帮我.*列出/

/** slot_gate.py:_is_pure_param_listing — must hit listing words, must not hit reasoning words. */
export function isPureParamListing(message: string): boolean {
  const msg = message?.trim() ?? ''
  if (!msg) return false
  if (!LISTING_TRIGGERS.test(msg)) return false
  if (REASONING_TRIGGERS.test(msg)) return false
  return true
}

export interface ParamField {
  key?: string
  label?: string
  type?: string
  description?: string
  hidden?: boolean
  min?: number | null
  max?: number | null
  options?: unknown
}

function buildParamConstraints(p: ParamField): string[] {
  const constraints: string[] = []
  const { min, max, options } = p
  if (min !== null && min !== undefined && max !== null && max !== undefined) {
    constraints.push(`范围 ${min}–${max}`)
  }
  if (Array.isArray(options) && options.length > 0) {
    if (options.length <= 6) constraints.push(`可选: ${options.map(String).join(', ')}`)
    else constraints.push(`可选 (${options.length} 项)`)
  }
  return constraints
}

function renderParamLine(p: ParamField, currentValues: Record<string, unknown>): string {
  const key = p.key ?? '?'
  const label = p.label ?? key
  let line = `- **${label}**`
  if (key !== label) line += ` (\`${key}\`)`
  if (p.type) line += ` — *${p.type}*`
  const current = currentValues[key]
  line += current !== null && current !== undefined && current !== ''
    ? ` | 当前值: \`${String(current)}\``
    : ' | 当前值: *未设置*'
  const constraints = buildParamConstraints(p)
  if (constraints.length > 0) line += ` (${constraints.join('; ')})`
  const desc = p.description ?? ''
  if (desc.trim()) line += ` — ${desc}`
  return line
}

/**
 * Deterministic parameter sheet (gates.py:_render_param_sheet).
 * Zero LLM generation surface — values come from the injected context only.
 */
export function renderParamSheet(
  templateName: string,
  effectiveParams: ParamField[],
  currentValues: Record<string, unknown>,
): string {
  const visible = effectiveParams.filter(p => !p.hidden)
  const params = visible.length > 0 ? visible : effectiveParams
  const lines = [`当前模板「${templateName}」共 ${params.length} 个参数：`, '']
  for (const p of params) lines.push(renderParamLine(p, currentValues))
  return lines.join('\n')
}

// ═════════════════════════════════════════════════════════════════════
// G4: Query 意图自动检测 (chat_service.py:684-720 移植)
// ═════════════════════════════════════════════════════════════════════

const QUERY_INTENT_PATTERNS: RegExp[] = [
  // 强信号: 显式引用资料库
  /(?:资料|标签|词|角色|画师)?库里/,
  /库里(?:有|没有|的|面|能)/,
  /资料库|标签库|词库/,
  // 强信号: tag/提示词查库 (覆盖正反语序)
  /(?:danbooru\s*)?标签.*(?:是|叫|有|查|找|搜|什么|哪)/,
  /(?:什么|哪个|哪|是).*标签/,
  /(?:提示词|prompt\s*token).*(?:是|叫|有|查|找|库|角色)/,
  /tag\s*(?:是|叫|查|搜|找|列|有)/,
  /(?:什么|哪个).*tag/,
  // 强信号: 角色/画师 + 查询动词
  /(?:角色|画师|系列).*(?:叫|是|查|找|有|谁|什么)/,
  /查.*(?:角色|画师|系列|tag|标签)/,
  // 中信号: 库数据检索表述
  /查一下.*(?:库里|标签|tag|角色|画师|anima)/,
  /(?:帮我|给我)?找.*(?:标签|tag|角色|画师)/,
  /搜.*(?:标签|tag|角色|画师)/,
  // 中信号: 中文口语标签规范化请求
  /(?:白发|黑发|金发|红发|长发|短发|卷发|直发|赤瞳|蓝眼|绿眼).*(?:标签|tag|叫|是|查)/,
  /(?:上半身|下半身|全身|头像).*(?:提示词|标签|tag)/,
]

/**
 * 检测消息是否含查询意图 (0-LLM 正则门)。
 * 误判代价低 (最多进错模式, 下一句纠正), 宁可偏向查。
 */
export function detectQueryIntent(message: string): boolean {
  return QUERY_INTENT_PATTERNS.some(p => p.test(message ?? ''))
}

/** Query 模式命中时注入的指引块 (工具面收窄由宿主层执行, 此处仅语义引导)。 */
export const QUERY_MODE_HINT = [
  '[Query 查询模式]',
  '检测到资料库查询意图。本轮优先调用只读查询工具:',
  'search_danbooru_tags / lookup_character / search_artists / get_artist_info 等。',
  '禁止执行任何修改类操作 (画布拓扑/参数单变更)。',
].join('\n')
