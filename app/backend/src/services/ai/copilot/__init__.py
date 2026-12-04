# backend/app/services/ai/copilot/__init__.py
"""
AI 副驾服务模块

- ChatService: pipeline / creative 两域共享的只读顾问对话服务
- CopilotSessionService: 会话 CRUD
- SessionAttachmentService: 附件上传/注入 (文档 + VLM 图片描述)
- ConversationSummarizer: 长对话记忆压缩
- CopilotIntentService: 历史意图记录查询 (task_generation 依赖)
"""
