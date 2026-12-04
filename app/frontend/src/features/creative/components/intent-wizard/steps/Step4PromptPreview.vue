<script setup lang="ts">
import { ref, computed } from 'vue'
import type { PromptPreviewData, SegmentedTagsData } from '../composables/usePromptPreview'

interface Props {
  promptData: PromptPreviewData | null
  previewLoading: boolean
  previewError: string | null
  segmentedTags?: SegmentedTagsData
  selectedEngine?: string
}

interface Emits {
  (e: 'next'): void
  (e: 'prev'): void
  (e: 'cancel-preview'): void
  (e: 'update-tags', dimKey: string, tags: string[]): void
  (e: 'remove-tag', dimKey: string, tagIndex: number): void
  (e: 'update-negative-tags', field: string, tags: string[]): void
}

const props = defineProps<Props>()
const emit = defineEmits<Emits>()

const editingDim = ref<string | null>(null)
const editText = ref('')

const dimensionOrder = computed<string[]>(() => {
  if (!props.segmentedTags) return []
  return props.segmentedTags.dimension_order || Object.keys(props.segmentedTags.dimensions || {})
})

const dimensionLabels: Record<string, string> = {
  quality_stack: '质量栈',
  lora_triggers: 'LoRA',
  artist_chain: '画风链',
  entity_count: '人数',
  character: '角色',
  composition: '构图',
  pose: '姿态',
  outfit: '服装',
  scene: '场景',
  lighting: '光影',
  style: '风格',
  custom: '自定义',
}

function startEdit(dim: string) {
  const tags = props.segmentedTags?.dimensions?.[dim]?.tags || []
  editText.value = tags.join(', ')
  editingDim.value = dim
}

function cancelEdit() {
  editingDim.value = null
  editText.value = ''
}

function saveEdit() {
  if (!editingDim.value) return
  const tags = editText.value.split(',').map(t => t.trim()).filter(Boolean)
  emit('update-tags', editingDim.value, tags)
  editingDim.value = null
  editText.value = ''
}

function removeTag(dim: string, idx: number) {
  emit('remove-tag', dim, idx)
}
</script>

<template>
  <div class="prompt-preview">
    <h3 class="step-title">预览提示词</h3>

    <!-- 加载状态 -->
    <div v-if="previewLoading" class="preview-loading">
      <div class="loading-spinner"></div>
      <div class="loading-text">Stage 2 LLM 正在翻译叙事为提示词...</div>
      <button class="cancel-btn" @click="emit('cancel-preview')">取消翻译</button>
    </div>

    <!-- 错误提示 -->
    <div v-if="previewError" class="preview-fallback-hint">
      <span class="fallback-icon">&#9888;&#65039;</span>
      <span>后端翻译失败（{{ previewError }}），当前显示前端兜底拼装结果</span>
    </div>

    <!-- 翻译器标识 -->
    <div v-if="promptData && !previewLoading" class="translator-badge">
      <span v-if="promptData.translator_used === 'sdxl_llm_translator'" class="badge stage2">Stage 2 LLM 翻译</span>
      <span v-else-if="promptData.translator_used === 'frontend_fallback'" class="badge fallback">前端兜底</span>
      <span v-else class="badge legacy">{{ promptData.translator_used }}</span>
    </div>

    <!-- 提示词内容 -->
    <div v-if="promptData" class="prompt-content">
      <div class="prompt-section">
        <div class="prompt-label">正面提示词 (Positive Prompt)</div>
        <div class="prompt-box positive">
          {{ promptData.positive }}
        </div>
      </div>
      <div class="prompt-section">
        <div class="prompt-label">负面提示词 (Negative Prompt)</div>
        <div class="prompt-box negative">
          {{ promptData.negative }}
        </div>
      </div>
    </div>

    <!-- 无数据提示 -->
    <div v-if="!promptData && !previewLoading && !previewError" class="preview-empty">
      <div class="empty-text">暂无提示词预览数据</div>
    </div>

    <!-- 八维度标签拆解（仅 ComfyUI 系引擎显示） -->
    <div v-if="segmentedTags && dimensionOrder.length > 0 && !previewLoading && selectedEngine !== 'cloud_image'" class="tags-breakdown">
      <div class="tags-breakdown-title">八维度标签拆解</div>
      <div class="dimension-tags-list">
        <div v-for="dim in dimensionOrder" :key="dim" class="dimension-row">
          <span class="dimension-label">{{ dimensionLabels[dim] || dim }}</span>
          <!-- 编辑模式 -->
          <div v-if="editingDim === dim" class="dim-edit-area">
            <textarea
              v-model="editText"
              class="tag-textarea"
              rows="2"
              placeholder="输入 tags，逗号分隔"
              @keydown.meta.enter.prevent="saveEdit"
              @keydown.ctrl.enter.prevent="saveEdit"
              @keydown.escape="cancelEdit"
            ></textarea>
            <div class="dim-edit-actions">
              <button class="action-btn save" @click="saveEdit">保存</button>
              <button class="action-btn" @click="cancelEdit">取消</button>
            </div>
          </div>
          <!-- 展示模式 -->
          <div v-else class="dimension-tags">
            <span
              v-for="(tag, idx) in (segmentedTags.dimensions?.[dim]?.tags || [])"
              :key="idx"
              class="tag-chip"
              :class="{ locked: segmentedTags.dimensions?.[dim]?.locked }"
            >
              {{ tag }}
              <button class="tag-remove" @click.stop="removeTag(dim, Number(idx))">&times;</button>
            </span>
            <span v-if="!(segmentedTags.dimensions?.[dim]?.tags?.length)" class="tag-empty">—</span>
            <button class="dim-edit-btn" @click="startEdit(dim)" title="编辑此维度 tags">编辑</button>
          </div>
        </div>
        <!-- Negative 区 -->
        <div v-if="segmentedTags.negative" class="dimension-row negative-row">
          <span class="dimension-label">负面标签</span>
          <div class="dimension-tags">
            <span
              v-for="(tag, idx) in [
                ...(segmentedTags.negative.base_line || []),
                ...(segmentedTags.negative.anatomy_baseline || []),
                ...(segmentedTags.negative.custom_tags || [])
              ]"
              :key="idx"
              class="tag-chip negative"
            >{{ tag }}</span>
          </div>
        </div>
      </div>
    </div>

    <div class="step-actions">
      <button class="btn-secondary" @click="emit('prev')">上一步</button>
      <button class="btn-primary" @click="emit('next')" :disabled="previewLoading">
        {{ previewLoading ? '翻译中...' : '下一步：参数配置' }}
      </button>
    </div>
  </div>
</template>

<style scoped>
.prompt-preview {
  padding: 24px;
  display: flex;
  flex-direction: column;
  gap: 20px;
}

.step-title {
  font-size: 20px;
  font-weight: 600;
  text-align: center;
  color: rgba(255, 255, 255, 0.9);
  margin: 0;
}

.preview-loading {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 12px;
  padding: 40px 20px;
}

.loading-spinner {
  width: 32px;
  height: 32px;
  border: 3px solid rgba(102, 126, 234, 0.2);
  border-top-color: #667eea;
  border-radius: 50%;
  animation: spin 0.8s linear infinite;
}

@keyframes spin {
  from { transform: rotate(0deg); }
  to { transform: rotate(360deg); }
}

.loading-text {
  font-size: 14px;
  color: rgba(255, 255, 255, 0.6);
}

.cancel-btn {
  padding: 8px 20px;
  background: rgba(239, 68, 68, 0.1);
  border: 1px solid rgba(239, 68, 68, 0.3);
  border-radius: 6px;
  color: #ef4444;
  font-size: 13px;
  cursor: pointer;
  transition: all 0.2s;
}

.cancel-btn:hover {
  background: rgba(239, 68, 68, 0.2);
  border-color: rgba(239, 68, 68, 0.5);
}

.preview-fallback-hint {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 12px 16px;
  background: rgba(251, 191, 36, 0.1);
  border: 1px solid rgba(251, 191, 36, 0.3);
  border-radius: 8px;
  font-size: 13px;
  color: rgba(251, 191, 36, 0.9);
}

.fallback-icon {
  font-size: 16px;
  flex-shrink: 0;
}

.translator-badge {
  display: flex;
  gap: 8px;
}

.badge {
  display: inline-block;
  padding: 4px 12px;
  border-radius: 12px;
  font-size: 12px;
  font-weight: 600;
}

.badge.stage2 {
  background: rgba(16, 185, 129, 0.15);
  color: #10b981;
  border: 1px solid rgba(16, 185, 129, 0.3);
}

.badge.fallback {
  background: rgba(251, 191, 36, 0.15);
  color: #fbbf24;
  border: 1px solid rgba(251, 191, 36, 0.3);
}

.badge.legacy {
  background: rgba(255, 255, 255, 0.05);
  color: rgba(255, 255, 255, 0.6);
  border: 1px solid rgba(255, 255, 255, 0.1);
}

.prompt-content {
  display: flex;
  flex-direction: column;
  gap: 20px;
}

.prompt-section {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.prompt-label {
  font-size: 14px;
  font-weight: 600;
  color: rgba(255, 255, 255, 0.7);
}

.prompt-box {
  padding: 16px;
  border-radius: 8px;
  font-family: 'Courier New', monospace;
  font-size: 13px;
  line-height: 1.8;
  white-space: pre-wrap;
  word-break: break-word;
  max-height: 200px;
  overflow-y: auto;
}

.prompt-box.positive {
  background: rgba(16, 185, 129, 0.08);
  border: 1px solid rgba(16, 185, 129, 0.2);
  color: rgba(255, 255, 255, 0.8);
}

.prompt-box.negative {
  background: rgba(239, 68, 68, 0.08);
  border: 1px solid rgba(239, 68, 68, 0.2);
  color: rgba(255, 255, 255, 0.7);
}

.tags-breakdown {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.tags-breakdown-title {
  font-size: 14px;
  font-weight: 600;
  color: rgba(255, 255, 255, 0.7);
}

.dimension-tags-list {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.dimension-row {
  display: flex;
  align-items: flex-start;
  gap: 12px;
  padding: 8px 12px;
  background: rgba(255, 255, 255, 0.03);
  border-radius: 6px;
}

.dimension-label {
  flex-shrink: 0;
  width: 64px;
  font-size: 12px;
  font-weight: 600;
  color: rgba(102, 126, 234, 0.8);
  padding-top: 2px;
}

.dimension-tags {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  flex: 1;
}

.tag-chip {
  display: inline-flex;
  align-items: center;
  gap: 3px;
  padding: 2px 8px;
  background: rgba(16, 185, 129, 0.1);
  border: 1px solid rgba(16, 185, 129, 0.25);
  border-radius: 4px;
  font-size: 12px;
  font-family: 'Courier New', monospace;
  color: rgba(255, 255, 255, 0.8);
}

.tag-remove {
  background: none;
  border: none;
  color: rgba(255, 255, 255, 0.25);
  cursor: pointer;
  font-size: 14px;
  line-height: 1;
  padding: 0 2px;
}

.tag-remove:hover {
  color: #ef4444;
}

.dim-edit-btn {
  padding: 2px 8px;
  font-size: 11px;
  border-radius: 4px;
  border: 1px solid rgba(255, 255, 255, 0.1);
  background: rgba(255, 255, 255, 0.04);
  color: rgba(255, 255, 255, 0.45);
  cursor: pointer;
  transition: all 0.15s;
  flex-shrink: 0;
}

.dim-edit-btn:hover {
  background: rgba(255, 255, 255, 0.08);
  color: rgba(255, 255, 255, 0.8);
}

.dim-edit-area {
  flex: 1;
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.tag-textarea {
  width: 100%;
  padding: 8px;
  background: rgba(0, 0, 0, 0.3);
  border: 1px solid rgba(102, 126, 234, 0.3);
  border-radius: 4px;
  color: inherit;
  font-size: 12px;
  line-height: 1.5;
  resize: vertical;
  font-family: 'Courier New', monospace;
  outline: none;
}

.tag-textarea:focus {
  border-color: rgba(102, 126, 234, 0.6);
}

.dim-edit-actions {
  display: flex;
  gap: 4px;
}

.action-btn {
  padding: 3px 10px;
  font-size: 11px;
  border-radius: 4px;
  border: 1px solid rgba(255, 255, 255, 0.1);
  background: rgba(255, 255, 255, 0.04);
  color: rgba(255, 255, 255, 0.6);
  cursor: pointer;
  transition: all 0.15s;
}

.action-btn:hover {
  background: rgba(255, 255, 255, 0.08);
  color: rgba(255, 255, 255, 0.9);
}

.action-btn.save {
  border-color: rgba(16, 185, 129, 0.3);
  color: #10b981;
}

.tag-chip.locked {
  border-color: rgba(251, 191, 36, 0.4);
  background: rgba(251, 191, 36, 0.08);
}

.tag-chip.negative {
  background: rgba(239, 68, 68, 0.08);
  border-color: rgba(239, 68, 68, 0.25);
  color: rgba(255, 255, 255, 0.65);
}

.negative-row {
  border-top: 1px solid rgba(255, 255, 255, 0.06);
  margin-top: 4px;
  padding-top: 12px;
}

.tag-empty {
  font-size: 12px;
  color: rgba(255, 255, 255, 0.3);
}

.step-actions {
  display: flex;
  justify-content: center;
  gap: 16px;
  margin-top: 20px;
}

.btn-primary,
.btn-secondary {
  padding: 12px 32px;
  border-radius: 8px;
  font-weight: 600;
  cursor: pointer;
  transition: all 0.3s;
  border: none;
  font-size: 14px;
}

.btn-primary {
  background: #667eea;
  color: white;
}

.btn-primary:hover:not(:disabled) {
  background: #5568d3;
}

.btn-primary:disabled {
  opacity: 0.5;
  cursor: not-allowed;
}

.btn-secondary {
  background: rgba(255, 255, 255, 0.05);
  color: #667eea;
  border: 2px solid #667eea;
}

.btn-secondary:hover {
  background: rgba(102, 126, 234, 0.1);
}
</style>
