<script setup lang="ts">
import { ref } from 'vue'
import { X } from 'lucide-vue-next'

interface Props {
  dimKey: string
  dimLabel: string
  currentTags: string[]
}

const props = defineProps<Props>()

const emit = defineEmits<{
  submit: [seedTags: string[]]
  cancel: []
}>()

const seedText = ref('')
const isSubmitting = ref(false)

function handleSubmit() {
  const seeds = seedText.value
    .split(',')
    .map(t => t.trim())
    .filter(Boolean)
  if (!seeds.length) return
  isSubmitting.value = true
  emit('submit', seeds)
}

defineExpose({
  setLoading(v: boolean) { isSubmitting.value = v },
})
</script>

<template>
  <div class="seed-dialog-overlay" @click.self="emit('cancel')">
    <div class="seed-dialog">
      <div class="dialog-header">
        <h3>AI 种子重编排 · {{ dimLabel }}</h3>
        <button class="close-btn" @click="emit('cancel')"><X :size="16" /></button>
      </div>

      <div class="dialog-body">
        <p class="hint">输入您想保留的核心 tags（种子），AI 会以这些 tags 为锚点重新编排该维度。</p>

        <div v-if="currentTags.length" class="current-tags">
          <span class="label">当前 tags：</span>
          <span class="tags-preview">{{ currentTags.join(', ') }}</span>
        </div>

        <textarea
          v-model="seedText"
          class="seed-textarea"
          rows="3"
          placeholder="输入种子 tags，逗号分隔（如：(masterpiece:1.4), absurdres, intricate details）"
          :disabled="isSubmitting"
          @keydown.meta.enter.prevent="handleSubmit"
          @keydown.ctrl.enter.prevent="handleSubmit"
        ></textarea>
      </div>

      <div class="dialog-footer">
        <button class="btn-cancel" @click="emit('cancel')" :disabled="isSubmitting">取消</button>
        <button class="btn-submit" @click="handleSubmit" :disabled="isSubmitting || !seedText.trim()">
          {{ isSubmitting ? 'AI 正在重编排...' : '提交种子' }}
        </button>
      </div>
    </div>
  </div>
</template>

<style scoped>
.seed-dialog-overlay {
  position: fixed;
  inset: 0;
  background: rgba(0, 0, 0, 0.6);
  backdrop-filter: blur(4px);
  display: flex;
  align-items: center;
  justify-content: center;
  z-index: 100;
}

.seed-dialog {
  background: rgba(26, 26, 26, 0.98);
  border: 1px solid rgba(102, 126, 234, 0.3);
  border-radius: 12px;
  width: 520px;
  max-width: 90vw;
  box-shadow: var(--shadow-2xl);
}

.dialog-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 16px 20px;
  border-bottom: 1px solid rgba(255, 255, 255, 0.06);
}

.dialog-header h3 {
  margin: 0;
  font-size: 15px;
  font-weight: 600;
  color: rgba(255, 255, 255, 0.9);
}

.close-btn {
  background: none;
  border: none;
  color: rgba(255, 255, 255, 0.4);
  font-size: 18px;
  cursor: pointer;
}

.close-btn:hover { color: rgba(255, 255, 255, 0.8); }

.dialog-body {
  padding: 16px 20px;
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.hint {
  margin: 0;
  font-size: 13px;
  color: rgba(255, 255, 255, 0.55);
  line-height: 1.5;
}

.current-tags {
  font-size: 12px;
  color: rgba(255, 255, 255, 0.4);
}

.current-tags .label { color: rgba(255, 255, 255, 0.5); }

.tags-preview {
  font-family: 'Courier New', monospace;
  word-break: break-all;
}

.seed-textarea {
  width: 100%;
  padding: 10px;
  background: rgba(0, 0, 0, 0.3);
  border: 1px solid rgba(102, 126, 234, 0.3);
  border-radius: 6px;
  color: inherit;
  font-size: 13px;
  font-family: 'Courier New', monospace;
  line-height: 1.5;
  resize: vertical;
  outline: none;
}

.seed-textarea:focus {
  border-color: rgba(102, 126, 234, 0.6);
  box-shadow: 0 0 0 2px rgba(102, 126, 234, 0.12);
}

.seed-textarea:disabled { opacity: 0.6; }

.dialog-footer {
  display: flex;
  justify-content: flex-end;
  gap: 8px;
  padding: 12px 20px;
  border-top: 1px solid rgba(255, 255, 255, 0.06);
}

.btn-cancel, .btn-submit {
  padding: 7px 16px;
  border-radius: 6px;
  font-size: 13px;
  cursor: pointer;
  transition: all 0.15s;
}

.btn-cancel {
  background: rgba(255, 255, 255, 0.05);
  border: 1px solid rgba(255, 255, 255, 0.1);
  color: rgba(255, 255, 255, 0.7);
}

.btn-cancel:hover:not(:disabled) { background: rgba(255, 255, 255, 0.1); }

.btn-submit {
  background: rgba(102, 126, 234, 0.2);
  border: 1px solid rgba(102, 126, 234, 0.4);
  color: #a5b4fc;
}

.btn-submit:hover:not(:disabled) { background: rgba(102, 126, 234, 0.3); }
.btn-submit:disabled { opacity: 0.5; cursor: not-allowed; }
</style>
