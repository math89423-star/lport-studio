<!-- CheckpointInspectorOverlay — 检查点视察/编辑全屏覆盖层 Phase 3+4 -->

<template>
  <Teleport to="body">
    <Transition name="overlay-fade">
      <div v-if="visible" class="cko-overlay" @keydown="onKeydown">
        <!-- Toolbar -->
        <div class="cko-toolbar">
          <div class="cko-toolbar-left">
            <Search :size="16" />
            <span class="cko-title">Checkpoint Inspector</span>
            <span class="cko-node-id">— {{ nodeId }}</span>
            <span class="cko-node-type-badge">{{ checkpointData?.node_type || '' }}</span>
          </div>
          <div class="cko-toolbar-right">
            <button class="cko-toolbar-btn" :disabled="isSaving || isRerunning" @click="onSave">
              <Save :size="14" />
              <span>保存编辑</span>
            </button>
            <button class="cko-toolbar-btn cko-btn-rerun" :disabled="isSaving || isRerunning" @click="onRerun">
              <RotateCcw :size="14" />
              <span>重跑节点</span>
            </button>
            <button class="cko-toolbar-btn cko-btn-close" @click="onClose">
              <X :size="16" />
            </button>
          </div>
        </div>

        <!-- Body -->
        <div class="cko-body">
          <!-- Loading -->
          <div v-if="isLoading" class="cko-center">
            <Loader :size="32" class="spin" />
            <span class="cko-loading-text">加载检查点数据...</span>
          </div>

          <!-- Load error -->
          <div v-else-if="loadError" class="cko-center">
            <CheckpointWarningBanner :message="loadError" variant="error" />
            <button class="cko-retry-btn" @click="$emit('retry')">重试</button>
          </div>

          <!-- Loaded -->
          <template v-else-if="checkpointData">
            <!-- Left: Output Display -->
            <div class="cko-panel cko-panel-output">
              <div class="cko-panel-header">
                <FileJson :size="14" />
                <span>节点输出</span>
                <span class="cko-panel-sub">status: {{ checkpointData.status }}</span>
              </div>
              <div class="cko-output-content">
                <pre class="cko-json">{{ formatOutput(checkpointData.output) }}</pre>
              </div>
            </div>

            <!-- Right: Editable Fields -->
            <div class="cko-panel cko-panel-fields">
              <div class="cko-panel-header">
                <Edit3 :size="14" />
                <span>可编辑字段</span>
                <span class="cko-panel-sub">{{ editableFields.length }} 个字段 · {{ dirtyCount }} 个已修改</span>
              </div>

              <!-- No editable fields -->
              <div v-if="editableFields.length === 0" class="cko-empty">
                <Info :size="20" />
                <span>此节点没有可编辑字段（全局只读）</span>
              </div>

              <!-- Save error banner -->
              <CheckpointWarningBanner
                v-if="saveError"
                :message="saveError"
                variant="error"
              />

              <!-- Scope warning -->
              <CheckpointWarningBanner
                v-if="saveWarnings.length > 0"
                :message="saveWarnings[0]"
                variant="warning"
              />

              <!-- Fields grouped by invalidate_scope -->
              <div
                v-for="(fields, scope) in fieldsByScope"
                :key="scope"
                class="cko-scope-group"
              >
                <div class="cko-scope-header">
                  <span class="cko-scope-label">{{ scopeLabel(scope as string) }}</span>
                  <span class="cko-scope-count">{{ fields.length }}</span>
                </div>

                <CheckpointEditableField
                  v-for="field in fields"
                  :key="field.json_path"
                  :json-path="field.json_path"
                  :edit-mode="field.edit_mode"
                  :value="editValues[field.json_path]"
                  :original-value="originalValues[field.json_path]"
                  :user-label="field.user_label || field.json_path"
                  :help-text="field.help_text"
                  :invalidate-scope="field.invalidate_scope"
                  :field-error="fieldErrors[field.json_path]"
                  @update:value="(v) => updateField(field.json_path, v)"
                  @reset="() => resetField(field.json_path)"
                />
              </div>

              <!-- Downstream Impact -->
              <div v-if="downstreamImpact.count > 0" class="cko-impact-card">
                <div class="cko-impact-header">
                  <AlertTriangle :size="14" />
                  <span>下游影响</span>
                </div>
                <p class="cko-impact-text">
                  编辑保存后 <strong>{{ downstreamImpact.count }}</strong> 个下游节点将被标记为 stale：
                </p>
                <div class="cko-impact-list">
                  <span
                    v-for="nid in downstreamImpact.downstream_nodes.slice(0, 10)"
                    :key="nid"
                    class="cko-impact-node"
                  >{{ nid }}</span>
                  <span v-if="downstreamImpact.downstream_nodes.length > 10" class="cko-impact-more">
                    +{{ downstreamImpact.downstream_nodes.length - 10 }} more
                  </span>
                </div>
              </div>
            </div>
          </template>
        </div>

        <!-- Bottom Bar -->
        <div v-if="checkpointData" class="cko-bottom-bar">
          <div class="cko-bottom-left">
            <span v-if="dirtyCount > 0" class="cko-dirty-hint">
              {{ dirtyCount }} 个字段已修改
            </span>
            <span v-if="staleNodes.length > 0" class="cko-stale-hint">
              保存后 {{ staleNodes.length }} 个节点将 stale
            </span>
          </div>
          <div class="cko-bottom-right">
            <button class="cko-btn cko-btn-cancel" @click="onClose">取消</button>
            <button
              class="cko-btn cko-btn-rerun"
              :disabled="isRerunning || isSaving"
              @click="onRerun"
            >
              <RotateCcw v-if="!isRerunning" :size="14" />
              <Loader v-else :size="14" class="spin" />
              重跑节点
            </button>
            <button
              class="cko-btn cko-btn-save"
              :disabled="!hasChanges || isSaving || isRerunning"
              @click="onSave"
            >
              <Save v-if="!isSaving" :size="14" />
              <Loader v-else :size="14" class="spin" />
              保存编辑
            </button>
          </div>
        </div>
      </div>
    </Transition>
  </Teleport>
</template>

<script setup lang="ts">
import { Search, Save, RotateCcw, X, Loader, FileJson, Edit3, AlertTriangle, Info } from 'lucide-vue-next'
import CheckpointEditableField from './CheckpointEditableField.vue'
import CheckpointWarningBanner from './CheckpointWarningBanner.vue'

interface Props {
  visible: boolean
  runId: string
  nodeId: string
  queueItemId?: string | null
  // Injected from useCheckpointInspector
  checkpointData: Record<string, any> | null
  baseRevision: number
  editValues: Record<string, any>
  originalValues: Record<string, any>
  isLoading: boolean
  isSaving: boolean
  isRerunning: boolean
  loadError: string
  saveError: string
  fieldErrors: Record<string, string>
  saveWarnings: string[]
  staleNodes: string[]
  dirtyCount: number
  hasChanges: boolean
  editableFields: Array<{ json_path: string; edit_mode: string; invalidate_scope: string; user_label: string; help_text: string }>
  fieldsByScope: Record<string, Array<{ json_path: string; edit_mode: string; invalidate_scope: string; user_label: string; help_text: string }>>
  downstreamImpact: { downstream_nodes: string[]; count: number }
}

const props = defineProps<Props>()

const emit = defineEmits<{
  (e: 'update:visible', v: boolean): void
  (e: 'save'): void
  (e: 'rerun'): void
  (e: 'close'): void
  (e: 'retry'): void
  (e: 'updateField', jsonPath: string, value: any): void
  (e: 'resetField', jsonPath: string): void
}>()

function updateField(jsonPath: string, value: any) {
  emit('updateField', jsonPath, value)
}

function resetField(jsonPath: string) {
  emit('resetField', jsonPath)
}

function onSave() { emit('save') }
function onRerun() { emit('rerun') }
function onClose() { emit('close') }

function onKeydown(e: KeyboardEvent) {
  if (e.key === 'Escape') onClose()
  if (e.key === 'Enter' && (e.ctrlKey || e.metaKey)) onSave()
}

function formatOutput(output: Record<string, any> | null): string {
  if (!output) return '(null)'
  try {
    return JSON.stringify(output, null, 2)
  } catch {
    return String(output)
  }
}

function scopeLabel(scope: string): string {
  switch (scope) {
    case 'downstream': return '下游失效'
    case 'resolver_reverify': return 'Resolver 重校验'
    case 'renderer_rerun': return 'Renderer 重跑'
    case 'linter_rerun': return 'Linter 重跑'
    case 'self': return '仅自身'
    default: return scope
  }
}
</script>

<style scoped>
.cko-overlay {
  position: fixed;
  inset: 0;
  z-index: 2000;
  background: var(--color-surface-canvas);
  color: var(--color-text-body);
  display: flex;
  flex-direction: column;
  font-family: 'Inter', 'Segoe UI', sans-serif;
}

/* ── Toolbar ── */
.cko-toolbar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 10px 16px;
  background: var(--color-surface-card);
  border-bottom: 1px solid var(--color-border-card);
  flex-shrink: 0;
}

.cko-toolbar-left {
  display: flex;
  align-items: center;
  gap: 10px;
  color: var(--color-brand-primary);
}

.cko-title {
  font-size: 14px;
  font-weight: 700;
  letter-spacing: 0.03em;
}

.cko-node-id {
  font-size: 12px;
  font-family: 'JetBrains Mono', 'Courier New', monospace;
  color: var(--color-text-muted);
}

.cko-node-type-badge {
  font-size: 10px;
  font-weight: 600;
  padding: 2px 8px;
  border-radius: 3px;
  background: var(--color-brand-primary-soft);
  color: var(--color-brand-primary);
}

.cko-toolbar-right {
  display: flex;
  align-items: center;
  gap: 6px;
}

.cko-toolbar-btn {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 6px 12px;
  border-radius: 4px;
  border: 1px solid var(--color-border-card);
  background: var(--color-interact-hover);
  color: var(--color-text-body);
  font-size: 12px;
  font-weight: 500;
  cursor: pointer;
  transition: all 0.15s;
}

.cko-toolbar-btn:hover:not(:disabled) {
  background: var(--color-interact-active);
  border-color: var(--color-border-input);
}

.cko-toolbar-btn:disabled {
  opacity: 0.4;
  cursor: not-allowed;
}

.cko-btn-rerun:hover:not(:disabled) {
  background: var(--color-status-info-soft);
  border-color: var(--color-status-info-border);
  color: var(--color-status-info);
}

.cko-btn-close {
  padding: 6px 8px;
  border: none;
  background: transparent;
  color: var(--color-text-muted);
}

.cko-btn-close:hover {
  color: var(--color-status-error);
}

/* ── Body ── */
.cko-body {
  flex: 1;
  display: flex;
  overflow: hidden;
}

.cko-center {
  flex: 1;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 16px;
}

.cko-loading-text {
  font-size: 14px;
  color: var(--color-text-muted);
}

.cko-retry-btn {
  padding: 6px 16px;
  border: 1px solid var(--color-border-card);
  border-radius: 4px;
  background: var(--color-interact-hover);
  color: var(--color-text-body);
  cursor: pointer;
}

.cko-retry-btn:hover {
  background: var(--color-interact-active);
}

/* ── Panels ── */
.cko-panel {
  display: flex;
  flex-direction: column;
  overflow: hidden;
}

.cko-panel-output {
  flex: 1;
  border-right: 1px solid var(--color-border-card);
  min-width: 300px;
}

.cko-panel-fields {
  width: 420px;
  min-width: 360px;
  flex-shrink: 0;
  overflow-y: auto;
  padding: 12px;
}

.cko-panel-header {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 10px 16px;
  border-bottom: 1px solid var(--color-border-card);
  font-size: 12px;
  font-weight: 600;
  color: var(--color-text-muted);
  flex-shrink: 0;
}

.cko-panel-sub {
  font-size: 10px;
  font-weight: 400;
  color: var(--color-text-muted);
  margin-left: auto;
}

.cko-output-content {
  flex: 1;
  overflow: auto;
  padding: 12px;
}

.cko-json {
  margin: 0;
  font-size: 11px;
  font-family: 'JetBrains Mono', 'Courier New', monospace;
  color: var(--color-text-body);
  white-space: pre-wrap;
  word-break: break-word;
  line-height: 1.5;
}

.cko-empty {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 8px;
  padding: 32px 16px;
  color: var(--color-text-muted);
  font-size: 13px;
}

/* ── Scope groups ── */
.cko-scope-group {
  margin-bottom: 16px;
}

.cko-scope-header {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 6px 0;
  margin-bottom: 8px;
  border-bottom: 1px solid var(--color-border-card);
}

.cko-scope-label {
  font-size: 11px;
  font-weight: 700;
  text-transform: uppercase;
  letter-spacing: 0.05em;
  color: var(--color-brand-primary);
}

.cko-scope-count {
  font-size: 10px;
  font-family: 'JetBrains Mono', 'Courier New', monospace;
  padding: 1px 6px;
  border-radius: 8px;
  background: var(--color-brand-primary-soft);
  color: var(--color-brand-primary);
}

/* ── Downstream impact ── */
.cko-impact-card {
  margin-top: 16px;
  padding: 12px;
  border-radius: 6px;
  background: var(--color-status-warning-soft);
  border: 1px solid var(--color-status-warning-border);
}

.cko-impact-header {
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: 12px;
  font-weight: 600;
  color: var(--color-status-warning);
  margin-bottom: 6px;
}

.cko-impact-text {
  font-size: 11px;
  color: var(--color-text-body);
  margin: 0 0 8px;
  line-height: 1.4;
}

.cko-impact-list {
  display: flex;
  flex-wrap: wrap;
  gap: 4px;
}

.cko-impact-node {
  font-size: 10px;
  font-family: 'JetBrains Mono', 'Courier New', monospace;
  padding: 2px 6px;
  background: rgba(245, 158, 11, 0.1);
  border-radius: 3px;
  color: #fbbf24;
}

.cko-impact-more {
  font-size: 10px;
  color: #6b7280;
  padding: 2px 6px;
}

/* ── Bottom bar ── */
.cko-bottom-bar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 10px 16px;
  background: rgba(22, 24, 32, 0.98);
  border-top: 1px solid rgba(255, 255, 255, 0.08);
  flex-shrink: 0;
}

.cko-bottom-left {
  display: flex;
  gap: 12px;
  font-size: 11px;
}

.cko-dirty-hint {
  color: #a78bfa;
}

.cko-stale-hint {
  color: #fbbf24;
}

.cko-bottom-right {
  display: flex;
  gap: 8px;
}

.cko-btn {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 7px 16px;
  border-radius: 5px;
  border: 1px solid transparent;
  font-size: 12px;
  font-weight: 600;
  cursor: pointer;
  transition: all 0.15s;
}

.cko-btn:disabled {
  opacity: 0.4;
  cursor: not-allowed;
}

.cko-btn-cancel {
  background: transparent;
  border-color: rgba(255, 255, 255, 0.1);
  color: #9ca3af;
}

.cko-btn-cancel:hover {
  background: rgba(255, 255, 255, 0.05);
  color: #e5e7eb;
}

.cko-btn-save {
  background: rgba(168, 85, 247, 0.15);
  border-color: rgba(168, 85, 247, 0.3);
  color: #a78bfa;
}

.cko-btn-save:hover:not(:disabled) {
  background: rgba(168, 85, 247, 0.25);
  border-color: rgba(168, 85, 247, 0.5);
}

.cko-btn-rerun {
  background: rgba(59, 130, 246, 0.12);
  border-color: rgba(59, 130, 246, 0.25);
  color: #60a5fa;
}

.cko-btn-rerun:hover:not(:disabled) {
  background: rgba(59, 130, 246, 0.2);
  border-color: rgba(59, 130, 246, 0.4);
}

/* ── Transition ── */
.overlay-fade-enter-active,
.overlay-fade-leave-active {
  transition: opacity 0.2s ease;
}

.overlay-fade-enter-from,
.overlay-fade-leave-to {
  opacity: 0;
}

/* ── Spin ── */
.spin {
  animation: cko-spin 0.8s linear infinite;
}

@keyframes cko-spin {
  from { transform: rotate(0deg); }
  to { transform: rotate(360deg); }
}
</style>
