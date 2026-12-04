-- 添加 models_path 和 custom_nodes_path 字段到 gpu_configs 表
-- 迁移时间: 2026-05-11

ALTER TABLE gpu_configs ADD COLUMN models_path VARCHAR(500);
ALTER TABLE gpu_configs ADD COLUMN custom_nodes_path VARCHAR(500);
