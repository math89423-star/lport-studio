<!--
  C5.4 — PatrolAssetSummaryTable.vue
  Read-only table of per-asset patrol summaries.
  No action buttons — agent inspection only.
  Blueprint ref: §C5.4 Read-only Patrol UI
-->
<script setup lang="ts">
import { Check, X, AlertTriangle, Minus } from 'lucide-vue-next'
import type { PatrolAssetSummary } from '@/core/types/patrol'

interface Props {
  summaries: PatrolAssetSummary[]
}

defineProps<Props>()

function statusIcon(verified: boolean) {
  return verified ? Check : X
}
</script>

<template>
  <div class="overflow-x-auto">
    <table class="w-full text-sm border-collapse">
      <thead>
        <tr class="border-b border-gray-200 text-left text-gray-600">
          <th class="py-2 pr-3 font-medium">Type</th>
          <th class="py-2 pr-3 font-medium">Token</th>
          <th class="py-2 pr-3 font-medium">Resolution</th>
          <th class="py-2 pr-3 font-medium">Verified</th>
          <th class="py-2 pr-3 font-medium">Fidelity</th>
          <th class="py-2 pr-3 font-medium">Safety</th>
          <th class="py-2 pr-3 font-medium">Sources</th>
        </tr>
      </thead>
      <tbody>
        <tr
          v-for="s in summaries"
          :key="s.anchor_id"
          class="border-b border-gray-100 hover:bg-gray-50"
        >
          <td class="py-2 pr-3">
            <span :class="s.asset_type === 'artist' ? 'text-purple-600' : 'text-blue-600'" class="font-medium">
              {{ s.asset_type }}
            </span>
          </td>
          <td class="py-2 pr-3 font-mono text-xs text-gray-700 max-w-[200px] truncate">
            {{ s.asset_token || '-' }}
          </td>
          <td class="py-2 pr-3">
            <span :class="{
              'text-green-600': s.resolution_status === 'resolved_exact',
              'text-yellow-600': s.resolution_status === 'resolved_fuzzy',
              'text-orange-500': s.resolution_status === 'ambiguous',
              'text-gray-400': s.resolution_status === 'unresolved',
            }">
              {{ s.resolution_status }}
            </span>
          </td>
          <td class="py-2 pr-3">
            <Check v-if="s.token_verified" class="w-4 h-4 text-green-600" />
            <X v-else class="w-4 h-4 text-gray-400" />
          </td>
          <td class="py-2 pr-3">
            <span v-if="s.fidelity_status === 'PASS'" class="text-green-600">PASS</span>
            <span v-else-if="s.fidelity_status === 'HARD_FAIL'" class="text-red-600">FAIL</span>
            <Minus v-else class="w-3 h-3 text-gray-300" />
          </td>
          <td class="py-2 pr-3">
            <span :class="{
              'text-green-600': s.renderer_gate === 'allow',
              'text-yellow-600': s.renderer_gate === 'restrict',
              'text-red-600': s.renderer_gate === 'block',
            }">
              {{ s.renderer_gate }}
            </span>
          </td>
          <td class="py-2 text-xs text-gray-500 max-w-[150px] truncate">
            {{ s.provider_sources.join(', ') || '-' }}
          </td>
        </tr>
        <tr v-if="summaries.length === 0">
          <td colspan="7" class="py-4 text-center text-gray-400">
            No assets to display.
          </td>
        </tr>
      </tbody>
    </table>
  </div>
</template>
