<script setup lang="ts">
import { computed } from 'vue'

interface Props {
  configA: Record<string, any> | null
  configB: Record<string, any> | null
  paramLabels?: Record<string, string>
  showQuickLoad?: boolean
  savedConfigs?: Array<{ name: string; params: Record<string, any>; createdAt: string }>
  showOnlyDiff?: boolean
}

const props = withDefaults(defineProps<Props>(), {
  paramLabels: () => ({}),
  showQuickLoad: false,
  savedConfigs: () => [],
  showOnlyDiff: true,
})

const emit = defineEmits<{
  close: []
  applyA: []
  applyB: []
  loadToB: [config: any]
  'update:configB': [value: Record<string, any>]
}>()

// 计算参数差异
function getParamDiff(key: string): boolean {
  if (!props.configA || !props.configB) return false
  return props.configA[key] !== props.configB[key]
}

// 获取所有参数的并集
const allParamKeys = computed(() => {
  if (!props.configA && !props.configB) return []
  const keysA = new Set(Object.keys(props.configA || {}))
  const keysB = new Set(Object.keys(props.configB || {}))
  return Array.from(new Set([...keysA, ...keysB]))
})

// 只显示有差异的参数
const displayParamKeys = computed(() => {
  if (!props.showOnlyDiff) return allParamKeys.value
  return allParamKeys.value.filter(key => getParamDiff(key))
})

// 获取参数标签
function getParamLabel(key: string): string {
  return props.paramLabels[key] || key
}

// 更新 B 方案参数
function updateConfigB(key: string, value: any) {
  if (!props.configB) return
  const updated = { ...props.configB, [key]: value }
  emit('update:configB', updated)
}

// 处理快速加载
function handleQuickLoad(event: Event) {
  const idx = parseInt((event.target as HTMLSelectElement).value)
  if (!isNaN(idx) && props.savedConfigs[idx]) {
    emit('loadToB', props.savedConfigs[idx])
  }
}

// 判断参数是否在 A 中存在
function existsInA(key: string): boolean {
  return props.configA ? key in props.configA : false
}

// 判断参数是否在 B 中存在
function existsInB(key: string): boolean {
  return props.configB ? key in props.configB : false
}

// 获取参数状态标签
function getParamStatus(key: string): 'added' | 'removed' | 'modified' | 'unchanged' {
  const inA = existsInA(key)
  const inB = existsInB(key)

  if (!inA && inB) return 'added'
  if (inA && !inB) return 'removed'
  if (getParamDiff(key)) return 'modified'
  return 'unchanged'
}
</script>

<template>
  <div class="compare-dialog">
    <h3 class="confirm-title">A/B 参数对比</h3>
    <p class="confirm-desc">
      对比两组参数配置，选择最适合的方案
      <span v-if="showOnlyDiff && displayParamKeys.length > 0" class="diff-count">
        （{{ displayParamKeys.length }} 个差异）
      </span>
      <span v-else-if="showOnlyDiff && displayParamKeys.length === 0" class="no-diff">
        （无差异）
      </span>
    </p>

    <div class="compare-container">
      <!-- A 方案 -->
      <div class="compare-column">
        <div class="compare-header">
          <h4>方案 A（当前）</h4>
          <button class="apply-btn" @click="emit('applyA')">应用 A</button>
        </div>
        <div v-if="configA && displayParamKeys.length > 0" class="compare-params">
          <div
            v-for="key in displayParamKeys"
            :key="key"
            class="compare-param-row"
            :class="{
              diff: getParamDiff(key),
              removed: getParamStatus(key) === 'removed',
              added: getParamStatus(key) === 'added'
            }"
          >
            <span class="compare-param-label">
              {{ getParamLabel(key) }}
              <span v-if="getParamStatus(key) === 'removed'" class="status-badge removed">已删除</span>
            </span>
            <span v-if="existsInA(key)" class="compare-param-value">{{ configA[key] }}</span>
            <span v-else class="compare-param-empty">—</span>
          </div>
        </div>
        <div v-else class="compare-empty">
          <span v-if="!configA">暂无配置</span>
          <span v-else>所有参数相同</span>
        </div>
      </div>

      <!-- B 方案 -->
      <div class="compare-column">
        <div class="compare-header">
          <h4>方案 B（可编辑）</h4>
          <button class="apply-btn" @click="emit('applyB')">应用 B</button>
        </div>

        <!-- 快速加载已保存配置到 B -->
        <div v-if="showQuickLoad && savedConfigs.length > 0" class="quick-load">
          <select @change="handleQuickLoad" class="quick-load-select">
            <option value="">从已保存配置加载...</option>
            <option v-for="(config, idx) in savedConfigs" :key="idx" :value="idx">
              {{ config.name }}
            </option>
          </select>
        </div>

        <div v-if="configB && displayParamKeys.length > 0" class="compare-params">
          <div
            v-for="key in displayParamKeys"
            :key="key"
            class="compare-param-row"
            :class="{
              diff: getParamDiff(key),
              removed: getParamStatus(key) === 'removed',
              added: getParamStatus(key) === 'added'
            }"
          >
            <span class="compare-param-label">
              {{ getParamLabel(key) }}
              <span v-if="getParamStatus(key) === 'added'" class="status-badge added">新增</span>
            </span>
            <input
              v-if="existsInB(key) && typeof configB[key] === 'number'"
              type="number"
              :value="configB[key]"
              @input="updateConfigB(key, parseFloat(($event.target as HTMLInputElement).value))"
              class="compare-param-input"
              step="0.1"
            />
            <input
              v-else-if="existsInB(key)"
              type="text"
              :value="configB[key]"
              @input="updateConfigB(key, ($event.target as HTMLInputElement).value)"
              class="compare-param-input"
            />
            <span v-else class="compare-param-empty">—</span>
          </div>
        </div>
        <div v-else class="compare-empty">
          <span v-if="!configB">暂无配置</span>
          <span v-else>所有参数相同</span>
        </div>
      </div>
    </div>

    <div class="confirm-actions">
      <button class="confirm-btn confirm-btn-secondary" @click="emit('close')">关闭</button>
    </div>
  </div>
</template>

<style scoped>
.compare-dialog {
  background: var(--color-bg-elevated);
  border: 1px solid var(--color-border-subtle);
  border-radius: 12px;
  padding: 24px;
  max-width: 900px;
  width: 90%;
  max-height: 80vh;
  overflow-y: auto;
  box-shadow: var(--shadow-xl);
}

.confirm-title {
  margin: 0 0 8px;
  font-size: 18px;
  font-weight: 600;
  color: var(--color-brand-primary);
}

.confirm-desc {
  margin: 0 0 20px;
  font-size: 14px;
  color: var(--color-text-tertiary);
  line-height: 1.6;
}

.diff-count {
  color: var(--color-status-warning);
  font-weight: 600;
}

.no-diff {
  color: var(--color-status-success);
  font-weight: 600;
}

.compare-container {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 20px;
  margin: 20px 0;
}

.compare-column {
  border: 1px solid var(--color-border-subtle);
  border-radius: 8px;
  padding: 16px;
  background: var(--color-bg-muted);
}

.compare-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 12px;
  padding-bottom: 12px;
  border-bottom: 2px solid var(--color-border-subtle);
}

.compare-header h4 {
  margin: 0;
  font-size: 15px;
  font-weight: 600;
  color: var(--color-text-primary);
}

.apply-btn {
  padding: 6px 14px;
  border: 1px solid var(--color-status-success-border);
  border-radius: 6px;
  background: var(--color-status-success-soft);
  color: var(--color-status-success);
  font-size: 12px;
  font-weight: 600;
  cursor: pointer;
  transition: all 0.2s;
}

.apply-btn:hover {
  background: var(--color-status-success-soft);
}

.quick-load {
  margin-bottom: 12px;
}

.quick-load-select {
  width: 100%;
  padding: 8px 10px;
  border: 1px solid var(--color-border-default);
  border-radius: 6px;
  background: var(--color-bg-panel-soft);
  font-size: 12px;
  color: var(--color-text-primary);
  cursor: pointer;
}

.compare-params {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.compare-param-row {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 8px 10px;
  background: var(--color-bg-panel-soft);
  border-radius: 6px;
  border: 1px solid var(--color-border-subtle);
  transition: all 0.2s;
}

.compare-param-row.diff {
  border-color: rgba(251, 191, 36, 0.4);
  background: rgba(251, 191, 36, 0.08);
}

.compare-param-row.added {
  border-color: var(--color-status-success-border);
  background: var(--color-status-success-soft);
}

.compare-param-row.removed {
  border-color: rgba(239, 68, 68, 0.4);
  background: rgba(239, 68, 68, 0.08);
  opacity: 0.7;
}

.compare-param-label {
  font-size: 12px;
  color: var(--color-text-tertiary);
  font-weight: 500;
  display: flex;
  align-items: center;
  gap: 6px;
}

.status-badge {
  font-size: 10px;
  padding: 2px 6px;
  border-radius: 3px;
  font-weight: 600;
}

.status-badge.added {
  background: var(--color-status-success-soft);
  color: var(--color-status-success);
}

.status-badge.removed {
  background: rgba(239, 68, 68, 0.2);
  color: var(--color-status-error);
}

.compare-param-value {
  font-size: 12px;
  color: var(--color-text-secondary);
  font-weight: 600;
  font-family: 'Courier New', monospace;
}

.compare-param-empty {
  font-size: 12px;
  color: var(--color-text-quaternary);
  font-style: italic;
}

.compare-param-input {
  width: 120px;
  padding: 4px 8px;
  border: 1px solid var(--color-border-default);
  border-radius: 4px;
  background: var(--color-bg-panel-soft);
  font-size: 12px;
  font-family: 'Courier New', monospace;
  color: var(--color-text-primary);
  text-align: right;
}

.compare-param-input:focus {
  outline: none;
  border-color: var(--color-primary-border);
  background: var(--color-bg-panel-soft);
}

.compare-empty {
  padding: 40px 20px;
  text-align: center;
  color: var(--color-text-quaternary);
  font-size: 13px;
  font-style: italic;
}

.confirm-actions {
  display: flex;
  justify-content: flex-end;
  gap: 8px;
  margin-top: 20px;
}

.confirm-btn {
  padding: 8px 16px;
  border-radius: 6px;
  font-size: 13px;
  font-weight: 600;
  cursor: pointer;
  transition: all 0.2s;
  border: 1px solid transparent;
}

.confirm-btn-secondary {
  background: var(--color-bg-muted);
  color: var(--color-text-secondary);
  border-color: var(--color-border-subtle);
}

.confirm-btn-secondary:hover {
  background: var(--color-bg-input-hover);
  color: var(--color-text-primary);
}
</style>
