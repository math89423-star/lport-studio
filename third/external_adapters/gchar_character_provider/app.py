"""
gchar character provider — REST sidecar.

Provides name lookup, fuzzy search, and disambiguation for game characters
using the narugo1992/gchar library.

This is an EXTERNAL_OPTIONAL_NOT_BUNDLED adapter:
  - NOT part of L-Port core
  - Runs in its own process / venv
  - L-Port communicates via HTTP only
  - If this sidecar is down, L-Port pipeline MUST NOT crash

Start:
  pip install -r requirements.txt
  python app.py --port 9101

API:
  GET  /health
  POST /api/character/name-lookup      {query, locale, franchise_hint}
  POST /api/character/fuzzy-search     {query, locale, franchise_hint, max_candidates}
  POST /api/character/disambiguation   {query, locale, candidates, franchise_hint}
"""

from __future__ import annotations

import time
import argparse
from typing import Optional

try:
    from fastapi import FastAPI, HTTPException
    from fastapi.middleware.cors import CORSMiddleware
    import uvicorn
    HAS_FASTAPI = True
except ImportError:
    HAS_FASTAPI = False
    FastAPI = None

from schemas import (
    SidecarStatus,
    NameLookupRequest,
    FuzzySearchRequest,
    DisambiguationRequest,
    CharacterCandidate,
    CharacterResponse,
)

# ── App factory ──────────────────────────────────────────────────────────────

def create_app() -> "FastAPI":
    if not HAS_FASTAPI:
        raise ImportError("FastAPI not installed. Run: pip install fastapi uvicorn")

    app = FastAPI(
        title="gchar Character Provider",
        description="External optional adapter — narugo1992/gchar REST sidecar",
        version="0.1.0",
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # ── Health ───────────────────────────────────────────────────────────

    @app.get("/health")
    async def health():
        """Health check. Returns sidecar status and gchar availability."""
        try:
            import gchar
            return {
                "status": "ok",
                "gchar_available": True,
                "gchar_version": getattr(gchar, "__version__", "unknown"),
            }
        except ImportError:
            return {
                "status": "degraded",
                "gchar_available": False,
                "error": "gchar library not installed",
            }

    # ── Name lookup ──────────────────────────────────────────────────────

    @app.post("/api/character/name-lookup")
    async def name_lookup(req: NameLookupRequest):
        """Look up a character by name. Returns E1 candidates at best."""
        t0 = time.perf_counter()
        try:
            candidates = _lookup_by_name(req.query, req.locale, req.franchise_hint)
        except ImportError:
            return _unavailable_response("gchar not installed", t0)
        except Exception as exc:
            return _error_response(str(exc), t0)

        if not candidates:
            return CharacterResponse(
                status=SidecarStatus.MISS,
                risk_flags=["not_found_in_gchar"],
                diagnostics={"latency_ms": (time.perf_counter() - t0) * 1000},
            ).to_dict()

        return CharacterResponse(
            status=SidecarStatus.OK,
            candidates=candidates,
            diagnostics={"latency_ms": (time.perf_counter() - t0) * 1000},
        ).to_dict()

    # ── Fuzzy search ─────────────────────────────────────────────────────

    @app.post("/api/character/fuzzy-search")
    async def fuzzy_search(req: FuzzySearchRequest):
        """Fuzzy name search for ambiguous queries."""
        t0 = time.perf_counter()
        try:
            candidates = _fuzzy_search(req.query, req.locale, req.franchise_hint, req.max_candidates)
        except ImportError:
            return _unavailable_response("gchar not installed", t0)
        except Exception as exc:
            return _error_response(str(exc), t0)

        if not candidates:
            return CharacterResponse(
                status=SidecarStatus.MISS,
                risk_flags=["not_found_in_gchar"],
                diagnostics={"latency_ms": (time.perf_counter() - t0) * 1000},
            ).to_dict()

        return CharacterResponse(
            status=SidecarStatus.OK,
            candidates=candidates,
            diagnostics={"latency_ms": (time.perf_counter() - t0) * 1000},
        ).to_dict()

    # ── Disambiguation ───────────────────────────────────────────────────

    @app.post("/api/character/disambiguation")
    async def disambiguation(req: DisambiguationRequest):
        """Resolve ambiguity between similar-name characters."""
        t0 = time.perf_counter()
        try:
            candidates = _disambiguate(req.query, req.locale, req.candidates, req.franchise_hint)
        except ImportError:
            return _unavailable_response("gchar not installed", t0)
        except Exception as exc:
            return _error_response(str(exc), t0)

        if not candidates:
            return CharacterResponse(
                status=SidecarStatus.MISS,
                risk_flags=["not_found_in_gchar"],
                diagnostics={"latency_ms": (time.perf_counter() - t0) * 1000},
            ).to_dict()

        return CharacterResponse(
            status=SidecarStatus.OK,
            candidates=candidates,
            diagnostics={"latency_ms": (time.perf_counter() - t0) * 1000},
        ).to_dict()

    return app


# ── gchar integration (stub when library not installed) ──────────────────────

def _get_gchar():
    """Lazy import gchar."""
    import gchar
    return gchar


def _lookup_by_name(
    query: str, locale: str, franchise_hint: str
) -> list[CharacterCandidate]:
    """Query gchar for character by name."""
    try:
        gchar = _get_gchar()
        # gchar API: gchar.list_character_by_name(query, ...)
        results = list(gchar.list_character_by_name(
            query,
            limit=5,
            locale=locale if locale else "zh-CN",
        ))
        return _convert_gchar_results(results, query)
    except ImportError:
        raise
    except Exception:
        # Graceful degradation: empty results
        return []


def _fuzzy_search(
    query: str, locale: str, franchise_hint: str, max_candidates: int
) -> list[CharacterCandidate]:
    """Fuzzy character search."""
    try:
        gchar = _get_gchar()
        results = list(gchar.list_character_by_name(
            query,
            limit=max_candidates,
            locale=locale if locale else "zh-CN",
        ))
        candidates = _convert_gchar_results(results, query)
        # Mark as fuzzy since it's not exact lookup
        for c in candidates:
            c.risk_flags.append("fuzzy_candidate")
        return candidates
    except ImportError:
        raise
    except Exception:
        return []


def _disambiguate(
    query: str, locale: str, candidates_input: list[str], franchise_hint: str
) -> list[CharacterCandidate]:
    """Disambiguate between candidates using metadata (rarity, element, etc.)."""
    try:
        gchar = _get_gchar()
        results = list(gchar.list_character_by_name(
            query,
            limit=10,
            locale=locale if locale else "zh-CN",
        ))
        all_candidates = _convert_gchar_results(results, query)

        # If franchise hint provided, boost matching game characters
        if franchise_hint:
            for c in all_candidates:
                if franchise_hint.lower() in c.game.lower():
                    c.score += 0.1
            all_candidates.sort(key=lambda c: c.score, reverse=True)

        return all_candidates[:5]
    except ImportError:
        raise
    except Exception:
        return []


def _convert_gchar_results(
    gchar_results: list, query: str
) -> list[CharacterCandidate]:
    """Convert gchar result objects to CharacterCandidate."""
    candidates = []
    for r in gchar_results:
        metadata = {}
        for attr in ("element", "destiny", "path", "faction", "weapon"):
            val = getattr(r, attr, None)
            if val:
                metadata[attr] = val

        rarity = ""
        for attr in ("rarity", "star", "stars"):
            val = getattr(r, attr, None)
            if val is not None:
                rarity = str(val)
                break

        candidates.append(CharacterCandidate(
            display_name=getattr(r, "name", str(r)),
            aliases=list(getattr(r, "aliases", []) or []),
            game=getattr(r, "game", ""),
            game_entity_id=getattr(r, "id", ""),
            rarity=rarity,
            metadata=metadata,
            score=1.0 if query.lower() in str(getattr(r, "name", "")).lower() else 0.7,
        ))
    return candidates


# ── Response helpers ─────────────────────────────────────────────────────────

def _unavailable_response(error: str, t0: float) -> dict:
    return CharacterResponse(
        status=SidecarStatus.UNAVAILABLE,
        risk_flags=["provider_unavailable"],
        diagnostics={
            "latency_ms": (time.perf_counter() - t0) * 1000,
            "error_message": error,
        },
    ).to_dict()


def _error_response(error: str, t0: float) -> dict:
    return CharacterResponse(
        status=SidecarStatus.ERROR,
        risk_flags=["provider_error"],
        diagnostics={
            "latency_ms": (time.perf_counter() - t0) * 1000,
            "error_message": error,
        },
    ).to_dict()


# ── Main ─────────────────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(description="gchar character provider sidecar")
    parser.add_argument("--port", type=int, default=9101, help="Listen port (default: 9101)")
    parser.add_argument("--host", type=str, default="127.0.0.1", help="Listen host (default: 127.0.0.1)")
    args = parser.parse_args()

    app = create_app()
    uvicorn.run(app, host=args.host, port=args.port)


if __name__ == "__main__":
    main()
