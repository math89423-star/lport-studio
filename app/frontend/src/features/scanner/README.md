# 模板参数

把一份 ComfyUI workflow JSON 变成可供模板大盘使用的参数化模板。

页面入口是 `/scanner/params`（侧栏「生产台 → 模板参数」）。它不再是 ComfyUI 环境安检页：环境缺节点、缺模型、插件安装、显存预测这些事情交回 ComfyUI / ComfyUI Manager；L-Port 只负责提取参数、整理模板元信息并发布。

## 目录结构

```
frontend/src/features/scanner/
├── ScannerParamsView.vue          # 页面入口与流程编排
├── components/
│   ├── WorkflowUploader.vue       # 上传 / 粘贴 workflow JSON，加载已有草稿
│   ├── NodeParamSidebar.vue       # 左侧节点树
│   ├── ParamConfigPanel.vue       # 参数暴露、命名、类型、默认值
│   ├── TemplateInfoForm.vue       # 模板名称、分类、封面等元信息
│   └── DraftPanelModal.vue        # 草稿列表
├── composables/
│   ├── useWorkflowScan.ts         # 调用 /api/templates/scan
│   ├── useWorkflowHelpers.ts      # workflow 归一化与节点辅助
│   ├── useParamShaping.ts         # 参数重塑与表单结构
│   └── useTemplatePublish.ts      # 草稿保存、发布、更新
└── types.ts
```

## 流程

1. 上传或粘贴 ComfyUI workflow JSON。
2. 后端 `POST /api/templates/scan` 返回建议暴露参数、节点信息与缺失依赖提示；缺失依赖只作为提示，不再阻塞流程。
3. 在左侧节点树和参数面板里选择要暴露的字段，编辑名称、类型、默认值、分组。
4. 填写模板元信息，保存草稿或直接发布。
5. 已发布模板从模板大盘进入「编辑」时，会带着 `templateId` 回到本页，走同一套参数与元信息编辑流程。

## 与后端的关系

- `POST /api/templates/scan`：扫描 workflow，返回建议参数。
- `POST /api/templates/draft`：保存草稿。
- `POST /api/templates/<template_id>/publish`：发布模板。
- `POST /api/templates/<template_id>/rescan-params`：已发布模板重新提取参数。

ComfyUI 环境是否齐全由用户在本机 ComfyUI 侧确认；本页只保留 `EnvAlignmentService.resolve_missing_node_hint` 返回的安装提示文案，不再提供环境探测、自动 clone 插件或一键对齐接口。
