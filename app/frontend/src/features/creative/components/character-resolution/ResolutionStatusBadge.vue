<!-- C4.1 — ResolutionStatusBadge.vue
     Blueprint ref: §C4.1, §4 Status-Behavior Matrix

     Displays the resolution status as a color-coded badge.
     Statuses: verified | needs_confirmation | ambiguous | unresolved | blocked -->
<script setup lang="ts">
import { computed } from 'vue'
import { CheckCircle, AlertTriangle, HelpCircle, SearchX, ShieldX } from 'lucide-vue-next'
import type { DisplayStatus } from '@/core/types/character-resolution'

interface Props {
  status: DisplayStatus
  warnings?: string[]
  showLabel?: boolean
  size?: 'sm' | 'md'
}

const props = withDefaults(defineProps<Props>(), {
  warnings: () => [],
  showLabel: true,
  size: 'md',
})

const config = computed(() => {
  switch (props.status) {
    case 'verified':
      return {
        icon: CheckCircle,
        color: '#10b981',
        bg: '#ecfdf5',
        border: '#a7f3d0',
        label: '已核验',
        weight: 'bold',
      }
    case 'needs_confirmation':
      return {
        icon: AlertTriangle,
        color: '#f59e0b',
        bg: '#fffbeb',
        border: '#fde68a',
        label: '待确认',
        weight: 'medium',
      }
    case 'ambiguous':
      return {
        icon: HelpCircle,
        color: '#f97316',
        bg: '#fff7ed',
        border: '#fed7aa',
        label: '需消歧',
        weight: 'medium',
      }
    case 'unresolved':
      return {
        icon: SearchX,
        color: '#6b7280',
        bg: '#f9fafb',
        border: '#e5e7eb',
        label: '未识别',
        weight: 'normal',
      }
    case 'blocked':
      return {
        icon: ShieldX,
        color: '#ef4444',
        bg: '#fef2f2',
        border: '#fecaca',
        label: '安全阻断',
        weight: 'bold',
      }
    default:
      return {
        icon: HelpCircle,
        color: '#6b7280',
        bg: '#f9fafb',
        border: '#e5e7eb',
        label: props.status,
        weight: 'normal',
      }
  }
})

const badgeClass = computed(() =>
  props.size === 'sm' ? 'badge-sm' : 'badge-md'
)

const typoWarning = computed(() =>
  props.warnings.includes('typo_corrected')
)
</script>

<template>
  <span
    class="resolution-badge"
    :class="badgeClass"
    :style="{
      color: config.color,
      backgroundColor: config.bg,
      borderColor: config.border,
      fontWeight: config.weight === 'bold' ? 600 : config.weight === 'medium' ? 500 : 400,
    }"
  >
    <component :is="config.icon" :size="size === 'sm' ? 14 : 16" />
    <span v-if="showLabel" class="badge-label">{{ config.label }}</span>
    <span v-if="typoWarning" class="typo-tag">错字修正</span>
  </span>
</template>

<style scoped>
.resolution-badge {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  border: 1px solid;
  border-radius: 6px;
  white-space: nowrap;
  user-select: none;
}
.badge-sm {
  padding: 1px 6px;
  font-size: 11px;
  gap: 2px;
}
.badge-md {
  padding: 2px 8px;
  font-size: 12px;
}
.badge-label {
  line-height: 1;
}
.typo-tag {
  margin-left: 2px;
  padding: 0 4px;
  font-size: 10px;
  border-radius: 3px;
  background: rgba(245, 158, 11, 0.15);
  color: #b45309;
}
</style>
