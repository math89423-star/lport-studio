# 🏭 PAGE 2: 深度工作站 (Advanced Workbench - toB)

## 目录结构

```
frontend/src/features/workbench/
├── WorkbenchView.vue              # 主视图
├── components/
│   ├── TemplateSelector.vue       # 模板选择器
│   ├── ParamEditor.vue            # 参数编辑器（支持批量）
│   ├── TaskQueue.vue              # 任务队列面板
│   ├── ProbeSelector.vue          # 探针选择器（智能路由）
│   ├── ResultGallery.vue          # 结果画廊
│   └── CopilotDrawer.vue          # Copilot 侧边栏（复用或扩展）
├── composables/
│   ├── useTemplateManagement.ts   # 模板管理逻辑
│   ├── useBatchGeneration.ts      # 批量生成逻辑
│   ├── useTaskQueue.ts            # 任务队列管理
│   └── useProbeRouting.ts         # 探针路由逻辑
└── types.ts                       # 类型定义
```

## 功能特性

### 1. 模板选择器 (TemplateSelector)
- 显示所有可用模板（从后端 `/api/templates/catalog` 获取）
- 支持分类筛选、搜索
- 显示模板元信息（显存需求、平均耗时、成功率）
- 卡片式展示，带缩略图

### 2. 参数编辑器 (ParamEditor)
- 动态渲染模板的 exposed_params
- 支持批量参数设置（如批量修改种子）
- 参数预设保存与加载
- 参数验证与智能提示

### 3. 任务队列 (TaskQueue)
- 实时显示任务状态（pending/running/completed/failed）
- 支持任务优先级调整
- 任务进度条与预估剩余时间
- 失败任务重试、取消功能
- 任务详情查看（参数快照、错误日志）

### 4. 探针选择器 (ProbeSelector)
- 显示所有在线探针及其状态
- 实时 VRAM 占用条
- 智能路由模式（Auto）vs 手动指定
- 探针健康状态指示器

### 5. 结果画廊 (ResultGallery)
- 网格式展示生成结果
- 支持多选、批量下载
- 右键菜单（发送至画廊、复制参数、重新生成）
- 失败卡片显示错误原因

### 6. Copilot 侧边栏
- 复用 PAGE 1 的 CopilotDrawer
- 扩展支持批量操作建议
- 工作流优化建议

## 与 PAGE 1 的区别

| 特性 | PAGE 1 (Creative) | PAGE 2 (Workbench) |
|------|-------------------|-------------------|
| 目标用户 | toC 小白用户 | toB 专业用户 |
| 模板选择 | 固定 3 种模式 | 动态加载所有模板 |
| 参数编辑 | 简化表单 | 完整参数编辑器 |
| 任务管理 | 单任务 | 批量任务队列 |
| 探针选择 | 隐藏（默认本地） | 显式选择与路由 |
| 结果展示 | 单图画板 | 网格画廊 |
| 并发能力 | 单任务串行 | 多任务并发 |

## 技术实现要点

### 1. 模板动态加载
```typescript
// composables/useTemplateManagement.ts
const templates = ref<Template[]>([])
const selectedTemplate = ref<Template | null>(null)

async function loadTemplates() {
  const response = await fetch(`${API_BASE}/api/templates/catalog`)
  templates.value = await response.json()
}
```

### 2. 批量任务提交
```typescript
// composables/useBatchGeneration.ts
async function submitBatch(params: ParamValues[], templateId: string, probeId: string) {
  const tasks = params.map(p => ({
    template_id: templateId,
    params: p,
    gpu_id: probeId
  }))
  
  // 批量提交
  for (const task of tasks) {
    await submitTemplateTask(task.template_id, task.params, task.gpu_id)
  }
}
```

### 3. 任务队列轮询
```typescript
// composables/useTaskQueue.ts
const taskQueue = ref<Task[]>([])

function startPolling() {
  setInterval(async () => {
    for (const task of taskQueue.value) {
      if (task.status === 'running') {
        const status = await getTaskStatus(task.id)
        task.progress = status.progress
      }
    }
  }, 1000)
}
```

## 下一步实现计划

1. ✅ 创建目录结构
2. ⏳ 实现 WorkbenchView.vue 主视图
3. ⏳ 实现 TemplateSelector 组件
4. ⏳ 实现 ParamEditor 组件
5. ⏳ 实现 TaskQueue 组件
6. ⏳ 实现 ProbeSelector 组件
7. ⏳ 实现 ResultGallery 组件
8. ⏳ 实现相关 composables
9. ⏳ 路由配置与集成测试
