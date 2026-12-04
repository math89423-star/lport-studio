<!--
  C5.4 — PatrolPanel.vue
  Read-only patrol report display wrapper.
  No action/confirmation buttons — data display only.
  Blueprint ref: §C5.4 Read-only Patrol UI
-->
<script setup lang="ts">
import PatrolStatusBadge from './PatrolStatusBadge.vue'
import PatrolIssueList from './PatrolIssueList.vue'
import PatrolAssetSummaryTable from './PatrolAssetSummaryTable.vue'
import ReleaseCleanSummary from './ReleaseCleanSummary.vue'
import type { PatrolReport } from '@/core/types/patrol'
import { Info } from 'lucide-vue-next'

interface Props {
  report: PatrolReport | null
  loading?: boolean
}

withDefaults(defineProps<Props>(), {
  loading: false,
})
</script>

<template>
  <div class="space-y-4">
    <!-- Loading -->
    <div v-if="loading" class="text-sm text-gray-400 py-4">
      Running patrol...
    </div>

    <!-- Empty -->
    <div v-else-if="!report" class="text-sm text-gray-400 py-2">
      No patrol report available.
    </div>

    <!-- Report -->
    <template v-else>
      <!-- Header -->
      <div class="flex items-center justify-between">
        <div class="flex items-center gap-2">
          <h3 class="text-base font-semibold text-gray-800">Patrol Report</h3>
          <span class="text-xs text-gray-400 font-mono">{{ report.run_id.slice(0, 12) }}</span>
        </div>
        <PatrolStatusBadge :status="report.patrol_status" />
      </div>

      <!-- Agent-readable summary -->
      <div class="bg-gray-50 border border-gray-200 rounded-lg p-3">
        <div class="flex items-start gap-2">
          <Info class="w-4 h-4 text-gray-400 mt-0.5 shrink-0" />
          <pre class="text-xs text-gray-700 whitespace-pre-wrap font-sans">{{ report.agent_readable_summary }}</pre>
        </div>
      </div>

      <!-- Issues -->
      <div>
        <h4 class="text-sm font-semibold text-gray-700 mb-2">Issues</h4>
        <PatrolIssueList :issues="report.issues" />
      </div>

      <!-- Asset Summaries -->
      <div>
        <h4 class="text-sm font-semibold text-gray-700 mb-2">Asset Summaries</h4>
        <PatrolAssetSummaryTable :summaries="report.asset_summaries" />
      </div>

      <!-- Release Clean -->
      <ReleaseCleanSummary :summary="report.release_summary ?? null" />

      <!-- Disclaimer -->
      <p class="text-xs text-gray-400 italic">
        Patrol is read-only. No automatic actions are taken.
        recommended_human_action fields are suggestions only — not executed by this system.
      </p>
    </template>
  </div>
</template>
