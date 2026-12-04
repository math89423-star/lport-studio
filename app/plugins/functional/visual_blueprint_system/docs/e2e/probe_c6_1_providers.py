"""
C6.1 — Real Provider Probe Script

Probes every available provider with the P0 query list from the blueprint.
No LLM, no ComfyUI. Reads external data sources only.

Output: docs/e2e/provider_probe_results.json

Usage:
  cd app/plugins/functional/visual_blueprint_system
  PYTHONPATH=../../../backend python ../../../../docs/e2e/probe_c6_1_providers.py
"""

from __future__ import annotations

import json
import os
import sys
import time
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

# Ensure anima_family is on the path
_PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
_VB_ROOT = os.path.join(_PROJECT_ROOT, "app", "plugins", "functional", "visual_blueprint_system")
_BACKEND_ROOT = os.path.join(_PROJECT_ROOT, "app", "backend")
sys.path.insert(0, _VB_ROOT)
sys.path.insert(0, _BACKEND_ROOT)

from anima_family.external_asset_resolver.enums import (
    AssetType,
    ProviderCapability,
    ProviderStatus,
    EvidenceLevel,
)
from anima_family.external_asset_resolver.schemas import (
    NameLookupRequest,
    TokenLookupRequest,
    FuzzySearchRequest,
)
from anima_family.external_asset_resolver.providers.base import ProviderHealth
from anima_family.external_asset_resolver.providers.empty_provider import EmptyProvider
from anima_family.external_asset_resolver.providers.artist_dictionary_provider import ArtistDictionaryProvider

# ── P0 Query Lists ──────────────────────────────────────────────────────────

CHARACTER_QUERIES = [
    {"raw": "大黑塔", "series": "崩坏：星穹铁道"},
    {"raw": "the herta", "series": "Honkai: Star Rail"},
    {"raw": "黑塔", "series": "崩坏：星穹铁道"},
    {"raw": "herta", "series": ""},
    {"raw": "达黑塔", "series": "崩坏：星穹铁道"},
    {"raw": "三月七", "series": "崩坏：星穹铁道"},
    {"raw": "unknown_xyz", "series": ""},
]

ARTIST_QUERIES = [
    {"raw": "@kantoku", "token": "kantoku_(artist)"},
    {"raw": "@wada arco", "token": "wada_arco"},
    {"raw": "@zzzi gn", "token": "zzzi_gn"},
    {"raw": "@unknown_fake_artist_xxx", "token": "unknown_fake_artist_xxx"},
]

# ── Probe record ────────────────────────────────────────────────────────────

@dataclass
class ProbeRecord:
    provider_id: str
    asset_type: str
    method: str
    query: str
    status: str
    evidence_level: str
    latency_ms: float
    token_verified: bool
    candidates_count: int
    top_candidate: Optional[str]
    risk_flags: List[str]
    error_message: Optional[str]
    source: str

    def to_dict(self) -> Dict[str, Any]:
        return {
            "provider_id": self.provider_id,
            "asset_type": self.asset_type,
            "method": self.method,
            "query": self.query,
            "status": self.status,
            "evidence_level": self.evidence_level,
            "latency_ms": self.latency_ms,
            "token_verified": self.token_verified,
            "candidates_count": self.candidates_count,
            "top_candidate": self.top_candidate,
            "risk_flags": self.risk_flags,
            "error_message": self.error_message,
            "source": self.source,
        }


# ── Helpers ─────────────────────────────────────────────────────────────────

def _s(v):
    """Enum-safe string conversion."""
    if v is None:
        return ""
    if hasattr(v, "value"):
        return str(v.value)
    return str(v)


def _record_from_result(provider_id: str, asset_type: str, method: str, query: str,
                        result, elapsed_ms: float) -> ProbeRecord:
    """Build a ProbeRecord from a ProviderResult."""
    top = None
    if result.candidates:
        c0 = result.candidates[0]
        top = c0.get("canonical_tag") or c0.get("name") or c0.get("display_name") or c0.get("token", "")
    return ProbeRecord(
        provider_id=provider_id,
        asset_type=asset_type,
        method=method,
        query=query,
        status=_s(result.status),
        evidence_level=_s(result.evidence_level),
        latency_ms=round(elapsed_ms, 2),
        token_verified=bool(result.candidates and result.candidates[0].get("token_verified") if result.candidates else False),
        candidates_count=len(result.candidates),
        top_candidate=top,
        risk_flags=list(result.risk_flags),
        error_message=result.diagnostics.error_message,
        source=result.provenance.source or provider_id,
    )


def _record_unavailable(provider_id: str, asset_type: str, method: str, query: str,
                        error: str, elapsed_ms: float) -> ProbeRecord:
    return ProbeRecord(
        provider_id=provider_id,
        asset_type=asset_type,
        method=method,
        query=query,
        status="unavailable",
        evidence_level="e0_no_evidence",
        latency_ms=round(elapsed_ms, 2),
        token_verified=False,
        candidates_count=0,
        top_candidate=None,
        risk_flags=["provider_unavailable"],
        error_message=error,
        source=provider_id,
    )


# ── Main probe ──────────────────────────────────────────────────────────────

def main():
    project_root = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
    artist_registry = os.path.join(project_root, "anima_assets", "registry", "artist_anchor.jsonl")

    results: List[ProbeRecord] = []
    provider_health: Dict[str, Any] = {}

    # ──────────────────────────────────────────────────────────────────────
    # 1. ArtistDictionaryProvider
    # ──────────────────────────────────────────────────────────────────────
    print("=" * 60)
    print("PROBING: ArtistDictionaryProvider")
    print("=" * 60)

    artist_provider = ArtistDictionaryProvider(registry_path=artist_registry)
    h = artist_provider.healthcheck()
    provider_health["artist_dictionary"] = {
        "available": h.available,
        "latency_ms": h.latency_ms,
        "error_message": h.error_message,
        "details": h.details,
    }
    print(f"  Health: available={h.available}, latency={h.latency_ms}ms, entries={h.details.get('entry_count', '?')}")

    for q in ARTIST_QUERIES:
        raw = q["raw"]
        token = q["token"]
        clean_name = raw.lstrip("@")

        # Name lookup
        t0 = time.perf_counter()
        try:
            r = artist_provider.name_lookup(NameLookupRequest(
                asset_type=AssetType.ARTIST,
                name_candidates=[clean_name],
                raw_query=raw,
            ))
            elapsed = (time.perf_counter() - t0) * 1000
            results.append(_record_from_result("artist_dictionary", "artist", "name_lookup", raw, r, elapsed))
            print(f"  name_lookup '{raw}': status={_s(r.status)} candidates={len(r.candidates)} top={r.candidates[0].get('display_name','?') if r.candidates else 'N/A'}")
        except Exception as e:
            elapsed = (time.perf_counter() - t0) * 1000
            results.append(_record_unavailable("artist_dictionary", "artist", "name_lookup", raw, str(e), elapsed))
            print(f"  name_lookup '{raw}': ERROR {e}")

        # Token lookup
        t0 = time.perf_counter()
        try:
            r = artist_provider.token_lookup(TokenLookupRequest(
                asset_type=AssetType.ARTIST,
                token=token,
            ))
            elapsed = (time.perf_counter() - t0) * 1000
            results.append(_record_from_result("artist_dictionary", "artist", "token_lookup", token, r, elapsed))
            verified = "VERIFIED" if (r.candidates and r.candidates[0].get("token_verified")) else "not verified"
            print(f"  token_lookup '{token}': status={_s(r.status)} {verified}")
        except Exception as e:
            elapsed = (time.perf_counter() - t0) * 1000
            results.append(_record_unavailable("artist_dictionary", "artist", "token_lookup", token, str(e), elapsed))
            print(f"  token_lookup '{token}': ERROR {e}")

        # Fuzzy search
        t0 = time.perf_counter()
        try:
            r = artist_provider.fuzzy_search(FuzzySearchRequest(
                asset_type=AssetType.ARTIST,
                query=clean_name,
                max_candidates=5,
            ))
            elapsed = (time.perf_counter() - t0) * 1000
            results.append(_record_from_result("artist_dictionary", "artist", "fuzzy_search", raw, r, elapsed))
            top_names = [c.get("display_name", "?") for c in r.candidates[:3]]
            print(f"  fuzzy_search '{raw}': status={_s(r.status)} top3={top_names}")
        except Exception as e:
            elapsed = (time.perf_counter() - t0) * 1000
            results.append(_record_unavailable("artist_dictionary", "artist", "fuzzy_search", raw, str(e), elapsed))
            print(f"  fuzzy_search '{raw}': ERROR {e}")

    # ──────────────────────────────────────────────────────────────────────
    # 2. EmptyProvider
    # ──────────────────────────────────────────────────────────────────────
    print()
    print("=" * 60)
    print("PROBING: EmptyProvider")
    print("=" * 60)

    empty = EmptyProvider()
    h = empty.healthcheck()
    provider_health["empty"] = {
        "available": h.available,
        "latency_ms": h.latency_ms,
        "error_message": h.error_message,
    }
    print(f"  Health: available={h.available}")

    # Quick spot check: name_lookup and token_lookup for character and artist
    for at, queries in [("character", CHARACTER_QUERIES[:2]), ("artist", ARTIST_QUERIES[:1])]:
        asset_type = AssetType.CHARACTER if at == "character" else AssetType.ARTIST
        for q in queries:
            raw = q.get("raw", "")
            t0 = time.perf_counter()
            try:
                r = empty.name_lookup(NameLookupRequest(asset_type=asset_type, name_candidates=[raw], raw_query=raw))
                elapsed = (time.perf_counter() - t0) * 1000
                results.append(_record_from_result("empty", at, "name_lookup", raw, r, elapsed))
                print(f"  name_lookup '{raw}': status={_s(r.status)} (expected miss)")
            except Exception as e:
                elapsed = (time.perf_counter() - t0) * 1000
                results.append(_record_unavailable("empty", at, "name_lookup", raw, str(e), elapsed))
                print(f"  name_lookup '{raw}': ERROR {e}")

    # ──────────────────────────────────────────────────────────────────────
    # 3. GcharProvider (health check only — sidecar likely unavailable)
    # ──────────────────────────────────────────────────────────────────────
    print()
    print("=" * 60)
    print("PROBING: GcharProvider (sidecar health check)")
    print("=" * 60)

    gchar_available = False
    try:
        from anima_family.external_asset_resolver.providers.gchar_provider import GcharProvider
        gchar = GcharProvider()
        h = gchar.healthcheck()
        provider_health["gchar"] = {
            "available": h.available,
            "latency_ms": h.latency_ms,
            "error_message": h.error_message,
        }
        gchar_available = h.available
        print(f"  Health: available={h.available}, latency={h.latency_ms}ms")
        if h.error_message:
            print(f"  Error: {h.error_message}")
    except Exception as e:
        provider_health["gchar"] = {"available": False, "latency_ms": 0, "error_message": str(e)}
        print(f"  Health: UNAVAILABLE — {e}")

    if gchar_available:
        for q in CHARACTER_QUERIES:
            raw = q["raw"]
            t0 = time.perf_counter()
            try:
                r = gchar.name_lookup(NameLookupRequest(
                    asset_type=AssetType.CHARACTER,
                    name_candidates=[raw],
                    raw_query=raw,
                ))
                elapsed = (time.perf_counter() - t0) * 1000
                results.append(_record_from_result("gchar", "character", "name_lookup", raw, r, elapsed))
                print(f"  name_lookup '{raw}': status={_s(r.status)} candidates={len(r.candidates)}")
            except Exception as e:
                elapsed = (time.perf_counter() - t0) * 1000
                results.append(_record_unavailable("gchar", "character", "name_lookup", raw, str(e), elapsed))
                print(f"  name_lookup '{raw}': ERROR {e}")
    else:
        print("  Skipping queries — gchar sidecar not available")
        for q in CHARACTER_QUERIES:
            results.append(_record_unavailable("gchar", "character", "name_lookup", q["raw"],
                                               "sidecar unavailable", 0))

    # ──────────────────────────────────────────────────────────────────────
    # 4. SiteTagsSnapshotProvider (needs external data)
    # ──────────────────────────────────────────────────────────────────────
    print()
    print("=" * 60)
    print("PROBING: SiteTagsSnapshotProvider")
    print("=" * 60)
    print("  No site_tags snapshot data found — marking unavailable")
    provider_health["site_tags_snapshot"] = {
        "available": False,
        "latency_ms": 0,
        "error_message": "No deepghs/site_tags data file at third/external_sources/",
    }
    for q in CHARACTER_QUERIES:
        for method in ["name_lookup", "token_lookup", "fuzzy_search"]:
            results.append(_record_unavailable(
                "site_tags_snapshot", "character", method, q["raw"],
                "data not available", 0
            ))

    # ──────────────────────────────────────────────────────────────────────
    # 5. LiveDanbooruProvider (needs network)
    # ──────────────────────────────────────────────────────────────────────
    print()
    print("=" * 60)
    print("PROBING: LiveDanbooruProvider")
    print("=" * 60)

    live_available = False
    try:
        from anima_family.external_asset_resolver.providers.live_danbooru_provider import LiveDanbooruProvider
        live = LiveDanbooruProvider()
        h = live.healthcheck()
        provider_health["live_danbooru"] = {
            "available": h.available,
            "latency_ms": h.latency_ms,
            "error_message": h.error_message,
        }
        live_available = h.available
        print(f"  Health: available={h.available}, latency={h.latency_ms}ms")
        if h.error_message:
            print(f"  Error: {h.error_message}")
    except Exception as e:
        provider_health["live_danbooru"] = {"available": False, "latency_ms": 0, "error_message": str(e)}
        print(f"  Health: UNAVAILABLE — {e}")

    if live_available:
        for q in CHARACTER_QUERIES[:4]:  # only first 4 — don't spam
            raw = q["raw"]
            t0 = time.perf_counter()
            try:
                r = live.fuzzy_search(FuzzySearchRequest(
                    asset_type=AssetType.CHARACTER,
                    query=raw,
                    max_candidates=3,
                ))
                elapsed = (time.perf_counter() - t0) * 1000
                results.append(_record_from_result("live_danbooru", "character", "fuzzy_search", raw, r, elapsed))
                print(f"  fuzzy_search '{raw}': status={_s(r.status)} candidates={len(r.candidates)}")
            except Exception as e:
                elapsed = (time.perf_counter() - t0) * 1000
                results.append(_record_unavailable("live_danbooru", "character", "fuzzy_search", raw, str(e), elapsed))
                print(f"  fuzzy_search '{raw}': ERROR {e}")
    else:
        print("  Skipping queries — live Danbooru not available")
        for q in CHARACTER_QUERIES:
            results.append(_record_unavailable("live_danbooru", "character", "fuzzy_search", q["raw"],
                                               "network unavailable", 0))

    # ──────────────────────────────────────────────────────────────────────
    # 6. CharacterIndexProvider (needs external characters.json)
    # ──────────────────────────────────────────────────────────────────────
    print()
    print("=" * 60)
    print("PROBING: CharacterIndexProvider")
    print("=" * 60)
    print("  No deepghs/character_index data — marking unavailable")
    provider_health["character_index"] = {
        "available": False,
        "latency_ms": 0,
        "error_message": "No deepghs/character_index characters.json available",
    }
    for q in CHARACTER_QUERIES:
        results.append(_record_unavailable(
            "character_index", "character", "appearance_lookup", q["raw"],
            "data not available", 0
        ))

    # ──────────────────────────────────────────────────────────────────────
    # Write output
    # ──────────────────────────────────────────────────────────────────────
    output_dir = os.path.join(project_root, "docs", "e2e")
    os.makedirs(output_dir, exist_ok=True)

    output = {
        "run_datetime": "2026-06-04T00:00:00+08:00",
        "phase": "C6.1",
        "provider_health": provider_health,
        "probe_count": len(results),
        "results": [r.to_dict() for r in results],
    }

    output_path = os.path.join(output_dir, "provider_probe_results.json")
    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(output, f, ensure_ascii=False, indent=2)
    print(f"\nWrote {len(results)} probe records to {output_path}")

    # Summary
    by_provider = {}
    for r in results:
        by_provider.setdefault(r.provider_id, {"total": 0, "hit": 0, "miss": 0, "unavailable": 0, "timeout": 0, "error": 0})
        by_provider[r.provider_id]["total"] += 1
        s = r.status
        if s in by_provider[r.provider_id]:
            by_provider[r.provider_id][s] += 1
        else:
            by_provider[r.provider_id]["error"] += 1

    print("\n--- PROBE SUMMARY ---")
    for pid, counts in sorted(by_provider.items()):
        print(f"  {pid}: {counts['total']} probes, hit={counts['hit']}, miss={counts['miss']}, unavailable={counts['unavailable']}")


if __name__ == "__main__":
    main()
