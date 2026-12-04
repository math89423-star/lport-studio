<!--
  C5.4 — ReleaseCleanSummary.vue
  Read-only display of release boundary cleanliness.
  Blueprint ref: §C5.4 Read-only Patrol UI
-->
<script setup lang="ts">
import { computed } from 'vue'
import { ShieldCheck, ShieldX, FileWarning } from 'lucide-vue-next'
import type { ReleaseCleanSummary } from '@/core/types/patrol'

interface Props {
  summary: ReleaseCleanSummary | null
}

const props = defineProps<Props>()

const statusIcon = computed(() => {
  if (!props.summary?.scanned) return null
  return props.summary.clean ? ShieldCheck : ShieldX
})

const statusColor = computed(() => {
  if (!props.summary?.scanned) return 'text-gray-400'
  return props.summary.clean ? 'text-green-600' : 'text-red-600'
})
</script>

<template>
  <div class="border rounded-lg p-3">
    <h4 class="text-sm font-semibold text-gray-700 mb-2 flex items-center gap-2">
      <component v-if="statusIcon" :is="statusIcon" :class="['w-4 h-4', statusColor]" />
      Release Boundary
    </h4>

    <div v-if="!summary" class="text-xs text-gray-400">
      Release scan not available.
    </div>

    <div v-else>
      <div v-if="!summary.scanned" class="text-xs text-yellow-600 flex items-center gap-1">
        <AlertTriangle class="w-3 h-3" />
        Release clean check was not performed.
      </div>

      <div v-else>
        <div :class="['text-sm font-medium', statusColor]">
          {{ summary.clean ? 'Clean' : 'Polluted' }}
        </div>

        <!-- Third-party files -->
        <div v-if="summary.third_party_files.length > 0" class="mt-2">
          <div class="text-xs text-red-600 font-medium mb-1 flex items-center gap-1">
            <FileWarning class="w-3 h-3" />
            Third-party data files ({{ summary.third_party_files.length }}):
          </div>
          <ul class="text-xs text-gray-600 space-y-0.5 ml-4">
            <li v-for="f in summary.third_party_files" :key="f" class="font-mono truncate">
              {{ f }}
            </li>
          </ul>
        </div>

        <!-- External source assets -->
        <div v-if="summary.external_source_assets.length > 0" class="mt-1">
          <div class="text-xs text-red-600 font-medium mb-1">
            External source assets ({{ summary.external_source_assets.length }}):
          </div>
          <ul class="text-xs text-gray-600 space-y-0.5 ml-4">
            <li v-for="f in summary.external_source_assets" :key="f" class="font-mono truncate">
              {{ f }}
            </li>
          </ul>
        </div>

        <div v-if="summary.notes" class="text-xs text-gray-500 mt-1">
          {{ summary.notes }}
        </div>
      </div>
    </div>
  </div>
</template>
