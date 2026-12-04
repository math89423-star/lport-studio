#!/usr/bin/env python3
"""E2E retrieval test using the production DecomposedHybridRetriever."""
import json, sys, time
from pathlib import Path

GLOSSARY_DIR = Path(__file__).resolve().parents[4] / "app/plugins/functional/visual_blueprint_system/sdxl_family/glossary"
sys.path.insert(0, str(GLOSSARY_DIR.parent))

from glossary.src.query_decomposer import QueryDecomposer
from glossary.src.vector_retriever import VectorRetriever
from glossary.src.decomposed_retriever import DecomposedHybridRetriever
from glossary.src.retriever import ExactRetriever
from glossary.src.query_normalizer import normalize

# Load ALL entries (not just core) for the full index
ALL_TAGS_PATH = GLOSSARY_DIR / "data" / "tags.json"
with open(ALL_TAGS_PATH, "r", encoding="utf-8") as f:
    all_tags = json.load(f)

# Filter: exclude other category + deprecated
valid_cats = {'character','body','clothing','pose','expression','composition','scene','lighting','object','style','quality'}
full_entries = [t for t in all_tags if t.get('category','other') in valid_cats and '_deprecated_note' not in t]
print(f"Full index entries: {len(full_entries)}")

# Reuse cached full FAISS index
MODEL_PATH = Path("D:/BaiduNetdiskDownload/model/hub/models--BAAI--bge-m3/snapshots/5617a9f61b028005a4858fdac845db406aefb181")

# Load the pre-built full index
import faiss
INDEX_PATH = GLOSSARY_DIR / "cache" / "faiss_full_bge-m3.bin"
index = faiss.read_index(str(INDEX_PATH))
print(f"Vector index: {index.ntotal} vectors")

# Create VectorRetriever with the pre-loaded index (skip rebuild)
vr = VectorRetriever(
    entries=full_entries,
    model_name=str(MODEL_PATH),
    index_dir=GLOSSARY_DIR / "cache",
    trust_remote_code=False,
)

# Create DecomposedHybridRetriever (positional args: exact, vector, decomposer)
er = ExactRetriever(entries=full_entries)
dhr = DecomposedHybridRetriever(er, vr)

# Test scenes
SCENES = [
    ("S01 赛博朋克霓虹雨夜", "霓虹闪烁的未来赛博朋克都市雨夜，街头积水反射着斑斓的电子光芒。透明PVC材质雨衣，内搭黑色紧身皮衣，发光猫耳耳机，薄荷绿短发",
     ["neon_lights", "rain", "night", "cyberpunk", "raincoat", "leather", "bodysuit", "headphones", "cat_ears", "short_hair", "green_hair"]),
    ("S02 大正浪漫樱花祭", "落樱缤纷的清晨，通往神社的古老石阶上，扎着红色大蝴蝶结的黑色长直发少女，穿着矢羽根纹样袴裙，蓦然回首",
     ["cherry_blossoms", "hakama", "black_hair", "long_hair", "hair_ribbon", "red_ribbon", "looking_back", "shrine", "stairs"]),
    ("S04 深海幻境与发光水母", "幽暗静谧的深海幽谷中，无数散发着幽蓝和淡粉色荧光的水母漂浮着。银蓝色长发的人鱼少女闭着双眼悬浮",
     ["underwater", "jellyfish", "mermaid", "long_hair", "blue_hair", "closed_eyes", "floating"]),
    ("S07 银河星空下的观星者", "璀璨无垠的银河斜跨夜空，流星划破天际。悬崖峭壁边，身穿纯白连衣裙的黑发少女仰望星空，身旁架着天文望远镜",
     ["starry_sky", "night_sky", "black_hair", "dress", "telescope", "looking_up", "night"]),
    ("S08 水墨风烟雨江南", "细雨绵绵的江南水乡，青砖黛瓦的古桥上。改良版水墨风旗袍女子撑着青花瓷纹样油纸伞",
     ["rain", "mist", "bridge", "china_dress", "cheongsam", "umbrella", "oil-paper_umbrella"]),
    ("S11 赛车女郎与速度激情", "赛车场发车线上，金色高马尾赛车女郎倚靠红色超级跑车。红白紧身皮质赛车服，推着墨镜微笑",
     ["race_queen", "ponytail", "blonde_hair", "sports_car", "leather", "sunglasses", "smile"]),
    ("S14 森林深处的精灵低语", "原始森林深处，丁达尔光瀑穿透树冠。银色长发精灵少女赤脚站在小溪中，小鹿亲吻她的掌心",
     ["forest", "sunlight", "elf", "silver_hair", "barefoot", "stream", "deer", "wings"]),
    ("S17 夏日海滩的青涩回忆", "冲绳海滩上，果冻浪花拍打白色沙滩。蓝白条纹学校泳装黑发少女，双手遮在额前抵挡阳光",
     ["beach", "ocean", "school_swimsuit", "ponytail", "black_hair", "shading_eyes", "barefoot", "summer"]),
    ("S18 战术女仆的致命优雅", "灯火通明的豪宅大厅里，身穿黑白法式女仆装的灰发少女单膝跪地，单手倒提战术霰弹枪",
     ["maid", "maid_uniform", "grey_hair", "short_hair", "kneeling", "shotgun", "holding_gun"]),
]

KEYWORD_TESTS = [
    ("姿势: 侧坐", "yokozuwari side sitting", ["yokozuwari", "sitting"]),
    ("姿势: 蓦然回首", "looking back over shoulder", ["looking_back"]),
    ("姿势: 单膝跪地", "kneeling on one knee", ["kneeling"]),
    ("姿势: 悬浮", "hovering floating in mid-air", ["hovering", "floating"]),
    ("材质: 透明PVC", "transparent PVC raincoat", ["raincoat"]),
    ("材质: 紧身皮衣", "leather latex bodysuit", ["leather", "bodysuit"]),
    ("光影: 丁达尔光瀑", "tyndall effect sunlight through trees", ["sunlight"]),
    ("服饰: 袴", "hakama", ["hakama"]),
    ("服饰: 死库水", "school swimsuit sukumizu", ["school_swimsuit"]),
    ("服饰: 哥特萝莉", "gothic lolita", ["gothic_lolita"]),
    ("服饰: 旗袍", "china dress cheongsam", ["china_dress", "cheongsam"]),
    ("服饰: 女仆装", "maid uniform french maid", ["maid", "maid_uniform"]),
    ("道具: 油纸伞", "oil-paper umbrella chinese umbrella", ["oil-paper_umbrella", "umbrella"]),
    ("道具: 左轮手枪", "revolver", ["revolver"]),
    ("道具: 望远镜", "telescope", ["telescope"]),
    ("种族: 精灵", "elf elf_girl", ["elf"]),
    ("角色: 猫娘", "cat girl nekomimi", ["cat_girl", "cat_ears"]),
    ("角色: 机械姬", "robot girl android mechanical", ["robot", "mechanical"]),
]

print("\n" + "=" * 60)
print("E2E RETRIEVAL TEST — DecomposedHybridRetriever")
print("=" * 60)

total_hits = 0
total_expected = 0

for label, query, expected in SCENES:
    t0 = time.time()
    results = dhr.search(query, top_k=10)
    elapsed = time.time() - t0

    top_tags = [r.get("en","") for r in results[:10]]
    hits = [t for t in expected if t in top_tags]

    total_hits += len(hits)
    total_expected += len(expected)

    print(f"\n[{label}] ({elapsed:.1f}s)")
    print(f"  Recall@10: {len(hits)}/{len(expected)}")
    if hits:
        print(f"  Hit: {', '.join(hits)}")
    missed = [t for t in expected if t not in top_tags]
    if missed:
        print(f"  Miss: {', '.join(missed[:8])}")

scene_recall = total_hits / total_expected if total_expected else 0
print(f"\n--- Scene Summary: {total_hits}/{total_expected} = {scene_recall:.1%} ---")

print("\n" + "=" * 60)
print("KEYWORD TESTS")
print("=" * 60)
kw_hits = 0
kw_expected = 0

for label, query, expected in KEYWORD_TESTS:
    t0 = time.time()
    results = dhr.search(query, top_k=5)
    elapsed = time.time() - t0

    top_tags = [r.get("en","") for r in results[:5]]
    hits = [t for t in expected if t in top_tags]

    kw_hits += len(hits)
    kw_expected += len(expected)

    status = "OK" if len(hits) == len(expected) else ("PART" if hits else "MISS")
    print(f"  [{status}] {label}: {len(hits)}/{len(expected)}  | top3: {', '.join(top_tags[:3])}")

kw_recall = kw_hits / kw_expected if kw_expected else 0
print(f"\n--- Keyword Summary: {kw_hits}/{kw_expected} = {kw_recall:.1%} ---")

overall = (total_hits + kw_hits) / (total_expected + kw_expected) if (total_expected + kw_expected) else 0
print(f"\n{'='*60}")
print(f"OVERALL: {(total_hits+kw_hits)}/{(total_expected+kw_expected)} = {overall:.1%}")
print(f"{'='*60}")
