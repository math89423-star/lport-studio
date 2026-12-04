<!-- frontend/src/features/creative/components/param-fields/SelectParam.vue -->
<script setup lang="ts">
import { computed, onMounted, onUnmounted, watch } from 'vue'
import { RefreshCw } from 'lucide-vue-next'
import type { TemplateParam } from '@/features/creative/types'
import { useAssets } from '@/features/creative/composables/useAssets'

/** 模型文件常见扩展名 — 用于模糊匹配时剥离 */
const ASSET_EXT_RE = /\.(safetensors|ckpt|pt|bin|pth|sft|onnx)$/i

/**
 * 模糊匹配资产文件名 — 防 LLM 输出偏差 (缺扩展名/大小写/空格差异)。
 * 返回资产列表中的精确文件名, 无匹配则返回 null。
 */
function fuzzyMatchAsset(current: string, assets: string[]): string | null {
  const curNorm = current.trim().replace(ASSET_EXT_RE, '')
  // 1) 剥离扩展名后精确匹配
  for (const a of assets) {
    if (a.trim().replace(ASSET_EXT_RE, '') === curNorm) return a
  }
  // 2) 大小写不敏感
  const curLower = curNorm.toLowerCase()
  for (const a of assets) {
    if (a.trim().replace(ASSET_EXT_RE, '').toLowerCase() === curLower) return a
  }
  return null
}

interface Props {
  param: TemplateParam
  value: any
  assets?: string[]
}

const props = withDefaults(defineProps<Props>(), {
  assets: () => []
})

const emit = defineEmits<{
  update: [key: string, value: any]
}>()

const { refreshing, refreshNow, startPolling, stopPolling } = useAssets()

// 资产选择器可见时启动后台轮询
onMounted(() => {
  if (props.param.type === 'asset_select') {
    startPolling()
  }
})
onUnmounted(() => {
  if (props.param.type === 'asset_select') {
    stopPolling()
  }
})

const normalizedOptions = computed<Array<{ label: string; value: string }>>(() => {
  const raw = (props.param as any).options || []
  return raw.map((opt: any) => {
    if (opt && typeof opt === 'object' && 'value' in opt) {
      return { label: String(opt.label ?? opt.value), value: String(opt.value) }
    }
    return { label: String(opt), value: String(opt) }
  })
})

// 确保当前值在选项列表中可见（即使 assets 和静态快照都不包含它）
// 解决：模板默认值指向一个不在 ComfyUI 实例中的 checkpoint → 下拉框显示空白
const displayOptions = computed<Array<{ label: string; value: string }>>(() => {
  const currentValue = props.value
  const isAsset = props.param.type === 'asset_select'
  const assetsLoaded = props.assets.length > 0

  if (!currentValue) {
    // 空值 → 始终显示 "-- 未设置 --"（由模板 <option value=""> 渲染）
    return isAsset && assetsLoaded
      ? props.assets.map(a => ({ label: a, value: a }))
      : normalizedOptions.value
  }

  const currentStr = String(currentValue)
  const base = isAsset && assetsLoaded
    ? props.assets.map(a => ({ label: a, value: a }))
    : [...normalizedOptions.value]

  const found = base.some(o => o.value === currentStr)
  if (!found) {
    // 当前值不在可用列表中 → 追加标记
    // asset_select: assets 已加载但值不在其中 = GPU 上不存在该模型 → "未找到"
    // asset_select: assets 未加载 = 等待 GPU 扫描 → "待加载"
    // combo/select: 静态选项快照不包含当前值 → "当前值"
    const suffix = isAsset
      ? (assetsLoaded ? ' (未找到)' : ' (待加载)')
      : ' (当前值)'
    base.unshift({ label: `${currentStr}${suffix}`, value: currentStr })
  }
  return base
})

// 防 LLM 幻觉 / 命名偏差: 资产选择器当前值不在 GPU 资产列表中时,
// 尝试模糊匹配 (去扩展名/去空格/忽略大小写) → 自动纠正到精确文件名。
// 解决 agent 输出 "PUS Anime v5.0" 而 ComfyUI 实际文件为 "PUS Anime v5.0.safetensors" 的 "(未找到)" 问题。
watch([() => props.value, () => props.assets], ([val, assets]) => {
  if (props.param.type !== 'asset_select' || !val || !assets.length) return
  const currentStr = String(val)
  const exactMatch = assets.some((a: string) => a === currentStr)
  if (exactMatch) return

  const matched = fuzzyMatchAsset(currentStr, assets as string[])
  if (matched) {
    console.warn(`⚠️ [SelectParam] 资产名自动纠正: "${currentStr}" → "${matched}"`)
    emit('update', props.param.key, matched)
  }
}, { immediate: true })

function onInput(v: string) {
  emit('update', props.param.key, v)
}

async function handleRefresh() {
  await refreshNow()
}
</script>

<template>
  <div class="param-field">
    <label class="param-label">
      {{ param.label }}
      <span v-if="param.description" class="param-hint" :title="param.description">ⓘ</span>
    </label>

    <!-- asset_select：带刷新按钮 -->
    <div v-if="param.type === 'asset_select'" class="asset-select-row">
      <select
        class="param-select"
        :value="value"
        @change="onInput(($event.target as HTMLSelectElement).value)"
      >
        <option value="">-- 未设置 --</option>
        <option
          v-for="opt in displayOptions"
          :key="opt.value"
          :value="opt.value"
        >{{ opt.label }}</option>
      </select>
      <button
        class="refresh-btn"
        :class="{ spinning: refreshing }"
        :disabled="refreshing"
        @click="handleRefresh"
        title="刷新资产列表（检测下载/删除/挪动的模型）"
      >
        <RefreshCw :size="14" />
      </button>
    </div>

    <!-- combo / select -->
    <select
      v-else
      class="param-select"
      :value="value"
      @change="onInput(($event.target as HTMLSelectElement).value)"
    >
      <option
        v-for="opt in displayOptions"
        :key="opt.value"
        :value="opt.value"
      >{{ opt.label }}</option>
    </select>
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

.asset-select-row {
  display: flex;
  gap: 6px;
  align-items: stretch;
}

.asset-select-row .param-select {
  flex: 1;
}

.refresh-btn {
  display: flex;
  align-items: center;
  justify-content: center;
  width: 36px;
  padding: 0;
  background: var(--color-bg-input);
  border: 1px solid var(--color-border-default);
  border-radius: 6px;
  color: var(--color-text-tertiary);
  cursor: pointer;
  transition: all 0.15s;
  flex-shrink: 0;
}
.refresh-btn:hover:not(:disabled) {
  border-color: var(--color-primary-400);
  color: var(--color-primary-400);
  background: var(--color-primary-soft);
}
.refresh-btn:disabled {
  opacity: 0.5;
  cursor: not-allowed;
}
.refresh-btn.spinning :deep(svg) {
  animation: spin 0.8s linear infinite;
}
@keyframes spin {
  from { transform: rotate(0deg); }
  to { transform: rotate(360deg); }
}

.param-select {
  padding: 8px 12px;
  background: var(--color-bg-input);
  border: 1px solid var(--color-border-default);
  border-radius: 6px;
  color: var(--color-text-primary);
  font-size: 13px;
  transition: all 0.15s;
  width: 100%;
  box-sizing: border-box;
  cursor: pointer;
}
.param-select:focus {
  outline: none;
  border-color: var(--color-primary-400);
  background: var(--color-bg-input-hover);
  box-shadow: 0 0 0 3px var(--color-primary-soft);
}
</style>
