<!-- features/assets/components/CustomNodeCard.vue -->
<template>
  <div
    :class="[
      'custom-node-card bg-gray-900/50 border rounded-lg p-4 transition-all',
      node.hasError
        ? 'border-yellow-500/30 hover:border-yellow-500/50'
        : 'border-cyan-500/20 hover:border-cyan-500/50'
    ]"
  >
    <div class="flex items-start gap-4">
      <!-- 图标 -->
      <div
        :class="[
          'w-12 h-12 rounded-lg flex items-center justify-center shrink-0',
          node.hasError
            ? 'bg-yellow-500/20'
            : node.enabled
            ? 'bg-gradient-to-br from-cyan-500/20 to-purple-500/20'
            : 'bg-gray-800'
        ]"
      >
        <component :is="statusIcon" :size="24" :class="statusIconClass" />
      </div>

      <!-- 信息 -->
      <div class="flex-1 min-w-0">
        <div class="flex items-start justify-between gap-2 mb-2">
          <div class="flex-1 min-w-0">
            <h3 class="text-base font-bold text-white truncate" :title="node.name">
              {{ node.name }}
            </h3>
            <p v-if="node.description" class="text-sm text-gray-400 mt-1 line-clamp-2">
              {{ node.description }}
            </p>
          </div>

          <!-- 状态指示器 -->
          <div class="flex items-center gap-2 shrink-0">
            <span
              v-if="node.hasError"
              class="px-2 py-1 bg-yellow-500/20 text-yellow-400 text-xs font-bold rounded"
            >
              有问题
            </span>
            <span
              v-else-if="node.enabled"
              class="px-2 py-1 bg-green-500/20 text-green-400 text-xs font-bold rounded"
            >
              已启用
            </span>
            <span
              v-else
              class="px-2 py-1 bg-gray-700 text-gray-400 text-xs font-bold rounded"
            >
              已禁用
            </span>
          </div>
        </div>

        <!-- 元数据 -->
        <div class="flex items-center gap-4 text-xs text-gray-400 mb-3">
          <div v-if="node.author" class="flex items-center gap-1">
            <component :is="User" :size="12" class="text-gray-500" />
            <span>{{ node.author }}</span>
          </div>
          <div v-if="node.version" class="flex items-center gap-1">
            <component :is="Tag" :size="12" class="text-gray-500" />
            <span>v{{ node.version }}</span>
          </div>
        </div>

        <!-- 路径 -->
        <div class="text-xs text-gray-500 truncate mb-3" :title="node.path">
          <component :is="Folder" :size="12" class="inline align-middle mr-1 text-gray-500" />
          {{ node.path }}
        </div>

        <!-- 操作按钮 -->
        <div class="flex gap-2">
          <button
            @click="$emit('toggle-enable', node.id)"
            :class="[
              'px-4 py-2 text-xs font-bold rounded transition-colors flex items-center gap-1',
              node.enabled
                ? 'bg-gray-700 hover:bg-gray-600 text-gray-300'
                : 'bg-cyan-500 hover:bg-cyan-400 text-black'
            ]"
          >
            <component :is="node.enabled ? XCircle : CheckCircle" :size="14" />
            {{ node.enabled ? '禁用' : '启用' }}
          </button>
          <button
            @click="$emit('view-details', node.id)"
            class="px-4 py-2 bg-gray-800 hover:bg-gray-700 text-cyan-400 text-xs font-bold rounded transition-colors flex items-center gap-1"
          >
            <component :is="FileText" :size="14" />
            详情
          </button>
          <button
            @click="$emit('uninstall', node.id)"
            class="px-4 py-2 bg-red-500/10 hover:bg-red-500/20 text-red-400 text-xs font-bold rounded transition-colors flex items-center gap-1"
          >
            <component :is="Trash2" :size="14" />
            卸载
          </button>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import { AlertTriangle, Puzzle, Package, User, Tag, Folder, XCircle, CheckCircle, FileText, Trash2 } from '@/components/icons'

const props = defineProps<{
  node: any
}>()

defineEmits<{
  'toggle-enable': [id: string]
  'view-details': [id: string]
  'uninstall': [id: string]
}>()

const statusIcon = computed(() => {
  if (props.node.hasError) return AlertTriangle
  if (props.node.enabled) return Puzzle
  return Package
})

const statusIconClass = computed(() => {
  if (props.node.hasError) return 'text-yellow-400'
  if (props.node.enabled) return 'text-cyan-400'
  return 'text-gray-500'
})
</script>

<style scoped>
.line-clamp-2 {
  display: -webkit-box;
  -webkit-line-clamp: 2;
  -webkit-box-orient: vertical;
  overflow: hidden;
}
</style>
