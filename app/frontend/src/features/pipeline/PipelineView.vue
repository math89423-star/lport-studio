/**
 * 管线编辑器主页面 - 整合所有组件
 * 重构后的简化版本，职责：布局协调、状态管理、组件通信
 */

<template>
  <div class="pipeline-editor">
    <!-- 顶部工具栏 -->
    <Toolbar
      :is-executing="isExecuting"
      :is-processing="queue.isProcessing.value"
      :queue-count="queue.pendingCount.value + queue.runningCount.value"
      :can-undo="canUndo"
      :can-redo="canRedo"
      :zoom-level="zoomLevel"
      :execution-status="executionStatus"
      :is-dirty="isDirty"
      @run="runPipeline"
      @stop="stopExecution"
      @save="savePipeline"
      @load="loadPipeline"
      @export-json="exportJSON"
      @import-json="importJSON"
      @undo="undo"
      @redo="redo"
      @clear="clearCanvas"
      @auto-layout="autoLayout"
      @zoom-in="zoomIn"
      @zoom-out="zoomOut"
      @fit-view="fitView"
      @refresh-nodes="loadPlugins"
      @help="showHelp"
      @settings="showSettings"
      @save-as-template="saveAsTemplate"
      @load-template="loadTemplate"
      @static-review="openStaticReview"
      @ai-assistant="toggleAIWorkspace"
    />

    <!-- 画布标签栏 -->
    <PipelineTabBar
      :tabs="tabs"
      :active-tab-id="activeTabId"
      :queue-items="queue.items.value"
      :is-dirty="isDirty"
      @switch-tab="switchTab"
      @close-tab="closeTab"
    />

    <!-- 主内容区 -->
    <div class="editor-container">
      <!-- 左侧：节点库 -->
      <PipelineNodePalette
        :nodes="allNodesFlat"
        @add-node="addNodeWithHistory"
        @drag-start="onNodeDragStart"
      />

      <!-- 中间：画布区域 -->
      <PipelineCanvas
        v-model:nodes="nodes"
        v-model:edges="edges"
        :readonly="false"
        :breakpoint-node-ids="breakpointNodeIds"
        :breakpoint-loading-node-ids="breakpointLoadingIds"
        :checkpoint-available-node-ids="checkpointAvailableNodeIds"
        @node-click="onNodeClick"
        @pane-click="onPaneClick"
        @node-delete="onNodeDelete"
        @node-duplicate="duplicateNodeWithHistory"
        @toggle-pin="onTogglePin"
        @toggle-output="onToggleOutput"
        @drop-node="addNodeWithHistory"
        @node-rename="onNodeRename"
        @node-drag-start="pushHistory(snapshotState())"
        @update-param="onUpdateParam"
        @highlight-param="onHighlightParam"
        @navigate="onNavigate"
        @show-topology="onShowTopology"
        @toggle-breakpoint="onToggleBreakpoint"
        @inspect-checkpoint="(nodeId: string) => {
          const runId = getActiveRunId()
          if (runId) {
            const tab = activeTab
            const qid = tab?.type === 'queue' ? tab.queueItemId : undefined
            checkpointInspector.openInspector(runId, nodeId, qid)
          }
        }"
      />

      <!-- 右侧：双页签停靠容器 (属性 / AI 助手) -->
      <RightDockContainer
        ref="rightDockRef"
        :selected-node="selectedNode"
        :highlighted-param="highlightedParam"
        :pipeline-context="pipelineContext"
        @update-params="updateNodeParams"
        @toggle-pin="onTogglePinFromPanel"
        @toggle-output="onToggleOutputFromPanel"
        @update-meta="updateNodeMeta"
        @update-param-sources="updateNodeParamSources"
        @focus-node="onFocusNode"
        @apply-changes="updateNodeParams"
        @apply-blueprint="onApplyBlueprint"
      />

      <!-- 工作流拓扑全屏覆盖层 -->
      <WorkflowTopologyOverlay
        v-model:visible="topologyDrawerVisible"
        :canvas-node-id="topologyCanvasNodeId"
        :workflow-template-id="topologyTemplateId"
        :canvas-node-data="topologyNodeData"
        @update-param="onUpdateParam"
      />

      <!-- 检查点视察/编辑覆盖层 Phase 3+4 -->
      <CheckpointInspectorOverlay
        v-model:visible="checkpointInspector.overlayVisible.value"
        :run-id="checkpointInspector.inspectRunId.value"
        :node-id="checkpointInspector.inspectNodeId.value"
        :queue-item-id="checkpointInspector.inspectQueueItemId.value"
        :checkpoint-data="checkpointInspector.checkpointData.value"
        :base-revision="checkpointInspector.baseRevision.value"
        :edit-values="checkpointInspector.editValues.value"
        :original-values="checkpointInspector.originalValues.value"
        :is-loading="checkpointInspector.isLoading.value"
        :is-saving="checkpointInspector.isSaving.value"
        :is-rerunning="checkpointInspector.isRerunning.value"
        :load-error="checkpointInspector.loadError.value"
        :save-error="checkpointInspector.saveError.value"
        :field-errors="checkpointInspector.fieldErrors.value"
        :save-warnings="checkpointInspector.saveWarnings.value"
        :stale-nodes="checkpointInspector.staleNodes.value"
        :dirty-count="checkpointInspector.dirtyCount.value"
        :has-changes="checkpointInspector.hasChanges.value"
        :editable-fields="checkpointInspector.editableFields.value"
        :fields-by-scope="checkpointInspector.fieldsByScope.value"
        :downstream-impact="checkpointInspector.downstreamImpact.value"
        @save="onCheckpointSave"
        @rerun="onCheckpointRerun"
        @close="checkpointInspector.closeInspector()"
        @retry="checkpointInspector.loadCheckpointData()"
        @update-field="(jsonPath: string, v: any) => checkpointInspector.updateField(jsonPath, v)"
        @reset-field="(jsonPath: string) => checkpointInspector.resetField(jsonPath)"
      />

      <!-- Phase A 静态审查全屏覆盖层 -->
      <StaticReviewOverlay
        :visible="reviewPanelVisible"
        :session="reviewSession"
        :loading="reviewLoading"
        :error="reviewError"
        @close="closeStaticReview"
        @refresh="openStaticReview"
        @yes="onReviewYes"
        @no="onReviewNo"
        @other="onReviewOther"
      />
    </div>

    <!-- 草稿离开确认对话框 -->
    <DraftConfirmModal
      :is-open="showDraftConfirm"
      :node-count="draftInfo.nodeCount"
      :edge-count="draftInfo.edgeCount"
      :last-saved-at="draftInfo.lastSavedAt"
      @save-leave="onSaveAndLeave"
      @discard="onDiscardAndLeave"
      @cancel="onCancelLeave"
    />

    <!-- 底部：队列面板 -->
    <QueuePanel
      v-model:expanded="queuePanelExpanded"
      :items="queue.items.value"
      :active-item-id="queue.activeItemId.value"
      :is-processing="queue.isProcessing.value"
      @update:active-item-id="onQueueSelectItem"
      @open-tab="openQueueTab"
      @cancel="onQueueCancel"
      @pause="onQueuePause"
      @resume="onQueueResume"
      @remove="onQueueRemove"
      @clear-completed="onQueueClearCompleted"
      @retry="onQueueRetry"
      @export-result="onQueueExportResult"
      @inspect-checkpoint="onInspectCheckpoint"
      @resume-execution="onResumeExecution"
      @rerun-node="onRerunNode"
      @force-rerender="onForceRerender"
      @abort-execution="onAbortExecution"
    />
  </div>
</template>

<script setup lang="ts">
import { safeLocalStorage } from '@/core/utils/safeLocalStorage'
import { ref, computed, onMounted, watch, h, provide, nextTick } from 'vue'
import { onBeforeRouteLeave } from 'vue-router'
import { useVueFlow } from '@vue-flow/core'
import Toolbar from './components/Toolbar.vue'
import PipelineNodePalette from './components/PipelineNodePalette.vue'
import PipelineCanvas from './components/PipelineCanvas.vue'
import RightDockContainer from './components/RightDockContainer.vue'
import QueuePanel from './components/QueuePanel.vue'
import PipelineTabBar from './components/PipelineTabBar.vue'
import DraftConfirmModal from './components/DraftConfirmModal.vue'
import WorkflowTopologyOverlay from './components/WorkflowTopologyOverlay.vue'
import CheckpointInspectorOverlay from './components/CheckpointInspectorOverlay.vue'
import StaticReviewOverlay from '@/components/static-review/StaticReviewOverlay.vue'
import { usePipeline } from './composables/usePipeline'
import { usePipelineQueue } from './composables/usePipelineQueue'
import { usePipelineKeyboard, usePipelineClipboard } from './composables/usePipelineKeyboard'
import type { BlueprintMutations } from '@/shared/copilot/types'
import { signRecord, recordsEqualLite } from './composables/useNodeSignature'
import { usePipelinePersistence } from './composables/usePipelinePersistence'
import { usePipelineTabs } from './composables/usePipelineTabs'
import { useCheckpointInspector } from './composables/useCheckpointInspector'
import { useStaticReview } from '@/composables/useStaticReview'
import { useSettings } from '@/features/settings/composables/useSettings'
import { createBreakpoint, deleteBreakpoint, fetchBreakpoints, fetchWorkflowRun } from './api/pipelineApi'
import { autoLayoutNodes } from './composables/useAutoLayout'
import { useHistory } from './composables/useHistory'
import { useToast } from '@/core/composables/useToast'
import { PIPELINE_LOAD_TARGET_KEY } from '@/features/templates/types'
import { useWorkflowLibrary } from '@/features/templates/composables/useWorkflowLibrary'
import { useDialog } from 'naive-ui'
import { XCircle, StopCircle } from 'lucide-vue-next'

const { info: toastInfo, error: toastError } = useToast()
const { loadAIConfigs, loadVLMConfigs } = useSettings()
const dialog = useDialog()
const wfLibrary = useWorkflowLibrary()

const {
  availableNodes,
  selectedNode,
  executionResult,
  isExecuting,
  loadPlugins,
  addNodeToCanvas,
  duplicateNode,
  duplicateSubgraph,
  deleteNodes,
  deleteSelected,
  clearCanvas: clearPipelineCanvas
} = usePipeline()

const {
  findNode,
  updateNode,
  fitView: vueFlowFitView,
  setCenter: vueFlowSetCenter,
  zoomIn: vueFlowZoomIn,
  zoomOut: vueFlowZoomOut,
  getSelectedNodes,
  getNodes: getAllNodes,
  getEdges,
  addSelectedNodes,
  removeSelectedNodes,
  addEdges: vueFlowAddEdges,
  removeEdges: vueFlowRemoveEdges,
  setNodes: vueFlowSetNodes,
  setEdges: vueFlowSetEdges,
  viewport: vfViewport
} = useVueFlow()

interface ExecutionStatus {
  type: 'running' | 'success' | 'error'
  icon: any
  text: string
}

// 队列 — 执行完成后自动回填结果到草稿节点
const queue = usePipelineQueue({
  onItemCompleted: (item) => {
    backfillDraftResults(item as any)
  },
  onItemsRestored: (restoredItems) => {
    for (const item of restoredItems) {
      if (item.status === 'completed' || item.status === 'failed') {
        backfillDraftResults(item as any)
      }
    }
  },
})

// 多标签画布
const {
  draftNodes,
  draftEdges,
  tabs,
  activeTabId,
  activeTab,
  nodes,
  edges,
  isTabSwitching,
  switchTab: _switchTab,
  closeTab,
  openQueueTab,
  addQueueTab,
  backfillDraftResults,
} = usePipelineTabs(queue)

const viewportCache = new Map<string, { x: number; y: number; zoom: number }>()

function switchTab(tabId: string) {
  if (tabId === activeTabId.value) return
  // Save current viewport before leaving this tab
  if (vfViewport.value) {
    viewportCache.set(activeTabId.value, {
      x: vfViewport.value.x,
      y: vfViewport.value.y,
      zoom: vfViewport.value.zoom
    })
  }
  _switchTab(tabId)
  selectedNode.value = null
  // Restore target tab's viewport (or fitView as fallback)
  const cached = viewportCache.get(tabId)
  if (cached) {
    // VueFlow viewport is reactive — assign directly
    vfViewport.value = { ...cached }
  }
}

const queuePanelExpanded = ref(false)
const topologyDrawerVisible = ref(false)
const topologyCanvasNodeId = ref('')
const topologyTemplateId = ref('')
const rightDockRef = ref<InstanceType<typeof RightDockContainer> | null>(null)


// Pipeline 上下文 (供 ChatWorkspace 展示 + LLM 注入)
const MAX_NODE_SUMMARY = 30
const pipelineContext = computed(() => {
  const allNodes = nodes.value
  const truncated = allNodes.length > MAX_NODE_SUMMARY
  const headNodes = allNodes.slice(0, MAX_NODE_SUMMARY)
  const nodeSummary = headNodes.map((n: any) => {
    const label = n.data?.label || n.data?.nodeType || n.type || '未命名节点'
    return `${n.id} [${label}]`
  }).join(', ')

  const selNodes = getSelectedNodes.value as any[]
  const selectedLabel = selNodes.length > 0
    ? selNodes.map((n: any) => {
        const label = n.data?.label || n.data?.nodeType || n.type || n.id
        return `${n.id} [${label}]`
      }).join(', ')
    : '无'

  // 连线列表 (每行一条: source:handle → target:handle)
  const edgeList = edges.value.length > 0
    ? edges.value.map((e: any) => {
        const src = e.sourceHandle ? `${e.source}:${e.sourceHandle}` : e.source
        const tgt = e.targetHandle ? `${e.target}:${e.targetHandle}` : e.target
        return `${src} → ${tgt}`
      }).join('\n')
    : '(无线)'

  return {
    nodeCount: allNodes.length,
    edgeCount: edges.value.length,
    edgeList,
    selectedNodes: selectedLabel,
    nodeSummary: nodeSummary + (truncated ? ` ...(共${allNodes.length}个节点, 已截断)` : ''),
    truncated,
    pipelineId: 'pipeline_view',
  }
})

const topologyNodeData = computed(() => {
  if (!topologyCanvasNodeId.value) return null
  const node = getAllNodes.value.find((n: any) => n.id === topologyCanvasNodeId.value)
  return node?.data ?? null
})
const { canUndo, canRedo, push: pushHistory, undo: undoHistory, redo: redoHistory, reset: resetHistory } = useHistory()
const zoomLevel = ref(100)
const executionStatus = ref<ExecutionStatus | null>(null)
const highlightedParam = ref<string | null>(null)

// 🔧 用于存储恢复函数的 ref
const restoreFunction = ref<(() => void) | null>(null)

// ── Phase 6: 断点状态 ──
// 草稿节点断点集（runPipeline 时同步到后端）
const breakpointNodeIds = ref<Set<string>>(new Set())
const breakpointLoadingIds = ref<Set<string>>(new Set())

/** 当前活跃队列 tab 中哪些节点可用于 checkpoint 审查（paused 状态下的 pausedNodeId） */
const checkpointAvailableNodeIds = computed(() => {
  const tab = activeTab.value
  if (tab?.type !== 'queue' || !tab.queueItemId) return new Set<string>()
  const item = queue.items.value.find(i => i.id === tab.queueItemId)
  if (!item || item.status !== 'paused' || !item.pausedNodeId) return new Set<string>()
  // 任何节点都可以被审查，但特别标记 pausedNodeId
  // 返回所有节点 ID（让用户审查任何节点的 checkpoint）
  return new Set(item.nodes.map((n: any) => n.id))
})

// 获取当前活跃 run 的 runId（queue tab 才有）
function getActiveRunId(): string | null {
  const tab = activeTab.value
  if (tab?.type !== 'queue' || !tab.queueItemId) return null
  const item = queue.items.value.find(i => i.id === tab.queueItemId)
  return item?.runId ?? null
}

// 为队列 tab 的当前 run 加载断点
async function syncBreakpointsForActiveRun() {
  const tab = activeTab.value
  if (tab?.type === 'queue' && tab.queueItemId) {
    const item = queue.items.value.find(i => i.id === tab.queueItemId)
    if (item?.runId) {
      const bps = await queue.loadBreakpoints(item.runId)
      breakpointNodeIds.value = new Set(bps)
    }
  }
}

async function onToggleBreakpoint(nodeId: string) {
  const wasActive = breakpointNodeIds.value.has(nodeId)

  // 1. 乐观更新本地 Set（草稿/队列 tab 通用）
  const next = new Set(breakpointNodeIds.value)
  if (wasActive) {
    next.delete(nodeId)
  } else {
    next.add(nodeId)
  }
  breakpointNodeIds.value = next

  // 1a. 同步写入 node.data 以触发 VueFlow 渲染
  const curNodes = nodes.value
  const nodeIdx = curNodes.findIndex((n: any) => n.id === nodeId)
  if (nodeIdx >= 0) {
    const updated = [...curNodes]
    updated[nodeIdx] = {
      ...updated[nodeIdx],
      data: { ...updated[nodeIdx].data, _hasBreakpoint: !wasActive },
    }
    nodes.value = updated
  }

  // 2. 如果当前是队列 tab 且有活跃 run，同步到后端
  const runId = getActiveRunId()
  if (!runId) {
    // 草稿模式：仅本地记录，执行时批量同步
    toastInfo(wasActive ? '已移除断点 (执行时生效)' : '已设置断点 (执行时生效)')
    return
  }

  breakpointLoadingIds.value = new Set([...breakpointLoadingIds.value, nodeId])
  try {
    if (wasActive) {
      // 查询断点 ID 后删除
      const allBps = await fetchBreakpoints(runId)
      const bp = allBps.find((b: any) => b.node_id === nodeId && b.active)
      if (bp) {
        await deleteBreakpoint(runId, bp.id)
      }
    } else {
      await createBreakpoint(runId, nodeId)
    }
    toastInfo(wasActive ? '已移除节点断点' : `已设置节点断点 #${nodeId.slice(-6)}`)
  } catch (e: any) {
    // 失败回滚
    breakpointNodeIds.value = wasActive
      ? new Set([...breakpointNodeIds.value, nodeId])
      : new Set([...breakpointNodeIds.value].filter(id => id !== nodeId))
    toastError(`断点操作失败: ${e?.message || '未知错误'}`)
  } finally {
    const s = new Set(breakpointLoadingIds.value)
    s.delete(nodeId)
    breakpointLoadingIds.value = s
  }
}

// ── Phase 3+4: Checkpoint Inspector ──
const checkpointInspector = useCheckpointInspector()

// ── Phase A: Static Review ──
const {
  session: reviewSession,
  loading: reviewLoading,
  error: reviewError,
  createReview,
  decide: decideReview,
  clear: clearReview,
} = useStaticReview()

const reviewPanelVisible = ref(false)

async function openStaticReview() {
  const runId = getActiveRunId()
  if (!runId) {
    toastError('请先执行管线或选择一个已执行的队列项')
    return
  }
  reviewPanelVisible.value = true
  await createReview(runId)
}

function closeStaticReview() {
  reviewPanelVisible.value = false
  clearReview()
}

// ── AI 助手 dock ──
function toggleAIWorkspace() {
  rightDockRef.value?.toggleAITab()
}

function onFocusNode(nodeId: string) {
  if (!nodeId) return
  const node = findNode(nodeId)
  if (!node) return
  selectedNode.value = {
    id: node.id,
    type: node.data?.nodeType || node.type,
    position: node.position,
    data: node.data,
  }
  vueFlowSetCenter(node.position.x, node.position.y, { zoom: 1.5, duration: 300 })
}

async function onReviewYes(proposalId: string) {
  await decideReview(proposalId, 'yes')
  checkStaleProposals()
  await refreshQueueTabAfterDecision()
}

function onReviewNo(proposalId: string) {
  decideReview(proposalId, 'no')
}

async function onReviewOther(proposalId: string, ops: any[]) {
  await decideReview(proposalId, 'other', ops)
  checkStaleProposals()
  await refreshQueueTabAfterDecision()
}

// F3: 决策后提示过时提案
function checkStaleProposals() {
  if (!reviewSession.value) return
  const staleCount = reviewSession.value.proposals.filter(
    (p: any) => p.decision === 'stale',
  ).length
  if (staleCount > 0) {
    toastInfo(
      `已有 ${staleCount} 条其他提案因本次决策变为失效，其余提案的决策将不被接受——如需重新决策请点击"重新审查"`,
    )
  }
}

// F4: yes/other 决策后刷新队列 tab 的节点参数
async function refreshQueueTabAfterDecision() {
  const tab = activeTab.value
  if (tab?.type !== 'queue' || !tab.queueItemId) return
  const item = queue.items.value.find(i => i.id === tab.queueItemId)
  if (!item?.runId) return
  try {
    const run = await fetchWorkflowRun(item.runId)
    if (!run || !run.nodes_json) return
    // 合并后端最新 nodes_json 中的 params 到队列项的节点
    item.nodes = item.nodes.map((n: any) => {
      const runNode = run.nodes_json!.find((rn: any) => rn.id === n.id)
      if (!runNode?.data?.params) return n
      return {
        ...n,
        data: {
          ...n.data,
          params: { ...n.data.params, ...runNode.data.params },
        },
      }
    })
  } catch (e) {
    console.warn('Failed to refresh queue tab after review decision:', e)
  }
}

function onInspectCheckpoint(itemId: string) {
  const item = queue.items.value.find(i => i.id === itemId)
  if (!item || !item.runId || !item.pausedNodeId) return
  checkpointInspector.openInspector(item.runId, item.pausedNodeId, itemId)
}

async function onCheckpointSave() {
  const result = await checkpointInspector.saveEdit()
  if (result) {
    toastInfo(`检查点已更新，${result.stale_count} 个下游节点已标记为 stale`)
    await syncBreakpointsForActiveRun()
    checkpointInspector.closeInspector()
  }
}

async function onCheckpointRerun() {
  const result = await checkpointInspector.rerunNode()
  if (result) {
    toastInfo(`节点 ${result.node_id} + ${result.stale_count} 个下游已标记 stale，正在续跑...`)
    const qItemId = checkpointInspector.inspectQueueItemId.value
    if (qItemId) {
      queue.resumeExecution(qItemId)
    }
    checkpointInspector.closeInspector()
  }
}

// 供 canvas 节点使用的 inspect 回调
provide('inspectCheckpointNode', (nodeId: string) => {
  const runId = getActiveRunId()
  if (runId) {
    const tab = activeTab.value
    const queueItemId = tab?.type === 'queue' ? tab.queueItemId : undefined
    checkpointInspector.openInspector(runId, nodeId, queueItemId)
  }
})

// 🔧 持久化：自动保存和恢复工作流
const { clearPipelineState, saveDraftExplicit, hasUnsavedChanges, getDraftInfo, isDirty } = usePipelinePersistence(draftNodes, draftEdges, {
  autoSave: true,
  onPaneReady: (restoreFn) => {
    // 在 VueFlow 完全初始化后恢复数据
    restoreFunction.value = restoreFn
  }
})

// 草稿离开确认
const showDraftConfirm = ref(false)
const pendingNavigation = ref<((path?: any) => void) | null>(null)

onBeforeRouteLeave((_to, _from, next) => {
  if (hasUnsavedChanges()) {
    pendingNavigation.value = next
    showDraftConfirm.value = true
    next(false)  // 用 next(false) 取消导航，不能用 return false
    return
  }
  next()
})

const draftInfo = computed(() => getDraftInfo())

function onSaveAndLeave() {
  saveDraftExplicit()
  showDraftConfirm.value = false
  pendingNavigation.value?.()
  pendingNavigation.value = null
}

function onDiscardAndLeave() {
  clearPipelineState()
  showDraftConfirm.value = false
  pendingNavigation.value?.()
  pendingNavigation.value = null
}

function onCancelLeave() {
  showDraftConfirm.value = false
  pendingNavigation.value = null
}

// 所有节点（内置 + 插件 + 参数单 + 工作流模板）
const allNodesFlat = computed(() => availableNodes.value)

// 剪贴板 (支持子图+连线)
const { copySubgraph, pasteSubgraph, resetOffset } = usePipelineClipboard()

// 🔧 性能优化：使用节流和快照比较，避免频繁触发
// 关键：比较签名会跳过 image dataUrl 这类大字段，防止 base64 反复 stringify 把主线程卡死
let lastEdgesSnapshot = ''
let lastNodesParamsSnapshot = ''
let lastSelectedDataSnapshot = ''
let updateTimer: number | null = null

// 节流更新函数（防抖 100ms）
const throttledUpdate = () => {
  if (updateTimer) clearTimeout(updateTimer)
  updateTimer = window.setTimeout(() => {
    updateConnectedInputs(edges.value)
    updateTimer = null
  }, 100)
}

// 监听连线变化
watch(edges, (newEdges: any[]) => {
  // 连线结构稳定字段即可，不涉及任何大字段
  let snap = ''
  for (const e of newEdges) {
    snap += `${e.id}|${e.source}>${e.target}|${e.sourceHandle || ''}>${e.targetHandle || ''};`
  }

  if (snap === lastEdgesSnapshot) return
  lastEdgesSnapshot = snap
  throttledUpdate()
}, { flush: 'post' })

// 🔧 只监听节点参数变化，使用 signRecord 跳过 dataUrl 等大字段
watch(() => {
  const parts: string[] = []
  for (const n of (nodes.value as any[])) {
    parts.push(n.id)
    parts.push(signRecord(n.data?.params))
    parts.push(signRecord(n.data?.result))
  }
  return parts.join('')
}, (newSnapshot) => {
  if (newSnapshot === lastNodesParamsSnapshot) return
  lastNodesParamsSnapshot = newSnapshot
  throttledUpdate()
}, { flush: 'post' })

// 🔧 监听选中节点的数据变化（同样走签名路径）
watch(() => {
  if (!selectedNode.value) return ''
  const node = getAllNodes.value.find((n: any) => n.id === selectedNode.value!.id)
  if (!node) return ''
  const d = (node as any).data || {}
  return [
    signRecord(d.params),
    signRecord(d.connectedInputs),
    signRecord(d.result),
    d.label || '',
    d.status || ''
  ].join('')
}, (newDataStr) => {
  if (!selectedNode.value || !newDataStr) return
  if (newDataStr === lastSelectedDataSnapshot) return
  lastSelectedDataSnapshot = newDataStr
  const node = getAllNodes.value.find((n: any) => n.id === selectedNode.value!.id)
  if (node) {
    selectedNode.value = {
      ...selectedNode.value,
      data: (node as any).data
    }
  }
}, { flush: 'post' })

// 🔧 性能优化：批量更新节点，减少响应式触发次数
function updateConnectedInputs(currentEdges: any[]) {
  const allNodes = getAllNodes.value as any[]
  const updates: Array<{ id: string; data: any }> = []

  // 为每个节点构建连线输入映射
  allNodes.forEach(node => {
    const connectedInputs: Record<string, any> = {}

    // 找到所有连接到此节点的边
    const incomingEdges = currentEdges.filter(edge => edge.target === node.id)

    incomingEdges.forEach(edge => {
      const sourceNode = findNode(edge.source)
      if (!sourceNode) return

      const sourceData = sourceNode.data as any
      const targetHandle = edge.targetHandle // 目标参数名
      const sourceHandle = edge.sourceHandle // 源输出名

      // 获取源节点的输出值
      let sourceValue: any

      // 如果源节点有执行结果，使用结果中的值
      if (sourceData.result && sourceHandle) {
        sourceValue = sourceData.result[sourceHandle]
      }
      // 否则，如果源节点是参数单节点，使用其 params 值
      else if (sourceData.category === 'param_schema' && sourceHandle) {
        sourceValue = sourceData.params?.[sourceHandle]
      }
      // 否则，使用源节点的 params 中对应的值
      else if (sourceHandle) {
        sourceValue = sourceData.params?.[sourceHandle]
      }

      if (targetHandle && sourceValue !== undefined) {
        connectedInputs[targetHandle] = sourceValue
      }
    })

    // 只在 connectedInputs 真正变化时才收集更新
    const oldConnectedInputs = node.data.connectedInputs || {}
    // 关键：用 recordsEqualLite 做签名级比较，避免 dataUrl 对象身份变化就触发一次无效更新
    const hasChanged = !recordsEqualLite(connectedInputs, oldConnectedInputs)

    // 自动 pin 已连线的参数（有连线时必须暴露端口，防止"看不见的线"）
    let pinnedParams: string[] | null = null
    const connectedKeys = Object.keys(connectedInputs)
    if (connectedKeys.length > 0) {
      const currentPinned = (node.data as any).pinnedParams || []
      const missing = connectedKeys.filter(k => !currentPinned.includes(k))
      if (missing.length > 0) {
        pinnedParams = [...currentPinned, ...missing]
      }
    }

    const dataChanged = hasChanged || pinnedParams !== null

    if (dataChanged) {
      const patch: any = { ...node.data, connectedInputs }
      if (pinnedParams !== null) patch.pinnedParams = pinnedParams
      updates.push({ id: node.id, data: patch })
    }
  })

  // 🔧 批量更新，减少响应式触发
  updates.forEach(({ id, data }) => {
    updateNode(id, { data })
  })
}

// 快捷键
usePipelineKeyboard({
  onDelete: () => { pushHistory(snapshotState()); deleteSelected() },
  onUndo: () => undo(),
  onRedo: () => redo(),
  onEscape: () => {
    removeSelectedNodes(getSelectedNodes.value as any)
    selectedNode.value = null
  },
  onDuplicate: () => {
    const sel = getSelectedNodes.value as any[]
    if (sel.length <= 1) {
      sel.forEach(n => duplicateNode(n.id))
    } else {
      duplicateSubgraph(sel, edges.value)
    }
  },
  onCopy: () => {
    const sel = getSelectedNodes.value as any[]
    if (sel.length) {
      resetOffset()  // 新复制时重置粘贴偏移
      copySubgraph(sel, edges.value)
    }
  },
  onPaste: () => {
    pasteSubgraph(
      (type, position, params) => {
        const created = addNodeToCanvas(type, position)
        if (created && params) {
          const next = findNode(created.id)
          if (next) next.data = { ...next.data, params: { ...params } }
        }
        return created
      },
      (edgeData) => {
        vueFlowAddEdges([{
          id: `e-${edgeData.source}-${edgeData.sourceHandle ?? ''}-${edgeData.target}-${edgeData.targetHandle ?? ''}-${Date.now()}`,
          source: edgeData.source,
          target: edgeData.target,
          sourceHandle: edgeData.sourceHandle ?? undefined,
          targetHandle: edgeData.targetHandle ?? undefined,
          type: 'smoothstep',
          animated: true,
        }])
      },
    )
  },
  onSelectAll: () => {
    addSelectedNodes(getAllNodes.value as any)
  },
  onRun: () => runPipeline(),
  onSave: () => savePipeline(),
  onNavigateUpstream: () => navigateUpstream(),
  onNavigateDownstream: () => navigateDownstream(),
  onToggleAI: () => toggleAIWorkspace(),
  onDisconnectBoundary: () => {
    const sel = getSelectedNodes.value as any[]
    if (sel.length < 1) return
    const selectedIds = new Set(sel.map((n: any) => n.id))
    const allEdges = getEdges.value as any[]
    const toRemove = allEdges.filter(
      (e: any) => selectedIds.has(e.source) !== selectedIds.has(e.target)
    )
    if (toRemove.length > 0) {
      vueFlowRemoveEdges(toRemove.map((e: any) => e.id))
      toastInfo(`已断开 ${toRemove.length} 条边界连线`)
    }
  },
})

// 节点点击
function onNodeClick(node: any) {
  selectedNode.value = {
    id: node.id,
    type: node.data.nodeType || node.type,
    position: node.position,
    data: node.data
  }
  // 节点参数按需出现：选中节点才展开右侧属性页，平时把宽度留给画布
  rightDockRef.value?.openDock('properties')
  // 每次打开配置面板时刷新插件 schema，确保下拉选项（如 llm_config_id）是最新的
  loadPlugins()
}

// 画布空白处点击
function onPaneClick() {
  selectedNode.value = null
}

// 节点删除
function onNodeDelete(id: string) {
  pushHistory(snapshotState())
  deleteNodes([id])
}

function addNodeWithHistory(type: string, position?: { x: number; y: number }) {
  pushHistory(snapshotState())
  return addNodeToCanvas(type, position)
}

function duplicateNodeWithHistory(id: string) {
  pushHistory(snapshotState())
  duplicateNode(id)
}

// 节点重命名
function onNodeRename(nodeId: string, newName: string) {
  const node = findNode(nodeId)
  if (!node) return

  // 只更新画布上的显示名称，不影响节点库中的原始定义
  updateNode(nodeId, {
    data: {
      ...node.data,
      label: newName
    }
  })

  // 同步更新 selectedNode
  if (selectedNode.value && selectedNode.value.id === nodeId) {
    selectedNode.value = {
      ...selectedNode.value,
      data: {
        ...selectedNode.value.data,
        label: newName
      }
    }
  }
}

// 切换参数暴露状态
function onTogglePin(nodeId: string, paramName: string) {
  const node = findNode(nodeId)
  if (!node) return

  // 有连线时禁止取消暴露
  const connectedInputs = (node.data as any).connectedInputs || {}
  if (connectedInputs[paramName] !== undefined) return

  const pinnedParams = (node.data as any).pinnedParams || []
  const index = pinnedParams.indexOf(paramName)

  if (index > -1) {
    pinnedParams.splice(index, 1)
    const params = { ...(node.data as any).params }
    const input = (node.data as any).inputs?.find((inp: any) => inp.name === paramName)
    if (input && input.default !== undefined) {
      params[paramName] = input.default
    } else {
      delete params[paramName]
    }
    node.data = {
      ...node.data,
      pinnedParams: [...pinnedParams],
      params
    }
  } else {
    pinnedParams.push(paramName)
    node.data = {
      ...node.data,
      pinnedParams: [...pinnedParams]
    }
  }
}

// 切换输出端口 pin 状态（对称于 onTogglePin）
function onToggleOutput(nodeId: string, portName: string) {
  const node = findNode(nodeId)
  if (!node) return

  const pinnedOutputs: string[] = (node.data as any).pinnedOutputs || []
  const index = pinnedOutputs.indexOf(portName)

  if (index > -1) {
    pinnedOutputs.splice(index, 1)
  } else {
    pinnedOutputs.push(portName)
  }
  node.data = {
    ...node.data,
    pinnedOutputs: [...pinnedOutputs]
  }
}

// 从属性面板切换参数暴露状态
function onTogglePinFromPanel(paramName: string) {
  if (!selectedNode.value) return
  onTogglePin(selectedNode.value.id, paramName)
}

// 从属性面板切换输出端口暴露状态
function onToggleOutputFromPanel(portName: string) {
  if (!selectedNode.value) return
  onToggleOutput(selectedNode.value.id, portName)
}

// 更新节点参数（来自 NodeParamForm）
function updateNodeParams(params: Record<string, any>) {
  if (!selectedNode.value) return
  const id = selectedNode.value.id
  const inputs = selectedNode.value.data?.inputs || []

  // 🔧 同步更新 inputs 中对应参数的 portType（特殊处理 comfyui_instance_id）
  const updatedInputs = inputs.map((inp: any) => {
    if (inp.name === 'comfyui_instance_id' && params.hasOwnProperty('comfyui_instance_id')) {
      return {
        ...inp,
        portType: 'instance',
        type: 'string'
      }
    }
    return inp
  })

  const nextData = {
    ...selectedNode.value.data,
    params,
    inputs: updatedInputs
  }
  selectedNode.value = { ...selectedNode.value, data: nextData }
  const node = findNode(id)
  if (node) {
    updateNode(id, { data: nextData })
  }

  // 🔧 移除这行，避免无限循环
  // updateConnectedInputs(edges.value)
}

// 更新节点 paramSources（provider 选择持久化）
function updateNodeParamSources(sources: Record<string, string>) {
  if (!selectedNode.value) return
  const id = selectedNode.value.id
  const node = findNode(id)
  if (!node) return
  const nextData = { ...node.data, paramSources: sources }
  updateNode(id, { data: nextData })
  selectedNode.value = { ...selectedNode.value, data: nextData }
}

// ★ AI 副驾拓扑变更应用 (::blueprint)
function onApplyBlueprint(mutations: BlueprintMutations) {
  pushHistory(snapshotState())  // 整包操作一个撤销点

  // 顺序: 删节点 → 加节点 → 改参数 → 加边 → 断点 → 删边

  // 1. 删除节点
  if (mutations.remove_nodes?.length) {
    deleteNodes(mutations.remove_nodes)
  }

  // 2. 添加节点 (建立 _tempId → realId 映射)
  const nodeIdMap: Record<string, string> = {}
  if (mutations.add_nodes?.length) {
    for (const spec of mutations.add_nodes) {
      const created = addNodeToCanvas(spec.type, spec.position)
      if (!created) continue
      // 建立临时 ID 映射 (LLM 侧的 _tempId → 真实生成 ID)
      const tempId = (spec as any)._tempId || spec.type
      nodeIdMap[tempId] = created.id
      // 应用初始参数和标签
      if (spec.params || spec.label) {
        const node = findNode(created.id)
        if (node) {
          const updates: Record<string, any> = {}
          if (spec.params) updates.params = { ...(node.data as any)?.params, ...spec.params }
          if (spec.label) updates.label = spec.label
          updateNode(created.id, { data: { ...(node.data as any), ...updates } })
        }
      }
    }
  }

  // 3. 修改参数 (多节点, 不限选中节点)
  if (mutations.modify_inputs) {
    for (const [nodeId, params] of Object.entries(mutations.modify_inputs)) {
      const realId = nodeIdMap[nodeId] || nodeId
      const node = findNode(realId)
      if (node) {
        updateNode(realId, {
          data: { ...(node.data as any), params: { ...(node.data as any)?.params, ...params } }
        })
      }
    }
  }

  // 4. 添加边 (使用 ID 映射)
  if (mutations.add_edges?.length) {
    const newEdges = mutations.add_edges.map(e => ({
      id: `e-${e.source}-${e.target}-${Date.now()}-${Math.random().toString(36).slice(2, 6)}`,
      source: nodeIdMap[e.source] || e.source,
      target: nodeIdMap[e.target] || e.target,
      sourceHandle: e.sourceHandle || undefined,
      targetHandle: e.targetHandle || undefined,
      type: 'smoothstep' as const,
      animated: true,
    }))
    vueFlowAddEdges(newEdges)
    // ★ 显式同步到 draftEdges，避免 VueFlow v-model 事件链丢失导致连线未持久化
    const existingIds = new Set(draftEdges.value.map((e: any) => e.id))
    const toAdd = newEdges.filter((e: any) => !existingIds.has(e.id))
    if (toAdd.length) {
      draftEdges.value = [...draftEdges.value, ...toAdd]
    }
  }

  // 5. 断点操作
  if (mutations.set_breakpoints?.length) {
    const next = new Set(breakpointNodeIds.value)
    for (const nid of mutations.set_breakpoints) {
      const realId = nodeIdMap[nid] || nid
      next.add(realId)
      // 更新节点数据以触发 UI 重渲染
      const node = findNode(realId)
      if (node) {
        updateNode(realId, { data: { ...(node.data as any), _hasBreakpoint: true } })
      }
    }
    breakpointNodeIds.value = next
  }
  if (mutations.clear_breakpoints?.length) {
    const next = new Set(breakpointNodeIds.value)
    for (const nid of mutations.clear_breakpoints) {
      const realId = nodeIdMap[nid] || nid
      next.delete(realId)
      const node = findNode(realId)
      if (node) {
        updateNode(realId, { data: { ...(node.data as any), _hasBreakpoint: false } })
      }
    }
    breakpointNodeIds.value = next
  }

  // 6. 删除边
  if (mutations.remove_edges?.length) {
    vueFlowRemoveEdges(mutations.remove_edges)
  }

  // ★ 自动布局 + 持久化: 优化新增节点的位置 (LLM 侧不提供 position 时前端居中,
  // 所有节点堆在同一区域 → 用 dagre 计算合理拓扑布局)
  if (mutations.add_nodes?.length) {
    nextTick(() => {
      const tab = activeTab.value
      if (tab?.type === 'draft') {
        const laidOut = autoLayoutNodes([...draftNodes.value], draftEdges.value)
        draftNodes.value = laidOut
        vueFlowFitView()
      }
      saveDraftExplicit()
    })
  }
}

// 🆕 更新节点元信息（标题和描述）
function updateNodeMeta(meta: { label?: string; description?: string }) {
  if (!selectedNode.value) return
  const id = selectedNode.value.id
  const node = findNode(id)
  if (!node) return

  const nextData = {
    ...node.data,
    ...(meta.label !== undefined && { label: meta.label }),
    ...(meta.description !== undefined && { customDescription: meta.description })
  }

  updateNode(id, { data: nextData })

  // 同步更新 selectedNode
  selectedNode.value = {
    ...selectedNode.value,
    data: nextData
  }
}

// 🆕 从节点卡片更新单个参数
function onUpdateParam(nodeId: string, paramName: string, value: any) {
  const node = findNode(nodeId)
  if (!node) return

  const nextParams = {
    ...(node.data as any).params,
    [paramName]: value
  }

  const nextData = {
    ...node.data,
    params: nextParams
  }

  updateNode(nodeId, { data: nextData })

  // 如果是当前选中节点，同步更新 selectedNode
  if (selectedNode.value?.id === nodeId) {
    selectedNode.value = {
      ...selectedNode.value,
      data: nextData
    }
  }
}

// 🆕 高亮参数（用于节点卡片和属性面板联动）
function onHighlightParam(paramName: string | null) {
  highlightedParam.value = paramName
}

// 节点拖拽开始
function onNodeDragStart(nodeType: string) {
  // 可以在这里添加拖拽开始的逻辑
}

// 运行管线 — 根据当前标签页类型选择数据源
function runPipeline() {
  const isQueueTab = activeTab.value?.type === 'queue'

  // 确定数据源：草稿标签页用 draftNodes/draftEdges，队列标签页用对应队列项的 nodes/edges
  let sourceNodes: any[]
  let sourceEdges: any[]
  if (isQueueTab) {
    const item = queue.items.value.find(i => i.id === activeTab.value!.queueItemId)
    if (!item) {
      executionStatus.value = { type: 'error', icon: XCircle, text: '队列项不存在' }
      setTimeout(() => { executionStatus.value = null }, 3000)
      return
    }
    sourceNodes = item.nodes
    sourceEdges = item.edges
  } else {
    // 过滤孤立节点：只发送至少有一条边连接的节点
    const connectedIds = new Set<string>()
    for (const edge of draftEdges.value) {
      connectedIds.add(edge.source)
      connectedIds.add(edge.target)
    }
    sourceNodes = draftNodes.value.filter((n: any) => connectedIds.has(n.id))
    sourceEdges = draftEdges.value
  }

  // 大图检测：vision_blueprint 节点图片 > 4MB 且未勾选压缩时二次确认
  // 4MB 原始文件 ≈ 5.3MB base64，匹配后端 5MB 阈值
  for (const node of sourceNodes) {
    const nd = node.data as any
    if (nd?.nodeType !== 'vision_blueprint') continue

    // image_path 可能来自：① 本节点直接上传 (params)  ② 前置节点连线传入 (edge)
    let img = nd?.params?.image_path
    let resizeEnabled = nd?.params?.enable_image_resize

    if (!img) {
      const incomingEdge = sourceEdges.find(
        (e: any) => e.target === node.id && e.targetHandle === 'image_path'
      )
      if (incomingEdge) {
        const sourceNode = sourceNodes.find((n: any) => n.id === incomingEdge.source)
        img = (sourceNode?.data as any)?.params?.[incomingEdge.sourceHandle]
      }
    }

    if (resizeEnabled || !img) continue

    if (img.size && img.size > 4 * 1024 * 1024) {
      const sizeMB = (img.size / 1024 / 1024).toFixed(1)
      if (!confirm(
        `警告: 检测到大图片 (${sizeMB} MB) 且未勾选「启用图片压缩」\n\n` +
        `直接发送大图到云端 API 可能导致超时。\n\n` +
        `建议：勾选 enable_image_resize 压缩后再执行。\n\n` +
        `是否仍要继续执行？`
      )) {
        return
      }
      break
    }
  }

  // 新执行前清理草稿节点上的旧结果（仅草稿标签页）
  if (!isQueueTab) {
    draftNodes.value = draftNodes.value.map((n: any) => ({
      ...n,
      data: { ...n.data, result: undefined, status: 'idle', error: undefined },
    }))
    saveDraftExplicit()
  }
  const itemId = queue.enqueue(sourceNodes, sourceEdges)
  if (itemId) {
    const item = queue.items.value.find(i => i.id === itemId)
    if (item) {
      addQueueTab(itemId, item.name)
      openQueueTab(itemId)
    }
    // Phase 6: 同步断点到后端（等待 runId 可用后创建）
    const bpNodeIds = Array.from(breakpointNodeIds.value)
    if (bpNodeIds.length > 0) {
      const _waitAndSync = async () => {
        // 轮询等待 runId（processNext 异步设置）
        for (let i = 0; i < 30; i++) {
          const it = queue.items.value.find(qi => qi.id === itemId)
          if (it?.runId) {
            await queue.syncBreakpoints(it.runId, bpNodeIds)
            return
          }
          await new Promise(r => setTimeout(r, 200))
        }
      }
      _waitAndSync()
    }
    queuePanelExpanded.value = true
    setTimeout(() => { executionStatus.value = null }, 2000)
  } else {
    executionStatus.value = { type: 'error', icon: XCircle, text: '管线校验失败' }
    setTimeout(() => { executionStatus.value = null }, 3000)
  }
}

// 停止执行
function stopExecution() {
  const running = queue.items.value.find(i => i.status === 'running')
  if (running) {
    queue.cancelItem(running.id)
    executionStatus.value = { type: 'error', icon: StopCircle, text: '已取消' }
    setTimeout(() => { executionStatus.value = null }, 2000)
  }
}

// 打开工作流拓扑抽屉
function onShowTopology(nodeId: string) {
  const node = findNode(nodeId)
  if (!node) return
  const templateId = node.data?.workflowTemplateId || ''
  if (!templateId) {
    toastError('该参数单未绑定工作流模板')
    return
  }
  topologyCanvasNodeId.value = nodeId
  topologyTemplateId.value = templateId
  topologyDrawerVisible.value = true
}

// 导航到指定节点（双击 Handle / 键盘快捷键）
function onNavigate(nodeId: string) {
  const node = findNode(nodeId)
  if (!node) return
  selectedNode.value = {
    id: node.id,
    type: node.data?.nodeType || node.type,
    position: node.position,
    data: node.data
  }
  vueFlowSetCenter(node.position.x, node.position.y, { zoom: 1, duration: 300 })
}

function navigateUpstream() {
  if (!selectedNode.value) return
  const sid = selectedNode.value.id
  const upstream = edges.value.find((e: any) => e.target === sid)
  if (upstream?.source) onNavigate(upstream.source)
}

function navigateDownstream() {
  if (!selectedNode.value) return
  const sid = selectedNode.value.id
  const downstream = edges.value.find((e: any) => e.source === sid)
  if (downstream?.target) onNavigate(downstream.target)
}

// 队列操作
function onQueueSelectItem(itemId: string) {
  queue.activeItemId.value = itemId
  openQueueTab(itemId)
}
function onQueueCancel(itemId: string) { queue.cancelItem(itemId) }
function onQueuePause(itemId: string) { queue.pauseItem(itemId) }
function onQueueResume(itemId: string) { queue.resumeItem(itemId) }

// ── Phase 6: 执行控制面事件 ──
function onResumeExecution(itemId: string) { queue.resumeExecution(itemId) }
function onRerunNode(itemId: string) {
  const item = queue.items.value.find(i => i.id === itemId)
  if (item?.pausedNodeId) {
    queue.rerunPausedNode(itemId, item.pausedNodeId)
  }
}
function onAbortExecution(itemId: string) { queue.abortExecution(itemId) }

/** Phase 7: 强制重跑 renderer（跳过缓存） */
async function onForceRerender(itemId: string) {
  const item = queue.items.value.find(i => i.id === itemId)
  if (!item?.runId) return
  try {
    const axios = (await import('axios')).default
    // 获取 run 节点列表，找到 renderer 节点
    const nodeRunsResp = await axios.get(`/api/workflow-runs/${item.runId}/nodes`)
    const nodeRuns: any[] = nodeRunsResp.data.data || []
    // 标记所有 renderer/linter/comfyui 节点 force rerender
    const rendererNodeIds = nodeRuns
      .filter((nr: any) =>
        nr.node_type?.includes('renderer') ||
        nr.node_type?.includes('linter') ||
        nr.node_type?.includes('comfyui')
      )
      .map((nr: any) => nr.node_id)
    // 调用 resume API with force_rerender
    await axios.post(`/api/workflow-runs/${item.runId}/resume`, {
      force_rerender: true,
      force_rerender_nodes: rendererNodeIds,
    })
    item.status = 'running'
    item.phase = 'executing'
  } catch (e: any) {
    console.error('forceRerender failed:', e)
  }
}
function onQueueRemove(itemId: string) { queue.removeItem(itemId) }
function onQueueClearCompleted() { queue.clearCompleted() }
function onQueueRetry(itemId: string) { queue.retryItem(itemId) }
function onQueueExportResult(itemId: string) {
  const item = queue.items.value.find(i => i.id === itemId)
  if (!item?.result) return
  const json = JSON.stringify(item.result, null, 2)
  const blob = new Blob([json], { type: 'application/json' })
  const url = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = url
  a.download = `result-${itemId}.json`
  a.click()
  URL.revokeObjectURL(url)
}

// 清空画布 — clears the draft workspace
function clearCanvas() {
  if (confirm('确定要清空画布吗？')) {
    clearPipelineCanvas()
    draftNodes.value = []
    draftEdges.value = []
    clearPipelineState()
  }
}

// 保存管线
function savePipeline() {
  saveDraftExplicit()
}

// 保存为工作流模版
function saveAsTemplate() {
  const nodes = draftNodes.value
  const edges = draftEdges.value
  if (!nodes || nodes.length === 0) {
    toastError('画布为空，无法保存为模版')
    return
  }

  const name = prompt('模版名称：')
  if (!name || !name.trim()) return
  const description = prompt('模版描述（可选）：') || ''

  wfLibrary.saveWorkflow(name.trim(), description.trim(), nodes, edges)
  toastInfo(`模版「${name.trim()}」已保存`)
  saveDraftExplicit()
}

// 加载工作流模版
function loadTemplate() {
  wfLibrary.fetchWorkflows()
  const templates = wfLibrary.workflows.value

  if (templates.length === 0) {
    dialog.warning({
      title: '暂无模版',
      content: '还没有保存过任何工作流模版。请在管线编辑器中搭建工作流后点击"保存为模版"。',
      positiveText: '知道了'
    })
    return
  }

  const selectedId = ref<string | null>(null)

  const d = dialog.create({
    title: '加载工作流模版',
    content: () =>
      h('div', { style: 'max-height: 400px; overflow-y: auto;' }, [
        h('div', { style: 'display: flex; flex-direction: column; gap: 8px;' },
          templates.map((t: any) =>
            h('div', {
              key: t.id,
              onClick: () => { selectedId.value = t.id; d.destroy() },
              style: {
                padding: '12px',
                border: '1px solid #444',
                borderRadius: '8px',
                cursor: 'pointer',
                background: 'transparent',
                transition: 'background 0.2s'
              },
              onMouseenter: (e: any) => { e.target.style.background = 'var(--color-brand-primary-soft)'; },
              onMouseleave: (e: any) => { e.target.style.background = 'transparent'; }
            }, [
              h('div', { style: 'font-weight: 600; color: var(--color-text-heading); margin-bottom: 4px;' }, t.name),
              h('div', { style: 'font-size: 12px; color: var(--color-text-muted);' }, [
                `${t.description || '暂无描述'} | ${t.nodeCount} 节点 | ${new Date(t.updatedAt).toLocaleDateString('zh-CN')}`
              ])
            ])
          )
        )
      ]),
    style: { width: '520px' },
    showIcon: false,
    closable: true,
    onClose: () => {
      if (selectedId.value) {
        wfLibrary.loadIntoPipeline(selectedId.value)
      }
    }
  })
}

// 加载管线
function loadPipeline() {
  const input = document.createElement('input')
  input.type = 'file'
  input.accept = '.json'
  input.onchange = (e: any) => {
    const file = e.target.files[0]
    const reader = new FileReader()
    reader.onload = (event: any) => {
      try {
        const pipeline = JSON.parse(event.target.result)
        switchTab('__draft__')
        draftNodes.value = pipeline.nodes
        draftEdges.value = pipeline.edges
        saveDraftExplicit()
        console.log('📂 工作流已从文件加载')
      } catch (error) {
        toastError('加载失败：文件格式错误')
      }
    }
    reader.readAsText(file)
  }
  input.click()
}

// 导出 JSON
function exportJSON() {
  const pipeline = {
    nodes: draftNodes.value,
    edges: draftEdges.value
  }
  const json = JSON.stringify(pipeline, null, 2)
  const blob = new Blob([json], { type: 'application/json' })
  const url = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = url
  a.download = 'pipeline.json'
  a.click()
  URL.revokeObjectURL(url)
}

// 导入 JSON
function importJSON() {
  loadPipeline()
}

// ── 撤销/重做 ──
function snapshotState() {
  return {
    nodes: getAllNodes.value.map(n => ({ id: n.id, type: n.type, position: { ...n.position }, data: JSON.parse(JSON.stringify(n.data)) })),
    edges: getEdges.value.map(e => ({ id: e.id, source: e.source, target: e.target, sourceHandle: e.sourceHandle, targetHandle: e.targetHandle })),
  }
}

function restoreState(snapshot: { nodes: any[]; edges: any[] }) {
  vueFlowSetNodes(snapshot.nodes)
  vueFlowSetEdges(snapshot.edges)
}

function undo() {
  const current = snapshotState()
  const prev = undoHistory(current)
  if (prev) restoreState(prev)
}

function redo() {
  const current = snapshotState()
  const next = redoHistory(current)
  if (next) restoreState(next)
}

// 缩放控制
function zoomIn() {
  vueFlowZoomIn()
  zoomLevel.value = Math.min(200, zoomLevel.value + 10)
}

function zoomOut() {
  vueFlowZoomOut()
  zoomLevel.value = Math.max(50, zoomLevel.value - 10)
}

function fitView() {
  vueFlowFitView()
  zoomLevel.value = 100
}

function autoLayout() {
  const tab = activeTab.value
  if (!tab || tab.type !== 'draft') return
  const laidOut = autoLayoutNodes([...draftNodes.value], draftEdges.value)
  draftNodes.value = laidOut
  vueFlowFitView()
}

// 帮助和设置
function showHelp() {
  toastInfo('帮助文档')
}

function showSettings() {
  toastInfo('设置')
}

onMounted(() => {
  loadPlugins()
  loadAIConfigs()  // 预热 LLM 配置缓存
  loadVLMConfigs()  // 预热 VLM 配置缓存

  // 检测来自 WorkflowLibrary 的加载桥接
  try {
    const loadTarget = safeLocalStorage.getItem(PIPELINE_LOAD_TARGET_KEY)
    if (loadTarget) {
      const { nodes: loadedNodes, edges: loadedEdges } = JSON.parse(loadTarget)
      if (loadedNodes && loadedEdges) {
        draftNodes.value = loadedNodes
        draftEdges.value = loadedEdges
        saveDraftExplicit()
      }
      localStorage.removeItem(PIPELINE_LOAD_TARGET_KEY)
    }
  } catch { /* 忽略桥接数据格式错误 */ }

  // 🔧 在 VueFlow 初始化后恢复工作流数据
  setTimeout(() => {
    if (restoreFunction.value) {
      restoreFunction.value()
    }
    // 窄屏没有常驻小地图，恢复桌面草稿视口后主动把节点兜回可视区
    if (window.innerWidth < 960) {
      setTimeout(fitView, 180)
    }
  }, 100)
})
</script>

<style scoped>
.pipeline-editor {
  position: relative;
  display: flex;
  flex-direction: column;
  width: 100%;
  height: 100%;
  background: var(--color-bg-primary);
  color: var(--color-text-secondary);
  overflow: hidden;
}

.editor-container {
  display: flex;
  flex: 1;
  min-width: 0;
  overflow: hidden;
  position: relative;
}


</style>
