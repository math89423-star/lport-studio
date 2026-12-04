<!-- features/outcome/components/OutcomeComposer.vue — 一个命令 + 文件，不暴露节点参数 -->
<template>
  <section class="composer" :class="{ dragging }" @dragover.prevent="dragging = true" @dragleave.prevent="dragging = false" @drop.prevent="onDrop">
    <div class="composer-head">
      <div class="composer-kicker">
        <Sparkles :size="14" />
        <span>一句话 + 文件</span>
      </div>
    </div>

    <div class="composer-input">
      <textarea
        v-model="localPrompt"
        class="composer-textarea"
        rows="3"
        spellcheck="false"
        placeholder="例如：写一篇论文，引用 20 篇 PDF，最后做答辩 PPT。"
        aria-label="成果需求"
        @keydown.ctrl.enter.prevent="submit"
        @keydown.meta.enter.prevent="submit"
      ></textarea>

      <div v-if="files.length" class="file-list">
        <div v-for="file in files" :key="file.id" class="file-chip">
          <span class="file-chip-icon">
            <Presentation v-if="file.ext === 'ppt' || file.ext === 'pptx'" :size="14" />
            <Library v-else-if="file.ext === 'pdf'" :size="14" />
            <FileText v-else :size="14" />
          </span>
          <span class="file-chip-name" :title="file.name">{{ file.name }}</span>
          <span class="file-chip-role">{{ file.roleLabel }}</span>
          <button class="file-chip-remove" type="button" title="移除文件" @click="emit('remove-file', file.id)">
            <X :size="12" />
          </button>
        </div>
      </div>

      <div class="composer-toolbar">
        <div class="composer-tools">
          <input ref="fileInput" type="file" multiple class="file-input" accept=".docx,.doc,.pdf,.pptx,.ppt,.md,.txt,.json" @change="onFileChange" />
          <button class="attach-btn" type="button" @click="fileInput?.click()">
            <Paperclip :size="14" />
            <span>添加模板 / 材料</span>
          </button>
          <span class="composer-note">本机读取，不上传</span>
        </div>

        <button class="submit-btn" type="button" :disabled="!canSubmit" @click="submit">
          <Loader2 v-if="planning" :size="15" class="spin" />
          <Wand2 v-else :size="15" />
          <span>{{ planning ? '正在生成契约…' : '生成计划' }}</span>
          <ArrowRight v-if="!planning" :size="14" />
        </button>
      </div>
    </div>

    <div v-if="dragging" class="drop-veil">
      <Paperclip :size="22" />
      <span>松开文件，自动识别角色</span>
    </div>

    <div class="samples">
      <span class="samples-label">试试</span>
      <button
        v-for="sample in samples"
        :key="sample.label"
        class="sample-chip"
        type="button"
        @click="useSample(sample.prompt)"
      >
        {{ sample.label }}
      </button>
    </div>
  </section>
</template>

<script setup lang="ts">
import { computed, ref } from 'vue'
import {
  ArrowRight,
  FileText,
  Library,
  Loader2,
  Paperclip,
  Presentation,
  Sparkles,
  Wand2,
  X,
} from 'lucide-vue-next'
import type { InputFileEntry } from '../types'

defineOptions({ name: 'OutcomeComposer' })

const props = defineProps<{
  prompt: string
  files: InputFileEntry[]
  planning: boolean
}>()

const emit = defineEmits<{
  (e: 'update:prompt', value: string): void
  (e: 'files', value: FileList | File[]): void
  (e: 'remove-file', id: string): void
  (e: 'submit'): void
}>()

const fileInput = ref<HTMLInputElement | null>(null)
const dragging = ref(false)

const localPrompt = computed({
  get: () => props.prompt,
  set: (value: string) => emit('update:prompt', value),
})

const canSubmit = computed(() => props.prompt.trim().length > 0 && !props.planning)

const samples = [
  {
    label: '论文 → 答辩 PPT',
    prompt: '写一篇《生成式 AI 辅助软件工程的技术路线研究》论文，引用不少于 20 篇真实 PDF，最后做 15 页答辩 PPT，中文。',
  },
  {
    label: '模糊需求',
    prompt: '帮我写一篇论文，最后做个答辩 PPT。',
  },
  {
    label: '调研报告',
    prompt: '整理一份关于本地 AI 编排的调研报告，关键结论都要有来源，输出 docx。',
  },
]

function submit() {
  if (!canSubmit.value) return
  emit('submit')
}

function useSample(prompt: string) {
  emit('update:prompt', prompt)
}

function onFileChange(event: Event) {
  const input = event.target as HTMLInputElement
  if (input.files?.length) emit('files', input.files)
  input.value = ''
}

function onDrop(event: DragEvent) {
  dragging.value = false
  if (event.dataTransfer?.files.length) emit('files', event.dataTransfer.files)
}
</script>

<style scoped>
.composer {
  position: relative;
  overflow: hidden;
  border: 1px solid var(--color-border-subtle);
  border-radius: 18px;
  background:
    radial-gradient(circle at 12% 0%, var(--color-primary-soft), transparent 42%),
    var(--color-bg-panel);
  box-shadow: var(--shadow-panel);
}

.composer::before {
  content: '';
  position: absolute;
  inset: 0;
  pointer-events: none;
  background-image:
    linear-gradient(rgba(255, 255, 255, 0.018) 1px, transparent 1px),
    linear-gradient(90deg, rgba(255, 255, 255, 0.018) 1px, transparent 1px);
  background-size: 28px 28px;
  mask-image: linear-gradient(to bottom, black, transparent 72%);
}

.composer-head {
  position: relative;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding: 18px 20px 12px;
}

.composer-kicker {
  display: inline-flex;
  align-items: center;
  gap: 7px;
  color: var(--color-primary-400);
  font-size: 12px;
  font-weight: 700;
  letter-spacing: 0.08em;
  text-transform: uppercase;
}

.composer-input {
  position: relative;
  margin: 0 16px;
  border: 1px solid var(--color-border-subtle);
  border-radius: 13px;
  background: color-mix(in srgb, var(--color-bg-input) 84%, transparent);
  transition: border-color var(--transition-fast), box-shadow var(--transition-fast);
}

.composer-input:focus-within {
  border-color: var(--color-primary-border);
  box-shadow: 0 0 0 3px var(--color-primary-soft);
}

.composer-textarea {
  display: block;
  width: 100%;
  min-height: 92px;
  padding: 16px 16px 8px;
  border: 0;
  outline: 0;
  resize: vertical;
  background: transparent;
  color: var(--color-text-primary);
  font-size: 15px;
  line-height: 1.7;
}
.composer-textarea::placeholder {
  color: var(--color-text-placeholder);
}

.file-list {
  display: flex;
  flex-wrap: wrap;
  gap: 7px;
  padding: 0 14px 4px;
}

.file-chip {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  max-width: 100%;
  padding: 5px 6px 5px 8px;
  border: 1px solid var(--color-border-subtle);
  border-radius: 999px;
  background: var(--color-bg-panel-soft);
  color: var(--color-text-secondary);
  font-size: 12px;
}
.file-chip-icon { color: var(--color-primary-400); display: inline-flex; }
.file-chip-name {
  max-width: 210px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.file-chip-role {
  padding: 1px 6px;
  border-radius: 999px;
  background: var(--color-primary-soft);
  color: var(--color-primary-400);
  font-size: 10.5px;
}
.file-chip-remove {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 18px;
  height: 18px;
  border-radius: 999px;
  color: var(--color-text-quaternary);
}
.file-chip-remove:hover { color: var(--color-error-400); background: var(--color-status-error-soft); }

.composer-toolbar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding: 8px 10px 10px;
  border-top: 1px solid var(--color-border-subtle);
}

.composer-tools {
  display: flex;
  align-items: center;
  gap: 10px;
  min-width: 0;
}

.file-input { display: none; }

.attach-btn {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  height: 30px;
  padding: 0 10px;
  border: 1px solid var(--color-border-subtle);
  border-radius: 7px;
  color: var(--color-text-secondary);
  background: transparent;
  font-size: 12px;
  transition: border-color var(--transition-fast), color var(--transition-fast), background var(--transition-fast);
}
.attach-btn:hover {
  border-color: var(--color-primary-border);
  color: var(--color-primary-300);
  background: var(--color-primary-soft);
}

.composer-note {
  color: var(--color-text-quaternary);
  font-size: 11px;
  white-space: nowrap;
}

.submit-btn {
  display: inline-flex;
  align-items: center;
  gap: 7px;
  height: 36px;
  padding: 0 15px;
  border-radius: 9px;
  background: var(--color-primary-500);
  color: var(--color-text-inverse);
  font-size: 13px;
  font-weight: 700;
  box-shadow: var(--shadow-glow-primary);
  transition: transform var(--transition-fast), background var(--transition-fast), opacity var(--transition-fast);
}
.submit-btn:hover:not(:disabled) { transform: translateY(-1px); background: var(--color-primary-400); }
.submit-btn:disabled { opacity: 0.45; cursor: not-allowed; box-shadow: none; }
.spin { animation: spin 1s linear infinite; }
@keyframes spin { to { transform: rotate(360deg); } }

.drop-veil {
  position: absolute;
  inset: 10px;
  z-index: 2;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 8px;
  border: 1px dashed var(--color-primary-400);
  border-radius: 14px;
  background: color-mix(in srgb, var(--color-bg-panel) 88%, transparent);
  backdrop-filter: blur(var(--blur-sm));
  color: var(--color-primary-300);
  font-size: 13px;
}

.samples {
  position: relative;
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 7px;
  padding: 0 20px 16px;
}
.samples-label {
  color: var(--color-text-quaternary);
  font-size: 11px;
  margin-right: 2px;
}
.sample-chip {
  padding: 3px 8px;
  border: 1px solid transparent;
  border-radius: 999px;
  color: var(--color-text-tertiary);
  background: transparent;
  font-size: 11.5px;
  transition: color var(--transition-fast), border-color var(--transition-fast), background var(--transition-fast);
}
.sample-chip:hover {
  border-color: var(--color-primary-border);
  color: var(--color-primary-300);
  background: var(--color-primary-soft);
}

@media (max-width: 720px) {
  .composer-head { align-items: flex-start; flex-direction: column; gap: 5px; padding: 15px 15px 10px; }
  .composer-input { margin: 0 10px; }
  .composer-textarea { min-height: 110px; font-size: 14px; }
  .composer-toolbar { align-items: flex-start; flex-direction: column; }
  .composer-tools { width: 100%; }
  .composer-note { display: none; }
  .submit-btn { width: 100%; justify-content: center; }
  .samples { padding: 0 15px 14px; }
}

@media (prefers-reduced-motion: reduce) {
  .submit-btn, .sample-chip, .attach-btn, .composer-input { transition: none; }
  .spin { animation: none; }
}
</style>
