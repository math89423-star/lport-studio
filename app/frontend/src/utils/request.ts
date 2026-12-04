// src/utils/request.ts
/**
 * 统一的 HTTP 请求工具
 * 提供请求拦截、错误处理、日志记录等功能
 */

export const API_BASE = import.meta.env.VITE_API_BASE || ''

interface RequestOptions extends RequestInit {
  timeout?: number
  skipErrorHandler?: boolean
}

interface ApiResponse<T = any> {
  message?: string
  success?: boolean
  data?: T
  error?: string
}

class RequestError extends Error {
  status: number
  response?: Response

  constructor(message: string, status: number, response?: Response) {
    super(message)
    this.name = 'RequestError'
    this.status = status
    this.response = response
  }
}

/**
 * 统一的请求函数
 */
export async function request<T = any>(
  url: string,
  options: RequestOptions = {}
): Promise<T> {
  const {
    timeout = 30000,
    skipErrorHandler = false,
    headers = {},
    ...restOptions
  } = options

  // 构建完整 URL
  const fullUrl = url.startsWith('http') ? url : `${API_BASE}${url}`

  // 合并请求头
  const mergedHeaders: Record<string, string> = {
    'Content-Type': 'application/json',
    ...(headers as Record<string, string>)
  }

  // 添加认证 token（如果存在）
  const token = localStorage.getItem('auth_token')
  if (token) {
    mergedHeaders['Authorization'] = `Bearer ${token}`
  }

  // 创建 AbortController 用于超时控制
  const controller = new AbortController()
  const timeoutId = setTimeout(() => controller.abort(), timeout)

  try {
    // 请求前日志
    if (import.meta.env.DEV) {
      console.log(`[Request] ${options.method || 'GET'} ${fullUrl}`, {
        headers: mergedHeaders,
        body: options.body
      })
    }

    // 发起请求
    const response = await fetch(fullUrl, {
      ...restOptions,
      headers: mergedHeaders,
      signal: controller.signal
    })

    clearTimeout(timeoutId)

    // 响应日志
    if (import.meta.env.DEV) {
      console.log(`[Response] ${response.status} ${fullUrl}`)
    }

    // 处理非 2xx 响应
    if (!response.ok) {
      let errorMessage = `请求失败: ${response.status} ${response.statusText}`

      try {
        const errorData: ApiResponse = await response.json()
        errorMessage = errorData.error || errorData.message || errorMessage
      } catch {
        // 无法解析错误响应体
      }

      const error = new RequestError(errorMessage, response.status, response)

      if (!skipErrorHandler) {
        handleRequestError(error)
      }

      throw error
    }

    // 解析响应 (返回原始 JSON，不自动 unwrap data.data，保持与 fetch→res.json() 完全兼容)
    const contentType = response.headers.get('content-type')
    if (contentType?.includes('application/json')) {
      return response.json() as Promise<T>
    }

    return response as any
  } catch (error) {
    clearTimeout(timeoutId)

    if (error instanceof RequestError) {
      throw error
    }

    // 处理网络错误或超时
    if (error instanceof Error) {
      if (error.name === 'AbortError') {
        const timeoutError = new RequestError('请求超时', 408)
        if (!skipErrorHandler) {
          handleRequestError(timeoutError)
        }
        throw timeoutError
      }

      const networkError = new RequestError(
        `网络错误: ${error.message}`,
        0
      )
      if (!skipErrorHandler) {
        handleRequestError(networkError)
      }
      throw networkError
    }

    throw error
  }
}

/**
 * 统一错误处理
 */
function handleRequestError(error: RequestError) {
  console.error('[Request Error]', error)

  // 根据状态码进行不同处理
  switch (error.status) {
    case 401:
      // 未授权，清除 token 并跳转登录
      localStorage.removeItem('auth_token')
      break
    case 403:
      console.warn('无权限访问')
      break
    case 404:
      console.warn('请求的资源不存在')
      break
    case 408:
      console.warn('请求超时，请稍后重试')
      break
    case 500:
    case 502:
    case 503:
    case 504:
      console.error('服务器错误，请稍后重试')
      break
    default:
      console.error(error.message)
  }
}

/**
 * GET 请求
 */
export function get<T = any>(url: string, options?: RequestOptions): Promise<T> {
  return request<T>(url, { ...options, method: 'GET' })
}

/**
 * POST 请求
 */
export function post<T = any>(
  url: string,
  data?: any,
  options?: RequestOptions
): Promise<T> {
  return request<T>(url, {
    ...options,
    method: 'POST',
    body: data ? JSON.stringify(data) : undefined
  })
}

/**
 * PUT 请求
 */
export function put<T = any>(
  url: string,
  data?: any,
  options?: RequestOptions
): Promise<T> {
  return request<T>(url, {
    ...options,
    method: 'PUT',
    body: data ? JSON.stringify(data) : undefined
  })
}

/**
 * DELETE 请求
 */
export function del<T = any>(url: string, options?: RequestOptions): Promise<T> {
  return request<T>(url, { ...options, method: 'DELETE' })
}

/**
 * PATCH 请求
 */
export function patch<T = any>(
  url: string,
  data?: any,
  options?: RequestOptions
): Promise<T> {
  return request<T>(url, {
    ...options,
    method: 'PATCH',
    body: data ? JSON.stringify(data) : undefined
  })
}

export default {
  request,
  get,
  post,
  put,
  delete: del,
  patch
}
