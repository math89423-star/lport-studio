<!-- features/library/LibraryView.vue -->
<template>
  <div class="library-view flex flex-col">
    <!-- 头部（统一 PageHeader） -->
    <div class="px-8 pt-5">
      <PageHeader :icon="Clock" title="图片素材" subtitle="生图产出，一处沉淀">
        <template #actions>
          <div class="flex items-center gap-3">
            <!-- 批量操作 -->
            <div v-if="selectedItems.size > 0" class="flex items-center gap-3 bg-brand-subtle border border-brand rounded-lg px-4 py-2.5">
              <span class="tx-brand font-semibold text-sm">已选 {{ selectedItems.size }} 项</span>
              <div class="w-px h-5 bg-brand/30"></div>
              <button
                @click="handleBatchCompare"
                :disabled="selectedItems.size < 2"
                class="batch-btn batch-btn-compare"
              >
                <component :is="BarChart3" :size="14" />
                <span>对比</span>
              </button>
              <button
                @click="handleBatchTag"
                class="batch-btn batch-btn-tag"
              >
                <component :is="Tag" :size="14" />
                <span>打标签</span>
              </button>
              <button
                @click="handleBatchExport"
                class="batch-btn batch-btn-export"
              >
                <component :is="Package" :size="14" />
                <span>导出</span>
              </button>
              <div class="w-px h-5 bg-brand/30"></div>
              <button
                @click="handleBatchDelete"
                class="batch-btn batch-btn-delete"
              >
                <component :is="Trash2" :size="14" />
                <span>删除</span>
              </button>
              <button
                @click="clearSelection"
                class="ml-1 p-1.5 rounded-md text-zinc-500 hover:text-zinc-300 hover:bg-white/5 transition-colors"
                title="取消选择"
              >
                <component :is="X" :size="14" />
              </button>
            </div>

            <!-- 刷新按钮 -->
            <button
              @click="handleRefresh"
              :disabled="loading"
              class="ph-btn"
              title="刷新"
            >
              <component :is="RefreshCw" :size="16" :class="{ 'animate-spin': loading }" />
            </button>
          </div>
        </template>
      </PageHeader>
    </div>

    <!-- 主内容区 -->
    <div class="px-8 pt-4 pb-6 flex-1 min-h-0">
    <div class="flex gap-6 h-full">
      <!-- 左侧筛选面板（固定宽度，占满高度） -->
      <div class="shrink-0 h-full" style="width: 380px">
        <FilterPanel class="h-full"
          :filters="filters"
          :all-tags="allTags"
          @update:filters="handleFiltersUpdate"
          @reset="handleFiltersReset"
        />
      </div>

      <!-- 右侧内容区（独立滚动） -->
      <div class="flex-1 overflow-y-auto min-h-0">
        <!-- 加载状态 -->
        <div v-if="loading" class="grid grid-cols-3 xl:grid-cols-4 2xl:grid-cols-5 gap-4">
          <div
            v-for="i in 9"
            :key="i"
            class="aspect-square bg-surface rounded-lg animate-pulse"
          ></div>
        </div>

        <!-- 空状态 -->
        <div
          v-else-if="items.length === 0"
          class="flex flex-col items-center justify-center py-20 tx-dim"
        >
          <component :is="Inbox" :size="64" class="mb-4 tx-dim" />
          <p class="text-xl">暂无生图产出</p>
          <p class="text-sm mt-2 tx-quaternary">在 生成 › 文生图 出图后自动沉淀</p>
        </div>

        <!-- 图像网格 -->
        <div v-else>
          <div class="grid grid-cols-3 xl:grid-cols-4 2xl:grid-cols-5 gap-4 pb-4">
            <HistoryCard
              v-for="item in items"
              :key="item.id"
              :item="item"
              :is-selected="selectedItems.has(item.id)"
              :selectable="true"
              @toggle-select="handleSelect"
              @view-detail="handleViewDetail"
              @restore="handleRestore"
              @toggle-favorite="handleFavorite"
              @delete="handleDelete"
              @rename="handleRename"
              @tag-change="handleTagChange"
            />
          </div>
        </div>
      </div>
    </div>
    </div>

    <!-- 分页（固定在底部） -->
    <div class="flex items-center justify-center bg-glass backdrop-blur-xs border-t border-brand px-8 py-3 shrink-0 relative">
      <div class="tx-muted text-sm absolute right-8">
        显示 {{ (pagination.page - 1) * pagination.pageSize + 1 }} -
        {{ Math.min(pagination.page * pagination.pageSize, pagination.total) }}
        / 共 {{ pagination.total }} 项
      </div>
      <div class="flex items-center gap-2">
        <button
          @click="handlePageChange(pagination.page - 1)"
          :disabled="pagination.page === 1"
          class="px-3 py-1 bg-surface tx-default rounded transition-colors disabled:tx-dim"
        >
          上一页
        </button>
        <div class="flex items-center gap-1">
          <button
            v-for="page in visiblePages"
            :key="page"
            @click="handlePageChange(page)"
            :class="[
              'px-3 py-1 rounded transition-colors',
              page === pagination.page
                ? 'bg-brand tx-inverse font-bold'
                : 'bg-surface tx-default'
            ]"
          >
            {{ page === -1 ? '...' : page }}
          </button>
        </div>
        <button
          @click="handlePageChange(pagination.page + 1)"
          :disabled="pagination.page === totalPages"
          class="px-3 py-1 bg-surface tx-default rounded transition-colors disabled:tx-dim"
        >
          下一页
        </button>
      </div>
    </div>

    <!-- 对比模态框 -->
    <CompareModal
      :is-open="compareModalOpen"
      :compare-items="compareItems"
      @close="compareModalOpen = false"
    />

    <!-- 详情模态框 -->
    <DetailModal
      :is-open="detailModalOpen"
      :item="detailItem"
      @close="detailModalOpen = false"
      @restore="handleRestore"
      @rename="handleRename"
      @tag-change="handleTagChange"
    />
  </div>
</template>

<script setup lang="ts">
import { computed, onActivated, ref } from 'vue'

defineOptions({ name: 'LibraryView' })
import { useRouter } from 'vue-router'
import { HistoryCard, FilterPanel, CompareModal, DetailModal } from './components'
import { useLibrary, useCompare } from './composables'
import type { HistoryItem } from './types'
import { useNotify } from '@/composables/useNotify'
import PageHeader from '@/components/layout/PageHeader.vue'
import { Clock, BarChart3, Tag, Package, X, RefreshCw, Inbox, Trash2 } from 'lucide-vue-next'

// 本页只收生图产出（图片类）；视频资源与广告素材不在本页展示
const IMAGE_KIND = 'image'

const router = useRouter()
const notify = useNotify()

// 详情模态框状态
const detailModalOpen = ref(false)
const detailItem = ref<HistoryItem | null>(null)

// 使用 composables
const {
  items,
  loading,
  filters,
  pagination,
  stats,
  allTags,
  selectedItems,
  fetchItems,
  updateFilters,
  resetFilters,
  changePage,
  selectItem,
  clearSelection,
  restoreItem,
  toggleFavorite,
  tagItem,
  deleteItem,
  batchDelete,
  batchTag,
  batchExport
} = useLibrary()

const {
  compareModalOpen,
  compareItems,
  openCompare
} = useCompare(() => items.value)

// 计算总页数
const totalPages = computed(() => Math.ceil(pagination.value.total / pagination.value.pageSize))

// 计算可见页码
const visiblePages = computed(() => {
  const current = pagination.value.page
  const total = totalPages.value
  const delta = 2
  const range: number[] = []

  for (let i = Math.max(2, current - delta); i <= Math.min(total - 1, current + delta); i++) {
    range.push(i)
  }

  if (current - delta > 2) {
    range.unshift(-1) // 省略号
  }
  if (current + delta < total - 1) {
    range.push(-1) // 省略号
  }

  range.unshift(1)
  if (total > 1) range.push(total)

  return range
})

// 事件处理
const handleRefresh = () => {
  fetchItems()
}

const handleFiltersUpdate = (newFilters: typeof filters.value) => {
  updateFilters(newFilters)
}

const handleFiltersReset = async () => {
  await resetFilters()
  await updateFilters({ tags: [], kind: IMAGE_KIND })
}

const handlePageChange = (page: number) => {
  changePage(page)
}

const handleSelect = (id: string) => {
  selectItem(id)
}

const handleViewDetail = (id: string) => {
  const item = items.value.find(i => i.id === id)
  if (item) {
    detailItem.value = item
    detailModalOpen.value = true
  }
}

const handleRestore = async (id: string) => {
  try {
    const data = await restoreItem(id)
    if (data) {
      const templateId = data.template_id as string | undefined
      if (!templateId) {
        notify.warning('此任务缺少模板关联，参数无法回填。请在模板页重新选择模板。')
        return
      }
      // 参数回填模板页快速试用：模板 + 该次的参数单一起带过去，落页后自动填回
      router.push({
        path: '/templates',
        query: { templateId, restoreId: id }
      })
    }
  } catch (err) {
    notify.error('还原失败：' + (err instanceof Error ? err.message : '未知错误'))
  }
}

const handleFavorite = (id: string) => {
  toggleFavorite(id)
}

const handleTag = (id: string, tags: string[]) => {
  tagItem(id, tags)
}

const handleTagChange = async (id: string, tags: string[]) => {
  try {
    await fetch(`/api/library/${id}`, {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ tags })
    })
    const item = items.value.find(i => i.id === id)
    if (item) item.tags = tags
    if (detailItem.value?.id === id) detailItem.value.tags = tags
    // 刷新标签列表以同步 FilterPanel
    await fetchItems()
  } catch { notify.error('标签更新失败') }
}

const handleRename = async (id: string, name: string) => {
  try {
    await fetch(`/api/library/${id}`, {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ display_name: name })
    })
    // Update local item
    const item = items.value.find(i => i.id === id)
    if (item) item.display_name = name
  } catch (err) {
    notify.error('重命名失败')
  }
  // Also update detailItem if open
  if (detailItem.value && detailItem.value.id === id) {
    detailItem.value.display_name = name
  }
}

const handleDelete = async (id: string) => {
  const ok = await notify.confirmDelete('历史记录')
  if (ok) {
    deleteItem(id)
  }
}

const handleBatchCompare = () => {
  openCompare(Array.from(selectedItems.value))
}

const handleBatchTag = async () => {
  const tags = prompt('请输入标签（用逗号分隔）：')
  if (tags) {
    try {
      await batchTag(Array.from(selectedItems.value), tags.split(',').map(t => t.trim()))
      await fetchItems()
    } catch { notify.error('批量标签更新失败') }
  }
}

const handleBatchExport = () => {
  batchExport(Array.from(selectedItems.value))
}

const handleBatchDelete = async () => {
  const ids = Array.from(selectedItems.value)
  if (ids.length === 0) return
  const ok = await notify.confirmDelete(`${ids.length} 条历史记录`)
  if (ok) {
    try {
      await batchDelete(ids)
      selectedItems.value.clear()
      notify.success(`已删除 ${ids.length} 条记录`)
    } catch {
      notify.error('批量删除失败')
    }
  }
}

// 初始加载：本页只看图片
updateFilters({ tags: [], kind: IMAGE_KIND })

// keep-alive 缓存返回时刷新画廊数据
onActivated(() => {
  fetchItems()
})
</script>

<style scoped>
/* === Page layout === */
.library-view {
  height: 100%;
  background: var(--color-bg-primary);
  background-image:
    radial-gradient(circle at 10% 20%, color-mix(in srgb, var(--color-primary-500) 10%, transparent) 0%, transparent 50%),
    radial-gradient(circle at 90% 80%, color-mix(in srgb, var(--color-secondary-500) 10%, transparent) 0%, transparent 50%);
}

.header {
  border-bottom: 1px solid color-mix(in srgb, var(--color-primary-500) 30%, transparent);
  background: var(--color-bg-glass);
  backdrop-filter: blur(8px);
}

/* === Text colors === */
.tx-default { color: var(--color-text-primary); }
.tx-muted { color: var(--color-text-tertiary); }
.tx-dim { color: var(--color-text-quaternary); }
.tx-brand { color: var(--color-primary-400); }
.tx-warning { color: var(--color-warning-400); }
.tx-success { color: var(--color-success-400); }
.tx-secondary { color: var(--color-secondary-400); }
.tx-inverse { color: var(--color-text-inverse); }

/* === Background colors === */
.bg-surface { background: var(--color-bg-tertiary); }
.bg-glass { background: var(--color-bg-glass); }
.bg-brand { background: var(--color-primary-500); }
.bg-brand-subtle { background: color-mix(in srgb, var(--color-primary-500) 10%, transparent); }
.bg-secondary { background: var(--color-secondary-500); }
.bg-success { background: var(--color-success-500); }

/* === Border colors === */
.border-default { border-color: var(--color-border-primary); }
.border-brand { border-color: color-mix(in srgb, var(--color-primary-500) 30%, transparent); }
.border-brand-subtle { border-color: color-mix(in srgb, var(--color-primary-500) 20%, transparent); }
.border-warning-subtle { border-color: color-mix(in srgb, var(--color-warning-500) 20%, transparent); }
.border-secondary-subtle { border-color: color-mix(in srgb, var(--color-secondary-500) 20%, transparent); }
.border-success-subtle { border-color: color-mix(in srgb, var(--color-success-500) 20%, transparent); }

/* === Batch action buttons === */
.batch-btn {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  padding: 5px 11px;
  border-radius: 6px;
  font-size: 12.5px;
  font-weight: 500;
  cursor: pointer;
  transition: all 0.2s ease;
  border: 1px solid transparent;
  white-space: nowrap;
}

.batch-btn:disabled {
  opacity: 0.35;
  cursor: not-allowed;
}

.batch-btn-compare {
  color: var(--color-primary-400);
  background: color-mix(in srgb, var(--color-primary-500) 8%, transparent);
  border-color: color-mix(in srgb, var(--color-primary-500) 18%, transparent);
}
.batch-btn-compare:hover:not(:disabled) {
  background: color-mix(in srgb, var(--color-primary-500) 16%, transparent);
  border-color: color-mix(in srgb, var(--color-primary-500) 40%, transparent);
  color: var(--color-primary-300);
}

.batch-btn-tag {
  color: #c084fc;
  background: color-mix(in srgb, #c084fc 8%, transparent);
  border-color: color-mix(in srgb, #c084fc 18%, transparent);
}
.batch-btn-tag:hover {
  background: color-mix(in srgb, #c084fc 16%, transparent);
  border-color: color-mix(in srgb, #c084fc 40%, transparent);
  color: #d8b4fe;
}

.batch-btn-export {
  color: #4ade80;
  background: color-mix(in srgb, #4ade80 8%, transparent);
  border-color: color-mix(in srgb, #4ade80 18%, transparent);
}
.batch-btn-export:hover {
  background: color-mix(in srgb, #4ade80 16%, transparent);
  border-color: color-mix(in srgb, #4ade80 40%, transparent);
  color: #86efac;
}

.batch-btn-delete {
  color: #f87171;
  background: color-mix(in srgb, #f87171 8%, transparent);
  border-color: color-mix(in srgb, #f87171 15%, transparent);
}
.batch-btn-delete:hover {
  background: color-mix(in srgb, #f87171 20%, transparent);
  border-color: color-mix(in srgb, #f87171 45%, transparent);
  color: #fca5a5;
}
</style>