<!-- frontend/src/features/scanner/components/NodeParamSidebar.vue -->

<script setup lang="ts">
import { Package, X, EyeOff, Eye, Lock } from '@/components/icons'

// Props
interface Props {
  show: boolean
  selectedNodeInfo: {
    id: string
    class_type: string
    inputs: any
  } | null
  selectedNodeVisibleParams: Array<any>
  selectedNodeHiddenParams: Array<any>
  selectedNodeParams: Array<any>
}

const props = defineProps<Props>()

// Emits
const emit = defineEmits<{
  close: []
  hideAllNodeParams: []
  showAllNodeParams: []
  hideParamByKey: [key: string]
  showHiddenParam: [param: any]
}>()

// 方法
function closePanel() {
  emit('close')
}

function hideAllParams() {
  emit('hideAllNodeParams')
}

function showAllParams() {
  emit('showAllNodeParams')
}

function hideParam(key: string) {
  emit('hideParamByKey', key)
}

function showParam(param: any) {
  emit('showHiddenParam', param)
}
</script>

<template>
  <transition name="slide-left">
    <div v-if="show && selectedNodeInfo" class="node-panel">
      <div class="node-panel-header">
        <div class="node-panel-title">
          <h4><Package :size="16" class="title-icon" /> 节点 #{{ selectedNodeInfo.id }}</h4>
          <p class="node-class-type">{{ selectedNodeInfo.class_type }}</p>
        </div>
        <button class="close-panel-btn" @click="closePanel"><X :size="18" /></button>
      </div>

      <div class="node-panel-content">
        <!-- 批量操作按钮 -->
        <div class="node-panel-actions">
          <button
            class="panel-action-btn hide-all-btn"
            @click="hideAllParams"
            :disabled="selectedNodeVisibleParams.length === 0"
          >
            <EyeOff :size="13" class="btn-icon" /> 全部隐藏 ({{ selectedNodeVisibleParams.length }})
          </button>
          <button
            class="panel-action-btn show-all-btn"
            @click="showAllParams"
            :disabled="selectedNodeHiddenParams.length === 0"
          >
            <Eye :size="13" class="btn-icon" /> 全部显示 ({{ selectedNodeHiddenParams.length }})
          </button>
        </div>

        <!-- 可见参数列表（仿照左侧卡片样式） -->
        <div v-if="selectedNodeVisibleParams.length > 0" class="node-params-list">
          <div
            v-for="param in selectedNodeVisibleParams"
            :key="param.key"
            class="param-item-compact"
          >
            <div class="param-header">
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
              <label>默认值</label>
              <input
                type="text"
                v-model="param.default"
                placeholder="设置默认值"
                class="field-input"
              />
            </div>

            <div class="param-actions">
              <button class="hide-btn" @click.stop="hideParam(param.key)">
                <EyeOff :size="12" class="btn-icon" /> 隐藏此参数
              </button>
            </div>
          </div>
        </div>

        <!-- 隐藏参数列表 -->
        <div v-if="selectedNodeHiddenParams.length > 0" class="hidden-params-section">
          <div class="hidden-params-header">
            <h5><Lock :size="12" class="title-icon" /> 隐藏的参数 ({{ selectedNodeHiddenParams.length }})</h5>
          </div>
          <div
            v-for="param in selectedNodeHiddenParams"
            :key="param.key"
            class="param-item-compact hidden-param-item"
          >
            <div class="param-header">
              <span class="param-label">{{ param.label || param.key }}</span>
            </div>
            <div class="param-actions">
              <button class="show-btn" @click.stop="showParam(param)">
                <Eye :size="12" class="btn-icon" /> 显示此参数
              </button>
            </div>
          </div>
        </div>

        <!-- 无参数提示 -->
        <div v-if="selectedNodeParams.length === 0" class="no-params">
          <p>该节点没有暴露的参数</p>
        </div>
      </div>
    </div>
  </transition>
</template>

<style scoped>
/* ── Sidebar Panel ── */
.node-panel {
  width: 350px;
  background: color-mix(in srgb, var(--color-surface-card) 95%, transparent);
  backdrop-filter: blur(12px);
  border-left: 1px solid var(--color-border-card);
  display: flex;
  flex-direction: column;
  flex-shrink: 0;
  box-shadow: -4px 0 24px rgba(0,0,0,0.3);
  overflow: hidden;
}

.node-panel-header {
  display: flex;
  justify-content: space-between;
  align-items: flex-start;
  padding: 16px 18px;
  background: linear-gradient(135deg, var(--color-brand-primary-soft) 0%, var(--color-surface-card-alt) 100%);
  border-bottom: 1px solid color-mix(in srgb, var(--color-brand-primary) 15%, transparent);
  flex-shrink: 0;
}

.node-panel-title h4 {
  display: flex;
  align-items: center;
  gap: 6px;
  margin: 0 0 6px 0;
  font-size: 16px;
  color: var(--color-text-heading);
  font-weight: 700;
}
.title-icon {
  color: var(--color-brand-primary);
  flex-shrink: 0;
}

.node-class-type {
  margin: 0;
  font-size: 11px;
  color: var(--color-brand-primary);
  font-family: 'Courier New', monospace;
  font-weight: 600;
  padding: 3px 10px;
  background: color-mix(in srgb, var(--color-brand-primary-soft) 50%, transparent);
  border: 1px solid color-mix(in srgb, var(--color-brand-primary) 20%, transparent);
  border-radius: 4px;
  display: inline-block;
}

.close-panel-btn {
  padding: 4px 8px;
  background: var(--color-status-error-soft);
  border: 1px solid var(--color-status-error-border);
  border-radius: 4px;
  color: var(--color-status-error);
  font-size: 16px;
  cursor: pointer;
  transition: all 0.2s;
  line-height: 1;
}

.close-panel-btn:hover {
  background: var(--color-status-error-soft);
  border-color: var(--color-status-error-border);
}

.node-panel-content {
  flex: 1;
  overflow-y: auto;
  padding: 16px;
  display: flex;
  flex-direction: column;
  gap: 16px;
}

.node-panel-actions {
  display: flex;
  gap: 8px;
  margin-bottom: 16px;
}

.panel-action-btn {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 5px;
  flex: 1;
  padding: 10px 12px;
  border-radius: 6px;
  font-size: 13px;
  font-weight: 500;
  cursor: pointer;
  transition: all 0.2s;
  border: 1px solid;
}

.hide-all-btn {
  background: var(--color-surface-muted);
  border-color: var(--color-border-card);
  color: var(--color-text-muted);
}

.hide-all-btn:hover:not(:disabled) {
  background: var(--color-interact-hover);
  border-color: var(--color-border-input);
  transform: translateY(-1px);
}

.show-all-btn {
  background: var(--color-status-info-soft);
  border-color: var(--color-status-info-border);
  color: var(--color-status-info);
}

.show-all-btn:hover:not(:disabled) {
  background: var(--color-status-info-soft);
  border-color: var(--color-status-info-border);
  transform: translateY(-1px);
}

.panel-action-btn:disabled {
  opacity: 0.3;
  cursor: not-allowed;
}

/* 右侧面板参数列表 - 仿照左侧样式 */
.node-params-list {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.param-item-compact {
  padding: 12px 14px;
  background: var(--color-surface-card-alt);
  border: 1px solid var(--color-border-card);
  border-radius: 8px;
  transition: all 0.2s;
}

.param-item-compact:hover {
  box-shadow: 0 2px 8px rgba(0,0,0,0.1);
}

.param-item-compact .param-header {
  display: flex;
  justify-content: flex-end;
  align-items: center;
  margin-bottom: 10px;
}

.param-item-compact .param-field {
  margin-bottom: 8px;
}

.param-item-compact .param-field:last-of-type {
  margin-bottom: 0;
}

.param-item-compact .param-field label {
  display: block;
  margin-bottom: 4px;
  font-size: 11px;
  color: var(--color-text-body);
}

.param-item-compact .param-actions {
  display: flex;
  justify-content: flex-end;
  margin-top: 8px;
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

.hide-btn,
.show-btn {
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
  margin-top: 16px;
}

.hidden-params-header {
  margin-bottom: 12px;
}

.hidden-params-header h5 {
  display: flex;
  align-items: center;
  gap: 6px;
  margin: 0;
  font-size: 13px;
  color: var(--color-text-muted);
  font-weight: 600;
}

.hidden-param-item {
  opacity: 0.6;
}

.param-label {
  font-size: 13px;
  color: var(--color-text-body);
}

.no-params {
  text-align: center;
  padding: 40px 20px;
  color: var(--color-text-muted);
}

.no-params p {
  margin: 0;
  font-size: 14px;
}

.btn-icon {
  flex-shrink: 0;
}

/* 滑入动画 */
.slide-left-enter-active,
.slide-left-leave-active {
  transition: transform 0.3s ease, opacity 0.3s ease;
}

.slide-left-enter-from {
  transform: translateX(100%);
  opacity: 0;
}

.slide-left-leave-to {
  transform: translateX(100%);
  opacity: 0;
}
</style>
