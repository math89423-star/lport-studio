<!-- features/creative/components/GenerationHistoryPanel.vue — 生图历史画廊侧边面板 -->
<script setup lang="ts">
import { ref, computed, onMounted, watch } from 'vue'
import { History, RefreshCw, Star, X, Search, ChevronLeft, ChevronRight, ImageIcon } from 'lucide-vue-next'
import { useNotify } from '@/composables/useNotify'

interface HistoryItem {
  id: string
  prompt: string
  image_url?: string
  thumbnail_url?: string
  checkpoint_name?: string
  template_name?: string
  status: string
  is_favorite: boolean
  created_at: string
  execution_time_ms?: number
  params?: Record<string, any>
}

interface Props {
  visible: boolean
}

const props = defineProps<Props>()

interface Emits {
  (e: 'close'): void
  (e: 'reuse', item: HistoryItem): void
}

const emit = defineEmits<Emits>()
const notify = useNotify()

const items = ref<HistoryItem[]>([])
const total = ref(0)
const page = ref(1)
const pageSize = 20
const loading = ref(false)
const search = ref('')
const favoritesOnly = ref(false)
const selectedId = ref<string | null>(null)

const totalPages = computed(() => Math.ceil(total.value / pageSize))

async function fetchHistory() {
  loading.value = true
  try {
    const params = new URLSearchParams({
      page: String(page.value),
      page_size: String(pageSize),
      sort: 'date',
      order: 'desc',
    })
    if (search.value) params.set('search', search.value)
    if (favoritesOnly.value) params.set('is_favorite', 'true')

    const res = await fetch(`/api/library/?${params}`)
    const data = await res.json()
    if (data.items) {
      items.value = data.items
      total.value = data.total
    }
  } catch (e) {
    notify.error('加载历史记录失败')
  } finally {
    loading.value = false
  }
}

function handleReuse(item: HistoryItem) {
  emit('reuse', item)
  emit('close')
  notify.success('已回填参数')
}

function toggleFavorite(item: HistoryItem) {
  fetch(`/api/library/${item.id}`, {
    method: 'PATCH',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ is_favorite: !item.is_favorite }),
  }).then(() => {
    item.is_favorite = !item.is_favorite
  }).catch(() => {})
}

function prevPage() { if (page.value > 1) { page.value--; fetchHistory() } }
function nextPage() { if (page.value < totalPages.value) { page.value++; fetchHistory() } }

function fmtDate(iso: string): string {
  if (!iso) return ''
  const d = new Date(iso)
  return `${d.getMonth()+1}/${d.getDate()} ${d.getHours().toString().padStart(2,'0')}:${d.getMinutes().toString().padStart(2,'0')}`
}

function truncate(str: string, n: number): string {
  if (!str) return ''
  return str.length > n ? str.slice(0, n) + '…' : str
}

onMounted(fetchHistory)
watch([search, favoritesOnly], () => { page.value = 1; fetchHistory() })
</script>

<template>
  <div v-if="visible" class="history-panel">
    <div class="panel-header">
      <div class="panel-title">
        <History :size="18" />
        <span>生图历史</span>
        <span class="count-badge">{{ total }}</span>
      </div>
      <button class="close-btn" @click="emit('close')" title="关闭">
        <X :size="16" />
      </button>
    </div>

    <!-- 搜索栏 -->
    <div class="search-bar">
      <div class="search-input-wrap">
        <Search :size="14" class="search-icon" />
        <input
          v-model="search"
          type="text"
          placeholder="搜索提示词…"
          class="search-input"
        />
      </div>
      <button
        :class="['fav-toggle', { active: favoritesOnly }]"
        @click="favoritesOnly = !favoritesOnly"
        title="仅收藏"
      >
        <Star :size="14" :fill="favoritesOnly ? 'currentColor' : 'none'" />
      </button>
    </div>

    <!-- 列表 -->
    <div class="items-scroll">
      <div v-if="loading" class="loading-state">
        <RefreshCw :size="20" class="spin" />
      </div>

      <div v-else-if="items.length === 0" class="empty-state">
        <ImageIcon :size="32" />
        <p>暂无生成记录</p>
        <p class="hint">完成一次生图后，记录将出现在这里</p>
      </div>

      <div v-else class="items-grid">
        <div
          v-for="item in items"
          :key="item.id"
          :class="['history-card', { selected: selectedId === item.id }]"
          @click="selectedId = selectedId === item.id ? null : item.id"
        >
          <!-- 缩略图 -->
          <div class="card-thumb">
            <img
              v-if="item.thumbnail_url || item.image_url"
              :src="item.thumbnail_url || item.image_url"
              :alt="truncate(item.prompt, 40)"
              loading="lazy"
            />
            <div v-else class="no-thumb">
              <ImageIcon :size="24" />
            </div>
            <button
              class="fav-star"
              :class="{ active: item.is_favorite }"
              @click.stop="toggleFavorite(item)"
              title="收藏"
            >
              <Star :size="14" :fill="item.is_favorite ? 'currentColor' : 'none'" />
            </button>
          </div>

          <!-- 信息 -->
          <div class="card-info">
            <p class="card-prompt">{{ truncate(item.prompt, 60) }}</p>
            <div class="card-meta">
              <span v-if="item.checkpoint_name" class="meta-tag">{{ item.checkpoint_name }}</span>
              <span class="meta-date">{{ fmtDate(item.created_at) }}</span>
            </div>
          </div>

          <!-- 展开操作 -->
          <div v-if="selectedId === item.id" class="card-actions">
            <button class="action-btn reuse-btn" @click="handleReuse(item)">
              <RefreshCw :size="14" />
              重用参数
            </button>
          </div>
        </div>
      </div>
    </div>

    <!-- 分页 -->
    <div v-if="totalPages > 1" class="pagination">
      <button :disabled="page <= 1" @click="prevPage">
        <ChevronLeft :size="14" />
      </button>
      <span class="page-num">{{ page }} / {{ totalPages }}</span>
      <button :disabled="page >= totalPages" @click="nextPage">
        <ChevronRight :size="14" />
      </button>
    </div>
  </div>
</template>

<style scoped>
.history-panel {
  position: fixed;
  right: 0;
  top: 0;
  bottom: 0;
  width: 380px;
  background: var(--color-bg-primary, #0f172a);
  border-left: 1px solid var(--color-border-subtle, #1e293b);
  display: flex;
  flex-direction: column;
  z-index: 50;
  box-shadow: -4px 0 24px rgba(0,0,0,0.3);
}

.panel-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 14px 16px;
  border-bottom: 1px solid var(--color-border-subtle);
}

.panel-title {
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: 15px;
  font-weight: 600;
  color: var(--color-text-primary);
}

.count-badge {
  font-size: 11px;
  padding: 1px 6px;
  border-radius: 10px;
  background: var(--color-brand-primary-soft);
  color: var(--color-brand-primary);
}

.close-btn {
  display: flex;
  align-items: center;
  justify-content: center;
  width: 28px;
  height: 28px;
  border: none;
  border-radius: 6px;
  background: transparent;
  color: var(--color-text-tertiary);
  cursor: pointer;
}
.close-btn:hover { background: var(--color-bg-hover); color: var(--color-text-primary); }

.search-bar {
  display: flex;
  gap: 8px;
  padding: 10px 12px;
  border-bottom: 1px solid var(--color-border-subtle);
}

.search-input-wrap {
  flex: 1;
  display: flex;
  align-items: center;
  gap: 6px;
  padding: 6px 10px;
  background: var(--color-bg-input);
  border: 1px solid var(--color-border-default);
  border-radius: 6px;
}

.search-icon { color: var(--color-text-tertiary); flex-shrink: 0; }

.search-input {
  flex: 1;
  border: none;
  background: transparent;
  color: var(--color-text-primary);
  font-size: 13px;
  outline: none;
}
.search-input::placeholder { color: var(--color-text-tertiary); }

.fav-toggle {
  display: flex;
  align-items: center;
  justify-content: center;
  width: 34px;
  border: 1px solid var(--color-border-default);
  border-radius: 6px;
  background: var(--color-bg-input);
  color: var(--color-text-tertiary);
  cursor: pointer;
}
.fav-toggle.active { color: #f59e0b; border-color: #f59e0b; background: rgba(245,158,11,0.1); }

.items-scroll {
  flex: 1;
  overflow-y: auto;
  padding: 10px;
}

.loading-state, .empty-state {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  padding: 40px 0;
  color: var(--color-text-tertiary);
  gap: 8px;
}
.empty-state p { margin: 0; font-size: 13px; }
.empty-state .hint { font-size: 11px; }

.items-grid {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.history-card {
  background: var(--color-bg-elevated);
  border: 1px solid var(--color-border-subtle);
  border-radius: 8px;
  overflow: hidden;
  cursor: pointer;
  transition: border-color 0.15s;
}
.history-card:hover { border-color: var(--color-brand-primary); }
.history-card.selected { border-color: var(--color-brand-primary); }

.card-thumb {
  position: relative;
  aspect-ratio: 16/10;
  background: var(--color-bg-secondary);
  overflow: hidden;
}
.card-thumb img { width: 100%; height: 100%; object-fit: cover; }
.no-thumb {
  display: flex; align-items: center; justify-content: center;
  height: 100%; color: var(--color-text-tertiary);
}

.fav-star {
  position: absolute;
  top: 6px;
  right: 6px;
  display: flex;
  align-items: center;
  justify-content: center;
  width: 26px; height: 26px;
  border: none; border-radius: 6px;
  background: rgba(0,0,0,0.5);
  color: rgba(255,255,255,0.5);
  cursor: pointer;
}
.fav-star.active { color: #f59e0b; }

.card-info { padding: 8px 10px; }
.card-prompt {
  margin: 0;
  font-size: 12px;
  color: var(--color-text-secondary);
  line-height: 1.4;
}
.card-meta {
  display: flex; gap: 8px; align-items: center;
  margin-top: 4px; font-size: 11px; color: var(--color-text-tertiary);
}
.meta-tag {
  padding: 1px 5px; border-radius: 4px;
  background: var(--color-brand-primary-soft);
  color: var(--color-brand-primary);
  font-size: 10px;
}

.card-actions {
  display: flex;
  padding: 0 10px 10px;
}
.action-btn {
  display: inline-flex; align-items: center; gap: 6px;
  padding: 5px 12px;
  border: 1px solid var(--color-brand-primary);
  border-radius: 5px;
  background: var(--color-brand-primary-soft);
  color: var(--color-brand-primary);
  font-size: 12px;
  cursor: pointer;
  transition: all 0.15s;
}
.action-btn:hover { background: var(--color-brand-primary); color: white; }

.pagination {
  display: flex; align-items: center; justify-content: center;
  gap: 12px; padding: 10px;
  border-top: 1px solid var(--color-border-subtle);
}
.pagination button {
  display: flex; align-items: center; justify-content: center;
  width: 28px; height: 28px;
  border: 1px solid var(--color-border-default);
  border-radius: 5px;
  background: var(--color-bg-input);
  color: var(--color-text-secondary);
  cursor: pointer;
}
.pagination button:disabled { opacity: 0.3; cursor: not-allowed; }
.page-num { font-size: 12px; color: var(--color-text-secondary); }

.spin { animation: spin 1s linear infinite; }
@keyframes spin { from { transform: rotate(0deg); } to { transform: rotate(360deg); } }
</style>
