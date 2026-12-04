<!-- WorkflowTopologyOverlay.vue — 全屏工作流拓扑图（纯 SVG+DOM，不复用 VueFlow） -->
<script setup lang="ts">
import { ref, computed, watch, onMounted, onUnmounted, nextTick } from 'vue'
import axios from 'axios'
import * as LucideIcons from 'lucide-vue-next'
import { Maximize, Minus, Plus, X } from 'lucide-vue-next'
import { layoutNodes, getNodeColor, getNodeIcon } from '@/features/shared/flowchart/flow-computed'
import NodeParamForm from './NodeParamForm.vue'

const props = defineProps<{
  visible: boolean
  canvasNodeId: string
  canvasNodeData: Record<string, any> | null
  workflowTemplateId: string
}>()

const emit = defineEmits<{
  (e: 'update:visible', v: boolean): void
  (e: 'updateParam', nodeId: string, paramName: string, value: any): void
}>()

// ── 数据加载 ──
const apiWorkflow = ref<Record<string, any> | null>(null)
const loading = ref(false)
const error = ref('')

// ── 交互状态 ──
const selectedGraphNodeId = ref('')
const zoom = ref(1)
const panX = ref(0)
const panY = ref(0)
const isPanning = ref(false)
const panStart = ref({ x: 0, y: 0, px: 0, py: 0 })
const overlayRef = ref<HTMLElement | null>(null)

const NODE_W = 180
const NODE_H = 64

// ── 拓扑计算 ──
interface RenderedNode {
  id: string
  label: string
  classType: string
  icon: string
  color: string
  x: number
  y: number
}

interface RenderedEdge {
  id: string
  path: string
}

const positions = computed(() => {
  if (!apiWorkflow.value) return new Map<string, { x: number; y: number }>()
  return layoutNodes(apiWorkflow.value)
})

const renderedNodes = computed<RenderedNode[]>(() => {
  if (!apiWorkflow.value) return []
  const nodes: RenderedNode[] = []
  for (const [nid, ndata] of Object.entries(apiWorkflow.value)) {
    if (!ndata || typeof ndata !== 'object' || !(ndata as any).class_type) continue
    const pos = positions.value.get(nid) || { x: 0, y: 0 }
    const ct = (ndata as any).class_type as string
    nodes.push({
      id: nid,
      label: (ndata as any)._meta?.title || ct,
      classType: ct,
      icon: getNodeIcon(ct),
      color: getNodeColor(ct),
      x: pos.x,
      y: pos.y
    })
  }
  return nodes
})

const renderedEdges = computed<RenderedEdge[]>(() => {
  if (!apiWorkflow.value) return []
  const edges: RenderedEdge[] = []
  const posMap = positions.value

  for (const [tid, ndata] of Object.entries(apiWorkflow.value)) {
    if (!ndata || typeof ndata !== 'object' || !(ndata as any).inputs) continue
    const inputs = (ndata as any).inputs as Record<string, any>
    const tpos = posMap.get(tid)
    if (!tpos) continue

    for (const [, ival] of Object.entries(inputs)) {
      if (!Array.isArray(ival) || ival.length !== 2) continue
      const sid = String(ival[0])
      const spos = posMap.get(sid)
      if (!spos) continue

      const sx = spos.x + NODE_W
      const sy = spos.y + NODE_H / 2
      const tx = tpos.x
      const ty = tpos.y + NODE_H / 2
      const dx = Math.abs(tx - sx) * 0.5
      const path = `M${sx},${sy} C${sx + dx},${sy} ${tx - dx},${ty} ${tx},${ty}`

      edges.push({ id: `${sid}-${tid}-${edges.length}`, path })
    }
  }
  return edges
})

// ── 视口变换 ──
const worldBounds = computed(() => {
  const ns = renderedNodes.value
  if (!ns.length) return { minX: 0, minY: 0, maxX: 1000, maxY: 600, w: 1000, h: 600 }
  let minX = Infinity, minY = Infinity, maxX = -Infinity, maxY = -Infinity
  for (const n of ns) {
    if (n.x < minX) minX = n.x
    if (n.y < minY) minY = n.y
    if (n.x + NODE_W > maxX) maxX = n.x + NODE_W
    if (n.y + NODE_H > maxY) maxY = n.y + NODE_H
  }
  return { minX, minY, maxX, maxY, w: maxX - minX, h: maxY - minY }
})

const RIGHT_PANEL_W = 360

function fitView(padding = 80) {
  const el = overlayRef.value
  if (!el) return
  const vw = el.clientWidth - (selectedGraphNodeId.value ? RIGHT_PANEL_W : 0)
  const vh = el.clientHeight - 48 // minus toolbar
  const b = worldBounds.value
  const scaleX = (vw - padding * 2) / (b.w || 1)
  const scaleY = (vh - padding * 2) / (b.h || 1)
  zoom.value = Math.min(scaleX, scaleY, 1.5)
  panX.value = (vw - b.w * zoom.value) / 2 - b.minX * zoom.value
  panY.value = (vh - b.h * zoom.value) / 2 - b.minY * zoom.value
}

// ── 交互 ──
function onMouseDown(e: MouseEvent) {
  if ((e.target as HTMLElement).closest('.topo-node')) return // let node click through
  isPanning.value = true
  panStart.value = { x: e.clientX, y: e.clientY, px: panX.value, py: panY.value }
}

function onMouseMove(e: MouseEvent) {
  if (!isPanning.value) return
  panX.value = panStart.value.px + (e.clientX - panStart.value.x) / zoom.value
  panY.value = panStart.value.py + (e.clientY - panStart.value.y) / zoom.value
}

function onMouseUp() {
  isPanning.value = false
}

function onWheel(e: WheelEvent) {
  e.preventDefault()
  const el = overlayRef.value
  if (!el) return
  const rect = el.getBoundingClientRect()
  const mx = e.clientX - rect.left
  const my = e.clientY - rect.top
  const factor = e.deltaY < 0 ? 1.1 : 0.9
  const newZoom = Math.max(0.1, Math.min(3, zoom.value * factor))
  // zoom toward cursor
  panX.value = mx / newZoom - (mx / zoom.value - panX.value)
  panY.value = my / newZoom - (my / zoom.value - panY.value)
  zoom.value = newZoom
}

function selectNode(nodeId: string) {
  selectedGraphNodeId.value = selectedGraphNodeId.value === nodeId ? '' : nodeId
  // 面板宽度变化后重新适配视图
  nextTick(() => fitView())
}

// ── 数据加载 ──
watch(() => props.visible, async (v) => {
  if (!v) {
    apiWorkflow.value = null
    selectedGraphNodeId.value = ''
    return
  }
  if (!props.workflowTemplateId) {
    error.value = '缺少工作流模板 ID'
    return
  }
  loading.value = true
  error.value = ''
  try {
    const res = await axios.get(`/api/templates/${props.workflowTemplateId}`)
    apiWorkflow.value = res.data.data?.api_workflow ?? null
    if (!apiWorkflow.value) { error.value = '工作流数据为空'; return }
    await new Promise(r => requestAnimationFrame(r))
    fitView()
  } catch (e: any) {
    error.value = e?.response?.data?.error || e?.message || '加载失败'
  } finally {
    loading.value = false
  }
})

// ── 键盘 ──
function onKeyDown(e: KeyboardEvent) {
  if (e.key === 'Escape') { emit('update:visible', false); return }
  if (e.key === '0') { fitView(); return }
  if (e.key === '=' || e.key === '+') { zoom.value = Math.min(3, zoom.value * 1.2); return }
  if (e.key === '-') { zoom.value = Math.max(0.1, zoom.value * 0.8); return }
}

onMounted(() => window.addEventListener('keydown', onKeyDown))
onUnmounted(() => window.removeEventListener('keydown', onKeyDown))

// ── 参数卡片 ──
const nodeData = computed(() => props.canvasNodeData)
const nodeLabel = computed(() => nodeData.value?.label ?? '')

const filteredInputs = computed(() => {
  if (!selectedGraphNodeId.value || !nodeData.value) return []
  return (nodeData.value.inputs || []).filter((inp: any) => inp.nodeId === selectedGraphNodeId.value)
})

const currentParams = computed(() => {
  const params = nodeData.value?.params ?? {}
  const subset: Record<string, any> = {}
  for (const inp of filteredInputs.value) {
    subset[inp.name] = params[inp.name] ?? inp.default
  }
  return subset
})

const selectedNodeTitle = computed(() => {
  if (!selectedGraphNodeId.value || !apiWorkflow.value) return ''
  const n = apiWorkflow.value[selectedGraphNodeId.value]
  return n?._meta?.title || n?.class_type || ''
})

function handleParamChange(name: string, value: any) {
  emit('updateParam', props.canvasNodeId, name, value)
}

function isLucideIcon(name: string): boolean {
  return name in LucideIcons
}
function getLucideIcon(name: string) {
  return (LucideIcons as any)[name]
}
</script>

<template>
  <Teleport to="body">
    <Transition name="overlay-fade">
      <div
        v-if="visible"
        ref="overlayRef"
        class="topo-overlay"
        @wheel.prevent="onWheel"
        @mousedown="onMouseDown"
        @mousemove="onMouseMove"
        @mouseup="onMouseUp"
        @mouseleave="onMouseUp"
      >
        <!-- 顶栏 -->
        <div class="topo-toolbar">
          <div class="toolbar-left">
            <span class="toolbar-title">工作流结构</span>
            <span v-if="nodeLabel" class="toolbar-subtitle">— {{ nodeLabel }}</span>
          </div>
          <div class="toolbar-right">
            <div class="tb-btn" title="适配窗口 (0)" @click="() => fitView()"><Maximize :size="16" /></div>
            <span class="zoom-badge">{{ Math.round(zoom * 100) }}%</span>
            <div class="tb-btn" title="缩小 (-)" @click="zoom = Math.max(0.1, zoom * 0.8)"><Minus :size="16" /></div>
            <div class="tb-btn" title="放大 (+)" @click="zoom = Math.min(3, zoom * 1.2)"><Plus :size="16" /></div>
            <div class="tb-btn tb-close" title="关闭 (Esc)" @click="emit('update:visible', false)"><X :size="18" /></div>
          </div>
        </div>

        <!-- 内容区 -->
        <div v-if="loading" class="topo-status">加载中…</div>
        <div v-else-if="error" class="topo-status topo-error">{{ error }}</div>
        <div v-else class="topo-body">
          <!-- 左侧：拓扑图世界 -->
          <div class="topo-graph-area" :class="{ 'has-panel': selectedGraphNodeId }">
            <div
              class="topo-world"
              :style="{
                transform: `scale(${zoom}) translate(${panX}px, ${panY}px)`,
                transformOrigin: '0 0'
              }"
            >
              <svg
                class="topo-edges"
                :width="worldBounds.maxX + 200"
                :height="worldBounds.maxY + 200"
                :viewBox="`0 0 ${worldBounds.maxX + 200} ${worldBounds.maxY + 200}`"
              >
                <path
                  v-for="e in renderedEdges"
                  :key="e.id"
                  :d="e.path"
                  class="topo-edge"
                />
              </svg>
              <div
                v-for="n in renderedNodes"
                :key="n.id"
                class="topo-node"
                :class="{ selected: n.id === selectedGraphNodeId }"
                :style="{
                  left: n.x + 'px',
                  top: n.y + 'px',
                  width: NODE_W + 'px',
                  minHeight: NODE_H + 'px',
                  borderColor: n.color
                }"
                @click.stop="selectNode(n.id)"
              >
                <span class="node-icon">
                  <component v-if="isLucideIcon(n.icon)" :is="getLucideIcon(n.icon)" :size="20" />
                  <span v-else>{{ n.icon }}</span>
                </span>
                <span class="node-title-text">{{ n.label }}</span>
                <span class="node-id-text">#{{ n.id }}</span>
              </div>
            </div>
          </div>

          <!-- 右侧参数面板 -->
          <Transition name="param-slide">
            <div v-if="selectedGraphNodeId" class="topo-param-panel" @wheel.stop @mousedown.stop>
              <div class="param-panel-header">
                <span>{{ selectedNodeTitle }}</span>
                <span class="param-node-id">#{{ selectedGraphNodeId }}</span>
                <button class="param-close-btn" @click="selectedGraphNodeId = ''"><X :size="14" /></button>
              </div>
              <div class="param-panel-body">
                <NodeParamForm
                  v-if="filteredInputs.length > 0"
                  :inputs="filteredInputs"
                  :model-value="currentParams"
                  compact
                  @change="handleParamChange"
                />
                <div v-else class="param-empty">该节点无暴露参数</div>
              </div>
            </div>
          </Transition>
        </div>
      </div>
    </Transition>
  </Teleport>
</template>

<style scoped>
/* ── 覆盖层 ── */
.topo-overlay {
  position: fixed;
  inset: 0;
  z-index: 2000;
  background: var(--color-bg-canvas);
  overflow: hidden;
  user-select: none;
}

/* ── 顶栏 ── */
.topo-toolbar {
  position: absolute;
  top: 0;
  left: 0;
  right: 0;
  height: 48px;
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 0 16px;
  background: var(--color-surface-elevated);
  border-bottom: 1px solid var(--color-border-subtle);
  z-index: 10;
  backdrop-filter: blur(12px);
}

.toolbar-left {
  display: flex;
  align-items: center;
  gap: 6px;
  overflow: hidden;
}

.toolbar-title {
  font-size: 15px;
  font-weight: 700;
  color: var(--color-text-heading);
}

.toolbar-subtitle {
  font-size: 13px;
  color: var(--color-text-muted);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.toolbar-right {
  display: flex;
  align-items: center;
  gap: 6px;
}

.tb-btn {
  width: 32px;
  height: 32px;
  border: 1px solid var(--color-border-default);
  background: var(--color-bg-input);
  color: var(--color-text-secondary);
  border-radius: 6px;
  font-size: 16px;
  cursor: pointer;
  display: flex;
  align-items: center;
  justify-content: center;
  transition: all 0.15s;
}
.tb-btn:hover {
  background: var(--color-interact-hover);
  border-color: var(--color-border-strong);
}

.tb-close {
  font-size: 18px;
  font-weight: 600;
}

.zoom-badge {
  font-size: 12px;
  color: var(--color-text-muted);
  min-width: 44px;
  text-align: center;
  font-variant-numeric: tabular-nums;
}

/* ── 状态 ── */
.topo-status {
  position: absolute;
  inset: 0;
  display: flex;
  align-items: center;
  justify-content: center;
  color: var(--color-text-muted);
  font-size: 16px;
}

.topo-error {
  color: var(--color-status-error);
}

/* ── 内容区（左右分栏）── */
.topo-body {
  position: absolute;
  top: 48px;
  left: 0;
  right: 0;
  bottom: 0;
  display: flex;
  overflow: hidden;
}

/* ── 左侧：拓扑图区域 ── */
.topo-graph-area {
  flex: 1;
  position: relative;
  overflow: hidden;
}

.topo-world {
  position: absolute;
  inset: 0;
  will-change: transform;
  pointer-events: none;
}

.topo-edges {
  position: absolute;
  top: 0;
  left: 0;
  overflow: visible;
  pointer-events: none;
}

.topo-edge {
  fill: none;
  stroke: var(--color-brand-primary-soft);
  stroke-width: 2;
  transition: stroke 0.2s;
}

.topo-node {
  position: absolute;
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 10px 14px;
  background: var(--color-surface-card);
  border: 2px solid var(--color-border-card);
  border-radius: 10px;
  cursor: pointer;
  pointer-events: auto;
  transition: all 0.2s ease;
  box-shadow: var(--shadow-base);
}

.topo-node:hover {
  transform: translateY(-2px);
  box-shadow: var(--shadow-lg);
  border-color: var(--color-brand-primary) !important;
}

.topo-node.selected {
  border-color: var(--color-brand-primary) !important;
  box-shadow: var(--shadow-glow-primary), var(--shadow-md);
  transform: translateY(-2px);
}

.node-icon {
  font-size: 20px;
  flex-shrink: 0;
}

.node-title-text {
  font-size: 13px;
  font-weight: 600;
  color: var(--color-text-heading);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
  flex: 1;
}

.node-id-text {
  font-size: 10px;
  color: var(--color-text-muted);
  font-family: monospace;
  flex-shrink: 0;
}

/* ── 右侧参数面板 ── */
.topo-param-panel {
  width: 360px;
  flex-shrink: 0;
  background: var(--color-surface-card);
  border-left: 1px solid var(--color-border-subtle);
  backdrop-filter: blur(12px);
  display: flex;
  flex-direction: column;
  z-index: 10;
  box-shadow: var(--shadow-xl);
}

.param-panel-header {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 10px 16px;
  border-bottom: 1px solid var(--color-border-subtle);
  font-size: 14px;
  font-weight: 600;
  color: var(--color-text-heading);
}

.param-node-id {
  font-size: 11px;
  color: var(--color-text-muted);
  font-family: monospace;
}

.param-close-btn {
  margin-left: auto;
  background: none;
  border: 1px solid var(--color-border-default);
  color: var(--color-text-muted);
  width: 26px;
  height: 26px;
  border-radius: 4px;
  cursor: pointer;
  font-size: 13px;
  display: flex;
  align-items: center;
  justify-content: center;
}
.param-close-btn:hover {
  background: var(--color-interact-hover);
  color: var(--color-text-heading);
}

.param-panel-body {
  flex: 1;
  overflow-y: auto;
  padding: 4px 0;
}

.param-empty {
  padding: 24px 16px;
  color: var(--color-text-muted);
  text-align: center;
  font-size: 13px;
}

/* ── 过渡动画 ── */
.overlay-fade-enter-active {
  transition: opacity 0.3s cubic-bezier(0.16, 1, 0.3, 1);
}
.overlay-fade-leave-active {
  transition: opacity 0.2s cubic-bezier(0.16, 1, 0.3, 1);
}
.overlay-fade-enter-from,
.overlay-fade-leave-to {
  opacity: 0;
}

.param-slide-enter-active {
  transition: all 0.3s cubic-bezier(0.16, 1, 0.3, 1);
}
.param-slide-leave-active {
  transition: all 0.2s cubic-bezier(0.16, 1, 0.3, 1);
}
.param-slide-enter-from,
.param-slide-leave-to {
  transform: translateX(40px);
  opacity: 0;
}
</style>
