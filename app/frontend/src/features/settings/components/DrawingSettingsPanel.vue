<template>
  <div class="drawing-settings">
    <div class="panel-head">
      <div>
        <h3 class="panel-title">绘图设置</h3>
        
      </div>
      <button class="add-btn" @click="openForm()">+ 添加绘图配置</button>
    </div>

    <div v-if="loading" class="state-line">加载中…</div>
    <div v-if="error" class="state-error">{{ error }}</div>

    <div v-for="c in configs" :key="c.id" class="cfg-card" :class="{ active: c.enabled }">
      <div class="cfg-main">
        <div class="cfg-name">{{ c.name }} <span v-if="c.enabled" class="default-tag">启用中</span></div>
        <div class="cfg-meta">提供商：{{ c.provider }} ｜ 模型：{{ c.model || '—' }}</div>
        <div class="cfg-meta">API Base：{{ c.api_base || '—' }}</div>
        <div class="cfg-meta">API Key：{{ c.api_key ? '***' : '未设置' }}</div>
      </div>
      <div class="cfg-actions">
        <button class="mini-btn" :disabled="testingId === c.id" @click="testConfig(c)">{{ testingId === c.id ? '测试中…' : '测试' }}</button>
        <button class="mini-btn" @click="openForm(c)">编辑</button>
        <button v-if="!c.enabled" class="mini-btn primary" @click="activateConfig(c)">启用</button>
        <button class="mini-btn danger" @click="deleteConfig(c)">删除</button>
      </div>
    </div>
    <div v-if="!loading && configs.length === 0" class="state-line">暂无配置</div>

    <div v-if="showForm" class="form-card">
      <h4 class="form-title">{{ editing?.id ? '编辑绘图配置' : '添加绘图配置' }}</h4>
      <label class="field-label">名称</label>
      <input v-model="form.name" class="field-input" placeholder="名称" />
      <label class="field-label">提供商</label>
      <select v-model="form.provider" class="field-input" @change="onProviderChange">
        <option value="novelai">novelai</option>
        <option value="tsubaki">tsubaki</option>
      </select>
      <label class="field-label">API Key</label>
      <input v-model="form.api_key" type="password" class="field-input" placeholder="API Key" />
      <label class="field-label">API Base</label>
      <input v-model="form.api_base" class="field-input" placeholder="API Base" />
      <label class="field-label">默认模型</label>
      <input v-model="form.model" class="field-input" placeholder="模型" />
      <div class="form-actions">
        <button class="mini-btn primary" :disabled="saving" @click="saveForm">{{ saving ? '保存中…' : '保存' }}</button>
        <button class="mini-btn" @click="closeForm">取消</button>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { onMounted, ref } from 'vue'
import axios from 'axios'

interface DrawingConfig {
  id?: number
  name: string
  provider: string
  api_key?: string
  api_base?: string
  model?: string
  enabled?: boolean
  is_active?: boolean
}

const configs = ref<DrawingConfig[]>([])
const loading = ref(false)
const saving = ref(false)
const error = ref('')
const showForm = ref(false)
const editing = ref<DrawingConfig | undefined>(undefined)
const testingId = ref<number | undefined>(undefined)
const form = ref<DrawingConfig>({ name: '', provider: 'novelai', api_key: '', api_base: 'https://image.novelai.net', model: 'nai-diffusion-4-5-full' })

const BASE = '/api/settings/cloud-engine'

async function loadConfigs() {
  loading.value = true
  error.value = ''
  try {
    const resp = await axios.get(`${BASE}/`)
    const list = resp.data?.data || []
    configs.value = list.filter((c: any) => ['novelai', 'tsubaki'].includes((c.provider || '').toLowerCase()))
  } catch (e: any) {
    error.value = e?.response?.data?.error || e.message || '加载失败'
  } finally {
    loading.value = false
  }
}

function onProviderChange() {
  if (form.value.provider === 'novelai' && !form.value.api_base) {
    form.value.api_base = 'https://image.novelai.net'
    if (!form.value.model) form.value.model = 'nai-diffusion-4-5-full'
  }
  if (form.value.provider === 'tsubaki' && form.value.api_base === 'https://image.novelai.net') {
    form.value.api_base = ''
  }
}

function openForm(c?: any) {
  editing.value = c ? { ...c } : undefined
  form.value = c
    ? { id: c.id, name: c.name, provider: c.provider, api_key: '', api_base: c.api_base, model: c.model }
    : { name: '', provider: 'novelai', api_key: '', api_base: 'https://image.novelai.net', model: 'nai-diffusion-4-5-full' }
  showForm.value = true
}

function closeForm() {
  showForm.value = false
  editing.value = undefined
}

async function saveForm() {
  saving.value = true
  try {
    if (editing.value?.id) {
      const payload: any = { name: form.value.name, provider: form.value.provider, model: form.value.model, api_base: form.value.api_base }
      if (form.value.api_key) payload.api_key = form.value.api_key
      await axios.put(`${BASE}/${editing.value.id}`, payload)
    } else {
      await axios.post(`${BASE}/`, {
        name: form.value.name, provider: form.value.provider,
        api_key: form.value.api_key, api_base: form.value.api_base, model: form.value.model,
      })
    }
    closeForm()
    await loadConfigs()
  } catch (e: any) {
    error.value = e?.response?.data?.error || e.message || '保存失败'
  } finally {
    saving.value = false
  }
}

async function testConfig(c: any) {
  testingId.value = c.id
  try {
    const resp = await axios.post(`${BASE}/test`, {
      provider: c.provider, api_key: '***use-saved***', api_base: c.api_base, model: c.model, config_id: c.id,
    })
    error.value = resp.data?.message === 'success'
      ? '测试通过'
      : (resp.data?.error || '测试失败')
  } catch (e: any) {
    error.value = e?.response?.data?.error || e.message || '测试失败'
  } finally {
    testingId.value = undefined
  }
}

async function activateConfig(c: any) {
  try {
    await axios.post(`${BASE}/activate/${c.id}`)
    await loadConfigs()
  } catch (e: any) {
    error.value = e?.response?.data?.error || e.message || '启用失败'
  }
}

async function deleteConfig(c: any) {
  if (!confirm(`删除绘图配置「${c.name}」？`)) return
  try {
    await axios.delete(`${BASE}/${c.id}`)
    await loadConfigs()
  } catch (e: any) {
    error.value = e?.response?.data?.error || e.message || '删除失败'
  }
}

onMounted(loadConfigs)
</script>

<style scoped>
.drawing-settings { display: flex; flex-direction: column; gap: 12px; }
.panel-head { display: flex; justify-content: space-between; align-items: center; gap: 12px; }
.panel-title { font-size: 15px; font-weight: 700; color: var(--color-text-primary); margin: 0; }
.panel-desc { font-size: 12px; color: var(--color-text-tertiary); margin: 4px 0 0; }
.add-btn { background: var(--color-primary-500); color: var(--color-text-inverse); border: none; border-radius: 8px; padding: 8px 14px; font-size: 13px; cursor: pointer; white-space: nowrap; }
.cfg-card { display: flex; justify-content: space-between; gap: 12px; background: var(--color-bg-tertiary); border: 1px solid var(--color-border-primary); border-radius: 10px; padding: 12px 14px; }
.cfg-card.active { border-color: var(--color-primary-500); }
.cfg-name { font-size: 14px; font-weight: 700; color: var(--color-text-primary); }
.default-tag { font-size: 11px; color: var(--color-primary-500); border: 1px solid var(--color-primary-500); border-radius: 10px; padding: 1px 8px; margin-left: 6px; }
.cfg-meta { font-size: 12px; color: var(--color-text-tertiary); margin-top: 2px; }
.cfg-actions { display: flex; gap: 6px; align-items: flex-start; flex-shrink: 0; }
.mini-btn { background: var(--color-bg-secondary); color: var(--color-text-primary); border: 1px solid var(--color-border-primary); border-radius: 6px; padding: 5px 10px; font-size: 12px; cursor: pointer; }
.mini-btn.primary { background: var(--color-primary-500); color: var(--color-text-inverse); border-color: var(--color-primary-500); }
.mini-btn.danger { color: #f87171; border-color: rgba(248,113,113,.4); }
.mini-btn:disabled { opacity: .6; cursor: wait; }
.state-line { font-size: 12px; color: var(--color-text-tertiary); }
.state-error { font-size: 12px; color: #f87171; }
.form-card { border: 1px solid var(--color-border-primary); border-radius: 10px; padding: 14px; background: var(--color-bg-tertiary); display: flex; flex-direction: column; gap: 6px; }
.form-title { font-size: 13px; font-weight: 700; color: var(--color-text-primary); margin: 0 0 4px; }
.field-label { font-size: 12px; color: var(--color-text-tertiary); margin-top: 4px; }
.field-input { background: var(--color-bg-secondary); color: var(--color-text-primary); border: 1px solid var(--color-border-primary); border-radius: 6px; padding: 7px 10px; font-size: 13px; }
.form-actions { display: flex; gap: 8px; margin-top: 8px; }
</style>
