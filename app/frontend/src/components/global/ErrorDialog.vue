<script setup lang="ts">
import { ref, onMounted, onUnmounted } from 'vue'
import { NModal, NButton, NSpace } from 'naive-ui'
import { AlertCircle, FileText, Lightbulb, X } from 'lucide-vue-next'
import type { FormattedError } from '@/core/types/error'

const visible = ref(false)
const error = ref<FormattedError | null>(null)
const executing = ref(false)

function handleShow(event: CustomEvent) {
    error.value = event.detail
    visible.value = true
}

function handleClose() {
    visible.value = false
    error.value = null
}

async function handleAction(action: any) {
    executing.value = true
    try {
        await action.handler()
        handleClose()
    } catch (err) {
        console.error('Action execution failed:', err)
    } finally {
        executing.value = false
    }
}

onMounted(() => {
    window.addEventListener('show-error-dialog', handleShow as EventListener)
    window.addEventListener('close-error-dialog', handleClose)
})

onUnmounted(() => {
    window.removeEventListener('show-error-dialog', handleShow as EventListener)
    window.removeEventListener('close-error-dialog', handleClose)
})
</script>

<template>
    <n-modal
        v-model:show="visible"
        preset="card"
        title="错误提示"
        style="width: 600px; max-width: 90vw;"
        :bordered="false"
        :closable="true"
        @after-leave="error = null"
    >
        <template #header-extra>
            <X :size="20" style="cursor: pointer;" @click="handleClose" />
        </template>

        <div v-if="error" class="error-content">
            <!-- 现象 -->
            <div class="phenomenon">
                <AlertCircle :size="24" class="icon" />
                <span class="text">{{ error.phenomenon }}</span>
            </div>

            <!-- 原因 -->
            <div class="reason">
                <FileText :size="18" class="icon" />
                <span class="label">原因：</span>
                <span class="text">{{ error.reason }}</span>
            </div>

            <!-- 建议行动 -->
            <div class="actions">
                <div class="actions-label">
                    <Lightbulb :size="18" class="icon" />
                    <span class="text">建议操作：</span>
                </div>
                <n-space vertical :size="12">
                    <n-button
                        v-for="(action, index) in error.actions"
                        :key="index"
                        :type="action.variant === 'danger' ? 'error' : action.variant === 'secondary' ? 'default' : 'primary'"
                        :disabled="executing"
                        :loading="executing"
                        block
                        @click="handleAction(action)"
                    >
                        {{ action.label }}
                    </n-button>
                </n-space>
            </div>
        </div>
    </n-modal>
</template>

<style scoped>
.error-content {
    display: flex;
    flex-direction: column;
    gap: 24px;
}

.phenomenon {
    display: flex;
    align-items: center;
    gap: 12px;
    font-size: 18px;
    font-weight: 600;
    color: #ff4444;
}

.phenomenon .icon {
    flex-shrink: 0;
    color: #ff4444;
}

.reason {
    display: flex;
    align-items: flex-start;
    gap: 12px;
    padding: 16px;
    background: rgba(255, 255, 255, 0.05);
    border-left: 3px solid #ffa500;
    border-radius: 4px;
}

.reason .icon {
    flex-shrink: 0;
    color: #ffa500;
}

.reason .label {
    font-weight: 600;
    color: #ffa500;
    flex-shrink: 0;
}

.reason .text {
    color: var(--n-text-color);
    line-height: 1.5;
}

.actions {
    display: flex;
    flex-direction: column;
    gap: 16px;
}

.actions-label {
    display: flex;
    align-items: center;
    gap: 8px;
    font-weight: 600;
    color: #4CAF50;
}

.actions-label .icon {
    flex-shrink: 0;
    color: #4CAF50;
}
</style>