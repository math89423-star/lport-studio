"""Story Text schemas — 执行侧故事文本（发散/成稿/拆镜）。

v0.2: 新增配图输入（垫图 edit_image + 参考图 ref_images + vlm_config_id），
图片由插件经 VLM 描述为文字后注入三段 prompts，不改输出 schema。
"""
from pydantic import BaseModel, Field, field_validator
from typing import Dict, Any, List, Optional


class StoryTextInput(BaseModel):
    """输入 Schema — story_text v0.2"""
    premise_text: str = Field(
        default="",
        description="故事前提/构想原文（可极简，可口语）",
        json_schema_extra={"portType": "text", "format": "textarea"},
    )
    package_json: Dict[str, Any] = Field(
        default_factory=dict,
        description="Suli 交付包（package_id/episode/shots/locks），有则优先按包生产",
        json_schema_extra={"portType": "json"},
    )
    edit_image: Optional[str] = Field(
        default=None,
        description="垫图（edit）：单张改画底图，直接改画用",
        json_schema_extra={"portType": "image", "format": "image_upload"},
    )
    ref_images: List[str] = Field(
        default_factory=list,
        description="参考图（ref）：多张，只看不改（人物/服装/风格参照）",
        json_schema_extra={"portType": "image_array", "format": "image_upload"},
    )
    vlm_config_id: str = Field(
        default="",
        description="VLM 配置（图片分析，留空则复用 LLM 配置）",
        json_schema_extra={"portType": "enum", "options": []},
    )
    mode: str = Field(
        default="full",
        description="diverge=只发散，draft=发散+成稿，split=只拆镜，full=三段全跑",
        json_schema_extra={
            "portType": "enum",
            "options": [
                {"label": "全流程", "value": "full"},
                {"label": "只发散", "value": "diverge"},
                {"label": "发散+成稿", "value": "draft"},
                {"label": "只拆镜", "value": "split"},
            ],
        },
    )
    llm_config_id: str = Field(
        default="",
        description="LLM 配置（空=默认激活配置）",
        json_schema_extra={"portType": "enum", "options": []},
    )

    @field_validator("edit_image", mode="before")
    @classmethod
    def _normalize_edit_image(cls, v: Any) -> Optional[str]:
        """前端图片上传控件存为 {name, path, url, ...} 对象时提 path/url；空串视为无图。"""
        if v is None:
            return None
        if isinstance(v, str):
            return v or None
        if isinstance(v, dict):
            return v.get("path") or v.get("url") or None
        return str(v) if v else None

    @field_validator("ref_images", mode="before")
    @classmethod
    def _normalize_ref_images(cls, v: Any) -> List[str]:
        """单串/对象/列表统一为 URL 字符串列表，空项丢弃（上限 6，前端已限，后端截断兜底）。"""
        if v is None:
            return []
        items = v if isinstance(v, list) else [v]
        out: List[str] = []
        for it in items:
            if isinstance(it, dict):
                it = it.get("path") or it.get("url") or ""
            if isinstance(it, str) and it.strip():
                out.append(it.strip())
            elif it:
                out.append(str(it))
        return out[:6]


class StoryTextOutput(BaseModel):
    """输出 Schema — story_text v0.1（v0.2 未变）"""
    premise_cn: str = Field(
        default="",
        description="定稿梗概（200-400 字中文）",
        json_schema_extra={"portType": "text"},
    )
    beats_json: List[Dict[str, Any]] = Field(
        default_factory=list,
        description="节拍表 [{beat_id, function, text_cn}]",
        json_schema_extra={"portType": "json"},
    )
    script_md: str = Field(
        default="",
        description="剧本正文（场景+动作+对白 Markdown）",
        json_schema_extra={"portType": "text", "format": "textarea"},
    )
    shots_json: List[Dict[str, Any]] = Field(
        default_factory=list,
        description="分镜表 [{shot_id, duty_cn, duration_s, crop, sound_cn, key_text_en}]",
        json_schema_extra={"portType": "json"},
    )
    story_report: Dict[str, Any] = Field(
        default_factory=dict,
        description="过程诊断（引擎/用量/警告，v0.2 起含 images_analyzed/image_descriptions）",
        json_schema_extra={"portType": "json", "defaultPinned": False},
    )
