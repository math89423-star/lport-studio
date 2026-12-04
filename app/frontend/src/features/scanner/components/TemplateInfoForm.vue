<!-- frontend/src/features/scanner/components/TemplateInfoForm.vue -->

<script setup lang="ts">
import { computed, watch } from 'vue'
import {
  ENGINE_SCOPE_OPTIONS, MEDIA_TYPE_OPTIONS, TASK_TYPE_OPTIONS, MODEL_FAMILY_OPTIONS,
  type EngineScope, type MediaType, type TaskType, type ModelFamily
} from '@/features/templates/types'

interface Props {
  templateName: string
  templateTags: string | string[]
  templateDescription: string
  engineScope: EngineScope
  mediaType: MediaType
  taskType: TaskType
  modelFamily: ModelFamily
  lockEngineScope?: boolean
}

const props = defineProps<Props>()

const emit = defineEmits<{
  'update:templateName': [value: string]
  'update:templateTags': [value: string[]]
  'update:templateDescription': [value: string]
  'update:engineScope': [value: EngineScope]
  'update:mediaType': [value: MediaType]
  'update:taskType': [value: TaskType]
  'update:modelFamily': [value: ModelFamily]
}>()

const name = computed({
  get: () => props.templateName,
  set: (value) => emit('update:templateName', value)
})

const tags = computed({
  get: () => {
    if (Array.isArray(props.templateTags)) {
      return props.templateTags.join(' ')
    }
    return props.templateTags || ''
  },
  set: (value) => {
    const tagsArray = value.split(' ').filter(t => t.trim())
    emit('update:templateTags', tagsArray)
  }
})

const description = computed({
  get: () => props.templateDescription,
  set: (value) => emit('update:templateDescription', value)
})

const engineScope = computed({
  get: () => props.engineScope,
  set: (value) => emit('update:engineScope', value)
})

const mediaType = computed({
  get: () => props.mediaType,
  set: (value) => emit('update:mediaType', value)
})

const taskType = computed({
  get: () => props.taskType,
  set: (value) => emit('update:taskType', value)
})

const taskTypeOptions = computed(() => TASK_TYPE_OPTIONS[props.mediaType] || [])

const modelFamily = computed({
  get: () => props.modelFamily,
  set: (value) => emit('update:modelFamily', value)
})

watch(() => props.mediaType, (mt) => {
  const opts = TASK_TYPE_OPTIONS[mt] || []
  if (!opts.find(o => o.value === props.taskType)) {
    emit('update:taskType', opts[0]?.value || 'custom' as TaskType)
  }
})
</script>

<template>
  <div class="template-info-section">
    <div class="info-field">
      <label>模板名称 *</label>
      <input
        type="text"
        v-model="name"
        placeholder="输入模板名称"
        class="field-input"
      />
    </div>

    <!-- 三级分组选择 -->
    <div class="info-field">
      <label>分组</label>
      <div class="group-row">
        <select v-model="engineScope" class="field-select" :disabled="props.lockEngineScope">
          <option v-for="opt in ENGINE_SCOPE_OPTIONS" :key="opt.value" :value="opt.value">{{ opt.icon }} {{ opt.label }}</option>
        </select>
        <select v-model="mediaType" class="field-select">
          <option v-for="opt in MEDIA_TYPE_OPTIONS" :key="opt.value" :value="opt.value">{{ opt.icon }} {{ opt.label }}</option>
        </select>
        <select v-model="taskType" class="field-select">
          <option v-for="opt in taskTypeOptions" :key="opt.value" :value="opt.value">{{ opt.label }}</option>
        </select>
      </div>
    </div>

    <div v-if="!props.lockEngineScope" class="info-field">
      <label>模型族</label>
      <select v-model="modelFamily" class="field-select">
        <option v-for="opt in MODEL_FAMILY_OPTIONS" :key="opt.value" :value="opt.value">{{ opt.label }}</option>
      </select>
      <p class="field-hint">指定模板适用的模型族，用于分类和 AI 辅助提示词生成</p>
    </div>

    <div class="info-field">
      <label>标签</label>
      <input
        type="text"
        v-model="tags"
        placeholder="空格分隔，如：人像 写实"
        class="field-input"
      />
    </div>
    <div class="info-field">
      <label>描述</label>
      <textarea
        v-model="description"
        placeholder="简要描述模板用途"
        class="field-textarea"
        rows="2"
      ></textarea>
    </div>
  </div>
</template>

<style scoped>
.template-info-section {
  padding: 14px 18px;
  flex-shrink: 0;
}

.template-info-section :deep(.info-field:first-child) {
  margin-top: 0;
}

.info-field {
  margin-bottom: 10px;
}

.info-field:last-child {
  margin-bottom: 0;
}

.info-field label {
  display: block;
  margin-bottom: 4px;
  font-size: 11px;
  color: var(--color-text-body);
  font-weight: 500;
}

.field-input {
  width: 100%;
  padding: 8px;
  background: var(--color-surface-input);
  border: 1px solid var(--color-border-input);
  border-radius: 4px;
  color: var(--color-text-heading);
  font-size: 13px;
  transition: all 0.2s;
}

.field-input:focus {
  outline: none;
  border-color: var(--color-border-focus);
  background: var(--color-surface-input-hover);
  box-shadow: 0 0 0 3px var(--color-interact-focus-ring);
}

.field-textarea {
  width: 100%;
  padding: 8px;
  background: var(--color-surface-input);
  border: 1px solid var(--color-border-input);
  border-radius: 6px;
  color: var(--color-text-heading);
  font-size: 13px;
  resize: vertical;
  transition: all 0.2s;
  font-family: inherit;
}

.field-textarea:focus {
  outline: none;
  border-color: var(--color-border-focus);
  background: var(--color-surface-input-hover);
  box-shadow: 0 0 0 3px var(--color-interact-focus-ring);
}

.field-hint {
  margin-top: 3px;
  font-size: 10px;
  color: var(--color-text-muted);
}

.group-row {
  display: flex;
  gap: 6px;
  padding: 3px;
  background: var(--color-surface-card-alt);
  border-radius: 8px;
  border: 1px solid var(--color-border-card);
}

.group-row:focus-within {
  border-color: var(--color-border-focus);
  box-shadow: 0 0 0 3px var(--color-interact-focus-ring);
}

.field-select {
  flex: 1;
  padding: 7px 8px;
  background: var(--color-surface-input);
  border: 1px solid var(--color-border-input);
  border-radius: 6px;
  color: var(--color-text-heading);
  font-size: 12px;
  transition: all 0.2s;
}

.field-select:focus {
  outline: none;
  border-color: var(--color-border-focus);
  box-shadow: 0 0 0 2px var(--color-interact-focus-ring);
}
</style>
