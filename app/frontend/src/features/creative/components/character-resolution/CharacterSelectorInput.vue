<!-- C4.1 — CharacterSelectorInput.vue
     Blueprint ref: §C4.1 UI Behavior

     Character search + autocomplete input with resolution preview.

     Behavior:
       1. User types character name.
       2. Debounced preview API call.
       3. Shows candidates with resolution status.
       4. resolved_fuzzy: highlights top candidate, visible typo hint.
       5. ambiguous: requires user selection before continuing.
       6. unresolved: allows "按描述渲染", shows risk.
       7. blocked_by_safety: disables continue for that route.

     Frontend redlines:
       - 不显示为 L-Port 官方角色库
       - 不允许前端自己拼 canonical token
       - 不允许选择 E0/E1 candidate 作为 verified token -->
<script setup lang="ts">
import { ref, computed, watch } from 'vue'
import { Search, X, AlertTriangle, Loader2 } from 'lucide-vue-next'
import ResolutionStatusBadge from './ResolutionStatusBadge.vue'
import CharacterCandidateList from './CharacterCandidateList.vue'
import ConflictSafetySummary from './ConflictSafetySummary.vue'
import { previewCharacterResolution } from '@/core/api/character-resolution'
import type {
  CharacterResolutionUIState,
  ResolutionCandidate,
  UserResolutionDecision,
} from '@/core/types/character-resolution'

interface Props {
  modelValue: string
  placeholder?: string
  disabled?: boolean
  autoPreview?: boolean
}

interface Emits {
  (e: 'update:modelValue', value: string): void
  (e: 'resolve', state: CharacterResolutionUIState, decision: UserResolutionDecision): void
  (e: 'preview', states: CharacterResolutionUIState[]): void
}

const props = withDefaults(defineProps<Props>(), {
  placeholder: '输入角色名（如：大黑塔、herta）...',
  disabled: false,
  autoPreview: true,
})

const emit = defineEmits<Emits>()

// ── State ──
const query = ref(props.modelValue)
const uiStates = ref<CharacterResolutionUIState[]>([])
const loading = ref(false)
const error = ref<string | null>(null)
const selectedCandidateIds = ref<Record<string, string>>({})
const expandedAnchors = ref<Set<string>>(new Set())

// ── Debounce ──
let debounceTimer: ReturnType<typeof setTimeout> | null = null
const DEBOUNCE_MS = 400

watch(query, (val) => {
  emit('update:modelValue', val)
  if (debounceTimer) clearTimeout(debounceTimer)
  if (val.trim().length >= 2 && props.autoPreview) {
    debounceTimer = setTimeout(() => doPreview(val), DEBOUNCE_MS)
  } else if (!val.trim()) {
    uiStates.value = []
    error.value = null
  }
})

watch(() => props.modelValue, (val) => {
  if (val !== query.value) query.value = val
})

// ── Preview ──
async function doPreview(text: string) {
  loading.value = true
  error.value = null
  try {
    const res = await previewCharacterResolution({ text, mode: 'interactive' })
    uiStates.value = res.ui_states
    emit('preview', res.ui_states)
  } catch (e: any) {
    error.value = e.message || 'Preview failed'
    uiStates.value = []
  } finally {
    loading.value = false
  }
}

// ── Selection ──
function selectCandidate(anchorId: string, candidate: ResolutionCandidate) {
  selectedCandidateIds.value = { ...selectedCandidateIds.value, [anchorId]: candidate.candidate_id }
}

function confirmSelection(state: CharacterResolutionUIState) {
  const candidate = state.candidates.find(
    c => c.candidate_id === selectedCandidateIds.value[state.anchor_id]
  ) || state.selected_candidate

  if (!candidate) return

  const decision: UserResolutionDecision = {
    anchor_id: state.anchor_id,
    decision_type: 'confirm_candidate',
    chosen_asset_token: candidate.asset_token,
    chosen_candidate_id: candidate.candidate_id,
    user_visible_label: `${candidate.display_name || candidate.asset_token}`,
    requires_reverify: false,
    created_at: new Date().toISOString(),
    source: 'frontend_character_selector',
  }

  emit('resolve', state, decision)
}

function chooseDescriptive(state: CharacterResolutionUIState) {
  const decision: UserResolutionDecision = {
    anchor_id: state.anchor_id,
    decision_type: 'render_as_text',
    user_visible_label: `按描述渲染: ${state.raw_user_mention}`,
    requires_reverify: false,
    created_at: new Date().toISOString(),
    source: 'frontend_character_selector',
    fallback_description: state.raw_user_mention,
  }

  emit('resolve', state, decision)
}

// ── Computed ──
const hasStates = computed(() => uiStates.value.length > 0)

function stateWarningText(state: CharacterResolutionUIState): string {
  if (state.warnings.includes('typo_corrected')) return '检测到可能的错字，已自动修正候选'
  if (state.warnings.includes('fuzzy_match')) return '模糊匹配，请确认角色'
  if (state.warnings.includes('multiple_candidates_require_selection')) return '多候选，请选择一个'
  if (state.warnings.includes('character_not_found')) return '未找到可核验角色'
  return ''
}
</script>

<template>
  <div class="character-selector">
    <!-- Input -->
    <div class="input-wrapper" :class="{ focused: hasStates }">
      <Search :size="16" class="input-icon" color="#9ca3af" />
      <input
        v-model="query"
        type="text"
        :placeholder="placeholder"
        :disabled="disabled"
        class="selector-input"
        @keydown.escape="uiStates = []"
      />
      <Loader2 v-if="loading" :size="16" class="spinner" color="#6b7280" />
      <button
        v-if="query && !loading"
        class="clear-btn"
        @click="query = ''; uiStates = []; error = null"
      >
        <X :size="14" />
      </button>
    </div>

    <!-- Error -->
    <div v-if="error" class="error-msg">
      <AlertTriangle :size="14" />
      {{ error }}
    </div>

    <!-- No results with query -->
    <div v-if="!loading && !error && query.trim().length >= 2 && uiStates.length === 0" class="no-results">
      未找到角色匹配，可继续按描述渲染
    </div>

    <!-- Results -->
    <div v-if="hasStates" class="results-panel">
      <div
        v-for="state in uiStates"
        :key="state.anchor_id"
        class="anchor-result"
      >
        <!-- Anchor header -->
        <div class="anchor-header" @click="expandedAnchors.has(state.anchor_id) ? expandedAnchors.delete(state.anchor_id) : expandedAnchors.add(state.anchor_id)">
          <div class="anchor-identity">
            <span class="anchor-mention">{{ state.raw_user_mention }}</span>
            <ResolutionStatusBadge
              :status="state.display_status"
              :warnings="state.warnings"
              :show-label="true"
              size="sm"
            />
          </div>
          <div class="anchor-provenance">
            <span v-if="state.provenance_summary.display_name" class="prov-name">
              {{ state.provenance_summary.display_name }}
            </span>
            <span class="prov-evidence">{{ state.provenance_summary.evidence }}</span>
          </div>
        </div>

        <!-- Expanded detail -->
        <div v-if="expandedAnchors.has(state.anchor_id)" class="anchor-detail">
          <!-- Warning message -->
          <div v-if="stateWarningText(state)" class="state-warning">
            {{ stateWarningText(state) }}
          </div>

          <!-- Candidates (ambiguous / needs_confirmation) -->
          <CharacterCandidateList
            v-if="state.candidates.length > 0"
            :candidates="state.candidates"
            :selected-id="selectedCandidateIds[state.anchor_id]"
            :disabled="state.display_status === 'blocked'"
            @select="(c) => selectCandidate(state.anchor_id, c)"
          />

          <!-- Actions -->
          <div class="anchor-actions">
            <!-- Confirm / Select -->
            <button
              v-if="state.display_status === 'needs_confirmation'"
              class="action-btn primary"
              @click="confirmSelection(state)"
            >
              确认角色
            </button>

            <button
              v-if="state.display_status === 'ambiguous'"
              class="action-btn primary"
              :disabled="!selectedCandidateIds[state.anchor_id]"
              @click="confirmSelection(state)"
            >
              选择此角色
            </button>

            <!-- Descriptive fallback -->
            <button
              v-if="state.display_status === 'ambiguous' || state.display_status === 'unresolved'"
              class="action-btn secondary"
              @click="chooseDescriptive(state)"
            >
              按描述渲染
            </button>

            <!-- Blocked -->
            <div v-if="state.display_status === 'blocked'" class="blocked-notice">
              此角色路由已被安全阻断，不可继续
            </div>
          </div>

          <!-- C3 Conflict / Safety summary -->
          <ConflictSafetySummary
            v-if="state.conflict"
            :conflict="state.conflict"
            :safety="state.safety"
            :character-name="state.provenance_summary.display_name"
          />

          <!-- Provenance detail -->
          <details class="provenance-detail">
            <summary>来源详情</summary>
            <div class="prov-grid">
              <div v-for="(value, key) in state.provenance_summary" :key="key" class="prov-row">
                <span class="prov-key">{{ key }}</span>
                <span class="prov-value">{{ value }}</span>
              </div>
            </div>
          </details>
        </div>
      </div>
    </div>

    <!-- Disclaimer -->
    <div v-if="hasStates" class="selector-disclaimer">
      角色数据来自第三方 open-source 索引，非 L-Port 官方角色库。
    </div>
  </div>
</template>

<style scoped>
.character-selector {
  position: relative;
  width: 100%;
}
.input-wrapper {
  display: flex;
  align-items: center;
  gap: 6px;
  border: 1px solid #d1d5db;
  border-radius: 8px;
  padding: 6px 10px;
  background: #fff;
  transition: border-color 0.2s;
}
.input-wrapper.focused {
  border-color: #6366f1;
  box-shadow: 0 0 0 2px rgba(99, 102, 241, 0.1);
}
.input-icon {
  flex-shrink: 0;
}
.selector-input {
  flex: 1;
  border: none;
  outline: none;
  font-size: 13px;
  background: transparent;
  color: #1f2937;
}
.selector-input::placeholder {
  color: #9ca3af;
}
.spinner {
  animation: spin 1s linear infinite;
  flex-shrink: 0;
}
@keyframes spin {
  from { transform: rotate(0deg); }
  to { transform: rotate(360deg); }
}
.clear-btn {
  flex-shrink: 0;
  border: none;
  background: none;
  cursor: pointer;
  color: #9ca3af;
  padding: 2px;
  border-radius: 4px;
}
.clear-btn:hover {
  color: #6b7280;
  background: #f3f4f6;
}
.error-msg {
  display: flex;
  align-items: center;
  gap: 4px;
  color: #ef4444;
  font-size: 12px;
  margin-top: 4px;
}
.no-results {
  font-size: 12px;
  color: #9ca3af;
  margin-top: 6px;
  text-align: center;
}
.results-panel {
  margin-top: 6px;
  border: 1px solid #e5e7eb;
  border-radius: 8px;
  overflow: hidden;
  background: #fff;
}
.anchor-result {
  border-bottom: 1px solid #f3f4f6;
}
.anchor-result:last-child {
  border-bottom: none;
}
.anchor-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 8px 10px;
  cursor: pointer;
  transition: background 0.15s;
}
.anchor-header:hover {
  background: #f9fafb;
}
.anchor-identity {
  display: flex;
  align-items: center;
  gap: 8px;
}
.anchor-mention {
  font-weight: 500;
  font-size: 13px;
  color: #1f2937;
}
.anchor-provenance {
  display: flex;
  align-items: center;
  gap: 6px;
  font-size: 11px;
  color: #9ca3af;
}
.prov-name {
  color: #6b7280;
}
.prov-evidence {
  padding: 0 4px;
  background: #f3f4f6;
  border-radius: 3px;
  font-size: 10px;
}
.anchor-detail {
  padding: 0 10px 10px;
}
.state-warning {
  font-size: 12px;
  color: #f59e0b;
  padding: 6px 8px;
  background: #fffbeb;
  border-radius: 4px;
  margin: 6px 0;
}
.anchor-actions {
  display: flex;
  gap: 6px;
  margin-top: 8px;
}
.action-btn {
  padding: 4px 12px;
  border-radius: 5px;
  font-size: 12px;
  border: 1px solid;
  cursor: pointer;
  transition: all 0.15s;
}
.action-btn.primary {
  background: #6366f1;
  color: #fff;
  border-color: #6366f1;
}
.action-btn.primary:hover:not(:disabled) {
  background: #4f46e5;
}
.action-btn.primary:disabled {
  background: #a5b4fc;
  border-color: #a5b4fc;
  cursor: not-allowed;
}
.action-btn.secondary {
  background: #fff;
  color: #6b7280;
  border-color: #d1d5db;
}
.action-btn.secondary:hover {
  background: #f9fafb;
}
.blocked-notice {
  font-size: 12px;
  color: #ef4444;
  font-weight: 500;
}
.provenance-detail {
  margin-top: 6px;
  font-size: 11px;
}
.provenance-detail summary {
  color: #9ca3af;
  cursor: pointer;
}
.prov-grid {
  display: flex;
  flex-direction: column;
  gap: 2px;
  margin-top: 4px;
  padding: 4px 6px;
  background: #f9fafb;
  border-radius: 4px;
}
.prov-row {
  display: flex;
  gap: 8px;
}
.prov-key {
  color: #9ca3af;
  min-width: 80px;
}
.prov-value {
  color: #4b5563;
  font-family: monospace;
  font-size: 10px;
  word-break: break-all;
}
.selector-disclaimer {
  font-size: 10px;
  color: #9ca3af;
  font-style: italic;
  margin-top: 4px;
  text-align: right;
}
</style>
