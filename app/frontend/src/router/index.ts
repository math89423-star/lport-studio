// src/router/index.ts
import { createRouter, createWebHistory } from 'vue-router'
import { useAppStore } from '../stores/appStore'
import { startProgress, doneProgress } from './progress'

const router = createRouter({
  history: createWebHistory(),
  routes: [
    { path: '/', redirect: '/templates' },
    // /creative 旧入口兼容：生图页已并入模板快速试用
    { path: '/creative', name: 'creative', redirect: (to) => ({ path: '/templates', query: to.query }) },
    // /deconstruct 旧入口兼容：页面拆除，能力保留在后端，后续以技能下沉
    { path: '/deconstruct', redirect: (to) => ({ path: '/templates', query: to.query }) },
    // /art-plan 旧入口兼容：单图执行侧已移交 Anime，L-Port 不再承接直投跑链
    { path: '/art-plan', redirect: (to) => ({ path: '/templates', query: to.query }) },
    // /generate 旧入口兼容：生图页拆除，模板快速试用接手
    { path: '/generate', redirect: (to) => ({ path: '/templates', query: to.query }) },
    { path: '/generate/:tab', redirect: (to) => ({ path: '/templates', query: to.query }) },
    // /prompt 旧入口兼容：提示词管线归 Atelier，L-Port 只保留执行侧
    { path: '/prompt', redirect: (to) => ({ path: '/templates', query: to.query }) },
    // /text 旧入口兼容：文本创作归 Atelier
    { path: '/text/:pageKey', redirect: (to) => ({ path: '/templates', query: to.query }) },
    // /intent-designer 旧入口兼容：创作意图归 Atelier
    { path: '/intent-designer/:intentId', redirect: (to) => ({ path: '/templates', query: to.query }) },
    // /parameter-sheet 旧入口兼容：旧方案参数单并入模板参数，执行面单模型保留
    { path: '/parameter-sheet/:planId', redirect: (to) => ({ path: '/scanner/params', query: { ...to.query, planId: String(to.params.planId) } }) },
    { path: '/workbench', name: 'Workbench', component: () => import('@/features/workbench/WorkbenchView.vue') },
    { path: '/resources', redirect: (to) => ({ path: '/assets', query: to.query }) },
    {
      path: '/assets',
      name: 'Assets',
      component: () => import('@/features/assets/AssetsView.vue'),
      meta: {
        title: '资源管理'
      }
    },
    {
      path: '/library',
      name: 'Library',
      component: () => import('@/features/library/LibraryView.vue'),
      meta: {
        title: '图片素材'
      }
    },
    {
      // 投流素材独立页已删除；旧书签落到资源管理，避免死链。
      path: '/touliu',
      redirect: '/assets',
    },
    {
      path: '/settings',
      name: 'Settings',
      component: () => import('@/features/settings/SettingsView.vue'),
      meta: {
        title: '系统设置'
      }
    },
    {
      path: '/templates',
      name: 'Templates',
      component: () => import('@/features/templates/TemplatesView.vue'),
      meta: {
        title: '模版大盘'
      }
    },
    {
      path: '/scanner',
      redirect: '/scanner/params',
    },
    // /scanner/check 旧入口兼容：ComfyUI 环境预检已移除，只保留模板参数封装
    { path: '/scanner/check', redirect: '/scanner/params' },
    {
      path: '/scanner/params',
      name: 'ScannerParams',
      component: () => import('@/features/scanner/ScannerParamsView.vue'),
      meta: {
        title: '模板参数'
      }
    },
    {
      path: '/cloud-builder',
      name: 'CloudBuilder',
      component: () => import('@/features/cloud-builder/CloudBuilderView.vue'),
      meta: {
        title: '云端参数单创建'
      }
    },
    {
      path: '/pipeline',
      name: 'Pipeline',
      component: () => import('@/features/pipeline/PipelineView.vue'),
      meta: {
        title: '节点化管线编辑器'
      }
    },
    {
      path: '/queue',
      name: 'Queue',
      component: () => import('@/features/queue/QueueView.vue'),
      meta: {
        title: '运行队列'
      }
    },
    {
      path: '/agent',
      name: 'Agent',
      component: () => import('@/features/agent/AgentView.vue'),
      meta: {
        title: '资源管家',
        fullscreen: true
      }
    },
    {
      // 成果编排独立试验页：先与旧的节点化管线并行，验收通过后再替换 /pipeline。
      path: '/outcome',
      name: 'Outcome',
      component: () => import('@/features/outcome/OutcomeView.vue'),
      meta: {
        title: '成果编排'
      }
    },
  ]
})

router.beforeEach(async (to, from, next) => {
  if (from.name) startProgress()
  const appStore = useAppStore()
  await appStore.initSystemMode()
  next()
})

router.afterEach(() => {
  doneProgress()
})

export default router