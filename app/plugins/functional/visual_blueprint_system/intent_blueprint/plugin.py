"""Intent Blueprint Plugin - 叙事文本 → 结构化 IR

职责：纯结构化。输入 narrative_text（已完成发散的叙事文本），
不再承担意图发散职责。发散职责移交前置节点。
输出拆成多片请求再合并 —— 单片输出更小、单次失败只丢一片，各片独立重试；
输出契约不变（SlimBlueprintIR）。
片级独立超时 + 失败片单独重试 + 片结果落盘（data/blueprint_shards/，同意图重跑命中即用）+ 运行留档（_runs/）。
分片按 subject / frame / env / exec 语义归并，墙钟由 max(各片)决定；
含 relationship 维度（要素之间的关系），quality 停止生成（画质栈归各引擎 skill 自持）。

环境变量（都可缺省）：
  INTENT_BLUEPRINT_SHARD_MODE=parallel(默认)|serial
  INTENT_BLUEPRINT_SHARD_TIMEOUT=<秒，默认 320（采样 P95×1.2）>
  INTENT_BLUEPRINT_SHARD_RETRIES=<失败片额外重试次数，默认 1>
  INTENT_BLUEPRINT_SHARD_CACHE=1|0（默认 1）
  INTENT_BLUEPRINT_RUN_ARCHIVE=1|0（默认 1）
  BLUEPRINT_SHARD_DATA_ROOT=<数据根，默认 /app/data>

输出: SlimBlueprintIR（16 维叙事 + key_concepts；quality/other 为兼容位、不再生成）。
"""

from datetime import datetime, timezone
from pydantic import BaseModel, Field
from typing import Dict, Any, List, Optional
import asyncio
import hashlib
import json
import os
import sys
import time
from pathlib import Path

plugins_path = Path(__file__).parent.parent.parent.parent
if str(plugins_path) not in sys.path:
    sys.path.insert(0, str(plugins_path))

from base import PluginBase, PluginMetadata, PluginParameterConfig

try:
    from app.plugins.functional.common.llm.llm_client import LLMClient, DEFAULT_REQUESTED_MAX_TOKENS, detect_tier
except ImportError:
    from functional.common.llm.llm_client import LLMClient, DEFAULT_REQUESTED_MAX_TOKENS, detect_tier

try:
    from app.plugins.functional.common.http_errors import CloudEngineError, ErrorCode
except ImportError:
    from functional.common.http_errors import CloudEngineError, ErrorCode
from .core.skill_loader import SkillLoader
from .core.blueprint_builder import build_ir


# ── 分片 ──
# 15 维一次性输出的单次耗时在云端可达 200~260s，撞满 read_timeout 就整轮作废。
# 按发散 skill 的分组归并成分片：单片输出小、单次失败只丢一片、各自独立重试。
#
# 云端网关对**单次请求时长**有墙，
# 拆法原则：把**推理最重**的单维（lighting）单独成片，其余按语义归并；
# 覆盖维度完全一致（quality/other 仍不分配，由各引擎 skill 自持）。
ALL_DIMS = (
    "character", "body", "clothing", "pose", "expression",
    "composition", "scene", "lighting", "object", "style", "quality",
    "artist", "franchise", "other", "director_notes", "relationship",
)

SHARD_GROUPS = (
    ("subject", ("character", "body", "expression")),
    ("costume_pose", ("clothing", "pose")),
    ("frame", ("composition", "object")),
    ("scene", ("scene",)),
    ("light", ("lighting",)),
    ("exec", ("style", "artist", "franchise", "relationship", "director_notes")),
)

_DIM_CN = {
    "character": "角色身份/数量/关系",
    "body": "体型、发色、瞳色、肤色、身体特征",
    "clothing": "服装、配饰、鞋帽",
    "pose": "姿态、动作、手势、动态",
    "expression": "表情、神态、视线方向",
    "composition": "构图策略、镜头机位、画幅、焦点层级、克制裁剪",
    "scene": "场景环境、空间层次（前/中/后景）、天气、时间",
    "lighting": "光源方向/类型、明暗结构、光影设计、色彩脚本",
    "object": "道具、物品、携带物",
    "style": "渲染风格、线条风格、上色方式、材质表现",
    "quality": "画质要求、精细度（已停止生成：画质栈由各引擎 skill 自持）",
    "artist": "画师/风格引用（硬锁定，原样照抄）",
    "franchise": "角色 IP/系列归属（硬锁定，原样照抄）",
    "other": "无法归入以上维度、但画面必须出现的具体视觉元素（禁放抽象情绪）",
    "director_notes": "情绪命题、视觉主题、张力对比、命题核心",
    "relationship": "关系层：主体与光/环境/情绪之间的关系（不罗列要素，只写关系）",
}


_NON_KC_DIMS = frozenset({"director_notes", "relationship", "quality", "other"})


def resolve_cache_key(seed: str, narrative_text: str) -> str:
    """片缓存主键：优先调用方的「意图指纹」，没给就退回叙事文本哈希（旧行为）。"""
    s = (seed or "").strip()
    if s:
        return hashlib.sha256(s.encode("utf-8")).hexdigest()[:12]
    return hashlib.sha256((narrative_text or "").encode("utf-8")).hexdigest()[:12]


def shard_cache_key(cache_key: str, shard_name: str, dims: tuple,
                    skill_hash: str, model: str, effort: str) -> str:
    """片缓存 key 的唯一算法（纯函数 → 可单测）。

    组成：缓存版本 | 主键 | 片名 | 该片维度 | craft(skill)哈希 | 模型 | effort。
    - 主键：调用方给的「意图指纹」（cache_seed），没给就退回叙事文本哈希；
    - craft 哈希 / 模型 / effort 在 key 里 → 改了 skill 正文或换了模型，旧片自动失效
      （不会拿旧稿糊弄新意图）。
    """
    raw = "|".join([f"v{CACHE_VERSION}", cache_key, shard_name, ",".join(dims),
                    skill_hash, model, effort])
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]


def _build_shard_user_prompt(narrative_text: str, dims: tuple) -> str:
    """构造单片用户提示词：只填本片维度，其余维度保留空串（形状不变→解析零风险）。"""
    dim_lines = "\n".join(f"- {d} — {_DIM_CN.get(d, d)}" for d in dims)
    # key_concepts 的 dimension 是 Literal 枚举，不含 director_notes / relationship / quality / other
    kc_dims = [d for d in dims if d not in _NON_KC_DIMS]
    kc_line = (
        f"key_concepts 只列出 dimension 属于上述维度的概念（dimension 只能取：{', '.join(kc_dims)}）。\n"
        if kc_dims
        else "本片不产出 key_concepts（本片维度均非概念维度），key_concepts 输出空数组 []。\n"
    )
    return (
        "以下是已完成发散的视觉叙事文本，请按要求将其结构化为 SlimBlueprintIR JSON。\n\n"
        "**本次任务被拆片执行，你只负责其中一片。只填写下列维度，其余维度"
        "必须保留同名键、取值一律为空字符串 \"\"（不要补写、不要推测）**：\n"
        f"{dim_lines}\n\n"
        f"{kc_line}"
        "输出必须是纯 JSON 对象（不要 markdown 代码块、不要任何解释文字），"
        "顶层三个字段：meta / dimension_narratives / key_concepts。\n\n"
        "── 叙事文本 ──\n"
        f"{narrative_text}"
    )


# ── 片级预算 · 缓存 · 留档（v3.3）────────────────────────────────────────────
# 片级拆分的全部价值 = 「失败只丢一片」。要让这句成立，必须做到：
#   ① 单片有独立超时（失败更快回笼，不等全局超时）
#   ② 失败片单独重试，已成功片的结果不重跑
#   ③ 片结果落盘保留 → 重跑同一意图时命中即用（这就是服务端的断点续）
# 缓存目录经批准固定为 data/blueprint_shards/（片结果 + _runs/ 运行留档）。
DEFAULT_SHARD_TIMEOUT = 320.0   # 秒；N=30 片采样 P95=269s，取 P95×1.2（INTENT_BLUEPRINT_SHARD_TIMEOUT 可覆盖）
DEFAULT_SHARD_RETRIES = 1       # 失败片额外重试次数；INTENT_BLUEPRINT_SHARD_RETRIES 可覆盖
CACHE_VERSION = 1

# 分片单次输出预算（INTENT_BLUEPRINT_SHARD_MAX_TOKENS 可覆盖）。
# 默认 8192 而非全局 32768：云端网关对**单次生成时长**有墙（opencode Go 免费档实测
# ~120s 断连 "Server disconnected without sending a response"），
# 放开 32768 时模型会一路写下去撞墙；一片 5 维的 JSON 远用不到 8192 token。
DEFAULT_SHARD_MAX_TOKENS = 8192


def _env_float(name: str, default: float) -> float:
    try:
        v = float((os.environ.get(name) or "").strip() or default)
    except (TypeError, ValueError):
        return default
    return v if v > 0 else default


def _env_int(name: str, default: int) -> int:
    try:
        v = int((os.environ.get(name) or "").strip() or default)
    except (TypeError, ValueError):
        return default
    return v if v >= 0 else default


def _env_flag(name: str, default: bool = True) -> bool:
    raw = (os.environ.get(name) or "").strip().lower()
    if not raw:
        return default
    return raw not in ("0", "false", "off", "no")


def _data_root() -> Path:
    """数据根：优先 env，其次容器 /app/data，最后仓库 app/backend/data。"""
    explicit = (os.environ.get("BLUEPRINT_SHARD_DATA_ROOT") or "").strip()
    if explicit:
        return Path(explicit)
    container_root = Path("/app/data")
    if container_root.is_dir():
        return container_root
    return Path(__file__).resolve().parents[5] / "app" / "backend" / "data"


def _shard_cache_dir() -> Path:
    return _data_root() / "blueprint_shards"


def _cache_read(path: Path) -> Optional[Dict[str, Any]]:
    try:
        if path.is_file():
            data = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(data, dict) and isinstance(data.get("ir"), dict):
                return data
    except Exception:
        return None
    return None


def _cache_write(path: Path, payload: Dict[str, Any]) -> None:
    """best-effort 落盘：失败不影响主流程。"""
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
        tmp.replace(path)
    except Exception:
        pass


class IntentBlueprintInput(BaseModel):
    """输入 Schema

    narrative_text 接收已完成发散的叙事文本（来自前置发散节点）。
    纯结构化节点，不承担发散职责。
    """
    narrative_text: str = Field(
        description="已完成发散的叙事文本（来自前置发散节点）",
        json_schema_extra={"portType": "text", "format": "textarea"},
    )
    llm_config_id: str = Field(
        default="",
        description="LLM 配置",
        json_schema_extra={"portType": "enum", "options": []},
    )
    skill_tier: str = Field(
        default="auto",
        description="LLM Skill 选择（auto=自动检测, strong=云端强模型, lite=本地 8B）",
        json_schema_extra={
            "portType": "enum",
            "options": [
                {"label": "自动检测", "value": "auto"},
                {"label": "Director Dev（云端强模型）", "value": "strong"},
                {"label": "Encoder Lite — 8B（本地轻量）", "value": "lite"},
            ],
        },
    )
    cache_seed: str = Field(
        default="",
        description="片缓存种子（留空=按叙事文本哈希）。填入「意图指纹」后，同一意图的片结果跨会话命中，"
                    "失败片补跑不用重跑全部片",
        json_schema_extra={"portType": "text"},
    )


class IntentBlueprintOutput(BaseModel):
    """输出 Schema - SlimBlueprintIR v2.0"""
    visual_blueprint: Dict[str, Any] = Field(
        description="SlimBlueprintIR — 15 维叙事 + key_concepts",
        json_schema_extra={"portType": "json"},
    )
    errors: list = Field(
        default_factory=list,
        description="错误/诊断信息列表。非空时表示 IR 构造失败，visual_blueprint 为占位空 IR",
    )


class IntentBlueprintPlugin(PluginBase):
    def __init__(self):
        super().__init__()
        self.llm_client = LLMClient()
        self.skill_loader = SkillLoader()

    @property
    def metadata(self) -> PluginMetadata:
        return PluginMetadata(
            name="intent_blueprint",
            display_name="意图蓝图 (IR 结构化)",
            version="3.4.0",
            author="L-Port Team",
            description="将已发散的叙事文本结构化为 SlimBlueprintIR（15 维叙事 + key_concepts）。",
            tags=["蓝图", "IR", "结构化", "AI绘画", "VB", "VB_生成"],
            category="plugin",
            role="process",
        )

    def get_input_schema(self) -> type[BaseModel]:
        llm_field = IntentBlueprintInput.model_fields["llm_config_id"]
        if llm_field.json_schema_extra:
            llm_field.json_schema_extra["options"] = self.llm_client.get_llm_config_options()
        llm_field.default = self.llm_client.get_default_llm_config_id()
        return IntentBlueprintInput

    def get_output_schema(self) -> type[BaseModel]:
        return IntentBlueprintOutput

    def get_parameter_config(self) -> Dict[str, PluginParameterConfig]:
        return {
            "narrative_text": PluginParameterConfig(pinnable=True, importance=10, default_pinned=True),
            "llm_config_id": PluginParameterConfig(pinnable=True, importance=9, default_pinned=False),
            "skill_tier": PluginParameterConfig(pinnable=True, importance=2, default_pinned=False, advanced=True),
        }

    async def execute(self, inputs: Dict[str, Any], context: Dict[str, Any]) -> Dict[str, Any]:
        """执行 IR 结构化核心管线 (v3.1 structurer)。

        Pipeline:
        1. 加载 narrative→IR 结构化 skill
        2. 调用 LLM（纯文本，无图像）
        3. IR 构造 + Pydantic 校验（SlimBlueprintIR）
        4. 返回 visual_blueprint (15 dims + key_concepts)
        """
        narrative_text = inputs.get("narrative_text", "")
        llm_config_id = inputs.get("llm_config_id", "")
        language = "zh"  # v1.4: 仅中文，已移除 en 支持
        skill_tier_override = inputs.get("skill_tier", "auto")

        import logging as _logging
        _intent_logger = _logging.getLogger(__name__)

        errors = []

        # Step 1: 校验输入
        if not narrative_text or not narrative_text.strip():
            errors.append("narrative_text 为空")
            return self._error_output(errors)

        # Step 2: 获取 LLM 配置
        try:
            llm_config = self.llm_client.get_llm_config_from_db(llm_config_id)
        except Exception as e:
            errors.append(f"LLM 配置获取失败: {e}")
            return self._error_output(errors)

        # Step 2.5: 检测模型 tier
        tier = skill_tier_override if skill_tier_override != "auto" else detect_tier(llm_config)

        _intent_logger.warning(
            "[intent_blueprint v3.4] ========== 接收输入 ==========\n"
            "  narrative_text(%d chars): %s\n"
            "  llm_config_id: %s | tier: %s",
            len(narrative_text), narrative_text[:200],
            llm_config_id, tier,
        )

        # Step 3: 加载 skill（v3.0: 纯结构化 skill，只用 v2.0）
        try:
            _tier_to_skill_v2 = {
                "strong": "LPORT_NARRATIVE_TO_IR_STRUCTURER_DEV_v2.0",
                "lite": "LPORT_NARRATIVE_TO_IR_STRUCTURER_LITE_v2.0",
            }
            skill_name = _tier_to_skill_v2.get(tier)

            skill_content = self.skill_loader.load_skill(skill_name)

            if skill_content is None:
                errors.append(f"Skill 文件未找到: v2={skill_name}")
                return self._error_output(errors)

            system_prompt = skill_content

        except Exception as e:
            errors.append(f"Skill 加载失败: {e}")
            return self._error_output(errors)

        # ── Step 4: 分片调用 LLM（v3.3：片级超时 + 失败片单独重试 + 片结果缓存）──
        shard_mode = (os.environ.get("INTENT_BLUEPRINT_SHARD_MODE") or "parallel").strip().lower()
        shard_timeout = _env_float("INTENT_BLUEPRINT_SHARD_TIMEOUT", DEFAULT_SHARD_TIMEOUT)
        shard_retries = _env_int("INTENT_BLUEPRINT_SHARD_RETRIES", DEFAULT_SHARD_RETRIES)
        shard_max_tokens = _env_int("INTENT_BLUEPRINT_SHARD_MAX_TOKENS", DEFAULT_SHARD_MAX_TOKENS)
        cache_on = _env_flag("INTENT_BLUEPRINT_SHARD_CACHE", True)
        archive_on = _env_flag("INTENT_BLUEPRINT_RUN_ARCHIVE", True)
        try:
            cache_dir = _shard_cache_dir()
        except Exception:
            cache_dir = None
        _model = str(llm_config.get("model") or "")
        _effort = str(llm_config.get("reasoning_effort") or "")
        # 缓存 key 里带 skill 正文哈希 → craft 一改，旧片结果自动失效（不会拿旧稿糊弄）
        _skill_hash = hashlib.sha256(system_prompt.encode("utf-8")).hexdigest()[:8]
        _narr_hash = hashlib.sha256(narrative_text.encode("utf-8")).hexdigest()[:12]
        # 片缓存主键：优先用调用方给的「意图指纹」（cache_seed），否则退回叙事文本哈希。
        # 为什么需要 seed：叙事文本每次发散都不同（LLM 随机性）→ 按叙事哈希的缓存
        # 只能同一会话内命中，刷新页面就得重跑全部 6 片；按意图指纹则跨会话命中，
        # 失败片补跑只重跑缺的那几片。craft/模型变了仍会失效（skill_hash/_model/_effort 在 key 里）。
        _cache_key = resolve_cache_key(inputs.get("cache_seed") or "", narrative_text)

        def _shard_cache_path(shard_name: str, dims: tuple) -> Optional[Path]:
            if not (cache_on and cache_dir):
                return None
            key = shard_cache_key(_cache_key, shard_name, dims, _skill_hash, _model, _effort)
            return cache_dir / f"{key}.json"

        async def _run_one_shard(shard_name: str, dims: tuple) -> Dict[str, Any]:
            cpath = _shard_cache_path(shard_name, dims)
            if cpath:
                cached = _cache_read(cpath)
                if cached:
                    _intent_logger.warning(
                        "[intent_blueprint v3.4] 分片[%s] 命中缓存 %s（不重跑）", shard_name, cpath.name)
                    return {"shard": shard_name, "dims": dims, "ir": cached.get("ir") or {},
                            "elapsed": 0.0, "attempts": 0, "cached": True}

            attempts = shard_retries + 1
            last_error = ""
            total = 0.0
            for att in range(1, attempts + 1):
                t0 = time.monotonic()
                try:
                    raw_response, truncation_info, _ = await self.llm_client.call_api(
                        llm_config=llm_config,
                        system_prompt=system_prompt,
                        user_prompt=_build_shard_user_prompt(narrative_text, dims),
                        requested_max_tokens=shard_max_tokens,
                        max_retries=1,                # 重试归片级循环管，避免 2×N 叠加
                        read_timeout=shard_timeout,   # 片级超时：失败更快回笼，不等全局
                    )
                    if truncation_info:
                        # 截断≠无效：模型可能生成完整 JSON 后又额外输出说明文字。
                        _intent_logger.warning(
                            "[intent_blueprint v3.4] 分片[%s] 输出截断 (cause=%s)，尝试抢救 JSON...",
                            shard_name, truncation_info.get("cause"))
                    ir_part = build_ir(raw_response, "general", language).model_dump()
                    total += time.monotonic() - t0
                    if cpath:
                        _cache_write(cpath, {
                            "v": CACHE_VERSION, "shard": shard_name, "dims": list(dims),
                            "ir": ir_part, "model": _model, "skill_hash": _skill_hash,
                            "cache_key": _cache_key, "narr_hash": _narr_hash,
                            "ts": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                        })
                    return {"shard": shard_name, "dims": dims, "ir": ir_part,
                            "elapsed": total, "attempts": att}
                except Exception as e:
                    total += time.monotonic() - t0
                    last_error = self._describe_llm_error(e)
                    if att < attempts:
                        _intent_logger.warning(
                            "[intent_blueprint v3.4] 分片[%s] 第 %d/%d 次失败，只重试该片: %s",
                            shard_name, att, attempts, last_error[:200])
            return {"shard": shard_name, "dims": dims, "error": last_error,
                    "elapsed": total, "attempts": attempts}

        if shard_mode == "parallel":
            # 并行：总时长收敛到「最慢一片」而不是三片累加
            shard_runs = list(await asyncio.gather(
                *(_run_one_shard(_n, _d) for _n, _d in SHARD_GROUPS)))
        else:
            shard_runs = []
            for _n, _d in SHARD_GROUPS:
                shard_runs.append(await _run_one_shard(_n, _d))

        _intent_logger.warning(
            "[intent_blueprint v3.4] 分片 mode=%s timeout=%.0fs retries=%d cache=%s | %s",
            shard_mode, shard_timeout, shard_retries, cache_on,
            " | ".join(
                f"{r['shard']}:{'CACHE' if r.get('cached') else ('ERR' if r.get('error') else 'ok')}"
                f"({r['elapsed']:.0f}s×{r['attempts']})"
                for r in shard_runs
            ),
        )

        def _archive(record: Dict[str, Any]) -> None:
            """运行留档（best-effort）：对账用，写失败不影响主流程。"""
            if not (archive_on and cache_dir):
                return
            try:
                rdir = cache_dir / "_runs"
                rdir.mkdir(parents=True, exist_ok=True)
                ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
                (rdir / f"{ts}-{_cache_key}.json").write_text(
                    json.dumps({"ts": ts, "cache_key": _cache_key, "narr_hash": _narr_hash,
                                **record}, ensure_ascii=False), encoding="utf-8")
            except Exception as e:
                _intent_logger.warning("[intent_blueprint v3.4] 运行留档写入失败（忽略）: %s", e)

        def _shard_telemetry() -> List[Dict[str, Any]]:
            return [{"shard": r["shard"],
                     "state": "cached" if r.get("cached") else ("error" if r.get("error") else "ok"),
                     "elapsed_s": round(r["elapsed"], 1),
                     "attempts": r.get("attempts"),
                     "error": (r.get("error") or "")[:300]} for r in shard_runs]

        # ── Step 5: 合并分片 → 完整 IR（v3.2 起）──
        # 只采纳各片被分配的维度与对应 key_concepts；跨片内容一律丢弃（防两片同写一维打架）。
        shard_errors = [f"[分片 {r['shard']}] {r['error']}" for r in shard_runs if r.get("error")]
        merged_cn: Dict[str, str] = {k: "" for k in ALL_DIMS}
        merged_kcs: List[Dict[str, Any]] = []
        for _r in shard_runs:
            if _r.get("error"):
                continue
            _dims_of_shard = _r["dims"]
            _part_dims = _r["ir"].get("dimension_narratives") or {}
            for _k in _dims_of_shard:
                _v = _part_dims.get(_k) or {}
                _cn = (_v.get("cn") or "").strip() if isinstance(_v, dict) else ""
                if _cn and not merged_cn[_k].strip():
                    merged_cn[_k] = _cn
            for _kc in (_r["ir"].get("key_concepts") or []):
                if _kc.get("dimension") in _dims_of_shard:
                    merged_kcs.append({_k2: _v2 for _k2, _v2 in _kc.items() if _v2 is not None})

        # 任一片彻底失败 → 整体判失败：不许拿残片当成品往下走（防静默劣化）
        if shard_errors:
            errors.extend(shard_errors)
            _archive({"outcome": "shard_failed", "mode": shard_mode, "model": _model,
                      "skill_hash": _skill_hash, "narrative_chars": len(narrative_text),
                      "shards": _shard_telemetry(), "errors": errors})
            return self._error_output(errors)

        # 合并结果回喂 build_ir —— repair / 去重 / Pydantic 校验全链路照旧生效
        _merged_payload = {
            "dimension_narratives": {k: {"cn": v} for k, v in merged_cn.items()},
            "key_concepts": merged_kcs,
        }
        try:
            ir = build_ir(json.dumps(_merged_payload, ensure_ascii=False), "general", language)
        except Exception as e:
            errors.append(f"分片合并后 IR 校验失败: {e}")
            _archive({"outcome": "merge_failed", "mode": shard_mode, "model": _model,
                      "skill_hash": _skill_hash, "narrative_chars": len(narrative_text),
                      "shards": _shard_telemetry(), "errors": errors})
            return self._error_output(errors)

        # 各片 concept_id 都从 kc_001 起 → 合并后统一重编 + 按 (维度, 文本) 去重
        _seen_kc: set = set()
        _final_kcs = []
        for _kc in ir.key_concepts:
            _key = (_kc.dimension, _kc.text_cn.strip())
            if _key in _seen_kc:
                continue
            _seen_kc.add(_key)
            _kc.concept_id = f"kc_{len(_final_kcs) + 1:03d}"
            _final_kcs.append(_kc)
        ir.key_concepts = _final_kcs

        # Step 6: 返回
        ir_dict = ir.model_dump()

        # ── P1: 空 IR 校验 ──
        _dim_narratives = ir_dict.get("dimension_narratives", {})
        _non_empty_dims = sum(
            1 for k, v in _dim_narratives.items()
            if isinstance(v, dict) and (v.get("cn", "").strip() or v.get("en", "").strip())
        )
        if _non_empty_dims == 0:
            _intent_logger.error(
                "[intent_blueprint v3.4] 空 IR 检测: 分片合并后所有维度均为空 | 分片结果: %s",
                [(r["shard"], bool(r.get("error")), round(r["elapsed"], 1)) for r in shard_runs],
            )
            errors.append(
                "模型返回了空创作蓝图（分片合并后所有维度为空）。可能原因: "
                "(1) 模型能力不足以生成复杂 JSON；(2) 输出被截断；"
                "(3) 以平铺字符串格式输出维度值而非 {\"cn\": \"...\"} 嵌套对象。"
                "建议: 切更强模型，或减少单片维度数后重试。"
            )
            _archive({"outcome": "empty_ir", "mode": shard_mode, "model": _model,
                      "skill_hash": _skill_hash, "narrative_chars": len(narrative_text),
                      "shards": _shard_telemetry(), "errors": errors})
            return self._error_output(errors)

        _intent_logger.warning(
            "[intent_blueprint v3.4] ========== 输出结果 ==========\n"
            "  key_concepts: %d | non_empty_dims: %d | 分片: %s",
            len(ir_dict.get("key_concepts", [])), _non_empty_dims,
            " | ".join(f"{r['shard']}({r['elapsed']:.0f}s)" for r in shard_runs),
        )
        _archive({"outcome": "ok", "mode": shard_mode, "model": _model,
                  "skill_hash": _skill_hash, "narrative_chars": len(narrative_text),
                  "shards": _shard_telemetry(),
                  "non_empty_dims": _non_empty_dims,
                  "key_concepts": len(ir_dict.get("key_concepts", [])),
                  "visual_blueprint": ir_dict})
        return {
            "visual_blueprint": ir_dict,
        }

    def _describe_llm_error(self, e: Exception) -> str:
        """结构化错误归因：区分外部审核拒绝 vs 技术故障（沿用 v3.1 口径）。"""
        is_moderation = (
            CloudEngineError is not None
            and isinstance(e, CloudEngineError)
            and ErrorCode is not None
            and e.code == ErrorCode.CONTENT_MODERATION
        )
        if is_moderation:
            return (
                f"[外部审核拒绝] 云端模型拒绝了此内容（归因: external_content_moderation）。"
                f"建议: 将 skill_tier 切换为 'lite' 使用本地 8B 无审查模型重试。详情: {e}"
            )
        err_detail = getattr(e, "to_dict", None)
        return f"LLM 调用失败: {err_detail() if callable(err_detail) else str(e)}"

    def _error_output(self, errors: list) -> Dict[str, Any]:
        """构造错误时的占位输出 (SlimBlueprintIR v3.0)。"""
        now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        return {
            "visual_blueprint": {
                "meta": {
                    "source_type": "intent",
                    "task_mode": "general",
                    "language": "zh",
                    "version": "3.0.0",
                    "created_at": now,
                    "producer_node": "intent_blueprint_node",
                },
                "dimension_narratives": {
                    "character": {"cn": ""},
                    "body": {"cn": ""},
                    "clothing": {"cn": ""},
                    "pose": {"cn": ""},
                    "expression": {"cn": ""},
                    "composition": {"cn": ""},
                    "scene": {"cn": ""},
                    "lighting": {"cn": ""},
                    "object": {"cn": ""},
                    "style": {"cn": ""},
                    "quality": {"cn": ""},
                    "artist": {"cn": ""},
                    "franchise": {"cn": ""},
                    "other": {"cn": ""},
                    "director_notes": {"cn": ""},
                },
                "key_concepts": [],
            },
            "errors": errors,
        }


if __name__ == "__main__":
    import asyncio
    import json
    import argparse

    parser = argparse.ArgumentParser()
    parser.add_argument("--json", type=str, help="JSON input")
    args = parser.parse_args()

    if args.json:
        inputs = json.loads(args.json)
        plugin = IntentBlueprintPlugin()
        result = asyncio.run(plugin.execute(inputs, {}))
        print(json.dumps(result, ensure_ascii=False, indent=2))
