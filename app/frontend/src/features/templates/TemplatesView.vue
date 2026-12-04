<!-- features/templates/TemplatesView.vue -->
<template>
  <div class="templates-view flex flex-col">
    <!-- 头部（统一 PageHeader） -->
    <div class="px-8 pt-5">
      <PageHeader :icon="Store" title="模版大盘" subtitle="参数单与工作流的统一市场">
        <template #actions>
          <div class="flex items-center gap-3">
            <router-link
              to="/cloud-builder"
              class="ph-btn ph-btn-primary"
            >
              <component :is="Cloud" :size="14" />
              新建云端参数单
            </router-link>
            <input
              v-model="searchQuery"
              type="text"
              placeholder="搜索模板..."
              class="px-3 h-8 bg-surface border border-default tx-default text-sm placeholder-dim rounded-md focus:outline-hidden focus-border-brand w-48"
              @input="onSearchInput"
            />
            <button
              @click="viewMode = 'grid'"
              :class="['ph-btn', viewMode === 'grid' ? 'ph-btn-primary' : '']"
              title="网格视图"
            >
              <component :is="LayoutGrid" :size="16" />
            </button>
            <button
              @click="viewMode = 'list'"
              :class="['ph-btn', viewMode === 'list' ? 'ph-btn-primary' : '']"
              title="列表视图"
            >
              <component :is="List" :size="16" />
            </button>
          </div>
        </template>
      </PageHeader>
    </div>
    <!-- 头部旧结构（标题行）已收敛到 PageHeader -->

        <!-- 二级 Tab：参数单 / 工作流 -->
        <div class="px-8">
          <div class="layer-tabs-bar">
            <n-tabs v-model:value="currentLayer" type="line" size="medium" animated class="layer-tabs">
              <n-tab-pane name="params" tab="参数单" />
              <n-tab-pane name="workflow" tab="工作流" />
            </n-tabs>
          </div>
        </div>

    <!-- 参数单筛选栏 -->
    <div v-if="currentLayer === 'params'" class="px-8 pb-3 pt-2 filter-bar">
      <!-- 引擎范围 -->
      <div class="filter-row">
        <span class="filter-label">引擎</span>
        <button
          @click="filters.engineScope = undefined"
          :class="['filter-pill', { active: !filters.engineScope }]"
        >
          <component :is="Layers" :size="13" class="tab-icon" />
          全部 <span class="filter-count">{{ templates.length }}</span>
        </button>
        <button
          v-for="opt in ENGINE_SCOPE_OPTIONS"
          :key="opt.value"
          @click="filters.engineScope = opt.value"
          :class="['filter-pill', { active: filters.engineScope === opt.value }]"
        >
          <component :is="resolveIcon(opt.icon)" :size="13" class="tab-icon" />
          {{ opt.label }} <span class="filter-count">{{ getEngineScopeCount(opt.value) }}</span>
        </button>
      </div>
      <!-- 媒体类型 -->
      <div class="filter-row">
        <span class="filter-label">媒体</span>
        <button
          v-for="opt in MEDIA_TYPE_OPTIONS"
          :key="opt.value"
          @click="filters.mediaType = opt.value"
          :class="['filter-pill', { active: filters.mediaType === opt.value }]"
        >
          <component :is="resolveIcon(opt.icon)" :size="13" class="tab-icon" />
          {{ opt.label }} <span class="filter-count">{{ getMediaTypeCount(opt.value) }}</span>
        </button>
      </div>
      <!-- 任务类型 -->
      <div class="filter-row">
        <span class="filter-label">任务</span>
        <button
          @click="filters.taskType = undefined"
          :class="['filter-pill filter-pill-sm', { active: !filters.taskType }]"
        >
          全部 <span class="filter-count">{{ getAllTaskTypeCount() }}</span>
        </button>
        <button
          v-for="opt in currentTaskTypeOptions"
          :key="opt.value"
          @click="filters.taskType = opt.value"
          @dblclick.prevent="!opt.builtin && startRename(opt.value, opt.label)"
          :class="['filter-pill filter-pill-sm group flex items-center gap-1', { active: filters.taskType === opt.value }]"
        >
          <!-- 双击改名模式 -->
          <template v-if="renamingValue === opt.value">
            <input
              ref="renameInput"
              v-model="renameLabel"
              type="text"
              class="task-rename-input"
              @click.stop
              @keydown.enter="confirmRename"
              @keydown.escape="cancelRename"
              @blur="confirmRename"
            />
          </template>
          <template v-else>
            {{ opt.label }} <span class="filter-count">{{ getTaskTypeCount(opt.value) }}</span>
          </template>
          <component
            v-if="!opt.builtin && renamingValue !== opt.value"
            :is="X"
            :size="10"
            class="task-delete-x opacity-0 group-hover:opacity-100 transition-opacity cursor-pointer hover:tx-error"
            @click.stop="handleDeleteTaskType(opt.value)"
            title="删除此任务类型（模板将归入「自定义」）"
          />
        </button>

        <!-- 添加按钮 / 输入 -->
        <button
          v-if="!addingTaskType"
          @click="startAddTaskType"
          class="filter-pill filter-pill-sm flex items-center gap-1 tx-dim hover-tx-default transition-colors"
          title="添加任务类型"
        >
          <component :is="Plus" :size="12" />
        </button>
        <span v-else class="flex items-center gap-1">
          <input
            ref="newTaskInput"
            v-model="newTaskTypeLabel"
            type="text"
            placeholder="名称..."
            class="task-add-input"
            @keydown.enter="confirmAddTaskType"
            @keydown.escape="cancelAddTaskType"
          />
          <button @click="confirmAddTaskType" class="task-add-btn-confirm" title="确认">&#10003;</button>
          <button @click="cancelAddTaskType" class="task-add-btn-cancel" title="取消">&#10005;</button>
        </span>

        <span class="tx-quaternary text-xs ml-auto">{{ templates.length }} 模板 / {{ filteredTemplates.length }} 匹配</span>
      </div>
    </div>

    <!-- 参数单内容 -->
    <div v-if="currentLayer === 'params'" class="flex-1 flex flex-col min-h-0">
      <div class="flex-1 min-h-0 overflow-y-auto px-8 pt-2">
        <!-- 加载状态 -->
        <div v-if="loading" class="grid grid-cols-2 md:grid-cols-3 lg:grid-cols-4 xl:grid-cols-5 2xl:grid-cols-6 gap-5">
        <div
          v-for="i in 8"
          :key="i"
          class="bg-glass border border-brand-subtle rounded-lg overflow-hidden animate-pulse"
        >
          <div class="aspect-video bg-surface"></div>
          <div class="p-4 space-y-3">
            <div class="h-5 bg-surface rounded"></div>
            <div class="h-4 bg-surface rounded w-3/4"></div>
          </div>
        </div>
      </div>

      <!-- 错误状态 -->
      <div v-else-if="error" class="bg-error-subtle border border-error rounded-lg p-8 text-center">
        <component :is="AlertTriangle" :size="48" class="mx-auto mb-4 tx-error" />
        <h3 class="text-lg font-bold tx-error mb-2">加载失败</h3>
        <p class="tx-muted mb-4">{{ error }}</p>
        <button @click="fetchTemplates" class="px-6 py-2 bg-brand tx-inverse font-bold rounded-md transition-colors hover-bg-brand-light">
          重试
        </button>
      </div>

      <!-- 空状态 -->
      <div v-else-if="filteredTemplates.length === 0" class="bg-glass border border-brand rounded-lg p-12 text-center">
        <component :is="Inbox" :size="48" class="mx-auto mb-4 tx-dim" />
        <h3 class="text-lg font-bold tx-default mb-2">没有找到模版</h3>
        <p class="tx-muted mb-4">尝试切换分组或搜索关键词</p>
        <button @click="resetFilters" class="px-6 py-2 bg-surface tx-default rounded-md transition-colors">
          重置筛选
        </button>
      </div>

      <!-- 网格视图 -->
      <div
        v-else-if="viewMode === 'grid'"
        class="grid grid-cols-2 md:grid-cols-3 lg:grid-cols-4 xl:grid-cols-5 2xl:grid-cols-6 gap-5"
      >
        <TemplateCard
          v-for="template in paginatedTemplates"
          :key="template.id"
          :template="template"
          :is-favorited="favoritedTemplates.has(template.id)"
          @quick-try="handleQuickTry"
          @view-details="handleViewDetails"
          @toggle-favorite="handleToggleFavorite"
          @delete="handleDelete"
          @download-schema="handleDownloadSchema"
          @upload-thumbnail="handleUploadThumbnail"
          @view-thumbnail="handleViewThumbnail"
        />
      </div>

      <!-- 列表视图 -->
      <div v-else class="space-y-3">
        <div
          v-for="template in paginatedTemplates"
          :key="template.id"
          class="bg-glass backdrop-blur-xs border border-brand rounded-lg p-4 transition-all duration-300 group hover-border-bright"
        >
          <div class="flex gap-4">
            <div v-if="template.hasThumbnail !== false" class="w-28 h-28 shrink-0 overflow-hidden rounded-lg bg-surface">
              <img :src="template.thumbnail" :alt="template.name" class="w-full h-full object-cover" />
            </div>
            <div
              v-else
              class="list-cover"
              :class="template.mediaType === 'video' ? 'is-video' : 'is-image'"
              aria-hidden="true"
            >
              <component :is="template.mediaType === 'video' ? Film : ImageIcon" :size="24" />
              <span>{{ template.mediaType === 'video' ? 'VIDEO' : 'IMAGE' }}</span>
            </div>
            <div class="flex-1 min-w-0">
              <div class="flex items-start justify-between mb-2">
                <h3 class="text-base font-bold tx-default">{{ template.name }}</h3>
                <div class="flex items-center gap-2">
                  <button @click="handleQuickTry(template.id)" class="px-3 py-1 bg-brand tx-inverse font-bold rounded text-xs transition-colors hover-bg-brand-light">
                    <component :is="Zap" :size="12" class="inline-block mr-1" /> 载入
                  </button>
                  <button @click="handleViewDetails(template.id)" class="px-3 py-1 bg-surface-elevated tx-default border border-brand rounded text-xs transition-colors hover-border-bright">
                    详情
                  </button>
                  <button @click="handleDelete(template.id)" class="p-1 transition-colors opacity-0 group-hover:opacity-100 delete-btn" title="删除">
                    <component :is="Trash2" :size="14" class="tx-error" />
                  </button>
                </div>
              </div>
              <p class="text-xs tx-muted mb-2">{{ template.description }}</p>
              <div class="flex items-center gap-3 text-xs tx-dim">
                <span><component :is="Star" :size="13" class="list-icon" /> {{ template.stats.rating.toFixed(1) }}</span>
                <span><component :is="Flame" :size="13" class="list-icon" /> {{ template.stats.usageCount }}</span>
                <span>GPU: {{ template.gpuCompatibility.minVRAM }}GB+</span>
                <span v-for="tag in template.tags.slice(0, 3)" :key="tag" class="px-1.5 py-0.5 bg-brand-subtle tx-brand rounded text-xs">{{ tag }}</span>
              </div>
            </div>
          </div>
        </div>
      </div>
      </div>

      <!-- 底部导航栏 -->
      <div v-if="currentLayer === 'params'" class="shrink-0 flex items-center justify-center bg-glass backdrop-blur-xs border-t border-brand px-8 py-3 relative">
      <div class="tx-muted text-sm absolute right-8">
        {{ filteredTemplates.length }} 个匹配 · 第 {{ page }}/{{ totalPages }} 页
      </div>
      <div class="flex items-center gap-2">
        <button @click="goPage(page - 1)" :disabled="page === 1"
          class="px-3 py-1 bg-surface tx-default rounded transition-colors disabled:tx-dim text-sm">上一页</button>
        <div class="flex items-center gap-1">
          <button v-for="p in totalPages" :key="p" @click="goPage(p)"
            :class="['px-3 py-1 rounded transition-colors text-sm', p === page ? 'bg-brand tx-inverse font-bold' : 'bg-surface tx-default']"
          >{{ p }}</button>
        </div>
        <button @click="goPage(page + 1)" :disabled="page === totalPages"
          class="px-3 py-1 bg-surface tx-default rounded transition-colors disabled:tx-dim text-sm">下一页</button>
      </div>
    </div>

    <!-- 模板详情弹窗 -->
    <TemplateDetailModal
      v-if="selectedTemplate"
      :template="selectedTemplate"
      @close="selectedTemplate = null"
      @quick-try="handleQuickTry"
      @restore="handleRestoreToScanner"
      @switch-schema="handleSwitchSchema"
      @delete-schema="handleDeleteSchema"
      @download-component="handleDownloadComponent"
      @download-schema="handleDownloadSchema"
      @replace-api-workflow="handleReplaceApiWorkflow"
      @replace-frontend-workflow="handleReplaceFrontendWorkflow"
      @upload-schema="handleUploadSchema"
      @upload-thumbnail="handleUploadThumbnail"
      @update-metadata="handleUpdateMetadata"
    />
    </div>

    <!-- 工作流层 -->
    <div v-if="currentLayer === 'workflow'" class="px-8 py-6">
      <WorkflowLibrary />
    </div>

    <!-- 快速试用抽屉 -->
    <QuickTryDrawer
      :is-open="showQuickTry"
      :template-id="quickTryTemplateId"
      :template-info="quickTryTemplate"
      :form-params="quickTryFormParams"
      :param-schema-id="quickTryParamSchemaId"
      :initial-params="quickTryInitialParams"
      @close="handleCloseQuickTry"
      @manage-presets="showQuickTryManageDialog = true"
    />

    <!-- 快速试用中的预设管理弹窗 -->
    <PresetManageDialog
      :visible="showQuickTryManageDialog"
      :presets="quickTryPresets"
      @close="showQuickTryManageDialog = false"
      @delete="handleQuickTryDeletePreset"
      @set-default="handleQuickTrySetDefault"
      @export="exportQuickTryPreset"
      @import="handleQuickTryImportPreset"
    />

    <!-- 大图查看器 -->
    <Teleport to="body">
      <div v-if="imageViewer" class="image-viewer-backdrop" @click.self="closeImageViewer">
        <div class="image-viewer-container">
          <div class="image-viewer-header">
            <span class="image-viewer-title">{{ imageViewer.name }}</span>
            <button @click="closeImageViewer" class="image-viewer-close" title="返回">
              <component :is="X" :size="20" />
            </button>
          </div>
          <div class="image-viewer-body">
            <img :src="imageViewer.url" :alt="imageViewer.name" />
          </div>
        </div>
      </div>
    </Teleport>
  </div>
</template>

<script setup lang="ts">
import { defineAsyncComponent, ref, computed, onActivated, onMounted, watch, nextTick } from 'vue'

defineOptions({ name: 'TemplatesView' })
import { useRouter, useRoute } from 'vue-router'
import LoadingFallback from '@/components/LoadingFallback.vue'
import PageHeader from '@/components/layout/PageHeader.vue'
import { useTemplateMarket } from './composables/useTemplateMarket'
import { ENGINE_SCOPE_OPTIONS, MEDIA_TYPE_OPTIONS } from './types'
import type { EngineScope, MediaType, TaskType } from './types'
import { useTaskTypeFilter } from './composables/useTaskTypeFilter'
import TemplateCard from './components/TemplateCard.vue'
import { useNotify } from '@/composables/useNotify'
import { Store, Inbox, AlertTriangle, Zap, Trash2, Cloud, LayoutGrid, List, Star, Flame, Plus, X, Layers, Film, Image as ImageIcon } from 'lucide-vue-next'
import { resolveIcon } from '@/composables/useIcon'
import { NTabs, NTabPane } from 'naive-ui'
import WorkflowLibrary from './components/WorkflowLibrary.vue'
import QuickTryDrawer from './components/QuickTryDrawer.vue'
import PresetManageDialog from '@/shared/presets/PresetManageDialog.vue'
import { useParamPresets } from '@/shared/presets/useParamPresets'

const notify = useNotify()
const currentLayer = ref<'params' | 'workflow'>('params')

const TemplateDetailModal = defineAsyncComponent({
  loader: () => import('./components/TemplateDetailModal.vue'),
  loadingComponent: LoadingFallback
})

const router = useRouter()
const route = useRoute()

const {
  templates,
  groupStats,
  filters,
  loading,
  error,
  filteredTemplates,
  fetchTemplates,
  updateFilters,
  resetFilters,
  toggleFavorite,
  deleteTemplate,
  switchParamSchema,
  deleteParamSchema,
  downloadComponent,
  downloadParamSchema,
  replaceApiWorkflow,
  replaceFrontendWorkflow,
  uploadParamSchema,
  uploadThumbnail,
  updateMetadata,
  reassignTaskType
} = useTemplateMarket()

// ---- 动态任务类型管理 ----
const {
  taskTypeOptions,
  optionsFor,
  addTaskType,
  removeTaskType,
  renameTaskType,
  resetToDefaults
} = useTaskTypeFilter()

const addingTaskType = ref(false)
const newTaskTypeLabel = ref('')
const newTaskInput = ref<HTMLInputElement | null>(null)

async function startAddTaskType() {
  addingTaskType.value = true
  newTaskTypeLabel.value = ''
  await nextTick()
  newTaskInput.value?.focus()
}

function confirmAddTaskType() {
  const label = newTaskTypeLabel.value.trim()
  if (!label) { addingTaskType.value = false; return }
  const mt = (filters.value.mediaType || 'image') as MediaType
  addTaskType(mt, label)
  addingTaskType.value = false
  newTaskTypeLabel.value = ''
}

function cancelAddTaskType() {
  addingTaskType.value = false
  newTaskTypeLabel.value = ''
}

// ---- 重命名 ----
const renamingValue = ref<string | null>(null)
const renameLabel = ref('')
const renameInput = ref<HTMLInputElement | null>(null)

async function startRename(optValue: string, currentLabel: string) {
  renamingValue.value = optValue
  renameLabel.value = currentLabel
  await nextTick()
  renameInput.value?.focus()
  renameInput.value?.select()
}

function confirmRename() {
  const val = renamingValue.value
  const label = renameLabel.value.trim()
  if (val && label) {
    const mt = (filters.value.mediaType || 'image') as MediaType
    renameTaskType(mt, val, label)
  }
  renamingValue.value = null
  renameLabel.value = ''
}

function cancelRename() {
  renamingValue.value = null
  renameLabel.value = ''
}

async function handleDeleteTaskType(optValue: string) {
  const mt = (filters.value.mediaType || 'image') as MediaType
  // 目标归入类型：image → custom, video → custom_video
  const fallbackType = mt === 'video' ? 'custom_video' : 'custom'
  // 先迁移该分类下的模板到「自定义」
  await reassignTaskType(optValue, fallbackType)
  // 再移除筛选选项
  removeTaskType(mt, optValue)
  // 如果当前筛选的是被删除的类型，切回全部
  if (filters.value.taskType === optValue) {
    filters.value.taskType = undefined
  }
}

const viewMode = ref<'grid' | 'list'>('grid')
const favoritedTemplates = ref<Set<string>>(new Set())
const selectedTemplate = ref<any>(null)
const searchQuery = ref('')

// 大图查看器
const imageViewer = ref<{ url: string; name: string } | null>(null)
function handleViewThumbnail(url: string, name: string) {
  imageViewer.value = { url, name }
}
function closeImageViewer() {
  imageViewer.value = null
}

// ---- QuickTry 抽屉 ----
const showQuickTry = ref(false)
const quickTryTemplateId = ref<string | null>(null)
const quickTryDetail = ref<any>(null)
const quickTryInitialParams = ref<Record<string, any> | null>(null)
const showQuickTryManageDialog = ref(false)

const quickTryTemplate = computed(() => {
  const detail = quickTryDetail.value
  if (detail && detail.id === quickTryTemplateId.value) {
    return {
      ...detail,
      engineScope: detail.target_engine || detail.engine_scope || detail.engineScope,
      taskType: detail.task_type || detail.taskType,
      exposedParams: detail.exposed_params || detail.exposedParams || [],
      paramSchemas: detail.param_schemas || detail.paramSchemas || [],
    }
  }
  return templates.value.find(t => t.id === quickTryTemplateId.value) || null
})

const quickTryParamSchemaId = computed(() => {
  const defaultSchema = quickTryTemplate.value?.paramSchemas?.find((s: any) => s.isDefault)
  return defaultSchema?.id || ''
})

// QuickTry 的预设（用于管理弹窗）
const {
  presets: quickTryPresets,
  loadPresets: loadQuickTryPresets,
  deletePreset: deleteQuickTryPreset,
  setDefault: setQuickTryDefault,
  exportPreset: exportQuickTryPreset,
  importPreset: importQuickTryPreset,
} = useParamPresets(quickTryParamSchemaId.value)

watch(quickTryParamSchemaId, (newId) => {
  if (newId) loadQuickTryPresets(newId)
})

// 将 exposedParams 映射为 QuickTryDrawer 的 formParams
const quickTryFormParams = computed(() => {
  const params = quickTryTemplate.value?.exposedParams
  if (!params || params.length === 0) return undefined

  const result: Record<string, any> = {}
  for (const p of params) {
    // 跳过隐藏参数与暂不支持的资源类参数
    if (p.hidden) continue
    if (['asset', 'asset_picker', 'mask'].includes(p.type)) continue

    let formType: 'text' | 'number' | 'select' | 'image' = 'text'
    if (p.type === 'number' || p.type === 'slider' || p.type === 'seed') {
      formType = 'number'
    } else if (p.type === 'combo' || p.type === 'boolean' || p.type === 'select') {
      formType = 'select'
    } else if (['image', 'image_array', 'image_upload'].includes(p.type)) {
      formType = 'image'
    }

    const entry: any = {
      label: p.label,
      type: formType,
      required: p.required || false,
      group: p.group,
      display_order: p.display_order,
      hint: p.description || undefined,
      rows: p.type === 'textarea' ? 3 : undefined,
      default: p.default,
      multiple: p.type === 'image_array',
      maxFiles: p.max || 4,
    }

    if (p.min !== undefined) entry.min = p.min
    if (p.max !== undefined) entry.max = p.max
    if (p.step !== undefined) entry.step = p.step

    // 处理 options
    if (formType === 'select') {
      if (p.type === 'boolean') {
        entry.options = [
          { label: '是', value: true },
          { label: '否', value: false },
        ]
      } else if (Array.isArray(p.options)) {
        entry.options = p.options.map((o: any) =>
          typeof o === 'string' ? { label: o, value: o } : o
        )
      }
    }

    result[p.key] = entry
  }
  return Object.keys(result).length > 0 ? result : undefined
})

// 分页
const page = ref(1)
const pageSize = 20
const totalPages = computed(() => Math.ceil(filteredTemplates.value.length / pageSize))
const paginatedTemplates = computed(() => {
  const start = (page.value - 1) * pageSize
  return filteredTemplates.value.slice(start, start + pageSize)
})
function goPage(p: number) {
  if (p >= 1 && p <= totalPages.value) page.value = p
}

// 当前媒体类型对应的任务类型选项（动态，可增删）
const currentTaskTypeOptions = computed(() => {
  const mt = (filters.value.mediaType || 'image') as MediaType
  return optionsFor(mt)
})

// 分组统计计数
function getEngineScopeCount(es: EngineScope): number {
  const esData = groupStats.value[es]
  if (!esData) return 0
  let count = 0
  for (const mt of Object.values(esData)) {
    for (const c of Object.values(mt)) count += c
  }
  return count
}

/** 当前引擎筛选未指定时，媒体/任务计数要跨本地与云端求和。 */
function activeEngineScopes(): EngineScope[] {
  return filters.value.engineScope ? [filters.value.engineScope] : ['local', 'cloud']
}

function getMediaTypeCount(mt: MediaType): number {
  return activeEngineScopes().reduce((total, es) => {
    const mtData = groupStats.value[es]?.[mt]
    if (!mtData) return total
    return total + Object.values(mtData).reduce((s, c) => s + c, 0)
  }, 0)
}

function getTaskTypeCount(tt: TaskType): number {
  const mt = filters.value.mediaType || 'image'
  return activeEngineScopes().reduce((total, es) => {
    return total + (groupStats.value[es]?.[mt]?.[tt] || 0)
  }, 0)
}

function getAllTaskTypeCount(): number {
  const mt = filters.value.mediaType || 'image'
  return activeEngineScopes().reduce((total, es) => {
    const mtData = groupStats.value[es]?.[mt]
    if (!mtData) return total
    return total + Object.values(mtData).reduce((s, c) => s + c, 0)
  }, 0)
}

let searchTimer: ReturnType<typeof setTimeout> | null = null
watch([() => filters.value, searchQuery, currentLayer], () => { page.value = 1 })

function onSearchInput() {
  if (searchTimer) clearTimeout(searchTimer)
  searchTimer = setTimeout(() => {
    updateFilters({ search: searchQuery.value || undefined })
  }, 300)
}

async function loadQuickTryDetail(templateId: string) {
  const response = await fetch(`/api/templates/${templateId}`)
  if (!response.ok) throw new Error('模板详情加载失败')
  const payload = await response.json()
  quickTryDetail.value = payload.data || payload
}

const handleQuickTry = async (templateId: string) => {
  const template = templates.value.find(t => t.id === templateId)
  if (template?.mediaType === 'video') {
    // 快速试用抽屉只承载图像模板；视频模板继续走已有的参数/管线入口
    handleRestoreToScanner(templateId)
    return
  }

  quickTryTemplateId.value = templateId
  quickTryDetail.value = null
  quickTryInitialParams.value = null
  try {
    await loadQuickTryDetail(templateId)
  } catch (e) {
    console.error('快速试用模板详情加载失败:', e)
    notify.error('模板详情加载失败，已使用列表摘要')
  }
  showQuickTry.value = true
}

function handleCloseQuickTry() {
  showQuickTry.value = false
  quickTryTemplateId.value = null
  quickTryDetail.value = null
  quickTryInitialParams.value = null
}

async function handleQuickTryDeletePreset(presetId: string) {
  try {
    await deleteQuickTryPreset(presetId)
  } catch (e) {
    console.error('删除预设失败:', e)
  }
}

async function handleQuickTrySetDefault(presetId: string) {
  try {
    await setQuickTryDefault(presetId)
  } catch (e) {
    console.error('设为默认失败:', e)
  }
}

async function handleQuickTryImportPreset(file: File) {
  try {
    await importQuickTryPreset(file)
  } catch (e) {
    console.error('导入预设失败:', e)
  }
}

const handleViewDetails = (templateId: string) => {
  selectedTemplate.value = templates.value.find(t => t.id === templateId) || null
}

const handleToggleFavorite = async (templateId: string) => {
  await toggleFavorite(templateId)
  if (favoritedTemplates.value.has(templateId)) {
    favoritedTemplates.value.delete(templateId)
  } else {
    favoritedTemplates.value.add(templateId)
  }
}

const handleDelete = async (templateId: string) => {
  const template = templates.value.find(t => t.id === templateId)
  if (!template) return
  const ok = await notify.confirmDelete(template.name)
  if (!ok) return
  try {
    await deleteTemplate(templateId)
  } catch (err) {
    notify.error('删除失败: ' + (err instanceof Error ? err.message : '未知错误'))
  }
}

const handleRestoreToScanner = (templateId: string) => {
  const template = templates.value.find(t => t.id === templateId)
  if (!template) return

  if (template.engineScope === 'cloud') {
    router.push({ name: 'CloudBuilder', query: { templateId } })
  } else {
    router.push({ name: 'ScannerParams', query: { edit: templateId } })
  }
}

const handleSwitchSchema = async (templateId: string, schemaId: string) => {
  try {
    await switchParamSchema(templateId, schemaId)
    selectedTemplate.value = templates.value.find(t => t.id === templateId) || null
  } catch {
    notify.error('切换失败')
  }
}

const handleDeleteSchema = async (templateId: string, schemaId: string) => {
  const ok = await notify.confirm('确认删除', '确定要删除该参数面单吗？')
  if (!ok) return
  try {
    await deleteParamSchema(templateId, schemaId)
    await fetchTemplates()
    selectedTemplate.value = templates.value.find(t => t.id === templateId) || null
  } catch {
    notify.error('删除失败')
  }
}

const handleDownloadComponent = (templateId: string, component: string) => {
  downloadComponent(templateId, component as 'api-workflow' | 'frontend-workflow')
}

const handleDownloadSchema = (templateId: string, schemaId: string) => {
  downloadParamSchema(templateId, schemaId)
}

const handleReplaceApiWorkflow = async (templateId: string, file: File) => {
  try {
    const workflow = JSON.parse(await file.text())
    await replaceApiWorkflow(templateId, workflow)
    await fetchTemplates()
    selectedTemplate.value = templates.value.find(t => t.id === templateId) || null
    notify.success('API 工作流替换成功')
  } catch (err) {
    notify.error('替换失败: ' + (err instanceof Error ? err.message : '未知错误'))
  }
}

const handleReplaceFrontendWorkflow = async (templateId: string, file: File) => {
  try {
    const workflow = JSON.parse(await file.text())
    await replaceFrontendWorkflow(templateId, workflow)
    await fetchTemplates()
    selectedTemplate.value = templates.value.find(t => t.id === templateId) || null
    notify.success('前端工作流替换成功')
  } catch (err) {
    notify.error('替换失败: ' + (err instanceof Error ? err.message : '未知错误'))
  }
}

const handleUploadSchema = async (templateId: string, file: File) => {
  try {
    const schemaJson = JSON.parse(await file.text())
    await uploadParamSchema(templateId, schemaJson)
    await fetchTemplates()
    selectedTemplate.value = templates.value.find(t => t.id === templateId) || null
    notify.success('参数面单导入成功')
  } catch (err) {
    notify.error('导入失败: ' + (err instanceof Error ? err.message : '未知错误'))
  }
}

const handleUploadThumbnail = async (templateId: string, file: File) => {
  try {
    await uploadThumbnail(templateId, file)
    await fetchTemplates()
    selectedTemplate.value = templates.value.find(t => t.id === templateId) || null
  } catch (err) {
    notify.error('封面上传失败: ' + (err instanceof Error ? err.message : '未知错误'))
  }
}

const handleUpdateMetadata = async (templateId: string, metadata: Record<string, any>) => {
  try {
    await updateMetadata(templateId, metadata)
    await fetchTemplates()
    selectedTemplate.value = templates.value.find(t => t.id === templateId) || null
  } catch (err) {
    notify.error('保存失败: ' + (err instanceof Error ? err.message : '未知错误'))
  }
}

onMounted(async () => {
  await fetchTemplates()
  await handleRestore()
})

// keep-alive 缓存返回时刷新模板列表（跳过 query 恢复逻辑）
onActivated(() => {
  fetchTemplates()
})

const handleRestore = async () => {
  const templateId = route.query.templateId as string
  const restoreId = route.query.restoreId as string
  if (!templateId) return

  try {
    let targetTemplateId = templateId
    let params: Record<string, any> | null = null

    if (restoreId) {
      const response = await fetch(`/api/library/${restoreId}/restore`, { method: 'POST' })
      if (!response.ok) throw new Error('Failed to restore')
      const result = await response.json()
      const data = result.data || result
      targetTemplateId = (data?.template_id as string) || templateId
      params = (data?.params as Record<string, any>) || null
    }

    if (!templates.value.some(t => t.id === targetTemplateId)) {
      await fetchTemplates()
    }

    quickTryTemplateId.value = targetTemplateId
    quickTryDetail.value = null
    await loadQuickTryDetail(targetTemplateId)
    quickTryInitialParams.value = params
    showQuickTry.value = true
    router.replace({ path: '/templates' })
  } catch (err) {
    console.error('还原失败:', err)
    notify.error('还原失败：' + (err instanceof Error ? err.message : '未知错误'))
  }
}
</script>

<style scoped>
/* === Page background === */
.templates-view {
  height: 100%;
  min-height: 0;
  overflow: hidden;
  background: var(--color-bg-primary);
  background-image:
    radial-gradient(circle at 10% 20%, var(--color-brand-primary-soft) 0%, transparent 50%),
    radial-gradient(circle at 90% 80%, rgba(255, 0, 170, 0.025) 0%, transparent 50%);
}

/* === Header === */
.header {
  border-bottom: 1px solid var(--color-brand-primary-soft);
  background: var(--color-bg-glass);
  backdrop-filter: blur(8px);
}

/* === Text colors === */
.tx-default { color: var(--color-text-primary); }
.tx-muted { color: var(--color-text-tertiary); }
.tx-dim { color: var(--color-text-quaternary); }
.tx-brand { color: var(--color-primary-400); }
.tx-error { color: var(--color-error-400); }
.tx-inverse { color: var(--color-text-inverse); }
.tx-secondary-light { color: var(--color-secondary-300); }

/* === Background colors === */
.bg-surface { background: var(--color-bg-tertiary); }
.bg-surface-dim { background: rgba(31, 41, 55, 0.6); }
.bg-glass { background: var(--color-bg-glass); }
.bg-brand { background: var(--color-primary-500); }
.bg-brand-faded { background: var(--color-brand-primary); }
.bg-brand-subtle { background: var(--color-brand-primary-soft); }
.bg-error-subtle { background: rgba(255, 0, 85, 0.1); }
.bg-secondary-subtle { background: rgba(255, 0, 170, 0.2); }

/* === Border colors === */
.border-default { border-color: var(--color-border-primary); }
.border-brand { border-color: var(--color-brand-primary-soft); }
.border-brand-subtle { border-color: var(--color-brand-primary-soft); }
.border-error { border-color: rgba(255, 0, 85, 0.3); }
.border-secondary { border-color: rgba(255, 0, 170, 0.4); }

/* === Hover states === */
.bg-surface:hover { background: var(--color-bg-elevated); }
.bg-surface-dim:hover { background: var(--color-bg-tertiary); }
.hover-border-bright:hover { border-color: var(--color-brand-primary); }
.bg-secondary-subtle:hover { background: rgba(255, 0, 170, 0.3); }
.hover-bg-brand-light:hover { background: var(--color-primary-400); }

/* === Focus states === */
.focus-border-brand:focus { border-color: var(--color-brand-primary); }

/* === Delete button === */
.delete-btn { border-radius: 4px; }
.delete-btn:hover { background: rgba(255, 0, 85, 0.2); }

/* === Utility === */
.placeholder-dim::placeholder { color: var(--color-text-quaternary); }

/* === Layer tabs bar (inside header) === */
.layer-tabs-bar {
  margin: 0;
}

.layer-tabs-bar :deep(.n-tabs-nav) {
  background: transparent;
}

.layer-tabs-bar :deep(.n-tabs-tab) {
  color: var(--color-text-tertiary);
  font-weight: var(--font-weight-medium);
  font-size: 14px;
}

.layer-tabs-bar :deep(.n-tabs-tab.n-tabs-tab--active) {
  color: var(--color-primary-400);
}

.layer-tabs-bar :deep(.n-tabs-bar) {
  border-bottom-color: transparent;
}

/* === Filter rows === */
.filter-row {
  display: flex; align-items: center; gap: 6px; margin-bottom: 4px;
}
.filter-label {
  font-size: 11px; color: var(--color-text-quaternary); width: 36px; flex-shrink: 0;
  text-transform: uppercase; letter-spacing: 0.05em;
}
.filter-pill {
  padding: 3px 10px; border-radius: 6px; font-size: 12px; font-weight: 500;
  background: var(--color-bg-tertiary); border: 1px solid transparent;
  color: var(--color-text-tertiary); cursor: pointer;
  transition: all 0.15s; white-space: nowrap;
}
.filter-pill:hover {
  background: var(--color-bg-elevated); border-color: var(--color-brand-primary-soft);
  color: var(--color-text-primary);
}
.filter-pill.active {
  background: var(--color-primary-500);
  color: #03110f;
  border-color: var(--color-primary-300);
  font-weight: 600;
  box-shadow: 0 0 0 1px rgba(56, 230, 210, 0.18), 0 3px 10px rgba(20, 184, 166, 0.12);
}
.filter-pill.active:hover {
  background: var(--color-primary-400);
  color: #03110f;
  border-color: var(--color-primary-200);
}
.filter-pill-sm {
  padding: 2px 8px; border-radius: 100px; font-size: 11px;
}
.filter-count { font-size: 10px; opacity: 0.65; }
.filter-pill.active .filter-count {
  color: #03110f;
  opacity: 0.8;
  font-weight: 600;
}

/* === 任务类型增删 UI === */
.task-delete-x {
  flex-shrink: 0;
  border-radius: 50%;
}
.task-delete-x:hover {
  color: var(--color-error-400);
}
/* 内置任务类型隐藏删除按钮 */
.builtin-hidden {
  display: none;
}
/* 允许删除的 pill 右侧留一点空间给 X 按钮 */
.filter-pill-sm.group:hover .task-delete-x:not(.builtin-hidden) {
  opacity: 1;
}

/* 添加按钮 */
.task-add-input {
  width: 100px;
  padding: 2px 6px;
  border-radius: 4px;
  font-size: 11px;
  background: var(--color-bg-tertiary);
  border: 1px solid var(--color-border-primary);
  color: var(--color-text-primary);
  outline: none;
}
.task-add-input:focus {
  border-color: var(--color-primary-500);
}
.task-add-btn-confirm,
.task-add-btn-cancel {
  padding: 0 4px;
  border-radius: 3px;
  font-size: 11px;
  line-height: 1.4;
  border: none;
  cursor: pointer;
  background: transparent;
  color: var(--color-text-tertiary);
  transition: color 0.15s;
}
.task-add-btn-confirm:hover {
  color: var(--color-primary-400);
}
.task-add-btn-cancel:hover {
  color: var(--color-error-400);
}

/* 重命名输入框 */
.task-rename-input {
  width: 70px;
  padding: 0 4px;
  border-radius: 3px;
  font-size: 11px;
  background: var(--color-bg-elevated);
  border: 1px solid var(--color-primary-500);
  color: var(--color-text-primary);
  outline: none;
  line-height: 1.4;
}

.hover-tx-default:hover { color: var(--color-text-primary); }

/* === 列表视图无封面占位 === */
.list-cover {
  --cover-accent: 56, 230, 210;
  width: 7rem;
  height: 7rem;
  flex-shrink: 0;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 6px;
  border: 1px solid rgba(var(--cover-accent), 0.2);
  border-radius: 0.5rem;
  color: rgba(var(--cover-accent), 0.9);
  background:
    radial-gradient(120% 120% at 100% 0%, rgba(var(--cover-accent), 0.16) 0%, transparent 60%),
    var(--color-surface-card-alt);
}
.list-cover.is-video {
  --cover-accent: 154, 124, 255;
}
.list-cover span {
  font-size: 9px;
  font-weight: 700;
  letter-spacing: 0.12em;
  color: rgba(var(--cover-accent), 0.7);
}

/* === 大图查看器 === */
.image-viewer-backdrop {
  position: fixed;
  inset: 0;
  z-index: 10000;
  background: rgba(0, 0, 0, 0.9);
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 24px;
  backdrop-filter: blur(4px);
}
.image-viewer-container {
  display: flex;
  flex-direction: column;
  max-width: 95vw;
  max-height: 95vh;
  background: var(--color-bg-secondary);
  border: 1px solid var(--color-border-primary);
  border-radius: 12px;
  overflow: hidden;
  box-shadow: 0 20px 60px rgba(0, 0, 0, 0.5);
}
.image-viewer-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 10px 16px;
  border-bottom: 1px solid var(--color-border-subtle);
  background: var(--color-bg-glass);
}
.image-viewer-title {
  font-size: 14px;
  font-weight: 600;
  color: var(--color-text-primary);
}
.image-viewer-close {
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 4px;
  border: none;
  border-radius: 6px;
  background: var(--color-bg-tertiary);
  color: var(--color-text-tertiary);
  cursor: pointer;
  transition: all 0.15s;
}
.image-viewer-close:hover {
  background: var(--color-bg-elevated);
  color: var(--color-text-primary);
}
.image-viewer-body {
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 16px;
  overflow: auto;
}
.image-viewer-body img {
  max-width: 100%;
  max-height: 80vh;
  object-fit: contain;
  border-radius: 4px;
}
</style>