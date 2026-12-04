<template>
  <Teleport to="body">
    <Transition name="modal">
      <div
        v-if="isOpen"
        class="fixed inset-0 z-50 flex items-center justify-center p-4"
        @click.self="emit('cancel')"
      >
        <div class="absolute inset-0 bg-black/80 backdrop-blur-xs"></div>

        <div class="relative w-full max-w-md bg-gray-900 rounded-lg shadow-2xl border border-cyan-500/30 overflow-hidden">
          <!-- header -->
          <div class="bg-gray-900/95 backdrop-blur-xs border-b border-cyan-500/30 px-6 py-4">
            <div class="flex items-center justify-between">
              <h2 class="text-lg font-bold text-white">保存草稿？</h2>
              <button
                class="w-8 h-8 flex items-center justify-center rounded-lg border-none bg-transparent text-gray-400 hover:text-white hover:bg-gray-800 transition-colors cursor-pointer"
                @click="emit('cancel')"
              >
                <X :size="18" />
              </button>
            </div>
          </div>

          <!-- body -->
          <div class="px-6 py-5">
            <p class="text-sm text-gray-300 mb-4">
              当前画布有未保存的修改。离开前要保存草稿吗？
            </p>
            <div class="flex gap-6 text-xs text-gray-500 mb-2">
              <span>节点 {{ nodeCount }}</span>
              <span>连线 {{ edgeCount }}</span>
              <span v-if="lastSavedAt">
                上次保存 {{ formatTime(lastSavedAt) }}
              </span>
              <span v-else class="text-amber-400">尚未保存</span>
            </div>
          </div>

          <!-- footer -->
          <div class="px-6 py-4 bg-gray-900/50 border-t border-gray-800 flex justify-end gap-3">
            <button
              class="px-4 py-2 rounded-md border-none bg-transparent text-gray-400 hover:text-white transition-colors cursor-pointer text-sm"
              @click="emit('cancel')"
            >
              取消
            </button>
            <button
              class="px-4 py-2 rounded-md border border-gray-700 bg-transparent text-gray-300 hover:bg-gray-800 transition-colors cursor-pointer text-sm"
              @click="emit('discard')"
            >
              不保存
            </button>
            <button
              class="px-4 py-2 rounded-md border-none bg-cyan-600 hover:bg-cyan-500 text-white transition-colors cursor-pointer text-sm font-medium"
              @click="emit('save-leave')"
            >
              保存并离开
            </button>
          </div>
        </div>
      </div>
    </Transition>
  </Teleport>
</template>

<script setup lang="ts">
import { X } from 'lucide-vue-next'

interface Props {
  isOpen: boolean
  nodeCount: number
  edgeCount: number
  lastSavedAt: number | null
}

defineProps<Props>()

const emit = defineEmits<{
  (e: 'save-leave'): void
  (e: 'discard'): void
  (e: 'cancel'): void
}>()

function formatTime(ts: number): string {
  const d = new Date(ts)
  const pad = (n: number) => String(n).padStart(2, '0')
  return `${pad(d.getHours())}:${pad(d.getMinutes())}:${pad(d.getSeconds())}`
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
</style>
