<!-- features/outcome/components/RunInspector.vue — 运行概览：进度、验收、成果与例外控制 -->
<template>
  <aside class="inspector">
    <header class="inspector-head">
      <div>
        <div class="inspector-kicker"><Gauge :size="13" />本次运行</div>
        <h3>{{ phaseTitle }}</h3>
      </div>
      <span class="phase-pill" :class="phase">{{ phaseLabel }}</span>
    </header>

    <div class="progress-block">
      <div class="progress-meta">
        <span>{{ passedNodes }} / {{ plan.nodes.length }} 节点</span>
        <span>{{ gatePassed }} / {{ gateTotal }} 验收点</span>
      </div>
      <div class="progress-track">
        <span class="progress-fill" :class="phase" :style="{ width: `${progressPercent}%` }"></span>
      </div>
      <div class="progress-note">{{ progressNote }}</div>
    </div>

    <div class="metric-grid">
      <div class="metric">
        <span class="metric-k">节点</span>
        <strong>{{ passedNodes }}<small>/{{ plan.nodes.length }}</small></strong>
      </div>
      <div class="metric">
        <span class="metric-k">验收点</span>
        <strong>{{ gatePassed }}<small>/{{ gateTotal }}</small></strong>
      </div>
      <div class="metric">
        <span class="metric-k">自主级别</span>
        <strong class="metric-small">{{ autonomyLabel }}</strong>
      </div>
    </div>

    <div v-if="artifacts.length" class="section">
      <div class="section-head">
        <PackageCheck :size="13" />
        <span>已产出</span>
        <span class="section-count">{{ artifacts.length }}</span>
      </div>
      <div class="artifact-list">
        <button v-for="artifact in artifacts" :key="artifact.id" class="side-artifact" type="button" @click="emit('preview', artifact)">
          <span class="side-artifact-icon">
            <Presentation v-if="artifact.kind === 'pptx'" :size="13" />
            <Library v-else-if="artifact.kind === 'pdf-set'" :size="13" />
            <Braces v-else-if="artifact.kind === 'json'" :size="13" />
            <FileText v-else :size="13" />
          </span>
          <span class="side-artifact-name">{{ artifact.name }}</span>
          <Eye :size="12" class="side-artifact-eye" />
        </button>
      </div>
    </div>

    <div class="section">
      <div class="section-head">
        <ShieldCheck :size="13" />
        <span>边界与预算</span>
      </div>
      <div class="fact-row">
        <Cloud :size="12" />
        <span>公开资料检索</span>
        <em>云端</em>
      </div>
      <div class="fact-row">
        <HardDrive :size="12" />
        <span>正文 / PPT / 附件</span>
        <em>本地</em>
      </div>
      <div class="fact-row">
        <Clock3 :size="12" />
        <span>预算</span>
        <em>{{ plan.contract.budget }}</em>
      </div>
      <p class="privacy-copy">{{ plan.privacy }}</p>
    </div>

    <footer class="inspector-foot">
      <Info :size="11" />
      <span>交互预览：执行器未接入，当前不产生真实费用。</span>
    </footer>
  </aside>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import {
  Braces,
  Cloud,
  Clock3,
  Eye,
  FileText,
  Gauge,
  HardDrive,
  Info,
  Library,
  PackageCheck,
  Presentation,
  ShieldCheck,
} from 'lucide-vue-next'
import type { ArtifactRef, AutonomyMode, OutcomeException, OutcomePhase, OutcomePlan } from '../types'

defineOptions({ name: 'RunInspector' })

const props = defineProps<{
  plan: OutcomePlan
  phase: OutcomePhase
  activeNodeId: string | null
  exception: OutcomeException | null
  autonomy: AutonomyMode
  gatePassed: number
  gateTotal: number
  runDuration?: number
}>()

const emit = defineEmits<{
  (e: 'preview', artifact: ArtifactRef): void
}>()

const passedNodes = computed(() => props.plan.nodes.filter(node => node.state === 'passed').length)
const artifacts = computed(() => props.plan.nodes.flatMap(node => node.artifacts))
const gateTotal = computed(() => props.gateTotal || props.plan.gateCount)
const progressPercent = computed(() => {
  if (props.phase === 'done') return 100
  const total = props.plan.nodes.length || 1
  const checking = props.plan.nodes.some(node => node.state === 'checking') ? 0.4 : 0
  return Math.min(99, Math.round(((passedNodes.value + checking) / total) * 100))
})

const autonomyLabel = computed(() => {
  const labels: Record<AutonomyMode, string> = {
    auto: '全自动',
    checkpoints: '关键点确认',
    step: '逐步确认',
  }
  return labels[props.autonomy]
})

const phaseLabel = computed(() => {
  const labels: Record<OutcomePhase, string> = {
    idle: '待开始',
    ready: '待开跑',
    running: '执行中',
    awaiting: '待确认',
    exception: '异常',
    done: '已完成',
  }
  return labels[props.phase]
})

const phaseTitle = computed(() => {
  const labels: Record<OutcomePhase, string> = {
    idle: '还没有开始',
    ready: '计划已就绪',
    running: activeNodeTitle.value || '节点正在执行',
    awaiting: '有一个节点等你确认',
    exception: props.exception?.title || '验收未通过',
    done: '成果已交付',
  }
  return labels[props.phase]
})

const activeNodeTitle = computed(() => {
  const node = props.plan.nodes.find(item => item.id === props.activeNodeId)
  return node?.title || ''
})

const progressNote = computed(() => {
  if (props.phase === 'ready') return `预计 ${props.plan.estimatedLabel}；开跑后自动往下走。`
  if (props.phase === 'done') return `用时 ${props.runDuration ?? 0}s；所有节点验收通过。`
  if (props.phase === 'exception') return '下游已暂停；上游成果保留，可只重跑失败节点。'
  if (props.phase === 'awaiting') return '验收已通过，等你点“通过并继续”。'
  if (props.phase === 'running') return `当前：${activeNodeTitle.value || '准备中'}；其余节点不会偷跑。`
  return ''
})
</script>

<style scoped>
.inspector {
  position: sticky;
  top: 84px;
  align-self: start;
  min-width: 0;
  border: 1px solid var(--color-border-subtle);
  border-radius: 16px;
  background:
    linear-gradient(160deg, color-mix(in srgb, var(--color-primary-500) 5%, transparent), transparent 45%),
    var(--color-bg-panel);
  box-shadow: var(--shadow-panel);
  overflow: hidden;
}
.inspector-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 10px;
  padding: 13px 14px 10px;
}
.inspector-kicker {
  display: flex;
  align-items: center;
  gap: 5px;
  color: var(--color-text-quaternary);
  font-size: 10px;
  letter-spacing: 0.05em;
  text-transform: uppercase;
}
.inspector-head h3 {
  margin: 4px 0 0;
  color: var(--color-text-primary);
  font-size: 15px;
  line-height: 1.35;
}
.phase-pill {
  flex: none;
  padding: 3px 8px;
  border-radius: 999px;
  background: var(--color-bg-panel-soft);
  color: var(--color-text-tertiary);
  font-size: 10px;
}
.phase-pill.running { background: var(--color-primary-soft); color: var(--color-primary-300); }
.phase-pill.awaiting { background: var(--color-status-warning-soft); color: var(--color-warning-400); }
.phase-pill.exception { background: var(--color-status-error-soft); color: var(--color-error-300); }
.phase-pill.done { background: var(--color-status-success-soft); color: var(--color-success-400); }

.progress-block { padding: 2px 14px 13px; }
.progress-meta {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 6px;
  color: var(--color-text-quaternary);
  font-family: var(--font-family-mono);
  font-size: 9.5px;
}
.progress-track {
  height: 5px;
  margin-top: 6px;
  overflow: hidden;
  border-radius: 999px;
  background: var(--color-bg-panel-soft);
}
.progress-fill {
  display: block;
  height: 100%;
  border-radius: inherit;
  background: var(--color-primary-500);
  transition: width var(--transition-slow);
}
.progress-fill.exception { background: var(--color-error-500); }
.progress-fill.done { background: var(--color-success-500); }
.progress-note { margin-top: 6px; color: var(--color-text-quaternary); font-size: 10px; line-height: 1.5; }

.metric-grid {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 1px;
  margin: 0 12px;
  border: 1px solid var(--color-border-subtle);
  border-radius: 8px;
  overflow: hidden;
  background: var(--color-border-subtle);
}
.metric {
  display: flex;
  flex-direction: column;
  gap: 3px;
  min-width: 0;
  padding: 8px 9px;
  background: var(--color-bg-panel-soft);
}
.metric-k { color: var(--color-text-quaternary); font-size: 9.5px; }
.metric strong { color: var(--color-text-primary); font-family: var(--font-family-mono); font-size: 16px; font-weight: 600; }
.metric strong small { color: var(--color-text-quaternary); font-size: 10px; font-weight: 400; }
.metric-small { font-family: var(--font-family-sans) !important; font-size: 10.5px !important; font-weight: 500 !important; }

.section { padding: 13px 14px 0; }
.section-head {
  display: flex;
  align-items: center;
  gap: 5px;
  color: var(--color-text-tertiary);
  font-size: 10.5px;
  font-weight: 600;
}
.section-count { margin-left: auto; color: var(--color-text-quaternary); font-family: var(--font-family-mono); font-size: 9px; }
.artifact-list { display: flex; flex-direction: column; gap: 4px; margin-top: 7px; }
.side-artifact {
  display: flex;
  align-items: center;
  gap: 6px;
  min-width: 0;
  padding: 5px 6px;
  border: 1px solid var(--color-border-subtle);
  border-radius: 6px;
  background: var(--color-bg-panel-soft);
  color: var(--color-text-secondary);
  text-align: left;
}
.side-artifact:hover { border-color: var(--color-primary-border); background: var(--color-primary-soft); }
.side-artifact-icon { display: inline-flex; color: var(--color-primary-400); flex: none; }
.side-artifact-name { flex: 1; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; font-size: 10.5px; }
.side-artifact-eye { color: var(--color-primary-300); flex: none; }

.fact-row {
  display: flex;
  align-items: center;
  gap: 5px;
  margin-top: 6px;
  color: var(--color-text-tertiary);
  font-size: 10.5px;
}
.fact-row svg { color: var(--color-text-quaternary); }
.fact-row em { margin-left: auto; color: var(--color-primary-300); font-style: normal; font-size: 10px; }
.privacy-copy { margin: 7px 0 0; color: var(--color-text-quaternary); font-size: 9.5px; line-height: 1.5; }

.inspector-foot {
  display: flex;
  align-items: flex-start;
  gap: 5px;
  margin-top: 13px;
  padding: 9px 14px 11px;
  border-top: 1px solid var(--color-border-subtle);
  color: var(--color-text-quaternary);
  font-size: 9px;
  line-height: 1.45;
}

@media (max-width: 1100px) {
  .inspector { position: static; }
}
@media (max-width: 720px) {
  .metric-grid { margin: 0 10px; }
  .metric { padding: 7px 6px; }
  .metric strong { font-size: 14px; }
  .section { padding: 11px 12px 0; }
}
@media (prefers-reduced-motion: reduce) {
  .progress-fill { transition: none; }
}
</style>
