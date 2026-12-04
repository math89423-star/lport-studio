<!-- features/templates/components/WorkflowLibrary.vue -->
<template>
  <div class="workflow-library">
    <!-- 头部（统一 PageHeader） -->
    <div class="px-8 pt-4">
      <PageHeader :icon="GitBranch" title="管线工作流" :subtitle="`共 ${workflows.length} 个工作流${searchQuery ? ` · 已筛选 ${filteredWorkflows.length} 个` : ''}`">
        <template #actions>
          <div class="flex items-center gap-3">
            <!-- 新建工作流 -->
            <router-link
              to="/pipeline"
              class="ph-btn ph-btn-primary"
            >
              <component :is="Plus" :size="14" />
              新建工作流
            </router-link>
            <!-- 搜索框 -->
            <input
              v-model="searchQuery"
              type="text"
              placeholder="搜索工作流..."
              class="px-3 h-8 bg-surface border border-default tx-default text-sm placeholder-dim rounded-md focus:outline-hidden focus-border-brand w-48"
            />
          </div>
        </template>
      </PageHeader>
    </div>
    <!-- 头部旧结构已收敛 -->

    <!-- 主内容区 -->
    <div class="px-8 py-6">
      <!-- 加载状态 -->
      <div v-if="loading" class="grid grid-cols-2 md:grid-cols-3 lg:grid-cols-4 xl:grid-cols-5 2xl:grid-cols-6 gap-5">
        <div
          v-for="i in 4"
          :key="i"
          class="bg-glass border border-brand-subtle rounded-lg overflow-hidden animate-pulse"
        >
          <div class="p-4 space-y-3">
            <div class="h-5 bg-surface rounded"></div>
            <div class="h-4 bg-surface rounded w-3/4"></div>
            <div class="h-3 bg-surface rounded w-1/2"></div>
          </div>
        </div>
      </div>

      <!-- 空状态 -->
      <div v-else-if="workflows.length === 0" class="bg-glass border border-brand rounded-lg p-12 text-center">
        <component :is="GitBranch" :size="48" class="mx-auto mb-4 tx-dim" />
        <h3 class="text-lg font-bold tx-default mb-2">暂无管线工作流</h3>
        <p class="tx-muted mb-4">在节点化管线编辑器中搭建并保存工作流，即可在此处浏览和管理</p>
        <router-link
          to="/pipeline"
          class="inline-flex px-6 py-2 bg-brand tx-inverse font-bold rounded-md transition-colors hover-bg-brand-light"
        >
          前往管线编辑器
        </router-link>
      </div>

      <!-- 搜索无结果 -->
      <div v-else-if="filteredWorkflows.length === 0" class="bg-glass border border-brand rounded-lg p-12 text-center">
        <component :is="SearchX" :size="48" class="mx-auto mb-4 tx-dim" />
        <h3 class="text-lg font-bold tx-default mb-2">没有匹配的工作流</h3>
        <p class="tx-muted mb-4">尝试其他搜索关键词</p>
        <button @click="searchQuery = ''" class="px-6 py-2 bg-surface tx-default rounded-md transition-colors">
          清除搜索
        </button>
      </div>

      <!-- 网格视图 -->
      <div
        v-else
        class="grid grid-cols-2 md:grid-cols-3 lg:grid-cols-4 xl:grid-cols-5 2xl:grid-cols-6 gap-5"
      >
        <div
          v-for="wf in filteredWorkflows"
          :key="wf.id"
          class="wf-card bg-glass backdrop-blur-xs border border-brand rounded-lg overflow-hidden transition-all duration-300 group hover-border-bright cursor-pointer"
          @click="openDetail(wf)"
        >
          <!-- 卡片缩略区 -->
          <div class="wf-card-visual">
            <!-- 有封面图显示封面 -->
            <div v-if="wf.thumbnail" class="wf-thumbnail-wrap">
              <img :src="wf.thumbnail" :alt="wf.name" class="wf-thumbnail-img" />
            </div>
            <!-- 无封面用渐变占位 -->
            <div v-else class="wf-gradient">
              <component :is="GitBranch" :size="32" class="tx-brand opacity-40" />
            </div>

            <!-- 悬浮操作层：中央 [载入] [详情] -->
            <div class="wf-actions">
              <button
                @click.stop="handleLoad(wf.id)"
                class="px-3 py-1.5 bg-brand tx-inverse font-bold rounded text-xs transition-colors hover-bg-brand-light"
                title="加载到管线编辑器"
              >
                载入
              </button>
              <button
                @click.stop="openDetail(wf)"
                class="px-3 py-1.5 bg-surface tx-default rounded text-xs transition-colors hover-bg-surface"
                title="查看详情"
              >
                详情
              </button>
            </div>

            <!-- 左上角：查看大图 -->
            <button
              v-if="wf.thumbnail"
              @click.stop="viewThumbnail(wf)"
              class="absolute top-2 left-2 p-1.5 bg-gray-700/80 backdrop-blur-xs rounded-full hover:bg-gray-600 transition-colors opacity-0 group-hover:opacity-100 z-10"
              title="查看大图"
            >
              <component :is="ImageIcon" :size="14" />
            </button>

            <!-- 右上角：收藏 -->
            <button
              @click.stop="toggleFavorite(wf.id)"
              :class="[
                'absolute top-2 right-2 p-2 bg-white/10 backdrop-blur-xs rounded-full hover:bg-white/20 transition-colors z-10',
                wf.isFavorited ? 'opacity-100' : 'opacity-0 group-hover:opacity-100'
              ]"
              :title="wf.isFavorited ? '取消收藏' : '收藏'"
            >
              <component :is="StarIcon" :size="16" :class="wf.isFavorited ? 'text-yellow-400 fill-yellow-400' : 'text-gray-400'" />
            </button>

            <!-- 右下角：删除 -->
            <button
              @click.stop="handleDelete(wf)"
              class="absolute bottom-2 right-2 p-1.5 bg-red-500/80 backdrop-blur-xs rounded-full hover:bg-red-600 transition-colors opacity-0 group-hover:opacity-100 z-10"
              title="删除工作流"
            >
              <component :is="Trash2" :size="14" />
            </button>
          </div>

          <!-- 卡片信息 -->
          <div class="p-3">
            <h3 class="text-sm font-bold tx-default truncate mb-1">{{ wf.name }}</h3>
            <p class="text-xs tx-muted line-clamp-2 mb-2">{{ wf.description || '暂无描述' }}</p>
            <div class="flex items-center gap-2 text-xs tx-dim mb-2">
              <span class="flex items-center gap-0.5">
                <component :is="Box" :size="12" />
                {{ wf.nodeCount }} 节点
              </span>
              <span class="flex items-center gap-0.5">
                <component :is="ArrowRightLeft" :size="12" />
                {{ wf.edges?.length || 0 }} 连线
              </span>
            </div>
            <div class="flex items-center gap-1 flex-wrap">
              <span
                v-for="tag in wf.tags.slice(0, 3)"
                :key="tag"
                class="px-1.5 py-0.5 bg-brand-subtle tx-brand rounded text-xs"
              >{{ tag }}</span>
            </div>
            <div class="mt-2 text-xs tx-dim">
              {{ formatDate(wf.updatedAt) }}
            </div>
          </div>
        </div>
      </div>
    </div>

    <!-- 工作流详情弹窗 -->
    <WorkflowDetailModal
      v-if="selectedWorkflow"
      :workflow="selectedWorkflow"
      @close="closeDetail"
      @load="handleLoad"
      @delete="(id) => { deleteWorkflow(id); closeDetail() }"
      @update="handleUpdate"
    />

    <!-- 大图查看器 -->
    <Teleport to="body">
      <div v-if="imageViewer" class="image-viewer-backdrop" @click.self="closeImageViewer">
        <div class="image-viewer-container">
          <div class="image-viewer-header">
            <span class="image-viewer-title">{{ imageViewer.name }}</span>
            <button @click="closeImageViewer" class="image-viewer-close" title="关闭">
              <component :is="X" :size="20" />
            </button>
          </div>
          <div class="image-viewer-body">
            <img :src="imageViewer.url" :alt="imageViewer.name" />
          </div>
        </div>
      </div>
    </Teleport>
  </div>
</template>

<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { GitBranch, Plus, Trash2, SearchX, Box, ArrowRightLeft, Star, Image, X } from 'lucide-vue-next'
import { useWorkflowLibrary } from '../composables/useWorkflowLibrary'
import PageHeader from '@/components/layout/PageHeader.vue'
import { useNotify } from '@/composables/useNotify'
import type { PipelineWorkflowTemplate } from '../types'
import WorkflowDetailModal from './WorkflowDetailModal.vue'

const StarIcon = Star
const ImageIcon = Image

const notify = useNotify()

const {
  workflows,
  loading,
  searchQuery,
  filteredWorkflows,
  fetchWorkflows,
  updateWorkflow,
  deleteWorkflow,
  loadIntoPipeline
} = useWorkflowLibrary()

// ---- 收藏 ----
function toggleFavorite(id: string) {
  const wf = workflows.value.find(w => w.id === id)
  if (!wf) return
  updateWorkflow(id, { isFavorited: !wf.isFavorited })
}

// ---- 大图查看 ----
const imageViewer = ref<{ url: string; name: string } | null>(null)

function viewThumbnail(wf: PipelineWorkflowTemplate) {
  if (!wf.thumbnail) return
  // thumbnail 现在是服务端 URL (如 /api/templates/workflows/{id}/thumbnail)
  imageViewer.value = { url: wf.thumbnail, name: wf.name }
}

function closeImageViewer() {
  imageViewer.value = null
}

// ---- 详情弹窗 ----
const selectedWorkflow = ref<PipelineWorkflowTemplate | null>(null)

function openDetail(wf: PipelineWorkflowTemplate) {
  selectedWorkflow.value = wf
}

function closeDetail() {
  selectedWorkflow.value = null
}

function handleLoad(id: string) {
  loadIntoPipeline(id)
  selectedWorkflow.value = null
}

async function handleDelete(wf: PipelineWorkflowTemplate) {
  const ok = await notify.confirmDelete(wf.name)
  if (!ok) return
  deleteWorkflow(wf.id)
  // 同时清理服务端的封面文件
  fetch(`/api/templates/workflows/${wf.id}/thumbnail`, { method: 'DELETE' }).catch(() => {})
}

function handleUpdate(id: string, updates: Partial<PipelineWorkflowTemplate>) {
  const ok = updateWorkflow(id, updates)
  if (!ok) {
    notify.error('保存失败：请检查浏览器存储空间')
    return
  }
  // Update the selected workflow reference so UI reflects changes
  if (selectedWorkflow.value && selectedWorkflow.value.id === id) {
    selectedWorkflow.value = workflows.value.find(w => w.id === id) || null
  }
}

onMounted(() => {
  fetchWorkflows()
})

function formatDate(iso: string): string {
  const d = new Date(iso)
  const now = new Date()
  const diff = now.getTime() - d.getTime()
  if (diff < 86400000) return '今天 ' + d.toLocaleTimeString('zh-CN', { hour: '2-digit', minute: '2-digit' })
  if (diff < 172800000) return '昨天 ' + d.toLocaleTimeString('zh-CN', { hour: '2-digit', minute: '2-digit' })
  return d.toLocaleDateString('zh-CN', { month: 'short', day: 'numeric' }) + ' ' + d.toLocaleTimeString('zh-CN', { hour: '2-digit', minute: '2-digit' })
}
</script>

<style scoped>
/* === Page background === */
.workflow-library {
  min-height: 100%;
}

/* === Header === */
.header {
  border-bottom: 1px solid var(--color-brand-primary-soft);
  background: var(--color-bg-glass);
  backdrop-filter: blur(8px);
}

/* === Text colors === */
.tx-default { color: var(--color-text-primary); }
.tx-muted { color: var(--color-text-tertiary); }
.tx-dim { color: var(--color-text-quaternary); }
.tx-brand { color: var(--color-primary-400); }
.tx-error { color: var(--color-error-400); }
.tx-inverse { color: var(--color-text-inverse); }

/* === Background colors === */
.bg-surface { background: var(--color-bg-tertiary); }
.bg-glass { background: var(--color-bg-glass); }
.bg-brand { background: var(--color-primary-500); }
.bg-brand-subtle { background: var(--color-brand-primary-soft); }
.bg-error-subtle { background: rgba(255, 0, 85, 0.1); }

/* === Border colors === */
.border-default { border-color: var(--color-border-primary); }
.border-brand { border-color: var(--color-brand-primary-soft); }
.border-brand-subtle { border-color: var(--color-brand-primary-soft); }

/* === Hover states === */
.hover-border-bright:hover { border-color: var(--color-brand-primary); }
.hover-bg-brand-light:hover { background: var(--color-primary-400); }
.hover-bg-error:hover { background: rgba(255, 0, 85, 0.3); }

/* === Focus states === */
.focus-border-brand:focus { border-color: var(--color-brand-primary); }

/* === Utility === */
.placeholder-dim::placeholder { color: var(--color-text-quaternary); }

/* === Workflow card === */
.wf-card-visual {
  position: relative;
  aspect-ratio: 16 / 9;
  overflow: hidden;
}

.wf-gradient {
  width: 100%;
  height: 100%;
  display: flex;
  align-items: center;
  justify-content: center;
  background: linear-gradient(135deg, var(--color-brand-primary-soft), rgba(255, 0, 170, 0.08));
}

/* 封面图 */
.wf-thumbnail-wrap {
  width: 100%;
  height: 100%;
}
.wf-thumbnail-img {
  width: 100%;
  height: 100%;
  object-fit: cover;
  transition: transform 0.3s;
}
.wf-card:hover .wf-thumbnail-img {
  transform: scale(1.08);
}

.wf-actions {
  position: absolute;
  top: 0;
  left: 0;
  right: 0;
  bottom: 0;
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 8px;
  background: rgba(0, 0, 0, 0.6);
  opacity: 0;
  transition: opacity 0.2s;
}

.wf-card:hover .wf-actions {
  opacity: 1;
}

/* === Delete button === */
.delete-btn { border-radius: 4px; }
.delete-btn:hover { background: rgba(255, 0, 85, 0.2); }

/* === Line clamp === */
.line-clamp-2 {
  display: -webkit-box;
  -webkit-line-clamp: 2;
  -webkit-box-orient: vertical;
  overflow: hidden;
}

/* === 大图查看器 === */
.image-viewer-backdrop {
  position: fixed;
  inset: 0;
  z-index: 10000;
  background: rgba(0, 0, 0, 0.9);
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 24px;
  backdrop-filter: blur(4px);
}
.image-viewer-container {
  display: flex;
  flex-direction: column;
  max-width: 95vw;
  max-height: 95vh;
  background: var(--color-bg-secondary);
  border: 1px solid var(--color-border-primary);
  border-radius: 12px;
  overflow: hidden;
  box-shadow: 0 20px 60px rgba(0, 0, 0, 0.5);
}
.image-viewer-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 10px 16px;
  border-bottom: 1px solid var(--color-border-subtle);
  background: var(--color-bg-glass);
}
.image-viewer-title {
  font-size: 14px;
  font-weight: 600;
  color: var(--color-text-primary);
}
.image-viewer-close {
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 4px;
  border: none;
  border-radius: 6px;
  background: var(--color-bg-tertiary);
  color: var(--color-text-tertiary);
  cursor: pointer;
  transition: all 0.15s;
}
.image-viewer-close:hover {
  background: var(--color-bg-elevated);
  color: var(--color-text-primary);
}
.image-viewer-body {
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 16px;
  overflow: auto;
}
.image-viewer-body img {
  max-width: 100%;
  max-height: 80vh;
  object-fit: contain;
  border-radius: 4px;
}

/* 角標悬浮按钮（复用全局色值） */
.bg-gray-700\/80 { background: rgba(55, 65, 81, 0.8); }
.hover\:bg-gray-600:hover { background: rgba(75, 85, 99, 0.9); }
.bg-red-500\/80 { background: rgba(239, 68, 68, 0.8); }
.hover\:bg-red-600:hover { background: rgba(220, 38, 38, 0.9); }
.text-yellow-500 { color: #eab308; }
.text-gray-400 { color: #9ca3af; }
</style>
