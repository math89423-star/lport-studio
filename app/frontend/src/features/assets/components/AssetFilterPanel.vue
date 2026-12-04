<!-- features/assets/components/AssetFilterPanel.vue -->
<template>
  <div class="filter-panel bg-gray-900/50 backdrop-blur-xs border border-cyan-500/20 rounded-lg p-4">
    <!-- 极客搜索 -->
    <div class="mb-6">
      <label class="block text-sm font-bold text-cyan-400 mb-2">极客搜索</label>
      <input
        v-model="searchExpression"
        type="text"
        placeholder="type:lora size<1G tag:anime"
        class="w-full px-4 py-2 bg-gray-800 border border-gray-700 rounded-md text-white placeholder-gray-500 focus:outline-hidden focus:border-cyan-500 transition-colors font-mono text-sm"
        @input="handleExpressionChange"
      />
      <div v-if="expressionError" class="mt-1 text-xs text-red-400">
        {{ expressionError }}
      </div>
      <div v-else class="mt-1 text-xs text-gray-500">
        支持: type:xxx size&lt;1G tag:xxx base:xxx
      </div>
    </div>

    <!-- 普通搜索 -->
    <div class="mb-6">
      <label class="block text-sm font-bold text-cyan-400 mb-2">名称搜索</label>
      <input
        v-model="localFilters.search"
        type="text"
        placeholder="搜索资产名称..."
        class="w-full px-4 py-2 bg-gray-800 border border-gray-700 rounded-md text-white placeholder-gray-500 focus:outline-hidden focus:border-cyan-500 transition-colors"
        @input="debouncedUpdate"
      />
    </div>

    <!-- 类型筛选 -->
    <div class="mb-6">
      <label class="block text-sm font-bold text-cyan-400 mb-2">资产类型</label>
      <div class="space-y-2">
        <label
          v-for="type in assetTypes"
          :key="type.value"
          class="flex items-center gap-2 cursor-pointer group"
        >
          <input
            type="checkbox"
            :value="type.value"
            v-model="localFilters.type"
            @change="handleUpdate"
            class="w-4 h-4 bg-gray-800 border-gray-700 rounded text-cyan-500 focus:ring-cyan-500 focus:ring-offset-0"
          />
          <span class="text-gray-400 group-hover:text-white transition-colors flex items-center gap-2">
            <component :is="type.icon" :size="16" />
            <span>{{ type.label }}</span>
          </span>
        </label>
      </div>
    </div>

    <!-- 探针筛选 -->
    <div v-if="probes.length > 1" class="mb-6">
      <label class="block text-sm font-bold text-cyan-400 mb-2">探针</label>
      <select
        v-model="localFilters.probeId"
        @change="handleUpdate"
        class="w-full px-4 py-2 bg-gray-800 border border-gray-700 rounded-md text-white focus:outline-hidden focus:border-cyan-500 transition-colors"
      >
        <option value="">全部探针</option>
        <option
          v-for="probe in probes"
          :key="probe.id"
          :value="probe.id"
        >
          {{ probe.name }}
        </option>
      </select>
    </div>

    <!-- 排序 -->
    <div class="mb-6">
      <label class="block text-sm font-bold text-cyan-400 mb-2">排序方式</label>
      <select
        v-model="localFilters.sortBy"
        @change="handleUpdate"
        class="w-full px-4 py-2 bg-gray-800 border border-gray-700 rounded-md text-white focus:outline-hidden focus:border-cyan-500 transition-colors"
      >
        <option value="name">名称</option>
        <option value="size">大小</option>
        <option value="date">更新时间</option>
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
import type { AssetFilters, AssetType } from '../types'
import { useSearchExpression } from '../composables/useSearchExpression'
import { ASSET_TYPE_ICON } from '../constants'

const props = defineProps<{
  filters: AssetFilters
  probes: Array<{ id: string; name: string }>
}>()

const emit = defineEmits<{
  'update:filters': [filters: AssetFilters]
  'reset': []
}>()

const localFilters = ref<AssetFilters>({
  ...props.filters,
  type: props.filters.type || []
})

const { rawExpression: searchExpression, parseError: expressionError, applyToFilters } = useSearchExpression()

const assetTypes = [
  { value: 'checkpoint' as AssetType, label: '大模型', icon: ASSET_TYPE_ICON.checkpoint },
  { value: 'lora' as AssetType, label: 'LoRA', icon: ASSET_TYPE_ICON.lora },
  { value: 'vae' as AssetType, label: 'VAE', icon: ASSET_TYPE_ICON.vae },
  { value: 'controlnet' as AssetType, label: 'ControlNet', icon: ASSET_TYPE_ICON.controlnet },
  { value: 'upscaler' as AssetType, label: '放大模型', icon: ASSET_TYPE_ICON.upscaler },
  { value: 'embedding' as AssetType, label: 'Embedding', icon: ASSET_TYPE_ICON.embedding },
  { value: 'custom_node' as AssetType, label: '自定义节点', icon: ASSET_TYPE_ICON.custom_node }
]

let debounceTimer: number | null = null
const debouncedUpdate = () => {
  if (debounceTimer) clearTimeout(debounceTimer)
  debounceTimer = window.setTimeout(() => {
    handleUpdate()
  }, 300)
}

const handleUpdate = () => {
  emit('update:filters', { ...localFilters.value })
}

const handleExpressionChange = () => {
  if (debounceTimer) clearTimeout(debounceTimer)
  debounceTimer = window.setTimeout(() => {
    const expressionFilters = applyToFilters()
    localFilters.value = { ...localFilters.value, ...expressionFilters }
    handleUpdate()
  }, 500)
}

const handleReset = () => {
  localFilters.value = {
    sortBy: 'name',
    sortOrder: 'asc',
    type: []
  }
  searchExpression.value = ''
  emit('reset')
}

watch(() => props.filters, (newFilters) => {
  localFilters.value = {
    ...newFilters,
    type: newFilters.type || []
  }
}, { deep: true })
</script>
