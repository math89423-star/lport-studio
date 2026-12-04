<!-- frontend/src/features/creative/components/CopilotButton.vue -->

<script setup lang="ts">
import { ref, onMounted } from 'vue'
import { Sparkles } from 'lucide-vue-next'

interface Emits {
    (e: 'open'): void
}

const emit = defineEmits<Emits>()

const showHint = ref(true)

onMounted(() => {
    // 3秒后隐藏提示
    setTimeout(() => {
        showHint.value = false
    }, 3000)
})
</script>

<template>
    <div class="copilot-button-wrapper">
        <button class="copilot-button" @click="emit('open')">
            <span class="button-icon"><component :is="Sparkles" :size="20" /></span>
        </button>

        <!-- 首次提示 -->
        <Transition name="fade">
            <div v-if="showHint" class="copilot-hint">
                试试让 AI 帮你写提示词
                <div class="hint-arrow"></div>
            </div>
        </Transition>
    </div>
</template>

<style scoped>
.copilot-button-wrapper {
    position: fixed;
    bottom: 20px;
    right: 340px;
    z-index: 100;
}

.copilot-button {
    width: 56px;
    height: 56px;
    background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
    border: none;
    border-radius: 50%;
    color: white;
    font-size: 28px;
    cursor: pointer;
    display: flex;
    align-items: center;
    justify-content: center;
    box-shadow: 0 4px 20px rgba(102, 126, 234, 0.4);
    transition: all 0.3s;
    animation: breathe 2s ease-in-out infinite;
}

@keyframes breathe {

    0%,
    100% {
        transform: scale(1);
        box-shadow: 0 4px 20px rgba(102, 126, 234, 0.4);
    }

    50% {
        transform: scale(1.05);
        box-shadow: 0 6px 30px rgba(102, 126, 234, 0.6);
    }
}

.copilot-button:hover {
    transform: scale(1.1);
    box-shadow: 0 6px 30px rgba(102, 126, 234, 0.6);
    animation: none;
}

.copilot-button:active {
    transform: scale(0.95);
}

.copilot-hint {
    position: absolute;
    bottom: 50%;
    right: calc(100% + 16px);
    transform: translateY(50%);
    padding: 12px 16px;
    background: rgba(102, 126, 234, 0.95);
    backdrop-filter: blur(10px);
    border-radius: 8px;
    color: white;
    font-size: 14px;
    white-space: nowrap;
    box-shadow: var(--shadow-base);
    animation: bounce 0.5s ease-out;
}

@keyframes bounce {

    0%,
    100% {
        transform: translateY(50%);
    }

    50% {
        transform: translateY(40%);
    }
}

.hint-arrow {
    position: absolute;
    top: 50%;
    right: -6px;
    transform: translateY(-50%);
    width: 0;
    height: 0;
    border-top: 6px solid transparent;
    border-bottom: 6px solid transparent;
    border-left: 6px solid rgba(102, 126, 234, 0.95);
}

.fade-enter-active,
.fade-leave-active {
    transition: opacity 0.3s;
}

.fade-enter-from,
.fade-leave-to {
    opacity: 0;
}
</style>