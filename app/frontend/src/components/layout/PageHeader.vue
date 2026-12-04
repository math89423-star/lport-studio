<script setup lang="ts">
import { computed, useSlots, type Component } from 'vue'
import { useRoute } from 'vue-router'

const props = defineProps<{
  icon?: Component
  eyebrow?: string
  title: string
  subtitle?: string
  /** 通栏工具条形态（对齐管线 Toolbar：无卡片、无圆角、下分隔线） */
  flush?: boolean
}>()

const route = useRoute()
const slots = useSlots()

/**
 * 全局顶栏已经显示路由标题时，页内 PageHeader 收敛成上下文条：
 * 只保留 eyebrow / subtitle / actions，避免同一个页面标题出现两次。
 * 非路由页（例如工作台内部面板）标题不会被顶栏覆盖，仍显示完整标题。
 */
const titleInTopbar = computed(() => (
  typeof route.meta.title === 'string' && route.meta.title === props.title
))
const visible = computed(() => (
  !titleInTopbar.value || !!props.subtitle || !!slots.actions
))
</script>

<template>
  <div
    v-if="visible"
    :class="[
      'page-header',
      {
        'page-header--flush': flush,
        'page-header--compact': titleInTopbar,
      },
    ]"
  >
    <div class="page-header__lead">
      <div v-if="icon" class="page-header__iconbox">
        <component :is="icon" :size="19" class="page-header__icon" />
      </div>
      <div class="page-header__text">
        <div v-if="eyebrow" class="page-header__eyebrow">{{ eyebrow }}</div>
        <h1 v-if="!titleInTopbar" class="page-header__title">
          <span>{{ title }}</span>
        </h1>
        <p v-if="subtitle" class="page-header__subtitle">{{ subtitle }}</p>
      </div>
    </div>
    <div v-if="$slots.actions" class="page-header__actions">
      <slot name="actions" />
    </div>
  </div>
</template>

<style scoped>
.page-header {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: var(--spacing-4);
  padding: 14px 16px 12px;
  margin-bottom: var(--spacing-4);
  background: var(--color-bg-shell);
  border: 1px solid var(--color-border-subtle);
  border-radius: var(--radius-lg);
  box-shadow: var(--shadow-panel);
}

.page-header__lead {
  display: flex;
  align-items: flex-start;
  gap: var(--spacing-3);
  min-width: 0;
}

.page-header__iconbox {
  width: 38px;
  height: 38px;
  flex: none;
  display: flex;
  align-items: center;
  justify-content: center;
  border-radius: 11px;
  background: var(--color-primary-soft);
  border: 1px solid var(--color-primary-border);
  margin-top: 1px;
}

.page-header__icon {
  color: var(--color-primary-400);
}

[data-theme="light"] .page-header__icon {
  color: var(--color-primary-600);
}

.page-header__text {
  min-width: 0;
}

.page-header__eyebrow {
  font-size: var(--font-size-xs);
  font-weight: var(--font-weight-semibold);
  letter-spacing: var(--letter-spacing-wider);
  text-transform: uppercase;
  color: var(--color-text-quaternary);
  margin-bottom: 2px;
}

.page-header__title {
  font-size: 18px;
  font-weight: 700;
  line-height: 1.3;
  letter-spacing: 0.01em;
  color: var(--color-text-primary);
  margin: 0;
  display: flex;
  align-items: center;
  gap: var(--spacing-2);
}

.page-header__subtitle {
  color: var(--color-text-tertiary);
  font-size: 12.5px;
  line-height: 1.55;
  margin: 3px 0 0;
}

.page-header__actions {
  display: flex;
  align-items: center;
  gap: var(--spacing-2);
  flex-shrink: 0;
  flex-wrap: wrap;
  justify-content: flex-end;
}

/* 通栏形态：贴边工具条（ Dock/Toolbar 同款 ） */
.page-header--flush {
  border: none;
  border-bottom: 1px solid var(--color-border-subtle);
  border-radius: 0;
  box-shadow: none;
  margin-bottom: 0;
  background: var(--color-bg-shell);
}

/* 顶栏已显示标题时：页内头收敛成上下文条，不再重复标题 */
.page-header--compact {
  padding: 8px 2px 10px;
  margin-bottom: var(--spacing-3);
  background: transparent;
  border: 0;
  border-bottom: 1px solid var(--color-border-subtle);
  border-radius: 0;
  box-shadow: none;
}

.page-header--compact .page-header__lead {
  align-items: center;
  gap: var(--spacing-2);
}

.page-header--compact .page-header__iconbox {
  width: 30px;
  height: 30px;
  border-radius: 8px;
  margin-top: 0;
}

.page-header--compact .page-header__icon {
  width: 15px;
  height: 15px;
}

.page-header--compact .page-header__eyebrow {
  margin-bottom: 0;
}

.page-header--compact .page-header__subtitle {
  margin-top: 2px;
}

.page-header--compact .page-header__actions {
  align-items: center;
}

@media (max-width: 768px) {
  .page-header {
    flex-direction: column;
  }
  .page-header__actions {
    justify-content: flex-start;
  }
}
</style>
