// frontend/src/features/creative/constants/copilot.ts
/**
 * AI 副驾模块常量配置
 */

export const COPILOT_CONFIG = {
  // 会话标题最大长度（用于自动生成标题）
  SESSION_TITLE_MAX_LENGTH: 50,

  // 图片缓存过期时间（天）
  IMAGE_CACHE_EXPIRY_DAYS: 7,

  // Loading 阶段时间阈值（秒）
  LOADING_STAGE_THRESHOLDS: {
    // 创作意图生成的 loading 阶段
    INTENT: [
      { time: 0, text: '正在分析创作意图...' },
      { time: 5, text: '正在扩展八维创作要素...' },
      { time: 15, text: '正在生成全景叙事与结构化数据...' },
      { time: 30, text: '正在发散创作方案变体...' },
      { time: 50, text: '正在精炼变体细节...' },
      { time: 80, text: '即将完成，请稍候...' },
      { time: 120, text: '处理时间较长，仍在生成中...' },
    ],
    // 普通聊天的 loading 阶段
    CHAT: [
      { time: 0, text: 'AI 正在组织回复...' },
      { time: 10, text: 'AI 正在思考中...' },
      { time: 30, text: '即将完成，请稍候...' },
      { time: 60, text: '处理时间较长，仍在生成中...' },
    ],
    // 提示词解析的 loading 阶段
    PARSE: [
      { time: 0, text: '正在解析为引擎提示词...' },
      { time: 5, text: '正在提取创作要素...' },
      { time: 15, text: '正在生成结构化数据...' },
      { time: 30, text: '即将完成，请稍候...' },
      { time: 60, text: '处理时间较长，仍在生成中...' },
    ],
  },

  // Loading 定时器间隔（毫秒）
  LOADING_TIMER_INTERVAL_MS: 1000,

  // 图片缓存过期时间（毫秒）
  IMAGE_CACHE_EXPIRY_MS: 7 * 24 * 60 * 60 * 1000,

  // localStorage 键名前缀
  STORAGE_PREFIX: {
    SESSION_IMAGES: 'lport_session_images_',
    SESSION_MESSAGES: 'copilot_session_messages',
    CURRENT_INTENT_ID: 'copilot_current_intent_id',
    SELECTED_VARIANT_INDEX: 'copilot_selected_variant_index',
  },
} as const

export const POLLING_CONFIG = {
  // 任务轮询最大尝试次数
  MAX_ATTEMPTS: 300,
  // 任务轮询重试间隔（毫秒）
  RETRY_INTERVAL_MS: 1000,
} as const

export const API_TIMEOUT = {
  // 创建意图超时（毫秒）- 三阶段管线：Expand+Ideation+变体Expand
  CREATE_INTENT: 180000,
  // 合成生成计划超时（毫秒）
  SYNTHESIZE: 60000,
  // 参数建议超时（毫秒）
  SUGGEST_PARAMS: 30000,
} as const
