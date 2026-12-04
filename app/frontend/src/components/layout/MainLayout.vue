<template>
  <div class="main-layout">
    <!-- 左侧导航栏：按 Anime 的“创作线 / 生产台 / 工作区”分组，外观仍走 L-Port 深色青绿 -->
    <aside class="sidebar" :class="{ collapsed: sidebarCollapsed }">
      <div class="brand">
        <div class="brand-mark" aria-hidden="true">
          <img src="/brand/lport-studio-mark.png" alt="" />
        </div>
        <div class="brand-copy">
          <h1 class="logo">L-Port Studio</h1>
          <div class="brand-sub">LP / 001</div>
        </div>
      </div>

      <div class="nav-scroll">
        <section v-for="group in navGroups" :key="group.label" class="nav-group" :aria-label="group.label">
          <div class="nav-group__label">
            <span>{{ group.label }}</span>
            <span class="nav-group__code">{{ group.code }}</span>
          </div>
          <nav class="nav-list">
            <router-link
              v-for="item in group.items"
              :key="item.path"
              :to="item.path"
              class="nav-item"
              :class="{ active: isActive(item.path) }"
              :title="item.label"
              @mouseenter="preloadChunk(item.path)"
            >
              <component :is="item.icon" :size="18" class="icon" />
              <span class="label">{{ item.label }}</span>
            </router-link>
          </nav>
        </section>

        <!-- 移动端横向导航里补一个设置入口 -->
        <router-link
          to="/settings"
          class="nav-item nav-settings-mobile"
          :class="{ active: route.path === '/settings' }"
          title="系统设置"
        >
          <Settings :size="18" class="icon" />
          <span class="label">系统设置</span>
        </router-link>
      </div>

      <div class="sidebar-foot">
        <router-link
          to="/settings"
          class="nav-item"
          :class="{ active: route.path === '/settings' }"
          title="系统设置"
          @mouseenter="preloadChunk('/settings')"
        >
          <Settings :size="18" class="icon" />
          <span class="label">系统设置</span>
        </router-link>
        <button class="collapse-btn" type="button" :title="sidebarCollapsed ? '展开侧栏' : '收起侧栏'" @click="toggleSidebar">
          <ChevronRight v-if="sidebarCollapsed" :size="18" />
          <ChevronLeft v-else :size="18" />
          <span class="label">收起</span>
        </button>
      </div>
    </aside>

    <!-- 主内容：固定顶栏 + 可滚动内容区，结构对齐 Anime -->
    <main class="main-content">
      <header class="topbar">
        <div class="topbar-ident">
          <span class="page-code">LP / {{ pageCode }}</span>
          <h2 class="page-name">{{ pageTitle }}</h2>
        </div>
        <span class="topbar-rule" />
        <div class="topbar-ctx">
          <div class="ctx-group">
            <span class="ctx-label">实例</span>
            <span class="ctx-value">
              <i class="status-dot" />
              {{ runtimeLabel }}
            </span>
          </div>
          <span class="ctx-divider" />
          <div class="ctx-group">
            <span class="ctx-label">端口</span>
            <span class="ctx-value mono">{{ runtimePort }}</span>
          </div>
        </div>
      </header>

      <div class="content-scroll">
        <slot />
      </div>
    </main>
  </div>
</template>

<script setup lang="ts">
import { computed, type Component } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useStorage } from '@vueuse/core'
import {
  GitBranch,
  PackageCheck,
  PencilRuler,
  Store,
  Archive,
  Clock,
  Settings,
  ChevronLeft,
  ChevronRight,
  ListChecks,
  Bot
} from 'lucide-vue-next'
import { useAppStore } from '@/stores/appStore'

interface NavItem {
  path: string
  label: string
  icon: Component
}

interface NavGroup {
  label: string
  code: string
  items: NavItem[]
}

const navGroups: NavGroup[] = [
  {
    label: '生产台',
    code: '01',
    items: [
      { path: '/agent', label: '资源管家', icon: Bot },
      { path: '/pipeline', label: '节点化管线', icon: GitBranch },
      { path: '/queue', label: '运行队列', icon: ListChecks },
      { path: '/outcome', label: '成果编排', icon: PackageCheck },
      { path: '/scanner/params', label: '模板参数', icon: PencilRuler },
    ],
  },
  {
    label: '资源台',
    code: '02',
    items: [
      { path: '/templates', label: '模版大盘', icon: Store },
      { path: '/assets', label: '资源管理', icon: Archive },
      { path: '/library', label: '图片素材', icon: Clock },
    ],
  },
]

const PAGE_META: Record<string, { code: string }> = {
  '/agent': { code: '10' },
  '/pipeline': { code: '01' },
  '/queue': { code: '02' },
  '/outcome': { code: '03' },
  '/scanner/params': { code: '04' },
  '/templates': { code: '05' },
  '/assets': { code: '06' },
  '/library': { code: '07' },
  '/settings': { code: '09' },
}

const router = useRouter()
const route = useRoute()
const appStore = useAppStore()

const sidebarCollapsed = useStorage('lport.sidebarCollapsed', false)

function resolvePageMeta(path: string): { code: string } {
  return PAGE_META[path] ?? { code: '00' }
}

const pageCode = computed(() => resolvePageMeta(route.path).code)
const pageTitle = computed(() => (
  typeof route.meta.title === 'string' && route.meta.title ? route.meta.title : '工作台'
))
const runtimeLabel = computed(() => (appStore.isServer ? 'SERVER' : 'DESKTOP'))
const runtimePort = computed(() => window.location.port || (window.location.protocol === 'https:' ? '443' : '80'))

function isActive(path: string): boolean {
  return route.path === path
}

function toggleSidebar() {
  sidebarCollapsed.value = !sidebarCollapsed.value
}

// 路由 chunk 预加载 — hover 侧边栏时提前下载目标页面 chunk
function preloadChunk(path: string) {
  const resolved = router.resolve(path)
  if (resolved.matched.length > 0) {
    const component = resolved.matched[0].components?.default
    if (typeof component === 'function') {
      ;(component as () => Promise<unknown>)()
    }
  }
}
</script>

<style scoped>
.main-layout {
  display: flex;
  height: 100vh;
  overflow: hidden;
  background: var(--color-bg-primary);
}

.sidebar {
  width: var(--size-sidebar-width);
  flex: 0 0 var(--size-sidebar-width);
  height: 100vh;
  display: flex;
  flex-direction: column;
  min-width: 0;
  background: var(--color-bg-secondary);
  border-right: 1px solid var(--color-border-primary);
  transition: width var(--transition-slow), flex-basis var(--transition-slow);
  overflow: hidden;
}

.sidebar.collapsed {
  width: var(--size-sidebar-collapsed);
  flex-basis: var(--size-sidebar-collapsed);
}

/* 品牌块：沿用 L-Port 的渐变字标，但结构改成 Anime 的 mark + 名称 + 编号 */
.brand {
  display: flex;
  align-items: center;
  gap: 10px;
  min-height: 64px;
  padding: 14px;
  border-bottom: 1px solid var(--color-border-primary);
  box-sizing: border-box;
}

.sidebar.collapsed .brand {
  justify-content: center;
  padding: 14px 8px;
}

.brand-mark {
  width: 34px;
  height: 34px;
  flex: 0 0 34px;
  display: grid;
  place-items: center;
  position: relative;
  border-radius: 9px;
  overflow: hidden;
  background: #051313;
  box-shadow: 0 8px 20px -10px color-mix(in srgb, var(--color-primary-500) 80%, transparent), inset 0 1px 0 rgba(255, 255, 255, 0.2);
  font-size: 16px;
  font-weight: 800;
}

.brand-mark img {
  display: block;
  width: 100%;
  height: 100%;
  object-fit: cover;
}

.brand-mark::after {
  content: '';
  position: absolute;
  inset: 0;
  z-index: 1;
  border: 1px solid rgba(255, 255, 255, 0.2);
  border-radius: 9px;
  pointer-events: none;
}

.brand-copy {
  min-width: 0;
}

.sidebar.collapsed .brand-copy {
  display: none;
}

.logo {
  margin: 0;
  font-size: 17.5px;
  line-height: 1.2;
  font-weight: 700;
  letter-spacing: -0.025em;
  white-space: nowrap;
  background: linear-gradient(135deg, var(--color-primary-300), var(--color-secondary-400));
  -webkit-background-clip: text;
  background-clip: text;
  -webkit-text-fill-color: transparent;
}

.brand-sub {
  margin-top: 2px;
  font-family: var(--font-family-mono);
  font-size: 9.5px;
  font-weight: 600;
  letter-spacing: 0.16em;
  color: var(--color-text-quaternary);
  line-height: 1.2;
}

/* 分组导航：标签 + 编号，内容仍用 L-Port 的青绿激活态 */
.nav-scroll {
  flex: 1;
  min-height: 0;
  overflow-y: auto;
  overflow-x: hidden;
  padding: 12px 8px 8px;
  scrollbar-width: thin;
}

.nav-group {
  margin-bottom: 12px;
}

.nav-group__label {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 0 10px 6px;
  color: var(--color-text-quaternary);
  font-size: 10px;
  font-weight: 600;
  letter-spacing: 0.12em;
  text-transform: uppercase;
}

.nav-group__code {
  font-family: var(--font-family-mono);
  font-size: 9px;
  letter-spacing: 0.08em;
  color: var(--color-text-disabled);
}

.sidebar.collapsed .nav-group__label {
  display: none;
}

.nav-list {
  display: flex;
  flex-direction: column;
  gap: 1px;
}

.nav-item {
  display: flex;
  align-items: center;
  gap: 10px;
  height: 36px;
  padding: 0 10px;
  color: var(--color-text-tertiary);
  text-decoration: none;
  border-left: 3px solid transparent;
  border-radius: 0 var(--radius-base) var(--radius-base) 0;
  transition: color var(--transition-fast), background var(--transition-fast), border-color var(--transition-fast);
  white-space: nowrap;
  font-size: 13px;
  font-weight: 500;
  position: relative;
  box-sizing: border-box;
}

.nav-item:hover {
  background: color-mix(in srgb, var(--color-primary-500) 5%, transparent);
  color: var(--color-primary-400);
}

.nav-item.active {
  background: color-mix(in srgb, var(--color-primary-500) 10%, transparent);
  color: var(--color-primary-500);
  border-left-color: var(--color-primary-500);
}

.nav-item .icon {
  flex-shrink: 0;
  color: currentColor;
  transition: transform var(--transition-fast);
}

.nav-item:hover .icon {
  transform: scale(1.08);
}

.nav-item.active .icon {
  filter: drop-shadow(0 0 4px var(--color-primary-500));
}

.nav-item .label {
  font-size: 13px;
  font-weight: 500;
  overflow: hidden;
  text-overflow: ellipsis;
}

.sidebar.collapsed .nav-item {
  justify-content: center;
  padding: 0;
  border-left-width: 0;
}

.sidebar.collapsed .nav-item .label {
  display: none;
}

.nav-settings-mobile {
  display: none;
}

.sidebar-foot {
  padding: 8px;
  border-top: 1px solid var(--color-border-primary);
  background: rgba(0, 0, 0, 0.12);
}

.sidebar-foot .nav-item {
  height: 34px;
  border-radius: var(--radius-base);
  border-left-width: 0;
}

.sidebar.collapsed .sidebar-foot .nav-item {
  justify-content: center;
}

.collapse-btn {
  width: 100%;
  height: 32px;
  margin-top: 6px;
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 6px;
  border: 1px solid var(--color-border-primary);
  border-radius: var(--radius-base);
  background: color-mix(in srgb, var(--color-primary-500) 4%, transparent);
  color: var(--color-text-tertiary);
  cursor: pointer;
  transition: color var(--transition-fast), background var(--transition-fast), border-color var(--transition-fast);
}

.collapse-btn:hover {
  color: var(--color-primary-400);
  border-color: var(--color-primary-border);
  background: color-mix(in srgb, var(--color-primary-500) 9%, transparent);
}

.collapse-btn .label {
  font-size: 11px;
}

.sidebar.collapsed .collapse-btn .label {
  display: none;
}

/* 主内容：顶栏固定，内容区独立滚动 */
.main-content {
  flex: 1;
  min-width: 0;
  height: 100vh;
  display: flex;
  flex-direction: column;
  overflow: hidden;
  background: var(--color-bg-primary);
}

.topbar {
  flex: none;
  display: flex;
  align-items: center;
  gap: 12px;
  min-height: 56px;
  margin: 10px 18px 10px;
  padding: 0 16px;
  box-sizing: border-box;
  background: var(--color-bg-glass);
  border: 1px solid var(--color-border-primary);
  border-radius: var(--radius-lg);
  box-shadow: var(--shadow-panel);
  backdrop-filter: blur(var(--blur-md));
  -webkit-backdrop-filter: blur(var(--blur-md));
}

.topbar-ident {
  display: flex;
  align-items: center;
  gap: 11px;
  min-width: 0;
  flex: 0 1 auto;
}

.page-code {
  flex: none;
  padding: 4px 7px;
  border: 1px solid var(--color-primary-border);
  border-radius: var(--radius-sm);
  background: var(--color-primary-soft);
  color: var(--color-primary-400);
  font-family: var(--font-family-mono);
  font-size: 10px;
  font-weight: 600;
  letter-spacing: 0.11em;
  white-space: nowrap;
}

.page-name {
  margin: 0;
  min-width: 0;
  font-size: 17px;
  line-height: 1.25;
  font-weight: 700;
  letter-spacing: -0.01em;
  color: var(--color-text-primary);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.topbar-rule {
  width: 1px;
  height: 22px;
  flex: 0 0 1px;
  background: linear-gradient(180deg, transparent, var(--color-primary-border), transparent);
}

.topbar-ctx {
  margin-left: auto;
  display: flex;
  align-items: center;
  gap: 10px;
  min-width: 0;
}

.ctx-group {
  display: flex;
  align-items: center;
  gap: 6px;
  min-width: 0;
}

.ctx-label {
  font-family: var(--font-family-mono);
  font-size: 9.5px;
  font-weight: 600;
  letter-spacing: 0.1em;
  color: var(--color-text-quaternary);
  white-space: nowrap;
}

.ctx-value {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 5px 8px;
  border: 1px solid var(--color-border-primary);
  border-radius: var(--radius-base);
  background: color-mix(in srgb, var(--color-bg-panel) 70%, transparent);
  color: var(--color-text-secondary);
  font-family: var(--font-family-mono);
  font-size: 10.5px;
  font-weight: 600;
  letter-spacing: 0.04em;
  white-space: nowrap;
}

.ctx-value.mono {
  color: var(--color-primary-400);
  border-color: var(--color-primary-border);
}

.status-dot {
  width: 5px;
  height: 5px;
  border-radius: 50%;
  background: var(--color-success-400);
  box-shadow: 0 0 8px color-mix(in srgb, var(--color-success-400) 65%, transparent);
}

.ctx-divider {
  width: 1px;
  height: 22px;
  flex: 0 0 1px;
  background: var(--color-border-subtle);
}

.content-scroll {
  flex: 1;
  min-height: 0;
  overflow-y: auto;
  overflow-x: hidden;
  scrollbar-gutter: stable;
}

/* 滚动条样式 */
.nav-scroll::-webkit-scrollbar {
  width: 4px;
}

.nav-scroll::-webkit-scrollbar-track {
  background: transparent;
}

.nav-scroll::-webkit-scrollbar-thumb {
  background: color-mix(in srgb, var(--color-primary-500) 20%, transparent);
  border-radius: var(--radius-sm);
}

.nav-scroll::-webkit-scrollbar-thumb:hover {
  background: color-mix(in srgb, var(--color-primary-500) 40%, transparent);
}

/* 移动端：侧栏折叠成顶部横向导航，内容单列，顶栏可换行 */
@media (max-width: 900px) {
  .main-layout {
    display: block;
    height: auto;
    overflow: visible;
  }

  .sidebar,
  .sidebar.collapsed {
    width: 100%;
    height: auto;
    flex-basis: auto;
    border-right: 0;
    border-bottom: 1px solid var(--color-border-primary);
    overflow: visible;
  }

  .brand {
    min-height: 46px;
    padding: 6px 10px;
  }

  .brand-mark {
    width: 28px;
    height: 28px;
    flex-basis: 28px;
    font-size: 14px;
  }

  .brand-sub {
    display: none;
  }

  .sidebar.collapsed .brand-copy {
    display: block;
  }

  .nav-scroll {
    display: flex;
    flex-direction: row;
    align-items: center;
    gap: 4px;
    padding: 2px 6px 7px;
    overflow-x: auto;
    overflow-y: hidden;
  }

  .nav-group {
    display: flex;
    align-items: center;
    margin: 0;
    flex: none;
  }

  .nav-group__label {
    display: none;
  }

  .nav-list {
    flex-direction: row;
    gap: 2px;
  }

  .nav-item,
  .sidebar.collapsed .nav-item {
    height: 32px;
    padding: 0 9px;
    border-left: 0;
    border-bottom: 2px solid transparent;
    border-radius: var(--radius-base);
    justify-content: flex-start;
    gap: 6px;
  }

  .nav-item.active {
    border-bottom-color: var(--color-primary-500);
  }

  .sidebar.collapsed .nav-item .label {
    display: inline-flex;
  }

  .nav-item .label,
  .nav-item .icon {
    display: inline-flex;
  }

  .nav-item .icon {
    width: 15px;
    height: 15px;
  }

  .nav-item .label {
    font-size: 12px;
  }

  .nav-settings-mobile {
    display: flex;
    flex: none;
  }

  .sidebar-foot {
    display: none;
  }

  .main-content {
    height: calc(100dvh - 88px);
    min-height: 0;
    overflow: hidden;
  }

  .topbar {
    flex-wrap: wrap;
    height: auto;
    min-height: 52px;
    margin: 8px 10px 8px;
    padding: 8px 12px;
    gap: 8px;
  }

  .topbar-ident {
    width: 100%;
  }

  .topbar-rule {
    display: none;
  }

  .topbar-ctx {
    width: 100%;
    margin-left: 0;
    justify-content: flex-start;
    flex-wrap: wrap;
  }

  .content-scroll {
    overflow-y: auto;
    overflow-x: hidden;
  }
}

@media (max-width: 560px) {
  .page-name {
    font-size: 15px;
  }

  .page-code {
    font-size: 9.5px;
  }

  .ctx-group {
    flex: 1 1 auto;
  }

  .ctx-label {
    display: none;
  }

  .ctx-value {
    width: 100%;
    justify-content: center;
    padding: 4px 7px;
    font-size: 10px;
  }

  .ctx-divider {
    display: none;
  }

  .topbar-ctx {
    display: grid;
    grid-template-columns: minmax(0, 1fr) minmax(0, 1fr);
    gap: 6px;
  }
}

</style>
