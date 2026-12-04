// components/global/StewardActivityDock.vue
// 非 /agent 页面的全局任务浮窗：显示后台对话的当前阶段、工具数、用时和审批数。

<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import {
  AlertTriangle,
  ArrowUpRight,
  CheckCircle2,
  Loader2,
  Square,
  X,
} from 'lucide-vue-next'
import { useStewardActivityStore } from '@/stores/stewardActivityStore'

const router = useRouter()
const activity = useStewardActivityStore()
const now = ref(Date.now())
let timer: number | undefined

const title = computed(() => {
  if (activity.status === 'error') return '执行失败'
  if (activity.status === 'done') return '本轮已完成'
  return '正在执行'
})

const elapsed = computed(() => {
  const end = activity.running ? now.value : activity.finishedAt
  const seconds = Math.max(0, Math.round((end - activity.startedAt) / 1000))
  const minutes = Math.floor(seconds / 60)
  return `${String(minutes).padStart(2, '0')}:${String(seconds % 60).padStart(2, '0')}`
})

function openAgent() {
  activity.markRead()
  router.push({
    path: '/agent',
    query: activity.sessionId ? { session: activity.sessionId } : {},
  })
}

function dismiss() {
  activity.dismiss()
}

function stop() {
  activity.stop()
}

onMounted(() => {
  // 浮窗只会在非 /agent 页面挂载；这里兜底把前台标记关掉，
  // 避免路由切换时 AgentView 卸载钩子未及时执行，导致完成状态被判为“已读”。
  activity.setForeground(false)
  timer = window.setInterval(() => {
    now.value = Date.now()
  }, 1000)
})

onUnmounted(() => {
  if (timer !== undefined) window.clearInterval(timer)
})
</script>

<template>
  <aside
    v-if="activity.visible"
    class="steward-dock"
    :class="activity.status"
    role="status"
    aria-live="polite"
  >
    <header class="dock-head">
      <span class="dock-avatar">
        <img src="/agent-aoshio.png" alt="" />
      </span>
      <div class="dock-title">
        <span class="dock-kicker">STEWARD / 001</span>
        <strong>{{ title }}</strong>
      </div>
      <button
        v-if="!activity.running"
        type="button"
        class="dock-icon"
        title="关闭浮窗"
        aria-label="关闭浮窗"
        @click="dismiss"
      >
        <X :size="14" />
      </button>
    </header>

    <div class="dock-body">
      <div class="dock-state">
        <Loader2 v-if="activity.running" :size="14" class="spin" />
        <CheckCircle2 v-else-if="activity.status === 'done'" :size="14" />
        <AlertTriangle v-else :size="14" />
        <span>{{ activity.hint || '等待下一段进展' }}</span>
      </div>
      <p v-if="activity.status === 'error' && activity.error" class="dock-error">
        {{ activity.error }}
      </p>
      <p v-else-if="activity.preview" class="dock-preview">{{ activity.preview }}</p>
    </div>

    <footer class="dock-foot">
      <span class="dock-meta">
        {{ activity.toolCount }} 个工具
        <template v-if="activity.approvalCount"> · {{ activity.approvalCount }} 条审批</template>
      </span>
      <span class="dock-time">{{ elapsed }}</span>
      <button
        v-if="activity.running"
        type="button"
        class="dock-action ghost"
        @click="stop"
      >
        <Square :size="12" />
        停止
      </button>
      <button type="button" class="dock-action primary" @click="openAgent">
        {{ activity.running ? '回到管家' : '查看结果' }}
        <ArrowUpRight :size="13" />
      </button>
    </footer>
  </aside>
</template>

<style scoped>
.steward-dock {
  position: fixed;
  right: 24px;
  bottom: 96px;
  z-index: 1200;
  width: min(330px, calc(100vw - 32px));
  padding: 12px;
  border: 1px solid rgba(53, 221, 203, 0.24);
  border-radius: 14px;
  background:
    linear-gradient(145deg, rgba(8, 20, 20, 0.96), rgba(5, 11, 12, 0.98));
  box-shadow:
    0 18px 46px rgba(0, 0, 0, 0.55),
    0 0 0 1px rgba(255, 255, 255, 0.02) inset;
  color: var(--color-text-primary, #e8f4f1);
  font-family: var(--font-family-sans);
  backdrop-filter: blur(14px);
  animation: dock-in 180ms ease-out;
}

.steward-dock.done {
  border-color: rgba(53, 221, 203, 0.36);
}

.steward-dock.error {
  border-color: rgba(248, 113, 113, 0.38);
}

.dock-head {
  display: flex;
  align-items: center;
  gap: 9px;
}

.dock-avatar {
  width: 32px;
  height: 32px;
  flex: 0 0 32px;
  border: 1px solid rgba(53, 221, 203, 0.24);
  border-radius: 9px;
  overflow: hidden;
  background: rgba(20, 184, 166, 0.08);
}

.dock-avatar img {
  width: 100%;
  height: 100%;
  object-fit: cover;
}

.dock-title {
  min-width: 0;
  display: flex;
  flex-direction: column;
  gap: 2px;
  flex: 1;
}

.dock-kicker {
  color: var(--steward-teal, #35ddcb);
  font-family: var(--font-family-mono);
  font-size: 8px;
  letter-spacing: 0.12em;
}

.dock-title strong {
  font-size: 12.5px;
  font-weight: 580;
}

.dock-icon {
  width: 26px;
  height: 26px;
  display: grid;
  place-items: center;
  flex: 0 0 26px;
  border: 1px solid transparent;
  border-radius: 7px;
  background: transparent;
  color: rgba(228, 241, 238, 0.45);
  cursor: pointer;
}

.dock-icon:hover {
  border-color: rgba(255, 255, 255, 0.12);
  color: var(--color-text-primary, #e8f4f1);
}

.dock-body {
  margin-top: 10px;
  padding: 9px 10px;
  border: 1px solid rgba(255, 255, 255, 0.05);
  border-radius: 9px;
  background: rgba(255, 255, 255, 0.025);
}

.dock-state {
  display: flex;
  align-items: center;
  gap: 6px;
  color: rgba(228, 241, 238, 0.72);
  font-size: 10.5px;
  line-height: 1.5;
}

.dock-state svg {
  flex: 0 0 auto;
  color: var(--steward-teal, #35ddcb);
}

.steward-dock.error .dock-state svg {
  color: #f87171;
}

.dock-preview,
.dock-error {
  margin: 6px 0 0;
  color: rgba(228, 241, 238, 0.42);
  font-size: 9.5px;
  line-height: 1.55;
  display: -webkit-box;
  -webkit-line-clamp: 3;
  -webkit-box-orient: vertical;
  overflow: hidden;
}

.dock-error {
  color: #fca5a5;
}

.dock-foot {
  display: flex;
  align-items: center;
  gap: 7px;
  margin-top: 9px;
}

.dock-meta,
.dock-time {
  color: rgba(228, 241, 238, 0.4);
  font-family: var(--font-family-mono);
  font-size: 9px;
  white-space: nowrap;
}

.dock-time {
  margin-left: auto;
}

.dock-action {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  height: 27px;
  padding: 0 9px;
  border-radius: 7px;
  font-size: 9.5px;
  white-space: nowrap;
  cursor: pointer;
}

.dock-action.ghost {
  border: 1px solid rgba(255, 255, 255, 0.12);
  background: transparent;
  color: rgba(228, 241, 238, 0.62);
}

.dock-action.primary {
  border: 1px solid rgba(53, 221, 203, 0.4);
  background: rgba(20, 184, 166, 0.14);
  color: var(--steward-teal, #35ddcb);
}

.dock-action:hover {
  filter: brightness(1.18);
}

.spin {
  animation: dock-spin 900ms linear infinite;
}

@keyframes dock-spin {
  to { transform: rotate(360deg); }
}

@keyframes dock-in {
  from { opacity: 0; transform: translateY(8px); }
  to { opacity: 1; transform: translateY(0); }
}

@media (prefers-reduced-motion: reduce) {
  .steward-dock,
  .spin {
    animation: none;
  }
}

@media (max-width: 640px) {
  .steward-dock {
    left: 12px;
    right: 12px;
    bottom: 12px;
    width: auto;
  }
}
</style>
