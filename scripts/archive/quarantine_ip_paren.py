"""
Move entries with IP-linked parenthetical disambiguation to quarantine.
Covers: （宝可梦）, （原神）, （Fate）, etc.
"""
import json, sys, re
from copy import deepcopy
from collections import Counter

sys.stdout.reconfigure(encoding='utf-8')

GLOSSARY = 'third/sdxl_assets/glossary/data/sdxl_visual_glossary.json'
QUARANTINE = 'third/sdxl_assets/glossary/data/sdxl_entity_quarantine.json'

# ── Known IP / franchise names (Chinese + English) ─────────────
# Only match when they appear as IP disambiguation, not generic descriptors
IP_KEYWORDS = [
    # Games
    '宝可梦', '精灵宝可梦', 'pokemon', 'pokémon',
    '原神', '崩坏', '星穹铁道', '绝区零',
    '明日方舟',
    '碧蓝航线', '碧蓝幻想',
    '舰队Collection', '舰队collection', '舰Colle', 'kancolle',
    'Fate', 'fate', 'FGO', 'fgo', 'Fate/stay night',
    '东方', '东方Project', 'touhou', 'Touhou',
    '偶像大师', 'idolmaster',
    '赛马娘', 'umamusume',
    'LoveLive', 'lovelive', 'Love Live',
    '最终幻想', 'Final Fantasy', 'FF14', 'FF11',
    '女神异闻录', 'Persona', 'persona',
    '女神转生', 'Megami Tensei',
    '弹丸论破', '逆转裁判',
    '怪物猎人',
    '塞尔达', '塞尔达传说', 'Zelda', 'zelda',
    '马里奥', 'Mario', 'mario',
    '火焰纹章', '火焰之纹章', 'Fire Emblem',
    '恶魔城',
    '王国之心', 'Kingdom Hearts',
    '勇者斗恶龙', 'Dragon Quest',
    '洛克人', '星之卡比', '卡比',
    'Splatoon', '斯普拉遁', '喷射战士',
    '动森', 'Animal Crossing',
    'Minecraft', 'minecraft',
    'Undertale', 'undertale',
    '游戏王',
    '数码宝贝', '数码暴龙', 'Digimon', 'digimon',
    '刀剑乱舞',
    '少女前线',
    '蔚蓝档案', 'Blue Archive',
    '公主连结',
    'BanG Dream', 'D4DJ', 'Project Sekai',
    'VOCALOID', 'vocaloid',
    'Hololive', 'hololive', 'NIJISANJI', '彩虹社',
    '龙珠', 'Dragon Ball',
    '妖表', '妖怪手表',
    '皮克敏', 'Pikmin',
    '仙境传说', 'Ragnarok', 'RO',
    '奈叶', 'Nanoha',
    '美少女战士', 'Sailor Moon',
    '环太平洋', 'Pacific Rim',
    'Fallout', 'fallout',
    'Darling in the Franxx',
    'Kill la Kill', 'kill la kill',
    'Project Moon',
    '高达', 'Gundam', 'gundam',
    'EVA', 'eva', '新世纪福音战士', 'Evangelion',
    '假面骑士', 'Kamen Rider',
    '奥特曼', 'Ultraman',
    '光之美少女', 'PreCure', 'precure',
    '死神', 'Bleach', 'bleach',
    '海贼王', 'One Piece',
    '火影', 'Naruto', 'naruto',
    '银魂', 'Gintama',
    '进击的巨人',
    '鬼灭', 'Demon Slayer',
    '咒术', 'Jujutsu Kaisen',
    '电锯人', 'Chainsaw Man',
    '间谍过家家', 'Spy x Family',
    'JOJO', 'JoJo', 'jojo',
    'Code Geass', '反叛的鲁路修',
    '攻壳机动队', 'Ghost in the Shell',
    '星际牛仔', 'Cowboy Bebop',
    '天元突破', 'Gurren Lagann',
    '斩服少女',
    '尼尔', 'NieR', 'nier',
    '魔法少女小圆', 'Madoka', 'madoka',
    '凉宫春日', 'Haruhi',
    '轻音', 'K-ON', 'K-On',
    '声之形',
    '紫罗兰永恒花园',
    '冰菓', 'Hyouka',
    '吹响吧',
    '你的名字', '天气之子', '铃芽之旅',
    '千与千寻', '龙猫', '幽灵公主',
    '风之谷', '天空之城',
    '吉卜力',
    '剑风传奇', 'Berserk',
    '恶魔人', 'Devilman',
    '死亡笔记', 'Death Note',
    '黑礁', 'Black Lagoon',
    '地狱之歌', 'Hellsing',
    '心理测量者', 'Psycho-Pass',
    '哥斯拉', 'Godzilla',
    '黑客帝国', 'Matrix',
    '银翼杀手', 'Blade Runner',
    '星际迷航', 'Star Trek',
    '星球大战', 'Star Wars',
    '漫威', 'Marvel', 'marvel',
    'DC', 'dc',
    '哈利波特', 'Harry Potter',
    '指环王', 'Lord of the Rings',
    '蜘蛛侠', 'Spider-Man',
    '蝙蝠侠', 'Batman',
    '变形金刚', 'Transformers',
    '无职转生', 'Mushoku Tensei',
    'Re:Zero', 're:zero',
    'Overlord', 'overlord',
    '关于我转生变成史莱姆', '转生史莱姆',
    '为美好的世界献上祝福', 'Konosuba',
    '物语系列', 'Monogatari',
    '中二病', 'Chuunibyou',
    '小林家的龙女仆', 'Dragon Maid',
    '葬送的芙莉莲', 'Frieren',
    '迷宫饭', 'Dungeon Meshi',
    '推子', 'Oshi no Ko',
    '灌篮高手', 'Slam Dunk',
    '圣斗士', 'Saint Seiya',
    '北斗神拳',
    '生化危机', 'Resident Evil',
    '街头霸王', 'Street Fighter',
    '铁拳', 'Tekken',
    '罪恶装备', 'Guilty Gear',
    '苍翼', 'BlazBlue',
    '月姬', 'Tsukihime',
    '空之境界',
    '命运石之门', 'Steins;Gate',
    'Clannad', 'clannad',
    'Angel Beats',
    '寒蝉', 'Higurashi',
    '海猫', 'Umineko',
    '幸运星', 'Lucky Star',
    '摇曳露营', 'Yuru Camp',
    'RWBY', 'rwby',
    '小马宝莉', 'MLP',
    '一拳超人', 'One Punch Man',
    '灵能百分百', 'Mob Psycho',
    '约定的梦幻岛', 'The Promised Neverland',
    '来自深渊', 'Made in Abyss',
    '兽娘动物园', 'Kemono Friends',
    '烟草', 'Kemurikusa',
    '比宇宙更远的地方', 'A Place Further Than the Universe',
    '佐贺偶像是传奇', 'Zombie Land Saga',
    '辉夜大小姐', 'Kaguya-sama',
    '五等分的花嫁', 'The Quintessential Quintuplets',
    '我们无法一起学习', 'We Never Learn',
    '学不来',
    '总之就是非常可爱', 'Tonikaku Kawaii',
    '古见同学', 'Komi-san',
    '更衣人偶', 'My Dress-Up Darling',
    '式守同学', 'Shikimori',
    '电玩咖', 'Gamers',
    '龙王的工作', 'The Ryuo Work is Never Done',
    '龙王',
    '龙王的工作',
    '青春猪头少年', 'Bunny Girl Senpai',
    '樱花庄', 'Sakurasou',
    '路人女主的养成方法', 'Saekano',
    '白色相簿', 'White Album',
    '日在校园', 'School Days',
    'CLANNAD', 'clannad',
    'Kanon', 'kanon',
    'AIR', 'air',
    'Rewrite', 'rewrite',
    'Little Busters',
    'Summer Pockets',
    'Angel Beats',
    'Charlotte',
    '成神之日', 'The Day I Became a God',
    '绯弹的亚里亚', 'Aria the Scarlet Ammo',
    '魔禁', '魔法禁书目录', 'Toaru',
    '某科学的超电磁炮', 'Railgun',
    '加速世界', 'Accel World',
    '刀剑神域', 'SAO', 'Sword Art Online',
    '记录的地平线', 'Log Horizon',
    'OVERLORD', 'overlord',
    '游戏人生', 'No Game No Life',
    '问题儿童都来自异世界', 'Mondaiji',
    '黑之契约者', 'Darker than Black',
    'ALDNOAH', 'Aldnoah',
    '革命机', 'Valvrave',
    '罪恶王冠', 'Guilty Crown',
    'Vivy', 'vivy',
    '86不存在的战区', 'Eighty-Six',
    '末日三问', 'SukaSuka',
    '可塑性记忆', 'Plastic Memories',
    '伊甸星原', 'Edens Zero',
    'Fate', 'fate',
    '月姬', 'Tsukihime',
    '魔法使之夜', 'Mahoyo', 'Witch on the Holy Night',
    'DDLC', 'ddlc',
    '心跳文学部', 'Doki Doki Literature Club',
    'FNaF', 'fnaf', 'Five Nights at Freddy',
    '玩具熊的五夜后宫',
    '恐怖RPG', 'Horror RPG',
    '魔女之家', 'The Witch House',
    'ib', 'Ib',
    '狂父', 'Mad Father',
    '梦日记', 'Yume Nikki',
    '青鬼', 'Ao Oni',
    '尸体派对', 'Corpse Party',
    '寒蝉鸣泣之时', 'Higurashi',
    '海猫鸣泣之时', 'Umineko',
    # more generic IP indicators
    '系列',  # only when it's clearly an IP series, not just a product series
]

# ── Generic/descriptive indicators (NOT IP) ────────────────────
DESCRIPTIVE_KEYWORDS = [
    '画师', '作者', '绘师', '插画', '漫画家', '艺术家',
    '生物', '物种', '种族',
    '职业', '身份', '角色',
    '服装', '服饰', '衣物',
    '媒介', '媒体', '材质',
    '变体', '版本', '形态', '样式', '状态',
    '款', '型', '类',
    '男转', '女转', 'MTF', 'FTM',
    '幼化', '成熟化', '性别',
    '基础款', '第一套', '初始', '工作服',
    '技法', '画法', '过程', '动作',
    '武器', '物品', '道具', '符号', '容器',
    '品牌', '编号', '工作室',
    '季节', '时间', '时段',
    'exact-only', '待核验', '安全排除', '不进普通召回',
    '版', '版本',
]

def is_ip_content(text):
    """Check if parenthetical content is an IP/franchise reference."""
    text_lower = text.lower()
    # First check descriptive
    for kw in DESCRIPTIVE_KEYWORDS:
        if kw.lower() in text_lower:
            return False
    # Then check IP
    for kw in IP_KEYWORDS:
        if kw.lower() in text_lower:
            return True
    return False

# ── Load ────────────────────────────────────────────────────────
with open(GLOSSARY, 'r', encoding='utf-8') as f:
    data = json.load(f)
with open(QUARANTINE, 'r', encoding='utf-8') as f:
    q = json.load(f)

# ── Find IP-linked entries ──────────────────────────────────────
ip_entries = []
keep_entries = []

for e in data:
    gloss = e.get('zh_gloss', '')
    aliases = e.get('zh_aliases', [])

    # Check zh_gloss for IP parenthetical
    gloss_matches = re.findall(r'（(.+?)）', gloss)
    alias_matches = []
    for a in aliases:
        alias_matches.extend(re.findall(r'（(.+?)）', a))

    all_parens = gloss_matches + alias_matches

    is_ip = False
    ip_reason = ''
    for p in all_parens:
        if is_ip_content(p):
            is_ip = True
            ip_reason = p
            break

    # Also check en tag for IP-related suffixes
    # e.g. pokemon_(creature) — contains IP name
    en = e['en']
    en_paren = re.findall(r'_\((.+)\)$', en)
    for ep in en_paren:
        if is_ip_content(ep):
            is_ip = True
            ip_reason = f'en_suffix: {ep}'
            break

    if is_ip:
        ip_entries.append((e, ip_reason))
    else:
        keep_entries.append(e)

# ── Stats ───────────────────────────────────────────────────────
print(f'IP-linked entries to quarantine: {len(ip_entries)}')
print(f'Entries kept in glossary: {len(keep_entries)}')

# Distribution
from collections import Counter
cats = Counter(e[0].get('category','') for e in ip_entries)
print(f'\nCategory distribution of quarantined:')
for k,v in cats.most_common():
    print(f'  {k}: {v}')

subs = Counter((e[0].get('category',''), e[0].get('subcategory','')) for e in ip_entries)
print(f'\nSubcategory distribution:')
for k,v in subs.most_common():
    print(f'  {k[0]}.{k[1]}: {v}')

# Reasons sample
reasons = Counter(e[1] for e in ip_entries)
print(f'\nIP reasons (top 20):')
for r, c in reasons.most_common(20):
    print(f'  [{c:3d}] {r[:50]}')

# Samples
print('\nSample quarantined entries:')
for e, reason in ip_entries[:25]:
    en = e['en']
    gloss = e.get('zh_gloss', '')[:35]
    r = reason[:30]
    print(f'  {en:40s} | {gloss:35s} | reason: {r}')

# ── Move to quarantine ──────────────────────────────────────────
for e, reason in ip_entries:
    qe = deepcopy(e)
    qe['entity_type'] = 'character' if e.get('category') == 'character' else 'franchise'
    qe['prompt_policy'] = 'exact_only'
    qe['semantic_recall'] = False
    qe['renderer_auto_use'] = False
    qe['status'] = 'quarantined'
    qe['_quarantine_reason'] = f'IP-linked: {reason}'
    q.append(qe)

# ── Save ────────────────────────────────────────────────────────
with open(GLOSSARY, 'w', encoding='utf-8') as f:
    json.dump(keep_entries, f, ensure_ascii=False, indent=2)
with open(QUARANTINE, 'w', encoding='utf-8') as f:
    json.dump(q, f, ensure_ascii=False, indent=2)

print(f'\n=== Final ===')
print(f'Visual glossary: {len(keep_entries)}')
print(f'Quarantine: {len(q)}')
print(f'Total: {len(keep_entries) + len(q)}')
