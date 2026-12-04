<template>
  <div class="ai-config-list space-y-6">
    <!-- ── 工具栏 ── -->
    <div class="flex gap-3 flex-wrap">
      <button
        @click="emit('add')"
        class="add-btn px-4 py-3 font-bold rounded-lg transition-colors flex items-center gap-2"
      >
        <component :is="Plus" :size="18" />
        {{ mode === 'llm' ? '添加 LLM 配置' : '添加 VLM 配置' }}
      </button>
    </div>

    <!-- ════════════════════════════════════════ -->
    <!-- 配置列表 -->
    <!-- ════════════════════════════════════════ -->
    <section class="config-section">
      <div class="section-header">
        <div>
          <h2 class="section-title">{{ mode === 'llm' ? 'LLM 配置' : 'VLM 配置' }}</h2>
          <p class="section-desc">
            {{ mode === 'llm'
              ? '管理对话和推理模型（OpenAI / Anthropic / DeepSeek 等）'
              : '管理视觉语言模型（GPT-4V / Claude Vision / Gemini Vision 等）'
            }}
          </p>
        </div>
      </div>

      <div v-if="filteredConfigs.length > 0" class="space-y-3">
        <div
          v-for="config in filteredConfigs"
          :key="config.id"
          class="config-card p-4 rounded-lg transition-colors"
        >
          <div class="flex items-start justify-between">
            <div class="flex-1">
              <div class="flex items-center gap-3 mb-2">
                <span class="text-sm font-bold text-primary">
                  {{ config.name || getProviderDisplayName(config) }}
                </span>
                <span
                  v-if="isConfigEnabled(config)"
                  class="badge-enabled text-xs px-2 py-1 rounded flex items-center gap-1"
                >
                  <component :is="CheckCircle" :size="12" />
                  默认
                </span>
              </div>

              <div class="space-y-1 text-xs tertiary-text">
                <div>提供商: <span class="secondary-text">{{ getProviderDisplayName(config) }}</span></div>
                <div>模型: <span class="secondary-text">{{ config.model }}</span></div>
                <div v-if="config.api_base">
                  API Base: <span class="secondary-text">{{ config.api_base }}</span>
                </div>
                <div>
                  API Key: <span class="secondary-text">{{ config.api_key || '(未设置)' }}</span>
                </div>
                <div v-if="config.vlm_resize_max_dim" class="quaternary-text">
                  VLM 压缩: {{ config.vlm_resize_max_dim }}px
                </div>
              </div>
            </div>

            <div class="flex items-center gap-2">
              <button @click="handleTest(config)" :disabled="testing === config.id" class="btn-test">
                <component :is="Zap" :size="14" />
                {{ testing === config.id ? '测试中...' : '测试' }}
              </button>
              <button @click="handleEdit(config)" class="btn-edit">
                <component :is="Edit" :size="14" />
                编辑
              </button>
              <button v-if="!isConfigEnabled(config)" @click="handleSetDefault(config.id!)" class="btn-set-default">
                <component :is="Star" :size="14" />
                设为默认
              </button>
              <button @click="handleDelete(config.id!)" class="btn-delete">
                <component :is="Trash2" :size="14" />
                删除
              </button>
            </div>
          </div>
        </div>
      </div>

      <div v-else class="text-center py-8 quaternary-text">
        <component :is="mode === 'llm' ? Bot : Eye" :size="28" class="mb-2 block mx-auto opacity-50" />
        <p class="text-sm">暂无{{ mode === 'llm' ? 'LLM' : 'VLM' }} 配置</p>
      </div>
    </section>
  </div>
</template>

<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { Plus, Zap, Edit, Star, Trash2, CheckCircle, Bot, Eye } from 'lucide-vue-next'
import { useNotify } from '@/composables/useNotify'
import type { AIConfig } from '../types'

const props = defineProps<{
  configs: AIConfig[]
  mode: 'llm' | 'vlm'
}>()

const filteredConfigs = computed(() => {
  // LLM 选项卡 = 全部非 VLM 提供商的配置（本地 llama/ollama 同时出现在 LLM 和 VLM 选项卡）
  // VLM 选项卡 = 后端 /api/settings/vlm 返回的就地展示
  return props.configs
})

const emit = defineEmits<{
  'add': []
  'edit': [config: AIConfig]
  'delete': [id: number | string]
  'test': [config: AIConfig]
  'setDefault': [id: number | string]
}>()

const testing = ref<number | string | null>(null)
const notify = useNotify()

// 乐观更新：点击"设为默认"立即生效，后端 reload 后清除
const optimisticEnabledId = ref<number | string | null>(null)
watch(() => props.configs, () => { optimisticEnabledId.value = null })

// 前端互斥：LLM / VLM 组各只允许一个默认
const allConfigs = computed(() => props.configs)
const defaultConfigId = computed(() => {
  if (optimisticEnabledId.value !== null) return optimisticEnabledId.value
  const first = allConfigs.value.find(c => c.enabled)
  return first?.id ?? null
})

const isConfigEnabled = (config: AIConfig) => {
  return config.id != null && config.id === defaultConfigId.value
}

const handleEdit = (config: AIConfig) => {
  emit('edit', config)
}

const handleDelete = async (id: number | string) => {
  const confirmed = await notify.confirmDelete('LLM 配置')
  if (confirmed) {
    emit('delete', id)
  }
}

const handleTest = async (config: AIConfig) => {
  if (config.id == null) return
  testing.value = config.id
  emit('test', config)
  setTimeout(() => {
    testing.value = null
  }, 3000)
}

const handleSetDefault = (id: number | string) => {
  optimisticEnabledId.value = id
  emit('setDefault', id)
}

const getProviderDisplayName = (config: AIConfig) => {
  if (config.provider_name) {
    return config.provider_name
  }
  const names: Record<string, string> = {
    openai: 'OpenAI',
    anthropic: 'Anthropic',
    deepseek: 'DeepSeek 官方',
    gpt4v: 'GPT-4V / GPT-4o',
    claude: 'Claude Vision',
    gemini: 'Gemini Vision',
    nano_banana: 'Nano Banana',
    ollama: 'Ollama',
    llama: 'llama.cpp',
    custom: '自定义'
  }
  return names[config.provider] || config.provider
}

</script>
<style scoped>
/* ── Section layout ── */
.config-section {
  border: 1px solid var(--color-border-primary);
  border-radius: var(--radius-lg);
  padding: var(--spacing-5);
  background: color-mix(in srgb, var(--color-bg-tertiary) 30%, transparent);
}

.section-header {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: var(--spacing-4);
  margin-bottom: var(--spacing-4);
  padding-bottom: var(--spacing-4);
  border-bottom: 1px solid var(--color-border-primary);
}

.section-title {
  color: var(--color-text-primary);
  font-size: var(--font-size-lg);
  font-weight: var(--font-weight-bold);
  margin-bottom: var(--spacing-1);
}

.section-desc {
  color: var(--color-text-tertiary);
  font-size: var(--font-size-xs);
}

.add-btn {
  background: var(--color-primary-500);
  color: var(--color-text-on-brand, var(--color-text-inverse));
  white-space: nowrap;
  flex-shrink: 0;
}
.add-btn:hover {
  background: var(--color-primary-600);
}

.config-card {
  background: color-mix(in srgb, var(--color-bg-tertiary) 50%, transparent);
  border: 1px solid var(--color-border-primary);
}
.config-card:hover {
  border-color: color-mix(in srgb, var(--color-primary-500) 50%, transparent);
}

.text-primary {
  color: var(--color-text-primary);
}

.tertiary-text {
  color: var(--color-text-tertiary);
}

.secondary-text {
  color: var(--color-text-secondary);
}

.quaternary-text {
  color: var(--color-text-quaternary);
}

.badge-enabled {
  background: color-mix(in srgb, var(--color-primary-500) 20%, transparent);
  color: var(--color-primary-400);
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

/* 移动端：配置信息在上，操作按钮换行铺满，避免被卡片宽度截断 */
@media (max-width: 768px) {
  .config-card > .flex {
    flex-direction: column;
    gap: var(--spacing-3);
  }

  .config-card > .flex > .flex.items-center.gap-2 {
    width: 100%;
    flex-wrap: wrap;
  }

  .config-card > .flex > .flex.items-center.gap-2 .btn-test,
  .config-card > .flex > .flex.items-center.gap-2 .btn-edit,
  .config-card > .flex > .flex.items-center.gap-2 .btn-set-default,
  .config-card > .flex > .flex.items-center.gap-2 .btn-delete {
    flex: 1 1 calc(50% - var(--spacing-2));
    justify-content: center;
  }
}
</style>
