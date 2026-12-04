# PAGE 8: Settings (系统设置)

## 功能概述

系统设置是 L-Port 的配置中心，提供模块化的配置界面，支持 AI 配置、探针管理、主题界面、安全设置和系统配置。

## 核心特性

### 1. 模块化 Tabs
- 🤖 AI 配置 - LLM 提供商、API Key、模型参数
- 🖥️ 探针管理 - GPU 节点配置、局域网扫描
- 🎨 主题界面 - 颜色、字体、动画设置（预留）
- 🔒 安全 - 认证、会话、审计日志（预留）
- ⚙️ 系统 - 模式切换、输出目录、日志级别（预留）

### 2. AI 配置
- 支持多个 AI 提供商（OpenAI、Anthropic、自定义）
- API Key 安全输入（密码模式）
- 模型选择（GPT-4、Claude 3 等）
- Temperature 滑块调节（0-2）
- Token 预算上限（仅云端，防烧钱）
- 启用/禁用开关
- 测试连接功能
- 一键保存

### 3. 探针管理
- 扫描局域网自动发现探针
- 手动添加探针配置
- 探针列表展示（名称、URL、状态）
- 优先级和并发数配置
- 启用/禁用探针
- 编辑和删除操作

### 4. 傻瓜式探针接入
- 一键扫描局域网
- 自动发现活跃的 Connector 实例
- 显示探针版本和 GPU 数量
- 一键纳管到系统

### 5. 精准错误提示
- API Key 错误：HTTP 401
- 网络错误：Network Error
- 连接超时：Timeout
- 详细的错误信息展示

## 目录结构

```
frontend/src/features/settings/
├── SettingsView.vue             # 主视图
├── types.ts                     # TypeScript 类型定义
├── mockData.ts                  # Mock 数据
├── index.ts                     # 模块统一导出
├── README.md                    # 功能说明文档
│
├── components/                  # UI 组件
│   ├── AIConfigPanel.vue       # AI 配置面板
│   ├── ProbeConfigPanel.vue    # 探针配置面板
│   └── index.ts                # 组件导出
│
└── composables/                 # 业务逻辑 Hooks
    ├── useSettings.ts          # 设置逻辑
    └── index.ts                # Composables 导出
```

## 组件说明

### SettingsView.vue
主视图组件，包含：
- Tab 导航（5 个模块）
- Tab 内容区域
- 动态加载对应的配置面板

### AIConfigPanel.vue
AI 配置面板，支持：
- 提供商选择（下拉框）
- API Key 输入（密码模式，可切换显示）
- API Base URL（自定义提供商）
- 模型选择（根据提供商动态变化）
- Temperature 滑块（0-2，带说明）
- Max Tokens 输入
- Token 预算上限（仅云端，防烧钱，本地引擎不适用）
- 启用开关（Toggle）
- 测试连接按钮
- 保存配置按钮

### ProbeConfigPanel.vue
探针配置面板，支持：
- 扫描局域网按钮（带加载状态）
- 手动添加按钮
- 探针列表（卡片式）
- 启用/禁用状态标签
- 编辑和删除按钮
- 空状态提示

## Composables 说明

### useSettings.ts
设置核心逻辑：
- Tab 切换管理
- AI 配置 CRUD
- 探针配置 CRUD
- 主题配置 CRUD
- 安全配置 CRUD
- 系统配置 CRUD
- 测试 AI 连接
- 扫描局域网探针
- 应用主题

## API 接口

### AI 配置

**GET /api/settings/llm**
获取 AI 配置

**POST /api/settings/llm**
保存 AI 配置

**POST /api/settings/llm/test**
测试 AI 连接

### 探针配置

**GET /api/settings/gpu**
获取所有探针配置

**POST /api/settings/gpu**
创建探针配置

**PUT /api/settings/gpu/{id}**
更新探针配置

**DELETE /api/settings/gpu/{id}**
删除探针配置

**POST /api/probes/discover**
扫描局域网探针

### 主题配置

**GET /api/settings/theme**
获取主题配置

**POST /api/settings/theme**
保存主题配置

### 安全配置

**GET /api/settings/security**
获取安全配置

**POST /api/settings/security**
保存安全配置

### 系统配置

**GET /api/settings/system**
获取系统配置

**POST /api/settings/system**
保存系统配置

## 使用示例

```vue
<script setup lang="ts">
import { SettingsView } from '@/features/settings'
</script>

<template>
  <SettingsView />
</template>
```

## 交互流程

1. **AI 配置**
   - 用户选择提供商
   - 输入 API Key
   - 选择模型和参数
   - 点击"测试连接"验证
   - 点击"保存配置"

2. **探针管理**
   - 用户点击"扫描局域网"
   - 系统自动发现探针
   - 用户选择要添加的探针
   - 或手动添加探针配置
   - 配置优先级和并发数
   - 启用/禁用探针

3. **主题配置**
   - 用户选择主题模式
   - 调整颜色和字体
   - 开启/关闭动画
   - 点击保存并应用

## 注意事项

1. **安全性**
   - API Key 使用密码模式输入
   - 不在前端明文存储敏感信息
   - 测试连接时不保存配置

2. **用户体验**
   - 操作即时反馈
   - 错误信息清晰
   - 保存前确认
   - 加载状态显示

3. **扩展性**
   - 主题、安全、系统配置预留
   - 易于添加新的配置项
   - 模块化设计

4. **兼容性**
   - 支持多个 AI 提供商
   - 动态模型列表
   - 自定义 API Base

## 扩展功能（预留）

1. **主题配置**
   - 亮色/暗色/自动模式
   - 自定义主题色
   - 字体大小调节
   - 紧凑模式
   - 动画开关

2. **安全配置**
   - 启用认证
   - 会话超时设置
   - 最大登录尝试次数
   - IP 白名单
   - 审计日志
   - 双因素认证

3. **系统配置**
   - toC/toB 模式切换
   - 输出目录配置
   - 历史记录上限
   - 自动清理天数
   - 遥测开关
   - 日志级别

4. **高级功能**
   - 配置导入/导出
   - 配置版本管理
   - 配置备份/恢复
   - 批量配置探针
