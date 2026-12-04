<!-- features/library/components/FilterPanel.vue -->
<template>
  <div class="filter-panel bg-gray-900/50 backdrop-blur-xs border border-cyan-500/20 rounded-lg p-4">
    <!-- 搜索框 -->
    <div class="mb-5">
      <label class="block text-sm font-bold text-cyan-400 mb-2">搜索</label>
      <input
        v-model="localFilters.search"
        type="text"
        placeholder="搜索…"
        class="w-full px-3 py-2 bg-gray-800 border border-gray-700 rounded-md text-sm text-white placeholder-gray-500 focus:outline-hidden focus:border-cyan-500 transition-colors"
        @input="debouncedUpdate"
      />
    </div>

    <!-- 收藏 -->
    <div class="mb-5">
      <label class="flex items-center gap-2 cursor-pointer">
        <input
          type="checkbox"
          v-model="localFilters.is_favorite"
          @change="handleUpdate"
          class="w-4 h-4 bg-gray-800 border-gray-700 rounded text-cyan-500 focus:ring-cyan-500 focus:ring-offset-0"
        />
        <Star :size="14" class="text-yellow-400" />
        <span class="text-gray-400 text-sm">只看收藏</span>
      </label>
    </div>

    <!-- 标签筛选（可展开） -->
    <div class="mb-5">
      <button
        @click="tagPanelOpen = !tagPanelOpen"
        class="w-full flex items-center justify-between px-3 py-2 bg-gray-800 border border-gray-700 rounded-md text-sm text-gray-300 hover:border-gray-500 transition-colors"
      >
        <span class="flex items-center gap-2">
          <Tag :size="14" class="text-gray-400" />
          <span>标签筛选</span>
          <span v-if="selectedTags.size > 0" class="px-1.5 py-0.5 rounded-full bg-cyan-500/20 text-cyan-400 text-xs font-medium">
            {{ selectedTags.size }}
          </span>
        </span>
        <ChevronDown v-if="!tagPanelOpen" :size="14" class="text-gray-500" />
        <ChevronUp v-else :size="14" class="text-gray-500" />
      </button>

      <div v-if="tagPanelOpen" class="mt-2">
        <div v-if="allTags.length === 0" class="text-gray-500 text-xs text-center py-6 px-3 leading-relaxed border border-dashed border-gray-700 rounded-md">
          暂无标签<br /><span class="text-gray-600">给图片打标签后，这里会出现筛选选项</span>
        </div>
        <template v-else>
          <input
            v-model="tagSearch"
            type="text"
            placeholder="搜索标签…"
            class="w-full px-2.5 py-1.5 mb-2 bg-gray-800 border border-gray-700 rounded-md text-xs text-white placeholder-gray-500 focus:outline-hidden focus:border-cyan-500 transition-colors"
          />
          <div class="flex flex-wrap gap-2">
            <label
              v-for="tag in filteredTags"
              :key="tag.name"
            class="flex items-center gap-1.5 px-2.5 py-1.5 rounded-md cursor-pointer transition-all border border-dashed"
            :class="selectedTags.has(tag.name)
              ? 'bg-cyan-500/15 border-cyan-400/60 text-cyan-300'
              : 'border-gray-700 text-gray-500 hover:border-gray-500 hover:text-gray-300'"
          >
            <input
              type="checkbox"
              :checked="selectedTags.has(tag.name)"
              @change="toggleTag(tag.name)"
              class="w-3 h-3 bg-gray-700 border-gray-600 rounded text-cyan-500 focus:ring-0 cursor-pointer"
            />
            <span class="text-xs select-none">{{ tag.name }}</span>
            <span class="text-[10px] opacity-60 tabular-nums">{{ tag.count }}</span>
          </label>
        </div>
        </template>
      </div>
    </div>

    <!-- 日期 -->
    <div class="mb-5">
      <label class="block text-sm font-bold text-cyan-400 mb-2">日期范围</label>
      <div class="space-y-2">
        <label class="flex items-center gap-2 px-3 py-1.5 bg-gray-800 border border-gray-700 rounded-md cursor-pointer hover:border-gray-500 focus-within:border-cyan-500 transition-colors">
          <span class="text-xs text-gray-500 shrink-0 w-6">从</span>
          <input
            v-model="localFilters.date_from"
            type="date"
            @change="handleUpdate"
            class="flex-1 bg-transparent border-none text-sm text-white focus:outline-hidden cursor-pointer "
          />
        </label>
        <label class="flex items-center gap-2 px-3 py-1.5 bg-gray-800 border border-gray-700 rounded-md cursor-pointer hover:border-gray-500 focus-within:border-cyan-500 transition-colors">
          <span class="text-xs text-gray-500 shrink-0 w-6">至</span>
          <input
            v-model="localFilters.date_to"
            type="date"
            @change="handleUpdate"
            class="flex-1 bg-transparent border-none text-sm text-white focus:outline-hidden cursor-pointer "
          />
        </label>
      </div>
    </div>

    <!-- 排序 -->
    <div class="mb-5">
      <label class="block text-sm font-bold text-cyan-400 mb-2">排序方式</label>
      <select
        v-model="localFilters.sortBy"
        @change="handleUpdate"
        class="w-full px-3 py-1.5 bg-gray-800 border border-gray-700 rounded-md text-sm text-white focus:outline-hidden focus:border-cyan-500 transition-colors"
      >
        <option value="date">日期</option>
        <option value="generation_time">生成时间</option>
      </select>
      <div class="flex gap-2 mt-2">
        <button
          @click="setSortOrder('desc')"
          :class="[
            'flex-1 px-3 py-1 rounded text-sm transition-colors',
            localFilters.sortOrder === 'desc'
              ? 'bg-cyan-500 text-black font-bold'
              : 'bg-gray-800 text-gray-400 hover:bg-gray-700'
          ]"
        >降序 ↓</button>
        <button
          @click="setSortOrder('asc')"
          :class="[
            'flex-1 px-3 py-1 rounded text-sm transition-colors',
            localFilters.sortOrder === 'asc'
              ? 'bg-cyan-500 text-black font-bold'
              : 'bg-gray-800 text-gray-400 hover:bg-gray-700'
          ]"
        >升序 ↑</button>
      </div>
    </div>

    <!-- 重置 -->
    <button
      @click="handleReset"
      class="w-full px-3 py-1.5 bg-gray-800 hover:bg-gray-700 text-gray-400 hover:text-white rounded-md transition-colors border border-gray-700 text-sm"
    >重置筛选</button>
  </div>
</template>

<script setup lang="ts">
import { ref, watch, computed } from 'vue'
import type { LibraryFilters, TagInfo } from '../types'
import { Star, Tag, ChevronDown, ChevronUp } from 'lucide-vue-next'

const props = defineProps<{
  filters: LibraryFilters
  allTags: TagInfo[]
}>()

const emit = defineEmits<{
  'update:filters': [filters: LibraryFilters]
  'reset': []
}>()

const localFilters = ref<LibraryFilters>({ ...props.filters })
const selectedTags = computed(() => new Set(localFilters.value.tags || []))
const tagPanelOpen = ref(false)
const tagSearch = ref('')
const filteredTags = computed(() => {
  const q = tagSearch.value.trim().toLowerCase()
  if (!q) return props.allTags
  return props.allTags.filter(t => t.name.toLowerCase().includes(q))
})

let debounceTimer: number | null = null
function debouncedUpdate() {
  if (debounceTimer) clearTimeout(debounceTimer)
  debounceTimer = window.setTimeout(() => handleUpdate(), 300)
}

function handleUpdate() {
  emit('update:filters', { ...localFilters.value, tags: [...selectedTags.value] })
}

function toggleTag(tag: string) {
  const tags = localFilters.value.tags || []
  if (tags.includes(tag)) {
    localFilters.value.tags = tags.filter(t => t !== tag)
  } else {
    localFilters.value.tags = [...tags, tag]
  }
  handleUpdate()
}

function setSortOrder(order: 'asc' | 'desc') {
  localFilters.value.sortOrder = order
  handleUpdate()
}

function handleReset() {
  localFilters.value = { sortBy: 'date', sortOrder: 'desc' }
  tagSearch.value = ''
  emit('reset')
}

watch(() => props.filters, (newFilters) => {
  localFilters.value = { ...newFilters }
}, { deep: true })
</script>

<style scoped>
/* ── 语义 Token 覆盖 Tailwind 硬编码色 ── */
/* Surface */
.bg-gray-900\/50 { background-color: var(--color-surface-card); }
.bg-gray-800 { background-color: var(--color-surface-input); }
.hover\:bg-gray-700:hover { background-color: var(--color-surface-card-hover); }

/* Border */
.border-cyan-500\/20,
.border-gray-700 { border-color: var(--color-border-card); }
.border-cyan-400\/60 { border-color: var(--color-brand-primary); }
.hover\:border-gray-500:hover { border-color: var(--color-border-input); }
.focus\:border-cyan-500:focus,
.focus-within\:border-cyan-500:focus-within { border-color: var(--color-border-focus); }

/* Text */
.text-cyan-400,
.text-cyan-500,
.text-cyan-300 { color: var(--color-brand-primary); }
.text-white,
.hover\:text-white:hover { color: var(--color-text-heading); }
.text-gray-400 { color: var(--color-text-muted); }
.placeholder-gray-500::placeholder { color: var(--color-text-placeholder); }

/* Brand active states */
.bg-cyan-500\/20,
.bg-cyan-500\/15 { background-color: var(--color-brand-primary-soft); }
.bg-cyan-500 { background-color: var(--color-brand-primary); }
.text-black { color: var(--color-text-on-brand); }

/* p-4 走 Tailwind 的 --spacing 变量，在本项目里未定义；这里补回面板内边距 */
.filter-panel {
  padding: var(--spacing-4);
  box-sizing: border-box;
}

/* Checkbox accent */
.text-cyan-500 { color: var(--color-brand-primary); }
.ring-cyan-500 { --tw-ring-color: var(--color-brand-primary); }
.focus\:ring-cyan-500:focus { --tw-ring-color: var(--color-brand-primary); }
</style>
