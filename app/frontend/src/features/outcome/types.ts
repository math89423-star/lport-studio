/**
 * 成果编排的前端数据模型。
 *
 * 这一版先把「一个命令 → 自动契约 → 链式节点 → 验收门 → 成果/异常」跑通，
 * 真实执行器接入后只需要替换 outcomeStore 里的模拟执行段，契约和视图不用重写。
 */

export type AutonomyMode = 'auto' | 'checkpoints' | 'step'
export type OutcomePhase = 'idle' | 'ready' | 'running' | 'awaiting' | 'exception' | 'done'
export type NodeKind = 'research' | 'writing' | 'slides' | 'outline'
export type NodeState = 'queued' | 'running' | 'checking' | 'awaiting' | 'passed' | 'failed' | 'repairing'
export type GateStatus = 'pending' | 'pass' | 'fail'
export type GateLevel = 'artifact' | 'contract' | 'semantic'
export type FileRole = 'template' | 'reference' | 'style' | 'upstream' | 'attachment'

export interface InputFileEntry {
  id: string
  name: string
  size: number
  ext: string
  role: FileRole
  roleLabel: string
}

export interface RequirementContract {
  goal: string
  deliverables: string[]
  must: string[]
  should: string[]
  mustNot: string[]
  acceptance: string[]
  inputFiles: InputFileEntry[]
  privacy: string
  budget: string
  autonomy: AutonomyMode
}

export interface ClarifyingQuestion {
  id: string
  label: string
  why: string
  kind: 'text' | 'choice'
  options?: string[]
  answer: string
  required: boolean
}

export interface NodeContract {
  must: string[]
  should: string[]
  mustNot: string[]
}

export interface GateCheck {
  id: string
  label: string
  level: GateLevel
  status: GateStatus
  evidence?: string
}

export interface GateReport {
  status: GateStatus
  passed: number
  total: number
  checks: GateCheck[]
}

export interface ReferenceItem {
  id: string
  title: string
  authors: string
  year: string
  source: string
  pdf: boolean
  verified: boolean
}

export type ArtifactPreview =
  | {
      kind: 'references'
      note: string
      items: ReferenceItem[]
    }
  | {
      kind: 'document'
      title: string
      subtitle: string
      meta: string[]
      abstract: string
      sections: Array<{ heading: string; body: string }>
      citationCount: number
    }
  | {
      kind: 'slides'
      title: string
      subtitle: string
      slides: Array<{ title: string; bullets: string[] }>
    }
  | {
      kind: 'manifest'
      data: Record<string, unknown>
    }

export interface ArtifactRef {
  id: string
  nodeId: string
  name: string
  kind: 'pdf-set' | 'docx' | 'pptx' | 'json' | 'folder' | 'markdown'
  meta: string
  sizeLabel: string
  preview: ArtifactPreview
  demo: true
}

export interface OutcomeNode {
  id: string
  order: number
  kind: NodeKind
  title: string
  goal: string
  deliverable: string
  contract: NodeContract
  gateChecks: GateCheck[]
  state: NodeState
  report: GateReport | null
  artifacts: ArtifactRef[]
  requiresApproval: boolean
  repairAttempts: number
  durationMs?: number
  repairNote?: string
}

export interface OutcomePlan {
  id: string
  title: string
  prompt: string
  goal: string
  deliverables: string[]
  nodes: OutcomeNode[]
  assumptions: string[]
  questions: ClarifyingQuestion[]
  contract: RequirementContract
  autonomy: AutonomyMode
  createdAt: string
  estimatedLabel: string
  privacy: string
  gateCount: number
}

export interface OutcomeException {
  nodeId: string
  title: string
  message: string
  checks: GateCheck[]
  repairLabel: string
  attempt: number
}

export interface NodeDuration {
  start: number
  end?: number
}

export type NodeDurations = Record<string, NodeDuration>
