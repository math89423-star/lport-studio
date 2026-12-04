// paletteTaxonomy.ts - Node palette taxonomy constants
import type { NodeDefinition } from '../types'
import { TYPE_COLORS } from '../datatypes.generated'

export interface DomainGroup {
  key: string
  name: string
  tags: string[]
  icon: string
  order: number
  children?: DomainGroup[]
}

export const PLUGIN_DOMAIN_GROUPS: DomainGroup[] = [
  {
    key: 'vb_pipeline', name: '视觉蓝图管线',
    tags: ['VB'], icon: 'Workflow', order: 0,
    children: [
      { key: 'vb_generation', name: '蓝图生成', tags: ['VB_生成'], icon: 'Eye', order: 1 },
      { key: 'vb_processing', name: '蓝图处理', tags: ['VB_处理'], icon: 'ShieldCheck', order: 2 },
      { key: 'vb_translation', name: '提示词生成', tags: ['VB_翻译'], icon: 'Languages', order: 3 },
      { key: 'vb_tag', name: '标签与组装', tags: ['VB_标签'], icon: 'Tags', order: 4 },
      { key: 'vb_anima', name: 'Anima 管线', tags: ['Anima'], icon: 'Cpu', order: 5 },
    ],
  },
  { key: 'story', name: '故事文本', tags: ['故事', '剧本', '分镜'], icon: 'BookOpen', order: 1 },
  { key: 'image_gen', name: '图像生成', tags: ['text2image', 'image_generation', '图像生成'], icon: 'ImagePlus', order: 2 },
  { key: 'image_edit', name: '图像编辑', tags: ['image_edit', 'inpaint', 'upscale', '图像编辑'], icon: 'ImageMinus', order: 3 },
  { key: 'text', name: '文本处理', tags: ['text', 'llm', 'chat', '文本处理'], icon: 'Type', order: 4 },
  { key: 'media', name: '媒体处理', tags: ['audio', 'video', '媒体'], icon: 'Film', order: 5 },
  { key: 'utility', name: '实用工具', tags: ['utility', 'tool', '工具'], icon: 'Wrench', order: 6 },
  { key: 'other', name: '其他', tags: [], icon: 'Box', order: 99 },
]

/** 将嵌套分组展平为单层数组（备用工具函数） */
export function flattenDomainGroups(groups: DomainGroup[]): DomainGroup[] {
  const result: DomainGroup[] = []
  for (const g of groups) {
    result.push({ key: g.key, name: g.name, tags: g.tags, icon: g.icon, order: g.order })
    if (g.children) {
      result.push(...flattenDomainGroups(g.children))
    }
  }
  return result
}

export const CLOUD_PROVIDER_META: Record<string, { name: string; icon: string; order: number }> = {
  gpt_image: { name: 'GPT-Image', icon: 'Sparkles', order: 1 },
  nano_banana: { name: 'Nano-Banana', icon: 'Banana', order: 2 },
  qwen: { name: '千问 (Qwen)', icon: 'MessageSquare', order: 3 },
  deepseek: { name: 'DeepSeek', icon: 'Search', order: 4 },
  flux: { name: 'Flux', icon: 'Zap', order: 5 },
  gemini: { name: 'Gemini', icon: 'Star', order: 6 },
}

/**
 * 获取节点的主数据类型（用于左侧色条）
 * 优先取第一个 output 的 portType；若无 output 取第一个 input；都没有 → 'any'
 */
export function getPrimaryDataType(node: NodeDefinition): string {
  // 优先从 manifest 读取
  if (node.manifest) {
    const firstOutput = node.manifest.outputs?.[0]
    if (firstOutput?.dataType) return firstOutput.dataType

    const firstInput = node.manifest.inputs?.[0]
    if (firstInput?.dataType) return firstInput.dataType
  }

  // fallback 到 schema
  const outputs = Object.values(node.outputSchema?.properties ?? {})
  const inputs = Object.values(node.inputSchema?.properties ?? {})
  const first = outputs[0] ?? inputs[0]
  return (first as any)?.portType || (first as any)?.type || 'any'
}

/**
 * 获取节点主数据类型的颜色
 */
export function getPrimaryTypeColor(node: NodeDefinition): string {
  const dataType = getPrimaryDataType(node)
  return TYPE_COLORS[dataType] || TYPE_COLORS['any']
}
