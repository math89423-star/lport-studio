<script setup lang="ts">
import { computed } from 'vue'

interface Props {
  positivePrompt: string
  negativePrompt: string
}

const props = defineProps<Props>()

const displayPositive = computed(() => props.positivePrompt || '(空)')
const displayNegative = computed(() => props.negativePrompt || '(空)')
</script>

<template>
  <div class="prompt-preview-section">
    <div class="preview-section">
      <h3>Positive Prompt</h3>
      <pre class="prompt-text positive">{{ displayPositive }}</pre>
    </div>
    <div class="preview-section">
      <h3>Negative Prompt</h3>
      <pre class="prompt-text negative">{{ displayNegative }}</pre>
    </div>
  </div>
</template>

<style scoped>
.prompt-preview-section {
  display: flex;
  flex-direction: column;
  gap: 16px;
}

.preview-section h3 {
  margin: 0 0 8px;
  font-size: 13px;
  font-weight: 600;
  color: var(--color-text-tertiary);
  text-transform: uppercase;
  letter-spacing: 0.05em;
}

.prompt-text {
  margin: 0;
  padding: 14px;
  border-radius: 8px;
  font-size: 13px;
  font-family: 'Courier New', monospace;
  line-height: 1.7;
  white-space: pre-wrap;
  word-break: break-all;
  max-height: 400px;
  overflow-y: auto;
}

.prompt-text.positive {
  background: var(--color-status-success-soft);
  border: 1px solid var(--color-status-success-border);
  color: var(--color-text-secondary);
}

.prompt-text.negative {
  background: rgba(239, 68, 68, 0.06);
  border: 1px solid rgba(239, 68, 68, 0.15);
  color: var(--color-text-secondary);
}
</style>
