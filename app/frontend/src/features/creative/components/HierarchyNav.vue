<script setup lang="ts">
import { computed } from 'vue'
import { resolveIcon } from '@/composables/useIcon'

interface Props {
  topLevel: string
  midLevel: string
  bottomLevel: string | null
  availableFamilies: string[]
  templateName?: string
  showTemplateStoreBtn?: boolean
  browseMode?: boolean
  browseFamilies?: string[]
  browseFamilyFilter?: string | null
  browseSearchQuery?: string
}

const props = withDefaults(defineProps<Props>(), {
  showTemplateStoreBtn: true,
  browseMode: false,
  browseFamilies: () => [],
  browseFamilyFilter: null,
  browseSearchQuery: '',
})
const emit = defineEmits<{
  'update:topLevel': [value: string]
  'update:midLevel': [value: string]
  'update:bottomLevel': [value: string | null]
  'update:browseFamilyFilter': [value: string | null]
  'update:browseSearchQuery': [value: string]
  'open-copilot': []
  'open-template-store': []
}>()

const TOP_LEVELS = [
  { key: 'image', label: '图像', icon: 'Image' },
  { key: 'video', label: '视频', icon: 'Film', disabled: true, badge: '即将推出' },
  { key: 'custom', label: '自定义', icon: 'Puzzle' },
]

const MID_LEVELS: Record<string, Array<{ key: string; label: string; icon: string }>> = {
  image: [
    { key: 'text2img', label: '文生图', icon: 'FileText' },
    { key: 'img2img', label: '图生图', icon: 'Image' },
    { key: 'inpaint', label: '局部重绘', icon: 'Palette' },
    { key: 'upscale', label: '高清放大', icon: 'Ruler' },
    { key: 'preprocess', label: '预处理', icon: 'Microscope' },
  ],
  video: [],
  custom: [],
}

const FAMILY_LABELS: Record<string, string> = {
  local: '本地',
  sdxl: 'SDXL 系列',
  flux: 'FLUX 系列',
  sd15: 'SD 1.5 系列',
  pony: 'Pony 系列',
  illustrious: 'Illustrious 系列',
  anima: 'Anima 系列',
  cloud: '云端路径',
}

function getFamilyLabel(key: string): string {
  return FAMILY_LABELS[key] || key.toUpperCase()
}

const midItems = computed(() => MID_LEVELS[props.topLevel] || [])
</script>

<template>
  <div class="hierarchy-nav">
    <!-- 顶层：图像 | 视频 | 自定义 + 右侧工具按钮 -->
    <div class="nav-row top-row">
      <button
        v-for="item in TOP_LEVELS"
        :key="item.key"
        :class="['nav-btn', 'top-btn', { active: topLevel === item.key, disabled: item.disabled }]"
        :disabled="!!item.disabled"
        @click="!item.disabled && emit('update:topLevel', item.key)"
      >
        <span class="btn-icon"><component :is="resolveIcon(item.icon)" :size="16" /></span>
        <span class="btn-label">{{ item.label }}</span>
        <span v-if="item.badge" class="coming-badge">{{ item.badge }}</span>
      </button>

      <span class="top-row-spacer" />

      <button v-if="showTemplateStoreBtn" class="nav-btn top-btn tool-btn template-store-btn" @click="emit('open-template-store')">
        <span class="btn-icon"><component :is="resolveIcon('Store')" :size="16" /></span>
        <span class="btn-label">模板商店</span>
      </button>
      <button class="nav-btn top-btn tool-btn copilot-btn" @click="emit('open-copilot')">
        <span class="btn-icon"><component :is="resolveIcon('Sparkles')" :size="16" /></span>
        <span class="btn-label">AI 副驾</span>
      </button>
    </div>

    <!-- 中层：文生图 | 图生图 | ... -->
    <div v-if="midItems.length > 0" class="nav-row mid-row">
      <button
        v-for="item in midItems"
        :key="item.key"
        :class="['nav-btn', 'mid-btn', { active: midLevel === item.key }]"
        @click="emit('update:midLevel', item.key)"
      >
        <span class="btn-icon"><component :is="resolveIcon(item.icon)" :size="14" /></span>
        <span class="btn-label">{{ item.label }}</span>
      </button>
    </div>
    <div v-else-if="topLevel === 'video'" class="nav-row mid-row placeholder-row">
      <span class="placeholder-text">视频工作流分类规划中...</span>
    </div>
    <div v-else-if="topLevel === 'custom'" class="nav-row mid-row placeholder-row">
      <span class="placeholder-text">用户自定义工作流将在此展示</span>
    </div>

    <!-- 底层：浏览模式筛选条 / 原始 family 选择 -->
    <div v-if="midItems.length > 0 && browseMode" class="nav-row bottom-row browse-filter-row">
      <button
        :class="['nav-pill', { active: browseFamilyFilter === null }]"
        @click="emit('update:browseFamilyFilter', null)"
      >全部</button>
      <button
        v-for="family in browseFamilies"
        :key="family"
        :class="['nav-pill', { active: browseFamilyFilter === family, 'cloud-pill': family === 'cloud', 'local-pill': family === 'local' }]"
        @click="emit('update:browseFamilyFilter', family)"
      >{{ getFamilyLabel(family) }}</button>
      <span class="filter-spacer" />
      <input
        class="browse-search"
        type="text"
        placeholder="搜索模板..."
        :value="browseSearchQuery"
        @input="emit('update:browseSearchQuery', ($event.target as HTMLInputElement).value)"
      />
    </div>
    <div v-else-if="midItems.length > 0" class="nav-row bottom-row">
      <template v-if="availableFamilies.length > 0">
        <button
          v-for="family in availableFamilies"
          :key="family"
          :class="['nav-pill', { active: bottomLevel === family, 'cloud-pill': family === 'cloud' }]"
          @click="emit('update:bottomLevel', family)"
        >
          {{ getFamilyLabel(family) }}
        </button>
        <span v-if="templateName && bottomLevel" class="template-badge">{{ templateName }}</span>
      </template>
      <span v-else class="placeholder-text">暂无可用工作流，可前往模板商店导入</span>
    </div>
  </div>
</template>

<style scoped>
.hierarchy-nav {
  display: flex;
  flex-direction: column;
  background: rgba(255, 255, 255, 0.02);
  border-bottom: 1px solid rgba(255, 255, 255, 0.1);
  flex-shrink: 0;
}

.nav-row {
  display: flex;
  align-items: center;
  gap: 4px;
  padding: 8px 20px;
}

.top-row {
  border-bottom: 1px solid rgba(255, 255, 255, 0.06);
  padding: 10px 20px;
}

.mid-row {
  padding: 6px 20px;
}

.bottom-row {
  padding: 6px 20px 10px;
  flex-wrap: wrap;
  gap: 8px;
}

.nav-btn {
  display: flex;
  align-items: center;
  gap: 6px;
  padding: 8px 16px;
  background: transparent;
  border: 1px solid transparent;
  border-radius: 8px;
  color: #888;
  font-size: 14px;
  font-weight: 500;
  cursor: pointer;
  transition: all 0.2s;
  white-space: nowrap;
}

.nav-btn:hover:not(.disabled) {
  background: rgba(255, 255, 255, 0.05);
  color: #ccc;
}

.nav-btn.active {
  background: var(--color-brand-primary-soft);
  border-color: var(--primary-color, var(--color-brand-primary));
  color: var(--primary-color, var(--color-brand-primary));
}

.nav-btn.disabled {
  opacity: 0.4;
  cursor: not-allowed;
}

.top-btn {
  font-size: 15px;
  padding: 10px 20px;
}

.mid-btn {
  font-size: 13px;
  padding: 6px 14px;
}

.btn-icon {
  font-size: 16px;
}

.btn-label {
  font-size: inherit;
}

.coming-badge {
  font-size: 10px;
  padding: 2px 6px;
  background: rgba(255, 165, 0, 0.15);
  border: 1px solid rgba(255, 165, 0, 0.3);
  border-radius: 8px;
  color: #ffa500;
  white-space: nowrap;
}

.nav-pill {
  padding: 4px 14px;
  background: rgba(255, 255, 255, 0.04);
  border: 1px solid rgba(255, 255, 255, 0.12);
  border-radius: 16px;
  color: #999;
  font-size: 12px;
  font-weight: 500;
  cursor: pointer;
  transition: all 0.2s;
  white-space: nowrap;
}

.nav-pill:hover {
  background: var(--color-brand-primary-soft);
  border-color: var(--color-brand-primary-soft);
  color: #ccc;
}

.nav-pill.active {
  background: var(--color-brand-primary-soft);
  border-color: var(--color-brand-primary);
  color: var(--color-brand-primary);
}

.cloud-pill {
  background: rgba(102, 126, 234, 0.08);
  border-color: rgba(102, 126, 234, 0.25);
  color: #667eea;
}

.cloud-pill:hover {
  background: rgba(102, 126, 234, 0.15);
  border-color: rgba(102, 126, 234, 0.4);
}

.cloud-pill.active {
  background: rgba(102, 126, 234, 0.2);
  border-color: rgba(102, 126, 234, 0.5);
  color: #8b9eff;
}

.local-pill {
  background: rgba(74, 222, 128, 0.08);
  border-color: rgba(74, 222, 128, 0.25);
  color: #4ade80;
}

.local-pill:hover {
  background: rgba(74, 222, 128, 0.15);
  border-color: rgba(74, 222, 128, 0.4);
}

.local-pill.active {
  background: rgba(74, 222, 128, 0.2);
  border-color: rgba(74, 222, 128, 0.5);
  color: #6ee7a0;
}

.template-badge {
  font-size: 11px;
  padding: 3px 10px;
  background: var(--color-brand-primary-soft);
  border: 1px solid var(--color-brand-primary-soft);
  border-radius: 10px;
  color: var(--color-brand-primary);
  white-space: nowrap;
  max-width: 200px;
  overflow: hidden;
  text-overflow: ellipsis;
}

.placeholder-row {
  justify-content: center;
}

.placeholder-text {
  font-size: 13px;
  color: #666;
  padding: 6px 0;
}

.top-row-spacer {
  flex: 1;
}

.tool-btn {
  border: 1px solid rgba(255, 255, 255, 0.12);
  border-radius: 8px;
  transition: all 0.2s;
}

.template-store-btn {
  color: var(--color-brand-primary);
}

.template-store-btn:hover {
  background: var(--color-brand-primary-soft);
  border-color: var(--color-brand-primary-soft);
}

.copilot-btn {
  color: #667eea;
}

.copilot-btn:hover {
  background: rgba(102, 126, 234, 0.1);
  border-color: rgba(102, 126, 234, 0.3);
}

.browse-filter-row {
  gap: 8px;
}

.filter-spacer {
  flex: 1;
}

.browse-search {
  padding: 4px 12px;
  background: rgba(255, 255, 255, 0.04);
  border: 1px solid rgba(255, 255, 255, 0.12);
  border-radius: 16px;
  color: #ccc;
  font-size: 12px;
  outline: none;
  width: 180px;
  transition: all 0.2s;
}

.browse-search::placeholder {
  color: #666;
}

.browse-search:focus {
  border-color: var(--color-brand-primary);
  background: var(--color-brand-primary-soft);
}
</style>
