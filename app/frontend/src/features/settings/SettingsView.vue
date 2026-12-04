<script setup lang="ts">
import { computed, onActivated, onMounted, ref, type Component } from 'vue'
defineOptions({ name: 'SettingsView' })
import {
  Bot, Eye, Monitor, Palette, Settings, Wrench
} from 'lucide-vue-next'
import { AIConfigList, AIConfigForm, ProbeConfigPanel, ProbeConfigForm, OtherSettingsPanel } from './components'
import { useSettings } from './composables'
import { useNotify } from '@/composables/useNotify'
import { useRouter } from 'vue-router'
import type { AIConfig, ProbeConfig } from './types'

import type { SettingsTab } from './types'

const tabs: { id: SettingsTab; label: string; icon: Component }[] = [
  { id: 'llm', label: 'LLM 配置', icon: Bot },
  { id: 'vlm', label: 'VLM 配置', icon: Eye },
  { id: 'drawing', label: '绘图设置', icon: Palette },
  { id: 'probes', label: '实例管理', icon: Monitor },
  { id: 'other', label: '其他设置', icon: Wrench },
]

const notify = useNotify()
const router = useRouter()

const {
  activeTab,
  saving,
  aiConfig,
  aiConfigs,
  vlmConfigs,
  editingConfig,
  showConfigForm,
  configFormKey,
  probeConfigs,
  discovering,
  setActiveTab,
  loadAIConfig,
  loadAIConfigs,
  saveAIConfig,
  saveAIConfigItem,
  deleteAIConfig,
  setDefaultAIConfig,
  loadVLMConfigs,
  saveVLMConfigItem,
  deleteVLMConfig,
  setDefaultVLMConfig,
  openConfigForm,
  closeConfigForm,
  testAIConnection,
  loadProbeConfigs,
  saveProbeConfig,
  deleteProbeConfig,
  setDefaultProbeConfig,
  discoverProbes
} = useSettings()

// 本地模型（llama/ollama）作为实例展示 — 来自 LLM 端点（含本地模型）
const localModels = computed(() =>
  aiConfigs.value.filter(c => c.provider === 'llama' || c.provider === 'ollama')
)

const editingProbeConfig = ref<ProbeConfig | undefined>(undefined)
const showProbeConfigForm = ref(false)
const probeFormKey = ref(0)

const openProbeConfigForm = (config?: ProbeConfig) => {
  editingProbeConfig.value = config ? { ...config } : undefined
  probeFormKey.value++
  showProbeConfigForm.value = true
}

const closeProbeConfigForm = () => {
  editingProbeConfig.value = undefined
  showProbeConfigForm.value = false
}

// -- AI Config handlers (根据 activeTab 路由到 LLM 或 VLM API) --
const handleAddLLMConfig = () => { openConfigForm() }
const handleAddVLMConfig = () => { openConfigForm({ provider: 'gpt4v' }) }
const handleEditAIConfig = (config: AIConfig) => { openConfigForm(config) }

const handleSaveAIConfig = async (config: AIConfig) => {
  const isVLM = activeTab.value === 'vlm'
  const result = isVLM ? await saveVLMConfigItem(config) : await saveAIConfigItem(config)
  if (result.success) {
    notify.success(result.message)
    closeConfigForm()
  } else {
    notify.error(result.message)
  }
}

const handleDeleteAIConfig = async (id: number | string, isVLM = false) => {
  const ok = await notify.confirmDelete()
  if (!ok) return
  const result = isVLM ? await deleteVLMConfig(id) : await deleteAIConfig(id)
  if (result.success) notify.success(result.message)
  else notify.error(result.message)
}

const handleTestAIConfig = async (config: AIConfig, isVLM = false) => {
  try {
    aiConfig.value = { ...config }
    const result = await testAIConnection(isVLM ? 'vlm' : 'llm')
    if (result.success) notify.success(result.message)
    else notify.error(result.message)
  } catch (e) {
    notify.error('测试异常: ' + (e instanceof Error ? e.message : String(e)))
  }
}

const handleSetDefaultAIConfig = async (id: number | string, isVLM = false) => {
  const result = isVLM ? await setDefaultVLMConfig(id) : await setDefaultAIConfig(id)
  if (result.success) notify.success(result.message)
  else notify.error(result.message)
}

// -- Probe handlers --
const handleAddProbe = () => { openProbeConfigForm() }
const handleEditProbe = (probe: ProbeConfig) => { openProbeConfigForm(probe) }

const handleSaveProbeConfig = async (config: ProbeConfig) => {
  const result = await saveProbeConfig(config)
  if (result.success) {
    notify.success(result.message)
    closeProbeConfigForm()
  } else {
    notify.error(result.message)
  }
}

const handleDeleteProbe = async (id: number | string) => {
  const ok = await notify.confirmDelete()
  if (!ok) return
  const result = await deleteProbeConfig(id)
  if (result.success) notify.success(result.message)
  else notify.error(result.message)
}

const handleSetDefaultProbe = async (id: number | string) => {
  const result = await setDefaultProbeConfig(id)
  if (result.success) notify.success(result.message)
  else notify.error(result.message)
}

const handleRefreshProbes = async () => { await loadProbeConfigs() }

onMounted(() => {
  loadAIConfig()
  loadAIConfigs()
  loadVLMConfigs()
  loadProbeConfigs()
})

// keep-alive 缓存返回时刷新数据
onActivated(() => {
  loadAIConfig()
  loadAIConfigs()
  loadVLMConfigs()
  loadProbeConfigs()
})
</script>

<template>
  <div class="settings-view">
    <!-- Tab 切换 -->
    <div class="tabs-container px-8 pt-3">
      <button
        v-for="tab in tabs"
        :key="tab.id"
        @click="setActiveTab(tab.id)"
        :class="['tab-button', { active: activeTab === tab.id }]"
      >
        <component :is="tab.icon" :size="18" class="tab-icon" />
        <span class="tab-label">{{ tab.label }}</span>
      </button>
    </div>

    <!-- 主内容区 -->
    <div class="px-8 pt-4 pb-6">
    <div class="content-container">
      <AIConfigList
        v-if="activeTab === 'llm' && !showConfigForm"
        mode="llm"
        :configs="aiConfigs"
        @add="handleAddLLMConfig"
        @edit="handleEditAIConfig"
        @delete="handleDeleteAIConfig"
        @test="handleTestAIConfig"
        @setDefault="handleSetDefaultAIConfig"
      />

      <AIConfigList
        v-if="activeTab === 'vlm' && !showConfigForm"
        mode="vlm"
        :configs="vlmConfigs"
        @add="handleAddVLMConfig"
        @edit="handleEditAIConfig"
        @delete="(id: number|string) => handleDeleteAIConfig(id, true)"
        @test="(config: AIConfig) => handleTestAIConfig(config, true)"
        @setDefault="(id: number|string) => handleSetDefaultAIConfig(id, true)"
      />

      <AIConfigForm
        v-if="(activeTab === 'llm' || activeTab === 'vlm') && showConfigForm"
        :key="configFormKey"
        :config="editingConfig"
        :mode="activeTab === 'vlm' ? 'vlm' : 'llm'"
        @save="handleSaveAIConfig"
        @cancel="closeConfigForm"
      />

      <ProbeConfigPanel
        v-if="activeTab === 'probes' && !showProbeConfigForm"
        :probes="probeConfigs"
        :local-models="localModels"
        @add="handleAddProbe"
        @edit="handleEditProbe"
        @delete="handleDeleteProbe"
        @set-default="handleSetDefaultProbe"
        @refresh="handleRefreshProbes"
        @edit-local="(c) => { setActiveTab('llm'); openConfigForm(c) }"
        @delete-local="handleDeleteAIConfig"
        @test-local="handleTestAIConfig"
        @set-default-local="handleSetDefaultAIConfig"
      />

      <ProbeConfigForm
        v-if="activeTab === 'probes' && showProbeConfigForm"
        :key="probeFormKey"
        :config="editingProbeConfig"
        @save="handleSaveProbeConfig"
        @cancel="closeProbeConfigForm"
      />

      <OtherSettingsPanel
        v-if="activeTab === 'other'"
      />

      <div v-if="activeTab === 'drawing'" class="migration-hint">
        <div class="migration-icon"><Palette :size="22" /></div>
        <h3>绘图 API 已迁至资源管理</h3>
        <p>云端平台 Key、默认模型与额度探测统一收口到「资源管理 · 云端资源」，避免设置页和资源台出现两份配置。</p>
        <button class="migration-action" @click="router.push('/assets?tab=cloud')">
          前往云端资源
        </button>
      </div>
    </div>
    </div>
  </div>
</template>

<style scoped>
/* === Page layout === */
.settings-view {
  min-height: 100%;
  background: var(--color-bg-primary);
  background-image:
    radial-gradient(circle at 10% 20%, color-mix(in srgb, var(--color-primary-500) 10%, transparent) 0%, transparent 50%),
    radial-gradient(circle at 90% 80%, color-mix(in srgb, var(--color-secondary-500) 10%, transparent) 0%, transparent 50%);
}

/* 注：页头已收敛到 PageHeader；文字色工具类走 style.css 全局 */

.tabs-container {
  display: flex;
  gap: var(--spacing-2);
  background: var(--color-bg-secondary);
  border: 1px solid var(--color-border-primary);
  border-radius: var(--radius-lg);
  padding: var(--spacing-2);
  margin-bottom: 0;
  overflow-x: auto;
}

.tab-button {
  flex: 1;
  min-width: 120px;
  padding: var(--spacing-3) var(--spacing-4);
  border-radius: var(--radius-md);
  font-weight: var(--font-weight-semibold);
  font-size: var(--font-size-sm);
  transition: all var(--transition-fast);
  cursor: pointer;
  display: flex;
  align-items: center;
  justify-content: center;
  gap: var(--spacing-2);
  background: transparent;
  color: var(--color-text-tertiary);
  border: 1px solid transparent;
}

.tab-button:hover {
  color: var(--color-text-primary);
  background: color-mix(in srgb, var(--color-primary-500) 5%, transparent);
  border-color: color-mix(in srgb, var(--color-primary-500) 20%, transparent);
}

.tab-button.active {
  background: var(--color-primary-500);
  color: var(--color-text-inverse);
  border-color: var(--color-primary-500);
  box-shadow: var(--shadow-glow-primary);
  transform: translateY(-1px);
}

.tab-icon {
  flex-shrink: 0;
}

.tab-label {
  font-weight: var(--font-weight-semibold);
  letter-spacing: var(--letter-spacing-normal);
}

.content-container {
  background: var(--color-bg-secondary);
  border: 1px solid var(--color-border-primary);
  border-radius: var(--radius-lg);
  padding: var(--spacing-6);
  min-height: 500px;
  box-shadow: var(--shadow-md);
}

.migration-hint {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 10px;
  min-height: 420px;
  text-align: center;
  color: var(--color-text-tertiary);
}

.migration-icon {
  display: grid;
  place-items: center;
  width: 48px;
  height: 48px;
  border-radius: 14px;
  color: var(--color-primary-500);
  background: var(--color-bg-tertiary);
  border: 1px solid var(--color-border-primary);
}

.migration-hint h3 {
  margin: 0;
  font-size: 17px;
  color: var(--color-text-primary);
}

.migration-hint p {
  max-width: 520px;
  margin: 0;
  font-size: 12px;
  line-height: 1.7;
}

.migration-action {
  margin-top: 4px;
  padding: 9px 18px;
  border: 1px solid var(--color-primary-500);
  border-radius: 9px;
  background: var(--color-primary-500);
  color: var(--color-text-inverse);
  font-size: 12px;
  font-weight: 700;
  cursor: pointer;
}

@media (max-width: 768px) {
  .settings-view :deep(.px-8) {
    padding-left: 12px;
    padding-right: 12px;
  }

  .settings-view :deep(.px-8.pt-3) {
    padding-top: 8px;
  }

  .tabs-container {
    flex-wrap: nowrap;
    overflow-x: auto;
    gap: 4px;
    padding: 4px;
  }

  .tab-button {
    flex: 0 0 auto;
    min-width: 58px;
    padding: 8px;
  }

  .tab-label {
    display: none;
  }

  .content-container {
    padding: 12px;
    min-height: 0;
  }
}
</style>
