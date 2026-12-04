// frontend/src/core/types/error.ts

export interface ErrorAction {
    label: string
    icon?: string
    variant?: 'primary' | 'secondary' | 'danger'
    handler: () => void | Promise<void>
}

export interface FormattedError {
    phenomenon: string      // 🔴 现象
    reason: string          // 📋 原因
    actions: ErrorAction[]  // 💡 建议行动
    raw?: any              // 原始错误对象
}

export const ErrorCode = {
    // 显存相关
    VRAM_OOM: 'VRAM_OOM',
    VRAM_PREDICT_FAIL: 'VRAM_PREDICT_FAIL',

    // 环境相关
    MODEL_MISSING: 'MODEL_MISSING',
    PLUGIN_MISSING: 'PLUGIN_MISSING',
    NODE_MISSING: 'NODE_MISSING',

    // 探针相关
    PROBE_OFFLINE: 'PROBE_OFFLINE',
    PROBE_TIMEOUT: 'PROBE_TIMEOUT',
    PROBE_BUSY: 'PROBE_BUSY',

    // 任务相关
    TASK_FAILED: 'TASK_FAILED',
    TASK_CANCELLED: 'TASK_CANCELLED',

    // 网络相关
    NETWORK_ERROR: 'NETWORK_ERROR',
    API_ERROR: 'API_ERROR',

    // 通用
    UNKNOWN: 'UNKNOWN'
} as const

export type ErrorCode = typeof ErrorCode[keyof typeof ErrorCode]

export interface ApiError {
    code: ErrorCode
    message: string
    details?: Record<string, any>
}