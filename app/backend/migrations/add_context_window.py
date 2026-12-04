"""
数据库迁移脚本：llm_config 表新增 context_window 列 (server 模式 MySQL)

背景 :
LLM 设置页支持常见供应商预设 — 输入 API key 后拉取模型列表并自动匹配
上下文窗口。窗口值落库到新列 context_window (null=未知)。

幂等: information_schema 检查列存在即跳过。
先例: add_token_budget_cap.py (desktop 版同型操作)。
DB-5 合规: 迁移前备份 lport_pre_context_window_20260825_160503.sql。

用法: cd app/backend && python migrations/add_context_window.py
"""
import os
import sys
import re

if sys.platform == 'win32':
    import io
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')

backend_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, backend_dir)

# 与 src/core/config.py 同源装载: 仓库根 config/backend.env 为宿主运行时信源
try:
    from dotenv import load_dotenv  # noqa: PLC0415
    load_dotenv(os.path.join(backend_dir, '..', '..', 'config', 'backend.env'))
except ImportError:
    pass


def get_mysql_config() -> tuple[str, str, str, str, str]:
    """从环境解析 server 模式连接参数 → (host, port, user, password, database)。"""
    url = (
        os.environ.get('SERVER_DATABASE_URL')
        or os.environ.get('DATABASE_URL')
        or ''
    )
    if not url:
        # 兜底: 逐变量拼装 (DB_USER/DB_PASSWORD/DB_NAME)
        return (
            'localhost',
            '3306',
            os.environ.get('DB_USER', 'lport'),
            os.environ.get('DB_PASSWORD', ''),
            os.environ.get('DB_NAME', 'lport'),
        )
    m = re.match(r'mysql\+pymysql://([^:]+):([^@]+)@([^:/]+):?(\d+)?/(\w+)', url)
    if not m:
        raise RuntimeError('SERVER_DATABASE_URL 非 mysql+pymysql://user:pwd@host:port/db 格式')
    user, password, host, port, database = m.group(1), m.group(2), m.group(3), m.group(4) or '3306', m.group(5)
    return host, port, user, password, database


def migrate() -> None:
    import pymysql  # noqa: PLC0415 — 迁移脚本延迟导入

    host, port, user, pwd, name = get_mysql_config()
    print(f'[INFO] 目标: MySQL {user}@{host}:{port}/{name}')

    conn = pymysql.connect(host=host, port=int(port), user=user, password=pwd, database=name)
    try:
        with conn.cursor() as cursor:
            cursor.execute(
                "SELECT COUNT(*) FROM information_schema.columns "
                "WHERE table_schema=%s AND table_name='llm_config' AND column_name='context_window'",
                (name,),
            )
            if cursor.fetchone()[0] > 0:
                print('[SKIP] context_window 列已存在，跳过迁移')
                return

            cursor.execute("SELECT COUNT(*) FROM information_schema.tables WHERE table_schema=%s AND table_name='llm_config'", (name,))
            if cursor.fetchone()[0] == 0:
                print('[SKIP] llm_config 表不存在 (create_all 将建含新列的全表)，跳过迁移')
                return

            print('添加 context_window 列到 llm_config 表...')
            cursor.execute('ALTER TABLE llm_config ADD COLUMN context_window INT NULL DEFAULT NULL COMMENT "模型上下文窗口(token), null=未知"')
            conn.commit()
            print('[OK] 迁移成功！context_window 列已添加（默认 NULL=未知）')
    finally:
        conn.close()


if __name__ == '__main__':
    try:
        migrate()
    except Exception as e:
        print(f'[ERROR] 迁移失败: {e}')
        import traceback
        traceback.print_exc()
        sys.exit(1)
