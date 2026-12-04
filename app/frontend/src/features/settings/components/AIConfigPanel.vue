<!-- features/settings/components/AIConfigPanel.vue -->
<template>
  <div class="ai-config-panel space-y-6">
    <div>
      <label class="block text-sm font-bold text-cyan-400 mb-2">AI 提供商</label>
      <select
        v-model="localConfig.provider"
        class="w-full px-4 py-2 bg-gray-800 border border-gray-700 rounded-lg text-white focus:outline-hidden focus:border-cyan-500 transition-colors"
      >
        <option value="openai">OpenAI</option>
        <option value="anthropic">Anthropic</option>
        <option value="deepseek">DeepSeek 官方</option>
        <option value="ollama">Ollama (本地)</option>
        <option value="custom">自定义三方代理</option>
      </select>
    </div>

    <div v-if="localConfig.provider === 'custom'">
      <label class="block text-sm font-bold text-cyan-400 mb-2">提供商名称</label>
      <input
        v-model="localConfig.provider_name"
        type="text"
        placeholder="例如: DeepSeek, 硅基流动, 阿里云..."
        class="w-full px-4 py-2 bg-gray-800 border border-gray-700 rounded-lg text-white placeholder-gray-500 focus:outline-hidden focus:border-cyan-500 transition-colors"
      />
      <p class="text-xs text-gray-500 mt-1">为你的三方代理商起个名字，方便识别</p>
    </div>

    <div v-if="localConfig.provider !== 'ollama'">
      <label class="block text-sm font-bold text-cyan-400 mb-2">API Key</label>
      <div class="relative">
        <input
          v-model="localConfig.api_key"
          :type="showApiKey ? 'text' : 'password'"
          placeholder="sk-*********************"
          class="w-full px-4 py-2 pr-12 bg-gray-800 border border-gray-700 rounded-lg text-white placeholder-gray-500 focus:outline-hidden focus:border-cyan-500 transition-colors"
        />
        <button
          @click="showApiKey = !showApiKey"
          class="absolute right-3 top-1/2 -translate-y-1/2 text-gray-400 hover:text-white transition-colors"
          type="button"
        >
          {{ showApiKey ? '👁️' : '👁️‍🗨️' }}
        </button>
      </div>
    </div>

    <div v-if="localConfig.provider === 'custom'">
      <label class="block text-sm font-bold text-cyan-400 mb-2">API Base URL</label>
      <input
        v-model="localConfig.api_base"
        type="text"
        placeholder="https://api.example.com/v1"
        class="w-full px-4 py-2 bg-gray-800 border border-gray-700 rounded-lg text-white placeholder-gray-500 focus:outline-hidden focus:border-cyan-500 transition-colors"
      />
      <p class="text-xs text-gray-500 mt-1">填写代理商提供的 API 端点地址</p>
    </div>

    <div>
      <label class="block text-sm font-bold text-cyan-400 mb-2">模型</label>
      <select
        v-if="localConfig.provider !== 'custom'"
        v-model="localConfig.model"
        class="w-full px-4 py-2 bg-gray-800 border border-gray-700 rounded-lg text-white focus:outline-hidden focus:border-cyan-500 transition-colors"
      >
        <option v-if="localConfig.provider === 'openai'" value="gpt-4">GPT-4</option>
        <option v-if="localConfig.provider === 'openai'" value="gpt-3.5-turbo">GPT-3.5 Turbo</option>
        <option v-if="localConfig.provider === 'anthropic'" value="claude-3-opus">Claude 3 Opus</option>
        <option v-if="localConfig.provider === 'anthropic'" value="claude-3-sonnet">Claude 3 Sonnet</option>
        <option v-if="localConfig.provider === 'deepseek'" value="deepseek-chat">DeepSeek Chat (V3)</option>
        <option v-if="localConfig.provider === 'deepseek'" value="deepseek-reasoner">DeepSeek Reasoner (R1)</option>
      </select>
      <input
        v-else
        v-model="localConfig.custom_model_name"
        type="text"
        placeholder="例如: gpt-4, claude-3-opus, deepseek-chat..."
        class="w-full px-4 py-2 bg-gray-800 border border-gray-700 rounded-lg text-white placeholder-gray-500 focus:outline-hidden focus:border-cyan-500 transition-colors"
      />
      <p v-if="localConfig.provider === 'custom'" class="text-xs text-gray-500 mt-1">填写代理商支持的模型名称</p>
    </div>

    <div class="flex items-center justify-between p-4 bg-gray-800/50 rounded-lg border border-gray-700">
      <div>
        <div class="text-sm font-bold text-white">启用 AI 功能</div>
        <div class="text-xs text-gray-400 mt-1">开启后可使用 Copilot 等 AI 辅助功能</div>
      </div>
      <label class="relative inline-flex items-center cursor-pointer">
        <input
          v-model="localConfig.enabled"
          type="checkbox"
          class="sr-only peer"
        />
        <div class="w-11 h-6 bg-gray-700 peer-focus:outline-hidden peer-focus:ring-2 peer-focus:ring-cyan-500 rounded-full peer peer-checked:after:translate-x-full peer-checked:after:border-white after:content-[''] after:absolute after:top-[2px] after:left-[2px] after:bg-white after:border-gray-300 after:border after:rounded-full after:h-5 after:w-5 after:transition-all peer-checked:bg-cyan-500"></div>
      </label>
    </div>

    <div class="flex gap-3 pt-4 border-t border-gray-700">
      <button
        @click="handleTest"
        :disabled="testing"
        class="flex-1 px-4 py-3 bg-gray-800 hover:bg-gray-700 disabled:bg-gray-800 disabled:text-gray-600 text-cyan-400 font-bold rounded-lg transition-colors border border-gray-700"
      >
        {{ testing ? '测试中...' : '🔍 测试连接' }}
      </button>
      <button
        @click="handleSave"
        :disabled="saving"
        class="flex-1 px-4 py-3 bg-cyan-500 hover:bg-cyan-600 disabled:bg-gray-700 disabled:text-gray-600 text-black font-bold rounded-lg transition-colors"
      >
        {{ saving ? '保存中...' : '💾 保存配置' }}
      </button>
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref, watch } from 'vue'
import type { AIConfig } from '../types'

const props = defineProps<{
  config: AIConfig
  saving: boolean
}>()

const emit = defineEmits<{
  'save': []
  'test': []
}>()

const localConfig = ref<AIConfig>({ ...props.config })
const showApiKey = ref(false)
const testing = ref(false)

watch(() => props.config, (newConfig) => {
  localConfig.value = { ...newConfig }
  // 如果是自定义模式，将 model 同步到 custom_model_name 用于显示
  if (newConfig.provider === 'custom' && newConfig.model && !newConfig.custom_model_name) {
    localConfig.value.custom_model_name = newConfig.model
  }
}, { deep: true, immediate: true })

const handleTest = async () => {
  testing.value = true
  // 同步本地修改到父组件用于测试
  Object.assign(props.config, localConfig.value)
  // 如果是自定义模式，将 custom_model_name 同步到 model 字段
  if (localConfig.value.provider === 'custom' && localConfig.value.custom_model_name) {
    props.config.model = localConfig.value.custom_model_name
  }
  emit('test')
  setTimeout(() => {
    testing.value = false
  }, 2000)
}

const handleSave = () => {
  // 同步本地修改到父组件
  Object.assign(props.config, localConfig.value)
  // 如果是自定义模式，将 custom_model_name 同步到 model 字段
  if (localConfig.value.provider === 'custom' && localConfig.value.custom_model_name) {
    props.config.model = localConfig.value.custom_model_name
  }
  emit('save')
}
</script>
