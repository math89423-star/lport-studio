<!-- features/assets/components/ModelsPanel.vue -->
<template>
  <div class="models-panel">
    <div class="models-layout">
      <!-- 左侧：搜索 + 模型分类统计 -->
      <aside class="models-sidebar">
        <!-- 搜索框 -->
        <div class="asset-search-panel bg-gray-900/50 border border-cyan-500/20 rounded-lg">
          <h3 class="asset-panel-heading text-sm font-bold text-cyan-400">搜索模型</h3>
          <input
            v-model="searchQuery"
            type="text"
            placeholder="输入模型名称..."
            class="asset-search-input w-full bg-gray-800 border border-gray-700 rounded-lg text-white placeholder-gray-500 focus:outline-hidden focus:border-cyan-500 transition-colors"
          />
        </div>

        <div class="asset-category-panel bg-gray-900/50 border border-cyan-500/20 rounded-lg">
          <h3 class="asset-category-heading text-lg font-bold text-cyan-400 flex items-center gap-2">
            <component :is="BarChart" :size="18" />
            <span>模型分类统计</span>
            <span class="asset-category-count">{{ modelCategories.length }} 个分类</span>
          </h3>

          <div class="category-list">
            <button
              v-for="category in modelCategories"
              :key="category.type"
              @click="toggleCategoryFilter(category.type)"
              :class="[
                'category-item w-full flex items-center justify-between gap-3 rounded-lg transition-all',
                selectedCategories.includes(category.type)
                  ? 'bg-cyan-500/20 border border-cyan-500/50'
                  : 'bg-gray-800/50 border border-gray-700 hover:border-cyan-500/30'
              ]"
            >
              <div class="flex items-center gap-3">
                <component :is="category.icon" :size="32" class="text-cyan-400" />
                <div class="text-left">
                  <div class="text-sm font-bold text-white">{{ category.label }}</div>
                  <div class="text-xs text-gray-400">{{ category.count }} 个</div>
                </div>
              </div>
              <div class="text-xs text-gray-400">{{ formatSize(category.totalSize) }}</div>
            </button>
          </div>

        </div>
      </aside>

      <!-- 右侧：模型列表 -->
      <main class="models-main">
        <div class="models-main-scroll">
        <!-- 语义筛选栏：架构族系 + 语义角色 -->
        <div class="semantic-filter-area">
          <!-- 架构族系 -->
          <div class="filter-row" v-if="architectureFamilyFilters.length > 0">
            <span class="filter-label">架构</span>
            <button
              v-for="f in architectureFamilyFilters"
              :key="f.key"
              @click="toggleFamilyFilter(f.key)"
              :class="['filter-pill', { active: selectedFamilies.includes(f.key) }]"
            >
              {{ f.label }}
              <span class="filter-count">{{ f.count }}</span>
            </button>
            <button
              v-if="selectedFamilies.length > 0"
              @click="selectedFamilies = []"
              class="filter-pill filter-pill-clear"
            >
              <component :is="X" :size="10" />
            </button>
          </div>
          <!-- 语义角色 -->
          <div class="filter-row" v-if="semanticRoleFilters.length > 0">
            <span class="filter-label">角色</span>
            <button
              v-for="f in semanticRoleFilters"
              :key="f.key"
              @click="toggleRoleFilter(f.key)"
              :class="['filter-pill', { active: selectedRoles.includes(f.key) }]"
            >
              {{ f.label }}
              <span class="filter-count">{{ f.count }}</span>
            </button>
            <button
              v-if="selectedRoles.length > 0"
              @click="selectedRoles = []"
              class="filter-pill filter-pill-clear"
            >
              <component :is="X" :size="10" />
            </button>
          </div>
          <!-- 综合清除 -->
          <div class="filter-row" v-if="selectedFamilies.length > 0 || selectedRoles.length > 0">
            <button @click="selectedFamilies = []; selectedRoles = []" class="filter-pill filter-pill-clear filter-pill-clear-all">
              <component :is="X" :size="11" />
              清除语义筛选
            </button>
          </div>
        </div>

        <!-- 加载状态 -->
        <div v-if="loading" class="models-grid">
          <div
            v-for="i in 6"
            :key="i"
            class="asset-card-skeleton bg-gray-900/50 border border-cyan-500/20 rounded-lg animate-pulse"
          >
            <div class="flex gap-3 mb-3">
              <div class="w-12 h-12 bg-gray-800 rounded-lg"></div>
              <div class="flex-1 space-y-2">
                <div class="h-4 bg-gray-800 rounded w-3/4"></div>
                <div class="h-3 bg-gray-800 rounded w-1/2"></div>
              </div>
            </div>
            <div class="space-y-2">
              <div class="h-3 bg-gray-800 rounded"></div>
              <div class="h-3 bg-gray-800 rounded w-5/6"></div>
            </div>
          </div>
        </div>

        <!-- 错误状态 -->
        <div v-else-if="error" class="bg-red-500/10 border border-red-500/30 rounded-lg p-8 text-center">
          <component :is="AlertTriangle" :size="64" class="mx-auto mb-4 text-red-400" />
          <h3 class="text-xl font-bold text-red-400 mb-2">加载失败</h3>
          <p class="text-gray-400 mb-4">{{ error }}</p>
          <button
            @click="fetchModels"
            class="px-6 py-2 bg-cyan-500 hover:bg-cyan-400 text-black font-bold rounded-md transition-colors"
          >
            重试
          </button>
        </div>

        <!-- 空状态 -->
        <div v-else-if="filteredModels.length === 0" class="bg-gray-900/50 border border-cyan-500/20 rounded-lg p-12 text-center">
          <component :is="Package" :size="64" class="mx-auto mb-4 text-gray-500" />
          <h3 class="text-xl font-bold text-white mb-2">没有找到模型</h3>
          <p class="text-gray-400 mb-4">尝试调整筛选条件或搜索关键词</p>
          <button
            @click="clearAllFilters"
            class="px-6 py-2 bg-gray-700 hover:bg-gray-600 text-white rounded-md transition-colors"
          >
            重置筛选
          </button>
        </div>

        <!-- 模型网格 -->
        <div v-else class="models-grid">
          <ModelCard
            v-for="model in paginatedModels"
            :key="model.id"
            :model="model"
            @edit-metadata="handleEditMetadata"
            @view-details="handleViewDetails"
            @delete="handleDelete"
          />
        </div>

        </div><!-- .models-main-scroll -->

        <!-- 分页导航（固定底部） -->
        <div class="pagination-bar">
          <div class="pagination-info">
            显示 {{ (page - 1) * pageSize + 1 }} - {{ Math.min(page * pageSize, filteredModels.length) }}
            / 共 {{ filteredModels.length }} 个
          </div>
          <div class="pagination-buttons">
            <button
              @click="goPage(page - 1)"
              :disabled="page === 1"
              class="page-btn"
            >上一页</button>
            <button
              v-for="p in visiblePages"
              :key="p"
              @click="goPage(p)"
              :class="['page-btn', { active: p === page }]"
            >{{ p === -1 ? '...' : p }}</button>
            <button
              @click="goPage(page + 1)"
              :disabled="page === totalPages"
              class="page-btn"
            >下一页</button>
          </div>
        </div>
      </main>
    </div>

    <!-- 资产元数据编辑模态框 -->
    <AssetMetadataEditModal
      :is-open="isMetadataModalOpen"
      :model="selectedModel"
      @close="isMetadataModalOpen = false"
      @saved="handleMetadataSaved"
    />

    <!-- 资产详情模态框 -->
    <AssetMetadataDetailModal
      :is-open="isDetailModalOpen"
      :model="detailModel"
      @close="isDetailModalOpen = false"
      @edit="handleEditFromDetail"
    />
  </div>
</template>

<script setup lang="ts">
import { ref, computed, watch, onMounted, type Ref } from 'vue'
import { useNotify } from '@/composables/useNotify'
import ModelCard from './ModelCard.vue'
import AssetMetadataEditModal from './AssetMetadataEditModal.vue'
import AssetMetadataDetailModal from './AssetMetadataDetailModal.vue'
import { BarChart, AlertTriangle, Package, X } from '@/components/icons'
import { ASSET_TYPE_ICON, ASSET_TYPE_STATS_LABEL, MODEL_FAMILY_SORT_ORDER, getModelFamilyLabel } from '../constants'
import type { AssetTypeKey } from '../constants'
import axios from 'axios'

const notify = useNotify()
const props = defineProps<{
  probeId: string
  loading: boolean
  error: string | null
}>()

const emit = defineEmits<{
  'stats-update': [stats: any]
}>()

// 搜索关键词
const searchQuery = ref('')

// 资产类型筛选（侧边栏用，单选切换，默认只显示 Checkpoint；再次点击取消选中）
const selectedCategories = ref<string[]>(['checkpoint'])

// 语义筛选：架构族系 + 语义角色（多选，空=全部）
const selectedFamilies = ref<string[]>([])
const selectedRoles = ref<string[]>([])

// ── 动态语义筛选选项（从数据中提取）──
const SEMANTIC_ROLE_CN: Record<string, string> = {
  character: '角色', style: '画风', outfit: '服装', pose: '姿势',
  concept: '概念', detail: '细节增强', quality: '质量提升', effect: '特效',
  fix: '修复', background: '背景', expression: '表情', lighting: '光照',
  object: '物体', body: '身体', hair: '发型',
}

const architectureFamilyFilters = computed(() => {
  const countMap = new Map<string, number>()
  for (const m of models.value) {
    const af = m.architecture_family
    if (af) countMap.set(af, (countMap.get(af) || 0) + 1)
  }
  // 按 MODEL_FAMILY_SORT_ORDER 排序
  const entries = [...countMap.entries()]
  entries.sort((a, b) => (MODEL_FAMILY_SORT_ORDER[a[0]] || 99) - (MODEL_FAMILY_SORT_ORDER[b[0]] || 99))
  return entries.map(([key, count]) => ({ key, label: getModelFamilyLabel(key), count }))
})

const semanticRoleFilters = computed(() => {
  const countMap = new Map<string, number>()
  for (const m of models.value) {
    const sr = m.semantic_role
    if (sr) countMap.set(sr, (countMap.get(sr) || 0) + 1)
  }
  return [...countMap.entries()]
    .sort((a, b) => b[1] - a[1])
    .map(([key, count]) => ({ key, label: SEMANTIC_ROLE_CN[key] || key, count }))
})

// ── 分页 ──
const page = ref(1)
const pageSize = 16

const totalPages = computed(() => Math.ceil(filteredModels.value.length / pageSize))

const paginatedModels = computed(() => {
  const start = (page.value - 1) * pageSize
  return filteredModels.value.slice(start, start + pageSize)
})

const visiblePages = computed(() => {
  const current = page.value
  const total = totalPages.value
  const delta = 2
  const range: number[] = []

  for (let i = Math.max(2, current - delta); i <= Math.min(total - 1, current + delta); i++) {
    range.push(i)
  }

  if (current - delta > 2) range.unshift(-1)
  if (current + delta < total - 1) range.push(-1)

  range.unshift(1)
  if (total > 1) range.push(total)

  return range
})

// 模型数据
const models = ref<any[]>([])

// 元数据编辑模态框状态
const isMetadataModalOpen = ref(false)
const selectedModel = ref<any>(null)

// 详情模态框状态
const isDetailModalOpen = ref(false)
const detailModel = ref<any>(null)

// 模型分类统计 —— 动态从 API 数据中提取（对应 ComfyUI models/ 下实际文件夹）
// 使用 module-level ref 存储从 API 获得的原始分类数据
const rawCategoryData = ref<Record<string, { count: number; totalSize: number }>>({})

const modelCategories = computed(() => {
  // 从 API 原始数据动态构建分类列表
  const categories: Array<{
    type: string
    label: string
    icon: any
    count: number
    totalSize: number
  }> = []

  for (const [catKey, catData] of Object.entries(rawCategoryData.value)) {
    if (catData.count === 0) continue // 隐藏空文件夹
    const icon = ASSET_TYPE_ICON[catKey as AssetTypeKey] || Package
    const label = ASSET_TYPE_STATS_LABEL[catKey as AssetTypeKey] || catKey.replace(/_/g, ' ').replace(/\b\w/g, c => c.toUpperCase())
    categories.push({
      type: catKey,
      label,
      icon,
      count: catData.count,
      totalSize: catData.totalSize
    })
  }

  // 按文件总大小降序排列
  categories.sort((a, b) => b.totalSize - a.totalSize)
  return categories
})

// 过滤后的模型列表
const filteredModels = computed(() => {
  let result = models.value

  // 按资产类型筛选（侧边栏）
  if (selectedCategories.value.length > 0) {
    result = result.filter(m => selectedCategories.value.includes(m.type))
  }

  // 按架构族系筛选
  if (selectedFamilies.value.length > 0) {
    result = result.filter(m => m.architecture_family && selectedFamilies.value.includes(m.architecture_family))
  }

  // 按语义角色筛选
  if (selectedRoles.value.length > 0) {
    result = result.filter(m => m.semantic_role && selectedRoles.value.includes(m.semantic_role))
  }

  // 按搜索关键词筛选
  if (searchQuery.value.trim()) {
    const query = searchQuery.value.toLowerCase()
    result = result.filter(m =>
      m.name.toLowerCase().includes(query) ||
      m.path.toLowerCase().includes(query)
    )
  }

  return result
})

// 侧边栏：按资产类型筛选（单选切换，再次点击同一项取消选中显示全部）
const toggleCategoryFilter = (type: string) => {
  const idx = selectedCategories.value.indexOf(type)
  if (idx >= 0) {
    selectedCategories.value = []
  } else {
    selectedCategories.value = [type]
  }
}
const clearCategoryFilter = () => { selectedCategories.value = [] }

// 语义筛选：架构族系 + 语义角色（多选）
const toggleArrayFilter = (arr: Ref<string[]>, key: string) => {
  const idx = arr.value.indexOf(key)
  if (idx >= 0) arr.value.splice(idx, 1)
  else arr.value.push(key)
}
const toggleFamilyFilter = (key: string) => toggleArrayFilter(selectedFamilies, key)
const toggleRoleFilter = (key: string) => toggleArrayFilter(selectedRoles, key)

// 分页导航
const goPage = (p: number) => {
  if (p >= 1 && p <= totalPages.value) {
    page.value = p
  }
}

// 清除所有筛选
const clearAllFilters = () => {
  selectedCategories.value = ['checkpoint']
  selectedFamilies.value = []
  selectedRoles.value = []
  searchQuery.value = ''
  page.value = 1
}

// 处理编辑元数据
const handleEditMetadata = (model: any) => {
  selectedModel.value = model
  isMetadataModalOpen.value = true
}

// 处理元数据保存成功
const handleMetadataSaved = () => {
  // 刷新模型列表
  fetchModels()
}

// 格式化文件大小
const formatSize = (bytes: number): string => {
  if (bytes === 0) return '0 B'
  const k = 1024
  const sizes = ['B', 'KB', 'MB', 'GB', 'TB']
  const i = Math.floor(Math.log(bytes) / Math.log(k))
  return parseFloat((bytes / Math.pow(k, i)).toFixed(2)) + ' ' + sizes[i]
}

// 获取模型列表
const fetchModels = async () => {
  try {
    const params: any = {}
    if (props.probeId) {
      params.gpu_id = props.probeId
    }

    const res = await axios.get('/api/assets/models', { params })

    if (res.data.message === 'success') {
      const assetsData = res.data.data
      const gpuMap: Record<string, Array<{ id: number; name: string }>> = res.data.gpu_map || {}

      // 将后端返回的资产数据转换为前端模型格式
      const modelsList: any[] = []
      let idCounter = 1

      // 映射资产类型到前端类型
      const typeMapping: Record<string, string> = {
        'checkpoints': 'checkpoint',
        'loras': 'lora',
        'vae': 'vae',
        'embeddings': 'embedding',
        'controlnet': 'controlnet',
        'upscale_models': 'upscaler',
        'diffusion_models': 'diffusion_model'
      }

      // 重置原始分类数据
      const newRawCategoryData: Record<string, { count: number; totalSize: number }> = {}

      // 遍历所有资产类型
      for (const [category, items] of Object.entries(assetsData)) {
        const modelType = typeMapping[category] || category

        if (Array.isArray(items)) {
          // 初始化分类统计
          if (!newRawCategoryData[modelType]) {
            newRawCategoryData[modelType] = { count: 0, totalSize: 0 }
          }

          items.forEach((item: any) => {
            // 兼容两种格式：字符串（custom_nodes）和字典（模型文件）
            let path: string
            let size: number = 0

            if (typeof item === 'string') {
              // 旧格式：字符串
              path = item
            } else if (typeof item === 'object' && item.path) {
              // 新格式：{path: ..., size: ...}
              path = item.path
              size = item.size || 0
            } else {
              return // 跳过无效数据
            }

            // 动态分类统计（对应 ComfyUI models/ 下实际文件夹）
            newRawCategoryData[modelType].count++
            newRawCategoryData[modelType].totalSize += size

            const fileName = path.split('/').pop() || path.split('\\').pop() || path
            const gpuEntries = gpuMap[path] || []
            modelsList.push({
              id: String(idCounter++),
              name: fileName,
              type: modelType,
              path: path,
              size: size,
              metadata: null,
              gpuNames: gpuEntries.map((g: any) => g.name),
            })
          })
        }
      }

      // 写入动态分类数据（对应 ComfyUI models/ 下实际文件夹）
      rawCategoryData.value = newRawCategoryData

      // 🔧 新增：获取所有资产的元数据（路径优先匹配，文件名兜底）
      try {
        const metadataRes = await axios.get('/api/assets/metadata')
        if (metadataRes.data.message === 'success') {
          const byFilename = new Map<string, any>()
          const byFilePath = new Map<string, any>()
          for (const record of metadataRes.data.data) {
            byFilename.set(record.filename, record)
            if (record.file_path) {
              byFilePath.set(record.file_path, record)
            }
          }

          // 合并元数据到模型列表
          const filenameHits = new Map<string, number>()
          for (const model of modelsList) {
            // 优先按 file_path 精确匹配，其次按 filename
            const meta = byFilePath.get(model.path) || byFilename.get(model.name)
            if (meta) {
              model.metadata = meta.metadata
              model.architecture_family = meta.architecture_family
              model.semantic_role = meta.semantic_role
              model.is_enabled = meta.is_enabled
              const cnt = (filenameHits.get(model.name) || 0) + 1
              filenameHits.set(model.name, cnt)
            }
          }

          // 同名文件冲突告警
          for (const [name, count] of filenameHits) {
            if (count > 1) {
              console.warn(`[Assets] 检测到同名文件 "${name}" 在多个路径下，元数据可能串用，建议检查。`)
            }
          }
        }
      } catch (metadataErr) {
        console.warn('Failed to fetch metadata:', metadataErr)
        // 元数据获取失败不影响模型列表显示
      }

      models.value = modelsList

      // 更新统计信息
      emit('stats-update', {
        total: models.value.length,
        byType: modelCategories.value.reduce((acc, cat) => {
          acc[cat.type] = cat.count
          return acc
        }, {} as Record<string, number>)
      })
    }
  } catch (err) {
    console.error('Failed to fetch models:', err)
  }
}

// 查看详情
const handleViewDetails = (modelId: string) => {
  // 找到对应的模型
  const model = models.value.find(m => m.id === modelId)
  if (model) {
    detailModel.value = model
    isDetailModalOpen.value = true
  }
}

// 从详情模态框打开编辑
const handleEditFromDetail = (model: any) => {
  isDetailModalOpen.value = false
  selectedModel.value = model
  isMetadataModalOpen.value = true
}

// 删除模型（物理文件删除，危险操作，需二次确认）
const handleDelete = async (modelId: string) => {
  const model = models.value.find(m => m.id === modelId)
  if (!model) return

  const confirmed = await notify.confirm(
    '删除物理模型文件',
    `确定要删除 "${model.name}" 吗？此操作将永久删除磁盘上的物理文件，不可恢复。`
  )
  if (!confirmed) return

  try {
    await axios.delete(`/api/assets/${modelId}/`)
    notify.success(`已删除: ${model.name}`)
    await fetchModels()
  } catch (err: any) {
    notify.error('删除失败: ' + (err?.response?.data?.detail || err.message))
  }
}

// 监听探针变化
watch(() => props.probeId, () => {
  fetchModels()
})

// 筛选条件变化时重置页码
watch([selectedCategories, selectedFamilies, selectedRoles, searchQuery], () => {
  page.value = 1
})

// 初始化
onMounted(() => {
  fetchModels()
})

defineExpose({ fetchModels })
</script>

<style scoped>
/* 固定高度布局：左固定，右独立滚动 */
.models-panel {
  height: calc(100vh - 220px);
  overflow: hidden;
}
.models-layout {
  display: flex; gap: 1.5rem;
  height: 100%;
}
.models-sidebar {
  width: 320px; flex-shrink: 0;
  height: 100%;
  display: flex; flex-direction: column; gap: 1rem;
}
.models-sidebar > * {
  flex-shrink: 0;
}
/* 分类统计卡片占满剩余空间（搜索框在上方） */
.models-sidebar > :last-child {
  flex: 1;
  display: flex; flex-direction: column;
  overflow: hidden;
}
.models-sidebar > :last-child > .category-list {
  flex: 1;
  max-height: none;
}
.models-main {
  flex: 1; min-width: 0;
  height: 100%;
  display: flex;
  flex-direction: column;
  overflow: hidden;
}

.models-main-scroll {
  flex: 1;
  min-height: 0;
  overflow-y: auto;
  overflow-x: hidden;
  padding-right: 8px;
  scrollbar-gutter: stable;
}

.models-grid {
  display: grid;
  grid-template-columns: repeat(1, minmax(0, 1fr));
  gap: 1.5rem;
}
@media (min-width: 1200px) {
  .models-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); }
}
@media (min-width: 1400px) {
  .models-grid { grid-template-columns: repeat(3, minmax(0, 1fr)); }
}
@media (min-width: 1800px) {
  .models-grid { grid-template-columns: repeat(4, minmax(0, 1fr)); }
}

.category-list {
  display: flex;
  flex-direction: column;
  gap: 0.75rem;
  max-height: 480px;
  overflow-y: auto;
  padding-right: 4px;
  scrollbar-gutter: stable;
}

.asset-search-panel {
  padding: 1rem;
}
.asset-panel-heading {
  margin-bottom: 0.75rem;
}
.asset-search-input {
  padding: 0.5rem 1rem;
}

.asset-category-panel {
  padding: 1.25rem;
}
.asset-category-heading {
  margin-bottom: 1.25rem;
}
.asset-category-count {
  margin-left: auto;
  color: var(--color-text-muted);
  font-size: 11px;
  font-weight: 500;
}
.category-item {
  padding: 0.625rem 0.75rem;
}
.asset-card-skeleton {
  padding: 1rem;
}
.category-list::-webkit-scrollbar {
  width: 4px;
}
.category-list::-webkit-scrollbar-track {
  background: transparent;
}
.category-list::-webkit-scrollbar-thumb {
  background: var(--color-brand-primary-soft);
  border-radius: 2px;
}
.category-list::-webkit-scrollbar-thumb:hover {
  background: var(--color-brand-primary);
}

/* ── 语义 Token 覆盖 Tailwind 硬编码色 ── */
/* Surface */
.models-sidebar .bg-gray-900\/50,
.models-main .bg-gray-900\/50 { background-color: var(--color-surface-card); }
.models-sidebar .bg-gray-800\/50,
.models-main .bg-gray-800\/50 { background-color: var(--color-surface-card-alt); }
.models-sidebar .bg-gray-800,
.models-main .bg-gray-800,
.models-sidebar .bg-gray-700 { background-color: var(--color-surface-input); }
.hover\:bg-gray-600:hover { background-color: var(--color-surface-card-hover); }

/* Border */
.models-sidebar .border-cyan-500\/20,
.models-main .border-cyan-500\/20,
.models-sidebar .border-gray-700,
.models-main .border-gray-700 { border-color: var(--color-border-card); }
.models-sidebar .border-cyan-500\/50 { border-color: var(--color-brand-primary); }
.hover\:border-cyan-500\/30:hover { border-color: var(--color-brand-primary); }
.focus\:border-cyan-500:focus { border-color: var(--color-border-focus); }

/* Text */
.text-cyan-400 { color: var(--color-brand-primary); }
.text-white { color: var(--color-text-heading); }
.text-gray-400 { color: var(--color-text-muted); }
.text-gray-500 { color: var(--color-text-muted); }
.placeholder-gray-500::placeholder { color: var(--color-text-placeholder); }

/* Brand buttons */
.bg-cyan-500\/20 { background-color: var(--color-brand-primary-soft); }
.bg-cyan-500 { background-color: var(--color-brand-primary); }
.hover\:bg-cyan-400:hover { background-color: var(--color-brand-primary-hover); }
.text-black { color: var(--color-text-on-brand); }

/* Status — error */
.bg-red-500\/10 { background-color: var(--color-status-error-soft); }
.border-red-500\/30 { border-color: var(--color-status-error-border); }
.text-red-400 { color: var(--color-status-error); }

/* ── 语义筛选栏 ── */
.semantic-filter-area {
  display: flex;
  flex-direction: column;
  gap: 6px;
  margin-bottom: 16px;
  padding-bottom: 12px;
  border-bottom: 1px solid var(--color-border-subtle);
}

.filter-row {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 4px;
}

.filter-label {
  font-size: 11px;
  color: var(--color-text-quaternary);
  width: 36px;
  flex-shrink: 0;
  text-transform: uppercase;
  letter-spacing: 0.05em;
}

.filter-pill {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  padding: 4px 12px;
  border-radius: 6px;
  font-size: 12px;
  font-weight: 500;
  background: var(--color-bg-tertiary);
  border: 1px solid transparent;
  color: var(--color-text-tertiary);
  cursor: pointer;
  transition: all 0.15s;
  white-space: nowrap;
}

.filter-pill:hover {
  background: var(--color-bg-elevated);
  border-color: var(--color-brand-primary-soft);
  color: var(--color-text-primary);
}

.filter-pill.active {
  background: var(--color-primary-500);
  color: var(--color-text-inverse);
  border-color: var(--color-primary-500);
}

.filter-pill-icon {
  flex-shrink: 0;
  opacity: 0.8;
}

.filter-count {
  font-size: 10px;
  opacity: 0.5;
}

.filter-pill-clear {
  margin-left: 4px;
  opacity: 0.7;
  padding: 4px 8px;
}
.filter-pill-clear:hover {
  opacity: 1;
  color: var(--color-text-primary);
}
.filter-pill-clear-all {
  opacity: 0.6;
  font-size: 11px;
}

/* ── 分页导航栏 ── */
.pagination-bar {
  display: flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
  padding: 12px 0;
  border-top: 1px solid var(--color-border-subtle);
  background: var(--color-bg-primary);
}

.pagination-info {
  position: absolute;
  right: 0;
  font-size: 12px;
  color: var(--color-text-muted);
}

.pagination-buttons {
  display: flex;
  align-items: center;
  gap: 4px;
}

.page-btn {
  padding: 4px 12px;
  border-radius: 6px;
  font-size: 13px;
  font-weight: 500;
  background: var(--color-bg-tertiary);
  border: 1px solid transparent;
  color: var(--color-text-primary);
  cursor: pointer;
  transition: all 0.15s;
}

.page-btn:hover:not(:disabled) {
  background: var(--color-bg-elevated);
  border-color: var(--color-brand-primary-soft);
}

.page-btn.active {
  background: var(--color-primary-500);
  color: var(--color-text-inverse);
  font-weight: 700;
}

.page-btn:disabled {
  opacity: 0.35;
  cursor: not-allowed;
}
</style>
