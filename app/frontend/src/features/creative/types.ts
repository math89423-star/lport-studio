// frontend/src/features/creative/types.ts

export type FieldType = 'text' | 'textarea' | 'number' | 'slider' | 'select' | 'checkbox' | 'image'

export interface ParamField {
    key: string
    label: string
    type: FieldType
    defaultValue?: any
    placeholder?: string
    description?: string
    required?: boolean
    min?: number
    max?: number
    step?: number
    options?: { label: string; value: any }[]
    advanced?: boolean
}

export interface ParamSchema {
    id: string
    name: string
    fields: ParamField[]
}

export interface ParamValues {
    [key: string]: any
}

export interface ParamDiff {
    [key: string]: {
        old: any
        new: any
    }
}

export interface CopilotMessage {
    id: string
    role: 'user' | 'assistant'
    content: string
    diff?: ParamDiff
    timestamp: number
    intentId?: string
    variants?: any[]
    variantCount?: number
}

export interface GenerationResult {
    id: string
    image: string
    params: ParamValues
    timestamp: number
    duration?: number
}

export interface ValidationResult {
    valid: boolean
    errors: string[]
}

// TemplateParam 统一来源: features/templates/types.ts 的 ExposedParam
export type { ExposedParam as TemplateParam } from '@/features/templates/types'
export type { CopilotSession, EntryMode } from './types/session'
export type { BaseImageData, MaskImageData, ReferenceImageData, UploadTarget } from './types/image'
export type { WorkflowMode } from './types/intent'
