"""家族翻译插件公共基类 — 7 个 LLM 式 blueprint_to_* 插件共用。

覆盖：anima / cloud / flux / gpt_image / novelai / pony / seedream。
SDXL (blueprint_to_sdxl) 是另一套组装契约
(positive_text_g/l + linter)，不在此基类内。

子类只需声明：PLUGIN_NAME / DISPLAY_NAME / DESCRIPTION / TAGS /
SKILL_NAME / INPUT_MODEL / OUTPUT_MODEL / _build_user_prompt，
外加三档开关：
  REQUESTED_MAX_TOKENS（cloud/pony 1200，其余 1000）
  SUPPORTS_LANGUAGE（pony 无 language 入参 → False）
  SUPPORTS_TASK_TYPE（cloud/flux/pony 无 task_type → False）

注意：SkillLoader() 靠调用栈帧定位 skills 目录，实例化必须留在
各子插件的 __init__ 里（不能搬进基类），子类 __init__ 写法：
    def __init__(self):
        super().__init__()
        self.skill_loader = SkillLoader()
"""

import re
from typing import Dict, Any, List

from base import PluginBase, PluginMetadata, PluginParameterConfig

try:
    from app.plugins.functional.common.llm.llm_client import (
        LLMClient, detect_tier, unwrap_prompt, _LOCAL_PROVIDERS)
except ImportError:
    from functional.common.llm.llm_client import (
        LLMClient, detect_tier, unwrap_prompt, _LOCAL_PROVIDERS)

from .safety import scan_prompt
from .char_prompts import (
    compose_flat_prompt, extract_character_blocks, char_blocks_match_count,
)
from .comic_tiers import prompt_block as _comic_prompt_block, read_tier_from_ir


# ── 输出纪律（统一钉在所有翻译器 system prompt 尾部）─────────────────────────
# 弱指令遵循模型（免费预览档）容易把任务复述/分析过程一起吐出来：这里用
# 「最高优先级 + 反面清单 + 长度上限」三重约束压住，只让它输出提示词正文。
OUTPUT_DISCIPLINE = """## 输出纪律（最高优先级 · 覆盖以上全部规则）

你的回复只允许是**最终提示词正文本身**，且必须包在下面两个标记之间（标记前后不留任何字符）：

<<<PROMPT>>>
（最终提示词正文）
<<<END>>>

绝对禁止出现：
- 任务复述 / 分析过程 / 推理步骤 / 自问自答
- "用户想要…"、"The user wants…"、"让我分析…"、"以下是…"、"根据蓝图…"、"分析 IR 内容"、"我需要…" 类前言
- 先罗列字段清单（导演备注/角色/场景/光影…）再给结论的行文
- Markdown 标题、代码围栏 ```、JSON 包装、致谢、"如有需要请告知" 之类收尾

可以内部思考，但思考**绝不打印**——只输出思考的最终产物。
提示词正文 ≤800 字，禁止把 IR 原文复述进 prompt。"""

OUTPUT_USER_TAIL = ("\n\n【再次强调】只输出 <<<PROMPT>>> 与 <<<END>>> 之间的提示词正文；"
                    "不要任何前言、分析、字段清单、复述或解释。")

# 分角色补充纪律（仅对声明 EMITS_CHARACTER_PROMPTS 的家族追加，钉在 system 尾部）
CHARACTER_PROMPT_DISCIPLINE = """

## 分角色交付（最高优先级 · 覆盖上面的输出形状）

本引擎支持 NovelAI V4+ 的分角色提示词（base prompt + 逐角色 char_captions），
官方用它来减少角色之间的信息串味。所以你必须**分两层**给：

```
<<<PROMPT>>>
（画面层：质量栈 + 人数 tag + 场景 + 光影 + 风格/画师）
<<<END>>>
<<<CHAR>>>
（角色层：角色身份 + 外观 + 服装 + 表情 + 动作/视线）
<<<ENDCHAR>>>
```

- `<<<CHAR>>>` 块**每个角色一块**，可重复多次；块顺序 = 画面顺序（上到下、左到右）。
- **画面里有几个角色就给几块，一个都不能少**（叙事/IR 里出现几组不同的身份+外观组合就是几个角色）。
  **漏一个角色 = 画面里直接少一个人**——宁可多给一块，也不要漏人。
- **两层内容不许重叠**：角色专属 tag 只在 `<<<CHAR>>>` 块里。
- **人数 tag（1girl/2girls/3others）只在 `<<<PROMPT>>>` 块**；
  角色块里只写 `girl`/`boy`/`other`，不带数字。
- 角色块里**不许**出现质量栈、场景、光影、画师 tag。
- 角色之间有互动时，交互 tag 加 `source#`/`target#`/`mutual#` 前缀写在对应角色块里。
- 即使只有一个角色，也必须给一个 `<<<CHAR>>>` 块。
- 每个 `<<<CHAR>>>` 块里可以（也可以不）带两个可选子标记：
  ```
  <<<CHAR>>>
  （角色正文 tag 串）
  <<<NEG>>>
  （该角色专属负向：防肢体崩坏 + 防串味点名）
  <<<ENDNEG>>>
  <<<POS x=0.35 y=0.55>>>
  <<<ENDCHAR>>>
  ```
  - `<<<NEG>>>`：只写**这个人**的真实风险（`bad anatomy, bad hands, missing fingers,
    extra digits, fused fingers, broken limbs` + 另一个人身上、但绝不能长在这人身上的特征）。
    全局通用负向不用你写。分镜没给某人特殊风险就不写这个子块。
  - `<<<POS x y>>>`：只在分镜给了明确站位时写（双人左右/前后、特写人物落点）；
    x/y 是 0–1 相对坐标（V4 会自动对齐到 5x5 网格）。分镜没说站哪就**别写**，
    不写 = 按块顺序让模型自己排。脸在画外、只露半截身体的人，位置写他**可见部分**的落点。
- 只露半截身体的人（常见：只见躯干/手臂入镜、脸在画外）：角色块里**只写可见部位**，
  脸在画外就别写发色瞳色表情；他的 `<<<NEG>>>` 里照样保留防崩 tag，
  但不要写 `cropped`（他就是故意被裁的，写了等于跟分镜打架）。
"""

# ── 叙事优先（有原文时钉在 system prompt 尾部）───────────────────────────────
# 只有 IR 时，翻译器是「没见过原句的转述者」：它只能逐维翻译再拼接，
# 输出必然退化成按维度堆叠的 tag 清单（维度顺序 == 输出顺序），且关系语义全丢。
# 传入叙事原文后，正文基准回到连贯句法，IR 降级为「硬锁 + 查漏表」。
NARRATIVE_FIRST_DISCIPLINE = """## 叙事优先（最高优先级 · 本条覆盖下面所有排序规则）

本次调用除了 IR，还给了你**叙事原文**。两者分工是硬性的：

- **叙事原文 = 正文基准**。先把它读成一句/一段连贯的画面描述，再落成提示词；
  句法上的先后就是画面的视觉层次（谁在前、什么在托着它、光把视线引向哪里）。
- **IR = 约束清单，不是拼装顺序**。它的用途只有两个：
  ① 硬锁（artist / franchise / 服装配色 / 人数 / 体型）不许漂移；
  ② 覆盖率自查（叙事里提到但 IR 有、或反之，不要漏）——**禁止按维度顺序逐条翻译再首尾相接**。
- **关系层必须落地**：IR 的 `relationship` 描述的是要素之间的关系；
  输出的措辞要让这层关系能被看见（例如光"勾住"轮廓、"压"回视线），
  而不是把要素平铺成一串并列 tag。
- 维度名（角色/服装/构图/光影…）**一个都不许出现在输出里**，它们只是内部分类，不是提示词内容。
- 若叙事原文与 IR 冲突，以**叙事原文**为准；IR 里明显多余或抽象的条目直接舍弃。
"""

_WRAP_RE = re.compile(r"<<<\s*PROMPT\s*>>>\s*(.*?)\s*<<<\s*END\s*>>>", re.S)

# 合格提示词的下限/上限与元叙述特征（免费档模型偶发偷懒：只写质量栈就收尾 / 前言泄漏）
_MIN_PROMPT_CHARS = 100
# 上限：skill 要求正文 ≤800 字。实测免费档的「分析泄漏」全部落在 3700–4400 字，
# 而合格正文在 290–610 字；取 2000 字为闸，两侧都留足余量。
_MAX_PROMPT_CHARS = 2000
# 廉价档的输出/异常重试次数（首次之外）；云端付费档恒为 0 次（见 retry_allowed）
_RETRY_ATTEMPTS = 4
_META_HEAD_MARKS = ("让我", "用户想要", "我需要", "我认为", "我将", "以下", "分析 ir", "分析这个",
                    "字段", "导演备注", "无法", "没有提供", "空的蓝图", "用户发来", "翻译任务",
                    "任务描述", "是空的", "提示词正文", "根据上述", "上述",
                    "为空", "无可翻译", "【错误", "缺少", "未能", "未提供", "无有效",
                    "the user", "let me", "i will", "i'll", "here is", "here's",
                    "the provided", "ir blueprint", "ir content", "as an ai",
                    "section is empty", "appears to be empty", "is missing", "seems to be empty",
                    "is empty", "no content", "unable to")
# 正文任意位置都不该出现的元叙述/分析特征（正文里出现即为把任务复述一起吐出来了）
_META_ANY_MARKS = ("the user wants", "the user asked", "let me analyze", "let me carefully",
                   "let me translate", "let me construct", "i need to", "i should ",
                   "key elements", "requirements:", "constraints:", "quality stack:",
                   "分析过程", "约束清单", "根据以上", "让我先", "我来分析", "我需要先",
                   "## ", "```")


def _has_numbered_list(s: str) -> bool:
    """开头是否像编号清单（「1. … 2. …」）——提示词正文几乎不会这么开头，是复述任务的强信号。"""
    head = s[:240]
    return bool(re.search(r"(?m)^\s*1\s*[.、)）]", head)) and bool(re.search(r"(?m)^\s*2\s*[.、)）]", head))


def prompt_acceptable(p: str, max_chars: int = _MAX_PROMPT_CHARS) -> bool:
    """输出是否合格：长度在窗口内、无元叙述特征、不像编号清单/分析文字。

    弱模型（免费档）最常见的失败是「先复述任务再给结论」或「把整段分析当交付」，
    这类泄漏动辄 3000–4500 字，所以上下限 + 特征词三层一起判。

    max_chars：合格长度上限。整页漫画这类**天然长文**交付要放宽
    。
    """
    s = (p or "").strip()
    if len(s) < _MIN_PROMPT_CHARS or len(s) > max_chars:
        return False
    head = s[:300].lower()
    if any(m in head for m in _META_HEAD_MARKS):
        return False
    low = s.lower()
    if any(m in low for m in _META_ANY_MARKS):
        return False
    return not _has_numbered_list(s)


def retry_allowed(llm_config: Dict[str, Any]) -> bool:
    """重试护栏：只有**廉价档**才允许因输出不合格而重试。

    本地引擎（llama / ollama / lmstudio）与名字带 `free` 的免费模型 → 允许重试；
    云端付费配置**一次定生死**，绝不因重试把昂贵调用翻倍（与 token_budget_cap 的
    防烧钱初衷一致）。
    """
    cfg = llm_config or {}
    provider = str(cfg.get("provider") or "").lower()
    model = str(cfg.get("model") or "").lower()
    if provider in _LOCAL_PROVIDERS:
        return True
    return "free" in model


# ── 抢救式抽取：免费档「先分析再给结论」时的兜底 ──────────────────────────────
# 这类泄漏文本通常长 3700–4400 字，但**结论 tag 串就挂在末尾**（实测如此）。
# 与其整轮重试（一次 25–40s × 4 次），不如把它切出来交付：省时间，且交付内容是对的。
_SALVAGE_CHARS = re.compile(r"[a-z0-9 ,.'()\[\]{}:;@|_\-/&*#+!?\u3001-\u303f\uff01-\uff5e]")
_SALVAGE_CJK = re.compile(r"[\u4e00-\u9fff]")
_SALVAGE_MIN_COMMA = 6
# 「tag 串后面紧跟的散句」里若出现这些词，说明还处在分析段落，立刻收手
_SALVAGE_TAIL_BAN = ("must", "should", "need to", "ensure", "constraint", "rule",
                     "according to", "quality stack", "check ", "avoid", "let me",
                     "therefore", "note that", "prompt will", "i'll", "- ")


def _salvage_tag_run(s: str) -> str:
    """从泄漏文本里切出最像提示词的一段（tag 串 + 紧跟的散句）。切不出返回 ""。"""
    lines = (s or "").splitlines()
    best_i, best_key, best_line = -1, (-1, 0), ""
    for i, line in enumerate(lines):
        ln = line.strip()
        if len(ln) < 60 or len(ln) > _MAX_PROMPT_CHARS:
            continue
        if ln.count(",") < _SALVAGE_MIN_COMMA:
            continue
        if any(m in ln.lower() for m in _META_ANY_MARKS):
            continue
        if sum(1 for ch in ln if _SALVAGE_CHARS.match(ch)) / len(ln) < 0.92:
            continue
        # 形如 "here is the prompt: a, b, c" → 砍掉冒号前的杂头
        if ":" in ln:
            tail = ln.rsplit(":", 1)[1].strip()
            if tail.count(",") >= _SALVAGE_MIN_COMMA:
                ln = tail
        key = (ln.count(","), len(ln))
        if key > best_key:
            best_i, best_key, best_line = i, key, ln
    if best_i < 0:
        return ""
    # tag 串后面紧跟的散句（Anima 的 tag+NL 形态）一并带上，最多 6 行，遇分析段落即停
    tail = []
    for line in lines[best_i + 1: best_i + 7]:
        ln = line.strip()
        if not (10 <= len(ln) <= 400):
            break
        low = ln.lower()
        if any(m in low for m in _META_ANY_MARKS) or any(m in low for m in _SALVAGE_TAIL_BAN):
            break
        if ln.endswith(":") or sum(1 for ch in ln if _SALVAGE_CHARS.match(ch)
                                  or _SALVAGE_CJK.match(ch)) / len(ln) < 0.9:
            break
        tail.append(ln)
    return " ".join([best_line] + tail).strip()


def _salvage_or_raw(text: str, max_chars: int = _MAX_PROMPT_CHARS) -> str:
    """合格则原样返回；不合格则尝试抢救出 tag 串；都失败则原样返回，交由上层判不合格。"""
    t = (text or "").strip()
    if not t:
        return ""
    if prompt_acceptable(t, max_chars):
        return t
    salvaged = _salvage_tag_run(t)
    if salvaged and prompt_acceptable(salvaged, max_chars):
        return salvaged
    return t


def extract_wrapped_prompt(raw: str, max_chars: int = _MAX_PROMPT_CHARS) -> str:
    """取出模型回复里的提示词正文。

    1) 优先 <<<PROMPT>>>…<<<END>>> 标记内（输出纪律要求，弱模型也认具体动作指令）；
    2) 只出现前半标记 → 取其后全部（剥掉残留的 END）；
    3) 标记缺失/为空（免费档偶发输出空标记对）→ 剥掉标记字样取全文，再回退
       unwrap_prompt（JSON 单键包装 / 纯文本）。
    每一路都过 `_salvage_or_raw`：整段不合格时尝试从泄漏文本里抢救 tag 串，
    兜底不因格式抖动返回空，也不把整段分析当交付。
    """
    s = (raw or "").strip()
    if not s:
        return ""
    m = _WRAP_RE.search(s)
    if m and m.group(1).strip():
        return _salvage_or_raw(m.group(1), max_chars)
    m2 = re.search(r"<<<\s*PROMPT\s*>>>\s*(.*)", s, re.S)
    if m2:
        body = re.sub(r"<<<\s*END\s*>>>", "", m2.group(1)).strip()
        if body:
            return _salvage_or_raw(body, max_chars)
    cleaned = re.sub(r"<<<\s*(?:PROMPT|END)\s*>>>", " ", s).strip()
    return _salvage_or_raw(unwrap_prompt(cleaned or s), max_chars)


class FamilyTranslatorBase(PluginBase):
    """LLM 式家族翻译插件基类：校验 → skill → LLM → prompt。"""

    # ── 子类必填 ──
    PLUGIN_NAME: str = ""
    DISPLAY_NAME: str = ""
    DESCRIPTION: str = ""
    TAGS: list = ["蓝图", "Translator", "AI绘画", "VB", "VB_翻译"]
    SKILL_NAME: str = ""
    INPUT_MODEL = None
    OUTPUT_MODEL = None

    # ── 三档开关 ──
    REQUESTED_MAX_TOKENS: int = 1000
    SUPPORTS_LANGUAGE: bool = True
    SUPPORTS_TASK_TYPE: bool = True
    # 分角色提示词（NovelAI V4+ Multi-Character Prompting）：
    # 只有声明 True 的家族才解析 <<<CHAR>>> 块并输出 base_prompt/character_prompts。
    EMITS_CHARACTER_PROMPTS: bool = False
    # 合格提示词的长度上限（整页漫画这类天然长交付要放宽，见 _max_prompt_chars）
    MAX_PROMPT_CHARS: int = _MAX_PROMPT_CHARS
    # 输出纪律里的长度提示（与 MAX_PROMPT_CHARS 配套，避免 skill 与基线互相打架）
    PROMPT_LENGTH_HINT: str = "≤800 字"
    # 本家族吃 tag 串还是自然语言（决定漫画水位块给不给 tag）。
    # tag 家族（novelai/pony）= True；自然语言家族（cloud/flux/gpt_image/
    # mango3/seedream/tsubaki/anima）= False。
    PROMPT_FAMILY_USES_TAGS: bool = True

    # ── 白名单（唯一来源；含 edit_base 垫图模式）──
    _ALLOWED_TASK_MODES = frozenset({
        "general", "character_design", "composition_pose",
        "style_reference", "scene_environment", "edit_base",
        "comic",
    })
    _ALLOWED_PROMPT_TASK_TYPES = frozenset({"txt2img", "img2img"})

    # 参数配置全表（按 INPUT_MODEL 实际字段过滤，pony/cloud/flux 自动缺啥少啥）
    _PARAM_TABLE: Dict[str, PluginParameterConfig] = {
        "visual_blueprint": PluginParameterConfig(pinnable=True, importance=10, default_pinned=True),
        "llm_config_id": PluginParameterConfig(pinnable=True, importance=9, default_pinned=False),
        "language": PluginParameterConfig(pinnable=True, importance=7, default_pinned=False),
        "task_mode_override": PluginParameterConfig(pinnable=True, importance=6, default_pinned=False),
        "task_type": PluginParameterConfig(pinnable=True, importance=6, default_pinned=False),
        "enable_post_check": PluginParameterConfig(pinnable=True, importance=4, default_pinned=False),
        "skill_tier": PluginParameterConfig(pinnable=True, importance=2, default_pinned=False, advanced=True),
    }

    def __init__(self):
        super().__init__()
        self.llm_client = LLMClient()
        # self.skill_loader 留给子类实例化（栈帧定位要求，见模块 docstring）

    @property
    def metadata(self) -> PluginMetadata:
        return PluginMetadata(
            name=self.PLUGIN_NAME,
            display_name=self.DISPLAY_NAME,
            version="1.0.0",
            author="L-Port Team",
            description=self.DESCRIPTION,
            tags=list(self.TAGS),
            category="plugin",
            role="process",
        )

    def get_input_schema(self):
        llm_field = self.INPUT_MODEL.model_fields["llm_config_id"]
        if llm_field.json_schema_extra:
            llm_field.json_schema_extra["options"] = self.llm_client.get_llm_config_options()
        llm_field.default = self.llm_client.get_default_llm_config_id()
        return self.INPUT_MODEL

    def get_output_schema(self):
        return self.OUTPUT_MODEL

    def get_parameter_config(self) -> Dict[str, PluginParameterConfig]:
        fields = self.INPUT_MODEL.model_fields
        return {k: v for k, v in self._PARAM_TABLE.items() if k in fields}

    async def execute(self, inputs: Dict[str, Any], context: Dict[str, Any]) -> Dict[str, Any]:
        visual_blueprint = inputs.get("visual_blueprint", {})
        llm_config_id = inputs.get("llm_config_id", "")
        language = inputs.get("language", "zh") if self.SUPPORTS_LANGUAGE else "zh"
        enable_post_check = inputs.get("enable_post_check", True)
        skill_tier_override = inputs.get("skill_tier", "auto")
        if self.SUPPORTS_TASK_TYPE:
            task_type = str(inputs.get("task_type", "txt2img") or "txt2img").lower().strip()
        else:
            task_type = "txt2img"

        task_mode_override = inputs.get("task_mode_override", "").strip()
        ir_task_mode = visual_blueprint.get("meta", {}).get("task_mode", "general")
        effective_task_mode = task_mode_override if task_mode_override else ir_task_mode
        task_mode_overridden = bool(task_mode_override) and task_mode_override != ir_task_mode

        if effective_task_mode not in self._ALLOWED_TASK_MODES:
            raise ValueError(
                f"非法 task_mode: {effective_task_mode!r}，"
                f"允许值: {sorted(self._ALLOWED_TASK_MODES)}"
            )
        if self.SUPPORTS_TASK_TYPE and task_type not in self._ALLOWED_PROMPT_TASK_TYPES:
            raise ValueError(
                f"非法 task_type: {task_type!r}，允许值: {sorted(self._ALLOWED_PROMPT_TASK_TYPES)}"
            )

        if not visual_blueprint:
            return self._error_output("visual_blueprint 为空")

        try:
            llm_config = self.llm_client.get_llm_config_from_db(llm_config_id)
        except Exception as e:
            return self._error_output(f"LLM 配置获取失败: {e}")

        tier = skill_tier_override if skill_tier_override != "auto" else detect_tier(llm_config)

        import logging as _logging
        _logger = _logging.getLogger(__name__)
        _logger.warning(
            f"[{self.PLUGIN_NAME}] ========== 接收输入 ==========\n"
            "  IR keys: %s | task_mode: %s (override: %s) | task_type: %s | language: %s\n"
            "  llm_config_id: %s | tier: %s | enable_post_check: %s",
            list(visual_blueprint.keys()) if isinstance(visual_blueprint, dict) else 'N/A',
            effective_task_mode, task_mode_overridden, task_type, language,
            llm_config_id, tier, enable_post_check,
        )

        try:
            skill_content = self.skill_loader.load_skill(
                self.SKILL_NAME, language if self.SUPPORTS_LANGUAGE else "zh", tier=tier)
            if skill_content is None:
                return self._error_output(f"{self.SKILL_NAME} skill 文件未找到")
            system_prompt = (
                skill_content.replace("{language}", language)
                if self.SUPPORTS_LANGUAGE else skill_content
            )
            max_prompt_chars = self._max_prompt_chars(visual_blueprint, effective_task_mode)
            system_prompt = f"{system_prompt}\n\n{OUTPUT_DISCIPLINE}"
            if self.PROMPT_LENGTH_HINT != "≤800 字":
                system_prompt = system_prompt.replace("≤800 字", self.PROMPT_LENGTH_HINT)
            if self.EMITS_CHARACTER_PROMPTS:
                system_prompt = f"{system_prompt}{CHARACTER_PROMPT_DISCIPLINE}"
        except Exception as e:
            return self._error_output(f"Skill 加载失败: {e}")

        user_prompt = self._build_user_prompt(
            visual_blueprint, language,
            effective_task_mode=effective_task_mode, task_type=task_type,
        )
        # 漫画档位（IR meta.comic_tier 等约定键）：档位/衣物/构图/画风
        # 由代码注入，不指望模型从叙事里自己捞——实测分镜档位与逐格提示词不一致，
        # 就是因为这些约束没进提示词。
        _comic = read_tier_from_ir(visual_blueprint)
        if _comic.get("tier"):
            user_prompt += "\n\n" + _comic_prompt_block(
                _comic["tier"], _comic.get("clothing_level", ""),
                _comic.get("style_base", ""),
                for_tags=self.PROMPT_FAMILY_USES_TAGS,
            )
        # 叙事原文（编排层经 context 传入）：有原文时正文以原文为准，IR 降级为约束清单。
        # 这样翻译器的身份从「没见过原句的转述者」变成「看过原稿的润色者」。
        system_prompt_ir = system_prompt      # 不带「叙事优先」纪律的版本（审核回退时用）
        narrative = ""
        if isinstance(context, dict):
            narrative = str(context.get("narrative_text") or "").strip()
        ir_only_prompt = f"{user_prompt}{OUTPUT_USER_TAIL}"
        if narrative:
            system_prompt = f"{system_prompt}\n\n{NARRATIVE_FIRST_DISCIPLINE}"
            user_prompt = (
                "## 叙事原文（正文基准 · 最高优先）\n"
                f"{narrative[:4000]}\n\n"
                "## IR 约束清单（硬锁 + 查漏；禁止按维度顺序逐条翻译后拼接）\n"
                f"{user_prompt}"
            )
            _logger.warning("[%s] 已注入叙事原文 %d 字（正文以原文为准，IR 仅作约束）",
                            self.PLUGIN_NAME, len(narrative))
        user_prompt = f"{user_prompt}{OUTPUT_USER_TAIL}"

        # 统一尝试循环：廉价档下「调用异常」与「输出不合格」都重试（最多 _RETRY_ATTEMPTS 次）；
        # 云端付费档 attempts=1，一次定生死——护栏与 token_budget_cap 的防烧钱口径一致。
        retry_ok = retry_allowed(llm_config)
        attempts = (_RETRY_ATTEMPTS + 1) if retry_ok else 1
        retry_tail = ("\n\n【上次交付不合格】必须完整交付全部要素"
                      "（人数 / 角色 / 外观绑定 / 服装 / 场景 / 光影 / 构图）："
                      "tag 序列写满 20–40 个 tag，自然语言形态写满 2 句以上，"
                      "不得只写质量词就结束。"
                      + ("\n【角色块必须与人数 tag 一致】画面里出现几个人就给几个 "
                         "<<<CHAR>>> 块，漏一个角色 = 画面里直接少一个人。"
                         if self.EMITS_CHARACTER_PROMPTS else ""))
        # 输入变体：先「叙事原文 + IR」；若始终拿不到合格正文 → 回退「仅 IR」。
        # 回退是降级保交付（原文可能触发云端审核），不是替代：文案要素仍完整，只少一层原文润色。
        variants = ([("叙事+IR", system_prompt, user_prompt)] if narrative
                    else [("IR", system_prompt, user_prompt)])
        if narrative:
            variants.append(("仅IR(回退)", system_prompt_ir, ir_only_prompt))

        best = ""
        best_ok = False
        best_content_ok = False
        last_err = None
        got_any = False
        used_variant = ""
        best_base = ""
        best_chars: List[Dict[str, Any]] = []
        tried = 0  # 实际发起的调用次数（含异常与破例补试），报错口径用它，别拿 attempts 编数
        # 付费档默认一次定生死；但两类**内容缺陷**共享「破例补一次」的池子——
        # 谁先发生谁消费，一个节点最多补一次，不放开门闸。廉价档仍按原 attempts
        # 走（池子只是兜底）：
        #   1) 角色块数与人数 tag 不齐 → 画面必然少人/多人，这张图必重画
        #   2) 正文不合格（太短/只有质量栈/全是复述）→ 整个节点直接失败
        # 审核拒绝与调用异常不进池子：审核是在拒内容本身，多试一次也大概率过不去。
        extra_attempt_allowed = 1

        for v_label, v_system, v_prompt in variants:
            limit = attempts
            _i = 0
            while _i < limit:
                up = v_prompt if _i == 0 else f"{v_prompt}{retry_tail}"
                tried += 1
                try:
                    raw, _, _ = await self.llm_client.call_api(
                        llm_config=llm_config,
                        system_prompt=v_system,
                        user_prompt=up,
                        requested_max_tokens=self._requested_max_tokens(
                            visual_blueprint, effective_task_mode),
                        json_mode=False,
                    )
                except Exception as e:
                    last_err = e
                    retryable = bool(getattr(e, "retryable", False))
                    _code = getattr(e, "code", "")
                    _code = str(getattr(_code, "value", _code) or "")
                    # 审核抖动：廉价档按可重试处理（同一内容第二次常能过）；付费档仍一次定生死，防烧钱
                    if not retryable and retry_ok and "CONTENT_MODERATION" in _code.upper():
                        retryable = True
                        _logger.warning("[%s] 审核拒绝按「可重试」处理（廉价档，抖动概率高）",
                                        self.PLUGIN_NAME)
                    _logger.warning("[%s][%s] 第 %d/%d 次调用异常(retryable=%s): %s",
                                    self.PLUGIN_NAME, v_label, _i + 1, limit, retryable,
                                    str(e)[:180])
                    if not retryable:
                        break
                    _i += 1
                    continue
                got_any = True
                cand = extract_wrapped_prompt(raw, max_prompt_chars)
                cand_chars = (extract_character_blocks(raw)
                              if self.EMITS_CHARACTER_PROMPTS else [])
                # 有角色块时，base + 角色块拼成的扁平提示词才是真正的交付正文；
                # 合格判定必须看拼完的结果（只看 base 会把偏短的 base 误判成不合格）。
                flat = compose_flat_prompt(cand, cand_chars) if cand_chars else cand
                content_ok = prompt_acceptable(flat, max_prompt_chars)
                # 角色块数必须与 base 的人数 tag 对得上：漏一个 = 画面里少一个人。
                # 人数 tag 认不出时（未知）一律放行，不做无根据的拒绝。
                blocks_ok = True
                if self.EMITS_CHARACTER_PROMPTS:
                    blocks_ok = char_blocks_match_count(cand, cand_chars)
                    if not blocks_ok:
                        _logger.warning(
                            "[%s][%s] 第 %d/%d 次: 角色块数(%d)与人数 tag 不一致 → 判不合格重试",
                            self.PLUGIN_NAME, v_label, _i + 1, limit, len(cand_chars),
                        )
                _logger.warning("[%s][%s] 第 %d/%d 次: %d 字(原文 %d 字) | 正文合格=%s 角色块齐=%s | %s",
                                self.PLUGIN_NAME, v_label, _i + 1, limit, len(flat), len(raw),
                                content_ok, blocks_ok, flat[:120].replace("\n", "\\n"))
                if content_ok and blocks_ok:
                    best, best_ok, used_variant = flat, True, v_label
                    best_base = cand if cand_chars else flat
                    best_chars = cand_chars
                    break
                if content_ok and not blocks_ok:
                    # 正文合格但角色块不齐：留作**降级兜底**（重试仍失败时交付它，
                    # 而不是让整个节点失败——那比"少一个角色"更糟）。
                    best_content_ok = True
                    if extra_attempt_allowed > 0 and limit < attempts + 1:
                        extra_attempt_allowed -= 1
                        limit = attempts + 1
                        _logger.warning(
                            "[%s][%s] 角色块缺失属内容缺陷（画面一定少人）→ 破例补一次（付费档只补这一次）",
                            self.PLUGIN_NAME, v_label)
                elif not content_ok and extra_attempt_allowed > 0 and limit < attempts + 1:
                    # 正文不合格（太短/只有质量栈/全是复述）：同为内容缺陷——
                    # 付费档不补这一次，节点直接空。与角色块缺失共享同一个池子：
                    # 谁先发生谁消费，总共只补一次。
                    extra_attempt_allowed -= 1
                    limit = attempts + 1
                    _logger.warning(
                        "[%s][%s] 正文不合格属内容缺陷（节点会直接失败）→ 破例补一次（付费档只补这一次）",
                        self.PLUGIN_NAME, v_label)
                if len(flat) > len(best):
                    best, used_variant = flat, v_label
                    best_base = cand if cand_chars else flat
                    best_chars = cand_chars
                _i += 1
            if best_ok:
                break
            if v_label != variants[-1][0]:
                _logger.warning("[%s] %s 未产出合格正文 → 回退下一输入变体（原文可能触发审核）",
                                self.PLUGIN_NAME, v_label)
        if used_variant.endswith("(回退)"):
            _logger.warning("[%s] 本次交付来自「仅 IR」回退（叙事原文未被消费）", self.PLUGIN_NAME)
        if not got_any and last_err is not None:
            return self._error_output(f"LLM 调用失败: {last_err}")
        if not best.strip():
            return self._error_output(
                f"连续 {tried} 次调用均未产出有效提示词"
                f"（{'廉价档模型抖动，建议稍后重试' if retry_ok else '建议换更稳的配置'}）")
        if not best_ok and best_content_ok:
            # 降级交付：正文合格、只是角色块数与人数 tag 不齐
            # （画面会少人/多人）。宁可交付并告警，也不让节点失败。
            _logger.warning(
                "[%s] 角色块数始终与人数 tag 不一致 → 降级交付（画面可能少人/多人），"
                "请检查该镜的角色描述", self.PLUGIN_NAME)
        elif not best_ok:
            # 所有尝试都只产出「分析/复述/规则清单」——不许把它当交付（与 run-node 的
            # 「降级输出+errors 不得当成功」同口径）。宁可报错，不静默劣化。
            _logger.warning("[%s] %d 次尝试均未产出合格正文（全是复述/分析），按失败返回",
                            self.PLUGIN_NAME, tried)
            return self._error_output(
                f"连续 {tried} 次尝试均只产出分析/复述，未产出合格提示词"
                f"（模型抖动：{'廉价档建议稍后重试或换配置' if retry_ok else '建议换更稳的配置'}）")
        prompt = best
        # 分角色提示词（NovelAI V4+）：base = 场景/风格/质量栈/人数，
        # character_prompts = 逐个角色的描述。扁平 prompt 仍是主交付，
        # 不消费这两个字段的旧链路行为不变。
        base_prompt = (best_base or prompt).strip()
        # 结构化块直出：空 negative/position 的键省略，老格式输出仍是 [{"prompt"}]，
        # 不消费新键的旧链路行为不变；后端 _iter_character_prompts 照单全收。
        character_prompts = []
        for c in best_chars:
            item: Dict[str, Any] = {"prompt": c.get("prompt", "")}
            if c.get("negative"):
                item["negative"] = c["negative"]
            if c.get("position"):
                item["position"] = c["position"]
            character_prompts.append(item)

        # 质量扫描：独立审计，绝不污染 prompt
        safety_report = scan_prompt(prompt, enabled=enable_post_check)

        _logger.warning(
            f"[{self.PLUGIN_NAME}] ========== 输出结果 ==========\n"
            "  prompt(%d chars): %s\n"
            "  base_prompt(%d chars): %s\n"
            "  character_prompts: %d 块\n"
            "  safety: status=%s hits=%s",
            len(prompt), prompt[:200], len(base_prompt), base_prompt[:160],
            len(character_prompts),
            safety_report.get("status", "N/A"), safety_report.get("hits", []),
        )
        return {
            "prompt": prompt,
            "safety_report": safety_report,
            "base_prompt": base_prompt,
            "character_prompts": character_prompts,
            "quality_mode": "standard",
            "negative_mode": "heavy",
        }

    def _build_user_prompt(self, ir: Dict[str, Any], language: str, *,
                           effective_task_mode=None, task_type: str = "txt2img") -> str:
        raise NotImplementedError("子类必须实现 _build_user_prompt（各家族 IR 序列化不同）")

    def _max_prompt_chars(self, ir: Dict[str, Any], task_mode: str) -> int:
        """本次交付的合格长度上限（子类可按交付形态覆写，如整页漫画放宽）。"""
        return self.MAX_PROMPT_CHARS

    def _requested_max_tokens(self, ir: Dict[str, Any], task_mode: str) -> int:
        """本次调用向模型要的输出预算（子类可按交付形态覆写，如整页漫画要更多）。"""
        return self.REQUESTED_MAX_TOKENS

    def _error_output(self, error_msg: str) -> Dict[str, Any]:
        return {
            "prompt": "",
            "safety_report": {
                "source": "translator_post_scan",
                "status": "fail",
                "severity": "fail",
                "hits": [],
                "action": "block",
                "message": f"翻译失败: {error_msg}",
            },
        }
