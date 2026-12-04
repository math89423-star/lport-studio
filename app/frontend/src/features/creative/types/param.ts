// frontend/src/features/creative/types/param.ts
// 统一来源: features/templates/types.ts
import type { ExposedParam } from '@/features/templates/types'
export type TemplateParam = ExposedParam
export type ParamValues = Record<string, any>
export type ParamDiff = Record<string, any>
export type ParamSchema = ExposedParam[] | Record<string, any>
