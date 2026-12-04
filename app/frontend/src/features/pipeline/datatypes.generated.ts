/**
 * DataType 定义 - 自动生成，请勿手动编辑
 * 
 * 生成命令: python scripts/generate_datatypes_ts.py
 * 生成时间: 2026-05-12T00:31:16.857852
 */

export type TransportMode = 'inline' | 'path' | 'base64' | 'url' | 'ref'

export type WidgetType =
  | 'text'
  | 'textarea'
  | 'number'
  | 'boolean'
  | 'select'
  | 'image_upload'
  | 'image_array'
  | 'file_upload'
  | 'json_editor'
  | 'instance_selector'

export interface DataType {
  name: string
  displayName: string
  jsonSchemaType: string
  portColor: string
  widget: WidgetType
  transport: TransportMode
  description: string
  category: 'primitive' | 'media' | 'structured' | 'system' | 'universal'
  jsonSchemaFormat?: string
}

export const DATATYPES: Record<string, DataType> = {
  'any': {
    name: 'any',
    displayName: '任意类型',
    jsonSchemaType: 'any',
    portColor: '#9ca3af',
    widget: 'json_editor',
    transport: 'inline',
    description: '任意类型（兜底，跨端口连接需显式标记 lossy）',
    category: 'universal',
  },
  'audio': {
    name: 'audio',
    displayName: '音频',
    jsonSchemaType: 'string',
    portColor: '#06b6d4',
    widget: 'file_upload',
    transport: 'path',
    description: '音频文件',
    category: 'media',
    jsonSchemaFormat: 'uri',
  },
  'boolean': {
    name: 'boolean',
    displayName: '布尔值',
    jsonSchemaType: 'boolean',
    portColor: '#8b5cf6',
    widget: 'boolean',
    transport: 'inline',
    description: '布尔值（true/false）',
    category: 'primitive',
  },
  'enum': {
    name: 'enum',
    displayName: '枚举',
    jsonSchemaType: 'string',
    portColor: '#f59e0b',
    widget: 'select',
    transport: 'inline',
    description: '枚举值（从预定义选项中选择）',
    category: 'primitive',
  },
  'file': {
    name: 'file',
    displayName: '文件',
    jsonSchemaType: 'string',
    portColor: '#6b7280',
    widget: 'file_upload',
    transport: 'path',
    description: '通用文件',
    category: 'media',
    jsonSchemaFormat: 'uri',
  },
  'float': {
    name: 'float',
    displayName: '浮点数',
    jsonSchemaType: 'number',
    portColor: '#3b82f6',
    widget: 'number',
    transport: 'inline',
    description: '浮点数',
    category: 'primitive',
  },
  'image': {
    name: 'image',
    displayName: '图像',
    jsonSchemaType: 'string',
    portColor: '#ec4899',
    widget: 'image_upload',
    transport: 'path',
    description: '单张图像（路径）',
    category: 'media',
    jsonSchemaFormat: 'uri',
  },
  'image_array': {
    name: 'image_array',
    displayName: '图像数组',
    jsonSchemaType: 'array',
    portColor: '#f472b6',
    widget: 'image_array',
    transport: 'path',
    description: '多张图像（路径数组）',
    category: 'media',
  },
  'image_path': {
    name: 'image_path',
    displayName: '图像路径',
    jsonSchemaType: 'string',
    portColor: '#ec4899',
    widget: 'image_upload',
    transport: 'path',
    description: '图像文件路径',
    category: 'media',
    jsonSchemaFormat: 'uri',
  },
  'instance': {
    name: 'instance',
    displayName: '实例',
    jsonSchemaType: 'string',
    portColor: '#f97316',
    widget: 'instance_selector',
    transport: 'inline',
    description: 'ComfyUI 实例选择器',
    category: 'system',
  },
  'int': {
    name: 'int',
    displayName: '整数',
    jsonSchemaType: 'integer',
    portColor: '#3b82f6',
    widget: 'number',
    transport: 'inline',
    description: '整数',
    category: 'primitive',
  },
  'json': {
    name: 'json',
    displayName: 'JSON',
    jsonSchemaType: 'object',
    portColor: '#f59e0b',
    widget: 'json_editor',
    transport: 'inline',
    description: 'JSON 对象',
    category: 'structured',
  },
  'mask': {
    name: 'mask',
    displayName: '遮罩',
    jsonSchemaType: 'string',
    portColor: '#a855f7',
    widget: 'image_upload',
    transport: 'path',
    description: '图像遮罩',
    category: 'structured',
  },
  'number': {
    name: 'number',
    displayName: '数字',
    jsonSchemaType: 'number',
    portColor: '#3b82f6',
    widget: 'number',
    transport: 'inline',
    description: '数字（整数或浮点数）',
    category: 'primitive',
  },
  'secret': {
    name: 'secret',
    displayName: '密钥',
    jsonSchemaType: 'string',
    portColor: '#dc2626',
    widget: 'text',
    transport: 'inline',
    description: '敏感信息（密钥、令牌等）',
    category: 'system',
    jsonSchemaFormat: 'password',
  },
  'task_ref': {
    name: 'task_ref',
    displayName: '任务引用',
    jsonSchemaType: 'string',
    portColor: '#ef4444',
    widget: 'text',
    transport: 'ref',
    description: '任务引用 ID',
    category: 'system',
  },
  'text': {
    name: 'text',
    displayName: '文本',
    jsonSchemaType: 'string',
    portColor: '#10b981',
    widget: 'text',
    transport: 'inline',
    description: '单行文本',
    category: 'primitive',
  },
  'textarea': {
    name: 'textarea',
    displayName: '多行文本',
    jsonSchemaType: 'string',
    portColor: '#10b981',
    widget: 'textarea',
    transport: 'inline',
    description: '多行文本',
    category: 'primitive',
  },
  'vector': {
    name: 'vector',
    displayName: '向量',
    jsonSchemaType: 'array',
    portColor: '#14b8a6',
    widget: 'json_editor',
    transport: 'inline',
    description: '数值向量',
    category: 'structured',
  },
  'video': {
    name: 'video',
    displayName: '视频',
    jsonSchemaType: 'string',
    portColor: '#8b5cf6',
    widget: 'file_upload',
    transport: 'path',
    description: '视频文件',
    category: 'media',
    jsonSchemaFormat: 'uri',
  },
}

/**
 * 端口类型颜色映射表
 * 用于替换 PipelineCustomNode.vue 中硬编码的 typeColors
 */
export const TYPE_COLORS: Record<string, string> = {
  'any': '#9ca3af',
  'audio': '#06b6d4',
  'boolean': '#8b5cf6',
  'enum': '#f59e0b',
  'file': '#6b7280',
  'float': '#3b82f6',
  'image': '#ec4899',
  'image_array': '#f472b6',
  'image_path': '#ec4899',
  'instance': '#f97316',
  'int': '#3b82f6',
  'json': '#f59e0b',
  'mask': '#a855f7',
  'number': '#3b82f6',
  'secret': '#dc2626',
  'task_ref': '#ef4444',
  'text': '#10b981',
  'textarea': '#10b981',
  'vector': '#14b8a6',
  'video': '#8b5cf6',
}

/**
 * 类型到 widget 的映射表
 */
export const TYPE_WIDGETS: Record<string, WidgetType> = {
  'any': 'json_editor',
  'audio': 'file_upload',
  'boolean': 'boolean',
  'enum': 'select',
  'file': 'file_upload',
  'float': 'number',
  'image': 'image_upload',
  'image_array': 'image_array',
  'image_path': 'image_upload',
  'instance': 'instance_selector',
  'int': 'number',
  'json': 'json_editor',
  'mask': 'image_upload',
  'number': 'number',
  'secret': 'text',
  'task_ref': 'text',
  'text': 'text',
  'textarea': 'textarea',
  'vector': 'json_editor',
  'video': 'file_upload',
}

/**
 * 类型别名映射（向后兼容）
 */
export const TYPE_ALIASES: Record<string, string> = {
  'str': 'text',
  'string': 'text',
  'integer': 'int',
  'slider': 'number',
  'bool': 'boolean',
  'select': 'enum',
  'image_upload': 'image',
}

/**
 * 获取数据类型定义
 */
export function getDataType(name: string): DataType | undefined {
  return DATATYPES[name]
}

/**
 * 解析类型别名
 */
export function resolveTypeAlias(typeName: string): string {
  return TYPE_ALIASES[typeName.toLowerCase()] || typeName.toLowerCase()
}

/**
 * 获取端口颜色
 */
export function getPortColor(typeName: string): string {
  const resolved = resolveTypeAlias(typeName)
  return TYPE_COLORS[resolved] || '#9ca3af' // 默认灰色
}
