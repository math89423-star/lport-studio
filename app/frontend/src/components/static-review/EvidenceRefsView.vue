<template>
  <div class="evidence-refs">
    <div class="toggle" @click="expanded = !expanded">
      证据引用 ({{ allRefs.length }})
      <span class="arrow">{{ expanded ? 'v' : '>' }}</span>
    </div>
    <div v-if="expanded" class="refs-list">
      <div v-for="ref in allRefs" :key="ref" class="ref-item">{{ ref }}</div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed, ref } from 'vue'

const props = defineProps<{
  refs: string[]
  findingRefs?: string[]
}>()

const expanded = ref(false)

const allRefs = computed(() => {
  const s = new Set([...props.refs, ...(props.findingRefs || [])])
  return [...s]
})
</script>

<style scoped>
.evidence-refs { margin-top: 8px; }
.toggle { cursor: pointer; font-size: 13px; color: var(--color-text-secondary); }
.arrow { margin-left: 4px; }
.refs-list { margin-top: 4px; }
.ref-item { font-family: monospace; font-size: 12px; color: var(--color-text-tertiary); padding: 2px 0; }
</style>
