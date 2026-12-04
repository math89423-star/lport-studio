"""Integration test for DecomposedHybridRetriever — verifies end-to-end
decomposition + per-unit retrieval + fusion pipeline."""
import sys
import io
import time
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')
sys.path.insert(0, '..')

from glossary.src.retriever import ExactRetriever
from glossary.src.vector_retriever import VectorRetriever
from glossary.src.query_decomposer import QueryDecomposer
from glossary.src.decomposed_retriever import DecomposedHybridRetriever

print("Loading retrievers...")
t0 = time.time()
exact = ExactRetriever()
print(f"  Exact index: {exact.index_size} entries ({time.time()-t0:.1f}s)")

t0 = time.time()
vector = VectorRetriever()
print(f"  Vector index: {vector.index_size} entries ({time.time()-t0:.1f}s)")

decomposer = QueryDecomposer()
retriever = DecomposedHybridRetriever(exact, vector, decomposer)

queries = [
    "白发红瞳少女穿和服在樱花树下撑伞",
    "女孩穿黑色连衣裙坐在床上，双手抱膝，看起来有点害羞",
    "戴兜帽的魔法师拿着法杖站在夜晚森林里",
    "红瞳",
    "撑伞",
    "百褶裙",
    "侧马尾",
]

print("\n" + "=" * 80)
print("DecomposedHybridRetriever Integration Test")
print("=" * 80)

for q in queries:
    print(f"\n--- Query: {q} ---")

    # Show decomposition
    units = decomposer.decompose(q)
    concept_strs = []
    for u in units:
        tag_hint = u.linked_tags[0] if u.linked_tags else '?'
        concept_strs.append(f"{u.text}({u.source[0]},{tag_hint})")
    print(f"  Units: [{', '.join(concept_strs)}]")

    # Search
    t0 = time.time()
    results = retriever.search(q, top_k=10)
    elapsed = time.time() - t0

    print(f"  Results ({len(results)} in {elapsed:.2f}s):")
    for r in results:
        src = r.get('matched_source', '?')
        unit = r.get('matched_unit', '?')
        score = r.get('score', 0)
        en = r.get('en', '?')
        zh = r.get('zh_gloss', '')
        cat = r.get('category', '')
        print(f"    [{score:.2f}] {en:30s} zh={zh:12s} cat={cat:12s} "
              f"unit={unit:16s} src={src}")
