<script setup lang="ts">
interface Props {
  decisionLog: any
}

defineProps<Props>()
</script>

<template>
  <details v-if="decisionLog" class="decision-log-panel">
    <summary>决策日志</summary>
    <pre class="log-text">{{ JSON.stringify(decisionLog, null, 2) }}</pre>
  </details>
</template>

<style scoped>
.decision-log-panel {
  margin-top: 8px;
}

.decision-log-panel summary {
  font-size: 12px;
  color: var(--color-text-quaternary);
  cursor: pointer;
  padding: 4px 0;
}

.log-text {
  margin: 8px 0 0;
  padding: 8px;
  background: var(--color-bg-panel-soft);
  border-radius: 4px;
  font-size: 11px;
  font-family: 'Courier New', monospace;
  color: var(--color-text-tertiary);
  line-height: 1.5;
  white-space: pre-wrap;
  word-break: break-all;
  max-height: 200px;
  overflow-y: auto;
}
</style>
