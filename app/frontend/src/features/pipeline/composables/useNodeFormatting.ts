/**
 * 节点格式化工具函数
 * 负责：值格式化、类型推断、颜色计算
 */

import { getPortColor } from '../datatypes.generated'

interface Port {
  name: string
  type: string
  portType?: string
  enum?: any[]
  format?: string
}

// 获取端口颜色
export function portColor(type: string | undefined): string {
  return getPortColor(type || 'any')
}

// 获取端口类型简写
export function shortType(type: string | undefined): string {
  return (type || 'any').toUpperCase()
}

// 获取端口的有效类型
export function portTypeOf(port: Port): string {
  if (Array.isArray(port.enum) && port.enum.length) return 'select'
  return port.portType ?? port.type ?? 'any'
}

// 格式化参数值显示
export function formatValue(
  v: any,
  type: string,
  format?: string,
  paramName?: string,
  comfyuiInstances?: any[]
): string {
  if (v === undefined || v === null || v === '') return '—'

  // 特殊处理 comfyui_instance_id：显示实例名称而不是 ID
  if (paramName === 'comfyui_instance_id' && v && comfyuiInstances) {
    const instanceId = String(v)
    const instance = comfyuiInstances.find(inst => String(inst.id) === instanceId)
    if (instance) {
      const statusSuffix = instance.comfyui_status !== 'online' ? ' [离线]' : ''
      return `${instance.name}${statusSuffix}`
    }
    return String(v)
  }

  if (format === 'image_upload') {
    if (typeof v === 'object' && v?.name) return `[IMG] ${v.name}`
    if (typeof v === 'string') {
      const tail = v.split(/[\\/]/).pop() || v
      return `[IMG] ${tail.length > 18 ? tail.slice(0, 16) + '…' : tail}`
    }
    return '[IMG] image'
  }

  if (type === 'boolean') return v ? 'true' : 'false'

  if (typeof v === 'object') {
    // 🔧 热路径保护：image 对象（含 path/url/dataUrl）一律走 name 摘要，避免 stringify 大字段
    const obj = v as any
    if (typeof obj.path === 'string' || typeof obj.url === 'string' || typeof obj.dataUrl === 'string') {
      const name = obj.name || obj.path || obj.url
      return name ? `[IMG] ${String(name).split(/[\\/]/).pop()}` : '[IMG] image'
    }
    try {
      const s = JSON.stringify(v)
      return s.length > 120 ? s.slice(0, 118) + '…' : s
    } catch {
      return String(v)
    }
  }

  const s = String(v)
  // 🔧 热路径保护：data:image base64 不展开
  if (s.startsWith('data:image/')) return '[IMG] image'
  return s.length > 22 ? s.slice(0, 20) + '…' : s
}

// 判断是否是图片源
export function isImageSrc(v: any): boolean {
  if (typeof v !== 'string') return false
  // 检查是否是 data URL
  if (v.startsWith('data:image/')) return true
  // 检查是否是 http/https URL
  if (/^https?:\/\//i.test(v)) return true
  // 检查是否是 file:// URL
  if (v.startsWith('file://')) return true
  // 检查是否是 Windows 绝对路径 (C:\... 或 C:/...)
  if (/^[a-z]:[\\\/]/i.test(v)) return true
  // 检查是否以图片扩展名结尾
  if (/\.(png|jpg|jpeg|webp|gif|bmp|svg)$/i.test(v)) return true
  return false
}

// 获取结果文本
export function resultText(r: Record<string, any> | undefined): string {
  if (!r) return ''
  if (typeof r.text === 'string') return r.text
  try {
    return JSON.stringify(r, null, 2)
  } catch {
    return String(r)
  }
}

// 获取结果图片
export function resultImage(r: Record<string, any> | undefined): string {
  if (!r) return ''
  const p = r.image_path
  if (!p) return ''

  // 处理对象类型（含 url / dataUrl）
  if (typeof p === 'object') {
    if (typeof p.url === 'string') return p.url
    if (typeof p.dataUrl === 'string') return p.dataUrl
  }

  // 处理字符串类型
  if (typeof p === 'string') {
    if (p.startsWith('data:image/')) return p
    if (isImageSrc(p)) return p
  }

  return ''
}

/**
 * 从端口/参数值提取可渲染的图片信息
 * 优先级：url > dataUrl > path/string（无 src）
 *
 * 与 NodeParamForm.vue 中原 imageValue() 行为一致，提取为共享逻辑。
 */
export function imageValue(v: any): { src?: string; name?: string; size?: number } {
  if (!v) return {}

  if (typeof v === 'string') {
    if (v.startsWith('data:image/')) return { src: v, name: 'image' }
    if (/^https?:\/\//.test(v)) {
      const name = v.split(/[\\/]/).pop() || 'image'
      return { src: v, name }
    }
    if (v.startsWith('/')) {
      const name = v.split(/[\\/]/).pop() || 'image'
      return { src: v, name }
    }
    const name = v.split(/[\\/]/).pop() || v
    return { name }
  }

  if (typeof v === 'object') {
    const obj = v as any
    if (typeof obj.url === 'string') return { src: obj.url, name: obj.name, size: obj.size }
    if (typeof obj.dataUrl === 'string') return { src: obj.dataUrl, name: obj.name, size: obj.size }
    if (typeof obj.path === 'string' || typeof obj.name === 'string') {
      return { name: obj.name || (obj.path?.split(/[\\/]/).pop()), size: obj.size }
    }
  }

  return {}
}

/**
 * 判断一个端口/参数是不是图片类型（用于决定要不要走缩略图渲染）
 *
 * 三个判断维度：
 * - portType 是 image_path / image
 * - format 是 image_upload
 * - 值本身明显是图片（dataURL / 含 dataUrl/url 字段的对象）
 */
export function isImagePort(opts: {
  portType?: string
  format?: string
  value?: any
}): boolean {
  const { portType, format, value } = opts

  if (portType === 'image_path' || portType === 'image' || portType === 'mask') return true
  if (format === 'image_upload') return true

  if (typeof value === 'string' && value.startsWith('data:image/')) return true
  if (value && typeof value === 'object') {
    if (typeof value.dataUrl === 'string') return true
    if (typeof value.url === 'string' && /\.(png|jpe?g|gif|webp|bmp)(\?|$)/i.test(value.url)) return true
    if (typeof value.type === 'string' && value.type.startsWith('image/')) return true
  }
  return false
}
