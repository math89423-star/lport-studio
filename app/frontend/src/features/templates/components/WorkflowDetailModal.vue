<!-- features/templates/components/WorkflowDetailModal.vue -->
<script setup lang="ts">
import { ref, computed, watch } from 'vue'
import {
  GitBranch, X, Image, Trash2, Zap, Pencil, Save,
  Box, ArrowRightLeft, Tag, Plus
} from 'lucide-vue-next'
import type { PipelineWorkflowTemplate } from '../types'
import { useNotify } from '@/composables/useNotify'

interface Props {
  workflow: PipelineWorkflowTemplate
}

const props = defineProps<Props>()
const emit = defineEmits<{
  close: []
  load: [id: string]
  delete: [id: string]
  update: [id: string, updates: Partial<PipelineWorkflowTemplate>]
}>()

const notify = useNotify()

// ---- 编辑状态 ----
const isEditing = ref(false)
const editName = ref('')
const editDescription = ref('')
const editTags = ref<string[]>([])
const newTagInput = ref('')
const showTagInput = ref(false)

watch(() => props.workflow, (wf) => {
  editName.value = wf.name
  editDescription.value = wf.description || ''
  editTags.value = [...(wf.tags || [])]
}, { immediate: true })

function startEditing() {
  editName.value = props.workflow.name
  editDescription.value = props.workflow.description || ''
  editTags.value = [...(props.workflow.tags || [])]
  isEditing.value = true
}

function cancelEditing() {
  isEditing.value = false
}

function saveMetadata() {
  const updates: Partial<PipelineWorkflowTemplate> = {}
  if (editName.value !== props.workflow.name) updates.name = editName.value
  if (editDescription.value !== (props.workflow.description || '')) updates.description = editDescription.value
  if (JSON.stringify(editTags.value) !== JSON.stringify(props.workflow.tags || [])) updates.tags = editTags.value
  if (Object.keys(updates).length > 0) {
    emit('update', props.workflow.id, updates)
  }
  isEditing.value = false
}

function addTag() {
  const tag = newTagInput.value.trim()
  if (!tag || editTags.value.includes(tag)) {
    newTagInput.value = ''
    showTagInput.value = false
    return
  }
  editTags.value.push(tag)
  newTagInput.value = ''
  showTagInput.value = false
}

function removeTag(index: number) {
  editTags.value.splice(index, 1)
}

// ---- 封面替换 ----
async function handleThumbnailUpload(event: Event) {
  const input = event.target as HTMLInputElement
  const file = input.files?.[0]
  if (!file) return

  if (!file.type.startsWith('image/')) {
    notify.warning('请选择图片文件')
    input.value = ''
    return
  }

  const formData = new FormData()
  formData.append('thumbnail', file)

  try {
    const resp = await fetch(`/api/templates/workflows/${props.workflow.id}/thumbnail`, {
      method: 'POST',
      body: formData
    })
    if (!resp.ok) {
      const err = await resp.json().catch(() => ({ error: '上传失败' }))
      notify.error(err.error || '封面上传失败')
      return
    }
    const data = await resp.json()
    emit('update', props.workflow.id, { thumbnail: data.thumbnail })
  } catch {
    notify.error('封面上传失败：网络错误')
  } finally {
    input.value = ''
  }
}

// ---- 节点列表 ----
interface NodeInfo {
  id: string
  label: string
  type: string
  category: string
}

const nodes = computed<NodeInfo[]>(() => {
  if (!props.workflow.nodes || !Array.isArray(props.workflow.nodes)) return []
  return props.workflow.nodes.map((n: any) => ({
    id: n.id || '',
    label: n.data?.label || n.label || n.type || '未命名节点',
    type: n.data?.nodeType || n.type || 'unknown',
    category: n.data?.category || 'plugin'
  }))
})

// 节点分类统计
const nodeCategories = computed(() => {
  const cats = new Map<string, { label: string; count: number; color: string }>()
  for (const n of nodes.value) {
    const cat = n.category || 'plugin'
    if (!cats.has(cat)) {
      const meta = categoryMeta(cat)
      cats.set(cat, { label: meta.label, count: 0, color: meta.color })
    }
    cats.get(cat)!.count++
  }
  return Array.from(cats.entries()).map(([key, val]) => ({ key, ...val }))
})

function categoryMeta(cat: string): { label: string; color: string } {
  switch (cat) {
    case 'builtin': return { label: '内置', color: 'var(--color-primary-400)' }
    case 'param_schema': return { label: '参数单', color: 'var(--color-secondary-400, #a78bfa)' }
    case 'workflow_template': return { label: '子工作流', color: 'var(--color-warning-400, #f59e0b)' }
    case 'plugin': return { label: '插件', color: 'var(--color-success-400, #22c55e)' }
    default: return { label: cat, color: 'var(--color-text-muted)' }
  }
}

// ---- 格式化 ----
function formatDate(iso: string): string {
  if (!iso) return ''
  const d = new Date(iso)
  return d.toLocaleDateString('zh-CN', {
    year: 'numeric', month: 'short', day: 'numeric',
    hour: '2-digit', minute: '2-digit'
  })
}

// ---- 删除 ----
async function handleDelete() {
  const ok = await notify.confirmDelete(props.workflow.name)
  if (!ok) return
  emit('delete', props.workflow.id)
  emit('close')
}
</script>

<template>
  <div class="modal-overlay" @click.self="emit('close')">
    <div class="modal-container">
      <!-- 头部 -->
      <div class="modal-header">
        <div class="header-content" v-if="!isEditing">
          <h2 class="modal-title">{{ workflow.name }}</h2>
          <p class="modal-subtitle">{{ workflow.description || '暂无描述' }}</p>
        </div>
        <div class="header-content" v-else>
          <input v-model="editName" class="edit-title-input" placeholder="工作流名称" />
          <textarea v-model="editDescription" class="edit-desc-input" placeholder="工作流描述" rows="2"></textarea>
          <!-- Tag 编辑 -->
          <div class="edit-tags-row">
            <span
              v-for="(tag, idx) in editTags"
              :key="idx"
              class="edit-tag-chip"
            >
              {{ tag }}
              <button @click="removeTag(idx)" class="edit-tag-remove" title="移除标签">&times;</button>
            </span>
            <span v-if="showTagInput" class="edit-tag-input-wrap">
              <input
                v-model="newTagInput"
                class="edit-tag-input"
                placeholder="新标签..."
                @keydown.enter="addTag"
                @keydown.escape="showTagInput = false; newTagInput = ''"
                @blur="addTag"
              />
            </span>
            <button
              v-if="!showTagInput"
              @click="showTagInput = true"
              class="edit-tag-add-btn"
              title="添加标签"
            >
              <component :is="Plus" :size="12" /> 标签
            </button>
          </div>
        </div>
        <div class="header-actions-row">
          <template v-if="!isEditing">
            <button @click="startEditing" class="edit-btn" title="编辑详情">
              <component :is="Pencil" :size="16" />
            </button>
          </template>
          <template v-else>
            <button @click="saveMetadata" class="save-btn">保存</button>
            <button @click="cancelEditing" class="cancel-btn">取消</button>
          </template>
          <button @click="emit('close')" class="close-btn">
            <component :is="X" :size="20" />
          </button>
        </div>
      </div>

      <!-- 主体内容 -->
      <div class="modal-body">
        <!-- 左侧：封面 + 元数据 + 操作 -->
        <div class="info-section">
          <!-- 封面 -->
          <div class="thumbnail-wrapper">
            <div v-if="workflow.thumbnail" class="thumbnail-img-wrap">
              <img :src="workflow.thumbnail" :alt="workflow.name" class="thumbnail-img" />
            </div>
            <div v-else class="thumbnail-placeholder">
              <component :is="GitBranch" :size="48" class="placeholder-icon" />
              <span class="placeholder-text">暂无封面</span>
            </div>
            <!-- 替换封面悬浮层 -->
            <label class="thumbnail-overlay" title="替换封面">
              <component :is="Image" :size="14" class="btn-icon-inline" /> 替换封面
              <input type="file" accept="image/png,image/jpeg,image/webp,image/gif" hidden @change="handleThumbnailUpload" />
            </label>
          </div>

          <!-- 元数据 -->
          <div class="metadata-grid">
            <div class="metadata-item">
              <span class="metadata-label">节点数</span>
              <span class="metadata-value">
                <component :is="Box" :size="14" class="inline-block" />
                {{ workflow.nodeCount }}
              </span>
            </div>
            <div class="metadata-item">
              <span class="metadata-label">连线数</span>
              <span class="metadata-value">
                <component :is="ArrowRightLeft" :size="14" class="inline-block" />
                {{ workflow.edges?.length || 0 }}
              </span>
            </div>
            <div class="metadata-item">
              <span class="metadata-label">创建时间</span>
              <span class="metadata-value text-xs">{{ formatDate(workflow.createdAt) }}</span>
            </div>
            <div class="metadata-item">
              <span class="metadata-label">更新时间</span>
              <span class="metadata-value text-xs">{{ formatDate(workflow.updatedAt) }}</span>
            </div>
          </div>

          <!-- 操作按钮 -->
          <div class="action-buttons">
            <button @click="emit('load', workflow.id)" class="btn-primary">
              <component :is="Zap" :size="14" class="btn-icon-inline" /> 加载到管线编辑器
            </button>
            <button @click="handleDelete" class="btn-danger-outline">
              <component :is="Trash2" :size="14" class="btn-icon-inline" /> 删除工作流
            </button>
          </div>
        </div>

        <!-- 右侧：节点列表 -->
        <div class="tab-content">
          <!-- 节点分类统计 -->
          <div v-if="nodeCategories.length > 0" class="category-bar">
            <span
              v-for="cat in nodeCategories"
              :key="cat.key"
              class="category-chip"
              :style="{ borderColor: cat.color, color: cat.color }"
            >
              {{ cat.label }}
              <span class="category-count">{{ cat.count }}</span>
            </span>
          </div>

          <!-- 节点列表 -->
          <div class="section">
            <h3 class="section-title">
              包含节点 ({{ nodes.length }})
            </h3>

            <div v-if="nodes.length === 0" class="empty-state">
              <component :is="Box" :size="32" class="empty-icon" />
              <p>该工作流不包含任何节点</p>
            </div>

            <div v-else class="node-list">
              <div
                v-for="(node, idx) in nodes"
                :key="node.id || idx"
                class="node-row"
              >
                <div class="node-index">{{ idx + 1 }}</div>
                <div class="node-info">
                  <span class="node-label">{{ node.label }}</span>
                  <span class="node-type">{{ node.type }}</span>
                </div>
                <span
                  class="node-category-badge"
                  :style="{ background: categoryMeta(node.category).color + '20', color: categoryMeta(node.category).color, borderColor: categoryMeta(node.category).color + '40' }"
                >
                  {{ categoryMeta(node.category).label }}
                </span>
              </div>
            </div>
          </div>

          <!-- 标签展示（非编辑模式） -->
          <div v-if="!isEditing && workflow.tags && workflow.tags.length > 0" class="section">
            <h3 class="section-title">标签</h3>
            <div class="tags-display">
              <span v-for="tag in workflow.tags" :key="tag" class="tag-chip">
                <component :is="Tag" :size="11" class="tag-icon" />
                {{ tag }}
              </span>
            </div>
          </div>
        </div>
      </div>
    </div>
  </div>
</template>

<style scoped>
/* ============================================================
   Modal Overlay & Container
   ============================================================ */
.modal-overlay {
  position: fixed; top: 0; left: 0; right: 0; bottom: 0;
  background: rgba(0, 0, 0, 0.82);
  backdrop-filter: blur(12px);
  display: flex; align-items: center; justify-content: center;
  z-index: 1000;
}
.modal-overlay::before {
  content: '';
  position: absolute; inset: 0;
  background:
    radial-gradient(ellipse at 30% 20%, var(--color-brand-primary-soft) 0%, transparent 50%),
    radial-gradient(ellipse at 70% 80%, rgba(139, 92, 246, 0.06) 0%, transparent 50%);
  pointer-events: none;
}

.modal-container {
  position: relative;
  background: linear-gradient(160deg, var(--color-bg-elevated) 0%, var(--color-bg-primary) 60%, var(--color-bg-secondary) 100%);
  border: 1px solid color-mix(in srgb, var(--color-primary-500) 25%, transparent);
  border-radius: 20px;
  width: 90%; max-width: 1100px; max-height: 85vh;
  display: flex; flex-direction: column;
  box-shadow:
    0 4px 32px rgba(0, 0, 0, 0.4),
    0 0 0 1px rgba(255, 255, 255, 0.03) inset,
    0 0 80px -20px var(--color-brand-primary-soft);
  overflow: hidden;
}

/* ============================================================
   Header
   ============================================================ */
.modal-header {
  position: relative;
  display: flex; align-items: flex-start; justify-content: space-between;
  padding: 28px 32px 20px; gap: 16px;
}
.modal-header::after {
  content: '';
  position: absolute; bottom: 0; left: 32px; right: 32px;
  height: 1px;
  background: linear-gradient(90deg, transparent 0%, var(--color-brand-primary-soft) 20%, var(--color-brand-primary-soft) 80%, transparent 100%);
}
.header-content { flex: 1; min-width: 0; }
.modal-title {
  font-size: 26px; font-weight: 700; letter-spacing: -0.01em;
  background: linear-gradient(135deg, var(--color-brand-primary) 0%, var(--color-brand-primary-hover) 100%);
  -webkit-background-clip: text; -webkit-text-fill-color: transparent;
  background-clip: text;
  margin: 0 0 6px 0; line-height: 1.2;
}
.modal-subtitle {
  font-size: 13px; color: var(--color-text-muted); margin: 0; line-height: 1.4;
}
.header-actions-row {
  display: flex; align-items: center; gap: 8px; flex-shrink: 0;
}

.edit-btn {
  display: flex; align-items: center; justify-content: center;
  width: 36px; height: 36px;
  background: var(--color-brand-primary-soft);
  border: 1px solid transparent; border-radius: 10px;
  color: var(--color-brand-primary); cursor: pointer;
  transition: all 0.25s ease;
}
.edit-btn:hover {
  background: var(--color-brand-primary);
  color: var(--color-text-on-brand);
  border-color: var(--color-brand-primary);
  box-shadow: 0 4px 16px var(--color-brand-primary-soft);
  transform: translateY(-1px);
}

.save-btn {
  display: flex; align-items: center; gap: 4px;
  padding: 6px 18px; font-size: 13px; font-weight: 600;
  background: linear-gradient(135deg, #22c55e, #16a34a);
  border: none; border-radius: 8px; color: #fff; cursor: pointer;
  transition: all 0.25s ease; box-shadow: 0 2px 8px rgba(34, 197, 94, 0.25);
}
.save-btn:hover { transform: translateY(-1px); box-shadow: 0 6px 20px rgba(34, 197, 94, 0.4); }

.cancel-btn {
  padding: 6px 16px; font-size: 13px; font-weight: 500;
  background: var(--color-surface-muted); border: 1px solid var(--color-border-card);
  border-radius: 8px; color: var(--color-text-muted); cursor: pointer;
  transition: all 0.2s;
}
.cancel-btn:hover { background: var(--color-interact-hover); color: var(--color-text-body); }

.close-btn {
  display: flex; align-items: center; justify-content: center;
  width: 36px; height: 36px;
  background: transparent; border: none; border-radius: 10px;
  color: var(--color-text-muted); cursor: pointer;
  transition: all 0.2s;
}
.close-btn:hover { background: var(--color-interact-hover); color: var(--color-brand-primary); }

/* 编辑模式表单 */
.edit-title-input {
  width: 100%; background: var(--color-surface-input);
  border: 1px solid var(--color-border-focus); border-radius: 8px;
  color: var(--color-text-heading); font-size: 22px; font-weight: 700;
  padding: 10px 14px; margin-bottom: 8px;
  transition: border-color 0.2s;
}
.edit-title-input:focus { outline: none; border-color: var(--color-brand-primary); box-shadow: 0 0 0 3px var(--color-brand-primary-soft); }
.edit-desc-input {
  width: 100%; background: var(--color-surface-input);
  border: 1px solid var(--color-border-card); border-radius: 8px;
  color: var(--color-text-body); font-size: 13px;
  padding: 10px 14px; resize: vertical; font-family: inherit; margin-bottom: 8px;
  transition: border-color 0.2s;
}
.edit-desc-input:focus { outline: none; border-color: var(--color-brand-primary); box-shadow: 0 0 0 3px var(--color-brand-primary-soft); }

/* 标签编辑行 */
.edit-tags-row {
  display: flex; flex-wrap: wrap; gap: 6px; align-items: center;
}
.edit-tag-chip {
  display: inline-flex; align-items: center; gap: 4px;
  padding: 3px 10px; font-size: 11px; font-weight: 500;
  background: var(--color-brand-primary-soft);
  border: 1px solid var(--color-brand-primary-soft);
  border-radius: 100px; color: var(--color-text-link);
}
.edit-tag-remove {
  display: flex; align-items: center; justify-content: center;
  width: 14px; height: 14px; padding: 0; border: none;
  background: transparent; color: var(--color-text-muted);
  cursor: pointer; border-radius: 50%; font-size: 11px; line-height: 1;
}
.edit-tag-remove:hover { background: var(--color-status-error-soft); color: var(--color-status-error); }
.edit-tag-input-wrap {
  display: inline-flex;
}
.edit-tag-input {
  width: 80px; padding: 3px 8px; font-size: 11px;
  background: var(--color-surface-input); border: 1px solid var(--color-border-focus);
  border-radius: 100px; color: var(--color-text-body); outline: none;
}
.edit-tag-input:focus { border-color: var(--color-brand-primary); }
.edit-tag-add-btn {
  display: inline-flex; align-items: center; gap: 3px;
  padding: 3px 10px; font-size: 11px; font-weight: 500;
  background: transparent; border: 1px dashed var(--color-border-card);
  border-radius: 100px; color: var(--color-text-muted); cursor: pointer;
  transition: all 0.2s;
}
.edit-tag-add-btn:hover { border-color: var(--color-brand-primary); color: var(--color-brand-primary); }

/* ============================================================
   Modal Body — 双栏布局
   ============================================================ */
.modal-body {
  flex: 1; overflow-y: auto; padding: 24px 32px 32px;
  display: grid; grid-template-columns: 300px 1fr; gap: 32px;
}
.modal-body::-webkit-scrollbar { width: 5px; }
.modal-body::-webkit-scrollbar-track { background: transparent; }
.modal-body::-webkit-scrollbar-thumb { background: var(--color-widget-scrollbar-thumb); border-radius: 10px; }
.modal-body::-webkit-scrollbar-thumb:hover { background: var(--color-widget-scrollbar-thumb-hover); }

/* ============================================================
   Left Sidebar — 封面 + 元数据 + 操作按钮
   ============================================================ */
.info-section { display: flex; flex-direction: column; gap: 16px; }

/* 封面容器 */
.thumbnail-wrapper {
  width: 100%; aspect-ratio: 16 / 9; border-radius: 14px; overflow: hidden;
  position: relative;
  border: 1px solid var(--color-border-card);
  box-shadow:
    0 0 0 1px rgba(255, 255, 255, 0.04) inset,
    0 8px 32px rgba(0, 0, 0, 0.3);
  transition: box-shadow 0.3s ease;
}
.thumbnail-wrapper:hover {
  box-shadow:
    0 0 0 1px rgba(255, 255, 255, 0.06) inset,
    0 12px 40px rgba(0, 0, 0, 0.4),
    0 0 30px -5px var(--color-brand-primary-soft);
}

/* 有封面图 */
.thumbnail-img-wrap {
  width: 100%; height: 100%;
}
.thumbnail-img {
  width: 100%; height: 100%; object-fit: cover;
  transition: transform 0.5s ease;
}
.thumbnail-wrapper:hover .thumbnail-img { transform: scale(1.05); }

/* 无封面占位 */
.thumbnail-placeholder {
  width: 100%; height: 100%;
  display: flex; flex-direction: column; align-items: center; justify-content: center;
  gap: 10px;
  background: linear-gradient(135deg, var(--color-brand-primary-soft), rgba(255, 0, 170, 0.06));
}
.placeholder-icon { color: var(--color-brand-primary); opacity: 0.35; }
.placeholder-text { font-size: 13px; color: var(--color-text-muted); }

/* 悬浮替换封面层 */
.thumbnail-wrapper::after {
  content: '';
  position: absolute; bottom: 0; left: 0; right: 0; height: 60%;
  background: linear-gradient(to top, rgba(0,0,0,0.7) 0%, transparent 100%);
  pointer-events: none; opacity: 0; transition: opacity 0.3s;
}
.thumbnail-wrapper:hover::after { opacity: 1; }
.thumbnail-overlay {
  position: absolute; bottom: 12px; left: 50%; transform: translateX(-50%);
  padding: 6px 18px; font-size: 12px; font-weight: 600; z-index: 2;
  background: rgba(0, 0, 0, 0.75); backdrop-filter: blur(4px);
  border: 1px solid rgba(255, 255, 255, 0.1);
  border-radius: 100px; color: var(--color-brand-primary);
  cursor: pointer; opacity: 0; transition: all 0.3s ease;
  white-space: nowrap;
}
.thumbnail-wrapper:hover .thumbnail-overlay { opacity: 1; }

/* 元数据卡片 */
.metadata-grid { display: grid; grid-template-columns: repeat(2, 1fr); gap: 10px; }
.metadata-item {
  position: relative;
  background: linear-gradient(135deg, var(--color-surface-card-alt), var(--color-surface-card));
  border: 1px solid var(--color-border-card); border-radius: 10px;
  padding: 12px; display: flex; flex-direction: column; gap: 4px;
  transition: all 0.25s ease;
}
.metadata-item::before {
  content: '';
  position: absolute; left: 0; top: 12px; bottom: 12px;
  width: 2px; border-radius: 2px;
  background: var(--color-brand-primary);
  opacity: 0.5; transition: opacity 0.25s;
}
.metadata-item:hover { border-color: var(--color-border-input); }
.metadata-item:hover::before { opacity: 1; }
.metadata-label {
  font-size: 10px; font-weight: 600; letter-spacing: 0.04em;
  color: var(--color-text-muted); text-transform: uppercase;
}
.metadata-value {
  font-size: 13px; font-weight: 600; color: var(--color-text-heading);
  display: flex; align-items: center; gap: 4px;
}
.text-xs { font-size: 11px; }

/* 操作按钮 */
.action-buttons { display: flex; flex-direction: column; gap: 10px; }
.btn-primary {
  padding: 12px 18px; border-radius: 10px; font-size: 14px; font-weight: 600;
  cursor: pointer; transition: all 0.3s cubic-bezier(0.4, 0, 0.2, 1);
  display: flex; align-items: center; justify-content: center; gap: 8px;
  border: none;
  background: linear-gradient(135deg, var(--color-brand-primary) 0%, var(--color-brand-primary-hover) 100%);
  color: var(--color-text-on-brand);
  box-shadow: 0 4px 16px var(--color-brand-primary-soft);
}
.btn-primary:hover {
  transform: translateY(-2px);
  box-shadow: 0 8px 28px var(--color-brand-primary-soft), 0 0 0 2px var(--color-brand-primary-soft);
}
.btn-danger-outline {
  padding: 10px 16px; border-radius: 10px; font-size: 13px; font-weight: 500;
  cursor: pointer; transition: all 0.2s;
  display: flex; align-items: center; justify-content: center; gap: 8px;
  background: transparent; border: 1px solid var(--color-status-error-border, rgba(255, 0, 85, 0.3));
  color: var(--color-status-error, #ff0055);
}
.btn-danger-outline:hover {
  background: var(--color-status-error-soft, rgba(255, 0, 85, 0.1));
  border-color: var(--color-status-error, #ff0055);
}

/* ============================================================
   Right Content — 节点列表
   ============================================================ */
.tab-content {
  display: flex; flex-direction: column; gap: 20px;
  min-height: 0; overflow-y: auto;
}
.tab-content::-webkit-scrollbar { width: 4px; }
.tab-content::-webkit-scrollbar-track { background: transparent; }
.tab-content::-webkit-scrollbar-thumb { background: var(--color-widget-scrollbar-thumb); border-radius: 10px; }

/* 分类统计栏 */
.category-bar { display: flex; flex-wrap: wrap; gap: 8px; }
.category-chip {
  display: inline-flex; align-items: center; gap: 6px;
  padding: 5px 12px; font-size: 12px; font-weight: 600;
  border-radius: 8px; border: 1px solid;
  background: transparent;
}
.category-count {
  font-size: 11px; opacity: 0.7; min-width: 16px; text-align: center;
  background: rgba(255,255,255,0.06); border-radius: 4px; padding: 1px 5px;
}

/* Section */
.section { display: flex; flex-direction: column; gap: 12px; }

/* Section title */
.section-title {
  font-size: 15px; font-weight: 700; color: var(--color-text-heading); margin: 0;
  display: flex; align-items: center; gap: 8px;
}
.section-title::before {
  content: '';
  width: 6px; height: 6px; border-radius: 50%;
  background: var(--color-brand-primary);
  box-shadow: 0 0 8px var(--color-brand-primary-soft);
  flex-shrink: 0;
}

/* 空状态 */
.empty-state {
  display: flex; flex-direction: column; align-items: center; gap: 8px;
  padding: 48px 20px;
  background: var(--color-surface-card); border: 1px dashed var(--color-border-card);
  border-radius: 12px; color: var(--color-text-muted);
}
.empty-icon { opacity: 0.4; }

/* 节点列表 */
.node-list { display: flex; flex-direction: column; gap: 0; }

.node-row {
  display: flex; align-items: center; gap: 14px;
  padding: 12px 16px;
  background: linear-gradient(135deg, var(--color-surface-card), var(--color-surface-card-alt));
  border-bottom: 1px solid var(--color-border-card);
  transition: all 0.2s ease;
}
.node-row:first-child { border-radius: 10px 10px 0 0; }
.node-row:last-child { border-radius: 0 0 10px 10px; border-bottom: none; }
.node-row:first-child:last-child { border-radius: 10px; }
.node-row:hover { background: var(--color-interact-hover); }

.node-index {
  width: 26px; height: 26px; display: flex; align-items: center; justify-content: center;
  font-size: 11px; font-weight: 700; border-radius: 8px;
  background: var(--color-brand-primary-soft); color: var(--color-brand-primary);
  flex-shrink: 0;
}
.node-info { display: flex; flex-direction: column; gap: 3px; flex: 1; min-width: 0; }
.node-label {
  font-size: 14px; font-weight: 600; color: var(--color-text-heading);
  white-space: nowrap; overflow: hidden; text-overflow: ellipsis;
}
.node-type {
  font-size: 11px; color: var(--color-text-muted);
  font-family: 'SF Mono', 'Fira Code', monospace;
}
.node-category-badge {
  padding: 3px 10px; font-size: 10px; font-weight: 600;
  border: 1px solid; border-radius: 100px;
  white-space: nowrap; flex-shrink: 0;
}

/* 标签展示 */
.tags-display { display: flex; flex-wrap: wrap; gap: 6px; }
.tag-chip {
  display: inline-flex; align-items: center; gap: 4px;
  padding: 5px 12px; font-size: 12px; font-weight: 500;
  background: var(--color-brand-primary-soft);
  border: 1px solid var(--color-brand-primary-soft);
  border-radius: 100px; color: var(--color-text-link);
}
.tag-icon { opacity: 0.6; }

/* 通用 */
.btn-icon-inline { flex-shrink: 0; }
.inline-block { display: inline-block; flex-shrink: 0; }
</style>
