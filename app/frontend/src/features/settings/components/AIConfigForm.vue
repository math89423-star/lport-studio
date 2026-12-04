<template>
  <div class="ai-config-form space-y-6">
    <div>
      <label class="block text-sm font-bold label-primary mb-2">配置名称</label>
      <input
        v-model="localConfig.name"
        type="text"
        placeholder="例如: GPT-4 主力配置, DeepSeek 备用..."
        class="w-full px-4 py-2 input-base focus:outline-hidden transition-colors"
      />
      <p class="text-xs quaternary-text mt-1">为这个配置起个名字，方便识别</p>
    </div>

    <div>
      <label class="block text-sm font-bold label-primary mb-2">AI 提供商</label>
      <GroupedSelect
        v-model="localConfig.provider"
        :groups="providerGroups"
        placeholder="请选择 AI 提供商"
      />
    </div>

    <div v-if="localConfig.provider">
      <label class="block text-sm font-bold label-primary mb-2">提供商名称</label>
      <input
        v-model="localConfig.provider_name"
        type="text"
        placeholder="例如: 向量引擎, 硅基流动, 阿里云..."
        class="w-full px-4 py-2 input-base focus:outline-hidden transition-colors"
      />
      <p class="text-xs quaternary-text mt-1">使用三方代理时起个名字，官方直连可留空</p>
    </div>

    <div v-if="localConfig.provider !== 'ollama' && localConfig.provider !== 'llama'">
      <label class="block text-sm font-bold label-primary mb-2">
        API Key
        <span v-if="isEditing && backendHasKey" class="text-xs font-normal tertiary-text ml-2">(已设置，仅可覆盖不可查看)</span>
      </label>
      <input
        v-model="localConfig.api_key"
        type="password"
        autocomplete="off"
        autocorrect="off"
        autocapitalize="off"
        spellcheck="false"
        :placeholder="isEditing ? '输入新密钥以覆盖（留空保持原密钥）' : 'sk-...'"
        class="w-full px-4 py-2 input-base focus:outline-hidden transition-colors api-key-input"
        @copy.prevent
        @cut.prevent
        @contextmenu.prevent
      />
    </div>

    <div v-if="localConfig.provider">
      <label class="block text-sm font-bold label-primary mb-2">API Base URL</label>
      <input
        v-model="localConfig.api_base"
        type="text"
        :placeholder="providerDefaults.api_base || 'https://api.example.com'"
        class="w-full px-4 py-2 input-base focus:outline-hidden transition-colors"
      />
      <p class="text-xs quaternary-text mt-1">
        {{ providerDefaults.api_base_hint || '填写 API 端点地址（/v1 自动补全）' }}
      </p>
    </div>

    <div>
      <div class="flex items-center justify-between mb-2">
        <label class="block text-sm font-bold label-primary">模型</label>
        <button
          v-if="canFetchModels"
          type="button"
          :disabled="fetchingModels"
          class="text-xs px-3 py-1 rounded border transition-colors fetch-models-btn"
          :disabled-class="fetchingModels ? 'opacity-50' : ''"
          @click="fetchModels"
        >
          {{ fetchingModels ? '拉取中...' : (fetchedModels.length ? '重新拉取' : '获取模型列表') }}
        </button>
      </div>
      <select
        v-if="fetchedModels.length"
        v-model="localConfig.model"
        class="w-full px-4 py-2 input-base focus:outline-hidden transition-colors"
      >
        <option value="" disabled>请选择模型</option>
        <option
          v-if="localConfig.model && !fetchedModels.some(m => m.id === localConfig.model)"
          :value="localConfig.model"
        >
          {{ localConfig.model }} · 当前填写
        </option>
        <option v-for="m in fetchedModels" :key="m.id" :value="m.id">
          {{ m.id }}
        </option>
      </select>
      <input
        v-else
        v-model="localConfig.model"
        type="text"
        :placeholder="providerDefaults.model_placeholder || '输入模型名称，或点击「获取模型列表」自动拉取'"
        class="w-full px-4 py-2 input-base focus:outline-hidden transition-colors"
      />
      <p v-if="fetchError" class="text-xs mt-1" style="color: var(--color-danger-500, #e05555);">{{ fetchError }}</p>
      <p v-else-if="fetchedModels.length" class="text-xs quaternary-text mt-1">模型列表来自供应商实时拉取。</p>
    </div>

    <!-- 推理用力档位：仅 LLM 显示（opencode 网关 /responses 推理模型生效） -->
    <div v-if="props.mode !== 'vlm'">
      <label class="block text-sm font-bold label-primary mb-2">推理用力 (Effort)</label>
      <select
        v-model="localConfig.reasoning_effort"
        class="w-full px-4 py-2 input-base focus:outline-hidden transition-colors"
      >
        <option :value="null">不指定（走网关默认）</option>
        <option value="minimal">minimal · 最省</option>
        <option value="low">low · 较低</option>
        <option value="medium">medium · 适中</option>
        <option value="high">high · 较强</option>
        <option value="xhigh">xhigh · 最强</option>
      </select>
      <p class="text-xs quaternary-text mt-1">
        跟当前配置走。仅 opencode 网关推理模型（/responses）生效，其余通道忽略。
      </p>
    </div>

    <div v-if="localConfig.provider === 'ollama' || localConfig.provider === 'llama'">
      <label class="block text-sm font-bold label-primary mb-2">图片压缩长边 (px)</label>
      <input
        v-model.number="localConfig.vlm_resize_max_dim"
        type="number"
        placeholder="默认 1024（留空=自动）"
        min="512"
        max="4096"
        step="64"
        class="w-full px-4 py-2 input-base focus:outline-hidden transition-colors"
      />
      <p class="text-xs quaternary-text mt-1">
        本地模型调用 VLM 时自动压缩图片到此长边像素。留空则使用默认 1024px。模型视觉编码器内部 ~336px，1024px 已保留足够余量。
      </p>
    </div>


    <div class="toggle-card flex items-center justify-between p-4 rounded-lg">
      <div>
        <div class="text-sm font-bold text-primary">设为默认配置</div>
        <div class="text-xs tertiary-text mt-1">节点未指定 llm_config_id 时，默认使用此配置</div>
      </div>
      <label class="relative inline-flex items-center cursor-pointer">
        <input
          v-model="localConfig.enabled"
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
        class="btn-save"
      >
        <component :is="Save" :size="18" />
        {{ config?.id ? '保存修改' : '添加配置' }}
      </button>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { Save, X } from 'lucide-vue-next'
import { post } from '@/utils/request'
import GroupedSelect from '@/shared/components/GroupedSelect.vue'
import type { AIConfig } from '../types'

// Provider 默认值映射
const PROVIDER_DEFAULTS: Record<string, { api_base?: string; api_base_hint?: string; model_options?: string[]; model_placeholder?: string; model_hint?: string }> = {
  openai: {
    api_base: 'https://api.openai.com',
    api_base_hint: 'OpenAI 官方端点。使用三方代理时改为代理商地址（/v1 自动补全）',
    model_options: ['gpt-4', 'gpt-4o', 'gpt-4o-mini', 'gpt-3.5-turbo'],
  },
  anthropic: {
    api_base: 'https://api.anthropic.com',
    api_base_hint: 'Anthropic 官方端点。使用三方代理时改为代理商地址（/v1 自动补全）',
    model_options: ['claude-3-opus', 'claude-3-sonnet', 'claude-3-haiku'],
  },
  gpt4v: {
    api_base: 'https://api.openai.com',
    api_base_hint: 'OpenAI 兼容端点，填 api.openai.com 或代理商地址（/v1 自动补全）',
    model_options: ['gpt-4o', 'gpt-4o-mini', 'gpt-4-vision-preview'],
  },
  claude: {
    api_base: 'https://api.anthropic.com',
    api_base_hint: 'Anthropic 兼容端点，填 api.anthropic.com 或代理商地址（/v1 自动补全）',
    model_options: ['claude-3-opus-20240229', 'claude-3-sonnet-20240229', 'claude-3-haiku-20240307'],
  },
  gemini: {
    api_base: 'https://generativelanguage.googleapis.com',
    api_base_hint: 'Google Gemini 端点（/v1 自动补全）',
    model_options: ['gemini-2.0-flash-exp', 'gemini-1.5-pro', 'gemini-1.5-flash'],
  },
  nano_banana: {
    api_base: 'https://api.nanobanana.ai',
    api_base_hint: 'Nano Banana 端点（/v1 自动补全）',
    model_options: ['gpt-4o-mini', 'gpt-4o'],
  },
  ollama: {
    api_base_hint: 'Ollama 默认地址 http://localhost:11434，局域网用实际 IP',
    model_placeholder: '例如: qwen2.5vl:7b, llama3.2-vision:11b',
    model_hint: 'Ollama 模型名（ollama list 可查看已拉取的模型）',
  },
  llama: {
    api_base_hint: 'llama-server 默认地址 http://localhost:8080，局域网用实际 IP',
    model_placeholder: '例如: model.gguf (与启动时 -m 参数一致)',
    model_hint: '填入 .gguf 文件名即可，llama-server 忽略此字段直接使用启动时加载的模型',
  },
  deepseek: {
    api_base: 'https://api.deepseek.com',
    api_base_hint: 'DeepSeek 官方端点 api.deepseek.com（/v1 自动补全）',
    model_options: ['deepseekv4-flash', 'deepseekv4-pro', 'deepseek-chat', 'deepseek-reasoner'],
    model_placeholder: '例如: deepseekv4-flash',
    model_hint: 'deepseekv4-flash / deepseekv4-pro = 视觉多模态, deepseek-chat = 通用对话, deepseek-reasoner = 推理模型',
  },
  openrouter: {
    api_base: 'https://openrouter.ai/api/v1',
    api_base_hint: 'OpenRouter 官方端点。使用三方代理时改为代理商地址',
    model_hint: '模型列表可通过「获取模型列表」自动拉取',
  },
  moonshot: {
    api_base: 'https://api.moonshot.cn/v1',
    api_base_hint: 'Moonshot 官方端点（Kimi）',
  },
  siliconflow: {
    api_base: 'https://api.siliconflow.cn/v1',
    api_base_hint: '硅基流动官方端点',
  },
  groq: {
    api_base: 'https://api.groq.com/openai/v1',
    api_base_hint: 'Groq 官方端点',
  },
  opencode: {
    api_base: 'https://opencode.ai/zen/go/v1',
    api_base_hint: 'opencode Go 网关（zen/go/v1）。Key 即 Go 计划 key；网关按模型前缀自动路由 /responses、/messages、/chat/completions',
    model_options: ['muse-spark'],
    model_placeholder: '例如: muse-spark（opencode-go/ 前缀可加可不加，调用时自动剥离）',
    model_hint: 'muse-spark 等走 /responses（含多模态，收图走input_image）；minimax-/qwen 开头走 /messages；其余走 /chat/completions',
  },
  custom: {
    api_base_hint: '填写代理商提供的 API 端点地址（/v1 自动补全）',
    model_placeholder: '例如: gpt-4, claude-3-opus, deepseek-chat...',
    model_hint: '填写代理商支持的模型名称',
  },
}

const props = defineProps<{
  config?: Partial<AIConfig>
  mode?: 'llm' | 'vlm'
}>()

const emit = defineEmits<{
  'save': [config: AIConfig]
  'cancel': []
}>()

// 编辑已有配置时显示全部 provider（当前值可能在任一分组），新建时按 mode 过滤
const isEditing = computed(() => !!(props.config?.id))

const providerGroups = computed(() => {
  // 编辑模式：显示全部 provider
  if (isEditing.value) {
    return [
      { label: '云端 LLM', options: [
        { value: 'opencode', label: 'opencode Go 网关' },
        { value: 'deepseek', label: 'DeepSeek 官方' },
        { value: 'openrouter', label: 'OpenRouter' },
        { value: 'moonshot', label: 'Moonshot AI (Kimi)' },
        { value: 'siliconflow', label: 'SiliconFlow 硅基流动' },
        { value: 'groq', label: 'Groq' },
        { value: 'openai', label: 'OpenAI' },
        { value: 'anthropic', label: 'Anthropic' },
      ]},
      { label: '视觉 / 多模态', options: [
        { value: 'opencode', label: 'opencode Go 网关' },
        { value: 'gpt4v', label: 'GPT-4V / GPT-4o' },
        { value: 'claude', label: 'Claude Vision' },
        { value: 'gemini', label: 'Gemini Vision' },
        { value: 'nano_banana', label: 'Nano Banana' },
      ]},
      { label: '本地', options: [
        { value: 'ollama', label: 'Ollama (本地)' },
        { value: 'llama', label: 'llama.cpp (本地)' },
      ]},
      { label: '其他', options: [
        { value: 'custom', label: '自定义三方代理' },
      ]},
    ]
  }
  // 新建 VLM：视觉/多模态 + 本地 + 自定义
  if (props.mode === 'vlm') {
    return [
      { label: '视觉 / 多模态', options: [
        { value: 'opencode', label: 'opencode Go 网关' },
        { value: 'gpt4v', label: 'GPT-4V / GPT-4o' },
        { value: 'claude', label: 'Claude Vision' },
        { value: 'gemini', label: 'Gemini Vision' },
        { value: 'nano_banana', label: 'Nano Banana' },
        { value: 'deepseek', label: 'DeepSeek 官方' },
      ]},
      { label: '本地', options: [
        { value: 'ollama', label: 'Ollama (本地)' },
        { value: 'llama', label: 'llama.cpp (本地)' },
      ]},
      { label: '其他', options: [
        { value: 'custom', label: '自定义三方代理' },
      ]},
    ]
  }
  // 新建 LLM：云端 LLM + 本地 + 自定义
  return [
    { label: '云端 LLM', options: [
      { value: 'opencode', label: 'opencode Go 网关' },
      { value: 'deepseek', label: 'DeepSeek 官方' },
      { value: 'openrouter', label: 'OpenRouter' },
      { value: 'moonshot', label: 'Moonshot AI (Kimi)' },
      { value: 'siliconflow', label: 'SiliconFlow 硅基流动' },
      { value: 'groq', label: 'Groq' },
      { value: 'openai', label: 'OpenAI' },
      { value: 'anthropic', label: 'Anthropic' },
    ]},
    { label: '本地', options: [
      { value: 'ollama', label: 'Ollama (本地)' },
      { value: 'llama', label: 'llama.cpp (本地)' },
    ]},
    { label: '其他', options: [
      { value: 'custom', label: '自定义三方代理' },
    ]},
  ]
})

// 初始 provider：优先取 config 传入值（LLM/VLM 入口预置），否则按 mode 默认
const initialProvider: AIConfig['provider'] = (props.config?.provider as AIConfig['provider']) || (props.mode === 'vlm' ? 'gpt4v' : 'openai')

const localConfig = ref<AIConfig>({
  name: '',
  provider: initialProvider,
  provider_name: '',
  api_key: '',
  api_base: '',
  model: '',
  temperature: 0.7,
  token_budget_cap: null,
  reasoning_effort: null,
  enabled: false,
  vlm_resize_max_dim: null,
  ...props.config
})
// 老行无此键时（undefined）归一为 null，保证下拉回显“不指定”
if (localConfig.value.reasoning_effort === undefined) {
  localConfig.value.reasoning_effort = null
}

// 编辑已有配置时不回填密钥：后端只返回掩码哨兵，输入框留空即保留原值
const backendHasKey = computed(() => isEditing.value && !!props.config?.api_key)

// 自动填充 api_base（初始化）
if (!localConfig.value.api_base) {
  const defs = PROVIDER_DEFAULTS[localConfig.value.provider]
  if (defs?.api_base) localConfig.value.api_base = defs.api_base
}

const providerDefaults = computed(() => PROVIDER_DEFAULTS[localConfig.value.provider] || {})

  // ── 上下文窗口/预算不在表单暴露: context_window 随配置原值透传, 后端按其默认策略处理 ──


// 用户在表单中切换 provider 时自动填充 api_base
watch(() => localConfig.value.provider, (newProvider) => {
  if (newProvider && !localConfig.value.api_base) {
    const defs = PROVIDER_DEFAULTS[newProvider]
    if (defs?.api_base) localConfig.value.api_base = defs.api_base
  }
})

const handleSave = () => {
  const configToSave = { ...localConfig.value }

  // 隐私保护: 编辑模式下若用户未输入新 key, 不发送 api_key (保留原值)
  if (isEditing.value && !configToSave.api_key) {
    delete configToSave.api_key
  }

  // vlm_resize_max_dim: 空字符串 / 0 / undefined 都视为 null（自动）
  if (!configToSave.vlm_resize_max_dim) {
    configToSave.vlm_resize_max_dim = null
  }

  if (!configToSave.context_window) {
    // 表单已不暴露窗口配置: 保持库中原值即可, 不写 null (后端按自家默认策略走)
    delete configToSave.context_window
  }

  emit('save', configToSave)
}

const handleCancel = () => {
  emit('cancel')
}

// ═══════════════════════════════════════════════════════════════════
// G-供应商目录: key 即用 + 模型列表实时拉取 + 上下文窗口自动匹配
// 
// ═══════════════════════════════════════════════════════════════════

// UI provider → 后端目录 id (openai/gpt4v 复用 openai_compatible 协议)
const CATALOG_PROVIDER_MAP: Record<string, { catalog: string; base: string }> = {
  openai: { catalog: 'openai_compatible', base: 'https://api.openai.com/v1' },
  opencode: { catalog: 'opencode', base: 'https://opencode.ai/zen/go/v1' },
  deepseek: { catalog: 'deepseek', base: 'https://api.deepseek.com/v1' },
  openrouter: { catalog: 'openrouter', base: 'https://openrouter.ai/api/v1' },
  moonshot: { catalog: 'moonshot', base: 'https://api.moonshot.cn/v1' },
  siliconflow: { catalog: 'siliconflow', base: 'https://api.siliconflow.cn/v1' },
  groq: { catalog: 'groq', base: 'https://api.groq.com/openai/v1' },
  anthropic: { catalog: 'anthropic', base: 'https://api.anthropic.com/v1' },
  ollama: { catalog: 'ollama', base: 'http://localhost:11434' },
  // ── VLM 侧（视觉/多模态）：只列后端目录已有协议的供应商 ──
  gpt4v: { catalog: 'openai_compatible', base: 'https://api.openai.com/v1' },
  claude: { catalog: 'anthropic', base: 'https://api.anthropic.com/v1' },
}

const fetchedModels = ref<Array<{ id: string; context_window: number | null }>>([])
const fetchingModels = ref(false)
const fetchError = ref('')

const canFetchModels = computed(() => {
  const p = localConfig.value.provider
  return !!(p && CATALOG_PROVIDER_MAP[p])
})

async function fetchModels() {
  const p = localConfig.value.provider
  const mapping = p ? CATALOG_PROVIDER_MAP[p] : undefined
  if (!mapping || fetchingModels.value) return

  // 用户改了 Base URL (三方代理) → 尊重用户输入; 否则用目录官方地址
  const officialDefault = PROVIDER_DEFAULTS[p as string]?.api_base
  const userBase = localConfig.value.api_base?.trim()
  const baseUrl = userBase && userBase !== officialDefault ? userBase : mapping.base

  fetchingModels.value = true
  fetchError.value = ''
  try {
    // 后端返回 {"message": "success", "data": {provider, models}} —— request() 原样返回 JSON,
    // 不解包 data (utils/request.ts), 故此处显式取 data.models, 兼容裸 models。
    const res = await post<{
      message?: string
      error?: string
      models?: Array<{ id: string; context_window: number | null }>
      data?: { provider?: string; models?: Array<{ id: string; context_window: number | null }> }
    }>(
      '/api/settings/llm/models',
      {
        provider: mapping.catalog,
        api_key: localConfig.value.api_key || '',
        base_url: baseUrl,
        config_id: props.config?.id ?? null,
      },
    )
    if (res.message === 'error') throw new Error(res.error || '拉取失败')
    fetchedModels.value = res.data?.models ?? res.models ?? []
    if (fetchedModels.value.length === 0) fetchError.value = '供应商返回了空模型列表'
  } catch (e) {
    fetchError.value = e instanceof Error ? e.message : String(e)
    fetchedModels.value = []
  } finally {
    fetchingModels.value = false
  }
}

// 切换 provider 时清空已拉取列表 (不同供应商模型不通用)
watch(() => localConfig.value.provider, () => {
  fetchedModels.value = []
  fetchError.value = ''
})
</script>

<style scoped>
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

.tertiary-text {
  color: var(--color-text-tertiary);
}

.quaternary-text {
  color: var(--color-text-quaternary);
}

.text-primary {
  color: var(--color-text-primary);
}

.fetch-models-btn {
  color: var(--color-primary-400);
  border-color: var(--color-border-primary);
  background: transparent;
}
.fetch-models-btn:hover:not(:disabled) {
  background: color-mix(in srgb, var(--color-primary-500) 12%, transparent);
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
.toggle-switch:focus-within {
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
.btn-save:hover {
  background: var(--color-primary-400);
}

.toggle-vis-btn {
  color: var(--color-text-tertiary);
  background: none;
  border: none;
}
.toggle-vis-btn:hover {
  color: var(--color-text-primary);
}

.helper-trigger {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 18px;
  height: 18px;
  border-radius: 50%;
  background: var(--color-primary-500);
  color: #000;
  font-size: 11px;
  font-weight: 700;
  cursor: pointer;
  user-select: none;
  transition: background 0.2s;
  line-height: 1;
}
.helper-trigger:hover {
  background: var(--color-primary-400);
}

.helper-box {
  background: var(--color-bg-tertiary);
  border: 1px solid var(--color-border-primary);
}

.helper-pre {
  background: var(--color-bg-secondary);
  color: var(--color-text-primary);
  padding: 8px 10px;
  border-radius: 4px;
  overflow-x: auto;
  font-size: 11px;
  line-height: 1.5;
  white-space: pre-wrap;
  word-break: break-all;
}
.helper-pre code {
  background: transparent;
  padding: 0;
}

/* API Key 输入 — 禁止选中/复制 */
.api-key-input {
  user-select: none;
  -webkit-user-select: none;
}
.api-key-input::selection {
  background: transparent;
}
</style>
