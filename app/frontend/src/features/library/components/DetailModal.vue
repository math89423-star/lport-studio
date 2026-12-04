<!-- features/library/components/DetailModal.vue -->
<template>
  <Teleport to="body">
    <Transition name="modal">
      <div
        v-if="isOpen"
        class="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/80 backdrop-blur-xs"
        @click.self="$emit('close')"
      >
        <div class="bg-gray-900 border border-cyan-500/30 rounded-lg shadow-2xl max-w-4xl w-full max-h-[90vh] overflow-hidden flex flex-col relative">
          <!-- 复制提示 toast -->
          <Transition name="toast">
            <div v-if="copyToast" class="absolute top-3 left-1/2 -translate-x-1/2 z-10 px-4 py-1.5 bg-emerald-500 text-black text-sm font-bold rounded-lg shadow-lg">
              {{ copyToast }}
            </div>
          </Transition>
          <!-- 头部 -->
          <div class="flex items-center justify-between p-6 border-b border-cyan-500/30">
            <h2 class="text-2xl font-bold text-white flex items-center gap-2">
              <Info :size="22" class="text-cyan-400" />
              <span>图片详情</span>
            </h2>
            <button
              @click="$emit('close')"
              class="p-2 hover:bg-gray-800 rounded-lg transition-colors text-gray-400 hover:text-white"
            >
              <X :size="20" />
            </button>
          </div>

          <!-- 内容 -->
          <div v-if="item" class="flex-1 overflow-y-auto p-6">
            <div class="grid grid-cols-2 gap-6">
              <!-- 左侧：图片 -->
              <div class="space-y-4">
                <div class="aspect-square bg-gray-800 rounded-lg overflow-hidden">
                  <img
                    v-if="item.image_url"
                    :src="item.image_url"
                    :alt="item.params?.prompt || ''"
                    class="w-full h-full object-contain"
                  />
                  <div v-else class="w-full h-full flex flex-col items-center justify-center gap-2 text-gray-500 select-none">
                    <component :is="ImageOff" :size="28" />
                    <span class="text-xs">无预览图</span>
                  </div>
                </div>

                <!-- 操作按钮 -->
                <div class="flex gap-3">
                  <button
                    @click="handleDownload"
                    class="flex-1 flex items-center justify-center gap-2 px-4 py-2.5 bg-cyan-500/10 border border-cyan-500/30 hover:bg-cyan-500 hover:text-black text-cyan-400 font-semibold rounded-lg transition-all duration-200"
                  >
                    <Download :size="16" /> 下载图片
                  </button>
                  <button
                    @click="$emit('restore', item.id)"
                    class="flex-1 flex items-center justify-center gap-2 px-4 py-2.5 bg-purple-500/10 border border-purple-500/30 hover:bg-purple-500 hover:text-white text-purple-400 font-semibold rounded-lg transition-all duration-200"
                  >
                    <SkipBack :size="16" /> 还原
                  </button>
                </div>
              </div>

              <!-- 右侧：详细信息 -->
              <div class="space-y-6">
                <!-- 基本信息 -->
                <div class="bg-gray-800/50 rounded-lg p-4">
                  <h3 class="text-lg font-bold text-cyan-400 mb-3">基本信息</h3>
                  <div class="space-y-2 text-sm">
                    <div class="flex justify-between items-center">
                      <span class="text-gray-400">名称</span>
                      <span
                        v-if="!editingName"
                        class="text-white cursor-pointer hover:text-cyan-400 transition-colors"
                        @click="startEditName"
                      >{{ (item.display_name || item.id).slice(0, 20) }}{{ (item.display_name || item.id).length > 20 ? '...' : '' }}</span>
                      <input
                        v-else
                        ref="nameInputEl"
                        v-model="editNameValue"
                        class="w-48 text-xs bg-gray-700 border border-cyan-500/50 rounded px-2 py-0.5 text-white outline-hidden text-right"
                        maxlength="50"
                        @blur="saveName"
                        @keydown.enter="saveName"
                        @keydown.escape="cancelEditName"
                      />
                    </div>
                    <div class="flex justify-between">
                      <span class="text-gray-400">任务 ID:</span>
                      <span class="text-white font-mono text-xs">{{ item.id }}</span>
                    </div>
                    <div class="flex justify-between">
                      <span class="text-gray-400">状态:</span>
                      <span :class="getStatusColor(item.status)">{{ getStatusText(item.status) }}</span>
                    </div>
                    <div class="flex justify-between">
                      <span class="text-gray-400">创建时间:</span>
                      <span class="text-white">{{ formatDateTime(item.created_at) }}</span>
                    </div>
                    <div v-if="item.completed_at" class="flex justify-between">
                      <span class="text-gray-400">完成时间:</span>
                      <span class="text-white">{{ formatDateTime(item.completed_at) }}</span>
                    </div>
                    <div v-if="item.generation_time" class="flex justify-between">
                      <span class="text-gray-400">生成耗时:</span>
                      <span class="text-green-400">{{ item.generation_time }}ms</span>
                    </div>
                    <div class="flex justify-between">
                      <span class="text-gray-400">使用实例:</span>
                      <span class="text-white">{{ item.gpu_name || 'AUTO' }}</span>
                    </div>
                    <div v-if="item.template_name" class="flex justify-between">
                      <span class="text-gray-400">使用模板:</span>
                      <span class="text-cyan-400">{{ item.template_name }}</span>
                    </div>
                  </div>
                </div>

                <!-- 参数单 -->
                <div v-if="item.template_info?.exposed_params?.length" class="bg-gray-800/50 rounded-lg p-4">
                  <div class="flex items-center justify-between mb-3">
                    <h3 class="text-lg font-bold text-cyan-400">
                      <span>参数单 — </span>
                      <span class="text-white">{{ item.template_info.name }}</span>
                    </h3>
                    <button
                      @click="copyAll"
                      class="px-3 py-1 text-xs bg-gray-700 hover:bg-gray-600 text-gray-300 hover:text-white rounded transition-colors flex items-center gap-1"
                    >
                      <Copy :size="12" />
                      <span>{{ copiedAll ? '已复制' : '复制全部' }}</span>
                    </button>
                  </div>
                  <div class="space-y-3 text-sm">
                    <template v-for="paramDef in item.template_info.exposed_params" :key="paramDef.key">
                      <template v-if="isLongValue(paramDef)">
                        <div>
                          <span class="text-gray-400 text-xs">{{ paramDef.label }}</span>
                          <p
                            class="mt-1 leading-relaxed break-words cursor-pointer hover:bg-white/10 rounded px-1 -mx-1 transition-colors"
                            :class="copiedKey === paramDef.key ? 'text-emerald-400' : 'text-white'"
                            @click="copyValue(paramDef)"
                          >
                            {{ formatSheetValue(paramDef) }}
                            <CheckCheck v-if="copiedKey === paramDef.key" :size="14" class="inline ml-1 text-emerald-400" />
                          </p>
                        </div>
                      </template>
                      <template v-else>
                        <div class="flex justify-between gap-4">
                          <span class="text-gray-400 shrink-0">{{ paramDef.label }}</span>
                          <span
                            class="text-right cursor-pointer hover:bg-white/10 rounded px-1 -mx-1 transition-colors"
                            :class="[
                              copiedKey === paramDef.key ? 'text-emerald-400' : 'text-white',
                              paramDef.key === 'seed' ? 'font-mono' : ''
                            ]"
                            @click="copyValue(paramDef)"
                          >
                            {{ formatSheetValue(paramDef) }}
                            <CheckCheck v-if="copiedKey === paramDef.key" :size="12" class="inline ml-1 text-emerald-400" />
                          </span>
                        </div>
                      </template>
                    </template>
                  </div>
                </div>

                <!-- 参数单（无模版 — 云端/旧任务，直接展示存储参数） -->
                <div v-else-if="flatParams.length" class="bg-gray-800/50 rounded-lg p-4">
                  <div class="flex items-center justify-between mb-3">
                    <h3 class="text-lg font-bold text-cyan-400">
                      参数单 — <span class="text-white">{{ item.template_name || item.params.template_name || item.task_type }}</span>
                    </h3>
                    <button
                      @click="copyAll"
                      class="px-3 py-1 text-xs bg-gray-700 hover:bg-gray-600 text-gray-300 hover:text-white rounded transition-colors flex items-center gap-1"
                    >
                      <Copy :size="12" />
                      <span>{{ copiedAll ? '已复制' : '复制全部' }}</span>
                    </button>
                  </div>
                  <div class="space-y-2 text-sm">
                    <template v-for="fp in flatParams" :key="fp.key">
                      <template v-if="fp.value.length > 60">
                        <div>
                          <span class="text-gray-400 text-xs">{{ fp.label }}</span>
                          <p
                            class="mt-1 leading-relaxed break-words cursor-pointer hover:bg-white/10 rounded px-1 -mx-1 transition-colors"
                            :class="copiedKey === fp.key ? 'text-emerald-400' : 'text-white'"
                            @click="copyFlatValue(fp)"
                          >
                            {{ fp.value }}
                            <CheckCheck v-if="copiedKey === fp.key" :size="14" class="inline ml-1 text-emerald-400" />
                          </p>
                        </div>
                      </template>
                      <template v-else>
                        <div class="flex justify-between gap-4">
                          <span class="text-gray-400 shrink-0">{{ fp.label }}</span>
                          <span
                            class="text-right cursor-pointer hover:bg-white/10 rounded px-1 -mx-1 transition-colors"
                            :class="copiedKey === fp.key ? 'text-emerald-400' : 'text-white'"
                            @click="copyFlatValue(fp)"
                          >
                            {{ fp.value }}
                            <CheckCheck v-if="copiedKey === fp.key" :size="12" class="inline ml-1 text-emerald-400" />
                          </span>
                        </div>
                      </template>
                    </template>
                  </div>
                </div>

                <!-- 标签 -->
                <div class="bg-gray-800/50 rounded-lg p-4">
                  <h3 class="text-lg font-bold text-cyan-400 mb-3">标签</h3>
                  <div class="space-y-2">
                    <div class="flex flex-wrap gap-1.5">
                      <span
                        v-for="(tag, idx) in item.tags"
                        :key="tag"
                        :class="[
                          'inline-flex items-center gap-1 px-2.5 py-1 text-xs rounded-full border-dashed border group transition-all',
                          TAG_COLORS[idx % TAG_COLORS.length]
                        ]"
                      >
                        {{ tag }}
                        <button
                          @click="removeTag(tag)"
                          class="opacity-0 group-hover:opacity-100 hover:text-red-400 transition-all ml-0.5"
                        ><X :size="10" /></button>
                      </span>
                      <span v-if="item.tags.length === 0 && !addingTag" class="text-gray-500 text-xs">无标签</span>
                    </div>
                    <div v-if="addingTag" class="flex items-center gap-1">
                      <input
                        ref="tagInput"
                        v-model="newTag"
                        class="flex-1 text-xs bg-gray-700 border border-cyan-500/50 rounded px-2 py-1 text-white outline-hidden"
                        placeholder="输入标签，回车添加"
                        maxlength="30"
                        @keydown.enter="addTag"
                        @keydown.escape="addingTag = false; newTag = ''"
                      />
                    </div>
                    <button
                      v-if="!addingTag && item.tags.length < 5"
                      @click="startAddTag"
                      class="text-xs text-gray-500 hover:text-cyan-400 transition-colors flex items-center gap-1"
                    >
                      <Plus :size="12" /> 添加标签
                    </button>
                  </div>
                </div>

              </div>
            </div>
          </div>
        </div>
      </div>
    </Transition>
  </Teleport>
</template>

<script setup lang="ts">
import { ref, computed, nextTick } from 'vue'
import type { HistoryItem } from '../types'
import { Info, X, Download, SkipBack, Copy, CheckCheck, Plus, ImageOff } from 'lucide-vue-next'

const props = defineProps<{
  isOpen: boolean
  item: HistoryItem | null
}>()

const emit = defineEmits<{
  'close': []
  'restore': [itemId: string]
  'rename': [itemId: string, name: string]
  'tag-change': [itemId: string, tags: string[]]
}>()

const TAG_COLORS = [
  'border-cyan-400/40 bg-cyan-400/5 text-cyan-300',
  'border-pink-400/40 bg-pink-400/5 text-pink-300',
  'border-emerald-400/40 bg-emerald-400/5 text-emerald-300',
  'border-amber-400/40 bg-amber-400/5 text-amber-300',
  'border-violet-400/40 bg-violet-400/5 text-violet-300',
  'border-rose-400/40 bg-rose-400/5 text-rose-300',
  'border-sky-400/40 bg-sky-400/5 text-sky-300',
  'border-lime-400/40 bg-lime-400/5 text-lime-300',
]

const addingTag = ref(false)
const newTag = ref('')
const tagInput = ref<HTMLInputElement>()

function startAddTag() { addingTag.value = true; nextTick(() => tagInput.value?.focus()) }
function addTag() {
  const t = newTag.value.trim()
  if (t && props.item && !props.item.tags.includes(t) && props.item.tags.length < 5) {
    emit('tag-change', props.item.id, [...props.item.tags, t])
  }
  newTag.value = ''; addingTag.value = false
}
function removeTag(tag: string) {
  if (props.item) emit('tag-change', props.item.id, props.item.tags.filter(t => t !== tag))
}

const editingName = ref(false)
const editNameValue = ref('')
const nameInputEl = ref<HTMLInputElement>()

function startEditName() {
  editNameValue.value = props.item?.display_name || props.item?.id || ''
  editingName.value = true
  nextTick(() => nameInputEl.value?.select())
}
function saveName() {
  editingName.value = false
  if (!props.item) return
  const name = editNameValue.value.trim()
  if (name && name !== (props.item.display_name || props.item.id)) {
    emit('rename', props.item.id, name)
  }
}
function cancelEditName() { editingName.value = false }
const copiedKey = ref<string | null>(null)
const copiedAll = ref(false)

async function copyValue(paramDef: { key: string; label: string; type?: string; options?: any[] }) {
  await copyText(formatSheetValue(paramDef), paramDef.key)
}

async function copyFlatValue(fp: { key: string; label: string; value: string }) {
  await copyText(fp.value, fp.key)
}

async function copyAll() {
  if (!props.item) return
  const lines: string[] = []
  const name = props.item.template_info?.name || props.item.template_name || props.item.params?.template_name || props.item.task_type || ''
  lines.push(`参数单 — ${name}`)
  lines.push('')
  if (props.item.template_info?.exposed_params?.length) {
    for (const p of props.item.template_info.exposed_params) lines.push(`${p.label}: ${formatSheetValue(p)}`)
  } else {
    for (const fp of flatParams.value) lines.push(`${fp.label}: ${fp.value}`)
  }
  await copyText(lines.join('\n'), '__all__')
  copiedAll.value = true
  // copyText sets its own timer for toast+key, we just need to clear copiedAll
  setTimeout(() => { copiedAll.value = false }, 2000)
}

const copyToast = ref('')

async function copyText(text: string, key: string) {
  try {
    await navigator.clipboard.writeText(text)
  } catch {
    const ta = document.createElement('textarea')
    ta.value = text
    document.body.appendChild(ta)
    ta.select()
    document.execCommand('copy')
    document.body.removeChild(ta)
  }
  copiedKey.value = key
  copyToast.value = '已复制'
  setTimeout(() => { copiedKey.value = null; copyToast.value = '' }, 2000)
}

// 按 template_info.exposed_params 渲染参数值
function formatSheetValue(paramDef: { key: string; label: string; type?: string; options?: any[] }): string {
  if (!props.item?.params) return '-'
  const raw = props.item.params as Record<string, any>
  const value = raw[paramDef.key]

  if (value === null || value === undefined || value === '') return '-'

  // select 类型：匹配 option label
  if (paramDef.options?.length) {
    const opt = paramDef.options.find((o: any) => {
      if (typeof o === 'string') return o === value
      return o.value === value || o.label === value
    })
    if (opt) return typeof opt === 'string' ? opt : (opt.label || String(opt.value))
  }

  return String(value)
}

// 无模版时的扁平参数（过滤内部字段）
const FLAT_SKIP = new Set(['engine_type', 'template_id', 'template_name', 'gpu_id', 'task_type'])

const flatParams = computed(() => {
  if (!props.item?.params) return []
  const raw = props.item.params as Record<string, any>
  return Object.entries(raw)
    .filter(([k, v]) => !FLAT_SKIP.has(k) && v !== null && v !== undefined && v !== '' && typeof v !== 'object')
    .map(([k, v]) => ({
      key: k,
      label: k.replace(/_/g, ' ').replace(/\b\w/g, l => l.toUpperCase()),
      value: String(v),
    }))
})

// 判断值是否需要长文本布局（>60 字符）
function isLongValue(paramDef: { key: string; label: string; type?: string; options?: any[] }): boolean {
  return formatSheetValue(paramDef).length > 60
}

// 格式化日期时间
const formatDateTime = (dateStr: string): string => {
  const date = new Date(dateStr)
  return date.toLocaleString('zh-CN', {
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
    hour: '2-digit',
    minute: '2-digit',
    second: '2-digit'
  })
}

// 获取状态颜色
const getStatusColor = (status: string): string => {
  const colors: Record<string, string> = {
    'completed': 'text-green-400',
    'failed': 'text-red-400',
    'pending': 'text-yellow-400',
    'running': 'text-blue-400'
  }
  return colors[status] || 'text-gray-400'
}

// 获取状态文本
const getStatusText = (status: string): string => {
  const texts: Record<string, string> = {
    'completed': '已完成',
    'failed': '失败',
    'pending': '等待中',
    'running': '运行中'
  }
  return texts[status] || status
}

// 下载图片
const handleDownload = () => {
  if (!props.item || !props.item.image_url) return

  const link = document.createElement('a')
  link.href = props.item.image_url
  link.download = `lport_${props.item.id.slice(0, 8)}.png`
  document.body.appendChild(link)
  link.click()
  document.body.removeChild(link)
}

</script>

<style scoped>
.modal-enter-active,
.modal-leave-active {
  transition: opacity 0.3s ease;
}

.modal-enter-from,
.modal-leave-to {
  opacity: 0;
}

.modal-enter-active .bg-gray-900,
.modal-leave-active .bg-gray-900 {
  transition: transform 0.3s ease;
}

.modal-enter-from .bg-gray-900,
.modal-leave-to .bg-gray-900 {
  transform: scale(0.9);
}

.toast-enter-active { transition: all 0.2s ease-out; }
.toast-leave-active { transition: all 0.2s ease-in; }
.toast-enter-from { opacity: 0; transform: translate(-50%, -8px); }
.toast-leave-to { opacity: 0; transform: translate(-50%, -8px); }

/* ── 语义 Token 覆盖 Tailwind 硬编码色 ── */
/* Surface */
.bg-gray-900,
.bg-gray-900\/95 { background-color: var(--color-surface-card); }
.bg-gray-800 { background-color: var(--color-surface-input); }
.bg-gray-700 { background-color: var(--color-surface-input); }

/* Border */
.border-cyan-500\/30,
.border-cyan-500\/20 { border-color: var(--color-border-card); }
.border-cyan-500\/50 { border-color: var(--color-brand-primary); }
.hover\:border-cyan-500\/30:hover { border-color: var(--color-brand-primary); }

/* Text */
.text-cyan-400,
.text-cyan-300 { color: var(--color-brand-primary); }
.hover\:text-cyan-400:hover { color: var(--color-brand-primary); }
.text-white { color: var(--color-text-heading); }
.text-gray-400,
.text-gray-500 { color: var(--color-text-muted); }

/* Brand buttons */
.bg-cyan-500\/10,
.bg-cyan-500\/20 { background-color: var(--color-brand-primary-soft); }
.bg-cyan-500 { background-color: var(--color-brand-primary); }
.hover\:bg-cyan-500:hover { background-color: var(--color-brand-primary); }
.text-black { color: var(--color-text-on-brand); }

/* Tag variant — cyan maps to brand primary */
.border-cyan-400\/40 { border-color: var(--color-brand-primary); }
.bg-cyan-400\/5 { background-color: var(--color-brand-primary-soft); }

/* Scrollbar */
.custom-scrollbar::-webkit-scrollbar-thumb { background: var(--color-brand-primary-soft); border-radius: 4px; }
</style>
