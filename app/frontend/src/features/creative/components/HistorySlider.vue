<!-- frontend/src/features/creative/components/HistorySlider.vue -->

<script setup lang="ts">
import { ref } from 'vue'
import type { GenerationResult } from '../types'

interface Props {
    images: GenerationResult[]
}

interface Emits {
    (e: 'select', images: [GenerationResult, GenerationResult]): void
}

const props = defineProps<Props>()
const emit = defineEmits<Emits>()

const selectedIndices = ref<number[]>([])

// 选择图片
function toggleSelect(index: number) {
    const idx = selectedIndices.value.indexOf(index)

    if (idx > -1) {
        selectedIndices.value.splice(idx, 1)
    } else {
        if (selectedIndices.value.length >= 2) {
            selectedIndices.value.shift()
        }
        selectedIndices.value.push(index)
    }

    // 如果选中了两张，触发对比
    if (selectedIndices.value.length === 2) {
        const [idx1, idx2] = selectedIndices.value
        emit('select', [props.images[idx1], props.images[idx2]])
    }
}

// 是否选中
function isSelected(index: number): boolean {
    return selectedIndices.value.includes(index)
}
</script>

<template>
    <div class="history-slider">
        <div class="slider-header">
            <span class="header-text">最近生成</span>
            <span v-if="selectedIndices.length > 0" class="header-hint">
                已选 {{ selectedIndices.length }}/2 (选择两张进行对比)
            </span>
        </div>

        <div class="slider-content">
            <div v-for="(image, index) in images" :key="image.id"
                :class="['history-item', { selected: isSelected(index) }]" @click="toggleSelect(index)">
                <img :src="image.image" alt="History" class="history-thumbnail" />
                <div v-if="isSelected(index)" class="selected-badge">
                    {{ selectedIndices.indexOf(index) + 1 }}
                </div>
            </div>
        </div>
    </div>
</template>

<style scoped>
.history-slider {
    position: absolute;
    bottom: 0;
    left: 0;
    right: 0;
    background: linear-gradient(to top, rgba(0, 0, 0, 0.9), transparent);
    padding: 20px;
    display: flex;
    flex-direction: column;
    gap: 12px;
}

.slider-header {
    display: flex;
    align-items: center;
    justify-content: space-between;
    padding: 0 8px;
}

.header-text {
    font-size: 14px;
    font-weight: 600;
    color: #fff;
}

.header-hint {
    font-size: 12px;
    color: var(--primary-color, var(--color-brand-primary));
}

.slider-content {
    display: flex;
    gap: 12px;
    overflow-x: auto;
    padding: 4px;
}

.slider-content::-webkit-scrollbar {
    height: 6px;
}

.slider-content::-webkit-scrollbar-track {
    background: rgba(255, 255, 255, 0.05);
    border-radius: 3px;
}

.slider-content::-webkit-scrollbar-thumb {
    background: rgba(255, 255, 255, 0.2);
    border-radius: 3px;
}

.history-item {
    position: relative;
    flex-shrink: 0;
    width: 120px;
    height: 120px;
    border-radius: 8px;
    overflow: hidden;
    cursor: pointer;
    border: 2px solid transparent;
    transition: all 0.2s;
}

.history-item:hover {
    border-color: rgba(255, 255, 255, 0.3);
    transform: translateY(-4px);
}

.history-item.selected {
    border-color: var(--primary-color, var(--color-brand-primary));
    box-shadow: var(--shadow-glow-primary);
}

.history-thumbnail {
    width: 100%;
    height: 100%;
    object-fit: cover;
}

.selected-badge {
    position: absolute;
    top: 8px;
    right: 8px;
    width: 24px;
    height: 24px;
    background: var(--primary-color, var(--color-brand-primary));
    color: #000;
    border-radius: 50%;
    display: flex;
    align-items: center;
    justify-content: center;
    font-size: 12px;
    font-weight: 700;
}
</style>