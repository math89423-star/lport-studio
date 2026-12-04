<script setup lang="ts">
import { Handle, Position, useVueFlow } from '@vue-flow/core'
import { computed, ref, toRef, onMounted, onUnmounted, watch } from 'vue'
import * as LucideIcons from 'lucide-vue-next'
import { Copy, X, Plug, Pencil, Search } from 'lucide-vue-next'
import BreakpointToggle from './BreakpointToggle.vue'
import { useNodeGroupedParams } from '../composables/useNodeGroupedParams'
import { useComfyUIInstances } from '../composables/useComfyUIInstances'
import { useNodeEditing } from '../composables/useNodeEditing'
import {
  portColor,
  shortType,
  portTypeOf,
  formatValue,
  imageValue,
  isImagePort
} from '../composables/useNodeFormatting'
import { signRecord } from '../composables/useNodeSignature'
import { useNodeRole, roleMeta } from '../composables/useNodeRole'
import { useNodeResultPreview } from '../composables/useNodeResultPreview'
import { useNodeRename } from '../composables/useNodeRename'
import { classTypeLabel } from '../utils/classTypeLabel'
import NodeOutputPorts from './NodeOutputPorts.vue'
import NodeResultPreview from './NodeResultPreview.vue'

interface Port {
  name: string
  type: string
  portType?: string
  description?: string
  enum?: any[]
  format?: string
  pinnable?: boolean
  importance?: number
  defaultPinned?: boolean
  advanced?: boolean
  group?: string
  displayOrder?: number
  classType?: string
  minimum?: number
  maximum?: number
  step?: number
}

interface Props {
  id: string
  data: {
    label: string
    description?: string
    customDescription?: string
    nodeType?: string
    category?: 'builtin' | 'plugin' | 'param_schema' | 'workflow_template'
    icon?: string
    thumbnailUrl?: string
    inputs?: Port[]
    outputs?: Port[]
    params?: Record<string, any>
    pinnedParams?: string[]
    pinnedOutputs?: string[]
    connectedInputs?: Record<string, any>
    result?: Record<string, any>
    status?: 'idle' | 'queued' | 'running' | 'success' | 'error' | 'skipped'
    engineType?: string
    provider?: string
    role?: string
  }
  selected?: boolean
  hasBreakpoint?: boolean
  breakpointLoading?: boolean
  checkpointAvailable?: boolean
}

const props = defineProps<Props>()

const inputs = computed<Port[]>(() => props.data.inputs ?? [])
const outputs = computed<Port[]>(() => props.data.outputs ?? [])
const params = computed<Record<string, any>>(() => props.data.params ?? {})
const pinnedParams = computed<string[]>(() => props.data.pinnedParams ?? [])
const connectedInputs = computed<Record<string, any>>(() => props.data.connectedInputs ?? {})
const pinnedOutputs = computed<string[]>(() => props.data.pinnedOutputs ?? [])

// 🆕 优先显示自定义描述，其次显示原始描述
const displayDescription = computed(() => {
  return props.data.customDescription || props.data.description || ''
})

// 节点名最大 12 字符
const truncatedLabel = computed(() => {
  const raw = props.data.label || ''
  return raw.length > 12 ? raw.slice(0, 12) + '...' : raw
})

// 🆕 ComfyUI 实例管理
const { comfyuiInstances } = useComfyUIInstances()

const isPlugin = computed(() => props.data.category === 'plugin')
const isParamSchema = computed(() => props.data.category === 'param_schema')
const engineType = computed(() => props.data.engineType || '')
const isLocal = computed(() => isParamSchema.value && (!engineType.value || engineType.value === 'comfyui'))
const isCloud = computed(() => isParamSchema.value && engineType.value !== '' && engineType.value !== 'comfyui')
const providerLabel = computed(() => {
  const p = props.data.provider || ''
  if (!p) return engineType.value === 'cloud_image' || engineType.value === 'gpt_image' ? 'GPT-Image' : 'CLOUD'
  return p
})

// 参数单节点在画布上只显示已暴露的字段（保持简洁）；
// 内置/普通插件节点的端口是固定契约，全部展示。
const visibleInputs = computed<Port[]>(() =>
  isParamSchema.value
    ? inputs.value.filter(p => isParamPinned(p.name))
    : inputs.value
)

const { nodeRole, defaultIcon } = useNodeRole(
  () => props.data.nodeType,
  () => props.data.category,
  () => props.data.icon,
  () => props.data.role,
)

const isLucideIcon = computed(() => defaultIcon.value in LucideIcons)
const iconComponent = computed(() => isLucideIcon.value ? (LucideIcons as any)[defaultIcon.value] : null)

function getEffectiveValue(paramName: string): any {
  // 优先使用连线输入值，其次使用本地参数值
  if (connectedInputs.value[paramName] !== undefined) {
    return connectedInputs.value[paramName]
  }
  return params.value[paramName]
}

interface PreviewItem {
  name: string
  type: string
  enum: boolean
  value: string
  rawValue: any
  portType?: string
  format?: string
  isConnected: boolean
  group?: string
  displayOrder?: number
  classType?: string
}

// 🔧 性能优化：缓存参数预览计算结果
const paramPreviewCache = ref<{ key: string; items: PreviewItem[] }>({ key: '', items: [] })

const paramPreview = computed<PreviewItem[]>(() => {
  // 生成缓存键（跳过 dataUrl 等大字段，避免每次 JSON.stringify 几 MB base64）
  let pinKey = ''
  for (const p of inputs.value) pinKey += p.name + (isParamPinned(p.name) ? '+' : '-')
  const cacheKey = pinKey + '|' + signRecord(params.value) + '|' + signRecord(connectedInputs.value)

  if (paramPreviewCache.value.key === cacheKey) {
    return paramPreviewCache.value.items
  }

  const result = inputs.value
    .filter(p => isParamPinned(p.name))  // 只显示已暴露的参数
    .map(p => {
      const rawVal = getEffectiveValue(p.name)
      return {
        name: p.name,
        type: portTypeOf(p),
        enum: Array.isArray(p.enum) && p.enum.length > 0,
        value: formatValue(rawVal, p.type, p.format, p.name, comfyuiInstances.value),
        rawValue: rawVal,
        portType: p.portType,
        format: p.format,
        isConnected: connectedInputs.value[p.name] !== undefined,
        group: p.group,
        displayOrder: p.displayOrder,
        classType: p.classType
      }
    })

  paramPreviewCache.value = { key: cacheKey, items: result }
  return result
})

// 高级参数拆分：advanced=True 的参数进折叠区，不在主参数区渲染
const mainPreview = computed<PreviewItem[]>(() =>
  paramPreview.value.filter(p => !findInputByName(p.name)?.advanced)
)
const advancedPreview = computed<PreviewItem[]>(() =>
  paramPreview.value.filter(p => findInputByName(p.name)?.advanced)
)
const hasAdvancedParams = computed(() => advancedPreview.value.length > 0)

// 分组 / 排序 / 折叠状态共享逻辑（与属性面板 NodeParamForm 一致，按 nodeType 共享 localStorage）
const storageKeyRef = computed(() => props.data.nodeType || '')
const {
  groups: groupedPreview,
  hasGroups: hasPreviewGroups,
  isCollapsed: isGroupCollapsed,
  toggle: toggleGroupCollapseRaw
} = useNodeGroupedParams<PreviewItem>(mainPreview, storageKeyRef)
const {
  groups: groupedAdvancedPreview,
  hasGroups: hasAdvancedPreviewGroups,
  isCollapsed: isAdvancedGroupCollapsed,
  toggle: toggleAdvancedGroupCollapseRaw
} = useNodeGroupedParams<PreviewItem>(advancedPreview, storageKeyRef)

const advancedSectionCollapsed = ref(true)
function toggleAdvancedSection() {
  advancedSectionCollapsed.value = !advancedSectionCollapsed.value
}

function toggleGroupCollapse(groupName: string, ev: MouseEvent) {
  ev.stopPropagation()
  toggleGroupCollapseRaw(groupName)
}

const emit = defineEmits<{
  (e: 'duplicate', id: string): void
  (e: 'delete', id: string): void
  (e: 'togglePin', nodeId: string, paramName: string): void
  (e: 'toggleOutput', nodeId: string, portName: string): void
  (e: 'rename', nodeId: string, newName: string): void
  (e: 'updateParam', nodeId: string, paramName: string, value: any): void
  (e: 'highlightParam', paramName: string | null): void
  (e: 'navigate', nodeId: string): void
  (e: 'showTopology', id: string): void
  (e: 'toggleBreakpoint', nodeId: string): void
  (e: 'inspectCheckpoint', nodeId: string): void
}>()

function onDuplicate(ev: MouseEvent) {
  ev.stopPropagation()
  emit('duplicate', props.id)
}

function onDelete(ev: MouseEvent) {
  ev.stopPropagation()
  emit('delete', props.id)
}

function onShowTopology(ev: MouseEvent) {
  ev.stopPropagation()
  emit('showTopology', props.id)
}

function togglePin(paramName: string, ev: MouseEvent) {
  ev.stopPropagation()
  emit('togglePin', props.id, paramName)
}

function isParamPinned(paramName: string): boolean {
  return pinnedParams.value.includes(paramName)
}

function findInputByName(name: string): Port | undefined {
  return inputs.value.find(p => p.name === name)
}

/** 参数显示名：组内同名 ≥2 时追加 class_type 消歧后缀 */
function getDisplayName(item: PreviewItem, groupItems: PreviewItem[]): string {
  const dupCount = groupItems.filter(i => i.name === item.name).length
  if (dupCount < 2) return item.name
  const label = classTypeLabel(item.classType)
  if (!label) return item.name
  return `${item.name} · ${label}`
}

const { getEdges, updateNode } = useVueFlow()

// ── 原生节点缩放（ComfyUI 四角拖拽风格）──
function startResize(ev: MouseEvent, _corner: string) {
  const el = (ev.currentTarget as HTMLElement).closest('.pipe-node') as HTMLElement
  if (!el) return
  const startX = ev.clientX
  const startY = ev.clientY
  const startW = el.offsetWidth
  const startH = el.offsetHeight

  // 用户主动拖拽 → 解除 CSS 默认最大限制
  el.style.maxWidth = 'none'
  el.style.maxHeight = 'none'

  function onMove(e: MouseEvent) {
    const dw = e.clientX - startX
    const dh = e.clientY - startY
    const newW = Math.max(220, startW + dw)
    const newH = Math.max(80, startH + dh)
    el.style.width = newW + 'px'
    el.style.height = newH + 'px'
  }

  function onUp() {
    document.removeEventListener('mousemove', onMove)
    document.removeEventListener('mouseup', onUp)
    // 持久化到 VueFlow
    const finalW = parseInt(el.style.width) || 280
    const finalH = parseInt(el.style.height) || el.offsetHeight
    updateNode(props.id, {
      style: {
        width: finalW + 'px',
        height: finalH + 'px',
        // 用户主动拖拽过 → 持久化解锁最大限制，防止刷新后被 CSS 默认值截断
        maxWidth: 'none',
        maxHeight: 'none',
      },
    })
  }

  document.addEventListener('mousemove', onMove)
  document.addEventListener('mouseup', onUp)
}

function onHandleDblClick(handleId: string, side: 'in' | 'out') {
  const edges = getEdges.value
  let connectedNodeId: string | null = null
  if (side === 'in') {
    connectedNodeId = edges.find(e => e.target === props.id && e.targetHandle === handleId)?.source ?? null
  } else {
    connectedNodeId = edges.find(e => e.source === props.id && e.sourceHandle === handleId)?.target ?? null
  }
  if (connectedNodeId) {
    emit('navigate', connectedNodeId)
  }
}

// 🆕 节点重命名（使用 composable）
const {
  isRenaming, renamingValue, renameInput,
  startRename, finishRename, cancelRename, onRenameKeydown,
} = useNodeRename(
  () => props.data.label,
  (newName) => emit('rename', props.id, newName),
)

// 🆕 参数编辑逻辑（使用 composable）
const {
  editingParam,
  editingValue,
  isParamEditable,
  startEditParam,
  finishEditParam,
  cancelEditParam,
  onParamEditKeydown,
  getParamWidgetType
} = useNodeEditing({
  connectedInputs: () => connectedInputs.value,
  findInputByName,
  getEffectiveValue,
  onUpdateParam: (paramName, value) => emit('updateParam', props.id, paramName, value),
  onHighlightParam: (paramName) => emit('highlightParam', paramName)
})

// 缩略图加载失败降级
function onThumbError(e: Event) {
  const img = e.target as HTMLImageElement
  img.style.display = 'none'
  img.parentElement?.classList.add('thumb-error')
}

// ── 结果预览 (ComfyUI-style) ──
const {
  hasResult,
  resultDisplay,
  resultExpanded,
  previewWidth,
  previewHeight,
  imageError,
  startResize: startResultResize,
  onImageError,
} = useNodeResultPreview(toRef(props.data, 'result'))

// ── 节点宽度追踪（使预览区随节点缩放自适应）──
const nodeEl = ref<HTMLElement | null>(null)
const nodeWidth = ref(280)
let _nodeResizeObserver: ResizeObserver | null = null

onMounted(() => {
  if (!nodeEl.value) return
  _nodeResizeObserver = new ResizeObserver((entries) => {
    for (const entry of entries) {
      const w = entry.contentRect.width
      if (w > 0) nodeWidth.value = w
    }
  })
  _nodeResizeObserver.observe(nodeEl.value)
  // 初始读取
  nodeWidth.value = nodeEl.value.offsetWidth || 280
})

onUnmounted(() => {
  _nodeResizeObserver?.disconnect()
  _nodeResizeObserver = null
})

// 🔧 节点缩放时同步预览宽度（留 40px 边距），但尊重用户手动拖拽
let _userResizedPreview = false
watch(nodeWidth, (w) => {
  if (_userResizedPreview) return
  previewWidth.value = Math.max(120, Math.min(480, w - 40))
  previewHeight.value = Math.max(80, Math.min(400, Math.round((w - 40) * 0.7)))
})

// 包装 resize start：标记为用户手动调整，后续不再自动同步
const _origStartResultResize = startResultResize
function startResultResizeWrapped(e: MouseEvent) {
  _userResizedPreview = true
  _origStartResultResize(e)
}


</script>

<template>
  <div
    ref="nodeEl"
    :class="['pipe-node', `role-${nodeRole}`, isPlugin ? 'plugin' : 'builtin', { selected, [`status-${data.status}`]: data.status, 'has-thumb': isParamSchema && data.thumbnailUrl }]"
    :style="{ '--role-color': roleMeta[nodeRole].color }"
    :data-category="data.category"
    :data-engine="isCloud ? 'cloud' : isLocal ? 'local' : undefined"
  >
    <!-- ComfyUI 风格四角缩放 handle -->
    <div class="resize-handle resize-nw" @mousedown.stop="startResize($event, 'nw')" />
    <div class="resize-handle resize-ne" @mousedown.stop="startResize($event, 'ne')" />
    <div class="resize-handle resize-sw" @mousedown.stop="startResize($event, 'sw')" />
    <div class="resize-handle resize-se" @mousedown.stop="startResize($event, 'se')" />

    <!-- 缩略图（参数单节点左上角） -->
    <div v-if="isParamSchema && data.thumbnailUrl" class="node-thumbnail">
      <img :src="data.thumbnailUrl" alt="thumbnail" />
    </div>

    <!-- 拓扑查看按钮（本地参数单左上角，始终可见；云端不显示避免误导） -->
    <button
      v-if="isLocal"
      class="topology-btn"
      :class="{ 'has-thumb': data.thumbnailUrl }"
      title="查看工作流结构"
      @click="onShowTopology"
    >
      <svg width="15" height="15" viewBox="0 0 16 16" fill="none">
        <circle cx="3" cy="4" r="2.3" fill="currentColor" opacity="0.9"/>
        <circle cx="13" cy="4" r="2.3" fill="currentColor" opacity="0.9"/>
        <circle cx="8" cy="12" r="2.3" fill="currentColor" opacity="0.9"/>
        <line x1="5" y1="5" x2="7" y2="10" stroke="currentColor" stroke-width="1.4" opacity="0.6"/>
        <line x1="11" y1="5" x2="9" y2="10" stroke="currentColor" stroke-width="1.4" opacity="0.6"/>
      </svg>
    </button>

    <!-- hover 操作按钮 -->
    <div class="node-actions">
      <BreakpointToggle
        :model-value="hasBreakpoint ?? false"
        :is-loading="breakpointLoading ?? false"
        @update:model-value="emit('toggleBreakpoint', props.id)"
      />
      <button class="act-btn" title="复制 (Ctrl+D)" @click="onDuplicate">
        <Copy :size="12" />
      </button>
      <button class="act-btn danger" title="删除 (Del)" @click="onDelete">
        <X :size="12" />
      </button>
    </div>

    <!-- 头部 -->
    <div class="node-header">
      <div class="node-icon">
        <component v-if="isLucideIcon" :is="iconComponent" :size="18" />
        <span v-else>{{ defaultIcon }}</span>
      </div>
      <div class="node-title">
        <!-- 🆕 重命名模式：显示输入框 -->
        <input
          v-if="isRenaming"
          v-model="renamingValue"
          class="node-name-input"
          type="text"
          @blur="finishRename"
          @keydown="onRenameKeydown"
          @click.stop
          @mousedown.stop
          ref="renameInput"
        />
        <!-- 🆕 正常模式：双击可编辑 -->
        <div
          v-else
          class="node-name"
          :title="data.label + ' (双击重命名)'"
          @dblclick="startRename"
        >
          {{ truncatedLabel }}
        </div>
        <div class="node-sub">
          <span class="node-tag" :class="{ 'param-schema-tag': isParamSchema, 'cloud-tag': isCloud }">
            {{ isCloud ? providerLabel : isLocal ? 'LOCAL' : roleMeta[nodeRole].label }}
          </span>
          <span class="node-id">#{{ id.slice(-5) }}</span>
        </div>
      </div>
      <div
        v-if="data.status"
        class="node-status"
      >
        <span v-if="data.status === 'queued'" class="dot dot-queued" />
        <span v-else-if="data.status === 'running'" class="dot dot-running" />
        <span v-else-if="data.status === 'success'" class="dot dot-success">✓</span>
        <span v-else-if="data.status === 'error'" class="dot dot-error">!</span>
        <span v-else-if="data.status === 'skipped'" class="dot dot-skipped" />
        <span v-if="data.result?.summary" class="result-summary">{{ data.result.summary }}</span>
      </div>
      <button
        v-if="checkpointAvailable"
        class="inspect-checkpoint-btn"
        title="审查节点检查点"
        @click.stop="emit('inspectCheckpoint', props.id)"
      >
        <Search :size="13" />
      </button>
    </div>

    <!-- 端口 + 参数值一体化布局 -->
    <div class="node-body">
      <!-- 输入参数区域 -->
      <div v-if="paramPreview.length" class="node-section-header">
        <span class="section-label">输入参数</span>
        <span class="section-count">{{ paramPreview.length }}</span>
      </div>
      <div v-if="paramPreview.length" class="node-params" @mousedown.stop>
        <template v-for="group in groupedPreview" :key="'g-' + (group.name || '__flat__')">
          <div
            v-if="hasPreviewGroups && group.name"
            class="param-group-header"
            :class="{ collapsed: isGroupCollapsed(group.name) }"
            @click="toggleGroupCollapse(group.name, $event)"
          >
            <span class="pg-caret">▸</span>
            <span class="pg-name">{{ group.name }}</span>
            <span class="pg-count">{{ group.items.length }}</span>
          </div>

          <template v-if="!hasPreviewGroups || !group.name || !isGroupCollapsed(group.name)">
            <div
              v-for="w in group.items"
              :key="'param-' + w.name"
              class="param-item"
              :class="{ 'pinned-param': isParamPinned(w.name), 'connected': w.isConnected }"
              :style="{ '--port-color': portColor(w.type) }"
              @dblclick.stop="onHandleDblClick(w.name, 'in')"
            >
              <!-- 端口 Handle（如果已暴露）—— 输入节点不应有输入端，避免套娃 -->
              <Handle
                v-if="isParamPinned(w.name) && nodeRole !== 'input'"
                type="target"
                :position="Position.Left"
                :id="w.name"
                :style="{
                  background: portColor(w.type),
                  borderColor: portColor(w.type)
                }"
                class="port-handle port-handle-left"
              />

              <!-- 参数名称 + 类型标签 + pin 按钮 -->
              <div class="param-header">
                <div class="param-name-group">
                  <span class="param-name">{{ getDisplayName(w, group.items) }}</span>
                  <span class="param-type-tag" :style="{ backgroundColor: portColor(w.type), color: '#000' }">
                    {{ shortType(w.type) }}
                  </span>
                </div>
                <button
                  v-if="findInputByName(w.name)?.pinnable"
                  class="pin-btn"
                  :class="{ pinned: isParamPinned(w.name), locked: w.isConnected }"
                  :title="w.isConnected ? '已连线，不可取消暴露' : isParamPinned(w.name) ? '取消暴露端口' : '暴露为输入端口'"
                  :disabled="w.isConnected"
                  @click.stop="!w.isConnected && togglePin(w.name, $event)"
                >
                  <Plug :size="12" />
                </button>
              </div>

              <!-- 参数值（output 节点不渲染可编辑参数表单） -->
              <div
                v-if="nodeRole !== 'output'"
                class="param-value"
                :class="{
                  'connected': w.isConnected,
                  'editable': !w.isConnected && isParamEditable(w.name),
                  'editing': editingParam === w.name
                }"
                @click="!w.isConnected && isParamEditable(w.name) ? startEditParam(w.name, $event) : null"
              >
                <!-- 编辑模式 -->
                <template v-if="editingParam === w.name">
                  <!-- 布尔类型：切换按钮 -->
                  <button
                    v-if="getParamWidgetType(w.name) === 'boolean'"
                    class="bool-toggle"
                    @click.stop="editingValue = !editingValue; finishEditParam()"
                  >
                    {{ editingValue ? 'true' : 'false' }}
                  </button>

                  <!-- 🆕 实例选择器：下拉选择 -->
                  <select
                    v-else-if="getParamWidgetType(w.name) === 'instance'"
                    v-model="editingValue"
                    class="param-select instance-select"
                    @change="finishEditParam"
                    @blur="finishEditParam"
                    @keydown="onParamEditKeydown"
                    @click.stop
                  >
                    <option value="">自动选择</option>
                    <option
                      v-for="inst in comfyuiInstances"
                      :key="inst.id"
                      :value="String(inst.id)"
                      :class="{ 'offline': inst.comfyui_status !== 'online' }"
                    >
                      {{ inst.name }}{{ inst.comfyui_status !== 'online' ? ' [离线]' : '' }}{{ inst.is_default ? ' [默认]' : '' }}
                    </option>
                  </select>

                  <!-- 枚举类型：下拉选择 -->
                  <select
                    v-else-if="getParamWidgetType(w.name) === 'select'"
                    v-model="editingValue"
                    class="param-select"
                    @change="finishEditParam"
                    @blur="finishEditParam"
                    @keydown="onParamEditKeydown"
                    @click.stop
                  >
                    <option
                      v-for="opt in findInputByName(w.name)?.enum"
                      :key="typeof opt === 'object' ? opt.value : String(opt)"
                      :value="typeof opt === 'object' ? opt.value : opt"
                    >
                      {{ typeof opt === 'object' ? opt.label : opt }}
                    </option>
                  </select>

                  <!-- 数值类型：数字输入框 -->
                  <input
                    v-else-if="getParamWidgetType(w.name) === 'number'"
                    v-model.number="editingValue"
                    type="number"
                    class="param-input"
                    :min="findInputByName(w.name)?.minimum"
                    :max="findInputByName(w.name)?.maximum"
                    @blur="finishEditParam"
                    @keydown="onParamEditKeydown"
                    @click.stop
                    v-focus
                  />

                  <!-- 滑块类型 -->
                  <div v-else-if="getParamWidgetType(w.name) === 'slider'" class="slider-inline">
                    <input
                      v-model.number="editingValue"
                      type="range"
                      :min="findInputByName(w.name)?.minimum ?? 0"
                      :max="findInputByName(w.name)?.maximum ?? 100"
                      :step="findInputByName(w.name)?.step ?? 1"
                      class="slider-input"
                      @change="finishEditParam"
                      @click.stop
                    />
                    <span class="slider-value">{{ editingValue }}</span>
                  </div>

                  <!-- 多行文本 -->
                  <textarea
                    v-else-if="getParamWidgetType(w.name) === 'textarea'"
                    v-model="editingValue"
                    rows="2"
                    class="param-input param-textarea"
                    @blur="finishEditParam"
                    @keydown="onParamEditKeydown"
                    @click.stop
                    v-focus
                  />

                  <!-- 文本类型：单行输入框 -->
                  <input
                    v-else
                    v-model="editingValue"
                    type="text"
                    class="param-input"
                    @blur="finishEditParam"
                    @keydown="onParamEditKeydown"
                    @click.stop
                    v-focus
                  />
                </template>

                <!-- 只读显示模式 -->
                <template v-else>
                  <!-- 图片端口：渲染缩略图 -->
                  <div
                    v-if="isImagePort({ portType: w.portType, format: w.format, value: w.rawValue }) && imageValue(w.rawValue).src"
                    class="param-image-preview"
                  >
                    <img
                      :src="imageValue(w.rawValue).src"
                      :alt="imageValue(w.rawValue).name || 'image'"
                      class="param-thumb"
                      loading="lazy"
                      @error="onThumbError"
                    />
                    <span class="param-thumb-name">{{ imageValue(w.rawValue).name }}</span>
                  </div>
                  <span v-else class="param-display">
                    {{ imageValue(w.rawValue).name ? imageValue(w.rawValue).name || w.value : w.value }}
                    <Pencil v-if="!w.isConnected && isParamEditable(w.name)" :size="10" class="edit-hint" />
                  </span>
                </template>
              </div>
            </div>
          </template>
        </template>
      </div>

      <!-- 高级参数区域（advanced=True，默认折叠） -->
      <div v-if="hasAdvancedParams && nodeRole !== 'output'" class="node-params node-params-advanced" @mousedown.stop>
        <div class="advanced-section-header" @click="toggleAdvancedSection">
          <span class="advanced-caret">{{ advancedSectionCollapsed ? '▸' : '▾' }}</span>
          <span class="advanced-label">高级参数</span>
          <span class="advanced-count">{{ advancedPreview.length }}</span>
        </div>
        <template v-if="!advancedSectionCollapsed">
          <template v-for="group in groupedAdvancedPreview" :key="'ag-' + (group.name || '__flat__')">
            <div
              v-if="hasAdvancedPreviewGroups && group.name"
              class="param-group-header"
              :class="{ collapsed: isAdvancedGroupCollapsed(group.name) }"
              @click="toggleGroupCollapse(group.name, $event)"
            >
              <span class="pg-caret">▸</span>
              <span class="pg-name">{{ group.name }}</span>
              <span class="pg-count">{{ group.items.length }}</span>
            </div>
            <template v-if="!hasAdvancedPreviewGroups || !group.name || !isAdvancedGroupCollapsed(group.name)">
              <div
                v-for="w in group.items"
                :key="'aparam-' + w.name"
                class="param-item"
                :class="{ 'pinned-param': isParamPinned(w.name), 'connected': w.isConnected }"
                :style="{ '--port-color': portColor(w.type) }"
                @dblclick.stop="onHandleDblClick(w.name, 'in')"
              >
                <Handle
                  v-if="isParamPinned(w.name) && nodeRole !== 'input'"
                  type="target"
                  :position="Position.Left"
                  :id="w.name"
                  :style="{ background: portColor(w.type), borderColor: portColor(w.type) }"
                  class="port-handle port-handle-left"
                />
                <div class="param-header">
                  <div class="param-name-group">
                    <span class="param-name">{{ getDisplayName(w, group.items) }}</span>
                    <span class="param-type-tag" :style="{ backgroundColor: portColor(w.type), color: '#000' }">
                      {{ shortType(w.type) }}
                    </span>
                  </div>
                  <button
                    v-if="findInputByName(w.name)?.pinnable"
                    class="pin-btn"
                    :class="{ pinned: isParamPinned(w.name), locked: w.isConnected }"
                    :title="w.isConnected ? '已连线，不可取消暴露' : isParamPinned(w.name) ? '取消暴露端口' : '暴露为输入端口'"
                    :disabled="w.isConnected"
                    @click.stop="!w.isConnected && togglePin(w.name, $event)"
                  >
                    <Plug :size="12" />
                  </button>
                </div>
                <div
                  class="param-value"
                  :class="{
                    'connected': w.isConnected,
                    'editable': !w.isConnected && isParamEditable(w.name),
                    'editing': editingParam === w.name
                  }"
                  @click="!w.isConnected && isParamEditable(w.name) ? startEditParam(w.name, $event) : null"
                >
                  <template v-if="editingParam === w.name">
                    <button
                      v-if="getParamWidgetType(w.name) === 'boolean'"
                      class="bool-toggle"
                      @click.stop="editingValue = !editingValue; finishEditParam()"
                    >{{ editingValue ? 'true' : 'false' }}</button>
                    <select
                      v-else-if="getParamWidgetType(w.name) === 'instance'"
                      v-model="editingValue"
                      class="param-select instance-select"
                      @change="finishEditParam"
                      @blur="finishEditParam"
                      @keydown="onParamEditKeydown"
                      @click.stop
                    >
                      <option value="">自动选择</option>
                      <option v-for="inst in comfyuiInstances" :key="inst.id" :value="String(inst.id)">
                        {{ inst.name }}{{ inst.comfyui_status === 'online' ? ' ●' : ' ○' }}
                      </option>
                    </select>
                    <select
                      v-else-if="getParamWidgetType(w.name) === 'select'"
                      v-model="editingValue"
                      class="param-select"
                      @change="finishEditParam"
                      @blur="finishEditParam"
                      @keydown="onParamEditKeydown"
                      @click.stop
                    >
                      <option v-for="opt in (findInputByName(w.name)?.enum || [])" :key="typeof opt === 'object' ? opt.value : String(opt)" :value="typeof opt === 'object' ? opt.value : opt">
                        {{ typeof opt === 'object' ? opt.label : opt }}
                      </option>
                    </select>
                    <input
                      v-else-if="getParamWidgetType(w.name) === 'number'"
                      v-model.number="editingValue"
                      type="number"
                      class="param-input"
                      @blur="finishEditParam"
                      @keydown="onParamEditKeydown"
                      @click.stop
                      v-focus
                    />
                    <input
                      v-else
                      v-model="editingValue"
                      type="text"
                      class="param-input"
                      @blur="finishEditParam"
                      @keydown="onParamEditKeydown"
                      @click.stop
                      v-focus
                    />
                  </template>
                  <template v-else>
                    <div v-if="w.rawValue?.thumbnailUrl" class="param-thumb">
                      <img :src="w.rawValue.thumbnailUrl" class="param-thumb-img" loading="lazy" @error="onThumbError" />
                      <span class="param-thumb-name">{{ imageValue(w.rawValue).name }}</span>
                    </div>
                    <span v-else class="param-display">
                      {{ imageValue(w.rawValue).name ? imageValue(w.rawValue).name || w.value : w.value }}
                      <Pencil v-if="!w.isConnected && isParamEditable(w.name)" :size="10" class="edit-hint" />
                    </span>
                  </template>
                </div>
              </div>
            </template>
          </template>
        </template>
      </div>

      <!-- 输出端口区域（子组件，含 header + 端口列表 + pin 按钮）—— 输出节点不应有输出端，避免套娃 -->
      <NodeOutputPorts
        v-if="nodeRole !== 'output'"
        :node-id="id"
        :outputs="outputs"
        :pinned-outputs="pinnedOutputs"
        :node-role="nodeRole"
        @toggle-output="(portName: string) => emit('toggleOutput', id, portName)"
      />

      <!-- 🔧 结果预览区：置于 body 内部末尾，flex:1 填充节点缩放后的剩余垂直空间 -->
      <div
        v-if="hasResult && nodeRole !== 'input'"
        class="node-result-wrap"
        :class="{ 'node-result-wrap--expanded': resultExpanded }"
      >
        <NodeResultPreview
          :result-display="resultDisplay"
          :result-expanded="resultExpanded"
          :preview-width="previewWidth"
          :preview-height="previewHeight"
          :image-error="imageError"
          :node-id="id"
          :result="data.result"
          @collapse="resultExpanded = false"
          @expand="resultExpanded = true; imageError = false"
          @resize-start="startResultResizeWrapped"
          @image-error="onImageError"
        />
      </div>
    </div>

    <!-- 描述（仅在无参数、非 output 时展示）。若无结果预览，填充剩余空间避免底部空白 -->
    <div
      v-if="displayDescription && !paramPreview.length && nodeRole !== 'output'"
      class="node-desc"
      :class="{ 'node-desc--fill': !hasResult }"
    >{{ displayDescription }}</div>
  </div>
</template>

<style scoped>
.pipe-node {
  --accent: var(--role-color, var(--color-brand-primary, #14b8a6));
  --accent-soft: color-mix(in srgb, var(--accent) 15%, transparent);
  position: relative;
  min-width: 220px;
  max-width: 600px;
  width: 280px;
  max-height: 600px;
  background: var(--color-node-bg);
  border: 1px solid var(--color-node-border);
  border-radius: 10px;
  box-shadow:
    0 4px 12px rgba(0, 0, 0, 0.06),
    0 1px 3px rgba(0, 0, 0, 0.04);
  color: var(--color-text-body);
  font-family: 'Inter', 'Segoe UI', sans-serif;
  overflow: hidden;
  transition: transform 0.15s ease, box-shadow 0.15s ease, border-color 0.15s ease;
  /* 🔧 flex 列布局，让 node-body 随节点缩放填充可用空间 */
  display: flex;
  flex-direction: column;
}

.pipe-node.plugin {
  --accent: #ff0078;
  --accent-soft: rgba(255, 0, 120, 0.15);
}

/* 参数单节点：独特的渐变卡片样式 */
.pipe-node[data-category="param_schema"] {
  --accent: #10b981;
  --accent-soft: rgba(16, 185, 129, 0.18);
  background: linear-gradient(135deg, rgba(16, 185, 129, 0.12), rgba(6, 78, 59, 0.08));
  border: 1.5px solid rgba(16, 185, 129, 0.3);
  box-shadow:
    0 4px 12px rgba(16, 185, 129, 0.15),
    inset 0 1px 0 rgba(16, 185, 129, 0.1);
}

.pipe-node[data-category="param_schema"]:hover {
  border-color: rgba(16, 185, 129, 0.6);
  box-shadow:
    0 8px 20px rgba(16, 185, 129, 0.25),
    0 0 0 1px rgba(16, 185, 129, 0.2);
}

.pipe-node[data-category="param_schema"] .node-header {
  background: linear-gradient(90deg, rgba(16, 185, 129, 0.25), transparent 70%);
}

.pipe-node[data-category="param_schema"] .node-header::before {
  background: linear-gradient(180deg, #10b981, #059669);
  box-shadow: 0 0 16px rgba(16, 185, 129, 0.6);
}

.pipe-node[data-category="param_schema"] .node-tag {
  background: rgba(16, 185, 129, 0.2);
  color: #10b981;
  border: 1px solid rgba(16, 185, 129, 0.3);
}

.pipe-node.role-input.builtin { --accent: #f59e0b; --accent-soft: rgba(245, 158, 11, 0.18); }
.pipe-node.role-output.builtin { --accent: #22d3ee; --accent-soft: rgba(34, 211, 238, 0.18); }
.pipe-node.role-processor.builtin { --accent: #a855f7; --accent-soft: rgba(168, 85, 247, 0.18); }

.pipe-node:hover {
  transform: translateY(-1px);
  border-color: var(--color-node-border-hover);
  box-shadow: var(--shadow-xl), 0 0 0 1px var(--accent-soft);
}

.pipe-node.selected {
  border-color: var(--color-node-selected-border);
  box-shadow: 0 0 0 2px var(--accent-soft), 0 0 20px color-mix(in srgb, var(--accent) 35%, transparent);
}

.pipe-node.status-queued {
  border-color: var(--color-node-skipped-border, #94a3b8);
  border-style: dashed;
  box-shadow: 0 0 0 1px rgba(148, 163, 184, 0.2);
  opacity: 0.75;
}
.pipe-node.status-running {
  border-color: var(--color-node-running-border, #3b82f6);
  box-shadow: 0 0 0 2px rgba(59, 130, 246, 0.3), 0 0 16px rgba(59, 130, 246, 0.15);
  animation: nodeExecPulse 1.2s ease-in-out infinite;
}
.pipe-node.status-success {
  border-color: var(--color-node-success-border, #22c55e);
  box-shadow: 0 0 0 1px rgba(34, 197, 94, 0.3);
}
.pipe-node.status-error {
  border-color: var(--color-node-error-border, #ef4444);
  box-shadow: 0 0 0 2px rgba(239, 68, 68, 0.3), 0 0 12px rgba(239, 68, 68, 0.15);
}
.pipe-node.status-skipped {
  border-color: var(--color-node-skipped-border, #6b7280);
  box-shadow: none;
  opacity: 0.45;
}

@keyframes nodeExecPulse {
  0%, 100% { box-shadow: 0 0 0 2px rgba(59, 130, 246, 0.3), 0 0 16px rgba(59, 130, 246, 0.15); }
  50% { box-shadow: 0 0 0 3px rgba(59, 130, 246, 0.5), 0 0 24px rgba(59, 130, 246, 0.3); }
}

.pipe-node:hover .node-actions {
  opacity: 1;
  transform: translate(0, -0);
}

.node-actions {
  position: absolute;
  top: 8px;
  right: 8px;
  display: flex;
  gap: 4px;
  opacity: 0;
  transform: translateY(-2px);
  transition: opacity 0.15s ease, transform 0.15s ease;
  z-index: 2;
}

.act-btn {
  width: 20px;
  height: 20px;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  border-radius: 4px;
  border: 1px solid var(--color-border-default);
  background: var(--color-surface-elevated);
  color: var(--color-text-secondary);
  font-size: 12px;
  line-height: 1;
  cursor: pointer;
  transition: all 0.12s;
}

.act-btn:hover {
  background: var(--color-brand-primary-soft);
  border-color: var(--color-primary-border);
  color: var(--color-brand-primary);
}

.act-btn.danger:hover {
  background: var(--color-status-error-soft);
  border-color: var(--color-status-error-border);
  color: var(--color-status-error);
}

/* 断点按钮融入 action 区（与复制/删除按钮对齐） */
.node-actions :deep(.breakpoint-toggle) {
  width: 20px;
  height: 20px;
  border-radius: 4px;
  border: 1px solid var(--color-border-default);
  background: var(--color-surface-elevated);
  color: var(--color-text-secondary);
}

.node-actions :deep(.breakpoint-toggle:hover) {
  background: var(--color-brand-primary-soft);
  border-color: var(--color-primary-border);
  color: var(--color-brand-primary);
}

.node-actions :deep(.breakpoint-toggle.active) {
  color: var(--color-status-error);
  background: var(--color-status-error-soft);
  border-color: var(--color-status-error-border);
}

/* 头部 */
.node-header {
  display: grid;
  grid-template-columns: auto 1fr auto;
  align-items: center;
  gap: 8px;
  padding: 10px 56px 10px 12px;
  background: var(--color-node-header);
  border-bottom: 1px solid var(--color-border-divider);
  position: relative;
  min-height: 48px;
  flex-shrink: 0;
}

.node-header::before {
  content: '';
  position: absolute;
  left: 0;
  top: 0;
  bottom: 0;
  width: 3px;
  background: var(--accent);
  box-shadow: 0 0 12px var(--accent);
}

.node-icon {
  display: flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
  font-size: 18px;
  line-height: 1;
  color: var(--color-text-body);
}

.node-title {
  min-width: 0;
  overflow: hidden;
}

.node-name {
  font-size: 13px;
  font-weight: 600;
  color: var(--color-text-heading);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
  letter-spacing: 0.02em;
  cursor: pointer;
  user-select: none;
  transition: color 0.15s ease;
}

.node-name:hover {
  color: var(--accent);
}

/* 🆕 重命名输入框样式 */
.node-name-input {
  width: 100%;
  font-size: 13px;
  font-weight: 600;
  color: var(--color-text-heading);
  background: var(--color-bg-input);
  border: 1px solid var(--accent);
  border-radius: 4px;
  padding: 2px 6px;
  outline: none;
  letter-spacing: 0.02em;
  box-shadow: 0 0 8px rgba(var(--accent-rgb, 0, 240, 255), 0.4);
}

.node-name-input:focus {
  box-shadow: 0 0 12px rgba(var(--accent-rgb, 0, 240, 255), 0.6);
}

.node-sub {
  display: flex;
  align-items: center;
  gap: 6px;
  margin-top: 2px;
}

.node-tag {
  font-size: 9px;
  font-weight: 700;
  letter-spacing: 0.1em;
  padding: 1px 5px;
  border-radius: 3px;
  background: var(--accent-soft);
  color: var(--accent);
}

.node-tag.param-schema-tag {
  background: rgba(16, 185, 129, 0.25);
  color: #10b981;
  border: 1px solid rgba(16, 185, 129, 0.4);
  font-weight: 800;
  padding: 2px 6px;
  box-shadow: 0 0 8px rgba(16, 185, 129, 0.2);
}

.node-id {
  font-size: 10px;
  font-family: 'JetBrains Mono', 'Courier New', monospace;
  color: var(--color-text-muted);
}

.node-status {
  flex-shrink: 0;
}

.node-status .dot {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 14px;
  height: 14px;
  border-radius: 50%;
  font-size: 9px;
  font-weight: 700;
  color: #fff;
}
.dot-queued {
  background: #94a3b8;
  animation: pulse 1.5s ease-in-out infinite;
}
.dot-running {
  background: var(--color-node-running-border, #3b82f6);
  box-shadow: 0 0 6px rgba(59, 130, 246, 0.6);
  animation: pulse 1s ease-in-out infinite;
}
.dot-success { background: var(--color-node-success-border, #22c55e); }
.dot-error { background: var(--color-node-error-border, #ef4444); }
.dot-skipped {
  background: var(--color-node-skipped-border, #6b7280);
  opacity: 0.5;
}


.result-summary {
  font-size: 10px;
  color: var(--color-text-quaternary, #666);
  max-width: 80px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  margin-left: 4px;
}

@keyframes pulse {
  0%, 100% { opacity: 1; transform: scale(1); }
  50% { opacity: 0.6; transform: scale(0.85); }
}

/* 节点分区标题（输入参数 / 输出端口） */
.node-section-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 6px 12px;
  background: var(--color-surface-muted);
  border-bottom: 1px solid var(--color-border-divider);
}

.node-section-header + .node-section-header {
  border-top: 1px solid var(--color-border-divider);
}

.section-label {
  font-size: 10px;
  font-weight: 700;
  text-transform: uppercase;
  letter-spacing: 0.08em;
  color: var(--color-text-muted);
}

.section-count {
  font-size: 10px;
  font-family: 'JetBrains Mono', monospace;
  color: var(--color-text-placeholder);
  background: var(--color-surface-elevated);
  padding: 1px 6px;
  border-radius: 8px;
}

/* 端口 + 参数一体化布局 */
.node-body {
  display: flex;
  flex-direction: column;
  gap: 0;
  position: relative;
  flex: 1 1 auto;
  min-height: 0;
  overflow-y: auto; /* 内容超出 max-height 时滚动，不裁剪 */
}

/* 结果预览 wrapper：展开时填满 body 剩余高度 */
.node-result-wrap {
  flex: 0 0 auto; /* 折叠态不占额外空间 */
}

.node-result-wrap--expanded {
  flex: 1 1 auto;
  min-height: 0;
  display: flex;
  flex-direction: column;
}

/* 确保内部 NodeResultPreview 组件根元素填满 wrapper */
.node-result-wrap--expanded :deep(.node-result-preview) {
  flex: 1 1 auto;
  min-height: 0;
}

/* 参数区域（输入端口 + 参数值） */
.node-params {
  display: flex;
  flex-direction: column;
  gap: 2px;
  padding: 8px 12px 10px;
  border-top: 1px dashed var(--color-border-divider);
  background: var(--color-bg-input);
}

/* 高级参数区域 —— 低调、折叠、不与主参数抢视觉权重 */
.node-params-advanced {
  border-top: 1px dashed var(--color-border-divider);
  background: var(--color-surface-muted);
}

.advanced-section-header {
  display: flex;
  align-items: center;
  gap: 6px;
  padding: 4px 2px;
  cursor: pointer;
  user-select: none;
  opacity: 0.55;
  transition: opacity 0.15s;
}
.advanced-section-header:hover {
  opacity: 0.85;
}
.advanced-caret {
  font-size: 10px;
  width: 12px;
  text-align: center;
  color: var(--color-text-muted);
}
.advanced-label {
  font-size: 11px;
  font-weight: 500;
  color: var(--color-text-muted);
  text-transform: uppercase;
  letter-spacing: 0.5px;
}
.advanced-count {
  font-size: 10px;
  color: var(--color-text-placeholder);
  background: var(--color-surface-muted);
  padding: 1px 6px;
  border-radius: 8px;
}

/* 参数项（端口 + 名称 + 值） */
.param-item {
  display: flex;
  flex-direction: column;
  gap: 4px;
  padding: 6px 8px 6px 14px;
  border-radius: 4px;
  font-size: 11px;
  position: relative;
  background: var(--color-surface-muted);
  border-left: 2px solid var(--port-color);
  transition: background 0.15s ease;
}

.param-item:hover {
  background: var(--color-interact-hover);
}

.param-item.connected {
  background: rgba(34, 211, 238, 0.08);
  border-left-color: #22d3ee;
  cursor: pointer;
}
.param-item.connected:hover {
  background: rgba(34, 211, 238, 0.14);
}

.param-item.pinned-param {
  background: rgba(168, 85, 247, 0.08);
  border-left: 3px solid rgba(168, 85, 247, 0.5);
}

/* 参数头部（名称 + 类型 + pin 按钮） */
.param-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
}

.param-name-group {
  display: flex;
  align-items: center;
  gap: 8px;
  flex: 1;
  min-width: 0;
}

.param-name {
  color: var(--color-text-heading);
  font-weight: 600;
  font-family: 'Inter', 'Segoe UI', sans-serif;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
  flex-shrink: 1;
  font-size: 11px;
}

.param-type-tag {
  font-size: 9px;
  font-weight: 800;
  letter-spacing: 0.08em;
  padding: 3px 6px;
  border-radius: 4px;
  white-space: nowrap;
  flex-shrink: 0;
  font-family: 'JetBrains Mono', 'Courier New', monospace;
  border: 1.5px solid;
  box-shadow: 0 1px 3px rgba(0, 0, 0, 0.3);
  text-shadow: 0 1px 1px rgba(0, 0, 0, 0.2);
}

/* 参数值（紧接在端口下方） */
.param-value {
  padding: 4px 8px;
  border-radius: 3px;
  background: var(--color-surface-input);
  color: var(--color-text-heading);
  font-weight: 500;
  font-family: 'JetBrains Mono', 'Courier New', monospace;
  font-size: 10px;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
  cursor: default;
  user-select: text;
  transition: all 0.15s ease;
  position: relative;
}

.param-value.connected {
  background: rgba(34, 211, 238, 0.12);
  color: #22d3ee;
  font-weight: 600;
  cursor: not-allowed;
}

.param-value.editable {
  cursor: pointer;
  background: rgba(168, 85, 247, 0.08);
  border: 1px solid rgba(168, 85, 247, 0.2);
}

.param-value.editable:hover {
  background: rgba(168, 85, 247, 0.15);
  border-color: rgba(168, 85, 247, 0.4);
}

.param-value.editing {
  background: rgba(168, 85, 247, 0.2);
  border-color: rgba(168, 85, 247, 0.6);
  padding: 2px 4px;
}

.param-display {
  display: flex;
  align-items: center;
  justify-content: space-between;
  width: 100%;
}

.edit-hint {
  opacity: 0;
  flex-shrink: 0;
  color: var(--color-brand-primary-hover, #a78bfa);
  transition: opacity 0.15s ease;
}

.param-value.editable:hover .edit-hint {
  opacity: 0.6;
}

/* 图片缩略图预览（节点卡片内） */
.param-image-preview {
  display: flex;
  flex-direction: column;
  align-items: stretch;
  gap: 4px;
  padding: 4px;
  border-radius: 6px;
  background: var(--color-surface-muted);
  max-width: 200px;
}

.param-thumb {
  width: 100%;
  max-height: 120px;
  object-fit: contain;
  border-radius: 4px;
  background: rgba(0, 0, 0, 0.3);
  display: block;
}

.param-thumb-name {
  font-size: 11px;
  color: var(--color-text-muted);
  text-align: center;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.thumb-error .param-thumb-name {
  color: rgba(239, 68, 68, 0.7);
}

/* 参数编辑控件 */
.param-input,
.param-select {
  width: 100%;
  background: rgba(0, 0, 0, 0.6);
  border: 1px solid rgba(168, 85, 247, 0.6);
  border-radius: 3px;
  color: var(--color-text-heading);
  font-family: 'JetBrains Mono', 'Courier New', monospace;
  font-size: 10px;
  padding: 2px 6px;
  outline: none;
  box-shadow: 0 0 8px rgba(168, 85, 247, 0.4);
}

.param-input:focus,
.param-select:focus {
  border-color: rgba(168, 85, 247, 0.8);
  box-shadow: 0 0 12px rgba(168, 85, 247, 0.6);
}

/* 🆕 实例选择器样式 */
.param-select.instance-select {
  border-color: rgba(16, 185, 129, 0.6);
  background: rgba(16, 185, 129, 0.08);
  box-shadow: 0 0 8px rgba(16, 185, 129, 0.4);
}

.param-select.instance-select:focus {
  border-color: rgba(16, 185, 129, 0.8);
  box-shadow: 0 0 12px rgba(16, 185, 129, 0.6);
}

.param-select.instance-select option.offline {
  color: #ef4444;
  font-style: italic;
}

.bool-toggle {
  width: 100%;
  background: rgba(16, 185, 129, 0.2);
  border: 1px solid rgba(16, 185, 129, 0.4);
  border-radius: 3px;
  color: #10b981;
  font-family: 'JetBrains Mono', 'Courier New', monospace;
  font-size: 10px;
  font-weight: 600;
  padding: 2px 6px;
  cursor: pointer;
  transition: all 0.15s ease;
}

.bool-toggle:hover {
  background: rgba(16, 185, 129, 0.3);
  border-color: rgba(16, 185, 129, 0.6);
}

/* 滑块内联编辑 */
.slider-inline {
  display: flex;
  align-items: center;
  gap: 6px;
  width: 100%;
}

.slider-input {
  flex: 1;
  height: 4px;
  accent-color: var(--color-brand-primary, #14b8a6);
  cursor: pointer;
}

.slider-value {
  font-size: 10px;
  font-family: monospace;
  color: var(--color-text-body);
  min-width: 28px;
  text-align: right;
}

/* 多行文本内联编辑 */
.param-textarea {
  resize: vertical;
  min-height: 36px;
}

/* 参数分组头 */
.param-group-header {
  display: flex;
  align-items: center;
  gap: 6px;
  padding: 4px 8px;
  margin: 4px 0 2px;
  background: var(--color-brand-primary-soft);
  border-left: 2px solid var(--color-primary-border);
  border-radius: 3px;
  cursor: pointer;
  user-select: none;
  font-size: 10px;
  font-weight: 700;
  color: var(--color-brand-primary);
  letter-spacing: 0.05em;
  transition: background 0.15s;
}

.param-group-header:hover {
  background: var(--color-interact-hover);
}

.pg-caret {
  display: inline-block;
  transform: rotate(90deg);
  transition: transform 0.15s;
  font-size: 9px;
  color: var(--color-brand-primary);
}

.param-group-header.collapsed .pg-caret {
  transform: rotate(0deg);
}

.pg-name {
  flex: 1;
  text-transform: uppercase;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.pg-count {
  font-size: 9px;
  font-family: 'JetBrains Mono', 'Courier New', monospace;
  padding: 0 5px;
  border-radius: 2px;
  background: var(--color-brand-primary-soft);
  color: var(--color-brand-primary);
}

/* 参数单节点使用绿色系的分组头 */
.pipe-node[data-category="param_schema"] .param-group-header {
  background: rgba(16, 185, 129, 0.08);
  border-left-color: rgba(16, 185, 129, 0.6);
  color: #10b981;
}

.pipe-node[data-category="param_schema"] .param-group-header:hover {
  background: rgba(16, 185, 129, 0.15);
}

.pipe-node[data-category="param_schema"] .pg-caret {
  color: #10b981;
}

.pipe-node[data-category="param_schema"] .pg-count {
  background: rgba(16, 185, 129, 0.2);
  color: #10b981;
}

/* 参数单节点的端口使用绿色系 */
.pipe-node[data-category="param_schema"] .port-handle {
  background: #10b981 !important;
  border-color: #10b981 !important;
  box-shadow: 0 0 8px rgba(16, 185, 129, 0.4);
}

.pipe-node[data-category="param_schema"] .port-handle:hover {
  box-shadow: 0 0 16px rgba(16, 185, 129, 0.6);
}

.pipe-node[data-category="param_schema"] .port-name {
  color: #d1fae5;
  font-weight: 600;
}

/* VueFlow Handle 覆盖 —— 居中到每行，突出到卡片边缘外侧 */
.port-handle {
  width: 12px !important;
  height: 12px !important;
  border-radius: 50%;
  border-width: 2px !important;
  border-style: solid !important;
  top: 50% !important;
  transform: translateY(-50%);
  transition: transform 0.15s ease, box-shadow 0.15s ease;
  cursor: crosshair;
  z-index: 3;
}

.port-handle-left { left: -6px !important; }
.port-handle-right { right: -6px !important; left: auto !important; }

.port-handle:hover {
  transform: translateY(-50%) scale(1.4);
  box-shadow: 0 0 12px currentColor;
}

/* 描述 */
.node-desc {
  padding: 8px 12px 10px;
  font-size: 10px;
  line-height: 1.45;
  color: var(--color-text-muted);
  border-top: 1px dashed var(--color-border-divider);
  background: rgba(0, 0, 0, 0.2);
}

/* 无结果预览时，描述区填充剩余空间避免底部空白 */
.node-desc--fill {
  flex: 1 1 auto;
  display: flex;
  align-items: flex-start;
}

.pin-btn {
  width: 20px;
  height: 20px;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  border-radius: 4px;
  border: 1px solid var(--color-border-card);
  background: rgba(0, 0, 0, 0.4);
  color: var(--color-text-muted);
  font-size: 10px;
  line-height: 1;
  cursor: pointer;
  transition: all 0.12s;
  flex-shrink: 0;
  opacity: 0.6;
}

.pin-btn:hover {
  opacity: 1;
  background: var(--color-brand-primary-soft);
  border-color: var(--color-primary-border);
  color: var(--color-brand-primary);
  transform: scale(1.1);
}

.pin-btn.pinned {
  opacity: 1;
  background: var(--color-brand-primary-soft);
  border-color: var(--color-primary-border);
  color: var(--color-brand-primary);
}

.pin-btn.locked {
  opacity: 1;
  background: var(--color-status-info-soft);
  border-color: var(--color-status-info-border);
  color: var(--color-status-info);
  cursor: not-allowed;
}


/* 输出 / 输入节点的图标色彩 */
.pipe-node.role-input .node-icon,
.pipe-node.role-output .node-icon {
  filter: drop-shadow(0 0 4px var(--accent));
}

/* 拓扑查看按钮（左上角，始终可见） */
.topology-btn {
  position: absolute;
  top: 8px;
  left: 8px;
  width: 30px;
  height: 30px;
  display: flex;
  align-items: center;
  justify-content: center;
  background: var(--color-node-param-schema-bg);
  border: 1.5px solid var(--color-node-param-schema-border);
  border-radius: 7px;
  color: var(--color-status-success, #10b981);
  cursor: pointer;
  z-index: 3;
  transition: all 0.15s;
}
.topology-btn:hover {
  background: rgba(16, 185, 129, 0.35);
  border-color: #10b981;
  color: #34d399;
  box-shadow: 0 0 12px rgba(16, 185, 129, 0.4);
  transform: scale(1.1);
}
.topology-btn.has-thumb {
  top: 60px;
}

/* 检查点审查按钮（节点头部，断点切换旁） */
.inspect-checkpoint-btn {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 24px;
  height: 24px;
  border: none;
  border-radius: 4px;
  background: transparent;
  color: var(--color-brand-primary-hover, #a78bfa);
  cursor: pointer;
  transition: all 0.15s;
  flex-shrink: 0;
}

.inspect-checkpoint-btn:hover {
  background: rgba(167, 139, 250, 0.15);
  color: #c4b5fd;
}

/* 节点缩略图（左上角） */
.node-thumbnail {
  position: absolute;
  top: 8px;
  left: 8px;
  width: 48px;
  height: 48px;
  border-radius: 6px;
  overflow: hidden;
  border: 2px solid rgba(16, 185, 129, 0.4);
  box-shadow: var(--shadow-md);
  z-index: 1;
  background: var(--color-surface-muted);
}

.node-thumbnail img {
  width: 100%;
  height: 100%;
  object-fit: cover;
}

/* 有缩略图时，头部左侧留出空间（缩略图 48px + 边距） */
.pipe-node.has-thumb .node-header {
  padding-left: 64px;
}

/* ── 本地参数单节点（绿色系，区别于云端蓝色）── */
.pipe-node[data-engine="local"] {
  --accent: #10b981;
  --accent-soft: rgba(16, 185, 129, 0.15);
  background: linear-gradient(135deg, rgba(16, 185, 129, 0.08), rgba(5, 150, 105, 0.04));
  border-color: rgba(16, 185, 129, 0.3);
}

.pipe-node[data-engine="local"]:hover {
  border-color: rgba(16, 185, 129, 0.5);
  box-shadow:
    0 8px 20px rgba(16, 185, 129, 0.15),
    0 0 0 1px rgba(16, 185, 129, 0.1);
}

/* 仅有拓扑按钮无缩略图时，头部左侧留出空间（拓扑按钮 30px + 边距） */
.pipe-node[data-engine="local"]:not(.has-thumb) .node-header {
  padding-left: 44px;
}

/* ── 云端参数单节点（蓝色系，区别于本地绿色）── */
.pipe-node[data-engine="cloud"] {
  --accent: #6366f1;
  --accent-soft: rgba(99, 102, 241, 0.18);
  background: linear-gradient(135deg, rgba(99, 102, 241, 0.1), rgba(49, 46, 129, 0.06));
  border-color: rgba(99, 102, 241, 0.35);
}

.pipe-node[data-engine="cloud"]:hover {
  border-color: rgba(99, 102, 241, 0.6);
  box-shadow:
    0 8px 20px rgba(99, 102, 241, 0.2),
    0 0 0 1px rgba(99, 102, 241, 0.15);
}

.pipe-node[data-engine="cloud"] .node-header {
  background: linear-gradient(90deg, rgba(99, 102, 241, 0.2), transparent 70%);
}

.pipe-node[data-engine="cloud"] .node-header::before {
  background: linear-gradient(180deg, #6366f1, #4f46e5);
  box-shadow: 0 0 16px rgba(99, 102, 241, 0.5);
}

.pipe-node[data-engine="cloud"] .node-tag {
  background: rgba(99, 102, 241, 0.18);
  color: #818cf8;
  border: 1px solid rgba(99, 102, 241, 0.3);
}

.pipe-node[data-engine="cloud"] .param-group-header {
  background: rgba(99, 102, 241, 0.06);
  border-left-color: rgba(99, 102, 241, 0.5);
  color: #818cf8;
}

.pipe-node[data-engine="cloud"] .param-group-header:hover {
  background: rgba(99, 102, 241, 0.12);
}

.pipe-node[data-engine="cloud"] .pg-caret {
  color: #818cf8;
}

.pipe-node[data-engine="cloud"] .pg-count {
  background: rgba(99, 102, 241, 0.18);
  color: #818cf8;
}

.pipe-node[data-engine="cloud"] .port-handle {
  background: #6366f1 !important;
  border-color: #6366f1 !important;
  box-shadow: 0 0 8px rgba(99, 102, 241, 0.4);
}

.pipe-node[data-engine="cloud"] .port-handle:hover {
  box-shadow: 0 0 16px rgba(99, 102, 241, 0.6);
}

.pipe-node[data-engine="cloud"] .port-name {
  color: #c7d2fe;
  font-weight: 600;
}

.pipe-node[data-engine="cloud"] .node-thumbnail {
  border-color: rgba(99, 102, 241, 0.4);
}

/* 云端节点：云朵图标点缀 */
.pipe-node[data-engine="cloud"] .node-icon {
  filter: drop-shadow(0 0 4px rgba(99, 102, 241, 0.4));
}

/* ComfyUI 风格四角缩放 handle */
.resize-handle {
  position: absolute;
  width: 16px;
  height: 16px;
  z-index: 10;
  opacity: 0;
  transition: opacity 0.15s;
}

.pipe-node:hover .resize-handle {
  opacity: 0.5;
}

.resize-handle:hover {
  opacity: 1 !important;
  background: var(--color-brand-primary);
  border-radius: 3px;
  box-shadow: 0 0 6px var(--color-brand-primary);
}

.resize-se { bottom: -6px; right: -6px; cursor: nwse-resize; }
.resize-sw { bottom: -6px; left: -6px; cursor: nesw-resize; }
.resize-ne { top: -6px; right: -6px; cursor: nesw-resize; }
.resize-nw { top: -6px; left: -6px; cursor: nwse-resize; }

</style>
