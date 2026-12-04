<script setup lang="ts">
import { ref, computed, onMounted, watch, nextTick } from 'vue'
import { Search, X, Check, Palette, AlertTriangle, Loader, Star, Hash } from '@/components/icons'
import { get } from '@/utils/request'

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

type SortMode = 'name' | 'works' | 'unique' | 'random'

const props = defineProps<{
  initialSelection: string[]
}>()

const emit = defineEmits<{
  confirm: [tags: string[]]
  cancel: []
  loaded: [entries: ArtistIndexEntry[]]
}>()

// 数据状态
const allEntries = ref<ArtistIndexEntry[]>([])
const loading = ref(false)
const loadError = ref('')
const visibleCount = ref(100)
const PER_PAGE = 100

// 搜索与排序
const searchQuery = ref('')
const sortMode = ref<SortMode>('works')
const sortAsc = ref(false)

// 选中状态（草稿）
const draftSelection = ref<Set<string>>(new Set(props.initialSelection))

// 滚动哨兵
const scrollSentinel = ref<HTMLElement | null>(null)

// 筛选
const filteredEntries = computed(() => {
  let list = allEntries.value
  const q = searchQuery.value.trim().toLowerCase()
  if (q) {
    list = list.filter(e => e.name.toLowerCase().includes(q))
  }
  return list
})

// 排序
const sortedEntries = computed(() => {
  const list = [...filteredEntries.value]
  switch (sortMode.value) {
    case 'name':
      list.sort((a, b) => a.name.localeCompare(b.name))
      break
    case 'works':
      list.sort((a, b) => b.post_count - a.post_count)
      break
    case 'unique':
      list.sort((a, b) => b.uniqueness_score - a.uniqueness_score)
      break
    case 'random':
      // 基于种子的一致性 shuffle
      for (let i = list.length - 1; i > 0; i--) {
        const j = Math.floor(Math.abs(Math.sin(i * 2654435761)) * (i + 1))
        ;[list[i], list[j]] = [list[j], list[i]]
      }
      break
  }
  if (sortAsc.value && sortMode.value !== 'random') {
    list.reverse()
  }
  return list
})

// 可见条目
const visibleEntries = computed(() => {
  return sortedEntries.value.slice(0, visibleCount.value)
})

const hasMore = computed(() => visibleCount.value < sortedEntries.value.length)

// 排序标签
const sortLabels: Record<SortMode, string> = {
  name: 'Name',
  works: 'Works',
  unique: 'Unique',
  random: 'Random',
}

// 选中计数
const selectedCount = computed(() => draftSelection.value.size)

function isSelected(tag: string): boolean {
  return draftSelection.value.has(tag)
}

function toggleDraft(tag: string) {
  const next = new Set(draftSelection.value)
  if (next.has(tag)) {
    next.delete(tag)
  } else {
    next.add(tag)
  }
  draftSelection.value = next
}

function confirmSelection() {
  emit('confirm', Array.from(draftSelection.value))
}

function cancelSelection() {
  emit('cancel')
}

function cycleSort(mode: SortMode) {
  if (sortMode.value === mode) {
    if (mode !== 'random') {
      sortAsc.value = !sortAsc.value
    } else {
      // Random: re-shuffle
      sortMode.value = 'random'
      // 触发重新计算
      const tmp = sortMode.value
      sortMode.value = 'works'
      nextTick(() => { sortMode.value = tmp })
    }
  } else {
    sortMode.value = mode
    sortAsc.value = false
  }
  visibleCount.value = PER_PAGE
}

function loadMore() {
  visibleCount.value = Math.min(visibleCount.value + PER_PAGE, sortedEntries.value.length)
}

// 图片懒加载
function onImageError(e: Event) {
  const img = e.target as HTMLImageElement
  img.style.display = 'none'
}

// 加载 gzip 数据
async function loadData() {
  loading.value = true
  loadError.value = ''
  try {
    const resp = await get<any>('/api/anima/artist-index')

    // 浏览器 DecompressionStream 解压
    const ds = new DecompressionStream('gzip')
    const decompressed = await new Response(
      resp.body!.pipeThrough(ds)
    ).text()

    const entries: ArtistIndexEntry[] = JSON.parse(decompressed)
    allEntries.value = entries
    emit('loaded', entries)
  } catch (e: any) {
    loadError.value = e?.message || '加载失败'
    console.error('[ArtistDictionaryBrowser] 加载 gzip 失败:', e)
  } finally {
    loading.value = false
  }
}

// 无限滚动
let observer: IntersectionObserver | null = null

onMounted(() => {
  loadData()
})

watch(scrollSentinel, (el) => {
  if (observer) observer.disconnect()
  if (!el) return
  observer = new IntersectionObserver((entries) => {
    if (entries[0]?.isIntersecting && hasMore.value) {
      loadMore()
    }
  }, { rootMargin: '200px' })
  observer.observe(el)
})

// 格式化数字
function fmtNum(n: number): string {
  if (n >= 10000) return (n / 1000).toFixed(1) + 'k'
  if (n >= 1000) return (n / 1000).toFixed(1) + 'k'
  return String(n)
}
</script>

<template>
  <Teleport to="body">
    <div class="modal-backdrop" @click.self="cancelSelection">
      <div class="modal-container">
        <!-- 头部 -->
        <div class="modal-header">
          <div>
            <h2 class="modal-title">
              <Palette :size="20" class="text-purple-400" />
              画师风格词典
            </h2>
            <p class="modal-subtitle">
              <AlertTriangle :size="10" class="text-amber-500" />
              第三方外部资源 (ThetaCursed/Anima-Style-Explorer) ·
              未由 L-Port 验证 ·
              用户主动选择后才进入 prompt
            </p>
          </div>
          <button class="modal-close" @click="cancelSelection">
            <X :size="22" />
          </button>
        </div>

        <!-- 搜索栏 + 排序 -->
        <div class="modal-search">
          <Search :size="16" class="search-icon" />
          <input
            v-model="searchQuery"
            type="text"
            placeholder="搜索画师罗马名..."
            class="search-input"
            @input="visibleCount = PER_PAGE"
          />
          <span class="search-count">{{ sortedEntries.length }} / {{ allEntries.length }}</span>
        </div>

        <!-- 排序控件 -->
        <div class="sort-bar">
          <span class="sort-label">Sort by:</span>
          <div class="sort-buttons">
            <button
              v-for="mode in (['name', 'works', 'unique', 'random'] as SortMode[])"
              :key="mode"
              class="sort-btn"
              :class="{ active: sortMode === mode }"
              @click="cycleSort(mode)"
            >
              {{ sortLabels[mode] }}
              <span v-if="sortMode === mode && mode !== 'random'" class="sort-arrow">
                {{ sortAsc ? '▲' : '▼' }}
              </span>
              <span v-if="sortMode === mode && mode === 'random'" class="sort-arrow">↻</span>
            </button>
          </div>
        </div>

        <!-- 内容区 -->
        <div class="modal-body">
          <!-- 状态 -->
          <div v-if="loading" class="modal-status">
            <Loader :size="24" class="spinner" />
            <span>加载画师索引 (40,600 条)...</span>
          </div>
          <div v-else-if="loadError" class="modal-status error">{{ loadError }}</div>

          <!-- 卡片网格 -->
          <div v-else class="artist-grid">
            <div v-if="visibleEntries.length === 0" class="artist-empty">
              {{ allEntries.length === 0 ? '数据为空' : '无匹配结果' }}
            </div>
            <div
              v-for="entry in visibleEntries"
              :key="entry.id"
              class="artist-card"
              :class="{ selected: isSelected(entry.tag) }"
              @click="toggleDraft(entry.tag)"
            >
              <!-- 选中标记 -->
              <div class="artist-card-check">
                <div v-if="isSelected(entry.tag)" class="check-mark">
                  <Check :size="14" />
                </div>
              </div>
              <!-- 预览图 -->
              <div class="artist-card-image">
                <img
                  :src="entry.image_url"
                  :alt="entry.name"
                  loading="lazy"
                  @error="onImageError"
                />
              </div>
              <!-- 信息 -->
              <div class="artist-card-info">
                <div class="artist-card-tag">{{ entry.tag }}</div>
                <div class="artist-card-stats">
                  <span class="stat works" title="Danbooru 作品数">
                    <Hash :size="9" />
                    {{ fmtNum(entry.post_count) }}
                  </span>
                  <span class="stat unique" title="风格独特性评分">
                    <Star :size="9" />
                    {{ entry.uniqueness_score.toFixed(1) }}
                  </span>
                </div>
              </div>
            </div>
          </div>

          <!-- 滚动哨兵 -->
          <div ref="scrollSentinel" class="scroll-sentinel">
            <span v-if="hasMore && !loading" class="load-more-hint">滚动加载更多...</span>
          </div>
        </div>

        <!-- 底部 -->
        <div class="modal-footer">
          <div class="footer-info">
            已选择 <span class="text-purple-400 font-bold">{{ selectedCount }}</span> 个画师标签
          </div>
          <div class="footer-actions">
            <button class="btn-cancel" @click="cancelSelection">取消</button>
            <button class="btn-confirm" @click="confirmSelection">确认选择</button>
          </div>
        </div>
      </div>
    </div>
  </Teleport>
</template>

<style scoped>
/* 弹窗 */
.modal-backdrop {
  position: fixed;
  inset: 0;
  z-index: 100;
  display: flex;
  align-items: center;
  justify-content: center;
  background: rgba(0, 0, 0, 0.85);
  backdrop-filter: blur(6px);
}

.modal-container {
  width: 900px;
  max-width: 95vw;
  max-height: 85vh;
  display: flex;
  flex-direction: column;
  background: #1a1a2e;
  border: 1px solid rgba(168, 85, 247, 0.25);
  border-radius: 12px;
  box-shadow: var(--shadow-2xl);
  overflow: hidden;
}

/* 头部 */
.modal-header {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  padding: 18px 20px;
  border-bottom: 1px solid rgba(255, 255, 255, 0.06);
}
.modal-title {
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: 18px;
  font-weight: 700;
  color: #fff;
}
.text-purple-400 { color: #a855f7; }
.text-amber-500 { color: #f59e0b; }
.modal-subtitle {
  display: flex;
  align-items: center;
  gap: 4px;
  font-size: 11px;
  color: #6b7280;
  margin-top: 4px;
}
.modal-close {
  background: none;
  border: none;
  color: #6b7280;
  cursor: pointer;
  padding: 4px;
  border-radius: 4px;
  transition: all 0.15s;
}
.modal-close:hover {
  color: #fff;
  background: rgba(255, 255, 255, 0.08);
}

/* 搜索 */
.modal-search {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 10px 20px;
  border-bottom: 1px solid rgba(255, 255, 255, 0.05);
  background: rgba(0, 0, 0, 0.2);
}
.search-icon {
  color: #6b7280;
  flex-shrink: 0;
}
.search-input {
  flex: 1;
  background: transparent;
  border: none;
  color: #e5e7eb;
  font-size: 13px;
  outline: none;
}
.search-input::placeholder { color: #4b5563; }
.search-count {
  font-size: 11px;
  color: #4b5563;
  font-family: 'JetBrains Mono', monospace;
  white-space: nowrap;
}

/* 排序栏 */
.sort-bar {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 8px 20px;
  border-bottom: 1px solid rgba(255, 255, 255, 0.04);
  background: rgba(0, 0, 0, 0.15);
}
.sort-label {
  font-size: 11px;
  color: #6b7280;
  margin-right: 4px;
}
.sort-buttons {
  display: flex;
  gap: 4px;
}
.sort-btn {
  display: inline-flex;
  align-items: center;
  gap: 3px;
  padding: 3px 10px;
  border: 1px solid rgba(255, 255, 255, 0.08);
  border-radius: 4px;
  background: rgba(255, 255, 255, 0.03);
  color: #9ca3af;
  font-size: 10px;
  font-weight: 600;
  cursor: pointer;
  transition: all 0.15s;
  white-space: nowrap;
}
.sort-btn:hover {
  border-color: rgba(168, 85, 247, 0.30);
  color: #e5e7eb;
}
.sort-btn.active {
  border-color: rgba(168, 85, 247, 0.50);
  background: rgba(168, 85, 247, 0.12);
  color: #a855f7;
}
.sort-arrow {
  font-size: 8px;
}

/* 内容 */
.modal-body {
  flex: 1;
  overflow-y: auto;
  padding: 12px 20px;
  min-height: 250px;
  max-height: 55vh;
}

.modal-status {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 12px;
  padding: 60px 0;
  text-align: center;
  color: #6b7280;
  font-size: 13px;
}
.modal-status.error { color: #ef4444; }
.spinner {
  animation: spin 1s linear infinite;
  color: #a855f7;
}
@keyframes spin {
  to { transform: rotate(360deg); }
}

/* 卡片网格 */
.artist-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(140px, 1fr));
  gap: 8px;
}

.artist-empty {
  grid-column: 1 / -1;
  padding: 40px 0;
  text-align: center;
  font-size: 12px;
  color: #4b5563;
}

/* 卡片 */
.artist-card {
  display: flex;
  flex-direction: column;
  border: 1px solid rgba(255, 255, 255, 0.05);
  border-radius: 8px;
  overflow: hidden;
  cursor: pointer;
  transition: all 0.12s;
  background: rgba(255, 255, 255, 0.02);
  position: relative;
}
.artist-card:hover {
  border-color: rgba(168, 85, 247, 0.3);
  background: rgba(168, 85, 247, 0.04);
  transform: translateY(-1px);
}
.artist-card.selected {
  border-color: rgba(168, 85, 247, 0.5);
  background: rgba(168, 85, 247, 0.08);
}

.artist-card-check {
  position: absolute;
  top: 6px;
  right: 6px;
  width: 20px;
  height: 20px;
  border-radius: 4px;
  border: 2px solid rgba(255, 255, 255, 0.2);
  display: flex;
  align-items: center;
  justify-content: center;
  z-index: 1;
  background: rgba(0, 0, 0, 0.5);
}
.artist-card.selected .artist-card-check {
  border-color: #a855f7;
  background: #a855f7;
}
.check-mark {
  color: #fff;
  display: flex;
}

/* 预览图 */
.artist-card-image {
  width: 100%;
  aspect-ratio: 2 / 3;
  background: rgba(0, 0, 0, 0.4);
  overflow: hidden;
}
.artist-card-image img {
  width: 100%;
  height: 100%;
  object-fit: cover;
  display: block;
}

/* 信息 */
.artist-card-info {
  padding: 6px 8px;
  display: flex;
  flex-direction: column;
  gap: 3px;
}
.artist-card-tag {
  font-size: 11px;
  font-weight: 600;
  color: #e5e7eb;
  font-family: 'JetBrains Mono', 'Courier New', monospace;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.artist-card-stats {
  display: flex;
  align-items: center;
  gap: 8px;
}
.stat {
  display: inline-flex;
  align-items: center;
  gap: 2px;
  font-size: 9px;
  font-family: 'JetBrains Mono', monospace;
}
.stat.works { color: #60a5fa; }
.stat.unique { color: #fbbf24; }

/* 滚动哨兵 */
.scroll-sentinel {
  grid-column: 1 / -1;
  height: 40px;
  display: flex;
  align-items: center;
  justify-content: center;
}
.load-more-hint {
  font-size: 10px;
  color: #4b5563;
}

/* 底部 */
.modal-footer {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 14px 20px;
  border-top: 1px solid rgba(255, 255, 255, 0.06);
  background: rgba(0, 0, 0, 0.3);
}
.footer-info {
  font-size: 12px;
  color: #9ca3af;
}
.footer-actions {
  display: flex;
  gap: 8px;
}
.btn-cancel {
  padding: 7px 18px;
  border-radius: 6px;
  border: 1px solid rgba(255, 255, 255, 0.12);
  background: rgba(255, 255, 255, 0.05);
  color: #9ca3af;
  font-size: 12px;
  font-weight: 600;
  cursor: pointer;
  transition: all 0.15s;
}
.btn-cancel:hover {
  background: rgba(255, 255, 255, 0.1);
  color: #e5e7eb;
}
.btn-confirm {
  padding: 7px 18px;
  border-radius: 6px;
  border: none;
  background: #a855f7;
  color: #fff;
  font-size: 12px;
  font-weight: 700;
  cursor: pointer;
  transition: all 0.15s;
}
.btn-confirm:hover {
  background: #c084fc;
}
</style>
