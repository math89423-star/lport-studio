import { createApp } from 'vue'
import { createPinia } from 'pinia'
import App from './App.vue'
import router from './router'

// 导入全局样式
import './style.css'
import './styles/color-service.css'

// 导入 Naive UI
import naive from 'naive-ui'

// 导入全局基建
import { setupGlobalErrorHandler } from '@/core/utils/errorHandler'
import { createAnnouncer } from '@/utils/accessibility'
import { generateAnimationCSS } from '@/utils/animations'

// 导入全局组件
import ErrorDialog from '@/components/global/ErrorDialog.vue'
import SkeletonFlow from '@/components/global/SkeletonFlow.vue'
import CommandPalette from '@/components/global/CommandPalette.vue'

const app = createApp(App)
const pinia = createPinia()

// 注册 Naive UI
app.use(naive)

// 注册 v-focus 指令（节点卡片内联编辑自动聚焦）
app.directive('focus', { mounted: (el: HTMLElement) => el.focus() })

app.use(pinia)
app.use(router)

// 注册全局组件
app.component('ErrorDialog', ErrorDialog)
app.component('SkeletonFlow', SkeletonFlow)
app.component('CommandPalette', CommandPalette)

// 初始化全局基建
setupGlobalErrorHandler()

// 注入全局动画 CSS
const animationStyle = document.createElement('style')
animationStyle.textContent = generateAnimationCSS()
document.head.appendChild(animationStyle)

// 创建无障碍公告元素
createAnnouncer()

// 初始化 Store
import { useThemeStore } from '@/stores/themeStore'
import { useAppStore } from '@/stores/appStore'
const themeStore = useThemeStore()
themeStore.init()

const appStore = useAppStore()
appStore.initSystemMode()

app.mount('#app')