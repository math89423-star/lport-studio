<!-- shared/copilot/LoadingIndicator.vue — 共享加载指示器 (多阶段图标支持) -->
<script setup lang="ts">
import { computed } from 'vue'
import { Upload, Image, Search, Sparkles, Wrench } from 'lucide-vue-next'

interface Props {
  loadingStage: string
  loadingElapsed: number
  /** 当前操作阶段 — 用于显示对应图标 */
  phase?: 'upload' | 'vlm' | 'chat' | 'search' | 'tool' | null
}

interface Emits {
  (e: 'cancel'): void
}

const props = defineProps<Props>()
const emit = defineEmits<Emits>()

const phaseIcon = computed(() => {
  switch (props.phase) {
    case 'upload': return Upload
    case 'vlm':    return Image
    case 'search': return Search
    case 'tool':   return Wrench
    default:       return Sparkles
  }
})
</script>

<template>
  <div class="loading-indicator">
    <div class="loading-card">
      <div class="loading-header">
        <div class="typing-indicator">
          <span></span><span></span><span></span>
        </div>
        <span class="elapsed">{{ loadingElapsed }}s</span>
      </div>
      <div class="loading-text">
        <component :is="phaseIcon" :size="14" class="loading-icon" />
        <span>{{ loadingStage || '正在处理...' }}</span>
      </div>
    </div>
    <button class="cancel-btn" @click="emit('cancel')">取消</button>
  </div>
</template>

<style scoped>
.loading-indicator {
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.loading-card {
  padding: 12px 14px;
  background: var(--color-brand-primary-soft);
  border: 1px solid var(--color-border-default);
  border-radius: 10px;
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.loading-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
}

.elapsed {
  font-size: 12px;
  color: var(--color-brand-primary);
  font-family: monospace;
  font-weight: 600;
}

.loading-text {
  display: flex;
  align-items: center;
  gap: 6px;
  font-size: 13px;
  color: var(--color-text-secondary);
  font-weight: 500;
}

.loading-icon {
  flex-shrink: 0;
  color: var(--color-brand-primary);
}

.typing-indicator {
  display: flex;
  gap: 5px;
}

.typing-indicator span {
  width: 7px;
  height: 7px;
  background: var(--color-brand-primary);
  border-radius: 50%;
  animation: typingBounce 1.4s infinite;
}

.typing-indicator span:nth-child(2) { animation-delay: 0.2s; }
.typing-indicator span:nth-child(3) { animation-delay: 0.4s; }

@keyframes typingBounce {
  0%, 60%, 100% { transform: translateY(0); opacity: 0.4; }
  30% { transform: translateY(-8px); opacity: 1; }
}

.cancel-btn {
  align-self: flex-start;
  padding: 6px 14px;
  background: var(--color-status-error-soft);
  border: 1px solid var(--color-border-default);
  border-radius: 6px;
  color: var(--color-status-error);
  font-size: 12px;
  cursor: pointer;
  transition: all 0.15s;
}

.cancel-btn:hover {
  background: var(--color-bg-input-hover);
  border-color: var(--color-status-error);
}
</style>
