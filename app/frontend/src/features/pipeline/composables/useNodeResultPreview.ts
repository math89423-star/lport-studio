import { ref, computed, type Ref } from 'vue'
import { isImageSrc } from './useNodeFormatting'

function getImageSrc(result: any): string {
  if (!result) return ''
  const ip = result.image_path
  if (ip) {
    if (typeof ip === 'object') {
      if (typeof ip.url === 'string') return ip.url
      if (typeof ip.dataUrl === 'string') return ip.dataUrl
    }
    if (typeof ip === 'string' && isImageSrc(ip)) return ip
  }
  if (typeof result.url === 'string' && isImageSrc(result.url)) return result.url
  const d = result.data
  if (d) {
    if (typeof d === 'string' && isImageSrc(d)) return d
    if (typeof d === 'object') {
      if (typeof d.image_path === 'string' && isImageSrc(d.image_path)) return d.image_path
      if (d.image_path && typeof d.image_path === 'object' && typeof d.image_path.url === 'string') return d.image_path.url
      if (typeof d.url === 'string' && isImageSrc(d.url)) return d.url
    }
  }
  if (typeof result === 'string' && isImageSrc(result)) return result
  return ''
}

function getResultText(result: any): string {
  if (!result) return ''
  if (typeof result === 'string') return result
  // 检查常见的文本输出字段名
  // prompt → Translator 节点, text → 通用文本输出
  // narrative_text → intent_divergence 意图创作节点
  // visual_blueprint → intent_blueprint IR 结构化节点
  if (typeof result.narrative_text === 'string') return result.narrative_text
  if (typeof result.prompt === 'string') return result.prompt
  if (typeof result.text === 'string') return result.text
  if (typeof result.visual_blueprint === 'object') return JSON.stringify(result.visual_blueprint, null, 2)
  if (result.data && typeof result.data === 'string') return result.data
  try { return JSON.stringify(result, null, 2) } catch { return '' }
}

export function useNodeResultPreview(result: Ref<Record<string, any> | undefined>) {
  const resultExpanded = ref(true)
  const previewWidth = ref(240)
  const previewHeight = ref(180)
  const isResizing = ref(false)
  const imageError = ref(false)
  let resizeStartX = 0
  let resizeStartY = 0
  let resizeStartW = 0
  let resizeStartH = 0

  const hasResult = computed(() => {
    const r = result.value
    if (!r) return false
    if (typeof r === 'object' && Object.keys(r).length === 0) return false
    return true
  })

  const resultDisplay = computed(() => {
    const r = result.value
    if (!r) return { type: 'none' as const }
    const src = getImageSrc(r)
    if (src) return { type: 'image' as const, src }
    const text = getResultText(r)
    if (text) return { type: 'text' as const, text }
    return { type: 'none' as const }
  })

  function toggleResultExpand() {
    resultExpanded.value = !resultExpanded.value
    imageError.value = false
  }

  function startResize(e: MouseEvent) {
    isResizing.value = true
    resizeStartX = e.clientX
    resizeStartY = e.clientY
    resizeStartW = previewWidth.value
    resizeStartH = previewHeight.value
    document.addEventListener('mousemove', onResizeMove)
    document.addEventListener('mouseup', stopResize)
  }

  function onResizeMove(e: MouseEvent) {
    if (!isResizing.value) return
    previewWidth.value = Math.max(120, Math.min(480, resizeStartW + e.clientX - resizeStartX))
    previewHeight.value = Math.max(80, Math.min(400, resizeStartH + e.clientY - resizeStartY))
  }

  function stopResize() {
    isResizing.value = false
    document.removeEventListener('mousemove', onResizeMove)
    document.removeEventListener('mouseup', stopResize)
  }

  function onImageError() {
    imageError.value = true
  }

  return {
    hasResult,
    resultDisplay,
    resultExpanded,
    previewWidth,
    previewHeight,
    imageError,
    toggleResultExpand,
    startResize,
    stopResize,
    onImageError,
  }
}
