<!-- ScannerParamsView.vue — 参数单配置 (独立页面) -->
<script setup lang="ts">
import { ref, onMounted, computed } from 'vue'
import { useRouter, useRoute } from 'vue-router'
import { useNotify } from '@/composables/useNotify'
import { get as httpGet } from '../../utils/request'
import { useParamShaping } from './composables/useParamShaping'
import { useWorkflowScan } from './composables/useWorkflowScan'
import { useTemplatePublish } from './composables/useTemplatePublish'
import { useWorkflowHelpers } from './composables/useWorkflowHelpers'
import { useFlowData } from '@/features/shared/flowchart/flow-computed'
import { VueFlow } from '@vue-flow/core'
import { Background } from '@vue-flow/background'
import { Controls } from '@vue-flow/controls'
import { MiniMap } from '@vue-flow/minimap'
import {
  ArrowLeft, Save, Rocket, PencilRuler, Upload, ExternalLink,
  Map, Monitor, Download, AlertTriangle, Clipboard,
} from '@/components/icons'
import type { WorkflowJSON } from './types'
import WorkflowUploader from './components/WorkflowUploader.vue'
import TemplateInfoForm from './components/TemplateInfoForm.vue'
import ParamConfigPanel from './components/ParamConfigPanel.vue'
import NodeParamSidebar from './components/NodeParamSidebar.vue'
import CustomFlowNode from '@/features/shared/flowchart/CustomFlowNode.vue'
import DraftPanelModal from './components/DraftPanelModal.vue'

const router = useRouter()
const route = useRoute()
const notify = useNotify()

// ── 状态 ──────────────────────────────────────────
const SESSION_KEY = 'scanner_state'
const probes = ref<any[]>([])
const selectedProbe = ref<number | null>(null)
const uploadedWorkflow = ref<WorkflowJSON | null>(null)
const frontendWorkflow = ref<any | null>(null)
const loading = ref(false)
const showNodePanel = ref(false)
const isFullscreen = ref(false)

// ── Composables ────────────────────────────────────
const {
  exposedParams, hiddenParams, topologicalOrder, highlightedNodeId, selectedNodeId,
  sortedExposedParams, groupedParams, selectedNodeParams, selectedNodeVisibleParams,
  selectedNodeHiddenParams, selectedNodeInfo,
  hideParam, hideParamByKey, showHiddenParam, showAllHiddenParams,
  hideAllNodeParams, showAllNodeParams, addParam, toggleLockParam,
  handleParamClick, handleNodeClick, highlightNode
} = useParamShaping(uploadedWorkflow)

const {
  templateName, templateDescription, templateTags, engineScope, mediaType, taskType, modelFamily,
  editingTemplateId, draftList, showDraftPanel,
  loadTemplate, saveDraft, loadDraftList, openDraftPanel, closeDraftPanel,
  loadDraft, deleteDraft, publishTemplate
} = useTemplatePublish(uploadedWorkflow, frontendWorkflow, exposedParams, hiddenParams, ref('scan'), loading, topologicalOrder)

const { scanWorkflowParams } = useWorkflowScan(uploadedWorkflow, frontendWorkflow, selectedProbe, exposedParams, topologicalOrder, loading)

const { sortedNodes, isNodeExposed, formatParamValue } = useWorkflowHelpers(
  uploadedWorkflow, exposedParams, topologicalOrder, selectedProbe, probes
)

const { flowNodes, flowEdges } = useFlowData(uploadedWorkflow, exposedParams, hiddenParams)

const nodeTypes = { custom: CustomFlowNode }

// ── Computed ───────────────────────────────────────
const comfyUrl = computed(() => {
  const probe = probes.value.find(p => p.id === selectedProbe.value)
  return probe?.url ?? ''
})

// ── 生命周期 ────────────────────────────────────────
onMounted(async () => {
  // 加载探针列表
  try {
    const res = await httpGet<any>('/api/settings/gpu')
    probes.value = res.data || []
    const local = probes.value.find((p: any) =>
      p.url?.includes('localhost:8188') || p.url?.includes('127.0.0.1:8188')
    )
    selectedProbe.value = local?.id || probes.value[0]?.id || null
  } catch (e) { /* silent */ }

  await loadDraftList()

  // 入口判断
  const editId = route.query.edit
  if (editId) {
    await loadTemplate(parseInt(editId as string))
    return
  }

  // 从 sessionStorage 恢复
  const saved = sessionStorage.getItem(SESSION_KEY)
  if (saved) {
    const state = JSON.parse(saved)
    if (state.workflow) {
      uploadedWorkflow.value = state.workflow
      frontendWorkflow.value = state.frontendWorkflow
      if (state.exposedParams?.length > 0) {
        exposedParams.value = state.exposedParams
      }
      await scanWorkflowParams()
      return
    }
  }

  // 无数据 — 显示上传入口
})

// ── 上传处理 ────────────────────────────────────────
async function handleWorkflowUpload(workflow: WorkflowJSON) {
  uploadedWorkflow.value = workflow
  frontendWorkflow.value = workflow
  sessionStorage.setItem(SESSION_KEY, JSON.stringify({
    step: 'params',
    workflow,
    frontendWorkflow: workflow,
  }))

  if (!selectedProbe.value) {
    notify.warning('请先选择一个 ComfyUI 实例再进行扫描')
    return
  }

  await scanWorkflowParams()
}

function resetWorkflow() {
  uploadedWorkflow.value = null
  frontendWorkflow.value = null
  exposedParams.value = []
  ;(hiddenParams as any).value = []
  topologicalOrder.value = []
  sessionStorage.removeItem(SESSION_KEY)
}

// ── 事件处理 ────────────────────────────────────────
function goBack() {
  sessionStorage.removeItem(SESSION_KEY)
  router.push('/templates')
}

async function handleSaveDraft() {
  await saveDraft()
}

async function handlePublish() {
  await publishTemplate()
  sessionStorage.removeItem(SESSION_KEY)
  router.push('/templates')
}

function onNodeClick(event: any) {
  handleNodeClick(event)
  showNodePanel.value = true
}

function closeNodePanel() {
  showNodePanel.value = false
  selectedNodeId.value = null
  highlightedNodeId.value = null
}

function toggleFullscreen() { isFullscreen.value = !isFullscreen.value }

function openComfyUI() {
  if (!comfyUrl.value) {
    notify.warning('未配置 ComfyUI 实例')
    return
  }
  window.open(comfyUrl.value, '_blank')
}

function downloadWorkflowFile() {
  if (!uploadedWorkflow.value) {
    notify.warning('没有可下载的工作流')
    return
  }
  try {
    const workflowStr = JSON.stringify(uploadedWorkflow.value, null, 2)
    const blob = new Blob([workflowStr], { type: 'application/json' })
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url
    a.download = `workflow_${Date.now()}.json`
    document.body.appendChild(a)
    a.click()
    document.body.removeChild(a)
    URL.revokeObjectURL(url)
  } catch (e) {
    console.error('Failed to download workflow:', e)
    notify.error('下载失败')
  }
}
</script>

<template>
  <div class="params-view">
    <!-- 顶栏 -->
    <div class="params-topbar">
      <div class="topbar-left">
        <button class="topbar-btn back-btn" @click="goBack">
          <ArrowLeft :size="14" /> 返回模板
        </button>
        <div class="template-name-input">
          <input
            type="text"
            v-model="templateName"
            placeholder="模板名称"
            class="name-field"
          />
        </div>
      </div>
      <div class="topbar-center">
        <h3 class="topbar-title"><PencilRuler :size="16" /> 模板参数</h3>
      </div>
      <div class="topbar-right">
        <button class="topbar-btn reupload-btn" @click="resetWorkflow">
          <Upload :size="14" /> 重新上传
        </button>
        <button class="topbar-btn draft-btn" @click="openDraftPanel">
          <Clipboard :size="14" /> 草稿{{ draftList.length ? ` (${draftList.length})` : '' }}
        </button>
        <button class="topbar-btn save-btn" @click="handleSaveDraft">
          <Save :size="14" /> 保存草稿
        </button>
        <button class="topbar-btn publish-btn" @click="handlePublish">
          <Rocket :size="14" /> 发布
        </button>
      </div>
    </div>

    <!-- 上传入口 (无工作流时) -->
    <div v-if="!uploadedWorkflow" class="upload-entry">
      <div class="upload-card">
        <div class="upload-card-header">
          <h3 class="upload-title"><PencilRuler :size="18" /> 模板参数</h3>
          <span class="upload-subtitle">上传工作流 JSON，配置模板要暴露给用户的参数</span>
        </div>

        <!-- 探针选择 -->
        <div v-if="probes.length > 0" class="probe-row">
          <Monitor :size="14" class="probe-icon" />
          <select
            class="probe-sel"
            :value="selectedProbe"
            @change="selectedProbe = Number(($event.target as HTMLSelectElement).value) || null"
          >
            <option v-for="p in probes" :key="p.id" :value="p.id">
              {{ p.name || p.url }}
            </option>
          </select>
          <span
            class="probe-badge"
            :class="probes.find(p => p.id === selectedProbe)?.is_healthy ? 'online' : 'offline'"
          >
            {{ probes.find(p => p.id === selectedProbe)?.is_healthy ? '在线' : '离线' }}
          </span>
        </div>
        <div v-else class="probe-row muted">
          <AlertTriangle :size="14" /> 未配置 ComfyUI 实例，请先在设置中添加
        </div>

        <WorkflowUploader @upload="handleWorkflowUpload" />

        <div class="upload-secondary">
          <button class="secondary-btn" @click="openDraftPanel">
            <Clipboard :size="13" /> 加载已有草稿{{ draftList.length ? ` (${draftList.length})` : '' }}
          </button>
        </div>
      </div>
    </div>

    <!-- 主内容区 -->
    <div v-else class="params-main">
      <!-- 左侧: 模板信息 + 参数列表 -->
      <div class="params-left">
        <div class="panel-card">
          <TemplateInfoForm
            :template-name="templateName"
            @update:template-name="templateName = $event"
            :template-tags="templateTags"
            @update:template-tags="templateTags = $event"
            :template-description="templateDescription"
            @update:template-description="templateDescription = $event"
            :engine-scope="engineScope"
            @update:engine-scope="engineScope = $event"
            :media-type="mediaType"
            @update:media-type="mediaType = $event"
            :task-type="taskType"
            @update:task-type="taskType = $event"
            :model-family="modelFamily"
            @update:model-family="modelFamily = $event"
          />
        </div>

        <div class="panel-card params-list-card">
          <ParamConfigPanel
            :sorted-exposed-params="sortedExposedParams"
            :exposed-params="exposedParams"
            :hidden-params="hiddenParams"
            :grouped-params="groupedParams"
            :highlighted-node-id="highlightedNodeId"
            @show-all-hidden-params="showAllHiddenParams"
            @handle-param-click="handleParamClick"
            @hide-param="hideParam"
            @show-hidden-param="showHiddenParam"
            @add-param="addParam"
            @toggle-lock="toggleLockParam"
            @ai-suggest-names="() => {}"
          />
        </div>
      </div>

      <!-- 右侧: 工作流可视化 + 节点侧栏 -->
      <div class="params-right">
        <div class="workflow-preview" :class="{ 'with-panel': showNodePanel }">
          <div class="preview-header">
            <h3><Map :size="14" /> 工作流预览</h3>
            <div class="preview-tools">
              <button class="tool-btn" @click="openComfyUI">
                <ExternalLink :size="13" /> 在 ComfyUI 中打开
              </button>
              <button class="tool-btn" @click="downloadWorkflowFile">
                <Download :size="13" />
              </button>
              <button class="tool-btn" @click="toggleFullscreen">
                {{ isFullscreen ? '退出全屏' : '全屏' }}
              </button>
            </div>
          </div>

          <div class="preview-canvas" :class="{ fullscreen: isFullscreen }">
            <!-- VueFlow -->
            <div v-if="sortedNodes.length > 0" class="flow-container">
              <VueFlow
                :nodes="flowNodes"
                :edges="flowEdges"
                :node-types="nodeTypes as any"
                :fit-view-on-init="true"
                :min-zoom="0.2"
                :max-zoom="2"
                @node-click="onNodeClick"
              >
                <Background :pattern-color="'var(--color-border-card)'" :gap="16" />
                <Controls />
                <MiniMap />
              </VueFlow>
            </div>

            <!-- 占位 -->
            <div v-else class="canvas-placeholder">
              <AlertTriangle :size="16" />
              <span>暂无可视化数据</span>
            </div>
          </div>
        </div>

        <!-- 节点详情侧栏 -->
        <NodeParamSidebar
          :show="showNodePanel"
          :selected-node-info="selectedNodeInfo"
          :selected-node-visible-params="selectedNodeVisibleParams"
          :selected-node-hidden-params="selectedNodeHiddenParams"
          :selected-node-params="selectedNodeParams"
          @close="closeNodePanel"
          @hide-all-node-params="hideAllNodeParams"
          @show-all-node-params="showAllNodeParams"
          @hide-param-by-key="hideParamByKey"
          @show-hidden-param="showHiddenParam"
        />
      </div>
    </div>

    <!-- 草稿面板 -->
    <DraftPanelModal
      :show="showDraftPanel"
      :draft-list="draftList"
      @close="closeDraftPanel"
      @load="loadDraft"
      @delete="(id: number) => {
        notify.confirm('确认删除', '确定要删除这个草稿吗？').then(async (ok: boolean) => { if (ok) await deleteDraft(id) })
      }"
    />

    <!-- Loading 遮罩 -->
    <div v-if="loading" class="loading-overlay">
      <div class="loading-spinner" />
      <span>处理中...</span>
    </div>
  </div>
</template>

<style>
@import '@vue-flow/core/dist/style.css';
@import '@vue-flow/core/dist/theme-default.css';
@import '@vue-flow/controls/dist/style.css';
@import '@vue-flow/minimap/dist/style.css';
</style>

<style scoped>
.params-view {
  display: flex;
  flex-direction: column;
  height: 100%;
  background: var(--color-bg-primary);
  overflow: hidden;
}

/* ── Top Bar ── */
.params-topbar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 10px 16px;
  background: var(--color-surface-card);
  border-bottom: 1px solid var(--color-border-card);
  flex-shrink: 0;
  z-index: 10;
}

.topbar-left, .topbar-right {
  display: flex;
  align-items: center;
  gap: 8px;
}

.template-name-input .name-field {
  width: 200px;
  padding: 6px 12px;
  background: var(--color-surface-input);
  border: 1px solid var(--color-border-input);
  border-radius: 6px;
  color: var(--color-text-heading);
  font-size: 14px;
  font-weight: 500;
}

.template-name-input .name-field:focus {
  outline: none;
  border-color: var(--color-border-focus);
}

.topbar-title {
  display: flex;
  align-items: center;
  gap: 6px;
  margin: 0;
  font-size: 14px;
  color: var(--color-brand-primary);
  font-weight: 600;
}

.topbar-btn {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  padding: 7px 12px;
  border-radius: 6px;
  font-size: 12px;
  font-weight: 500;
  cursor: pointer;
  transition: all 0.15s;
  border: 1px solid transparent;
  white-space: nowrap;
}

.back-btn { background: var(--color-interact-hover); color: var(--color-text-body); border-color: var(--color-border-card); }
.reupload-btn { background: var(--color-status-warning-soft); color: var(--color-status-warning); border-color: var(--color-status-warning-border); }
.draft-btn { background: var(--color-status-info-soft); color: var(--color-status-info); border-color: var(--color-status-info-border); }
.save-btn { background: var(--color-status-purple-soft); color: var(--color-status-purple); border-color: var(--color-status-purple-border); }
.publish-btn { background: var(--color-brand-primary); color: var(--color-text-on-brand); }
.publish-btn:hover { filter: brightness(1.1); }
.topbar-btn:hover { transform: translateY(-1px); }

/* ── Upload Entry (no workflow) ── */
.upload-entry {
  flex: 1;
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 24px;
}

.upload-card {
  width: 100%;
  max-width: 520px;
  display: flex;
  flex-direction: column;
  gap: 20px;
  padding: 32px;
  background: var(--color-surface-card);
  border: 1px solid var(--color-border-card);
  border-radius: 12px;
  box-shadow: 0 2px 12px rgba(0,0,0,0.08);
}

.upload-card-header {
  text-align: center;
}

.upload-title {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 8px;
  margin: 0 0 6px;
  font-size: 18px;
  color: var(--color-text-heading);
  font-weight: 600;
}

.upload-subtitle {
  font-size: 13px;
  color: var(--color-text-muted);
}

/* probe selector inside upload card */
.probe-row {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 8px 12px;
  background: var(--color-surface-card-alt);
  border: 1px solid var(--color-border-card);
  border-radius: 8px;
  font-size: 13px;
}

.probe-row.muted {
  color: var(--color-text-muted);
}

.probe-icon {
  color: var(--color-brand-primary);
  flex-shrink: 0;
}

.probe-sel {
  flex: 1;
  padding: 4px 8px;
  background: var(--color-surface-input);
  border: 1px solid var(--color-border-input);
  border-radius: 4px;
  color: var(--color-text-heading);
  font-size: 13px;
}

.probe-badge {
  padding: 2px 8px;
  border-radius: 4px;
  font-size: 11px;
  font-weight: 500;
  flex-shrink: 0;
}

.probe-badge.online {
  background: var(--color-status-success-soft);
  color: var(--color-status-success);
}

.probe-badge.offline {
  background: var(--color-status-warning-soft);
  color: var(--color-status-warning);
}

/* secondary actions below uploader */
.upload-secondary {
  display: flex;
  gap: 10px;
  justify-content: center;
  padding-top: 4px;
}

.secondary-btn {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  padding: 8px 14px;
  border-radius: 6px;
  font-size: 12px;
  font-weight: 500;
  cursor: pointer;
  background: var(--color-surface-card-alt);
  border: 1px solid var(--color-border-card);
  color: var(--color-text-body);
  transition: all 0.15s;
}

.secondary-btn:hover {
  background: var(--color-interact-hover);
  border-color: var(--color-border-input);
}

/* ── Main Split ── */
.params-main {
  display: grid;
  grid-template-columns: 420px 1fr;
  gap: 12px;
  padding: 12px;
  flex: 1;
  min-height: 0;
  overflow: hidden;
}

.params-left {
  display: flex;
  flex-direction: column;
  gap: 12px;
  overflow-y: auto;
  min-height: 0;
  padding-right: 4px;
}

.panel-card {
  background: var(--color-surface-card);
  border: 1px solid var(--color-border-card);
  border-radius: 10px;
  box-shadow: 0 1px 4px rgba(0,0,0,0.1);
  overflow: hidden;
}

.params-list-card {
  flex: 1;
  display: flex;
  flex-direction: column;
  min-height: 0;
}

.params-right {
  display: flex;
  flex-direction: row;
  background: var(--color-surface-card);
  border: 1px solid var(--color-border-card);
  border-radius: 10px;
  overflow: hidden;
}

.workflow-preview {
  flex: 1;
  display: flex;
  flex-direction: column;
  min-width: 0;
}

.preview-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 8px 14px;
  background: var(--color-surface-card-alt);
  border-bottom: 1px solid var(--color-border-card);
  flex-shrink: 0;
}

.preview-header h3 { display: flex; align-items: center; gap: 6px; margin: 0; font-size: 13px; color: var(--color-brand-primary); }

.preview-tools { display: flex; gap: 6px; align-items: center; }

.tool-btn {
  display: inline-flex; align-items: center; gap: 5px;
  padding: 5px 10px; border-radius: 5px; font-size: 12px; cursor: pointer;
  background: var(--color-brand-primary-soft); border: 1px solid color-mix(in srgb, var(--color-brand-primary) 20%, transparent);
  color: var(--color-brand-primary); white-space: nowrap; transition: all 0.15s;
}

.tool-btn:hover { filter: brightness(1.05); }

.preview-canvas {
  flex: 1; position: relative; overflow: hidden;
  background: var(--color-surface-canvas);
}
.preview-canvas.fullscreen { position: fixed; inset: 0; z-index: 9999; border-radius: 0; }

.flow-container { width: 100%; height: 100%; }

.canvas-placeholder {
  display: flex; align-items: center; justify-content: center; gap: 6px;
  height: 100%; color: var(--color-text-muted); font-size: 13px;
}

/* ── Loading ── */
.loading-overlay {
  position: fixed; inset: 0; background: var(--color-bg-overlay);
  backdrop-filter: blur(4px); display: flex; flex-direction: column;
  align-items: center; justify-content: center; gap: 12px; z-index: 9999;
  font-size: 14px; color: var(--color-brand-primary); font-weight: 500;
}
.loading-spinner {
  width: 40px; height: 40px; border: 3px solid var(--color-border-card);
  border-top-color: var(--color-brand-primary); border-radius: 50%;
  animation: spin 0.8s linear infinite;
}
@keyframes spin { to { transform: rotate(360deg); } }
</style>
