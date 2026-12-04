<!-- features/library/components/HistoryCard.vue -->
<template>
  <div
    class="history-card group relative bg-gray-900/50 backdrop-blur-xs border border-cyan-500/20 rounded-lg overflow-hidden hover:border-cyan-400/60 transition-all duration-300 hover:shadow-lg hover:shadow-cyan-500/20"
    :class="{ 'ring-2 ring-cyan-500': isSelected }"
  >
    <!-- 选择框 -->
    <div
      v-if="selectable"
      class="absolute top-2 left-2 z-10 opacity-0 group-hover:opacity-100 transition-opacity"
      :class="{ 'opacity-100': isSelected }"
    >
      <input
        type="checkbox"
        :checked="isSelected"
        @change="$emit('toggle-select', item.id)"
        class="w-5 h-5 bg-gray-800 border-gray-700 rounded text-cyan-500 focus:ring-cyan-500 focus:ring-offset-0 cursor-pointer"
      />
    </div>

    <!-- 收藏按钮 -->
    <button
      @click.stop="$emit('toggle-favorite', item.id)"
      :class="[
        'absolute top-2 right-2 z-10 p-2 bg-black/50 backdrop-blur-xs rounded-full hover:bg-black/70 transition-colors',
        item.is_favorite ? 'opacity-100' : 'opacity-0 group-hover:opacity-100'
      ]"
      :title="item.is_favorite ? '取消收藏' : '收藏'"
    >
      <Star :size="16" :class="item.is_favorite ? 'text-yellow-400 fill-yellow-400' : 'text-gray-400'" />
    </button>

    <!-- 查看全图按钮（无可用素材文件时不渲染） -->
    <button
      v-if="hasImage && !imageFailed"
      @click.stop="showLightbox = true"
      class="absolute top-2 right-12 z-10 p-2 bg-black/50 backdrop-blur-xs rounded-full hover:bg-black/70 transition-colors opacity-0 group-hover:opacity-100"
      title="查看全图"
    >
      <Maximize2 :size="16" class="text-gray-400 group-hover:text-cyan-400" />
    </button>

    <!-- 下载原图按钮 -->
    <button
      @click.stop="downloadImage"
      class="absolute top-2 right-[5.5rem] z-10 p-2 bg-black/50 backdrop-blur-xs rounded-full hover:bg-black/70 transition-colors opacity-0 group-hover:opacity-100"
      title="下载原图"
    >
      <Download :size="16" class="text-gray-400 group-hover:text-green-400" />
    </button>

    <!-- 图片：无素材文件 / 加载失败一律走静态占位，不再改 src 重试（防 error→改src→error 死循环） -->
    <div class="relative aspect-square overflow-hidden bg-gray-800 cursor-pointer" @click="$emit('view', item.id)">
      <img
        v-if="hasImage && !imageFailed"
        :src="item.image_url"
        :alt="item.params?.prompt || ''"
        class="w-full h-full object-cover transition-transform duration-300 group-hover:scale-110"
        @error="handleImageError"
      />
      <div v-else class="w-full h-full flex flex-col items-center justify-center gap-2 text-gray-500 select-none">
        <component :is="ImageOff" :size="28" />
        <span class="text-xs">{{ hasImage ? '素材文件缺失' : '无预览图' }}</span>
      </div>

      <!-- 悬浮操作层 -->
      <div class="absolute inset-0 bg-black/60 opacity-0 group-hover:opacity-100 transition-opacity duration-300 flex items-center justify-center gap-2">
        <button
          @click.stop="$emit('view-detail', item.id)"
          class="px-3 py-2 bg-purple-500 hover:bg-purple-400 text-white font-bold rounded-md transition-colors flex items-center gap-1 text-sm"
          title="查看详情"
        >
          <Info :size="14" />
          <span>详情</span>
        </button>

        <button
          @click.stop="$emit('restore', item.id)"
          class="px-3 py-2 bg-cyan-500 hover:bg-cyan-400 text-black font-bold rounded-md transition-colors flex items-center gap-1 text-sm"
          title="时空还原"
        >
          <SkipBack :size="14" />
          <span>还原</span>
        </button>

      </div>

      <!-- 删除按钮（右下） -->
      <button
        @click.stop="$emit('delete', item.id)"
        class="absolute bottom-2 right-2 z-10 p-2 bg-black/50 backdrop-blur-xs rounded-full hover:bg-red-600/70 transition-colors opacity-0 group-hover:opacity-100"
        title="删除"
      >
        <Trash2 :size="16" class="text-gray-400 group-hover:text-red-400" />
      </button>
    </div>

    <!-- 卡片内容 -->
    <div class="p-3">
      <!-- 标签 -->
      <div class="flex flex-wrap gap-1 mb-2 min-h-[20px]">
        <span
          v-for="(tag, idx) in item.tags"
          :key="tag"
          :class="[
            'inline-flex items-center gap-0.5 px-1.5 py-0.5 text-xs rounded-full border-dashed border transition-all',
            TAG_COLORS[idx % TAG_COLORS.length]
          ]"
        >
          {{ tag }}
        </span>
        <button
          v-if="item.tags.length < 5"
          class="inline-flex items-center justify-center w-5 h-5 rounded-full border border-dashed border-gray-600 text-gray-600 hover:border-cyan-400 hover:text-cyan-400 transition-colors text-xs leading-none"
          @click.stop="startAddTag"
        >+</button>
      </div>
      <input
        v-if="addingTag"
        ref="tagInput"
        v-model="newTag"
        class="w-full text-xs bg-gray-800 border border-cyan-500/50 rounded px-1.5 py-0.5 text-white outline-hidden mb-1"
        placeholder="输入标签，回车添加"
        maxlength="20"
        @keydown.enter="addTag"
        @keydown.escape="cancelAddTag"
        @blur="cancelAddTag"
        @click.stop
      />

      <!-- 底部：可编辑名称 -->
      <div class="flex flex-col items-center text-xs border-t border-gray-800 pt-2">
        <span
          v-if="!editing"
          class="text-gray-400 truncate max-w-full cursor-pointer hover:text-cyan-400 transition-colors"
          :title="item.display_name || item.id"
          @click.stop="startEdit"
        >{{ (item.display_name || item.id).slice(0, 20) }}{{ (item.display_name || item.id).length > 20 ? '...' : '' }}</span>
        <input
          v-else
          ref="nameInput"
          v-model="editName"
          class="w-full text-center text-xs bg-gray-800 border border-cyan-500/50 rounded px-1.5 py-0.5 text-white outline-hidden"
          maxlength="50"
          @blur="saveName"
          @keydown.enter="saveName"
          @keydown.escape="cancelEdit"
          @click.stop
        />
      </div>
    </div>

    <!-- 全图灯箱 -->
    <Teleport to="body">
      <div
        v-if="showLightbox && hasImage && !imageFailed"
        class="fixed inset-0 z-[9999] bg-black/90 backdrop-blur-xs flex items-center justify-center"
        @click.self="showLightbox = false"
        @keydown.escape="showLightbox = false"
      >
        <!-- 关闭按钮 -->
        <button
          @click="showLightbox = false"
          class="absolute top-4 right-4 z-10 p-3 bg-white/10 hover:bg-white/20 rounded-full transition-colors text-white"
          title="关闭"
        >
          <X :size="24" />
        </button>

        <!-- 图片信息 -->
        <div class="absolute top-4 left-4 z-10 text-white/70 text-sm">
          {{ item.display_name || item.id }}
        </div>

        <!-- 图片 -->
        <img
          :src="item.image_url"
          :alt="item.params?.prompt || ''"
          class="max-w-[90vw] max-h-[90vh] object-contain rounded-lg shadow-2xl"
          @click.stop
        />
      </div>
    </Teleport>
  </div>
</template>

<script setup lang="ts">
import { computed, ref, nextTick } from 'vue'
import type { HistoryItem } from '../types'
import { Star, Trash2, Info, SkipBack, Maximize2, X, Download, ImageOff } from 'lucide-vue-next'

const props = defineProps<{
  item: HistoryItem
  isSelected?: boolean
  selectable?: boolean
}>()

const emit = defineEmits<{
  'view': [itemId: string]
  'view-detail': [itemId: string]
  'restore': [itemId: string]
  'compare': [itemId: string]
  'toggle-select': [itemId: string]
  'toggle-favorite': [itemId: string]
  'delete': [itemId: string]
  'rename': [itemId: string, name: string]
  'tag-change': [itemId: string, tags: string[]]
}>()

const TAG_COLORS = [
  'border-cyan-400/50 bg-cyan-400/5 text-cyan-300',
  'border-pink-400/50 bg-pink-400/5 text-pink-300',
  'border-emerald-400/50 bg-emerald-400/5 text-emerald-300',
  'border-amber-400/50 bg-amber-400/5 text-amber-300',
  'border-violet-400/50 bg-violet-400/5 text-violet-300',
]

// 行是否带可用素材地址；失败标记只置一次，用于切到静态占位
const hasImage = computed(() => !!props.item.image_url)
const imageFailed = ref(false)

const showLightbox = ref(false)
const editing = ref(false)
const editName = ref('')
const nameInput = ref<HTMLInputElement>()

function startEdit() {
  editName.value = props.item.display_name || props.item.id
  editing.value = true
  nextTick(() => nameInput.value?.select())
}

function saveName() {
  editing.value = false
  const name = editName.value.trim()
  if (name && name !== (props.item.display_name || props.item.id)) {
    emit('rename', props.item.id, name)
  }
}

function cancelEdit() {
  editing.value = false
}

const addingTag = ref(false)
const newTag = ref('')
const tagInput = ref<HTMLInputElement>()

function startAddTag() { addingTag.value = true; nextTick(() => tagInput.value?.focus()) }
function addTag() {
  const t = newTag.value.trim()
  if (t && !props.item.tags.includes(t) && props.item.tags.length < 5) {
    emit('tag-change', props.item.id, [...props.item.tags, t])
  }
  newTag.value = ''; addingTag.value = false
}
function cancelAddTag() { newTag.value = ''; addingTag.value = false }

// 下载原图
const downloadImage = async () => {
  if (!hasImage.value || imageFailed.value) return
  try {
    const res = await fetch(props.item.image_url)
    const blob = await res.blob()
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url
    a.download = (props.item.display_name || props.item.id) + '.png'
    document.body.appendChild(a)
    a.click()
    document.body.removeChild(a)
    URL.revokeObjectURL(url)
  } catch {
    // 降级：直接打开图片链接
    window.open(props.item.image_url, '_blank')
  }
}

// 图片加载失败处理：只兜底一次并摘除 src。
// 反复赋 src（含占位图）会让浏览器反复重试；占位地址 404 或返回非图片时 @error 会再触发，
// 形成 error→改 src→error 死循环，表现为整页持续重绘闪烁 + 占位图请求打满网络。
const handleImageError = (e: Event) => {
  if (imageFailed.value) return
  imageFailed.value = true
  ;(e.target as HTMLImageElement).removeAttribute('src')
}
</script>

<style scoped>
.line-clamp-2 {
  display: -webkit-box;
  -webkit-line-clamp: 2;
  -webkit-box-orient: vertical;
  overflow: hidden;
}

/* ── 语义 Token 覆盖 Tailwind 硬编码色 ── */
/* Surface */
.bg-gray-900\/50 { background-color: var(--color-surface-card); }
.bg-gray-800 { background-color: var(--color-surface-input); }
.bg-gray-700 { background-color: var(--color-surface-card-alt); }

/* Border */
.border-cyan-500\/20 { border-color: var(--color-border-card); }
.border-cyan-500\/50 { border-color: var(--color-brand-primary); }
.border-gray-700 { border-color: var(--color-border-input); }
.border-gray-600 { border-color: var(--color-border-card); }
.hover\:border-cyan-400\/60:hover { border-color: var(--color-brand-primary); }
.hover\:border-cyan-400:hover { border-color: var(--color-brand-primary); }
.hover\:border-gray-500:hover { border-color: var(--color-border-input); }

/* Text */
.text-cyan-400,
.text-cyan-500,
.text-cyan-300 { color: var(--color-brand-primary); }
.hover\:text-cyan-400:hover { color: var(--color-brand-primary); }
.text-white { color: var(--color-text-heading); }
.text-gray-400 { color: var(--color-text-muted); }
.text-gray-500 { color: var(--color-text-muted); }
.text-gray-600 { color: var(--color-text-muted); }

/* Brand active / buttons */
.bg-cyan-500\/20 { background-color: var(--color-brand-primary-soft); }
.bg-cyan-500 { background-color: var(--color-brand-primary); }
.hover\:bg-cyan-400:hover { background-color: var(--color-brand-primary-hover); }
.text-black { color: var(--color-text-on-brand); }

/* Shadows */
.hover\:shadow-cyan-500\/20:hover { --tw-shadow-color: var(--color-brand-primary-soft); }

/* Tag variant — cyan maps to brand primary */
.border-cyan-400\/50 { border-color: var(--color-brand-primary); }
.bg-cyan-400\/5 { background-color: var(--color-brand-primary-soft); }

/* Focus ring */
.ring-cyan-500 { --tw-ring-color: var(--color-brand-primary); }
.focus\:ring-cyan-500:focus { --tw-ring-color: var(--color-brand-primary); }
</style>
