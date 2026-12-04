<!-- 蒙版参数控件 — 整合手绘/上传/AI生成三种来源 -->
<script setup lang="ts">
import MultiSourceParamControl from '@/shared/param-sources/MultiSourceParamControl.vue'
import '@/shared/param-sources/mask'  // 注册 mask 多源 provider（手绘/上传/AI生成）

interface Props {
  param: {
    key: string
    label: string
    type: string
    portType?: string
    description?: string
    default?: any
  }
  value: any
  /** 同级参数值 — 用于查找参照原图 */
  siblingValues?: Record<string, any>
}

const props = withDefaults(defineProps<Props>(), {
  siblingValues: () => ({})
})
const emit = defineEmits<{
  update: [key: string, value: any]
}>()
</script>

<template>
  <div class="param-field">
    <label class="param-label">
      {{ param.label }}
      <span v-if="param.description" class="param-hint" :title="param.description">ⓘ</span>
    </label>
    <MultiSourceParamControl
      :model-value="value"
      :port-type="'mask'"
      :sibling-values="siblingValues"
      :host-type="'workbench'"
      :selected-source="null"
      @update:model-value="(v: any) => emit('update', param.key, v)"
    />
  </div>
</template>

<style scoped>
.param-field { display: flex; flex-direction: column; gap: 6px; }
.param-label {
  font-size: 12px;
  font-weight: 500;
  color: var(--color-text-tertiary);
  display: flex;
  align-items: center;
  gap: 6px;
}
.param-hint { color: var(--color-primary-400); cursor: help; font-size: 12px; }
</style>
