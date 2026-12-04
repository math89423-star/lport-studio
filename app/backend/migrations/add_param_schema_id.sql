-- 添加 param_schema_id 列到 workflow_templates 表
-- 这个列用于关联参数面单（ParamSchema）

ALTER TABLE workflow_templates ADD COLUMN param_schema_id INTEGER;

-- 添加外键约束（可选）
-- CREATE INDEX idx_workflow_templates_param_schema_id ON workflow_templates(param_schema_id);
