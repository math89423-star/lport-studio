<template>
  <div class="probe-config-panel space-y-6">
    <div class="flex justify-between items-center">
      <div>
        <h3 class="text-lg font-bold text-primary">ComfyUI 实例管理</h3>
        <p class="text-sm tertiary-text mt-1">管理你的 ComfyUI 实例配置</p>
      </div>
      <div class="flex gap-3">
        <button
          @click="handleRefresh"
          :disabled="refreshing"
          class="btn-refresh px-4 py-2 disabled:opacity-50 font-bold rounded-lg transition-colors flex items-center gap-2"
        >
          <component :is="RefreshCw" :size="18" :class="{ 'animate-spin': refreshing }" />
          {{ refreshing ? '刷新中...' : '刷新' }}
        </button>
        <button
          @click="handleAdd"
          class="add-btn px-4 py-2 font-bold rounded-lg transition-colors flex items-center gap-2"
        >
          <component :is="Plus" :size="18" />
          添加节点
        </button>
      </div>
    </div>

    <div v-if="probes.length > 0" class="space-y-3">
      <div
        v-for="probe in probes"
        :key="probe.id"
        class="config-card p-4 rounded-lg transition-colors"
        :class="[
          probe.is_active ? 'card-active' : 'card-inactive'
        ]"
      >
        <div class="flex items-start justify-between">
          <div class="flex-1">
            <div class="flex items-center gap-3 flex-wrap mb-2">
              <span class="text-base font-bold text-primary">{{ probe.name }}</span>

              <!-- Server 状态 -->
              <span
                :class="[
                  'text-xs px-2 py-1 rounded flex items-center gap-1 font-semibold',
                  getServerStatus(probe) === 'online' ? 'status-online' :
                  getServerStatus(probe) === 'offline' ? 'status-offline' :
                  'status-unknown'
                ]"
              >
                <span :class="['status-dot', getServerStatus(probe) === 'online' ? 'dot-online animate-pulse' : getServerStatus(probe) === 'offline' ? 'dot-offline' : 'dot-unknown']"></span>
                Server {{ getServerStatus(probe) === 'online' ? '在线' : getServerStatus(probe) === 'offline' ? '离线' : '未知' }}
              </span>

              <!-- ComfyUI 服务状态 -->
              <span
                :class="[
                  'text-xs px-2 py-1 rounded flex items-center gap-1 font-semibold',
                  probe.comfyui_status === 'online' ? 'status-comfy-online' :
                  probe.comfyui_status === 'offline' && getServerStatus(probe) === 'online' ? 'status-comfy-warning' :
                  'status-unknown'
                ]"
              >
                <span :class="['status-dot', probe.comfyui_status === 'online' ? 'dot-online animate-pulse' : 'dot-offline']"></span>
                ComfyUI {{ probe.comfyui_status === 'online' ? '在线' : '离线' }}
              </span>

              <span
                v-if="!probe.is_active"
                class="badge-inactive text-xs px-2 py-1 rounded"
              >
                未激活
              </span>

              <!-- 默认实例标记 -->
              <span
                v-if="isProbeDefault(probe)"
                class="badge-default text-xs px-2 py-1 rounded font-semibold flex items-center gap-1"
              >
                <component :is="Star" :size="12" />
                默认
              </span>
            </div>

            <div class="text-sm tertiary-text mb-1 flex items-center gap-1">
              <component :is="Globe" :size="14" class="primary-text" />
              {{ probe.url }}
            </div>

            <div v-if="probe.models_path || probe.custom_nodes_path" class="text-xs quaternary-text space-y-0.5 mt-2">
              <div v-if="probe.models_path" class="flex items-center gap-1">
                <component :is="Folder" :size="12" class="warning-text" />
                Models: {{ probe.models_path }}
              </div>
              <div v-if="probe.custom_nodes_path" class="flex items-center gap-1">
                <component :is="Puzzle" :size="12" class="purple-text" />
                Custom Nodes: {{ probe.custom_nodes_path }}
              </div>
            </div>

            <div v-if="probe.description" class="text-xs quaternary-text mt-2">
              {{ probe.description }}
            </div>

            <div v-if="probe.last_heartbeat" class="text-xs muted-text mt-2">
              最后心跳: {{ formatLastSeen(probe.last_heartbeat) }}
            </div>
          </div>

          <div class="flex items-center gap-2 ml-4">
            <button
              v-if="!isProbeDefault(probe)"
              @click="handleSetDefault(probe.id!)"
              class="btn-set-default"
              title="设为默认实例"
            >
              <component :is="Star" :size="14" />
              设为默认
            </button>
            <button
              @click="handleEdit(probe)"
              class="btn-edit"
            >
              <component :is="Edit" :size="14" />
              编辑
            </button>
            <button
              @click="handleDelete(probe.id!)"
              class="btn-delete"
            >
              <component :is="Trash2" :size="14" />
              删除
            </button>
          </div>
        </div>

      </div>
    </div>

    <div v-if="probes.length === 0 && localModels.length === 0" class="text-center py-10 quaternary-text">
      <component :is="Cable" :size="32" class="mb-2 block mx-auto" />
      <p>暂无实例配置</p>
      <p class="text-sm mt-1">添加 ComfyUI 节点，或在 AI 配置中添加 llama/Ollama 本地模型</p>
    </div>

    <!-- Llama 实例（llama.cpp / ollama） -->
    <div v-if="localModels.length > 0" class="mt-8">
      <div class="mb-4">
        <h3 class="text-lg font-bold text-primary">Llama实例管理</h3>
        <p class="text-sm tertiary-text mt-1">管理你的 Llama 实例配置</p>
      </div>

      <div class="space-y-3 mt-4">
        <div
          v-for="model in localModels"
          :key="'lm-' + model.id"
          class="config-card p-4 rounded-lg transition-colors"
          :class="[
            isLocalModelEnabled(model) ? 'card-active' : 'card-inactive'
          ]"
        >
          <div class="flex items-start justify-between">
            <div class="flex-1">
              <div class="flex items-center gap-3 flex-wrap mb-2">
                <span class="text-base font-bold text-primary">{{ model.name || model.provider.toUpperCase() }}</span>

                <!-- 提供商标签 -->
                <span
                  :class="[
                    'text-xs px-2 py-1 rounded font-semibold',
                    model.provider === 'llama' ? 'badge-llama' : 'badge-ollama'
                  ]"
                >
                  <component :is="Cpu" :size="12" class="inline mr-1" />
                  {{ model.provider === 'llama' ? 'llama.cpp' : 'Ollama' }}
                </span>

                <!-- 连通状态（可点击测试） -->
                <span
                  :class="[
                    'text-xs px-2 py-1 rounded flex items-center gap-1 font-semibold cursor-pointer transition-colors',
                    testingLocalId === model.id ? 'status-testing' : 'status-unknown'
                  ]"
                  @click="handleTestLocal(model)"
                  :title="testingLocalId === model.id ? '测试中...' : '点击测试连接: ' + (model.api_base || '未配置 URL')"
                >
                  <component
                    :is="testingLocalId === model.id ? Loader : 'span'"
                    :class="[
                      testingLocalId === model.id ? 'animate-spin' : 'status-dot dot-unknown',
                    ]"
                    :size="testingLocalId === model.id ? 12 : undefined"
                  />
                  {{ testingLocalId === model.id ? '测试中...' : '点击测试' }}
                </span>

                <span
                  v-if="isLocalModelEnabled(model)"
                  class="badge-default text-xs px-2 py-1 rounded font-semibold flex items-center gap-1"
                >
                  <component :is="Star" :size="12" />
                  默认
                </span>
              </div>

              <div class="text-sm tertiary-text mb-1 flex items-center gap-1">
                <component :is="Globe" :size="14" class="primary-text" />
                {{ model.api_base || '未配置 URL' }}
              </div>

              <div class="text-xs quaternary-text mt-1">
                模型: <span class="secondary-text">{{ model.model }}</span>
                <span v-if="model.vlm_resize_max_dim" class="ml-3">
                  VLM 压缩: {{ model.vlm_resize_max_dim }}px
                </span>
              </div>
            </div>

            <div class="flex items-center gap-2 ml-4">
              <button
                v-if="!isLocalModelEnabled(model)"
                @click="handleSetDefaultLocal(model.id!)"
                class="btn-set-default"
              >
                <component :is="Star" :size="14" />
                设为默认
              </button>
              <button
                @click="handleEditLocal(model)"
                class="btn-edit"
              >
                <component :is="Edit" :size="14" />
                编辑
              </button>
              <button
                @click="handleDeleteLocal(model.id!)"
                class="btn-delete"
              >
                <component :is="Trash2" :size="14" />
                删除
              </button>
            </div>
          </div>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { RefreshCw, Plus, Star, Globe, Folder, Puzzle, Cable, Cpu, Loader, Edit, Trash2 } from 'lucide-vue-next'
import { useNotify } from '@/composables/useNotify'
import type { ProbeConfig, AIConfig } from '../types'

const props = defineProps<{
  probes: ProbeConfig[]
  localModels: AIConfig[]
}>()

const emit = defineEmits<{
  'add': []
  'edit': [probe: ProbeConfig]
  'delete': [id: number | string]
  'set-default': [id: number | string]
  'refresh': []
  'edit-local': [config: AIConfig]
  'delete-local': [id: number | string]
  'test-local': [config: AIConfig]
  'set-default-local': [id: number | string]
}>()

const refreshing = ref(false)
const testingLocalId = ref<number | string | null>(null)
const notify = useNotify()

// 乐观更新：点击"设为默认"立即生效，后端 reload 后清除
const optimisticDefaultProbeId = ref<number | string | null>(null)
const optimisticDefaultLocalModelId = ref<number | string | null>(null)
watch(() => props.probes, () => { optimisticDefaultProbeId.value = null })
watch(() => props.localModels, () => { optimisticDefaultLocalModelId.value = null })

// 前端强制互斥：ComfyUI 实例只允许一个默认
const defaultProbeId = computed(() => {
  if (optimisticDefaultProbeId.value !== null) return optimisticDefaultProbeId.value
  const first = props.probes.find(p => p.is_default)
  return first?.id ?? null
})

const isProbeDefault = (probe: ProbeConfig) => {
  return probe.id != null && probe.id === defaultProbeId.value
}

// 前端强制互斥：本地模型（llama/ollama）只允许一个默认
const defaultLocalModelId = computed(() => {
  if (optimisticDefaultLocalModelId.value !== null) return optimisticDefaultLocalModelId.value
  const first = props.localModels.find(m => m.enabled)
  return first?.id ?? null
})

const isLocalModelEnabled = (model: AIConfig) => {
  return model.id != null && model.id === defaultLocalModelId.value
}

// 获取 Server 状态，后端 TCP 连通测试为准
const getServerStatus = (probe: ProbeConfig): string => {
  if (probe.host_reachable === true) {
    return 'online'
  }
  return 'offline'
}

const handleRefresh = async () => {
  refreshing.value = true
  emit('refresh')
  setTimeout(() => {
    refreshing.value = false
  }, 1000)
}

const handleAdd = () => {
  emit('add')
}

const handleEdit = (probe: ProbeConfig) => {
  emit('edit', probe)
}

const handleDelete = async (id: number | string) => {
  const confirmed = await notify.confirmDelete('探针配置')
  if (confirmed) {
    emit('delete', id)
  }
}

const handleSetDefault = (id: number | string) => {
  optimisticDefaultProbeId.value = id
  emit('set-default', id)
}

const handleEditLocal = (config: AIConfig) => {
  emit('edit-local', config)
}

const handleDeleteLocal = async (id: number | string) => {
  const confirmed = await notify.confirmDelete('本地模型配置')
  if (confirmed) {
    emit('delete-local', id)
  }
}

const handleTestLocal = (config: AIConfig) => {
  testingLocalId.value = config.id!
  emit('test-local', config)
  setTimeout(() => { testingLocalId.value = null }, 5000)
}

const handleSetDefaultLocal = (id: number | string) => {
  optimisticDefaultLocalModelId.value = id
  emit('set-default-local', id)
}

const formatLastSeen = (lastSeen: string) => {
  try {
    const date = new Date(lastSeen)
    const now = new Date()
    const diff = Math.floor((now.getTime() - date.getTime()) / 1000)

    if (diff < 60) return `${diff}秒前`
    if (diff < 3600) return `${Math.floor(diff / 60)}分钟前`
    if (diff < 86400) return `${Math.floor(diff / 3600)}小时前`
    return `${Math.floor(diff / 86400)}天前`
  } catch {
    return lastSeen
  }
}
</script>

<style scoped>
.text-primary {
  color: var(--color-text-primary);
}

.tertiary-text {
  color: var(--color-text-tertiary);
}

.quaternary-text {
  color: var(--color-text-quaternary);
}

.muted-text {
  color: var(--color-text-quaternary);
  opacity: 0.7;
}

.primary-text {
  color: var(--color-primary-400);
}

.warning-text {
  color: var(--color-warning-400);
}

.purple-text {
  color: #a78bfa;
}

.btn-refresh {
  background: var(--color-bg-tertiary);
  color: var(--color-primary-400);
  border: 1px solid var(--color-border-primary);
}
.btn-refresh:hover:not(:disabled) {
  background: var(--color-bg-secondary);
}
.btn-refresh:disabled {
  background: var(--color-bg-secondary);
  color: var(--color-text-quaternary);
}

.add-btn {
  background: var(--color-primary-500);
  color: #000;
}
.add-btn:hover {
  background: var(--color-primary-600);
}

.config-card {
  background: color-mix(in srgb, var(--color-bg-tertiary) 50%, transparent);
  transition: border-color 0.2s;
}
.card-active {
  border: 1px solid color-mix(in srgb, var(--color-primary-500) 30%, transparent);
}
.card-active:hover {
  border-color: var(--color-border-primary);
}
.card-inactive {
  border: 1px solid var(--color-border-primary);
}
.card-inactive:hover {
  border-color: var(--color-border-primary);
}

.status-dot {
  display: inline-block;
  width: 8px;
  height: 8px;
  border-radius: 50%;
  flex-shrink: 0;
}
.dot-online {
  background: var(--color-success-400);
}
.dot-offline {
  background: var(--color-error-400);
}
.dot-unknown {
  background: var(--color-text-tertiary);
}

.status-online {
  background: color-mix(in srgb, var(--color-success-400) 20%, transparent);
  color: var(--color-success-400);
  border: 1px solid color-mix(in srgb, var(--color-success-400) 30%, transparent);
}
.status-offline {
  background: color-mix(in srgb, var(--color-error-400) 20%, transparent);
  color: var(--color-error-400);
  border: 1px solid color-mix(in srgb, var(--color-error-400) 30%, transparent);
}
.status-unknown {
  background: var(--color-bg-secondary);
  color: var(--color-text-tertiary);
  border: 1px solid #525252;
}
.status-testing {
  background: color-mix(in srgb, var(--color-primary-500) 15%, transparent);
  color: var(--color-primary-400);
  border: 1px solid color-mix(in srgb, var(--color-primary-500) 30%, transparent);
}
.status-comfy-online {
  background: color-mix(in srgb, #3b82f6 20%, transparent);
  color: #60a5fa;
  border: 1px solid color-mix(in srgb, #3b82f6 30%, transparent);
}
.status-comfy-warning {
  background: color-mix(in srgb, var(--color-warning-400) 20%, transparent);
  color: var(--color-warning-400);
  border: 1px solid color-mix(in srgb, var(--color-warning-400) 30%, transparent);
}

.badge-inactive {
  background: var(--color-bg-secondary);
  color: var(--color-text-tertiary);
  border: 1px solid #525252;
}

.badge-default {
  background: color-mix(in srgb, var(--color-success-400) 20%, transparent);
  color: var(--color-success-400);
  border: 1px solid color-mix(in srgb, var(--color-success-400) 30%, transparent);
}

/* ── 统一操作按钮 ── */
.btn-test,
.btn-edit,
.btn-set-default,
.btn-delete {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 6px 12px;
  border: none;
  border-radius: 8px;
  font-size: 13px;
  font-weight: 600;
  cursor: pointer;
  transition: background 0.15s, color 0.15s;
}
.btn-test:disabled {
  opacity: 0.5;
  cursor: not-allowed;
}

.btn-test {
  background: color-mix(in srgb, var(--color-primary-400) 15%, transparent);
  color: var(--color-primary-400);
}
.btn-test:hover:not(:disabled) {
  background: color-mix(in srgb, var(--color-primary-400) 25%, transparent);
}

.btn-edit {
  background: var(--color-bg-secondary);
  color: var(--color-text-primary);
}
.btn-edit:hover {
  background: var(--color-bg-tertiary);
}

.btn-set-default {
  background: color-mix(in srgb, var(--color-success-400) 15%, transparent);
  color: var(--color-success-400);
}
.btn-set-default:hover {
  background: color-mix(in srgb, var(--color-success-400) 25%, transparent);
}

.btn-delete {
  background: color-mix(in srgb, var(--color-error-500) 15%, transparent);
  color: var(--color-error-400);
}
.btn-delete:hover {
  background: color-mix(in srgb, var(--color-error-500) 25%, transparent);
}

/* 本地模型标签 */
.badge-llama {
  background: color-mix(in srgb, #f59e0b 20%, transparent);
  color: #fbbf24;
  border: 1px solid color-mix(in srgb, #f59e0b 30%, transparent);
}
.badge-ollama {
  background: color-mix(in srgb, #3b82f6 20%, transparent);
  color: #60a5fa;
  border: 1px solid color-mix(in srgb, #3b82f6 30%, transparent);
}

/* 分区标题 */
.section-divider {
  display: flex;
  align-items: center;
  gap: 12px;
}
.section-divider::before,
.section-divider::after {
  content: '';
  flex: 1;
  height: 1px;
  background: var(--color-border-primary);
}
.divider-label {
  font-size: 12px;
  font-weight: 600;
  color: var(--color-text-tertiary);
  text-transform: uppercase;
  letter-spacing: 0.08em;
}

.secondary-text {
  color: var(--color-text-secondary);
}
</style>
