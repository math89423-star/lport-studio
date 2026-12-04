<script setup lang="ts">
import { ref, computed } from 'vue'
import { Lightbulb, FileText, Pencil, Check, X, Sparkles } from 'lucide-vue-next'
import type { StructuredIntent, DimensionField } from '@/core/api/copilot'

interface Props {
  intent: StructuredIntent
  variants: StructuredIntent[]
  selectedVariantIndex: number
}

interface Emits {
  (e: 'select-variant', index: number): void
  (e: 'update-dimension', dimensionName: string, fieldUpdates: Record<string, any>): void
  (e: 'confirm'): void
}

const props = defineProps<Props>()
const emit = defineEmits<Emits>()

// 展开状态
const expandedCards = ref<Set<string>>(new Set())

// 显示模式：自然语言 or 提示词
const showAsPrompt = ref(false)

// 编辑模式
const isEditingOverview = ref(false)
const editedOverview = ref('')

// 七维配置
const dimensionConfigs = [
  { key: 'entity_count', label: '人物数量', icon: 'Users', color: '#667eea' },
  { key: 'character', label: '角色', icon: 'Clapperboard', color: '#f093fb' },
  { key: 'composition', label: '构图', icon: 'Ruler', color: '#4facfe' },
  { key: 'pose', label: '姿势', icon: 'Activity', color: '#43e97b' },
  { key: 'outfit', label: '服装', icon: 'Shirt', color: '#fa709a' },
  { key: 'scene', label: '场景', icon: 'Image', color: '#30cfd0' },
  { key: 'lighting', label: '光影', icon: 'Lightbulb', color: '#a8edea' },
  { key: 'style', label: '风格', icon: 'Palette', color: '#fed6e3' }
]

// 当前选中的意图
const currentIntent = computed(() => props.variants[props.selectedVariantIndex] || props.intent)

// 切换卡片展开状态
function toggleCard(key: string) {
  if (expandedCards.value.has(key)) {
    expandedCards.value.delete(key)
  } else {
    expandedCards.value.add(key)
  }
}

// 获取维度数据（类型安全）
function getDimension(key: string): DimensionField | undefined {
  return (currentIntent.value.dimensions as any)[key]
}

// 获取维度的摘要文本
function getDimensionSummary(key: string): string {
  const dimension = getDimension(key)
  if (!dimension) return '未填充'

  const values = dimension.values
  if (!values) return '未填充'

  // 提取关键字段
  const keys = Object.keys(values).slice(0, 3)
  const summary = keys.map(k => {
    const v = values[k]
    if (Array.isArray(v)) return v.join(', ')
    if (typeof v === 'object') return JSON.stringify(v)
    return String(v)
  }).join(' · ')

  return summary || '未填充'
}

// 获取 provenance 标签颜色
function getProvenanceColor(provenance: string): string {
  const colors: Record<string, string> = {
    'user_stated': '#43e97b',
    'user_edited': '#667eea',
    'llm_inferred': '#4facfe',
    'llm_default': '#888',
    'vlm_extracted': '#fa709a',
    'default_fallback': '#666',
    'missing': '#ff6b6b'
  }
  return colors[provenance] || '#888'
}

// 获取 provenance 标签文本
function getProvenanceLabel(provenance: string): string {
  const labels: Record<string, string> = {
    'user_stated': '用户明确',
    'user_edited': '用户修改',
    'llm_inferred': 'AI 推理',
    'llm_default': 'AI 默认',
    'vlm_extracted': '图片提取',
    'default_fallback': '系统默认',
    'missing': '缺失'
  }
  return labels[provenance] || provenance
}

// 生成自然语言描述（完整中文，无英文关键词）
function generateNaturalLanguage(): string {
  if (!currentIntent.value) return '暂无意图数据'

  const parts: string[] = []
  const intent = currentIntent.value as any

  // 概览
  if (intent.overview) {
    parts.push(intent.overview)
  }

  // 七维度 - 生成流畅的中文描述
  const dims = intent.dimensions as Record<string, any>
  if (dims) {
    // 主体
    if (dims.subject?.description) {
      parts.push(`画面主体是${dims.subject.description}`)
    }

    // 构图
    if (dims.composition?.description) {
      parts.push(`采用${dims.composition.description}的构图方式`)
    }

    // 风格
    if (dims.style?.description) {
      parts.push(`整体风格为${dims.style.description}`)
    }

    // 光影
    if (dims.lighting?.description) {
      parts.push(`光影效果呈现${dims.lighting.description}`)
    }

    // 色彩
    if (dims.color?.description) {
      parts.push(`色彩运用${dims.color.description}`)
    }

    // 细节
    if (dims.detail?.description) {
      parts.push(`细节刻画${dims.detail.description}`)
    }

    // 氛围
    if (dims.mood?.description) {
      parts.push(`营造出${dims.mood.description}的氛围`)
    }
  }

  return parts.join('，')
}

// 生成 SDXL 提示词（英文）
function generateSDXLPrompt(): string {
  if (!currentIntent.value) return ''

  const parts: string[] = []
  const dims = (currentIntent.value as any).dimensions as Record<string, any>

  if (dims) {
    // 主体
    if (dims.subject?.values) {
      const subject = dims.subject.values
      if (subject.main_subject) parts.push(subject.main_subject)
      if (subject.attributes) parts.push(...subject.attributes)
    }

    // 构图
    if (dims.composition?.values?.shot_type) {
      parts.push(dims.composition.values.shot_type)
    }

    // 风格
    if (dims.style?.values) {
      const style = dims.style.values
      if (style.art_style) parts.push(style.art_style)
      if (style.quality_tags) parts.push(...style.quality_tags)
    }

    // 光影
    if (dims.lighting?.values?.lighting_type) {
      parts.push(dims.lighting.values.lighting_type)
    }

    // 色彩
    if (dims.color?.values) {
      const color = dims.color.values
      if (color.palette) parts.push(color.palette)
      if (color.dominant_colors) parts.push(...color.dominant_colors)
    }

    // 细节
    if (dims.detail?.values?.detail_level) {
      parts.push(dims.detail.values.detail_level)
    }

    // 氛围
    if (dims.mood?.values?.mood_keywords) {
      parts.push(...dims.mood.values.mood_keywords)
    }
  }

  return parts.join(', ')
}

// 获取维度详细描述
function getDimensionDetail(key: string): string {
  const dimension = getDimension(key)
  if (!dimension) return '暂无数据'

  const parts: string[] = []

  // 描述
  if (dimension.description) {
    parts.push(dimension.description)
  }

  // 值
  if (dimension.values) {
    const values = dimension.values
    Object.entries(values).forEach(([k, v]) => {
      if (Array.isArray(v)) {
        parts.push(`${k}: ${v.join(', ')}`)
      } else if (typeof v === 'object') {
        parts.push(`${k}: ${JSON.stringify(v)}`)
      } else {
        parts.push(`${k}: ${v}`)
      }
    })
  }

  // 推理
  if (dimension.reasoning) {
    parts.push(`推理: ${dimension.reasoning}`)
  }

  return parts.join('\n')
}

// 编辑相关函数
function startEditOverview() {
  isEditingOverview.value = true
  editedOverview.value = (currentIntent.value as any)?.overview || ''
}

function saveEditOverview() {
  if (editedOverview.value.trim()) {
    // TODO: 调用后端 API 更新 overview
    // emit('update-overview', editedOverview.value)
    isEditingOverview.value = false
  }
}

function cancelEditOverview() {
  isEditingOverview.value = false
  editedOverview.value = ''
}
</script>

<template>
  <div class="intent-design-panel">
    <!-- 变体选择器 -->
    <div class="variant-selector">
      <div class="selector-header">
        <span class="selector-title"><Lightbulb :size="16" /> 叙事情境</span>
        <span class="selector-hint">选择一个你喜欢的氛围</span>
      </div>
      <div class="variant-chips">
        <button
          v-for="(variant, index) in variants"
          :key="variant.intent_id + '-' + index"
          :class="['variant-chip', { active: index === selectedVariantIndex }]"
          @click="emit('select-variant', index)"
        >
          <span class="chip-index">{{ index + 1 }}</span>
          <span class="chip-name">{{ variant.variant_name }}</span>
        </button>
      </div>
    </div>

    <!-- 概览区域 -->
    <div class="overview-section">
      <div class="overview-header">
        <span class="overview-title"><FileText :size="16" /> 创作概览</span>
        <div class="overview-actions">
          <button
            :class="['toggle-btn', { active: !showAsPrompt }]"
            @click="showAsPrompt = false"
          >
            自然语言
          </button>
          <button
            :class="['toggle-btn', { active: showAsPrompt }]"
            @click="showAsPrompt = true"
          >
            提示词
          </button>
          <button
            v-if="!isEditingOverview"
            class="edit-btn"
            @click="startEditOverview"
          >
            <Pencil :size="14" /> 编辑
          </button>
        </div>
      </div>

      <div class="overview-content">
        <!-- 编辑模式 -->
        <div v-if="isEditingOverview" class="edit-mode">
          <textarea
            v-model="editedOverview"
            class="edit-textarea"
            placeholder="输入你的创作概览..."
            rows="4"
          />
          <div class="edit-actions">
            <button class="save-btn" @click="saveEditOverview"><Check :size="14" /> 保存</button>
            <button class="cancel-btn" @click="cancelEditOverview"><X :size="14" /> 取消</button>
          </div>
        </div>

        <!-- 显示模式 -->
        <div v-else class="display-mode">
          <div v-if="!showAsPrompt" class="natural-language">
            {{ generateNaturalLanguage() }}
          </div>
          <div v-else class="prompt-text">
            {{ generateSDXLPrompt() }}
          </div>
        </div>
      </div>
    </div>

    <!-- 七维卡片 -->
    <div class="dimension-cards">
      <div
        v-for="config in dimensionConfigs"
        :key="config.key"
        :class="['dimension-card', { expanded: expandedCards.has(config.key) }]"
        :style="{ '--card-color': config.color }"
      >
        <!-- 卡片头部（摘要态） -->
        <div class="card-header" @click="toggleCard(config.key)">
          <div class="header-left">
            <span class="card-icon">{{ config.icon }}</span>
            <span class="card-label">{{ config.label }}</span>
          </div>
          <div class="header-right">
            <span class="card-summary">{{ getDimensionSummary(config.key) }}</span>
            <span class="expand-icon">{{ expandedCards.has(config.key) ? '▼' : '▶' }}</span>
          </div>
        </div>

        <!-- 卡片内容（展开态） -->
        <div v-if="expandedCards.has(config.key)" class="card-content">
          <div
            v-for="(value, fieldKey) in getDimension(config.key)?.values"
            :key="fieldKey"
            class="field-row"
          >
            <div class="field-label">
              <span class="label-text">{{ fieldKey }}</span>
              <span
                class="provenance-tag"
                :style="{ background: getProvenanceColor(getDimension(config.key)?.provenance?.[fieldKey] || 'missing') }"
              >
                {{ getProvenanceLabel(getDimension(config.key)?.provenance?.[fieldKey] || 'missing') }}
              </span>
            </div>
            <div class="field-value">
              <template v-if="Array.isArray(value)">
                <span v-for="(item, i) in value" :key="i" class="value-chip">{{ item }}</span>
              </template>
              <template v-else-if="typeof value === 'object'">
                <pre class="value-json">{{ JSON.stringify(value, null, 2) }}</pre>
              </template>
              <template v-else>
                <span class="value-text">{{ value }}</span>
              </template>
            </div>
          </div>

          <!-- 推理说明 -->
          <div v-if="getDimension(config.key)?.reasoning" class="reasoning-box">
            <div class="reasoning-label">🤔 AI 推理过程</div>
            <div class="reasoning-text">{{ getDimension(config.key)?.reasoning }}</div>
          </div>
        </div>
      </div>
    </div>

    <!-- 底部操作栏 -->
    <div class="action-bar">
      <button class="action-btn secondary">返回修改</button>
      <button class="action-btn primary" @click="emit('confirm')">
        <span class="btn-icon"><Sparkles :size="16" /></span>
        <span class="btn-text">确认生成</span>
      </button>
    </div>
  </div>
</template>

<style scoped>
.intent-design-panel {
  display: flex;
  flex-direction: column;
  gap: 20px;
  padding: 20px;
  height: 100%;
  overflow-y: auto;
}

.variant-selector {
  background: rgba(26, 26, 26, 0.8);
  border: 1px solid rgba(255, 255, 255, 0.1);
  border-radius: 12px;
  padding: 16px;
}

.selector-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 12px;
}

.selector-title {
  font-size: 16px;
  font-weight: 600;
  color: #fff;
}

.selector-hint {
  font-size: 12px;
  color: #888;
}

.variant-chips {
  display: flex;
  gap: 8px;
  flex-wrap: wrap;
}

.variant-chip {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 8px 16px;
  background: rgba(255, 255, 255, 0.05);
  border: 1px solid rgba(255, 255, 255, 0.1);
  border-radius: 8px;
  color: #ccc;
  font-size: 14px;
  cursor: pointer;
  transition: all 0.2s;
}

.variant-chip:hover {
  background: rgba(255, 255, 255, 0.1);
  border-color: var(--color-brand-primary-soft);
}

.variant-chip.active {
  background: var(--color-brand-primary-soft);
  border-color: var(--color-brand-primary);
  color: var(--color-brand-primary);
}

.chip-index {
  display: flex;
  align-items: center;
  justify-content: center;
  width: 20px;
  height: 20px;
  background: rgba(255, 255, 255, 0.1);
  border-radius: 50%;
  font-size: 12px;
  font-weight: 600;
}

.variant-chip.active .chip-index {
  background: var(--color-brand-primary);
  color: #000;
}

.chip-name {
  font-weight: 500;
}

.overview-section {
  background: rgba(26, 26, 26, 0.8);
  border: 1px solid rgba(255, 255, 255, 0.1);
  border-radius: 12px;
  padding: 16px;
}

.overview-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 12px;
}

.overview-title {
  font-size: 16px;
  font-weight: 600;
  color: #fff;
}

.overview-actions {
  display: flex;
  gap: 8px;
}

.toggle-btn {
  padding: 6px 12px;
  background: rgba(255, 255, 255, 0.05);
  border: 1px solid rgba(255, 255, 255, 0.1);
  border-radius: 6px;
  color: #888;
  font-size: 12px;
  cursor: pointer;
  transition: all 0.2s;
}

.toggle-btn:hover {
  background: rgba(255, 255, 255, 0.1);
  border-color: rgba(255, 255, 255, 0.2);
}

.toggle-btn.active {
  background: var(--color-brand-primary-soft);
  border-color: var(--color-brand-primary);
  color: var(--color-brand-primary);
}

.edit-btn {
  padding: 6px 12px;
  background: rgba(102, 126, 234, 0.15);
  border: 1px solid rgba(102, 126, 234, 0.3);
  border-radius: 6px;
  color: #667eea;
  font-size: 12px;
  cursor: pointer;
  transition: all 0.2s;
}

.edit-btn:hover {
  background: rgba(102, 126, 234, 0.25);
  border-color: rgba(102, 126, 234, 0.5);
}

.overview-content {
  min-height: 80px;
}

.edit-mode {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.edit-textarea {
  width: 100%;
  padding: 12px;
  background: rgba(0, 0, 0, 0.3);
  border: 1px solid rgba(255, 255, 255, 0.1);
  border-radius: 8px;
  color: #fff;
  font-size: 14px;
  line-height: 1.6;
  resize: vertical;
  font-family: inherit;
}

.edit-textarea:focus {
  outline: none;
  border-color: #667eea;
  box-shadow: 0 0 0 2px rgba(102, 126, 234, 0.2);
}

.edit-actions {
  display: flex;
  gap: 8px;
  justify-content: flex-end;
}

.save-btn,
.cancel-btn {
  padding: 6px 16px;
  border-radius: 6px;
  font-size: 13px;
  font-weight: 500;
  cursor: pointer;
  transition: all 0.2s;
}

.save-btn {
  background: rgba(67, 233, 123, 0.15);
  border: 1px solid rgba(67, 233, 123, 0.3);
  color: #43e97b;
}

.save-btn:hover {
  background: rgba(67, 233, 123, 0.25);
  border-color: rgba(67, 233, 123, 0.5);
}

.cancel-btn {
  background: rgba(255, 107, 107, 0.15);
  border: 1px solid rgba(255, 107, 107, 0.3);
  color: #ff6b6b;
}

.cancel-btn:hover {
  background: rgba(255, 107, 107, 0.25);
  border-color: rgba(255, 107, 107, 0.5);
}

.display-mode {
  padding: 12px;
  background: rgba(0, 0, 0, 0.2);
  border: 1px solid rgba(255, 255, 255, 0.05);
  border-radius: 8px;
}

.natural-language,
.prompt-text {
  font-size: 14px;
  line-height: 1.8;
  color: #ccc;
  white-space: pre-wrap;
}

.prompt-text {
  font-family: 'Courier New', monospace;
  color: var(--color-brand-primary);
}

.dimension-cards {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.dimension-card {
  background: rgba(26, 26, 26, 0.8);
  border: 1px solid rgba(255, 255, 255, 0.1);
  border-radius: 12px;
  overflow: hidden;
  transition: all 0.3s;
}

.dimension-card:hover {
  border-color: var(--card-color);
  box-shadow: 0 0 20px rgba(var(--card-color), 0.2);
}

.card-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 16px;
  cursor: pointer;
  user-select: none;
}

.header-left {
  display: flex;
  align-items: center;
  gap: 12px;
}

.card-icon {
  font-size: 24px;
}

.card-label {
  font-size: 16px;
  font-weight: 600;
  color: #fff;
}

.header-right {
  display: flex;
  align-items: center;
  gap: 12px;
}

.card-summary {
  font-size: 14px;
  color: #888;
  max-width: 300px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.expand-icon {
  font-size: 12px;
  color: #666;
  transition: transform 0.3s;
}

.dimension-card.expanded .expand-icon {
  transform: rotate(90deg);
}

.card-content {
  padding: 0 16px 16px;
  border-top: 1px solid rgba(255, 255, 255, 0.05);
}

.field-row {
  padding: 12px 0;
  border-bottom: 1px solid rgba(255, 255, 255, 0.05);
}

.field-row:last-child {
  border-bottom: none;
}

.field-label {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-bottom: 8px;
}

.label-text {
  font-size: 13px;
  font-weight: 500;
  color: #aaa;
}

.provenance-tag {
  padding: 2px 8px;
  border-radius: 4px;
  font-size: 11px;
  color: #fff;
  font-weight: 500;
}

.field-value {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
}

.value-chip {
  padding: 4px 10px;
  background: rgba(255, 255, 255, 0.05);
  border: 1px solid rgba(255, 255, 255, 0.1);
  border-radius: 6px;
  font-size: 13px;
  color: #ccc;
}

.value-text {
  font-size: 14px;
  color: #fff;
}

.value-json {
  font-size: 12px;
  color: #ccc;
  background: rgba(0, 0, 0, 0.3);
  padding: 8px;
  border-radius: 6px;
  overflow-x: auto;
}

.reasoning-box {
  margin-top: 12px;
  padding: 12px;
  background: rgba(102, 126, 234, 0.1);
  border: 1px solid rgba(102, 126, 234, 0.3);
  border-radius: 8px;
}

.reasoning-label {
  font-size: 12px;
  font-weight: 600;
  color: #667eea;
  margin-bottom: 6px;
}

.reasoning-text {
  font-size: 13px;
  color: #ccc;
  line-height: 1.6;
}

.action-bar {
  display: flex;
  gap: 12px;
  padding: 16px;
  background: rgba(26, 26, 26, 0.9);
  border-top: 1px solid rgba(255, 255, 255, 0.1);
  position: sticky;
  bottom: 0;
}

.action-btn {
  flex: 1;
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 8px;
  padding: 12px 24px;
  border-radius: 8px;
  font-size: 14px;
  font-weight: 600;
  cursor: pointer;
  transition: all 0.2s;
}

.action-btn.secondary {
  background: rgba(255, 255, 255, 0.05);
  border: 1px solid rgba(255, 255, 255, 0.2);
  color: #ccc;
}

.action-btn.secondary:hover {
  background: rgba(255, 255, 255, 0.1);
  border-color: rgba(255, 255, 255, 0.3);
}

.action-btn.primary {
  background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
  border: none;
  color: #fff;
}

.action-btn.primary:hover {
  transform: translateY(-2px);
  box-shadow: 0 8px 20px rgba(102, 126, 234, 0.4);
}

.btn-icon {
  font-size: 16px;
}

.btn-text {
  font-size: 14px;
}
</style>
