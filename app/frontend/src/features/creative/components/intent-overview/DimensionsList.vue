<template>
  <details class="dimensions-details" :open="showByDefault">
    <summary>
      <span class="summary-text">查看详细参数</span>
      <span class="summary-hint">（八维度结构化数据）</span>
      <span v-if="hasPendingEdits" class="dirty-badge">{{ pendingCount }} 项待更新</span>
    </summary>

    <!-- 更新叙事 / 全部撤销 操作栏 -->
    <div v-if="hasPendingEdits" class="pending-actions-bar">
      <span class="pending-hint">有 {{ pendingCount }} 个维度已修改但未同步</span>
      <button class="update-narrative-btn" @click="$emit('flush')" :disabled="disabled">
        {{ disabled ? '更新中...' : '更新叙事' }}
      </button>
      <button class="revert-all-btn" @click="$emit('revert-all')" :disabled="disabled">全部撤销</button>
    </div>

    <div class="dimensions-content">
      <div
        v-for="(dimension, key) in dimensions"
        :key="key"
        class="dimension-card"
        :class="{ 'dirty': isPending(key as string) }"
      >
        <div class="dimension-header">
          <h4>
            {{ getDimensionLabel(key as string) }}
            <span v-if="isPending(key as string)" class="dirty-dot" title="已修改，待更新叙事"></span>
          </h4>
          <div class="dim-header-actions">
            <button
              v-if="isPending(key as string) && editingKey !== key"
              class="revert-btn"
              @click="$emit('revert', key as string)"
              title="撤销修改"
            >撤销</button>
            <button
              v-if="editingKey !== key"
              class="edit-dimension-btn"
              @click="startEdit(key as string, dimension)"
              :disabled="disabled"
              title="编辑此维度叙事"
            >
              {{ disabled ? '处理中...' : '编辑' }}
            </button>
            <div v-else class="dim-edit-actions">
              <button class="save-btn small" @click="saveEdit" :disabled="disabled">暂存</button>
              <button class="cancel-btn small" @click="cancelEdit" :disabled="disabled">取消</button>
            </div>
          </div>
        </div>
        <div v-if="editingKey === key" class="dim-edit-area">
          <textarea
            ref="dimTextareaRef"
            v-model="editText"
            class="dim-narrative-textarea"
            rows="3"
            :placeholder="`描述${getDimensionLabel(key as string)}...`"
            @keydown.meta.enter.prevent="saveEdit"
            @keydown.ctrl.enter.prevent="saveEdit"
            @keydown.escape="cancelEdit"
          ></textarea>
          <span class="edit-shortcut-hint">Cmd+Enter 保存 / Esc 取消</span>
        </div>
        <div v-else>
          <p
            v-if="getNarrativeDisplay(key as string, dimension)"
            class="dim-narrative"
            :class="{ 'dim-narrative-dirty': isPending(key as string) }"
          >
            {{ getNarrativeDisplay(key as string, dimension) }}
          </p>
          <!-- 字段详情 -->
          <div class="dim-fields" v-if="dimension.values">
            <template v-for="(val, fk) in dimension.values" :key="fk">
              <template v-if="!String(fk).startsWith('narrative_')">
                <!-- string[] → 标签组 -->
                <div v-if="Array.isArray(val) && val.length" class="field-row">
                  <span class="field-label">{{ formatFieldLabel(String(fk)) }}</span>
                  <span class="field-tags">
                    <span v-for="(t, ti) in val" :key="ti" class="field-tag">
                      {{ typeof t === 'object' ? (t.content_cn || t.content_semantic || JSON.stringify(t)) : t }}
                    </span>
                  </span>
                </div>
                <!-- _cn 后缀配对：只显示 _cn，跳过对应的英文字段 -->
                <div
                  v-else-if="typeof val === 'string' && val && !hasCnCounterpart(String(fk), dimension.values)"
                  class="field-row"
                >
                  <span class="field-label">{{ formatFieldLabel(String(fk)) }}</span>
                  <span class="field-value">{{ val }}</span>
                </div>
              </template>
            </template>
          </div>
          <pre
            v-if="!((dimension.values as any)?.narrative_cn) && !hasVisibleFields(dimension.values)"
            class="dim-json"
          >{{ JSON.stringify(dimension.values, null, 2) }}</pre>
        </div>
      </div>
    </div>
  </details>
</template>

<script setup lang="ts">
import { ref, nextTick } from 'vue'
import type { DimensionField } from '@/core/api/copilot'

interface Props {
  dimensions: Record<string, DimensionField>
  showByDefault?: boolean
  disabled?: boolean
  pendingEdits: Map<string, string>
  hasPendingEdits: boolean
  pendingCount: number
}

const props = defineProps<Props>()

const emit = defineEmits<{
  save: [key: string, text: string]
  revert: [key: string]
  'revert-all': []
  flush: []
}>()

const editingKey = ref<string | null>(null)
const editText = ref('')
const dimTextareaRef = ref<HTMLTextAreaElement | null>(null)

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

const FIELD_LABELS: Record<string, string> = {
  tag: '标签', type: '类型', type_cn: '类型', anchor_mode: '锚定模式',
  anchored_identity: '角色', expression_primary: '表情', expression_primary_cn: '表情',
  shot_type: '镜头', shot_type_cn: '镜头', camera_angle: '视角', aspect_ratio: '画幅',
  static_pose: '姿势', static_pose_cn: '姿势', hand_strategy: '手部策略',
  exposure_level: '暴露度', background: '背景', background_cn: '背景',
  atmosphere: '氛围', atmosphere_cn: '氛围', time: '时间', time_cn: '时间',
  direction: '方向', direction_cn: '方向', mood: '光影氛围', mood_cn: '光影氛围',
  medium: '媒介', medium_cn: '媒介', art_movement: '风格流派',
  props: '道具', modifications: '改造指令', explicit_characters: '角色列表',
  preferences: '偏好', constraints: '约束', meta_requirements: '元需求',
  skill_hints: '技法提示',
}

function getDimensionLabel(key: string): string {
  return DIMENSION_LABELS[key] || key
}

function formatFieldLabel(key: string): string {
  return FIELD_LABELS[key] || key.replace(/_cn$/, '').replace(/_/g, ' ')
}

function hasCnCounterpart(key: string, values: Record<string, any>): boolean {
  if (key.endsWith('_cn')) return false
  return (key + '_cn') in values && !!values[key + '_cn']
}

function hasVisibleFields(values: Record<string, any>): boolean {
  if (!values) return false
  return Object.keys(values).some(k => !k.startsWith('narrative_'))
}

function isPending(key: string): boolean {
  return props.pendingEdits.has(key)
}

function getNarrativeDisplay(key: string, dimension: DimensionField): string {
  if (props.pendingEdits.has(key)) {
    return props.pendingEdits.get(key)!
  }
  return (dimension.values as any)?.narrative_cn || ''
}

function startEdit(key: string, dimension: DimensionField) {
  editingKey.value = key
  editText.value = (dimension.values as any)?.narrative_cn || ''
  nextTick(() => {
    if (Array.isArray(dimTextareaRef.value)) {
      dimTextareaRef.value[0]?.focus()
    } else {
      dimTextareaRef.value?.focus()
    }
  })
}

function cancelEdit() {
  editingKey.value = null
  editText.value = ''
}

function saveEdit() {
  const key = editingKey.value
  if (!key) return
  const text = editText.value.trim()
  if (!text) {
    cancelEdit()
    return
  }
  editingKey.value = null
  emit('save', key, text)
}

defineExpose({ startEdit, cancelEdit })
</script>

<style scoped>
.dimensions-details {
  background: var(--color-background-soft);
  border-radius: 8px;
  padding: 1rem;
  border: 1px solid var(--color-border);
}

.dimensions-details summary {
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

.dirty-badge {
  display: inline-block;
  margin-left: 8px;
  padding: 2px 8px;
  background: rgba(245, 158, 11, 0.15);
  border: 1px solid rgba(245, 158, 11, 0.4);
  border-radius: 10px;
  font-size: 0.7rem;
  font-weight: 600;
  color: #f59e0b;
}

.pending-actions-bar {
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 10px 14px;
  margin-top: 10px;
  background: rgba(245, 158, 11, 0.06);
  border: 1px solid rgba(245, 158, 11, 0.2);
  border-radius: 8px;
}

.pending-hint {
  flex: 1;
  font-size: 0.8rem;
  color: #f59e0b;
}

.update-narrative-btn {
  padding: 6px 16px;
  background: rgba(16, 185, 129, 0.15);
  border: 1px solid rgba(16, 185, 129, 0.4);
  border-radius: 6px;
  color: #10b981;
  font-size: 0.8rem;
  font-weight: 600;
  cursor: pointer;
  transition: all 0.2s;
}

.update-narrative-btn:hover:not(:disabled) {
  background: rgba(16, 185, 129, 0.25);
}

.update-narrative-btn:disabled {
  opacity: 0.6;
  cursor: not-allowed;
}

.revert-all-btn {
  padding: 6px 12px;
  background: rgba(239, 68, 68, 0.1);
  border: 1px solid rgba(239, 68, 68, 0.3);
  border-radius: 6px;
  color: #ef4444;
  font-size: 0.8rem;
  cursor: pointer;
  transition: all 0.2s;
}

.revert-all-btn:hover:not(:disabled) {
  background: rgba(239, 68, 68, 0.2);
}

.revert-all-btn:disabled {
  opacity: 0.6;
  cursor: not-allowed;
}

.dimensions-content {
  margin-top: 1rem;
  display: flex;
  flex-direction: column;
  gap: 1rem;
}

.dimension-card {
  background: var(--color-background);
  border: 1px solid var(--color-border);
  border-radius: 6px;
  padding: 1rem;
}

.dimension-card.dirty {
  border-color: rgba(245, 158, 11, 0.4);
}

.dimension-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 0.5rem;
}

.dimension-card h4 {
  margin: 0;
  font-size: 1rem;
  display: flex;
  align-items: center;
  gap: 6px;
}

.dirty-dot {
  display: inline-block;
  width: 8px;
  height: 8px;
  border-radius: 50%;
  background: #f59e0b;
  flex-shrink: 0;
}

.dim-header-actions {
  display: flex;
  gap: 0.4rem;
  align-items: center;
}

.revert-btn {
  padding: 0.2rem 0.6rem;
  font-size: 0.75rem;
  background: rgba(239, 68, 68, 0.1);
  border: 1px solid rgba(239, 68, 68, 0.3);
  border-radius: 4px;
  color: #ef4444;
  cursor: pointer;
  transition: all 0.2s;
}

.revert-btn:hover {
  background: rgba(239, 68, 68, 0.2);
}

.edit-dimension-btn {
  padding: 0.25rem 0.75rem;
  background: var(--color-background-soft);
  border: 1px solid var(--color-border);
  border-radius: 4px;
  cursor: pointer;
  font-size: 0.75rem;
  transition: all 0.2s ease;
}

.edit-dimension-btn:hover:not(:disabled) {
  background: var(--color-background-mute);
}

.edit-dimension-btn:disabled {
  opacity: 0.6;
  cursor: not-allowed;
}

.dim-edit-actions {
  display: flex;
  gap: 0.4rem;
}

.save-btn, .cancel-btn {
  padding: 0.5rem 1rem;
  border-radius: 6px;
  cursor: pointer;
  font-size: 0.875rem;
  transition: all 0.2s ease;
  border: 1px solid var(--color-border);
}

.save-btn {
  background: rgba(16, 185, 129, 0.15);
  border-color: rgba(16, 185, 129, 0.4);
  color: #10b981;
}

.save-btn:hover:not(:disabled) {
  background: rgba(16, 185, 129, 0.25);
}

.cancel-btn {
  background: var(--color-background);
  color: inherit;
}

.cancel-btn:hover:not(:disabled) {
  background: var(--color-background-mute);
}

.save-btn:disabled, .cancel-btn:disabled {
  opacity: 0.6;
  cursor: not-allowed;
}

.save-btn.small, .cancel-btn.small {
  padding: 0.2rem 0.6rem;
  font-size: 0.75rem;
}

.dim-edit-area {
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.dim-narrative-textarea {
  width: 100%;
  min-height: 60px;
  padding: 8px;
  background: rgba(0, 0, 0, 0.3);
  border: 1px solid rgba(102, 126, 234, 0.4);
  border-radius: 4px;
  color: inherit;
  font-size: 0.875rem;
  line-height: 1.6;
  resize: vertical;
  font-family: inherit;
  outline: none;
}

.dim-narrative-textarea:focus {
  border-color: rgba(102, 126, 234, 0.7);
  box-shadow: 0 0 0 2px rgba(102, 126, 234, 0.15);
}

.edit-shortcut-hint {
  font-size: 11px;
  color: rgba(255, 255, 255, 0.3);
  text-align: right;
}

.dim-narrative {
  margin: 0;
  font-size: 0.9rem;
  line-height: 1.6;
  color: rgba(255, 255, 255, 0.8);
}

.dim-narrative-dirty {
  color: #f59e0b !important;
  font-style: italic;
}

.dim-fields {
  display: flex;
  flex-direction: column;
  gap: 4px;
  margin-top: 6px;
  padding-top: 6px;
  border-top: 1px solid rgba(255, 255, 255, 0.04);
}

.field-row {
  display: flex;
  align-items: baseline;
  gap: 8px;
  font-size: 0.8rem;
  line-height: 1.5;
}

.field-label {
  flex-shrink: 0;
  color: rgba(255, 255, 255, 0.4);
  min-width: 60px;
}

.field-value {
  color: rgba(255, 255, 255, 0.75);
  word-break: break-word;
}

.field-tags {
  display: flex;
  flex-wrap: wrap;
  gap: 4px;
}

.field-tag {
  display: inline-block;
  padding: 1px 7px;
  background: rgba(102, 126, 234, 0.08);
  border: 1px solid rgba(102, 126, 234, 0.15);
  border-radius: 3px;
  font-size: 0.75rem;
  color: rgba(255, 255, 255, 0.7);
}

.dim-json {
  background: var(--color-background-soft);
  padding: 0.75rem;
  border-radius: 4px;
  font-size: 0.8rem;
  line-height: 1.5;
  overflow-x: auto;
  margin: 0;
  white-space: pre-wrap;
  word-break: break-word;
}
</style>
