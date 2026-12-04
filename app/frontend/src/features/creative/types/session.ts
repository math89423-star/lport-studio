// frontend/src/features/creative/types/session.ts
/**
 * 会话相关类型定义
 */

export interface CopilotSession {
  id: string
  title: string
  engine_type?: string
  workflow_mode?: string
  created_at: string
  updated_at: string
}

export interface CopilotMessage {
  id: string
  role: 'user' | 'assistant'
  content: string
  timestamp: number
  diff?: any
  intentId?: string
  variants?: any[]
  variantCount?: number
}

export type EntryMode = 'ideation' | 'manual' | 'parse_sdxl'
