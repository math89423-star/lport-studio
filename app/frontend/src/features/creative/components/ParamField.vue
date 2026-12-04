<!-- frontend/src/features/creative/components/ParamField.vue -->
<!-- 重构后的路由组件，根据参数类型动态加载对应的子组件 -->
<script setup lang="ts">
import { defineAsyncComponent } from 'vue'
import type { TemplateParam } from '@/features/creative/types'

// 动态导入子组件
const TextParam = defineAsyncComponent(() => import('./param-fields/TextParam.vue'))
const NumberParam = defineAsyncComponent(() => import('./param-fields/NumberParam.vue'))
const SliderParam = defineAsyncComponent(() => import('./param-fields/SliderParam.vue'))
const SeedParam = defineAsyncComponent(() => import('./param-fields/SeedParam.vue'))
const SelectParam = defineAsyncComponent(() => import('./param-fields/SelectParam.vue'))
const BooleanParam = defineAsyncComponent(() => import('./param-fields/BooleanParam.vue'))
const ImageUploadParam = defineAsyncComponent(() => import('./param-fields/ImageUploadParam.vue'))
const ImageArrayParam = defineAsyncComponent(() => import('./param-fields/ImageArrayParam.vue'))
const MaskParam = defineAsyncComponent(() => import('./param-fields/MaskParam.vue'))

interface Props {
  param: TemplateParam
  value: any
  assets?: string[]
  siblingValues?: Record<string, any>
}

const props = withDefaults(defineProps<Props>(), {
  assets: () => [],
  siblingValues: () => ({})
})

const emit = defineEmits<{
  update: [key: string, value: any]
  'insert-reference': [key: string, snippet: string]
}>()

// 参数类型到组件的映射
const paramComponents: Record<string, any> = {
  text: TextParam,
  textarea: TextParam,
  number: NumberParam,
  slider: SliderParam,
  seed: SeedParam,
  combo: SelectParam,
  select: SelectParam,
  asset_select: SelectParam,
  boolean: BooleanParam,
  image_upload: ImageUploadParam,
  image_array: ImageArrayParam,
  mask: MaskParam
}

// ★ 获取当前参数类型对应的组件
// 优先按 type 映射; 但如果 value_type 标记为 image/image_array 而 type 不在图片组件中,
// 说明是旧版扫描器产生的错误类型, 自动修正为图片上传组件 (防御性兼容)
function resolveComponent(paramType: string, valueType?: string, paramKey?: string) {
  // 直接匹配
  const direct = paramComponents[paramType]
  if (direct) {
    // 如果 type 是 combo/select 但 value_type 是 image → 修正为图片上传
    if ((paramType === 'combo' || paramType === 'select' || paramType === 'asset_select')) {
      if (valueType === 'image_array') return ImageArrayParam
      if (valueType === 'image') return ImageUploadParam
    }
    return direct
  }
  // 未映射的类型, 按 value_type 推断
  if (valueType === 'image_array') return ImageArrayParam
  if (valueType === 'image') return ImageUploadParam
  // 按 key 名推断 (最后的兜底)
  if (paramKey && /^(reference_images?|input_images?|source_images?|init_images?)$/.test(paramKey)) {
    return ImageUploadParam
  }
  return TextParam
}

const currentComponent = resolveComponent(
  props.param.type,
  (props.param as any).value_type,
  props.param.key
)
</script>

<template>
  <component
    :is="currentComponent"
    :param="param"
    :value="value"
    :assets="assets"
    :sibling-values="siblingValues"
    @update="(key: any, val: any) => $emit('update', key, val)"
    @insert-reference="(key: any, snippet: any) => $emit('insert-reference', key, snippet)"
  />
</template>
