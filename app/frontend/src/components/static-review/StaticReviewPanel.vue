<template>
  <div class="static-review-panel">
    <div v-if="loading" class="review-loading">审查中...</div>

    <div v-else-if="error" class="review-error">{{ error }}</div>

    <div v-else-if="session">
      <div class="review-header">
        <span class="review-status" :class="session.status">
          {{ statusLabel }}
        </span>
        <span class="review-meta">
          run: {{ session.run_id }} | pack: {{ session.pack_hash.slice(0, 16) }}...
        </span>
      </div>

      <!-- Lint failures -->
      <div v-if="session.lint_failures.length > 0" class="lint-failures">
        <h4>Linter 硬失败 (不可恢复)</h4>
        <div v-for="(f, i) in session.lint_failures" :key="i" class="lint-failure-item">
          <strong>{{ f.code }}</strong>
          <p>{{ f.message }}</p>
          <small v-if="f.pointer">{{ f.pointer }}</small>
        </div>
      </div>

      <!-- Findings -->
      <div v-if="session.findings.length > 0" class="review-findings">
        <h4>审查发现 ({{ session.findings.length }})</h4>
        <div v-for="f in session.findings" :key="f.finding_id" class="finding-item">
          <span class="severity-tag" :class="f.severity">{{ f.severity }}</span>
          <span class="dimension-tag">{{ f.dimension }}</span>
          <p>{{ f.claim }}</p>
        </div>
      </div>

      <!-- Proposals -->
      <div v-if="session.proposals.length > 0" class="review-proposals">
        <h4>修改提案 ({{ session.proposals.length }})</h4>
        <ReviewProposalCard
          v-for="p in session.proposals"
          :key="p.proposal_id"
          :proposal="p"
          :disabled="p.decision !== 'pending'"
          @yes="onYes(p.proposal_id)"
          @no="onNo(p.proposal_id)"
          @other="onOther(p.proposal_id, $event)"
        />
      </div>

      <!-- No proposals (healthy) -->
      <div v-else-if="session.status === 'reviewed'" class="review-healthy">
        未发现需要修改的问题
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import type { ReviewOp } from '@/core/api/staticReviewApi'
import ReviewProposalCard from './ReviewProposalCard.vue'

const props = defineProps<{
  session: any | null
  loading: boolean
  error: string | null
}>()

const emit = defineEmits<{
  yes: [proposalId: string]
  no: [proposalId: string]
  other: [proposalId: string, ops: ReviewOp[]]
}>()

const statusLabel = computed(() => {
  const map: Record<string, string> = {
    pack_built: 'ContextPack 已构建',
    reviewed: '审查完成',
    lint_failed: 'Linter 失败',
    decided: '已完成决策',
    stale: '已失效 (请重新审查)',
  }
  return map[props.session?.status] || props.session?.status || ''
})

function onYes(pid: string) { emit('yes', pid) }
function onNo(pid: string) { emit('no', pid) }
function onOther(pid: string, ops: ReviewOp[]) { emit('other', pid, ops) }
</script>

<style scoped>
.static-review-panel { padding: 16px; }
.review-loading { color: var(--color-text-secondary); }
.review-error { color: var(--color-error); }
.review-header { display: flex; gap: 12px; align-items: center; margin-bottom: 16px; }
.review-status { padding: 2px 8px; border-radius: 4px; font-size: 13px; font-weight: 600; }
.review-status.reviewed { background: var(--color-success-bg); color: var(--color-success); }
.review-status.lint_failed { background: var(--color-error-bg); color: var(--color-error); }
.review-status.stale { background: var(--color-warning-bg); color: var(--color-warning); }
.review-meta { font-size: 12px; color: var(--color-text-tertiary); }
.lint-failures { border: 1px solid var(--color-error); padding: 12px; border-radius: 8px; margin-bottom: 16px; }
.lint-failure-item { margin-bottom: 8px; }
.review-findings { margin-bottom: 16px; }
.finding-item { padding: 8px 0; border-bottom: 1px solid var(--color-border); }
.severity-tag { padding: 1px 6px; border-radius: 3px; font-size: 12px; font-weight: 600; margin-right: 8px; }
.severity-tag.P0 { background: var(--color-error); color: var(--color-text-on-brand); }
.severity-tag.P1 { background: var(--color-warning); color: var(--color-text-on-brand); }
.severity-tag.P2 { background: var(--color-text-tertiary); color: var(--color-text-on-brand); }
.dimension-tag { font-size: 12px; color: var(--color-text-secondary); }
.review-healthy { color: var(--color-success); padding: 16px; }
</style>
