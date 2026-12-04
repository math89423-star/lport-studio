<script setup lang="ts">
import { ref, computed, onMounted } from 'vue'
import axios from 'axios'
import { Search, X, Sparkles, Tag, Cpu, Info, Check, Puzzle } from '@/components/icons'
import { getModelFamilyLabel } from '@/features/assets/constants/modelFamilies'

interface LoraItem {
  filename: string
  display_name: string
  architecture_family: string | null
  semantic_role: string | null
  trigger_mode: string
  primary_trigger: string | null
  alternative_triggers: string[]
  concept_tags: string[]
  trigger_placement: string
  thumbnail_path: string | null
  is_enabled: boolean
}

interface SelectedLora {
  filename: string
  trigger_mode: string
  primary_trigger: string | null
  alternative_triggers: string[]
  concept_tags: string[]
  trigger_placement: string
  architecture_family: string | null
}

const props = defineProps<{
  modelValue: SelectedLora[]
  disabled?: boolean
}>()

const emit = defineEmits<{
  'update:modelValue': [value: SelectedLora[]]
}>()

const loraList = ref<LoraItem[]>([])
const loading = ref(false)
const error = ref('')
const searchQuery = ref('')
const modalOpen = ref(false)

// Draft selection inside modal (committed on confirm)
const draft = ref<SelectedLora[]>([])

const draftFilenames = computed(() => new Set(draft.value.map(l => l.filename)))

const filteredList = computed(() => {
  if (!searchQuery.value.trim()) return loraList.value
  const q = searchQuery.value.toLowerCase()
  return loraList.value.filter(l =>
    l.filename.toLowerCase().includes(q) ||
    l.display_name.toLowerCase().includes(q) ||
    (l.primary_trigger && l.primary_trigger.toLowerCase().includes(q)) ||
    l.concept_tags.some(t => t.toLowerCase().includes(q)) ||
    (l.semantic_role && l.semantic_role.toLowerCase().includes(q))
  )
})

const selectedCount = computed(() => props.modelValue.length)

const RoleLabel: Record<string, string> = {
  character: '角色', style: '风格', outfit: '服装', pose: '姿势',
  expression: '表情', hair: '发型', body: '体型', concept: '概念',
  object: '物体', background: '场景', lighting: '光影',
  detail: '细节', quality: '画质', effect: '特效', fix: '修复',
}

const TriggerModeLabel: Record<string, string> = {
  explicit: '有触发词', none: '无触发词', concept_only: '概念激活',
}

function isDraftSelected(filename: string): boolean {
  return draftFilenames.value.has(filename)
}

function toggleDraft(item: LoraItem) {
  const idx = draft.value.findIndex(l => l.filename === item.filename)
  if (idx >= 0) {
    draft.value.splice(idx, 1)
  } else {
    draft.value.push({
      filename: item.filename,
      trigger_mode: item.trigger_mode,
      primary_trigger: item.primary_trigger,
      alternative_triggers: item.alternative_triggers,
      concept_tags: item.concept_tags,
      trigger_placement: item.trigger_placement,
      architecture_family: item.architecture_family,
    })
  }
}

function openModal() {
  if (props.disabled) return
  // Init draft from current modelValue
  draft.value = props.modelValue.map(l => ({ ...l }))
  searchQuery.value = ''
  modalOpen.value = true
  if (loraList.value.length === 0) loadLoras()
}

function confirmSelection() {
  emit('update:modelValue', draft.value.map(l => ({ ...l })))
  modalOpen.value = false
}

function cancelSelection() {
  modalOpen.value = false
}

function removeLora(filename: string) {
  if (props.disabled) return
  emit('update:modelValue', props.modelValue.filter(l => l.filename !== filename))
}

async function loadLoras() {
  loading.value = true
  error.value = ''
  try {
    const res = await axios.get('/api/assets/metadata', {
      params: { asset_type: 'lora', is_enabled: 'true' }
    })
    if (res.data?.success) {
      const items: LoraItem[] = []
      for (const record of res.data.data) {
        const meta = record.metadata || {}
        items.push({
          filename: record.filename || meta.filename || '',
          display_name: meta.display_name || record.filename || '',
          architecture_family: meta.architecture_family || record.architecture_family || null,
          semantic_role: meta.semantic_role || null,
          trigger_mode: meta.trigger_mode || 'none',
          primary_trigger: meta.primary_trigger || null,
          alternative_triggers: meta.alternative_triggers || [],
          concept_tags: meta.concept_tags || [],
          trigger_placement: meta.trigger_placement || 'both',
          thumbnail_path: meta.thumbnail_path || null,
          is_enabled: record.is_enabled !== false,
        })
      }
      loraList.value = items
    } else {
      error.value = res.data?.error || '获取 LoRA 列表失败'
    }
  } catch (e: any) {
    error.value = e?.message || '网络请求失败'
  } finally {
    loading.value = false
  }
}

onMounted(loadLoras)
</script>

<template>
  <div class="lora-selector" :class="{ disabled }">
    <!-- 触发区域 -->
    <div class="trigger-area" @click="openModal">
      <div class="trigger-left">
        <component :is="Puzzle" :size="16" class="trigger-icon" />
        <span v-if="selectedCount === 0" class="trigger-placeholder">点击选择 LoRA…</span>
        <span v-else class="trigger-count">{{ selectedCount }} 个 LoRA 已选</span>
      </div>
      <span class="trigger-chevron">▸</span>
    </div>

    <!-- 已选标签 -->
    <div v-if="selectedCount > 0" class="chip-bar">
      <span
        v-for="lora in modelValue"
        :key="lora.filename"
        class="lora-chip"
        :title="`${lora.trigger_mode} | ${lora.trigger_placement}`"
      >
        <span class="chip-name">{{ lora.filename }}</span>
        <span v-if="lora.trigger_mode === 'explicit' && lora.primary_trigger" class="chip-trigger">
          {{ lora.primary_trigger }}
        </span>
        <button class="chip-remove" @click.stop="removeLora(lora.filename)" :disabled="disabled">×</button>
      </span>
    </div>
  </div>

  <!-- 弹窗 -->
  <Teleport to="body">
    <div v-if="modalOpen" class="modal-backdrop" @click.self="cancelSelection">
      <div class="modal-container">
        <!-- 头部 -->
        <div class="modal-header">
          <div>
            <h2 class="modal-title">
              <component :is="Puzzle" :size="20" class="text-emerald-400" />
              选择 LoRA
            </h2>
            <p class="modal-subtitle">勾选需要注入到 prompt 中的 LoRA，触发词与概念词自动带入</p>
          </div>
          <button class="modal-close" @click="cancelSelection">
            <component :is="X" :size="22" />
          </button>
        </div>

        <!-- 搜索栏 -->
        <div class="modal-search">
          <component :is="Search" :size="16" class="search-icon" />
          <input
            v-model="searchQuery"
            type="text"
            placeholder="搜索名称 / 触发词 / 概念标签…"
            class="search-input"
          />
          <span class="search-count">{{ draft.length }} / {{ filteredList.length }}</span>
        </div>

        <!-- 内容区 -->
        <div class="modal-body">
          <!-- 状态 -->
          <div v-if="loading" class="modal-status">加载中…</div>
          <div v-else-if="error" class="modal-status error">{{ error }}</div>

          <!-- 列表 -->
          <div v-else class="lora-grid">
            <div v-if="filteredList.length === 0" class="lora-empty">
              {{ loraList.length === 0 ? '暂无可用的 LoRA（请先在模型管理中添加 LoRA 元数据）' : '无匹配结果' }}
            </div>
            <div
              v-for="item in filteredList"
              :key="item.filename"
              class="lora-card"
              :class="{ selected: isDraftSelected(item.filename) }"
              @click="toggleDraft(item)"
            >
              <div class="lora-card-check">
                <div v-if="isDraftSelected(item.filename)" class="check-mark">
                  <component :is="Check" :size="14" />
                </div>
              </div>
              <div class="lora-card-body">
                <div class="lora-card-name">{{ item.display_name || item.filename }}</div>
                <div class="lora-card-file">{{ item.filename }}</div>
                <div class="lora-card-meta">
                  <span
                    v-if="item.architecture_family"
                    class="lora-badge arch"
                  >
                    <component :is="Cpu" :size="10" />
                    {{ getModelFamilyLabel(item.architecture_family) }}
                  </span>
                  <span
                    v-if="item.semantic_role"
                    class="lora-badge role"
                  >
                    <component :is="Tag" :size="10" />
                    {{ RoleLabel[item.semantic_role] || item.semantic_role }}
                  </span>
                  <span class="lora-badge mode" :class="item.trigger_mode">
                    {{ TriggerModeLabel[item.trigger_mode] || item.trigger_mode }}
                  </span>
                  <span v-if="item.trigger_mode === 'explicit' && item.primary_trigger" class="lora-trigger-val">
                    <component :is="Sparkles" :size="10" />
                    {{ item.primary_trigger }}
                  </span>
                </div>
                <div v-if="item.concept_tags.length > 0" class="lora-card-concepts">
                  <component :is="Info" :size="10" class="text-gray-500" />
                  <span>{{ item.concept_tags.slice(0, 5).join(' · ') }}</span>
                  <span v-if="item.concept_tags.length > 5">+{{ item.concept_tags.length - 5 }}</span>
                </div>
              </div>
              <div class="lora-card-placement">{{ item.trigger_placement === 'both' ? 'G+L' : item.trigger_placement }}</div>
            </div>
          </div>
        </div>

        <!-- 底部操作栏 -->
        <div class="modal-footer">
          <div class="footer-info">
            已选择 <span class="text-emerald-400 font-bold">{{ draft.length }}</span> 个 LoRA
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
.lora-selector {
  width: 100%;
}

.lora-selector.disabled {
  opacity: 0.55;
  pointer-events: none;
}

/* 触发区域 */
.trigger-area {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 7px 10px;
  border: 1px solid rgba(52, 211, 153, 0.25);
  border-radius: 6px;
  background: rgba(0, 0, 0, 0.35);
  cursor: pointer;
  transition: all 0.15s;
}
.trigger-area:hover {
  border-color: rgba(52, 211, 153, 0.5);
  background: rgba(52, 211, 153, 0.06);
}
.trigger-left {
  display: flex;
  align-items: center;
  gap: 8px;
  flex: 1;
  min-width: 0;
}
.trigger-icon {
  color: #34d399;
  flex-shrink: 0;
}
.trigger-placeholder {
  font-size: 11px;
  color: #4b5563;
}
.trigger-count {
  font-size: 11px;
  font-weight: 700;
  color: #34d399;
}
.trigger-chevron {
  font-size: 10px;
  color: #4b5563;
}

/* 已选标签 */
.chip-bar {
  display: flex;
  flex-wrap: wrap;
  gap: 4px;
  margin-top: 6px;
}

.lora-chip {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  padding: 2px 8px;
  background: rgba(52, 211, 153, 0.1);
  border: 1px solid rgba(52, 211, 153, 0.25);
  border-radius: 12px;
  font-size: 10px;
  max-width: 200px;
}
.chip-name {
  font-weight: 600;
  color: #e5e7eb;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.chip-trigger {
  color: #facc15;
  font-family: 'JetBrains Mono', monospace;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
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
}
.chip-remove:hover { color: #f87171; }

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
  width: 720px;
  max-width: 95vw;
  max-height: 85vh;
  display: flex;
  flex-direction: column;
  background: #1a1a2e;
  border: 1px solid rgba(52, 211, 153, 0.25);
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
.modal-subtitle {
  font-size: 12px;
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
  padding: 12px 20px;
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

/* 内容 */
.modal-body {
  flex: 1;
  overflow-y: auto;
  padding: 12px 20px;
  min-height: 200px;
  max-height: 50vh;
}

.modal-status {
  padding: 40px 0;
  text-align: center;
  color: #6b7280;
  font-size: 13px;
}
.modal-status.error { color: #ef4444; }

.lora-grid {
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.lora-empty {
  padding: 40px 0;
  text-align: center;
  font-size: 12px;
  color: #4b5563;
}

/* 卡片 */
.lora-card {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 10px 12px;
  border: 1px solid rgba(255, 255, 255, 0.05);
  border-radius: 8px;
  cursor: pointer;
  transition: all 0.12s;
  background: rgba(255, 255, 255, 0.02);
}
.lora-card:hover {
  border-color: rgba(52, 211, 153, 0.2);
  background: rgba(52, 211, 153, 0.04);
}
.lora-card.selected {
  border-color: rgba(52, 211, 153, 0.4);
  background: rgba(52, 211, 153, 0.08);
}

.lora-card-check {
  width: 22px;
  height: 22px;
  border-radius: 4px;
  border: 2px solid rgba(255, 255, 255, 0.15);
  display: flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
}
.lora-card.selected .lora-card-check {
  border-color: #34d399;
  background: #34d399;
}
.check-mark {
  color: #000;
  display: flex;
}

.lora-card-body {
  flex: 1;
  min-width: 0;
}

.lora-card-name {
  font-size: 13px;
  font-weight: 600;
  color: #e5e7eb;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.lora-card-file {
  font-size: 10px;
  color: #4b5563;
  font-family: 'JetBrains Mono', monospace;
  margin-top: 1px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.lora-card-meta {
  display: flex;
  align-items: center;
  gap: 6px;
  margin-top: 4px;
  flex-wrap: wrap;
}

.lora-badge {
  display: inline-flex;
  align-items: center;
  gap: 2px;
  padding: 1px 6px;
  border-radius: 3px;
  font-size: 9px;
  font-weight: 700;
  white-space: nowrap;
}
.lora-badge.arch { background: rgba(52, 211, 153, 0.15); color: #34d399; }
.lora-badge.role { background: rgba(168, 85, 247, 0.15); color: #a855f7; }
.lora-badge.mode.explicit { background: rgba(250, 204, 21, 0.15); color: #facc15; }
.lora-badge.mode.none { background: rgba(107, 114, 128, 0.12); color: #6b7280; }
.lora-badge.mode.concept_only { background: rgba(96, 165, 250, 0.15); color: #60a5fa; }

.lora-trigger-val {
  display: inline-flex;
  align-items: center;
  gap: 2px;
  font-size: 9px;
  color: #fbbf24;
  font-family: 'JetBrains Mono', monospace;
}

.lora-card-concepts {
  display: flex;
  align-items: center;
  gap: 4px;
  margin-top: 3px;
  font-size: 10px;
  color: #6b7280;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.lora-card-placement {
  font-size: 9px;
  color: #4b5563;
  font-family: 'JetBrains Mono', monospace;
  background: rgba(255, 255, 255, 0.04);
  padding: 2px 6px;
  border-radius: 3px;
  flex-shrink: 0;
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
  background: #34d399;
  color: #000;
  font-size: 12px;
  font-weight: 700;
  cursor: pointer;
  transition: all 0.15s;
}
.btn-confirm:hover {
  background: #6ee7b7;
}
</style>
