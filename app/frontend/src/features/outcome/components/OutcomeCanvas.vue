<!-- features/outcome/components/OutcomeCanvas.vue — ComfyUI 风格的成果编排画布 -->
<template>
  <div
    ref="canvasRef"
    class="outcome-canvas"
    aria-label="成果编排节点画布"
    :aria-busy="building ? 'true' : 'false'"
  >
    <VueFlow
      id="outcome-flow"
      :nodes="flowNodes"
      :edges="flowEdges"
      :node-types="(nodeTypes as any)"
      :default-edge-options="defaultEdgeOptions"
      :nodes-connectable="false"
      :edges-updatable="false"
      :delete-key-code="null"
      :min-zoom="0.25"
      :max-zoom="1.8"
      :fit-view-on-init="false"
      @node-drag-stop="onNodeDragStop"
      @pane-click="emit('pane-click')"
    >
      <template #node-outcome="nodeProps">
        <OutcomeNodeCard
          v-bind="nodeProps"
          @preview="artifact => emit('preview', artifact)"
          @approve="emit('approve')"
          @repair="emit('repair')"
          @rerun="emit('rerun')"
          @select="nodeId => emit('select', nodeId)"
        />
      </template>
      <Background :gap="18" pattern-color="var(--color-border-primary)" />
      <Controls />
    </VueFlow>

    <div class="canvas-hint" aria-hidden="true">
      <span class="hint-dot"></span>
      拖动节点 · 滚轮缩放 · 点击节点查看契约与验收
    </div>
    <button class="canvas-fit" type="button" title="让所有节点回到视野" @click="fitCanvas">
      <Maximize2 :size="12" />
      适应视图
    </button>
  </div>
</template>

<script setup lang="ts">
import { nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { VueFlow, MarkerType, useVueFlow } from '@vue-flow/core'
import { Background } from '@vue-flow/background'
import { Controls } from '@vue-flow/controls'
import { Maximize2 } from 'lucide-vue-next'
import OutcomeNodeCard from './OutcomeNodeCard.vue'
import type {
  ArtifactRef,
  OutcomeException,
  OutcomeNode,
  OutcomePhase,
  OutcomePlan,
} from '../types'

import '@vue-flow/core/dist/style.css'
import '@vue-flow/core/dist/theme-default.css'
import '@vue-flow/controls/dist/style.css'

defineOptions({ name: 'OutcomeCanvas' })

const props = defineProps<{
  plan: OutcomePlan
  phase: OutcomePhase
  activeNodeId: string | null
  exception: OutcomeException | null
  selectedNodeId?: string | null
  building?: boolean
  revealCount?: number
}>()

const emit = defineEmits<{
  (e: 'preview', artifact: ArtifactRef): void
  (e: 'approve'): void
  (e: 'repair'): void
  (e: 'rerun'): void
  (e: 'select', nodeId: string): void
  (e: 'pane-click'): void
}>()

const canvasRef = ref<HTMLDivElement | null>(null)
const flowNodes = ref<any[]>([])
const flowEdges = ref<any[]>([])
const nodePositions = ref<Record<string, { x: number; y: number }>>({})
const canvasWidth = ref(1200)
let observer: ResizeObserver | null = null

const nodeTypes = { outcome: OutcomeNodeCard }
const defaultEdgeOptions = {
  type: 'smoothstep',
  animated: false,
  markerEnd: MarkerType.ArrowClosed,
}

const { setNodes, setEdges, fitView } = useVueFlow('outcome-flow')

function isNarrow() {
  return canvasWidth.value > 0 && canvasWidth.value < 760
}

function defaultPosition(index: number, total: number) {
  if (isNarrow()) {
    return { x: 10, y: 14 + index * 210 }
  }

  // 横向排列时按实际画布宽度把整条链居中，避免首节点贴边、末节点被裁。
  const nodeWidth = 292
  const gap = 42
  const groupWidth = total * nodeWidth + Math.max(0, total - 1) * gap
  const startX = Math.max(28, (canvasWidth.value - groupWidth) / 2)
  return { x: startX + index * (nodeWidth + gap), y: 38 }
}

function edgeColor(node: OutcomeNode): string {
  if (node.state === 'failed') return '#f87171'
  if (node.state === 'passed') return '#4ade80'
  if (node.state === 'running' || node.state === 'checking' || node.state === 'repairing') return '#2dd4bf'
  return 'rgba(148, 163, 184, 0.48)'
}

function rebuild() {
  const plan = props.plan
  if (!plan) return

  const revealTotal = Math.max(0, Math.min(props.revealCount ?? plan.nodes.length, plan.nodes.length))
  const visibleNodes = plan.nodes.slice(0, revealTotal)
  const nodes = visibleNodes.map((node, index) => ({
    id: node.id,
    type: 'outcome',
    position: nodePositions.value[node.id] ?? defaultPosition(index, plan.nodes.length),
    data: {
      node,
      phase: props.phase,
      active: node.id === props.activeNodeId,
      exception: props.exception,
      isFirst: index === 0,
      isLast: index === visibleNodes.length - 1,
      vertical: isNarrow(),
      entering: props.building === true && index === visibleNodes.length - 1,
    },
    draggable: true,
    connectable: false,
    selectable: true,
  }))

  const edges = visibleNodes.slice(0, -1).map((node, index) => {
    const next = visibleNodes[index + 1]
    const color = edgeColor(node)
    return {
      id: `edge-${node.id}-${next.id}`,
      source: node.id,
      target: next.id,
      type: 'smoothstep',
      animated: node.state === 'running' || node.state === 'checking' || node.state === 'repairing',
      style: { stroke: color, strokeWidth: 1.6 },
      markerEnd: { type: MarkerType.ArrowClosed, color, width: 16, height: 16 },
    }
  })

  setNodes(nodes)
  setEdges(edges)
}

function onNodeDragStop(event: any) {
  const node = event?.node
  if (!node?.id || !node.position) return
  nodePositions.value = {
    ...nodePositions.value,
    [node.id]: { x: node.position.x, y: node.position.y },
  }
}

function fitCanvas() {
  fitView({ padding: 0.18, duration: 320 })
}

function scheduleFit() {
  nextTick(() => {
    setTimeout(() => {
      if (props.building) return
      fitView({ padding: 0.18, duration: 320 })
    }, 80)
  })
}

watch(
  () => props.plan,
  () => rebuild(),
  { deep: true, immediate: true },
)

watch(
  () => props.plan.id,
  () => {
    nodePositions.value = {}
    rebuild()
    if (!props.building) scheduleFit()
  },
)

watch(
  () => props.revealCount,
  () => rebuild(),
)

watch(
  () => props.building,
  building => {
    rebuild()
    if (!building) scheduleFit()
  },
)

watch(
  () => props.activeNodeId,
  () => rebuild(),
)

watch(
  () => props.phase,
  () => rebuild(),
)

watch(
  () => props.exception,
  () => {
    rebuild()
    scheduleFit()
  },
  { deep: true },
)

onMounted(() => {
  observer = new ResizeObserver(entries => {
    const width = entries[0]?.contentRect.width ?? 0
    if (!width) return
    const wasNarrow = isNarrow()
    canvasWidth.value = width
    if (wasNarrow !== isNarrow() && !Object.keys(nodePositions.value).length) {
      rebuild()
      if (!props.building) scheduleFit()
    }
  })
  observer.observe(canvasRef.value as Element)

  const width = canvasRef.value?.clientWidth ?? 0
  if (width) canvasWidth.value = width
  rebuild()
  if (!props.building) scheduleFit()
})

onBeforeUnmount(() => {
  observer?.disconnect()
  observer = null
})
</script>

<style scoped>
.outcome-canvas {
  position: relative;
  width: 100%;
  height: 100%;
  min-height: 0;
  overflow: hidden;
  border: 1px solid var(--color-border-subtle);
  border-radius: 16px;
  background:
    radial-gradient(circle at 50% 42%, color-mix(in srgb, var(--color-primary-500) 5%, transparent), transparent 55%),
    var(--color-bg-panel);
  box-shadow: inset 0 0 80px rgba(0, 0, 0, 0.16);
}
.outcome-canvas :deep(.vue-flow) {
  width: 100%;
  height: 100%;
  background: transparent;
}
.outcome-canvas :deep(.vue-flow__node-outcome) {
  width: auto;
  padding: 0;
  border: 0;
  background: transparent;
  box-shadow: none;
}
.outcome-canvas :deep(.vue-flow__handle) {
  width: 10px;
  height: 10px;
  border: 0;
}
.outcome-canvas :deep(.vue-flow__edge-path) {
  stroke-linecap: round;
}
.outcome-canvas :deep(.vue-flow__controls) {
  bottom: 14px;
  left: 14px;
  overflow: hidden;
  border: 1px solid var(--color-border-subtle);
  border-radius: 7px;
  background: color-mix(in srgb, var(--color-bg-panel) 90%, transparent);
  box-shadow: var(--shadow-panel);
}
.outcome-canvas :deep(.vue-flow__controls-button) {
  width: 26px;
  height: 26px;
  border-bottom-color: var(--color-border-subtle);
  background: transparent;
  color: var(--color-text-tertiary);
}
.outcome-canvas :deep(.vue-flow__controls-button:hover) {
  background: var(--color-interact-hover);
}
.outcome-canvas :deep(.vue-flow__controls-button svg) {
  fill: currentColor;
}

.canvas-hint {
  position: absolute;
  top: 12px;
  left: 14px;
  z-index: 5;
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 4px 8px;
  border: 1px solid var(--color-border-subtle);
  border-radius: 999px;
  background: color-mix(in srgb, var(--color-bg-panel) 86%, transparent);
  color: var(--color-text-quaternary);
  font-size: 9px;
  pointer-events: none;
  backdrop-filter: blur(6px);
}
.hint-dot {
  width: 5px;
  height: 5px;
  border-radius: 50%;
  background: var(--color-primary-400);
}
.canvas-fit {
  position: absolute;
  top: 12px;
  right: 14px;
  z-index: 5;
  display: inline-flex;
  align-items: center;
  gap: 4px;
  padding: 4px 7px;
  border: 1px solid var(--color-border-subtle);
  border-radius: 6px;
  background: color-mix(in srgb, var(--color-bg-panel) 86%, transparent);
  color: var(--color-text-tertiary);
  font-size: 9px;
  backdrop-filter: blur(6px);
}
.canvas-fit:hover { border-color: var(--color-primary-border); color: var(--color-primary-300); }

@media (max-width: 720px) {
  .canvas-hint { display: none; }
  .canvas-fit { top: 10px; right: 10px; }
}
@media (max-width: 720px) {
  .outcome-canvas :deep(.vue-flow__controls) { display: none; }
}
@media (prefers-reduced-motion: reduce) {
  .outcome-canvas :deep(.vue-flow__edge-path) { transition: none; }
  .canvas-fit { transition: none; }
}
</style>
