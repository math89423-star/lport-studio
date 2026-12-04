/**
 * AssetCard TypeScript 类型 — 自动生成，请勿手动编辑
 *
 * 权威源: app/backend/src/domain/assets/asset_card.py
 * 生成命令: python scripts/generate_asset_card_ts.py
 * 生成时间: 2026-06-09T15:02:56.313255+00:00
 */

// ─── Enums ───────────────────────────────────────────────────────

export type AssetType =
  | 'checkpoint'
  | 'diffusion_model'
  | 'lora'
  | 'vae'
  | 'embedding'
  | 'controlnet'
  | 'upscaler'
  | 'custom_node'

export type ArchitectureFamily =
  | 'sd15'
  | 'sd2'
  | 'sdxl'
  | 'sd3'
  | 'sd35'
  | 'stable_cascade'
  | 'pony'
  | 'illustrious'
  | 'noobai'
  | 'animagine'
  | 'flux1_dev'
  | 'flux1_schnell'
  | 'flux1_pro'
  | 'flux1_krea'
  | 'flux1_kontext'
  | 'flux1_fill'
  | 'flux1_redux'
  | 'flux1_canny_depth'
  | 'flux2_dev'
  | 'flux2_pro'
  | 'flux2_max'
  | 'flux2_flex'
  | 'flux2_klein_9b'
  | 'flux2_klein_4b'
  | 'anima'
  | 'qwen_image'
  | 'hidream'
  | 'hunyuan_image'
  | 'kolors'
  | 'pixart'
  | 'playground'
  | 'other'

export type SemanticRole =
  | 'character'
  | 'style'
  | 'outfit'
  | 'pose'
  | 'concept'
  | 'detail'
  | 'quality'
  | 'effect'
  | 'fix'
  | 'background'
  | 'expression'
  | 'lighting'
  | 'object'
  | 'body'
  | 'hair'

export type TriggerMode =
  | 'explicit'
  | 'none'
  | 'concept_only'

export type TriggerPlacement =
  | 'text_g'
  | 'text_l'
  | 'both'

// ─── Base —────────────────────────────────────────────────────────

export interface AssetCardBase {
  schema_version?: string
  asset_type: AssetType
  filename: string
  display_name?: string
  file_path?: string | null
  architecture_family?: ArchitectureFamily | null
  compatible_with?: ArchitectureFamily[]
  user_notes?: string
  thumbnail_path?: string | null
  is_enabled?: boolean
  usage_count?: number
  last_used_at?: string | null
}

// ─── Checkpoint —──────────────────────────────────────────────────

export interface CheckpointCard extends AssetCardBase {
  base_model?: string | null
  recommended_sampler?: string | null
  recommended_scheduler?: string | null
  recommended_steps?: number | null
  recommended_cfg?: number | null
}

// ─── Diffusion Model —───────────────────────────────────────────────

export interface DiffusionModelCard extends AssetCardBase {
  base_model?: string | null
  recommended_sampler?: string | null
  recommended_scheduler?: string | null
  recommended_steps?: number | null
  recommended_cfg?: number | null
}

// ─── LoRA —────────────────────────────────────────────────────────

export interface LoraCard extends AssetCardBase {
  semantic_role?: SemanticRole | null
  trigger_mode?: TriggerMode
  primary_trigger?: string | null
  alternative_triggers?: string[]
  concept_tags?: string[]
  trigger_placement?: TriggerPlacement
  strength_default?: number | null
  strength_range_min?: number | null
  strength_range_max?: number | null
}

// ─── Generic (other asset types) —─────────────────────────────────

export interface GenericAssetCard extends AssetCardBase {
  asset_type: Exclude<AssetType, 'checkpoint' | 'diffusion_model' | 'lora'>
  extra: Record<string, unknown>
}

// ─── Discriminated Union —─────────────────────────────────────────

export type AssetCard = CheckpointCard | DiffusionModelCard | LoraCard | GenericAssetCard
