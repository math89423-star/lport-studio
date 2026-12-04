<template>
  <div v-if="visible && diffData" class="diff-card-inline">
    <div class="diff-card-header">
      <span class="diff-icon"><RefreshCw :size="18" /></span>
      <span class="diff-title">AI 更新建议</span>
      <button class="close-btn-inline" @click="$emit('cancel')" title="关闭"><X :size="16" /></button>
    </div>
    <div class="diff-card-content">
      <div v-if="diffData.type === 'narrative'" class="diff-columns">
        <div class="diff-col">
          <h4>修改前</h4>
          <pre class="diff-text before">{{ diffData.before }}</pre>
        </div>
        <div class="diff-col">
          <h4>修改后</h4>
          <pre class="diff-text after">{{ diffData.after }}</pre>
        </div>
      </div>
      <div v-else-if="diffData.type === 'dimension'" class="diff-columns">
        <div class="diff-col">
          <h4>修改前 ({{ dimensionLabel }})</h4>
          <pre class="diff-text before">{{ JSON.stringify(diffData.before, null, 2) }}</pre>
        </div>
        <div class="diff-col">
          <h4>修改后 ({{ dimensionLabel }})</h4>
          <pre class="diff-text after">{{ JSON.stringify(diffData.after, null, 2) }}</pre>
        </div>
      </div>
    </div>
    <div class="diff-card-actions">
      <button class="btn-cancel" @click="$emit('cancel')">取消</button>
      <button class="btn-confirm" @click="$emit('confirm')">确认应用</button>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import { RefreshCw, X } from 'lucide-vue-next'

interface DiffData {
  type: 'narrative' | 'dimension'
  before: any
  after: any
  dimensionKey?: string
}

interface Props {
  visible: boolean
  diffData: DiffData | null
}

const props = defineProps<Props>()

defineEmits<{
  confirm: []
  cancel: []
}>()

const DIMENSION_LABELS: Record<string, string> = {
  entity_count: '人物数量',
  character: '角色',
  composition: '构图',
  pose: '姿势',
  outfit: '服装',
  scene: '场景',
  lighting: '光影',
  style: '风格',
  custom: '自定义'
}

const dimensionLabel = computed(() => {
  if (props.diffData?.dimensionKey) {
    return DIMENSION_LABELS[props.diffData.dimensionKey] || props.diffData.dimensionKey
  }
  return ''
})
</script>

<style scoped>
.diff-card-inline {
  background: rgba(102, 126, 234, 0.08);
  border: 1px solid rgba(102, 126, 234, 0.3);
  border-radius: 8px;
  margin-bottom: 1rem;
  overflow: hidden;
}

.diff-card-header {
  display: flex;
  align-items: center;
  gap: 0.5rem;
  padding: 0.75rem 1rem;
  background: rgba(102, 126, 234, 0.12);
  border-bottom: 1px solid rgba(102, 126, 234, 0.2);
}

.diff-icon {
  font-size: 1.25rem;
}

.diff-title {
  flex: 1;
  font-weight: 600;
  font-size: 0.95rem;
  color: #a5b4fc;
}

.close-btn-inline {
  background: none;
  border: none;
  font-size: 1.25rem;
  cursor: pointer;
  padding: 0;
  width: 24px;
  height: 24px;
  color: rgba(255, 255, 255, 0.5);
  transition: color 0.2s;
}

.close-btn-inline:hover {
  color: rgba(255, 255, 255, 0.9);
}

.diff-card-content {
  padding: 1rem;
}

.diff-columns {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 1rem;
}

.diff-col h4 {
  margin: 0 0 0.5rem;
  font-size: 0.875rem;
  font-weight: 600;
  color: rgba(255, 255, 255, 0.7);
}

.diff-text {
  background: rgba(0, 0, 0, 0.3);
  padding: 0.75rem;
  border-radius: 6px;
  font-size: 0.875rem;
  line-height: 1.6;
  max-height: 300px;
  overflow-y: auto;
  white-space: pre-wrap;
  word-break: break-word;
}

.diff-text.before {
  border-left: 3px solid #ef4444;
}

.diff-text.after {
  border-left: 3px solid #10b981;
}

.diff-card-actions {
  display: flex;
  justify-content: flex-end;
  gap: 0.75rem;
  padding: 0.75rem 1rem;
  border-top: 1px solid rgba(102, 126, 234, 0.2);
  background: rgba(102, 126, 234, 0.05);
}

.btn-cancel,
.btn-confirm {
  padding: 0.5rem 1.25rem;
  border-radius: 6px;
  cursor: pointer;
  border: none;
  font-size: 0.875rem;
  font-weight: 500;
  transition: all 0.2s;
}

.btn-cancel {
  background: rgba(255, 255, 255, 0.08);
  color: rgba(255, 255, 255, 0.7);
}

.btn-cancel:hover {
  background: rgba(255, 255, 255, 0.12);
  color: rgba(255, 255, 255, 0.9);
}

.btn-confirm {
  background: #667eea;
  color: white;
}

.btn-confirm:hover {
  background: #5568d3;
}
</style>
