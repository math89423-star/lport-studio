<!-- features/creative/components/TemplateParamPanel.vue -->
<template>
  <div class="template-param-panel">
    <!-- 模板信息头部（Generate页隐藏标题，仅保留实例选择） -->
    <div v-if="!hideHeader || gpus.length > 0" class="template-header" :class="{ 'no-title': hideHeader }">
      <div v-if="!hideHeader" class="template-info">
        <span v-if="template.icon" class="template-icon"><component :is="resolveIcon(template.icon) || FileText" :size="20" /></span>
        <div class="template-meta">
          <h3 class="template-name">{{ template.name }}</h3>
          <p class="template-desc">{{ template.description }}</p>
        </div>
      </div>
      <div class="template-stats">
        <!-- ComfyUI 实例选择器（与右侧 GPU 面板共享状态） -->
        <div v-if="gpus.length > 0" class="instance-dropdown">
          <button ref="instanceTriggerRef" @click="toggleInstanceDropdown" class="instance-dropdown-trigger">
            <span class="instance-dropdown-label">{{ selectedGpuLabel }}</span>
            <ChevronDown :size="12" class="instance-dropdown-arrow" :class="{ open: instanceDropdownOpen }" />
          </button>
          <!-- Teleport 到 body：突破父级 stacking context，确保 dropdown 置顶 -->
          <Teleport to="body">
            <div v-if="instanceDropdownOpen" class="instance-dropdown-backdrop" @click="instanceDropdownOpen = false"></div>
            <div v-if="instanceDropdownOpen" class="instance-dropdown-menu" :style="dropdownStyle">
              <button
                @click="handleSelectGpu(-1)"
                :class="['instance-option', { active: selectedGpuId === -1 }]"
              >
                <Circle :size="10" class="status-dot-auto" />
                <span>AUTO 智能路由</span>
              </button>
              <button
                v-for="gpu in gpus"
                :key="gpu.id"
                @click="handleSelectGpu(gpu.id)"
                :class="['instance-option', { active: selectedGpuId === gpu.id }]"
              >
                <CheckCircle2 v-if="gpu.is_active" :size="14" class="status-online" />
                <XCircle v-else :size="14" class="status-offline" />
                <span>{{ gpu.instance_name }}</span>
                <span v-if="gpu.hardware_name && gpu.hardware_name !== 'unknown' && gpu.hardware_name !== 'Unknown'" class="instance-hw">{{ gpu.hardware_name }}</span>
                <span class="instance-vram">{{ formatVram(gpu.total_vram) }}</span>
              </button>
            </div>
          </Teleport>
        </div>
      </div>
    </div>

    <!-- 预设选择器 -->
    <div class="preset-section">
      <PresetSelector
        :presets="presets"
        :selected-id="selectedPresetId"
        :loading="presetsLoading"
        @select="handleSelectPreset"
        @save="showSaveDialog = true"
        @manage="showManageDialog = true"
      />
    </div>

    <!-- 参数表单 -->
    <div class="params-form">
      <div
        v-for="group in nodeGroups"
        :key="group.name"
        class="node-group"
      >
        <!-- 节点分组标题 -->
        <div class="group-header" @click="toggleNode(group.name)">
          <span class="group-toggle">
            <component :is="resolveIcon(expandedNodes[group.name] ? 'ChevronDown' : 'ChevronRight')" :size="12" />
          </span>
          <span class="group-name">{{ group.name }}</span>
          <span class="group-count">{{ group.totalCount }} 参数</span>
        </div>

        <div v-show="expandedNodes[group.name]" class="group-body">
          <!-- 通用参数（无 slot） -->
          <div v-if="group.commonParams.length > 0" class="slot-card common">
            <div class="slot-fields">
              <ParamField
                v-for="param in group.commonParams"
                :key="param.key"
                :param="param"
                :value="modelValue[param.key]"
                :assets="getAssets(param.asset_category)"
                :sibling-values="modelValue"
                @update="updateValue"
              />
            </div>
          </div>

          <!-- 槽位子分组 -->
          <div
            v-for="slot in group.slots"
            :key="`${group.name}__slot_${slot.index}`"
            class="slot-card"
            :class="{ 'slot-disabled': isSlotDisabled(slot) }"
          >
            <div class="slot-header" @click="toggleSlot(group.name, slot.index)">
              <span class="slot-badge">#{{ slot.index }}</span>
              <span class="slot-title">槽位 {{ slot.index }}</span>
              <span v-if="isSlotDisabled(slot)" class="slot-status off">未启用</span>
              <span v-else class="slot-status on">启用</span>
              <span class="slot-toggle">
                <component :is="resolveIcon(expandedSlots[`${group.name}__${slot.index}`] ? 'Minus' : 'Plus')" :size="14" />
              </span>
            </div>
            <div
              v-show="expandedSlots[`${group.name}__${slot.index}`]"
              class="slot-fields"
            >
              <ParamField
                v-for="param in slot.params"
                :key="param.key"
                :param="param"
                :value="modelValue[param.key]"
                :assets="getAssets(param.asset_category)"
                :sibling-values="modelValue"
                @update="updateValue"
              />
            </div>
          </div>
        </div>
      </div>
    </div>

    <!-- 操作栏 -->
    <div class="action-bar">
      <div class="task-name-row">
        <component :is="resolveIcon('FileText')" :size="14" class="name-input-icon" />
        <input
          type="text"
          class="task-name-input"
          :value="taskName"
          @input="onTaskNameInput"
          placeholder="任务名称"
          maxlength="60"
        />
      </div>
      <div class="action-buttons">
        <button @click="showSaveDialog = true" class="save-preset-btn" :disabled="submitting">
          <component :is="resolveIcon('Save')" :size="14" /> 保存预设
        </button>
        <button @click="$emit('generate', selectedGpuId === -1 ? null : selectedGpuId)" class="generate-btn" :disabled="submitting">
          <span v-if="!submitting" class="btn-content">
            <component :is="resolveIcon('Rocket')" :size="18" class="btn-icon" />
            <span class="btn-label">开始生成</span>
          </span>
          <span v-else class="btn-content">
            <component :is="resolveIcon('Loader')" :size="18" class="spin-icon btn-icon" />
            <span class="btn-label">提交中...</span>
          </span>
        </button>
      </div>
    </div>

    <!-- 预设保存对话框 -->
    <PresetSaveDialog
      v-if="showSaveDialog"
      :visible="showSaveDialog"
      :current-params="modelValue"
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
</template>

<script setup lang="ts">
import { ref, computed, watch } from 'vue'
import { resolveIcon } from '@/composables/useIcon'
import { FileText, CheckCircle2, XCircle, ChevronDown, Circle } from 'lucide-vue-next'
import type { TemplateData, TemplateParam } from '../composables/useTemplateLoader'
import ParamField from './ParamField.vue'
import PresetSelector from '@/shared/presets/PresetSelector.vue'
import PresetSaveDialog from '@/shared/presets/PresetSaveDialog.vue'
import PresetManageDialog from '@/shared/presets/PresetManageDialog.vue'
import { useParamPresets } from '@/shared/presets/useParamPresets'
import { useGpuMonitor } from '../composables/useGpuMonitor'
import { useAssets } from '../composables/useAssets'

interface Props {
  template: TemplateData
  modelValue: Record<string, any>
  generating?: boolean
  submitting?: boolean
  taskName?: string
  hideHeader?: boolean
}

const props = defineProps<Props>()
const emit = defineEmits<{
  'update:modelValue': [value: Record<string, any>]
  'update:taskName': [value: string]
  'generate': [instanceId: number | null]
}>()

function onTaskNameInput(e: Event) {
  emit('update:taskName', (e.target as HTMLInputElement).value)
}

// 共享 GPU 监控状态（与右侧队列卡片同步）
const { gpus, selectedGpuId, selectGpu, formatVram } = useGpuMonitor()

// GPU 数据到达后默认选第一个活跃实例（不选 AUTO）
watch(gpus, (list) => {
  if (selectedGpuId.value !== -1) return // 已有选择，不覆盖
  const active = list.find(g => g.is_active)
  if (active) selectGpu(active.id)
}, { immediate: true })

// 实例选择下拉框
const instanceDropdownOpen = ref(false)
const instanceTriggerRef = ref<HTMLElement | null>(null)
const dropdownStyle = ref<Record<string, string>>({})
function toggleInstanceDropdown() {
  if (!instanceDropdownOpen.value && instanceTriggerRef.value) {
    const rect = instanceTriggerRef.value.getBoundingClientRect()
    dropdownStyle.value = {
      top: rect.bottom + 4 + 'px',
      right: (window.innerWidth - rect.right) + 'px',
    }
  }
  instanceDropdownOpen.value = !instanceDropdownOpen.value
}
function handleSelectGpu(gpuId: number) {
  selectGpu(gpuId)
  instanceDropdownOpen.value = false
}
const selectedGpuLabel = computed(() => {
  if (selectedGpuId.value === -1) return 'AUTO 智能路由'
  const g = gpus.value.find(x => x.id === selectedGpuId.value)
  if (!g) return 'AUTO 智能路由'
  const hw = (g.hardware_name && g.hardware_name !== 'unknown' && g.hardware_name !== 'Unknown') ? g.hardware_name : ''
  return hw ? `${g.instance_name} (${hw})` : g.instance_name
})

const selectedInstance = computed(() => {
  if (selectedGpuId.value === -1) return null
  return gpus.value.find(g => g.id === selectedGpuId.value) || null
})

// GPU 数据由 useGpuMonitor 单例自动轮询，无需手动 fetch

// 预设管理
const paramSchemaId = computed(() => {
  // 从模板的默认参数单获取 ID
  const defaultSchema = props.template.param_schemas?.find(s => s.is_default)
  return defaultSchema?.id || ''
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
} = useParamPresets(paramSchemaId.value, props.template.id)

const showSaveDialog = ref(false)
const showManageDialog = ref(false)

// 监听模板变化，加载预设（有 schema 用 schema，否则用 template_id 兜底）
watch([() => paramSchemaId.value, () => props.template.id], ([schemaId]) => {
  loadPresets(schemaId || undefined)
}, { immediate: true })

function handleSelectPreset(presetId: string) {
  const preset = presets.value.find(p => p.id === presetId)
  if (preset) {
    // 将预设参数应用到当前参数
    emit('update:modelValue', { ...preset.params_data })
    selectedPresetId.value = presetId
  }
}

async function handleSavePreset(data: any) {
  if (!props.modelValue) return
  try {
    await savePreset(data.name, props.modelValue, {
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

// 展开状态（节点 / 槽位）
const expandedNodes = ref<Record<string, boolean>>({})
const expandedSlots = ref<Record<string, boolean>>({})

interface SlotGroup {
  index: number
  params: TemplateParam[]
}

interface NodeGroup {
  name: string
  commonParams: TemplateParam[]
  slots: SlotGroup[]
  totalCount: number
  topoIndex: number
}

// 按节点 → 槽位两级分组
const nodeGroups = computed<NodeGroup[]>(() => {
  if (!props.template.exposed_params) return []

  // 拓扑索引
  const topoOrder = props.template.topological_order || []
  const nodeToTopoIndex = new Map<string, number>()
  topoOrder.forEach((nodeId, index) => nodeToTopoIndex.set(nodeId, index))

  // 按 display_order 预排序，保证同槽位内字段顺序一致
  // 锁定参数不参与渲染（default 仍通过 getInitialValues 进入 payload）
  const sorted = [...props.template.exposed_params]
    .filter(p => !p.locked)
    .sort((a, b) => {
      const oa = a.display_order ?? 999999
      const ob = b.display_order ?? 999999
      return oa - ob
    })

  // 先按 (title, node_id) 两级聚合：同名节点不合并，保留每个物理节点独立
  // 结构: title -> node_id -> { common, slotMap, topo }
  interface NodeBucket {
    common: TemplateParam[]
    slotMap: Map<number, TemplateParam[]>
    topo: number
  }
  const byTitle = new Map<string, Map<string, NodeBucket>>()

  for (const param of sorted) {
    const inj = param.inject?.[0]
    const title = param.group || inj?.class_type || '其他参数'
    const nodeId = String(inj?.node_id ?? '')
    const topoIdx = nodeToTopoIndex.get(nodeId) ?? 999999

    if (!byTitle.has(title)) byTitle.set(title, new Map())
    const titleMap = byTitle.get(title)!
    if (!titleMap.has(nodeId)) {
      titleMap.set(nodeId, { common: [], slotMap: new Map(), topo: topoIdx })
    }
    const bucket = titleMap.get(nodeId)!
    bucket.topo = Math.min(bucket.topo, topoIdx)

    const slot = param.slot_index
    if (slot != null && slot !== undefined) {
      if (!bucket.slotMap.has(slot)) bucket.slotMap.set(slot, [])
      bucket.slotMap.get(slot)!.push(param)
    } else {
      bucket.common.push(param)
    }
  }

  // 合并同 title 的多个节点：按 topo 顺序拼接 slot，slot 编号全局重映射为 1..N
  const groups: NodeGroup[] = []
  for (const [title, titleMap] of byTitle.entries()) {
    const nodeBuckets = Array.from(titleMap.entries())
      .map(([nodeId, b]) => ({ nodeId, ...b }))
      .sort((a, b) => a.topo - b.topo)

    const commonParams: TemplateParam[] = []
    const slots: SlotGroup[] = []
    let globalSlot = 0

    for (const nb of nodeBuckets) {
      commonParams.push(...nb.common)
      const localSlots = Array.from(nb.slotMap.entries()).sort((a, b) => a[0] - b[0])
      for (const [, params] of localSlots) {
        globalSlot += 1
        slots.push({ index: globalSlot, params })
      }
    }

    const totalCount = commonParams.length + slots.reduce((s, x) => s + x.params.length, 0)
    groups.push({
      name: title,
      commonParams,
      slots,
      totalCount,
      topoIndex: nodeBuckets[0]?.topo ?? 999999
    })
  }

  groups.sort((a, b) => a.topoIndex - b.topoIndex)

  // 初始化展开状态：前 2 个节点默认展开；包含提示词或底图上传的分组始终展开
  groups.forEach((g, idx) => {
    if (!(g.name in expandedNodes.value)) {
      const allParams = [...g.commonParams, ...g.slots.flatMap(s => s.params)]
      const hasPrompt = allParams.some(p => p.semantic_role?.includes('prompt'))
      const hasImageUpload = allParams.some(p => p.type === 'image_upload')
      expandedNodes.value[g.name] = idx < 2 || hasPrompt || hasImageUpload
    }
    g.slots.forEach(slot => {
      const key = `${g.name}__${slot.index}`
      if (!(key in expandedSlots.value)) {
        expandedSlots.value[key] = isSlotEnabledByDefault(slot)
      }
    })
  })

  return groups
})

function isSlotEnabledByDefault(slot: SlotGroup): boolean {
  const sw = slot.params.find(p => /switch|开关/.test(p.label))
  if (!sw) return true
  const v = props.modelValue[sw.key] ?? sw.default
  if (typeof v === 'string') return v.toLowerCase() === 'on' || v === '1' || v === 'true'
  return !!v
}

function isSlotDisabled(slot: SlotGroup): boolean {
  return !isSlotEnabledByDefault(slot)
}

function toggleNode(name: string) {
  expandedNodes.value[name] = !expandedNodes.value[name]
}

function toggleSlot(groupName: string, slotIndex: number) {
  const key = `${groupName}__${slotIndex}`
  expandedSlots.value[key] = !expandedSlots.value[key]
}

function updateValue(key: string, value: any) {
  emit('update:modelValue', { ...props.modelValue, [key]: value })
}

// 资产列表 (ComfyUI 实例实时获取)
const { getAssets } = useAssets()

</script>

<style scoped>
/* ============================================================
   TemplateParamPanel — 参数单填写工作区
   视觉升级: 玻璃质感 + 光晕 + 分层卡片 + 微动效
   ============================================================ */

/* ── Panel 容器 ── */
.template-param-panel {
  display: flex;
  flex-direction: column;
  gap: 16px;
  padding: 20px;
  min-height: 100%;
  background: linear-gradient(170deg, var(--color-bg-glass) 0%, var(--color-bg-primary) 50%, var(--color-bg-secondary) 100%);
  border-right: 1px solid var(--color-border-card);
  position: relative;
}
/* 背景微光晕 */
.template-param-panel::before {
  content: '';
  position: absolute; top: 0; left: 0; right: 0; bottom: 0;
  background:
    radial-gradient(ellipse at 50% 0%, var(--color-brand-primary-soft) 0%, transparent 60%),
    radial-gradient(ellipse at 50% 100%, rgba(139, 92, 246, 0.04) 0%, transparent 50%);
  pointer-events: none; z-index: 0;
}
.template-param-panel > * { position: relative; z-index: 1; }

/* ═══════════════════════════════════════════════════════
   Header — 模板信息
   ═══════════════════════════════════════════════════════ */
.template-header {
  display: flex;
  justify-content: space-between;
  align-items: flex-start;
  padding: 0 0 16px 0;
  border-bottom: 1px solid transparent;
  border-image: linear-gradient(90deg, transparent 0%, var(--color-brand-primary-soft) 30%, var(--color-brand-primary-soft) 70%, transparent 100%) 1;
}
.template-info { display: flex; gap: 12px; align-items: flex-start; }
.template-icon {
  display: flex; align-items: center; justify-content: center;
  width: 40px; height: 40px;
  background: var(--color-brand-primary-soft);
  border-radius: 10px; color: var(--color-brand-primary);
  flex-shrink: 0;
}
.template-meta { flex: 1; min-width: 0; }
.template-name {
  font-size: 17px; font-weight: 700; color: var(--color-text-heading);
  margin: 0 0 4px 0; line-height: 1.2;
}
.template-desc {
  font-size: 12.5px; color: var(--color-text-muted); margin: 0;
  overflow: hidden; text-overflow: ellipsis; white-space: nowrap;
  max-width: 300px;
}
.template-stats { display: flex; gap: 8px; flex-shrink: 0; }
.template-header.no-title { justify-content: flex-end; padding-bottom: 0; border-bottom: none; }

/* ═══════════════════════════════════════════════════════
   Preset Selector — 预设栏
   ═══════════════════════════════════════════════════════ */
.preset-section {
  padding: 10px 14px;
  background: linear-gradient(135deg, var(--color-brand-primary-soft), var(--color-surface-card-alt));
  border: 1px solid var(--color-brand-primary-soft);
  border-radius: 10px;
  display: flex; align-items: center;
  transition: border-color 0.2s, box-shadow 0.2s;
}
.preset-section:hover {
  border-color: var(--color-brand-primary);
  box-shadow: 0 0 0 1px var(--color-brand-primary-soft);
}

/* ═══════════════════════════════════════════════════════
   Params Form — 节点分组 / 槽位
   ═══════════════════════════════════════════════════════ */
.params-form {
  flex: 1;
  display: flex;
  flex-direction: column;
  gap: 10px;
  overflow-y: auto;
  padding-right: 4px;
}
.params-form::-webkit-scrollbar { width: 4px; }
.params-form::-webkit-scrollbar-track { background: transparent; }
.params-form::-webkit-scrollbar-thumb { background: var(--color-widget-scrollbar-thumb); border-radius: 10px; }

/* 节点分组卡片 */
.node-group {
  background: linear-gradient(160deg, var(--color-surface-card), var(--color-surface-card-alt));
  border: 1px solid var(--color-border-card);
  border-radius: 10px;
  overflow: hidden;
  transition: border-color 0.25s ease, box-shadow 0.25s ease;
}
.node-group:hover {
  border-color: var(--color-border-input);
  box-shadow: 0 2px 12px rgba(0, 0, 0, 0.08);
}

/* 分组标题栏 */
.group-header {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 11px 14px;
  cursor: pointer; user-select: none;
  background: linear-gradient(90deg, var(--color-brand-primary-soft) 0%, var(--color-surface-card) 60%);
  transition: background 0.2s ease;
}
.group-header:hover {
  background: linear-gradient(90deg, var(--color-brand-primary-soft) 0%, var(--color-surface-card-alt) 60%);
}
.group-toggle {
  display: flex; align-items: center; justify-content: center;
  width: 18px; height: 18px;
  color: var(--color-brand-primary); transition: transform 0.25s ease;
}
.group-name {
  flex: 1; font-size: 13.5px; font-weight: 600;
  color: var(--color-text-heading);
}
.group-count {
  font-size: 10.5px; font-weight: 600; color: var(--color-text-muted);
  padding: 2px 8px; background: var(--color-surface-card);
  border-radius: 100px; letter-spacing: 0.03em;
}

.group-body {
  display: flex; flex-direction: column; gap: 8px;
  padding: 10px 12px 12px;
  background: var(--color-surface-card);
}

/* 槽位卡片 */
.slot-card {
  border: 1px solid var(--color-border-card);
  border-radius: 8px;
  background: var(--color-surface-card-alt);
  overflow: hidden;
  transition: all 0.25s ease;
}
.slot-card:hover { border-color: var(--color-border-input); }
.slot-card.common {
  border-style: dashed;
  background: var(--color-surface-card);
}
.slot-card.slot-disabled { opacity: 0.45; }

/* 槽位标题行 */
.slot-header {
  display: flex; align-items: center; gap: 8px;
  padding: 9px 12px; cursor: pointer; user-select: none;
  background: var(--color-surface-card);
  transition: background 0.2s;
}
.slot-header:hover { background: var(--color-interact-hover); }

/* 槽位编号徽标 */
.slot-badge {
  display: inline-flex; align-items: center; justify-content: center;
  min-width: 26px; height: 22px; padding: 0 8px;
  background: linear-gradient(135deg, var(--color-brand-primary-soft), rgba(139, 92, 246, 0.08));
  border: 1px solid var(--color-brand-primary-soft);
  border-radius: 6px; color: var(--color-brand-primary);
  font-size: 11px; font-weight: 700; letter-spacing: 0.02em;
}
.slot-title {
  flex: 1; font-size: 12.5px; font-weight: 600; color: var(--color-text-body);
}

/* 槽位状态指示 */
.slot-status {
  font-size: 10px; font-weight: 600; letter-spacing: 0.03em;
  padding: 3px 8px; border-radius: 100px;
}
.slot-status.on {
  color: var(--color-status-success);
  background: var(--color-status-success-soft);
  border: 1px solid var(--color-status-success-border);
}
.slot-status.off {
  color: var(--color-text-muted);
  background: var(--color-surface-muted);
  border: 1px solid var(--color-border-card);
}

.slot-toggle {
  display: flex; align-items: center; justify-content: center;
  width: 24px; height: 24px; border-radius: 6px;
  color: var(--color-brand-primary);
  transition: background 0.2s;
}
.slot-header:hover .slot-toggle { background: var(--color-brand-primary-soft); }

.slot-fields {
  padding: 12px;
  display: flex; flex-direction: column; gap: 12px;
  border-top: 1px solid var(--color-border-card);
  background: var(--color-surface-card);
}

/* ═══════════════════════════════════════════════════════
   Common Form Fields
   ═══════════════════════════════════════════════════════ */
.param-field { display: flex; flex-direction: column; gap: 6px; }
.param-label {
  font-size: 12px; font-weight: 600; color: var(--color-text-muted);
  display: flex; align-items: center; gap: 6px;
}
.param-hint { color: var(--color-brand-primary); cursor: help; font-size: 12px; }

.param-input, .param-textarea, .param-select {
  padding: 9px 12px;
  background: var(--color-surface-input);
  border: 1px solid var(--color-border-input);
  border-radius: 8px;
  color: var(--color-text-heading);
  font-size: 13px;
  transition: all 0.2s ease;
  width: 100%; box-sizing: border-box;
}
.param-input:focus, .param-textarea:focus, .param-select:focus {
  outline: none;
  border-color: var(--color-border-focus);
  box-shadow: 0 0 0 3px var(--color-brand-primary-soft);
}
.param-textarea { resize: vertical; font-family: inherit; min-height: 72px; }

.param-slider-group { display: flex; gap: 12px; align-items: center; }
.param-slider {
  flex: 1; height: 6px;
  background: var(--color-surface-input);
  border-radius: 3px; outline: none; -webkit-appearance: none;
}
.param-slider::-webkit-slider-thumb {
  -webkit-appearance: none; width: 18px; height: 18px;
  background: var(--color-brand-primary);
  border: 2px solid var(--color-surface-card);
  border-radius: 50%; cursor: pointer;
  box-shadow: 0 2px 8px var(--color-brand-primary-soft);
  transition: transform 0.15s;
}
.param-slider::-webkit-slider-thumb:hover { transform: scale(1.15); }
.param-slider-value {
  width: 72px; padding: 6px 8px;
  background: var(--color-surface-input);
  border: 1px solid var(--color-border-input);
  border-radius: 6px; color: var(--color-text-heading); font-size: 13px; text-align: center;
}

.param-seed-group { display: flex; gap: 8px; }
.seed-random-btn {
  padding: 8px 14px;
  background: var(--color-brand-primary-soft);
  border: 1px solid var(--color-brand-primary-soft);
  border-radius: 8px; color: var(--color-brand-primary); cursor: pointer; font-size: 14px;
  transition: all 0.2s;
}
.seed-random-btn:hover { background: var(--color-interact-hover); border-color: var(--color-brand-primary); }

.param-checkbox { display: flex; align-items: center; gap: 8px; cursor: pointer; }
.param-checkbox input[type="checkbox"] { width: 18px; height: 18px; cursor: pointer; accent-color: var(--color-brand-primary); }
.checkbox-label { font-size: 13px; color: var(--color-text-body); }

/* 图片上传 drop-zone */
.image-drop-zone {
  display: flex;
  align-items: center;
  gap: 10px;
  min-height: 64px;
  padding: 10px 14px;
  border: 2px dashed var(--color-border-input);
  border-radius: 10px;
  background: var(--color-surface-card);
  cursor: pointer;
  transition: all 0.25s ease;
  position: relative;
}
.image-drop-zone:hover {
  border-color: var(--color-brand-primary);
  background: var(--color-brand-primary-soft);
}
.image-drop-zone.drag-over {
  border-color: var(--color-brand-primary);
  border-style: solid;
  background: var(--color-brand-primary-soft);
  box-shadow: 0 0 0 4px var(--color-brand-primary-soft);
}
.image-drop-zone.has-image {
  border-style: solid;
  border-color: var(--color-border-card);
  padding: 6px 10px;
}
.drop-zone-icon { font-size: 22px; flex-shrink: 0; color: var(--color-text-muted); }
.drop-zone-text { font-size: 12px; color: var(--color-text-muted); }
.drop-zone-thumb {
  width: 52px; height: 52px; object-fit: cover;
  border-radius: 8px; flex-shrink: 0;
  border: 1px solid var(--color-border-card);
}
.drop-zone-file-info { flex: 1; display: flex; flex-direction: column; gap: 2px; min-width: 0; }
.file-name { font-size: 12px; color: var(--color-brand-primary); font-weight: 600; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.file-hint { font-size: 11px; color: var(--color-text-muted); }
.drop-zone-clear {
  position: absolute; top: 6px; right: 6px;
  width: 20px; height: 20px; padding: 0;
  background: var(--color-status-error); border: none; border-radius: 50%;
  color: #fff; font-size: 11px; cursor: pointer;
  display: flex; align-items: center; justify-content: center;
  opacity: 0; transition: opacity 0.2s; z-index: 2;
}
.image-drop-zone:hover .drop-zone-clear { opacity: 1; }
.drop-zone-clear:hover { background: #dc2626; }

/* ═══════════════════════════════════════════════════════
   Action Bar — 底部操作栏
   ═══════════════════════════════════════════════════════ */
.action-bar {
  position: sticky; bottom: 0; z-index: 2;
  padding: 16px 0 4px;
  background: linear-gradient(180deg, transparent 0%, var(--color-bg-primary) 30%, var(--color-bg-primary) 100%);
  border-top: 1px solid transparent;
  border-image: linear-gradient(90deg, transparent 0%, var(--color-brand-primary-soft) 50%, transparent 100%) 1;
  display: flex; flex-direction: column; gap: 10px;
}

/* 任务名称输入行 */
.task-name-row {
  display: flex; align-items: center; gap: 8px; padding: 0 2px;
}
.name-input-icon { color: var(--color-brand-primary); opacity: 0.4; flex-shrink: 0; }
.task-name-input {
  flex: 1; padding: 8px 12px;
  background: var(--color-surface-input);
  border: 1px solid var(--color-border-input);
  border-radius: 8px; color: var(--color-text-heading);
  font-size: 12.5px; outline: none;
  transition: border-color 0.2s, box-shadow 0.2s;
}
.task-name-input::placeholder { color: var(--color-text-placeholder); font-size: 11.5px; }
.task-name-input:focus {
  border-color: var(--color-border-focus);
  box-shadow: 0 0 0 3px var(--color-brand-primary-soft);
}

/* 按钮行 */
.action-buttons { display: flex; gap: 10px; }

/* 保存预设按钮 */
.save-preset-btn {
  padding: 10px 16px;
  background: linear-gradient(135deg, var(--color-brand-primary-soft), var(--color-surface-card));
  border: 1px solid var(--color-brand-primary-soft);
  border-radius: 8px; color: var(--color-brand-primary);
  font-size: 13px; font-weight: 600; cursor: pointer;
  transition: all 0.25s ease; white-space: nowrap;
  display: flex; align-items: center; gap: 4px;
}
.save-preset-btn:hover:not(:disabled) {
  background: var(--color-brand-primary-soft);
  border-color: var(--color-brand-primary);
  box-shadow: 0 2px 10px var(--color-brand-primary-soft);
}
.save-preset-btn:disabled { opacity: 0.4; cursor: not-allowed; }

/* 生成按钮 */
.generate-btn {
  flex: 1;
  padding: 12px 24px;
  background: linear-gradient(135deg, var(--color-brand-primary) 0%, var(--color-brand-primary-hover) 100%);
  border: none; border-radius: 10px;
  color: var(--color-text-on-brand);
  font-size: 15px; font-weight: 700;
  cursor: pointer;
  transition: all 0.3s cubic-bezier(0.4, 0, 0.2, 1);
  position: relative; overflow: hidden;
  box-shadow:
    0 4px 16px var(--color-brand-primary-soft),
    inset 0 1px 0 rgba(255, 255, 255, 0.2);
}
.generate-btn::before {
  content: '';
  position: absolute; top: 0; left: -100%;
  width: 100%; height: 100%;
  background: linear-gradient(90deg, transparent, rgba(255,255,255,0.18), transparent);
  transition: left 0.4s;
}
.generate-btn:hover:not(:disabled) {
  transform: translateY(-2px);
  box-shadow:
    0 8px 28px var(--color-brand-primary-soft),
    inset 0 1px 0 rgba(255, 255, 255, 0.25);
}
.generate-btn:hover:not(:disabled)::before { left: 100%; }
.generate-btn:active:not(:disabled) {
  transform: translateY(0);
  box-shadow: 0 2px 8px var(--color-brand-primary-soft);
}
.generate-btn:disabled { opacity: 0.5; cursor: not-allowed; box-shadow: none; }
.generate-btn:disabled::before { display: none; }

.btn-content {
  display: flex; align-items: center; justify-content: center;
  gap: 8px; position: relative; z-index: 1;
}
.btn-icon { flex-shrink: 0; }
.btn-label { letter-spacing: 0.4px; }

/* ═══════════════════════════════════════════════════════
   ComfyUI 实例下拉选择器
   ═══════════════════════════════════════════════════════ */
.instance-dropdown { position: relative; }
.instance-dropdown-trigger {
  display: flex; align-items: center; gap: 6px;
  padding: 5px 10px;
  background: var(--color-surface-input); border: 1px solid var(--color-border-input);
  border-radius: 6px; color: var(--color-text-body); font-size: 11px;
  cursor: pointer; transition: border-color 0.2s; max-width: 280px;
}
.instance-dropdown-trigger:hover { border-color: var(--color-border-focus); }
.instance-dropdown-label { flex: 1; text-align: left; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.instance-dropdown-arrow { flex-shrink: 0; color: var(--color-brand-primary); opacity: 0.5; transition: transform 0.2s; }
.instance-dropdown-arrow.open { transform: rotate(180deg); }
.instance-dropdown-backdrop { position: fixed; inset: 0; z-index: 9998; }
.instance-dropdown-menu {
  position: fixed; min-width: 220px; max-width: 300px;
  background: var(--color-bg-glass); backdrop-filter: blur(16px);
  border: 1px solid var(--color-border-default);
  border-radius: 8px; overflow: hidden; z-index: 9999;
  box-shadow: var(--shadow-lg);
  max-height: 280px; overflow-y: auto;
}
.instance-option {
  display: flex; align-items: center; gap: 8px;
  width: 100%; padding: 8px 12px; background: transparent; border: none;
  color: var(--color-text-body); font-size: 12px; cursor: pointer;
  transition: background 0.15s; text-align: left;
}
.instance-option:hover { background: var(--color-interact-hover); }
.instance-option.active { background: var(--color-brand-primary-soft); color: var(--color-brand-primary); font-weight: 600; }
.status-online { color: #4ade80; flex-shrink: 0; }
.status-offline { color: #f87171; flex-shrink: 0; }
.status-dot-auto { opacity: 0.3; flex-shrink: 0; color: var(--color-text-muted); }
.instance-hw { color: var(--color-text-muted); font-size: 10px; }
.instance-vram { color: var(--color-text-muted); font-size: 10px; margin-left: auto; }

.btn-icon-inline { vertical-align: middle; margin-right: 2px; }
.spin-icon { animation: spin 1.5s linear infinite; }
@keyframes spin { to { transform: rotate(360deg); } }
</style>
