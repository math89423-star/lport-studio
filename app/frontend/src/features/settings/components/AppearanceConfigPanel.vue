<!-- features/settings/components/AppearanceConfigPanel.vue -->
<template>
  <div class="appearance-panel space-y-6">
    <!-- 主题模式 -->
    <section>
      <h3 class="section-title">主题模式</h3>
      <p class="section-desc">选择你偏好的界面配色方案</p>

      <div class="theme-cards grid grid-cols-2 gap-4 mt-4">
        <!-- 暗色主题 -->
        <button
          class="theme-card"
          :class="{ active: currentTheme === 'dark' }"
          @click="switchTheme('dark')"
        >
          <div class="theme-preview dark-preview">
            <div class="preview-sidebar"></div>
            <div class="preview-content">
              <div class="preview-header"></div>
              <div class="preview-body">
                <div class="preview-block"></div>
                <div class="preview-block short"></div>
              </div>
            </div>
          </div>
          <div class="theme-info">
            <span class="theme-name">暗色模式</span>
            <span class="theme-desc">赛博朋克 · 霓虹暗黑</span>
          </div>
          <div v-if="currentTheme === 'dark'" class="active-badge">
            <CheckCircle :size="16" />
          </div>
        </button>

        <!-- 明亮主题 -->
        <button
          class="theme-card"
          :class="{ active: currentTheme === 'light' }"
          @click="switchTheme('light')"
        >
          <div class="theme-preview light-preview">
            <div class="preview-sidebar"></div>
            <div class="preview-content">
              <div class="preview-header"></div>
              <div class="preview-body">
                <div class="preview-block"></div>
                <div class="preview-block short"></div>
              </div>
            </div>
          </div>
          <div class="theme-info">
            <span class="theme-name">明亮模式</span>
            <span class="theme-desc">极简白 · 靛蓝高亮</span>
          </div>
          <div v-if="currentTheme === 'light'" class="active-badge">
            <CheckCircle :size="16" />
          </div>
        </button>
      </div>
    </section>

    <!-- 色彩预览 -->
    <section>
      <h3 class="section-title">色彩方案</h3>
      <p class="section-desc">当前主题的色彩预览</p>

      <div class="color-swatches mt-3">
        <div class="swatch-row">
          <span class="swatch-label">主色调</span>
          <div class="swatch-colors">
            <span
              v-for="i in [400, 500, 600]"
              :key="'p'+i"
              class="swatch-chip"
              :style="{ background: `var(--color-primary-${i})` }"
            ></span>
          </div>
        </div>
        <div class="swatch-row">
          <span class="swatch-label">次要色</span>
          <div class="swatch-colors">
            <span
              v-for="i in [400, 500, 600]"
              :key="'s'+i"
              class="swatch-chip"
              :style="{ background: `var(--color-secondary-${i})` }"
            ></span>
          </div>
        </div>
        <div class="swatch-row">
          <span class="swatch-label">强调色</span>
          <div class="swatch-colors">
            <span
              v-for="i in [400, 500, 600]"
              :key="'a'+i"
              class="swatch-chip"
              :style="{ background: `var(--color-accent-${i})` }"
            ></span>
          </div>
        </div>
        <div class="swatch-row">
          <span class="swatch-label">背景色</span>
          <div class="swatch-colors">
            <span class="swatch-chip" :style="{ background: `var(--color-bg-primary)` }"></span>
            <span class="swatch-chip" :style="{ background: `var(--color-bg-secondary)` }"></span>
            <span class="swatch-chip" :style="{ background: `var(--color-bg-tertiary)` }"></span>
          </div>
        </div>
        <div class="swatch-row">
          <span class="swatch-label">文字色</span>
          <div class="swatch-colors">
            <span class="swatch-chip" :style="{ background: `var(--color-text-primary)` }"></span>
            <span class="swatch-chip" :style="{ background: `var(--color-text-secondary)` }"></span>
            <span class="swatch-chip" :style="{ background: `var(--color-text-tertiary)` }"></span>
          </div>
        </div>
      </div>
    </section>
  </div>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import { CheckCircle } from 'lucide-vue-next'
import { useThemeStore } from '@/stores/themeStore'

const themeStore = useThemeStore()

const currentTheme = computed(() => themeStore.theme)

function switchTheme(theme: 'dark' | 'light') {
  themeStore.setTheme(theme)
}
</script>

<style scoped>
.appearance-panel {
  /* uses parent content-container */
}

/* ---- Section headings ---- */
.section-title {
  font-size: var(--font-size-md);
  font-weight: var(--font-weight-semibold);
  color: var(--color-text-primary);
}

.section-desc {
  font-size: var(--font-size-sm);
  color: var(--color-text-tertiary);
  margin-top: 2px;
}

/* ---- Theme cards ---- */
.theme-cards {
  grid-template-columns: repeat(2, 1fr);
}

.theme-card {
  position: relative;
  padding: var(--spacing-4);
  border-radius: var(--radius-lg);
  border: 2px solid var(--color-border-primary);
  background: var(--color-bg-tertiary);
  cursor: pointer;
  transition: all var(--transition-base);
  text-align: left;
}

.theme-card:hover {
  border-color: color-mix(in srgb, var(--color-primary-500) 50%, transparent);
  background: color-mix(in srgb, var(--color-bg-elevated) 80%, var(--color-bg-tertiary));
}

.theme-card.active {
  border-color: var(--color-primary-500);
  background: color-mix(in srgb, var(--color-primary-500) 5%, var(--color-bg-tertiary));
  box-shadow: 0 0 0 1px var(--color-primary-500);
}

.active-badge {
  position: absolute;
  top: var(--spacing-3);
  right: var(--spacing-3);
  color: var(--color-primary-500);
}

/* ---- Mini preview ---- */
.theme-preview {
  width: 100%;
  height: 64px;
  border-radius: var(--radius-md);
  overflow: hidden;
  display: flex;
  margin-bottom: var(--spacing-3);
}

.dark-preview {
  background: #0a0a0a;
}
.dark-preview .preview-sidebar {
  width: 20%;
  background: #1a1a1a;
  border-right: 1px solid var(--color-brand-primary-soft);
}
.dark-preview .preview-header {
  height: 30%;
  background: var(--color-brand-primary-soft);
  border-bottom: 1px solid var(--color-brand-primary-soft);
}
.dark-preview .preview-block {
  height: 12px;
  background: var(--color-brand-primary-soft);
  border-radius: 3px;
  margin: 4px;
}
.dark-preview .preview-block.short {
  width: 60%;
}

.light-preview {
  background: #f8fafc;
  border: 1px solid rgba(0,0,0,0.06);
}
.light-preview .preview-sidebar {
  width: 20%;
  background: #ffffff;
  border-right: 1px solid rgba(0,0,0,0.06);
}
.light-preview .preview-header {
  height: 30%;
  background: rgba(99, 102, 241, 0.06);
  border-bottom: 1px solid rgba(0,0,0,0.04);
}
.light-preview .preview-block {
  height: 12px;
  background: rgba(99, 102, 241, 0.1);
  border-radius: 3px;
  margin: 4px;
}
.light-preview .preview-block.short {
  width: 60%;
}

.preview-content {
  flex: 1;
  display: flex;
  flex-direction: column;
}

.preview-body {
  flex: 1;
  padding: 6px;
}

/* ---- Theme info ---- */
.theme-info {
  display: flex;
  flex-direction: column;
  gap: 2px;
}

.theme-name {
  font-size: var(--font-size-base);
  font-weight: var(--font-weight-semibold);
  color: var(--color-text-primary);
}

.theme-desc {
  font-size: var(--font-size-xs);
  color: var(--color-text-tertiary);
}

/* ---- Color swatches ---- */
.color-swatches {
  display: flex;
  flex-direction: column;
  gap: var(--spacing-3);
}

.swatch-row {
  display: flex;
  align-items: center;
  gap: var(--spacing-4);
}

.swatch-label {
  width: 64px;
  font-size: var(--font-size-sm);
  color: var(--color-text-tertiary);
  flex-shrink: 0;
}

.swatch-colors {
  display: flex;
  gap: var(--spacing-2);
}

.swatch-chip {
  width: 28px;
  height: 28px;
  border-radius: var(--radius-sm);
  border: 1px solid var(--color-border-primary);
  display: inline-block;
}
</style>
