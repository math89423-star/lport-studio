<template>
  <div class="param-diff">
    <div v-for="(op, i) in ops" :key="i" class="diff-row">
      <div class="diff-target">{{ op.target }}</div>
      <div class="diff-values">
        <span class="old-value">{{ formatValue(op.old_value) }}</span>
        <span class="arrow">→</span>
        <span class="new-value">{{ editable && editing === i ? '' : formatValue(op.new_value) }}</span>
      </div>
      <input
        v-if="editable && editing === i"
        v-model="editValue"
        class="edit-input"
        @blur="commitEdit(i)"
      />
      <button
        v-if="editable && editing !== i"
        class="edit-btn"
        @click="startEdit(i, op.new_value)"
      >编辑</button>
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref } from 'vue'
import type { ReviewOp } from '@/core/api/staticReviewApi'

const props = defineProps<{
  ops: ReviewOp[]
  editable?: boolean
}>()

const emit = defineEmits<{
  edit: [ops: ReviewOp[]]
}>()

const editing = ref<number | null>(null)
const editValue = ref('')

function formatValue(val: any): string {
  if (val === null) return 'null'
  if (val === undefined) return 'undefined'
  if (typeof val === 'object') return JSON.stringify(val).slice(0, 80)
  return String(val).slice(0, 80)
}

function startEdit(i: number, current: any) {
  editing.value = i
  editValue.value = typeof current === 'object' ? JSON.stringify(current) : String(current)
}

function commitEdit(i: number) {
  const newOps = props.ops.map((op, idx) => {
    if (idx !== i) return op
    let newVal: any = editValue.value
    try { newVal = JSON.parse(editValue.value) } catch {}
    return { ...op, new_value: newVal }
  })
  editing.value = null
  emit('edit', newOps)
}
</script>

<style scoped>
.param-diff { margin-bottom: 8px; }
.diff-row { display: flex; gap: 8px; align-items: center; padding: 4px 0; font-size: 13px; }
.diff-target { font-family: monospace; color: var(--color-text-secondary); min-width: 200px; }
.diff-values { display: flex; gap: 6px; align-items: center; }
.old-value { color: var(--color-error); text-decoration: line-through; font-family: monospace; }
.arrow { color: var(--color-text-tertiary); }
.new-value { color: var(--color-success); font-family: monospace; font-weight: 500; }
.edit-input { font-family: monospace; font-size: 13px; padding: 2px 6px; border: 1px solid var(--color-border); border-radius: 4px; }
.edit-btn { font-size: 12px; padding: 1px 6px; cursor: pointer; }
</style>
