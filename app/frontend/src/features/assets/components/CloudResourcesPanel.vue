<!-- features/assets/components/CloudResourcesPanel.vue -->
<template>
  <div class="cloud-resources">
    <div class="summary-grid">
      <div class="summary-card">
        <div class="summary-icon"><Cloud :size="18" /></div>
        <div>
          <span class="summary-label">已配置平台</span>
          <strong class="summary-value">{{ configs.length }}</strong>
          <span class="summary-sub">{{ activeCount }} 个启用</span>
        </div>
      </div>
      <div class="summary-card">
        <div class="summary-icon"><KeyRound :size="18" /></div>
        <div>
          <span class="summary-label">已配置 Key</span>
          <strong class="summary-value">{{ keyConfiguredCount }}</strong>
          <span class="summary-sub">密钥只存后端</span>
        </div>
      </div>
      <div class="summary-card">
        <div class="summary-icon"><Wallet :size="18" /></div>
        <div>
          <span class="summary-label">本次已探测</span>
          <strong class="summary-value">{{ probedCount }}</strong>
          <span class="summary-sub">只读，不触发扣费</span>
        </div>
      </div>
    </div>

    <div class="cloud-head">
      <div>
        <h3 class="cloud-title">云端 API 与额度</h3>
        <p class="cloud-desc">管理各平台 API Key、默认模型与额度状态。探测只读取订阅/计费信息，不发任何生成请求。</p>
      </div>
      <button class="primary-btn" @click="openCreate">
        <Plus :size="15" />
        添加平台
      </button>
    </div>

    <div v-if="loading" class="state-line">加载云端配置…</div>
    <div v-else-if="error" class="state-error">
      <AlertCircle :size="14" />
      {{ error }}
    </div>
    <div v-else-if="configs.length === 0" class="empty-state">
      <Cloud :size="30" />
      <h4>还没有云端平台</h4>
      <p>添加 GPT Image、Flux、NovelAI 或 Tsubaki，资源台会统一记录 Key 与额度状态。</p>
      <button class="primary-btn" @click="openCreate">添加第一个平台</button>
    </div>

    <div v-else class="cloud-grid">
      <article
        v-for="config in configs"
        :key="config.id"
        class="cloud-card"
        :class="{ 'is-active': config.enabled }"
      >
        <header class="card-head">
          <div class="provider-mark" :class="providerTone(config.provider)">
            {{ providerShort(config.provider) }}
          </div>
          <div class="card-title-wrap">
            <h4 class="card-title">{{ config.name }}</h4>
            <p class="card-subtitle">{{ providerLabel(config.provider) }} · {{ config.model || '未设置默认模型' }}</p>
          </div>
          <span v-if="config.enabled" class="active-badge">启用中</span>
        </header>

        <dl class="meta-list">
          <div>
            <dt>API Base</dt>
            <dd :title="config.api_base">{{ config.api_base || '未设置' }}</dd>
          </div>
          <div>
            <dt>API Key</dt>
            <dd>
              <span :class="hasKey(config) ? 'key-set' : 'key-missing'">
                {{ hasKey(config) ? '已配置' : '未配置' }}
              </span>
            </dd>
          </div>
        </dl>

        <section class="quota-block" :class="quotaTone(config)">
          <div class="quota-head">
            <span class="quota-label">额度</span>
            <button
              class="probe-btn"
              :disabled="testingId === config.id || !hasKey(config)"
              @click="testConfig(config)"
            >
              <RefreshCw :size="13" :class="{ spinning: testingId === config.id }" />
              {{ testingId === config.id ? '探测中…' : '刷新额度' }}
            </button>
          </div>

          <template v-if="probeState(config.id)?.result">
            <div v-if="quotaOf(config)?.kind === 'billing'" class="quota-billing">
              <div class="quota-main">
                <strong>{{ formatUsd(quotaOf(config)?.total_available_usd) }}</strong>
                <span>可用</span>
              </div>
              <p class="quota-note">
                已用 {{ formatUsd(quotaOf(config)?.total_used_usd) }} / 总额
                {{ formatUsd(quotaOf(config)?.total_granted_usd) }}
              </p>
              <div v-if="grantedUsd(config) > 0" class="quota-progress">
                <div :style="{ width: usedPercent(config) + '%' }"></div>
              </div>
            </div>

            <div v-else-if="quotaOf(config)?.kind === 'subscription'" class="quota-subscription">
              <div class="quota-main">
                <strong>{{ quotaOf(config)?.tier || '订阅中' }}</strong>
                <span>{{ quotaOf(config)?.active ? '有效' : '未确认' }}</span>
              </div>
              <p class="quota-note">
                训练点数 {{ quotaOf(config)?.training_steps_left ?? '—' }}
              </p>
            </div>

            <p v-else class="quota-note">
              {{ quotaOf(config)?.note || '该平台未提供余额查询接口' }}
            </p>

            <p class="probe-time">
              上次探测 {{ formatTime(probeState(config.id)?.checkedAt) }}
              <span v-if="probeState(config.id)?.result?.available_models">
                · 可用模型 {{ probeState(config.id)?.result?.available_models }}
              </span>
            </p>
          </template>

          <template v-else-if="probeState(config.id)?.error">
            <p class="probe-error">
              <AlertCircle :size="13" />
              {{ probeState(config.id)?.error }}
            </p>
          </template>

          <template v-else>
            <p class="quota-note">尚未探测。刷新额度只做只读请求，不产生费用。</p>
          </template>
        </section>

        <footer class="card-actions">
          <button class="mini-btn" @click="openEdit(config)">
            <Pencil :size="13" />
            编辑
          </button>
          <button class="mini-btn" :disabled="!hasKey(config)" @click="testConfig(config)">
            <CheckCircle2 :size="13" />
            测试连接
          </button>
          <button v-if="!config.enabled" class="mini-btn primary" @click="activate(config)">
            <Power :size="13" />
            启用
          </button>
          <button class="mini-btn danger" @click="remove(config)">
            <Trash2 :size="13" />
            删除
          </button>
        </footer>
      </article>
    </div>

    <div v-if="showForm" class="modal-mask" @click.self="closeForm">
      <div class="modal-card">
        <div class="modal-head">
          <div>
            <h3>{{ editingId ? '编辑云端平台' : '添加云端平台' }}</h3>
            <p>Key 只保存在后端，列表接口只返回是否已配置。</p>
          </div>
          <button class="icon-btn" @click="closeForm"><X :size="16" /></button>
        </div>

        <div class="form-grid">
          <label class="form-field">
            <span>名称</span>
            <input v-model="form.name" placeholder="例如 NovelAI 主号" />
          </label>
          <label class="form-field">
            <span>提供商</span>
            <select v-model="form.provider" @change="onProviderChange">
              <option v-for="provider in PROVIDERS" :key="provider.value" :value="provider.value">
                {{ provider.label }}
              </option>
            </select>
          </label>
          <label class="form-field form-field-full">
            <span>API Base</span>
            <input v-model="form.api_base" :placeholder="providerHint" />
          </label>
          <label class="form-field form-field-full">
            <span>API Key <em v-if="editingId">留空则不修改</em></span>
            <input v-model="form.api_key" type="password" placeholder="粘贴平台 API Key" autocomplete="new-password" />
          </label>
          <label class="form-field form-field-full">
            <span>默认模型</span>
            <input v-model="form.model" placeholder="例如 gpt-image-2 / nai-diffusion-4-5-full" />
          </label>
        </div>

        <p class="form-hint">{{ providerDescription }}</p>

        <div class="form-actions">
          <button class="mini-btn" @click="closeForm">取消</button>
          <button class="primary-btn" :disabled="saving" @click="saveForm">
            {{ saving ? '保存中…' : '保存' }}
          </button>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed, onActivated, onMounted, reactive, ref } from 'vue'
import {
  AlertCircle, CheckCircle2, Cloud, KeyRound, Pencil, Plus, Power,
  RefreshCw, Trash2, Wallet, X
} from 'lucide-vue-next'
import { useNotify } from '@/composables/useNotify'
import {
  activateCloudConfig,
  createCloudConfig,
  deleteCloudConfig,
  listCloudConfigs,
  testCloudConfig,
  updateCloudConfig,
  type CloudConfig,
  type CloudConfigPayload,
  type CloudProvider,
  type CloudTestResult
} from '@/core/api/cloudResources'

defineOptions({ name: 'CloudResourcesPanel' })

interface ProviderPreset {
  value: CloudProvider
  label: string
  short: string
  apiBase: string
  model: string
  description: string
}

interface ProbeState {
  result?: CloudTestResult
  error?: string
  checkedAt?: string
}

const emit = defineEmits<{
  (event: 'stats-update', stats: { total: number; active: number; keyConfigured: number }): void
}>()

const PROVIDERS: ProviderPreset[] = [
  {
    value: 'gpt_image',
    label: 'GPT Image / VectorEngine',
    short: 'GPT',
    apiBase: 'https://api.vectorengine.ai',
    model: 'gpt-image-2',
    description: 'OpenAI 兼容图像接口。额度探测会尝试读取 billing/credit grants，失败则标记为不可查。',
  },
  {
    value: 'flux',
    label: 'Flux / Replicate',
    short: 'FLX',
    apiBase: '',
    model: 'black-forest-labs/flux-kontext-dev',
    description: 'Replicate 预测接口。请填写你的 Replicate 代理 Base；额度通常由平台控制台查看。',
  },
  {
    value: 'novelai',
    label: 'NovelAI',
    short: 'NAI',
    apiBase: 'https://image.novelai.net',
    model: 'nai-diffusion-4-5-full',
    description: '二次元订阅制。测试连接只读 /user/subscription，不触发任何生成或 Anlas 扣费。',
  },
  {
    value: 'tsubaki',
    label: 'Tsubaki',
    short: 'TSU',
    apiBase: '',
    model: '',
    description: '专属 API 尚待实测。当前只保存配置，额度状态标记为未知。',
  },
]

const notify = useNotify()

const configs = ref<CloudConfig[]>([])
const loading = ref(false)
const error = ref('')
const saving = ref(false)
const testingId = ref<number | null>(null)
const probeStates = reactive<Record<number, ProbeState>>({})

const showForm = ref(false)
const editingId = ref<number | null>(null)
const form = ref<CloudConfigPayload>(emptyForm())

const activeCount = computed(() => configs.value.filter((config) => config.enabled).length)
const keyConfiguredCount = computed(() => configs.value.filter(hasKey).length)
const probedCount = computed(() => Object.values(probeStates).filter((state) => state.result).length)

const currentProvider = computed(() => PROVIDERS.find((provider) => provider.value === form.value.provider))
const providerHint = computed(() => currentProvider.value?.apiBase || '填写该平台的 API Base')
const providerDescription = computed(() => currentProvider.value?.description || '')

function emptyForm(): CloudConfigPayload {
  const first = PROVIDERS[0]
  return {
    name: '',
    provider: first.value,
    api_key: '',
    api_base: first.apiBase,
    model: first.model,
  }
}

function hasKey(config: CloudConfig): boolean {
  return Boolean(config.api_key_set || config.api_key)
}

function providerPreset(provider: string): ProviderPreset {
  return PROVIDERS.find((item) => item.value === provider) || {
    value: 'gpt_image',
    label: provider || '未知平台',
    short: 'API',
    apiBase: '',
    model: '',
    description: '',
  }
}

function providerLabel(provider: string): string {
  return providerPreset(provider).label
}

function providerShort(provider: string): string {
  return providerPreset(provider).short
}

function providerTone(provider: string): string {
  return `tone-${providerPreset(provider).value}`
}

function probeState(id: number): ProbeState | undefined {
  return probeStates[id]
}

function quotaOf(config: CloudConfig) {
  return probeStates[config.id]?.result?.quota
}

function quotaTone(config: CloudConfig): string {
  const quota = quotaOf(config)
  if (!quota) return 'quota-idle'
  return `quota-${quota.kind}`
}

function formatUsd(value: number | null | undefined): string {
  if (typeof value !== 'number' || !Number.isFinite(value)) return '—'
  return `$${value.toFixed(2)}`
}

function grantedUsd(config: CloudConfig): number {
  const value = quotaOf(config)?.total_granted_usd
  return typeof value === 'number' && value > 0 ? value : 0
}

function usedPercent(config: CloudConfig): number {
  const used = quotaOf(config)?.total_used_usd
  const granted = grantedUsd(config)
  if (typeof used !== 'number' || granted <= 0) return 0
  return Math.min(100, Math.max(0, (used / granted) * 100))
}

function formatTime(iso?: string): string {
  if (!iso) return '—'
  return new Date(iso).toLocaleTimeString('zh-CN', { hour12: false })
}

async function loadConfigs(): Promise<void> {
  loading.value = true
  error.value = ''
  try {
    configs.value = await listCloudConfigs()
    emit('stats-update', {
      total: configs.value.length,
      active: activeCount.value,
      keyConfigured: keyConfiguredCount.value,
    })
  } catch (err) {
    error.value = errorMessage(err, '加载云端配置失败')
  } finally {
    loading.value = false
  }
}

function openCreate(): void {
  editingId.value = null
  form.value = emptyForm()
  showForm.value = true
}

function openEdit(config: CloudConfig): void {
  editingId.value = config.id
  form.value = {
    name: config.name,
    provider: config.provider,
    api_key: '',
    api_base: config.api_base || '',
    model: config.model || '',
  }
  showForm.value = true
}

function closeForm(): void {
  showForm.value = false
  editingId.value = null
  saving.value = false
}

function onProviderChange(): void {
  const preset = currentProvider.value
  if (!preset) return
  if (!editingId.value) {
    form.value.api_base = preset.apiBase
    form.value.model = preset.model
  } else {
    if (!form.value.api_base) form.value.api_base = preset.apiBase
    if (!form.value.model) form.value.model = preset.model
  }
}

async function saveForm(): Promise<void> {
  if (!form.value.name.trim()) {
    notify.warning('请填写平台名称')
    return
  }
  if (!editingId.value && !form.value.api_key?.trim()) {
    notify.warning('新平台需要填写 API Key')
    return
  }

  saving.value = true
  try {
    const payload: CloudConfigPayload = {
      name: form.value.name.trim(),
      provider: form.value.provider,
      api_base: form.value.api_base?.trim() || '',
      model: form.value.model?.trim() || '',
    }
    const key = form.value.api_key?.trim()
    if (key) payload.api_key = key

    if (editingId.value) {
      await updateCloudConfig(editingId.value, payload)
      notify.success('云端平台已更新')
    } else {
      await createCloudConfig(payload)
      notify.success('云端平台已添加')
    }
    closeForm()
    await loadConfigs()
  } catch (err) {
    notify.error(errorMessage(err, '保存云端平台失败'))
  } finally {
    saving.value = false
  }
}

async function testConfig(config: CloudConfig): Promise<void> {
  if (testingId.value !== null) return
  testingId.value = config.id
  try {
    const result = await testCloudConfig(config)
    probeStates[config.id] = {
      result,
      checkedAt: new Date().toISOString(),
    }
    if (result.status === 'saved') {
      notify.info(result.note || '配置已保存，待实测')
    } else if (result.quota?.kind === 'unavailable') {
      notify.success('连接正常；该平台未开放额度查询')
    } else {
      notify.success('连接正常，额度已刷新')
    }
  } catch (err) {
    probeStates[config.id] = {
      error: errorMessage(err, '测试连接失败'),
      checkedAt: new Date().toISOString(),
    }
    notify.error(errorMessage(err, '测试连接失败'))
  } finally {
    testingId.value = null
  }
}

async function activate(config: CloudConfig): Promise<void> {
  try {
    await activateCloudConfig(config.id)
    notify.success(`已启用「${config.name}」`)
    await loadConfigs()
  } catch (err) {
    notify.error(errorMessage(err, '启用失败'))
  }
}

async function remove(config: CloudConfig): Promise<void> {
  const confirmed = await notify.confirmDelete(config.name)
  if (!confirmed) return
  try {
    await deleteCloudConfig(config.id)
    delete probeStates[config.id]
    notify.success('云端平台已删除')
    await loadConfigs()
  } catch (err) {
    notify.error(errorMessage(err, '删除失败'))
  }
}

function errorMessage(err: unknown, fallback: string): string {
  return err instanceof Error && err.message ? err.message : fallback
}

onMounted(loadConfigs)
onActivated(loadConfigs)
</script>

<style scoped>
.cloud-resources {
  display: flex;
  flex-direction: column;
  gap: 20px;
}

.summary-grid {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 12px;
}

.summary-card {
  display: flex;
  gap: 12px;
  align-items: center;
  padding: 14px 16px;
  border: 1px solid var(--color-border-primary);
  border-radius: 12px;
  background: var(--color-bg-tertiary);
}

.summary-icon {
  width: 36px;
  height: 36px;
  border-radius: 10px;
  display: grid;
  place-items: center;
  color: var(--color-primary-500);
  background: var(--color-bg-secondary);
}

.summary-label,
.summary-sub {
  display: block;
  font-size: 11px;
  color: var(--color-text-tertiary);
}

.summary-value {
  display: block;
  margin: 2px 0;
  font-size: 22px;
  line-height: 1.1;
  color: var(--color-text-primary);
}

.cloud-head {
  display: flex;
  justify-content: space-between;
  gap: 16px;
  align-items: flex-end;
}

.cloud-title {
  margin: 0;
  font-size: 16px;
  font-weight: 700;
  color: var(--color-text-primary);
}

.cloud-desc {
  margin: 4px 0 0;
  max-width: 720px;
  font-size: 12px;
  line-height: 1.6;
  color: var(--color-text-tertiary);
}

.primary-btn,
.mini-btn,
.probe-btn,
.icon-btn {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  border-radius: 8px;
  border: 1px solid var(--color-border-primary);
  background: var(--color-bg-secondary);
  color: var(--color-text-primary);
  font-size: 12px;
  padding: 7px 11px;
  cursor: pointer;
  transition: border-color 0.15s ease, opacity 0.15s ease;
}

.primary-btn {
  background: var(--color-primary-500);
  border-color: var(--color-primary-500);
  color: var(--color-text-inverse);
  font-weight: 700;
  padding: 8px 14px;
}

.mini-btn.primary {
  background: var(--color-primary-500);
  border-color: var(--color-primary-500);
  color: var(--color-text-inverse);
}

.mini-btn.danger {
  color: #f87171;
  border-color: rgba(248, 113, 113, 0.4);
}

.mini-btn:disabled,
.probe-btn:disabled,
.primary-btn:disabled {
  opacity: 0.55;
  cursor: not-allowed;
}

.state-line,
.state-error {
  display: flex;
  align-items: center;
  gap: 6px;
  font-size: 13px;
  color: var(--color-text-tertiary);
  padding: 20px 0;
}

.state-error {
  color: #f87171;
}

.empty-state {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 8px;
  padding: 52px 20px;
  color: var(--color-text-tertiary);
  border: 1px dashed var(--color-border-primary);
  border-radius: 14px;
}

.empty-state h4 {
  margin: 4px 0 0;
  color: var(--color-text-primary);
  font-size: 15px;
}

.empty-state p {
  max-width: 520px;
  margin: 0 0 8px;
  text-align: center;
  font-size: 12px;
  line-height: 1.6;
}

.cloud-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(360px, 1fr));
  gap: 14px;
}

.cloud-card {
  display: flex;
  flex-direction: column;
  gap: 14px;
  padding: 16px;
  border: 1px solid var(--color-border-primary);
  border-radius: 14px;
  background: var(--color-bg-tertiary);
}

.cloud-card.is-active {
  border-color: var(--color-primary-500);
}

.card-head {
  display: flex;
  gap: 10px;
  align-items: flex-start;
}

.provider-mark {
  width: 42px;
  height: 42px;
  flex: 0 0 42px;
  display: grid;
  place-items: center;
  border-radius: 11px;
  font-size: 12px;
  font-weight: 800;
  letter-spacing: 0.04em;
  color: #e2e8f0;
  background: #334155;
}

.provider-mark.tone-gpt_image { background: #1d4ed8; }
.provider-mark.tone-flux { background: #0f766e; }
.provider-mark.tone-novelai { background: #7c3aed; }
.provider-mark.tone-tsubaki { background: #b45309; }

.card-title-wrap {
  min-width: 0;
  flex: 1;
}

.card-title {
  margin: 0;
  font-size: 15px;
  font-weight: 700;
  color: var(--color-text-primary);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.card-subtitle {
  margin: 3px 0 0;
  font-size: 11px;
  color: var(--color-text-tertiary);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.active-badge {
  flex: 0 0 auto;
  padding: 2px 8px;
  border: 1px solid var(--color-primary-500);
  border-radius: 999px;
  font-size: 10px;
  color: var(--color-primary-500);
}

.meta-list {
  display: grid;
  gap: 7px;
  margin: 0;
}

.meta-list > div {
  display: grid;
  grid-template-columns: 74px minmax(0, 1fr);
  gap: 8px;
  align-items: baseline;
}

.meta-list dt {
  font-size: 11px;
  color: var(--color-text-tertiary);
}

.meta-list dd {
  margin: 0;
  font-size: 12px;
  color: var(--color-text-secondary, var(--color-text-primary));
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.key-set { color: #34d399; }
.key-missing { color: #fbbf24; }

.quota-block {
  padding: 11px 12px;
  border: 1px solid var(--color-border-primary);
  border-radius: 10px;
  background: var(--color-bg-secondary);
}

.quota-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  margin-bottom: 8px;
}

.quota-label {
  font-size: 11px;
  font-weight: 700;
  color: var(--color-text-tertiary);
  letter-spacing: 0.08em;
}

.probe-btn {
  padding: 4px 8px;
  font-size: 11px;
}

.spinning {
  animation: spin 0.9s linear infinite;
}

@keyframes spin {
  to { transform: rotate(360deg); }
}

.quota-main {
  display: flex;
  align-items: baseline;
  gap: 6px;
}

.quota-main strong {
  font-size: 20px;
  color: var(--color-text-primary);
}

.quota-main span {
  font-size: 11px;
  color: var(--color-text-tertiary);
}

.quota-note {
  margin: 4px 0 0;
  font-size: 11px;
  line-height: 1.5;
  color: var(--color-text-tertiary);
}

.quota-progress {
  height: 4px;
  margin-top: 8px;
  border-radius: 999px;
  background: rgba(148, 163, 184, 0.25);
  overflow: hidden;
}

.quota-progress > div {
  height: 100%;
  border-radius: 999px;
  background: var(--color-primary-500);
}

.quota-subscription .quota-main strong {
  font-size: 15px;
}

.probe-time {
  margin: 7px 0 0;
  font-size: 10px;
  color: var(--color-text-tertiary);
}

.probe-error {
  display: flex;
  align-items: flex-start;
  gap: 5px;
  margin: 0;
  font-size: 11px;
  line-height: 1.5;
  color: #f87171;
}

.card-actions {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  margin-top: auto;
}

.modal-mask {
  position: fixed;
  inset: 0;
  z-index: 60;
  display: grid;
  place-items: center;
  padding: 24px;
  background: rgba(2, 6, 23, 0.68);
  backdrop-filter: blur(4px);
}

.modal-card {
  width: min(560px, 100%);
  max-height: calc(100vh - 48px);
  overflow: auto;
  padding: 20px;
  border: 1px solid var(--color-border-primary);
  border-radius: 16px;
  background: var(--color-bg-primary);
  box-shadow: 0 24px 80px rgba(0, 0, 0, 0.4);
}

.modal-head {
  display: flex;
  justify-content: space-between;
  gap: 12px;
  align-items: flex-start;
  margin-bottom: 16px;
}

.modal-head h3 {
  margin: 0;
  font-size: 16px;
  color: var(--color-text-primary);
}

.modal-head p {
  margin: 4px 0 0;
  font-size: 11px;
  color: var(--color-text-tertiary);
}

.icon-btn {
  padding: 6px;
}

.form-grid {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 12px;
}

.form-field {
  display: flex;
  flex-direction: column;
  gap: 5px;
  font-size: 11px;
  color: var(--color-text-tertiary);
}

.form-field-full {
  grid-column: 1 / -1;
}

.form-field em {
  font-style: normal;
  color: var(--color-primary-500);
  margin-left: 4px;
}

.form-field input,
.form-field select {
  width: 100%;
  box-sizing: border-box;
  padding: 8px 10px;
  border: 1px solid var(--color-border-primary);
  border-radius: 8px;
  background: var(--color-bg-secondary);
  color: var(--color-text-primary);
  font-size: 12px;
  outline: none;
}

.form-field input:focus,
.form-field select:focus {
  border-color: var(--color-primary-500);
}

.form-hint {
  margin: 12px 0 0;
  font-size: 11px;
  line-height: 1.6;
  color: var(--color-text-tertiary);
}

.form-actions {
  display: flex;
  justify-content: flex-end;
  gap: 8px;
  margin-top: 16px;
}

@media (max-width: 900px) {
  .summary-grid {
    grid-template-columns: 1fr;
  }

  .cloud-head {
    align-items: flex-start;
    flex-direction: column;
  }

  .form-grid {
    grid-template-columns: 1fr;
  }
}
</style>
