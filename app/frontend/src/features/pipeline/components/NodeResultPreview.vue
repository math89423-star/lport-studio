<script setup lang="ts">
import { resolveIcon } from '@/composables/useIcon'

interface ResultDisplay {
  type: 'image' | 'text' | 'none'
  src?: string
  text?: string
}

interface Props {
  resultDisplay: ResultDisplay
  resultExpanded: boolean
  previewWidth: number
  previewHeight: number
  imageError: boolean
  nodeId: string
  result?: Record<string, any>
}

defineProps<Props>()
const emit = defineEmits<{
  (e: 'collapse'): void
  (e: 'expand'): void
  (e: 'resizeStart', event: MouseEvent): void
  (e: 'imageError'): void
}>()
</script>

<template>
  <div v-if="resultExpanded" class="node-result-preview" @mousedown.stop>
    <div class="result-preview-header">
      <span class="result-preview-title">
        <component :is="resolveIcon(resultDisplay.type === 'image' ? 'Image' : 'File')" :size="14" />
        {{ resultDisplay.type === 'image' ? '图片输出' : '文本输出' }}
      </span>
      <div class="result-preview-actions">
        <button class="result-action-btn" title="折叠" @click.stop="emit('collapse')">▲</button>
      </div>
    </div>
    <div
      class="result-preview-content"
      :class="{ 'result-preview-content--text': resultDisplay.type === 'text' }"
      :style="resultDisplay.type === 'image'
        ? { width: previewWidth + 'px', height: previewHeight + 'px' }
        : undefined"
      @dblclick.stop
    >
      <img
        v-if="resultDisplay.type === 'image' && !imageError"
        :src="resultDisplay.src"
        class="result-preview-image"
        loading="lazy"
        @error="emit('imageError')"
      />
      <div v-else-if="resultDisplay.type === 'image' && imageError" class="result-preview-error">
        <span><component :is="resolveIcon('AlertTriangle')" :size="14" /> 图片加载失败</span>
        <span class="result-preview-error-src">{{ resultDisplay.src!.slice(0, 60) }}{{ resultDisplay.src!.length > 60 ? '...' : '' }}</span>
      </div>
      <pre v-else-if="resultDisplay.type === 'text'" class="result-preview-text">{{ resultDisplay.text }}</pre>
      <div v-else class="result-preview-empty">无预览数据</div>
    </div>
    <div
      v-if="!imageError"
      class="resize-handle"
      @mousedown.stop="emit('resizeStart', $event)"
      title="拖拽调整预览大小"
    >
      <svg width="10" height="10" viewBox="0 0 10 10">
        <path d="M0 10 L10 0 M4 10 L10 4 M7 10 L10 7" stroke="rgba(255,255,255,0.35)" stroke-width="1.5" fill="none"/>
      </svg>
    </div>
  </div>

  <div v-else class="node-result-collapsed" @click.stop="emit('expand')">
    <span class="collapsed-icon">
      <component :is="resolveIcon(resultDisplay.type === 'image' ? 'Image' : 'File')" :size="14" />
    </span>
    <span class="collapsed-label">
      {{ resultDisplay.type === 'image' ? '图片输出' : '文本输出' }}
    </span>
    <span v-if="resultDisplay.type === 'text' && resultDisplay.text" class="collapsed-preview">
      {{ resultDisplay.text.slice(0, 60) }}{{ resultDisplay.text.length > 60 ? '…' : '' }}
    </span>
    <span class="collapsed-hint">点击展开</span>
  </div>
</template>

<style scoped>
.node-result-preview {
  display: flex;
  flex-direction: column;
  border-top: 1px solid var(--color-border-divider);
  background: var(--color-surface-card-alt);
  position: relative;
  border-radius: 0 0 10px 10px;
  overflow: hidden;
}

.result-preview-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 5px 10px;
  background: var(--color-surface-muted);
  border-bottom: 1px solid var(--color-border-secondary);
  user-select: none;
}

.result-preview-title {
  font-size: 10px;
  font-weight: 600;
  color: var(--color-text-muted);
  letter-spacing: 0.03em;
  display: flex;
  align-items: center;
  gap: 5px;
}

.result-preview-actions {
  display: flex;
  gap: 2px;
}

.result-action-btn {
  width: 22px;
  height: 22px;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  border: none;
  border-radius: 4px;
  background: transparent;
  color: var(--color-text-quaternary);
  font-size: 12px;
  cursor: pointer;
  transition: all 0.12s;
  line-height: 1;
}

.result-action-btn:hover {
  background: var(--color-surface-input-hover);
  color: var(--color-text-primary);
}

.result-preview-content {
  overflow: hidden;
  display: flex;
  align-items: center;
  justify-content: center;
  background: var(--color-surface-canvas);
  min-height: 60px;
  border-radius: 6px;
  margin: 6px;
}

/* 文本输出：填充可用宽度和高度，随节点缩放自适应 */
.result-preview-content--text {
  align-items: stretch;
  overflow-y: auto;
  flex: 1 1 auto;
  min-height: 0;
}

.result-preview-image {
  width: 100%;
  height: 100%;
  object-fit: contain;
  display: block;
  border-radius: 4px;
}

.result-preview-text {
  width: 100%;
  margin: 0;
  padding: 10px 12px;
  font-family: 'JetBrains Mono', 'Courier New', monospace;
  font-size: 10px;
  line-height: 1.55;
  color: var(--color-text-secondary);
  white-space: pre-wrap;
  word-break: break-all;
  background: transparent;
  border: none;
  user-select: text;
}

.result-preview-empty {
  font-size: 10px;
  color: var(--color-text-muted);
  padding: 12px;
}

.result-preview-error {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 4px;
  padding: 12px;
  font-size: 10px;
  color: var(--color-error-400);
  text-align: center;
}

.result-preview-error-src {
  font-size: 9px;
  color: var(--color-text-muted);
  word-break: break-all;
  max-width: 100%;
}

.resize-handle {
  position: absolute;
  bottom: 4px;
  right: 4px;
  width: 18px;
  height: 18px;
  display: flex;
  align-items: flex-end;
  justify-content: flex-end;
  padding: 3px;
  cursor: nwse-resize;
  opacity: 0;
  transition: opacity 0.15s;
  z-index: 2;
}

.node-result-preview:hover .resize-handle {
  opacity: 1;
}

.resize-handle:hover {
  opacity: 1;
}

.node-result-collapsed {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 8px 12px;
  border-top: 1px solid var(--color-border-divider);
  background: var(--color-surface-muted);
  cursor: pointer;
  user-select: none;
  transition: background 0.15s, border-color 0.15s;
  border-radius: 0 0 8px 8px;
  min-height: 36px;
}

.node-result-collapsed:hover {
  background: var(--color-surface-input-hover);
  border-top-color: var(--color-brand-primary-soft);
}

.collapsed-icon {
  flex-shrink: 0;
  display: flex;
  align-items: center;
  color: var(--color-text-muted);
}

.collapsed-label {
  font-size: 11px;
  font-weight: 600;
  color: var(--color-text-secondary);
  flex-shrink: 0;
}

.collapsed-preview {
  flex: 1 1 auto;
  min-width: 0;
  font-size: 10px;
  font-family: 'JetBrains Mono', 'Courier New', monospace;
  color: var(--color-text-muted);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
  line-height: 1.4;
}

.collapsed-hint {
  flex-shrink: 0;
  font-size: 9px;
  color: var(--color-text-placeholder);
  padding: 2px 6px;
  border: 1px solid var(--color-border-primary);
  border-radius: 4px;
  transition: color 0.15s, border-color 0.15s;
}

.node-result-collapsed:hover .collapsed-hint {
  color: var(--color-brand-primary);
  border-color: var(--color-brand-primary-soft);
}
</style>
