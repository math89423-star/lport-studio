<script setup lang="ts">
import { ref, computed } from 'vue'
import { Loader, Lightbulb } from 'lucide-vue-next'
import type { CloudParam } from '@/core/api/copilot'

interface Props {
  cloudParams: Record<string, CloudParam> | null
  cloudSuggestions?: any | null
  cloudSuggestionsLoading?: boolean
  cloudSuggestionsError?: string | null
}

interface Emits {
  (e: 'confirm', params: Record<string, any>): void
  (e: 'prev'): void
}

const props = defineProps<Props>()
const emit = defineEmits<Emits>()

// 本地编辑状态
const editedValues = ref<Record<string, any>>({})

if (props.cloudParams) {
  Object.entries(props.cloudParams).forEach(([key, param]) => {
    editedValues.value[key] = param.value
  })
}

// 动态分组：先图像字段，再文本/核心，再枚举/高级
const IMAGE_TYPES = new Set(['image', 'image_array'])
const CORE_KEYS = new Set(['prompt', 'size', 'quality', 'n'])

const paramGroups = computed(() => {
  if (!props.cloudParams) return { images: [], core: [], advanced: [] }

  const images: string[] = []
  const core: string[] = []
  const advanced: string[] = []

  for (const [key, param] of Object.entries(props.cloudParams)) {
    if (IMAGE_TYPES.has(param.type)) {
      images.push(key)
    } else if (CORE_KEYS.has(key)) {
      core.push(key)
    } else {
      advanced.push(key)
    }
  }
  return { images, core, advanced }
})

function handleConfirm() {
  emit('confirm', editedValues.value)
}

function getParam(key: string): CloudParam | undefined {
  return props.cloudParams?.[key]
}

function imageUrl(v: any): string {
  if (!v) return ''
  if (typeof v === 'string') return v
  return v.url || ''
}

function imageArrayValue(v: any): Array<{ url: string; role?: string }> {
  return Array.isArray(v) ? v : []
}
</script>

<template>
  <div class="cloud-param-editor">
    <h3 class="step-title">云端图像参数配置</h3>

    <div v-if="cloudSuggestionsLoading" class="suggestions-hint loading">
      <span class="hint-icon"><Loader :size="16" class="spin" /></span> AI 参数建议加载中...
    </div>
    <div v-else-if="cloudSuggestions?.suggestions?.length" class="suggestions-hint">
      <span class="hint-icon"><Lightbulb :size="16" /></span>
      <span>{{ cloudSuggestions.overall_summary_cn }}</span>
    </div>

    <div v-if="!cloudParams" class="empty-state">
      <div class="empty-text">暂无参数数据</div>
    </div>

    <div v-else class="param-form">
      <!-- 图像字段（底图/蒙版/参考图） -->
      <div v-if="paramGroups.images.length > 0" class="param-group">
        <div class="group-title">图像素材</div>
        <div class="param-list">
          <div v-for="key in paramGroups.images" :key="key" class="param-item">
            <label class="param-label">
              {{ getParam(key)?.label_cn || getParam(key)?.label || key }}
              <span v-if="getParam(key)?.required" class="required-mark">*</span>
            </label>

            <!-- 单图 -->
            <div v-if="getParam(key)?.type === 'image'" class="image-slot">
              <div v-if="imageUrl(editedValues[key])" class="image-preview">
                <img :src="imageUrl(editedValues[key])" :alt="key" />
              </div>
              <div v-else class="image-placeholder">尚未设置</div>
            </div>

            <!-- 多图（参考图数组） -->
            <div v-else class="image-array">
              <div
                v-for="(img, idx) in imageArrayValue(editedValues[key])"
                :key="idx"
                class="image-array-item"
                :title="(img as any)?.vlm_description || img.role || ''"
              >
                <img :src="img.url" :alt="img.role || `ref-${idx}`" />
                <span v-if="img.role" class="image-array-role">{{ img.role }}</span>
              </div>
              <div v-if="imageArrayValue(editedValues[key]).length === 0" class="image-placeholder">
                无参考图
              </div>
            </div>
          </div>
        </div>
      </div>

      <!-- 核心参数 -->
      <div v-if="paramGroups.core.length > 0" class="param-group">
        <div class="group-title">核心参数</div>
        <div class="param-list">
          <div v-for="key in paramGroups.core" :key="key" class="param-item">
            <label class="param-label">
              {{ getParam(key)?.label_cn || getParam(key)?.label || key }}
              <span v-if="getParam(key)?.required" class="required-mark">*</span>
            </label>

            <textarea
              v-if="getParam(key)?.type === 'textarea'"
              v-model="editedValues[key]"
              class="param-input textarea"
              rows="8"
              :placeholder="`请输入${getParam(key)?.label_cn || key}`"
            ></textarea>

            <select
              v-else-if="getParam(key)?.type === 'select'"
              v-model="editedValues[key]"
              class="param-input select"
            >
              <option v-for="opt in getParam(key)?.options || []" :key="opt" :value="opt">
                {{ opt }}
              </option>
            </select>

            <input
              v-else-if="getParam(key)?.type === 'number'"
              v-model.number="editedValues[key]"
              type="number"
              class="param-input number"
              :min="getParam(key)?.min"
              :max="getParam(key)?.max"
            />

            <input
              v-else
              v-model="editedValues[key]"
              type="text"
              class="param-input text"
              :placeholder="`请输入${getParam(key)?.label_cn || key}`"
            />
          </div>
        </div>
      </div>

      <!-- 高级参数（format 等） -->
      <div v-if="paramGroups.advanced.length > 0" class="param-group">
        <div class="group-title">高级参数</div>
        <div class="param-list">
          <div v-for="key in paramGroups.advanced" :key="key" class="param-item">
            <label class="param-label">{{ getParam(key)?.label_cn || key }}</label>

            <select
              v-if="getParam(key)?.type === 'select'"
              v-model="editedValues[key]"
              class="param-input select"
            >
              <option v-for="opt in getParam(key)?.options || []" :key="opt" :value="opt">
                {{ opt }}
              </option>
            </select>

            <input
              v-else
              v-model="editedValues[key]"
              type="text"
              class="param-input text"
            />
          </div>
        </div>
      </div>
    </div>

    <div class="step-actions">
      <button class="btn-secondary" @click="emit('prev')">上一步</button>
      <button class="btn-primary" @click="handleConfirm">确认生成</button>
    </div>
  </div>
</template>

<style scoped>
.cloud-param-editor {
  padding: 24px;
  display: flex;
  flex-direction: column;
  gap: 24px;
}

.suggestions-hint {
  padding: 10px 14px;
  background: rgba(102, 126, 234, 0.08);
  border: 1px solid rgba(102, 126, 234, 0.2);
  border-radius: 8px;
  font-size: 13px;
  color: rgba(255, 255, 255, 0.7);
  display: flex;
  align-items: center;
  gap: 8px;
}

.suggestions-hint.loading {
  opacity: 0.6;
}

.hint-icon {
  font-size: 16px;
}

.step-title {
  font-size: 20px;
  font-weight: 600;
  text-align: center;
  color: rgba(255, 255, 255, 0.9);
  margin: 0;
}

.empty-state {
  padding: 48px;
  text-align: center;
}

.empty-text {
  color: rgba(255, 255, 255, 0.5);
  font-size: 14px;
}

.param-form {
  display: flex;
  flex-direction: column;
  gap: 24px;
}

.param-group {
  background: rgba(255, 255, 255, 0.02);
  border: 1px solid rgba(255, 255, 255, 0.1);
  border-radius: 12px;
  padding: 20px;
}

.group-title {
  font-size: 16px;
  font-weight: 600;
  color: rgba(255, 255, 255, 0.9);
  margin-bottom: 16px;
}

.param-list {
  display: flex;
  flex-direction: column;
  gap: 16px;
}

.param-item {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.param-label {
  font-size: 14px;
  font-weight: 500;
  color: rgba(255, 255, 255, 0.8);
}

.required-mark {
  color: #f56565;
  margin-left: 4px;
}

.param-input {
  padding: 10px 12px;
  background: rgba(0, 0, 0, 0.3);
  border: 1px solid rgba(255, 255, 255, 0.2);
  border-radius: 8px;
  color: rgba(255, 255, 255, 0.9);
  font-size: 14px;
  transition: all 0.3s;
}

.param-input:focus {
  outline: none;
  border-color: #667eea;
  box-shadow: 0 0 0 3px rgba(102, 126, 234, 0.1);
}

.param-input.textarea {
  resize: vertical;
  min-height: 120px;
  max-width: 100%;
  font-family: inherit;
  line-height: 1.5;
}

.param-input.select {
  cursor: pointer;
}

.param-input.number {
  width: 150px;
}

.image-slot {
  display: flex;
}

.image-preview {
  width: 100%;
  max-width: 320px;
  aspect-ratio: 1 / 1;
  border-radius: 8px;
  overflow: hidden;
  background: rgba(0, 0, 0, 0.4);
  border: 1px solid rgba(255, 255, 255, 0.12);
}

.image-preview img {
  width: 100%;
  height: 100%;
  object-fit: contain;
}

.image-placeholder {
  padding: 20px;
  background: rgba(255, 255, 255, 0.03);
  border: 1px dashed rgba(255, 255, 255, 0.15);
  border-radius: 8px;
  color: rgba(255, 255, 255, 0.45);
  font-size: 13px;
  text-align: center;
}

.image-array {
  display: flex;
  gap: 8px;
  flex-wrap: wrap;
}

.image-array-item {
  position: relative;
  width: 80px;
  height: 80px;
  border-radius: 6px;
  overflow: hidden;
  background: rgba(0, 0, 0, 0.3);
  border: 1px solid rgba(255, 255, 255, 0.08);
}

.image-array-item img {
  width: 100%;
  height: 100%;
  object-fit: cover;
}

.image-array-role {
  position: absolute;
  bottom: 0;
  left: 0;
  right: 0;
  font-size: 10px;
  padding: 2px 4px;
  background: rgba(0, 0, 0, 0.7);
  color: rgba(255, 255, 255, 0.9);
  text-align: center;
  text-transform: capitalize;
}

.step-actions {
  display: flex;
  justify-content: center;
  gap: 16px;
  margin-top: 8px;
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

.btn-primary:hover {
  background: #5568d3;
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
