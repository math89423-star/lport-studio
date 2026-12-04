<script setup lang="ts">
import { ref, computed, watch } from 'vue'
import { resolveIcon } from '@/composables/useIcon'
import { Star, X, Image, RefreshCw, Upload, Download, Trash2, Inbox, AlertTriangle, ChevronDown, ChevronRight, Save, Settings, Check, Zap, Pencil, Cloud, Monitor, CircleCheck } from 'lucide-vue-next'
import type { TemplateCard, ExposedParam } from '../types'
import {
  ENGINE_SCOPE_OPTIONS, MEDIA_TYPE_OPTIONS, TASK_TYPE_OPTIONS, MODEL_FAMILY_OPTIONS,
  type EngineScope, type MediaType, type TaskType
} from '../types'
import { useParamPresets } from '@/shared/presets/useParamPresets'
import PresetSaveDialog from '@/shared/presets/PresetSaveDialog.vue'
import PresetManageDialog from '@/shared/presets/PresetManageDialog.vue'

interface Props {
  template: TemplateCard
}

const props = defineProps<Props>()
const emit = defineEmits<{
  close: []
  quickTry: [templateId: string]
  restore: [templateId: string]
  switchSchema: [templateId: string, schemaId: string]
  deleteSchema: [templateId: string, schemaId: string]
  downloadComponent: [templateId: string, component: string]
  downloadSchema: [templateId: string, schemaId: string]
  replaceApiWorkflow: [templateId: string, file: File]
  replaceFrontendWorkflow: [templateId: string, file: File]
  uploadSchema: [templateId: string, file: File]
  uploadThumbnail: [templateId: string, file: File]
  updateMetadata: [templateId: string, metadata: Record<string, any>]
}>()

const activeTab = ref<'params' | 'api-workflow' | 'frontend-workflow'>('params')
const selectedParam = ref<ExposedParam | null>(null)
const expandedGroups = ref<Set<string>>(new Set())
const thumbnailCacheBuster = ref(Date.now())

// 预设管理
const currentSchemaId = computed(() => {
  const defaultSchema = props.template.paramSchemas?.find(s => s.isDefault)
  return defaultSchema?.id || ''
})

const {
  presets,
  loading: presetsLoading,
  selectedPresetId,
  selectedPreset,
  loadPresets,
  savePreset,
  deletePreset,
  setDefault,
  exportPreset,
  importPreset,
} = useParamPresets(currentSchemaId.value)

// 监听参数单变化，重新加载预设
watch(() => currentSchemaId.value, (newId) => {
  if (newId) {
    loadPresets(newId)
  }
}, { immediate: true })

// 预设管理对话框状态
const showSaveDialog = ref(false)
const showManageDialog = ref(false)

// 从 exposedParams 的默认值构建 params_data（用于保存为新预设）
const currentParamValues = computed(() => {
  const values: Record<string, any> = {}
  if (props.template.exposedParams) {
    for (const param of props.template.exposedParams) {
      if (param.key && param.default !== undefined) {
        values[param.key] = param.default
      }
    }
  }
  return values
})

// 编辑状态
const isEditing = ref(false)
const editName = ref('')
const editDescription = ref('')
const editCategory = ref('')
const editEngineScope = ref<EngineScope>('local')
const editMediaType = ref<MediaType>('image')
const editTaskType = ref<TaskType>('txt2img')
const editModelFamily = ref<string>('')

const editTaskTypeOptions = computed(() => TASK_TYPE_OPTIONS[editMediaType.value] || [])

watch(editMediaType, (mt) => {
  const opts = TASK_TYPE_OPTIONS[mt] || []
  if (!opts.find(o => o.value === editTaskType.value)) {
    editTaskType.value = opts[0]?.value || 'custom' as TaskType
  }
})

watch(() => props.template, (t) => {
  editName.value = t.name
  editDescription.value = t.description || ''
  editCategory.value = t.category || ''
  editEngineScope.value = (t as any).engineScope || 'local'
  editMediaType.value = (t as any).mediaType || 'image'
  editTaskType.value = (t as any).taskType || 'txt2img'
  editModelFamily.value = (t as any).modelFamily || (t as any).model_family || ''
}, { immediate: true })

function startEditing() {
  editName.value = props.template.name
  editDescription.value = props.template.description || ''
  editCategory.value = props.template.category || ''
  editEngineScope.value = (props.template as any).engineScope || 'local'
  editMediaType.value = (props.template as any).mediaType || 'image'
  editTaskType.value = (props.template as any).taskType || 'txt2img'
  editModelFamily.value = (props.template as any).modelFamily || (props.template as any).model_family || ''
  isEditing.value = true
}

function cancelEditing() {
  isEditing.value = false
}

function saveMetadata() {
  const metadata: Record<string, any> = {}
  if (editName.value !== props.template.name) metadata.name = editName.value
  if (editDescription.value !== (props.template.description || '')) metadata.description = editDescription.value
  if (editCategory.value !== (props.template.category || '')) metadata.category = editCategory.value
  if (editEngineScope.value !== ((props.template as any).engineScope || 'local')) metadata.engine_scope = editEngineScope.value
  if (editMediaType.value !== ((props.template as any).mediaType || 'image')) metadata.media_type = editMediaType.value
  if (editTaskType.value !== ((props.template as any).taskType || 'txt2img')) metadata.task_type = editTaskType.value
  if (editModelFamily.value !== ((props.template as any).modelFamily || (props.template as any).model_family || '')) metadata.model_family = editModelFamily.value || null
  if (Object.keys(metadata).length > 0) {
    emit('updateMetadata', props.template.id, metadata)
  }
  isEditing.value = false
}

function handleThumbnailUpload(event: Event) {
  const input = event.target as HTMLInputElement
  const file = input.files?.[0]
  if (!file) return
  emit('uploadThumbnail', props.template.id, file)
  thumbnailCacheBuster.value = Date.now()
  input.value = ''
}

const thumbnailUrl = computed(() => {
  const base = props.template.thumbnail
  if (!base) return ''
  const separator = base.includes('?') ? '&' : '?'
  return `${base}${separator}t=${thumbnailCacheBuster.value}`
})

watch(() => props.template.id, () => {
  thumbnailCacheBuster.value = Date.now()
})

const groupedParams = computed(() => {
  if (!props.template.exposedParams || props.template.exposedParams.length === 0) {
    return []
  }

  const sortedParams = [...props.template.exposedParams].sort((a, b) => {
    const orderA = a.display_order ?? 999999
    const orderB = b.display_order ?? 999999
    return orderA - orderB
  })

  const groups = new Map<string, ExposedParam[]>()
  sortedParams.forEach(param => {
    const groupName = param.group || '未分组'
    if (!groups.has(groupName)) {
      groups.set(groupName, [])
    }
    groups.get(groupName)!.push(param)
  })

  const result = Array.from(groups.entries()).map(([name, params]) => ({
    name,
    params
  }))

  if (result.length > 0 && expandedGroups.value.size === 0) {
    expandedGroups.value.add(result[0].name)
  }

  return result
})

function viewParamDetail(param: ExposedParam) {
  selectedParam.value = param
}

function closeParamDetail() {
  selectedParam.value = null
}

// ---- 预设操作 ----

function selectPreset(presetId: string) {
  selectedPresetId.value = presetId
}

async function handleSavePreset(data: {
  name: string
  description: string
  tags: string[]
  thumbnailUrl?: string
  isDefault: boolean
}) {
  try {
    await savePreset(data.name, currentParamValues.value, {
      description: data.description,
      tags: data.tags,
      thumbnailUrl: data.thumbnailUrl,
      isDefault: data.isDefault,
    })
    showSaveDialog.value = false
  } catch (e) {
    console.error('保存预设失败:', e)
  }
}

async function handleDeletePreset(presetId: string) {
  try {
    const preset = presets.value.find(p => p.id === presetId)
    if (confirm('确定要删除预设「' + (preset?.name || '') + '」吗？')) {
      await deletePreset(presetId)
    }
  } catch (e) {
    console.error('删除预设失败:', e)
  }
}

async function handleSetDefault(presetId: string) {
  try {
    await setDefault(presetId)
  } catch (e) {
    console.error('设为默认失败:', e)
  }
}

async function handleImportPreset(file: File) {
  try {
    await importPreset(file)
  } catch (e) {
    console.error('导入预设失败:', e)
  }
}

function getParamDisplayValue(param: ExposedParam): string {
  if (selectedPreset.value && selectedPreset.value.params_data[param.key] !== undefined) {
    const val = selectedPreset.value.params_data[param.key]
    return String(typeof val === 'object' ? JSON.stringify(val) : val)
  }
  return String(param.default ?? '未设置')
}

function toggleGroup(groupName: string) {
  if (expandedGroups.value.has(groupName)) {
    expandedGroups.value.delete(groupName)
  } else {
    expandedGroups.value.add(groupName)
  }
}

function getParamTypeName(type: string): string {
  const typeMap: Record<string, string> = {
    'text': '文本', 'number': '数字', 'slider': '滑块', 'seed': '种子',
    'combo': '下拉选择', 'asset_select': '资产选择', 'image_upload': '图片上传', 'boolean': '开关'
  }
  return typeMap[type] || type
}

function handleFileUpload(event: Event, type: 'api' | 'frontend' | 'schema') {
  const input = event.target as HTMLInputElement
  const file = input.files?.[0]
  if (!file) return

  if (type === 'api') {
    emit('replaceApiWorkflow', props.template.id, file)
  } else if (type === 'frontend') {
    emit('replaceFrontendWorkflow', props.template.id, file)
  } else {
    emit('uploadSchema', props.template.id, file)
  }
  input.value = ''
}
</script>

<template>
  <div class="modal-overlay" @click.self="emit('close')">
    <div class="modal-container">
      <!-- 头部 -->
      <div class="modal-header">
        <div class="header-content" v-if="!isEditing">
          <h2 class="modal-title">{{ template.name }}</h2>
          <p class="modal-subtitle">{{ template.description || '暂无描述' }}</p>
        </div>
        <div class="header-content" v-else>
          <input v-model="editName" class="edit-title-input" placeholder="模板名称" />
          <textarea v-model="editDescription" class="edit-desc-input" placeholder="模板描述" rows="2"></textarea>
          <div class="edit-group-row">
            <select v-model="editEngineScope" class="edit-select">
              <option v-for="opt in ENGINE_SCOPE_OPTIONS" :key="opt.value" :value="opt.value"><component :is="resolveIcon(opt.icon)" :size="14" class="tab-icon" /> {{ opt.label }}</option>
            </select>
            <select v-model="editMediaType" class="edit-select">
              <option v-for="opt in MEDIA_TYPE_OPTIONS" :key="opt.value" :value="opt.value"><component :is="resolveIcon(opt.icon)" :size="14" class="tab-icon" /> {{ opt.label }}</option>
            </select>
            <select v-model="editTaskType" class="edit-select">
              <option v-for="opt in editTaskTypeOptions" :key="opt.value" :value="opt.value">{{ opt.label }}</option>
            </select>
          </div>
          <div class="edit-row" v-if="editEngineScope !== 'cloud'">
            <label class="edit-label">模型族</label>
            <select v-model="editModelFamily" class="edit-select">
              <option v-for="opt in MODEL_FAMILY_OPTIONS" :key="opt.value" :value="opt.value">{{ opt.label }}</option>
            </select>
          </div>
        </div>
        <div class="header-actions-row">
          <template v-if="!isEditing">
            <button @click="startEditing" class="edit-btn" title="编辑详情"><component :is="Pencil" :size="16" /></button>
            <span v-if="template.isBuiltin" class="builtin-badge"><component :is="Star" :size="14" /> 内置模板</span>
          </template>
          <template v-else>
            <button @click="saveMetadata" class="save-btn">保存</button>
            <button @click="cancelEditing" class="cancel-btn">取消</button>
          </template>
          <button @click="emit('close')" class="close-btn"><component :is="X" :size="20" /></button>
        </div>
      </div>

      <!-- 标签页导航 -->
      <div class="tab-nav">
        <button
          :class="['tab-btn', { active: activeTab === 'params' }]"
          @click="activeTab = 'params'"
        >
          参数面单 ({{ template.paramSchemas?.length || 0 }})
        </button>
        <button
          :class="['tab-btn', { active: activeTab === 'api-workflow' }]"
          @click="activeTab = 'api-workflow'"
        >
          API 工作流
          <span v-if="template.hasApiWorkflow" class="status-dot green"></span>
          <span v-else class="status-dot gray"></span>
        </button>
        <button
          :class="['tab-btn', { active: activeTab === 'frontend-workflow' }]"
          @click="activeTab = 'frontend-workflow'"
        >
          前端工作流
          <span v-if="template.hasFrontendWorkflow" class="status-dot green"></span>
          <span v-else class="status-dot gray"></span>
        </button>
      </div>

      <!-- 主体内容 -->
      <div class="modal-body">
        <!-- 左侧：基本信息（始终显示） -->
        <div class="info-section">
          <div class="thumbnail-wrapper">
            <img v-if="template.hasThumbnail !== false" :src="thumbnailUrl" :alt="template.name" class="thumbnail-img" />
            <div v-else class="thumbnail-fallback" aria-hidden="true">
              <component :is="Image" :size="30" />
              <span class="fallback-kicker">{{ (template as any).engineScope === 'cloud' ? 'CLOUD' : 'LOCAL' }} TEMPLATE</span>
              <strong>{{ template.category === 'general' ? 'L-PORT TEMPLATE' : template.category }}</strong>
            </div>
            <label class="thumbnail-overlay" title="替换封面">
              <component :is="Image" :size="14" class="btn-icon-inline" /> 替换封面
              <input type="file" accept="image/png,image/jpeg,image/webp,image/gif" hidden @change="handleThumbnailUpload" />
            </label>
          </div>

          <div class="metadata-grid">
            <div class="metadata-item">
              <span class="metadata-label">引擎</span>
              <span class="metadata-value">
                <component :is="(template as any).engineScope === 'cloud' ? Cloud : Monitor" :size="14" class="inline-block" />
                {{ (template as any).engineScope === 'cloud' ? ' 云端' : ' 本地' }}
              </span>
            </div>
            <div class="metadata-item">
              <span class="metadata-label">媒体</span>
              <span class="metadata-value">{{ (template as any).mediaType === 'video' ? '视频' : '图像' }}</span>
            </div>
            <div class="metadata-item">
              <span class="metadata-label">最小显存</span>
              <span class="metadata-value">{{ template.gpuCompatibility.minVRAM }}GB</span>
            </div>
            <div class="metadata-item">
              <span class="metadata-label">参数预设</span>
              <span class="metadata-value">{{ template.paramSchemas?.length || 0 }} 个</span>
            </div>
          </div>

          <div class="action-buttons">
            <button @click="emit('quickTry', template.id)" class="btn-primary">
              <component :is="Zap" :size="14" class="btn-icon-inline" /> 快速试用
            </button>
            <button @click="emit('restore', template.id)" class="btn-secondary">
              <component :is="RefreshCw" :size="14" class="btn-icon-inline" /> 还原到质检页面
            </button>
          </div>
        </div>

        <!-- 右侧：标签页内容 -->
        <div class="tab-content">

          <!-- 参数面单标签页 -->
          <div v-if="activeTab === 'params'" class="params-tab">
            <!-- 参数面单切换器 -->
            <div v-if="template.paramSchemas && template.paramSchemas.length > 0" class="schema-switcher">
              <div class="schema-header">
                <h3 class="section-title">参数面单列表</h3>
                <label class="upload-btn">
                  <component :is="Upload" :size="14" class="btn-icon-inline" /> 导入面单
                  <input type="file" accept=".json" hidden @change="handleFileUpload($event, 'schema')" />
                </label>
              </div>
              <div class="schema-list">
                <div
                  v-for="schema in template.paramSchemas"
                  :key="schema.id"
                  :class="['schema-item', { 'is-default': schema.isDefault }]"
                >
                  <img
                    v-if="schema.thumbnailUrl"
                    :src="`${schema.thumbnailUrl}?t=${thumbnailCacheBuster}`"
                    :alt="schema.name"
                    class="schema-thumbnail"
                  />
                  <div class="schema-info">
                    <span class="schema-name">{{ schema.name }}</span>
                    <span class="schema-meta">{{ schema.fieldCount }} 参数 / {{ schema.hiddenCount }} 隐藏</span>
                  </div>
                  <div class="schema-actions">
                    <button
                      v-if="!schema.isDefault"
                      @click="emit('switchSchema', template.id, schema.id)"
                      class="action-btn"
                      title="设为默认"
                    ><component :is="Star" :size="14" /></button>
                    <button
                      @click="emit('downloadSchema', template.id, schema.id)"
                      class="action-btn"
                      title="下载"
                    ><component :is="Download" :size="14" /></button>
                    <button
                      v-if="template.paramSchemas!.length > 1"
                      @click="emit('deleteSchema', template.id, schema.id)"
                      class="action-btn danger"
                      title="删除"
                    ><component :is="Trash2" :size="14" /></button>
                    <span v-if="schema.isDefault" class="default-badge">默认</span>
                  </div>
                </div>
              </div>
            </div>

            <!-- 预设列表 -->
            <div v-if="currentSchemaId" class="presets-section">
              <div class="presets-header">
                <h3 class="section-title">参数预设 ({{ presets.length }})</h3>
                <div class="presets-toolbar">
                  <button
                    @click="showSaveDialog = true"
                    class="action-btn preset-toolbar-btn"
                    title="保存当前参数为预设"
                  >
                    <component :is="Save" :size="14" class="btn-icon-inline" /> 保存预设
                  </button>
                  <button
                    @click="showManageDialog = true"
                    class="action-btn preset-toolbar-btn"
                    title="管理预设"
                  >
                    <component :is="Settings" :size="14" class="btn-icon-inline" /> 管理
                  </button>
                </div>
              </div>
              <div v-if="presetsLoading" class="presets-loading">加载预设中...</div>
              <div v-else-if="presets.length === 0" class="presets-empty">
                <span class="empty-icon"><component :is="Inbox" :size="32" /></span>
                <p>暂无预设，可保存当前参数为预设</p>
              </div>
              <div v-else class="presets-list">
                <div
                  v-for="preset in presets"
                  :key="preset.id"
                  :class="['preset-item', {
                    'is-selected': preset.id === selectedPresetId,
                    'is-default': preset.is_default
                  }]"
                  @click="selectPreset(preset.id)"
                >
                  <div class="preset-info">
                    <span class="preset-name">{{ preset.name }}</span>
                    <span class="preset-meta">{{ preset.usage_count }} 次使用</span>
                  </div>
                  <div class="preset-actions" @click.stop>
                    <button
                      v-if="!preset.is_default"
                      @click="handleSetDefault(preset.id)"
                      class="action-btn"
                      title="设为默认"
                    >
                      <component :is="Star" :size="14" />
                    </button>
                    <button
                      @click="exportPreset(preset.id)"
                      class="action-btn"
                      title="导出"
                    >
                      <component :is="Download" :size="14" />
                    </button>
                    <button
                      @click="handleDeletePreset(preset.id)"
                      class="action-btn danger"
                      title="删除"
                    >
                      <component :is="Trash2" :size="14" />
                    </button>
                    <span v-if="preset.is_default" class="default-badge">默认</span>
                    <component
                      :is="Check"
                      v-if="preset.id === selectedPresetId"
                      :size="16"
                      class="check-icon"
                    />
                  </div>
                </div>
              </div>
            </div>

            <!-- 当前默认面单的参数列表 -->
            <div class="params-section">
              <h3 class="section-title">
                当前参数 ({{ template.exposedParams?.length || 0 }})
              </h3>

              <div v-if="!template.exposedParams || template.exposedParams.length === 0" class="empty-state">
                <span class="empty-icon"><component :is="Inbox" :size="32" /></span>
                <p>该模板暂无可调参数</p>
              </div>

              <div v-else class="params-list">
                <div v-for="group in groupedParams" :key="group.name" class="param-group">
                  <div class="group-header" @click="toggleGroup(group.name)">
                    <span class="group-icon"><component :is="expandedGroups.has(group.name) ? ChevronDown : ChevronRight" :size="14" /></span>
                    <span class="group-name">{{ group.name }}</span>
                    <span class="group-count">({{ group.params.length }})</span>
                  </div>
                  <div v-show="expandedGroups.has(group.name)" class="group-params">
                    <div
                      v-for="param in group.params"
                      :key="param.key"
                      class="param-card"
                      @click="viewParamDetail(param)"
                    >
                      <div class="param-header">
                        <span class="param-label">{{ param.label }}</span>
                        <span class="param-type">{{ getParamTypeName(param.type) }}</span>
                      </div>
                      <div class="param-info">
                        <span class="param-key">{{ param.key }}</span>
                        <span class="param-default">{{ selectedPreset ? '预设值' : '默认' }}: {{ getParamDisplayValue(param) }}</span>
                      </div>
                      <div class="param-inject">
                        <span class="inject-label">注入点:</span>
                        <span v-for="(inj, idx) in param.inject" :key="idx" class="inject-item">
                          节点{{ inj.node_id }}.{{ inj.field }}
                        </span>
                      </div>
                    </div>
                  </div>
                </div>
              </div>
            </div>
          </div>

          <!-- API 工作流标签页 -->
          <div v-if="activeTab === 'api-workflow'" class="workflow-tab">
            <div class="workflow-header">
              <h3 class="section-title">API 工作流</h3>
              <div class="workflow-actions">
                <button
                  v-if="template.hasApiWorkflow"
                  @click="emit('downloadComponent', template.id, 'api-workflow')"
                  class="btn-small"
                ><component :is="Download" :size="13" class="btn-icon-inline" /> 下载</button>
                <label class="btn-small upload-label">
                  <component :is="Upload" :size="13" class="btn-icon-inline" /> 替换上传
                  <input type="file" accept=".json" hidden @change="handleFileUpload($event, 'api')" />
                </label>
              </div>
            </div>
            <div v-if="template.hasApiWorkflow" class="workflow-status available">
              <component :is="CircleCheck" :size="16" class="btn-icon-inline text-green-500" /> API 工作流已就绪
            </div>
            <div v-else class="workflow-status missing">
              <component :is="AlertTriangle" :size="12" class="btn-icon-inline" /> 无 API 工作流
            </div>
          </div>

          <!-- 前端工作流标签页 -->
          <div v-if="activeTab === 'frontend-workflow'" class="workflow-tab">
            <div class="workflow-header">
              <h3 class="section-title">前端工作流 (ComfyUI 格式)</h3>
              <div class="workflow-actions">
                <button
                  v-if="template.hasFrontendWorkflow"
                  @click="emit('downloadComponent', template.id, 'frontend-workflow')"
                  class="btn-small"
                ><component :is="Download" :size="13" class="btn-icon-inline" /> 下载</button>
                <label class="btn-small upload-label">
                  <component :is="Upload" :size="13" class="btn-icon-inline" /> 替换上传
                  <input type="file" accept=".json" hidden @change="handleFileUpload($event, 'frontend')" />
                </label>
              </div>
            </div>
            <div v-if="template.hasFrontendWorkflow" class="workflow-status available">
              <component :is="CircleCheck" :size="16" class="btn-icon-inline text-green-500" /> 前端工作流已就绪（可在 ComfyUI 中打开编辑）
            </div>
            <div v-else class="workflow-status missing">
              <component :is="AlertTriangle" :size="12" class="btn-icon-inline" /> 无前端工作流（该模板通过 API 格式上传）
            </div>
          </div>

        </div>
      </div>

      <!-- 预设保存对话框 -->
      <PresetSaveDialog
        :visible="showSaveDialog"
        :current-params="currentParamValues"
        @close="showSaveDialog = false"
        @save="handleSavePreset"
      />

      <!-- 预设管理对话框 -->
      <PresetManageDialog
        :visible="showManageDialog"
        :presets="presets"
        @close="showManageDialog = false"
        @delete="handleDeletePreset"
        @set-default="handleSetDefault"
        @export="exportPreset"
        @import="handleImportPreset"
      />

      <!-- 参数详情弹窗 -->
      <div v-if="selectedParam" class="param-detail-overlay" @click.self="closeParamDetail">
        <div class="param-detail-modal">
          <div class="param-detail-header">
            <h3>{{ selectedParam.label }}</h3>
            <button @click="closeParamDetail" class="close-btn-small"><component :is="X" :size="14" /></button>
          </div>
          <div class="param-detail-body">
            <div class="detail-row">
              <span class="detail-label">参数键:</span>
              <span class="detail-value">{{ selectedParam.key }}</span>
            </div>
            <div class="detail-row">
              <span class="detail-label">类型:</span>
              <span class="detail-value">{{ getParamTypeName(selectedParam.type) }}</span>
            </div>
            <div class="detail-row">
              <span class="detail-label">默认值:</span>
              <span class="detail-value">{{ selectedParam.default }}</span>
            </div>
            <div v-if="selectedParam.min !== undefined" class="detail-row">
              <span class="detail-label">最小值:</span>
              <span class="detail-value">{{ selectedParam.min }}</span>
            </div>
            <div v-if="selectedParam.max !== undefined" class="detail-row">
              <span class="detail-label">最大值:</span>
              <span class="detail-value">{{ selectedParam.max }}</span>
            </div>
            <div class="detail-row">
              <span class="detail-label">注入点:</span>
              <div class="inject-list">
                <div v-for="(inj, idx) in selectedParam.inject" :key="idx" class="inject-detail">
                  <span class="inject-node">节点 ID: {{ inj.node_id }}</span>
                  <span class="inject-field">字段: {{ inj.field }}</span>
                </div>
              </div>
            </div>
          </div>
        </div>
      </div>
    </div>
  </div>
</template>

<style scoped>
/* ============================================================
   Modal Overlay & Container — 玻璃质感 + 环境光晕
   ============================================================ */
.modal-overlay {
  position: fixed; top: 0; left: 0; right: 0; bottom: 0;
  background: rgba(0, 0, 0, 0.82);
  backdrop-filter: blur(12px);
  display: flex; align-items: center; justify-content: center;
  z-index: 1000;
}
/* 背景光晕 — 品牌色微弱径向渐变 */
.modal-overlay::before {
  content: '';
  position: absolute; inset: 0;
  background:
    radial-gradient(ellipse at 30% 20%, var(--color-brand-primary-soft) 0%, transparent 50%),
    radial-gradient(ellipse at 70% 80%, rgba(139, 92, 246, 0.06) 0%, transparent 50%);
  pointer-events: none;
}

.modal-container {
  position: relative;
  background: linear-gradient(160deg, var(--color-bg-elevated) 0%, var(--color-bg-primary) 60%, var(--color-bg-secondary) 100%);
  border: 1px solid color-mix(in srgb, var(--color-primary-500) 25%, transparent);
  border-radius: 20px;
  width: 90%; max-width: 1200px; max-height: 85vh;
  display: flex; flex-direction: column;
  box-shadow:
    0 4px 32px rgba(0, 0, 0, 0.4),
    0 0 0 1px rgba(255, 255, 255, 0.03) inset,
    0 0 80px -20px var(--color-brand-primary-soft);
  overflow: hidden;
}

/* ============================================================
   Header — 标题区
   ============================================================ */
.modal-header {
  position: relative;
  display: flex; align-items: flex-start; justify-content: space-between;
  padding: 28px 32px 20px; gap: 16px;
}
/* 底部分隔装饰线 */
.modal-header::after {
  content: '';
  position: absolute; bottom: 0; left: 32px; right: 32px;
  height: 1px;
  background: linear-gradient(90deg, transparent 0%, var(--color-brand-primary-soft) 20%, var(--color-brand-primary-soft) 80%, transparent 100%);
}
.header-content { flex: 1; min-width: 0; }
.modal-title {
  font-size: 26px; font-weight: 700; letter-spacing: -0.01em;
  background: linear-gradient(135deg, var(--color-brand-primary) 0%, var(--color-brand-primary-hover) 100%);
  -webkit-background-clip: text; -webkit-text-fill-color: transparent;
  background-clip: text;
  margin: 0 0 6px 0; line-height: 1.2;
}
.modal-subtitle { font-size: 13px; color: var(--color-text-muted); margin: 0; line-height: 1.4; }
.header-actions-row { display: flex; align-items: center; gap: 8px; flex-shrink: 0; }

.edit-btn {
  display: flex; align-items: center; justify-content: center;
  width: 36px; height: 36px;
  background: var(--color-brand-primary-soft);
  border: 1px solid transparent; border-radius: 10px;
  color: var(--color-brand-primary); cursor: pointer;
  transition: all 0.25s ease;
}
.edit-btn:hover {
  background: var(--color-brand-primary);
  color: var(--color-text-on-brand);
  border-color: var(--color-brand-primary);
  box-shadow: 0 4px 16px var(--color-brand-primary-soft);
  transform: translateY(-1px);
}

.save-btn {
  display: flex; align-items: center; gap: 4px;
  padding: 6px 18px; font-size: 13px; font-weight: 600;
  background: linear-gradient(135deg, #22c55e, #16a34a);
  border: none; border-radius: 8px; color: #fff; cursor: pointer;
  transition: all 0.25s ease; box-shadow: 0 2px 8px rgba(34, 197, 94, 0.25);
}
.save-btn:hover { transform: translateY(-1px); box-shadow: 0 6px 20px rgba(34, 197, 94, 0.4); }

.cancel-btn {
  padding: 6px 16px; font-size: 13px; font-weight: 500;
  background: var(--color-surface-muted); border: 1px solid var(--color-border-card);
  border-radius: 8px; color: var(--color-text-muted); cursor: pointer;
  transition: all 0.2s;
}
.cancel-btn:hover { background: var(--color-interact-hover); color: var(--color-text-body); }

.close-btn {
  display: flex; align-items: center; justify-content: center;
  width: 36px; height: 36px;
  background: transparent; border: none; border-radius: 10px;
  color: var(--color-text-muted); cursor: pointer;
  transition: all 0.2s;
}
.close-btn:hover { background: var(--color-interact-hover); color: var(--color-brand-primary); }

/* 编辑模式表单 */
.edit-title-input {
  width: 100%; background: var(--color-surface-input);
  border: 1px solid var(--color-border-focus); border-radius: 8px;
  color: var(--color-text-heading); font-size: 22px; font-weight: 700;
  padding: 10px 14px; margin-bottom: 8px;
  transition: border-color 0.2s;
}
.edit-title-input:focus { outline: none; border-color: var(--color-brand-primary); box-shadow: 0 0 0 3px var(--color-brand-primary-soft); }
.edit-desc-input {
  width: 100%; background: var(--color-surface-input);
  border: 1px solid var(--color-border-card); border-radius: 8px;
  color: var(--color-text-body); font-size: 13px;
  padding: 10px 14px; resize: vertical; font-family: inherit; margin-bottom: 8px;
  transition: border-color 0.2s;
}
.edit-desc-input:focus { outline: none; border-color: var(--color-brand-primary); box-shadow: 0 0 0 3px var(--color-brand-primary-soft); }
.edit-group-row { display: flex; gap: 8px; }
.edit-select {
  background: var(--color-surface-input); border: 1px solid var(--color-border-card);
  border-radius: 8px; color: var(--color-text-body); font-size: 13px;
  padding: 8px 12px; flex: 1; transition: border-color 0.2s;
}
.edit-select:focus { outline: none; border-color: var(--color-brand-primary); box-shadow: 0 0 0 3px var(--color-brand-primary-soft); }
.edit-row { margin-top: 8px; }
.edit-label { display: block; margin-bottom: 4px; font-size: 11px; color: var(--color-text-body); font-weight: 500; }

.builtin-badge {
  display: inline-flex; align-items: center; gap: 4px;
  padding: 4px 12px; font-size: 11px; font-weight: 600;
  background: linear-gradient(135deg, var(--color-brand-primary-soft), rgba(139, 92, 246, 0.1));
  border: 1px solid var(--color-brand-primary-soft);
  border-radius: 100px; color: var(--color-text-link);
}

/* ============================================================
   Tab Navigation — 药片式激活态
   ============================================================ */
.tab-nav {
  display: flex; gap: 6px; padding: 4px 32px 0;
  border-bottom: 1px solid var(--color-border-card);
}
.tab-btn {
  position: relative;
  padding: 10px 18px; background: transparent; border: none;
  color: var(--color-text-muted); font-size: 13px; font-weight: 500;
  cursor: pointer; transition: all 0.25s ease;
  display: flex; align-items: center; gap: 6px;
  border-radius: 8px 8px 0 0;
  margin-bottom: -1px;
}
.tab-btn:hover { color: var(--color-text-body); background: var(--color-interact-hover); }
.tab-btn.active {
  color: var(--color-brand-primary);
  background: linear-gradient(180deg, var(--color-brand-primary-soft) 0%, transparent 100%);
  border: 1px solid var(--color-brand-primary-soft);
  border-bottom-color: var(--color-bg-primary);
}
.status-dot { width: 7px; height: 7px; border-radius: 50%; display: inline-block; box-shadow: 0 0 6px currentColor; }
.status-dot.green { background: var(--color-status-success); color: var(--color-status-success); }
.status-dot.gray { background: var(--color-text-muted); color: var(--color-text-muted); box-shadow: none; }

/* ============================================================
   Modal Body — 双栏布局
   ============================================================ */
.modal-body {
  flex: 1; overflow-y: auto; padding: 24px 32px 32px;
  display: grid; grid-template-columns: 300px 1fr; gap: 32px;
}
/* 自定义滚动条 */
.modal-body::-webkit-scrollbar { width: 5px; }
.modal-body::-webkit-scrollbar-track { background: transparent; }
.modal-body::-webkit-scrollbar-thumb { background: var(--color-widget-scrollbar-thumb); border-radius: 10px; }
.modal-body::-webkit-scrollbar-thumb:hover { background: var(--color-widget-scrollbar-thumb-hover); }

/* ============================================================
   Left Sidebar — 缩略图 + 元数据 + 操作按钮
   ============================================================ */
.info-section { display: flex; flex-direction: column; gap: 16px; }

/* 缩略图 — 装饰边框 + 渐变底部遮罩 */
.thumbnail-wrapper {
  width: 100%; aspect-ratio: 16 / 9; border-radius: 14px; overflow: hidden;
  position: relative;
  border: 1px solid var(--color-border-card);
  box-shadow:
    0 0 0 1px rgba(255, 255, 255, 0.04) inset,
    0 8px 32px rgba(0, 0, 0, 0.3);
  transition: box-shadow 0.3s ease;
}
.thumbnail-wrapper:hover {
  box-shadow:
    0 0 0 1px rgba(255, 255, 255, 0.06) inset,
    0 12px 40px rgba(0, 0, 0, 0.4),
    0 0 30px -5px var(--color-brand-primary-soft);
}
.thumbnail-fallback {
  width: 100%;
  height: 100%;
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  justify-content: flex-end;
  gap: 4px;
  padding: 18px;
  color: var(--color-brand-primary);
  background:
    radial-gradient(120% 100% at 100% 0%, rgba(56, 230, 210, 0.16) 0%, transparent 60%),
    linear-gradient(145deg, rgba(9, 26, 29, 0.98) 0%, rgba(5, 12, 16, 1) 72%);
}
.thumbnail-fallback > svg {
  position: absolute;
  top: 16px;
  right: 16px;
  opacity: 0.9;
}
.thumbnail-fallback .fallback-kicker {
  font-size: 9px;
  font-weight: 700;
  letter-spacing: 0.14em;
  color: rgba(56, 230, 210, 0.7);
}
.thumbnail-fallback strong {
  font-size: 14px;
  font-weight: 600;
  color: var(--color-text-heading);
}
.thumbnail-img {
  width: 100%; height: 100%; object-fit: cover;
  transition: transform 0.5s ease;
}
.thumbnail-wrapper:hover .thumbnail-img { transform: scale(1.05); }
/* 底部渐变遮罩 */
.thumbnail-wrapper::after {
  content: '';
  position: absolute; bottom: 0; left: 0; right: 0; height: 60%;
  background: linear-gradient(to top, rgba(0,0,0,0.7) 0%, transparent 100%);
  pointer-events: none; opacity: 0; transition: opacity 0.3s;
}
.thumbnail-wrapper:hover::after { opacity: 1; }
.thumbnail-overlay {
  position: absolute; bottom: 12px; left: 50%; transform: translateX(-50%);
  padding: 6px 18px; font-size: 12px; font-weight: 600; z-index: 2;
  background: rgba(0, 0, 0, 0.75); backdrop-filter: blur(4px);
  border: 1px solid rgba(255, 255, 255, 0.1);
  border-radius: 100px; color: var(--color-brand-primary);
  cursor: pointer; opacity: 0; transition: all 0.3s ease;
  white-space: nowrap;
}
.thumbnail-wrapper:hover .thumbnail-overlay { opacity: 1; }

/* 元数据卡片 — 彩色左边框 + 图标装饰 */
.metadata-grid { display: grid; grid-template-columns: repeat(2, 1fr); gap: 10px; }
.metadata-item {
  position: relative;
  background: linear-gradient(135deg, var(--color-surface-card-alt), var(--color-surface-card));
  border: 1px solid var(--color-border-card); border-radius: 10px;
  padding: 12px; display: flex; flex-direction: column; gap: 4px;
  transition: all 0.25s ease;
}
/* 左侧彩色装饰线 */
.metadata-item::before {
  content: '';
  position: absolute; left: 0; top: 12px; bottom: 12px;
  width: 2px; border-radius: 2px;
  background: var(--color-brand-primary);
  opacity: 0.5; transition: opacity 0.25s;
}
.metadata-item:hover { border-color: var(--color-border-input); }
.metadata-item:hover::before { opacity: 1; }
.metadata-label {
  font-size: 10px; font-weight: 600; letter-spacing: 0.04em;
  color: var(--color-text-muted); text-transform: uppercase;
}
.metadata-value {
  font-size: 13px; font-weight: 600; color: var(--color-text-heading);
  display: flex; align-items: center; gap: 4px;
}

/* 操作按钮 */
.action-buttons { display: flex; flex-direction: column; gap: 10px; }
.btn-primary, .btn-secondary {
  padding: 12px 18px; border-radius: 10px; font-size: 14px; font-weight: 600;
  cursor: pointer; transition: all 0.3s cubic-bezier(0.4, 0, 0.2, 1);
  display: flex; align-items: center; justify-content: center; gap: 8px;
  border: none;
}
.btn-primary {
  background: linear-gradient(135deg, var(--color-brand-primary) 0%, var(--color-brand-primary-hover) 100%);
  color: var(--color-text-on-brand);
  box-shadow: 0 4px 16px var(--color-brand-primary-soft);
}
.btn-primary:hover {
  transform: translateY(-2px);
  box-shadow: 0 8px 28px var(--color-brand-primary-soft), 0 0 0 2px var(--color-brand-primary-soft);
}
.btn-secondary {
  background: var(--color-brand-primary-soft);
  border: 1px solid var(--color-brand-primary-soft);
  color: var(--color-brand-primary);
}
.btn-secondary:hover {
  background: var(--color-interact-hover);
  border-color: var(--color-brand-primary);
}

/* ============================================================
   Right Content — 标签页内容
   ============================================================ */
.tab-content {
  display: flex; flex-direction: column; gap: 16px;
  min-height: 0; overflow-y: auto;
}
.tab-content::-webkit-scrollbar { width: 4px; }
.tab-content::-webkit-scrollbar-track { background: transparent; }
.tab-content::-webkit-scrollbar-thumb { background: var(--color-widget-scrollbar-thumb); border-radius: 10px; }

/* ============================================================
   Section Title — 装饰性小圆点 + 文字
   ============================================================ */
.section-title {
  font-size: 15px; font-weight: 700; color: var(--color-text-heading); margin: 0;
  display: flex; align-items: center; gap: 8px;
}
.section-title::before {
  content: '';
  width: 6px; height: 6px; border-radius: 50%;
  background: var(--color-brand-primary);
  box-shadow: 0 0 8px var(--color-brand-primary-soft);
  flex-shrink: 0;
}

/* ============================================================
   Schema Switcher — 面单列表
   ============================================================ */
.schema-switcher { margin-bottom: 16px; }
.schema-header { display: flex; align-items: center; justify-content: space-between; margin-bottom: 8px; }
.upload-btn {
  display: inline-flex; align-items: center; gap: 4px;
  padding: 5px 14px; font-size: 12px; font-weight: 500;
  background: var(--color-brand-primary-soft);
  border: 1px solid var(--color-brand-primary-soft);
  border-radius: 8px; color: var(--color-text-link); cursor: pointer;
  transition: all 0.2s;
}
.upload-btn:hover { background: var(--color-interact-hover); border-color: var(--color-brand-primary); }
.schema-list { display: flex; flex-direction: column; gap: 8px; }
.schema-item {
  display: flex; align-items: center; gap: 14px;
  padding: 12px 16px;
  background: linear-gradient(135deg, var(--color-surface-card), var(--color-surface-card-alt));
  border: 1px solid var(--color-border-card); border-radius: 10px;
  transition: all 0.25s ease;
}
.schema-item:hover { border-color: var(--color-border-input); }
.schema-item.is-default {
  border-color: var(--color-brand-primary-soft);
  background: linear-gradient(135deg, var(--color-brand-primary-soft), var(--color-surface-card-alt));
  box-shadow: 0 0 20px -8px var(--color-brand-primary-soft);
}
.schema-thumbnail {
  width: 48px; height: 48px; object-fit: cover; border-radius: 8px;
  border: 1px solid var(--color-border-card); flex-shrink: 0;
}
.schema-info { display: flex; flex-direction: column; gap: 3px; flex: 1; min-width: 0; }
.schema-name { font-size: 14px; color: var(--color-text-heading); font-weight: 600; }
.schema-meta { font-size: 11px; color: var(--color-text-muted); }
.schema-actions { display: flex; align-items: center; gap: 4px; flex-shrink: 0; }

.action-btn {
  display: flex; align-items: center; justify-content: center;
  width: 30px; height: 30px;
  background: transparent; border: none; border-radius: 6px;
  cursor: pointer; transition: all 0.2s; color: var(--color-text-muted);
}
.action-btn:hover { background: var(--color-interact-hover); color: var(--color-text-body); }
.action-btn.danger:hover { background: var(--color-status-error-soft); color: var(--color-status-error); }

.default-badge {
  font-size: 10px; padding: 3px 10px;
  background: linear-gradient(135deg, var(--color-brand-primary-soft), rgba(139, 92, 246, 0.1));
  border: 1px solid var(--color-brand-primary-soft);
  color: var(--color-text-link); border-radius: 100px; font-weight: 600;
}

/* ============================================================
   Presets — 预设列表
   ============================================================ */
.presets-section { margin-bottom: 16px; }
.presets-header { display: flex; align-items: center; justify-content: space-between; margin-bottom: 10px; }
.presets-toolbar { display: flex; align-items: center; gap: 6px; }
.preset-toolbar-btn {
  padding: 5px 12px; font-size: 12px; font-weight: 500;
  white-space: nowrap; display: inline-flex; align-items: center; gap: 4px;
  color: var(--color-text-muted); background: transparent; border: none;
  border-radius: 6px; cursor: pointer; transition: all 0.2s;
}
.preset-toolbar-btn:hover { background: var(--color-interact-hover); color: var(--color-text-link); }
.presets-loading { text-align: center; padding: 28px; color: var(--color-text-muted); font-size: 13px; }
.presets-empty {
  display: flex; flex-direction: column; align-items: center; gap: 8px;
  padding: 28px 20px;
  background: var(--color-surface-card); border: 1px dashed var(--color-border-card);
  border-radius: 10px; color: var(--color-text-muted);
}
.presets-empty .empty-icon { opacity: 0.5; }
.presets-empty p { font-size: 13px; margin: 0; }
.presets-list { display: flex; flex-direction: column; gap: 6px; }
.preset-item {
  display: flex; align-items: center; gap: 14px;
  padding: 12px 16px;
  background: linear-gradient(135deg, var(--color-surface-card), var(--color-surface-card-alt));
  border: 1px solid var(--color-border-card); border-radius: 10px;
  transition: all 0.25s ease; cursor: pointer;
}
.preset-item:hover { border-color: var(--color-border-input); }
.preset-item.is-selected {
  border-color: var(--color-brand-primary);
  background: linear-gradient(135deg, var(--color-brand-primary-soft), var(--color-surface-card));
  box-shadow: 0 0 20px -6px var(--color-brand-primary-soft), 0 0 0 1px var(--color-brand-primary-soft);
}
.preset-item.is-default {
  border-color: var(--color-brand-primary-soft);
  background: var(--color-surface-card-alt);
}
.preset-info { display: flex; flex-direction: column; gap: 3px; flex: 1; min-width: 0; }
.preset-name { font-size: 14px; color: var(--color-text-heading); font-weight: 600; }
.preset-meta { font-size: 11px; color: var(--color-text-muted); }
.preset-actions { display: flex; align-items: center; gap: 4px; flex-shrink: 0; }
.check-icon { color: var(--color-status-success); flex-shrink: 0; }

/* ============================================================
   Parameter List — 参数卡片
   ============================================================ */
.params-section { display: flex; flex-direction: column; gap: 12px; }
.params-list { display: flex; flex-direction: column; gap: 10px; }

/* 空状态 */
.empty-state {
  display: flex; flex-direction: column; align-items: center; gap: 8px;
  padding: 48px 20px;
  background: var(--color-surface-card); border: 1px dashed var(--color-border-card);
  border-radius: 12px; color: var(--color-text-muted);
}
.empty-icon { opacity: 0.4; }

/* 参数分组 */
.param-group {
  background: linear-gradient(160deg, var(--color-surface-card), var(--color-surface-card-alt));
  border: 1px solid var(--color-border-card); border-radius: 10px; overflow: hidden;
  transition: border-color 0.25s ease;
}
.param-group:has(.group-header:hover) { border-color: var(--color-border-input); }
.group-header {
  display: flex; align-items: center; gap: 10px; padding: 12px 16px;
  cursor: pointer; transition: background 0.2s;
  background: var(--color-surface-card-alt);
}
.group-header:hover { background: var(--color-interact-hover); }
.group-icon { display: flex; align-items: center; color: var(--color-brand-primary); transition: transform 0.2s; }
.group-name { font-size: 14px; font-weight: 600; color: var(--color-text-heading); flex: 1; }
.group-count {
  font-size: 11px; font-weight: 600; color: var(--color-text-muted);
  padding: 2px 8px; background: var(--color-surface-card);
  border-radius: 100px;
}
.group-params { display: flex; flex-direction: column; gap: 0; }

/* 参数卡片 — 彩色类型标记 + 悬浮滑入效果 */
.param-card {
  position: relative;
  background: var(--color-surface-card);
  border-bottom: 1px solid var(--color-border-card);
  padding: 14px 18px; cursor: pointer;
  transition: all 0.25s cubic-bezier(0.4, 0, 0.2, 1);
}
.param-card:last-child { border-bottom: none; }
/* 左侧类型色条 (默认品牌色，Template 会根据 param.type 覆盖) */
.param-card::before {
  content: '';
  position: absolute; left: 0; top: 10px; bottom: 10px;
  width: 3px; border-radius: 0 3px 3px 0;
  background: var(--color-brand-primary);
  opacity: 0; transition: opacity 0.3s ease;
}
.param-card:hover {
  background: linear-gradient(90deg, var(--color-surface-card-alt), var(--color-surface-card));
  padding-left: 26px;
}
.param-card:hover::before { opacity: 1; }
.param-header { display: flex; align-items: center; justify-content: space-between; margin-bottom: 8px; }
.param-label { font-size: 14px; font-weight: 600; color: var(--color-text-heading); }
.param-type {
  font-size: 10px; font-weight: 600; letter-spacing: 0.03em;
  padding: 3px 10px; border-radius: 100px;
  background: var(--color-brand-primary-soft); color: var(--color-text-link);
  text-transform: uppercase;
}
.param-info { display: flex; align-items: center; gap: 14px; margin-bottom: 8px; font-size: 12px; }
.param-key {
  color: var(--color-text-muted); font-family: 'SF Mono', 'Fira Code', monospace;
  font-size: 11px; padding: 2px 6px; background: var(--color-surface-input);
  border-radius: 4px;
}
.param-default { color: var(--color-text-body); font-weight: 500; }
.param-inject { display: flex; align-items: center; gap: 6px; flex-wrap: wrap; font-size: 11px; }
.inject-label { color: var(--color-text-muted); font-weight: 500; }
.inject-item {
  padding: 3px 8px; font-size: 10px;
  background: var(--color-surface-input); border: 1px solid var(--color-border-card);
  border-radius: 6px; color: var(--color-text-link);
  font-family: 'SF Mono', 'Fira Code', monospace;
  transition: border-color 0.2s;
}
.inject-item:hover { border-color: var(--color-brand-primary); }

/* ============================================================
   Workflow Tab — 工作流状态
   ============================================================ */
.workflow-tab { display: flex; flex-direction: column; gap: 16px; }
.workflow-header { display: flex; align-items: center; justify-content: space-between; }
.workflow-actions { display: flex; gap: 8px; }
.btn-small {
  display: inline-flex; align-items: center; gap: 4px;
  padding: 7px 16px; font-size: 12px; font-weight: 500;
  background: var(--color-surface-card-alt); border: 1px solid var(--color-border-card);
  border-radius: 8px; color: var(--color-text-link); cursor: pointer;
  transition: all 0.2s;
}
.btn-small:hover { background: var(--color-brand-primary-soft); border-color: var(--color-brand-primary-soft); }
.upload-label { cursor: pointer; }
.workflow-status {
  display: flex; align-items: center; gap: 10px;
  padding: 18px 20px; border-radius: 10px; font-size: 14px; font-weight: 500;
}
.workflow-status.available {
  background: linear-gradient(135deg, var(--color-status-success-soft), rgba(34, 197, 94, 0.04));
  border: 1px solid var(--color-status-success-border); color: var(--color-status-success);
}
.workflow-status.missing {
  background: linear-gradient(135deg, var(--color-status-warning-soft), rgba(245, 158, 11, 0.04));
  border: 1px solid var(--color-status-warning-border); color: var(--color-status-warning);
}

/* ============================================================
   Param Detail Overlay — 参数详情弹窗
   ============================================================ */
.param-detail-overlay {
  position: fixed; top: 0; left: 0; right: 0; bottom: 0;
  background: rgba(0, 0, 0, 0.75); backdrop-filter: blur(6px);
  display: flex; align-items: center; justify-content: center; z-index: 1100;
}
.param-detail-modal {
  background: linear-gradient(160deg, var(--color-bg-elevated), var(--color-bg-primary));
  border: 1px solid var(--color-border-focus); border-radius: 16px;
  width: 90%; max-width: 560px; max-height: 80vh; overflow-y: auto;
  box-shadow: 0 24px 64px rgba(0, 0, 0, 0.4), 0 0 40px -10px var(--color-brand-primary-soft);
}
.param-detail-header {
  display: flex; align-items: center; justify-content: space-between;
  padding: 18px 24px;
  border-bottom: 1px solid var(--color-border-card);
  background: var(--color-surface-card-alt);
}
.param-detail-header h3 {
  margin: 0; color: var(--color-text-heading); font-size: 17px; font-weight: 700;
}
.close-btn-small {
  display: flex; align-items: center; justify-content: center;
  width: 32px; height: 32px;
  background: transparent; border: none; border-radius: 8px;
  color: var(--color-text-muted); cursor: pointer;
  transition: all 0.2s;
}
.close-btn-small:hover { background: var(--color-interact-hover); color: var(--color-text-body); }
.param-detail-body { padding: 24px; display: flex; flex-direction: column; gap: 16px; }
.detail-row { display: flex; flex-direction: column; gap: 6px; }
.detail-label {
  font-size: 11px; font-weight: 600; letter-spacing: 0.04em;
  color: var(--color-text-muted); text-transform: uppercase;
}
.detail-value {
  font-size: 14px; color: var(--color-text-heading);
  padding: 10px 14px; background: var(--color-surface-card);
  border: 1px solid var(--color-border-card); border-radius: 8px;
  word-break: break-all;
}
.inject-list { display: flex; flex-direction: column; gap: 8px; }
.inject-detail {
  display: flex; flex-direction: column; gap: 4px;
  padding: 12px 14px; background: var(--color-surface-card);
  border: 1px solid var(--color-border-card); border-radius: 8px;
  transition: border-color 0.2s;
}
.inject-detail:hover { border-color: var(--color-border-input); }
.inject-node, .inject-field {
  font-size: 12px; color: var(--color-text-link);
  font-family: 'SF Mono', 'Fira Code', monospace;
}

.text-green-500 { color: var(--color-status-success); }
</style>
