# backend/app/core/extensions.py
from flask_sqlalchemy import SQLAlchemy

db = SQLAlchemy()

task_queue = None
celery_app = None  # Celery 实例, server 模式下由 make_celery() 赋值