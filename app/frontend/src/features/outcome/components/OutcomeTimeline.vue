<!-- features/outcome/components/OutcomeTimeline.vue — 链式节点执行、验收门与人工放行 -->
<template>
  <section class="timeline">
    <header class="timeline-head">
      <div class="timeline-kicker">
        <Layers3 :size="14" />
        <span>执行链</span>
        <span class="timeline-count">{{ passedCount }} / {{ plan.nodes.length }} 节点通过</span>
      </div>
      <span class="timeline-state" :class="phase">{{ phaseLabel }}</span>
    </header>

    <div class="timeline-body">
      <article
        v-for="node in plan.nodes"
        :key="node.id"
        class="node"
        :class="[node.state, { 'is-current': node.id === activeNodeId }]"
      >
        <div class="node-rail">
          <span class="node-dot">
            <Loader2 v-if="node.state === 'running' || node.state === 'checking' || node.state === 'repairing'" :size="13" class="spin" />
            <Check v-else-if="node.state === 'passed'" :size="12" />
            <XCircle v-else-if="node.state === 'failed'" :size="12" />
            <Clock3 v-else-if="node.state === 'awaiting'" :size="12" />
            <span v-else>{{ String(node.order).padStart(2, '0') }}</span>
          </span>
          <span v-if="node.order < plan.nodes.length" class="node-line"></span>
        </div>

        <div class="node-main">
          <div class="node-head">
            <div class="node-title-row">
              <span class="node-icon"><Library v-if="node.kind === 'research'" :size="15" /><FileText v-else-if="node.kind === 'writing'" :size="15" /><Presentation v-else-if="node.kind === 'slides'" :size="15" /><ListChecks v-else :size="15" /></span>
              <div>
                <div class="node-eyebrow">NODE {{ String(node.order).padStart(2, '0') }}</div>
                <h3>{{ node.title }}</h3>
              </div>
              <span class="node-state" :class="node.state">{{ stateLabel(node.state) }}</span>
            </div>
            <p class="node-goal">{{ node.goal }}</p>
            <div class="node-deliverable">
              <span class="tiny-label">交付</span>
              <span>{{ node.deliverable }}</span>
              <span v-if="node.durationMs !== undefined" class="node-time">{{ node.durationMs }}s</span>
              <span v-if="node.repairNote" class="node-repaired"><Check :size="11" />{{ node.repairNote }}</span>
            </div>
          </div>

          <div class="gate-row">
            <span class="gate-label"><ShieldCheck :size="12" />验收门</span>
            <span
              v-for="check in (node.report?.checks || node.gateChecks)"
              :key="check.id"
              class="gate-chip"
              :class="check.status"
              :title="check.evidence || check.label"
            >
              <Check v-if="check.status === 'pass'" :size="10" />
              <X v-else-if="check.status === 'fail'" :size="10" />
              <span v-else class="gate-dot"></span>
              {{ check.label }}
            </span>
            <span v-if="node.report" class="gate-sum">{{ node.report.passed }}/{{ node.report.total }}</span>
          </div>

          <div v-if="node.artifacts.length" class="artifacts">
            <button
              v-for="artifact in node.artifacts"
              :key="artifact.id"
              type="button"
              class="artifact"
              @click="emit('preview', artifact)"
            >
              <span class="artifact-icon">
                <Presentation v-if="artifact.kind === 'pptx'" :size="16" />
                <Library v-else-if="artifact.kind === 'pdf-set'" :size="16" />
                <Braces v-else-if="artifact.kind === 'json'" :size="16" />
                <FileText v-else :size="16" />
              </span>
              <span class="artifact-text">
                <span class="artifact-name">{{ artifact.name }}</span>
                <span class="artifact-meta">{{ artifact.meta }} · {{ artifact.sizeLabel }}</span>
              </span>
              <span class="artifact-open"><Eye :size="13" />预览</span>
            </button>
          </div>

          <div v-if="node.state === 'awaiting'" class="approval">
            <div class="approval-icon"><CheckCircle2 :size="17" /></div>
            <div class="approval-copy">
              <strong>节点已产出，验收通过</strong>
              <span>{{ node.deliverable }} 已生成。你看一眼，确认后才会进入下一节点。</span>
            </div>
            <div class="approval-actions">
              <button v-if="node.artifacts.length" class="ghost-btn" type="button" @click="emit('preview', node.artifacts[0])">先看看</button>
              <button class="approve-btn" type="button" @click="emit('approve')">通过并继续<ArrowRight :size="13" /></button>
            </div>
          </div>

          <div v-if="exception && exception.nodeId === node.id" class="exception">
            <div class="exception-head">
              <span class="exception-icon"><AlertTriangle :size="16" /></span>
              <div>
                <strong>{{ exception.title }}</strong>
                <span>第 {{ exception.attempt }} 次验收 · 下游节点已暂停</span>
              </div>
            </div>
            <p class="exception-message">{{ exception.message }}</p>
            <div class="exception-checks">
              <div v-for="check in exception.checks" :key="check.id" class="exception-check">
                <X :size="12" />
                <span>{{ check.label }}</span>
                <em>{{ check.evidence }}</em>
              </div>
            </div>
            <div class="exception-actions">
              <button class="repair-btn" type="button" @click="emit('repair')">
                <Wand2 :size="13" />
                {{ exception.repairLabel }}
              </button>
              <button class="ghost-btn" type="button" @click="emit('rerun')">
                <RotateCcw :size="12" />
                只重跑本节点
              </button>
            </div>
            <div class="exception-note">上游成果保留；重跑只影响本节点与下游，不会重新找一遍文献。</div>
          </div>
        </div>
      </article>
    </div>
  </section>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import {
  AlertTriangle,
  ArrowRight,
  Braces,
  Check,
  CheckCircle2,
  Clock3,
  Eye,
  FileText,
  Layers3,
  Library,
  ListChecks,
  Loader2,
  Presentation,
  RotateCcw,
  ShieldCheck,
  Wand2,
  X,
  XCircle,
} from 'lucide-vue-next'
import type { ArtifactRef, NodeState, OutcomeException, OutcomePhase, OutcomePlan } from '../types'

defineOptions({ name: 'OutcomeTimeline' })

const props = defineProps<{
  plan: OutcomePlan
  phase: OutcomePhase
  activeNodeId: string | null
  exception: OutcomeException | null
}>()

const emit = defineEmits<{
  (e: 'approve'): void
  (e: 'repair'): void
  (e: 'rerun'): void
  (e: 'preview', artifact: ArtifactRef): void
}>()

const passedCount = computed(() => props.plan.nodes.filter(node => node.state === 'passed').length)

const phaseLabel = computed(() => {
  const labels: Record<OutcomePhase, string> = {
    idle: '待开跑',
    ready: '待开跑',
    running: '自动执行中',
    awaiting: '等你确认',
    exception: '需要处理',
    done: '全部通过',
  }
  return labels[props.phase]
})

function stateLabel(state: NodeState): string {
  const labels: Record<NodeState, string> = {
    queued: '等待',
    running: '执行中',
    checking: '验收中',
    awaiting: '待确认',
    passed: '已通过',
    failed: '未通过',
    repairing: '修复中',
  }
  return labels[state]
}
</script>

<style scoped>
.timeline {
  display: block;
  width: 100%;
  min-width: 0;
  border: 1px solid var(--color-border-subtle);
  border-radius: 16px;
  background: var(--color-bg-panel);
  box-shadow: var(--shadow-panel);
}
.timeline-head {
  display: flex;
  width: 100%;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  padding: 12px 16px;
  border-bottom: 1px solid var(--color-border-subtle);
}
.timeline-kicker {
  display: inline-flex;
  align-items: center;
  gap: 7px;
  color: var(--color-text-primary);
  font-size: 12px;
  font-weight: 700;
}
.timeline-kicker svg { color: var(--color-primary-400); }
.timeline-count { color: var(--color-text-quaternary); font-size: 10.5px; font-weight: 400; }
.timeline-state {
  padding: 3px 8px;
  border-radius: 999px;
  background: var(--color-bg-panel-soft);
  color: var(--color-text-tertiary);
  font-size: 10.5px;
}
.timeline-state.running { color: var(--color-primary-300); background: var(--color-primary-soft); }
.timeline-state.awaiting { color: var(--color-warning-400); background: var(--color-status-warning-soft); }
.timeline-state.exception { color: var(--color-error-400); background: var(--color-status-error-soft); }
.timeline-state.done { color: var(--color-success-400); background: var(--color-status-success-soft); }

.timeline-body { padding: 14px 16px 8px; }
.node {
  display: flex;
  gap: 10px;
  min-width: 0;
  padding-bottom: 16px;
}
.node-rail { display: flex; width: 24px; flex: none; flex-direction: column; align-items: center; }
.node-dot {
  display: flex;
  align-items: center;
  justify-content: center;
  width: 22px;
  height: 22px;
  border: 1px solid var(--color-border-subtle);
  border-radius: 50%;
  background: var(--color-bg-panel-soft);
  color: var(--color-text-quaternary);
  font-family: var(--font-family-mono);
  font-size: 9px;
  flex: none;
}
.node.running .node-dot,
.node.checking .node-dot,
.node.repairing .node-dot { border-color: var(--color-primary-border); color: var(--color-primary-400); }
.node.passed .node-dot { border-color: var(--color-status-success-border); background: var(--color-status-success-soft); color: var(--color-success-400); }
.node.failed .node-dot { border-color: var(--color-status-error-border); background: var(--color-status-error-soft); color: var(--color-error-400); }
.node.awaiting .node-dot { border-color: var(--color-status-warning-border); background: var(--color-status-warning-soft); color: var(--color-warning-400); }
.node-line { width: 1px; flex: 1; margin: 4px 0 0; background: var(--color-border-subtle); }
.node:last-child .node-line { display: none; }

.node-main {
  min-width: 0;
  flex: 1;
  border: 1px solid var(--color-border-subtle);
  border-radius: 11px;
  background: var(--color-bg-panel-soft);
  transition: border-color var(--transition-fast), background var(--transition-fast);
}
.node-main:hover { border-color: var(--color-primary-border); }
.node.running .node-main,
.node.checking .node-main { border-color: var(--color-primary-border); background: color-mix(in srgb, var(--color-primary-soft) 45%, var(--color-bg-panel-soft)); }
.node.awaiting .node-main { border-color: var(--color-status-warning-border); }
.node.failed .node-main { border-color: var(--color-status-error-border); }
.node.passed .node-main { border-color: color-mix(in srgb, var(--color-status-success-border) 50%, var(--color-border-subtle)); }

.node-head { padding: 12px 13px 9px; }
.node-title-row { display: flex; align-items: flex-start; gap: 8px; min-width: 0; }
.node-icon {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 28px;
  height: 28px;
  flex: none;
  border-radius: 7px;
  background: var(--color-primary-soft);
  color: var(--color-primary-400);
}
.node-eyebrow {
  color: var(--color-text-quaternary);
  font-family: var(--font-family-mono);
  font-size: 9px;
  letter-spacing: 0.08em;
}
.node h3 {
  margin: 1px 0 0;
  color: var(--color-text-primary);
  font-size: 14px;
  line-height: 1.3;
}
.node-state {
  margin-left: auto;
  flex: none;
  padding: 2px 7px;
  border-radius: 999px;
  background: var(--color-bg-panel);
  color: var(--color-text-quaternary);
  font-size: 10px;
}
.node-state.running,
.node-state.checking,
.node-state.repairing { color: var(--color-primary-300); background: var(--color-primary-soft); }
.node-state.awaiting { color: var(--color-warning-400); background: var(--color-status-warning-soft); }
.node-state.passed { color: var(--color-success-400); background: var(--color-status-success-soft); }
.node-state.failed { color: var(--color-error-400); background: var(--color-status-error-soft); }
.node-goal {
  margin: 7px 0 0;
  color: var(--color-text-secondary);
  font-size: 11.5px;
  line-height: 1.6;
}
.node-deliverable {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 5px;
  margin-top: 7px;
  color: var(--color-text-tertiary);
  font-size: 10.5px;
}
.tiny-label { color: var(--color-text-quaternary); }
.node-deliverable > span:nth-child(2) { font-family: var(--font-family-mono); color: var(--color-text-secondary); }
.node-time { color: var(--color-text-quaternary); font-family: var(--font-family-mono); }
.node-repaired {
  display: inline-flex;
  align-items: center;
  gap: 3px;
  color: var(--color-success-400);
  font-size: 10px;
}

.gate-row {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 5px;
  padding: 8px 13px;
  border-top: 1px solid var(--color-border-subtle);
}
.gate-label {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  color: var(--color-text-quaternary);
  font-size: 10px;
  margin-right: 2px;
}
.gate-chip {
  display: inline-flex;
  align-items: center;
  gap: 3px;
  padding: 2px 6px;
  border: 1px solid var(--color-border-subtle);
  border-radius: 999px;
  color: var(--color-text-tertiary);
  font-size: 10px;
  line-height: 1.45;
}
.gate-chip.pass { border-color: var(--color-status-success-border); color: var(--color-success-400); background: var(--color-status-success-soft); }
.gate-chip.fail { border-color: var(--color-status-error-border); color: var(--color-error-400); background: var(--color-status-error-soft); }
.gate-dot { width: 4px; height: 4px; border-radius: 50%; background: var(--color-text-quaternary); }
.gate-sum { margin-left: auto; color: var(--color-text-quaternary); font-family: var(--font-family-mono); font-size: 9.5px; }

.artifacts {
  display: flex;
  flex-wrap: wrap;
  gap: 7px;
  padding: 9px 13px;
  border-top: 1px solid var(--color-border-subtle);
}
.artifact {
  display: flex;
  align-items: center;
  gap: 7px;
  min-width: 0;
  max-width: 100%;
  padding: 6px 8px;
  border: 1px solid var(--color-border-subtle);
  border-radius: 7px;
  background: var(--color-bg-panel);
  color: var(--color-text-secondary);
  text-align: left;
  transition: border-color var(--transition-fast), background var(--transition-fast);
}
.artifact:hover { border-color: var(--color-primary-border); background: var(--color-primary-soft); }
.artifact-icon { display: inline-flex; color: var(--color-primary-400); flex: none; }
.artifact-text { display: flex; flex-direction: column; min-width: 0; gap: 1px; }
.artifact-name { color: var(--color-text-primary); font-size: 11px; font-weight: 600; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.artifact-meta { color: var(--color-text-quaternary); font-size: 9.5px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.artifact-open {
  display: inline-flex;
  align-items: center;
  gap: 3px;
  margin-left: 3px;
  color: var(--color-primary-300);
  font-size: 10px;
  flex: none;
}

.approval {
  display: flex;
  align-items: center;
  gap: 9px;
  margin: 0 10px 10px;
  padding: 9px;
  border: 1px solid var(--color-status-warning-border);
  border-radius: 8px;
  background: color-mix(in srgb, var(--color-status-warning-soft) 65%, transparent);
}
.approval-icon { display: inline-flex; color: var(--color-warning-400); flex: none; }
.approval-copy { display: flex; flex-direction: column; gap: 2px; min-width: 0; flex: 1; }
.approval-copy strong { color: var(--color-text-primary); font-size: 11px; }
.approval-copy span { color: var(--color-text-tertiary); font-size: 10.5px; line-height: 1.45; }
.approval-actions { display: flex; align-items: center; gap: 5px; flex: none; }
.ghost-btn {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  height: 27px;
  padding: 0 8px;
  border: 1px solid var(--color-border-subtle);
  border-radius: 6px;
  background: transparent;
  color: var(--color-text-secondary);
  font-size: 10.5px;
}
.ghost-btn:hover { border-color: var(--color-primary-border); color: var(--color-primary-300); }
.approve-btn {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  height: 27px;
  padding: 0 9px;
  border-radius: 6px;
  background: var(--color-primary-500);
  color: var(--color-text-inverse);
  font-size: 10.5px;
  font-weight: 700;
  white-space: nowrap;
}
.approve-btn:hover { background: var(--color-primary-400); }

.exception {
  margin: 0 10px 10px;
  padding: 11px;
  border: 1px solid var(--color-status-error-border);
  border-radius: 9px;
  background: color-mix(in srgb, var(--color-status-error-soft) 65%, transparent);
}
.exception-head { display: flex; align-items: flex-start; gap: 8px; }
.exception-icon { display: inline-flex; color: var(--color-error-400); flex: none; margin-top: 1px; }
.exception-head strong { display: block; color: var(--color-error-300); font-size: 12px; }
.exception-head span { display: block; margin-top: 2px; color: var(--color-text-tertiary); font-size: 10px; }
.exception-message { margin: 8px 0; color: var(--color-text-secondary); font-size: 11px; line-height: 1.55; }
.exception-checks { display: flex; flex-direction: column; gap: 3px; }
.exception-check { display: flex; align-items: center; gap: 5px; color: var(--color-error-300); font-size: 10.5px; }
.exception-check em { color: var(--color-text-quaternary); font-style: normal; margin-left: auto; }
.exception-actions { display: flex; align-items: center; flex-wrap: wrap; gap: 6px; margin-top: 10px; }
.repair-btn {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  height: 28px;
  padding: 0 10px;
  border-radius: 6px;
  background: var(--color-error-500);
  color: #fff;
  font-size: 10.5px;
  font-weight: 700;
}
.repair-btn:hover { background: var(--color-error-400); }
.exception-note { margin-top: 7px; color: var(--color-text-quaternary); font-size: 9.5px; line-height: 1.5; }

.spin { animation: spin 1s linear infinite; }
@keyframes spin { to { transform: rotate(360deg); } }

@media (max-width: 720px) {
  .timeline-head { align-items: flex-start; flex-direction: column; gap: 6px; }
  .timeline-body { padding: 12px 10px 6px; }
  .node { gap: 7px; }
  .node-rail { width: 20px; }
  .node-dot { width: 20px; height: 20px; }
  .node-title-row { flex-wrap: wrap; }
  .node-state { margin-left: 0; }
  .approval { align-items: flex-start; flex-direction: column; }
  .approval-actions { width: 100%; }
  .approve-btn { flex: 1; justify-content: center; }
  .exception-head strong { font-size: 11px; }
  .exception-check { align-items: flex-start; flex-direction: column; gap: 1px; }
  .exception-check em { margin-left: 17px; }
}

@media (prefers-reduced-motion: reduce) {
  .node-main, .artifact { transition: none; }
  .spin { animation: none; }
}
</style>
