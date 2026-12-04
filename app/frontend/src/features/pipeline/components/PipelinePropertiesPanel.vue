/**
 * 属性面板组件 - 右侧节点属性编辑
 * 负责显示和编辑选中节点的属性
 */

<template>
  <div class="properties-panel" :class="{ collapsed }">
    <!-- 抽屉把手：折叠/展开按钮（左侧中央） -->
    <button class="panel-drawer-handle" @click="collapsed = !collapsed" :title="collapsed ? '展开属性面板' : '折叠属性面板'">
      <component :is="collapsed ? ChevronLeft : ChevronRight" :size="14" />
    </button>

    <div v-show="!collapsed" class="panel-body">
    <div v-if="node" class="node-properties">
      <!-- 🆕 节点标题 -->
      <div class="section">
        <h3 class="section-title">节点标题</h3>
        <input
          v-model="localLabel"
          type="text"
          class="meta-edit-input"
          placeholder="节点显示名称"
          @blur="updateNodeMeta"
          @keydown.enter="updateNodeMeta"
        />
      </div>

      <!-- 🆕 节点描述 -->
      <div class="section">
        <h3 class="section-title">节点描述</h3>
        <textarea
          v-model="localDescription"
          class="meta-edit-textarea"
          placeholder="节点描述信息（可选）"
          rows="2"
          @blur="updateNodeMeta"
        />
      </div>

      <!-- 节点属性 -->
      <div class="section">
        <h3 class="section-title">节点属性</h3>
        <div class="property-meta">
          <div class="meta-row">
            <span class="meta-key">ID</span>
            <span class="meta-val mono">{{ node.id }}</span>
          </div>
          <div class="meta-row">
            <span class="meta-key">TYPE</span>
            <span class="meta-val mono">{{ node.data?.nodeType || node.type }}</span>
          </div>
        </div>
      </div>

      <!-- 参数 -->
      <div v-if="nodeRole !== 'output'" class="section">
        <div class="params-block-header">
          <h3 class="section-title section-collapsible" @click="toggleSection('params')">
            <span class="section-caret">{{ sectionCollapsed.params ? '▸' : '▾' }}</span>
            参数
          </h3>
          <!-- 预设选择器 -->
          <PresetSelector
            v-if="isParamSchemaNode && paramSchemaId && !sectionCollapsed.params"
            :presets="presets"
            :selected-id="selectedPresetId"
            :loading="presetsLoading"
            class="compact-preset-selector"
            @select="handleSelectPreset"
            @save="showSaveDialog = true"
            @manage="showManageDialog = true"
          />
        </div>
        <NodeParamForm
          v-if="!sectionCollapsed.params"
          :inputs="(node.data?.inputs ?? []) as any"
          :model-value="effectiveParams"
          :pinned-params="node.data?.pinnedParams ?? []"
          :connected-params="connectedParamNames"
          :storage-key="paramFormStorageKey"
          :highlighted-param="highlightedParam"
          :param-sources="node.data?.paramSources ?? {}"
          @update:model-value="onParamsUpdate"
          @toggle-pin="onTogglePin"
          @update:param-sources="v => emit('update-param-sources', v)"
        />
      </div>

      <!-- 输出端口（含端口值预览）—— 每个端口纵向排布：头部(名称+类型+pin) / 值预览 -->
      <div v-if="hasOutputPorts" class="section">
        <h3 class="section-title section-collapsible" @click="toggleSection('outputs')">
          <span class="section-caret">{{ sectionCollapsed.outputs ? '▸' : '▾' }}</span>
          输出端口
          <span class="section-count-badge">{{ pinnedOutputs.length }} / {{ (node?.data?.outputs ?? []).length }}</span>
        </h3>
        <div v-if="!sectionCollapsed.outputs" class="output-ports-list">
          <div
            v-for="port in node?.data?.outputs ?? []"
            :key="'prop-out-' + port.name"
            class="output-port-row"
            :class="{
              unpinned: !isOutputPinned(port.name),
              'has-value': getPortValue(port.name) !== undefined,
              expanded: expandedOutputPort === port.name,
            }"
          >
            <!-- 端口头部：名称 + 类型 + pin 按钮 -->
            <div class="output-port-header">
              <span class="output-port-name" :title="port.name">{{ port.name }}</span>
              <span class="output-port-type">{{ port.portType || port.type || 'any' }}</span>
              <button
                v-if="port.pinnable !== false"
                class="pin-btn-sm"
                :class="{ pinned: isOutputPinned(port.name) }"
                :title="isOutputPinned(port.name) ? '取消暴露端口' : '暴露为输出端口'"
                @click.stop="onToggleOutput(port.name)"
              >
                <Plug :size="11" />
              </button>
            </div>
            <!-- 端口值：可展开/折叠 -->
            <div
              v-if="getPortValue(port.name) !== undefined"
              class="output-port-value-area"
            >
              <pre
                class="output-port-value"
                :class="{ clamped: expandedOutputPort !== port.name && isPortValueLong(port.name) }"
              >{{ getPortValuePreview(port.name, expandedOutputPort === port.name ? 0 : 500) }}</pre>
              <button
                v-if="isPortValueLong(port.name)"
                class="port-expand-toggle"
                @click.stop="toggleOutputPortExpand(port.name)"
              >{{ expandedOutputPort === port.name ? '▲ 收起' : '▼ 展开全部' }}</button>
            </div>
          </div>
          <div v-if="hiddenOutputCount > 0" class="output-hidden-note">
            {{ hiddenOutputCount }} 个端口已隐藏（可在画布节点上重新暴露）
          </div>
        </div>
      </div>

    </div>

    <div v-else class="empty-state">
      <p>点击节点查看属性</p>
    </div>

    <!-- 预设保存对话框 -->
    <PresetSaveDialog
      v-if="showSaveDialog"
      :visible="showSaveDialog"
      :current-params="node?.data?.params || {}"
      @close="showSaveDialog = false"
      @save="handleSavePreset"
    />

    <!-- 预设管理对话框 -->
    <PresetManageDialog
      v-if="showManageDialog"
      :visible="showManageDialog"
      :presets="presets"
      @close="showManageDialog = false"
      @delete="deletePreset"
      @set-default="setDefault"
      @export="exportPreset"
      @import="importPreset"
    />
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { ChevronLeft, ChevronRight, Plug } from 'lucide-vue-next'
import NodeParamForm from './NodeParamForm.vue'
import PresetSelector from '@/shared/presets/PresetSelector.vue'
import PresetSaveDialog from '@/shared/presets/PresetSaveDialog.vue'
import PresetManageDialog from '@/shared/presets/PresetManageDialog.vue'
import { useParamPresets } from '@/shared/presets/useParamPresets'
import type { PipelineNodeData } from '../types'

interface Props {
  node: { id: string; type: string; data?: PipelineNodeData } | null
  highlightedParam?: string | null
}

interface Emits {
  (e: 'update-params', params: Record<string, any>): void
  (e: 'toggle-pin', paramName: string): void
  (e: 'toggle-output', portName: string): void
  (e: 'update-meta', meta: { label?: string; description?: string }): void
  (e: 'update-param-sources', sources: Record<string, string>): void
}

const props = defineProps<Props>()
const emit = defineEmits<Emits>()

// 🆕 本地编辑状态
const collapsed = ref(true)
const localLabel = ref('')
const localDescription = ref('')

// 监听节点变化，同步本地状态 + 自动展开/折叠
watch(() => props.node, (newNode) => {
  if (newNode) {
    collapsed.value = false
    localLabel.value = newNode.data?.label || ''
    localDescription.value = newNode.data?.customDescription || ''
  } else {
    collapsed.value = true
    localLabel.value = ''
    localDescription.value = ''
  }
}, { immediate: true })

// 🆕 更新节点元信息
function updateNodeMeta() {
  if (!props.node) return

  const meta: { label?: string; description?: string } = {}

  if (localLabel.value.trim() !== props.node.data?.label) {
    meta.label = localLabel.value.trim()
  }

  if (localDescription.value.trim() !== (props.node.data?.customDescription || '')) {
    meta.description = localDescription.value.trim()
  }

  if (Object.keys(meta).length > 0) {
    emit('update-meta', meta)
  }
}

// 推断节点角色
const nodeRole = computed(() => {
  if (!props.node) return null
  const t = props.node.data?.nodeType || props.node.type || ''
  if (/(_input|input$)/i.test(t)) return 'input'
  if (/(_output|output$|save|preview)/i.test(t)) return 'output'
  return 'processor'
})

// 🔧 合并本地参数和连线输入的有效参数值
const effectiveParams = computed(() => {
  if (!props.node) return {}
  const params = props.node.data?.params ?? {}
  const connectedInputs = props.node.data?.connectedInputs ?? {}
  // 连线输入优先级高于本地参数
  return { ...params, ...connectedInputs }
})

// 🔧 已连接的参数名称列表
const connectedParamNames = computed(() => {
  if (!props.node) return []
  const connectedInputs = props.node.data?.connectedInputs ?? {}
  return Object.keys(connectedInputs)
})

// 折叠状态持久化 key：用 nodeType 让同类节点共享偏好（参数单节点 nodeType 已含 schema_id）
const paramFormStorageKey = computed(() => {
  if (!props.node) return ''
  return props.node.data?.nodeType || props.node.type || ''
})

function onParamsUpdate(params: Record<string, any>) {
  emit('update-params', params)
}

function onTogglePin(paramName: string) {
  emit('toggle-pin', paramName)
}

// ── 输出端口 ──
const hasOutputPorts = computed(() => {
  const outputs = props.node?.data?.outputs as any[] | undefined
  return outputs && outputs.length > 0
})

const pinnedOutputs = computed<string[]>(() => {
  return (props.node?.data as any)?.pinnedOutputs ?? []
})

const hiddenOutputCount = computed(() => {
  const outputs = (props.node?.data?.outputs as any[]) ?? []
  return outputs.filter((p: any) => !pinnedOutputs.value.includes(p.name)).length
})

function isOutputPinned(portName: string): boolean {
  return pinnedOutputs.value.includes(portName)
}

function onToggleOutput(portName: string) {
  emit('toggle-output', portName)
}

// ── 输出端口值预览 ──
function getPortValue(portName: string): any {
  const result = props.node?.data?.result as Record<string, any> | undefined
  if (!result) return undefined
  return result[portName]
}

function getPortValuePreview(portName: string, maxLen: number = 80): string {
  const val = getPortValue(portName)
  if (val === undefined || val === null) return ''
  if (typeof val === 'string') {
    return maxLen > 0 && val.length > maxLen ? val.slice(0, maxLen) + '...' : val
  }
  try {
    const s = JSON.stringify(val)
    return maxLen > 0 && s.length > maxLen ? s.slice(0, maxLen) + '...' : s
  } catch {
    return maxLen > 0 && String(val).length > maxLen
      ? String(val).slice(0, maxLen) + '...'
      : String(val)
  }
}

// ── 输出端口值展开/折叠 ──
const expandedOutputPort = ref<string | null>(null)

function toggleOutputPortExpand(portName: string) {
  expandedOutputPort.value = expandedOutputPort.value === portName ? null : portName
}

function isPortValueLong(portName: string): boolean {
  const val = getPortValue(portName)
  if (val === undefined || val === null) return false
  if (typeof val === 'string') return val.length > 500
  try {
    return JSON.stringify(val).length > 500
  } catch {
    return String(val).length > 500
  }
}

// ── 分区折叠 ──
const sectionCollapsed = ref<Record<string, boolean>>({
  params: false,
  outputs: false,
})

function toggleSection(key: string) {
  sectionCollapsed.value[key] = !sectionCollapsed.value[key]
}

// 预设管理
const isParamSchemaNode = computed(() => {
  if (!props.node) return false
  const category = props.node.data?.category
  return category === 'param_schema'
})

const paramSchemaId = computed(() => {
  if (!isParamSchemaNode.value) return ''
  return props.node?.data?.paramSchemaId || props.node?.data?.param_schema_id || ''
})

const {
  presets,
  loading: presetsLoading,
  selectedPresetId,
  loadPresets,
  savePreset,
  deletePreset,
  setDefault,
  exportPreset,
  importPreset
} = useParamPresets(paramSchemaId.value)

const showSaveDialog = ref(false)
const showManageDialog = ref(false)

// 监听节点变化，加载预设
watch(() => paramSchemaId.value, (newId) => {
  if (newId) {
    loadPresets()
  }
}, { immediate: true })

function handleSelectPreset(presetId: string) {
  const preset = presets.value.find(p => p.id === presetId)
  if (preset && props.node) {
    // 将预设参数应用到节点
    emit('update-params', { ...preset.params_data })
    selectedPresetId.value = presetId
  }
}

async function handleSavePreset(data: any) {
  if (!props.node?.data?.params) return
  try {
    await savePreset(data.name, props.node.data.params, {
      description: data.description,
      tags: data.tags,
      thumbnailUrl: data.thumbnailUrl,
      isDefault: data.isDefault
    })
    showSaveDialog.value = false
  } catch (e) {
    console.error('保存预设失败:', e)
  }
}
</script>

<style scoped>
.properties-panel {
  position: relative;
  width: 100%;
  background: var(--color-bg-glass);
  border-left: 1px solid var(--color-border-primary);
  overflow-y: auto;
  padding: var(--spacing-5) var(--spacing-4);
  backdrop-filter: blur(var(--blur-md));
  box-shadow: var(--shadow-lg);
  transition: width 0.25s ease;
}

.properties-panel.collapsed {
  width: 40px;
  padding: var(--spacing-2);
  overflow: hidden;
}

.panel-drawer-handle {
  position: absolute;
  left: -1px;
  top: 50%;
  transform: translateY(-50%);
  display: flex;
  align-items: center;
  justify-content: center;
  width: 18px;
  height: 56px;
  background: var(--color-surface-muted);
  border: 1px solid var(--color-border-subtle);
  border-left: none;
  border-radius: 0 6px 6px 0;
  color: var(--color-text-quaternary);
  cursor: pointer;
  transition: all 0.2s;
  z-index: 10;
}

.panel-drawer-handle:hover {
  background: var(--color-interact-hover);
  border-color: var(--color-border-default);
  color: var(--color-text-secondary);
  width: 22px;
}

.properties-panel.collapsed .panel-drawer-handle {
  background: var(--color-interact-hover);
  border-color: var(--color-border-default);
}

.panel-body {
  min-width: 0;
}

.panel-title {
  font-size: var(--font-size-sm);
  font-weight: var(--font-weight-black);
  letter-spacing: var(--letter-spacing-widest);
  margin-bottom: var(--spacing-4);
  color: var(--color-text-secondary);
  text-transform: uppercase;
  display: flex;
  align-items: center;
  gap: var(--spacing-2);
  padding-bottom: var(--spacing-3);
  border-bottom: 1px solid var(--color-border-secondary);
}

.panel-title::before {
  content: '';
  width: 3px;
  height: 18px;
  background: var(--color-accent-500);
  box-shadow: var(--shadow-glow-accent);
  border-radius: var(--radius-sm);
}

.property-meta {
  display: flex;
  flex-direction: column;
  gap: var(--spacing-3);
  padding: var(--spacing-4);
  background: var(--color-surface-card);
  border: 1px solid var(--color-border-subtle);
  border-radius: var(--radius-lg);
}

.meta-row {
  display: flex;
  align-items: center;
  gap: var(--spacing-3);
  font-size: var(--font-size-sm);
}

.meta-key {
  font-weight: var(--font-weight-black);
  color: var(--color-text-tertiary);
  letter-spacing: var(--letter-spacing-wider);
  flex-shrink: 0;
  width: 56px;
  font-size: var(--font-size-xs);
}

.meta-val {
  color: var(--color-text-secondary);
  word-break: break-all;
  flex: 1;
  font-size: var(--font-size-sm);
}

.meta-val.mono {
  font-family: var(--font-family-mono);
  font-size: var(--font-size-sm);
  color: var(--color-primary-400);
  font-weight: var(--font-weight-semibold);
}

.meta-desc {
  font-size: var(--font-size-sm);
  color: var(--color-text-tertiary);
  line-height: var(--line-height-relaxed);
  padding-top: var(--spacing-3);
  border-top: 1px dashed var(--color-border-secondary);
  margin-top: var(--spacing-2);
}

.params-block-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--spacing-2);
  margin-bottom: var(--spacing-4);
}

.params-block-title {
  font-size: var(--font-size-xs);
  font-weight: var(--font-weight-black);
  color: var(--color-text-quaternary);
  letter-spacing: var(--letter-spacing-wider);
  text-transform: uppercase;
  padding-left: var(--spacing-1);
  border-left: 3px solid var(--color-accent-500);
  padding: var(--spacing-1) 0 var(--spacing-1) var(--spacing-2);
}

.compact-preset-selector {
  flex-shrink: 0;
}

.compact-preset-selector :deep(.selector-btn) {
  padding: 4px 8px;
  font-size: 11px;
}

.empty-state {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  height: 300px;
  color: var(--color-text-quaternary);
  gap: var(--spacing-4);
}

.empty-state::before {
  content: '⚙️';
  font-size: var(--font-size-5xl);
  opacity: 0.3;
}

.empty-state p {
  margin: 0;
  font-size: var(--font-size-base);
}

/* 滚动条样式 */
.properties-panel::-webkit-scrollbar {
  width: 6px;
}

.properties-panel::-webkit-scrollbar-track {
  background: var(--color-surface-muted);
}

.properties-panel::-webkit-scrollbar-thumb {
  background: var(--color-widget-scrollbar-thumb);
  border-radius: var(--radius-sm);
  transition: background var(--transition-fast);
}

.properties-panel::-webkit-scrollbar-thumb:hover {
  background: var(--color-widget-scrollbar-thumb-hover);
}

/* 🆕 统一的 section 容器 */
.section {
  margin-bottom: var(--spacing-5);
}

/* 🆕 统一的一级标题样式 */
.section-title {
  font-size: var(--font-size-sm);
  font-weight: var(--font-weight-black);
  letter-spacing: var(--letter-spacing-widest);
  margin-bottom: var(--spacing-4);
  color: var(--color-text-secondary);
  text-transform: uppercase;
  display: flex;
  align-items: center;
  gap: var(--spacing-2);
  padding-bottom: var(--spacing-3);
  border-bottom: 1px solid var(--color-border-secondary);
}

.section-title::before {
  content: '';
  width: 3px;
  height: 18px;
  background: var(--color-accent-500);
  box-shadow: var(--shadow-glow-accent);
  border-radius: var(--radius-sm);
}

/* 可折叠分区标题 */
.section-collapsible {
  cursor: pointer;
  user-select: none;
  transition: color 0.15s;
}

.section-collapsible:hover {
  color: var(--color-text-primary);
}

.section-caret {
  display: inline-block;
  width: 12px;
  font-size: 10px;
  color: var(--color-text-quaternary);
  transition: transform 0.15s;
}

.section-count-badge {
  font-size: 10px;
  font-weight: 500;
  font-family: var(--font-family-mono);
  color: var(--color-text-placeholder);
  background: var(--color-surface-elevated);
  padding: 0 6px;
  border-radius: 8px;
  margin-left: auto;
}

/* 🆕 输入框和文本域样式 */
.meta-edit-input,
.meta-edit-textarea {
  width: 100%;
  padding: var(--spacing-2) var(--spacing-3);
  background: var(--color-bg-input);
  border: 1px solid var(--color-border-input);
  border-radius: var(--radius-md);
  color: var(--color-text-primary);
  font-size: var(--font-size-sm);
  font-family: var(--font-family-sans);
  transition: border-color var(--transition-fast), box-shadow var(--transition-fast);
  outline: none;
}

.meta-edit-input:focus,
.meta-edit-textarea:focus {
  border-color: var(--color-accent-500);
  box-shadow: 0 0 0 2px var(--color-interact-focus-ring);
}

.meta-edit-textarea {
  resize: vertical;
  min-height: 48px;
  line-height: var(--line-height-relaxed);
}

.meta-edit-input::placeholder,
.meta-edit-textarea::placeholder {
  color: var(--color-text-quaternary);
  opacity: 0.6;
}

/* 输出端口列表（面板内，与输入参数分区对称） */
.output-ports-list {
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.output-port-row {
  display: flex;
  flex-direction: column;
  gap: 0;
  background: var(--color-surface-card);
  border: 1px solid var(--color-border-subtle);
  border-radius: var(--radius-md);
  font-size: var(--font-size-sm);
  overflow: hidden;
}

.output-port-row.unpinned {
  opacity: 0.45;
  border-style: dashed;
}

.output-port-row.has-value {
  border-color: var(--color-success-border, var(--color-primary-600));
}

.output-port-row.expanded {
  border-color: var(--color-brand-primary);
  box-shadow: 0 0 0 1px var(--color-brand-primary-soft);
}

/* ── 端口头部：名称 + 类型 + pin ── */
.output-port-header {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 6px 10px;
}

.output-port-name {
  flex: 1;
  font-weight: var(--font-weight-semibold);
  color: var(--color-text-secondary);
  font-family: var(--font-family-mono);
  font-size: var(--font-size-xs);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  min-width: 0;
}

.output-port-type {
  font-size: var(--font-size-xs);
  font-family: var(--font-family-mono);
  color: var(--color-primary-400);
  background: var(--color-interact-hover);
  padding: 2px 6px;
  border-radius: var(--radius-sm);
  text-transform: uppercase;
  flex-shrink: 0;
}

/* ── 端口值区域：可展开 ── */
.output-port-value-area {
  border-top: 1px solid var(--color-border-subtle);
  padding: 4px 10px 6px;
}

.output-port-value {
  margin: 0;
  font-size: var(--font-size-xs);
  font-family: var(--font-family-mono);
  color: var(--color-text-primary);
  white-space: pre-wrap;
  word-break: break-word;
  line-height: 1.5;
  max-height: none;
  overflow: visible;
}

.output-port-value.clamped {
  max-height: 4.5em; /* 3 lines */
  overflow: hidden;
  position: relative;
}

.output-port-value.clamped::after {
  content: '';
  position: absolute;
  bottom: 0;
  left: 0;
  right: 0;
  height: 1.5em;
  background: linear-gradient(transparent, var(--color-surface-card));
}

.port-expand-toggle {
  display: inline-block;
  margin-top: 4px;
  padding: 2px 8px;
  font-size: 10px;
  font-weight: 600;
  color: var(--color-brand-primary);
  background: var(--color-brand-primary-soft);
  border: none;
  border-radius: var(--radius-sm);
  cursor: pointer;
  transition: all 0.15s;
}

.port-expand-toggle:hover {
  background: var(--color-brand-primary);
  color: #fff;
}

.pin-btn-sm {
  width: 22px;
  height: 22px;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  border-radius: var(--radius-sm);
  border: 1px solid var(--color-border-card);
  background: var(--color-surface-elevated);
  color: var(--color-text-quaternary);
  cursor: pointer;
  transition: all 0.12s;
  flex-shrink: 0;
}

.pin-btn-sm:hover {
  background: var(--color-brand-primary-soft);
  border-color: var(--color-primary-border);
  color: var(--color-brand-primary);
}

.pin-btn-sm.pinned {
  background: var(--color-brand-primary-soft);
  border-color: var(--color-primary-border);
  color: var(--color-brand-primary);
}

.output-hidden-note {
  font-size: var(--font-size-xs);
  color: var(--color-text-quaternary);
  text-align: center;
  padding: 4px;
  opacity: 0.6;
  font-style: italic;
}

</style>
