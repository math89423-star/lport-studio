"""
Apply audit fixes for sections A-D to sdxl_visual_glossary.json.
A. ahegao — danbooru_safe fix
B. background — translation/alias/triage fixes
C. material — remove biochem/brand, fix translations, exact-only flags
D. prop — remove IP/brand/non-object, fix translations/aliases, NSFW isolation
"""
import json
import sys
from copy import deepcopy
from collections import Counter

sys.stdout.reconfigure(encoding='utf-8')

GLOSSARY_PATH = 'third/sdxl_assets/glossary/data/sdxl_visual_glossary.json'
QUARANTINE_PATH = 'third/sdxl_assets/glossary/data/sdxl_entity_quarantine.json'

with open(GLOSSARY_PATH, 'r', encoding='utf-8') as f:
    glossary = json.load(f)
with open(QUARANTINE_PATH, 'r', encoding='utf-8') as f:
    quarantine = json.load(f)

# Build lookup
by_en = {e['en']: e for e in glossary}

changes_log = []
quarantine_log = []

def log_change(en, field, old_val, new_val):
    changes_log.append((en, field, str(old_val)[:80], str(new_val)[:80]))

def move_to_quarantine(en, entity_type, reason):
    """Remove from glossary, add to quarantine."""
    if en in by_en:
        entry = by_en.pop(en)
        qe = deepcopy(entry)
        qe['entity_type'] = entity_type
        qe['prompt_policy'] = 'exact_only'
        qe['semantic_recall'] = False
        qe['renderer_auto_use'] = False
        qe['status'] = 'quarantined'
        qe['_quarantine_reason'] = reason
        quarantine.append(qe)
        quarantine_log.append((en, entity_type, reason))

# ===================================================================
# SECTION A: ahegao
# ===================================================================
if 'ahegao' in by_en:
    e = by_en['ahegao']
    e['danbooru_safe'] = False
    e['_audit_note'] = '审计裁定: 可留但需安全隔离。explicit + danbooru_safe=False。不进普通expression召回。'
    log_change('ahegao', 'danbooru_safe', True, False)

# ===================================================================
# SECTION B: background (scene/background)
# ===================================================================

# B1: Remove — not visual/background concept
move_to_quarantine('cameo', 'meta', '审计: 非背景/非视觉样式，是叙事/出演概念')
move_to_quarantine('natu', 'meta', '审计: 疑似截断/错误tag，删除')

# B2: Migrate to correct subcategory
migrations_bg = {
    'bonfire': ('scene', 'setting_detail', '审计: 场景物件/光源，非背景样式'),
    'lamppost': ('object', 'prop', '审计: 场景道具，非背景样式'),
    'power_lines': ('scene', 'setting_detail', '审计: 背景元素，非背景样式'),
    'red_curtains': ('object', 'prop', '审计: 窗帘是道具，非背景样式'),
    'white_curtains': ('object', 'prop', '审计: 窗帘是道具，非背景样式'),
}
for en, (new_cat, new_sub, reason) in migrations_bg.items():
    if en in by_en:
        e = by_en[en]
        old = (e.get('category'), e.get('subcategory'))
        e['category'] = new_cat
        e['subcategory'] = new_sub
        e['_audit_note'] = reason
        log_change(en, 'category/subcategory', str(old), f'{new_cat}/{new_sub}')

# B3: wallpaper — fix rating
if 'wallpaper' in by_en:
    e = by_en['wallpaper']
    if not e.get('rating'):
        e['rating'] = 'sfw'
        log_change('wallpaper', 'rating', '(empty)', 'sfw')
    e['_audit_note'] = '审计: 补rating=sfw。若为电脑壁纸应剔除，若为墙纸可留background pattern。'

# B4: Translation fixes
zh_fixes_bg = {
    'beige_background': {
        'zh_aliases': ['米色背景'],  # was 米色, 米米色背景
        '_audit_note': '审计: 修复alias 米米色背景→米色背景',
    },
    'blue_background': {
        'zh_aliases': ['蓝色背景'],
        '_audit_note': '审计: blue≠light blue, alias改为蓝色背景',
    },
    'green_sky': {
        'zh_aliases': ['绿色天空'],
        '_audit_note': '审计: 删除低质量alias绿天',
    },
    'leaf_background': {
        'zh_gloss': '叶子背景',
        '_audit_note': '审计: 修正机器直译 叶背景→叶子背景',
    },
    'multicolored_background': {
        'zh_gloss': '多色背景',
        'zh_aliases': ['多彩背景'],
        '_audit_note': '审计: 修正gloss 多彩多姿的背景→多色背景',
    },
    'multiple_moons': {
        'zh_gloss': '多个月亮',
        'zh_aliases': ['多个月亮'],
        '_audit_note': '审计: Danbooru语义是多个月亮，非泛卫星',
    },
    'step_and_repeat': {
        'zh_gloss': '重复标志墙',
        'zh_aliases': ['标志墙背景'],
        '_audit_note': '审计: 修正误译 一步一步重复→重复标志墙; step_and_repeat是活动背景板术语',
    },
    'sofmap_background': {
        'zh_gloss': 'Sofmap式背景',
        'zh_aliases': ['Sofmap背景'],
        '_audit_note': '审计: 修正误译 软图背景→Sofmap式背景; 特定商业背景样式，标记exact-only',
    },
    'white_sky': {
        'zh_aliases': ['白色天空'],
        '_audit_note': '审计: 删除不自然alias 白天空',
    },
}
for en, fixes in zh_fixes_bg.items():
    if en in by_en:
        e = by_en[en]
        for k, v in fixes.items():
            if k.startswith('_'):
                e[k] = v
            else:
                old = e.get(k)
                e[k] = v
                log_change(en, k, old, v)

# B5: Alias pollution fixes
alias_fixes_bg = {
    'abstract_background': {'zh_aliases': ['抽象背景']},
    'honeycomb_background': {'zh_aliases': ['蜂窝背景', '蜂巢背景']},
    'halftone_background': {'zh_aliases': ['半色调背景', '网版背景']},
    'sparkle_background': {'zh_aliases': ['闪光背景', '星光背景']},
    'screenshot_background': {'zh_aliases': ['截图背景']},
    'starry_sky_background': {'zh_aliases': ['星空背景']},
    'sunburst_background': {'zh_aliases': ['旭日形背景', '放射线背景']},
}
for en, fixes in alias_fixes_bg.items():
    if en in by_en:
        e = by_en[en]
        old = e.get('zh_aliases', [])
        e['zh_aliases'] = fixes['zh_aliases']
        e.setdefault('_audit_note', '')
        e['_audit_note'] += '; 审计: alias清理，删除过宽裸词'
        log_change(en, 'zh_aliases', old, fixes['zh_aliases'])

# B6: Duplicate handling — dotted/polka_dot distinction
if 'dotted_background' in by_en:
    e = by_en['dotted_background']
    e['zh_aliases'] = ['点状背景', '圆点花纹背景']
    e['_audit_note'] = '审计: dotted=点状背景, polka_dot=波点/圆点背景，区分保留'
    log_change('dotted_background', 'zh_aliases', '(old)', ['点状背景', '圆点花纹背景'])
if 'polka_dot_background' in by_en:
    e = by_en['polka_dot_background']
    e['zh_aliases'] = ['波点背景', '圆点背景']
    e['_audit_note'] = '审计: 与dotted_background区分——polka_dot是波点/圆点图案'
    log_change('polka_dot_background', 'zh_aliases', '(old)', ['波点背景', '圆点背景'])

# ===================================================================
# SECTION C: material (object/material)
# ===================================================================

# C1: Remove — biochemicals, non-visual, artist
material_remove = [
    ('2_fuel_4_ammo_11_steel', 'meta', '审计: 游戏资源组合，非视觉材质'),
    ('butterchalk', 'artist', '审计: 画师名误入材质'),
    ('aspara', 'meta', '审计: 天冬酰胺，生化物非视觉材质'),
    ('bifidus', 'meta', '审计: 双歧杆菌，微生物非视觉材质'),
    ('btraphen', 'meta', '审计: 苯丙氨酸，氨基酸非视觉材质'),
    ('melaton', 'meta', '审计: 褪黑激素，药物/激素非视觉材质'),
    ('h2so4', 'meta', '审计: 硫酸，危险化学品不应进普通视觉词库'),
    ('conductor', 'meta', '审计: 抽象物理属性，非视觉材质'),
]
for en, etype, reason in material_remove:
    move_to_quarantine(en, etype, reason)

# C2: Migrate — mechanical parts, props, surface effects
material_migrations = {
    'clockwork': ('object', 'prop', '审计: 机械结构/装置，非材质'),
    'piston': ('object', 'prop', '审计: 机械部件，非材质'),
    'piston_ring': ('object', 'prop', '审计: 机械部件，非材质'),
    'gold_bar': ('object', 'prop', '审计: 道具金条，非材质'),
    'steel_beam': ('object', 'prop', '审计: 建筑构件，非材质'),
    'rebar': ('object', 'prop', '审计: 螺纹钢构件，非材质'),
    'ironwork': ('object', 'prop', '审计: 铁制品物件集合，非材质'),
    'naked_paint': ('body', 'body_features', '审计: NSFW身体彩绘，非材质; 迁移body/body_features'),
    'paint_stains': ('object', 'prop', '审计: 表面污渍状态，非材质本体'),
    'rust': ('object', 'material', '审计: 锈是表面状态/纹理，保留material但标texture属性'),
    'crystalline': ('style', 'rendering', '审计: 结晶质感是纹理/渲染描述，非具体材质; 迁移style/rendering'),
}
for en, (new_cat, new_sub, reason) in material_migrations.items():
    if en in by_en:
        e = by_en[en]
        old = (e.get('category'), e.get('subcategory'))
        e['category'] = new_cat
        e['subcategory'] = new_sub
        e['_audit_note'] = reason
        log_change(en, 'category/subcategory', str(old), f'{new_cat}/{new_sub}')

# C3: Exact-only — fantasy/IP/suspicious materials
material_exact_only = [
    'dragonmaterial', 'dragonstone', 'ether_core', 'materia',
    'life_fiber', 'sandstar', 'crystalherb',
    'gin_moku', 'ginmu', 'kansou_samehada', 'kenkon_no_washi',
]
for en in material_exact_only:
    if en in by_en:
        e = by_en[en]
        e['_audit_note'] = (e.get('_audit_note', '') + '; 审计: 幻想/IP/专名风险，建议exact-only').strip('; ')

# C4: Translation fixes
zh_fixes_material = {
    'acryl': {
        'zh_aliases': ['亚克力'],
        '_audit_note': '审计: alias 丙烯→亚克力 (丙烯是化学物≠亚克力材质)',
    },
    'cork': {
        'zh_gloss': '软木',
        'zh_aliases': ['软木', '软木材质'],
        '_audit_note': '审计: material取软木，瓶塞是prop',
    },
    'candle_wax': {
        'zh_gloss': '蜡烛蜡质',
        '_audit_note': '审计: 修正 蜡烛蜡→蜡烛蜡质',
    },
    'pearl_(gemstone)': {
        'zh_aliases': ['珍珠'],
        '_audit_note': '审计: alias 珍珠石→珍珠',
    },
    'stone': {
        'zh_gloss': '石材',
        'zh_aliases': ['石头', '石材', '石质'],
        '_audit_note': '审计: 修正生硬alias 石头物质→石材',
    },
    'wooden': {
        'zh_gloss': '木制的',
        'zh_aliases': ['木制', '木质的'],
        '_audit_note': '审计: alias繁体木製→简体木制; wooden与wood语义重叠待后续合并',
    },
    'foam': {
        'zh_aliases': ['泡沫'],
        '_audit_note': '审计: 删除alias 泡泡(会污染bubble)',
    },
    'life_fiber': {
        'zh_aliases': [],
        '_audit_note': '审计: 删除alias 纤维(过宽)。IP风险标记exact-only。',
    },
    'btraphen': {
        'zh_aliases': [],
        '_audit_note': '审计: 删除alias 丙氨酸(与苯丙氨酸非同义)',
    },
    'aspara': {
        'zh_aliases': [],
        '_audit_note': '审计: 删除alias 天冬(过宽且非视觉)',
    },
    'gold_bar': {
        'zh_aliases': ['金条'],
        '_audit_note': '审计: 修正重复alias 金金条→金条; 已迁prop',
    },
}
for en, fixes in zh_fixes_material.items():
    if en in by_en:
        e = by_en[en]
        for k, v in fixes.items():
            if k.startswith('_'):
                e[k] = v
            else:
                old = e.get(k)
                e[k] = v
                log_change(en, k, old, v)

# ===================================================================
# SECTION D: prop (object/prop)
# ===================================================================

# D1: Brand/platform — move to quarantine
brand_removals = [
    ('adidas', 'brand', '审计: 品牌，非普通prop'),
    ('asahi_breweries', 'brand', '审计: 品牌/公司'),
    ('facebook', 'platform', '审计: 平台/Logo'),
    ('facebook_logo', 'platform', '审计: 平台Logo'),
    ('youtube_creator_award', 'platform', '审计: 平台奖牌'),
    ('nasa_logo', 'brand', '审计: 机构logo'),
    ('kobeya', 'brand', '审计: 品牌'),
    ('kobe_shinbun', 'brand', '审计: 出版物专名'),
    ('megami_magazine', 'brand', '审计: 杂志专名'),
    ('animage', 'brand', '审计: 出版物专名'),
    ('animedia', 'brand', '审计: 出版物专名'),
    ('figma', 'brand', '审计: 商品线/品牌'),
    ('fumo_(doll)', 'character', '审计: 东方相关商品名'),
    ('ikea_shark', 'brand', '审计: 品牌商品'),
    ('waterring', 'artist', '审计: 画师名误入prop'),
]
for en, etype, reason in brand_removals:
    move_to_quarantine(en, etype, reason)

# D2: IP props — move to quarantine
ip_props = [
    ('book_of_the_azure_sky', 'franchise', '审计: 专属IP道具'),
    ('build_driver', 'franchise', '审计: 假面骑士专属道具'),
    ('clow_card', 'franchise', '审计: 库洛牌IP道具'),
    ('digivice', 'franchise', '审计: 数码暴龙机IP道具'),
    ('dive_ball', 'franchise', '审计: 宝可梦IP道具'),
    ('dusk_ball', 'franchise', '审计: 宝可梦IP道具'),
    ('premier_ball', 'franchise', '审计: 宝可梦IP道具'),
    ('master_ball', 'franchise', '审计: 宝可梦IP道具'),
    ('waist_poke_ball', 'franchise', '审计: 宝可梦IP道具'),
    ('throwing_poke_ball', 'franchise', '审计: 宝可梦IP道具'),
    ('dynamax_band', 'franchise', '审计: 宝可梦IP道具'),
    ('evolutionary_stone', 'franchise', '审计: 宝可梦IP风险'),
    ('kamisato_clan_(emblem)', 'franchise', '审计: 原神IP标志'),
    ('konohagakure_symbol', 'franchise', '审计: 火影IP标志'),
    ('penguin_logistics_logo', 'franchise', '审计: 明日方舟IP'),
    ('rhine_lab_logo', 'franchise', '审计: 明日方舟IP'),
    ('rhodes_island_logo', 'franchise', '审计: 明日方舟IP'),
    ('lungmen_dollar', 'franchise', '审计: 明日方舟IP'),
    ('maboroshi_no_ginzuishou', 'franchise', '审计: 美少女战士IP'),
    ('madoka_runes', 'franchise', '审计: 魔法少女小圆IP'),
    ('soul_gem', 'franchise', '审计: 魔法少女小圆IP'),
    ('master_spark', 'franchise', '审计: 东方IP技能/效果'),
    ('moriya\'s_iron_rings', 'franchise', '审计: 东方/专名风险'),
    ('super_mushroom', 'franchise', '审计: 马里奥IP'),
    ('warp_pipe', 'franchise', '审计: 马里奥IP'),
    ('symphogear_pendant', 'franchise', '审计: symhogear IP道具'),
    ('three-dimensional_maneuver_gear', 'franchise', '审计: 进击的巨人IP'),
    ('tome_of_the_night_sky', 'franchise', '审计: 魔法少女奈叶IP'),
    ('tinker_bell', 'character', '审计: 角色/迪士尼实体'),
    ('primogem', 'franchise', '审计: 原神货币/资源'),
    ('ring_fit_adventure', 'franchise', '审计: 游戏标题，非prop'),
]
for en, etype, reason in ip_props:
    move_to_quarantine(en, etype, reason)

# D3: Non-objects / abstract concepts — remove
non_objects = [
    ('adapted_object', 'meta', '审计: 抽象概念'),
    ('adrenaline!!!', 'meta', '审计: 生理/作品名风险'),
    ('article', 'meta', '审计: 非道具'),
    ('bail', 'meta', '审计: 非视觉道具'),
    ('core', 'meta', '审计: 过抽象'),
    ('model', 'meta', '审计: 非视觉物件'),
    ('miniature', 'meta', '审计: 尺寸/风格描述，非prop'),
    ('mundane_utility', 'meta', '审计: 泛概念'),
    ('lost_technology', 'meta', '审计: 抽象概念'),
    ('power-up', 'meta', '审计: 游戏机制'),
    ('pactio', 'meta', '审计: 抽象/专名'),
    ('pages', 'meta', '审计: 属性非物件'),
    ('stake', 'meta', '审计: 非道具(股票/股份)'),
    ('staple', 'meta', '审计: 非道具(主食)，若是订书钉另建'),
    ('stocks', 'meta', '审计: 非道具(股票)'),
    ('target', 'meta', '审计: 抽象概念，若是靶子应改target_board'),
    ('treasure', 'meta', '审计: 泛概念'),
    ('relationship_graph', 'meta', '审计: 图表类非prop'),
]
for en, etype, reason in non_objects:
    move_to_quarantine(en, etype, reason)

# D4: Action/state tags — migrate to proper category
action_migrations = {
    'holding_butterfly_net': ('pose', 'action', '审计: 动作+物件，非物件本体'),
    'holding_handcuffs': ('pose', 'action', '审计: 动作+物件'),
    'in_bucket': ('pose', 'body_pose', '审计: 位置状态'),
    'sitting_on_pillow': ('pose', 'body_pose', '审计: 姿势/接触关系'),
    'under_umbrella': ('composition', 'camera_angle', '审计: 空间关系'),
    'unworn_backpack': ('clothing', 'clothing_state', '审计: 状态标签'),
    'unworn_bag': ('clothing', 'clothing_state', '审计: 状态标签'),
    'towel_on_legs': ('pose', 'body_pose', '审计: 物件+位置状态'),
    'towel_on_one_shoulder': ('pose', 'body_pose', '审计: 物件+位置状态'),
    'sign_around_neck': ('pose', 'action', '审计: 挂在脖子上的牌子，动作/状态'),
    'open_bag': ('object', 'prop', '审计: 保留prop但标object_state语义'),
    'open_box': ('object', 'prop', '审计: 保留prop但标object_state语义'),
    'open_book': ('object', 'prop', '审计: 保留prop但标object_state语义'),
}
for en, (new_cat, new_sub, reason) in action_migrations.items():
    if en in by_en:
        e = by_en[en]
        old = (e.get('category'), e.get('subcategory'))
        e['category'] = new_cat
        e['subcategory'] = new_sub
        e['_audit_note'] = reason
        log_change(en, 'category/subcategory', str(old), f'{new_cat}/{new_sub}')

# D5: Translation errors
zh_fixes_prop = {
    'star': {
        'zh_gloss': '星星/星形符号',
        'zh_aliases': ['星星', '星形', '星形符号'],
        '_audit_note': '审计: 修正完全错译 七分裤→星星/星形符号',
    },
    'sotoba': {
        'zh_gloss': '卒塔婆/墓牌',
        'zh_aliases': ['卒塔婆', '墓牌', '木制墓牌'],
        '_audit_note': '审计: 修正错译 荞麦面→卒塔婆/墓牌; sotoba是日式木制墓牌',
    },
    'spool': {
        'zh_gloss': '线轴/卷轴',
        'zh_aliases': ['线轴', '卷轴'],
        '_audit_note': '审计: 修正错译 阀芯→线轴/卷轴',
    },
    'spork': {
        'zh_gloss': '叉勺',
        'zh_aliases': ['叉勺'],
        '_audit_note': '审计: 修正 叉子→叉勺(spork=fork+spoon)',
    },
    'tetrapod': {
        'zh_gloss': '消波块/四脚消波块',
        'zh_aliases': ['消波块', '四脚消波块'],
        '_audit_note': '审计: 修正误译 四足动物→消波块; 待核验Danbooru语境',
    },
    'ship\'s_wheel': {
        'zh_gloss': '船舵/舵轮',
        'zh_aliases': ['船舵', '舵轮'],
        '_audit_note': '审计: 修正误译 轮子→船舵/舵轮',
    },
    'no_symbol': {
        'zh_gloss': '禁止符号',
        'zh_aliases': ['禁止符号', '禁止标志', '🚫符号'],
        '_audit_note': '审计: 修正 无符号→禁止符号',
    },
    'nobori': {
        'zh_gloss': '日式竖旗/幟旗',
        'zh_aliases': ['日式竖旗', '幟旗', '长条旗'],
        '_audit_note': '审计: 修正音译 诺博里→日式竖旗',
    },
    'oonusa': {
        'zh_gloss': '大幣/神道祓串',
        'zh_aliases': ['大幣', '祓串', '神道法器'],
        '_audit_note': '审计: 修正音译 欧努萨→大幣/神道祓串; 待核验',
    },
    'shichirin': {
        'zh_gloss': '七轮炉/日式炭炉',
        'zh_aliases': ['七轮炉', '日式炭炉', '炭火炉'],
        '_audit_note': '审计: 修正错译 七林→七轮炉',
    },
    'shochuumimai': {
        'zh_gloss': '暑中见舞/暑期问候卡',
        'zh_aliases': ['暑中见舞', '暑期问候卡'],
        '_audit_note': '审计: 修正错译 烧酒味→暑中见舞; 待Danbooru wiki核验',
    },
    'shouryouuma': {
        'zh_gloss': '精灵马/盂兰盆节供物',
        'zh_aliases': ['精灵马', '盂兰盆供物'],
        '_audit_note': '审计: 修正错译 寿友麻→精灵马; 待Danbooru wiki核验',
    },
    'zanshomimai': {
        'zh_gloss': '残暑见舞/残暑问候卡',
        'zh_aliases': ['残暑见舞', '残暑问候'],
        '_audit_note': '审计: 修正错译 山书舞→残暑见舞; 待Danbooru wiki核验',
    },
    'football': {
        'zh_gloss': '橄榄球/美式足球',
        'zh_aliases': ['橄榄球', '美式足球'],
        '_audit_note': '审计: Danbooru football=美式橄榄球; soccer_ball另存为足球',
    },
    'coat_of_arms': {
        'zh_gloss': '纹章/盾徽',
        'zh_aliases': ['纹章', '盾徽', '家徽'],
        '_audit_note': '审计: 修正 徽章→纹章/盾徽; 删除alias手臂(arms误译)',
    },
    'paddle': {
        'zh_aliases': ['桨', '船桨'],
        '_audit_note': '审计: 修复alias机器残留 桨或船桨 桨或',
    },
    'silver_bell': {
        'zh_aliases': ['银铃'],
        '_audit_note': '审计: 修复重复alias 银银铃→银铃',
    },
    'people\'s_republic_of_china_flag': {
        'zh_aliases': ['中国国旗', '中华人民共和国国旗', '五星红旗'],
        '_audit_note': '审计: 修复截断alias',
    },
    'ring-con': {
        'zh_gloss': '健身环/Ring-Con',
        'zh_aliases': ['健身环'],
        '_audit_note': '审计: 修正错译 环骗局→健身环/Ring-Con; exact-only',
    },
    'rondo_bell': {
        '_audit_note': '审计: 可能是高达/机体专名，待核验; 先标exact-only',
    },
    'rina-chan_board': {
        'zh_gloss': 'Rina-chan板',
        '_audit_note': '审计: 不明专名，待核验; exact-only',
    },
    'visstamp': {
        '_audit_note': '审计: 专名道具风险; exact-only',
    },
}
for en, fixes in zh_fixes_prop.items():
    if en in by_en:
        e = by_en[en]
        for k, v in fixes.items():
            if k.startswith('_'):
                if k in e:
                    e[k] = e[k] + '; ' + v if e[k] else v
                else:
                    e[k] = v
            else:
                old = e.get(k)
                e[k] = v
                log_change(en, k, old, v)
    else:
        print(f'  [NOT FOUND] {en}')

# D6: Alias pollution fixes
alias_fixes_prop = {
    '1nupool': {'zh_aliases': ['1UP标志'], '_audit_note': '审计: 删除裸alias一命'},
    '1up': {'zh_aliases': ['1UP', '额外生命'], '_audit_note': '审计: 游戏机制词，不进普通prop召回'},
    'action_figure': {'zh_aliases': ['可动人偶', '活动人偶'], '_audit_note': '审计: 删除alias模型(过宽)'},
    'ballistic_shield': {'zh_aliases': ['防弹盾', '弹道盾牌'], '_audit_note': '审计: 删除裸alias盾牌(过宽覆盖shield)'},
    'bipod': {'zh_aliases': ['双脚架'], '_audit_note': '审计: 删除alias支架(过宽)'},
    'bucket_of_water': {'zh_aliases': ['一桶水'], '_audit_note': '审计: 删除alias水桶(与bucket冲突)'},
    'chess_piece': {'zh_aliases': ['国际象棋棋子'], '_audit_note': '审计: 加限定防跨棋类污染'},
    'chessboard': {'zh_aliases': ['国际象棋棋盘'], '_audit_note': '审计: 加限定'},
    'goban': {'zh_aliases': ['围棋棋盘'], '_audit_note': '审计: 加限定'},
    'gym_leader_badge': {'zh_aliases': ['道馆徽章'], '_audit_note': '审计: IP道具，删除裸alias徽章'},
    'homework': {'zh_aliases': ['家庭作业'], '_audit_note': '审计: 非prop且alias过宽'},
    'ikea_shark': {'zh_aliases': ['宜家鲨鱼玩偶'], '_audit_note': '审计: 删除alias鲨鱼(品牌玩偶误召回动物)'},
    'symphogear_pendant': {'zh_aliases': ['战姬绝唱吊坠'], '_audit_note': '审计: IP道具，删除裸alias吊坠'},
    'tome_of_the_night_sky': {'zh_aliases': ['夜空之书'], '_audit_note': '审计: 删除alias天空(严重污染scene/sky)'},
    'weights': {'zh_aliases': ['健身砝码', '杠铃片'], '_audit_note': '审计: 删除alias重量(抽象属性)'},
    'trellis': {'zh_aliases': ['格架', '棚架'], '_audit_note': '审计: alias格子→格架'},
    'target': {'zh_aliases': ['靶子', '标靶'], '_audit_note': '审计: alias目标→靶子; 若为抽象target应剔除'},
    'string_of_fate': {'zh_aliases': ['命运红绳', '命运之绳'], '_audit_note': '审计: 清理alias中英文混入'},
    'tarot': {'zh_aliases': ['塔罗牌', '塔罗'], '_audit_note': '审计: 删除英文tarot card混入'},
    'volleyball_(object)': {'zh_aliases': ['排球'], '_audit_note': '审计: 删除英文volleyball混入'},
    'wrench': {'zh_aliases': ['扳手', '扳钳'], '_audit_note': '审计: 删除英文spanner混入'},
    'zabuton': {'zh_aliases': ['座布团', '日式坐垫'], '_audit_note': '审计: 删除过宽alias垫子'},
}
for en, fixes in alias_fixes_prop.items():
    if en in by_en:
        e = by_en[en]
        old = e.get('zh_aliases', [])
        e['zh_aliases'] = fixes['zh_aliases']
        for k in fixes:
            if k.startswith('_'):
                if k in e:
                    e[k] = e[k] + '; ' + fixes[k] if e[k] else fixes[k]
                else:
                    e[k] = fixes[k]
        log_change(en, 'zh_aliases', old, fixes['zh_aliases'])

# D7: Rating/NSFW fixes
nsfw_fixes = {
    'breast_mousepad': {'rating': 'suggestive', '_audit_note': '审计: NSFW prop隔离，不进普通prop召回'},
    'breasts_on_tray': {'rating': 'explicit', '_audit_note': '审计: explicit道具，不进普通词库'},
    'broken_condom': {'rating': 'explicit', '_audit_note': '审计: 性用品/安全敏感'},
    'penis_sheath': {'rating': 'explicit', '_audit_note': '审计: 性器具，不进普通词库'},
    'armbinder': {'rating': 'suggestive', '_audit_note': '审计: 拘束器具，NSFW隔离'},
    'handcuffs': {'_audit_note': '审计: 可普通也可BDSM，标safety-sensitive'},
    'chain_leash': {'_audit_note': '审计: 拘束语义，safety-sensitive'},
    'menstrual_pad': {'rating': 'sfw', '_audit_note': '审计: 卫生用品，可sfw_hygiene但不进NSFW'},
    'milking_machine': {'_audit_note': '审计: 可能被误用于NSFW，safety-sensitive'},
    'tongue_clamp': {'rating': 'suggestive', '_audit_note': '审计: 拘束/性暗示风险，NSFW隔离'},
    'stripper_pole': {'rating': 'suggestive', '_audit_note': '审计: 成人场景道具，suggestive隔离'},
    'eiserne_jungfrau': {'rating': 'suggestive', '_audit_note': '审计: 刑具/暴力/酷刑风险，violence-sensitive'},
}
for en, fixes in nsfw_fixes.items():
    if en in by_en:
        e = by_en[en]
        for k, v in fixes.items():
            if k.startswith('_'):
                if k in e:
                    e[k] = e[k] + '; ' + v if e[k] else v
                else:
                    e[k] = v
            else:
                old = e.get(k)
                e[k] = v
                log_change(en, k, old, v)

# ===================================================================
# D6 additional: rondo_bell and rina-chan entries might not exist
# ===================================================================
# Also check for 'rond o_bell' (typo variant mentioned in audit)
if 'rond o_bell' in by_en:
    e = by_en['rond o_bell']
    e['_audit_note'] = '审计: 疑似rondo_bell变体/错拼，高达/机体专名风险; exact-only'

# Handle vistamp (audit mentions visstamp and vistamp)
if 'vistamp' in by_en:
    e = by_en['vistamp']
    e['_audit_note'] = '审计: 专名道具风险; exact-only'

# ===================================================================
# Save
# ===================================================================
# Rebuild glossary list from by_en (some entries removed)
new_glossary = list(by_en.values())

# Verify no duplicates
glossary_ens = [e['en'] for e in new_glossary]
assert len(glossary_ens) == len(set(glossary_ens)), 'DUPLICATE en in glossary!'

quarantine_ens = [e['en'] for e in quarantine]
assert len(quarantine_ens) == len(set(quarantine_ens)), 'DUPLICATE en in quarantine!'

with open(GLOSSARY_PATH, 'w', encoding='utf-8') as f:
    json.dump(new_glossary, f, ensure_ascii=False, indent=2)

with open(QUARANTINE_PATH, 'w', encoding='utf-8') as f:
    json.dump(quarantine, f, ensure_ascii=False, indent=2)

# ===================================================================
# Report
# ===================================================================
print(f'{"="*60}')
print(f'AUDIT FIX REPORT: Sections A-D')
print(f'{"="*60}')

print(f'\n--- Glossary ---')
print(f'Before: {len(glossary)} entries')
print(f'After:  {len(new_glossary)} entries')
print(f'Removed: {len(glossary) - len(new_glossary)} entries')

print(f'\n--- Quarantine ---')
print(f'Before: {len(quarantine) - len(quarantine_log)} entries')
print(f'Added:  {len(quarantine_log)} entries')
print(f'After:  {len(quarantine)} entries')

print(f'\n--- Quarantine Moves ({len(quarantine_log)}) ---')
for en, etype, reason in sorted(quarantine_log):
    print(f'  [{etype:12s}] {en:45s} | {reason[:60]}')

print(f'\n--- Field Changes ({len(changes_log)}) ---')
for en, field, old, new in changes_log:
    print(f'  {en:45s} {field:25s} {old[:40]:40s} -> {new[:40]}')

# Verify entry count
total = len(new_glossary) + len(quarantine)
print(f'\n--- Totals ---')
print(f'Glossary + Quarantine = {len(new_glossary)} + {len(quarantine)} = {total}')

# Subcategory distribution check
cats = Counter((e['category'], e.get('subcategory','')) for e in new_glossary)
bg = sum(n for (c,s), n in cats.items() if c == 'scene' and s == 'background')
mat = sum(n for (c,s), n in cats.items() if c == 'object' and s == 'material')
prop = sum(n for (c,s), n in cats.items() if c == 'object' and s == 'prop')
print(f'scene/background: {bg}')
print(f'object/material:  {mat}')
print(f'object/prop:      {prop}')

print(f'\nDone. Files saved.')
