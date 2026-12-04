<!-- features/outcome/components/PlanReceipt.vue — 计划回执：只展示契约、假设和必要问题 -->
<template>
  <section class="receipt" :class="{ compact }">
    <header class="receipt-head">
      <div class="receipt-mark">
        <Wand2 :size="14" />
        <span>计划回执</span>
        <span class="receipt-live" v-if="phase !== 'ready'">{{ phaseLabel }}</span>
      </div>
      <div class="receipt-meta">
        <span>{{ plan.assumptions.length }} 项默认已补</span>
        <span class="dot"></span>
        <span>{{ plan.gateCount }} 个验收点</span>
        <span class="dot"></span>
        <span>{{ plan.estimatedLabel }}</span>
      </div>
    </header>

    <div class="receipt-body">
      <div class="receipt-title-row">
        <h2 class="receipt-title">{{ plan.title }}</h2>
        <span v-if="canRun" class="receipt-badge"><ShieldCheck :size="11" />契约已锁定</span>
        <span v-else class="receipt-badge pending"><CircleHelp :size="11" />待补 {{ pendingCount }} 项</span>
      </div>
      <p class="receipt-goal">{{ plan.goal }}</p>

      <div class="deliverables">
        <span class="deliverables-label">产出</span>
        <span v-for="item in plan.deliverables" :key="item" class="deliverable">
          <FileText :size="12" />
          {{ item }}
        </span>
      </div>

      <div v-if="showChain && plan.nodes.length" class="chain" aria-label="执行链">
        <template v-for="(node, index) in plan.nodes" :key="node.id">
          <div class="chain-node" :class="node.state">
            <span class="chain-index">{{ String(node.order).padStart(2, '0') }}</span>
            <div class="chain-text">
              <span class="chain-title">{{ node.title }}</span>
              <span class="chain-deliverable">{{ node.deliverable }}</span>
            </div>
            <span v-if="node.repairNote" class="chain-repaired">已修复</span>
            <span v-else-if="node.state === 'awaiting'" class="chain-wait">待确认</span>
          </div>
          <span v-if="index < plan.nodes.length - 1" class="chain-arrow">
            <ChevronRight :size="13" />
          </span>
        </template>
      </div>

      <div v-if="!compact" class="receipt-grid">
        <div class="assumption-block">
          <div class="block-label"><CircleHelp :size="12" />自动补全的默认</div>
          <div class="tag-row">
            <span v-for="item in plan.assumptions" :key="item" class="soft-tag">{{ item }}</span>
          </div>
        </div>
        <div class="privacy-block">
          <div class="block-label"><Lock :size="12" />隐私边界</div>
          <p>{{ plan.privacy }}</p>
        </div>
      </div>

      <div v-if="!compact && plan.questions.length" class="questions">
        <div class="questions-head">
          <span><CircleHelp :size="12" /> 只问 {{ plan.questions.length }} 个会影响成果的问题</span>
          <span class="questions-note">其余已按默认值执行</span>
        </div>
        <div v-for="question in plan.questions" :key="question.id" class="question">
          <div class="question-copy">
            <strong>{{ question.label }}</strong>
            <span>{{ question.why }}</span>
          </div>
          <div v-if="question.kind === 'text'" class="question-input-row">
            <input
              class="question-input"
              :value="draftFor(question)"
              type="text"
              placeholder="填好后回车确认"
              @input="onTextDraft(question.id, $event)"
              @change="commitText(question)"
              @keydown.enter.prevent="commitText(question)"
            />
            <button v-if="draftFor(question).trim()" class="question-check" type="button" title="确认这个答案" aria-label="确认这个答案" @click="commitText(question)">
              <Check :size="14" />
            </button>
          </div>
          <div v-else class="question-choices">
            <button
              v-for="option in question.options"
              :key="option"
              type="button"
              class="question-choice"
              :class="{ active: question.answer === option }"
              @click="emit('answer', question.id, option)"
            >
              {{ option }}
            </button>
          </div>
        </div>
      </div>
    </div>

    <footer class="receipt-foot">
      <div class="receipt-foot-note">
        <span class="tiny-check"><Check :size="11" /></span>
        <span v-if="phase === 'ready'">不需要填节点参数。开跑后每个节点独立执行、独立验收。</span>
        <span v-else>{{ phaseHint }}</span>
      </div>
      <div v-if="phase === 'ready' && showActions" class="receipt-actions">
        <button class="ghost-btn" type="button" @click="emit('edit')">改需求</button>
        <button class="run-btn" type="button" :disabled="!canRun" @click="emit('run')">
          <Play :size="14" />
          <span>{{ canRun ? '开跑' : `先确认 ${pendingCount} 个问题` }}</span>
        </button>
      </div>
    </footer>
  </section>
</template>

<script setup lang="ts">
import { computed, reactive, watch } from 'vue'
import {
  Check,
  ChevronRight,
  CircleHelp,
  FileText,
  Lock,
  Play,
  ShieldCheck,
  Wand2,
} from 'lucide-vue-next'
import type { OutcomePhase, OutcomePlan } from '../types'

defineOptions({ name: 'PlanReceipt' })

const props = withDefaults(defineProps<{
  plan: OutcomePlan
  phase: OutcomePhase
  canRun: boolean
  compact?: boolean
  showChain?: boolean
  showActions?: boolean
}>(), {
  compact: false,
  showChain: true,
  showActions: true,
})

const emit = defineEmits<{
  (e: 'run'): void
  (e: 'edit'): void
  (e: 'answer', id: string, value: string): void
}>()

const pendingCount = computed(() =>
  props.plan.questions.filter(question => question.required && !question.answer.trim()).length,
)

const drafts = reactive<Record<string, string>>({})

watch(
  () => props.plan,
  plan => {
    for (const question of plan.questions) {
      if (question.kind === 'text') drafts[question.id] = question.answer
    }
  },
  { immediate: true, deep: true },
)

function draftFor(question: { id: string; answer: string }) {
  return drafts[question.id] ?? question.answer
}

function onTextDraft(id: string, event: Event) {
  drafts[id] = (event.target as HTMLInputElement).value
}

function commitText(question: { id: string; answer: string }) {
  const value = draftFor(question).trim()
  if (!value || value === question.answer) return
  emit('answer', question.id, value)
}

const phaseLabel = computed(() => {
  const labels: Record<OutcomePhase, string> = {
    idle: '草稿',
    ready: '待开跑',
    running: '执行中',
    awaiting: '待确认',
    exception: '异常',
    done: '已完成',
  }
  return labels[props.phase]
})

const phaseHint = computed(() => {
  const hints: Record<OutcomePhase, string> = {
    idle: '还没有开始。',
    ready: '确认后开跑。',
    running: '节点在后台独立执行，完成后自动验收。',
    awaiting: '有一个节点已经产出成果，等你确认后继续。',
    exception: '验收未通过，先处理异常再往下走。',
    done: '所有节点已通过验收，成果已交付。',
  }
  return hints[props.phase]
})
</script>

<style scoped>
.receipt {
  border: 1px solid var(--color-primary-border);
  border-radius: 16px;
  background:
    linear-gradient(135deg, color-mix(in srgb, var(--color-primary-500) 8%, transparent), transparent 38%),
    var(--color-bg-panel);
  box-shadow: var(--shadow-panel), 0 0 0 1px color-mix(in srgb, var(--color-primary-500) 5%, transparent);
}
.receipt.compact { background: var(--color-bg-panel); border-color: var(--color-border-subtle); }

.receipt-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  padding: 12px 16px;
  border-bottom: 1px solid var(--color-border-subtle);
}
.receipt-mark {
  display: inline-flex;
  align-items: center;
  gap: 7px;
  color: var(--color-primary-400);
  font-size: 12px;
  font-weight: 700;
  letter-spacing: 0.06em;
  text-transform: uppercase;
}
.receipt-live {
  margin-left: 5px;
  padding: 2px 7px;
  border-radius: 999px;
  background: var(--color-bg-panel-soft);
  color: var(--color-text-tertiary);
  font-size: 10px;
  letter-spacing: 0;
  text-transform: none;
}
.receipt-meta {
  display: flex;
  align-items: center;
  gap: 7px;
  color: var(--color-text-quaternary);
  font-size: 11px;
  white-space: nowrap;
}
.receipt-meta .dot { width: 3px; height: 3px; border-radius: 50%; background: var(--color-border-default); }

.receipt-body { padding: 16px; }
.receipt-title-row {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: 10px;
}
.receipt-title {
  margin: 0;
  min-width: 0;
  color: var(--color-text-primary);
  font-size: 18px;
  line-height: 1.35;
  letter-spacing: -0.01em;
  overflow-wrap: anywhere;
}
.receipt-badge {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  flex: none;
  padding: 3px 8px;
  border: 1px solid var(--color-status-success-border);
  border-radius: 999px;
  background: var(--color-status-success-soft);
  color: var(--color-success-400);
  font-size: 10.5px;
}
.receipt-badge.pending {
  border-color: var(--color-status-warning-border);
  background: var(--color-status-warning-soft);
  color: var(--color-warning-300);
}
.receipt-goal {
  margin: 7px 0 0;
  color: var(--color-text-secondary);
  font-size: 12.5px;
  line-height: 1.65;
}

.deliverables {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 7px;
  margin-top: 13px;
}
.deliverables-label {
  color: var(--color-text-quaternary);
  font-size: 10.5px;
  letter-spacing: 0.06em;
}
.deliverable {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  padding: 4px 8px;
  border: 1px solid var(--color-border-subtle);
  border-radius: 6px;
  background: var(--color-bg-panel-soft);
  color: var(--color-text-secondary);
  font-family: var(--font-family-mono);
  font-size: 11px;
}

.chain {
  display: flex;
  align-items: stretch;
  gap: 7px;
  margin-top: 16px;
  overflow-x: auto;
  padding-bottom: 2px;
  scrollbar-width: thin;
}
.chain-node {
  display: flex;
  align-items: center;
  gap: 8px;
  min-width: 0;
  flex: 1;
  padding: 8px 9px;
  border: 1px solid var(--color-border-subtle);
  border-radius: 9px;
  background: var(--color-bg-panel-soft);
}
.chain-node.running,
.chain-node.checking { border-color: var(--color-primary-border); background: var(--color-primary-soft); }
.chain-node.passed { border-color: var(--color-status-success-border); }
.chain-node.awaiting { border-color: var(--color-status-warning-border); background: var(--color-status-warning-soft); }
.chain-node.failed { border-color: var(--color-status-error-border); background: var(--color-status-error-soft); }
.chain-index {
  color: var(--color-text-quaternary);
  font-family: var(--font-family-mono);
  font-size: 10px;
  flex: none;
}
.chain-text { display: flex; flex-direction: column; min-width: 0; gap: 2px; }
.chain-title {
  color: var(--color-text-primary);
  font-size: 11.5px;
  font-weight: 600;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.chain-deliverable {
  color: var(--color-text-quaternary);
  font-family: var(--font-family-mono);
  font-size: 9.5px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.chain-arrow { display: inline-flex; align-items: center; color: var(--color-text-quaternary); flex: none; }
.chain-repaired,
.chain-wait {
  margin-left: auto;
  flex: none;
  font-size: 9.5px;
  color: var(--color-warning-400);
}
.chain-repaired { color: var(--color-success-400); }

.receipt-grid {
  display: grid;
  grid-template-columns: minmax(0, 1.45fr) minmax(220px, 0.8fr);
  gap: 16px;
  margin-top: 16px;
  padding-top: 14px;
  border-top: 1px solid var(--color-border-subtle);
}
.block-label {
  display: flex;
  align-items: center;
  gap: 5px;
  color: var(--color-text-quaternary);
  font-size: 10.5px;
  letter-spacing: 0.04em;
}
.tag-row { display: flex; flex-wrap: wrap; gap: 5px; margin-top: 7px; }
.soft-tag {
  padding: 3px 7px;
  border-radius: 5px;
  background: var(--color-bg-panel-soft);
  color: var(--color-text-tertiary);
  font-size: 10.5px;
  line-height: 1.45;
}
.privacy-block p {
  margin: 7px 0 0;
  color: var(--color-text-tertiary);
  font-size: 11.5px;
  line-height: 1.6;
}

.questions {
  margin-top: 14px;
  padding: 12px;
  border: 1px solid var(--color-status-warning-border);
  border-radius: 10px;
  background: color-mix(in srgb, var(--color-status-warning-soft) 60%, transparent);
}
.questions-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  color: var(--color-warning-400);
  font-size: 11px;
  font-weight: 600;
}
.questions-head span:first-child { display: inline-flex; align-items: center; gap: 5px; }
.questions-note { color: var(--color-text-quaternary); font-weight: 400; }
.question { margin-top: 10px; }
.question-copy { display: flex; flex-direction: column; gap: 2px; }
.question-copy strong { color: var(--color-text-primary); font-size: 12px; font-weight: 600; }
.question-copy span { color: var(--color-text-tertiary); font-size: 11px; line-height: 1.5; }
.question-input-row { position: relative; margin-top: 6px; }
.question-input {
  width: 100%;
  height: 32px;
  padding: 0 24px 0 9px;
  border: 1px solid var(--color-border-subtle);
  border-radius: 6px;
  outline: none;
  background: var(--color-bg-input);
  color: var(--color-text-primary);
  font-size: 12px;
}
.question-input:focus { border-color: var(--color-primary-border); box-shadow: 0 0 0 2px var(--color-primary-soft); }
.question-check {
  position: absolute;
  right: 7px;
  top: 7px;
  display: flex;
  align-items: center;
  justify-content: center;
  width: 18px;
  height: 18px;
  padding: 0;
  border: 0;
  border-radius: 50%;
  background: var(--color-status-success-soft);
  color: var(--color-success-400);
  cursor: pointer;
}
.question-check:hover { background: var(--color-status-success-border); }
.question-choices { display: flex; flex-wrap: wrap; gap: 6px; margin-top: 6px; }
.question-choice {
  padding: 5px 9px;
  border: 1px solid var(--color-border-subtle);
  border-radius: 6px;
  background: var(--color-bg-panel-soft);
  color: var(--color-text-secondary);
  font-size: 11px;
}
.question-choice:hover { border-color: var(--color-primary-border); color: var(--color-primary-300); }
.question-choice.active {
  border-color: var(--color-primary-border);
  background: var(--color-primary-soft);
  color: var(--color-primary-300);
}

.receipt-foot {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding: 11px 16px;
  border-top: 1px solid var(--color-border-subtle);
}
.receipt-foot-note {
  display: flex;
  align-items: center;
  gap: 6px;
  color: var(--color-text-quaternary);
  font-size: 11px;
}
.tiny-check {
  display: inline-flex;
  width: 16px;
  height: 16px;
  align-items: center;
  justify-content: center;
  border-radius: 50%;
  background: var(--color-status-success-soft);
  color: var(--color-success-400);
  flex: none;
}
.receipt-actions { display: flex; align-items: center; gap: 7px; flex: none; }
.ghost-btn {
  height: 32px;
  padding: 0 11px;
  border: 1px solid var(--color-border-subtle);
  border-radius: 7px;
  color: var(--color-text-tertiary);
  background: transparent;
  font-size: 12px;
}
.ghost-btn:hover { border-color: var(--color-primary-border); color: var(--color-primary-300); }
.run-btn {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  height: 32px;
  padding: 0 13px;
  border-radius: 7px;
  background: var(--color-primary-500);
  color: var(--color-text-inverse);
  font-size: 12px;
  font-weight: 700;
  box-shadow: var(--shadow-glow-primary);
}
.run-btn:hover:not(:disabled) { background: var(--color-primary-400); }
.run-btn:disabled { opacity: 0.45; cursor: not-allowed; box-shadow: none; }

@media (max-width: 900px) {
  .receipt-grid { grid-template-columns: 1fr; gap: 12px; }
}
@media (max-width: 720px) {
  .receipt-head { align-items: flex-start; flex-direction: column; }
  .receipt-meta { flex-wrap: wrap; white-space: normal; }
  .receipt-title { font-size: 16px; }
  .receipt-title-row { flex-direction: column; align-items: flex-start; gap: 6px; }
  .receipt-title { width: 100%; }
  .receipt-body { padding: 14px; }
  .chain { flex-direction: column; overflow: visible; }
  .chain-node { width: auto; flex: 0 0 auto; }
  .chain-arrow { display: none; }
  .receipt-foot { align-items: flex-start; flex-direction: column; }
  .receipt-actions { width: 100%; }
  .ghost-btn { flex: none; }
  .run-btn { flex: 1; justify-content: center; }
  .questions-head { align-items: flex-start; flex-direction: column; gap: 4px; }
}
</style>
