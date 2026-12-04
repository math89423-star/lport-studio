<script setup lang="ts">
import { ref, watch, onMounted, onUnmounted, computed, nextTick } from 'vue'

const props = withDefaults(defineProps<{
  sourceImage: string | null
  initialMask?: string | null
  brushSize?: number
  disabled?: boolean
}>(), {
  brushSize: 24,
  disabled: false,
})

const emit = defineEmits<{
  (e: 'update:maskBlob', blob: Blob | null): void
  (e: 'close'): void
}>()

// ── Drawing state ──
const mode = ref<'brush' | 'eraser'>('brush')
const currentBrushSize = ref(props.brushSize)
const brushHardness = ref(0.8)
const overlayOpacity = ref(0.45)
const canUndo = ref(false)
const canRedo = ref(false)
const hasMask = ref(false)
const sourceLoaded = ref(false)
const sourceError = ref(false)
const isDrawing = ref(false)
const cursorPos = ref<{ x: number; y: number } | null>(null)

// ── Zoom / Pan ──
const MIN_ZOOM = 0.125
const MAX_ZOOM = 32
const zoom = ref(1)        // 1 = fit to container
const panX = ref(0)        // working coords of left edge of viewport
const panY = ref(0)        // working coords of top edge of viewport
const isPanning = ref(false)
const panStartScreen = ref({ x: 0, y: 0 })
const panStartPan = ref({ x: 0, y: 0 })

// ── Canvas refs ──
const canvasRef = ref<HTMLCanvasElement | null>(null)
const containerRef = ref<HTMLDivElement | null>(null)

// ── Resolution tracking ──
const naturalWidth = ref(0)
const naturalHeight = ref(0)

// Display canvas size (fit to container)
const displayWidth = ref(512)
const displayHeight = ref(512)

// Offscreen canvases
let maskCanvas: HTMLCanvasElement | null = null
let maskCtx: CanvasRenderingContext2D | null = null
let sourceImg: HTMLImageElement | null = null
let displayCtx: CanvasRenderingContext2D | null = null

// ── Stroke history ──
interface BrushStroke {
  points: { x: number; y: number }[]
  brushSize: number
  brushHardness: number
  mode: 'brush' | 'eraser'
}

const strokeHistory = ref<BrushStroke[]>([])
const historyIndex = ref(-1)
const MAX_HISTORY = 50
let dirty = false
let rafId: number | null = null

// ── Viewport helpers ──
const viewW = computed(() => workingWidth.value / zoom.value)
const viewH = computed(() => workingHeight.value / zoom.value)

// working resolution = natural resolution (no cap)
const workingWidth = computed(() => naturalWidth.value || 512)
const workingHeight = computed(() => naturalHeight.value || 512)

const zoomLabel = computed(() => {
  if (Math.abs(zoom.value - 1) < 0.005) return 'Fit'
  return Math.round(zoom.value * 100) + '%'
})

const cursorStyle = computed(() => {
  if (!cursorPos.value || isDrawing.value || isPanning.value) return { display: 'none' }
  const pixelRatio = workingWidth.value / zoom.value / displayWidth.value
  const sz = pixelRatio > 0 ? currentBrushSize.value / pixelRatio : 1
  return {
    left: `${cursorPos.value.x - sz / 2}px`,
    top: `${cursorPos.value.y - sz / 2}px`,
    width: `${sz}px`,
    height: `${sz}px`,
  }
})

// ── Source image loading ──
async function loadSourceImage() {
  if (!props.sourceImage) return
  sourceLoaded.value = false
  sourceError.value = false

  const img = new Image()
  img.crossOrigin = 'anonymous'
  try {
    await new Promise<void>((resolve, reject) => {
      img.onload = () => resolve()
      img.onerror = () => reject(new Error('image load failed'))
      img.src = props.sourceImage!
    })

    sourceImg = img
    naturalWidth.value = img.naturalWidth
    naturalHeight.value = img.naturalHeight

    sourceLoaded.value = true
    await nextTick()
    initCanvas()
  } catch {
    sourceError.value = true
    // Still allow blind drawing with default 512x512
    naturalWidth.value = 512
    naturalHeight.value = 512
    await nextTick()
    initCanvas()
  }
}

// ── Canvas initialization ──
function initCanvas() {
  const canvas = canvasRef.value
  if (!canvas) return

  displayCtx = canvas.getContext('2d')!
  computeDisplaySize()

  // Offscreen mask canvas at full resolution
  maskCanvas = document.createElement('canvas')
  maskCanvas.width = workingWidth.value
  maskCanvas.height = workingHeight.value
  maskCtx = maskCanvas.getContext('2d')!

  // Initialize to black (no mask)
  maskCtx.fillStyle = '#000000'
  maskCtx.fillRect(0, 0, maskCanvas.width, maskCanvas.height)

  // Reset viewport to fit
  zoom.value = 1
  panX.value = 0
  panY.value = 0

  if (props.initialMask) {
    loadInitialMask()
  } else {
    resetHistory()
    render()
  }
}

function computeDisplaySize() {
  const container = containerRef.value
  if (!container) return
  const maxW = container.clientWidth - 16
  const maxH = container.clientHeight - 16
  const ratio = workingHeight.value / workingWidth.value
  displayWidth.value = Math.min(maxW, 1400)
  displayHeight.value = Math.round(displayWidth.value * ratio)
  // If too tall, constrain by height
  if (displayHeight.value > maxH && maxH > 100) {
    displayHeight.value = maxH
    displayWidth.value = Math.round(displayHeight.value / ratio)
  }
}

async function loadInitialMask() {
  if (!props.initialMask || !maskCtx || !maskCanvas) return
  const img = new Image()
  img.crossOrigin = 'anonymous'
  try {
    await new Promise<void>((resolve, reject) => {
      img.onload = () => resolve()
      img.onerror = () => reject(new Error('mask load failed'))
      img.src = props.initialMask!
    })
    maskCtx.clearRect(0, 0, maskCanvas.width, maskCanvas.height)
    maskCtx.drawImage(img, 0, 0, maskCanvas.width, maskCanvas.height)
    hasMask.value = true
    resetHistory()
    render()
  } catch {
    // Start fresh
  }
}

function resetHistory() {
  strokeHistory.value = []
  historyIndex.value = -1
  canUndo.value = false
  canRedo.value = false
}

// ── Coordinate transforms ──
function screenToWorking(sx: number, sy: number): { x: number; y: number } {
  return {
    x: panX.value + (sx / displayWidth.value) * viewW.value,
    y: panY.value + (sy / displayHeight.value) * viewH.value,
  }
}

function clampPan() {
  const vw = viewW.value
  const vh = viewH.value
  const margin = 0.25 // allow 25% overscroll
  panX.value = Math.max(-vw * margin, Math.min(workingWidth.value - vw * (1 - margin), panX.value))
  panY.value = Math.max(-vh * margin, Math.min(workingHeight.value - vh * (1 - margin), panY.value))
}

// ── Zoom ──
function zoomToPoint(factor: number, sx: number, sy: number) {
  const oldZoom = zoom.value
  const newZoom = Math.max(MIN_ZOOM, Math.min(MAX_ZOOM, oldZoom * factor))
  if (Math.abs(newZoom - oldZoom) < 0.001) return

  // Keep the working point under the cursor fixed
  const wp = screenToWorking(sx, sy)
  zoom.value = newZoom
  // After zoom change, viewW/viewH are recomputed via computed
  const newVw = workingWidth.value / newZoom
  const newVh = workingHeight.value / newZoom
  panX.value = wp.x - (sx / displayWidth.value) * newVw
  panY.value = wp.y - (sy / displayHeight.value) * newVh
  clampPan()
  render()
}

function zoomIn() {
  const cx = displayWidth.value / 2
  const cy = displayHeight.value / 2
  zoomToPoint(1.25, cx, cy)
}

function zoomOut() {
  const cx = displayWidth.value / 2
  const cy = displayHeight.value / 2
  zoomToPoint(0.8, cx, cy)
}

function zoomReset() {
  zoom.value = 1
  panX.value = 0
  panY.value = 0
  render()
}

// ── Rendering ──
function scheduleRender() {
  dirty = true
  if (!rafId) {
    rafId = requestAnimationFrame(() => {
      rafId = null
      if (dirty) render()
    })
  }
}

function render() {
  dirty = false
  const canvas = canvasRef.value
  if (!canvas || !displayCtx) return

  canvas.width = displayWidth.value
  canvas.height = displayHeight.value

  displayCtx.clearRect(0, 0, canvas.width, canvas.height)

  // Layer 0: Source image at full opacity
  if (sourceImg && sourceLoaded.value) {
    displayCtx.globalAlpha = 1
    displayCtx.drawImage(
      sourceImg,
      panX.value, panY.value, viewW.value, viewH.value,
      0, 0, canvas.width, canvas.height,
    )
  } else {
    drawCheckerboard(displayCtx, canvas.width, canvas.height)
  }

  // Layer 2: White mask overlay — GPU-composited, no per-pixel CPU scan
  if (maskCanvas && hasMask.value) {
    displayCtx.globalAlpha = 1

    // Step 1: Extract viewport region from full-res mask → display resolution
    const tempCanvas = document.createElement('canvas')
    tempCanvas.width = canvas.width
    tempCanvas.height = canvas.height
    const tctx = tempCanvas.getContext('2d')!

    tctx.drawImage(
      maskCanvas,
      panX.value, panY.value, viewW.value, viewH.value,
      0, 0, canvas.width, canvas.height,
    )

    // Step 2: Render mask as white overlay on source image
    //   mask=white (255) → white overlay at configured opacity
    //   mask=black (0)   → transparent (no overlay)
    tctx.globalCompositeOperation = 'source-atop'
    tctx.fillStyle = `rgba(255, 255, 255, ${overlayOpacity.value})`
    tctx.fillRect(0, 0, tempCanvas.width, tempCanvas.height)

    displayCtx.drawImage(tempCanvas, 0, 0)
  }
}

function drawCheckerboard(ctx: CanvasRenderingContext2D, w: number, h: number) {
  const size = 16
  for (let y = 0; y < h; y += size) {
    for (let x = 0; x < w; x += size) {
      ctx.fillStyle = ((Math.floor(x / size) + Math.floor(y / size)) % 2 === 0) ? '#333' : '#222'
      ctx.fillRect(x, y, size, size)
    }
  }
}

// ── Brush texture cache (pre-computed radial gradients, no per-pixel CPU work) ──
const brushTextureCache = new Map<string, HTMLCanvasElement>()

function getBrushTexture(size: number, hardness: number): HTMLCanvasElement {
  const key = `${size.toFixed(1)}_${hardness.toFixed(2)}`
  const cached = brushTextureCache.get(key)
  if (cached) return cached

  const radius = size / 2
  const dim = Math.ceil(size) + 4
  const cx = dim / 2
  const cy = dim / 2

  const canvas = document.createElement('canvas')
  canvas.width = dim
  canvas.height = dim
  const ctx = canvas.getContext('2d')!

  const gradient = ctx.createRadialGradient(cx, cy, radius * hardness, cx, cy, radius)
  gradient.addColorStop(0, 'rgba(255,255,255,1)')
  gradient.addColorStop(1, 'rgba(255,255,255,0)')
  ctx.fillStyle = gradient
  ctx.fillRect(0, 0, dim, dim)

  brushTextureCache.set(key, canvas)
  return canvas
}

// ── Drawing logic (GPU-composited — no getImageData, no per-pixel CPU loop) ──
function drawDot(cx: number, cy: number, size: number, hardness: number, drawMode: 'brush' | 'eraser') {
  if (!maskCtx || !maskCanvas) return

  const brush = getBrushTexture(size, hardness)
  const offset = brush.width / 2
  const dx = cx - offset
  const dy = cy - offset

  // Clamp to canvas bounds (avoids IndexSizeError from out-of-bounds draw)
  if (dx + brush.width < 0 || dy + brush.height < 0 || dx > maskCanvas.width || dy > maskCanvas.height) return

  maskCtx.save()
  try {
    if (drawMode === 'brush') {
      maskCtx.globalCompositeOperation = 'source-over'
    } else {
      maskCtx.globalCompositeOperation = 'destination-out'
    }
    maskCtx.drawImage(brush, dx, dy)
  } finally {
    maskCtx.restore()
  }
}

// ── Mouse event handlers ──
function onMouseDown(e: MouseEvent) {
  if (e.button === 1) {
    e.preventDefault()
    isPanning.value = true
    panStartScreen.value = { x: e.clientX, y: e.clientY }
    panStartPan.value = { x: panX.value, y: panY.value }
    return
  }

  if (props.disabled || e.button !== 0) return
  const coords = screenToWorking(e.offsetX, e.offsetY)
  if (!coords) return

  isDrawing.value = true

  const stroke: BrushStroke = {
    points: [{ x: coords.x, y: coords.y }],
    brushSize: currentBrushSize.value,
    brushHardness: brushHardness.value,
    mode: mode.value,
  }

  if (historyIndex.value < strokeHistory.value.length - 1) {
    strokeHistory.value = strokeHistory.value.slice(0, historyIndex.value + 1)
  }
  if (strokeHistory.value.length >= MAX_HISTORY) {
    strokeHistory.value.shift()
  }

  strokeHistory.value.push(stroke)
  historyIndex.value = strokeHistory.value.length - 1

  drawDot(coords.x, coords.y, stroke.brushSize, stroke.brushHardness, stroke.mode)
  hasMask.value = true
  scheduleRender()
}

function onMouseMove(e: MouseEvent) {
  if (isPanning.value) {
    const dx = e.clientX - panStartScreen.value.x
    const dy = e.clientY - panStartScreen.value.y
    const scaleX = viewW.value / displayWidth.value
    const scaleY = viewH.value / displayHeight.value
    panX.value = panStartPan.value.x - dx * scaleX
    panY.value = panStartPan.value.y - dy * scaleY
    clampPan()
    render()
    return
  }

  cursorPos.value = { x: e.offsetX, y: e.offsetY }

  if (!isDrawing.value) return
  const coords = screenToWorking(e.offsetX, e.offsetY)
  if (!coords) return

  const stroke = strokeHistory.value[historyIndex.value]
  if (!stroke) return

  stroke.points.push({ x: coords.x, y: coords.y })
  drawDot(coords.x, coords.y, stroke.brushSize, stroke.brushHardness, stroke.mode)
  scheduleRender()
}

function onMouseUp(e: MouseEvent) {
  if (e.button === 1) {
    isPanning.value = false
    return
  }
  if (!isDrawing.value) return
  isDrawing.value = false
  canUndo.value = historyIndex.value >= 0
  canRedo.value = false
  checkMaskEmpty()
}

function onMouseLeave() {
  cursorPos.value = null
  if (isDrawing.value) {
    isDrawing.value = false
    canUndo.value = historyIndex.value >= 0
    canRedo.value = false
    checkMaskEmpty()
  }
  if (isPanning.value) {
    isPanning.value = false
  }
}

// ── Optimized mask checks ──
function checkMaskEmpty() {
  if (!maskCtx || !maskCanvas) return
  const w = maskCanvas.width
  const h = maskCanvas.height
  // Sample every N pixels to keep constant time regardless of resolution
  const step = Math.max(1, Math.floor(Math.min(w, h) / 120))
  const data = maskCtx.getImageData(0, 0, w, h)
  let hasContent = false
  for (let y = 0; y < h && !hasContent; y += step) {
    for (let x = 0; x < w && !hasContent; x += step) {
      const idx = (y * w + x) * 4
      if (data.data[idx] > 10) hasContent = true
    }
  }
  hasMask.value = hasContent
}

// ── Undo / Redo ──
function undo() {
  if (historyIndex.value < 0 || !maskCtx || !maskCanvas) return
  historyIndex.value--
  replayStrokes()
}

function redo() {
  if (historyIndex.value >= strokeHistory.value.length - 1 || !maskCtx || !maskCanvas) return
  historyIndex.value++
  replayStrokes()
}

function replayStrokes() {
  if (!maskCtx || !maskCanvas) return
  maskCtx.fillStyle = '#000000'
  maskCtx.fillRect(0, 0, maskCanvas.width, maskCanvas.height)

  for (let i = 0; i <= historyIndex.value; i++) {
    const stroke = strokeHistory.value[i]
    for (const pt of stroke.points) {
      drawDot(pt.x, pt.y, stroke.brushSize, stroke.brushHardness, stroke.mode)
    }
  }

  canUndo.value = historyIndex.value >= 0
  canRedo.value = historyIndex.value < strokeHistory.value.length - 1
  checkMaskEmpty()
  render()
}

// ── Export (direct, working = natural → no scaling needed) ──
async function exportMaskBlobAsync(): Promise<Blob | null> {
  if (!maskCanvas || !hasMask.value) return null
  return new Promise(resolve => {
    maskCanvas!.toBlob(b => resolve(b), 'image/png')
  })
}

// ── Clear all ──
function clearAll() {
  if (!maskCtx || !maskCanvas) return
  maskCtx.fillStyle = '#000000'
  maskCtx.fillRect(0, 0, maskCanvas.width, maskCanvas.height)
  resetHistory()
  hasMask.value = false
  render()
}

// ── Invert mask (JS pixel scan — runs infrequently, correctness > speed) ──
function invertMask() {
  if (!maskCtx || !maskCanvas) return
  const w = maskCanvas.width
  const h = maskCanvas.height
  const data = maskCtx.getImageData(0, 0, w, h)
  const pixels = data.data
  for (let i = 0; i < pixels.length; i += 4) {
    const inv = 255 - pixels[i]
    pixels[i] = inv
    pixels[i + 1] = inv
    pixels[i + 2] = inv
  }
  maskCtx.putImageData(data, 0, 0)
  checkMaskEmpty()
  render()
}

// ── Keyboard shortcuts ──
function onKeyDown(e: KeyboardEvent) {
  if (props.disabled) return

  // Ctrl+Z / Ctrl+Shift+Z / Ctrl+Y
  if (e.ctrlKey && e.key === 'z') {
    e.preventDefault()
    e.shiftKey ? redo() : undo()
    return
  }
  if (e.ctrlKey && e.key === 'y') {
    e.preventDefault()
    redo()
    return
  }

  // Ctrl+= / Ctrl+- for zoom
  if (e.ctrlKey && (e.key === '=' || e.key === '+')) {
    e.preventDefault()
    zoomIn()
    return
  }
  if (e.ctrlKey && e.key === '-') {
    e.preventDefault()
    zoomOut()
    return
  }
  if (e.ctrlKey && e.key === '0') {
    e.preventDefault()
    zoomReset()
    return
  }

  switch (e.key.toLowerCase()) {
    case 'b':
      e.preventDefault()
      mode.value = 'brush'
      break
    case 'e':
      e.preventDefault()
      mode.value = 'eraser'
      break
    case '[':
      e.preventDefault()
      currentBrushSize.value = Math.max(2, currentBrushSize.value - 5)
      break
    case ']':
      e.preventDefault()
      currentBrushSize.value = Math.min(200, currentBrushSize.value + 5)
      break
    case 'delete':
      if (!isDrawing.value) {
        e.preventDefault()
        clearAll()
      }
      break
  }
}

function onWheel(e: WheelEvent) {
  if (props.disabled) return
  e.preventDefault()

  if (e.ctrlKey) {
    const factor = e.deltaY > 0 ? 0.9 : 1.111
    zoomToPoint(factor, e.offsetX, e.offsetY)
  } else {
    const delta = e.deltaY > 0 ? -2 : 2
    currentBrushSize.value = Math.max(2, Math.min(200, currentBrushSize.value + delta))
  }
}

// ── Public API ──
async function getMaskBlob(): Promise<Blob | null> {
  return exportMaskBlobAsync()
}

defineExpose({ getMaskBlob })

// ── Lifecycle ──
watch(() => props.sourceImage, () => {
  if (props.sourceImage) loadSourceImage()
}, { immediate: true })

watch(() => props.initialMask, (val) => {
  if (val && maskCtx) loadInitialMask()
})

let resizeObserver: ResizeObserver | null = null

onMounted(() => {
  window.addEventListener('keydown', onKeyDown)

  resizeObserver = new ResizeObserver(() => {
    if (!canvasRef.value) return
    computeDisplaySize()
    const canvas = canvasRef.value
    canvas.width = displayWidth.value
    canvas.height = displayHeight.value
    // Keep same center point on resize
    clampPan()
    render()
  })
  if (containerRef.value) resizeObserver.observe(containerRef.value)
})

onUnmounted(() => {
  window.removeEventListener('keydown', onKeyDown)
  if (rafId) cancelAnimationFrame(rafId)
  if (resizeObserver) resizeObserver.disconnect()
})
</script>

<template>
  <div class="mask-editor" :class="{ disabled }">
    <!-- Toolbar -->
    <div class="me-toolbar">
      <!-- Draw mode -->
      <div class="me-tool-group">
        <button class="me-tool-btn" :class="{ active: mode === 'brush' }" title="画笔 (B)" @click="mode = 'brush'">
          <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="m9.06 11.9 8.07-8.06a2.85 2.85 0 1 1 4.03 4.03l-8.06 8.08"/><path d="M14.5 14.5 6.31 20.14a3.1 3.1 0 0 1-4.52-4.52L9.5 9.5"/></svg>
        </button>
        <button class="me-tool-btn" :class="{ active: mode === 'eraser' }" title="橡皮 (E)" @click="mode = 'eraser'">
          <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="m7 21-4.3-4.3c-1-1-1-2.5 0-3.4l9.6-9.6c1-1 2.5-1 3.4 0l5.6 5.6c1 1 1 2.5 0 3.4L13 21"/><path d="M22 21H7"/></svg>
        </button>
      </div>

      <div class="me-tool-divider" />

      <!-- Undo / Redo -->
      <div class="me-tool-group">
        <button class="me-tool-btn" title="撤销 (Ctrl+Z)" :disabled="!canUndo" @click="undo">
          <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M9 14 4 9l5-5"/><path d="M4 9h10.5a5.5 5.5 0 0 1 5.5 5.5v0a5.5 5.5 0 0 1-5.5 5.5H11"/></svg>
        </button>
        <button class="me-tool-btn" title="重做 (Ctrl+Y)" :disabled="!canRedo" @click="redo">
          <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="m15 14 5-5-5-5"/><path d="M20 9H9.5A5.5 5.5 0 0 0 4 14.5v0A5.5 5.5 0 0 0 9.5 20H13"/></svg>
        </button>
      </div>

      <div class="me-tool-divider" />

      <!-- Brush size -->
      <div class="me-tool-group me-slider-group">
        <span class="me-tool-label">大小</span>
        <input
          type="range"
          class="me-slider"
          min="2"
          max="200"
          :value="currentBrushSize"
          @input="currentBrushSize = Number(($event.target as HTMLInputElement).value)"
        />
        <span class="me-tool-val">{{ currentBrushSize }}px</span>
      </div>

      <div class="me-tool-divider" />

      <!-- Hardness -->
      <div class="me-tool-group me-slider-group">
        <span class="me-tool-label">硬度</span>
        <input
          type="range"
          class="me-slider"
          min="0"
          max="100"
          :value="Math.round(brushHardness * 100)"
          @input="brushHardness = Number(($event.target as HTMLInputElement).value) / 100"
        />
        <span class="me-tool-val">{{ Math.round(brushHardness * 100) }}%</span>
      </div>

      <div class="me-tool-divider" />

      <!-- Clear / Invert -->
      <div class="me-tool-group">
        <button class="me-tool-btn" title="清除全部 (Delete)" @click="clearAll">
          <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M3 6h18"/><path d="M19 6v14c0 1-1 2-2 2H7c-1 0-2-1-2-2V6"/><path d="M8 6V4c0-1 1-2 2-2h4c1 0 2 1 2 2v2"/></svg>
        </button>
        <button class="me-tool-btn" title="反转遮罩" @click="invertMask">
          <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><rect x="2" y="2" width="20" height="20" rx="2"/><circle cx="12" cy="12" r="6"/></svg>
        </button>
      </div>

      <div class="me-tool-spacer" />

      <!-- Zoom controls -->
      <div class="me-tool-group">
        <button class="me-tool-btn" title="缩小 (Ctrl+-)" @click="zoomOut">
          <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="11" cy="11" r="8"/><path d="m21 21-4.3-4.3"/><path d="M8 11h6"/></svg>
        </button>
        <button class="me-tool-btn me-zoom-label" title="重置缩放 (Ctrl+0)" @click="zoomReset">
          {{ zoomLabel }}
        </button>
        <button class="me-tool-btn" title="放大 (Ctrl+=)" @click="zoomIn">
          <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="11" cy="11" r="8"/><path d="m21 21-4.3-4.3"/><path d="M11 8v6"/><path d="M8 11h6"/></svg>
        </button>
      </div>
    </div>

    <!-- Canvas area -->
    <div ref="containerRef" class="me-canvas-container">
      <div class="me-canvas-wrapper" :style="{ width: displayWidth + 'px', height: displayHeight + 'px' }">
        <canvas
          ref="canvasRef"
          :width="displayWidth"
          :height="displayHeight"
          class="me-canvas"
          :class="{ drawing: isDrawing, panning: isPanning }"
          @mousedown="onMouseDown"
          @mousemove="onMouseMove"
          @mouseup="onMouseUp"
          @mouseleave="onMouseLeave"
          @wheel="onWheel"
          @auxclick.prevent
          @contextmenu.prevent
        />

        <!-- Brush cursor overlay -->
        <div v-if="cursorPos && !isDrawing && !isPanning" class="me-cursor" :class="mode" :style="cursorStyle" />

        <!-- Loading / Error overlays -->
        <div v-if="!sourceLoaded && !sourceError && sourceImage" class="me-overlay">
          <span class="me-overlay-text">加载原图中...</span>
        </div>
        <div v-if="sourceError" class="me-overlay">
          <span class="me-overlay-text">原图加载失败，可继续绘制</span>
        </div>
        <div v-if="!sourceImage" class="me-overlay">
          <span class="me-overlay-text">无原图参照，可盲绘 mask</span>
        </div>
      </div>

      <!-- Zoom hint -->
      <div v-if="zoom !== 1" class="me-zoom-hint">
        {{ zoomLabel }} · 中键拖拽平移 · Ctrl+滚轮缩放
      </div>
    </div>
  </div>
</template>

<style scoped>
.mask-editor {
  display: flex;
  flex-direction: column;
  gap: 8px;
  user-select: none;
}

.mask-editor.disabled {
  opacity: 0.5;
  pointer-events: none;
}

/* ── Toolbar ── */
.me-toolbar {
  display: flex;
  align-items: center;
  gap: 4px;
  padding: 6px 8px;
  background: var(--color-surface-card);
  border: 1px solid var(--color-border-subtle);
  border-radius: 8px;
  flex-wrap: wrap;
}

.me-tool-group {
  display: flex;
  align-items: center;
  gap: 2px;
}

.me-tool-divider {
  width: 1px;
  height: 20px;
  background: var(--color-border-subtle);
  margin: 0 4px;
}

.me-tool-spacer {
  flex: 1;
}

.me-tool-btn {
  display: flex;
  align-items: center;
  justify-content: center;
  width: 30px;
  height: 28px;
  border: none;
  border-radius: 4px;
  background: transparent;
  color: var(--color-text-muted);
  cursor: pointer;
  transition: all 0.15s;
}

.me-tool-btn:hover:not(:disabled) {
  background: var(--color-interact-hover);
  color: var(--color-text-primary);
}

.me-tool-btn.active {
  background: var(--color-brand-primary-soft);
  color: var(--color-brand-primary);
}

.me-tool-btn:disabled {
  opacity: 0.3;
  cursor: not-allowed;
}

.me-zoom-label {
  width: auto;
  min-width: 42px;
  padding: 0 4px;
  font-size: 11px;
  font-family: 'JetBrains Mono', monospace;
  color: var(--color-text-muted);
}

.me-zoom-label:hover {
  color: var(--color-text-primary);
}

.me-slider-group {
  gap: 4px;
}

.me-tool-label {
  font-size: 10px;
  color: var(--color-text-muted);
  text-transform: uppercase;
  font-weight: 600;
  letter-spacing: 0.05em;
}

.me-slider {
  width: 64px;
  height: 3px;
  -webkit-appearance: none;
  appearance: none;
  background: var(--color-border-default);
  border-radius: 2px;
  outline: none;
}

.me-slider::-webkit-slider-thumb {
  -webkit-appearance: none;
  width: 12px;
  height: 12px;
  background: var(--color-brand-primary);
  border-radius: 50%;
  cursor: pointer;
}

.me-slider::-moz-range-thumb {
  width: 12px;
  height: 12px;
  background: var(--color-brand-primary);
  border-radius: 50%;
  cursor: pointer;
  border: none;
}

.me-tool-val {
  font-size: 10px;
  color: var(--color-text-muted);
  font-family: 'JetBrains Mono', monospace;
  min-width: 32px;
  text-align: right;
}

/* ── Canvas ── */
.me-canvas-container {
  display: flex;
  flex-direction: column;
  align-items: center;
  background: var(--color-surface-muted);
  border: 1px solid var(--color-border-subtle);
  border-radius: 8px;
  overflow: hidden;
  padding: 8px;
  min-height: 200px;
}

.me-canvas-wrapper {
  position: relative;
  overflow: hidden;
}

.me-canvas {
  display: block;
  cursor: none;
  border-radius: 4px;
}

.me-canvas.drawing {
  cursor: none;
}

.me-canvas.panning {
  cursor: grab;
}

/* ── Brush cursor ── */
.me-cursor {
  position: absolute;
  border-radius: 50%;
  pointer-events: none;
  z-index: 10;
}

.me-cursor.brush {
  border: 2px dashed var(--color-text-on-brand);
  box-shadow: var(--shadow-sm);
}

.me-cursor.eraser {
  border: 2px dashed var(--color-status-error);
  box-shadow: var(--shadow-sm);
  background: var(--color-status-error-soft);
}

/* ── Overlay ── */
.me-overlay {
  position: absolute;
  inset: 0;
  display: flex;
  align-items: center;
  justify-content: center;
  background: var(--color-surface-card);
  border-radius: 4px;
  z-index: 5;
}

.me-overlay-text {
  font-size: 12px;
  color: var(--color-text-muted);
}

/* ── Zoom hint ── */
.me-zoom-hint {
  margin-top: 6px;
  font-size: 10px;
  color: var(--color-text-quaternary);
  text-align: center;
  pointer-events: none;
}
</style>
