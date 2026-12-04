<script setup lang="ts">
import { computed, ref, onMounted, toRef } from 'vue'
import { Link, Plug, Image, FileText, FolderOpen, Plus } from 'lucide-vue-next'
import { API_BASE, get } from '@/utils/request'
import { useNodeGroupedParams } from '../composables/useNodeGroupedParams'
import { imageValue } from '../composables/useNodeFormatting'
import { classTypeLabel } from '../utils/classTypeLabel'
import { resolveWidget } from '../utils/paramWidgetResolver'
import MultiSourceParamControl from '@/shared/param-sources/MultiSourceParamControl.vue'
import { getParamSources } from '@/shared/param-sources/registry'
import LoraSelectorControl from './LoraSelectorControl.vue'
import ArtistStyleTagInput from './ArtistStyleTagInput.vue'
import '@/shared/param-sources/mask'

interface ParamSchema {
  name: string
  type: string
  description?: string
  default?: any
  enum?: any[]
  format?: string
  minimum?: number
  maximum?: number
  required?: boolean
  pinnable?: boolean
  portType?: string
  group?: string
  displayOrder?: number
  classType?: string
  advanced?: boolean
}

interface Props {
  inputs: ParamSchema[]
  modelValue: Record<string, any>
  compact?: boolean
  readonly?: boolean
  connectedParams?: string[]
  pinnedParams?: string[]
  storageKey?: string
  highlightedParam?: string | null
  paramSources?: Record<string, string>
}

const props = withDefaults(defineProps<Props>(), {
  compact: false,
  readonly: false,
  connectedParams: () => [],
  pinnedParams: () => [],
  storageKey: '',
  highlightedParam: null,
  paramSources: () => ({})
})

const emit = defineEmits<{
  (e: 'update:modelValue', v: Record<string, any>): void
  (e: 'change', name: string, v: any): void
  (e: 'togglePin', paramName: string): void
  (e: 'update:paramSources', v: Record<string, string>): void
}>()

function setValue(name: string, raw: any) {
  console.log('[NodeParamForm] setValue called:', name, raw)
  const next = { ...(props.modelValue ?? {}), [name]: raw }
  emit('update:modelValue', next)
  emit('change', name, raw)
}

function isConnected(paramName: string): boolean {
  return props.connectedParams?.includes(paramName) ?? false
}

function isFieldDisabled(paramName: string): boolean {
  return props.readonly || isConnected(paramName)
}

function isMultiSource(p: ParamSchema): boolean {
  return getParamSources(p.portType || '').length > 0
}

function handleSourceChange(paramName: string, sourceId: string) {
  const next = { ...(props.paramSources ?? {}), [paramName]: sourceId }
  emit('update:paramSources', next)
}

function handleMultiSourceValue(paramName: string, value: string | null) {
  setValue(paramName, value)
}

function isParamPinned(paramName: string): boolean {
  return props.pinnedParams?.includes(paramName) ?? false
}

function togglePin(paramName: string) {
  if (isConnected(paramName)) return
  emit('togglePin', paramName)
}

/** 参数显示名：组内同名 ≥2 时追加 class_type 消歧后缀 */
function getDisplayName(p: ParamSchema, groupItems: ParamSchema[]): string {
  const dupCount = groupItems.filter(i => i.name === p.name).length
  if (dupCount < 2) return p.name
  const label = classTypeLabel(p.classType)
  if (!label) return p.name
  return `${p.name} · ${label}`
}

function widgetType(p: ParamSchema): string {
  return resolveWidget(p)
}

function typeBadge(p: ParamSchema): string {
  // 🆕 ComfyUI 实例选择器专用类型
  if (p.name === 'comfyui_instance_id') return 'instance'

  if (Array.isArray(p.enum) && p.enum.length) return 'select'

  // 优先使用 portType
  if (p.portType) {
    const pt = p.portType.toLowerCase()
    if (pt === 'image_path') return 'image'
    if (pt === 'image_array') return 'images'
    if (pt === 'file') return 'file'
    if (pt === 'lora') return 'lora'
    if (pt === 'artist_style') return 'artist_style'
    return p.portType
  }

  // 根据 format 推断
  if (p.format) {
    if (p.format === 'image_upload') return 'image'
    if (p.format === 'file_upload') return 'file'
    if (p.format === 'textarea' || p.format === 'multiline') return 'text'
  }

  // 使用 type
  const type = (p.type || '').toLowerCase()
  if (type === 'string') return 'text'
  if (type === 'integer') return 'int'
  if (type === 'boolean') return 'bool'
  if (type === 'number') return 'number'
  if (type === 'object') return 'object'
  if (type === 'array') return 'array'

  return p.type || 'text'
}

const typeColors: Record<string, string> = {
  string: '#facc15',
  text: '#facc15',
  textarea: '#facc15',
  number: '#60a5fa',
  int: '#60a5fa',
  integer: '#60a5fa',
  boolean: '#34d399',
  bool: '#34d399',
  select: '#c084fc',
  enum: '#a855f7',
  instance: '#10b981',
  object: '#fb923c',
  array: '#fb923c',
  image: '#22d3ee',
  images: '#22d3ee',
  image_path: '#22d3ee',
  image_array: '#22d3ee',
  file: '#a78bfa',
  mask: '#a855f7',
  lora_selector: '#34d399',
  artist_style: '#a855f7',
  any: '#94a3b8'
}

function badgeColor(p: ParamSchema) {
  return typeColors[typeBadge(p)] ?? typeColors.any
}

function onJsonInput(name: string, e: Event) {
  const target = e.target as HTMLTextAreaElement
  try {
    setValue(name, JSON.parse(target.value))
  } catch {
    setValue(name, target.value)
  }
}

function jsonText(v: any): string {
  if (v === undefined || v === null) return ''
  if (typeof v === 'string') return v
  try { return JSON.stringify(v, null, 2) } catch { return String(v) }
}

function onImagePick(name: string, e: Event) {
  const target = e.target as HTMLInputElement
  const file = target.files?.[0]
  if (!file) return
  uploadImageFile(file)
    .then(({ path, url }) => {
      // 落盘后只在 params 里存路径 + 展示元数据，避免几 MB base64 在节点图里反复同步
      setValue(name, { name: file.name, size: file.size, type: file.type, path, url })
    })
    .catch((err) => {
      console.error('[NodeParamForm] 上传图片失败，回退为 dataUrl:', err)
      const reader = new FileReader()
      reader.onload = () => {
        setValue(name, { name: file.name, size: file.size, type: file.type, dataUrl: reader.result })
      }
      reader.readAsDataURL(file)
    })
    .finally(() => { target.value = '' })
}

function onFilePick(name: string, e: Event) {
  const target = e.target as HTMLInputElement
  const file = target.files?.[0]
  if (!file) return
  uploadFile(file)
    .then(({ path, url }) => {
      setValue(name, { name: file.name, size: file.size, type: file.type, path, url })
    })
    .catch((err) => {
      console.error('[NodeParamForm] 上传文件失败:', err)
      // 文件类型不使用 dataUrl 兜底，直接存储文件名
      setValue(name, { name: file.name, size: file.size, type: file.type, path: '' })
    })
    .finally(() => { target.value = '' })
}

async function uploadImageFile(file: File): Promise<{ path: string; url: string }> {
  const fd = new FormData()
  fd.append('file', file)
  const res = await fetch(`${API_BASE}/api/pipeline/upload`, { method: 'POST', body: fd })
  if (!res.ok) throw new Error(`upload failed: ${res.status}`)
  const json = await res.json()
  if (!json?.success || !json?.data?.path) throw new Error(json?.error || 'invalid response')
  return { path: json.data.path as string, url: json.data.url as string }
}

async function uploadFile(file: File): Promise<{ path: string; url: string }> {
  const fd = new FormData()
  fd.append('file', file)
  const res = await fetch(`${API_BASE}/api/pipeline/upload`, { method: 'POST', body: fd })
  if (!res.ok) throw new Error(`upload failed: ${res.status}`)
  const json = await res.json()
  if (!json?.success || !json?.data?.path) throw new Error(json?.error || 'invalid response')
  return { path: json.data.path as string, url: json.data.url as string }
}

function fileValue(v: any): { name?: string; size?: number; path?: string } {
  if (!v) return {}
  if (typeof v === 'string') return { name: v.length > 40 ? v.slice(0, 37) + '...' : v, path: v }
  if (typeof v === 'object') {
    return { name: v.name, size: v.size, path: v.path || v.url || '' }
  }
  return {}
}

function clearImage(name: string) {
  setValue(name, '')
}

function clearFile(name: string) {
  setValue(name, '')
}

function onImageArrayPick(name: string, e: Event) {
  const target = e.target as HTMLInputElement
  const files = target.files
  if (!files || files.length === 0) return

  console.log('[NodeParamForm] onImageArrayPick called:', name, files.length, 'files')

  const currentArray = Array.isArray(props.modelValue?.[name]) ? props.modelValue[name] : []
  const uploads: Promise<any>[] = []

  for (let i = 0; i < files.length; i++) {
    const file = files[i]
    uploads.push(
      uploadImageFile(file)
        .then(({ path, url }) => ({ name: file.name, size: file.size, type: file.type, path, url }))
        .catch(() => new Promise<any>((resolve) => {
          const reader = new FileReader()
          reader.onload = () => resolve({ name: file.name, size: file.size, type: file.type, dataUrl: reader.result })
          reader.readAsDataURL(file)
        }))
    )
  }

  Promise.all(uploads).then(newImages => {
    const newValue = [...currentArray, ...newImages]
    setValue(name, newValue)
    target.value = ''
  })
}

function removeImageFromArray(name: string, index: number) {
  const currentArray = Array.isArray(props.modelValue?.[name]) ? props.modelValue[name] : []
  const newArray = currentArray.filter((_: any, i: number) => i !== index)
  setValue(name, newArray)
}

function imageArrayValue(v: any): any[] {
  if (!v) return []
  if (Array.isArray(v)) return v
  return [v]
}

const hasInputs = computed(() => props.inputs && props.inputs.length > 0)

// 高级参数拆分：advanced=True 的参数进折叠区
const mainInputs = computed(() => props.inputs.filter(p => !p.advanced))
const advancedInputs = computed(() => props.inputs.filter(p => p.advanced))
const hasAdvancedInputs = computed(() => advancedInputs.value.length > 0)
const advancedFormCollapsed = ref(true)

// 分组 / 排序 / 折叠状态共享逻辑（与节点卡片 pinned 预览一致）
const {
  groups: groupedInputs,
  hasGroups,
  isCollapsed: isGroupCollapsed,
  toggle: toggleGroupCollapse
} = useNodeGroupedParams<ParamSchema>(mainInputs, toRef(props, 'storageKey'))
const {
  groups: groupedAdvancedInputs,
  hasGroups: hasAdvancedGroups,
  isCollapsed: isAdvancedGroupCollapsed,
  toggle: toggleAdvancedGroupCollapse
} = useNodeGroupedParams<ParamSchema>(advancedInputs, toRef(props, 'storageKey'))

// 🆕 ComfyUI 实例列表
const comfyuiInstances = ref<any[]>([])

// 🆕 加载 ComfyUI 实例列表
async function loadComfyUIInstances() {
  try {
    const data = await get<any>('/api/settings/gpu')
    comfyuiInstances.value = (data.data || []).filter((inst: any) =>
      inst.engine_type === 'comfyui' || inst.engine_type === 'local'
    )
  } catch (e) {
    console.error('加载 ComfyUI 实例失败:', e)
  }
}

onMounted(() => {
  loadComfyUIInstances()
  // 每 30 秒刷新一次实例状态
  setInterval(loadComfyUIInstances, 30000)
})

// 🆕 获取实例选项（带状态标识）
const instanceOptions = computed(() => {
  return comfyuiInstances.value.map(inst => ({
    value: String(inst.id),
    label: inst.name,
    status: inst.comfyui_status || 'offline',
    isDefault: inst.is_default || false
  }))
})
</script>

<template>
  <div :class="['param-form', { compact }]">
    <div v-if="!hasInputs" class="empty">该节点无可配置参数</div>

    <div
      v-for="group in groupedInputs"
      :key="group.name || '__flat__'"
      class="param-group"
    >
      <div
        v-if="hasGroups && group.name"
        class="param-group-header"
        :class="{ collapsed: isGroupCollapsed(group.name) }"
        @click="toggleGroupCollapse(group.name)"
      >
        <span class="group-caret">▸</span>
        <span class="group-name">{{ group.name }}</span>
        <span class="group-count">{{ group.items.length }}</span>
      </div>

      <div v-if="!hasGroups || !group.name || !isGroupCollapsed(group.name)" class="param-group-body">
        <div
          v-for="p in group.items"
          :key="p.name"
          class="param-row"
          :class="{ connected: isConnected(p.name), highlighted: highlightedParam === p.name }"
        >
      <div class="param-head">
        <div class="param-name-group">
          <span class="param-name">{{ getDisplayName(p, group.items) }}</span>
          <span class="param-type-tag" :style="{ backgroundColor: badgeColor(p), color: '#000', borderColor: badgeColor(p) }">
            {{ typeBadge(p).toUpperCase() }}
          </span>
          <span v-if="p.required" class="required-mark">*</span>
          <span v-if="isConnected(p.name)" class="connected-badge"><component :is="Link" :size="10" /> 已连接</span>
        </div>
        <div class="param-head-actions">
          <button
            v-if="p.pinnable !== false"
            class="pin-toggle-btn"
            :class="{ active: isParamPinned(p.name), locked: isConnected(p.name) }"
            :title="isConnected(p.name) ? '已连线，不可取消暴露' : isParamPinned(p.name) ? '隐藏端口' : '暴露为端口'"
            :disabled="isConnected(p.name)"
            @click="togglePin(p.name)"
          >
            <component :is="Plug" :size="14" />
          </button>
        </div>
      </div>

      <!-- Multi-source param control (mask, etc.) -->
      <MultiSourceParamControl
        v-if="isMultiSource(p)"
        :model-value="typeof modelValue?.[p.name] === 'string' ? modelValue?.[p.name] : null"
        :port-type="p.portType || ''"
        :sibling-values="modelValue ?? {}"
        host-type="pipeline"
        :disabled="isFieldDisabled(p.name)"
        :selected-source="paramSources?.[p.name] ?? null"
        :has-upstream-connection="isConnected(p.name)"
        @update:model-value="handleMultiSourceValue(p.name, $event)"
        @update:selected-source="handleSourceChange(p.name, $event)"
      />

      <!-- LoraSelector 控件（translator 节点 LoRA 勾选） -->
      <LoraSelectorControl
        v-else-if="!isMultiSource(p) && widgetType(p) === 'lora'"
        :model-value="Array.isArray(modelValue?.[p.name]) ? modelValue?.[p.name] : []"
        :disabled="isFieldDisabled(p.name)"
        @update:model-value="setValue(p.name, $event)"
      />

      <!-- ArtistStyleTagInput 控件（Anima 画师标签选择） -->
      <ArtistStyleTagInput
        v-else-if="!isMultiSource(p) && widgetType(p) === 'artist_style'"
        :model-value="Array.isArray(modelValue?.[p.name]) ? modelValue?.[p.name] : []"
        :disabled="isFieldDisabled(p.name)"
        @update:model-value="setValue(p.name, $event)"
      />

      <!-- enum / select -->
      <select
        v-if="!isMultiSource(p) && widgetType(p) === 'select'"
        :value="modelValue?.[p.name] ?? p.default ?? ''"
        :disabled="isFieldDisabled(p.name)"
        class="field"
        @change="setValue(p.name, ($event.target as HTMLSelectElement).value)"
      >
        <option v-if="!p.required" value="">— 未设置 —</option>
        <option
          v-for="opt in p.enum"
          :key="typeof opt === 'object' ? opt.value : String(opt)"
          :value="typeof opt === 'object' ? opt.value : opt"
        >{{ typeof opt === 'object' ? opt.label : opt }}</option>
      </select>

      <!-- 🆕 ComfyUI 实例选择器 -->
      <select
        v-else-if="!isMultiSource(p) && widgetType(p) === 'instance'"
        :value="modelValue?.[p.name] ?? p.default ?? ''"
        :disabled="isFieldDisabled(p.name)"
        class="field instance-selector"
        @change="setValue(p.name, ($event.target as HTMLSelectElement).value || null)"
      >
        <option value="">自动选择（使用默认实例）</option>
        <option
          v-for="opt in instanceOptions"
          :key="opt.value"
          :value="opt.value"
          :class="{ 'offline': opt.status !== 'online' }"
        >
          {{ opt.label }}{{ opt.status !== 'online' ? ' [离线]' : '' }}{{ opt.isDefault ? ' [默认]' : '' }}
        </option>
      </select>

      <!-- boolean -->
      <label
        v-else-if="!isMultiSource(p) && widgetType(p) === 'boolean'"
        class="boolean-switch"
        :data-checked="!!modelValue?.[p.name]"
      >
        <input
          type="checkbox"
          :checked="!!modelValue?.[p.name]"
          :disabled="isFieldDisabled(p.name)"
          @change="setValue(p.name, ($event.target as HTMLInputElement).checked)"
        />
        <span class="boolean-switch__track"><span class="boolean-switch__thumb" /></span>
        <span class="boolean-switch__label">{{ modelValue?.[p.name] ? 'true' : 'false' }}</span>
      </label>

      <!-- number -->
      <input
        v-else-if="!isMultiSource(p) && widgetType(p) === 'number'"
        type="number"
        :value="modelValue?.[p.name] ?? p.default ?? ''"
        :min="p.minimum"
        :max="p.maximum"
        :disabled="isFieldDisabled(p.name)"
        :placeholder="p.default !== undefined ? String(p.default) : '输入数字'"
        class="field"
        @input="setValue(p.name, ($event.target as HTMLInputElement).valueAsNumber)"
      />

      <!-- textarea -->
      <textarea
        v-else-if="!isMultiSource(p) && widgetType(p) === 'textarea'"
        :value="modelValue?.[p.name] ?? p.default ?? ''"
        :disabled="isFieldDisabled(p.name)"
        rows="3"
        :placeholder="p.description || '输入文本'"
        class="field textarea"
        @input="setValue(p.name, ($event.target as HTMLTextAreaElement).value)"
      />

      <!-- image upload -->
      <div v-else-if="!isMultiSource(p) && widgetType(p) === 'image'" class="image-upload">
        <label class="image-pick">
          <input
            type="file"
            accept="image/*"
            :disabled="isFieldDisabled(p.name)"
            class="hidden-input"
            @change="onImagePick(p.name, $event)"
          />
          <div v-if="imageValue(modelValue?.[p.name]).src" class="image-preview">
            <img :src="imageValue(modelValue?.[p.name]).src" alt="preview" />
          </div>
          <div v-else class="image-placeholder">
            <span class="pick-icon"><component :is="Image" :size="22" /></span>
            <span>点击选择图片 / URL</span>
          </div>
        </label>
        <div v-if="imageValue(modelValue?.[p.name]).name" class="image-meta">
          <span class="image-name">{{ imageValue(modelValue?.[p.name]).name }}</span>
          <button v-if="!isFieldDisabled(p.name)" class="image-clear" @click.prevent="clearImage(p.name)">移除</button>
        </div>
        <input
          type="text"
          :value="typeof modelValue?.[p.name] === 'string' ? modelValue?.[p.name] : ''"
          :disabled="isFieldDisabled(p.name)"
          placeholder="或填写 URL / 路径"
          class="field"
          @input="setValue(p.name, ($event.target as HTMLInputElement).value)"
        />
      </div>

      <!-- file upload -->
      <div v-else-if="!isMultiSource(p) && widgetType(p) === 'file'" class="file-upload">
        <label class="file-pick">
          <input
            type="file"
            :disabled="isFieldDisabled(p.name)"
            class="hidden-input"
            @change="onFilePick(p.name, $event)"
          />
          <div v-if="fileValue(modelValue?.[p.name]).name" class="file-selected">
            <span class="file-icon"><component :is="FileText" :size="24" /></span>
            <div class="file-info">
              <span class="file-name">{{ fileValue(modelValue?.[p.name]).name }}</span>
              <span v-if="fileValue(modelValue?.[p.name]).size" class="file-size">
                {{ (fileValue(modelValue?.[p.name]).size! / 1024).toFixed(1) }} KB
              </span>
            </div>
          </div>
          <div v-else class="file-placeholder">
            <span class="pick-icon"><component :is="FolderOpen" :size="22" /></span>
            <span>点击选择文件</span>
          </div>
        </label>
        <div v-if="fileValue(modelValue?.[p.name]).name" class="file-meta">
          <button v-if="!isFieldDisabled(p.name)" class="file-clear" @click.prevent="clearFile(p.name)">移除</button>
        </div>
        <input
          type="text"
          :value="typeof modelValue?.[p.name] === 'string' ? modelValue?.[p.name] : ''"
          :disabled="isFieldDisabled(p.name)"
          placeholder="或填写文件路径"
          class="field"
          @input="setValue(p.name, ($event.target as HTMLInputElement).value)"
        />
      </div>

      <!-- image array upload -->
      <div v-else-if="!isMultiSource(p) && widgetType(p) === 'image_array'" class="image-array-upload">
        <div class="image-array-grid">
          <div
            v-for="(img, idx) in imageArrayValue(modelValue?.[p.name])"
            :key="idx"
            class="image-array-item"
          >
            <img :src="imageValue(img).src" alt="preview" />
            <button
              v-if="!isFieldDisabled(p.name)"
              class="image-array-remove"
              @click.prevent="removeImageFromArray(p.name, idx)"
            >
              ✕
            </button>
          </div>
          <label class="image-array-add">
            <input
              type="file"
              accept="image/*"
              multiple
              :disabled="isFieldDisabled(p.name)"
              class="hidden-input"
              @change="onImageArrayPick(p.name, $event)"
            />
            <span class="add-icon"><component :is="Plus" :size="20" /></span>
            <span>添加图片</span>
          </label>
        </div>
        <div v-if="p.description" class="image-array-hint">{{ p.description }}</div>
      </div>

      <!-- json (object/array) -->
      <textarea
        v-else-if="!isMultiSource(p) && widgetType(p) === 'json'"
        :value="jsonText(modelValue?.[p.name] ?? p.default)"
        :disabled="isFieldDisabled(p.name)"
        rows="4"
        placeholder="JSON 格式"
        class="field textarea mono"
        @input="onJsonInput(p.name, $event)"
      />

      <!-- 默认 text -->
      <textarea
        v-else-if="!isMultiSource(p) && widgetType(p) === 'text'"
        :value="modelValue?.[p.name] ?? p.default ?? ''"
        :disabled="isFieldDisabled(p.name)"
        rows="3"
        :placeholder="p.description || '输入文本'"
        class="field textarea"
        @input="setValue(p.name, ($event.target as HTMLTextAreaElement).value)"
      />

      <!-- 兜底：未识别的类型 -->
      <input
        v-else-if="!isMultiSource(p)"
        :value="modelValue?.[p.name] ?? p.default ?? ''"
        type="text"
        :disabled="isFieldDisabled(p.name)"
        :placeholder="p.description || '输入值'"
        class="field"
        @input="setValue(p.name, ($event.target as HTMLInputElement).value)"
      />

      <div v-if="p.description" class="param-desc">{{ p.description }}</div>
        </div>
      </div>
    </div>

    <!-- 高级参数区域（advanced=True，默认折叠） -->
    <div v-if="hasAdvancedInputs" class="param-group param-group-advanced">
      <div class="advanced-section-header" @click="advancedFormCollapsed = !advancedFormCollapsed">
        <span class="advanced-caret">{{ advancedFormCollapsed ? '▸' : '▾' }}</span>
        <span class="advanced-label">高级参数</span>
        <span class="advanced-count">{{ advancedInputs.length }}</span>
      </div>
      <template v-if="!advancedFormCollapsed">
        <div v-for="p in advancedInputs" :key="'adv-' + p.name" class="param-row">
          <div class="param-head">
            <div class="param-name-group">
              <span class="param-name">{{ getDisplayName(p, advancedInputs) }}</span>
              <span class="param-type-tag" :style="{ backgroundColor: badgeColor(p), color: '#000', borderColor: badgeColor(p) }">
                {{ typeBadge(p).toUpperCase() }}
              </span>
            </div>
            <div class="param-head-actions">
              <button
                v-if="p.pinnable !== false"
                class="pin-toggle-btn"
                :class="{ active: isParamPinned(p.name), locked: isConnected(p.name) }"
                :title="isConnected(p.name) ? '已连线，不可取消暴露' : isParamPinned(p.name) ? '隐藏端口' : '暴露为端口'"
                :disabled="isConnected(p.name)"
                @click="togglePin(p.name)"
              ><component :is="Plug" :size="14" /></button>
            </div>
          </div>
          <MultiSourceParamControl
            v-if="isMultiSource(p)"
            :model-value="typeof modelValue?.[p.name] === 'string' ? modelValue?.[p.name] : null"
            :port-type="p.portType || ''"
            :sibling-values="modelValue ?? {}"
            host-type="pipeline"
            :disabled="isFieldDisabled(p.name)"
            :selected-source="paramSources?.[p.name] ?? null"
            :has-upstream-connection="isConnected(p.name)"
            @update:model-value="handleMultiSourceValue(p.name, $event)"
            @update:selected-source="handleSourceChange(p.name, $event)"
          />
          <select
            v-if="!isMultiSource(p) && widgetType(p) === 'select'"
            :value="modelValue?.[p.name] ?? p.default ?? ''"
            :disabled="isFieldDisabled(p.name)"
            class="field"
            @change="setValue(p.name, ($event.target as HTMLSelectElement).value)"
          >
            <option v-if="!p.required" value="">— 未设置 —</option>
            <option v-for="opt in p.enum" :key="typeof opt === 'object' ? opt.value : String(opt)" :value="typeof opt === 'object' ? opt.value : opt">
              {{ typeof opt === 'object' ? opt.label : opt }}
            </option>
          </select>
          <textarea
            v-else-if="!isMultiSource(p) && widgetType(p) === 'textarea'"
            :value="modelValue?.[p.name] ?? p.default ?? ''"
            :disabled="isFieldDisabled(p.name)"
            rows="3" :placeholder="p.description || '输入文本'"
            class="field textarea"
            @input="setValue(p.name, ($event.target as HTMLTextAreaElement).value)"
          />
          <input
            v-else-if="!isMultiSource(p) && widgetType(p) === 'number'"
            :value="modelValue?.[p.name] ?? p.default ?? ''"
            type="number"
            :min="p.minimum" :max="p.maximum"
            :disabled="isFieldDisabled(p.name)"
            class="field"
            @input="setValue(p.name, Number(($event.target as HTMLInputElement).value))"
          />
          <input
            v-else-if="!isMultiSource(p)"
            :value="modelValue?.[p.name] ?? p.default ?? ''"
            type="text"
            :disabled="isFieldDisabled(p.name)"
            :placeholder="p.description || '输入值'"
            class="field"
            @input="setValue(p.name, ($event.target as HTMLInputElement).value)"
          />
          <div v-if="p.description" class="param-desc">{{ p.description }}</div>
        </div>
      </template>
    </div>
  </div>
</template>

<style scoped>
.param-form {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.param-form.compact {
  gap: 6px;
}

.param-group {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

/* 高级参数区域 —— 低调、折叠、不与主参数抢视觉权重 */
.param-group-advanced {
  border-top: 1px dashed var(--color-border-divider);
  padding-top: 8px;
  margin-top: 4px;
  opacity: 0.8;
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

.param-group-header {
  display: flex;
  align-items: center;
  gap: 6px;
  padding: 6px 10px;
  background: var(--color-brand-primary-soft);
  border: 1px solid var(--color-primary-border);
  border-left: 3px solid var(--color-primary-border);
  border-radius: 5px;
  cursor: pointer;
  user-select: none;
  font-size: 11px;
  font-weight: 700;
  color: var(--color-brand-primary);
  letter-spacing: 0.05em;
  transition: all 0.15s;
}

.param-group-header:hover {
  background: var(--color-interact-hover);
  border-color: var(--color-primary-border);
}

.group-caret {
  display: inline-block;
  transition: transform 0.15s;
  transform: rotate(90deg);
  font-size: 10px;
  color: var(--color-brand-primary);
}

.param-group-header.collapsed .group-caret {
  transform: rotate(0deg);
}

.group-name {
  flex: 1;
  text-transform: uppercase;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.group-count {
  font-size: 9px;
  font-family: 'JetBrains Mono', 'Courier New', monospace;
  padding: 1px 6px;
  border-radius: 3px;
  background: var(--color-brand-primary-soft);
  color: var(--color-brand-primary);
}

.param-group-body {
  display: flex;
  flex-direction: column;
  gap: 8px;
  padding-left: 4px;
}

.compact .param-group-body {
  gap: 4px;
}

.empty {
  font-size: 12px;
  color: var(--color-text-muted);
  text-align: center;
  padding: 16px 0;
}

.param-row {
  display: flex;
  flex-direction: column;
  gap: 6px;
  background: var(--color-surface-card);
  border: 1px solid var(--color-border-card);
  border-radius: 8px;
  padding: 10px 12px;
  transition: border-color 0.15s;
}

.param-row.connected {
  background: var(--color-brand-primary-soft);
  border-color: var(--color-primary-border);
}

.param-row.highlighted {
  background: var(--color-brand-primary-soft);
  border-color: var(--color-primary-border);
  box-shadow: 0 0 0 2px var(--color-interact-focus-ring);
  animation: highlight-pulse 1.5s ease-in-out infinite;
}

@keyframes highlight-pulse {
  0%, 100% {
    box-shadow: 0 0 0 2px var(--color-interact-focus-ring);
  }
  50% {
    box-shadow: 0 0 0 4px var(--color-interact-focus-ring);
  }
}

.param-row:focus-within {
  border-color: var(--color-border-focus);
  box-shadow: 0 0 0 1px var(--color-primary-soft);
}

.compact .param-row {
  padding: 6px 8px;
  gap: 4px;
}

.param-head {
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
  flex-wrap: wrap;
}

.param-name {
  font-size: 12px;
  font-weight: 600;
  color: var(--color-text-heading);
  letter-spacing: 0.02em;
  word-break: break-all;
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
  box-shadow: var(--shadow-sm);
}

.required-mark {
  color: var(--color-status-error);
  margin-left: 2px;
}

.connected-badge {
  font-size: 10px;
  color: var(--color-brand-primary);
  margin-left: 6px;
  padding: 1px 4px;
  border-radius: 3px;
  background: var(--color-brand-primary-soft);
  border: 1px solid var(--color-primary-border);
}

.param-head-actions {
  display: flex;
  align-items: center;
  gap: 8px;
}

.pin-toggle-btn {
  width: 24px;
  height: 24px;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  border-radius: 4px;
  border: 1px solid var(--color-border-default);
  background: var(--color-bg-input);
  color: var(--color-text-secondary);
  font-size: 12px;
  cursor: pointer;
  transition: all 0.15s;
}

.pin-toggle-btn:hover {
  background: var(--color-brand-primary-soft);
  border-color: var(--color-primary-border);
  color: var(--color-brand-primary);
  transform: scale(1.1);
}

.pin-toggle-btn.active {
  background: var(--color-brand-primary-soft);
  border-color: var(--color-primary-border);
  color: var(--color-brand-primary);
}

.pin-toggle-btn.locked {
  background: var(--color-status-info-soft);
  border-color: var(--color-status-info-border);
  color: var(--color-status-info);
  cursor: not-allowed;
  opacity: 1;
}

.field {
  width: 100%;
  background: var(--color-surface-input);
  border: 1px solid var(--color-border-input);
  border-radius: 6px;
  color: var(--color-text-heading);
  font-size: 12px;
  padding: 7px 9px;
  transition: all 0.15s;
  font-family: 'Inter', 'Segoe UI', sans-serif;
}

.field:focus {
  outline: none;
  border-color: var(--color-border-focus);
  background: var(--color-surface-input-hover);
  box-shadow: 0 0 0 2px var(--color-interact-focus-ring);
}

.field:disabled {
  opacity: 0.6;
  cursor: not-allowed;
}

.field.textarea {
  resize: vertical;
  line-height: 1.5;
  min-height: 60px;
  max-height: 600px;
  max-width: 600px;
  overflow: auto;
}

.field.mono {
  font-family: 'JetBrains Mono', 'Courier New', monospace;
  font-size: 11px;
}

select.field {
  appearance: none;
  background-image:
    linear-gradient(45deg, transparent 50%, var(--color-brand-primary) 50%),
    linear-gradient(135deg, var(--color-brand-primary) 50%, transparent 50%);
  background-position:
    calc(100% - 14px) calc(50% - 2px),
    calc(100% - 9px) calc(50% - 2px);
  background-size: 5px 5px;
  background-repeat: no-repeat;
  padding-right: 26px;
  cursor: pointer;
}

/* 🆕 实例选择器样式 */
.field.instance-selector {
  border-left: 3px solid var(--color-status-success);
  background: var(--color-status-success-soft);
}

.field.instance-selector option.offline {
  color: var(--color-status-error);
  font-style: italic;
}

.field.instance-selector:focus {
  border-left-color: var(--color-status-success);
  box-shadow: 0 0 0 2px var(--color-status-success-soft);
}

/* ── Boolean Switch ── */
.boolean-switch {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  cursor: pointer;
  user-select: none;
}

.boolean-switch input {
  display: none;
}

.boolean-switch__track {
  width: 42px;
  height: 24px;
  border-radius: 999px;
  border: 1px solid var(--boolean-switch-off-border);
  background: var(--boolean-switch-off-bg);
  position: relative;
  flex-shrink: 0;
  transition: background-color 160ms ease, border-color 160ms ease, box-shadow 160ms ease;
}

.boolean-switch__thumb {
  position: absolute;
  top: 1px;
  left: 1px;
  width: 20px;
  height: 20px;
  border-radius: 999px;
  background: var(--boolean-switch-knob-bg);
  box-shadow: var(--boolean-switch-knob-shadow);
  transition: transform 160ms ease;
}

.boolean-switch[data-checked="true"] .boolean-switch__track {
  background: var(--boolean-switch-on-bg);
  border-color: var(--boolean-switch-on-border);
}

.boolean-switch[data-checked="true"] .boolean-switch__thumb {
  transform: translateX(18px);
}

.boolean-switch:focus-within {
  outline: none;
  box-shadow: 0 0 0 3px var(--boolean-switch-focus);
  border-radius: 999px;
}

.boolean-switch__label {
  font-size: 11px;
  font-family: 'JetBrains Mono', 'Courier New', monospace;
  color: var(--color-text-muted);
}

.param-desc {
  font-size: 10px;
  color: var(--color-text-muted);
  line-height: 1.4;
}

/* image upload */
.image-upload {
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.hidden-input {
  display: none;
}

.image-pick {
  display: block;
  cursor: pointer;
  border: 1px dashed var(--color-border-card);
  border-radius: 6px;
  background: var(--color-surface-muted);
  transition: all 0.15s;
  overflow: hidden;
}

.image-pick:hover {
  border-color: var(--color-border-focus);
  background: var(--color-brand-primary-soft);
}

.image-placeholder {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 4px;
  padding: 20px;
  color: var(--color-text-muted);
  font-size: 11px;
}

.pick-icon {
  font-size: 22px;
}

.image-preview {
  display: block;
  position: relative;
  width: 100%;
  max-height: 160px;
  overflow: hidden;
}

.image-preview img {
  display: block;
  width: 100%;
  max-height: 160px;
  object-fit: contain;
  background: var(--color-surface-muted);
}

.image-meta {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 6px;
  font-size: 10px;
  color: var(--color-text-muted);
}

.image-name {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  font-family: 'JetBrains Mono', 'Courier New', monospace;
  flex: 1;
  min-width: 0;
}

.image-clear {
  background: transparent;
  border: 1px solid var(--color-status-error-border);
  color: var(--color-status-error);
  border-radius: 4px;
  padding: 2px 8px;
  font-size: 10px;
  cursor: pointer;
  transition: all 0.15s;
}

.image-clear:hover {
  background: var(--color-status-error-soft);
}

/* file upload */
.file-upload {
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.file-pick {
  display: block;
  cursor: pointer;
  border: 1px dashed var(--color-border-card);
  border-radius: 6px;
  background: var(--color-surface-muted);
  transition: all 0.15s;
  overflow: hidden;
}

.file-pick:hover {
  border-color: var(--color-border-focus);
  background: var(--color-brand-primary-soft);
}

.file-placeholder {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 4px;
  padding: 20px;
  color: var(--color-text-muted);
  font-size: 11px;
}

.file-selected {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 12px;
  background: var(--color-brand-primary-soft);
}

.file-icon {
  font-size: 24px;
  flex-shrink: 0;
}

.file-info {
  display: flex;
  flex-direction: column;
  gap: 2px;
  flex: 1;
  min-width: 0;
}

.file-name {
  font-size: 12px;
  font-weight: 600;
  color: var(--color-text-heading);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  font-family: 'JetBrains Mono', 'Courier New', monospace;
}

.file-size {
  font-size: 10px;
  color: var(--color-text-muted);
  font-family: 'JetBrains Mono', 'Courier New', monospace;
}

.file-meta {
  display: flex;
  align-items: center;
  justify-content: flex-end;
  gap: 6px;
}

.file-clear {
  background: transparent;
  border: 1px solid var(--color-status-error-border);
  color: var(--color-status-error);
  border-radius: 4px;
  padding: 2px 8px;
  font-size: 10px;
  cursor: pointer;
  transition: all 0.15s;
}

.file-clear:hover {
  background: var(--color-status-error-soft);
}

/* image array upload */
.image-array-upload {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.image-array-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(80px, 1fr));
  gap: 8px;
}

.image-array-item {
  position: relative;
  aspect-ratio: 1;
  border-radius: 6px;
  overflow: hidden;
  border: 1px solid var(--color-border-card);
  background: var(--color-surface-muted);
}

.image-array-item img {
  width: 100%;
  height: 100%;
  object-fit: cover;
}

.image-array-remove {
  position: absolute;
  top: 4px;
  right: 4px;
  width: 20px;
  height: 20px;
  display: flex;
  align-items: center;
  justify-content: center;
  background: var(--color-status-error);
  color: var(--color-text-on-brand);
  border: none;
  border-radius: 50%;
  font-size: 12px;
  cursor: pointer;
  transition: all 0.15s;
  opacity: 0;
}

.image-array-item:hover .image-array-remove {
  opacity: 1;
}

.image-array-remove:hover {
  filter: brightness(1.2);
  transform: scale(1.1);
}

.image-array-add {
  aspect-ratio: 1;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 4px;
  border: 1px dashed var(--color-border-card);
  border-radius: 6px;
  background: var(--color-surface-muted);
  cursor: pointer;
  transition: all 0.15s;
  font-size: 10px;
  color: var(--color-text-muted);
}

.image-array-add:hover {
  border-color: var(--color-border-focus);
  background: var(--color-brand-primary-soft);
  color: var(--color-brand-primary);
}

.add-icon {
  font-size: 20px;
}

.image-array-hint {
  font-size: 10px;
  color: var(--color-text-muted);
  line-height: 1.4;
}
</style>
