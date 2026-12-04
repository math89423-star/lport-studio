<!-- shared/copilot/ContextUsageBar.vue — 上下文用量进度条 + 压缩按钮 -->
<script setup lang="ts">
import { computed } from 'vue'
import { Gauge, Shrink, Loader } from 'lucide-vue-next'

interface Props {
  used?: number
  total?: number
  percentage?: number
  loading?: boolean
  compressing?: boolean
  cacheHitTokens?: number
  cacheMissTokens?: number
}

const props = withDefaults(defineProps<Props>(), {
  used: 0,
  total: 0,
  percentage: 0,
  loading: false,
  compressing: false,
  cacheHitTokens: 0,
  cacheMissTokens: 0,
})

interface Emits {
  (e: 'compress'): void
}

const emit = defineEmits<Emits>()

// ── 格式化 ──

const percentageFormatted = computed(() => `${props.percentage.toFixed(1)}%`)

function fmtTokens(n: number): string {
  if (n >= 1_000_000) return `${(n / 1_000_000).toFixed(1)}M`
  if (n >= 1_000) return `${(n / 1_000).toFixed(1)}K`
  return String(n)
}

const usedFormatted = computed(() => fmtTokens(props.used))
const totalFormatted = computed(() => fmtTokens(props.total))

// ── 颜色阈值 ──

const barColor = computed(() => {
  if (props.percentage >= 90) return 'var(--color-danger, #ef4444)'
  if (props.percentage >= 70) return 'var(--color-warning, #f59e0b)'
  return 'var(--color-brand-primary, #06b6d4)'
})

const barWidth = computed(() => `${Math.min(props.percentage, 100)}%`)

// ── 压缩按钮 disabled ──

const compressDisabled = computed(
  () => props.loading || props.compressing
)
</script>

<template>
  <div v-if="total > 0" :class="['context-usage-bar', { 'is-compressing': compressing }]">
    <div class="bar-header">
      <div class="bar-label">
        <Gauge :size="14" />
        <span>上下文用量</span>
      </div>
      <button
        class="compress-btn"
        :disabled="compressDisabled"
        @click="emit('compress')"
        title="压缩早期对话以释放上下文空间"
      >
        <Loader v-if="compressing" :size="14" class="spin" />
        <Shrink v-else :size="14" />
        <span>{{ compressing ? '压缩中...' : '压缩' }}</span>
      </button>
    </div>
    <div class="bar-track">
      <div
        class="bar-fill"
        :style="{ width: barWidth, background: barColor }"
      ></div>
    </div>
    <div class="bar-footer">
      <span class="bar-used">{{ usedFormatted }} / {{ totalFormatted }} tokens</span>
      <span class="bar-pct">{{ percentageFormatted }}</span>
    </div>
    <div v-if="cacheHitTokens > 0 || cacheMissTokens > 0" class="cache-info">
      <span class="cache-hit">命中 {{ fmtTokens(cacheHitTokens) }}</span>
      <span class="cache-miss">未命中 {{ fmtTokens(cacheMissTokens) }}</span>
    </div>

    <!-- 用量预警: 接近上限时提示用户 -->
    <div v-if="percentage >= 85" :class="['usage-warning', { 'usage-critical': percentage >= 95 }]">
      <template v-if="percentage >= 95">
        ⚠️ 上下文即将用尽 ({{ percentageFormatted }})，建议压缩或开启新会话
      </template>
      <template v-else>
        上下文用量较高 ({{ percentageFormatted }})，可考虑压缩历史
      </template>
    </div>
  </div>
</template>

<style scoped>
.context-usage-bar {
  margin: 0 16px 8px;
  padding: 10px 12px;
  background: var(--color-bg-input);
  border: 1px solid var(--color-border-subtle);
  border-radius: 8px;
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.bar-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
}

.bar-label {
  display: flex;
  align-items: center;
  gap: 6px;
  font-size: 12px;
  font-weight: 600;
  color: var(--color-text-secondary);
}

.compress-btn {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  padding: 3px 8px;
  border: 1px solid var(--color-border-default);
  border-radius: 5px;
  background: var(--color-bg-elevated);
  color: var(--color-text-secondary);
  font-size: 11px;
  cursor: pointer;
  transition: all 0.15s;
}

.compress-btn:hover:not(:disabled) {
  background: var(--color-brand-primary-soft);
  border-color: var(--color-brand-primary);
  color: var(--color-brand-primary);
}

.compress-btn:disabled {
  opacity: 0.4;
  cursor: not-allowed;
}

.bar-track {
  height: 6px;
  background: var(--color-bg-secondary);
  border-radius: 3px;
  overflow: hidden;
}

.bar-fill {
  height: 100%;
  border-radius: 3px;
  transition: width 0.3s ease, background 0.3s ease;
  min-width: 2px;
}

.bar-footer {
  display: flex;
  justify-content: space-between;
  font-size: 11px;
  color: var(--color-text-tertiary);
}

.bar-pct {
  font-weight: 600;
  color: var(--color-text-secondary);
}

.cache-info {
  display: flex;
  gap: 12px;
  font-size: 11px;
}

.cache-hit {
  color: var(--color-success, #22c55e);
}

.cache-miss {
  color: var(--color-text-tertiary);
}

/* ── 压缩动画 ── */

/* ── 用量预警 ── */

.usage-warning {
  margin-top: 4px;
  padding: 6px 10px;
  background: rgba(245, 158, 11, 0.1);
  border: 1px solid rgba(245, 158, 11, 0.3);
  border-radius: 5px;
  font-size: 11px;
  color: var(--color-warning, #d97706);
  line-height: 1.4;
}

.usage-warning.usage-critical {
  background: rgba(239, 68, 68, 0.1);
  border-color: rgba(239, 68, 68, 0.3);
  color: var(--color-danger, #dc2626);
}

.context-usage-bar.is-compressing {
  animation: compressPulse 1.5s ease-in-out infinite;
  border-color: var(--color-brand-primary);
  background: var(--color-brand-primary-soft);
}

@keyframes compressPulse {
  0%, 100% { opacity: 1; }
  50% { opacity: 0.6; }
}

.spin {
  animation: spin 1s linear infinite;
}

@keyframes spin {
  from { transform: rotate(0deg); }
  to { transform: rotate(360deg); }
}
</style>
