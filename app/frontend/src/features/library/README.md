# PAGE 6: Library (历史画廊)

## 功能概述

历史画廊是 L-Port 的历史记录管理中心，提供完整的生成历史追溯、参数对比和状态还原功能。

## 核心特性

### 1. 完整状态追溯
- 保存每次生成的完整 JSON 和参数快照
- 支持一键还原到 CREATIVE 页面
- 记录生成时间、模型版本等元数据

### 2. 多选对比矩阵
- 支持勾选多张图像进行参数对比
- 自动标红参数差异
- 二维表格清晰展示变化

### 3. 智能筛选
- 按日期、评分、标签筛选
- 支持收藏夹功能
- 多种排序方式

### 4. 批量操作
- 批量打标签
- 批量导出（ZIP 打包）
- 批量删除

## 目录结构

```
frontend/src/features/library/
├── LibraryView.vue              # 主视图
├── types.ts                     # TypeScript 类型定义
├── mockData.ts                  # Mock 数据
├── index.ts                     # 模块统一导出
├── README.md                    # 功能说明文档
│
├── components/                  # UI 组件
│   ├── HistoryCard.vue         # 历史卡片
│   ├── FilterPanel.vue         # 筛选面板
│   ├── CompareModal.vue        # 对比模态框
│   └── index.ts                # 组件导出
│
└── composables/                 # 业务逻辑 Hooks
    ├── useLibrary.ts           # 画廊逻辑
    ├── useCompare.ts           # 对比逻辑
    └── index.ts                # Composables 导出
```

## 组件说明

### LibraryView.vue
主视图组件，包含：
- 头部统计信息（总数、收藏数、平均评分、总时间）
- 批量操作工具栏
- 筛选面板
- 图像网格
- 分页控件

### HistoryCard.vue
历史卡片组件，支持：
- 图像预览
- 快速操作（收藏、评分、还原、删除）
- 多选模式
- 悬浮显示详细信息

### FilterPanel.vue
筛选面板组件，提供：
- 搜索框（防抖）
- 收藏筛选
- 评分筛选
- 日期范围筛选
- 排序方式选择

### CompareModal.vue
对比模态框组件，展示：
- 多图并排预览
- 参数对比表格
- 差异高亮显示

## Composables 说明

### useLibrary.ts
画廊核心逻辑：
- 数据加载和分页
- 筛选和排序
- 多选管理
- CRUD 操作
- 批量操作

### useCompare.ts
对比功能逻辑：
- 参数差异计算
- 对比模态框状态管理
- 差异高亮逻辑

## API 接口

### GET /api/library/
获取历史记录列表

**Query 参数：**
- `page`: 页码
- `page_size`: 每页数量
- `search`: 搜索关键词
- `is_favorite`: 是否收藏
- `rating`: 最低评分
- `date_from`: 开始日期
- `date_to`: 结束日期
- `sort_by`: 排序字段
- `sort_order`: 排序顺序

**响应：**
```json
{
  "items": [...],
  "total": 100,
  "page": 1,
  "page_size": 20,
  "stats": {
    "total": 100,
    "favorites": 15,
    "avg_rating": 4.2,
    "total_time": 3600
  }
}
```

### POST /api/library/{id}/restore/
还原历史记录到 CREATIVE

**响应：**
```json
{
  "success": true,
  "redirect_url": "/creative?restored=true"
}
```

### PATCH /api/library/{id}/
更新历史记录

**请求体：**
```json
{
  "is_favorite": true,
  "rating": 5,
  "tags": ["赛博朋克", "高质量"]
}
```

### DELETE /api/library/{id}/
删除历史记录

### POST /api/library/batch-export/
批量导出

**请求体：**
```json
{
  "ids": ["id1", "id2", "id3"]
}
```

**响应：**
```json
{
  "download_url": "/downloads/export_20260409.zip"
}
```

## 使用示例

```vue
<script setup lang="ts">
import { LibraryView } from '@/features/library'
</script>

<template>
  <LibraryView />
</template>
```

## 交互流程

1. **浏览历史**
   - 用户进入画廊页面
   - 系统加载历史记录并显示统计信息
   - 用户可通过筛选面板缩小范围

2. **对比参数**
   - 用户勾选多张图像
   - 点击"对比"按钮
   - 系统打开对比模态框，展示参数差异

3. **还原状态**
   - 用户点击卡片上的"还原"按钮
   - 系统跳转到 CREATIVE 页面
   - 自动填充历史参数和 JSON

4. **批量操作**
   - 用户勾选多项
   - 选择批量操作（打标签/导出/删除）
   - 系统执行操作并反馈结果

## 注意事项

1. **性能优化**
   - 图像使用懒加载
   - 搜索使用防抖（300ms）
   - 分页避免一次加载过多数据

2. **数据完整性**
   - 保存完整的 JSON 快照
   - 记录模型版本和环境信息
   - 支持跨版本还原

3. **用户体验**
   - 骨架屏占位
   - 操作即时反馈
   - 确认危险操作（删除）

4. **安全性**
   - 导出文件大小限制
   - 防止路径穿越
   - 用户隔离（toB 模式）
