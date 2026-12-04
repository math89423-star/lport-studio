// shared/copilot/types.ts — 共享聊天类型 (pipeline + creative 共用)

export interface ChatSession {
  id: string
  title: string
  engine_type?: string
  workflow_mode?: string
  created_at: string
  updated_at: string
}

export interface SearchResultItem {
  title: string
  url: string
  snippet: string
}

// ── ::proposal 参数修改提案类型 ──
export interface ProposalChange {
  field: string       // 参数字段名 (如 "checkpoint", "steps")
  label: string       // 参数显示名 (如 "模型", "步数")
  old: any            // 当前值
  new: any            // 建议值
  reason: string      // 修改原因 (一句话)
}

export interface ProposalBlock {
  changes: ProposalChange[]
  summary: string                       // 一句话总结修改意图
  status?: 'pending' | 'applied' | 'rejected'
  /** 可选目标模板 ID: 存在且不同于当前模板时, 前端先切换模板再应用参数 */
  templateId?: string
}

// ── 自动应用规则 (用户"总是接受此类修改"时创建) ──
export interface AutoApplyRule {
  id: string          // 唯一规则 ID
  fields: string[]    // 自动应用的参数字段名集合
  label: string       // 人类可读描述 (如 "步数, CFG")
  createdAt: number   // 创建时间戳
}

// ── ::blueprint 拓扑变更提案类型 (AI 副驾画布操作) ──

export interface BlueprintNodeAdd {
  type: string                     // 节点类型 (如 "text_input", "sdxl_txt2img")
  position?: { x: number; y: number }
  params?: Record<string, any>     // 初始参数
  label?: string                   // 可选显示名
  _tempId?: string                 // LLM 侧的临时 ID, 前端映射为真实 ID
}

export interface BlueprintEdgeAdd {
  source: string                   // 节点 ID (真实 ID 或 _tempId)
  target: string
  sourceHandle?: string
  targetHandle?: string
}

export interface BlueprintMutations {
  add_nodes?: BlueprintNodeAdd[]
  remove_nodes?: string[]
  modify_inputs?: Record<string, Record<string, any>>  // nodeId → {param: value}
  add_edges?: BlueprintEdgeAdd[]
  remove_edges?: string[]
  set_breakpoints?: string[]       // 设断点的节点 ID 列表
  clear_breakpoints?: string[]     // 取消断点的节点 ID 列表
  set_gpu?: string | null
}

export interface BlueprintBlock {
  summary: string                  // 一句话描述变更
  mutations: BlueprintMutations
  status?: 'pending' | 'applied' | 'rejected'
  autoExecute?: boolean            // 来自 AgentResponseGateway.auto_execute
  confidence?: number              // 来自 AgentResponseGateway.confidence
}

export interface ChatMessage {
  id: string
  role: 'user' | 'assistant'
  content: string
  type: 'text' | 'card'
  timestamp: number
  diff?: any
  /** ::proposal 解析结果 (仅 assistant 消息可能携带) */
  proposal?: ProposalBlock
  /** ::blueprint 拓扑变更解析结果 (仅 assistant 消息可能携带) */
  blueprint?: BlueprintBlock
  intentId?: string
  variants?: any[]
  variantCount?: number
  /** 联网搜索结果 — 仅 assistant 消息可能携带 */
  searchResults?: SearchResultItem[]
  /** 工具调用前的流式「思考」文本 — UI 折叠显示 */
  thinkingPhase?: boolean
  /** IR (VisualBlueprintIR) — 意图编辑器的数据源 */
  ir_data?: VisualBlueprintIR
  /** 维度级别的 pending 编辑 (dimKey → 新叙事文本) */
  ir_editor_pending?: Record<string, string>
}

// ── VisualBlueprintIR 前端类型 (精简版) ──

export interface DimensionNarrative {
  cn: string
  en?: string  // v1.2 废弃，不再生成
}

export interface IrProvenance {
  user_stated_fields: string[]
  inferred_fields: string[]
  low_confidence_fields: string[]
}

export interface IrMeta {
  source_type: string   // 'intent' | 'image'
  task_mode: string     // 'general' | 'character_design' | 'composition_pose' | 'comic' | ...
  language: string
  version: string
  created_at: string
  producer_node: string
}

export interface KeyConceptEntry {
  concept_id: string
  text_cn: string
  text_en?: string           // v1.2 废弃
  dimension: string
  source: 'user_stated' | 'inferred' | 'defaulted' | 'low_confidence'
  importance: 'core' | 'important' | 'decorative'
  concept_layer?: string     // v1.3
  evidence?: string          // v1.2: 仅在与 text_cn 不同时输出
  notes?: string             // v1.2: 仅在非空时输出
}

/** SlimBlueprintIR v2.0 — intent_blueprint 精简输出格式
 *
 *  仅含 meta + dimension_narratives + key_concepts。
 *  已移除: panoramic_narrative / provenance / safety / model_targets / fact_card。
 *  为向后兼容保留旧字段为 optional。 */
export interface VisualBlueprintIR {
  meta: IrMeta
  /** @deprecated v2.0 已移除，仅保留向后兼容 */
  panoramic_narrative?: DimensionNarrative
  dimension_narratives: Record<string, DimensionNarrative>
  /** @deprecated v2.0 已移除，仅保留向后兼容。新数据从 key_concepts 推导来源 */
  provenance?: IrProvenance
  /** @deprecated v2.0 已移除，仅保留向后兼容 */
  model_targets?: string[]
  /** key_concepts: IR 的概念骨架 — v2.0 核心字段 */
  key_concepts?: KeyConceptEntry[]
}

/** 15 固定 IR 维度的中文标签 */
export const IR_DIMENSION_LABELS: Record<string, string> = {
  character: '角色',
  body: '体型',
  clothing: '服装',
  pose: '姿态',
  expression: '表情',
  composition: '构图',
  scene: '场景',
  lighting: '光影',
  object: '道具',
  style: '风格',
  quality: '画质',
  artist: '画师',
  franchise: 'IP',
  other: '其他',
  director_notes: '导演备注',
}

/** 15 固定 IR 维度的排序 */
export const IR_DIMENSION_ORDER: string[] = [
  'character', 'body', 'clothing', 'pose', 'expression',
  'composition', 'scene', 'lighting', 'object', 'style', 'quality',
  'artist', 'franchise', 'other', 'director_notes',
]
