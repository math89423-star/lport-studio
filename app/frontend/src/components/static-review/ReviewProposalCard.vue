<template>
  <div class="proposal-card" :class="{ stale: proposal.decision === 'stale', disabled }">
    <div class="proposal-header">
      <span class="severity-tag" :class="proposal.finding_id ? 'P1' : 'P2'">
        {{ proposal.finding_id ? 'FIX' : 'INFO' }}
      </span>
      <span class="decision-badge" v-if="proposal.decision !== 'pending'">
        {{ decisionLabel }}
      </span>
    </div>

    <p class="rationale">{{ proposal.rationale }}</p>
    <p class="expected-effect">{{ proposal.expected_effect }}</p>

    <ParamDiffView :ops="proposal.ops" :editable="false" />

    <EvidenceRefsView
      :refs="proposal.evidence_refs"
      :finding-refs="findingEvidenceRefs"
    />

    <ReviewDecisionControls
      v-if="proposal.decision === 'pending'"
      :ops="proposal.ops"
      :disabled="disabled"
      @yes="$emit('yes')"
      @no="$emit('no')"
      @other="(ops: any) => $emit('other', ops)"
    />
  </div>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import type { ProposalWithDecision } from '@/core/api/staticReviewApi'
import ParamDiffView from './ParamDiffView.vue'
import EvidenceRefsView from './EvidenceRefsView.vue'
import ReviewDecisionControls from './ReviewDecisionControls.vue'

const props = defineProps<{
  proposal: ProposalWithDecision
  findingEvidenceRefs?: string[]
  disabled: boolean
}>()

defineEmits<{
  yes: []
  no: []
  other: [ops: any[]]
}>()

const decisionLabel = computed(() => {
  const map: Record<string, string> = {
    approved: '已批准',
    rejected: '已拒绝',
    edited: '已修改',
    stale: '已失效',
  }
  return map[props.proposal.decision] || props.proposal.decision
})
</script>

<style scoped>
.proposal-card {
  border: 1px solid var(--color-border);
  border-radius: 8px;
  padding: 12px;
  margin-bottom: 12px;
}
.proposal-card.stale { opacity: 0.5; }
.proposal-card.disabled { pointer-events: none; }
.proposal-header { display: flex; gap: 8px; align-items: center; margin-bottom: 8px; }
.severity-tag { padding: 1px 6px; border-radius: 3px; font-size: 12px; font-weight: 600; }
.severity-tag.P1 { background: var(--color-warning); color: var(--color-text-on-brand); }
.severity-tag.P2 { background: var(--color-text-tertiary); color: var(--color-text-on-brand); }
.decision-badge { padding: 1px 6px; border-radius: 3px; font-size: 12px; background: var(--color-border); }
.rationale { font-weight: 500; margin-bottom: 4px; }
.expected-effect { font-size: 13px; color: var(--color-text-secondary); margin-bottom: 8px; }
</style>
