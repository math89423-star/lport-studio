<script setup lang="ts">
import { computed } from 'vue'

interface Props {
  params: Record<string, any>
  engineFamily?: string
  modelFamily?: string
  aspectRatio?: string
}

const props = defineProps<Props>()

const PARAM_LABELS: Record<string, string> = {
  cfg_scale: 'CFG Scale',
  steps: 'Steps',
  sampler: 'Sampler',
  scheduler: 'Scheduler',
  seed: 'Seed',
  width: 'Width',
  height: 'Height',
  denoise: 'Denoise',
  clip_skip: 'CLIP Skip',
  positive_prompt: 'Positive Prompt',
  negative_prompt: 'Negative Prompt',
}

// 过滤掉 prompt 类参数（已在上方单独展示）
const displayParams = computed(() => {
  const skip = new Set(['positive_prompt', 'negative_prompt', 'prompt', 'negative'])
  return Object.entries(props.params).filter(([k]) => !skip.has(k))
})
</script>

<template>
  <div class="param-display-panel">
    <div class="params-header">
      <h3 class="params-title">关键参数</h3>
      <slot name="actions"></slot>
    </div>

    <!-- 引擎 / 分辨率 元信息 -->
    <div v-if="engineFamily || modelFamily || aspectRatio" class="params-meta">
      <div v-if="engineFamily" class="param-row">
        <span class="param-label">Engine</span>
        <span class="param-value">{{ engineFamily }}</span>
      </div>
      <div v-if="modelFamily" class="param-row">
        <span class="param-label">Model Family</span>
        <span class="param-value">{{ modelFamily }}</span>
      </div>
      <div v-if="aspectRatio" class="param-row">
        <span class="param-label">Aspect Ratio</span>
        <span class="param-value">{{ aspectRatio }}</span>
      </div>
    </div>

    <!-- ParameterMapper 产出的工程参数 -->
    <div class="params-list">
      <div v-for="[key, val] in displayParams" :key="key" class="param-row">
        <span class="param-label">{{ PARAM_LABELS[key] || key }}</span>
        <span class="param-value">{{ val }}</span>
      </div>
      <div v-if="displayParams.length === 0" class="params-empty">暂无工程参数</div>
    </div>
  </div>
</template>

<style scoped>
.param-display-panel {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.params-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 12px;
}

.params-title {
  margin: 0;
  font-size: 13px;
  font-weight: 600;
  color: var(--color-text-tertiary);
  text-transform: uppercase;
  letter-spacing: 0.05em;
}

.params-meta {
  padding-bottom: 10px;
  border-bottom: 1px solid var(--color-border-subtle);
}

.params-list {
  display: flex;
  flex-direction: column;
  gap: 0;
}

.param-row {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 6px 0;
  border-bottom: 1px solid var(--color-border-subtle);
}

.param-label {
  font-size: 12px;
  color: var(--color-text-quaternary);
}

.param-value {
  font-size: 12px;
  color: var(--color-text-secondary);
  font-family: 'Courier New', monospace;
}

.params-empty {
  font-size: 12px;
  color: var(--color-text-quaternary);
  font-style: italic;
  padding: 8px 0;
}
</style>
