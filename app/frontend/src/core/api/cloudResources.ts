// src/core/api/cloudResources.ts
// 云端 API 资源封装：配置 CRUD + 只读连通/额度探测

import { del, get, post, put } from '@/utils/request'

export type CloudProvider = 'gpt_image' | 'flux' | 'novelai' | 'tsubaki'

export interface CloudConfig {
  id: number
  name: string
  provider: CloudProvider | string
  api_key?: string
  api_key_set?: boolean
  api_base?: string
  model?: string
  enabled?: boolean
  default_background?: string
  default_moderation?: string
  created_at?: string
  updated_at?: string
}

export interface CloudConfigPayload {
  name: string
  provider: CloudProvider | string
  api_key?: string
  api_base?: string
  model?: string
}

export interface CloudQuota {
  kind: 'billing' | 'subscription' | 'unavailable'
  note?: string
  total_granted_usd?: number | null
  total_used_usd?: number | null
  total_available_usd?: number | null
  hard_limit_usd?: number | null
  soft_limit_usd?: number | null
  tier?: string | number | null
  active?: boolean | null
  training_steps_left?: number | string | null
}

export interface CloudTestResult {
  status: 'connected' | 'saved'
  provider: string
  model?: string
  model_found?: boolean
  available_models?: number
  subscription?: Record<string, unknown>
  quota?: CloudQuota
  note?: string
}

interface ApiEnvelope<T> {
  message?: string
  success?: boolean
  data?: T
  error?: string
}

const BASE = '/api/settings/cloud-engine'

export async function listCloudConfigs(): Promise<CloudConfig[]> {
  const response = await get<ApiEnvelope<CloudConfig[]>>(`${BASE}/`)
  return response.data ?? []
}

export async function createCloudConfig(payload: CloudConfigPayload): Promise<CloudConfig> {
  const response = await post<ApiEnvelope<CloudConfig>>(`${BASE}/`, payload)
  if (!response.data) throw new Error(response.error || '创建云端配置失败')
  return response.data
}

export async function updateCloudConfig(id: number, payload: CloudConfigPayload): Promise<CloudConfig> {
  const response = await put<ApiEnvelope<CloudConfig>>(`${BASE}/${id}`, payload)
  if (!response.data) throw new Error(response.error || '更新云端配置失败')
  return response.data
}

export async function activateCloudConfig(id: number): Promise<void> {
  await post(`${BASE}/activate/${id}`)
}

export async function deleteCloudConfig(id: number): Promise<void> {
  await del(`${BASE}/${id}`)
}

export async function testCloudConfig(config: CloudConfig): Promise<CloudTestResult> {
  const response = await post<ApiEnvelope<CloudTestResult>>(
    `${BASE}/test`,
    {
      provider: config.provider,
      api_key: '***use-saved***',
      api_base: config.api_base,
      model: config.model,
      config_id: config.id,
    },
    { timeout: 45000 }
  )
  if (response.message !== 'success' || !response.data) {
    throw new Error(response.error || '测试失败')
  }
  return response.data
}
