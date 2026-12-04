<!-- features/outcome/components/OutcomeNodeCard.vue — 画布上的成果节点：契约、验收、成果与例外都在节点上 -->
<template>
  <Handle
    v-if="!data.isFirst"
    id="in"
    type="target"
    :position="data.vertical ? Position.Top : Position.Left"
    class="outcome-port outcome-port-in"
    title="上游输入"
  />

  <article
    class="outcome-node"
    :class="[node.state, { active: data.active, selected, 'has-exception': !!activeException, entering: data.entering }]"
    tabindex="0"
    role="group"
    :aria-label="`${node.title}，${stateLabel}，${passedCount}/${totalCount} 个验收点通过`"
    @click="emit('select', node.id)"
    @keydown.enter.prevent="emit('select', node.id)"
  >
    <header class="node-head">
      <span class="node-order">{{ String(node.order).padStart(2, '0') }}</span>
      <span class="node-icon">
        <Library v-if="node.kind === 'research'" :size="15" />
        <FileText v-else-if="node.kind === 'writing'" :size="15" />
        <Presentation v-else-if="node.kind === 'slides'" :size="15" />
        <ListChecks v-else :size="15" />
      </span>
      <div class="node-title">
        <h3>{{ node.title }}</h3>
      </div>
      <span class="state-pill" :class="node.state">
        <Loader2 v-if="node.state === 'running' || node.state === 'checking' || node.state === 'repairing'" :size="10" class="spin" />
        <Check v-else-if="node.state === 'passed'" :size="10" />
        <X v-else-if="node.state === 'failed'" :size="10" />
        <Clock3 v-else-if="node.state === 'awaiting'" :size="10" />
        <span v-else class="state-dot"></span>
        {{ stateLabel }}
      </span>
    </header>

    <p class="node-goal">{{ node.goal }}</p>

    <div class="deliverable-row">
      <FileText :size="11" />
      <span class="deliverable-label">交付</span>
      <span class="deliverable-name">{{ node.deliverable }}</span>
      <span v-if="node.durationMs !== undefined" class="node-duration">{{ node.durationMs }}s</span>
    </div>

    <div class="gate-panel">
      <div class="gate-head">
        <ShieldCheck :size="12" />
        <span>验收</span>
        <span class="gate-count" :class="{ failed: failedCount > 0 }">{{ passedCount }}/{{ totalCount }}</span>
      </div>
      <div class="gate-chips">
        <span
          v-for="check in visibleChecks"
          :key="check.id"
          class="gate-chip"
          :class="check.status"
          :title="check.evidence || check.label"
        >
          <Check v-if="check.status === 'pass'" :size="9" />
          <X v-else-if="check.status === 'fail'" :size="9" />
          <span v-else class="gate-dot"></span>
          {{ check.label }}
        </span>
        <span v-if="extraChecks > 0" class="gate-more">+{{ extraChecks }}</span>
      </div>
      <div class="gate-track" aria-hidden="true">
        <span
          v-for="check in checks"
          :key="`seg-${check.id}`"
          class="gate-seg"
          :class="check.status"
        ></span>
      </div>
    </div>

    <div v-if="node.artifacts.length" class="node-artifacts">
      <button
        v-for="artifact in node.artifacts.slice(0, 2)"
        :key="artifact.id"
        type="button"
        class="node-artifact"
        :title="`${artifact.meta} · ${artifact.sizeLabel}`"
        @click.stop="emit('preview', artifact)"
      >
        <span class="artifact-icon">
          <Presentation v-if="artifact.kind === 'pptx'" :size="13" />
          <Library v-else-if="artifact.kind === 'pdf-set'" :size="13" />
          <Braces v-else-if="artifact.kind === 'json'" :size="13" />
          <FileText v-else :size="13" />
        </span>
        <span class="artifact-name">{{ artifact.name }}</span>
        <Eye :size="11" />
      </button>
      <span v-if="node.artifacts.length > 2" class="artifact-more">+{{ node.artifacts.length - 2 }}</span>
    </div>

    <div v-if="node.state === 'awaiting'" class="node-approval">
      <div>
        <strong>验收通过，等你确认</strong>
        <span>{{ node.deliverable }} 已产出</span>
      </div>
      <button
        v-if="node.artifacts.length"
        class="node-ghost"
        type="button"
        @click.stop="emit('preview', node.artifacts[0])"
      >
        先看看
      </button>
      <button class="node-approve" type="button" @click.stop="emit('approve')">
        通过并继续
        <ArrowRight :size="12" />
      </button>
    </div>

    <div v-if="activeException" class="node-exception">
      <div class="exception-title">
        <AlertTriangle :size="13" />
        <strong>验收未通过，下游暂停</strong>
      </div>
      <p>{{ activeException.message }}</p>
      <div class="exception-actions">
        <button class="node-repair" type="button" @click.stop="emit('repair')">
          <Wand2 :size="11" />
          {{ activeException.repairLabel }}
        </button>
        <button class="node-ghost" type="button" @click.stop="emit('rerun')">
          <RotateCcw :size="11" />
          只重跑本节点
        </button>
      </div>
    </div>

    <footer class="node-foot">
      <span v-if="node.repairNote" class="node-note repair-mark"><Check :size="10" />{{ node.repairNote }}</span>
      <button class="node-detail" type="button" @click.stop="emit('select', node.id)">
        详情
        <ChevronRight :size="11" />
      </button>
    </footer>
  </article>

  <Handle
    v-if="!data.isLast"
    id="out"
    type="source"
    :position="data.vertical ? Position.Bottom : Position.Right"
    class="outcome-port outcome-port-out"
    title="下游输出"
  />
</template>

<script setup lang="ts">
import { computed } from 'vue'
import { Handle, Position } from '@vue-flow/core'
import {
  AlertTriangle,
  ArrowRight,
  Braces,
  Check,
  ChevronRight,
  Clock3,
  Eye,
  FileText,
  Library,
  ListChecks,
  Loader2,
  Presentation,
  RotateCcw,
  ShieldCheck,
  Wand2,
  X,
} from 'lucide-vue-next'
import type { ArtifactRef, NodeState, OutcomeException, OutcomeNode, OutcomePhase } from '../types'

defineOptions({ name: 'OutcomeNodeCard' })

interface OutcomeNodeCardData {
  node: OutcomeNode
  phase: OutcomePhase
  active: boolean
  exception: OutcomeException | null
  isFirst: boolean
  isLast: boolean
  vertical: boolean
  entering?: boolean
}

const props = defineProps<{
  id: string
  data: OutcomeNodeCardData
  selected?: boolean
}>()

const emit = defineEmits<{
  (e: 'preview', artifact: ArtifactRef): void
  (e: 'approve'): void
  (e: 'repair'): void
  (e: 'rerun'): void
  (e: 'select', nodeId: string): void
}>()

const node = computed(() => props.data.node)
const activeException = computed(() =>
  props.data.exception?.nodeId === node.value.id ? props.data.exception : null,
)
const checks = computed(() => node.value.report?.checks ?? node.value.gateChecks)
const totalCount = computed(() => node.value.report?.total ?? checks.value.length)
const passedCount = computed(() => {
  if (node.value.report) return node.value.report.passed
  return node.value.state === 'passed' ? totalCount.value : 0
})
const failedCount = computed(() => checks.value.filter(check => check.status === 'fail').length)
const visibleChecks = computed(() => checks.value.slice(0, 2))
const extraChecks = computed(() => Math.max(0, checks.value.length - visibleChecks.value.length))

function stateLabelFor(state: NodeState, phase: OutcomePhase): string {
  const labels: Record<NodeState, string> = {
    queued: phase === 'ready' ? '待开跑' : '排队',
    running: '执行中',
    checking: '验收中',
    awaiting: '待确认',
    passed: '已通过',
    failed: '未通过',
    repairing: '修复中',
  }
  return labels[state]
}

const stateLabel = computed(() => stateLabelFor(node.value.state, props.data.phase))
</script>

<style scoped>
.outcome-node {
  width: 292px;
  overflow: hidden;
  border: 1px solid var(--color-border-subtle);
  border-radius: 13px;
  background:
    linear-gradient(155deg, color-mix(in srgb, var(--color-primary-500) 4%, transparent), transparent 38%),
    var(--color-bg-panel);
  box-shadow: var(--shadow-panel);
  cursor: pointer;
  transition:
    border-color var(--transition-fast),
    box-shadow var(--transition-fast),
    background var(--transition-fast);
}
.outcome-node:hover,
.outcome-node.selected {
  border-color: var(--color-primary-border);
}
.outcome-node.selected {
  box-shadow: var(--shadow-panel), 0 0 0 2px var(--color-primary-soft);
}
.outcome-node.active {
  border-color: var(--color-primary-400);
  box-shadow: var(--shadow-panel), 0 0 0 1px var(--color-primary-400), 0 0 26px color-mix(in srgb, var(--color-primary-500) 22%, transparent);
}
.outcome-node.awaiting { border-color: var(--color-status-warning-border); }
.outcome-node.failed,
.outcome-node.has-exception { border-color: var(--color-status-error-border); }
.outcome-node.passed { border-color: color-mix(in srgb, var(--color-status-success-border) 55%, var(--color-border-subtle)); }
.outcome-node:focus-visible {
  outline: 2px solid var(--color-primary-400);
  outline-offset: 2px;
}
.outcome-node.entering {
  animation: node-enter 220ms cubic-bezier(0.2, 0.8, 0.2, 1) both;
}
@keyframes node-enter {
  from {
    opacity: 0;
    transform: translateY(11px) scale(0.975);
  }
  to {
    opacity: 1;
    transform: translateY(0) scale(1);
  }
}

.node-head {
  display: flex;
  align-items: flex-start;
  gap: 8px;
  padding: 12px 12px 9px;
}
.node-order {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 27px;
  height: 27px;
  flex: none;
  border: 1px solid var(--color-border-subtle);
  border-radius: 7px;
  background: var(--color-bg-panel-soft);
  color: var(--color-text-quaternary);
  font-family: var(--font-family-mono);
  font-size: 9px;
}
.node-icon {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 27px;
  height: 27px;
  flex: none;
  border-radius: 7px;
  background: var(--color-primary-soft);
  color: var(--color-primary-400);
}
.node-title { min-width: 0; flex: 1; }
.node-title h3 {
  margin: 0;
  overflow: hidden;
  color: var(--color-text-primary);
  font-size: 14px;
  line-height: 1.3;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.state-pill {
  display: inline-flex;
  align-items: center;
  gap: 3px;
  flex: none;
  padding: 2px 7px;
  border-radius: 999px;
  background: var(--color-bg-panel-soft);
  color: var(--color-text-quaternary);
  font-size: 9.5px;
  white-space: nowrap;
}
.state-pill.running,
.state-pill.checking,
.state-pill.repairing { background: var(--color-primary-soft); color: var(--color-primary-300); }
.state-pill.awaiting { background: var(--color-status-warning-soft); color: var(--color-warning-400); }
.state-pill.passed { background: var(--color-status-success-soft); color: var(--color-success-400); }
.state-pill.failed { background: var(--color-status-error-soft); color: var(--color-error-400); }
.state-dot { width: 4px; height: 4px; border-radius: 50%; background: currentColor; }

.node-goal {
  display: -webkit-box;
  overflow: hidden;
  margin: 0;
  padding: 0 12px;
  color: var(--color-text-secondary);
  font-size: 11px;
  line-height: 1.55;
  -webkit-box-orient: vertical;
  -webkit-line-clamp: 2;
}

.deliverable-row {
  display: flex;
  align-items: center;
  gap: 5px;
  min-width: 0;
  margin: 8px 12px 0;
  color: var(--color-text-tertiary);
  font-size: 10px;
}
.deliverable-row svg { flex: none; color: var(--color-text-quaternary); }
.deliverable-label { flex: none; color: var(--color-text-quaternary); }
.deliverable-name {
  overflow: hidden;
  color: var(--color-text-secondary);
  font-family: var(--font-family-mono);
  text-overflow: ellipsis;
  white-space: nowrap;
}
.node-duration {
  flex: none;
  color: var(--color-text-quaternary);
  font-family: var(--font-family-mono);
}

.gate-panel {
  margin: 10px 12px 0;
  padding: 8px;
  border: 1px solid var(--color-border-subtle);
  border-radius: 8px;
  background: var(--color-bg-panel-soft);
}
.gate-head {
  display: flex;
  align-items: center;
  gap: 5px;
  color: var(--color-text-tertiary);
  font-size: 9.5px;
}
.gate-head svg { color: var(--color-primary-400); }
.gate-count {
  margin-left: auto;
  color: var(--color-text-secondary);
  font-family: var(--font-family-mono);
  font-size: 9.5px;
}
.gate-count.failed { color: var(--color-error-400); }
.gate-chips {
  display: flex;
  flex-wrap: wrap;
  gap: 4px;
  margin-top: 6px;
}
.gate-chip {
  display: inline-flex;
  align-items: center;
  gap: 3px;
  max-width: 100%;
  padding: 2px 5px;
  border: 1px solid var(--color-border-subtle);
  border-radius: 4px;
  color: var(--color-text-tertiary);
  font-size: 8.5px;
  line-height: 1.35;
  white-space: normal;
}
.gate-chip.pass { border-color: color-mix(in srgb, var(--color-status-success-border) 60%, var(--color-border-subtle)); color: var(--color-success-400); }
.gate-chip.fail { border-color: var(--color-status-error-border); color: var(--color-error-400); }
.gate-dot { width: 3px; height: 3px; border-radius: 50%; background: var(--color-text-quaternary); }
.gate-more { align-self: center; color: var(--color-text-quaternary); font-family: var(--font-family-mono); font-size: 8.5px; }
.gate-track { display: none; }
.gate-seg {
  display: block;
  height: 3px;
  flex: 1;
  border-radius: 2px;
  background: var(--color-border-subtle);
}
.gate-seg.pass { background: var(--color-success-500); }
.gate-seg.fail { background: var(--color-error-500); }

.node-artifacts {
  display: flex;
  flex-wrap: wrap;
  gap: 4px;
  margin: 9px 12px 0;
}
.node-artifact {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  max-width: 100%;
  min-width: 0;
  padding: 4px 6px;
  border: 1px solid var(--color-border-subtle);
  border-radius: 5px;
  background: var(--color-bg-panel-soft);
  color: var(--color-text-tertiary);
  font-size: 9px;
  text-align: left;
}
.node-artifact:hover { border-color: var(--color-primary-border); color: var(--color-primary-300); }
.artifact-icon { display: inline-flex; flex: none; color: var(--color-primary-400); }
.artifact-name { overflow: hidden; max-width: 130px; text-overflow: ellipsis; white-space: nowrap; }
.artifact-more { align-self: center; color: var(--color-text-quaternary); font-family: var(--font-family-mono); font-size: 8.5px; }

.node-approval {
  display: flex;
  align-items: center;
  gap: 7px;
  margin: 10px 12px 0;
  padding: 8px;
  border: 1px solid var(--color-status-warning-border);
  border-radius: 8px;
  background: var(--color-status-warning-soft);
}
.node-approval > div { display: flex; flex-direction: column; gap: 2px; min-width: 0; flex: 1; }
.node-approval strong { color: var(--color-warning-300); font-size: 10px; }
.node-approval span { color: var(--color-text-tertiary); font-size: 8.5px; }
.node-approve,
.node-ghost,
.node-repair {
  display: inline-flex;
  align-items: center;
  gap: 3px;
  flex: none;
  padding: 4px 6px;
  border-radius: 5px;
  font-size: 9px;
  white-space: nowrap;
}
.node-approve { background: var(--color-primary-500); color: var(--color-text-inverse); font-weight: 700; }
.node-approve:hover { background: var(--color-primary-400); }
.node-ghost { border: 1px solid var(--color-border-subtle); color: var(--color-text-secondary); background: transparent; }
.node-ghost:hover { border-color: var(--color-primary-border); color: var(--color-primary-300); }

.node-exception {
  margin: 10px 12px 0;
  padding: 8px;
  border: 1px solid var(--color-status-error-border);
  border-radius: 8px;
  background: color-mix(in srgb, var(--color-status-error-soft) 70%, transparent);
}
.exception-title { display: flex; align-items: center; gap: 5px; color: var(--color-error-400); font-size: 10px; }
.node-exception p { margin: 4px 0 0; color: var(--color-text-tertiary); font-size: 9px; line-height: 1.5; }
.exception-actions { display: flex; flex-wrap: wrap; gap: 4px; margin-top: 6px; }
.node-repair { background: var(--color-status-error-soft); color: var(--color-error-300); border: 1px solid var(--color-status-error-border); }
.node-repair:hover { background: var(--color-status-error-border); }

.node-foot {
  display: flex;
  align-items: center;
  justify-content: flex-end;
  gap: 6px;
  min-height: 30px;
  margin-top: 10px;
  padding: 6px 12px;
  border-top: 1px solid var(--color-border-subtle);
}
.node-note {
  display: inline-flex;
  align-items: center;
  gap: 3px;
  min-width: 0;
  margin-right: auto;
  overflow: hidden;
  color: var(--color-text-quaternary);
  font-size: 8.5px;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.repair-mark { display: inline-flex; align-items: center; gap: 2px; color: var(--color-success-400); }
.node-detail {
  display: inline-flex;
  align-items: center;
  gap: 1px;
  flex: none;
  padding: 2px 3px;
  color: var(--color-text-tertiary);
  font-size: 9px;
  background: transparent;
}
.node-detail:hover { color: var(--color-primary-300); }

.outcome-port {
  width: 10px !important;
  height: 10px !important;
  border: 1.5px solid var(--color-bg-panel) !important;
  border-radius: 50% !important;
  background: var(--color-primary-400) !important;
  box-shadow: 0 0 0 1px var(--color-primary-500);
}
.outcome-port-in { background: var(--color-text-tertiary) !important; box-shadow: 0 0 0 1px var(--color-border-default); }
.spin { animation: spin 1s linear infinite; }
@keyframes spin { to { transform: rotate(360deg); } }
@media (max-width: 720px) {
  .outcome-node { width: 268px; }
  .node-head { gap: 6px; padding: 10px 10px 7px; }
  .node-order,
  .node-icon { width: 24px; height: 24px; }
  .node-title h3 { font-size: 13px; }
  .node-goal {
    -webkit-line-clamp: 1;
    padding: 0 10px;
    font-size: 10.5px;
  }
  .deliverable-row { margin: 6px 10px 0; font-size: 9.5px; }
  .deliverable-label,
  .node-duration { display: none; }
  .gate-panel {
    display: flex;
    align-items: center;
    gap: 7px;
    margin: 8px 10px 0;
    padding: 0;
    border: 0;
    background: transparent;
  }
  .gate-head { flex: none; gap: 4px; font-size: 9px; }
  .gate-head svg { width: 11px; height: 11px; }
  .gate-count { margin-left: 0; font-size: 9px; }
  .gate-chips { display: none; }
  .gate-track {
    display: flex;
    align-items: center;
    flex: 1;
    gap: 2px;
    min-width: 24px;
  }
  .node-artifacts { display: none; }
  .node-approval,
  .node-exception { margin: 8px 10px 0; padding: 7px; }
  .node-foot { margin-top: 8px; padding: 5px 10px; }
  .node-note { font-size: 8px; }
}
@media (prefers-reduced-motion: reduce) {
  .outcome-node, .node-artifact, .node-approve, .node-ghost, .node-repair { transition: none; }
  .outcome-node.entering { animation: none; }
  .spin { animation: none; }
}
</style>
