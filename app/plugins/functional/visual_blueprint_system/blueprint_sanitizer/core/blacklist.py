"""
blueprint_sanitizer 黑名单词库

四类视觉幻觉黑名单 + 交叉比对关键词。
来源：Qwen-VL 二次元/机甲/复杂设定下的常见通病。
"""

# =============================================================================
# 1. 幽灵道具 (Phantom Props)
# 模型常把反光、衣物褶皱、背景元素错认为实体物件
# =============================================================================

PHANTOM_PROPS_ZH = [
    "黑色手提包", "手提包", "皮包", "背包", "单肩包", "斜挎包",
    "手机", "不明发光体", "发光体", "不明包包", "包包", "包裹",
    "手提箱", "行李箱", "公文包",
]

PHANTOM_PROPS_EN = [
    "black handbag", "handbag", "purse", "leather bag",
    "backpack", "shoulder bag", "crossbody bag",
    "cellphone", "phone", "smartphone",
    "glowing object", "mysterious glow", "unidentified bag",
    "briefcase", "suitcase", "luggage",
]


# =============================================================================
# 2. 穿搭强迫症 (Anatomy & Outfit Forcing)
# 模型看到机甲/小腿线条就强行穿鞋；看到管道就装义肢
# =============================================================================

FOOTWEAR_TERMS_ZH = [
    "高跟鞋", "长靴", "靴子", "短靴", "皮鞋", "运动鞋", "凉鞋",
    "袜子", "长袜", "丝袜", "短袜", "及膝袜",
]

FOOTWEAR_TERMS_EN = [
    "high heels", "heels", "boots", "ankle boots", "leather shoes",
    "sneakers", "sandals", "socks", "stockings", "knee-high socks",
]

PROSTHETIC_TERMS_ZH = [
    "义肢", "机械臂", "机械手", "机械义肢", "金属手臂",
]

PROSTHETIC_TERMS_EN = [
    "prosthetic", "mechanical arm", "robot arm", "cyborg arm",
    "metal arm", "bionic arm",
]

# 赤足/光脚指示词 — 如果叙事中出现这些词，强制剔除 footwear
BAREFOOT_INDICATORS_ZH = [
    "赤足", "光脚", "脚趾", "裸足", "赤脚", "光着脚",
]

BAREFOOT_INDICATORS_EN = [
    "barefoot", "bare foot", "bare feet", "toes",
    "naked feet", "unshod",
]


# =============================================================================
# 3. 多余人称 / 数字幻觉 (Extra Person / Count Hallucination)
# entity_count=1 但 subjects 多了解析出背景雕像/海报/长发/影子
# =============================================================================

# entity_count 叙事的数字提取模式
ENTITY_COUNT_PATTERNS_ZH = [
    (r"(?:只有|仅有|仅有|共[计]?)\s*[一1]\s*(?:个|位|名)", 1),
    (r"(?:只有|仅有|仅有|共[计]?)\s*[二两2]\s*(?:个|位|名)", 2),
    (r"(?:只有|仅有|仅有|共[计]?)\s*[三3]\s*(?:个|位|名)", 3),
    (r"单[一人]|sole\b|single\b|唯一.{0,5}(?:角色|人物|主体)", 1),
]

ENTITY_COUNT_PATTERNS_EN = [
    (r"\bsingle\s+(?:character|subject|figure|person|entity)\b", 1),
    (r"\bone\s+(?:character|subject|figure|person|entity)\b", 1),
    (r"\bonly\s+(?:one|a single)\b", 1),
    (r"\btwo\s+(?:characters?|subjects?|figures?|people|entities?)\b", 2),
    (r"\bthree\s+(?:characters?|subjects?|figures?|people|entities?)\b", 3),
]

# 常见的被误认为人物的背景元素关键词（用于判断是否应该 drop）
BACKGROUND_MISIDENTIFICATION_ZH = [
    "雕像", "海报", "画像", "影子", "倒影", "剪影",
    "人形", "玩偶", "模型", "雕塑",
]


# =============================================================================
# 4. 环境乱入 (Environment Intrusion)
# 把赛博空间发光几何体/森林树隙高光/天空认成人造建筑元素
# =============================================================================

INDOOR_ARCHITECTURE_ZH = [
    "门", "木门", "铁门", "窗户", "窗框", "天花板",
    "墙壁", "砖墙", "地板", "木地板", "瓷砖",
    "吊灯", "壁灯",
]

INDOOR_ARCHITECTURE_EN = [
    "door", "wooden door", "iron door", "window", "window frame",
    "ceiling", "wall", "brick wall", "floor", "wooden floor", "tile",
    "chandelier", "wall lamp",
]

# 非室内场景关键词 — 如果场景命中这些，则剔除室内建筑元素
OUTDOOR_ABSTRACT_SCENE_ZH = [
    "赛博", "废墟", "森林", "野外", "天空", "宇宙", "海洋",
    "水下", "沙漠", "草原", "山地", "虚空", "抽象空间",
    "数字空间", "异空间",
]

OUTDOOR_ABSTRACT_SCENE_EN = [
    "cyber", "ruin", "forest", "outdoor", "sky", "space", "cosmic",
    "ocean", "underwater", "desert", "grassland", "mountain",
    "void", "abstract", "digital space", "alien",
]


# =============================================================================
# 5. SDXL 污染词 (复用 rule_engine.py 黑名单)
# =============================================================================

SDXL_POLLUTION_PATTERNS = [
    "obscured", "covered",
    "blur", "blurred", "blurry",
    "hidden", "unclear",
    "not_blurred", "not_covered", "unobscured",
]

FACE_POLLUTION_ZH = [
    "脸部模糊", "侧脸模糊", "五官虚化", "五官不可辨",
    "面部遮挡", "面部区域模糊", "脸部区域",
]
