<!-- features/templates/components/TemplateCard.vue -->
<template>
  <div
    class="template-card group relative bg-gray-900/50 backdrop-blur-xs border border-cyan-500/20 rounded-lg overflow-hidden hover:border-cyan-400/60 transition-all duration-300 hover:shadow-lg hover:shadow-cyan-500/20"
  >
    <!-- 缩略图 / 设计占位 -->
    <div class="relative aspect-[4/3] overflow-hidden bg-gray-800">
      <img
        v-if="template.thumbnail && template.hasThumbnail !== false && !thumbnailFailed"
        :src="template.thumbnail"
        :alt="template.name"
        class="w-full h-full object-cover transition-transform duration-300 group-hover:scale-110"
        loading="lazy"
        @error="handleImageError"
      />
      <div v-else class="template-cover" :class="coverToneClass" aria-hidden="true">
        <span class="cover-grid"></span>
        <span class="cover-glow"></span>
        <component
          :is="template.mediaType === 'video' ? Film : Image"
          :size="26"
          class="cover-icon"
        />
        <div class="cover-copy">
          <span class="cover-kicker">{{ template.engineScope === 'cloud' ? 'CLOUD' : 'LOCAL' }} TEMPLATE</span>
          <span class="cover-category">{{ coverLabel }}</span>
        </div>
      </div>

      <!-- 悬浮操作层：中央 [载入] [详情] -->
      <div class="absolute inset-0 bg-black/60 opacity-0 group-hover:opacity-100 transition-opacity duration-300 flex items-center justify-center gap-3">
        <button
          @click="$emit('quick-try', template.id)"
          class="px-4 py-2 bg-cyan-500 hover:bg-cyan-400 text-black font-bold rounded-md transition-colors flex items-center gap-2"
          title="使用此模板"
        >
          <component :is="Zap" :size="16" />
          <span>载入</span>
        </button>

        <button
          @click="$emit('view-details', template.id)"
          class="px-4 py-2 bg-gray-700 hover:bg-gray-600 text-white rounded-md transition-colors"
          title="查看详情"
        >
          详情
        </button>
      </div>

      <!-- 左上角：查看大图（无可用缩略图时不渲染） -->
      <button
        v-if="template.thumbnail && template.hasThumbnail !== false && !thumbnailFailed"
        @click.stop="handleViewThumbnail"
        class="absolute top-2 left-2 p-1.5 bg-gray-700/80 backdrop-blur-xs rounded-full hover:bg-gray-600 transition-colors opacity-0 group-hover:opacity-100 z-10"
        title="查看大图"
      >
        <component :is="Image" :size="14" />
      </button>

      <!-- 右上角：收藏 -->
      <button
        @click.stop="$emit('toggle-favorite', template.id)"
        :class="[
          'absolute top-2 right-2 p-2 bg-white/10 backdrop-blur-xs rounded-full hover:bg-white/20 transition-colors z-10',
          isFavorited ? 'opacity-100' : 'opacity-0 group-hover:opacity-100'
        ]"
        :title="isFavorited ? '取消收藏' : '收藏'"
      >
        <component :is="Star" :size="16" :class="isFavorited ? 'text-yellow-400 fill-yellow-400' : 'text-gray-400'" />
      </button>

      <!-- 右下角：删除 (悬浮) -->
      <button
        @click.stop="handleDelete"
        class="absolute bottom-2 right-2 p-1.5 bg-red-500/80 backdrop-blur-xs rounded-full hover:bg-red-600 transition-colors opacity-0 group-hover:opacity-100 z-10"
        title="删除模板"
      >
        <component :is="Trash2" :size="14" />
      </button>
    </div>

    <!-- 卡片内容 -->
    <div class="p-4">
      <!-- 标题 -->
      <h3 class="text-base font-semibold text-white leading-snug mb-2 min-h-[2.6rem] line-clamp-2">
        {{ template.name }}
      </h3>

      <!-- 描述 -->
      <p class="text-sm text-gray-400 mb-3 line-clamp-2">
        {{ template.description || '暂无描述' }}
      </p>

      <!-- 标签行 + 模型族 -->
      <div class="flex flex-wrap gap-1 items-center justify-between">
        <div class="flex flex-wrap gap-1 items-center">
          <span
            v-for="tag in template.tags.slice(0, 3)"
            :key="tag"
            class="px-2 py-0.5 text-xs bg-cyan-500/10 text-cyan-400 rounded border border-cyan-500/30"
          >
            {{ tag }}
          </span>
          <span
            v-if="template.tags.length > 3"
            class="px-2 py-0.5 text-xs text-gray-500"
          >
            +{{ template.tags.length - 3 }}
          </span>
        </div>
        <span
          v-if="template.modelFamily"
          :class="['px-2 py-0.5 text-xs font-semibold rounded', modelFamilyBadgeClass]"
        >
          {{ modelFamilyLabel }}
        </span>
        <span
          v-else
          class="px-2 py-0.5 text-xs font-medium bg-amber-500/10 text-amber-400 rounded border border-amber-500/25 flex items-center gap-1"
          title="未标记模型族，AI 辅助可能受限"
        >
          <component :is="AlertTriangle" :size="10" />
          未标记
        </span>
      </div>
    </div>

  </div>
</template>

<script setup lang="ts">
import { computed, ref } from 'vue'
import { Star, Zap, Trash2, Image, Film, AlertTriangle } from 'lucide-vue-next'
import { useNotify } from '@/composables/useNotify'
import type { TemplateCard as TemplateCardType } from '../types'
import { getModelFamilyLabel, getModelFamilyBadgeClass } from '@/features/assets/constants/modelFamilies'

const notify = useNotify()
const props = defineProps<{
  template: TemplateCardType
  isFavorited?: boolean
}>()

const emit = defineEmits<{
  'quick-try': [templateId: string]
  'view-details': [templateId: string]
  'toggle-favorite': [templateId: string]
  'delete': [templateId: string]
  'download-schema': [templateId: string, schemaId: string]
  'upload-thumbnail': [templateId: string, file: File]
  'view-thumbnail': [url: string, name: string]
}>()

// 模型族显示标签 (取 MAP 翻译, 无则 raw)
const modelFamilyLabel = computed(() => {
  const mf = props.template.modelFamily
  if (!mf) return ''
  return getModelFamilyLabel(mf)
})

const modelFamilyBadgeClass = computed(() => {
  const mf = props.template.modelFamily
  if (!mf) return ''
  return getModelFamilyBadgeClass(mf)
})

const coverLabel = computed(() => {
  if (props.template.category && props.template.category !== 'general') {
    return props.template.category
  }
  return props.template.mediaType === 'video' ? '视频工作流' : '图像工作流'
})

const coverToneClass = computed(() =>
  props.template.mediaType === 'video' ? 'is-video' : 'is-image'
)

// 难度标签样式
const difficultyClass = computed(() => {
  switch (props.template.difficulty) {
    case 'beginner': return 'bg-green-500/80 text-white'
    case 'intermediate': return 'bg-yellow-500/80 text-black'
    case 'advanced': return 'bg-red-500/80 text-white'
    default: return 'bg-gray-500/80 text-white'
  }
})

const difficultyLabel = computed(() => {
  switch (props.template.difficulty) {
    case 'beginner': return '新手友好'
    case 'intermediate': return '中级'
    case 'advanced': return '高级'
    default: return '未知'
  }
})

// 查看大图
const handleViewThumbnail = () => {
  emit('view-thumbnail', props.template.thumbnail, props.template.name)
}

// 图片加载失败处理：只兜底一次并摘除 src，避免 error→改 src→error 死循环
// （占位图地址不存在时，@error 会被反复触发，表现为卡片区域持续闪烁）
const thumbnailFailed = ref(false)
const handleImageError = (e: Event) => {
  if (thumbnailFailed.value) return
  thumbnailFailed.value = true
  ;(e.target as HTMLImageElement).removeAttribute('src')
}

// 删除模板
const handleDelete = async () => {
  const ok = await notify.confirmDelete(props.template.name)
  if (!ok) return
  emit('delete', props.template.id)
}

</script>

<style scoped>
/* ── 语义 Token 覆盖 Tailwind 硬编码色 ── */

/* Card shell */
.template-card {
  background: var(--color-surface-card);
  border-color: var(--color-border-card);
}
.template-card:hover {
  border-color: var(--color-border-focus);
  box-shadow: 0 4px 16px var(--color-brand-primary-soft);
}

/* 缩略图区域 */
.template-card .bg-gray-800 {
  background-color: var(--color-surface-card-alt);
}

/* 无真实封面时的设计占位：不依赖后端生成的 400×300 黑底占位图 */
.template-cover {
  --cover-accent: 56, 230, 210;
  position: absolute;
  inset: 0;
  display: flex;
  flex-direction: column;
  justify-content: flex-end;
  padding: 14px;
  overflow: hidden;
  background:
    radial-gradient(120% 100% at 100% 0%, rgba(var(--cover-accent), 0.16) 0%, transparent 58%),
    linear-gradient(145deg, rgba(9, 26, 29, 0.98) 0%, rgba(5, 12, 16, 1) 72%);
}
.template-cover.is-video {
  --cover-accent: 154, 124, 255;
  background:
    radial-gradient(120% 100% at 100% 0%, rgba(var(--cover-accent), 0.16) 0%, transparent 58%),
    linear-gradient(145deg, rgba(20, 15, 33, 0.98) 0%, rgba(6, 8, 14, 1) 72%);
}
.template-cover .cover-grid {
  position: absolute;
  inset: 0;
  background-image:
    repeating-linear-gradient(90deg, rgba(255, 255, 255, 0.035) 0 1px, transparent 1px 28px),
    repeating-linear-gradient(0deg, rgba(255, 255, 255, 0.028) 0 1px, transparent 1px 28px);
  mask-image: linear-gradient(180deg, rgba(0, 0, 0, 0.9), transparent 82%);
  pointer-events: none;
}
.template-cover .cover-glow {
  position: absolute;
  right: -22%;
  top: -28%;
  width: 70%;
  aspect-ratio: 1;
  border-radius: 50%;
  background: rgba(var(--cover-accent), 0.14);
  filter: blur(28px);
}
.template-cover .cover-icon {
  position: absolute;
  top: 14px;
  right: 14px;
  color: rgba(var(--cover-accent), 0.9);
  filter: drop-shadow(0 0 12px rgba(var(--cover-accent), 0.22));
}
.template-cover .cover-copy {
  position: relative;
  z-index: 1;
  display: flex;
  flex-direction: column;
  gap: 4px;
}
.template-cover .cover-kicker {
  color: rgba(var(--cover-accent), 0.72);
  font-size: 9px;
  font-weight: 700;
  letter-spacing: 0.14em;
}
.template-cover .cover-category {
  color: var(--color-text-heading);
  font-size: 13px;
  font-weight: 600;
  line-height: 1.25;
  overflow: hidden;
  white-space: nowrap;
  text-overflow: ellipsis;
}

/* 悬浮覆盖层 */
.template-card .bg-black\/60 {
  background-color: var(--color-surface-overlay);
}

/* Quick Try 按钮 → 品牌主色 */
.template-card .bg-cyan-500 {
  background-color: var(--color-brand-primary);
}
.template-card .hover\:bg-cyan-400:hover {
  background-color: var(--color-brand-primary-hover);
}

/* 详情按钮 */
.template-card .bg-gray-700 {
  background-color: var(--color-surface-card-alt);
  color: var(--color-text-link);
}
.template-card .hover\:bg-gray-600:hover {
  background-color: var(--color-surface-card-hover);
}

/* 查看大图按钮 */
.template-card .bg-gray-700\/80 {
  background-color: var(--color-surface-card-alt);
  color: var(--color-text-link);
}

/* 删除按钮 */
.template-card .bg-red-500\/80 {
  background-color: var(--color-status-error-soft);
}

/* 卡片标题 */
.template-card .text-white {
  color: var(--color-text-heading);
}
.template-card .text-gray-400 {
  color: var(--color-text-muted);
}

/* 标签 badges → 品牌主色 */
.template-card .bg-cyan-500\/10 {
  background-color: var(--color-brand-primary-soft);
}
.template-card .text-cyan-400 {
  color: var(--color-text-link);
}
.template-card .border-cyan-500\/30 {
  border-color: var(--color-brand-primary-soft);
}

/* "+N" 剩余标签数 */
.template-card .text-gray-500 {
  color: var(--color-text-muted);
}

/* 收藏星标 */
.template-card .text-yellow-500 {
  color: var(--color-brand-secondary);
}

/* 角落按钮色值 */
.template-card .bg-red-500\/80 {
  background-color: rgba(239, 68, 68, 0.8);
}
.template-card .hover\:bg-red-600:hover {
  background-color: rgba(220, 38, 38, 0.9);
}

/* ── 文本截断 ── */
.line-clamp-1 {
  display: -webkit-box;
  -webkit-line-clamp: 1;
  -webkit-box-orient: vertical;
  overflow: hidden;
}

.line-clamp-2 {
  display: -webkit-box;
  -webkit-line-clamp: 2;
  -webkit-box-orient: vertical;
  overflow: hidden;
}
</style>
