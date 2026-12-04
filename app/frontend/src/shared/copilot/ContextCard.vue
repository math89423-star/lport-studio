<!-- shared/copilot/ContextCard.vue — 共享上下文卡片 (Pipeline + Creative 共用) -->
<script setup lang="ts">
import { BarChart3, Palette } from 'lucide-vue-next'

interface Props {
  contextInfo: {
    title: string
    subtitle?: string
    paramCount: number
    icon: string
  }
  hasIntent: boolean
}

interface Emits {
  (e: 'reopen-intent'): void
}

defineProps<Props>()
const emit = defineEmits<Emits>()
</script>

<template>
  <div class="context-card">
    <div class="context-header">
      <span class="context-icon">{{ contextInfo.icon }}</span>
      <span class="context-label">当前工作流</span>
    </div>
    <div class="context-content">
      <div class="template-name">{{ contextInfo.title }}</div>
      <div v-if="contextInfo.subtitle" class="template-id">{{ contextInfo.subtitle }}</div>
      <div class="param-count"><BarChart3 :size="14" /> {{ contextInfo.paramCount }} 个参数</div>
    </div>

    <button
      v-if="hasIntent"
      class="reopen-intent-btn"
      @click="emit('reopen-intent')"
    >
      <span class="btn-icon"><Palette :size="16" /></span>
      <span class="btn-text">重新打开创作方案</span>
    </button>
  </div>
</template>

<style scoped>
.context-card {
  margin: 16px 24px;
  padding: 16px;
  background: var(--color-brand-primary-soft);
  border: 1px solid var(--color-border-default);
  border-radius: 12px;
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.context-header {
  display: flex;
  align-items: center;
  gap: 8px;
}

.context-icon {
  font-size: 18px;
}

.context-label {
  font-size: 13px;
  font-weight: 600;
  color: var(--color-brand-primary);
  text-transform: uppercase;
  letter-spacing: 0.5px;
}

.context-content {
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.template-name {
  font-size: 16px;
  font-weight: 600;
  color: var(--color-text-primary);
}

.template-id {
  font-size: 12px;
  color: var(--color-text-tertiary);
  font-family: 'Courier New', monospace;
}

.param-count {
  font-size: 13px;
  color: var(--color-text-secondary);
  display: flex;
  align-items: center;
  gap: 4px;
}

.reopen-intent-btn {
  margin-top: 12px;
  width: 100%;
  padding: 10px 16px;
  background: var(--color-bg-input);
  border: 1px solid var(--color-border-default);
  border-radius: 8px;
  color: var(--color-brand-primary);
  font-size: 13px;
  font-weight: 500;
  cursor: pointer;
  transition: all 0.15s;
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 8px;
}

.reopen-intent-btn:hover {
  background: var(--color-bg-input-hover);
  border-color: var(--color-brand-primary);
  transform: translateY(-1px);
}

.btn-icon {
  display: flex;
  align-items: center;
}

.btn-text {
  font-size: 13px;
}
</style>
