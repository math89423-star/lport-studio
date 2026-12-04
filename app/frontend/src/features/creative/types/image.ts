// frontend/src/features/creative/types/image.ts
/**
 * 图片相关类型定义
 */

export interface BaseImageData {
  url: string
  source: 'upload' | 'previous_generation' | 'external'
  metadata?: {
    natural_language_description?: string
    original_filename?: string
    [k: string]: any
  }
}

export interface MaskImageData {
  url: string
  invert: boolean
}

export interface ReferenceImageData {
  url: string
  role: string
  vlm_description?: string
}

export type UploadTarget = 'base' | 'mask' | 'reference'
