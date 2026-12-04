<!-- features/assets/components/ModelCard.vue -->
<template>
  <div class="model-card bg-gray-900/50 border border-cyan-500/20 rounded-xl hover:border-cyan-500/50 transition-all group relative">
    <!-- 头部 -->
    <div class="model-card-head flex items-start gap-4">
      <!-- 缩略图 / 类型图标 -->
      <div
        :class="[
          'model-thumb relative w-20 h-20 rounded-lg flex items-center justify-center shrink-0 overflow-hidden',
          thumbnailSrc && !imgError ? 'cursor-pointer hover:ring-2 hover:ring-cyan-500/50 transition-all' : ''
        ]"
        @click="openLightbox"
        @mouseenter="thumbHovering = true"
        @mouseleave="thumbHovering = false"
        :title="thumbnailSrc && !imgError ? '点击放大封面 / 悬停替换' : ''"
      >
        <img
          v-if="thumbnailSrc && !imgError"
          :src="thumbnailSrc"
          class="w-full h-full object-cover"
          @error="imgError = true"
        />
        <div v-else class="w-full h-full bg-gradient-to-br from-cyan-500/20 to-purple-500/20 flex items-center justify-center">
          <component :is="getAssetTypeIcon(model.type)" :size="36" class="text-cyan-400" />
        </div>
        <!-- 悬浮替换按钮 -->
        <div
          v-if="canUploadThumbnail"
          :class="[
            'absolute inset-0 flex items-end justify-center pb-1.5 transition-opacity rounded-lg bg-black/50',
            thumbHovering ? 'opacity-100' : 'opacity-0'
          ]"
        >
          <input
            ref="fileInput"
            type="file"
            accept="image/*"
            class="hidden"
            @change="handleFileSelect"
          />
          <button
            @click.stop="triggerUpload"
            :disabled="uploading"
            class="px-2 py-1 bg-cyan-500/90 hover:bg-cyan-400 text-black text-xs font-bold rounded transition-colors disabled:opacity-50"
          >
            {{ uploading ? '...' : '替换封面' }}
          </button>
        </div>
      </div>
      <div class="flex-1 min-w-0">
        <div class="model-title-row">
          <h3 class="model-title text-[15px] font-bold text-white" :title="model.name">
            {{ model.name }}
          </h3>
          <span
            v-if="!hasMetadata"
            class="model-title-warning"
            role="img"
            :aria-label="'元数据缺失：该资产尚未填写架构族系、触发词或推荐参数'"
            :title="'该资产尚未填写元数据 — 缺少架构族系 / 触发词 / 推荐参数等关键信息'"
          >
            <component :is="AlertTriangle" :size="12" />
          </span>
        </div>
        <div class="model-badges flex items-center flex-wrap">
          <span class="model-badge text-xs bg-cyan-500/20 text-cyan-400 rounded">
            {{ getAssetTypeLabel(model.type) }}
          </span>
          <span
            v-if="model.metadata?.architecture_family || model.architecture_family"
            :class="['model-badge text-xs rounded', getModelFamilyBadgeClass(model.metadata?.architecture_family || model.architecture_family)]"
          >
            {{ getModelFamilyLabel(model.metadata?.architecture_family || model.architecture_family) }}
          </span>
          <span
            v-if="model.type === 'lora' && model.metadata?.semantic_role"
            class="model-badge text-xs bg-purple-500/20 text-purple-400 rounded"
          >
            {{ getRoleLabel(model.metadata.semantic_role) }}
          </span>
          <span v-if="model.size > 0" class="model-size text-xs text-gray-500">{{ formatSize(model.size) }}</span>
        </div>
        <!-- GPU 归属 -->
        <div v-if="model.gpuNames && model.gpuNames.length > 0" class="model-gpu flex items-center gap-1.5 flex-wrap">
          <component :is="Server" :size="10" class="text-gray-600 shrink-0" />
          <span
            v-for="gpu in model.gpuNames"
            :key="gpu"
            class="model-gpu-chip text-xs bg-gray-800/80 text-gray-400 rounded border border-gray-700/50"
          >
            {{ gpu }}
          </span>
        </div>
      </div>
    </div>

    <!-- 路径 -->
    <div class="model-path text-xs text-gray-400 leading-5 truncate" :title="model.path">
      <component :is="Folder" :size="12" class="model-path-icon inline align-middle text-gray-500" />
      {{ model.path }}
    </div>

    <!-- 操作按钮 -->
    <div class="model-actions flex gap-2.5 opacity-0 group-hover:opacity-100 transition-opacity">
      <button
        v-if="['checkpoint', 'lora', 'diffusion_model'].includes(model.type)"
        @click="$emit('edit-metadata', model)"
        class="model-action-btn flex-1 bg-cyan-500/10 hover:bg-cyan-500/20 text-cyan-400 text-xs font-bold rounded transition-colors flex items-center justify-center gap-1"
      >
        <component :is="Edit" :size="12" />
        元数据
      </button>
      <button
        @click="$emit('view-details', model.id)"
        class="model-action-btn flex-1 bg-gray-800 hover:bg-gray-700 text-cyan-400 text-xs font-bold rounded transition-colors flex items-center justify-center gap-1"
      >
        <component :is="FileText" :size="12" />
        详情
      </button>
      <button
        @click="$emit('delete', model.id)"
        class="model-action-btn bg-red-500/10 hover:bg-red-500/20 text-red-400 text-xs font-bold rounded transition-colors flex items-center justify-center"
      >
        <component :is="Trash2" :size="14" />
      </button>
    </div>
  </div>

  <!-- 封面放大 Lightbox -->
  <Teleport to="body">
    <div
      v-if="showLightbox"
      class="fixed inset-0 z-[100] flex items-center justify-center bg-black/90 backdrop-blur-xs"
      @click="closeLightbox"
    >
      <button
        @click="closeLightbox"
        class="absolute top-4 right-4 p-2 text-white/70 hover:text-white transition-colors z-10"
      >
        <component :is="X" :size="32" />
      </button>
      <img
        :src="thumbnailSrc!"
        class="max-w-[90vw] max-h-[90vh] object-contain rounded-lg shadow-2xl"
        @click.stop
      />
    </div>
  </Teleport>
</template>

<script setup lang="ts">
import { ref, computed } from 'vue'
import axios from 'axios'
import { useNotify } from '@/composables/useNotify'
import { Folder, Edit, FileText, Trash2, Server, X, Upload, AlertTriangle } from '@/components/icons'
import { getAssetTypeIcon, getAssetTypeLabel, getModelFamilyLabel, getModelFamilyBadgeClass } from '../constants'

const notify = useNotify()

const props = defineProps<{
  model: any
}>()

const emit = defineEmits<{
  'edit-metadata': [model: any]
  'view-details': [id: string]
  'delete': [id: string]
}>()

const imgError = ref(false)
const showLightbox = ref(false)
const thumbHovering = ref(false)
const fileInput = ref<HTMLInputElement | null>(null)
const uploading = ref(false)
const uploadVersion = ref(0)

const canUploadThumbnail = computed(() =>
  ['checkpoint', 'lora', 'diffusion_model'].includes(props.model.type)
)

const hasMetadata = computed(() => !!props.model?.metadata)

const thumbnailSrc = computed(() => {
  if (!canUploadThumbnail.value) return null
  // 优先使用 metadata 中的 thumbnail_path，否则回退到文件名反查
  const thumbPath = props.model.metadata?.thumbnail_path
  const base = thumbPath
    ? `/api/assets/metadata/thumbnails/${encodeURIComponent(thumbPath)}`
    : `/api/assets/metadata/thumbnails/${encodeURIComponent(props.model.name)}`
  const v = uploadVersion.value ? `?v=${uploadVersion.value}` : ''
  return base + v
})

const openLightbox = () => {
  if (!thumbnailSrc.value || imgError.value) return
  showLightbox.value = true
}

const closeLightbox = () => {
  showLightbox.value = false
}

const triggerUpload = () => {
  fileInput.value?.click()
}

const handleFileSelect = async (e: Event) => {
  const target = e.target as HTMLInputElement
  const file = target.files?.[0]
  if (!file) return

  const formData = new FormData()
  formData.append('file', file)

  try {
    uploading.value = true
    const res = await axios.post(
      `/api/assets/metadata/${encodeURIComponent(props.model.name)}/thumbnail`,
      formData,
      { headers: { 'Content-Type': 'multipart/form-data' } }
    )
    if (res.data.message === 'success') {
      imgError.value = false
      uploadVersion.value = Date.now()
      notify.success('封面已更新')
    } else {
      notify.error('封面上传失败')
    }
  } catch {
    notify.error('封面上传失败')
  } finally {
    uploading.value = false
    target.value = ''
  }
}

const getRoleLabel = (role: string): string => {
  const labels: Record<string, string> = {
    character: '角色', style: '风格', outfit: '服装', pose: '姿势',
    expression: '表情', hair: '发型', body: '体型', concept: '概念',
    object: '物体', background: '场景', lighting: '光影',
    detail: '细节', quality: '画质', effect: '特效', fix: '修复',
  }
  return labels[role] || role
}

const formatSize = (bytes: number): string => {
  if (bytes === 0) return '0 B'
  const k = 1024
  const sizes = ['B', 'KB', 'MB', 'GB', 'TB']
  const i = Math.floor(Math.log(bytes) / Math.log(k))
  return parseFloat((bytes / Math.pow(k, i)).toFixed(2)) + ' ' + sizes[i]
}
</script>

<style scoped>
/* ── 语义 Token 覆盖 Tailwind 硬编码色 ── */

/* Card shell */
.model-card {
  background: var(--color-surface-card);
  border-color: var(--color-border-card);
  min-width: 0;
  overflow: hidden;
  padding: 1rem;
}
.model-card:hover {
  border-color: var(--color-border-focus);
}

/* 卡片内部间距：App.vue 的全局重置会压掉 Tailwind 的 padding/margin 工具类 */
.model-card-head {
  margin-bottom: 1rem;
}
.model-badges {
  gap: 0.5rem;
  margin-top: 0.5rem;
}
.model-title-row {
  display: flex;
  align-items: flex-start;
  gap: 0.5rem;
  min-width: 0;
}
.model-title-row .model-title {
  flex: 1;
  min-width: 0;
}
.model-title-warning {
  display: inline-flex;
  width: 1.25rem;
  height: 1.25rem;
  flex: none;
  align-items: center;
  justify-content: center;
  border-radius: 999px;
  background: var(--color-status-error-soft);
  color: var(--color-status-error);
}
.model-badge {
  padding: 0.125rem 0.5rem;
}
.model-gpu {
  flex-wrap: nowrap;
  min-width: 0;
  margin-top: 0.5rem;
}
.model-gpu-chip {
  flex: 0 1 auto;
  max-width: 100%;
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  padding: 0.125rem 0.375rem;
}
.model-path {
  margin-bottom: 0.75rem;
}
.model-path-icon {
  margin-right: 0.25rem;
}
.model-actions {
  gap: 0.625rem;
}
.model-action-btn {
  padding: 0.5rem 0.75rem;
}

/* 缩略图占位渐变 */
.model-card .from-cyan-500\/20 {
  --tw-gradient-from: var(--color-brand-primary-soft);
}
.model-card .to-purple-500\/20 {
  --tw-gradient-to: var(--color-brand-primary-soft);
}

/* 缩略图图标 */
.model-card .text-cyan-400 {
  color: var(--color-brand-primary);
}

/* 标题 */
.model-card .text-white {
  color: var(--color-text-heading);
}

.model-title {
  display: -webkit-box;
  -webkit-box-orient: vertical;
  -webkit-line-clamp: 2;
  overflow: hidden;
  line-height: 1.35;
}

/* 描述/路径 */
.model-card .text-gray-400 {
  color: var(--color-text-muted);
}
.model-card .text-gray-500 {
  color: var(--color-text-muted);
}

/* 类型标签 (cyan → brand primary) */
.model-card .bg-cyan-500\/20 {
  background-color: var(--color-brand-primary-soft);
}
.model-card .bg-cyan-500\/10 {
  background-color: var(--color-brand-primary-soft);
}
.model-card .hover\:bg-cyan-500\/20:hover {
  background-color: var(--color-brand-primary-soft);
}

/* 详情按钮 */
.model-card .bg-gray-800 {
  background-color: var(--color-surface-card-alt);
}
.model-card .bg-gray-800 .text-cyan-400 {
  color: var(--color-text-link);
}
.model-card .hover\:bg-gray-700:hover {
  background-color: var(--color-surface-card-hover);
}

/* 删除按钮 */
.model-card .bg-red-500\/10 {
  background-color: var(--color-status-error-soft);
}
.model-card .hover\:bg-red-500\/20:hover {
  background-color: var(--color-status-error-soft);
}
.model-card .text-red-400 {
  color: var(--color-status-error);
}

/* 语义角色标签 */
.model-card .bg-purple-500\/20 {
  background-color: var(--color-status-purple-soft);
}
.model-card .text-purple-400 {
  color: var(--color-status-purple);
}

/* GPU 归属标签 */
.model-card .bg-gray-800\/80 {
  background-color: var(--color-surface-card-alt);
  border-color: var(--color-border-card);
}
.model-card .border-gray-700\/50 {
  border-color: var(--color-border-card);
}

/* 缩略图 hover ring */
.model-card .hover\:ring-cyan-500\/50:hover {
  --tw-ring-color: var(--color-border-focus);
}

/* ── 模型族系动态徽章 ── */
.model-card .bg-emerald-500\/20 {
  background-color: var(--color-brand-primary-soft);
}
.model-card .text-emerald-400 {
  color: var(--color-text-link);
}
.model-card .bg-blue-500\/20 {
  background-color: var(--color-status-info-soft);
}
.model-card .text-blue-400 {
  color: var(--color-status-info);
}
.model-card .bg-indigo-500\/20 {
  background-color: var(--color-brand-primary-soft);
}
.model-card .text-indigo-400 {
  color: var(--color-brand-primary);
}
.model-card .bg-pink-500\/20 {
  background-color: var(--color-brand-primary-soft);
}
.model-card .text-pink-400 {
  color: var(--color-brand-primary);
}
.model-card .bg-orange-500\/20 {
  background-color: var(--color-status-warning-soft);
}
.model-card .text-orange-400 {
  color: var(--color-status-warning);
}
.model-card .bg-yellow-500\/20 {
  background-color: var(--color-status-warning-soft);
}
.model-card .text-yellow-400 {
  color: var(--color-status-warning);
}
</style>
