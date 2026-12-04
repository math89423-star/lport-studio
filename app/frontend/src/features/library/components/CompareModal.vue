<!-- features/library/components/CompareModal.vue -->
<template>
  <Teleport to="body">
    <Transition name="modal">
      <div
        v-if="isOpen"
        class="fixed inset-0 z-50 flex items-center justify-center p-4"
        @click.self="handleClose"
      >
        <!-- 背景遮罩 -->
        <div class="absolute inset-0 bg-black/80 backdrop-blur-xs" @click="handleClose"></div>

        <!-- 模态框内容 -->
        <div class="relative w-full max-w-6xl bg-gray-900 rounded-lg shadow-2xl border border-cyan-500/30 overflow-hidden max-h-[90vh] flex flex-col">
          <!-- 头部 -->
          <div class="bg-gray-900/95 backdrop-blur-xs border-b border-cyan-500/30 p-6 shrink-0">
            <div class="flex items-center justify-between">
              <div>
                <h2 class="text-2xl font-bold text-white flex items-center gap-2">
                  <LayoutGrid :size="22" class="text-cyan-400" />
                  <span>图像对比</span>
                </h2>
                <p class="text-sm text-gray-400 mt-1">对比 {{ compareItems.length }} 个生成结果的参数差异</p>
              </div>
              <button
                @click="handleClose"
                class="p-2 hover:bg-gray-800 rounded-lg transition-colors"
                title="关闭"
              >
                <X :size="20" class="text-gray-400 hover:text-white" />
              </button>
            </div>
          </div>

          <!-- 内容区域 -->
          <div class="flex-1 overflow-y-auto p-6">
            <!-- 图片并列预览 -->
            <div class="grid gap-4" :style="{ gridTemplateColumns: `repeat(${compareItems.length}, minmax(0, 1fr))` }">
              <div
                v-for="(item, idx) in compareItems"
                :key="item.id"
                class="relative"
              >
                <img
                  :src="item.image_url"
                  :alt="item.params?.prompt || ''"
                  class="w-full aspect-square object-cover rounded-lg border border-gray-700"
                />
                <div class="mt-2 text-xs text-gray-400 text-center truncate" :title="item.params?.prompt">
                  {{ item.params?.prompt || '图像 ' + (idx + 1) }}
                </div>
              </div>
            </div>
          </div>
        </div>
      </div>
    </Transition>
  </Teleport>
</template>

<script setup lang="ts">
import { LayoutGrid, X } from 'lucide-vue-next'
import type { CompareItem } from '../types'

defineProps<{
  isOpen: boolean
  compareItems: CompareItem[]
}>()

const emit = defineEmits<{
  'close': []
}>()

const handleClose = () => {
  emit('close')
}
</script>

<style scoped>
.modal-enter-active,
.modal-leave-active {
  transition: opacity 0.3s ease;
}

.modal-enter-active > div:last-child,
.modal-leave-active > div:last-child {
  transition: transform 0.3s ease, opacity 0.3s ease;
}

.modal-enter-from,
.modal-leave-to {
  opacity: 0;
}

.modal-enter-from > div:last-child,
.modal-leave-to > div:last-child {
  transform: scale(0.9);
  opacity: 0;
}

/* ── 语义 Token 覆盖 Tailwind 硬编码色 ── */
.bg-gray-900,
.bg-gray-900\/95 { background-color: var(--color-surface-card); }
.border-cyan-500\/30 { border-color: var(--color-border-card); }
.text-cyan-400 { color: var(--color-brand-primary); }
.text-white { color: var(--color-text-heading); }
.text-gray-400 { color: var(--color-text-muted); }
.bg-cyan-500\/10 { background-color: var(--color-brand-primary-soft); }
.bg-cyan-500 { background-color: var(--color-brand-primary); }
.text-black { color: var(--color-text-on-brand); }
</style>
