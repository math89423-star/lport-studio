<!-- CheckpointWarningBanner — 检查点编辑警告/错误提示 -->

<template>
  <div v-if="message" class="ck-warning-banner" :class="variant">
    <AlertTriangle v-if="variant === 'warning'" :size="14" />
    <XCircle v-else-if="variant === 'error'" :size="14" />
    <Info v-else :size="14" />
    <span class="ck-warning-text">{{ message }}</span>
  </div>
</template>

<script setup lang="ts">
import { AlertTriangle, XCircle, Info } from 'lucide-vue-next'

defineProps<{
  message: string
  variant?: 'warning' | 'error' | 'info'
}>()
</script>

<style scoped>
.ck-warning-banner {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 8px 12px;
  border-radius: 6px;
  font-size: 12px;
  line-height: 1.4;
  margin-bottom: 8px;
}

.ck-warning-banner.warning {
  background: rgba(245, 158, 11, 0.12);
  border: 1px solid rgba(245, 158, 11, 0.3);
  color: #fbbf24;
}

.ck-warning-banner.error {
  background: rgba(239, 68, 68, 0.12);
  border: 1px solid rgba(239, 68, 68, 0.3);
  color: #f87171;
}

.ck-warning-banner.info {
  background: rgba(59, 130, 246, 0.12);
  border: 1px solid rgba(59, 130, 246, 0.3);
  color: #60a5fa;
}

.ck-warning-text {
  flex: 1;
}
</style>
