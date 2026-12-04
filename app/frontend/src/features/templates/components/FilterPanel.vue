<!-- features/templates/components/FilterPanel.vue -->
<template>
  <div class="filter-panel bg-gray-900/50 backdrop-blur-xs border border-cyan-500/20 rounded-lg p-4">
    <!-- 搜索框 -->
    <div class="mb-6">
      <label class="block text-sm font-bold text-cyan-400 mb-2">搜索</label>
      <input
        v-model="localFilters.search"
        type="text"
        placeholder="搜索模板名称、描述或标签..."
        class="w-full px-4 py-2 bg-gray-800 border border-gray-700 rounded-md text-white placeholder-gray-500 focus:outline-hidden focus:border-cyan-500 transition-colors"
        @input="debouncedUpdate"
      />
    </div>

    <!-- 分类筛选 -->
    <div class="mb-6">
      <label class="block text-sm font-bold text-cyan-400 mb-2">分类</label>
      <div class="space-y-2">
        <button
          @click="selectCategory(null)"
          :class="[
            'w-full px-3 py-2 rounded-md text-left transition-colors',
            !localFilters.category
              ? 'bg-cyan-500 text-black font-bold'
              : 'bg-gray-800 text-gray-400 hover:bg-gray-700'
          ]"
        >
          全部分类
        </button>
        <button
          v-for="category in categories"
          :key="category.id"
          @click="selectCategory(category.id)"
          :class="[
            'w-full px-3 py-2 rounded-md text-left transition-colors flex items-center justify-between',
            localFilters.category === category.id
              ? 'bg-cyan-500 text-black font-bold'
              : 'bg-gray-800 text-gray-400 hover:bg-gray-700'
          ]"
        >
          <span class="flex items-center gap-2">
            <span>{{ category.icon }}</span>
            <span>{{ category.name }}</span>
          </span>
          <span class="text-xs opacity-70">{{ category.count }}</span>
        </button>
      </div>
    </div>

    <!-- 难度筛选 -->
    <div class="mb-6">
      <label class="block text-sm font-bold text-cyan-400 mb-2">难度</label>
      <div class="space-y-2">
        <label
          v-for="difficulty in difficultyOptions"
          :key="difficulty.value"
          class="flex items-center gap-2 cursor-pointer group"
        >
          <input
            type="checkbox"
            :value="difficulty.value"
            v-model="localFilters.difficulty"
            @change="handleUpdate"
            class="w-4 h-4 bg-gray-800 border-gray-700 rounded text-cyan-500 focus:ring-cyan-500 focus:ring-offset-0"
          />
          <span class="text-gray-400 group-hover:text-white transition-colors">
            {{ difficulty.label }}
          </span>
        </label>
      </div>
    </div>

    <!-- 显存筛选 -->
    <div class="mb-6">
      <label class="block text-sm font-bold text-cyan-400 mb-2">
        最大显存需求: {{ localFilters.minVRAM || '不限' }}{{ localFilters.minVRAM ? 'GB' : '' }}
      </label>
      <input
        v-model.number="localFilters.minVRAM"
        type="range"
        min="0"
        max="24"
        step="4"
        @input="handleUpdate"
        class="w-full h-2 bg-gray-800 rounded-lg appearance-none cursor-pointer accent-cyan-500"
      />
      <div class="flex justify-between text-xs text-gray-500 mt-1">
        <span>不限</span>
        <span>8GB</span>
        <span>12GB</span>
        <span>16GB</span>
        <span>24GB</span>
      </div>
    </div>

    <!-- 排序 -->
    <div class="mb-6">
      <label class="block text-sm font-bold text-cyan-400 mb-2">排序方式</label>
      <select
        v-model="localFilters.sortBy"
        @change="handleUpdate"
        class="w-full px-4 py-2 bg-gray-800 border border-gray-700 rounded-md text-white focus:outline-hidden focus:border-cyan-500 transition-colors"
      >
        <option value="popular">最受欢迎</option>
        <option value="recent">最近更新</option>
        <option value="rating">评分最高</option>
        <option value="name">名称排序</option>
      </select>
    </div>

    <!-- 重置按钮 -->
    <button
      @click="handleReset"
      class="w-full px-4 py-2 bg-gray-800 hover:bg-gray-700 text-gray-400 hover:text-white rounded-md transition-colors border border-gray-700"
    >
      重置筛选
    </button>
  </div>
</template>

<script setup lang="ts">
import { ref, watch } from 'vue'
import type { TemplateFilters, TemplateCategory } from '../types'

const props = defineProps<{
  filters: TemplateFilters
  categories: TemplateCategory[]
}>()

const emit = defineEmits<{
  'update:filters': [filters: TemplateFilters]
  'reset': []
}>()

// 本地筛选状态
const localFilters = ref<TemplateFilters>({
  ...props.filters,
  difficulty: props.filters.difficulty || []
})

// 难度选项
const difficultyOptions = [
  { value: 'beginner', label: '新手友好' },
  { value: 'intermediate', label: '中级' },
  { value: 'advanced', label: '高级' }
]

// 防抖更新
let debounceTimer: number | null = null
const debouncedUpdate = () => {
  if (debounceTimer) clearTimeout(debounceTimer)
  debounceTimer = window.setTimeout(() => {
    handleUpdate()
  }, 300)
}

// 更新筛选
const handleUpdate = () => {
  emit('update:filters', { ...localFilters.value })
}

// 选择分类
const selectCategory = (categoryId: string | null) => {
  localFilters.value.category = categoryId || undefined
  handleUpdate()
}

// 重置筛选
const handleReset = () => {
  localFilters.value = {
    sortBy: 'popular',
    difficulty: []
  }
  emit('reset')
}

// 监听外部筛选变化
watch(() => props.filters, (newFilters) => {
  localFilters.value = {
    ...newFilters,
    difficulty: newFilters.difficulty || []
  }
}, { deep: true })
</script>

<style scoped>
/* 自定义滑块样式 */
input[type="range"]::-webkit-slider-thumb {
  appearance: none;
  width: 16px;
  height: 16px;
  background: #06b6d4;
  border-radius: 50%;
  cursor: pointer;
}

input[type="range"]::-moz-range-thumb {
  width: 16px;
  height: 16px;
  background: #06b6d4;
  border-radius: 50%;
  cursor: pointer;
  border: none;
}
</style>
