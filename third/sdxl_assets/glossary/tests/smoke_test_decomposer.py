"""Smoke test for QueryDecomposer — verify decomposition quality."""
import sys
import io
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')
sys.path.insert(0, '..')

from glossary.src.query_decomposer import QueryDecomposer

decomposer = QueryDecomposer()

queries = [
    "白发红瞳少女穿和服在樱花树下撑伞",
    "双手抱膝坐在床上",
    "戴着贴颈项圈不是普通项链",
    "镜子里映出背影",
    "金色项链不是金发",
    "连帽斗篷不是卫衣",
    "女孩穿黑色连衣裙坐在床上，双手抱膝，看起来有点害羞",
    "戴兜帽的魔法师拿着法杖站在夜晚森林里",
    "红瞳",
    "微笑",
    "撑伞",
    "站立",
    "夜晚",
    "背影",
    "百褶裙",
    "侧马尾",
]

print("=" * 70)
print("QueryDecomposer Smoke Test")
print("=" * 70)

for q in queries:
    units = decomposer.decompose(q)
    print(f"\n--- {q} ---")
    if not units:
        print("  (no units extracted)")
        continue
    for u in units:
        tags_str = ', '.join(u.linked_tags[:3]) if u.linked_tags else '-'
        cats_str = ', '.join(u.category_hint) if u.category_hint else '-'
        print(f"  [{u.source:15s}] text={u.text:16s}  w={u.weight:.1f}  "
              f"conf={u.confidence:.2f}  cats=[{cats_str}]  tags=[{tags_str}]")
