# PAGE 5: Resources - 资源管理

## 🎯 核心功能

资源台分两层视角：

- **本地资源**：ComfyUI 大模型、LoRA、VAE、ControlNet、放大模型、Embedding、自定义节点
- **云端资源**：各平台 API Key、默认模型、启用状态与额度探测

### 1. 本地资产管理
- **多类型支持**: 大模型、LoRA、VAE、ControlNet、放大模型、Embedding、自定义节点
- **详细信息展示**: 名称、路径、大小、版本、作者、标签等
- **使用统计**: 使用次数、最后使用时间、下载次数

### 2. 智能筛选系统

#### 极客搜索（表达式搜索）
支持高级搜索表达式：
```
type:lora              # 按类型筛选
size<1G                # 文件大小小于 1GB
size>500M              # 文件大小大于 500MB
tag:anime              # 按标签筛选
base:sdxl              # 按基础模型筛选
```

可以组合使用：
```
type:lora size<500M tag:anime    # LoRA 且小于 500MB 且带 anime 标签
```

#### 普通筛选
- 名称搜索（实时搜索，防抖优化）
- 类型多选（复选框）
- 探针筛选（下拉选择）
- 排序方式（名称、大小、使用次数、更新时间）

### 3. 双向依赖图谱
- **查看资产依赖**: 点击资产卡片菜单 → 查看依赖关系
- **依赖可视化**: 
  - 显示当前资产依赖的其他资产
  - 显示哪些模板使用了当前资产
- **防止误删**: 如果资产被模板使用，会显示警告

### 4. 全局视图
- **单探针视图**: 查看单个探针的资产
- **全局视图**: 查看所有探针的资产交叉集
- **跨探针同步**: 一键同步资产到其他探针

### 5. 资产操作
- **查看依赖关系**: 可视化依赖图谱
- **同步到其他探针**: 跨探针资产同步
- **复制路径**: 快速复制文件路径
- **删除资产**: 删除不需要的资产（带确认）

### 6. 分类统计
- **实时统计**: 各类型资产数量和总大小
- **可视化进度条**: 直观显示各类型占比
- **点击筛选**: 点击统计卡片快速筛选该类型

## 🔌 后端 API 需求

### 1. 获取资产列表
```
GET /api/assets/
Query: ?probe_id=xxx (可选)

Response: {
  assets: Asset[],
  categoryStats: AssetCategoryStats[]
}
```

### 2. 获取所有探针的资产
```
GET /api/assets/by-probe/

Response: {
  probes: ProbeAssets[]
}
```

### 3. 获取资产依赖关系
```
GET /api/assets/{assetId}/dependencies/

Response: {
  nodes: DependencyNode[],
  edges: DependencyEdge[]
}
```

### 4. 获取模板依赖关系
```
GET /api/templates/{templateId}/dependencies/

Response: {
  nodes: DependencyNode[],
  edges: DependencyEdge[]
}
```

### 5. 删除资产
```
DELETE /api/assets/{assetId}/

Response: {
  success: boolean
}
```

### 6. 同步资产
```
POST /api/assets/sync/

Body: {
  asset_id: string,
  target_probe_id: string
}

Response: {
  task_id: string
}
```

### 7. 云端资源配置
```
GET    /api/settings/cloud-engine/
POST   /api/settings/cloud-engine/
PUT    /api/settings/cloud-engine/{id}
DELETE /api/settings/cloud-engine/{id}
POST   /api/settings/cloud-engine/activate/{id}
POST   /api/settings/cloud-engine/test
```

列表接口只返回 `api_key_set` 与掩码后的 `api_key`，不返回明文 Key。
`/test` 除连通性外，还返回只读 `quota`：
- OpenAI 兼容：尝试读取 `billing/subscription` 与 `credit_grants`
- NovelAI：读取 `/user/subscription`
- 其他平台：标记 `quota.kind=unavailable`

## 🎨 UI/UX 特性

- **赛博朋克风格**: cyan-500 主色调
- **类型图标**: 每种资产类型有独特的图标和颜色
- **悬浮菜单**: 右键或点击菜单按钮显示操作选项
- **骨架屏加载**: 优雅的加载状态
- **空状态处理**: 友好的空状态提示
- **错误处理**: 清晰的错误提示和重试按钮

## ⚡ 性能优化

- **防抖搜索**: 300ms 延迟，减少不必要的请求
- **表达式解析**: 500ms 延迟，避免频繁解析
- **计算属性缓存**: 筛选结果自动缓存
- **虚拟滚动**: 待实现，用于大量资产列表

---

**最后更新**: 2026-04-09
**版本**: 1.0.0
