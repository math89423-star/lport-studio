<script setup lang="ts">
import { ref, onMounted, onBeforeUnmount } from 'vue'

const emit = defineEmits<{
  submit: [instruction: string]
}>()

const inputText = ref('')
const inputRef = ref<HTMLInputElement | null>(null)
const isFocused = ref(false)
const isSubmitting = ref(false)

function handleSubmit() {
  const text = inputText.value.trim()
  if (!text || isSubmitting.value) return
  emit('submit', text)
  inputText.value = ''
}

function handleKeydown(e: KeyboardEvent) {
  if ((e.metaKey || e.ctrlKey) && e.key === 'k') {
    e.preventDefault()
    inputRef.value?.focus()
  }
}

defineExpose({
  setLoading(v: boolean) { isSubmitting.value = v },
  focus() { inputRef.value?.focus() },
})

onMounted(() => {
  window.addEventListener('keydown', handleKeydown)
})

onBeforeUnmount(() => {
  window.removeEventListener('keydown', handleKeydown)
})
</script>

<template>
  <div class="instruction-bar" :class="{ focused: isFocused, submitting: isSubmitting }">
    <div class="bar-inner">
      <span class="bar-icon">{{ isSubmitting ? '...' : '/' }}</span>
      <input
        ref="inputRef"
        v-model="inputText"
        class="bar-input"
        :placeholder="isSubmitting ? 'AI 正在理解您的指令...' : '您想怎么调整画面？（如：把氛围调得更冷一点）'"
        :disabled="isSubmitting"
        @focus="isFocused = true"
        @blur="isFocused = false"
        @keydown.enter.prevent="handleSubmit"
      />
      <kbd v-if="!isFocused && !isSubmitting" class="shortcut-badge">Cmd+K</kbd>
      <button
        v-if="inputText.trim()"
        class="send-btn"
        :disabled="isSubmitting"
        @click="handleSubmit"
      >
        {{ isSubmitting ? '...' : 'Go' }}
      </button>
    </div>
  </div>
</template>

<style scoped>
.instruction-bar {
  padding: 8px 12px;
  border-top: 1px solid rgba(255, 255, 255, 0.06);
  background: rgba(26, 26, 26, 0.9);
  flex-shrink: 0;
}

.bar-inner {
  display: flex;
  align-items: center;
  gap: 8px;
  background: rgba(255, 255, 255, 0.04);
  border: 1px solid rgba(255, 255, 255, 0.08);
  border-radius: 8px;
  padding: 6px 10px;
  transition: border-color 0.2s, box-shadow 0.2s;
}

.instruction-bar.focused .bar-inner {
  border-color: rgba(102, 126, 234, 0.5);
  box-shadow: 0 0 0 2px rgba(102, 126, 234, 0.1);
}

.instruction-bar.submitting .bar-inner {
  border-color: rgba(251, 191, 36, 0.4);
}

.bar-icon {
  font-size: 14px;
  font-weight: 700;
  color: rgba(102, 126, 234, 0.6);
  width: 18px;
  text-align: center;
  flex-shrink: 0;
}

.instruction-bar.submitting .bar-icon {
  color: rgba(251, 191, 36, 0.8);
  animation: pulse 1.2s ease-in-out infinite;
}

@keyframes pulse {
  0%, 100% { opacity: 0.5; }
  50% { opacity: 1; }
}

.bar-input {
  flex: 1;
  background: none;
  border: none;
  outline: none;
  color: rgba(255, 255, 255, 0.9);
  font-size: 13px;
  font-family: inherit;
}

.bar-input::placeholder {
  color: rgba(255, 255, 255, 0.3);
}

.bar-input:disabled {
  color: rgba(251, 191, 36, 0.7);
}

.shortcut-badge {
  font-size: 11px;
  padding: 2px 6px;
  border-radius: 4px;
  background: rgba(255, 255, 255, 0.06);
  border: 1px solid rgba(255, 255, 255, 0.1);
  color: rgba(255, 255, 255, 0.3);
  font-family: inherit;
  flex-shrink: 0;
}

.send-btn {
  padding: 3px 10px;
  border-radius: 5px;
  border: none;
  background: rgba(102, 126, 234, 0.2);
  color: #667eea;
  font-size: 12px;
  font-weight: 600;
  cursor: pointer;
  flex-shrink: 0;
  transition: background 0.15s;
}

.send-btn:hover:not(:disabled) {
  background: rgba(102, 126, 234, 0.35);
}

.send-btn:disabled {
  opacity: 0.5;
  cursor: not-allowed;
}
</style>
