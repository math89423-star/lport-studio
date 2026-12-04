<template>
  <div class="probe-config-form space-y-6">
    <div>
      <label class="block text-sm font-bold label-primary mb-2">节点名称</label>
      <input
        v-model="localConfig.name"
        type="text"
        placeholder="例如: RTX-4090-主节点"
        class="w-full px-4 py-2 input-base focus:outline-hidden transition-colors"
      />
      <p class="text-xs quaternary-text mt-1">为这个算力节点起个容易识别的名字</p>
    </div>

    <div>
      <label class="block text-sm font-bold label-primary mb-2">ComfyUI HTTP URL</label>
      <input
        v-model="localConfig.url"
        type="text"
        placeholder="http://127.0.0.1:8188"
        class="w-full px-4 py-2 input-base focus:outline-hidden transition-colors"
      />
      <p class="text-xs quaternary-text mt-1">ComfyUI 实例的 HTTP 访问地址</p>
    </div>

    <div>
      <label class="block text-sm font-bold warning-text mb-2">Models 路径（模型根目录）</label>
      <div class="flex gap-2">
        <input
          v-model="localConfig.models_path"
          type="text"
          placeholder="D:\ComfyUI\models 或 /path/to/ComfyUI/models"
          class="flex-1 px-4 py-2 input-base focus:outline-hidden transition-colors"
        />
        <button
          @click="selectModelsPath"
          type="button"
          class="browse-btn-amber px-4 py-2 font-bold rounded-lg transition-colors flex items-center gap-2 whitespace-nowrap"
        >
          <component :is="Folder" :size="16" />
          浏览
        </button>
      </div>
      <p class="text-xs quaternary-text mt-1">可手动输入路径（跨设备配置）或点击"浏览"选择本地目录</p>
    </div>

    <div>
      <label class="block text-sm font-bold purple-text mb-2">Custom Nodes 路径（插件根目录）</label>
      <div class="flex gap-2">
        <input
          v-model="localConfig.custom_nodes_path"
          type="text"
          placeholder="D:\ComfyUI\custom_nodes 或 /path/to/ComfyUI/custom_nodes"
          class="flex-1 px-4 py-2 input-base focus:outline-hidden transition-colors"
        />
        <button
          @click="selectCustomNodesPath"
          type="button"
          class="browse-btn-purple px-4 py-2 font-bold rounded-lg transition-colors flex items-center gap-2 whitespace-nowrap"
        >
          <component :is="Cable" :size="16" />
          浏览
        </button>
      </div>
      <p class="text-xs quaternary-text mt-1">可手动输入路径（跨设备配置）或点击"浏览"选择本地目录</p>
    </div>

    <div>
      <label class="block text-sm font-bold label-primary mb-2">描述（可选）</label>
      <textarea
        v-model="localConfig.description"
        rows="3"
        placeholder="例如: 主力渲染节点，配置 RTX 4090 24GB..."
        class="w-full px-4 py-2 input-base focus:outline-hidden transition-colors resize-vertical"
      ></textarea>
      <p class="text-xs quaternary-text mt-1">添加一些备注信息，方便管理</p>
    </div>

    <div class="toggle-card flex items-center justify-between p-4 rounded-lg">
      <div>
        <div class="text-sm font-bold text-primary">激活此节点</div>
        <div class="text-xs tertiary-text mt-1">激活后将加入任务调度池</div>
      </div>
      <label class="relative inline-flex items-center cursor-pointer">
        <input
          v-model="localConfig.is_active"
          type="checkbox"
          class="sr-only peer"
        />
        <div class="toggle-switch w-11 h-6 rounded-full peer peer-checked:after:translate-x-full peer-checked:after:border-white after:content-[''] after:absolute after:top-[2px] after:left-[2px] after:bg-white after:border after:rounded-full after:h-5 after:w-5 after:transition-all"></div>
      </label>
    </div>

    <div class="flex gap-3 pt-4 border-t border-primary">
      <button
        @click="handleCancel"
        class="btn-cancel"
      >
        <component :is="X" :size="18" />
        取消
      </button>
      <button
        @click="handleSave"
        :disabled="saving"
        class="btn-save"
      >
        <component :is="Loader" :size="18" v-if="saving" class="animate-spin" />
        {{ saving ? '保存中...' : (config?.id ? '保存修改' : '添加节点') }}
      </button>
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref, watch } from 'vue'
import { Folder, Cable, Loader, X } from 'lucide-vue-next'
import { useNotify } from '@/composables/useNotify'
import type { ProbeConfig } from '../types'

const props = defineProps<{
  config?: ProbeConfig
}>()

const emit = defineEmits<{
  'save': [config: ProbeConfig]
  'cancel': []
}>()

const localConfig = ref<ProbeConfig>({
  name: '',
  url: 'http://127.0.0.1:8188',
  engine_type: 'comfyui',
  description: '',
  models_path: null,
  custom_nodes_path: null,
  is_active: true,
  ...props.config
})

const saving = ref(false)
const notify = useNotify()

// 判断是否为本地地址
const isLocalAddress = (url: string): boolean => {
  try {
    const urlObj = new URL(url)
    const hostname = urlObj.hostname
    return hostname === '127.0.0.1' || hostname === 'localhost'
  } catch {
    return false
  }
}

watch(() => props.config, (newConfig) => {
  if (newConfig) {
    localConfig.value = { ...newConfig }
  } else {
    // 新建时，确保默认值
    localConfig.value = {
      name: '',
      url: 'http://127.0.0.1:8188',
      engine_type: 'comfyui',
      description: '',
      models_path: null,
      custom_nodes_path: null,
      is_active: true
    }
  }
}, { deep: true, immediate: true })

const handleSave = () => {
  // 验证必填字段
  if (!localConfig.value.name || !localConfig.value.url) {
    notify.error('请填写节点名称和 ComfyUI URL')
    return
  }

  saving.value = true
  emit('save', localConfig.value)

  // 保存完成后会由父组件处理，这里延迟重置状态
  setTimeout(() => {
    saving.value = false
  }, 1000)
}

const handleCancel = () => {
  emit('cancel')
}

const selectModelsPath = async () => {
  try {
    // 调用后端 API 选择目录
    const response = await fetch('/api/system/select-directory', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        title: '选择 Models 目录',
        defaultPath: localConfig.value.models_path || ''
      })
    })

    if (!response.ok) {
      throw new Error('选择目录失败')
    }

    const data = await response.json()
    if (data.message === 'success' && data.data && data.data.path) {
      localConfig.value.models_path = data.data.path
    }
  } catch (error) {
    console.error('选择路径失败:', error)
    notify.error('选择路径失败，请手动输入路径')
  }
}

const selectCustomNodesPath = async () => {
  try {
    // 调用后端 API 选择目录
    const response = await fetch('/api/system/select-directory', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        title: '选择 Custom Nodes 目录',
        defaultPath: localConfig.value.custom_nodes_path || ''
      })
    })

    if (!response.ok) {
      throw new Error('选择目录失败')
    }

    const data = await response.json()
    if (data.message === 'success' && data.data && data.data.path) {
      localConfig.value.custom_nodes_path = data.data.path
    }
  } catch (error) {
    console.error('选择路径失败:', error)
    notify.error('选择路径失败，请手动输入路径')
  }
}
</script>

<style scoped>
.text-primary {
  color: var(--color-text-primary);
}

.label-primary {
  color: var(--color-primary-400);
}

.input-base {
  background: var(--color-bg-tertiary);
  border: 1px solid var(--color-border-primary);
  color: var(--color-text-primary);
}
.input-base::placeholder {
  color: var(--color-text-quaternary);
}
.input-base:focus {
  border-color: var(--color-primary-500);
}

.quaternary-text {
  color: var(--color-text-quaternary);
}

.tertiary-text {
  color: var(--color-text-tertiary);
}

.warning-text {
  color: var(--color-warning-400);
}

.purple-text {
  color: #a78bfa;
}

.toggle-card {
  background: color-mix(in srgb, var(--color-bg-tertiary) 50%, transparent);
  border: 1px solid var(--color-border-primary);
}

.toggle-switch {
  background: var(--color-bg-secondary);
  transition: background 0.2s;
}
.peer:checked ~ .toggle-switch {
  background: var(--color-primary-500);
}
.peer:focus-visible ~ .toggle-switch {
  box-shadow: 0 0 0 2px var(--color-primary-500);
}

.border-primary {
  border-color: var(--color-border-primary);
}

.btn-cancel,
.btn-save {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 8px;
  flex: 1;
  padding: 10px 16px;
  border: none;
  border-radius: 8px;
  font-size: 14px;
  font-weight: 700;
  cursor: pointer;
  transition: background 0.15s;
}

.btn-cancel {
  background: var(--color-bg-tertiary);
  color: var(--color-text-primary);
  border: 1px solid var(--color-border-primary);
}
.btn-cancel:hover {
  background: var(--color-bg-secondary);
}

.btn-save {
  background: var(--color-primary-500);
  color: #000;
}
.btn-save:hover:not(:disabled) {
  background: var(--color-primary-400);
}
.btn-save:disabled {
  background: var(--color-bg-secondary);
  color: var(--color-text-quaternary);
  cursor: not-allowed;
}

.browse-btn-amber {
  background: color-mix(in srgb, var(--color-warning-500) 20%, transparent);
  color: var(--color-warning-400);
  border: 1px solid color-mix(in srgb, var(--color-warning-500) 30%, transparent);
}
.browse-btn-amber:hover {
  background: color-mix(in srgb, var(--color-warning-500) 40%, transparent);
}

.browse-btn-purple {
  background: color-mix(in srgb, #a855f7 20%, transparent);
  color: #a78bfa;
  border: 1px solid color-mix(in srgb, #a855f7 30%, transparent);
}
.browse-btn-purple:hover {
  background: color-mix(in srgb, #a855f7 40%, transparent);
}
</style>
