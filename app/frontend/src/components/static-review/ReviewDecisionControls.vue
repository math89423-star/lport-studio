<template>
  <div class="decision-controls">
    <button class="btn-yes" :disabled="disabled" @click="$emit('yes')">批准</button>
    <button class="btn-no" :disabled="disabled" @click="$emit('no')">拒绝</button>
    <button class="btn-other" :disabled="disabled" @click="editing = !editing">
      {{ editing ? '取消编辑' : '修改后应用' }}
    </button>
    <div v-if="editing" class="edit-area">
      <ParamDiffView
        :ops="localOps"
        :editable="true"
        @edit="onOpsEdit"
      />
      <button class="btn-confirm" @click="confirmEdit">确认应用</button>
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref } from 'vue'
import type { ReviewOp } from '@/core/api/staticReviewApi'
import ParamDiffView from './ParamDiffView.vue'

const props = defineProps<{
  ops: ReviewOp[]
  disabled: boolean
}>()

const emit = defineEmits<{
  yes: []
  no: []
  other: [ops: ReviewOp[]]
}>()

const editing = ref(false)
const localOps = ref<ReviewOp[]>(JSON.parse(JSON.stringify(props.ops)))

function onOpsEdit(editedOps: ReviewOp[]) {
  localOps.value = editedOps
}

function confirmEdit() {
  emit('other', localOps.value)
  editing.value = false
}
</script>

<style scoped>
.decision-controls { display: flex; gap: 8px; margin-top: 12px; flex-wrap: wrap; }
.btn-yes, .btn-no, .btn-other, .btn-confirm {
  padding: 4px 12px; border-radius: 4px; font-size: 13px; cursor: pointer; border: 1px solid var(--color-border);
}
.btn-yes { background: var(--color-success); color: var(--color-text-on-brand); border: none; }
.btn-no { background: var(--color-error); color: var(--color-text-on-brand); border: none; }
.btn-other { background: var(--color-warning); color: var(--color-text-on-brand); border: none; }
.btn-confirm { background: var(--color-brand-primary); color: var(--color-text-on-brand); border: none; }
.btn-yes:disabled, .btn-no:disabled, .btn-other:disabled { opacity: 0.4; cursor: not-allowed; }
.edit-area { width: 100%; margin-top: 8px; }
</style>
