<script setup lang="ts">
import { ref, computed, nextTick } from 'vue'
import { ChevronDown, Settings, Check } from 'lucide-vue-next'
import type { ParamPreset } from './useParamPresets'

interface Props {
  presets: ParamPreset[]
  selectedId: string | null
  loading?: boolean
}

interface Emits {
  (e: 'select', presetId: string): void
  (e: 'save'): void
  (e: 'manage'): void
}

const props = defineProps<Props>()
const emit = defineEmits<Emits>()

const showDropdown = ref(false)
const triggerRef = ref<HTMLElement | null>(null)
const dropdownStyle = ref<Record<string, string>>({})

const selectedPreset = computed(() =>
  props.presets.find(p => p.id === props.selectedId)
)

async function toggleDropdown() {
  if (showDropdown.value) {
    showDropdown.value = false
    return
  }
  // 计算 fixed 定位坐标（避开 overflow: hidden 裁剪）
  await nextTick()
  if (triggerRef.value) {
    const rect = triggerRef.value.getBoundingClientRect()
    dropdownStyle.value = {
      top: (rect.bottom + 6) + 'px',
      left: rect.left + 'px',
      minWidth: Math.max(rect.width, 260) + 'px',
    }
  }
  showDropdown.value = true
}

function selectPreset(presetId: string) {
  emit('select', presetId)
  showDropdown.value = false
}
</script>

<template>
  <div class="preset-selector">
    <button
      ref="triggerRef"
      class="selector-btn"
      @click="toggleDropdown"
      :disabled="loading"
    >
      <span class="preset-name">
        {{ selectedPreset?.name || '选择预设' }}
      </span>
      <component :is="ChevronDown" :size="12" class="dropdown-icon" />
    </button>

    <!-- Teleport 到 body 避免被 left-panel overflow 裁剪 -->
    <Teleport to="body">
      <div v-if="showDropdown" class="dropdown-menu" :style="dropdownStyle">
        <div class="preset-list">
          <div
            v-for="preset in presets"
            :key="preset.id"
            class="preset-item"
            :class="{ active: preset.id === selectedId }"
            @click="selectPreset(preset.id)"
          >
            <img
              v-if="preset.thumbnail_url"
              :src="preset.thumbnail_url"
              class="preset-thumb"
              alt=""
            />
            <div class="preset-info">
              <div class="preset-title">
                {{ preset.name }}
                <span v-if="preset.is_default" class="default-badge">默认</span>
              </div>
              <div v-if="preset.tags.length" class="preset-tags">
                <span v-for="tag in preset.tags" :key="tag" class="tag">{{ tag }}</span>
              </div>
            </div>
            <component :is="Check" v-if="preset.id === selectedId" :size="14" class="check-icon" />
          </div>
        </div>

        <div class="dropdown-actions">
          <button class="action-btn" @click="emit('save'); showDropdown = false">
            + 保存当前为新预设
          </button>
          <button class="action-btn" @click="emit('manage'); showDropdown = false">
            <component :is="Settings" :size="14" /> 管理预设
          </button>
        </div>
      </div>

      <div v-if="showDropdown" class="dropdown-overlay" @click="showDropdown = false"></div>
    </Teleport>
  </div>
</template>

<style scoped>
/* PresetSelector — 双主题自适应 + Teleport 防裁剪 */
.preset-selector { position: static; }

/* 触发按钮 */
.selector-btn {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  width: 100%;
  padding: 8px 14px;
  background: var(--color-surface-input);
  border: 1px solid var(--color-border-input);
  border-radius: 8px;
  color: var(--color-text-body);
  font-size: 13px; font-weight: 500;
  cursor: pointer;
  transition: all 0.2s;
}
.selector-btn:hover:not(:disabled) {
  border-color: var(--color-border-focus);
  background: var(--color-surface-input-hover);
}
.selector-btn:disabled { opacity: 0.5; cursor: not-allowed; }
.preset-name { flex: 1; text-align: left; }
.dropdown-icon { color: var(--color-text-muted); flex-shrink: 0; }

/* 点击遮罩 (Teleported to body) */
.dropdown-overlay { position: fixed; inset: 0; z-index: 9999; }

/* 下拉菜单 (Teleported to body, fixed positioning) */
.dropdown-menu {
  position: fixed;
  background: var(--color-surface-overlay);
  backdrop-filter: blur(16px);
  border: 1px solid var(--color-border-card);
  border-radius: 10px;
  box-shadow: 0 12px 40px rgba(0, 0, 0, 0.35);
  z-index: 10000;
  overflow: hidden;
}

/* 预设列表 */
.preset-list { max-height: 320px; overflow-y: auto; }
.preset-list::-webkit-scrollbar { width: 4px; }
.preset-list::-webkit-scrollbar-track { background: transparent; }
.preset-list::-webkit-scrollbar-thumb { background: var(--color-widget-scrollbar-thumb); border-radius: 10px; }

.preset-item {
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 10px 14px;
  cursor: pointer;
  transition: background 0.15s;
  border-bottom: 1px solid var(--color-border-card);
}
.preset-item:last-child { border-bottom: none; }
.preset-item:hover { background: var(--color-interact-hover); }
.preset-item.active {
  background: var(--color-brand-primary-soft);
}

.preset-thumb {
  width: 44px; height: 44px;
  object-fit: cover; border-radius: 6px;
  flex-shrink: 0;
  border: 1px solid var(--color-border-card);
}

.preset-info { flex: 1; min-width: 0; }

.preset-title {
  display: flex;
  align-items: center;
  gap: 6px;
  font-size: 13px; font-weight: 600;
  color: var(--color-text-heading);
  margin-bottom: 4px;
}

.default-badge {
  padding: 2px 8px;
  background: var(--color-brand-primary-soft);
  border-radius: 4px;
  font-size: 10px; font-weight: 600;
  color: var(--color-text-link);
}

.preset-tags { display: flex; gap: 4px; flex-wrap: wrap; }
.tag {
  padding: 2px 8px;
  background: var(--color-surface-input);
  border-radius: 4px;
  font-size: 10px;
  color: var(--color-text-muted);
}

.check-icon {
  color: var(--color-status-success);
  flex-shrink: 0;
}

/* 底部操作栏 */
.dropdown-actions {
  border-top: 1px solid var(--color-border-card);
  padding: 8px;
  display: flex;
  flex-direction: column;
  gap: 4px;
}
.action-btn {
  padding: 8px 14px;
  background: var(--color-surface-input);
  border: 1px solid var(--color-border-card);
  border-radius: 6px;
  color: var(--color-text-body);
  font-size: 12px; font-weight: 500;
  cursor: pointer;
  text-align: left;
  transition: all 0.15s;
}
.action-btn:hover {
  background: var(--color-interact-hover);
  color: var(--color-text-heading);
  border-color: var(--color-border-input);
}
</style>
