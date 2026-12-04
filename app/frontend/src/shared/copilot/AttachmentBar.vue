<!-- features/pipeline/components/AttachmentBar.vue — 会话资料档案入口 + 弹窗 -->
<script setup lang="ts">
import { ref, computed, watch, onUnmounted } from 'vue'
import { FileText, Image, Trash2, X, Paperclip, FolderOpen } from 'lucide-vue-next'
import { useNotify } from '@/composables/useNotify'

export interface Attachment {
  id: number
  session_id: string
  filename: string
  kind: 'doc' | 'image'
  storage_path: string
  processed: any
  created_at: string
  url?: string
}

interface Props {
  attachments: Attachment[]
  loading?: boolean
  sessionId?: string | null
}

interface Emits {
  (e: 'delete', attachmentId: number): Promise<void>
}

const props = withDefaults(defineProps<Props>(), {
  loading: false,
  sessionId: null,
})

const emit = defineEmits<Emits>()

const notify = useNotify()

// ── 弹窗状态 ──
const showModal = ref(false)

// ── 图片预览 ──
const previewImage = ref<string | null>(null)

function openPreview(url: string) {
  previewImage.value = url
}

function closePreview() {
  previewImage.value = null
}

function onPreviewKeydown(e: KeyboardEvent) {
  if (e.key === 'Escape') closePreview()
}

watch(previewImage, (val) => {
  if (val) {
    document.addEventListener('keydown', onPreviewKeydown)
  } else {
    document.removeEventListener('keydown', onPreviewKeydown)
  }
})

onUnmounted(() => {
  document.removeEventListener('keydown', onPreviewKeydown)
})

// ── 计算属性 ──
const attachmentCount = computed(() => props.attachments.length)

function formatTime(isoStr: string): string {
  const d = new Date(isoStr)
  return d.toLocaleString('zh-CN', {
    month: 'short', day: 'numeric',
    hour: '2-digit', minute: '2-digit',
  })
}

function docEntryCount(att: Attachment): number {
  if (att.kind === 'doc' && Array.isArray(att.processed)) {
    return att.processed.length
  }
  return 0
}

function hasVlmDesc(att: Attachment): boolean {
  if (att.kind === 'image' && att.processed && typeof att.processed === 'object') {
    return !!att.processed.vlm_description
  }
  return false
}

// ── 删除逻辑 ──
async function handleDelete(attachmentId: number) {
  if (!await notify.confirmDelete()) return
  try {
    await emit('delete', attachmentId)
  } catch (e: any) {
    // error handled by store
  }
}
</script>

<template>
  <div v-if="sessionId" class="attachment-bar">
    <!-- 入口栏 -->
    <div class="attachment-entry" @click="showModal = true">
      <div class="entry-left">
        <Paperclip :size="14" />
        <span class="entry-label">资料</span>
        <span v-if="attachmentCount > 0" class="entry-count">{{ attachmentCount }}</span>
      </div>
      <div class="entry-right">
        <span class="view-btn">查看资料区</span>
        <FolderOpen :size="14" class="view-icon" />
      </div>
    </div>

    <!-- 图片放大预览 -->
    <div
      v-if="previewImage"
      class="image-preview-overlay"
      @click="closePreview"
      @keydown="onPreviewKeydown"
    >
      <img :src="previewImage" class="image-preview-img" @click.stop />
      <button class="image-preview-close" @click="closePreview"><X :size="20" /></button>
    </div>

    <!-- 弹窗 overlay -->
    <div v-if="showModal" class="modal-overlay" @click.self="showModal = false">
      <div class="modal-panel">
        <!-- 弹窗头部 -->
        <div class="modal-header">
          <h3>资料档案</h3>
          <button class="modal-close" @click="showModal = false"><X :size="16" /></button>
        </div>

        <!-- 资料列表 -->
        <div class="modal-body">
          <!-- 空状态 -->
          <div v-if="attachmentCount === 0" class="empty-state">
            <Paperclip :size="28" class="empty-icon" />
            <span>暂无资料</span>
            <span class="empty-hint">在输入框左侧点击上传按钮添加资料</span>
          </div>

          <!-- 资料列表 -->
          <div
            v-for="att in attachments"
            :key="att.id"
            class="attachment-item"
          >
            <!-- 缩略图 / 图标 -->
            <img
              v-if="att.kind === 'image' && att.url"
              :src="att.url"
              class="item-thumb"
              :alt="att.filename"
              loading="lazy"
              @click.stop="openPreview(att.url!)"
              title="点击放大"
            />
            <component :is="att.kind === 'doc' ? FileText : Image" :size="16" v-else class="item-icon" />
            <div class="item-info">
              <span class="item-name">{{ att.filename }}</span>
              <span class="item-meta">
                <template v-if="att.kind === 'doc'">
                  {{ docEntryCount(att) }} 条
                </template>
                <template v-else>
                  {{ hasVlmDesc(att) ? 'VLM 已解析' : '未解析' }}
                </template>
                · {{ formatTime(att.created_at) }}
              </span>
            </div>
            <button
              class="delete-btn"
              title="删除"
              @click.stop="handleDelete(att.id)"
            >
              <Trash2 :size="14" />
            </button>
          </div>
        </div>
      </div>
    </div>
  </div>
</template>

<style scoped>
/* ── 入口栏 ── */
.attachment-bar {
  margin: 0 16px 8px;
}

.attachment-entry {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 8px 12px;
  background: var(--color-bg-input);
  border: 1px solid var(--color-border-subtle);
  border-radius: 8px;
  cursor: pointer;
  user-select: none;
  transition: background 0.15s;
}

.attachment-entry:hover {
  background: var(--color-bg-elevated);
}

.entry-left {
  display: flex;
  align-items: center;
  gap: 6px;
  color: var(--color-text-secondary);
}

.entry-label {
  font-size: 12px;
  font-weight: 600;
}

.entry-count {
  font-size: 11px;
  font-weight: 600;
  color: var(--color-brand-primary);
  background: var(--color-brand-primary-soft);
  padding: 1px 6px;
  border-radius: 8px;
  min-width: 18px;
  text-align: center;
}

.entry-right {
  display: flex;
  align-items: center;
  gap: 4px;
  color: var(--color-text-tertiary);
  font-size: 11px;
}

.view-btn {
  color: var(--color-text-tertiary);
}

.view-icon {
  color: var(--color-text-tertiary);
}

/* ── 弹窗 overlay ── */
.modal-overlay {
  position: absolute;
  inset: 0;
  z-index: 100;
  background: rgba(0, 0, 0, 0.4);
  display: flex;
  align-items: flex-start;
  justify-content: center;
  padding-top: 60px;
}

.modal-panel {
  width: 380px;
  max-height: 480px;
  background: var(--color-bg-elevated);
  border: 1px solid var(--color-border-default);
  border-radius: 12px;
  box-shadow: 0 12px 40px rgba(0, 0, 0, 0.35);
  display: flex;
  flex-direction: column;
  overflow: hidden;
}

/* ── 弹窗头部 ── */
.modal-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 14px 16px;
  border-bottom: 1px solid var(--color-border-subtle);
  flex-shrink: 0;
}

.modal-header h3 {
  font-size: 14px;
  font-weight: 600;
  color: var(--color-text-primary);
  margin: 0;
}

.modal-close {
  width: 28px;
  height: 28px;
  background: transparent;
  border: none;
  color: var(--color-text-tertiary);
  cursor: pointer;
  border-radius: 6px;
  display: flex;
  align-items: center;
  justify-content: center;
}

.modal-close:hover {
  background: var(--color-bg-input);
  color: var(--color-text-primary);
}

/* ── 列表区 ── */
.modal-body {
  flex: 1;
  overflow-y: auto;
  padding: 6px;
}

.empty-state {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 6px;
  padding: 40px 16px;
  color: var(--color-text-tertiary);
  font-size: 13px;
}

.empty-icon {
  opacity: 0.4;
  margin-bottom: 4px;
}

.empty-hint {
  font-size: 11px;
  color: var(--color-text-tertiary);
}

.attachment-item {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 10px 12px;
  border-radius: 8px;
  transition: background 0.15s;
}

.attachment-item:hover {
  background: var(--color-bg-input);
}

.item-icon {
  color: var(--color-text-tertiary);
  flex-shrink: 0;
}

.item-thumb {
  width: 36px;
  height: 36px;
  border-radius: 4px;
  object-fit: cover;
  flex-shrink: 0;
  border: 1px solid var(--color-border-subtle);
  cursor: pointer;
  transition: transform 0.15s;
}

.item-thumb:hover {
  transform: scale(1.1);
}

.item-info {
  flex: 1;
  min-width: 0;
  display: flex;
  flex-direction: column;
  gap: 2px;
}

.item-name {
  font-size: 13px;
  font-weight: 500;
  color: var(--color-text-primary);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.item-meta {
  font-size: 11px;
  color: var(--color-text-tertiary);
}

.delete-btn {
  width: 28px;
  height: 28px;
  background: transparent;
  border: none;
  color: var(--color-text-tertiary);
  cursor: pointer;
  border-radius: 6px;
  display: flex;
  align-items: center;
  justify-content: center;
  opacity: 0;
  transition: all 0.15s;
  flex-shrink: 0;
}

.attachment-item:hover .delete-btn {
  opacity: 1;
}

.delete-btn:hover {
  background: rgba(255, 107, 107, 0.15);
  color: var(--color-danger);
}

/* ── 图片放大预览 ── */
.image-preview-overlay {
  position: fixed;
  inset: 0;
  z-index: 10000;
  background: rgba(0, 0, 0, 0.85);
  display: flex;
  align-items: center;
  justify-content: center;
  cursor: pointer;
}

.image-preview-img {
  max-width: 90vw;
  max-height: 90vh;
  object-fit: contain;
  border-radius: 8px;
  box-shadow: 0 8px 40px rgba(0, 0, 0, 0.5);
  cursor: default;
}

.image-preview-close {
  position: absolute;
  top: 16px;
  right: 16px;
  width: 40px;
  height: 40px;
  background: rgba(255, 255, 255, 0.12);
  border: none;
  border-radius: 8px;
  color: #fff;
  cursor: pointer;
  display: flex;
  align-items: center;
  justify-content: center;
  transition: background 0.15s;
}

.image-preview-close:hover {
  background: rgba(255, 255, 255, 0.25);
}
</style>
