<!-- frontend/src/features/scanner/components/DraftPanelModal.vue -->

<script setup lang="ts">
import { Clipboard, X, FolderOpen, Trash2 } from '@/components/icons'

// Props
interface Props {
  show: boolean
  draftList: Array<any>
}

const props = defineProps<Props>()

// Emits
interface Emits {
  (e: 'close'): void
  (e: 'load', draftId: number): void
  (e: 'delete', draftId: number): void
}

const emit = defineEmits<Emits>()

// 处理关闭
function handleClose() {
  emit('close')
}

// 处理加载草稿
function handleLoadDraft(draftId: number) {
  emit('load', draftId)
}

// 处理删除草稿
function handleDeleteDraft(draftId: number) {
  emit('delete', draftId)
}
</script>

<template>
  <transition name="fade">
    <div v-if="show" class="draft-overlay" @click="handleClose">
      <div class="draft-panel" @click.stop>
        <div class="draft-panel-header">
          <h3><Clipboard :size="18" class="header-icon" /> 草稿列表</h3>
          <button class="close-btn" @click="handleClose"><X :size="18" /></button>
        </div>
        <div class="draft-panel-content">
          <div v-if="draftList.length === 0" class="empty-drafts">
            <p>暂无草稿</p>
          </div>
          <div v-else class="draft-list">
            <div
              v-for="draft in draftList"
              :key="draft.id"
              class="draft-item"
            >
              <div class="draft-info">
                <h4 class="draft-name">{{ draft.name }}</h4>
                <p class="draft-desc">{{ draft.description || '无描述' }}</p>
                <div class="draft-meta">
                  <span class="draft-date">{{ new Date(draft.created_at).toLocaleString() }}</span>
                  <span class="draft-params">{{ draft.exposed_params?.length || 0 }} 个参数</span>
                </div>
              </div>
              <div class="draft-actions">
                <button class="load-draft-btn" @click="handleLoadDraft(draft.id)">
                  <FolderOpen :size="13" class="btn-icon" /> 加载
                </button>
                <button class="delete-draft-btn" @click="handleDeleteDraft(draft.id)">
                  <Trash2 :size="13" class="btn-icon" /> 删除
                </button>
              </div>
            </div>
          </div>
        </div>
      </div>
    </div>
  </transition>
</template>

<style scoped>
.draft-overlay {
  position: fixed;
  top: 0;
  left: 0;
  right: 0;
  bottom: 0;
  background: var(--color-surface-overlay);
  display: flex;
  align-items: center;
  justify-content: center;
  z-index: 1000;
}

.draft-panel {
  width: 600px;
  max-height: 80vh;
  background: var(--color-surface-card);
  border: 2px solid var(--color-border-card);
  border-radius: 12px;
  display: flex;
  flex-direction: column;
  box-shadow: var(--shadow-xl);
}

.draft-panel-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 20px 24px;
  border-bottom: 1px solid var(--color-border-card);
}

.draft-panel-header h3 {
  margin: 0;
  font-size: 20px;
  color: var(--color-text-heading);
}

.close-btn {
  padding: 6px 12px;
  background: var(--color-status-error-soft);
  border: 1px solid var(--color-status-error-border);
  border-radius: 6px;
  color: var(--color-status-error);
  font-size: 18px;
  cursor: pointer;
  transition: all 0.2s;
}

.close-btn:hover {
  background: var(--color-status-error-soft);
  border-color: var(--color-status-error-border);
}

.draft-panel-content {
  flex: 1;
  overflow-y: auto;
  padding: 20px 24px;
}

.empty-drafts {
  text-align: center;
  padding: 60px 20px;
  color: var(--color-text-muted);
}

.empty-drafts p {
  margin: 0;
  font-size: 16px;
}

.draft-list {
  display: flex;
  flex-direction: column;
  gap: 16px;
}

.draft-item {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 16px;
  background: var(--color-surface-card-alt);
  border: 1px solid var(--color-border-card);
  border-radius: 8px;
  transition: all 0.2s;
}

.draft-item:hover {
  background: var(--color-interact-hover);
  border-color: var(--color-border-input);
  transform: translateX(4px);
}

.draft-info {
  flex: 1;
  min-width: 0;
}

.draft-name {
  margin: 0 0 8px 0;
  font-size: 16px;
  color: var(--color-text-heading);
  font-weight: 600;
}

.draft-desc {
  margin: 0 0 8px 0;
  font-size: 13px;
  color: var(--color-text-body);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.draft-meta {
  display: flex;
  gap: 16px;
  font-size: 12px;
  color: var(--color-text-muted);
}

.draft-actions {
  display: flex;
  gap: 8px;
  flex-shrink: 0;
}

.load-draft-btn,
.delete-draft-btn {
  padding: 8px 16px;
  border-radius: 6px;
  font-size: 13px;
  cursor: pointer;
  transition: all 0.2s;
  border: 1px solid;
  white-space: nowrap;
}

.load-draft-btn {
  background: var(--color-status-info-soft);
  border-color: var(--color-status-info-border);
  color: var(--color-status-info);
}

.load-draft-btn:hover {
  background: var(--color-status-info-soft);
  border-color: var(--color-status-info-border);
  transform: translateY(-1px);
}

.delete-draft-btn {
  background: var(--color-status-error-soft);
  border-color: var(--color-status-error-border);
  color: var(--color-status-error);
}

.delete-draft-btn:hover {
  background: var(--color-status-error-soft);
  border-color: var(--color-status-error-border);
  transform: translateY(-1px);
}

.fade-enter-active,
.fade-leave-active {
  transition: opacity 0.3s ease;
}

.fade-enter-from,
.fade-leave-to {
  opacity: 0;
}
</style>
