<!-- features/outcome/components/OutcomeNodeDetail.vue — 点击画布节点后的按需详情，不占主画布 -->
<template>
  <Teleport to="body">
    <div v-if="node" class="node-detail-layer" @click.self="emit('close')" @keydown.esc="emit('close')">
      <aside class="node-detail" role="dialog" aria-modal="true" :aria-label="`${node.title} 节点详情`">
        <header class="detail-head">
          <div class="detail-head-copy">
            <span class="detail-eyebrow">NODE {{ String(node.order).padStart(2, '0') }} · 节点详情</span>
            <h2>{{ node.title }}</h2>
          </div>
          <button ref="closeButton" class="detail-close" type="button" aria-label="关闭节点详情" @click="emit('close')">
            <X :size="15" />
          </button>
        </header>

        <div class="detail-body">
          <p class="detail-goal">{{ node.goal }}</p>

          <div class="detail-status-row">
            <span class="detail-state" :class="node.state">{{ stateLabel }}</span>
            <span class="detail-deliverable"><FileText :size="11" />{{ node.deliverable }}</span>
            <span v-if="node.durationMs !== undefined" class="detail-duration">{{ node.durationMs }}s</span>
            <span v-if="node.repairNote" class="detail-repaired"><Check :size="10" />{{ node.repairNote }}</span>
          </div>

          <section class="detail-section">
            <div class="detail-section-head">
              <ShieldCheck :size="13" />
              <span>验收门</span>
              <span class="detail-section-count">{{ passedCount }}/{{ totalCount }}</span>
            </div>
            <div class="detail-gates">
              <div
                v-for="check in checks"
                :key="check.id"
                class="detail-gate"
                :class="check.status"
              >
                <span class="detail-gate-icon">
                  <Check v-if="check.status === 'pass'" :size="10" />
                  <X v-else-if="check.status === 'fail'" :size="10" />
                  <span v-else class="detail-gate-dot"></span>
                </span>
                <div class="detail-gate-copy">
                  <strong>{{ check.label }}</strong>
                  <span>{{ check.evidence || '尚未验收' }}</span>
                </div>
                <span class="detail-gate-level">{{ levelLabel(check.level) }}</span>
              </div>
            </div>
          </section>

          <section class="detail-section">
            <div class="detail-section-head">
              <FileText :size="13" />
              <span>节点契约</span>
            </div>
            <div class="contract-block">
              <span class="contract-label">必须满足</span>
              <div class="contract-tags">
                <span v-for="item in node.contract.must" :key="item">{{ item }}</span>
              </div>
            </div>
            <div class="contract-block">
              <span class="contract-label">尽量满足</span>
              <div class="contract-tags should">
                <span v-for="item in node.contract.should" :key="item">{{ item }}</span>
              </div>
            </div>
            <div class="contract-block">
              <span class="contract-label">不可越过</span>
              <div class="contract-tags must-not">
                <span v-for="item in node.contract.mustNot" :key="item">{{ item }}</span>
              </div>
            </div>
          </section>

          <section v-if="node.artifacts.length" class="detail-section">
            <div class="detail-section-head">
              <PackageCheck :size="13" />
              <span>节点成果</span>
            </div>
            <button
              v-for="artifact in node.artifacts"
              :key="artifact.id"
              class="detail-artifact"
              type="button"
              @click="emit('preview', artifact)"
            >
              <span class="detail-artifact-icon"><Eye :size="13" /></span>
              <span class="detail-artifact-copy">
                <strong>{{ artifact.name }}</strong>
                <span>{{ artifact.meta }} · {{ artifact.sizeLabel }}</span>
              </span>
              <ChevronRight :size="13" />
            </button>
          </section>

          <section v-if="exception && exception.nodeId === node.id" class="detail-exception">
            <div class="detail-exception-head"><AlertTriangle :size="14" />{{ exception.title }}</div>
            <p>{{ exception.message }}</p>
            <div class="detail-exception-actions">
              <button class="detail-repair" type="button" @click="emit('repair')">
                <Wand2 :size="12" />{{ exception.repairLabel }}
              </button>
              <button class="detail-ghost" type="button" @click="emit('rerun')">
                <RotateCcw :size="12" />只重跑本节点
              </button>
            </div>
          </section>
        </div>

        <footer class="detail-foot">
          <span>节点参数由契约自动推导，不需要逐项填表。</span>
          <button v-if="node.state === 'awaiting'" class="detail-approve" type="button" @click="emit('approve')">
            通过并继续
            <ArrowRight :size="12" />
          </button>
          <button class="detail-ghost" type="button" @click="emit('close')">关闭</button>
        </footer>
      </aside>
    </div>
  </Teleport>
</template>

<script setup lang="ts">
import { computed, nextTick, onMounted, ref } from 'vue'
import {
  AlertTriangle,
  ArrowRight,
  Check,
  ChevronRight,
  Eye,
  FileText,
  PackageCheck,
  RotateCcw,
  ShieldCheck,
  Wand2,
  X,
} from 'lucide-vue-next'
import type { ArtifactRef, GateLevel, NodeState, OutcomeException, OutcomeNode } from '../types'

defineOptions({ name: 'OutcomeNodeDetail' })

const props = defineProps<{
  node: OutcomeNode
  exception: OutcomeException | null
}>()

const emit = defineEmits<{
  (e: 'close'): void
  (e: 'preview', artifact: ArtifactRef): void
  (e: 'approve'): void
  (e: 'repair'): void
  (e: 'rerun'): void
}>()

const closeButton = ref<HTMLElement | null>(null)
const checks = computed(() => props.node.report?.checks ?? props.node.gateChecks)
const totalCount = computed(() => props.node.report?.total ?? checks.value.length)
const passedCount = computed(() => props.node.report?.passed ?? 0)

const stateLabel = computed(() => {
  const labels: Record<NodeState, string> = {
    queued: '等待执行',
    running: '执行中',
    checking: '验收中',
    awaiting: '待确认',
    passed: '已通过',
    failed: '未通过',
    repairing: '修复中',
  }
  return labels[props.node.state]
})

function levelLabel(level: GateLevel) {
  const labels: Record<GateLevel, string> = {
    artifact: '机器',
    contract: '契约',
    semantic: '语义',
  }
  return labels[level]
}

onMounted(() => {
  nextTick(() => closeButton.value?.focus())
})
</script>

<style scoped>
.node-detail-layer {
  position: fixed;
  inset: 0;
  z-index: 1200;
  display: flex;
  align-items: stretch;
  justify-content: flex-end;
  padding: 0;
  background: rgba(2, 6, 23, 0.58);
  backdrop-filter: blur(3px);
}
.node-detail {
  display: flex;
  width: min(438px, 100%);
  height: 100%;
  min-width: 0;
  flex-direction: column;
  border-left: 1px solid var(--color-border-subtle);
  background: var(--color-bg-panel);
  box-shadow: -20px 0 60px rgba(0, 0, 0, 0.28);
}
.detail-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 10px;
  padding: 17px 18px 13px;
  border-bottom: 1px solid var(--color-border-subtle);
}
.detail-head-copy { min-width: 0; }
.detail-eyebrow {
  color: var(--color-text-quaternary);
  font-family: var(--font-family-mono);
  font-size: 9px;
  letter-spacing: 0.1em;
}
.detail-head h2 {
  margin: 3px 0 0;
  color: var(--color-text-primary);
  font-size: 19px;
  line-height: 1.3;
}
.detail-close {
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
.detail-close:hover { border-color: var(--color-primary-border); color: var(--color-primary-300); }

.detail-body { flex: 1; overflow-y: auto; padding: 15px 18px 20px; }
.detail-goal { margin: 0; color: var(--color-text-secondary); font-size: 12px; line-height: 1.65; }
.detail-status-row {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 7px;
  margin-top: 10px;
}
.detail-state {
  padding: 3px 7px;
  border-radius: 999px;
  background: var(--color-bg-panel-soft);
  color: var(--color-text-tertiary);
  font-size: 10px;
}
.detail-state.running,
.detail-state.checking,
.detail-state.repairing { background: var(--color-primary-soft); color: var(--color-primary-300); }
.detail-state.awaiting { background: var(--color-status-warning-soft); color: var(--color-warning-400); }
.detail-state.passed { background: var(--color-status-success-soft); color: var(--color-success-400); }
.detail-state.failed { background: var(--color-status-error-soft); color: var(--color-error-400); }
.detail-deliverable,
.detail-duration {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  color: var(--color-text-tertiary);
  font-family: var(--font-family-mono);
  font-size: 10px;
}
.detail-repaired { display: inline-flex; align-items: center; gap: 2px; color: var(--color-success-400); font-size: 9.5px; }

.detail-section { margin-top: 19px; }
.detail-section-head {
  display: flex;
  align-items: center;
  gap: 6px;
  padding-bottom: 7px;
  border-bottom: 1px solid var(--color-border-subtle);
  color: var(--color-text-primary);
  font-size: 11px;
  font-weight: 700;
}
.detail-section-head svg { color: var(--color-primary-400); }
.detail-section-count { margin-left: auto; color: var(--color-text-quaternary); font-family: var(--font-family-mono); font-size: 9.5px; font-weight: 400; }

.detail-gates { display: flex; flex-direction: column; gap: 6px; margin-top: 9px; }
.detail-gate {
  display: flex;
  align-items: flex-start;
  gap: 7px;
  padding: 7px 8px;
  border: 1px solid var(--color-border-subtle);
  border-radius: 7px;
  background: var(--color-bg-panel-soft);
}
.detail-gate.pass { border-color: color-mix(in srgb, var(--color-status-success-border) 46%, var(--color-border-subtle)); }
.detail-gate.fail { border-color: var(--color-status-error-border); background: color-mix(in srgb, var(--color-status-error-soft) 42%, var(--color-bg-panel-soft)); }
.detail-gate-icon {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 15px;
  height: 15px;
  flex: none;
  color: var(--color-text-quaternary);
}
.detail-gate.pass .detail-gate-icon { color: var(--color-success-400); }
.detail-gate.fail .detail-gate-icon { color: var(--color-error-400); }
.detail-gate-dot { width: 4px; height: 4px; border-radius: 50%; background: currentColor; }
.detail-gate-copy { min-width: 0; flex: 1; }
.detail-gate-copy strong { display: block; color: var(--color-text-secondary); font-size: 10.5px; line-height: 1.4; }
.detail-gate-copy span { display: block; overflow: hidden; margin-top: 2px; color: var(--color-text-quaternary); font-size: 9px; line-height: 1.4; text-overflow: ellipsis; white-space: nowrap; }
.detail-gate-level { flex: none; color: var(--color-text-quaternary); font-size: 8.5px; }

.contract-block { margin-top: 9px; }
.contract-label { color: var(--color-text-quaternary); font-size: 9px; }
.contract-tags { display: flex; flex-wrap: wrap; gap: 4px; margin-top: 4px; }
.contract-tags span {
  padding: 3px 6px;
  border: 1px solid var(--color-border-subtle);
  border-radius: 4px;
  color: var(--color-text-secondary);
  font-size: 9px;
  line-height: 1.35;
}
.contract-tags.should span { color: var(--color-text-tertiary); }
.contract-tags.must-not span { border-color: var(--color-status-error-border); color: var(--color-error-300); background: color-mix(in srgb, var(--color-status-error-soft) 36%, transparent); }

.detail-artifact {
  display: flex;
  width: 100%;
  align-items: center;
  gap: 8px;
  margin-top: 7px;
  padding: 8px;
  border: 1px solid var(--color-border-subtle);
  border-radius: 7px;
  background: var(--color-bg-panel-soft);
  text-align: left;
}
.detail-artifact:hover { border-color: var(--color-primary-border); }
.detail-artifact-icon {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 26px;
  height: 26px;
  flex: none;
  border-radius: 5px;
  background: var(--color-primary-soft);
  color: var(--color-primary-400);
}
.detail-artifact-copy { display: flex; flex-direction: column; gap: 2px; min-width: 0; flex: 1; }
.detail-artifact-copy strong { overflow: hidden; color: var(--color-text-primary); font-size: 10.5px; text-overflow: ellipsis; white-space: nowrap; }
.detail-artifact-copy span { overflow: hidden; color: var(--color-text-quaternary); font-size: 9px; text-overflow: ellipsis; white-space: nowrap; }

.detail-exception {
  margin-top: 18px;
  padding: 10px;
  border: 1px solid var(--color-status-error-border);
  border-radius: 8px;
  background: color-mix(in srgb, var(--color-status-error-soft) 50%, transparent);
}
.detail-exception-head { display: flex; align-items: center; gap: 5px; color: var(--color-error-400); font-size: 11px; font-weight: 700; }
.detail-exception p { margin: 5px 0 0; color: var(--color-text-tertiary); font-size: 10px; line-height: 1.55; }
.detail-exception-actions { display: flex; flex-wrap: wrap; gap: 5px; margin-top: 8px; }
.detail-repair,
.detail-ghost,
.detail-approve {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  height: 27px;
  padding: 0 8px;
  border-radius: 5px;
  font-size: 9.5px;
}
.detail-repair { border: 1px solid var(--color-status-error-border); background: var(--color-status-error-soft); color: var(--color-error-300); }
.detail-ghost { border: 1px solid var(--color-border-subtle); color: var(--color-text-secondary); background: transparent; }
.detail-ghost:hover { border-color: var(--color-primary-border); color: var(--color-primary-300); }
.detail-approve { background: var(--color-primary-500); color: var(--color-text-inverse); font-weight: 700; }
.detail-approve:hover { background: var(--color-primary-400); }

.detail-foot {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 12px 18px;
  border-top: 1px solid var(--color-border-subtle);
  color: var(--color-text-quaternary);
  font-size: 9px;
}
.detail-foot span { flex: 1; line-height: 1.45; }
.detail-foot .detail-ghost { flex: none; }
@media (max-width: 540px) {
  .node-detail-layer { align-items: flex-end; }
  .node-detail { width: 100%; height: min(86vh, 660px); border-top: 1px solid var(--color-border-subtle); border-left: 0; border-radius: 14px 14px 0 0; }
  .detail-foot { padding-bottom: 18px; }
}
</style>
