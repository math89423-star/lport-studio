# PAGE 4: Templates Marketplace - 实现说明

## 已完成的功能模块

### 1. 核心 Composables

#### `useTemplateMarket.ts`
- 模板列表获取与管理
- 多维度筛选系统（分类、难度、显存、标签、搜索）
- 四种排序模式（热度、最新、评分、名称）
- 收藏与评分功能

#### `useQuickTry.ts`
- 快速试用抽屉状态管理
- 表单数据处理
- 任务提交与轮询
- 结果状态追踪

### 2. UI 组件

#### `TemplateCard.vue`
- 响应式卡片设计
- 悬浮操作层（Quick Try + 详情）
- 决策标签系统：
  - 难度标签（新手友好/中级/高级）
  - GPU 兼容性指示器（🟢 8GB / 🟡 12GB / 🔴 16GB+）
- 统计信息展示（评分、使用次数、收藏数）
- 收藏按钮（⭐/☆）

#### `FilterPanel.vue`
- 搜索框（防抖优化）
- 分类筛选（动态分类列表）
- 难度多选（复选框）
- 显存滑块（0-24GB）
- 排序选择器
- 一键重置

#### `QuickTryDrawer.vue`
- 侧滑抽屉（Teleport 实现）
- 动态表单渲染（支持 text/number/select）
- 实时任务状态展示
- 结果预览与下载
- 错误处理与重试

### 3. 主视图

#### `TemplatesView.vue`
- 双视图模式（网格/列表）
- 响应式布局（左侧筛选 + 右侧列表）
- 加载/错误/空状态处理
- 统计信息展示
- 快速试用集成

## 交互流程

### 闪电试用流程
1. 用户点击卡片上的 ⚡ Quick Try 按钮
2. 侧滑抽屉从右侧弹出
3. 展示模板信息 + 简化参数表单
4. 用户填写必填参数
5. 点击"立即生成"提交任务
6. 实时显示生成进度
7. 完成后展示结果图像
8. 支持下载或重新生成

### 筛选流程
1. 左侧面板选择分类/难度/显存
2. 实时更新右侧模板列表
3. 顶部显示筛选统计
4. 支持一键重置

## 后端 API 接口需求

### 1. 获取模板列表
```
GET /api/templates/
Response: {
  templates: TemplateCard[],
  categories: TemplateCategory[]
}
```

### 2. 快速试用提交
```
POST /api/templates/quick-try/
Body: {
  templateId: string,
  params: Record<string, any>
}
Response: {
  task_id: string
}
```

### 3. 任务状态查询
```
GET /api/tasks/{taskId}/status/
Response: {
  status: 'pending' | 'running' | 'completed' | 'failed',
  image_url?: string,
  error?: string
}
```

### 4. 收藏模板
```
POST /api/templates/{templateId}/favorite/
Response: {
  favorites: number
}
```

### 5. 评分模板
```
POST /api/templates/{templateId}/rate/
Body: { rating: number }
Response: {
  rating: number,
  ratingCount: number
}
```

## 待实现功能

1. **模板详情页**：点击"详情"按钮跳转到详细信息页
2. **批量操作**：多选模板进行批量收藏/删除
3. **模板分享**：生成分享链接
4. **模板导出**：导出为 JSON 文件
5. **高级搜索**：支持表达式搜索（如 `type:lora size<1G`）
6. **依赖图谱**：展示模板之间的依赖关系
7. **版本管理**：模板版本历史与回滚

## 样式特点

- 赛博朋克风格（cyan-500 主色调）
- 玻璃态效果（backdrop-blur）
- 流畅动画（hover 缩放、过渡效果）
- 响应式设计（移动端适配）
- 骨架屏加载状态

## 性能优化

- 防抖搜索（300ms）
- 图片懒加载
- 虚拟滚动（待实现，用于大量模板）
- 任务轮询优化（5s 间隔，最多 60 次）
