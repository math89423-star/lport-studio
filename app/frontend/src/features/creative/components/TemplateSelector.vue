<!-- frontend/src/features/creative/components/TemplateSelector.vue -->
<script setup lang="ts">
import { ref, computed, onMounted, watch } from 'vue'
import { resolveIcon } from '@/composables/useIcon'
import { Palette, X, Loader, AlertTriangle, Inbox, ArrowRight } from 'lucide-vue-next'
import {
  ENGINE_SCOPE_OPTIONS, MEDIA_TYPE_OPTIONS, TASK_TYPE_OPTIONS,
  type EngineScope, type MediaType, type TaskType, type GroupStats
} from '@/features/templates/types'

interface Template {
  id: string
  name: string
  description: string
  icon: string
  category: string
  thumbnail?: string
  engineScope?: EngineScope
  mediaType?: MediaType
  taskType?: TaskType
}

const emit = defineEmits<{
  select: [templateId: string]
  close: []
}>()

const templates = ref<Template[]>([])
const groupStats = ref<GroupStats>({})
const loading = ref(false)
const error = ref<string | null>(null)
const searchQuery = ref('')

const selectedEngine = ref<EngineScope>('local')
const selectedMedia = ref<MediaType>('image')
const selectedTask = ref<TaskType | undefined>(undefined)

watch(selectedMedia, () => { selectedTask.value = undefined })

async function fetchTemplates() {
  loading.value = true
  error.value = null
  try {
    const response = await fetch('/api/templates/?view=marketplace')
    if (!response.ok) throw new Error('Failed to fetch templates')
    const data = await response.json()
    templates.value = data.templates || []
    groupStats.value = data.groupStats || {}
  } catch (err) {
    error.value = err instanceof Error ? err.message : 'Unknown error'
  } finally {
    loading.value = false
  }
}

const currentTaskTypeOptions = computed(() => TASK_TYPE_OPTIONS[selectedMedia.value] || [])

const filteredTemplates = computed(() => {
  let result = templates.value

  result = result.filter(t => (t.engineScope || 'local') === selectedEngine.value)
  result = result.filter(t => (t.mediaType || 'image') === selectedMedia.value)
  if (selectedTask.value) {
    result = result.filter(t => t.taskType === selectedTask.value)
  }

  if (searchQuery.value) {
    const q = searchQuery.value.toLowerCase()
    result = result.filter(t =>
      t.name.toLowerCase().includes(q) ||
      t.description?.toLowerCase().includes(q)
    )
  }
  return result
})

function getEngineScopeCount(es: EngineScope): number {
  const d = groupStats.value[es]
  if (!d) return 0
  let c = 0
  for (const mt of Object.values(d)) for (const v of Object.values(mt)) c += v
  return c
}

function getMediaTypeCount(mt: MediaType): number {
  const d = groupStats.value[selectedEngine.value]?.[mt]
  if (!d) return 0
  return Object.values(d).reduce((s, v) => s + v, 0)
}

function getTaskTypeCount(tt: TaskType): number {
  return groupStats.value[selectedEngine.value]?.[selectedMedia.value]?.[tt] || 0
}

function getAllTaskTypeCount(): number {
  const d = groupStats.value[selectedEngine.value]?.[selectedMedia.value]
  if (!d) return 0
  return Object.values(d).reduce((s, v) => s + v, 0)
}

function selectTemplate(templateId: string) {
  emit('select', templateId)
  emit('close')
}

onMounted(() => { fetchTemplates() })
</script>

<template>
  <div class="template-selector-overlay" @click.self="emit('close')">
    <div class="template-selector-modal">
      <!-- 头部 -->
      <div class="modal-header">
        <h2 class="modal-title">
          <span class="title-icon"><component :is="Palette" :size="22" /></span>
          选择模板
        </h2>
        <button @click="emit('close')" class="close-btn"><component :is="X" :size="20" /></button>
      </div>

      <!-- 三级 Tab + 搜索 -->
      <div class="modal-filters">
        <!-- Level 1: 引擎 -->
        <div class="tab-row">
          <button
            v-for="opt in ENGINE_SCOPE_OPTIONS"
            :key="opt.value"
            @click="selectedEngine = opt.value"
            :class="['tab-btn', selectedEngine === opt.value && 'tab-active']"
          >
            <component :is="resolveIcon(opt.icon)" :size="14" class="tab-icon" /> {{ opt.label }}
            <span class="tab-count">{{ getEngineScopeCount(opt.value) }}</span>
          </button>
          <div class="tab-spacer"></div>
          <input v-model="searchQuery" type="text" placeholder="搜索..." class="search-input" />
        </div>

        <!-- Level 2: 媒体 -->
        <div class="tab-row">
          <button
            v-for="opt in MEDIA_TYPE_OPTIONS"
            :key="opt.value"
            @click="selectedMedia = opt.value"
            :class="['tab-btn tab-sm', selectedMedia === opt.value && 'tab-active']"
          >
            <component :is="resolveIcon(opt.icon)" :size="14" class="tab-icon" /> {{ opt.label }}
            <span class="tab-count">{{ getMediaTypeCount(opt.value) }}</span>
          </button>
        </div>

        <!-- Level 3: 任务类型 -->
        <div class="tab-row">
          <button
            @click="selectedTask = undefined"
            :class="['pill-btn', !selectedTask && 'pill-active']"
          >
            全部 <span class="tab-count">{{ getAllTaskTypeCount() }}</span>
          </button>
          <button
            v-for="opt in currentTaskTypeOptions"
            :key="opt.value"
            @click="selectedTask = opt.value"
            :class="['pill-btn', selectedTask === opt.value && 'pill-active']"
          >
            {{ opt.label }} <span class="tab-count">{{ getTaskTypeCount(opt.value) }}</span>
          </button>
        </div>
      </div>

      <!-- 模板列表 -->
      <div class="modal-content">
        <div v-if="loading" class="loading-state">
          <div class="spinner"><Loader :size="32" class="spinner-icon" /></div>
          <p>加载模板中...</p>
        </div>

        <div v-else-if="error" class="error-state">
          <span class="error-icon"><component :is="AlertTriangle" :size="48" /></span>
          <p>{{ error }}</p>
          <button @click="fetchTemplates" class="retry-btn">重试</button>
        </div>

        <div v-else-if="filteredTemplates.length === 0" class="empty-state">
          <span class="empty-icon"><component :is="Inbox" :size="48" /></span>
          <p>没有找到匹配的模板</p>
        </div>

        <div v-else class="template-grid">
          <div
            v-for="template in filteredTemplates"
            :key="template.id"
            class="template-card"
            @click="selectTemplate(template.id)"
          >
            <div class="card-thumbnail">
              <img v-if="template.thumbnail" :src="template.thumbnail" :alt="template.name" class="thumbnail-img" />
              <div v-else class="thumbnail-placeholder">
                <span class="placeholder-icon"><component :is="resolveIcon(template.icon || 'Palette')" :size="20" /></span>
              </div>
            </div>
            <div class="card-content">
              <h3 class="card-title">
                <span class="card-icon"><component :is="resolveIcon(template.icon || 'Palette')" :size="16" /></span>
                {{ template.name }}
              </h3>
              <p class="card-description">{{ template.description }}</p>
            </div>
          </div>
        </div>
      </div>

      <div class="modal-footer">
        <button @click="$router.push('/templates')" class="browse-all-btn">
          浏览全部模板 <component :is="ArrowRight" :size="16" class="inline-icon" />
        </button>
      </div>
    </div>
  </div>
</template>

<style scoped>
/* 颜色语义化：全部使用 CSS 变量，自动适配 Dark + Light 双主题 */
.template-selector-overlay {
  position: fixed; top: 0; left: 0; right: 0; bottom: 0;
  background: var(--color-bg-overlay); backdrop-filter: blur(4px);
  display: flex; align-items: center; justify-content: center;
  z-index: 1000; animation: fadeIn 0.2s ease;
}
@keyframes fadeIn { from { opacity: 0; } to { opacity: 1; } }

.template-selector-modal {
  background: linear-gradient(135deg, var(--color-bg-tertiary) 0%, var(--color-bg-primary) 100%);
  border: 1px solid var(--color-primary-border); border-radius: 12px;
  width: 90%; max-width: 1000px; max-height: 80vh;
  display: flex; flex-direction: column;
  box-shadow: var(--shadow-glow-primary);
  animation: slideUp 0.3s ease;
}
@keyframes slideUp { from { opacity: 0; transform: translateY(20px); } to { opacity: 1; transform: translateY(0); } }

.modal-header {
  display: flex; align-items: center; justify-content: space-between;
  padding: 16px 24px;
  border-bottom: 1px solid color-mix(in srgb, var(--color-primary-400) 20%, transparent);
}
.modal-title { display: flex; align-items: center; gap: 10px; font-size: 20px; font-weight: bold; color: var(--color-primary-400); margin: 0; }
.title-icon { display: flex; }
.close-btn { background: transparent; border: none; color: var(--color-text-quaternary); cursor: pointer; padding: 4px 8px; transition: all 0.2s; }
.close-btn:hover { color: var(--color-primary-400); }
.inline-icon { vertical-align: middle; display: inline; }

.modal-filters {
  padding: 12px 24px;
  border-bottom: 1px solid var(--color-primary-soft);
  display: flex; flex-direction: column; gap: 8px;
}

.tab-row { display: flex; align-items: center; gap: 6px; flex-wrap: wrap; }
.tab-spacer { flex: 1; }

.tab-btn {
  padding: 6px 14px; border-radius: 6px; font-size: 13px; font-weight: 500;
  background: var(--color-bg-muted); border: 1px solid var(--color-border-primary);
  color: var(--color-text-tertiary); cursor: pointer; transition: all 0.2s;
}
.tab-btn:hover { background: var(--color-primary-soft); color: var(--color-text-secondary); }
.tab-btn.tab-active { background: color-mix(in srgb, var(--color-primary-400) 15%, transparent); border-color: var(--color-primary-400); color: var(--color-primary-400); }
.tab-btn.tab-sm { padding: 4px 12px; font-size: 12px; }

.pill-btn {
  padding: 3px 10px; border-radius: 20px; font-size: 11px;
  background: var(--color-bg-muted); border: 1px solid var(--color-border-secondary);
  color: var(--color-text-quaternary); cursor: pointer; transition: all 0.2s;
}
.pill-btn:hover { background: var(--color-primary-soft); color: var(--color-text-secondary); }
.pill-btn.pill-active { background: color-mix(in srgb, var(--color-primary-400) 12%, transparent); border-color: var(--color-primary-border); color: var(--color-primary-400); }

.tab-count { font-size: 10px; opacity: 0.6; margin-left: 2px; }

.search-input {
  background: var(--color-bg-glass); border: 1px solid var(--color-primary-border);
  border-radius: 6px; padding: 6px 12px; color: var(--color-text-primary); font-size: 13px;
  width: 180px; transition: all 0.2s;
}
.search-input:focus { outline: none; border-color: var(--color-primary-400); }

.modal-content { flex: 1; overflow-y: auto; padding: 20px 24px; }

.loading-state, .error-state, .empty-state {
  display: flex; flex-direction: column; align-items: center; justify-content: center;
  padding: 50px 20px; color: var(--color-text-quaternary);
}
.spinner { color: var(--color-primary-400); }
.spinner-icon { animation: spin 2s linear infinite; }
@keyframes spin { from { transform: rotate(0deg); } to { transform: rotate(360deg); } }
.error-icon, .empty-icon { color: var(--color-text-quaternary); margin-bottom: 12px; display: flex; justify-content: center; }
.retry-btn {
  margin-top: 12px; padding: 6px 20px;
  background: var(--color-primary-soft); border: 1px solid var(--color-primary-border);
  border-radius: 6px; color: var(--color-primary-400); cursor: pointer; transition: all 0.2s;
}
.retry-btn:hover { background: color-mix(in srgb, var(--color-primary-400) 20%, transparent); }

.template-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(220px, 1fr)); gap: 14px; }

/* 🎯 核心修复：模板卡片双主题 */
.template-card {
  background: var(--color-bg-glass); border: 1px solid var(--color-primary-border);
  border-radius: 8px; overflow: hidden; cursor: pointer; transition: all 0.3s;
}
.template-card:hover { border-color: var(--color-primary-400); transform: translateY(-3px); box-shadow: var(--shadow-glow-primary); }

.card-thumbnail { aspect-ratio: 16 / 9; background: var(--color-bg-primary); overflow: hidden; }
.thumbnail-img { width: 100%; height: 100%; object-fit: cover; }
.thumbnail-placeholder { width: 100%; height: 100%; display: flex; align-items: center; justify-content: center; background: linear-gradient(135deg, var(--color-bg-tertiary) 0%, var(--color-bg-primary) 100%); }
.placeholder-icon { display: flex; }

.card-content { padding: 12px; }
.card-title { display: flex; align-items: center; gap: 6px; font-size: 14px; font-weight: bold; color: var(--color-text-primary); margin: 0 0 6px 0; }
.card-icon { font-size: 16px; }
.card-description { font-size: 12px; color: var(--color-text-quaternary); margin: 0; line-height: 1.4; display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical; overflow: hidden; }

.modal-footer { padding: 12px 24px; border-top: 1px solid color-mix(in srgb, var(--color-primary-400) 20%, transparent); display: flex; justify-content: center; }
.browse-all-btn {
  padding: 8px 20px; background: transparent; border: 1px solid var(--color-primary-border);
  border-radius: 6px; color: var(--color-primary-400); font-size: 13px; cursor: pointer; transition: all 0.2s;
}
.browse-all-btn:hover { background: var(--color-primary-soft); border-color: var(--color-primary-400); }
</style>
