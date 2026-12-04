/**
 * 统一参数 Widget 解析器
 *
 * 所有参数类型→UI控件的映射均通过此函数，单一入口。
 * 新增插件节点参数类型必须先在此注册，否则 fallback 为纯文本输入。
 */

export type WidgetType =
  | 'select'
  | 'boolean'
  | 'number'
  | 'slider'
  | 'textarea'
  | 'text'
  | 'image'
  | 'file'
  | 'image_array'
  | 'json'
  | 'instance'
  | 'lora'
  | 'artist_style'

/** resolveWidget 接受的参数最小接口 */
export interface ResolvableParam {
  name?: string
  type?: string
  format?: string
  portType?: string
  enum?: any[]
  minimum?: number
  maximum?: number
}

/**
 * 统一解析参数 → Widget 类型
 *
 * 优先级：
 *   1. 特殊 name 匹配 (comfyui_instance_id)
 *   2. 特殊 portType 匹配 (lora_selector, artist_style_selector)
 *   3. enum 非空 → select
 *   4. type 字符串映射
 *   5. fallback → text
 */
export function resolveWidget(p: ResolvableParam): WidgetType {
  // 特殊名称：ComfyUI 实例选择器
  if (p.name === 'comfyui_instance_id') return 'instance'

  // 特殊 portType
  if (p.portType === 'lora_selector') return 'lora'
  if (p.portType === 'artist_style_selector') return 'artist_style'

  // 有枚举选项 → 下拉框
  if (Array.isArray(p.enum) && p.enum.length > 0) return 'select'

  const t = (p.type || '').toLowerCase()
  const fmt = (p.format || '').toLowerCase()

  switch (t) {
    case 'number':
    case 'integer':
    case 'int':
    case 'float':
      return fmt === 'slider' ? 'slider' : 'number'

    case 'boolean':
    case 'bool':
      return 'boolean'

    case 'string':
    case 'text':
      if (fmt === 'image_upload' || p.portType === 'image' || p.portType === 'image_path' || p.portType === 'mask') return 'image'
      if (fmt === 'file_upload' || p.portType === 'file') return 'file'
      if (fmt === 'textarea' || fmt === 'multiline') return 'textarea'
      return 'text'

    case 'image_upload':
      return 'image'

    case 'image_array':
      return 'image_array'

    case 'object':
    case 'array':
    case 'json':
      return 'json'

    default:
      return 'text'
  }
}
