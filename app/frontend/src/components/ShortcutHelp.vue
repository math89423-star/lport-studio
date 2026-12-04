<script setup lang="ts">
import { computed } from 'vue'
import { shortcutManager } from '@/utils/shortcutManager'

interface Props {
  show: boolean
}

interface Emits {
  (e: 'close'): void
}

defineProps<Props>()
const emit = defineEmits<Emits>()

const shortcuts = computed(() => {
  const all = shortcutManager.getAllShortcuts()
  return all.map(group => ({
    scope: group.scope,
    shortcuts: group.shortcuts.map(s => ({
      keys: [
        s.ctrl && 'Ctrl',
        s.shift && 'Shift',
        s.alt && 'Alt',
        s.meta && 'Meta',
        s.key.toUpperCase()
      ].filter(Boolean).join(' + '),
      description: s.description
    }))
  }))
})

const scopeNames: Record<string, string> = {
  global: '全局',
  editor: '编辑器',
  designer: '设计器',
  scanner: '模板参数'
}
</script>

<template>
  <div v-if="show" class="shortcut-help-overlay" @click="emit('close')">
    <div class="shortcut-help-panel" @click.stop>
      <div class="panel-header">
        <h3>快捷键帮助</h3>
        <button class="close-btn" @click="emit('close')">✕</button>
      </div>

      <div class="panel-content">
        <div v-for="group in shortcuts" :key="group.scope" class="shortcut-group">
          <h4 class="group-title">{{ scopeNames[group.scope] || group.scope }}</h4>
          <div class="shortcut-list">
            <div v-for="(shortcut, index) in group.shortcuts" :key="index" class="shortcut-item">
              <div class="shortcut-keys">
                <kbd v-for="(key, i) in shortcut.keys.split(' + ')" :key="i" class="key">
                  {{ key }}
                </kbd>
              </div>
              <span class="shortcut-desc">{{ shortcut.description }}</span>
            </div>
          </div>
        </div>

        <div v-if="shortcuts.length === 0" class="empty-state">
          <p>暂无快捷键</p>
        </div>
      </div>

      <div class="panel-footer">
        <p class="tip">按 <kbd class="key">Shift</kbd> + <kbd class="key">?</kbd> 打开此帮助面板</p>
      </div>
    </div>
  </div>
</template>

<style scoped>
.shortcut-help-overlay {
  position: fixed;
  inset: 0;
  background: rgba(0, 0, 0, 0.7);
  display: flex;
  align-items: center;
  justify-content: center;
  z-index: 10000;
  animation: fadeIn 0.2s ease;
}

@keyframes fadeIn {
  from {
    opacity: 0;
  }
  to {
    opacity: 1;
  }
}

.shortcut-help-panel {
  width: 600px;
  max-height: 80vh;
  background: rgba(20, 20, 20, 0.98);
  border: 1px solid rgba(255, 255, 255, 0.1);
  border-radius: 12px;
  display: flex;
  flex-direction: column;
  animation: slideUp 0.3s ease;
}

@keyframes slideUp {
  from {
    opacity: 0;
    transform: translateY(20px);
  }
  to {
    opacity: 1;
    transform: translateY(0);
  }
}

.panel-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 20px 24px;
  border-bottom: 1px solid rgba(255, 255, 255, 0.1);
}

.panel-header h3 {
  margin: 0;
  font-size: 18px;
  font-weight: 600;
  color: rgba(255, 255, 255, 0.9);
}

.close-btn {
  background: none;
  border: none;
  color: rgba(255, 255, 255, 0.5);
  font-size: 20px;
  cursor: pointer;
  padding: 4px;
  width: 28px;
  height: 28px;
  display: flex;
  align-items: center;
  justify-content: center;
  border-radius: 4px;
  transition: all 0.2s;
}

.close-btn:hover {
  background: rgba(255, 255, 255, 0.1);
  color: rgba(255, 255, 255, 0.9);
}

.panel-content {
  flex: 1;
  overflow-y: auto;
  padding: 20px 24px;
}

.shortcut-group {
  margin-bottom: 24px;
}

.shortcut-group:last-child {
  margin-bottom: 0;
}

.group-title {
  margin: 0 0 12px 0;
  font-size: 14px;
  font-weight: 600;
  color: rgba(255, 255, 255, 0.7);
  text-transform: uppercase;
  letter-spacing: 0.5px;
}

.shortcut-list {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.shortcut-item {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 8px 12px;
  background: rgba(255, 255, 255, 0.03);
  border-radius: 6px;
  transition: background 0.2s;
}

.shortcut-item:hover {
  background: rgba(255, 255, 255, 0.05);
}

.shortcut-keys {
  display: flex;
  gap: 4px;
}

.key {
  display: inline-block;
  padding: 4px 8px;
  background: rgba(255, 255, 255, 0.1);
  border: 1px solid rgba(255, 255, 255, 0.2);
  border-radius: 4px;
  font-size: 12px;
  font-family: monospace;
  color: rgba(255, 255, 255, 0.9);
  box-shadow: 0 2px 4px rgba(0, 0, 0, 0.2);
}

.shortcut-desc {
  font-size: 13px;
  color: rgba(255, 255, 255, 0.7);
}

.empty-state {
  text-align: center;
  padding: 40px 20px;
  color: rgba(255, 255, 255, 0.5);
}

.panel-footer {
  padding: 16px 24px;
  border-top: 1px solid rgba(255, 255, 255, 0.1);
  background: rgba(0, 0, 0, 0.2);
}

.tip {
  margin: 0;
  font-size: 12px;
  color: rgba(255, 255, 255, 0.5);
  text-align: center;
}
</style>
