// features/settings/types.ts

/**
 * AI 配置
 */
export interface AIConfig {
  id?: number | string
  name?: string  // 配置名称
  provider: 'openai' | 'anthropic' | 'ollama' | 'llama' | 'nano_banana' | 'gemini' | 'gpt4v' | 'claude' | 'deepseek' | 'custom' | 'openrouter' | 'moonshot' | 'siliconflow' | 'groq'
  provider_name?: string  // 自定义提供商名称
  api_key?: string
  api_base?: string
  model: string
  custom_model_name?: string  // 自定义模型名称
  temperature: number
  token_budget_cap?: number | null  // 云端 Token 预算上限（null=不设限），本地引擎不适用
  reasoning_effort?: string | null  // 推理用力档位 minimal/low/medium/high/xhigh（null=不指定走网关默认），仅 opencode 网关 /responses 生效
  context_window?: number | null  // 模型上下文窗口（token，null=未知）— 由供应商目录自动匹配 
  enabled: boolean
  vlm_resize_max_dim?: number | null  // VLM 图片压缩长边像素（ollama/llama 默认 1024，null=自动）
  created_at?: string
  updated_at?: string
}

/**
 * 探针配置
 */
export interface ProbeConfig {
  id?: number | string
  name: string
  url: string
  engine_type?: string
  description?: string
  models_path?: string | null
  custom_nodes_path?: string | null
  is_active: boolean
  is_default?: boolean
  auto_discover?: boolean
  priority?: number
  max_concurrent_tasks?: number
  status?: string
  gpu_status?: string
  comfyui_status?: string
  host_reachable?: boolean
  queue_depth?: number
  last_heartbeat?: string
  gpu_info?: {
    name: string
    vram_total: number
    vram_used: number
    temperature: number
  }
  created_at?: string
  updated_at?: string
}

/**
 * 主题配置
 */
export interface ThemeConfig {
  mode: 'light' | 'dark' | 'auto'
  primary_color: string
  accent_color: string
  font_size: 'small' | 'medium' | 'large'
  compact_mode: boolean
  animations_enabled: boolean
}

/**
 * 安全配置
 */
export interface SecurityConfig {
  enable_auth: boolean
  session_timeout: number
  max_login_attempts: number
  ip_whitelist: string[]
  enable_audit_log: boolean
  enable_2fa: boolean
}

/**
 * 系统配置
 */
export interface SystemConfig {
  app_mode: 'desktop' | 'server'
  output_dir: string
  max_history_items: number
  auto_cleanup_days: number
  enable_telemetry: boolean
  log_level: 'debug' | 'info' | 'warning' | 'error'
}

/**
 * Tab 类型
 */
export type SettingsTab = 'llm' | 'vlm' | 'probes' | 'drawing' | 'other'

/**
 * 探针扫描结果
 */
export interface DiscoveredProbe {
  url: string
  name: string
  version: string
  status: 'online' | 'offline'
  gpus: number
}

/**
 * 表单验证错误
 */
export interface ValidationError {
  field: string
  message: string
}
