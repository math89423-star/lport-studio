<!-- features/templates/components/QuickTryDrawer.vue -->
<template>
  <Teleport to="body">
    <Transition name="drawer">
      <div
        v-if="isOpen"
        class="fixed inset-0 z-50 flex items-center justify-end"
        @click.self="handleClose"
      >
        <!-- 背景遮罩 -->
        <div class="absolute inset-0 bg-black/60 backdrop-blur-xs" @click="handleClose"></div>

        <!-- 抽屉内容 -->
        <div class="relative w-full max-w-2xl h-full bg-gray-900 shadow-2xl overflow-y-auto">
          <!-- 头部 -->
          <div class="sticky top-0 z-10 bg-gray-900/95 backdrop-blur-xs border-b border-cyan-500/30 p-6">
            <div class="flex items-center justify-between">
              <div>
                <h2 class="text-2xl font-bold text-white flex items-center gap-2">
                  <span class="text-3xl"><component :is="Zap" :size="28" class="text-cyan-400" /></span>
                  <span>闪电试用</span>
                </h2>
                <p class="text-sm text-gray-400 mt-1">快速体验模板效果，无需进入工作站</p>
              </div>
              <button
                @click="handleClose"
                class="p-2 hover:bg-gray-800 rounded-lg transition-colors"
                title="关闭"
              >
                <span class="text-2xl text-gray-400 hover:text-white">×</span>
              </button>
            </div>
          </div>

          <!-- 表单区域 -->
          <div class="p-6 space-y-6">
            <!-- 模板信息 -->
            <div v-if="templateInfo" class="bg-gray-800/50 border border-cyan-500/20 rounded-lg p-4">
              <div class="flex items-start gap-4">
                <img
                  :src="templateInfo.thumbnail"
                  :alt="templateInfo.name"
                  class="w-24 h-24 object-cover rounded-lg"
                />
                <div class="flex-1">
                  <h3 class="text-lg font-bold text-white">{{ templateInfo.name }}</h3>
                  <p class="text-sm text-gray-400 mt-1">{{ templateInfo.description }}</p>
                </div>
              </div>
            </div>

            <!-- 预设选择器 -->
            <div v-if="!result && paramSchemaId" class="preset-bar">
              <PresetSelector
                :presets="presets"
                :selected-id="selectedPresetId"
                :loading="presetsLoading"
                @select="handleSelectPreset"
                @save="handleSavePreset"
                @manage="emit('manage-presets')"
              />
              <button
                v-if="selectedPresetId"
                @click="resetForm"
                class="reset-btn"
                title="重置为默认值"
              >
                重置
              </button>
            </div>

            <!-- 保存预设名称输入 -->
            <div v-if="showSavePresetPrompt && !result" class="save-preset-prompt">
              <input
                v-model="newPresetName"
                type="text"
                placeholder="预设名称..."
                class="preset-name-input"
                @keydown.enter="confirmSavePreset"
              />
              <button @click="confirmSavePreset" class="confirm-btn" :disabled="!newPresetName.trim()">保存</button>
              <button @click="showSavePresetPrompt = false" class="cancel-btn">取消</button>
            </div>

            <!-- 参数表单（按组分组） -->
            <div v-if="!result" class="space-y-4">
              <div v-for="group in groupedFormParams" :key="group.name" class="space-y-3">
                <!-- 组标题 -->
                <div class="flex items-center gap-2 cursor-pointer" @click="toggleFormGroup(group.name)">
                  <span class="text-cyan-400 text-sm"><component :is="expandedFormGroups.has(group.name) ? ChevronDown : ChevronRight" :size="14" /></span>
                  <h4 class="text-sm font-bold text-cyan-400">{{ group.name }}</h4>
                  <span class="text-xs text-gray-500">({{ Object.keys(group.params).length }})</span>
                </div>

                <!-- 组参数 -->
                <div v-show="expandedFormGroups.has(group.name)" class="space-y-3 pl-4 border-l-2 border-cyan-500/20">
                  <div
                    v-for="(param, key) in group.params"
                    :key="key"
                    class="space-y-2"
                  >
                    <label class="block text-sm font-bold text-cyan-400">
                      {{ param.label }}
                      <span v-if="param.required" class="text-red-500">*</span>
                    </label>

                    <!-- 文本输入 -->
                    <textarea
                      v-if="param.type === 'text'"
                      v-model="formData[key]"
                      :placeholder="param.placeholder"
                      :rows="param.rows || 3"
                      class="w-full px-4 py-2 bg-gray-800 border border-gray-700 rounded-md text-white placeholder-gray-500 focus:outline-hidden focus:border-cyan-500 transition-colors resize-none"
                    ></textarea>

                    <!-- 数字输入 -->
                    <input
                      v-else-if="param.type === 'number'"
                      v-model.number="formData[key]"
                      type="number"
                      :min="param.min"
                      :max="param.max"
                      :step="param.step"
                      class="w-full px-4 py-2 bg-gray-800 border border-gray-700 rounded-md text-white focus:outline-hidden focus:border-cyan-500 transition-colors"
                    />

                    <!-- 选择器 -->
                    <select
                      v-else-if="param.type === 'select'"
                      v-model="formData[key]"
                      class="w-full px-4 py-2 bg-gray-800 border border-gray-700 rounded-md text-white focus:outline-hidden focus:border-cyan-500 transition-colors"
                    >
                      <option
                        v-for="option in param.options"
                        :key="option.value"
                        :value="option.value"
                      >
                        {{ option.label }}
                      </option>
                    </select>

                    <!-- 图片上传 -->
                    <div v-else-if="param.type === 'image'" class="space-y-2">
                      <div v-if="imageValues(key).length" class="flex flex-wrap gap-2">
                        <div
                          v-for="(url, idx) in imageValues(key)"
                          :key="`${key}-${idx}`"
                          class="relative w-24 h-24 rounded-md overflow-hidden border border-cyan-500/30"
                        >
                          <img :src="url" alt="" class="w-full h-full object-cover" />
                          <button
                            type="button"
                            @click="removeImage(key, idx)"
                            class="absolute top-1 right-1 w-5 h-5 rounded-full bg-black/70 text-white text-xs leading-5"
                            title="移除"
                          >×</button>
                        </div>
                      </div>
                      <label class="inline-flex items-center gap-2 px-3 py-2 bg-gray-800 border border-gray-700 hover:border-cyan-500 rounded-md text-sm text-gray-300 cursor-pointer transition-colors">
                        <input
                          type="file"
                          accept="image/*"
                          :multiple="param.multiple"
                          class="hidden"
                          @change="handleImageUpload(key, $event, param)"
                        />
                        选择图片
                      </label>
                    </div>

                    <!-- 提示文本 -->
                    <p v-if="param.hint" class="text-xs text-gray-500">
                      {{ param.hint }}
                    </p>
                  </div>
                </div>
              </div>
            </div>

            <!-- 结果展示 -->
            <div v-if="result" class="space-y-4">
              <!-- 加载中 -->
              <div v-if="result.status === 'pending' || result.status === 'running'" class="text-center py-12">
                <div class="inline-block animate-spin rounded-full h-16 w-16 border-4 border-cyan-500 border-t-transparent"></div>
                <p class="text-gray-400 mt-4">正在生成图像...</p>
                <p class="text-sm text-gray-500 mt-2">任务 ID: {{ result.taskId }}</p>
              </div>

              <!-- 成功 -->
              <div v-else-if="result.status === 'completed' && result.imageUrl" class="space-y-4">
                <div class="relative aspect-video bg-gray-800 rounded-lg overflow-hidden">
                  <img
                    :src="result.imageUrl"
                    alt="Generated image"
                    class="w-full h-full object-contain"
                  />
                </div>
                <div class="flex gap-3">
                  <button
                    @click="downloadImage"
                    class="flex-1 px-4 py-2 bg-cyan-500 hover:bg-cyan-400 text-black font-bold rounded-md transition-colors"
                  >
                    下载图像
                  </button>
                  <button
                    @click="resetForm"
                    class="flex-1 px-4 py-2 bg-gray-700 hover:bg-gray-600 text-white rounded-md transition-colors"
                  >
                    再试一次
                  </button>
                </div>
              </div>

              <!-- 失败 -->
              <div v-else-if="result.status === 'failed'" class="bg-red-500/10 border border-red-500/30 rounded-lg p-4">
                <div class="flex items-start gap-3">
                  <span class="text-2xl"><component :is="AlertTriangle" :size="20" class="text-red-400" /></span>
                  <div class="flex-1">
                    <h4 class="text-red-400 font-bold">生成失败</h4>
                    <p class="text-sm text-gray-400 mt-1">{{ result.error || '未知错误' }}</p>
                    <button
                      @click="resetForm"
                      class="mt-3 px-4 py-2 bg-gray-700 hover:bg-gray-600 text-white rounded-md transition-colors text-sm"
                    >
                      重新尝试
                    </button>
                  </div>
                </div>
              </div>
            </div>

            <!-- 错误提示 -->
            <div v-if="error && !result" class="bg-red-500/10 border border-red-500/30 rounded-lg p-4">
              <div class="flex items-start gap-3">
                <span class="text-2xl"><component :is="AlertTriangle" :size="32" /></span>
                <div class="flex-1">
                  <h4 class="text-red-400 font-bold">提交失败</h4>
                  <p class="text-sm text-gray-400 mt-1">{{ error }}</p>
                </div>
              </div>
            </div>
          </div>

          <!-- 底部操作栏 -->
          <div v-if="!result" class="sticky bottom-0 bg-gray-900/95 backdrop-blur-xs border-t border-cyan-500/30 p-6">
            <div class="flex gap-3">
              <button
                @click="handleClose"
                class="flex-1 px-6 py-3 bg-gray-800 hover:bg-gray-700 text-white rounded-md transition-colors"
              >
                取消
              </button>
              <button
                @click="handleSubmit"
                :disabled="loading || !isFormValid"
                class="flex-1 px-6 py-3 bg-cyan-500 hover:bg-cyan-400 disabled:bg-gray-700 disabled:text-gray-500 text-black font-bold rounded-md transition-colors flex items-center justify-center gap-2"
              >
                <span v-if="loading" class="inline-block animate-spin rounded-full h-4 w-4 border-2 border-black border-t-transparent"></span>
                <span>
                  <component :is="Zap" v-if="!loading" :size="16" class="inline-block" />
                  {{ loading ? '生成中...' : ' 立即生成' }}
                </span>
              </button>
            </div>
          </div>
        </div>
      </div>
    </Transition>
  </Teleport>
</template>

<script setup lang="ts">
import { ref, computed, watch } from 'vue'
import type { QuickTryResult } from '../types'
import { ChevronDown, ChevronRight, AlertTriangle, Zap } from 'lucide-vue-next'
import PresetSelector from '@/shared/presets/PresetSelector.vue'
import { useParamPresets } from '@/shared/presets/useParamPresets'
import { useImageGeneration } from '@/features/creative/composables/useImageGeneration'

interface FormParam {
  label: string
  type: 'text' | 'number' | 'select' | 'image'
  required?: boolean
  placeholder?: string
  rows?: number
  min?: number
  max?: number
  step?: number
  options?: { label: string; value: any }[]
  hint?: string
  group?: string
  display_order?: number
  multiple?: boolean
  maxFiles?: number
}

const props = defineProps<{
  isOpen: boolean
  templateId: string | null
  templateInfo?: any
  formParams?: Record<string, FormParam>
  paramSchemaId?: string
  initialParams?: Record<string, any> | null
}>()

const emit = defineEmits<{
  'close': []
  'manage-presets': []
}>()

const { generate } = useImageGeneration()

// 预设管理
const {
  presets,
  loading: presetsLoading,
  selectedPresetId,
  loadPresets,
  savePreset,
} = useParamPresets(props.paramSchemaId || '')

// 监听 paramSchemaId 变化，加载预设
watch(() => props.paramSchemaId, (newId) => {
  if (newId) {
    loadPresets(newId)
  }
})

// 监听抽屉打开，加载预设并自动选中默认
watch(() => props.isOpen, async (open) => {
  if (open && props.paramSchemaId) {
    await loadPresets(props.paramSchemaId)

    // 如果没有预设，自动创建一个「默认」预设
    if (presets.value.length === 0 && props.formParams) {
      try {
        const defaultParams: Record<string, any> = {}
        for (const [key, param] of Object.entries(props.formParams)) {
          defaultParams[key] = (param as any).default ?? ''
        }
        await savePreset('默认', defaultParams, { isDefault: true })
      } catch (e) {
        console.error('自动创建默认预设失败:', e)
      }
    }

    // 选中默认预设并回填表单
    const defaultPreset = presets.value.find(p => p.is_default)
    if (defaultPreset && props.formParams) {
      selectedPresetId.value = defaultPreset.id
      for (const key of Object.keys(props.formParams)) {
        if (defaultPreset.params_data[key] !== undefined) {
          formData.value[key] = defaultPreset.params_data[key]
        }
      }
    }

    // 库还原/旧入口带入的参数优先于预设默认值
    applyInitialParams()
  }
})

const formData = ref<Record<string, any>>({})
const result = ref<QuickTryResult | null>(null)
const loading = ref(false)
const error = ref<string | null>(null)
const expandedFormGroups = ref<Set<string>>(new Set())

const isCloudTemplate = computed(() => {
  const t = props.templateInfo || {}
  return (t.engineScope || t.engine_scope || t.target_engine || t.targetEngine) === 'cloud'
})
const taskType = computed(() => props.templateInfo?.taskType || props.templateInfo?.task_type || 'txt2img')

function applyInitialParams() {
  if (!props.formParams || !props.initialParams) return
  for (const key of Object.keys(props.formParams)) {
    if (props.initialParams[key] !== undefined) {
      formData.value[key] = props.initialParams[key]
    }
  }
}

watch(() => props.initialParams, () => {
  if (props.isOpen) applyInitialParams()
}, { deep: true })

function imageValues(key: string): string[] {
  const value = formData.value[key]
  if (Array.isArray(value)) return value.filter((v): v is string => typeof v === 'string' && !!v)
  return typeof value === 'string' && value ? [value] : []
}

function hasImageValue(value: any): boolean {
  if (typeof value === 'string') return value.startsWith('data:image/') || value.startsWith('http') || value.startsWith('/')
  if (Array.isArray(value)) return value.some(v => typeof v === 'string' && v.length > 0)
  return false
}

function handleImageUpload(key: string, event: Event, param: FormParam) {
  const input = event.target as HTMLInputElement
  const files = Array.from(input.files || [])
  if (!files.length) return

  Promise.all(files.map(file => new Promise<string>((resolve, reject) => {
    const reader = new FileReader()
    reader.onload = () => resolve(String(reader.result || ''))
    reader.onerror = reject
    reader.readAsDataURL(file)
  }))).then(urls => {
    if (param.multiple) {
      const existing = imageValues(key)
      formData.value[key] = [...existing, ...urls].slice(0, param.maxFiles || 4)
    } else {
      formData.value[key] = urls[0]
    }
    input.value = ''
  }).catch(err => {
    console.error('读取图片失败:', err)
    notifyImageError()
  })
}

function removeImage(key: string, index: number) {
  if (Array.isArray(formData.value[key])) {
    formData.value[key] = formData.value[key].filter((_: any, i: number) => i !== index)
  } else {
    formData.value[key] = ''
  }
}

function notifyImageError() {
  error.value = '图片读取失败，请重试'
}

// 按 group 分组并按 display_order 排序表单参数
const groupedFormParams = computed(() => {
  if (!props.formParams) return []

  // 转换为数组并排序
  const paramsArray = Object.entries(props.formParams).map(([key, param]) => ({
    key,
    ...param
  }))

  const sortedParams = paramsArray.sort((a, b) => {
    const orderA = a.display_order ?? 999999
    const orderB = b.display_order ?? 999999
    return orderA - orderB
  })

  // 按 group 分组
  const groups = new Map<string, Array<{ key: string } & FormParam>>()
  sortedParams.forEach(param => {
    const groupName = param.group || '未分组'
    if (!groups.has(groupName)) {
      groups.set(groupName, [])
    }
    groups.get(groupName)!.push(param)
  })

  // 转换为数组
  const result = Array.from(groups.entries()).map(([name, params]) => {
    // 转换回 Record 格式
    const paramsRecord: Record<string, FormParam> = {}
    params.forEach(p => {
      const { key, ...paramData } = p
      paramsRecord[key] = paramData
    })
    return {
      name,
      params: paramsRecord
    }
  })

  // 默认展开第一个组
  if (result.length > 0 && expandedFormGroups.value.size === 0) {
    expandedFormGroups.value.add(result[0].name)
  }

  return result
})

// 选中预设 → 填入表单
function handleSelectPreset(presetId: string) {
  const preset = presets.value.find(p => p.id === presetId)
  if (!preset || !props.formParams) return

  selectedPresetId.value = presetId

  // 用预设的 params_data 覆盖 formData（仅覆盖 formParams 中存在的 key）
  for (const key of Object.keys(props.formParams)) {
    if (preset.params_data[key] !== undefined) {
      formData.value[key] = preset.params_data[key]
    }
  }
}

// 保存当前参数为预设（通过 PresetSelector 的 @save 触发）
function handleSavePreset() {
  showSavePresetPrompt.value = true
}

const showSavePresetPrompt = ref(false)
const newPresetName = ref('')

async function confirmSavePreset() {
  if (!newPresetName.value.trim()) return
  try {
    await savePreset(newPresetName.value.trim(), { ...formData.value }, {})
    showSavePresetPrompt.value = false
    newPresetName.value = ''
  } catch (e) {
    console.error('保存预设失败:', e)
  }
}

function toggleFormGroup(groupName: string) {
  if (expandedFormGroups.value.has(groupName)) {
    expandedFormGroups.value.delete(groupName)
  } else {
    expandedFormGroups.value.add(groupName)
  }
}

// 表单验证
const isFormValid = computed(() => {
  if (!props.formParams || Object.keys(props.formParams).length === 0) return true

  for (const [key, param] of Object.entries(props.formParams)) {
    if (!param.required) continue
    const value = formData.value[key]
    if (param.type === 'image') {
      if (imageValues(key).length === 0) return false
    } else if (!value) {
      return false
    }
  }

  return true
})

// 初始化表单数据
watch(() => props.isOpen, (isOpen) => {
  if (isOpen) {
    resetForm()
  }
})

// 重置表单
const resetForm = () => {
  formData.value = {}
  result.value = null
  error.value = null
  expandedFormGroups.value.clear()

  // 设置默认值
  if (props.formParams) {
    for (const [key, param] of Object.entries(props.formParams)) {
      if ('default' in param) {
        formData.value[key] = (param as any).default
      }
    }
  }

  applyInitialParams()
}

// 提交表单：抽屉内直接走现有生成链路（本地 template / 云端 cloud-image）
const handleSubmit = async () => {
  if (!isFormValid.value || !props.templateId) return

  error.value = null
  loading.value = true
  result.value = { taskId: '', status: 'pending' }

  try {
    if (['img2img', 'inpaint'].includes(taskType.value)) {
      const hasImage = Object.values(formData.value).some(hasImageValue)
      if (!hasImage) {
        throw new Error('该模板需要垫图，请先上传参考图')
      }
    }

    const mode = isCloudTemplate.value
      ? (['img2img', 'inpaint'].includes(taskType.value) ? 'cloud_image_edit' : 'cloud_image')
      : 'template'

    const generated = await generate(
      { ...formData.value },
      mode,
      props.templateId,
      null,
      props.templateInfo?.name || '',
      (taskId) => { result.value = { taskId, status: 'pending' } }
    )

    if (!generated.image) throw new Error('生成结果缺少图片地址')
    result.value = { taskId: generated.id, status: 'completed', imageUrl: generated.image }
  } catch (e: any) {
    const message = e?.message || '生成失败'
    error.value = message
    result.value = { taskId: '', status: 'failed', error: message }
  } finally {
    loading.value = false
  }
}

// 关闭抽屉
const handleClose = () => {
  if (!loading.value) {
    emit('close')
  }
}

// 下载图像
const downloadImage = () => {
  if (result.value?.imageUrl) {
    const link = document.createElement('a')
    link.href = result.value.imageUrl
    link.download = `quick-try-${Date.now()}.png`
    link.click()
  }
}

// 暴露方法供父组件调用
defineExpose({
  setResult: (newResult: QuickTryResult) => {
    result.value = newResult
  },
  setLoading: (isLoading: boolean) => {
    loading.value = isLoading
  },
  setError: (errorMsg: string | null) => {
    error.value = errorMsg
  }
})
</script>

<style scoped>
/* 预设栏 */
.preset-bar {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 10px 14px;
  background: var(--color-brand-primary-soft);
  border: 1px solid var(--color-brand-primary-soft);
  border-radius: 8px;
}

.reset-btn {
  padding: 6px 12px;
  background: rgba(255, 255, 255, 0.05);
  border: 1px solid rgba(255, 255, 255, 0.12);
  border-radius: 6px;
  color: rgba(255, 255, 255, 0.6);
  font-size: 12px;
  cursor: pointer;
  transition: all 0.15s;
  white-space: nowrap;
}

.reset-btn:hover {
  background: rgba(255, 255, 255, 0.1);
  color: rgba(255, 255, 255, 0.9);
}

/* 保存预设名称输入 */
.save-preset-prompt {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 8px 12px;
  background: var(--color-brand-primary-soft);
  border: 1px solid var(--color-brand-primary-soft);
  border-radius: 8px;
}

.preset-name-input {
  flex: 1;
  padding: 6px 10px;
  background: rgba(0, 0, 0, 0.4);
  border: 1px solid rgba(255, 255, 255, 0.15);
  border-radius: 4px;
  color: white;
  font-size: 13px;
}

.preset-name-input:focus {
  outline: none;
  border-color: var(--color-brand-primary);
}

.confirm-btn {
  padding: 6px 14px;
  background: var(--color-brand-primary);
  border: none;
  border-radius: 4px;
  color: #000;
  font-size: 12px;
  font-weight: 600;
  cursor: pointer;
  transition: all 0.15s;
}

.confirm-btn:hover:not(:disabled) {
  background: #00cccc;
}

.confirm-btn:disabled {
  opacity: 0.4;
  cursor: not-allowed;
}

.cancel-btn {
  padding: 6px 10px;
  background: transparent;
  border: none;
  color: rgba(255, 255, 255, 0.5);
  font-size: 12px;
  cursor: pointer;
}

.cancel-btn:hover {
  color: rgba(255, 255, 255, 0.8);
}

.drawer-enter-active,
.drawer-leave-active {
  transition: opacity 0.3s ease;
}

.drawer-enter-active > div:last-child,
.drawer-leave-active > div:last-child {
  transition: transform 0.3s ease;
}

.drawer-enter-from,
.drawer-leave-to {
  opacity: 0;
}

.drawer-enter-from > div:last-child,
.drawer-leave-to > div:last-child {
  transform: translateX(100%);
}
</style>
