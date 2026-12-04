<!-- frontend/src/features/scanner/components/WorkflowUploader.vue -->

<script setup lang="ts">
import { ref } from 'vue'
import { Upload, FolderOpen, XCircle } from '@/components/icons'
import type { WorkflowJSON } from '../types'

interface Props {
  disabled?: boolean
}

interface Emits {
    (e: 'upload', workflow: WorkflowJSON): void
}

const props = withDefaults(defineProps<Props>(), {
  disabled: false
})

const emit = defineEmits<Emits>()

const dragOver = ref(false)
const jsonText = ref('')
const error = ref<string | null>(null)

// 处理文件上传
function handleFileUpload(event: Event) {
    const target = event.target as HTMLInputElement
    const file = target.files?.[0]
    if (!file) return

    const reader = new FileReader()
    reader.onload = (e) => {
        try {
            const content = e.target?.result as string
            const workflow = JSON.parse(content)
            validateAndEmit(workflow)
        } catch (err) {
            error.value = 'JSON 格式错误'
        }
    }
    reader.readAsText(file)
}

// 处理拖拽
function handleDrop(event: DragEvent) {
    event.preventDefault()
    dragOver.value = false

    const file = event.dataTransfer?.files[0]
    if (!file) return

    const reader = new FileReader()
    reader.onload = (e) => {
        try {
            const content = e.target?.result as string
            const workflow = JSON.parse(content)
            validateAndEmit(workflow)
        } catch (err) {
            error.value = 'JSON 格式错误'
        }
    }
    reader.readAsText(file)
}

// 处理粘贴
function handlePaste() {
    try {
        const workflow = JSON.parse(jsonText.value)
        validateAndEmit(workflow)
    } catch (err) {
        error.value = 'JSON 格式错误'
    }
}

// 验证并发送
function validateAndEmit(workflow: any) {
    error.value = null

    // 基础验证
    if (!workflow || typeof workflow !== 'object') {
        error.value = '无效的工作流格式'
        return
    }

    // 检查是否是 ComfyUI 工作流
    const hasNodes = Object.keys(workflow).length > 0
    if (!hasNodes) {
        error.value = '工作流为空'
        return
    }

    emit('upload', workflow as WorkflowJSON)
}
</script>

<template>
    <div class="workflow-uploader">
        <div class="uploader-header">
            <h3 class="section-title"><Upload :size="20" class="section-icon" /> 上传工作流</h3>
            <span class="format-hint">支持 ComfyUI workflow.json</span>
        </div>

        <!-- 拖拽上传区域 -->
        <div
            :class="['upload-zone', { 'drag-over': dragOver, 'disabled': disabled }]"
            @drop="handleDrop"
            @dragover.prevent="!disabled && (dragOver = true)"
            @dragleave="dragOver = false"
        >
            <div class="upload-icon"><FolderOpen :size="48" /></div>
            <div class="upload-text">拖拽 JSON 文件到此处</div>
            <div class="upload-hint">或点击选择文件</div>
            <input
                type="file"
                accept=".json"
                class="upload-input"
                :disabled="disabled"
                @change="handleFileUpload"
            />
        </div>

        <!-- 分隔线 -->
        <div class="divider">
            <span class="divider-text">或</span>
        </div>

        <!-- 粘贴 JSON -->
        <div class="paste-section">
            <label class="paste-label">粘贴 JSON 文本</label>
            <textarea
                v-model="jsonText"
                placeholder="粘贴 ComfyUI 工作流 JSON..."
                class="paste-textarea"
                rows="8"
                :disabled="disabled"
            ></textarea>
            <button class="paste-btn" :disabled="!jsonText || disabled" @click="handlePaste">
                解析 JSON
            </button>
        </div>

        <!-- 错误提示 -->
        <div v-if="error" class="error-message">
            <XCircle :size="14" class="error-icon" /> {{ error }}
        </div>
    </div>
</template>

<style scoped>
.workflow-uploader {
    display: flex;
    flex-direction: column;
    gap: 24px;
}

.uploader-header {
    display: flex;
    align-items: center;
    justify-content: space-between;
}

.section-title {
    display: flex;
    align-items: center;
    gap: 8px;
    font-size: 18px;
    font-weight: 600;
    color: var(--color-text-heading);
    margin: 0;
}
.section-icon {
    color: var(--color-brand-primary);
}

.upload-zone {
    position: relative;
    display: flex;
    flex-direction: column;
    align-items: center;
    justify-content: center;
    gap: 12px;
    padding: 36px;
    background: var(--color-surface-card);
    border: 2px dashed var(--color-border-input);
    border-radius: 12px;
    cursor: pointer;
    transition: all 0.3s;
    box-shadow: 0 1px 4px rgba(0,0,0,0.1);
}

.upload-zone:hover:not(.disabled),
.upload-zone.drag-over {
    background: var(--color-brand-primary-soft);
    border-color: var(--color-brand-primary);
    border-style: solid;
    box-shadow: 0 0 24px -6px var(--color-brand-primary);
    transform: translateY(-1px);
}

.upload-zone.disabled {
    opacity: 0.5;
    cursor: not-allowed;
}

.upload-zone.disabled .upload-input {
    cursor: not-allowed;
}

.upload-icon {
    color: var(--color-text-muted);
    opacity: 0.6;
    transition: all 0.3s;
}

.upload-zone:hover:not(.disabled) .upload-icon,
.upload-zone.drag-over .upload-icon {
    color: var(--color-brand-primary);
    opacity: 1;
}

.upload-text {
    font-size: 16px;
    color: var(--color-text-body);
    font-weight: 500;
}

.upload-hint {
    font-size: 13px;
    color: var(--color-text-muted);
}

.upload-input {
    position: absolute;
    top: 0;
    left: 0;
    right: 0;
    bottom: 0;
    opacity: 0;
    cursor: pointer;
}

.divider {
    position: relative;
    text-align: center;
    margin: 4px 0;
}

.divider::before {
    content: '';
    position: absolute;
    top: 50%;
    left: 0;
    right: 0;
    height: 1px;
    background: var(--color-border-card);
}

.divider-text {
    position: relative;
    display: inline-block;
    padding: 0 16px;
    background: var(--color-bg-primary);
    color: var(--color-text-muted);
    font-size: 13px;
    font-weight: 500;
}

.paste-section {
    display: flex;
    flex-direction: column;
    gap: 12px;
}

.paste-label {
    font-size: 14px;
    font-weight: 500;
    color: var(--color-text-body);
}

.paste-textarea {
    width: 100%;
    padding: 12px;
    background: var(--color-surface-input);
    border: 1px solid var(--color-border-card);
    border-radius: 8px;
    color: var(--color-text-heading);
    font-size: 13px;
    font-family: 'Courier New', monospace;
    resize: vertical;
    transition: all 0.2s;
}

.paste-textarea:disabled {
    opacity: 0.5;
    cursor: not-allowed;
}

.paste-textarea:focus:not(:disabled) {
    outline: none;
    border-color: var(--color-border-focus);
    box-shadow: 0 0 0 3px var(--color-interact-focus-ring);
}

.paste-btn {
    align-self: flex-start;
    padding: 10px 20px;
    background: var(--color-brand-primary-soft);
    border: 1px solid color-mix(in srgb, var(--color-brand-primary) 25%, transparent);
    border-radius: 8px;
    color: var(--color-brand-primary);
    font-size: 14px;
    font-weight: 500;
    cursor: pointer;
    transition: all 0.2s;
}

.paste-btn:hover:not(:disabled) {
    background: color-mix(in srgb, var(--color-brand-primary-soft) 70%, var(--color-brand-primary) 30%);
    border-color: var(--color-brand-primary);
    box-shadow: 0 2px 8px -2px var(--color-brand-primary-soft);
}

.paste-btn:disabled {
    opacity: 0.5;
    cursor: not-allowed;
}

.error-message {
    display: flex;
    align-items: center;
    gap: 8px;
    padding: 12px 16px;
    background: var(--color-status-error-soft);
    border: 1px solid var(--color-status-error-border);
    border-left: 4px solid var(--color-status-error);
    border-radius: 8px;
    color: var(--color-status-error);
    font-size: 14px;
    backdrop-filter: blur(8px);
    box-shadow: 0 2px 8px rgba(0,0,0,0.15);
}
.error-icon {
    flex-shrink: 0;
}

.format-hint {
    font-size: 12px;
    color: var(--color-text-muted);
    padding: 4px 10px;
    background: var(--color-surface-card-alt);
    border-radius: 4px;
    font-family: 'Courier New', monospace;
}
</style>
