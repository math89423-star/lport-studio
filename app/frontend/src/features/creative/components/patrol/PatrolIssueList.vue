<!--
  C5.4 — PatrolIssueList.vue
  Read-only list of patrol issues grouped by severity.
  No action buttons — data display only.
  Blueprint ref: §C5.4 Read-only Patrol UI
-->
<script setup lang="ts">
import { computed } from 'vue'
import { ShieldX, AlertTriangle, Info } from 'lucide-vue-next'
import type { PatrolIssue } from '@/core/types/patrol'

interface Props {
  issues: PatrolIssue[]
}

const props = defineProps<Props>()

const blockIssues = computed(() => props.issues.filter(i => i.severity === 'block'))
const warnIssues = computed(() => props.issues.filter(i => i.severity === 'warn'))
const infoIssues = computed(() => props.issues.filter(i => i.severity === 'info'))

function blameLabel(layer: string): string {
  const labels: Record<string, string> = {
    external_provider: 'External Provider',
    resolver: 'Resolver',
    fidelity_chain: 'Fidelity Chain',
    c3_conflict: 'C3 Conflict',
    safety_gate: 'Safety Gate',
    release_boundary: 'Release Boundary',
    user_decision: 'User Decision',
    interaction_layer: 'Interaction Layer',
    unknown: 'Unknown',
  }
  return labels[layer] || layer
}

function severityIcon(severity: string) {
  switch (severity) {
    case 'block': return ShieldX
    case 'warn': return AlertTriangle
    default: return Info
  }
}

function severityColor(severity: string): string {
  switch (severity) {
    case 'block': return 'text-red-600'
    case 'warn': return 'text-yellow-600'
    default: return 'text-gray-500'
  }
}
</script>

<template>
  <div v-if="issues.length === 0" class="text-sm text-gray-500 py-2">
    No issues detected.
  </div>

  <div v-else class="space-y-3">
    <!-- Block issues -->
    <div v-if="blockIssues.length > 0">
      <h4 class="text-sm font-semibold text-red-700 mb-1">Blocking ({{ blockIssues.length }})</h4>
      <div
        v-for="issue in blockIssues"
        :key="issue.issue_id"
        class="border border-red-200 bg-red-50 rounded p-2 text-sm"
      >
        <div class="flex items-center gap-2">
          <ShieldX class="w-4 h-4 text-red-600" />
          <span class="font-medium text-red-800">{{ issue.issue_type }}</span>
          <span class="text-red-500 text-xs">({{ blameLabel(issue.blame_layer) }})</span>
        </div>
        <div v-if="issue.asset_type" class="text-red-600 text-xs mt-1">
          {{ issue.asset_type }} {{ issue.anchor_id ? `#${issue.anchor_id.slice(0, 8)}` : '' }}
        </div>
        <div v-if="issue.recommended_human_action" class="text-red-500 text-xs mt-0.5">
          Action: {{ issue.recommended_human_action }}
        </div>
      </div>
    </div>

    <!-- Warn issues -->
    <div v-if="warnIssues.length > 0">
      <h4 class="text-sm font-semibold text-yellow-700 mb-1">Warnings ({{ warnIssues.length }})</h4>
      <div
        v-for="issue in warnIssues"
        :key="issue.issue_id"
        class="border border-yellow-200 bg-yellow-50 rounded p-2 text-sm"
      >
        <div class="flex items-center gap-2">
          <AlertTriangle class="w-4 h-4 text-yellow-600" />
          <span class="font-medium text-yellow-800">{{ issue.issue_type }}</span>
          <span class="text-yellow-500 text-xs">({{ blameLabel(issue.blame_layer) }})</span>
        </div>
        <div v-if="issue.recommended_human_action" class="text-yellow-600 text-xs mt-0.5">
          Suggested: {{ issue.recommended_human_action }}
        </div>
      </div>
    </div>

    <!-- Info issues -->
    <div v-if="infoIssues.length > 0">
      <h4 class="text-sm font-semibold text-gray-600 mb-1">Info ({{ infoIssues.length }})</h4>
      <div
        v-for="issue in infoIssues"
        :key="issue.issue_id"
        class="border border-gray-200 bg-gray-50 rounded p-2 text-sm"
      >
        <div class="flex items-center gap-2">
          <Info class="w-4 h-4 text-gray-400" />
          <span class="text-gray-700">{{ issue.issue_type }}</span>
        </div>
      </div>
    </div>
  </div>
</template>
