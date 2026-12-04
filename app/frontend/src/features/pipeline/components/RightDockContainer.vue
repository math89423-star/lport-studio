<!-- features/pipeline/components/RightDockContainer.vue — 右侧双页签停靠容器 -->
<script setup lang="ts">
import { ref, watch, computed, onMounted, onBeforeUnmount, nextTick } from 'vue'
import { Settings2, Sparkles, X } from 'lucide-vue-next'

import PipelinePropertiesPanel from './PipelinePropertiesPanel.vue'
import ChatWorkspace from '@/shared/copilot/ChatWorkspace.vue'
import type { BlueprintMutations } from '@/shared/copilot/types'
import type { Node } from '@vue-flow/core'

interface Props {
  selectedNode: Node | null
  highlightedParam: string | null
  pipelineContext?: {
    nodeCount: number
    edgeCount: number
    edgeList?: string
    pipelineName?: string
    selectedNodes?: string
    nodeSummary?: string
    truncated?: boolean
    pipelineId?: string
  }
}

interface Emits {
  // Properties panel passthrough
  (e: 'update-params', params: Record<string, any>): void
  (e: 'toggle-pin', paramName: string): void
  (e: 'toggle-output', portName: string): void
  (e: 'update-meta', meta: { label?: string; description?: string }): void
  (e: 'update-param-sources', sources: Record<string, string>): void
  // AI workspace
  (e: 'focus-node', nodeId: string): void
  (e: 'apply-changes', changes: Record<string, any>): void
  (e: 'apply-blueprint', mutations: BlueprintMutations): void
  // Sync collapsed state to parent (for FAB)
  (e: 'update:collapsed', value: boolean): void
}

const props = defineProps<Props>()
const emit = defineEmits<Emits>()

// ---- 页签状态 ----
type TabId = 'properties' | 'ai'
const activeTab = ref<TabId>('properties')
// 画布优先：默认收起，选中节点时再由父级打开属性页
const collapsed = ref(true)

// ---- 宽度 ----
const DOCK_WIDTH = 400

const dockWidth = ref(DOCK_WIDTH)

// ---- 响应式 ----
const isSmallScreen = ref(window.innerWidth < 1280)

function onResize() {
  isSmallScreen.value = window.innerWidth < 1280
}

onMounted(() => window.addEventListener('resize', onResize))
onBeforeUnmount(() => window.removeEventListener('resize', onResize))

// 将原 pipelineContext 映射为共享 ChatWorkspace 的 chatContext + contextSummary
const pipelineChatContext = computed(() => {
  const ctx = props.pipelineContext
  if (!ctx) return {}
  return {
    pipeline_id: ctx.pipelineId || null,
    node_count: ctx.nodeCount ?? 0,
    edge_count: ctx.edgeCount ?? 0,
    edge_summary: (ctx as any).edgeList || '',
    selected_nodes: ctx.selectedNodes || '无',
    node_summary: ctx.nodeSummary || '',
    truncated: ctx.truncated || false,
  }
})

const pipelineContextSummary = computed(() => {
  const ctx = props.pipelineContext
  if (!ctx) return ''
  return `节点: ${ctx.nodeCount}, 连线: ${ctx.edgeCount}${ctx.pipelineName ? `, ${ctx.pipelineName}` : ''}`
})

// ---- 选中节点 → 自动切属性 ----
watch(() => props.selectedNode, (newNode) => {
  if (newNode && !collapsed.value) {
    activeTab.value = 'properties'
  }
})

// ---- ESC 关闭 (overlay 模式) ----
function onKeydown(e: KeyboardEvent) {
  if (e.key === 'Escape' && isSmallScreen.value && !collapsed.value) {
    collapsed.value = true
  }
}

onMounted(() => window.addEventListener('keydown', onKeydown))
onBeforeUnmount(() => window.removeEventListener('keydown', onKeydown))

// ---- 页签切换 ----
function switchTab(tab: TabId) {
  if (collapsed.value) { collapsed.value = false }
  activeTab.value = tab
}

// ── AI 副驾参数应用 ──
function handleApplyChanges(changes: Record<string, any>) {
  emit('apply-changes', changes)
}

// ── AI 副驾拓扑变更应用 ──
function handleApplyBlueprint(mutations: BlueprintMutations) {
  emit('apply-blueprint', mutations)
}

// ---- 关闭/打开 ----
function closeDock() {
  collapsed.value = true
  emit('update:collapsed', true)
}

function openDock(tab?: TabId) {
  collapsed.value = false
  if (tab) activeTab.value = tab
  emit('update:collapsed', false)
}

// ---- 暴露给父组件 ----
function toggleAITab() {
  if (collapsed.value) {
    openDock('ai')
  } else if (activeTab.value === 'ai') {
    closeDock()
  } else {
    switchTab('ai')
  }
}

defineExpose({ toggleAITab, openDock, closeDock })
</script>

<template>
  <div
    class="right-dock"
    :class="{
      collapsed,
      'is-overlay': isSmallScreen,
    }"
    :style="{ width: collapsed ? '0px' : dockWidth + 'px' }"
  >
    <!-- overlay 遮罩 -->
    <div
      v-if="isSmallScreen && !collapsed"
      class="dock-backdrop"
      @click="collapsed = true"
    />

    <!-- 主体内容 (collapsed 时隐藏) -->
    <div v-show="!collapsed" class="dock-content">
      <!-- 页签栏 -->
      <div class="dock-tabs">
        <button
          class="dock-tab"
          :class="{ active: activeTab === 'properties' }"
          @click="switchTab('properties')"
        >
          <Settings2 :size="16" />
          <span>属性</span>
        </button>
        <button
          class="dock-tab"
          :class="{ active: activeTab === 'ai' }"
          @click="switchTab('ai')"
        >
          <Sparkles :size="16" />
          <span>AI 助手</span>
        </button>

        <div class="tabs-spacer" />

        <!-- 关闭 -->
        <button
          class="dock-action-btn"
          @click="closeDock"
          title="关闭面板"
        >
          <X :size="16" />
        </button>
      </div>

      <!-- 属性页签内容 -->
      <div v-show="activeTab === 'properties'" class="tab-content">
        <PipelinePropertiesPanel
          :node="(selectedNode as any)"
          :highlighted-param="highlightedParam"
          @update-params="(v: any) => emit('update-params', v)"
          @toggle-pin="(v: any) => emit('toggle-pin', v)"
          @toggle-output="(v: any) => emit('toggle-output', v)"
          @update-meta="(v: any) => emit('update-meta', v)"
          @update-param-sources="(v: any) => emit('update-param-sources', v)"
        />
      </div>

      <!-- AI 页签内容 -->
      <div v-show="activeTab === 'ai'" class="tab-content">
        <ChatWorkspace
          domain="pipeline"
          scope="pipeline"
          :chat-context="pipelineChatContext"
          :context-summary="pipelineContextSummary"
          @focus-node="(id: string) => emit('focus-node', id)"
          @apply-changes="handleApplyChanges"
          @apply-blueprint="handleApplyBlueprint"
        />
      </div>
    </div>
  </div>
</template>

<style scoped>
.right-dock {
  position: relative;
  display: flex;
  flex-direction: column;
  background: var(--color-bg-primary);
  border-left: 1px solid var(--color-border-subtle);
  transition: width 0.2s ease;
  flex-shrink: 0;
  max-width: 100vw;
  box-sizing: border-box;
  overflow: hidden;
}

.right-dock.collapsed {
  width: 0 !important;
  min-width: 0;
  border-left: none;
}

/* ---- 主体内容 (flex 容器, 撑满剩余高度) ---- */
.dock-content {
  flex: 1;
  min-height: 0;
  display: flex;
  flex-direction: column;
  overflow: hidden;
}

/* ---- 页签栏 ---- */
.dock-tabs {
  display: flex;
  align-items: center;
  gap: 2px;
  padding: 6px 8px 0;
  background: var(--color-bg-shell);
  border-bottom: 1px solid var(--color-border-subtle);
  flex-shrink: 0;
}

.dock-tab {
  display: flex;
  align-items: center;
  gap: 5px;
  padding: 7px 10px;
  background: transparent;
  border: none;
  border-bottom: 2px solid transparent;
  color: var(--color-text-tertiary);
  cursor: pointer;
  font-size: 12px;
  font-weight: 500;
  transition: all 0.15s;
  margin-bottom: -1px;
}

.dock-tab:hover {
  color: var(--color-text-primary);
  background: var(--color-bg-input);
}

.dock-tab.active {
  color: var(--color-brand-primary);
  border-bottom-color: var(--color-brand-primary);
}

.tabs-spacer {
  flex: 1;
}

.dock-action-btn {
  width: 28px;
  height: 28px;
  display: flex;
  align-items: center;
  justify-content: center;
  background: transparent;
  border: none;
  color: var(--color-text-tertiary);
  cursor: pointer;
  border-radius: 5px;
  transition: all 0.15s;
}

.dock-action-btn:hover {
  background: var(--color-bg-input);
  color: var(--color-text-primary);
}

.dock-action-btn.active {
  color: var(--color-brand-primary);
  background: var(--color-brand-primary-soft);
}

/* ---- 页签内容 ---- */
.tab-content {
  flex: 1;
  overflow: hidden;
  display: flex;
  flex-direction: column;
  min-height: 0;
}

/* ---- 小屏 overlay 模式 ---- */
.right-dock.is-overlay:not(.collapsed) {
  position: fixed;
  right: 0;
  top: 0;
  bottom: 0;
  z-index: 1200;
  box-shadow: var(--shadow-lg);
}

.dock-backdrop {
  position: fixed;
  inset: 0;
  background: rgba(0, 0, 0, 0.35);
  z-index: -1;
}
</style>
