<!-- frontend/src/features/creative/components/CanvasBoard.vue -->

<script setup lang="ts">
import { ref, computed } from 'vue'
import type { GenerationResult } from '../types'
import { Palette, Save, Maximize, Minimize, X } from 'lucide-vue-next'

interface Props {
    image?: string | null
    loading?: boolean
    progress?: number
}

interface Emits {
    (e: 'compare', images: [GenerationResult, GenerationResult]): void
}

const props = defineProps<Props>()
const emit = defineEmits<Emits>()

const fullscreen = ref(false)

// 切换全屏
function toggleFullscreen() {
    fullscreen.value = !fullscreen.value
}

// 下载图片
function downloadImage() {
    if (!props.image) return

    const link = document.createElement('a')
    link.href = props.image
    link.download = `generated-${Date.now()}.png`
    link.click()
}

// 监听全屏事件
window.addEventListener('toggle-fullscreen', toggleFullscreen)
</script>

<template>
    <div :class="['canvas-board', { fullscreen }]">
        <!-- 加载状态 -->
        <div v-if="loading" class="loading-state">
            <div class="loading-spinner"></div>
            <div class="loading-text">正在生成中...</div>
            <div v-if="progress" class="progress-bar">
                <div class="progress-fill" :style="{ width: `${progress}%` }"></div>
            </div>
            <div v-if="progress" class="progress-text">{{ Math.round(progress) }}%</div>
        </div>

        <!-- 空状态 -->
        <div v-else-if="!image" class="empty-state">
            <div class="empty-overlay">
                <component :is="Palette" class="empty-icon" :size="64" />
                <div class="empty-text">在左侧填写参数，点击生成按钮开始创作</div>
                <div class="empty-hint">或按 Ctrl+Enter 快速生成</div>
            </div>
        </div>

        <!-- 图像显示 -->
        <div v-else class="image-container">
            <img :src="image" alt="Generated" class="generated-image" />

            <!-- 工具栏 -->
            <div class="toolbar">
                <button class="tool-btn" title="下载图片" @click="downloadImage">
                    <component :is="Save" :size="20" />
                </button>
                <button class="tool-btn" title="全屏查看 (Space)" @click="toggleFullscreen">
                    <component :is="fullscreen ? Minimize : Maximize" :size="20" />
                </button>
            </div>

            <!-- 全屏关闭按钮 -->
            <button v-if="fullscreen" class="fullscreen-close" @click="toggleFullscreen">
                <X :size="24" />
            </button>
        </div>

        <!-- 插槽：历史滑块 -->
        <slot></slot>
    </div>
</template>

<style scoped>
.canvas-board {
    position: relative;
    flex: 1;
    display: flex;
    flex-direction: column;
    background: var(--color-bg-canvas);
    overflow: hidden;
}

.canvas-board.fullscreen {
    position: fixed;
    top: 0;
    left: 0;
    right: 0;
    bottom: 0;
    z-index: 9999;
    background: rgba(0, 0, 0, 0.95);
}

.loading-state {
    flex: 1;
    display: flex;
    flex-direction: column;
    align-items: center;
    justify-content: center;
    gap: 20px;
    padding: 40px;
}

.loading-spinner {
    width: 60px;
    height: 60px;
    border: 4px solid var(--color-border-secondary);
    border-top-color: var(--primary-color, #6366f1);
    border-radius: 50%;
    animation: spin 1s linear infinite;
}

@keyframes spin {
    to {
        transform: rotate(360deg);
    }
}

.loading-text {
    font-size: 16px;
    color: var(--color-text-tertiary);
}

.progress-bar {
    width: 300px;
    height: 8px;
    background: var(--color-border-secondary);
    border-radius: 4px;
    overflow: hidden;
}

.progress-fill {
    height: 100%;
    background: linear-gradient(90deg, var(--color-primary-500), var(--color-secondary-500));
    transition: width 0.3s ease;
}

.progress-text {
    font-size: 14px;
    color: var(--color-primary-500);
    font-weight: 600;
}

.empty-state {
    position: relative;
    flex: 1;
    display: flex;
    align-items: center;
    justify-content: center;
}

.empty-overlay {
    position: absolute;
    top: 50%;
    left: 50%;
    transform: translate(-50%, -50%);
    display: flex;
    flex-direction: column;
    align-items: center;
    gap: 12px;
    text-align: center;
    z-index: 1;
}

.empty-icon {
    font-size: 64px;
    opacity: 0.5;
}

.empty-text {
    font-size: 16px;
    color: var(--color-text-tertiary);
    max-width: 300px;
}

.empty-hint {
    font-size: 13px;
    color: var(--color-text-quaternary);
    padding: 6px 12px;
    background: var(--color-bg-muted);
    border-radius: 4px;
}

.image-container {
    position: relative;
    flex: 1;
    display: flex;
    align-items: center;
    justify-content: center;
    padding: 40px;
    min-height: 0;
}

.generated-image {
    max-width: 100%;
    max-height: 100%;
    width: auto;
    height: auto;
    object-fit: contain;
    border-radius: 12px;
    box-shadow: var(--shadow-md);
}

.toolbar {
    position: absolute;
    top: 20px;
    right: 20px;
    display: flex;
    gap: 8px;
    opacity: 0;
    transition: opacity 0.2s;
}

.image-container:hover .toolbar {
    opacity: 1;
}

.tool-btn {
    width: 40px;
    height: 40px;
    background: var(--color-bg-overlay);
    backdrop-filter: blur(10px);
    border: 1px solid var(--color-border-primary);
    border-radius: 8px;
    color: var(--color-text-primary);
    font-size: 20px;
    cursor: pointer;
    display: flex;
    align-items: center;
    justify-content: center;
    transition: all 0.2s;
}

.tool-btn:hover {
    background: var(--color-bg-elevated);
    border-color: var(--primary-color, #6366f1);
    transform: scale(1.1);
}

.fullscreen-close {
    position: absolute;
    top: 20px;
    right: 20px;
    width: 48px;
    height: 48px;
    background: var(--color-bg-overlay);
    border: none;
    border-radius: 50%;
    color: var(--color-text-primary);
    font-size: 24px;
    cursor: pointer;
    display: flex;
    align-items: center;
    justify-content: center;
    transition: all 0.2s;
    z-index: 10;
}

.fullscreen-close:hover {
    background: #ff4444;
    transform: scale(1.1);
}
</style>