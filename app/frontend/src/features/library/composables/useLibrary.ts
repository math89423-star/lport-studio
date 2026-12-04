// features/library/composables/useLibrary.ts
import { ref, computed } from 'vue'
import type { HistoryItem, LibraryFilters, TagInfo } from '../types'
import { get, post, del, patch } from '@/utils/request'

export function useLibrary() {
  const items = ref<HistoryItem[]>([])
  const filters = ref<LibraryFilters>({
    sortBy: 'date',
    sortOrder: 'desc'
  })
  const loading = ref(false)
  const error = ref<string | null>(null)
  const selectedItems = ref<Set<string>>(new Set())
  const pagination = ref({
    page: 1,
    pageSize: 10,
    total: 0
  })
  const stats = ref({
    total: 0,
    favorites: 0,
    totalTime: 0
  })
  const allTags = ref<TagInfo[]>([])

  // 获取历史记录
  const fetchItems = async () => {
    loading.value = true
    error.value = null

    try {
      const params = new URLSearchParams()
      params.append('page', pagination.value.page.toString())
      params.append('page_size', pagination.value.pageSize.toString())
      // 本页 = 生图素材库：只要生图产出，排除素材库归档行（投流/广告素材不在本页展示）
      params.append('scope', 'generate')

      if (filters.value.search) params.append('search', filters.value.search)
      if (filters.value.is_favorite !== undefined) params.append('is_favorite', filters.value.is_favorite.toString())
      if (filters.value.date_from) params.append('date_from', filters.value.date_from)
      if (filters.value.date_to) params.append('date_to', filters.value.date_to)
      if (filters.value.sortBy) params.append('sort_by', filters.value.sortBy)
      if (filters.value.sortOrder) params.append('sort_order', filters.value.sortOrder)
      if (filters.value.tags?.length) filters.value.tags.forEach(t => params.append('tags', t))
      if (filters.value.kind) params.append('kind', filters.value.kind)

      const data = await get<any>(`/api/library/?${params.toString()}`)
      items.value = data.items || []
      allTags.value = data.all_tags || []
      pagination.value.total = data.total || 0

      if (data.stats) {
        stats.value.total = data.stats.total || 0
        stats.value.favorites = data.stats.favorites || 0
        stats.value.totalTime = data.stats.totalTime || 0
      }
    } catch (err) {
      error.value = err instanceof Error ? err.message : 'Unknown error'
      console.error('Failed to fetch history:', err)
    } finally {
      loading.value = false
    }
  }

  const filteredItems = computed(() => items.value)

  // 防抖：filters 立即更新（UI 响应），fetchItems 延迟 300ms（防逐字 API）
  let _debounceTimer: ReturnType<typeof setTimeout> | null = null

  const updateFilters = async (newFilters: Partial<LibraryFilters>) => {
    filters.value = { ...filters.value, ...newFilters }
    pagination.value.page = 1
    if (_debounceTimer) clearTimeout(_debounceTimer)
    return new Promise<void>(resolve => {
      _debounceTimer = setTimeout(async () => {
        _debounceTimer = null
        await fetchItems()
        resolve()
      }, 300)
    })
  }

  const resetFilters = async () => {
    filters.value = { sortBy: 'date', sortOrder: 'desc' }
    pagination.value.page = 1
    await fetchItems()
  }

  const toggleSelection = (itemId: string) => {
    if (selectedItems.value.has(itemId)) { selectedItems.value.delete(itemId) }
    else { selectedItems.value.add(itemId) }
  }

  const toggleSelectAll = () => {
    if (selectedItems.value.size === filteredItems.value.length) { selectedItems.value.clear() }
    else { filteredItems.value.forEach(item => selectedItems.value.add(item.id)) }
  }

  const clearSelection = () => { selectedItems.value.clear() }

  const addTag = async (itemId: string, tag: string) => {
    try {
      const item = items.value.find(i => i.id === itemId)
      if (!item) return
      if (!item.tags.includes(tag)) {
        const newTags = [...item.tags, tag]
        await patch(`/api/library/${itemId}`, { tags: newTags })
        item.tags = newTags
      }
    } catch (err) {
      console.error('Failed to add tag:', err)
      throw err
    }
  }

  const removeTag = async (itemId: string, tag: string) => {
    try {
      const item = items.value.find(i => i.id === itemId)
      if (!item) return
      const newTags = item.tags.filter(t => t !== tag)
      await patch(`/api/library/${itemId}`, { tags: newTags })
      item.tags = newTags
    } catch (err) {
      console.error('Failed to remove tag:', err)
      throw err
    }
  }

  const toggleFavorite = async (itemId: string) => {
    try {
      const item = items.value.find(i => i.id === itemId)
      if (!item) return
      const newFavoriteState = !item.is_favorite
      await patch(`/api/library/${itemId}`, { is_favorite: newFavoriteState })
      item.is_favorite = newFavoriteState
    } catch (err) {
      console.error('Failed to toggle favorite:', err)
      throw err
    }
  }

  const deleteItem = async (itemId: string) => {
    try {
      await del(`/api/library/${itemId}`)
      items.value = items.value.filter(i => i.id !== itemId)
      selectedItems.value.delete(itemId)
    } catch (err) {
      console.error('Failed to delete item:', err)
      throw err
    }
  }

  const batchDelete = async (itemIds: string[]) => {
    try { await Promise.all(itemIds.map(id => deleteItem(id))) }
    catch (err) { console.error('Failed to batch delete:', err); throw err }
  }

  const restoreItem = async (itemId: string) => {
    try {
      const result = await post<any>(`/api/library/${itemId}/restore`)
      return result.data
    } catch (err) {
      console.error('Failed to restore item:', err)
      throw err
    }
  }

  const tagItem = async (itemId: string, tags: string[]) => {
    try {
      await patch(`/api/library/${itemId}`, { tags })
      const item = items.value.find(i => i.id === itemId)
      if (item) item.tags = tags
    } catch (err) {
      console.error('Failed to tag item:', err)
      throw err
    }
  }

  const batchTag = async (itemIds: string[], tags: string[]) => {
    try { await Promise.all(itemIds.map(id => tagItem(id, tags))) }
    catch (err) { console.error('Failed to batch tag:', err); throw err }
  }

  // 批量导出 — blob 下载，保持原生 fetch
  const batchExport = async (itemIds: string[]) => {
    try {
      const response = await fetch('/api/library/batch-export', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ ids: itemIds })
      })
      if (!response.ok) throw new Error('Failed to export items')
      const blob = await response.blob()
      const url = window.URL.createObjectURL(blob)
      const a = document.createElement('a')
      a.href = url
      a.download = `L-Port_Export_${new Date().toISOString().slice(0, 10)}.zip`
      document.body.appendChild(a)
      a.click()
      window.URL.revokeObjectURL(url)
      document.body.removeChild(a)
    } catch (err) {
      console.error('Failed to export items:', err)
      throw err
    }
  }

  const selectItem = (itemId: string) => { toggleSelection(itemId) }

  const changePage = async (page: number) => {
    pagination.value.page = page
    await fetchItems()
  }

  return {
    items, filters, loading, error, selectedItems, filteredItems,
    pagination, stats, allTags,
    fetchItems, updateFilters, resetFilters,
    toggleSelection, toggleSelectAll, clearSelection,
    addTag, removeTag, toggleFavorite,
    deleteItem, batchDelete, restoreItem,
    tagItem, batchTag, batchExport,
    selectItem, changePage
  }
}
