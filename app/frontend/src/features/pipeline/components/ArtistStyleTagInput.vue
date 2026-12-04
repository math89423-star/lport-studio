<script setup lang="ts">
import { ref, computed } from 'vue'
import { AlertTriangle, X, Search, Palette } from '@/components/icons'
import ArtistDictionaryBrowser from './ArtistDictionaryBrowser.vue'

interface ArtistIndexEntry {
  tag: string
  name: string
  id: string
  post_count: number
  partition: number
  uniqueness_score: number
  image_url: string
  origin: string
  provider: string
  candidate_only: boolean
  verification_status: string
  not_lport_owned_data: boolean
  risk_flags: string[]
}

const props = defineProps<{
  modelValue: string[]
  disabled?: boolean
}>()

const emit = defineEmits<{
  'update:modelValue': [value: string[]]
}>()

const browserOpen = ref(false)
const manualInput = ref('')
const showManualInput = ref(false)

// 从字典加载的已知 tag 集合（用于未知 tag 检测）
const knownTags = ref<Set<string>>(new Set())
// 选中项（从 modal 传回的对象数组，但 emit 只传 string[]）
const selectedTags = ref<string[]>([])

function isKnownTag(tag: string): boolean {
  if (knownTags.value.size === 0) return true // 字典未加载时不判定
  const name = tag.startsWith('@') ? tag.slice(1) : tag
  return knownTags.value.has(name) || knownTags.value.has(tag)
}

function removeTag(index: number) {
  if (props.disabled) return
  const next = [...props.modelValue]
  next.splice(index, 1)
  emit('update:modelValue', next)
}

function addManualTag() {
  if (props.disabled) return
  const raw = manualInput.value.trim()
  if (!raw) return

  // 支持逗号分隔的多个 tag
  const tags = raw.split(/[,，\s]+/).filter(Boolean)
  const formatted = tags.map(t => t.startsWith('@') ? t.trim() : '@' + t.trim())

  const existing = new Set(props.modelValue)
  const toAdd = formatted.filter(t => !existing.has(t))

  if (toAdd.length > 0) {
    emit('update:modelValue', [...props.modelValue, ...toAdd])
  }
  manualInput.value = ''
}

function openBrowser() {
  if (props.disabled) return
  // 初始化为当前已选 tag
  selectedTags.value = [...props.modelValue]
  browserOpen.value = true
}

function onBrowserConfirm(tags: string[]) {
  // 合并: 移除 modal 中取消选择的，加上 modal 中新选择的
  emit('update:modelValue', tags)
  browserOpen.value = false
}

function onBrowserCancel() {
  browserOpen.value = false
}

// 暴露给 DictionaryBrowser 用于填充 knownTags
function onDictionaryLoaded(entries: ArtistIndexEntry[]) {
  knownTags.value = new Set(entries.map(e => e.name))
}

// 检查是否有未知 tag 需要显示警告
const unknownTags = computed(() => {
  if (knownTags.value.size === 0) return []
  return props.modelValue.filter(t => !isKnownTag(t))
})

const chipCount = computed(() => props.modelValue.length)
</script>

<template>
  <div class="artist-style-input" :class="{ disabled }">
    <!-- 第三方外部资源标注 -->
    <div class="third-party-banner">
      <AlertTriangle :size="12" class="banner-icon" />
      <span>第三方外部资源 · 未由 L-Port 验证 · 用户主动选择后才进入 prompt</span>
    </div>

    <!-- 触发区域 -->
    <div class="trigger-area" @click="openBrowser">
      <div class="trigger-left">
        <Palette :size="16" class="trigger-icon" />
        <span v-if="chipCount === 0" class="trigger-placeholder">点击选择画师标签...</span>
        <span v-else class="trigger-count">{{ chipCount }} 个画师标签已选</span>
      </div>
      <div class="trigger-actions">
        <button
          class="trigger-btn"
          title="手动输入 @artist 标签"
          @click.stop="showManualInput = !showManualInput"
        >
          <Search :size="14" />
        </button>
        <span class="trigger-chevron">&#9654;</span>
      </div>
    </div>

    <!-- 手动输入区域 -->
    <div v-if="showManualInput" class="manual-input-row">
      <input
        v-model="manualInput"
        type="text"
        placeholder="输入 @artist 标签，回车添加（支持逗号分隔多个）"
        class="manual-input"
        :disabled="disabled"
        @keyup.enter="addManualTag"
      />
    </div>

    <!-- 已选标签 chips -->
    <div v-if="chipCount > 0" class="chip-bar">
      <span
        v-for="(tag, idx) in modelValue"
        :key="tag"
        class="artist-chip"
        :class="{ 'chip-unknown': !isKnownTag(tag) }"
      >
        <span class="chip-name">{{ tag }}</span>
        <span v-if="!isKnownTag(tag)" class="chip-warning" title="未在外部词典中找到，将强制注入">
          <AlertTriangle :size="10" />
        </span>
        <button class="chip-remove" @click.stop="removeTag(idx)" :disabled="disabled">&times;</button>
      </span>
    </div>

    <!-- 未知 tag 全局警告 -->
    <div v-if="unknownTags.length > 0" class="unknown-warning">
      <AlertTriangle :size="12" />
      <span>
        <strong>{{ unknownTags.join(', ') }}</strong>
        未在外部词典 (40,600 条) 中找到，将强制注入 prompt。请自行确认拼写。
      </span>
    </div>

    <!-- 字典浏览器弹窗 -->
    <ArtistDictionaryBrowser
      v-if="browserOpen"
      :initial-selection="selectedTags"
      @confirm="onBrowserConfirm"
      @cancel="onBrowserCancel"
      @loaded="onDictionaryLoaded"
    />
  </div>
</template>

<style scoped>
.artist-style-input {
  width: 100%;
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.artist-style-input.disabled {
  opacity: 0.55;
  pointer-events: none;
}

/* 第三方标注 */
.third-party-banner {
  display: flex;
  align-items: center;
  gap: 6px;
  padding: 4px 8px;
  background: rgba(251, 191, 36, 0.08);
  border: 1px solid rgba(251, 191, 36, 0.2);
  border-radius: 4px;
  font-size: 10px;
  color: #a78b3a;
  line-height: 1.3;
}
.banner-icon {
  color: #fbbf24;
  flex-shrink: 0;
}

/* 触发区域 */
.trigger-area {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 7px 10px;
  border: 1px solid rgba(168, 85, 247, 0.25);
  border-radius: 6px;
  background: rgba(0, 0, 0, 0.35);
  cursor: pointer;
  transition: all 0.15s;
}
.trigger-area:hover {
  border-color: rgba(168, 85, 247, 0.5);
  background: rgba(168, 85, 247, 0.06);
}
.trigger-left {
  display: flex;
  align-items: center;
  gap: 8px;
  flex: 1;
  min-width: 0;
}
.trigger-icon {
  color: #a855f7;
  flex-shrink: 0;
}
.trigger-placeholder {
  font-size: 11px;
  color: #4b5563;
}
.trigger-count {
  font-size: 11px;
  font-weight: 700;
  color: #a855f7;
}
.trigger-actions {
  display: flex;
  align-items: center;
  gap: 6px;
}
.trigger-btn {
  width: 24px;
  height: 24px;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  border: 1px solid rgba(255, 255, 255, 0.12);
  border-radius: 4px;
  background: rgba(0, 0, 0, 0.4);
  color: #6b7280;
  cursor: pointer;
  transition: all 0.15s;
}
.trigger-btn:hover {
  background: rgba(168, 85, 247, 0.15);
  border-color: rgba(168, 85, 247, 0.5);
  color: #a855f7;
}
.trigger-chevron {
  font-size: 8px;
  color: #4b5563;
}

/* 手动输入 */
.manual-input-row {
  margin-top: 2px;
}
.manual-input {
  width: 100%;
  background: rgba(0, 0, 0, 0.5);
  border: 1px solid rgba(168, 85, 247, 0.2);
  border-radius: 6px;
  color: #e5e7eb;
  font-size: 11px;
  padding: 6px 8px;
  outline: none;
  transition: all 0.15s;
}
.manual-input:focus {
  border-color: rgba(168, 85, 247, 0.5);
  box-shadow: 0 0 0 2px rgba(168, 85, 247, 0.12);
}
.manual-input::placeholder {
  color: #4b5563;
}

/* 已选标签 */
.chip-bar {
  display: flex;
  flex-wrap: wrap;
  gap: 4px;
}

.artist-chip {
  display: inline-flex;
  align-items: center;
  gap: 3px;
  padding: 2px 8px;
  background: rgba(168, 85, 247, 0.1);
  border: 1px solid rgba(168, 85, 247, 0.25);
  border-radius: 12px;
  font-size: 10px;
  max-width: 220px;
}
.artist-chip.chip-unknown {
  background: rgba(251, 191, 36, 0.1);
  border-color: rgba(251, 191, 36, 0.35);
}
.chip-name {
  font-weight: 600;
  color: #e5e7eb;
  font-family: 'JetBrains Mono', 'Courier New', monospace;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.chip-warning {
  color: #fbbf24;
  display: flex;
  align-items: center;
  flex-shrink: 0;
}
.chip-remove {
  background: none;
  border: none;
  color: #ef4444;
  cursor: pointer;
  font-size: 14px;
  padding: 0 2px;
  line-height: 1;
  flex-shrink: 0;
  border-radius: 2px;
}
.chip-remove:hover {
  color: #f87171;
  background: rgba(239, 68, 68, 0.1);
}

/* 未知 tag 警告 */
.unknown-warning {
  display: flex;
  align-items: flex-start;
  gap: 6px;
  padding: 6px 8px;
  background: rgba(251, 191, 36, 0.08);
  border: 1px solid rgba(251, 191, 36, 0.2);
  border-radius: 4px;
  font-size: 10px;
  color: #a78b3a;
  line-height: 1.4;
}
</style>
