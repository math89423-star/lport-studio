<template>
  <div class="palette-filter-bar">
    <!-- 数据类型多选 -->
    <div class="filter-group">
      <span class="filter-label">数据类型</span>
      <div class="filter-chips">
        <div
          v-for="type in dataTypeOptions"
          :key="type.value"
          class="filter-chip"
          :class="{ active: selectedDataTypes.includes(type.value) }"
          @click="toggleDataType(type.value)"
        >
          <span class="type-dot" :style="{ backgroundColor: type.color }" />
          <span class="chip-label">{{ type.label }}</span>
        </div>
      </div>
    </div>

    <!-- 来源单选（仅参数单分区） -->
    <div class="filter-group">
      <span class="filter-label">来源</span>
      <div class="filter-chips">
        <div
          v-for="source in sourceOptions"
          :key="source.value"
          class="filter-chip"
          :class="{ active: selectedSource === source.value, disabled: !hasParamSchemaNodes }"
          :title="!hasParamSchemaNodes ? '无可用参数单节点' : ''"
          @click="hasParamSchemaNodes && (selectedSource = source.value)"
        >
          <span class="chip-label">{{ source.label }}</span>
        </div>
      </div>
    </div>

    <!-- Provider 下拉（仅云端参数单） -->
    <div v-if="selectedSource === 'cloud' && hasCloudNodes" class="filter-group">
      <span class="filter-label">Provider</span>
      <n-select
        v-model:value="selectedProvider"
        :options="providerOptions"
        placeholder="全部"
        clearable
        size="small"
        style="width: 160px"
      />
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import { NSelect } from 'naive-ui'
import { TYPE_COLORS } from '../../datatypes.generated'
import { CLOUD_PROVIDER_META } from '../../constants/paletteTaxonomy'

interface Props {
  selectedDataTypes: string[]
  selectedSource: 'all' | 'local' | 'cloud'
  selectedProvider: string | null
  availableProviders: string[]
  hasParamSchemaNodes: boolean
  hasCloudNodes: boolean
}

interface Emits {
  (e: 'update:selectedDataTypes', value: string[]): void
  (e: 'update:selectedSource', value: 'all' | 'local' | 'cloud'): void
  (e: 'update:selectedProvider', value: string | null): void
}

const props = defineProps<Props>()
const emit = defineEmits<Emits>()

const selectedDataTypes = computed({
  get: () => props.selectedDataTypes,
  set: (val) => emit('update:selectedDataTypes', val),
})

const selectedSource = computed({
  get: () => props.selectedSource,
  set: (val) => emit('update:selectedSource', val),
})

const selectedProvider = computed({
  get: () => props.selectedProvider,
  set: (val) => emit('update:selectedProvider', val),
})

const dataTypeOptions = [
  { value: 'text', label: '文本', color: TYPE_COLORS['text'] },
  { value: 'image', label: '图像', color: TYPE_COLORS['image'] },
  { value: 'number', label: '数字', color: TYPE_COLORS['number'] },
  { value: 'file', label: '文件', color: TYPE_COLORS['file'] },
  { value: 'json', label: 'JSON', color: TYPE_COLORS['json'] },
  { value: 'video', label: '视频', color: TYPE_COLORS['video'] },
  { value: 'audio', label: '音频', color: TYPE_COLORS['audio'] },
  { value: 'instance', label: '实例', color: TYPE_COLORS['instance'] },
]

const sourceOptions = [
  { value: 'all' as const, label: '全部' },
  { value: 'local' as const, label: '本地' },
  { value: 'cloud' as const, label: '云端' },
]

const providerOptions = computed(() => {
  return props.availableProviders.map(provider => {
    const meta = CLOUD_PROVIDER_META[provider]
    return {
      label: meta?.name || provider,
      value: provider,
    }
  })
})

const toggleDataType = (type: string) => {
  const current = [...selectedDataTypes.value]
  const index = current.indexOf(type)
  if (index > -1) {
    current.splice(index, 1)
  } else {
    current.push(type)
  }
  selectedDataTypes.value = current
}
</script>

<style scoped>
.palette-filter-bar {
  display: flex;
  flex-direction: column;
  gap: var(--spacing-3);
  padding: var(--spacing-3);
  background: var(--color-surface-muted);
  border-radius: var(--radius-md);
  margin-bottom: var(--spacing-3);
  border: 1px solid var(--color-border-subtle);
}

.filter-group {
  display: flex;
  flex-direction: column;
  gap: var(--spacing-2);
}

.filter-label {
  font-size: var(--font-size-xs);
  font-weight: var(--font-weight-semibold);
  color: var(--color-text-quaternary);
  text-transform: uppercase;
  letter-spacing: var(--letter-spacing-wide);
}

.filter-chips {
  display: flex;
  flex-wrap: wrap;
  gap: var(--spacing-2);
}

.filter-chip {
  display: flex;
  align-items: center;
  gap: var(--spacing-1);
  padding: var(--spacing-1) var(--spacing-3);
  border-radius: var(--radius-full);
  border: 1px solid var(--color-border-default);
  background: var(--color-bg-input);
  cursor: pointer;
  transition: all var(--transition-fast);
  user-select: none;
  font-size: var(--font-size-xs);
}

.filter-chip:hover:not(.disabled) {
  border-color: var(--color-primary-500);
  background: var(--color-brand-primary-soft);
}

.filter-chip.active {
  background: var(--color-primary-500);
  border-color: var(--color-primary-500);
  color: var(--color-text-on-brand);
  font-weight: var(--font-weight-semibold);
}

.filter-chip.disabled {
  opacity: 0.4;
  cursor: not-allowed;
}

.type-dot {
  width: 6px;
  height: 6px;
  border-radius: 50%;
  flex-shrink: 0;
}

.chip-label {
  font-size: var(--font-size-xs);
  color: var(--color-text-tertiary);
}

.filter-chip.active .chip-label {
  color: var(--color-text-primary);
}
</style>
