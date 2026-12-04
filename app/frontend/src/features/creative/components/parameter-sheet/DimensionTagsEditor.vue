<script setup lang="ts">
import { computed } from 'vue'
import DimensionTagCard from '../DimensionTagCard.vue'
import type { SegmentedTags } from '@/core/api/plan'

interface Props {
  segmentedTags: SegmentedTags | null
}

interface Emits {
  (e: 'update-tags', dimKey: string, tags: string[]): void
  (e: 'rewrite-dimension', dimKey: string): void
  (e: 'remove-tag', dimKey: string, index: number): void
}

const props = defineProps<Props>()
const emit = defineEmits<Emits>()

const DIMENSION_LABELS: Record<string, string> = {
  quality_stack: '质量栈',
  lora_triggers: 'LoRA 触发词',
  artist_chain: '画师串',
  entity_count: '人物数量',
  character: '角色',
  outfit: '服装',
  pose: '姿势',
  composition: '构图',
  scene: '场景',
  lighting: '光影',
  style: '风格',
}

const hasDimensions = computed(() => {
  return props.segmentedTags && props.segmentedTags.dimensions && props.segmentedTags.dimension_order
})

function handleUpdateTags(dimKey: string, tags: string[]) {
  emit('update-tags', dimKey, tags)
}

function handleRewriteDimension(dimKey: string) {
  emit('rewrite-dimension', dimKey)
}

function handleRemoveTag(dimKey: string, index: number) {
  emit('remove-tag', dimKey, index)
}
</script>

<template>
  <div v-if="hasDimensions" class="dimension-tags-editor">
    <h3>八维度 Tags（可编辑）</h3>
    <div class="dimension-cards-grid">
      <DimensionTagCard
        v-for="dimKey in segmentedTags!.dimension_order"
        :key="dimKey"
        :dim-key="dimKey"
        :dim-label="DIMENSION_LABELS[dimKey] || dimKey"
        :dimension="segmentedTags!.dimensions[dimKey]"
        @update-tags="(tags) => handleUpdateTags(dimKey, tags)"
        @request-rewrite="handleRewriteDimension(dimKey)"
        @remove-tag="(index) => handleRemoveTag(dimKey, index)"
      />
    </div>
  </div>
</template>

<style scoped>
.dimension-tags-editor {
  margin-top: 20px;
  padding-top: 20px;
  border-top: 1px solid var(--color-border-subtle);
}

.dimension-tags-editor h3 {
  margin: 0 0 12px;
  font-size: 13px;
  font-weight: 600;
  color: var(--color-text-tertiary);
  text-transform: uppercase;
  letter-spacing: 0.05em;
}

.dimension-cards-grid {
  display: grid;
  grid-template-columns: 1fr;
  gap: 12px;
}
</style>
