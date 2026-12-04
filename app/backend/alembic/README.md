# Alembic 数据库迁移

## 概述

L-Port 使用 Alembic 进行数据库 schema 和数据迁移管理。

## 常用命令

### 1. 生成新的迁移脚本

**自动生成（推荐）**：
```bash
cd backend
alembic revision --autogenerate -m "描述你的改动"
```

**手动创建**：
```bash
cd backend
alembic revision -m "描述你的改动"
```

### 2. 执行迁移

**升级到最新版本**：
```bash
cd backend
alembic upgrade head
```

**升级到特定版本**：
```bash
cd backend
alembic upgrade <revision_id>
```

### 3. 回滚迁移

**回滚一个版本**：
```bash
cd backend
alembic downgrade -1
```

**回滚到特定版本**：
```bash
cd backend
alembic downgrade <revision_id>
```

**回滚到初始状态**：
```bash
cd backend
alembic downgrade base
```

### 4. 查看迁移历史

**查看当前版本**：
```bash
cd backend
alembic current
```

**查看迁移历史**：
```bash
cd backend
alembic history
```

## 迁移脚本编写指南

### Schema 迁移（表结构变更）

```python
def upgrade() -> None:
    # 添加列
    op.add_column('table_name', sa.Column('new_column', sa.String(50)))
    
    # 删除列
    op.drop_column('table_name', 'old_column')
    
    # 创建表
    op.create_table(
        'new_table',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('name', sa.String(100))
    )
    
    # 删除表
    op.drop_table('old_table')
```

### 数据迁移（JSON 字段更新）

```python
from sqlalchemy import text
import json

def upgrade() -> None:
    conn = op.get_bind()
    
    # 查询数据
    result = conn.execute(text("SELECT id, json_field FROM table_name"))
    
    for row in result:
        record_id = row[0]
        json_str = row[1]
        
        if not json_str:
            continue
        
        try:
            data = json.loads(json_str)
            
            # 修改数据
            data['new_field'] = 'default_value'
            
            # 更新数据库
            updated_json = json.dumps(data, ensure_ascii=False)
            conn.execute(
                text("UPDATE table_name SET json_field = :data WHERE id = :id"),
                {"data": updated_json, "id": record_id}
            )
        except json.JSONDecodeError:
            continue
```

## 注意事项

1. **编码问题**：alembic.ini 中不要使用中文注释，Windows 系统可能出现 GBK 解码错误
2. **表名**：注意 SQLAlchemy 模型的 `__tablename__` 是复数还是单数
3. **测试**：在生产环境执行迁移前，先在开发环境测试
4. **备份**：执行迁移前备份数据库
5. **回滚**：每个 upgrade() 都应该有对应的 downgrade() 实现
6. **迁移失败**：如果迁移失败，可以直接删除数据库文件重新创建（开发环境）

## 已有迁移

- `3fee8ee7d38e`: 初始 schema（空迁移，数据库已存在）
- `07142c18bda9`: 为 exposed_params 添加 semantic_role 和 value_type 字段

## 故障排查

### 问题：UnicodeDecodeError: 'gbk' codec can't decode

**原因**：alembic.ini 中有中文注释

**解决**：删除或替换为英文注释

### 问题：no such table: xxx

**原因**：表名不匹配（单数 vs 复数）

**解决**：检查模型的 `__tablename__` 属性

### 问题：迁移执行失败，数据库处于中间状态

**解决**：
```bash
# 开发环境：直接删除数据库重新创建
rm instance/lport_desktop.db
python run.py  # 重新创建表
alembic stamp head  # 标记为最新版本

# 生产环境：回滚后修复
alembic current
alembic downgrade <previous_revision>
# 修复迁移脚本后重新执行
alembic upgrade head
```
