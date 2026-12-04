// 资产类型统一的图标与标签映射，所有组件/面板共享此源

import { Palette, Sparkles, Layers, Database, Cpu, ZoomIn, Package, Plug, Box, type Component as LucideComponent } from '@/components/icons'

// ─── 模型族系 ─────────────────────────────────────────────────────
// 从独立常量文件重导出，统一入口
export {
  MODEL_FAMILY_LABELS,
  MODEL_FAMILY_GROUPS,
  MODEL_FAMILY_SORT_ORDER,
  MODEL_FAMILY_BADGE_CLASS,
  ALL_STANDARD_FAMILIES,
  getModelFamilyLabel,
  getModelFamilyBadgeClass,
  getCompatibleFamilies,
} from './constants/modelFamilies'
export type { FamilyGroup } from './constants/modelFamilies'

// ─── 资产类型 ─────────────────────────────────────────────────────

export type AssetTypeKey = 'checkpoint' | 'lora' | 'vae' | 'embedding' | 'controlnet' | 'upscaler' | 'diffusion_model' | 'custom_node'

export const ASSET_TYPE_ICON: Record<AssetTypeKey, LucideComponent> = {
  checkpoint: Palette,
  lora: Sparkles,
  vae: Layers,
  embedding: Database,
  controlnet: Cpu,
  upscaler: ZoomIn,
  diffusion_model: Box,
  custom_node: Plug
}

export const ASSET_TYPE_ICON_FALLBACK = Package

export function getAssetTypeIcon(type: string): LucideComponent {
  return ASSET_TYPE_ICON[type as AssetTypeKey] || ASSET_TYPE_ICON_FALLBACK
}

export const ASSET_TYPE_LABEL: Record<AssetTypeKey, string> = {
  checkpoint: 'Checkpoint',
  lora: 'LoRA',
  vae: 'VAE',
  embedding: 'Embedding',
  controlnet: 'ControlNet',
  upscaler: 'Upscaler',
  diffusion_model: 'Diffusion Model',
  custom_node: 'Custom Node'
}

export function getAssetTypeLabel(type: string): string {
  return ASSET_TYPE_LABEL[type as AssetTypeKey] || type
}

export const ASSET_TYPE_LABEL_CN: Record<string, string> = {
  checkpoint: 'Checkpoint',
  lora: 'LoRA',
  vae: 'VAE',
  embedding: 'Embedding',
  controlnet: 'ControlNet',
  upscaler: 'Upscaler',
  diffusion_model: 'Diffusion Model',
  custom_node: '自定义节点'
}

export function getAssetTypeLabelCN(type: string): string {
  return ASSET_TYPE_LABEL_CN[type] || type
}

export const ASSET_TYPE_ORDER: AssetTypeKey[] = [
  'checkpoint', 'diffusion_model', 'lora', 'vae', 'embedding', 'controlnet', 'upscaler'
]

export const ASSET_TYPE_STATS_LABEL: Record<AssetTypeKey, string> = {
  checkpoint: 'Checkpoint',
  lora: 'LoRA',
  vae: 'VAE',
  embedding: 'Embedding',
  controlnet: 'ControlNet',
  upscaler: 'Upscaler',
  diffusion_model: 'Diffusion',
  custom_node: 'Custom Node'
}
