<!-- features/outcome/OutcomeView.vue — 成果编排：一个命令生成节点画布，契约、验收与例外都在画布上发生 -->
<template>
  <PageShell>
    <PageHeader
      :icon="PackageCheck"
      eyebrow="节点画布"
      title="成果编排"
    >
      <template #actions>
        <div class="autonomy-switch" role="group" aria-label="自主级别">
          <button
            v-for="mode in autonomyModes"
            :key="mode.value"
            type="button"
            class="autonomy-option"
            :class="{ active: autonomy === mode.value }"
            :disabled="!canChangeAutonomy"
            :title="mode.hint"
            @click="store.setAutonomy(mode.value)"
          >
            {{ mode.label }}
          </button>
        </div>
        <button
          v-if="plan && phase === 'ready' && plan.nodes.length"
          class="header-ghost"
          :class="{ armed: simulateFailure }"
          type="button"
          :title="simulateFailure ? '取消本次异常演练' : '用演示数据触发一次材料验收失败'"
          aria-label="异常演练"
          @click="simulateFailure ? store.disarmFailure() : store.armFailure()"
        >
          <AlertTriangle :size="13" />
          <span>{{ simulateFailure ? '异常已安排' : '异常演练' }}</span>
        </button>
        <button v-if="plan || prompt" class="header-ghost" type="button" title="清空当前成果编排" aria-label="重置" @click="resetAll">
          <RotateCcw :size="13" />
          <span>重置</span>
        </button>
      </template>
    </PageHeader>

    <div class="outcome-stage">
      <section v-if="!plan" class="empty-stage">
        <div class="stage-intro">
          <h2>一句话，生成整张节点画布。</h2>
        </div>

        <OutcomeComposer
          :prompt="prompt"
          :files="files"
          :planning="false"
          @update:prompt="store.setPrompt"
          @files="store.addFiles"
          @remove-file="store.removeFile"
          @submit="buildPlan"
        />

        <div class="principles-strip" aria-label="编排原则">
          <span><Wand2 :size="13" />自动补契约</span>
          <span><ShieldCheck :size="13" />自动验收</span>
          <span><CircleHelp :size="13" />例外才停</span>
        </div>
      </section>

      <section v-else-if="plan.nodes.length === 0" class="clarify-stage">
        <div class="clarify-head">
          <div class="clarify-kicker"><CircleHelp :size="14" />还差一个关键判断</div>
          <h2>先确认交付类型，再生成节点。</h2>
          <p>没听懂时不替你猜；补上这一个选择，画布才会出现。</p>
        </div>
        <PlanReceipt
          :plan="plan"
          :phase="phase"
          :can-run="canRun"
          :show-chain="false"
          :show-actions="true"
          @run="startRun"
          @edit="editPlan"
          @answer="onAnswer"
        />
      </section>

      <template v-else>
        <OutcomePlanBar
          :plan="plan"
          :phase="phase"
          :can-run="canRun"
          :pending-count="pendingQuestionCount"
          :building="planBuilding"
          @open-contract="planDrawerOpen = true"
          @run="startRun"
          @edit="editPlan"
        />

        <div v-if="pendingQuestionCount" class="contract-alert">
          <span class="alert-mark"><CircleHelp :size="13" /></span>
          <span>还有 {{ pendingQuestionCount }} 个问题会影响成果，补齐后才能开跑。</span>
          <button type="button" @click="planDrawerOpen = true">补齐契约</button>
        </div>

        <div class="canvas-stage">
          <OutcomeCanvas
            :plan="plan"
            :phase="phase"
            :active-node-id="activeNodeId"
            :exception="exception"
            :selected-node-id="selectedNodeId"
            :building="planBuilding"
            :reveal-count="revealedNodeCount"
            @preview="openPreview"
            @approve="store.approveCurrent"
            @repair="store.repairException"
            @rerun="store.rerunFailedNode"
            @select="selectedNodeId = $event"
            @pane-click="selectedNodeId = null"
          />

          <div class="canvas-status" aria-live="polite">
            <div class="status-main">
              <span class="status-dot" :class="planBuilding ? 'building' : phase"></span>
              <strong>{{ phaseTitle }}</strong>
              <span v-if="planBuilding" class="status-counts">
                {{ revealedNodeCount }}/{{ plan.nodes.length }} 节点 · {{ plan.gateCount }} 验收点已挂载
              </span>
              <span v-else class="status-counts">{{ completedNodes }}/{{ plan.nodes.length }} 节点 · {{ gateSummary.passed }}/{{ gateTotal }} 验收</span>
            </div>
            <div class="status-progress" aria-hidden="true">
              <span
                :class="planBuilding ? 'building' : phase"
                :style="planBuilding ? undefined : { width: `${progressPercent}%` }"
              ></span>
            </div>
            <div class="status-actions">
              <span v-if="runDuration !== undefined" class="status-time">{{ runDuration }}s</span>
              <button type="button" @click="inspectorOpen = true">
                <Gauge :size="11" />
                运行概览
              </button>
            </div>
          </div>
        </div>

        <section v-if="phase === 'done'" class="delivery-banner">
          <div class="delivery-mark"><CheckCircle2 :size="19" /></div>
          <div>
            <h3>交付完成</h3>
            <p>{{ plan.nodes.length }} 个节点、{{ plan.gateCount }} 个验收点全部通过。</p>
          </div>
          <div class="delivery-actions">
            <button class="ghost-btn" type="button" @click="editPlan">改需求再跑</button>
            <button class="primary-btn" type="button" @click="resetAll">再来一单</button>
          </div>
        </section>
      </template>

      <p class="stage-footnote">
        演示数据：执行器未接入。
      </p>
    </div>

    <div v-if="planDrawerOpen && plan" class="outcome-drawer-layer" @click.self="planDrawerOpen = false">
      <aside class="plan-drawer" role="dialog" aria-modal="true" aria-label="计划契约">
        <header class="drawer-head">
          <div>
            <span class="drawer-eyebrow">PLAN CONTRACT</span>
            <h2>开跑前，只确认真正影响成果的事</h2>
          </div>
          <button class="drawer-close" type="button" aria-label="关闭契约抽屉" @click="planDrawerOpen = false">
            <X :size="15" />
          </button>
        </header>
        <div class="plan-drawer-body">
          <PlanReceipt
            :plan="plan"
            :phase="phase"
            :can-run="canRun"
            :show-chain="false"
            :show-actions="false"
            @run="startRun"
            @edit="editPlan"
            @answer="onAnswer"
          />
        </div>
        <footer class="drawer-foot">
          <span :class="{ pending: pendingQuestionCount }">
            {{ pendingQuestionCount ? `还有 ${pendingQuestionCount} 项必答` : '契约已锁定，可以开跑' }}
          </span>
          <button type="button" @click="planDrawerOpen = false">{{ pendingQuestionCount ? '稍后处理' : '完成' }}</button>
        </footer>
      </aside>
    </div>

    <div v-if="inspectorOpen && plan" class="outcome-drawer-layer" @click.self="inspectorOpen = false">
      <aside class="inspector-drawer" role="dialog" aria-modal="true" aria-label="运行概览">
        <header class="drawer-head">
          <div>
            <span class="drawer-eyebrow">RUN OVERVIEW</span>
            <h2>运行概览</h2>
          </div>
          <button class="drawer-close" type="button" aria-label="关闭运行概览" @click="inspectorOpen = false">
            <X :size="15" />
          </button>
        </header>
        <div class="inspector-drawer-body">
          <RunInspector
            :plan="plan"
            :phase="phase"
            :active-node-id="activeNodeId"
            :exception="exception"
            :autonomy="autonomy"
            :gate-passed="gateSummary.passed"
            :gate-total="gateSummary.total"
            :run-duration="runDuration"
            @preview="openPreview"
          />
        </div>
      </aside>
    </div>

    <OutcomeNodeDetail
      v-if="selectedNode"
      :node="selectedNode"
      :exception="exception"
      @close="selectedNodeId = null"
      @preview="openPreview"
      @approve="store.approveCurrent"
      @repair="store.repairException"
      @rerun="store.rerunFailedNode"
    />

    <ArtifactPreview :artifact="selectedArtifact" @close="selectedArtifact = null" />
  </PageShell>
</template>

<script setup lang="ts">
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import { storeToRefs } from 'pinia'
import {
  AlertTriangle,
  CheckCircle2,
  CircleHelp,
  Gauge,
  PackageCheck,
  RotateCcw,
  ShieldCheck,
  Wand2,
  X,
} from 'lucide-vue-next'
import PageHeader from '@/components/layout/PageHeader.vue'
import PageShell from '@/components/layout/PageShell.vue'
import { useOutcomeStore } from './outcomeStore'
import OutcomeComposer from './components/OutcomeComposer.vue'
import PlanReceipt from './components/PlanReceipt.vue'
import OutcomePlanBar from './components/OutcomePlanBar.vue'
import OutcomeCanvas from './components/OutcomeCanvas.vue'
import OutcomeNodeDetail from './components/OutcomeNodeDetail.vue'
import RunInspector from './components/RunInspector.vue'
import ArtifactPreview from './components/ArtifactPreview.vue'
import type { ArtifactRef, AutonomyMode, OutcomePhase } from './types'

defineOptions({ name: 'OutcomeView' })

const store = useOutcomeStore()
const {
  prompt,
  files,
  autonomy,
  plan,
  phase,
  activeNodeId,
  exception,
  simulateFailure,
  canRun,
  completedNodes,
  gateSummary,
  pendingQuestionCount,
  runDuration,
} = storeToRefs(store)

const selectedArtifact = ref<ArtifactRef | null>(null)
const selectedNodeId = ref<string | null>(null)
const planDrawerOpen = ref(false)
const inspectorOpen = ref(false)
const planBuilding = ref(false)
const revealedNodeCount = ref(0)
let closeDrawerTimer: ReturnType<typeof setTimeout> | null = null
let revealTimer: ReturnType<typeof setInterval> | null = null
let revealFinishTimer: ReturnType<typeof setTimeout> | null = null

const REVEAL_STEP_MS = 240
const REVEAL_SETTLE_MS = 300

const autonomyModes: Array<{ value: AutonomyMode; label: string; hint: string }> = [
  { value: 'auto', label: '全自动', hint: '跑完给结果；失败自动尝试修复。' },
  { value: 'checkpoints', label: '关键点', hint: '在材料、论文等关键成果处停一下。' },
  { value: 'step', label: '逐步', hint: '每个节点产出后都等你确认。' },
]

const canChangeAutonomy = computed(() => phase.value === 'idle' || phase.value === 'ready')

const selectedNode = computed(() => {
  if (!plan.value || !selectedNodeId.value) return null
  return plan.value.nodes.find(node => node.id === selectedNodeId.value) ?? null
})

const gateTotal = computed(() => gateSummary.value.total || plan.value?.gateCount || 0)

const progressPercent = computed(() => {
  if (!plan.value) return 0
  if (phase.value === 'done') return 100
  const total = plan.value.nodes.length || 1
  const checking = plan.value.nodes.some(node => node.state === 'checking' || node.state === 'repairing')
  const value = ((completedNodes.value + (checking ? 0.35 : 0)) / total) * 100
  return Math.min(99, Math.round(value))
})

const phaseTitle = computed(() => {
  if (!plan.value) return ''
  if (planBuilding.value) {
    const total = plan.value.nodes.length
    return revealedNodeCount.value === 0
      ? '正在拆解任务'
      : `正在生成 ${revealedNodeCount.value}/${total} 个节点`
  }
  const labels: Record<OutcomePhase, string> = {
    idle: '还没有开始',
    ready: '计划已就绪',
    running: plan.value.nodes.find(node => node.id === activeNodeId.value)?.title || '节点正在执行',
    awaiting: '有一个节点等你确认',
    exception: exception.value?.title || '验收未通过',
    done: '成果已交付',
  }
  return labels[phase.value]
})

watch(
  plan,
  next => {
    selectedNodeId.value = null
    selectedArtifact.value = null
    if (!next) {
      cancelPlanReveal()
      planDrawerOpen.value = false
      inspectorOpen.value = false
      return
    }
    if (next.nodes.length === 0) {
      planDrawerOpen.value = false
      return
    }
    if (pendingQuestionCount.value > 0) {
      planDrawerOpen.value = true
    } else {
      planDrawerOpen.value = false
    }
  },
)

watch(pendingQuestionCount, (count, previous) => {
  if (previous > 0 && count === 0 && plan.value?.nodes.length && planDrawerOpen.value) {
    closeDrawerTimer = setTimeout(() => {
      if (pendingQuestionCount.value === 0) planDrawerOpen.value = false
    }, 260)
  }
})

onBeforeUnmount(() => {
  cancelPlanReveal()
  if (closeDrawerTimer) clearTimeout(closeDrawerTimer)
})

function clearPlanRevealTimers() {
  if (revealTimer) {
    clearInterval(revealTimer)
    revealTimer = null
  }
  if (revealFinishTimer) {
    clearTimeout(revealFinishTimer)
    revealFinishTimer = null
  }
}

function cancelPlanReveal() {
  clearPlanRevealTimers()
  planBuilding.value = false
  revealedNodeCount.value = 0
}

function startPlanReveal(total: number) {
  clearPlanRevealTimers()
  // 降低动态偏好下不做逐节点编排，直接交还完整画布。
  if (window.matchMedia?.('(prefers-reduced-motion: reduce)').matches) {
    revealedNodeCount.value = total
    planBuilding.value = false
    return
  }
  planBuilding.value = true
  revealedNodeCount.value = 0
  let index = 0
  revealTimer = setInterval(() => {
    index = Math.min(index + 1, total)
    revealedNodeCount.value = index
    if (index < total) return
    if (revealTimer) {
      clearInterval(revealTimer)
      revealTimer = null
    }
    // 最后一帧先让入场动画跑完，再把镜头交给“开跑”。
    revealFinishTimer = setTimeout(() => {
      planBuilding.value = false
      revealFinishTimer = null
    }, REVEAL_SETTLE_MS)
  }, REVEAL_STEP_MS)
}

function buildPlan() {
  if (!prompt.value.trim()) return
  const nextPlan = store.buildPlan()
  if (!nextPlan || nextPlan.nodes.length === 0) {
    cancelPlanReveal()
    return
  }
  startPlanReveal(nextPlan.nodes.length)
}

function startRun() {
  if (planBuilding.value) return
  const started = store.start()
  if (started) {
    selectedArtifact.value = null
    selectedNodeId.value = null
    planDrawerOpen.value = false
    inspectorOpen.value = false
  }
}

function editPlan() {
  cancelPlanReveal()
  store.editPlan()
  planDrawerOpen.value = false
  inspectorOpen.value = false
}

function resetAll() {
  cancelPlanReveal()
  store.reset()
  planDrawerOpen.value = false
  inspectorOpen.value = false
  selectedNodeId.value = null
  selectedArtifact.value = null
}

function onAnswer(id: string, value: string) {
  store.answerQuestion(id, value)
  if (plan.value && plan.value.nodes.length > 0 && pendingQuestionCount.value > 0) {
    // 补交付类型后可能立刻带出新的必答题（例如题目），继续留在契约抽屉里。
    planDrawerOpen.value = true
    return
  }
  if (pendingQuestionCount.value === 0) {
    // 补完必答项后把主画布还给用户，不在抽屉里继续停留。
    planDrawerOpen.value = false
  }
}

function openPreview(artifact: ArtifactRef) {
  selectedArtifact.value = artifact
}
</script>

<style scoped>
.outcome-stage {
  max-width: 1360px;
  margin: 0 auto;
  padding-bottom: 20px;
}

.empty-stage {
  display: flex;
  flex-direction: column;
  gap: 16px;
  padding-top: 6px;
}
.stage-intro {
  max-width: 900px;
  padding: 14px 4px 0;
}
.stage-intro h2 {
  margin: 0;
  color: var(--color-text-primary);
  font-size: clamp(26px, 3.2vw, 38px);
  line-height: 1.2;
  letter-spacing: -0.035em;
}

.principles-strip {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 8px 18px;
  padding: 2px 4px 0;
  color: var(--color-text-tertiary);
  font-size: 11.5px;
}
.principles-strip span {
  display: inline-flex;
  align-items: center;
  gap: 5px;
}
.principles-strip :deep(svg) {
  color: var(--color-primary-400);
}

.clarify-stage {
  max-width: 820px;
  padding: 8px 2px 0;
}
.clarify-head { padding: 4px 2px 14px; }
.clarify-kicker {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  color: var(--color-warning-300);
  font-size: 10.5px;
  font-weight: 700;
  letter-spacing: 0.1em;
  text-transform: uppercase;
}
.clarify-head h2 {
  margin: 8px 0 0;
  color: var(--color-text-primary);
  font-size: 24px;
  line-height: 1.25;
  letter-spacing: -0.03em;
}
.clarify-head p { margin: 7px 0 0; color: var(--color-text-tertiary); font-size: 12px; line-height: 1.65; }

.contract-alert {
  display: flex;
  align-items: center;
  gap: 8px;
  margin: 0 0 9px;
  padding: 7px 10px;
  border: 1px solid var(--color-status-warning-border);
  border-radius: 7px;
  background: var(--color-status-warning-soft);
  color: var(--color-warning-300);
  font-size: 10.5px;
}
.alert-mark { display: inline-flex; flex: none; }
.contract-alert span:nth-child(2) { flex: 1; min-width: 0; }
.contract-alert button {
  flex: none;
  height: 23px;
  padding: 0 7px;
  border: 1px solid var(--color-status-warning-border);
  border-radius: 4px;
  color: var(--color-warning-300);
  background: transparent;
  font-size: 9.5px;
}
.contract-alert button:hover { background: color-mix(in srgb, var(--color-status-warning-border) 18%, transparent); }

.canvas-stage {
  display: flex;
  width: 100%;
  min-width: 0;
  flex-direction: column;
  gap: 7px;
}
.canvas-stage > .outcome-canvas {
  height: clamp(540px, 64vh, 700px);
}

.canvas-status {
  display: flex;
  align-items: center;
  gap: 10px;
  min-width: 0;
  padding: 0 3px;
  color: var(--color-text-quaternary);
  font-size: 9.5px;
}
.status-main { display: flex; align-items: center; gap: 6px; min-width: 0; flex: 1; }
.status-dot {
  width: 6px;
  height: 6px;
  flex: none;
  border-radius: 50%;
  background: var(--color-text-quaternary);
}
.status-dot.running { background: var(--color-primary-400); box-shadow: 0 0 8px var(--color-primary-400); }
.status-dot.building { background: var(--color-primary-400); box-shadow: 0 0 8px color-mix(in srgb, var(--color-primary-400) 70%, transparent); }
.status-dot.awaiting { background: var(--color-warning-400); }
.status-dot.exception { background: var(--color-error-400); }
.status-dot.done { background: var(--color-success-400); }
.status-main strong { color: var(--color-text-secondary); font-size: 10px; font-weight: 600; white-space: nowrap; }
.status-counts { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.status-progress {
  width: min(290px, 26vw);
  height: 4px;
  overflow: hidden;
  flex: none;
  border-radius: 999px;
  background: var(--color-bg-panel-soft);
}
.status-progress span {
  display: block;
  height: 100%;
  border-radius: inherit;
  background: var(--color-primary-500);
  transition: width var(--transition-slow);
}
.status-progress span.exception { background: var(--color-error-500); }
.status-progress span.done { background: var(--color-success-500); }
.status-progress span.ready { transition: none; }
.status-progress span.building {
  width: 100%;
  background:
    linear-gradient(90deg, transparent 0%, var(--color-primary-500) 45%, transparent 90%);
  background-size: 220% 100%;
  animation: status-scan 1.15s linear infinite;
}
@keyframes status-scan {
  from { background-position: 120% 0; }
  to { background-position: -120% 0; }
}
.status-actions { display: flex; align-items: center; gap: 6px; flex: none; }
.status-time { font-family: var(--font-family-mono); }
.status-actions button {
  display: inline-flex;
  align-items: center;
  gap: 3px;
  height: 23px;
  padding: 0 6px;
  border: 1px solid var(--color-border-subtle);
  border-radius: 4px;
  color: var(--color-text-tertiary);
  background: transparent;
  font-size: 9px;
}
.status-actions button:hover { border-color: var(--color-primary-border); color: var(--color-primary-300); }

.delivery-banner {
  display: flex;
  align-items: center;
  gap: 12px;
  margin-top: 12px;
  padding: 13px 15px;
  border: 1px solid var(--color-status-success-border);
  border-radius: 12px;
  background:
    linear-gradient(90deg, var(--color-status-success-soft), transparent 70%),
    var(--color-bg-panel);
}
.delivery-mark {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 34px;
  height: 34px;
  flex: none;
  border-radius: 50%;
  background: var(--color-status-success-soft);
  color: var(--color-success-400);
}
.delivery-banner h3 { margin: 0; color: var(--color-text-primary); font-size: 14px; }
.delivery-banner p { margin: 3px 0 0; color: var(--color-text-tertiary); font-size: 10.5px; line-height: 1.5; }
.delivery-actions { display: flex; gap: 7px; margin-left: auto; flex: none; }
.ghost-btn {
  height: 31px;
  padding: 0 10px;
  border: 1px solid var(--color-border-subtle);
  border-radius: 6px;
  color: var(--color-text-secondary);
  background: transparent;
  font-size: 11px;
}
.ghost-btn:hover { border-color: var(--color-primary-border); color: var(--color-primary-300); }
.primary-btn {
  height: 31px;
  padding: 0 12px;
  border-radius: 6px;
  background: var(--color-primary-500);
  color: var(--color-text-inverse);
  font-size: 11px;
  font-weight: 700;
}
.primary-btn:hover { background: var(--color-primary-400); }

.stage-footnote {
  margin: 14px 0 0;
  padding-top: 10px;
  border-top: 1px solid var(--color-border-subtle);
  color: var(--color-text-quaternary);
  font-size: 9.5px;
  line-height: 1.5;
}

.autonomy-switch {
  display: inline-flex;
  align-items: center;
  height: 30px;
  padding: 2px;
  border: 1px solid var(--color-border-subtle);
  border-radius: 7px;
  background: var(--color-bg-panel-soft);
}
.autonomy-option {
  height: 24px;
  padding: 0 8px;
  border-radius: 5px;
  color: var(--color-text-tertiary);
  font-size: 10.5px;
  white-space: nowrap;
}
.autonomy-option:hover:not(:disabled) { color: var(--color-primary-300); }
.autonomy-option.active {
  background: var(--color-primary-soft);
  color: var(--color-primary-300);
  font-weight: 600;
  box-shadow: inset 0 0 0 1px var(--color-primary-border);
}
.autonomy-option:disabled { cursor: not-allowed; opacity: 0.55; }

.header-ghost {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  height: 30px;
  padding: 0 9px;
  border: 1px solid var(--color-border-subtle);
  border-radius: 7px;
  color: var(--color-text-tertiary);
  background: transparent;
  font-size: 10.5px;
}
.header-ghost:hover { border-color: var(--color-primary-border); color: var(--color-primary-300); }
.header-ghost.armed {
  border-color: var(--color-status-warning-border);
  background: var(--color-status-warning-soft);
  color: var(--color-warning-300);
}

.outcome-drawer-layer {
  position: fixed;
  inset: 0;
  z-index: 1200;
  display: flex;
  align-items: stretch;
  justify-content: flex-end;
  background: rgba(2, 6, 23, 0.56);
  backdrop-filter: blur(3px);
}
.plan-drawer,
.inspector-drawer {
  display: flex;
  width: min(520px, 100%);
  height: 100%;
  min-width: 0;
  flex-direction: column;
  border-left: 1px solid var(--color-border-subtle);
  background: var(--color-bg-panel);
  box-shadow: -24px 0 60px rgba(0, 0, 0, 0.28);
}
.inspector-drawer { width: min(380px, 100%); }
.drawer-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 10px;
  padding: 17px 18px 13px;
  border-bottom: 1px solid var(--color-border-subtle);
}
.drawer-head > div { min-width: 0; }
.drawer-eyebrow {
  color: var(--color-text-quaternary);
  font-family: var(--font-family-mono);
  font-size: 9px;
  letter-spacing: 0.1em;
}
.drawer-head h2 {
  margin: 3px 0 0;
  color: var(--color-text-primary);
  font-size: 17px;
  line-height: 1.35;
}
.drawer-close {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 28px;
  height: 28px;
  flex: none;
  border: 1px solid var(--color-border-subtle);
  border-radius: 6px;
  color: var(--color-text-tertiary);
  background: transparent;
}
.drawer-close:hover { border-color: var(--color-primary-border); color: var(--color-primary-300); }
.plan-drawer-body,
.inspector-drawer-body { flex: 1; min-height: 0; overflow-y: auto; padding: 14px 18px 20px; }
.inspector-drawer-body { padding: 0; }
.inspector-drawer-body :deep(.inspector) { position: static; border: 0; border-radius: 0; box-shadow: none; }
.drawer-foot {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 11px 18px;
  border-top: 1px solid var(--color-border-subtle);
  color: var(--color-text-tertiary);
  font-size: 10px;
}
.drawer-foot span { flex: 1; }
.drawer-foot span.pending { color: var(--color-warning-400); }
.drawer-foot button {
  flex: none;
  height: 26px;
  padding: 0 10px;
  border: 1px solid var(--color-primary-border);
  border-radius: 5px;
  color: var(--color-primary-300);
  background: transparent;
  font-size: 10px;
}
.drawer-foot button:hover { background: var(--color-primary-soft); }

@media (max-width: 1100px) {
  .canvas-stage > .outcome-canvas { height: clamp(520px, 66vh, 660px); }
}
@media (max-width: 900px) {
  .stage-intro h2 { font-size: 25px; }
  .canvas-status { flex-wrap: wrap; gap: 6px; }
  .status-progress { width: 100%; order: 3; }
}
@media (max-width: 720px) {
  :deep(.page-header__actions) { width: 100%; }
  :deep(.page-header__subtitle) { display: none; }
  .outcome-stage { padding-bottom: 12px; }
  .stage-intro { padding-top: 4px; }
  .stage-intro h2 { font-size: 22px; }
  .principles-strip { gap: 6px 12px; font-size: 10.5px; }
  .canvas-stage > .outcome-canvas { height: 600px; }
  .canvas-status { align-items: flex-start; }
  .status-main { flex-wrap: nowrap; }
  .status-counts { width: auto; }
  .delivery-banner { align-items: flex-start; flex-wrap: wrap; }
  .delivery-actions { width: 100%; margin-left: 0; }
  .delivery-actions .ghost-btn { flex: none; }
  .delivery-actions .primary-btn { flex: 1; }
  .header-ghost { width: 30px; justify-content: center; padding: 0; gap: 0; }
  .header-ghost span { display: none; }
  .stage-footnote { margin-top: 10px; font-size: 8.5px; }
  .outcome-drawer-layer { align-items: flex-end; }
  .plan-drawer,
  .inspector-drawer {
    width: 100%;
    height: min(90vh, 720px);
    border-top: 1px solid var(--color-border-subtle);
    border-left: 0;
    border-radius: 14px 14px 0 0;
  }
}
@media (prefers-reduced-motion: reduce) {
  .delivery-banner, .primary-btn, .ghost-btn, .autonomy-option,
  .status-progress span, .drawer-close, .drawer-foot button { transition: none; }
  .status-progress span.building {
    width: 100%;
    background: var(--color-primary-500);
    animation: none;
    opacity: 0.55;
  }
}
</style>
