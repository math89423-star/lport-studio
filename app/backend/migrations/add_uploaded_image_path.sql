-- 添加 uploaded_image_path 字段到 task_logs 表
-- 用于存储上传图片的临时路径

-- SQLite 语法
ALTER TABLE task_logs ADD COLUMN uploaded_image_path VARCHAR(500);

-- 如果使用 MySQL/PostgreSQL，使用以下语法：
-- ALTER TABLE task_logs ADD COLUMN uploaded_image_path VARCHAR(500) DEFAULT NULL;
