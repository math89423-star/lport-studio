<!-- features/outcome/components/OutcomePlanBar.vue — 画布顶部的契约摘要：不展开参数表单，只给结果和入口 -->
<template>
  <section class="plan-bar">
    <div class="plan-mark">
      <span class="plan-glyph"><Wand2 :size="14" /></span>
      <div class="plan-copy">
        <h2 class="plan-title" :title="plan.title">{{ plan.title }}</h2>
        <div class="plan-deliverables">
          <FileText :size="11" />
          <span v-for="item in plan.deliverables" :key="item" class="plan-deliverable">{{ item }}</span>
        </div>
      </div>
    </div>

    <div class="plan-stats">
      <span>{{ plan.nodes.length }} 节点</span>
      <span>{{ plan.gateCount }} 验收点</span>
    </div>

    <div class="plan-actions">
      <button class="plan-contract" type="button" @click="emit('open-contract')">
        <FileText :size="12" />
        契约
      </button>
      <span v-if="building" class="plan-phase building">
        <Loader2 :size="10" class="spin" />
        生成中
      </span>
      <button v-else-if="phase === 'ready'" class="plan-run" type="button" :disabled="!canRun" @click="runOrClarify">
        <Play :size="13" />
        {{ canRun ? '开跑' : `先补 ${pendingCount} 项` }}
      </button>
      <span v-else class="plan-phase" :class="phase">{{ phaseLabel }}</span>
      <button class="plan-edit" type="button" @click="emit('edit')">改需求</button>
    </div>
  </section>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import { FileText, Loader2, Play, Wand2 } from 'lucide-vue-next'
import type { OutcomePhase, OutcomePlan } from '../types'

defineOptions({ name: 'OutcomePlanBar' })

const props = defineProps<{
  plan: OutcomePlan
  phase: OutcomePhase
  canRun: boolean
  pendingCount: number
  building?: boolean
}>()

const emit = defineEmits<{
  (e: 'open-contract'): void
  (e: 'run'): void
  (e: 'edit'): void
}>()

const phaseLabel = computed(() => {
  const labels: Record<OutcomePhase, string> = {
    idle: '待开始',
    ready: '待开跑',
    running: '执行中',
    awaiting: '待确认',
    exception: '需处理',
    done: '已完成',
  }
  return labels[props.phase]
})

function runOrClarify() {
  if (props.building) return
  if (!props.canRun) {
    emit('open-contract')
    return
  }
  emit('run')
}
</script>

<style scoped>
.plan-bar {
  display: flex;
  align-items: center;
  gap: 14px;
  min-width: 0;
  margin-bottom: 10px;
  padding: 10px 12px;
  border: 1px solid var(--color-border-subtle);
  border-radius: 12px;
  background:
    linear-gradient(90deg, color-mix(in srgb, var(--color-primary-500) 6%, transparent), transparent 36%),
    var(--color-bg-panel);
  box-shadow: var(--shadow-panel);
}
.plan-mark {
  display: flex;
  align-items: center;
  gap: 9px;
  min-width: 0;
  max-width: 100%;
  flex: 1;
  overflow: hidden;
}
.plan-glyph {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 30px;
  height: 30px;
  flex: none;
  border-radius: 8px;
  background: var(--color-primary-soft);
  color: var(--color-primary-400);
}
.plan-copy { min-width: 0; max-width: 100%; }
.plan-title {
  overflow: hidden;
  margin: 0;
  color: var(--color-text-primary);
  font-size: 15px;
  line-height: 1.3;
  text-overflow: ellipsis;
  white-space: nowrap;
}
@media (max-width: 620px) {
  .plan-title {
    display: -webkit-box;
    overflow: hidden;
    white-space: normal;
    -webkit-box-orient: vertical;
    -webkit-line-clamp: 2;
  }
}
.plan-deliverables {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 5px;
  min-width: 0;
  margin-top: 3px;
  color: var(--color-text-quaternary);
  font-size: 9px;
}
.plan-deliverables svg { flex: none; }
.plan-deliverable {
  overflow: hidden;
  max-width: 160px;
  color: var(--color-text-tertiary);
  font-family: var(--font-family-mono);
  text-overflow: ellipsis;
  white-space: nowrap;
}

.plan-stats {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 7px;
  flex: none;
  min-width: 0;
  color: var(--color-text-quaternary);
  font-family: var(--font-family-mono);
  font-size: 9px;
  white-space: nowrap;
}
.plan-stats span + span::before { content: '·'; margin-right: 7px; color: var(--color-border-default); }

.plan-actions { display: flex; align-items: center; gap: 5px; flex: none; }
.plan-contract,
.plan-edit {
  display: inline-flex;
  align-items: center;
  gap: 3px;
  height: 27px;
  padding: 0 7px;
  border: 1px solid var(--color-border-subtle);
  border-radius: 5px;
  background: transparent;
  color: var(--color-text-tertiary);
  font-size: 9.5px;
}
.plan-contract:hover,
.plan-edit:hover { border-color: var(--color-primary-border); color: var(--color-primary-300); }
.plan-run {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  height: 27px;
  padding: 0 10px;
  border-radius: 5px;
  background: var(--color-primary-500);
  color: var(--color-text-inverse);
  font-size: 10px;
  font-weight: 700;
}
.plan-run:hover:not(:disabled) { background: var(--color-primary-400); }
.plan-run:disabled { cursor: not-allowed; opacity: 0.55; }
.plan-phase {
  display: inline-flex;
  align-items: center;
  gap: 3px;
  padding: 3px 7px;
  border-radius: 999px;
  background: var(--color-bg-panel-soft);
  color: var(--color-text-tertiary);
  font-size: 9px;
}
.plan-phase.building { background: var(--color-primary-soft); color: var(--color-primary-300); }
.plan-phase.running { background: var(--color-primary-soft); color: var(--color-primary-300); }
.plan-phase.awaiting { background: var(--color-status-warning-soft); color: var(--color-warning-400); }
.plan-phase.exception { background: var(--color-status-error-soft); color: var(--color-error-300); }
.plan-phase.done { background: var(--color-status-success-soft); color: var(--color-success-400); }
.spin { animation: spin 1s linear infinite; }
@keyframes spin { to { transform: rotate(360deg); } }

@media (max-width: 900px) {
  .plan-bar { flex-wrap: wrap; gap: 8px; }
  .plan-stats { order: 3; width: 100%; padding-left: 39px; white-space: normal; }
  .plan-actions { margin-left: auto; }
}
@media (max-width: 620px) {
  .plan-mark { width: 100%; }
  .plan-bar { min-width: 0; gap: 6px; }
  .plan-deliverables,
  .plan-stats { display: none; }
  .plan-actions { width: 100%; margin-left: 0; flex-wrap: wrap; }
  .plan-actions .plan-contract { flex: none; }
  .plan-actions .plan-run { flex: 1; justify-content: center; }
  .plan-edit { margin-left: auto; }
}
@media (prefers-reduced-motion: reduce) {
  .plan-contract, .plan-edit, .plan-run { transition: none; }
  .spin { animation: none; }
}
</style>
