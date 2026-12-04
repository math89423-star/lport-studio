<script setup lang="ts">
defineProps<{
  /** 是否移除默认内边距（让子组件自行控制） */
  flush?: boolean
}>()
</script>

<template>
  <div :class="['page-shell', { 'page-shell--flush': flush }]">
    <div class="page-shell__container">
      <slot />
    </div>
  </div>
</template>

<style scoped>
.page-shell {
  min-height: 100%;
  background: var(--color-bg-primary);
  background-image:
    radial-gradient(circle at 10% 20%, var(--color-brand-primary-soft) 0%, transparent 50%),
    radial-gradient(circle at 90% 80%, rgba(255, 0, 170, 0.025) 0%, transparent 50%);
  padding: var(--spacing-6);
  animation: pageShellFadeIn var(--transition-slow) ease-in-out;
}

.page-shell__container {
  max-width: 1600px;
  margin: 0 auto;
}

@keyframes pageShellFadeIn {
  from { opacity: 0; transform: translateY(8px); }
  to { opacity: 1; transform: translateY(0); }
}

@media (max-width: 768px) {
  .page-shell {
    padding: var(--spacing-4);
  }
}
</style>
