<!-- C4.1 — CharacterCandidateList.vue
     Blueprint ref: §C4.1 UI Behavior

     Displays candidate list with selection. Each candidate shows:
       - asset_token, display_name, series_tag
       - token_verified badge, confidence, source provider
     Frontend redline: E0/E1 candidates cannot be selected as verified token. -->
<script setup lang="ts">
import { computed } from 'vue'
import { Check, ShieldAlert } from 'lucide-vue-next'
import ResolutionStatusBadge from './ResolutionStatusBadge.vue'
import type { ResolutionCandidate } from '@/core/types/character-resolution'

interface Props {
  candidates: ResolutionCandidate[]
  selectedId?: string | null
  disabled?: boolean
}

interface Emits {
  (e: 'select', candidate: ResolutionCandidate): void
}

const props = withDefaults(defineProps<Props>(), {
  selectedId: null,
  disabled: false,
})

const emit = defineEmits<Emits>()

function isSelected(candidate: ResolutionCandidate): boolean {
  return candidate.candidate_id === props.selectedId
}

function canSelect(candidate: ResolutionCandidate): boolean {
  // E0/E1 candidates are not token verified — show but don't allow as verified choice
  return !props.disabled && candidate.token_verified
}

function evidenceLabel(level: string): string {
  const labels: Record<string, string> = {
    'E0_no_evidence': '无证据',
    'E1_name_only': '仅名称匹配',
    'E2_snapshot_token_verified': '快照核验',
    'E3_live_token_verified': '实时核验',
    'E4_multi_source_verified': '多源核验',
  }
  return labels[level] || level
}

function confidencePercent(c: ResolutionCandidate): number {
  return Math.round(c.confidence * 100)
}
</script>

<template>
  <div class="candidate-list">
    <div
      v-for="candidate in candidates"
      :key="candidate.candidate_id"
      class="candidate-item"
      :class="{
        selected: isSelected(candidate),
        unselectable: !candidate.token_verified,
        disabled: disabled,
      }"
      @click="canSelect(candidate) && emit('select', candidate)"
    >
      <div class="candidate-main">
        <span class="candidate-token">{{ candidate.asset_token }}</span>
        <span v-if="candidate.display_name" class="candidate-name">
          {{ candidate.display_name }}
        </span>
      </div>

      <div class="candidate-meta">
        <span v-if="candidate.series_tag" class="candidate-series">
          {{ candidate.series_tag }}
        </span>

        <ResolutionStatusBadge
          :status="candidate.token_verified ? 'verified' : 'unresolved'"
          :show-label="true"
          size="sm"
        />

        <span class="candidate-confidence">
          {{ confidencePercent(candidate) }}%
        </span>

        <span class="candidate-evidence">
          {{ evidenceLabel(candidate.evidence_level) }}
        </span>

        <span v-if="candidate.match_type" class="candidate-match">
          {{ candidate.match_type === 'exact' ? '精确' :
             candidate.match_type === 'fuzzy_typo_correction' ? '错字修正' :
             candidate.match_type === 'substring' ? '子串' : candidate.match_type }}
        </span>
      </div>

      <div class="candidate-select">
        <Check v-if="isSelected(candidate)" :size="16" color="#10b981" />
        <ShieldAlert
          v-else-if="!candidate.token_verified"
          :size="14"
          color="#f59e0b"
          title="未核验，不可选择为已验证角色"
        />
      </div>
    </div>
  </div>
</template>

<style scoped>
.candidate-list {
  display: flex;
  flex-direction: column;
  gap: 4px;
}
.candidate-item {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 6px 8px;
  border: 1px solid #e5e7eb;
  border-radius: 6px;
  cursor: pointer;
  transition: background 0.15s, border-color 0.15s;
}
.candidate-item:hover:not(.disabled) {
  background: #f9fafb;
  border-color: #d1d5db;
}
.candidate-item.selected {
  background: #ecfdf5;
  border-color: #a7f3d0;
}
.candidate-item.unselectable {
  opacity: 0.6;
  cursor: not-allowed;
}
.candidate-item.disabled {
  cursor: not-allowed;
  opacity: 0.5;
}
.candidate-main {
  flex: 1;
  min-width: 0;
  display: flex;
  flex-direction: column;
  gap: 1px;
}
.candidate-token {
  font-size: 12px;
  font-family: monospace;
  color: #1f2937;
  word-break: break-all;
}
.candidate-name {
  font-size: 13px;
  font-weight: 500;
  color: #374151;
}
.candidate-meta {
  display: flex;
  align-items: center;
  gap: 6px;
  flex-wrap: wrap;
}
.candidate-series {
  font-size: 11px;
  color: #6b7280;
  padding: 0 4px;
  background: #f3f4f6;
  border-radius: 3px;
}
.candidate-confidence {
  font-size: 11px;
  color: #6b7280;
  font-family: monospace;
}
.candidate-evidence {
  font-size: 10px;
  color: #9ca3af;
}
.candidate-match {
  font-size: 10px;
  color: #f59e0b;
  padding: 0 3px;
  background: #fffbeb;
  border-radius: 2px;
}
.candidate-select {
  flex-shrink: 0;
  width: 20px;
  text-align: center;
}
</style>
