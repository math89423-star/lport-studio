<!-- C4.4 — ConflictSafetySummary.vue
     Blueprint ref: §C4.4 C3 冲突与安全结果的前端解释

     Explains C3 deterministic transform results to the user.
     Shows: suppressed_default_outfit_tags, applied_creative_tags, support_tags, safety_gate.

     Audit requirement: 展示必须是解释性，不是二次决策。
     用户不能在此处打开被 safety block 的路线。 -->
<script setup lang="ts">
import { computed } from 'vue'
import { Shirt, Shield, Tag, AlertTriangle } from 'lucide-vue-next'
import type { ResolutionConflict, ResolutionSafety } from '@/core/types/character-resolution'

interface Props {
  conflict?: ResolutionConflict | null
  safety?: ResolutionSafety
  characterName?: string
}

const props = withDefaults(defineProps<Props>(), {
  conflict: null,
  safety: () => ({ renderer_gate: 'restrict', safety_flags: [] }),
  characterName: '',
})

const hasConflict = computed(() =>
  props.conflict && props.conflict.conflict_status !== 'none'
)

const conflictStatusLabel = computed(() => {
  if (!props.conflict) return ''
  const labels: Record<string, string> = {
    'none': '',
    'conflict_detected': '服装冲突已检测',
    'creative_only': '仅创意服装',
    'no_default_outfit': '无默认装数据',
    'blocked_by_safety': '安全阻断',
  }
  return labels[props.conflict.conflict_status] || props.conflict.conflict_status
})

const regionLabels: Record<string, string> = {
  'headwear': '头饰',
  'upper': '上装',
  'lower': '下装',
  'full_body_outfit': '全身装',
  'legwear': '腿饰',
  'footwear': '鞋履',
  'accessories': '配饰',
}

function regionLabel(region: string): string {
  return regionLabels[region] || region
}

const suppressedList = computed(() => {
  if (!props.conflict?.suppressed_default_outfit_tags) return []
  const entries: Array<{ region: string; tags: string[] }> = []
  for (const [region, tags] of Object.entries(props.conflict.suppressed_default_outfit_tags)) {
    if (tags.length > 0) entries.push({ region, tags })
  }
  return entries
})

const safetyLabel = computed(() => {
  const gate = props.safety?.renderer_gate || 'restrict'
  const labels: Record<string, string> = {
    'pass': '通过',
    'restrict': '限制',
    'block': '阻断',
  }
  return labels[gate] || gate
})

const safetyColor = computed(() => {
  const gate = props.safety?.renderer_gate || 'restrict'
  if (gate === 'block') return '#ef4444'
  if (gate === 'restrict') return '#f59e0b'
  return '#10b981'
})
</script>

<template>
  <div v-if="hasConflict || (safety && safety.renderer_gate !== 'pass')" class="conflict-safety-summary">
    <!-- Header -->
    <div class="summary-header">
      <Shirt :size="16" />
      <span>C3 服装冲突报告</span>
      <span v-if="characterName" class="char-name">{{ characterName }}</span>
    </div>

    <!-- Conflict status -->
    <div v-if="hasConflict" class="summary-block">
      <div class="block-title">
        <Tag :size="14" />
        冲突状态：{{ conflictStatusLabel }}
      </div>

      <!-- Suppressed default outfit tags -->
      <div v-if="suppressedList.length > 0" class="block-section">
        <div class="section-label">已抑制默认装 tag：</div>
        <div v-for="entry in suppressedList" :key="entry.region" class="region-row">
          <span class="region-name">{{ regionLabel(entry.region) }}</span>
          <span class="region-tags">{{ entry.tags.join(', ') }}</span>
        </div>
      </div>

      <!-- Applied creative tags -->
      <div v-if="conflict?.applied_creative_tags?.length" class="block-section">
        <div class="section-label">已应用创意服装：</div>
        <span class="creative-tags">{{ conflict!.applied_creative_tags.join(', ') }}</span>
      </div>

      <!-- Support signals -->
      <div v-if="conflict?.support_tags?.length" class="block-section">
        <div class="section-label">支持信号：</div>
        <span class="support-tags">{{ conflict!.support_tags.join(', ') }}</span>
      </div>

      <!-- Identity preserved -->
      <div v-if="conflict?.character_token" class="block-section identity-note">
        身份锚点已保留：{{ conflict!.character_token }}
      </div>
    </div>

    <!-- Safety gate -->
    <div class="summary-block safety-block" :style="{ borderLeftColor: safetyColor }">
      <div class="block-title">
        <Shield :size="14" :color="safetyColor" />
        安全状态：
        <span :style="{ color: safetyColor, fontWeight: 600 }">{{ safetyLabel }}</span>
      </div>
      <div v-if="safety?.safety_flags?.length" class="safety-flags">
        <AlertTriangle :size="12" color="#f59e0b" />
        <span v-for="flag in safety.safety_flags" :key="flag" class="flag-tag">{{ flag }}</span>
      </div>
    </div>

    <!-- Disclaimer -->
    <div class="disclaimer">
      此报告由系统自动生成，展示服装冲突解决结果。不作为角色库内容承诺。
    </div>
  </div>
</template>

<style scoped>
.conflict-safety-summary {
  border: 1px solid #e5e7eb;
  border-radius: 8px;
  padding: 12px;
  font-size: 12px;
  color: #4b5563;
  background: #fafafa;
}
.summary-header {
  display: flex;
  align-items: center;
  gap: 6px;
  font-weight: 600;
  color: #1f2937;
  margin-bottom: 10px;
  padding-bottom: 8px;
  border-bottom: 1px solid #e5e7eb;
}
.char-name {
  font-weight: 400;
  color: #6b7280;
  margin-left: auto;
}
.summary-block {
  margin-bottom: 8px;
}
.block-title {
  display: flex;
  align-items: center;
  gap: 4px;
  font-weight: 500;
  color: #374151;
  margin-bottom: 4px;
}
.block-section {
  margin-top: 4px;
  margin-left: 18px;
}
.section-label {
  font-size: 11px;
  color: #9ca3af;
  margin-bottom: 2px;
}
.region-row {
  display: flex;
  gap: 6px;
  align-items: baseline;
  margin-left: 4px;
}
.region-name {
  font-size: 11px;
  color: #6b7280;
  min-width: 40px;
}
.region-tags {
  font-size: 11px;
  color: #ef4444;
  text-decoration: line-through;
}
.creative-tags {
  color: #10b981;
  font-weight: 500;
}
.support-tags {
  color: #6366f1;
  font-style: italic;
}
.identity-note {
  font-size: 11px;
  color: #374151;
  padding: 4px 8px;
  background: #f0fdf4;
  border-radius: 4px;
  border-left: 3px solid #10b981;
}
.safety-block {
  padding: 8px;
  border-left: 3px solid #e5e7eb;
  border-radius: 4px;
  background: #fff;
}
.safety-flags {
  display: flex;
  align-items: center;
  gap: 4px;
  margin-top: 2px;
  margin-left: 18px;
}
.flag-tag {
  font-size: 10px;
  padding: 0 4px;
  background: #fef3c7;
  color: #92400e;
  border-radius: 3px;
}
.disclaimer {
  font-size: 10px;
  color: #9ca3af;
  font-style: italic;
  margin-top: 8px;
  padding-top: 6px;
  border-top: 1px solid #f3f4f6;
}
</style>
