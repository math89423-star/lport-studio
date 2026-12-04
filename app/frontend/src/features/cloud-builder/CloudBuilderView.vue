<template>
  <div class="cloud-builder">
    <!-- 头部（统一 PageHeader，步骤条保留在下方） -->
    <div class="px-8 pt-5">
      <PageHeader :icon="Cloud" :title="isEditMode ? '编辑云端参数单' : '云端参数单创建'" subtitle="从模板大盘进入的分步创建流程">
        <template #actions>
          <router-link to="/templates" class="ph-btn">
            <component :is="ArrowLeft" :size="14" />
            模板大盘
          </router-link>
        </template>
      </PageHeader>

        <!-- 步骤指示器 -->
        <div class="flex items-center gap-2 mt-3 pb-4">
          <div
            v-for="(step, idx) in steps"
            :key="step.key"
            :class="[
              'flex items-center gap-1.5 px-3 py-1.5 rounded-full text-sm transition-all',
              currentStep === step.key
                ? 'bg-step-active tx-step-active border border-step-active'
                : steps.findIndex(s => s.key === currentStep) > idx
                  ? 'bg-step-completed tx-step-completed border border-step-completed'
                  : 'bg-step-inactive tx-step-inactive border border-step-inactive'
            ]"
          >
            <component :is="step.iconComponent" :size="14" />
            <span>{{ step.label }}</span>
          </div>
        </div>
    </div>

    <!-- 内容区 -->
    <div class="container mx-auto px-8 py-6 max-w-5xl">
      <!-- 错误提示 -->
      <div v-if="error" class="mb-4 p-3 bg-error-subtle border border-error rounded-lg tx-error text-sm flex items-center justify-between">
        <span>{{ error }}</span>
        <button @click="error = ''" class="tx-error">
          <component :is="X" :size="16" />
        </button>
      </div>

      <!-- Step 1: 模板信息 -->
      <div v-if="currentStep === 'info'" class="step-content">
        <div class="step-card">
          <!-- Provider 选择器（置顶，决定后续预置参数面单） -->
          <div class="mb-6 p-4 rounded-lg border border-secondary bg-secondary-dim">
            <label class="block text-sm font-bold tx-secondary-light mb-2">
              云端模型 Provider
              <span class="text-xs tx-dim font-normal ml-2">决定字段集与调用方式，不同 provider 预置参数完全不同</span>
            </label>
            <select
              v-model="provider"
              :disabled="isEditMode"
              class="w-full px-4 py-2 bg-surface border border-default tx-default rounded-lg focus:outline-hidden focus-border-secondary transition-colors disabled:opacity-50 disabled:cursor-not-allowed"
            >
              <option v-for="opt in PROVIDER_OPTIONS" :key="opt.value" :value="opt.value">
                {{ opt.label }} — {{ opt.hint }}
              </option>
            </select>
            <p v-if="isEditMode" class="text-xs tx-dim mt-1">
              编辑模式下 provider 不可变更（需重新创建）
            </p>
          </div>

          <TemplateInfoForm
            :template-name="templateName"
            :template-tags="templateTags"
            :template-description="templateDescription"
            :engine-scope="lockedEngineScope"
            :media-type="mediaType"
            :task-type="taskType"
            :model-family="provider"
            :lock-engine-scope="true"
            @update:template-name="templateName = $event"
            @update:template-tags="templateTags = $event"
            @update:template-description="templateDescription = $event"
            @update:media-type="mediaType = $event"
            @update:task-type="taskType = $event"
          />
        </div>
        <div class="step-actions">
          <div></div>
          <button
            class="btn-primary"
            :disabled="!canProceedInfo"
            @click="goNext"
          >
            下一步: 配置参数 <component :is="ArrowRight" :size="14" />
          </button>
        </div>
      </div>

      <!-- Step 2: 参数配置 -->
      <div v-if="currentStep === 'params'" class="step-content">
        <div v-if="loading" class="text-center py-12 tx-muted">
          加载参数定义中...
        </div>
        <div v-else class="step-card">
          <CloudParamConfigPanel
            :params="exposedParams"
            @toggle-visibility="toggleParamVisibility"
            @update-param="updateParam"
            @add-custom="addCustomParam"
            @remove-custom="removeCustomParam"
          />
        </div>
        <div class="step-actions">
          <button class="btn-secondary" @click="goBack">
            <component :is="ArrowLeft" :size="14" /> 上一步
          </button>
          <div class="step-actions-right">
            <button
              v-if="isEditMode && currentSchemaId"
              class="btn-save-preset"
              @click="showSavePresetDialog = true"
            >
              <component :is="Save" :size="14" />
              保存为预设
            </button>
            <button
              class="btn-primary"
              :disabled="!canProceedParams"
              @click="goNext"
            >
              下一步: 预览 <component :is="ArrowRight" :size="14" />
            </button>
          </div>
        </div>
      </div>

      <!-- Step 3: 预览发布 -->
      <div v-if="currentStep === 'preview'" class="step-content">
        <div class="step-card">
          <div class="preview-section">
            <h3 class="preview-title">模板信息</h3>
            <div class="preview-grid">
              <div class="preview-item">
                <span class="preview-label">名称</span>
                <span class="preview-value">{{ templateName }}</span>
              </div>
              <div class="preview-item">
                <span class="preview-label">引擎</span>
                <span class="preview-value flex items-center gap-1">
                  <component :is="Cloud" :size="14" />
                  云端引擎
                </span>
              </div>
              <div class="preview-item">
                <span class="preview-label">媒体</span>
                <span class="preview-value flex items-center gap-1">
                  <component :is="mediaType === 'image' ? Image : Film" :size="14" />
                  {{ mediaType === 'image' ? '图像' : '视频' }}
                </span>
              </div>
              <div class="preview-item">
                <span class="preview-label">任务</span>
                <span class="preview-value">{{ taskType }}</span>
              </div>
              <div v-if="templateDescription" class="preview-item full">
                <span class="preview-label">描述</span>
                <span class="preview-value">{{ templateDescription }}</span>
              </div>
            </div>
          </div>

          <div class="preview-section">
            <h3 class="preview-title">
              可见参数
              <span class="text-sm font-normal tx-dim ml-2">{{ visibleParams.length }} 个</span>
            </h3>
            <div class="preview-params">
              <div v-for="p in visibleParams" :key="p.key" class="preview-param">
                <span class="pp-key">{{ p.key }}</span>
                <span class="pp-label">{{ p.label }}</span>
                <span class="pp-type">{{ p.type }}</span>
                <span class="pp-default">{{ p.default }}</span>
              </div>
            </div>
          </div>

          <div v-if="hiddenParams.length > 0" class="preview-section">
            <h3 class="preview-title tx-dim">
              隐藏参数
              <span class="text-sm font-normal ml-2">{{ hiddenParams.length }} 个</span>
            </h3>
            <div class="preview-params dimmed">
              <div v-for="p in hiddenParams" :key="p.key" class="preview-param">
                <span class="pp-key">{{ p.key }}</span>
                <span class="pp-label">{{ p.label }}</span>
              </div>
            </div>
          </div>
        </div>

        <div class="step-actions">
          <button class="btn-secondary" @click="goBack">
            <component :is="ArrowLeft" :size="14" /> 上一步
          </button>
          <button
            class="btn-publish"
            :disabled="loading"
            @click="publishCloudTemplate"
          >
            {{ loading ? (isEditMode ? '更新中...' : '发布中...') : (isEditMode ? '保存更新' : '发布到模板仓库') }}
          </button>
        </div>
      </div>
    </div>

    <!-- 预设保存对话框 -->
    <PresetSaveDialog
      v-if="showSavePresetDialog"
      :visible="showSavePresetDialog"
      :current-params="currentParamsData"
      @close="showSavePresetDialog = false"
      @save="handleSavePreset"
    />
  </div>
</template>

<script setup lang="ts">
import { onMounted, ref, computed } from 'vue'
import { useRoute } from 'vue-router'
import axios from 'axios'
import { useCloudBuilder } from './composables/useCloudBuilder'
import TemplateInfoForm from '@/features/scanner/components/TemplateInfoForm.vue'
import CloudParamConfigPanel from './components/CloudParamConfigPanel.vue'
import PresetSaveDialog from '@/shared/presets/PresetSaveDialog.vue'
import type { EngineScope } from '@/features/templates/types'
import { useNotify } from '@/composables/useNotify'
import PageHeader from '@/components/layout/PageHeader.vue'
import {
  Cloud, ArrowLeft, ArrowRight, X, Save,
  FileText, Settings, Rocket, Image, Film
} from 'lucide-vue-next'

const notify = useNotify()
const route = useRoute()

const {
  currentStep,
  templateId,
  templateName,
  templateDescription,
  templateTags,
  provider,
  mediaType,
  taskType,
  exposedParams,
  visibleParams,
  hiddenParams,
  loading,
  error,
  canProceedInfo,
  canProceedParams,
  isEditMode,
  loadExistingTemplate,
  fetchDefaultParams,
  toggleParamVisibility,
  updateParam,
  addCustomParam,
  removeCustomParam,
  goNext,
  goBack,
  publishCloudTemplate,
} = useCloudBuilder()

const lockedEngineScope: EngineScope = 'cloud'

// Provider 描述信息（配合选择器展示）
const PROVIDER_OPTIONS = [
  { value: 'gpt_image', label: 'GPT-Image (OpenAI / VectorEngine)', hint: '支持文生图 + 图生图/编辑' },
  { value: 'flux', label: 'Flux Kontext (Replicate)', hint: '高质量图像编辑，仅图生图' },
  { value: 'gemini', label: 'Gemini (Google)', hint: '暂未实装' },
  { value: 'custom', label: '自定义', hint: '空面单，自行添加字段' },
] as const

const steps = [
  { key: 'info', label: '模板信息', iconComponent: FileText },
  { key: 'params', label: '参数配置', iconComponent: Settings },
  { key: 'preview', label: '预览发布', iconComponent: Rocket },
] as const

// 预设管理
const showSavePresetDialog = ref(false)
const currentSchemaId = ref('')

// 当前参数值（用于保存预设）
const currentParamsData = computed(() => {
  const data: Record<string, any> = {}
  exposedParams.value.forEach(param => {
    data[param.key] = param.default
  })
  return data
})

async function handleSavePreset(data: any) {
  if (!currentSchemaId.value) {
    error.value = '请先保存模板后再创建预设'
    return
  }
  try {
    const res = await axios.post('/api/presets', {
      param_schema_id: currentSchemaId.value,
      name: data.name,
      params_data: currentParamsData.value,
      description: data.description,
      thumbnail_url: data.thumbnailUrl,
      tags: data.tags || [],
      is_default: data.isDefault || false
    })
    showSavePresetDialog.value = false
    notify.success('预设保存成功')
  } catch (e: any) {
    console.error('保存预设失败:', e)
    error.value = e.response?.data?.error || '保存预设失败'
  }
}

onMounted(async () => {
  const templateIdParam = route.query.templateId as string
  if (templateIdParam) {
    await loadExistingTemplate(templateIdParam)
    const res = await fetch(`/api/templates/${templateIdParam}`)
    const template = await res.json()
    const defaultSchema = template.data.param_schemas?.find((s: any) => s.is_default)
    if (defaultSchema) {
      currentSchemaId.value = defaultSchema.id
    }
  } else {
    await fetchDefaultParams()
  }
})
</script>

<style scoped>
/* === Page background === */
.cloud-builder {
  min-height: 100%;
  background: var(--color-bg-primary);
  background-image:
    radial-gradient(circle at 10% 20%, var(--color-brand-primary-soft) 0%, transparent 50%),
    radial-gradient(circle at 90% 80%, rgba(255, 0, 170, 0.025) 0%, transparent 50%);
}

/* === Header === */
.header {
  border-bottom: 1px solid rgba(255, 0, 170, 0.3);
  background: var(--color-bg-glass);
  backdrop-filter: blur(8px);
}

/* === Text colors === */
.tx-default { color: var(--color-text-primary); }
.tx-muted { color: var(--color-text-tertiary); }
.tx-dim { color: var(--color-text-quaternary); }
.tx-error { color: var(--color-error-400); }
.tx-success { color: var(--color-success-400); }
.tx-secondary-light { color: var(--color-secondary-300); }
.tx-step-active { color: var(--color-secondary-300); }
.tx-step-completed { color: var(--color-success-400); }
.tx-step-inactive { color: var(--color-text-quaternary); }

/* === Background colors === */
.bg-surface { background: var(--color-bg-tertiary); }
.bg-glass { background: var(--color-bg-glass); }
.bg-error-subtle { background: rgba(255, 0, 85, 0.1); }
.bg-secondary-dim { background: rgba(255, 0, 170, 0.05); }
.bg-step-active { background: rgba(255, 0, 170, 0.3); }
.bg-step-completed { background: rgba(0, 255, 136, 0.15); }
.bg-step-inactive { background: rgba(31, 41, 55, 0.5); }

/* === Border colors === */
.border-default { border-color: var(--color-border-primary); }
.border-error { border-color: rgba(255, 0, 85, 0.3); }
.border-secondary { border-color: rgba(255, 0, 170, 0.3); }
.border-step-active { border-color: rgba(255, 0, 170, 0.5); }
.border-step-completed { border-color: rgba(0, 255, 136, 0.3); }
.border-step-inactive { border-color: rgba(55, 65, 81, 0.5); }

/* === Focus states === */
.focus-border-secondary:focus { border-color: rgba(255, 0, 170, 0.5); }

/* === Step content === */
.step-content {
  display: flex;
  flex-direction: column;
  gap: 16px;
}

.step-card {
  background: rgba(0, 0, 0, 0.3);
  border: 1px solid rgba(255, 0, 170, 0.15);
  border-radius: 12px;
  padding: 20px;
}

.step-actions {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding-top: 8px;
}

.step-actions-right {
  display: flex;
  gap: 8px;
  align-items: center;
}

/* === Button styles === */
.btn-save-preset {
  padding: 8px 16px;
  background: rgba(0, 255, 136, 0.2);
  border: 1px solid rgba(0, 255, 136, 0.4);
  border-radius: 8px;
  color: var(--color-success-500);
  font-size: 13px;
  font-weight: 500;
  cursor: pointer;
  transition: all 0.2s;
  display: inline-flex;
  align-items: center;
  gap: 6px;
}

.btn-save-preset:hover {
  background: rgba(0, 255, 136, 0.3);
}

.btn-primary {
  padding: 8px 20px;
  background: rgba(255, 0, 170, 0.3);
  border: 1px solid rgba(255, 0, 170, 0.5);
  border-radius: 8px;
  color: var(--color-secondary-200);
  font-size: 13px;
  font-weight: 500;
  cursor: pointer;
  transition: all 0.2s;
  display: inline-flex;
  align-items: center;
  gap: 6px;
}

.btn-primary:hover:not(:disabled) {
  background: rgba(255, 0, 170, 0.45);
}

.btn-primary:disabled {
  opacity: 0.4;
  cursor: not-allowed;
}

.btn-secondary {
  padding: 8px 16px;
  background: rgba(255, 255, 255, 0.05);
  border: 1px solid rgba(255, 255, 255, 0.15);
  border-radius: 8px;
  color: var(--color-text-tertiary);
  font-size: 13px;
  cursor: pointer;
  transition: all 0.2s;
  display: inline-flex;
  align-items: center;
  gap: 6px;
}

.btn-secondary:hover {
  background: rgba(255, 255, 255, 0.1);
  color: var(--color-text-primary);
}

.btn-publish {
  padding: 10px 28px;
  background: linear-gradient(135deg, rgba(255, 0, 170, 0.5), var(--color-brand-primary));
  border: 1px solid rgba(255, 0, 170, 0.6);
  border-radius: 8px;
  color: var(--color-text-primary);
  font-size: 14px;
  font-weight: 600;
  cursor: pointer;
  transition: all 0.2s;
}

.btn-publish:hover:not(:disabled) {
  background: linear-gradient(135deg, rgba(255, 0, 170, 0.65), var(--color-brand-primary));
}

.btn-publish:disabled {
  opacity: 0.5;
  cursor: not-allowed;
}

/* === Preview styles === */
.preview-section {
  margin-bottom: 20px;
}

.preview-section:last-child {
  margin-bottom: 0;
}

.preview-title {
  font-size: 14px;
  font-weight: 600;
  color: var(--color-text-secondary);
  margin-bottom: 10px;
  padding-bottom: 6px;
  border-bottom: 1px solid rgba(255, 255, 255, 0.06);
}

.preview-grid {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 8px;
}

.preview-item {
  display: flex;
  flex-direction: column;
  gap: 2px;
}

.preview-item.full {
  grid-column: 1 / -1;
}

.preview-label {
  font-size: 11px;
  color: var(--color-text-quaternary);
}

.preview-value {
  font-size: 13px;
  color: var(--color-text-secondary);
}

.preview-params {
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.preview-params.dimmed {
  opacity: 0.5;
}

.preview-param {
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 6px 10px;
  background: rgba(0, 0, 0, 0.2);
  border-radius: 6px;
  font-size: 12px;
}

.pp-key {
  font-family: var(--font-family-mono);
  color: var(--color-primary-500);
  min-width: 100px;
}

.pp-label {
  color: var(--color-text-tertiary);
  flex: 1;
}

.pp-type {
  color: var(--color-text-quaternary);
  font-size: 11px;
  background: rgba(255, 255, 255, 0.06);
  padding: 1px 6px;
  border-radius: 3px;
}

.pp-default {
  color: var(--color-secondary-400);
  font-family: var(--font-family-mono);
  font-size: 11px;
}
</style>