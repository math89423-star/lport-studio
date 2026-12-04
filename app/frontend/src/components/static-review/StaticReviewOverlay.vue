<!-- StaticReviewOverlay — Phase A 静态审查全屏覆盖层 -->

<template>
  <Teleport to="body">
    <Transition name="overlay-fade">
      <div v-if="visible" class="sro-overlay" @keydown.esc="onClose">
        <!-- Toolbar -->
        <div class="sro-toolbar">
          <div class="sro-toolbar-left">
            <component :is="ShieldCheck" :size="18" />
            <span class="sro-title">静态审查</span>
            <span v-if="session" class="sro-run-id">— run: {{ session.run_id }}</span>
            <span
              v-if="session"
              class="sro-status-badge"
              :class="session.status"
            >{{ statusLabel }}</span>
          </div>
          <div class="sro-toolbar-right">
            <button
              v-if="session && session.status === 'reviewed'"
              class="sro-toolbar-btn"
              :disabled="loading"
              @click="onRefresh"
            >
              <component :is="RefreshCw" :size="14" />
              <span>重新审查</span>
            </button>
            <button class="sro-toolbar-btn sro-btn-close" @click="onClose">
              <component :is="X" :size="16" />
            </button>
          </div>
        </div>

        <!-- Body -->
        <div class="sro-body">
          <StaticReviewPanel
            :session="session"
            :loading="loading"
            :error="error"
            @yes="(pid: string) => $emit('yes', pid)"
            @no="(pid: string) => $emit('no', pid)"
            @other="(pid: string, ops: any[]) => $emit('other', pid, ops)"
          />
        </div>
      </div>
    </Transition>
  </Teleport>
</template>

<script setup lang="ts">
import { computed, onMounted, onUnmounted } from 'vue'
import { ShieldCheck, X, RefreshCw } from 'lucide-vue-next'
import StaticReviewPanel from './StaticReviewPanel.vue'

const props = defineProps<{
  visible: boolean
  session: any | null
  loading: boolean
  error: string | null
}>()

const emit = defineEmits<{
  close: []
  refresh: []
  yes: [proposalId: string]
  no: [proposalId: string]
  other: [proposalId: string, ops: any[]]
}>()

const statusLabel = computed(() => {
  const map: Record<string, string> = {
    pack_built: 'ContextPack 已构建',
    reviewed: '审查完成',
    lint_failed: 'Linter 失败',
    decided: '已完成决策',
    stale: '已失效',
  }
  return map[props.session?.status] || props.session?.status || ''
})

function onClose() {
  emit('close')
}

function onRefresh() {
  emit('refresh')
}

// ESC key handling
function onKeydown(e: KeyboardEvent) {
  if (e.key === 'Escape') {
    onClose()
  }
}

onMounted(() => {
  document.addEventListener('keydown', onKeydown)
})

onUnmounted(() => {
  document.removeEventListener('keydown', onKeydown)
})
</script>

<style scoped>
.sro-overlay {
  position: fixed;
  inset: 0;
  z-index: 9998;
  background: var(--color-surface-canvas);
  display: flex;
  flex-direction: column;
  overflow: hidden;
}

/* ── Toolbar ────────────────────────────────────────────────── */

.sro-toolbar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 10px 16px;
  background: var(--color-surface-card);
  border-bottom: 1px solid var(--color-border);
  flex-shrink: 0;
}

.sro-toolbar-left {
  display: flex;
  align-items: center;
  gap: 8px;
  color: var(--color-text-primary);
}

.sro-title {
  font-weight: 600;
  font-size: 15px;
  color: var(--color-text-heading);
}

.sro-run-id {
  font-size: 13px;
  color: var(--color-text-tertiary);
  font-family: monospace;
}

.sro-status-badge {
  padding: 2px 8px;
  border-radius: 4px;
  font-size: 12px;
  font-weight: 600;
}

.sro-status-badge.reviewed {
  background: var(--color-success-bg);
  color: var(--color-success);
}

.sro-status-badge.lint_failed {
  background: var(--color-error-bg);
  color: var(--color-error);
}

.sro-status-badge.stale {
  background: var(--color-warning-bg);
  color: var(--color-warning);
}

.sro-status-badge.decided {
  background: var(--color-brand-primary-soft);
  color: var(--color-brand-primary);
}

.sro-toolbar-right {
  display: flex;
  align-items: center;
  gap: 8px;
}

.sro-toolbar-btn {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 6px 12px;
  border: 1px solid var(--color-border);
  border-radius: 6px;
  background: transparent;
  color: var(--color-text-secondary);
  font-size: 13px;
  cursor: pointer;
  transition: background 0.15s;
}

.sro-toolbar-btn:hover:not(:disabled) {
  background: var(--color-interact-hover);
}

.sro-toolbar-btn:disabled {
  opacity: 0.4;
  cursor: not-allowed;
}

.sro-btn-close {
  border: none;
  padding: 4px;
}

/* ── Body ──────────────────────────────────────────────────── */

.sro-body {
  flex: 1;
  overflow-y: auto;
  padding: 20px 24px;
}

/* ── Transition ─────────────────────────────────────────────── */

.overlay-fade-enter-active,
.overlay-fade-leave-active {
  transition: opacity 0.2s ease;
}

.overlay-fade-enter-from,
.overlay-fade-leave-to {
  opacity: 0;
}
</style>
