/**
 * 画布组件 - 中间节点编辑区域
 * 负责节点渲染、连接、交互
 */

<template>
  <div
    ref="canvasRef"
    class="canvas-area"
    tabindex="0"
    @drop="onDrop"
    @dragover="onDragOver"
  >
    <VueFlow
      v-model:nodes="localNodes"
      v-model:edges="localEdges"
      :node-types="(nodeTypes as any)"
      :default-edge-options="defaultEdgeOptions"
      :delete-key-code="null"
      :is-valid-connection="isValidConnection"
      :nodes-draggable="!readonly"
      :nodes-connectable="!readonly"
      :edges-updatable="!readonly"
      :connect-on-click="true"
      :select-nodes-on-drag="false"
      :selection-key-code="true"
      :selection-mode="('partial' as any)"
      @node-click="onNodeClick"
      @pane-click="onPaneClick"
      @nodes-change="onNodesChange"
      @edges-change="onEdgesChange"
      @node-drag-start="onNodeDragStart"
      @connect="onConnect"
    >
      <template #node-custom="nodeProps">
        <PipelineCustomNode
          v-bind="nodeProps"
          :has-breakpoint="nodeProps.data?._hasBreakpoint ?? props.breakpointNodeIds?.has(nodeProps.id) ?? false"
          :breakpoint-loading="props.breakpointLoadingNodeIds?.has(nodeProps.id) ?? false"
          :checkpoint-available="props.checkpointAvailableNodeIds?.has(nodeProps.id) ?? false"
          @duplicate="onDuplicate"
          @delete="onDelete"
          @toggle-pin="onTogglePin"
          @rename="onRename"
          @update-param="onUpdateParam"
          @highlight-param="onHighlightParam"
          @navigate="(nodeId: string) => emit('navigate', nodeId)"
          @show-topology="(id: string) => emit('show-topology', id)"
          @toggle-breakpoint="(nodeId: string) => emit('toggle-breakpoint', nodeId)"
          @inspect-checkpoint="(nodeId: string) => emit('inspect-checkpoint', nodeId)"
        />
      </template>
      <Background pattern-color="var(--color-border-primary)" :gap="20" />
      <Controls />
    </VueFlow>

    <div v-if="localNodes.length === 0" class="canvas-empty" aria-live="polite">
      <span class="canvas-empty-mark">＋</span>
      <p>从节点库拖入第一个节点</p>
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref, computed, watch } from 'vue'
import { VueFlow, useVueFlow } from '@vue-flow/core'
import { Background } from '@vue-flow/background'
import { Controls } from '@vue-flow/controls'
import PipelineCustomNode from './PipelineCustomNode.vue'
import { useToast } from '@/core/composables/useToast'
import { signRecord } from '../composables/useNodeSignature'

interface Props {
  nodes: any[]
  edges: any[]
  readonly?: boolean
  breakpointNodeIds?: Set<string>
  breakpointLoadingNodeIds?: Set<string>
  checkpointAvailableNodeIds?: Set<string>
}

interface Emits {
  (e: 'update:nodes', nodes: any[]): void
  (e: 'update:edges', edges: any[]): void
  (e: 'node-click', node: any): void
  (e: 'pane-click'): void
  (e: 'node-delete', nodeId: string): void
  (e: 'node-duplicate', nodeId: string): void
  (e: 'toggle-pin', nodeId: string, paramName: string): void
  (e: 'drop-node', nodeType: string, position: { x: number; y: number }): void
  (e: 'node-rename', nodeId: string, newName: string): void
  (e: 'update-param', nodeId: string, paramName: string, value: any): void
  (e: 'highlight-param', paramName: string | null): void
  (e: 'navigate', nodeId: string): void
  (e: 'show-topology', nodeId: string): void
  (e: 'toggle-breakpoint', nodeId: string): void
  (e: 'inspect-checkpoint', nodeId: string): void
  (e: 'node-drag-start'): void
}

const props = defineProps<Props>()
const emit = defineEmits<Emits>()

const { error: toastError } = useToast()

const canvasRef = ref<HTMLDivElement | null>(null)

const {
  findNode,
  updateNodeData,
  updateNode,
  addEdges: vueFlowAddEdges,
  getSelectedNodes,
  addSelectedNodes,
  removeSelectedNodes
} = useVueFlow()

const nodeTypes = { custom: PipelineCustomNode }
const defaultEdgeOptions = {
  type: 'smoothstep',
  animated: true,
  style: { stroke: 'var(--color-brand-primary)', strokeWidth: 2 }
}

// 本地节点和边，双向绑定
const localNodes = computed({
  get: () => props.nodes,
  set: (val) => emit('update:nodes', val)
})

const localEdges = computed({
  get: () => props.edges,
  set: (val) => emit('update:edges', val)
})

// ── 轮询数据同步 ──────────────────────────────────────
// VueFlow v1 在 v-model:nodes 同步时，如果只有 data 属性变化
// 不会重新渲染 node-custom slot。这里检测节点 data.result/status
// 的变更，通过 updateNode API 推动 slot re-render。
// 🔧 使用 signRecord 替代简单的 truthy 检测，确保 result 内容
//    的任何变化都能触发更新（而非仅检测 null→object 一次）。
const _prevNodeSigs = ref<Record<string, string>>({})
watch(
  () => {
    const sigs: Record<string, string> = {}
    for (const n of props.nodes) {
      const d = n.data || {}
      sigs[n.id] = `${d.status ?? ''}|${signRecord(d.result)}|${signRecord(d.error)}|bp${d._hasBreakpoint ? '1' : '0'}`
    }
    return sigs
  },
  (cur) => {
    for (const [id, sig] of Object.entries(cur)) {
      if (_prevNodeSigs.value[id] !== sig) {
        const node = props.nodes.find(n => n.id === id)
        if (!node) continue
        // 🔧 先用 updateNodeData（轻量 data 补丁），再用 updateNode（全量替换）兜底。
        //     updateNode 对 slot re-render 更可靠，但需保留 position 等非 data 字段。
        updateNodeData(id, { ...node.data })
        const vfNode = findNode(id)
        if (vfNode) {
          updateNode(id, { ...vfNode, data: { ...node.data } })
        }
      }
    }
    _prevNodeSigs.value = { ...cur }
  },
)

// 断点 / checkpoint 状态变化时强制 VueFlow slot 重渲染
// VueFlow 用内部 data 做浅比较去重，传相同对象不会触发渲染。
// 这里给 data 打入递增版本戳 _bpv，确保每次变化都产生新对象。
let _bpVersion = 0
watch(
  () => {
    const bpIds = props.breakpointNodeIds
    const blIds = props.breakpointLoadingNodeIds
    const caIds = props.checkpointAvailableNodeIds
    return JSON.stringify({
      bp: bpIds ? [...bpIds].sort() : [],
      bl: blIds ? [...blIds].sort() : [],
      ca: caIds ? [...caIds].sort() : [],
    })
  },
  () => {
    _bpVersion++
    for (const n of props.nodes) {
      const d = { ...(n.data || {}), _bpv: _bpVersion }
      updateNodeData(n.id, d)
    }
  },
)

// 拖放处理
function onDrop(event: DragEvent) {
  event.preventDefault()

  if (event.dataTransfer) {
    const nodeType = event.dataTransfer.getData('application/vueflow')
    const canvasRect = (event.currentTarget as HTMLElement).getBoundingClientRect()

    const position = {
      x: event.clientX - canvasRect.left,
      y: event.clientY - canvasRect.top
    }

    emit('drop-node', nodeType, position)
  }
}

function onDragOver(event: DragEvent) {
  event.preventDefault()
  if (event.dataTransfer) {
    event.dataTransfer.dropEffect = 'move'
  }
}

// 节点点击 — 单击选中单节点，Ctrl+click 切换多选
function onNodeClick(event: any) {
  const ctrlKey = event.event?.ctrlKey || event.event?.metaKey
  if (ctrlKey) {
    // Ctrl+click: 切换选中
    const already = (getSelectedNodes.value as any[]).some((n: any) => n.id === event.node.id)
    if (already) {
      removeSelectedNodes([event.node])
    } else {
      addSelectedNodes([event.node])
    }
  } else {
    // 非 Ctrl 点击：清空多选，只选当前节点
    const selected = getSelectedNodes.value as any[]
    if (selected.length > 1 || (selected.length === 1 && selected[0].id !== event.node.id)) {
      removeSelectedNodes(selected)
      addSelectedNodes([event.node])
    }
  }
  emit('node-click', event.node)
}

// 画布空白处点击
function onPaneClick() {
  emit('pane-click')
}

// 节点变化
function onNodesChange(changes: any) {
  // VueFlow 内部处理
}

function onNodeDragStart() {
  emit('node-drag-start')
}

// 边变化
function onEdgesChange(changes: any) {
  // VueFlow 内部处理
}

// 端口语义类型兼容规则
function portsCompatible(sourceType: string, targetType: string): boolean {
  const s = (sourceType || 'any').toLowerCase()
  const t = (targetType || 'any').toLowerCase()
  if (s === t) return true
  if (s === 'any' || t === 'any') return true

  // 数字族：int / float / number 互通
  const numeric = new Set(['int', 'integer', 'float', 'number'])
  if (numeric.has(s) && numeric.has(t)) return true

  // 文本族：text / textarea / string / str 互通
  const textual = new Set(['text', 'textarea', 'string', 'str'])
  if (textual.has(s) && textual.has(t)) return true

  // 图像族：image / image_path 互通
  const image = new Set(['image', 'image_path'])
  if (image.has(s) && image.has(t)) return true

  return false
}

// 查找节点端口的语义类型
function getPortType(nodeId: string | undefined | null, side: 'in' | 'out', handleId: string | undefined | null): string | null {
  if (!nodeId) return null
  const n = findNode(nodeId)
  if (!n) return null
  const list = side === 'in' ? ((n.data as any)?.inputs ?? []) : ((n.data as any)?.outputs ?? [])
  if (!list.length) return null
  const port = handleId ? list.find((p: any) => p.name === handleId) : list[0]
  if (!port) return null
  return port.portType ?? port.type ?? null
}

// VueFlow 实时校验
function isValidConnection(conn: any): boolean {
  if (!conn?.source || !conn?.target) return false
  if (conn.source === conn.target) return false
  const sourceType = getPortType(conn.source, 'out', conn.sourceHandle)
  const targetType = getPortType(conn.target, 'in', conn.targetHandle)
  if (sourceType === null || targetType === null) return false
  return portsCompatible(sourceType, targetType)
}

// 端口连接成功
function onConnect(params: any) {
  if (!isValidConnection(params)) {
    const sourceType = getPortType(params.source, 'out', params.sourceHandle) ?? '?'
    const targetType = getPortType(params.target, 'in', params.targetHandle) ?? '?'
    toastError(`类型不兼容：不能把 ${sourceType.toUpperCase()} 连到 ${targetType.toUpperCase()}`)
    return
  }
  vueFlowAddEdges([
    {
      ...params,
      id: `e-${params.source}-${params.sourceHandle ?? ''}-${params.target}-${params.targetHandle ?? ''}-${Date.now()}`,
      type: 'smoothstep',
      animated: true
    }
  ])
}

// 节点操作
function onDelete(id: string) {
  emit('node-delete', id)
}

function onDuplicate(id: string) {
  emit('node-duplicate', id)
}

function onTogglePin(nodeId: string, paramName: string) {
  emit('toggle-pin', nodeId, paramName)
}

function onRename(nodeId: string, newName: string) {
  emit('node-rename', nodeId, newName)
}

function onUpdateParam(nodeId: string, paramName: string, value: any) {
  emit('update-param', nodeId, paramName, value)
}

function onHighlightParam(paramName: string | null) {
  emit('highlight-param', paramName)
}
</script>

<style scoped>
@import '@vue-flow/core/dist/style.css';
@import '@vue-flow/core/dist/theme-default.css';
@import '@vue-flow/controls/dist/style.css';

.canvas-area {
  flex: 1;
  min-width: 0;
  position: relative;
  background: var(--color-bg-primary);
  background-image:
    radial-gradient(circle at 20% 50%, var(--color-brand-primary-soft) 0%, transparent 50%),
    radial-gradient(circle at 80% 80%, var(--color-brand-secondary-soft, rgba(99, 102, 241, 0.04)) 0%, transparent 50%);
  outline: none;
  border: 1px solid var(--color-border-secondary);
}

.canvas-area :deep(.vue-flow__node) {
  background: transparent;
  border: none;
  padding: 0;
  box-shadow: none;
  color: inherit;
}

.canvas-area :deep(.vue-flow__node.selected) {
  box-shadow: none;
}

.canvas-area :deep(.vue-flow__edge-path) {
  stroke: var(--color-brand-primary-soft);
  stroke-width: 2px;
  transition: stroke var(--transition-fast), filter var(--transition-fast);
}

.canvas-area :deep(.vue-flow__edge:hover .vue-flow__edge-path),
.canvas-area :deep(.vue-flow__edge.selected .vue-flow__edge-path) {
  stroke: var(--color-brand-primary);
  filter: drop-shadow(0 0 4px var(--color-brand-primary-soft));
}

.canvas-area :deep(.vue-flow__controls) {
  background: var(--color-surface-overlay);
  border: 1px solid var(--color-brand-primary-soft);
  border-radius: var(--radius-md);
  overflow: hidden;
}

.canvas-area :deep(.vue-flow__controls-button) {
  background: var(--color-surface-card);
  border-bottom: 1px solid var(--color-brand-primary-soft);
  color: var(--color-primary-500);
}

.canvas-area :deep(.vue-flow__controls-button:hover) {
  background: var(--color-brand-primary-soft);
}

.canvas-empty {
  position: absolute;
  inset: 0;
  z-index: 1;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 10px;
  color: var(--color-text-quaternary);
  pointer-events: none;
  user-select: none;
}

.canvas-empty-mark {
  display: grid;
  place-items: center;
  width: 42px;
  height: 42px;
  border: 1px dashed var(--color-border-primary);
  border-radius: 50%;
  font-family: var(--font-family-mono);
  font-size: 18px;
  color: var(--color-brand-primary);
  opacity: .8;
}

.canvas-empty p {
  margin: 0;
  font-size: 12px;
  letter-spacing: .04em;
}

@media (max-width: 640px) {
  .canvas-area :deep(.vue-flow__controls) {
    display: none;
  }
}

</style>
