// frontend/src/features/creative/types/intent.ts
/**
 * 意图相关类型定义
 */

export type IntentStatus = 'draft' | 'clarified' | 'synthesized' | 'executed'
export type WizardStep = 1 | 2 | 3 | 4
export type EngineType = 'auto' | 'sdxl' | 'flux' | 'nano_banana' | 'cloud_image' | 'anima'
export type WorkflowMode = 'txt2img' | 'img2img' | 'inpaint' | 'cloud_image'
