<script setup lang="ts">
import { computed } from 'vue'
import type { CreateIntentResponse, StructuredIntent } from '@/core/api/copilot'

interface Props {
  intentData: CreateIntentResponse | null
  selectedIndex: number | null
}

interface Emits {
  (e: 'select', index: number): void
  (e: 'delete-variant', index: number): void
  (e: 'clear-variants'): void
}

const props = defineProps<Props>()
const emit = defineEmits<Emits>()

const variants = computed(() => {
  if (!props.intentData) return []
  const data = props.intentData.data as { variants: StructuredIntent[] } | { type: string }
  return 'variants' in data ? data.variants : []
})

function getVariantDescription(variant: StructuredIntent): string {
  if (variant.panoramic_narrative_cn) {
    const narrative = variant.panoramic_narrative_cn
    return narrative.length > 120 ? narrative.slice(0, 120) + '...' : narrative
  }

  const dims = variant.dimensions
  const parts: string[] = []

  if (dims.scene?.values) {
    const scene = dims.scene.values as any
    if (scene.background_cn) parts.push(scene.background_cn)
    if (scene.atmosphere_cn) parts.push(scene.atmosphere_cn)
  }

  if (dims.lighting?.values) {
    const lighting = dims.lighting.values as any
    if (lighting.time_cn) parts.push(lighting.time_cn)
    if (lighting.mood_cn) parts.push(lighting.mood_cn)
  }

  return parts.length > 0 ? parts.join('，') : '暂无描述'
}

function handleSelect(index: number) {
  emit('select', index)
}

function handleDelete(index: number, event: Event) {
  event.stopPropagation()
  if (variants.value.length <= 1) return
  emit('delete-variant', index)
}

function handleClearAll() {
  emit('clear-variants')
}
</script>

<template>
  <div class="variant-selector">
    <div class="selector-header">
      <h3 class="step-title">选择一个创意方案</h3>
      <button
        v-if="variants.length > 1"
        class="clear-all-btn"
        @click="handleClearAll"
      >
        清空全部
      </button>
    </div>
    <div class="variant-grid">
      <div
        v-for="(variant, index) in variants"
        :key="index"
        class="variant-card"
        :class="{ selected: selectedIndex === index }"
        @click="handleSelect(index)"
      >
        <div class="variant-header">
          <div class="variant-info">
            <span class="variant-number">方案 {{ index + 1 }}</span>
            <span v-if="variant.variant_name" class="variant-name">{{ variant.variant_name }}</span>
          </div>
          <button
            v-if="variants.length > 1"
            class="delete-variant-btn"
            title="删除此方案"
            @click="handleDelete(index, $event)"
          >
            &times;
          </button>
        </div>
        <div class="variant-description">
          {{ getVariantDescription(variant) }}
        </div>
      </div>
    </div>
  </div>
</template>

<style scoped>
.variant-selector {
  padding: 24px;
}

.selector-header {
  display: flex;
  justify-content: center;
  align-items: center;
  position: relative;
  margin-bottom: 24px;
}

.step-title {
  font-size: 20px;
  font-weight: 600;
  text-align: center;
  color: rgba(255, 255, 255, 0.9);
  margin: 0;
}

.clear-all-btn {
  position: absolute;
  right: 0;
  padding: 6px 14px;
  font-size: 12px;
  background: rgba(239, 68, 68, 0.1);
  border: 1px solid rgba(239, 68, 68, 0.3);
  border-radius: 6px;
  color: #ef4444;
  cursor: pointer;
  transition: all 0.2s;
}

.clear-all-btn:hover {
  background: rgba(239, 68, 68, 0.2);
  border-color: rgba(239, 68, 68, 0.5);
}

.variant-grid {
  display: grid;
  grid-template-columns: repeat(2, 1fr);
  gap: 16px;
}

.variant-card {
  padding: 20px;
  border: 2px solid rgba(255, 255, 255, 0.1);
  border-radius: 12px;
  cursor: pointer;
  transition: all 0.3s;
  background: rgba(255, 255, 255, 0.02);
}

.variant-card:hover {
  border-color: #667eea;
  box-shadow: 0 4px 12px rgba(102, 126, 234, 0.15);
  transform: translateY(-2px);
}

.variant-card.selected {
  border-color: #667eea;
  background: rgba(102, 126, 234, 0.1);
}

.variant-header {
  margin-bottom: 12px;
  display: flex;
  align-items: center;
  justify-content: space-between;
}

.variant-info {
  display: flex;
  align-items: center;
  gap: 8px;
}

.delete-variant-btn {
  width: 24px;
  height: 24px;
  display: flex;
  align-items: center;
  justify-content: center;
  background: transparent;
  border: 1px solid transparent;
  border-radius: 4px;
  color: rgba(255, 255, 255, 0.3);
  font-size: 16px;
  cursor: pointer;
  transition: all 0.2s;
  opacity: 0;
}

.variant-card:hover .delete-variant-btn {
  opacity: 1;
}

.delete-variant-btn:hover {
  background: rgba(239, 68, 68, 0.15);
  border-color: rgba(239, 68, 68, 0.3);
  color: #ef4444;
}

.variant-number {
  font-weight: 600;
  color: #667eea;
  font-size: 14px;
}

.variant-name {
  font-size: 15px;
  font-weight: 500;
  color: rgba(255, 255, 255, 0.8);
}

.variant-description {
  font-size: 14px;
  color: rgba(255, 255, 255, 0.6);
  line-height: 1.6;
}
</style>
