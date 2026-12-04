<script setup lang="ts">
import { ref, onMounted, onUnmounted, computed } from 'vue'
import { useRoute } from 'vue-router'
import { NConfigProvider, NMessageProvider, NDialogProvider } from 'naive-ui'
import { useAppStore } from '@/stores/appStore'
import { useThemeStore } from '@/stores/themeStore'
import { progressActive } from '@/router/progress'
import MainLayout from '@/components/layout/MainLayout.vue'
import SkeletonFlow from '@/components/global/SkeletonFlow.vue'
import ShortcutHelp from '@/components/ShortcutHelp.vue'
import Toast from '@/components/Toast.vue'
import StewardActivityDock from '@/components/global/StewardActivityDock.vue'
import AgentOrb from '@/components/global/AgentOrb.vue'
import { useToast } from '@/core/composables/useToast'

const appStore = useAppStore()
const themeStore = useThemeStore()
const route = useRoute()
const isFullscreen = computed(() => Boolean(route.meta.fullscreen))
const { toastState, hideToast } = useToast()
const showShortcutHelp = ref(false)
const keepAliveComponents = ['SettingsView', 'TemplatesView', 'AssetsView', 'LibraryView', 'OutcomeView']

function handleKeydown(e: KeyboardEvent) {
  if (e.shiftKey && e.key === '?') {
    e.preventDefault()
    showShortcutHelp.value = !showShortcutHelp.value
  }
}

onMounted(() => {
  window.addEventListener('toggle-copilot', () => {
    appStore.toggleCopilot()
  })
  window.addEventListener('keydown', handleKeydown)
})

onUnmounted(() => {
  window.removeEventListener('keydown', handleKeydown)
})
</script>

<template>
  <n-config-provider :theme-overrides="themeStore.naiveTheme">
    <n-message-provider>
      <n-dialog-provider>
        <div id="app" :data-theme="themeStore.theme">
          <!-- 全屏页面（资源管家）不挂主布局；其余页面保持原导航壳 -->
          <RouterView v-if="isFullscreen" v-slot="{ Component, route }">
            <Transition name="fade" mode="out-in">
              <Suspense>
                <component :is="Component" :key="route.fullPath" v-if="Component" />
                <template #fallback>
                  <SkeletonFlow type="card-list" />
                </template>
              </Suspense>
            </Transition>
          </RouterView>

          <!-- 主布局包裹路由视图 -->
          <MainLayout v-else>
            <div v-if="progressActive" class="route-progress-bar" />
            <RouterView v-slot="{ Component, route }">
              <Transition name="fade" mode="out-in">
                <Suspense>
                  <keep-alive :include="keepAliveComponents">
                    <component :is="Component" :key="route.fullPath" v-if="Component" />
                  </keep-alive>
                  <template #fallback>
                    <SkeletonFlow type="card-list" />
                  </template>
                </Suspense>
              </Transition>
            </RouterView>
          </MainLayout>

          <!-- 全局组件 -->
          <StewardActivityDock v-if="!isFullscreen" />
          <AgentOrb v-if="!isFullscreen" />
          <ErrorDialog />
          <CommandPalette />
          <ShortcutHelp :show="showShortcutHelp" @close="showShortcutHelp = false" />
          <Toast
            :message="toastState.message"
            :type="toastState.type"
            :duration="toastState.duration"
            :visible="toastState.visible"
            @close="hideToast"
          />
        </div>
      </n-dialog-provider>
    </n-message-provider>
  </n-config-provider>
</template>

<style>
/* 路由切换进度条 */
.route-progress-bar {
  position: fixed;
  top: 0;
  left: 0;
  height: 2px;
  z-index: 9999;
  background: linear-gradient(90deg, var(--color-primary-500), var(--color-secondary-400));
  animation: routeProgress 1.2s ease-out forwards;
}

@keyframes routeProgress {
  0% { width: 0; opacity: 1; }
  30% { width: 30%; }
  60% { width: 60%; }
  90% { width: 80%; opacity: 0.6; }
  100% { width: 85%; opacity: 0; }
}

/* 全局基础样式由 src/style.css 的 @layer base 提供，
   这里不能再放无层级的 * reset，否则会覆盖 Tailwind spacing 工具类。 */

body {
  font-family: 'Inter', -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif;
  background: var(--color-bg-primary, #0a0a0a);
  color: var(--color-text-primary, #fff);
  overflow-x: hidden;
}

#app {
  min-height: 100vh;
}

/* 滚动条样式 */
::-webkit-scrollbar {
  width: 8px;
  height: 8px;
}

::-webkit-scrollbar-track {
  background: var(--color-bg-secondary);
}

::-webkit-scrollbar-thumb {
  background: var(--color-widget-scrollbar-thumb, rgba(20, 184, 166, 0.3));
  border-radius: 4px;
}

::-webkit-scrollbar-thumb:hover {
  background: var(--color-widget-scrollbar-thumb-hover, rgba(20, 184, 166, 0.5));
}
</style>