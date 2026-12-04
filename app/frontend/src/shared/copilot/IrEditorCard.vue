<!-- shared/copilot/IrEditorCard.vue — 意图编辑器: 可拖动浮动弹窗 (pipeline + creative 共用) -->
<template>
  <Teleport to="body">
    <div
      v-if="visible"
      class="ir-editor-modal"
      :style="positionStyle"
      :class="{ 'ir-dragging': isDragging }"
    >
      <!-- 标题栏 (拖动柄) -->
      <div
        class="ir-modal-titlebar"
        @pointerdown.prevent="onTitleBarPointerDown"
      >
        <div class="titlebar-left">
          <component :is="sparklesIcon" :size="18" class="titlebar-icon" />
          <span class="titlebar-title">创作蓝图</span>
          <span class="titlebar-subtitle">Intent Blueprint</span>
          <span v-if="hasPendingEdits" class="titlebar-dirty-badge">{{ pendingCount }}</span>
        </div>
        <button class="titlebar-close-btn" @click="handleClose" @pointerdown.stop title="关闭 (Esc)">
          <component :is="xIcon" :size="16" />
        </button>
      </div>

      <!-- 可滚动内容区 -->
      <div class="ir-modal-body">

        <!-- 元信息栏 (v2.0: model_targets 已移除，展示 key_concepts 统计) -->
        <div class="ir-meta-bar">
          <span class="meta-item">
            <span class="meta-label">来源</span>
            <span class="meta-value">{{ sourceTypeLabel }}</span>
          </span>
          <span class="meta-sep">|</span>
          <span class="meta-item">
            <span class="meta-label">模式</span>
            <span class="meta-value">{{ taskModeLabel }}</span>
          </span>
          <span class="meta-sep">|</span>
          <span class="meta-item">
            <span class="meta-label">概念</span>
            <span class="meta-value">{{ keyConceptsSummary }}</span>
          </span>
          <span class="meta-sep">|</span>
          <span class="meta-item">
            <span class="meta-label">创建</span>
            <span class="meta-value">{{ createdAtDisplay }}</span>
          </span>
        </div>

        <!-- 创作概要 (v2.0: panoramic_narrative 已移除，展示 director_notes 维度) -->
        <div class="ir-panoramic">
          <div class="section-label">
            <component :is="bookIcon" :size="14" />
            <span>创作概要</span>
          </div>
          <p class="panoramic-text">{{ directorNotesText }}</p>
        </div>

        <!-- Pending 操作栏 -->
        <div v-if="hasPendingEdits" class="pending-actions-bar">
          <span class="pending-hint">
            <component :is="alertIcon" :size="14" />
            有 {{ pendingCount }} 个维度已修改但未同步
          </span>
          <button class="flush-btn" @click="$emit('flush')" :disabled="disabled">
            <component :is="checkIcon" :size="14" />
            {{ disabled ? '更新中...' : '更新叙事' }}
          </button>
          <button class="revert-all-btn" @click="$emit('revert-all')" :disabled="disabled">
            <component :is="undoIcon" :size="14" />
            全部撤销
          </button>
        </div>

        <!-- 15 维度网格 -->
        <div class="dimensions-grid">
          <div
            v-for="dimKey in dimensionOrder"
            :key="dimKey"
            class="dimension-cell"
            :class="{
              'dirty': isPending(dimKey),
              'editing': editingKey === dimKey,
              'low-confidence': isLowConfidence(dimKey) && !isUserStated(dimKey),
            }"
          >
            <!-- 维度头部 -->
            <div class="dim-cell-header">
              <span class="dim-label">{{ getLabel(dimKey) }}</span>
              <div class="dim-header-right">
                <!-- 溯源标记 -->
                <span
                  v-if="!isPending(dimKey)"
                  class="provenance-dot"
                  :class="provenanceClass(dimKey)"
                  :title="provenanceTitle(dimKey)"
                ></span>
                <!-- Pending 撤销 -->
                <button
                  v-if="isPending(dimKey) && editingKey !== dimKey"
                  class="revert-dim-btn"
                  @click="$emit('revert-dimension', dimKey)"
                  title="撤销此维度修改"
                >
                  <component :is="undoIcon" :size="12" />
                </button>
                <!-- 编辑 / 保存取消 -->
                <button
                  v-if="editingKey !== dimKey"
                  class="edit-dim-btn"
                  @click="startEdit(dimKey)"
                  :disabled="disabled"
                  title="编辑此维度"
                >
                  <component :is="pencilIcon" :size="12" />
                </button>
                <div v-else class="edit-actions">
                  <button class="save-dim-btn" @click="saveEdit" :disabled="disabled">
                    <component :is="checkIcon" :size="12" />
                  </button>
                  <button class="cancel-dim-btn" @click="cancelEdit" :disabled="disabled">
                    <component :is="xIcon" :size="12" />
                  </button>
                </div>
              </div>
            </div>

            <!-- 编辑区域 -->
            <div v-if="editingKey === dimKey" class="dim-edit-area">
              <textarea
                ref="dimTextareaRef"
                v-model="editText"
                class="dim-narrative-textarea"
                rows="3"
                :placeholder="`描述${getLabel(dimKey)}...`"
                @keydown.meta.enter.prevent="saveEdit"
                @keydown.ctrl.enter.prevent="saveEdit"
                @keydown.escape="cancelEdit"
              ></textarea>
              <span class="edit-shortcut-hint">Cmd+Enter 保存 / Esc 取消</span>
            </div>

            <!-- 显示区域 -->
            <div v-else class="dim-display">
              <p class="dim-narrative-text" :class="{ 'dirty-text': isPending(dimKey) }">
                {{ getDisplayText(dimKey) || '(未描述)' }}
              </p>
              <p
                v-if="getEnText(dimKey) && getEnText(dimKey) !== getDisplayText(dimKey)"
                class="dim-narrative-en"
              >
                {{ getEnText(dimKey) }}
              </p>
            </div>
          </div>
        </div>

        <!-- 底部操作栏 -->
        <div class="ir-action-bar">
          <div class="action-left">
            <span v-if="hasPendingEdits" class="action-hint">修改已暂存本地，点击"更新叙事"同步</span>
            <span v-else class="action-hint">点击维度上的编辑按钮修改叙事</span>
          </div>
          <div class="action-right">
            <div class="send-dropdown" v-if="!readonly">
              <button class="send-btn" @click="toggleSendMenu" :disabled="disabled">
                <component :is="sendIcon" :size="14" />
                传递给工具
                <component :is="chevronIcon" :size="12" />
              </button>
              <div v-if="sendMenuOpen" class="send-menu">
                <button
                  v-for="tool in downstreamTools"
                  :key="tool.key"
                  class="send-menu-item"
                  @click="selectTool(tool.key)"
                >
                  <span class="tool-label">{{ tool.label }}</span>
                  <span class="tool-desc">{{ tool.desc }}</span>
                </button>
              </div>
            </div>
          </div>
        </div>

      </div>
    </div>
  </Teleport>
</template>

<script setup lang="ts">
import { ref, computed, nextTick, onMounted, onUnmounted } from 'vue'
import type { VisualBlueprintIR } from './types'
import { IR_DIMENSION_LABELS, IR_DIMENSION_ORDER } from './types'
import {
  Sparkles, BookOpen, AlertCircle, Check, Undo2, Pencil, X, Send, ChevronDown,
} from 'lucide-vue-next'

// ── 图标别名 ──
const sparklesIcon = Sparkles
const bookIcon = BookOpen
const alertIcon = AlertCircle
const checkIcon = Check
const undoIcon = Undo2
const pencilIcon = Pencil
const xIcon = X
const sendIcon = Send
const chevronIcon = ChevronDown

// ── Props & Emits ──

interface Props {
  irData: VisualBlueprintIR
  pendingEdits?: Record<string, string>
  visible: boolean
  disabled?: boolean
  readonly?: boolean
  messageId?: string
}

const props = withDefaults(defineProps<Props>(), {
  pendingEdits: () => ({}),
  visible: false,
  disabled: false,
  readonly: false,
})

const emit = defineEmits<{
  'save-dimension': [key: string, text: string]
  'revert-dimension': [key: string]
  flush: []
  'revert-all': []
  'send-to-tool': [toolKey: string]
  close: []
}>()

// ── 浮窗拖动状态 ──
const position = ref({ x: 0, y: 0 })
const isDragging = ref(false)
const dragOffset = ref({ x: 0, y: 0 })
const hasDragged = ref(false)

const MODAL_WIDTH = 720
const TITLEBAR_HEIGHT = 48

const positionStyle = computed(() => ({
  left: `${position.value.x}px`,
  top: `${position.value.y}px`,
}))

function clamp(val: number, min: number, max: number): number {
  return Math.max(min, Math.min(val, max))
}

function centerModal() {
  position.value = {
    x: Math.round((window.innerWidth - MODAL_WIDTH) / 2),
    y: Math.round(window.innerHeight * 0.06),
  }
}

function onTitleBarPointerDown(e: PointerEvent) {
  if (e.button !== 0) return
  isDragging.value = true
  hasDragged.value = false
  dragOffset.value = {
    x: e.clientX - position.value.x,
    y: e.clientY - position.value.y,
  }
  ;(e.currentTarget as HTMLElement).setPointerCapture(e.pointerId)
  document.addEventListener('pointermove', onPointerMove)
  document.addEventListener('pointerup', onPointerUp)
}

function onPointerMove(e: PointerEvent) {
  if (!isDragging.value) return
  hasDragged.value = true
  position.value = {
    x: clamp(e.clientX - dragOffset.value.x, 0, window.innerWidth - MODAL_WIDTH),
    y: clamp(e.clientY - dragOffset.value.y, 0, window.innerHeight - TITLEBAR_HEIGHT),
  }
}

function onPointerUp() {
  if (!isDragging.value) return
  isDragging.value = false
  document.removeEventListener('pointermove', onPointerMove)
  document.removeEventListener('pointerup', onPointerUp)
}

function handleClose() {
  emit('close')
}

function onDocumentKeydown(e: KeyboardEvent) {
  if (e.key === 'Escape' && props.visible && editingKey.value === null) {
    handleClose()
  }
}

// ── 编辑状态 ──

const editingKey = ref<string | null>(null)
const editText = ref('')
const dimTextareaRef = ref<HTMLTextAreaElement | null>(null)
const sendMenuOpen = ref(false)

// ── 下游工具列表 ──

const downstreamTools = [
  { key: 'sdxl', label: 'SDXL 标签提示词', desc: '生成 Danbooru 标签风格的 SDXL 提示词' },
  { key: 'flux', label: 'Flux 自然语言', desc: '生成 Flux 模型用的自然语言叙事提示词' },
  { key: 'cloud', label: '云端导演提示词', desc: '生成云端模型的导演级指令' },
]

// ── 计算属性 ──

const dimensionOrder = IR_DIMENSION_ORDER

const hasPendingEdits = computed(() => Object.keys(props.pendingEdits).length > 0)
const pendingCount = computed(() => Object.keys(props.pendingEdits).length)

const sourceTypeLabel = computed(() => {
  const t = props.irData.meta?.source_type
  return t === 'image' ? '图片' : t === 'intent' ? '文字意图' : t || '未知'
})

const taskModeLabel = computed(() => {
  const m = props.irData.meta?.task_mode
  const labels: Record<string, string> = {
    general: '通用', character_design: '角色设计', composition_pose: '构图姿态',
    style_reference: '画风参考', scene_environment: '场景环境',
    comic: '漫画分格',
  }
  return labels[m] || m || '通用'
})

/** v2.0: key_concepts 摘要 (替代旧 model_targets) */
const keyConceptsSummary = computed(() => {
  const kcs = props.irData.key_concepts
  if (!kcs || kcs.length === 0) return '—'
  const core = kcs.filter(k => k.importance === 'core').length
  const important = kcs.filter(k => k.importance === 'important').length
  return `${kcs.length} 个 (核心 ${core} + 重要 ${important})`
})

/** v2.0: 全景叙事已移除，将 director_notes 维度作为创作概要展示 */
const directorNotesText = computed(() => {
  const dn = props.irData.dimension_narratives?.director_notes?.cn
  if (dn && dn.trim()) return dn
  // 回退: 旧格式 panoramic_narrative (向后兼容)
  const pn = props.irData.panoramic_narrative?.cn
  if (pn && pn.trim()) return pn
  return '(未生成 — 请检查叙事文本是否包含导演备注/情绪母题)'
})

const createdAtDisplay = computed(() => {
  const ts = props.irData.meta?.created_at
  if (!ts) return ''
  try {
    return new Date(ts).toLocaleDateString('zh-CN', { month: 'short', day: 'numeric', hour: '2-digit', minute: '2-digit' })
  } catch {
    return ts.slice(0, 16)
  }
})

// ── v2.0 溯源判断 (从 key_concepts 推导，替代已移除的 provenance) ──

/** 源码优先级: user_stated > inferred > defaulted > low_confidence */
const SOURCE_PRIORITY: Record<string, number> = {
  user_stated: 4, inferred: 3, defaulted: 2, low_confidence: 1,
}

/** 从 key_concepts 推导每个维度的最强来源 */
const derivedDimensionSource = computed<Record<string, string>>(() => {
  const dimSource: Record<string, number> = {}
  const kcs = props.irData.key_concepts
  if (!kcs) return {}

  // 旧格式回退: 使用 provenance
  const prov = props.irData.provenance
  if (prov) {
    const result: Record<string, string> = {}
    for (const f of prov.user_stated_fields || []) result[f] = 'user_stated'
    for (const f of prov.inferred_fields || []) { if (!result[f]) result[f] = 'inferred' }
    for (const f of prov.low_confidence_fields || []) { if (!result[f]) result[f] = 'low_confidence' }
    return result
  }

  for (const kc of kcs) {
    const dim = kc.dimension
    const src = kc.source
    const prio = SOURCE_PRIORITY[src] || 0
    if (prio > (dimSource[dim] || 0)) {
      dimSource[dim] = prio
    }
  }
  // 转回 string key
  const result: Record<string, string> = {}
  const PRIO_TO_SRC: Record<number, string> = { 4: 'user_stated', 3: 'inferred', 2: 'defaulted', 1: 'low_confidence' }
  for (const [dim, prio] of Object.entries(dimSource)) {
    result[dim] = PRIO_TO_SRC[prio] || 'inferred'
  }
  return result
})

function isUserStated(key: string): boolean {
  return derivedDimensionSource.value[key] === 'user_stated'
}

function isInferred(key: string): boolean {
  return derivedDimensionSource.value[key] === 'inferred'
}

function isLowConfidence(key: string): boolean {
  return derivedDimensionSource.value[key] === 'low_confidence'
}

function provenanceClass(key: string): string {
  if (isUserStated(key)) return 'prov-user'
  if (isLowConfidence(key)) return 'prov-low'
  if (isInferred(key)) return 'prov-inferred'
  // defaulted → 视为 inferred 级别
  if (derivedDimensionSource.value[key] === 'defaulted') return 'prov-inferred'
  return 'prov-unknown'
}

function provenanceTitle(key: string): string {
  const src = derivedDimensionSource.value[key]
  if (src === 'user_stated') return '用户明确描述'
  if (src === 'low_confidence') return 'AI 不太确定，建议确认'
  if (src === 'inferred') return 'AI 推断补充'
  if (src === 'defaulted') return 'AI 默认补全'
  return '来源未知'
}

// ── 显示文本 ──

function isPending(key: string): boolean {
  return key in props.pendingEdits
}

function getDisplayText(key: string): string {
  if (isPending(key)) return props.pendingEdits[key]
  return props.irData.dimension_narratives?.[key]?.cn || ''
}

function getEnText(key: string): string {
  return props.irData.dimension_narratives?.[key]?.en || ''
}

function getLabel(key: string): string {
  return IR_DIMENSION_LABELS[key] || key
}

// ── 编辑交互 ──

function startEdit(key: string) {
  editingKey.value = key
  editText.value = getDisplayText(key)
  nextTick(() => {
    if (Array.isArray(dimTextareaRef.value)) {
      dimTextareaRef.value[0]?.focus()
    } else {
      dimTextareaRef.value?.focus()
    }
  })
}

function cancelEdit() {
  editingKey.value = null
  editText.value = ''
}

function saveEdit() {
  const key = editingKey.value
  if (!key) return
  const text = editText.value.trim()
  editingKey.value = null
  if (text) {
    emit('save-dimension', key, text)
  } else {
    cancelEdit()
  }
}

function toggleSendMenu() {
  sendMenuOpen.value = !sendMenuOpen.value
}

function selectTool(toolKey: string) {
  sendMenuOpen.value = false
  emit('send-to-tool', toolKey)
}

// 点击外部关闭下拉
function onDocumentClick(e: MouseEvent) {
  if (sendMenuOpen.value && !(e.target as HTMLElement).closest('.send-dropdown')) {
    sendMenuOpen.value = false
  }
}

// ── 生命周期 ──

onMounted(() => {
  document.addEventListener('click', onDocumentClick)
  document.addEventListener('keydown', onDocumentKeydown)
  centerModal()
})

onUnmounted(() => {
  document.removeEventListener('click', onDocumentClick)
  document.removeEventListener('keydown', onDocumentKeydown)
  document.removeEventListener('pointermove', onPointerMove)
  document.removeEventListener('pointerup', onPointerUp)
})

defineExpose({ startEdit, cancelEdit })
</script>

<style scoped>
/* ═══════════════════════════════════════════════════════════════
   浮窗容器
   ═══════════════════════════════════════════════════════════════ */
.ir-editor-modal {
  /* ── 组件级主题适配器 (引用全局 Layer 3 语义 Token) ── */
  --ir-bg: var(--color-surface-card);
  --ir-bg-muted: var(--color-surface-muted);
  --ir-bg-input: var(--color-surface-input);
  --ir-text: var(--color-text-body);
  --ir-text-heading: var(--color-text-heading);
  --ir-text-muted: var(--color-text-muted);
  --ir-border: var(--color-border-card);
  --ir-border-strong: var(--color-border-input);
  --ir-accent: var(--color-brand-primary);
  --ir-accent-hover: var(--color-brand-primary-hover);
  --ir-accent-soft: var(--color-brand-primary-soft);
  --ir-success: var(--color-status-success);
  --ir-success-soft: var(--color-status-success-soft);
  --ir-success-border: var(--color-status-success-border);
  --ir-warning: var(--color-status-warning);
  --ir-warning-soft: var(--color-status-warning-soft);
  --ir-warning-border: var(--color-status-warning-border);
  --ir-error: var(--color-status-error);
  --ir-error-soft: var(--color-status-error-soft);
  --ir-error-border: var(--color-status-error-border);
  --ir-purple: var(--color-status-purple);
  --ir-purple-soft: var(--color-status-purple-soft);
  --ir-purple-border: var(--color-status-purple-border);
  --ir-hover: var(--color-interact-hover);
  --ir-active: var(--color-interact-active);
  --ir-shadow: var(--shadow-card);

  position: fixed;
  z-index: 1000;
  width: 720px;
  max-height: 88vh;
  background: var(--ir-bg);
  border: 1px solid var(--ir-border);
  border-radius: 14px;
  box-shadow: var(--ir-shadow);
  display: flex;
  flex-direction: column;
  overflow: hidden;
  user-select: none;
  transition: box-shadow 0.15s;
}

.ir-editor-modal.ir-dragging {
  box-shadow: var(--shadow-2xl);
}

/* ═══════════════════════════════════════════════════════════════
   标题栏 (拖动柄)
   ═══════════════════════════════════════════════════════════════ */
.ir-modal-titlebar {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 0 16px;
  height: v-bind(TITLEBAR_HEIGHT + 'px');
  cursor: grab;
  background: linear-gradient(135deg, var(--ir-accent-soft) 0%, transparent 100%);
  border-bottom: 1px solid var(--ir-border);
  flex-shrink: 0;
  touch-action: none;
}

.ir-modal-titlebar:active {
  cursor: grabbing;
}

.titlebar-left {
  display: flex;
  align-items: center;
  gap: 8px;
  flex: 1;
  min-width: 0;
}

.titlebar-icon {
  color: var(--ir-accent);
  flex-shrink: 0;
}

.titlebar-title {
  font-weight: 700;
  font-size: 0.92rem;
  color: var(--ir-text-heading);
  letter-spacing: 0.01em;
}

.titlebar-subtitle {
  font-size: 0.7rem;
  color: var(--ir-text-muted);
  font-weight: 400;
  letter-spacing: 0.03em;
}

.titlebar-dirty-badge {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  min-width: 18px;
  height: 18px;
  padding: 0 5px;
  background: var(--ir-warning-soft);
  border: 1px solid var(--ir-warning-border);
  border-radius: 9px;
  font-size: 0.65rem;
  font-weight: 700;
  color: var(--ir-warning);
  line-height: 1;
}

.titlebar-close-btn {
  display: flex;
  align-items: center;
  justify-content: center;
  width: 30px;
  height: 30px;
  border-radius: 7px;
  background: transparent;
  border: none;
  color: var(--ir-text-muted);
  cursor: pointer;
  transition: all 0.15s;
  flex-shrink: 0;
}

.titlebar-close-btn:hover {
  background: var(--ir-error-soft);
  color: var(--ir-error);
}

/* ═══════════════════════════════════════════════════════════════
   可滚动内容区
   ═══════════════════════════════════════════════════════════════ */
.ir-modal-body {
  flex: 1;
  overflow-y: auto;
  max-height: calc(88vh - v-bind(TITLEBAR_HEIGHT + 'px'));
  overscroll-behavior: contain;
}

.ir-modal-body::-webkit-scrollbar {
  width: 5px;
}

.ir-modal-body::-webkit-scrollbar-track {
  background: transparent;
}

.ir-modal-body::-webkit-scrollbar-thumb {
  background: var(--ir-hover);
  border-radius: 3px;
}

.ir-modal-body::-webkit-scrollbar-thumb:hover {
  background: var(--ir-active);
}

/* ═══════════════════════════════════════════════════════════════
   元信息栏
   ═══════════════════════════════════════════════════════════════ */
.ir-meta-bar {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 10px 16px;
  font-size: 0.73rem;
  color: var(--ir-text-muted);
  background: var(--ir-bg-muted);
  border-bottom: 1px solid var(--ir-border);
  flex-wrap: wrap;
}

.meta-item {
  display: inline-flex;
  align-items: center;
  gap: 4px;
}

.meta-label {
  color: var(--ir-text-muted);
  opacity: 0.7;
}

.meta-value {
  color: var(--ir-text);
  font-weight: 500;
}

.meta-sep {
  color: var(--ir-border);
}

/* ═══════════════════════════════════════════════════════════════
   全景叙事
   ═══════════════════════════════════════════════════════════════ */
.ir-panoramic {
  padding: 14px 18px;
  border-bottom: 1px solid var(--ir-border);
}

.section-label {
  display: flex;
  align-items: center;
  gap: 6px;
  font-size: 0.76rem;
  font-weight: 600;
  color: var(--ir-text-muted);
  margin-bottom: 8px;
}

.panoramic-text {
  margin: 0;
  font-size: 0.9rem;
  line-height: 1.7;
  color: var(--ir-text);
}

.panoramic-text-en {
  margin: 6px 0 0;
  font-size: 0.8rem;
  line-height: 1.55;
  color: var(--ir-text-muted);
  font-style: italic;
}

/* ═══════════════════════════════════════════════════════════════
   Pending 操作栏
   ═══════════════════════════════════════════════════════════════ */
.pending-actions-bar {
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 10px 16px;
  background: var(--ir-warning-soft);
  border-bottom: 1px solid var(--ir-warning-border);
}

.pending-hint {
  flex: 1;
  font-size: 0.78rem;
  color: var(--ir-warning);
  display: flex;
  align-items: center;
  gap: 6px;
}

.flush-btn {
  display: flex;
  align-items: center;
  gap: 5px;
  padding: 6px 14px;
  background: var(--ir-success-soft);
  border: 1px solid var(--ir-success-border);
  border-radius: 7px;
  color: var(--ir-success);
  font-size: 0.78rem;
  font-weight: 600;
  cursor: pointer;
  transition: all 0.2s;
}

.flush-btn:hover:not(:disabled) { filter: brightness(1.2); }
.flush-btn:disabled { opacity: 0.5; cursor: not-allowed; }

.revert-all-btn {
  display: flex;
  align-items: center;
  gap: 5px;
  padding: 6px 12px;
  background: var(--ir-error-soft);
  border: 1px solid var(--ir-error-border);
  border-radius: 7px;
  color: var(--ir-error);
  font-size: 0.78rem;
  cursor: pointer;
  transition: all 0.2s;
}

.revert-all-btn:hover:not(:disabled) { filter: brightness(1.2); }
.revert-all-btn:disabled { opacity: 0.5; cursor: not-allowed; }

/* ═══════════════════════════════════════════════════════════════
   15 维度网格
   ═══════════════════════════════════════════════════════════════ */
.dimensions-grid {
  display: grid;
  grid-template-columns: repeat(2, 1fr);
  gap: 10px;
  padding: 14px 16px;
}

@media (max-width: 600px) {
  .dimensions-grid {
    grid-template-columns: 1fr;
  }
}

.dimension-cell {
  background: var(--ir-bg-muted);
  border: 1px solid var(--ir-border);
  border-radius: 8px;
  padding: 10px 12px;
  transition: border-color 0.2s, box-shadow 0.2s;
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.dimension-cell:hover { border-color: var(--ir-border-strong); }
.dimension-cell.editing {
  border-color: var(--ir-accent);
  box-shadow: 0 0 0 2px var(--ir-accent-soft);
}
.dimension-cell.dirty { border-color: var(--ir-warning-border); }
.dimension-cell.low-confidence { border-left: 2px solid var(--ir-warning); }

.dim-cell-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
}

.dim-label {
  font-size: 0.78rem;
  font-weight: 600;
  color: var(--ir-text);
}

.dim-header-right {
  display: flex;
  align-items: center;
  gap: 4px;
}

/* ── 溯源圆点 ── */
.provenance-dot {
  display: inline-block;
  width: 7px;
  height: 7px;
  border-radius: 50%;
  flex-shrink: 0;
}

.provenance-dot.prov-user { background: var(--ir-success); box-shadow: 0 0 4px var(--ir-success-soft); }
.provenance-dot.prov-inferred { background: var(--ir-warning); box-shadow: 0 0 4px var(--ir-warning-soft); }
.provenance-dot.prov-low { background: var(--ir-error); box-shadow: 0 0 4px var(--ir-error-soft); animation: pulse-low 2s infinite; }
.provenance-dot.prov-unknown { background: var(--ir-text-muted); opacity: 0.4; }

@keyframes pulse-low {
  0%, 100% { opacity: 1; }
  50% { opacity: 0.4; }
}

/* ── 编辑按钮 ── */
.edit-dim-btn, .revert-dim-btn {
  display: flex;
  align-items: center;
  justify-content: center;
  width: 24px;
  height: 24px;
  background: var(--ir-hover);
  border: 1px solid var(--ir-border);
  border-radius: 5px;
  cursor: pointer;
  color: var(--ir-text-muted);
  transition: all 0.15s;
}

.edit-dim-btn:hover:not(:disabled) { background: var(--ir-accent-soft); color: var(--ir-accent); border-color: var(--ir-accent); }
.edit-dim-btn:disabled { opacity: 0.4; cursor: not-allowed; }
.revert-dim-btn { color: var(--ir-error); }
.revert-dim-btn:hover { background: var(--ir-error-soft); border-color: var(--ir-error-border); }

.edit-actions { display: flex; gap: 3px; }

.save-dim-btn, .cancel-dim-btn {
  display: flex;
  align-items: center;
  justify-content: center;
  width: 24px;
  height: 24px;
  border-radius: 5px;
  cursor: pointer;
  border: 1px solid transparent;
  transition: all 0.15s;
}

.save-dim-btn {
  background: var(--ir-success-soft);
  border-color: var(--ir-success-border);
  color: var(--ir-success);
}
.save-dim-btn:hover:not(:disabled) { filter: brightness(1.2); }
.cancel-dim-btn {
  background: var(--ir-hover);
  border-color: var(--ir-border);
  color: var(--ir-text-muted);
}
.cancel-dim-btn:hover:not(:disabled) { background: var(--ir-active); }

/* ── 编辑区 ── */
.dim-edit-area {
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.dim-narrative-textarea {
  width: 100%;
  min-height: 56px;
  padding: 8px;
  background: var(--ir-bg-input);
  border: 1px solid var(--ir-accent);
  border-radius: 6px;
  color: var(--ir-text);
  font-size: 0.82rem;
  line-height: 1.55;
  resize: vertical;
  font-family: inherit;
  outline: none;
}

.dim-narrative-textarea:focus {
  border-color: var(--ir-accent);
  box-shadow: 0 0 0 3px var(--ir-accent-soft);
}

.edit-shortcut-hint {
  font-size: 10px;
  color: var(--ir-text-muted);
  opacity: 0.5;
  text-align: right;
}

/* ── 显示区 ── */
.dim-display {
  display: flex;
  flex-direction: column;
  gap: 3px;
}

.dim-narrative-text {
  margin: 0;
  font-size: 0.82rem;
  line-height: 1.55;
  color: var(--ir-text);
}

.dim-narrative-text.dirty-text {
  color: var(--ir-warning);
  font-style: italic;
}

.dim-narrative-en {
  margin: 0;
  font-size: 0.7rem;
  line-height: 1.4;
  color: var(--ir-text-muted);
  font-style: italic;
}

/* ═══════════════════════════════════════════════════════════════
   底部操作栏
   ═══════════════════════════════════════════════════════════════ */
.ir-action-bar {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 10px 16px;
  border-top: 1px solid var(--ir-border);
  background: var(--ir-bg-muted);
}

.action-left { flex: 1; }

.action-hint {
  font-size: 0.73rem;
  color: var(--ir-text-muted);
}

.action-right {
  display: flex;
  gap: 8px;
}

/* ── 发送下拉菜单 ── */
.send-dropdown { position: relative; }

.send-btn {
  display: flex;
  align-items: center;
  gap: 5px;
  padding: 7px 16px;
  background: var(--ir-accent-soft);
  border: 1px solid var(--ir-accent);
  border-radius: 7px;
  color: var(--ir-accent);
  font-size: 0.8rem;
  font-weight: 500;
  cursor: pointer;
  transition: all 0.2s;
}

.send-btn:hover:not(:disabled) { filter: brightness(1.15); }
.send-btn:disabled { opacity: 0.5; cursor: not-allowed; }

.send-menu {
  position: absolute;
  bottom: calc(100% + 6px);
  right: 0;
  min-width: 240px;
  background: var(--ir-bg);
  border: 1px solid var(--ir-border-strong);
  border-radius: 9px;
  box-shadow: var(--ir-shadow);
  z-index: 1010;
  overflow: hidden;
}

.send-menu-item {
  display: flex;
  flex-direction: column;
  gap: 2px;
  width: 100%;
  padding: 10px 14px;
  background: transparent;
  border: none;
  border-bottom: 1px solid var(--ir-border);
  color: var(--ir-text);
  cursor: pointer;
  text-align: left;
  transition: background 0.15s;
}

.send-menu-item:last-child { border-bottom: none; }
.send-menu-item:hover { background: var(--ir-accent-soft); }

.tool-label {
  font-size: 0.82rem;
  font-weight: 500;
}

.tool-desc {
  font-size: 0.7rem;
  color: var(--ir-text-muted);
}

/* ═══════════════════════════════════════════════════════════════
   响应式
   ═══════════════════════════════════════════════════════════════ */
@media (max-width: 800px) {
  .ir-editor-modal {
    width: calc(100vw - 16px);
    max-height: 92vh;
    border-radius: 10px;
  }
  .ir-modal-body {
    max-height: calc(92vh - v-bind(TITLEBAR_HEIGHT + 'px'));
  }
}
</style>
