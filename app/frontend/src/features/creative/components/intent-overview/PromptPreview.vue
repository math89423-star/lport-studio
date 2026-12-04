<template>
  <details v-if="preview" class="prompt-preview-details" open>
    <summary>
      <span class="summary-text">最终提示词预览</span>
      <span class="summary-hint">（{{ preview.translator_used }} 翻译）</span>
    </summary>

    <div class="prompt-preview-content">
      <div class="prompt-section">
        <h4>正向提示词</h4>
        <pre class="prompt-text positive">{{ preview.positive }}</pre>
      </div>

      <div class="prompt-section">
        <h4>负向提示词</h4>
        <pre class="prompt-text negative">{{ preview.negative }}</pre>
      </div>

      <div class="prompt-section" v-if="preview.parameters">
        <h4>推荐参数</h4>
        <pre class="prompt-text params">{{ JSON.stringify(preview.parameters, null, 2) }}</pre>
      </div>
    </div>
  </details>
</template>

<script setup lang="ts">
interface PromptPreviewData {
  positive: string
  negative: string
  parameters?: any
  translator_used: string
}

interface Props {
  preview: PromptPreviewData | null
}

defineProps<Props>()
</script>

<style scoped>
.prompt-preview-details {
  background: var(--color-background-soft);
  border-radius: 8px;
  padding: 1rem;
  border: 1px solid var(--color-border);
  margin-bottom: 1.5rem;
}

.prompt-preview-details summary {
  cursor: pointer;
  font-weight: 600;
  padding: 0.5rem;
}

.summary-hint {
  font-weight: normal;
  opacity: 0.6;
  font-size: 0.875rem;
  margin-left: 0.5rem;
}

.prompt-preview-content {
  margin-top: 1rem;
  display: flex;
  flex-direction: column;
  gap: 1rem;
}

.prompt-section h4 {
  margin: 0 0 0.5rem 0;
  font-size: 0.875rem;
  font-weight: 600;
  color: var(--color-text-secondary);
}

.prompt-text {
  background: var(--color-background);
  padding: 1rem;
  border-radius: 6px;
  font-size: 0.875rem;
  line-height: 1.6;
  overflow-x: auto;
  margin: 0;
  white-space: pre-wrap;
  word-break: break-word;
}

.prompt-text.positive {
  border-left: 3px solid #10b981;
}

.prompt-text.negative {
  border-left: 3px solid #ef4444;
}

.prompt-text.params {
  border-left: 3px solid #667eea;
}
</style>
