// frontend/src/core/utils/errorHandler.ts

import type { FormattedError, ApiError, ErrorAction } from '@/core/types/error'
import { ErrorCode } from '@/core/types/error'
import { useRouter } from 'vue-router'
import { useComputeStore } from '@/stores/computeStore'

export function formatError(error: any): FormattedError {
    // 如果是已格式化的错误，直接返回
    if (error.phenomenon && error.reason && error.actions) {
        return error as FormattedError
    }

    // 解析 API 错误
    const apiError = parseApiError(error)

    switch (apiError.code) {
        case ErrorCode.VRAM_OOM:
            return formatVRAMError(apiError)

        case ErrorCode.MODEL_MISSING:
            return formatModelMissingError(apiError)

        case ErrorCode.PLUGIN_MISSING:
            return formatPluginMissingError(apiError)

        case ErrorCode.PROBE_OFFLINE:
            return formatProbeOfflineError(apiError)

        case ErrorCode.PROBE_TIMEOUT:
            return formatProbeTimeoutError(apiError)

        case ErrorCode.NETWORK_ERROR:
            return formatNetworkError(apiError)

        case ErrorCode.API_ERROR:
            return formatApiError(apiError)

        default:
            return formatUnknownError(apiError)
    }
}

// 解析 API 错误
function parseApiError(error: any): ApiError {
    // Axios 错误
    if (error.response) {
        const data = error.response.data
        return {
            code: data.code || ErrorCode.API_ERROR,
            message: data.message || error.message,
            details: data.details || {}
        }
    }

    // 网络错误
    if (error.request) {
        return {
            code: ErrorCode.NETWORK_ERROR,
            message: '网络连接失败',
            details: {}
        }
    }

    // 自定义错误
    if (error.code) {
        return error as ApiError
    }

    // 未知错误
    return {
        code: ErrorCode.UNKNOWN,
        message: error.message || '未知错误',
        details: {}
    }
}

// 显存不足错误
function formatVRAMError(error: ApiError): FormattedError {
    const { probe, required, available } = error.details || {}

    return {
        phenomenon: '生成失败',
        reason: `探针 ${probe} 显存不足（需要 ${required}GB，可用 ${available}GB）`,
        actions: [
            {
                label: '降低分辨率至 768x768',
                icon: 'TrendingDown',
                variant: 'primary',
                handler: async () => {
                    // 这里需要访问当前表单状态，通过事件总线实现
                    window.dispatchEvent(new CustomEvent('auto-reduce-resolution', {
                        detail: { width: 768, height: 768 }
                    }))
                }
            },
            {
                label: '切换到其他 GPU',
                icon: 'RefreshCw',
                variant: 'secondary',
                handler: async () => {
                    const clusterStore = {} as any
                    const availableProbes = clusterStore.probes.filter((p: any) =>
                        p.status === 'online' && p.vram.available > required
                    )

                    if (availableProbes.length > 0) {
                        window.dispatchEvent(new CustomEvent('switch-probe', {
                            detail: { probeId: availableProbes[0].id }
                        }))
                    }
                }
            },
            {
                label: '查看优化建议',
                icon: 'Lightbulb',
                variant: 'secondary',
                handler: async () => {
                    const router = useRouter()
                    router.push('/telemetry')
                }
            }
        ],
        raw: error
    }
}

// 模型缺失错误
function formatModelMissingError(error: ApiError): FormattedError {
    const { model, type } = error.details || {}

    return {
        phenomenon: '模型缺失',
        reason: `缺少${type === 'checkpoint' ? '基础模型' : type}：${model}`,
        actions: [
            {
                label: '查看下载地址',
                icon: '🔗',
                variant: 'primary',
                handler: async () => {
                    // 打开模型搜索页面
                    window.open(`https://civitai.com/search/models?query=${encodeURIComponent(model)}`, '_blank')
                }
            },
            {
                label: '查看替代方案',
                icon: 'Search',
                variant: 'secondary',
                handler: async () => {
                    window.dispatchEvent(new CustomEvent('show-model-alternatives', {
                        detail: { model, type }
                    }))
                }
            },
            {
                label: '跳过并继续',
                icon: 'SkipForward',
                variant: 'danger',
                handler: async () => {
                    // 关闭错误对话框
                    window.dispatchEvent(new CustomEvent('close-error-dialog'))
                }
            }
        ],
        raw: error
    }
}

// 插件缺失错误
function formatPluginMissingError(error: ApiError): FormattedError {
    const { plugins } = error.details || {}
    const pluginList = Array.isArray(plugins) ? plugins : [plugins]

    return {
        phenomenon: '自定义节点缺失',
        reason: `缺少 ${pluginList.length} 个自定义节点：${pluginList.slice(0, 3).join(', ')}${pluginList.length > 3 ?
            '...' : ''}`,
        actions: [
            {
                label: '一键自动安装',
                icon: '⚡',
                variant: 'primary',
                handler: async () => {
                    window.dispatchEvent(new CustomEvent('auto-install-plugins', {
                        detail: { plugins: pluginList }
                    }))
                }
            },
            {
                label: '查看安装指南',
                icon: 'BookOpen',
                variant: 'secondary',
                handler: async () => {
                    window.dispatchEvent(new CustomEvent('show-plugin-guide', {
                        detail: { plugins: pluginList }
                    }))
                }
            }
        ],
        raw: error
    }
}

// 探针离线错误
function formatProbeOfflineError(error: ApiError): FormattedError {
    const { probe } = error.details || {}

    return {
        phenomenon: '探针连接失败',
        reason: `探针 ${probe} 已离线或无法访问`,
        actions: [
            {
                label: '切换到自动调度',
                icon: 'Target',
                variant: 'primary',
                handler: async () => {
                    window.dispatchEvent(new CustomEvent('switch-probe', {
                        detail: { probeId: 'auto' }
                    }))
                }
            },
            {
                label: '查看探针状态',
                icon: 'BarChart',
                variant: 'secondary',
                handler: async () => {
                    const router = useRouter()
                    router.push('/telemetry')
                }
            },
            {
                label: '重试连接',
                icon: 'RefreshCw',
                variant: 'secondary',
                handler: async () => {
                    const clusterStore = {} as any
                    await clusterStore.pingProbe(probe)
                }
            }
        ],
        raw: error
    }
}

// 探针超时错误
function formatProbeTimeoutError(error: ApiError): FormattedError {
    const { probe, timeout } = error.details || {}

    return {
        phenomenon: '任务执行超时',
        reason: `探针 ${probe} 在 ${timeout}s 内未响应`,
        actions: [
            {
                label: '重新提交任务',
                icon: 'RefreshCw',
                variant: 'primary',
                handler: async () => {
                    window.dispatchEvent(new CustomEvent('retry-task'))
                }
            },
            {
                label: '检查探针健康状态',
                icon: 'HeartPulse',
                variant: 'secondary',
                handler: async () => {
                    const router = useRouter()
                    router.push(`/telemetry?probe=${probe}`)
                }
            }
        ],
        raw: error
    }
}

// 网络错误
function formatNetworkError(error: ApiError): FormattedError {
    return {
        phenomenon: '网络连接失败',
        reason: '无法连接到服务器，请检查网络连接',
        actions: [
            {
                label: '重试',
                icon: 'RefreshCw',
                variant: 'primary',
                handler: async () => {
                    window.location.reload()
                }
            },
            {
                label: '检查服务状态',
                icon: 'Search',
                variant: 'secondary',
                handler: async () => {
                    window.open('/api/health', '_blank')
                }
            }
        ],
        raw: error
    }
}

// API 错误
function formatApiError(error: ApiError): FormattedError {
    return {
        phenomenon: '服务器错误',
        reason: error.message || '服务器处理请求时发生错误',
        actions: [
            {
                label: '重试',
                icon: 'RefreshCw',
                variant: 'primary',
                handler: async () => {
                    window.dispatchEvent(new CustomEvent('retry-last-action'))
                }
            },
            {
                label: '查看详情',
                icon: 'Clipboard',
                variant: 'secondary',
                handler: async () => {
                    console.error('API Error Details:', error)
                    alert(JSON.stringify(error.details, null, 2))
                }
            }
        ],
        raw: error
    }
}

// 未知错误
function formatUnknownError(error: ApiError): FormattedError {
    return {
        phenomenon: '操作失败',
        reason: error.message || '发生了未知错误',
        actions: [
            {
                label: '重试',
                icon: 'RefreshCw',
                variant: 'primary',
                handler: async () => {
                    window.location.reload()
                }
            },
            {
                label: '查看控制台',
                icon: 'Bug',
                variant: 'secondary',
                handler: async () => {
                    console.error('Unknown Error:', error)
                }
            }
        ],
        raw: error
    }
}

// 全局错误处理器
export function setupGlobalErrorHandler() {
    // 捕获未处理的 Promise 错误
    window.addEventListener('unhandledrejection', (event) => {
        console.error('Unhandled Promise Rejection:', event.reason)
        const formatted = formatError(event.reason)
        showErrorDialog(formatted)
        event.preventDefault()
    })

    // 捕获全局错误
    window.addEventListener('error', (event) => {
        console.error('Global Error:', event.error)
        const formatted = formatError(event.error)
        showErrorDialog(formatted)
        event.preventDefault()
    })
}

// 显示错误对话框（通过事件总线）
function showErrorDialog(error: FormattedError) {
    window.dispatchEvent(new CustomEvent('show-error-dialog', {
        detail: error
    }))
}