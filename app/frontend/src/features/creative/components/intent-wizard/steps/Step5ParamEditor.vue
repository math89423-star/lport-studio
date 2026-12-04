<script setup lang="ts">
import { ref, computed, watch } from 'vue'
import type { ParamsSkillOutput, ParamSuggestion } from '@/core/api/copilot'
import type { PromptPreviewMeta } from '../composables/usePromptPreview'
import type { ParamConfig } from '../types'

interface Props {
  paramSuggestions: ParamsSkillOutput | null
  suggestionsLoading: boolean
  suggestionsError: string | null
  previewParams: Record<string, any>
  previewMeta: PromptPreviewMeta | null
}

interface Emits {
  (e: 'confirm', params: Record<string, any>): void
  (e: 'prev'): void
  (e: 'cancel-suggestions'): void
}

const props = defineProps<Props>()
const emit = defineEmits<Emits>()

const adoptedMap = ref<Map<number, boolean>>(new Map())
const showMinor = ref(false)

const fallbackParams = ref<ParamConfig>({
  cfg_scale: 7.5,
  steps: 32,
  sampler: 'dpmpp_2m',
  scheduler: 'karras',
  seed: 0,
  width: 832,
  height: 1216,
  denoise: 1.0,
  clip_skip: 2,
})

const majorSuggestions = computed(() =>
  (props.paramSuggestions?.suggestions || []).filter(s => s.impact_level === 'major')
)

const secondarySuggestions = computed(() =>
  (props.paramSuggestions?.suggestions || []).filter(s => s.impact_level !== 'major')
)

const hasSuggestions = computed(() =>
  props.paramSuggestions && props.paramSuggestions.suggestions.length > 0
)

const useFallback = computed(() =>
  !props.suggestionsLoading && !hasSuggestions.value
)

watch(() => props.paramSuggestions, (val) => {
  if (!val) return
  adoptedMap.value = new Map()
  val.suggestions.forEach((s, i) => {
    adoptedMap.value.set(i, s.impact_level === 'major')
  })
}, { immediate: true })

function isAdopted(index: number): boolean {
  return adoptedMap.value.get(index) ?? false
}

function toggleAdopt(index: number) {
  adoptedMap.value.set(index, !isAdopted(index))
}

function adoptAll() {
  props.paramSuggestions?.suggestions.forEach((_, i) => {
    adoptedMap.value.set(i, true)
  })
}

function adoptMajorOnly() {
  props.paramSuggestions?.suggestions.forEach((s, i) => {
    adoptedMap.value.set(i, s.impact_level === 'major')
  })
}

function rejectAll() {
  props.paramSuggestions?.suggestions.forEach((_, i) => {
    adoptedMap.value.set(i, false)
  })
}

function getAdoptedParams(): Record<string, any> {
  const params: Record<string, any> = {}
  props.paramSuggestions?.suggestions.forEach((s, i) => {
    if (isAdopted(i)) {
      params[s.param] = s.suggested_value
    }
  })
  return params
}

function handleConfirm() {
  if (useFallback.value) {
    emit('confirm', { ...fallbackParams.value })
  } else {
    emit('confirm', getAdoptedParams())
  }
}

function confidenceLabel(c: string) {
  return { high: '高', medium: '中', low: '低' }[c] || c
}

function confidenceClass(c: string) {
  return `confidence-${c}`
}

function formatValue(val: any): string {
  if (val === null || val === undefined) return '-'
  if (typeof val === 'object') return JSON.stringify(val)
  return String(val)
}

function randomizeSeed() {
  fallbackParams.value.seed = Math.floor(Math.random() * 2147483647)
}
</script>

<template>
  <div class="param-editor">
    <h3 class="step-title">参数配置</h3>

    <!-- Loading 状态 -->
    <div v-if="suggestionsLoading" class="suggestions-loading">
      <div class="loading-spinner"></div>
      <div class="loading-text">AI 正在分析你的创作意图，生成参数建议...</div>
      <button class="cancel-btn" @click="emit('cancel-suggestions')">取消</button>
    </div>

    <!-- LLM 建议卡片模式 -->
    <template v-else-if="hasSuggestions">
      <!-- 摘要 -->
      <div class="summary-bar">
        <span class="summary-text">{{ paramSuggestions!.overall_summary_cn }}</span>
      </div>

      <!-- 工作流匹配度警告 -->
      <div
        v-if="paramSuggestions!.workflow_fit_assessment.fit_score < 0.5"
        class="fit-warning"
      >
        <span class="fit-icon">&#9888;</span>
        <span>{{ paramSuggestions!.workflow_fit_assessment.note_cn || '当前工作流与创作意图匹配度较低，建议更换工作流' }}</span>
      </div>

      <!-- 主要建议 -->
      <div v-if="majorSuggestions.length > 0" class="suggestions-group">
        <div class="group-title">主要建议</div>
        <div
          v-for="(s, idx) in paramSuggestions!.suggestions"
          v-show="s.impact_level === 'major'"
          :key="idx"
          class="suggestion-card"
          :class="{ adopted: isAdopted(idx) }"
        >
          <div class="card-header">
            <span class="param-name">{{ s.param_cn }}</span>
            <span class="confidence-tag" :class="confidenceClass(s.confidence)">
              {{ confidenceLabel(s.confidence) }}
            </span>
          </div>
          <div class="card-values">
            <span class="val-current">{{ formatValue(s.current_value) }}</span>
            <span class="val-arrow">&rarr;</span>
            <span class="val-suggested">{{ formatValue(s.suggested_value) }}</span>
          </div>
          <div class="card-reason">{{ s.reason_cn }}</div>
          <div class="card-actions">
            <button
              class="adopt-btn"
              :class="{ active: isAdopted(idx) }"
              @click="toggleAdopt(idx)"
            >
              {{ isAdopted(idx) ? '已采纳' : '采纳' }}
            </button>
            <button
              v-if="isAdopted(idx)"
              class="skip-btn"
              @click="toggleAdopt(idx)"
            >
              跳过
            </button>
          </div>
        </div>
      </div>

      <!-- 次要建议 -->
      <div v-if="secondarySuggestions.length > 0" class="suggestions-group secondary">
        <button class="group-toggle" @click="showMinor = !showMinor">
          <span class="group-title">次要调整（{{ secondarySuggestions.length }} 项）</span>
          <span class="toggle-icon">{{ showMinor ? '&#9650;' : '&#9660;' }}</span>
        </button>
        <template v-if="showMinor">
          <div
            v-for="(s, idx) in paramSuggestions!.suggestions"
            v-show="s.impact_level !== 'major'"
            :key="idx"
            class="suggestion-card minor"
            :class="{ adopted: isAdopted(idx) }"
          >
            <div class="card-header">
              <span class="param-name">{{ s.param_cn }}</span>
              <span class="confidence-tag" :class="confidenceClass(s.confidence)">
                {{ confidenceLabel(s.confidence) }}
              </span>
            </div>
            <div class="card-values">
              <span class="val-current">{{ formatValue(s.current_value) }}</span>
              <span class="val-arrow">&rarr;</span>
              <span class="val-suggested">{{ formatValue(s.suggested_value) }}</span>
            </div>
            <div class="card-reason">{{ s.reason_cn }}</div>
            <div class="card-actions">
              <button
                class="adopt-btn"
                :class="{ active: isAdopted(idx) }"
                @click="toggleAdopt(idx)"
              >
                {{ isAdopted(idx) ? '已采纳' : '采纳' }}
              </button>
            </div>
          </div>
        </template>
      </div>

      <!-- 批量操作 -->
      <div class="batch-actions">
        <button class="batch-btn adopt-all" @click="adoptAll">全部采纳</button>
        <button class="batch-btn major-only" @click="adoptMajorOnly">只采纳主要</button>
        <button class="batch-btn reject-all" @click="rejectAll">全部保持默认</button>
      </div>
    </template>

    <!-- 降级模式：LLM 失败或无建议 -->
    <template v-else-if="useFallback">
      <div v-if="suggestionsError" class="fallback-hint">
        <span class="fallback-icon">&#9888;</span>
        <span>AI 参数建议暂不可用（{{ suggestionsError }}），请手动调整参数</span>
      </div>
      <div v-else class="fallback-hint">
        <span>使用默认参数配置</span>
      </div>

      <div class="fallback-params">
        <div class="param-row">
          <label>CFG Scale</label>
          <input type="range" v-model.number="fallbackParams.cfg_scale" min="1" max="20" step="0.5" />
          <span class="param-val">{{ fallbackParams.cfg_scale }}</span>
        </div>
        <div class="param-row">
          <label>Steps</label>
          <input type="range" v-model.number="fallbackParams.steps" min="10" max="100" step="1" />
          <span class="param-val">{{ fallbackParams.steps }}</span>
        </div>
        <div class="param-row">
          <label>Seed</label>
          <div class="seed-row">
            <input type="number" v-model.number="fallbackParams.seed" class="seed-input" placeholder="-1" />
            <button class="seed-btn" @click="randomizeSeed">&#127922;</button>
          </div>
        </div>
      </div>
    </template>

    <!-- 底部操作 -->
    <div class="step-actions">
      <button class="btn-secondary" @click="emit('prev')">上一步</button>
      <button
        class="btn-primary"
        :disabled="suggestionsLoading"
        @click="handleConfirm"
      >
        {{ suggestionsLoading ? '分析中...' : '确认生成' }}
      </button>
    </div>
  </div>
</template>

<style scoped>
.param-editor {
  padding: 24px;
  display: flex;
  flex-direction: column;
  gap: 20px;
}

.step-title {
  font-size: 20px;
  font-weight: 600;
  text-align: center;
  color: rgba(255, 255, 255, 0.9);
  margin: 0;
}

/* Loading */
.suggestions-loading {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 12px;
  padding: 40px 20px;
}

.loading-spinner {
  width: 32px;
  height: 32px;
  border: 3px solid rgba(102, 126, 234, 0.2);
  border-top-color: #667eea;
  border-radius: 50%;
  animation: spin 0.8s linear infinite;
}

.loading-text {
  font-size: 14px;
  color: rgba(255, 255, 255, 0.6);
}

.cancel-btn {
  padding: 8px 20px;
  background: rgba(239, 68, 68, 0.1);
  border: 1px solid rgba(239, 68, 68, 0.3);
  border-radius: 6px;
  color: #ef4444;
  font-size: 13px;
  cursor: pointer;
}

.cancel-btn:hover {
  background: rgba(239, 68, 68, 0.2);
}

/* Summary */
.summary-bar {
  padding: 12px 16px;
  background: rgba(102, 126, 234, 0.08);
  border: 1px solid rgba(102, 126, 234, 0.2);
  border-radius: 8px;
}

.summary-text {
  font-size: 14px;
  color: rgba(255, 255, 255, 0.8);
  line-height: 1.6;
}

/* Fit warning */
.fit-warning {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 10px 14px;
  background: rgba(251, 191, 36, 0.1);
  border: 1px solid rgba(251, 191, 36, 0.3);
  border-radius: 8px;
  font-size: 13px;
  color: rgba(251, 191, 36, 0.9);
}

.fit-icon {
  font-size: 16px;
  flex-shrink: 0;
}

/* Suggestion groups */
.suggestions-group {
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.group-title {
  font-size: 13px;
  font-weight: 600;
  color: rgba(102, 126, 234, 0.8);
  text-transform: uppercase;
  letter-spacing: 0.05em;
}

.group-toggle {
  display: flex;
  justify-content: space-between;
  align-items: center;
  width: 100%;
  padding: 8px 0;
  background: none;
  border: none;
  cursor: pointer;
  color: rgba(255, 255, 255, 0.6);
}

.group-toggle:hover {
  color: rgba(255, 255, 255, 0.8);
}

.toggle-icon {
  font-size: 10px;
}

/* Suggestion card */
.suggestion-card {
  padding: 14px 16px;
  background: rgba(255, 255, 255, 0.03);
  border: 1px solid rgba(255, 255, 255, 0.08);
  border-radius: 8px;
  display: flex;
  flex-direction: column;
  gap: 8px;
  transition: all 0.2s;
}

.suggestion-card.adopted {
  border-color: rgba(16, 185, 129, 0.3);
  background: rgba(16, 185, 129, 0.05);
}

.suggestion-card.minor {
  padding: 10px 14px;
}

.card-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
}

.param-name {
  font-size: 14px;
  font-weight: 600;
  color: rgba(255, 255, 255, 0.9);
}

.confidence-tag {
  padding: 2px 8px;
  border-radius: 10px;
  font-size: 11px;
  font-weight: 600;
}

.confidence-high {
  background: rgba(16, 185, 129, 0.15);
  color: #10b981;
}

.confidence-medium {
  background: rgba(251, 191, 36, 0.15);
  color: #fbbf24;
}

.confidence-low {
  background: rgba(255, 255, 255, 0.08);
  color: rgba(255, 255, 255, 0.5);
}

.card-values {
  display: flex;
  align-items: center;
  gap: 8px;
  font-family: 'Courier New', monospace;
  font-size: 13px;
}

.val-current {
  color: rgba(255, 255, 255, 0.5);
  text-decoration: line-through;
}

.val-arrow {
  color: rgba(102, 126, 234, 0.6);
}

.val-suggested {
  color: #667eea;
  font-weight: 600;
}

.card-reason {
  font-size: 13px;
  color: rgba(255, 255, 255, 0.6);
  line-height: 1.6;
}

.card-actions {
  display: flex;
  gap: 8px;
  margin-top: 4px;
}

.adopt-btn {
  padding: 4px 14px;
  border-radius: 6px;
  font-size: 12px;
  font-weight: 600;
  cursor: pointer;
  border: 1px solid rgba(16, 185, 129, 0.3);
  background: rgba(16, 185, 129, 0.08);
  color: #10b981;
  transition: all 0.15s;
}

.adopt-btn.active {
  background: rgba(16, 185, 129, 0.2);
  border-color: rgba(16, 185, 129, 0.5);
}

.adopt-btn:hover {
  background: rgba(16, 185, 129, 0.15);
}

.skip-btn {
  padding: 4px 14px;
  border-radius: 6px;
  font-size: 12px;
  cursor: pointer;
  border: 1px solid rgba(255, 255, 255, 0.1);
  background: rgba(255, 255, 255, 0.04);
  color: rgba(255, 255, 255, 0.5);
}

.skip-btn:hover {
  color: rgba(255, 255, 255, 0.8);
}

/* Batch actions */
.batch-actions {
  display: flex;
  justify-content: center;
  gap: 10px;
  flex-wrap: wrap;
}

.batch-btn {
  padding: 8px 18px;
  border-radius: 6px;
  font-size: 13px;
  cursor: pointer;
  border: 1px solid rgba(255, 255, 255, 0.1);
  background: rgba(255, 255, 255, 0.04);
  color: rgba(255, 255, 255, 0.7);
  transition: all 0.15s;
}

.batch-btn:hover {
  background: rgba(255, 255, 255, 0.08);
  color: rgba(255, 255, 255, 0.9);
}

.batch-btn.adopt-all {
  border-color: rgba(16, 185, 129, 0.3);
  color: #10b981;
}

.batch-btn.major-only {
  border-color: rgba(102, 126, 234, 0.3);
  color: #667eea;
}

/* Fallback */
.fallback-hint {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 12px 16px;
  background: rgba(251, 191, 36, 0.08);
  border: 1px solid rgba(251, 191, 36, 0.2);
  border-radius: 8px;
  font-size: 13px;
  color: rgba(251, 191, 36, 0.8);
}

.fallback-icon {
  font-size: 16px;
}

.fallback-params {
  display: flex;
  flex-direction: column;
  gap: 16px;
  padding: 16px;
  background: rgba(255, 255, 255, 0.03);
  border-radius: 8px;
}

.param-row {
  display: flex;
  align-items: center;
  gap: 12px;
}

.param-row label {
  width: 80px;
  font-size: 13px;
  color: rgba(255, 255, 255, 0.7);
  flex-shrink: 0;
}

.param-row input[type="range"] {
  flex: 1;
  height: 6px;
}

.param-val {
  width: 50px;
  text-align: right;
  font-family: 'Courier New', monospace;
  font-size: 13px;
  color: #667eea;
}

.seed-row {
  display: flex;
  gap: 8px;
  flex: 1;
}

.seed-input {
  flex: 1;
  padding: 6px 10px;
  border: 1px solid rgba(255, 255, 255, 0.1);
  border-radius: 6px;
  background: rgba(255, 255, 255, 0.05);
  color: rgba(255, 255, 255, 0.9);
  font-size: 13px;
}

.seed-btn {
  padding: 6px 10px;
  border: 1px solid rgba(255, 255, 255, 0.1);
  border-radius: 6px;
  background: rgba(255, 255, 255, 0.05);
  cursor: pointer;
  font-size: 14px;
}

/* Step actions */
.step-actions {
  display: flex;
  justify-content: center;
  gap: 16px;
  margin-top: 20px;
}

.btn-primary,
.btn-secondary {
  padding: 12px 32px;
  border-radius: 8px;
  font-weight: 600;
  cursor: pointer;
  border: none;
  font-size: 14px;
}

.btn-primary {
  background: #667eea;
  color: white;
}

.btn-primary:hover:not(:disabled) {
  background: #5568d3;
}

.btn-primary:disabled {
  opacity: 0.5;
  cursor: not-allowed;
}

.btn-secondary {
  background: rgba(255, 255, 255, 0.05);
  color: #667eea;
  border: 2px solid #667eea;
}

.btn-secondary:hover {
  background: rgba(102, 126, 234, 0.1);
}

@keyframes spin {
  from { transform: rotate(0deg); }
  to { transform: rotate(360deg); }
}
</style>
