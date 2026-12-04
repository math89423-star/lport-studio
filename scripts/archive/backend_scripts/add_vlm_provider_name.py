import sqlite3
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'migrations'))
from _db_path import desktop_db_path  # noqa: E402

db_path = str(desktop_db_path())

if not os.path.exists(db_path):
    print("Database file not found:", db_path)
    exit(1)

try:
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()
    cursor.execute("PRAGMA table_info(vlm_configs)")
    columns = [row[1] for row in cursor.fetchall()]
    
    if 'provider_name' in columns:
        print("provider_name column already exists")
    else:
        cursor.execute("ALTER TABLE vlm_configs ADD COLUMN provider_name VARCHAR(100)")
        conn.commit()
        print("Successfully added provider_name column")
    
    conn.close()
except Exception as e:
    print("Error:", e)
    exit(1)
