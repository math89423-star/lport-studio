// frontend/src/core/api/steward.ts
// 资源管家 API：工具目录、实例状态、审批、下载作业、会话与 SSE。
// SSE 使用 fetch + ReadableStream（不经过 request.ts 的 JSON 超时封装）。

import { API_BASE, del, get, patch, post, put } from '@/utils/request'

export interface StewardTool {
  name: string
  label: string
  permission: 'read' | 'write'
  description: string
  args_schema?: Record<string, unknown>
}

export interface StewardPlugin {
  name: string
  requested: string
  version: string
  description: string
  bundle: boolean
  enabled: boolean
  core: boolean
}

export interface StewardSkill {
  name: string
  description: string
  enabled: boolean
  core: boolean
}

export interface StewardPluginInventory {
  profile: string
  bundles: string[]
  plugins: StewardPlugin[]
  skills: StewardSkill[]
  runtime_version: string
  pnpm: string
}

export interface StewardSkillPackage {
  name: string
  description: string
  prefix: string
  file_count: number
  size_bytes: number
  upload_id: string
  filename?: string
  files?: string[]
}

export interface StewardSkillUploadResult {
  approval: StewardApproval
  package: StewardSkillPackage
}

export interface StewardApproval {  token: string
  session_id?: string | null
  tool: string
  permission: string
  summary: string
  details: Record<string, unknown>
  status: 'pending' | 'approved' | 'executed' | 'rejected' | 'expired' | 'failed'
  result?: Record<string, unknown> | null
  error?: string | null
  created_at?: string | null
  decided_at?: string | null
  executed_at?: string | null
}

export interface StewardJob {
  id: string
  kind: string
  status: 'queued' | 'running' | 'completed' | 'failed'
  payload: Record<string, unknown>
  progress: { bytes?: number; total?: number; percent?: number }
  result?: Record<string, unknown> | null
  error?: string | null
  created_at?: string | null
  updated_at?: string | null
}

export interface StewardNodeStatus {
  id: number
  name: string
  url: string
  is_active: boolean
  status: string
  models_path?: string | null
}

export interface StewardStatus {
  nodes: StewardNodeStatus[]
  queue: {
    queued: number
    running: number
    failed_total?: number
    completed_total?: number
    recent_failed?: Array<{ id: string; type?: string; error?: string; created_at?: string }>
  }
  model_root: { path: string; ok: boolean; writable: boolean }
  generated_at?: string
}

export interface StewardProfile {
  name: string
  latin_name: string
  short_name: string
  avatar: string
  avatar_url: string
  figure_url: string
  role: string
  origin: string
  self_ref: string
  address: string
  language: string
  appearance: string
  personality: string
  tone: string
  quote: string
  system_prompt: string
}

export type StewardPermissionMode = 'approval' | 'direct'

export interface StewardPermissionState {
  mode: StewardPermissionMode
  label: string
  updated_at?: string | null
  updated_by?: string
  modes: Array<{
    mode: StewardPermissionMode
    label: string
    description: string
  }>
}

export const DEFAULT_STEWARD_PROFILE: StewardProfile = {
  name: '青汐',
  latin_name: 'Aoshio',
  short_name: '小汐',
  avatar: '汐',
  avatar_url: '/agent-aoshio.png',
  figure_url: '/agent-aoshio-full.png',
  role: 'L-Port 资源管家 / STEWARD 001',
  origin: '潮汐机库 · TIDAL DEPOT',
  self_ref: '我',
  address: '主人',
  language: '简体中文为主，必要术语保留英文',
  appearance: '',
  personality: '',
  tone: '',
  quote: '货舱清点完毕，主人。',
  system_prompt: '',
}

export interface StewardSession {
  id: string
  title: string
  created_at?: string
  updated_at?: string
  metadata?: { source?: string } | null
}

export interface StewardAttachment {
  id: number
  filename: string
  kind: 'doc' | 'image'
  url?: string | null
  created_at?: string | null
}

export interface StewardMessage {
  id: number
  role: 'user' | 'assistant' | 'system'
  content: string
  created_at?: string
}

export interface StewardMemoryRecord {
  id: number
  text: string
  tags: string
  scope: string
  pinned: boolean | number
  created_at: number
  updated_at: number
  last_confirmed_at: number
  revision: number
}

export interface StewardMemoryList {
  enabled: boolean
  db_exists: boolean
  count: number
  pinned_count: number
  records: StewardMemoryRecord[]
}

export interface StewardMemoryPayload {
  text?: string
  tags?: string[]
  pinned?: boolean
  expected_revision?: number
}

export interface StewardArtifact {
  kind: 'environment' | 'models' | 'model_search' | 'workflow_list' | 'workflow' | 'queue' | 'logs' | string
  title: string
  summary: string
  payload: Record<string, unknown>
}

interface Envelope<T> {
  message?: string
  data?: T
  error?: string
}

export async function getStewardTools(): Promise<StewardTool[]> {
  const res = await get<Envelope<{ tools: StewardTool[] }>>('/api/steward/tools')
  return res.data?.tools ?? []
}

export async function getStewardPluginInventory(): Promise<StewardPluginInventory> {
  const res = await get<Envelope<StewardPluginInventory>>('/api/steward/plugins')
  if (!res.data) throw new Error(res.error || '插件舱单为空')
  return res.data
}

async function requestStewardApproval(path: string, payload: Record<string, unknown>): Promise<StewardApproval> {
  const res = await post<Envelope<StewardApproval>>(path, payload)
  if (!res.data) throw new Error(res.error || '审批创建失败')
  return res.data
}

export async function requestStewardPluginInstall(
  spec: string,
  sessionId?: string | null,
  riskAck = false,
): Promise<StewardApproval> {
  return requestStewardApproval('/api/steward/plugins/install', {
    spec,
    risk_ack: riskAck,
    session_id: sessionId || null,
  })
}

export async function requestStewardPluginToggle(
  name: string,
  enabled: boolean,
  sessionId?: string | null,
): Promise<StewardApproval> {
  return requestStewardApproval('/api/steward/plugins/toggle', { name, enabled, session_id: sessionId || null })
}

export async function requestStewardPluginRemove(
  name: string,
  sessionId?: string | null,
): Promise<StewardApproval> {
  return requestStewardApproval('/api/steward/plugins/remove', { name, session_id: sessionId || null })
}

export async function requestStewardSkillToggle(
  name: string,
  enabled: boolean,
  sessionId?: string | null,
): Promise<StewardApproval> {
  return requestStewardApproval('/api/steward/skills/toggle', { name, enabled, session_id: sessionId || null })
}

export async function requestStewardSkillRemove(
  name: string,
  sessionId?: string | null,
): Promise<StewardApproval> {
  return requestStewardApproval('/api/steward/skills/remove', { name, session_id: sessionId || null })
}

export async function uploadStewardSkillPackage(
  file: File,
  sessionId?: string | null,
): Promise<StewardSkillUploadResult> {
  const form = new FormData()
  form.append('file', file)
  if (sessionId) form.append('session_id', sessionId)
  const headers: Record<string, string> = {}
  const token = localStorage.getItem('auth_token')
  if (token) headers.Authorization = `Bearer ${token}`
  const response = await fetch(`${API_BASE}/api/steward/skills/upload`, {
    method: 'POST',
    headers,
    body: form,
  })
  const payload = await response.json().catch(() => null) as Envelope<StewardSkillUploadResult> | null
  if (!response.ok || !payload?.data) {
    throw new Error(payload?.error || payload?.message || `技能包上传失败: ${response.status}`)
  }
  return payload.data
}

export async function getStewardStatus(): Promise<StewardStatus> {
  const res = await get<Envelope<StewardStatus>>('/api/steward/status')
  if (!res.data) throw new Error('资源状态为空')
  return res.data
}

export async function getStewardProfile(): Promise<StewardProfile> {
  const res = await get<Envelope<StewardProfile>>('/api/steward/profile')
  return res.data ?? DEFAULT_STEWARD_PROFILE
}

export async function getStewardPermission(): Promise<StewardPermissionState> {
  const res = await get<Envelope<StewardPermissionState>>('/api/steward/permission')
  if (!res.data) throw new Error('权限设置为空')
  return res.data
}

export async function updateStewardPermission(mode: StewardPermissionMode): Promise<StewardPermissionState> {
  const res = await put<Envelope<StewardPermissionState>>('/api/steward/permission', { mode })
  if (!res.data) throw new Error(res.error || '权限设置失败')
  return res.data
}

export async function getStewardMemory(limit = 200): Promise<StewardMemoryList> {
  const res = await get<Envelope<StewardMemoryList>>(`/api/steward/memory?limit=${limit}`)
  if (!res.data) throw new Error(res.error || '记忆库读取失败')
  return res.data
}

export async function createStewardMemory(payload: StewardMemoryPayload): Promise<StewardMemoryRecord> {
  const res = await post<Envelope<{ record: StewardMemoryRecord }>>('/api/steward/memory', payload)
  if (!res.data?.record) throw new Error(res.error || '新建记忆失败')
  return res.data.record
}

export async function updateStewardMemory(
  memoryId: number,
  payload: StewardMemoryPayload,
): Promise<StewardMemoryRecord> {
  const res = await patch<Envelope<{ record: StewardMemoryRecord }>>(`/api/steward/memory/${memoryId}`, payload)
  if (!res.data?.record) throw new Error(res.error || '保存记忆失败')
  return res.data.record
}

export async function deleteStewardMemory(
  memoryId: number,
  expectedRevision?: number,
): Promise<{ deleted: boolean; id: number }> {
  const suffix = expectedRevision === undefined ? '' : `?expected_revision=${expectedRevision}`
  const res = await del<Envelope<{ deleted: boolean; id: number }>>(`/api/steward/memory/${memoryId}${suffix}`)
  if (!res.data?.deleted) throw new Error(res.error || '删除记忆失败')
  return res.data
}

export async function getStewardSessions(page = 1, pageSize = 30): Promise<StewardSession[]> {
  const params = new URLSearchParams({
    source: 'steward',
    page: String(page),
    page_size: String(pageSize),
  })
  const res = await get<Envelope<{ sessions: StewardSession[] }>>(`/api/copilot/sessions?${params.toString()}`)
  return res.data?.sessions ?? []
}

export async function createStewardDraftSession(
  sessionId: string,
  title = '新对话',
): Promise<StewardSession> {
  const res = await post<Envelope<StewardSession>>('/api/copilot/sessions', {
    session_id: sessionId,
    title,
    metadata: { source: 'steward' },
  })
  if (!res.data) throw new Error(res.error || '新建会话失败')
  return res.data
}

export async function uploadStewardAttachment(
  sessionId: string,
  file: File,
): Promise<StewardAttachment> {
  const form = new FormData()
  form.append('file', file)
  form.append('kind', imageFile(file) ? 'image' : 'doc')
  const headers: Record<string, string> = {}
  const token = localStorage.getItem('auth_token')
  if (token) headers.Authorization = `Bearer ${token}`
  const response = await fetch(
    `${API_BASE}/api/copilot/sessions/${encodeURIComponent(sessionId)}/attachments`,
    { method: 'POST', headers, body: form },
  )
  const payload = await response.json().catch(() => null) as Envelope<StewardAttachment> | null
  if (!response.ok || !payload?.data) {
    throw new Error(payload?.error || payload?.message || `附件上传失败: ${response.status}`)
  }
  return payload.data
}

export async function deleteStewardAttachment(sessionId: string, attachmentId: number): Promise<void> {
  await del(
    `/api/copilot/sessions/${encodeURIComponent(sessionId)}/attachments/${attachmentId}`,
  )
}

function imageFile(file: File): boolean {
  const ext = `.${(file.name.split('.').pop() || '').toLowerCase()}`
  return ['.png', '.jpg', '.jpeg', '.webp', '.gif', '.bmp'].includes(ext)
}

export async function getStewardMessages(sessionId: string): Promise<StewardMessage[]> {
  const params = new URLSearchParams({ page: '1', page_size: '100' })
  const res = await get<Envelope<{ messages: StewardMessage[] }>>(
    `/api/copilot/sessions/${encodeURIComponent(sessionId)}/messages?${params.toString()}`,
  )
  return res.data?.messages ?? []
}

export async function renameStewardSession(sessionId: string, title: string): Promise<void> {
  await patch(`/api/copilot/sessions/${encodeURIComponent(sessionId)}`, { title })
}

export async function deleteStewardSession(sessionId: string): Promise<void> {
  await del(`/api/copilot/sessions/${encodeURIComponent(sessionId)}`)
}

export async function getStewardApprovals(sessionId?: string, status = 'pending'): Promise<StewardApproval[]> {
  const params = new URLSearchParams({ status, limit: '50' })
  if (sessionId) params.set('session_id', sessionId)
  const res = await get<Envelope<{ approvals: StewardApproval[] }>>(`/api/steward/approvals?${params.toString()}`)
  return res.data?.approvals ?? []
}

export async function decideStewardApproval(token: string, decision: 'approve' | 'reject'): Promise<StewardApproval> {
  const res = await post<Envelope<StewardApproval>>(
    `/api/steward/approvals/${encodeURIComponent(token)}`,
    { decision },
    // 启停服务要等宿主进程就绪（llama 加载 9.5GB 模型可能 40s+），
    // 不能用默认 30s 的前端超时，否则实际已执行、界面却报“请求超时”。
    { timeout: 300000 },
  )
  if (!res.data) throw new Error(res.error || '审批结果为空')
  return res.data
}

export async function getStewardJobs(limit = 20): Promise<StewardJob[]> {
  const res = await get<Envelope<{ jobs: StewardJob[] }>>(`/api/steward/jobs?limit=${limit}`)
  return res.data?.jobs ?? []
}

export async function getStewardJob(jobId: string): Promise<StewardJob> {
  const res = await get<Envelope<StewardJob>>(`/api/steward/jobs/${encodeURIComponent(jobId)}`)
  if (!res.data) throw new Error('下载作业不存在')
  return res.data
}

// ── SSE ──

export type StewardStreamEvent =
  | { type: 'section'; section: string }
  | { type: 'tool_start'; tool: string; args?: Record<string, unknown> }
  | { type: 'tool_end'; tool: string; result_preview?: string }
  | { type: 'tool_error'; tool: string; error: string }
  | { type: 'artifact'; kind: string; title: string; summary: string; payload: Record<string, unknown> }
  | { type: 'approval'; approval: StewardApproval }
  | { type: 'chunk'; text: string }
  | { type: 'done'; reply: string; session_id: string; message_id?: number; approvals?: StewardApproval[]; tool_fallback?: boolean }
  | { type: 'error'; error: string }
  | { type: 'cancelled' }
  | { type: 'heartbeat' }

export interface StewardChatCancelResult {
  run_id: string
  status: 'cancelled' | 'cancelling' | 'finished' | 'not_found'
  finished: boolean
}

export async function cancelStewardChatRun(
  runId: string,
  sessionId?: string | null,
): Promise<StewardChatCancelResult> {
  const res = await post<Envelope<StewardChatCancelResult>>(
    '/api/steward/chat/cancel',
    { run_id: runId, session_id: sessionId || undefined },
    // DSH 子进程收到 SIGTERM 后最多再等 12s，前端超时需要覆盖这段收尾。
    { timeout: 45000 },
  )
  if (!res.data) throw new Error(res.error || '取消结果为空')
  return res.data
}

export async function streamStewardChat(
  payload: { message: string; session_id?: string | null; attachment_ids?: number[]; run_id?: string },
  onEvent: (event: StewardStreamEvent) => void,
  signal: AbortSignal,
): Promise<void> {
  const response = await fetch(`${API_BASE}/api/steward/chat/stream`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', Accept: 'text/event-stream' },
    body: JSON.stringify(payload),
    signal,
  })
  if (!response.ok) {
    let message = `请求失败: ${response.status}`
    try {
      const body = await response.json()
      message = body.error || body.message || message
    } catch {
      // ignore
    }
    throw new Error(message)
  }
  if (!response.body) throw new Error('浏览器不支持流式响应')

  const reader = response.body.getReader()
  const decoder = new TextDecoder()
  let buffer = ''
  while (true) {
    const { done, value } = await reader.read()
    if (done) break
    buffer += decoder.decode(value, { stream: true }).replace(/\r\n/g, '\n')
    const blocks = buffer.split('\n\n')
    buffer = blocks.pop() ?? ''
    for (const block of blocks) {
      for (const line of block.split('\n')) {
        if (!line.startsWith('data:')) continue
        const raw = line.slice(5).trim()
        if (!raw) continue
        try {
          onEvent(JSON.parse(raw) as StewardStreamEvent)
        } catch {
          // 心跳/异常帧不阻断整条流
        }
      }
    }
  }
}
