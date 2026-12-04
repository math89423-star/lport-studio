// features/assets/types.ts
//
// 资产卡片权威类型见 assetCard.types.ts（与后端 domain/assets/asset_card.py 对应）
// 本文件保留页面级接口：筛选、依赖图、同步任务等。

// ─── 搜索表达式 ──────────────────────────────────────────────────

export interface SearchExpression {
  type?: string[]
  size?: {
    operator: '<' | '>' | '=' | '<=' | '>='
    value: number
    unit: 'B' | 'KB' | 'MB' | 'GB'
  }
  tags?: string[]
  text?: string
  baseModel?: string
}

// ─── 从权威源重导出 ──────────────────────────────────────────────

export type {
  AssetCard,
  AssetCardBase,
  CheckpointCard,
  LoraCard,
  GenericAssetCard,
  AssetType,
  ArchitectureFamily,
  SemanticRole,
  TriggerMode,
  TriggerPlacement,
} from './assetCard.types'

// ─── 筛选条件 ────────────────────────────────────────────────────

export interface AssetFilters {
  type?: string[]
  probeId?: string
  search?: string
  minSize?: number
  maxSize?: number
  tags?: string[]
  sortBy?: 'name' | 'size' | 'date'
  sortOrder?: 'asc' | 'desc'
}

// ─── 依赖关系图 ──────────────────────────────────────────────────

export interface DependencyNode {
  id: string
  name: string
  type: 'asset' | 'template'
  assetType?: string
}

export interface DependencyEdge {
  source: string
  target: string
  type: 'uses' | 'requires'
}

export interface DependencyGraph {
  nodes: DependencyNode[]
  edges: DependencyEdge[]
}

// ─── 资产同步任务 ────────────────────────────────────────────────

export interface SyncTask {
  id: string
  assetId: string
  sourceProbeId: string
  targetProbeId: string
  status: 'pending' | 'running' | 'completed' | 'failed'
  progress: number
  error?: string
  createdAt: string
  completedAt?: string
}
