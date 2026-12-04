/**
 * 工具栏组件 — Lucide 图标版
 */

<template>
  <div class="toolbar">
    <!-- 执行控制 -->
    <div class="toolbar-group">
      <button
        class="btn btn-primary"
        @click="$emit('run')"
        title="运行管线 (F5)"
      >
        <component :is="isProcessing ? Loader2 : Play" :size="16" :class="{ 'spin-icon': isProcessing }" />
        <span>{{ isProcessing ? '排队中...' : '运行' }}</span>
        <span v-if="queueCount > 0" class="queue-badge">{{ queueCount }}</span>
      </button>
      <button
        v-if="isProcessing || isExecuting"
        class="btn btn-secondary"
        @click="$emit('stop')"
        title="停止执行"
      >
        <component :is="StopCircle" :size="16" />
        <span>停止</span>
      </button>
    </div>

    <div class="toolbar-divider"></div>

    <!-- 文件操作 -->
    <div class="toolbar-group">
      <button
        class="btn btn-secondary"
        :class="{ 'btn-dirty': isDirty }"
        @click="$emit('save')"
        title="保存管线 (Ctrl+S)"
      >
        <component :is="Save" :size="16" />
        <span>{{ isDirty ? '保存 *' : '保存' }}</span>
      </button>
      <button class="btn btn-secondary" @click="$emit('load')" title="加载管线">
        <component :is="FolderOpen" :size="16" />
        <span>加载</span>
      </button>
      <div class="dropdown">
        <button class="btn btn-secondary" title="导入/导出">
          <component :is="FileUp" :size="16" />
          <span>导出</span>
          <component :is="ChevronDown" :size="12" class="dropdown-arrow" />
        </button>
        <div class="dropdown-menu">
          <button @click="$emit('export-json')">导出 JSON</button>
          <button @click="$emit('import-json')">导入 JSON</button>
          <button @click="$emit('export-image')">导出图片</button>
        </div>
      </div>
    </div>

    <!-- 模版操作 -->
    <div class="toolbar-group toolbar-optional">
      <button class="btn btn-secondary" @click="$emit('save-as-template')" title="保存为工作流模版">
        <component :is="BookmarkPlus" :size="16" />
        <span>保存为模版</span>
      </button>
      <button class="btn btn-secondary" @click="$emit('load-template')" title="加载工作流模版">
        <component :is="Library" :size="16" />
        <span>加载模版</span>
      </button>
    </div>

    <div class="toolbar-divider"></div>

    <!-- Phase A 静态审查 -->
    <div class="toolbar-group toolbar-optional">
      <button class="btn btn-secondary" @click="$emit('static-review')" title="静态审查当前 run">
        <component :is="ShieldCheck" :size="16" />
        <span>静态审查</span>
      </button>
    </div>

    <div class="toolbar-divider"></div>

    <!-- 编辑操作 -->
    <div class="toolbar-group">
      <button
        class="btn btn-icon-only"
        @click="$emit('undo')"
        :disabled="!canUndo"
        title="撤销 (Ctrl+Z)"
        aria-label="撤销"
      >
        <component :is="Undo2" :size="16" />
      </button>
      <button
        class="btn btn-icon-only"
        @click="$emit('redo')"
        :disabled="!canRedo"
        title="重做 (Ctrl+Y)"
        aria-label="重做"
      >
        <component :is="Redo2" :size="16" />
      </button>
      <button class="btn btn-secondary" @click="$emit('clear')" title="清空画布">
        <component :is="Trash2" :size="16" />
        <span>清空</span>
      </button>
    </div>

    <div class="toolbar-divider"></div>

    <!-- 视图控制 -->
    <div class="toolbar-group toolbar-view">
      <button class="btn btn-icon-only" @click="$emit('zoom-in')" title="放大" aria-label="放大">
        <component :is="ZoomIn" :size="16" />
      </button>
      <div class="zoom-display">{{ zoomLevel }}%</div>
      <button class="btn btn-icon-only" @click="$emit('zoom-out')" title="缩小" aria-label="缩小">
        <component :is="ZoomOut" :size="16" />
      </button>
      <button class="btn btn-icon-only" @click="$emit('auto-layout')" title="一键整理节点" aria-label="一键整理节点">
        <component :is="Shapes" :size="16" />
      </button>
      <button class="btn btn-icon-only" @click="$emit('fit-view')" title="适应画布" aria-label="适应画布">
        <component :is="Maximize2" :size="16" />
      </button>
      <div class="toolbar-divider"></div>
      <button
        class="btn btn-icon-only"
        :class="{ 'btn-active': debugMode }"
        @click="debugMode = !debugMode"
        title="调试端口显隐"
        aria-label="调试端口显隐"
      >
        <component :is="Bug" :size="16" />
      </button>
    </div>

    <!-- 右侧工具 -->
    <div class="toolbar-spacer"></div>

    <div class="toolbar-group toolbar-right">
      <!-- 执行状态指示 -->
      <div v-if="executionStatus" class="status-indicator" :class="executionStatus.type">
        <component :is="executionStatus.icon" :size="16" class="status-icon-svg" />
        <span class="status-text">{{ executionStatus.text }}</span>
      </div>


      <button class="btn btn-icon-only" @click="$emit('ai-assistant')" title="AI 助手 (Ctrl+L)" aria-label="AI 助手">
        <component :is="Sparkles" :size="16" />
      </button>
      <button class="btn btn-icon-only toolbar-optional" @click="$emit('refresh-nodes')" title="刷新节点列表" aria-label="刷新节点列表">
        <component :is="RefreshCw" :size="16" />
      </button>
      <button class="btn btn-icon-only toolbar-optional" @click="$emit('help')" title="帮助" aria-label="帮助">
        <component :is="HelpCircle" :size="16" />
      </button>
      <button class="btn btn-icon-only toolbar-optional" @click="$emit('settings')" title="设置" aria-label="设置">
        <component :is="Settings" :size="16" />
      </button>
    </div>
  </div>
</template>

<script setup lang="ts">
import {
  Play,
  Loader2,
  StopCircle,
  Save,
  FolderOpen,
  FileUp,
  ChevronDown,
  BookmarkPlus,
  Library,
  Undo2,
  Redo2,
  Trash2,
  ZoomIn,
  ZoomOut,
  Shapes,
  Maximize2,
  RefreshCw,
  HelpCircle,
  Settings,
  ShieldCheck,
  Bug,
  Sparkles
} from 'lucide-vue-next'
import type { Component } from 'vue'
import { useDebugMode } from '../composables/useDebugMode'

const { debugMode } = useDebugMode()

interface ExecutionStatus {
  type: 'idle' | 'running' | 'success' | 'error'
  icon: Component
  text: string
}

interface Props {
  isExecuting?: boolean
  isProcessing?: boolean
  queueCount?: number
  canUndo?: boolean
  canRedo?: boolean
  zoomLevel?: number
  executionStatus?: ExecutionStatus | null
  isDirty?: boolean
}

interface Emits {
  (e: 'run'): void
  (e: 'stop'): void
  (e: 'save'): void
  (e: 'load'): void
  (e: 'export-json'): void
  (e: 'import-json'): void
  (e: 'export-image'): void
  (e: 'save-as-template'): void
  (e: 'load-template'): void
  (e: 'undo'): void
  (e: 'redo'): void
  (e: 'clear'): void
  (e: 'auto-layout'): void
  (e: 'zoom-in'): void
  (e: 'zoom-out'): void
  (e: 'fit-view'): void
  (e: 'refresh-nodes'): void
  (e: 'help'): void
  (e: 'settings'): void
  (e: 'static-review'): void
  (e: 'ai-assistant'): void
}

const props = withDefaults(defineProps<Props>(), {
  isExecuting: false,
  isProcessing: false,
  queueCount: 0,
  canUndo: false,
  canRedo: false,
  zoomLevel: 100,
  executionStatus: null,
  isDirty: false
})

defineEmits<Emits>()
</script>

<style scoped>
.toolbar {
  display: flex;
  align-items: center;
  flex-wrap: nowrap;
  gap: 0.35rem;
  padding: 0.45rem 0.75rem;
  background: var(--color-bg-shell);
  border-bottom: 1px solid var(--color-border-subtle);
  min-height: 52px;
}

.toolbar-group {
  display: flex;
  align-items: center;
  gap: 0.35rem;
  position: relative;
  flex-shrink: 0;
}

.toolbar-divider {
  width: 1px;
  height: 20px;
  background: var(--color-border-subtle);
  margin: 0 0.15rem;
  flex-shrink: 0;
}

.toolbar-spacer {
  flex: 1;
}

/* 按钮样式 */
.btn {
  position: relative;
  display: flex;
  align-items: center;
  gap: 0.4rem;
  padding: 0.42rem 0.7rem;
  background: var(--color-bg-input);
  border: 1px solid var(--color-border-default);
  border-radius: 5px;
  color: var(--color-text-primary);
  font-size: 0.82rem;
  cursor: pointer;
  transition: background 0.2s, border-color 0.2s;
  white-space: nowrap;
}

.btn:hover:not(:disabled) {
  background: var(--color-bg-input-hover);
  border-color: var(--color-border-strong);
}

.btn:active:not(:disabled) {
  transform: translateY(1px);
}

.btn:disabled {
  opacity: 0.5;
  cursor: not-allowed;
}

.btn-primary {
  background: var(--color-brand-primary);
  border-color: var(--color-brand-primary);
  color: var(--color-text-on-brand);
  font-weight: 600;
  padding-inline: 0.8rem;
}

.btn-primary:hover:not(:disabled) {
  background: var(--color-brand-primary-hover);
  border-color: var(--color-brand-primary-hover);
}

.btn-secondary {
  background: var(--color-bg-input);
  border-color: var(--color-border-default);
  padding-inline: 0.45rem;
  min-width: 34px;
  justify-content: center;
}

/* 次级动作只留图标；标签仍保留给读屏，悬停由 title 说明 */
.btn-secondary > span {
  position: absolute;
  width: 1px;
  height: 1px;
  padding: 0;
  margin: -1px;
  overflow: hidden;
  clip: rect(0, 0, 0, 0);
  white-space: nowrap;
  border: 0;
}

.btn-icon-only {
  padding: 0.42rem;
  min-width: 34px;
  justify-content: center;
}

.btn-active {
  background: var(--color-brand-primary);
  border-color: var(--color-brand-primary);
  color: var(--color-text-on-brand);
}

.btn-dirty {
  border-color: var(--color-status-warning);
  box-shadow: 0 0 0 1px rgba(245, 158, 11, 0.4);
}

.queue-badge {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  min-width: 18px;
  height: 18px;
  padding: 0 5px;
  background: rgba(255, 255, 255, 0.2);
  border-radius: 9px;
  font-size: 11px;
  font-weight: 600;
  margin-left: 2px;
}

/* 旋转动画 */
.spin-icon {
  animation: spin 1s linear infinite;
}

@keyframes spin {
  from { transform: rotate(0deg); }
  to { transform: rotate(360deg); }
}

/* 下拉菜单 */
.dropdown {
  position: relative;
}

.dropdown:hover .dropdown-menu {
  display: block;
}

.dropdown-arrow {
  margin-left: 0.1rem;
}

.dropdown-menu {
  display: none;
  position: absolute;
  top: 100%;
  left: 0;
  margin-top: 0.25rem;
  background: var(--color-bg-elevated);
  border: 1px solid var(--color-border-subtle);
  border-radius: 6px;
  box-shadow: var(--shadow-base);
  min-width: 150px;
  z-index: 1000;
  overflow: hidden;
}

.dropdown-menu button {
  display: block;
  width: 100%;
  padding: 0.65rem 0.9rem;
  background: transparent;
  border: none;
  color: var(--color-text-primary);
  text-align: left;
  cursor: pointer;
  transition: background 0.2s;
}

.dropdown-menu button:hover {
  background: var(--color-bg-input-hover);
}

/* 缩放显示 */
.zoom-display {
  padding: 0.4rem 0.5rem;
  background: var(--color-bg-muted);
  border: 1px solid var(--color-border-subtle);
  border-radius: 4px;
  color: var(--color-text-primary);
  font-size: 0.72rem;
  font-family: var(--font-family-mono);
  min-width: 48px;
  text-align: center;
}

/* 状态指示器 */
.status-indicator {
  display: flex;
  align-items: center;
  gap: 0.4rem;
  padding: 0.4rem 0.6rem;
  border-radius: 6px;
  font-size: 0.8rem;
  max-width: 220px;
  animation: fadeIn 0.3s ease;
}

.status-indicator .status-text {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.status-icon-svg {
  flex-shrink: 0;
}

@media (max-width: 900px) {
  .toolbar {
    flex-wrap: wrap;
    row-gap: 0.35rem;
    padding: 0.4rem 0.5rem;
  }

  .toolbar-spacer,
  .toolbar-divider,
  .toolbar-optional,
  .toolbar-view {
    display: none;
  }

  .status-indicator {
    max-width: 160px;
  }
}

@keyframes fadeIn {
  from { opacity: 0; transform: translateY(-5px); }
  to { opacity: 1; transform: translateY(0); }
}

.status-indicator.running {
  background: var(--color-status-info-soft);
  border: 1px solid var(--color-status-info-border);
  color: var(--color-status-info);
}

.status-indicator.running .status-icon-svg {
  animation: spin 1s linear infinite;
}

.status-indicator.success {
  background: var(--color-status-success-soft);
  border: 1px solid var(--color-status-success-border);
  color: var(--color-status-success);
}

.status-indicator.error {
  background: var(--color-status-error-soft);
  border: 1px solid var(--color-status-error-border);
  color: var(--color-status-error);
}

.status-text {
  font-weight: 500;
}

/* 响应式 */
@media (max-width: 1280px) {
  .zoom-display {
    min-width: 50px;
    font-size: 0.8rem;
  }
}
</style>
