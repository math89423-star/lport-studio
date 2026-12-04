<!-- frontend/src/features/scanner/components/ParamConfigPanel.vue -->

<script setup lang="ts">
import { reactive, computed } from 'vue'
import { Settings, Eye, EyeOff, Sparkles, ChevronRight, ChevronDown, Lock, Unlock, Plus } from '@/components/icons'

// Props
interface Props {
  sortedExposedParams: Array<any>
  exposedParams: Array<any>
  hiddenParams: Array<any>
  groupedParams: Array<{ nodeId: string; nodeName: string; params: any[] }>
  highlightedNodeId: string | null
}

const props = defineProps<Props>()

// Emits
const emit = defineEmits<{
  showAllHiddenParams: []
  aiSuggestNames: []
  handleParamClick: [param: any]
  hideParam: [index: number]
  showHiddenParam: [param: any]
  addParam: []
  toggleLock: [param: any]
}>()

// 折叠状态：key = nodeId, value = 是否折叠
const collapsedGroups = reactive<Record<string, boolean>>({})

function isCollapsed(nodeId: string) {
  return !!collapsedGroups[nodeId]
}

function toggleCollapse(nodeId: string) {
  collapsedGroups[nodeId] = !collapsedGroups[nodeId]
}

function collapseAll() {
  props.groupedParams.forEach(g => { collapsedGroups[g.nodeId] = true })
}

function expandAll() {
  props.groupedParams.forEach(g => { collapsedGroups[g.nodeId] = false })
}

const allCollapsed = computed(() =>
  props.groupedParams.length > 0 && props.groupedParams.every(g => collapsedGroups[g.nodeId])
)

// 方法
function onShowAllHiddenParams() {
  emit('showAllHiddenParams')
}

function onAiSuggestNames() {
  emit('aiSuggestNames')
}

function onParamClick(param: any) {
  emit('handleParamClick', param)
}

function onHideParam(param: any) {
  const index = props.sortedExposedParams.findIndex(p => p.key === param.key)
  if (index === -1) return
  emit('hideParam', index)
}

function onShowHiddenParam(param: any) {
  emit('showHiddenParam', param)
}

function onAddParam() {
  emit('addParam')
}

function onToggleLock(param: any) {
  emit('toggleLock', param)
}
</script>

<template>
  <div class="params-section">
    <div class="section-header">
      <h4><Settings :size="14" class="section-title-icon" /> 暴露参数 ({{ sortedExposedParams.length }}/{{ exposedParams.length }})</h4>
      <div class="header-actions">
        <button
          class="collapse-all-btn"
          @click="allCollapsed ? expandAll() : collapseAll()"
          :title="allCollapsed ? '展开所有节点' : '折叠所有节点'"
        >
          <ChevronDown v-if="allCollapsed" :size="12" class="btn-icon" />
          <ChevronRight v-else :size="12" class="btn-icon" />
          {{ allCollapsed ? '展开全部' : '折叠全部' }}
        </button>
        <button
          class="show-hidden-btn"
          @click="onShowAllHiddenParams"
          :disabled="hiddenParams.length === 0"
          :title="hiddenParams.length > 0 ? `显示 ${hiddenParams.length} 个隐藏参数` : '没有隐藏的参数'"
        >
          <Eye :size="12" class="btn-icon" /> 显示隐藏 {{ hiddenParams.length > 0 ? `(${hiddenParams.length})` : '' }}
        </button>
        <button class="ai-suggest-btn" @click="onAiSuggestNames">
          <Sparkles :size="12" class="btn-icon" /> AI 命名
        </button>
      </div>
    </div>

    <div class="params-list">
      <!-- 按节点分组显示参数 -->
      <div
        v-for="group in groupedParams"
        :key="group.nodeId"
        class="param-group"
      >
        <!-- 节点分组头部（可点击折叠） -->
        <div
          class="param-group-header"
          :class="{ collapsed: isCollapsed(group.nodeId) }"
          @click="toggleCollapse(group.nodeId)"
        >
          <div class="group-title">
            <ChevronRight :size="12" class="collapse-arrow" :class="{ rotated: !isCollapsed(group.nodeId) }" />
            <span class="group-node-id">节点 #{{ group.nodeId }}</span>
            <span class="group-node-name">{{ group.nodeName }}</span>
          </div>
          <span class="group-count">{{ group.params.filter(p => !p.isHidden).length }}/{{ group.params.length }}</span>
        </div>

        <!-- 参数列表（折叠时隐藏） -->
        <template v-if="!isCollapsed(group.nodeId)">
          <div
            v-for="(param, index) in group.params"
            :key="param.key || index"
            :class="['param-item', {
              'highlighted': highlightedNodeId === param.inject?.[0]?.node_id,
              'locked': param.locked,
              'hidden-param': param.isHidden
            }]"
            :data-node-id="param.inject?.[0]?.node_id"
            @click="onParamClick(param)"
          >
          <!-- 隐藏参数的折叠显示 -->
          <div v-if="param.isHidden" class="hidden-param-collapsed">
            <div class="collapsed-header">
              <span class="hidden-badge"><Lock :size="10" class="badge-icon" /> 已隐藏</span>
              <span class="param-label">{{ param.label || param.key }}</span>
              <button class="show-btn-inline" @click.stop="onShowHiddenParam(param)">
                <Eye :size="12" class="btn-icon" /> 显示
              </button>
            </div>
          </div>

          <!-- 正常参数的完整显示 -->
          <template v-else>
          <div class="param-header">
            <span v-if="param.locked" class="param-locked-badge" title="已锁定默认值：下游参数单不显示此字段，但会使用此处的默认值"><Lock :size="10" class="badge-icon" /> 已锁定</span>
            <span class="param-type">{{ param.type }}</span>
          </div>

          <div class="param-field">
            <label>参数标识 (key)</label>
            <input type="text" :value="param.key" disabled class="field-disabled" />
          </div>

          <div class="param-field">
            <label>显示名称</label>
            <input
              type="text"
              v-model="param.label"
              placeholder="例如：主提示词、采样步数"
              class="field-input"
            />
          </div>

          <div class="param-field">
            <label>参数类型</label>
            <select v-model="param.type" class="field-select">
              <option value="text">文本 (text)</option>
              <option value="number">数字 (number)</option>
              <option value="slider">滑块 (slider)</option>
              <option value="seed">种子 (seed)</option>
              <option value="combo">下拉选择 (combo)</option>
              <option value="asset_select">资产选择 (asset_select)</option>
              <option value="image_upload">图片上传 (image_upload)</option>
              <option value="boolean">布尔值 (boolean)</option>
            </select>
          </div>

          <div class="param-field">
            <label>默认值</label>
            <input
              type="text"
              v-model="param.default"
              placeholder="设置默认值"
              class="field-input"
            />
          </div>

          <div class="param-field">
            <label>描述（可选）</label>
            <textarea
              v-model="param.description"
              placeholder="简要说明此参数的作用"
              class="field-textarea"
              rows="2"
            ></textarea>
          </div>

          <div class="param-actions">
            <button
              class="lock-btn"
              :class="{ 'is-locked': param.locked }"
              @click.stop="onToggleLock(param)"
              :title="param.locked ? '解锁：让下游用户可以修改此参数' : '锁定默认值：下游参数单不显示此字段，但会使用此处的默认值'"
            >
              <Unlock v-if="param.locked" :size="12" class="btn-icon" />
              <Lock v-else :size="12" class="btn-icon" />
              {{ param.locked ? '解锁' : '锁定默认值' }}
            </button>
            <button class="hide-btn" @click.stop="onHideParam(param)">
              <EyeOff :size="12" class="btn-icon" /> 隐藏此参数
            </button>
          </div>
          </template>
        </div>
        </template>
      </div>


      <div v-if="groupedParams.length === 0 && hiddenParams.length === 0" class="empty-params">
        <p>暂无暴露的参数</p>
        <button class="add-param-btn" @click="onAddParam">
          <Plus :size="14" class="btn-icon" /> 手动添加参数
        </button>
      </div>
    </div>
  </div>
</template>

<style scoped>
/* 参数区域 */
.params-section {
  flex: 1;
  display: flex;
  flex-direction: column;
  min-height: 0;
}

.section-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 10px 16px;
  background: var(--color-surface-card-alt);
  border-bottom: 1px solid var(--color-border-card);
  flex-shrink: 0;
}

.section-header h4 {
  display: flex;
  align-items: center;
  gap: 6px;
  margin: 0;
  font-size: 13px;
  color: var(--color-brand-primary);
  font-weight: 600;
}
.section-title-icon {
  flex-shrink: 0;
}

.header-actions {
  display: flex;
  gap: 8px;
}

.show-hidden-btn,
.ai-suggest-btn {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  padding: 6px 12px;
  border-radius: 4px;
  font-size: 12px;
  cursor: pointer;
  transition: all 0.2s;
  border: 1px solid;
}

.show-hidden-btn {
  background: var(--color-status-info-soft);
  border-color: var(--color-status-info-border);
  color: var(--color-status-info);
}

.show-hidden-btn:hover:not(:disabled) {
  background: var(--color-status-info-soft);
  border-color: var(--color-status-info-border);
}

.show-hidden-btn:disabled {
  opacity: 0.3;
  cursor: not-allowed;
}

.ai-suggest-btn {
  background: var(--color-status-warning-soft);
  border-color: var(--color-status-warning-border);
  color: var(--color-status-warning);
}

.ai-suggest-btn:hover {
  background: var(--color-status-warning-soft);
  border-color: var(--color-status-warning-border);
}

.params-list {
  flex: 1;
  overflow-y: auto;
  padding: 16px;
  display: flex;
  flex-direction: column;
  gap: 16px;
}

.param-group {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.param-group-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 10px 14px;
  background: linear-gradient(180deg, var(--color-brand-primary-soft) 0%, color-mix(in srgb, var(--color-brand-primary-soft) 60%, transparent) 100%);
  border: 1px solid color-mix(in srgb, var(--color-brand-primary) 15%, transparent);
  border-bottom: 1px solid color-mix(in srgb, var(--color-brand-primary) 20%, transparent);
  border-radius: 8px;
  cursor: pointer;
  user-select: none;
  transition: all 0.2s;
  box-shadow: 0 1px 3px rgba(0,0,0,0.08);
}

.param-group-header:hover {
  border-color: var(--color-brand-primary);
  box-shadow: 0 2px 8px -2px var(--color-brand-primary-soft);
}

.param-group-header.collapsed {
  opacity: 0.65;
}

.collapse-arrow {
  color: var(--color-brand-primary);
  transition: transform 0.2s ease;
  flex-shrink: 0;
}

.collapse-arrow.rotated {
  transform: rotate(90deg);
}

.collapse-all-btn {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  padding: 6px 12px;
  border-radius: 4px;
  font-size: 12px;
  cursor: pointer;
  transition: all 0.2s;
  border: 1px solid;
  background: var(--color-brand-primary-soft);
  border-color: var(--color-brand-primary-soft);
  color: var(--color-brand-primary);
}

.collapse-all-btn:hover {
  background: var(--color-brand-primary-soft);
  border-color: var(--color-brand-primary);
  color: var(--color-brand-primary);
}

.group-title {
  display: flex;
  align-items: center;
  gap: 8px;
}

.group-node-id {
  font-size: 12px;
  color: var(--color-brand-primary);
  font-weight: 600;
  font-family: 'Courier New', monospace;
}

.group-node-name {
  font-size: 12px;
  color: var(--color-text-muted);
}

.group-count {
  font-size: 11px;
  color: var(--color-text-muted);
}

.param-item {
  padding: 12px;
  background: var(--color-surface-card-alt);
  border: 1px solid var(--color-border-card);
  border-radius: 8px;
  cursor: pointer;
  transition: all 0.2s;
}

.param-item:hover {
  background: var(--color-surface-card-hover);
  border-color: var(--color-border-input);
  transform: translateY(-1px);
  box-shadow: 0 3px 10px rgba(0,0,0,0.1);
}

.param-item.highlighted {
  background: var(--color-brand-primary-soft);
  border-color: var(--color-brand-primary);
  box-shadow: 0 0 12px -4px var(--color-brand-primary);
}

.param-item.locked {
  border-left: 3px solid var(--color-status-warning);
  border-color: var(--color-status-warning-border);
  background: var(--color-status-warning-soft);
}

.param-item.locked:hover {
  border-color: var(--color-status-warning);
  border-left-width: 3px;
  box-shadow: 0 0 12px -4px var(--color-status-warning);
}

.param-item.hidden-param {
  padding: 8px 12px;
  background: var(--color-surface-muted);
  border: 1px dashed var(--color-border-card);
  opacity: 0.6;
}

.param-item.hidden-param:hover {
  opacity: 0.8;
  border-color: var(--color-border-input);
}

.hidden-param-collapsed {
  display: flex;
  align-items: center;
}

.collapsed-header {
  display: flex;
  align-items: center;
  gap: 12px;
  width: 100%;
}

.hidden-badge {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  padding: 2px 8px;
  background: var(--color-surface-muted);
  border-radius: 4px;
  font-size: 11px;
  color: var(--color-text-muted);
}
.badge-icon {
  flex-shrink: 0;
}

.show-btn-inline {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  padding: 4px 12px;
  background: var(--color-brand-primary-soft);
  border: 1px solid var(--color-brand-primary-soft);
  border-radius: 4px;
  color: var(--color-brand-primary);
  font-size: 11px;
  cursor: pointer;
  transition: all 0.2s;
}

.show-btn-inline:hover {
  background: var(--color-brand-primary-soft);
  border-color: var(--color-brand-primary);
}

.param-header {
  display: flex;
  justify-content: flex-end;
  align-items: center;
  gap: 8px;
  margin-bottom: 8px;
}

.param-locked-badge {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  padding: 3px 8px;
  background: var(--color-status-warning-soft);
  border: 1px solid var(--color-status-warning-border);
  border-radius: 4px;
  font-size: 11px;
  color: var(--color-status-warning);
  font-weight: 600;
}

.param-type {
  padding: 4px 8px;
  background: var(--color-status-info-soft);
  border: 1px solid var(--color-status-info-border);
  border-radius: 4px;
  font-size: 11px;
  color: var(--color-status-info);
  font-weight: 600;
  text-transform: uppercase;
}

.param-field {
  margin-bottom: 8px;
}

.param-field:last-of-type {
  margin-bottom: 0;
}

.param-field label {
  display: block;
  margin-bottom: 4px;
  font-size: 11px;
  color: var(--color-text-body);
}

.field-disabled {
  width: 100%;
  padding: 8px;
  background: var(--color-surface-input);
  border: 1px solid var(--color-border-card);
  border-radius: 4px;
  color: var(--color-text-muted);
  font-size: 12px;
  font-family: 'Courier New', monospace;
}

.field-input {
  width: 100%;
  padding: 8px;
  background: var(--color-surface-input);
  border: 1px solid var(--color-border-input);
  border-radius: 4px;
  color: var(--color-text-heading);
  font-size: 13px;
  transition: all 0.2s;
}

.field-input:focus {
  outline: none;
  border-color: var(--color-border-focus);
  background: var(--color-surface-input-hover);
}

.field-select {
  width: 100%;
  padding: 8px;
  background: var(--color-surface-input);
  border: 1px solid var(--color-border-input);
  border-radius: 4px;
  color: var(--color-text-heading);
  font-size: 13px;
  cursor: pointer;
  transition: all 0.2s;
}

.field-select:focus {
  outline: none;
  border-color: var(--color-border-focus);
  background: var(--color-surface-input-hover);
}

.field-textarea {
  width: 100%;
  padding: 8px;
  background: var(--color-surface-input);
  border: 1px solid var(--color-border-input);
  border-radius: 4px;
  color: var(--color-text-heading);
  font-size: 13px;
  resize: vertical;
  transition: all 0.2s;
  font-family: inherit;
}

.field-textarea:focus {
  outline: none;
  border-color: var(--color-border-focus);
  background: var(--color-surface-input-hover);
}

.param-actions {
  display: flex;
  justify-content: flex-end;
  gap: 8px;
  margin-top: 8px;
}

.hide-btn,
.show-btn,
.lock-btn {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  padding: 6px 12px;
  border-radius: 4px;
  font-size: 12px;
  cursor: pointer;
  transition: all 0.2s;
  border: 1px solid;
}

.hide-btn {
  background: var(--color-surface-muted);
  border-color: var(--color-border-card);
  color: var(--color-text-muted);
}

.hide-btn:hover {
  background: var(--color-interact-hover);
  border-color: var(--color-border-input);
}

.lock-btn {
  background: var(--color-status-warning-soft);
  border-color: var(--color-status-warning-border);
  color: var(--color-status-warning);
}

.lock-btn:hover {
  background: var(--color-status-warning-soft);
  border-color: var(--color-status-warning);
}

.lock-btn.is-locked {
  background: var(--color-status-warning-soft);
  border-color: var(--color-status-warning);
  color: var(--color-status-warning);
}

.show-btn {
  background: var(--color-status-info-soft);
  border-color: var(--color-status-info-border);
  color: var(--color-status-info);
}

.show-btn:hover {
  background: var(--color-status-info-soft);
  border-color: var(--color-status-info-border);
}

.hidden-params-section {
  padding: 12px;
  background: var(--color-surface-card-alt);
  border: 1px solid var(--color-border-card);
  border-radius: 8px;
}

.hidden-params-header {
  margin-bottom: 12px;
}

.hidden-params-header h5 {
  margin: 0;
  font-size: 13px;
  color: var(--color-text-muted);
  font-weight: 600;
}

.hidden-param-item {
  opacity: 0.6;
  margin-bottom: 8px;
}

.hidden-param-item:last-child {
  margin-bottom: 0;
}

.param-node {
  font-size: 11px;
  color: var(--color-text-muted);
  font-family: 'Courier New', monospace;
  margin-right: 8px;
}

.param-label {
  font-size: 13px;
  color: var(--color-text-body);
}

.empty-params {
  text-align: center;
  padding: 60px 20px;
  color: var(--color-text-muted);
}

.empty-params p {
  margin: 0 0 16px 0;
  font-size: 14px;
}

.add-param-btn {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 10px 20px;
  background: var(--color-status-info-soft);
  border: 1px solid var(--color-status-info-border);
  border-radius: 6px;
  color: var(--color-status-info);
  font-size: 13px;
  cursor: pointer;
  transition: all 0.2s;
}

.add-param-btn:hover {
  background: var(--color-status-info-soft);
  border-color: var(--color-status-info-border);
  transform: translateY(-1px);
}
</style>
