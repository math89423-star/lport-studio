"""Embedding capability detection — scan filesystem, resolve injection rules."""
from __future__ import annotations
from typing import List, Optional
from pathlib import Path
from ._accessors import get_profile


# ═══════════════════════════════════════════════════════════════════════
# Embedding Capability Detection (Phase 1 Task 1.3)
# ═══════════════════════════════════════════════════════════════════════

_EMBEDDING_CANDIDATES = [
    "EasyNegative",
    "badhandv4",
    "bad-hands-5",
    "negative_hand",
    "ng_deepnegative_v1_75t",
]

# Common file extensions for embedding files
_EMBEDDING_EXTENSIONS = (".pt", ".safetensors", ".bin", ".ckpt")


def detect_available_embeddings(search_paths: List[str]) -> dict:
    """Detect which embedding files are available on the local filesystem.

    Does NOT blindly assume embeddings exist. Only reports files that are
    actually present in the search paths.

    Args:
        search_paths: List of directory paths to search for embedding files.
            Common paths: ComfyUI/models/embeddings, stable-diffusion-webui/embeddings,
            or user-configured embeddings_path.

    Returns:
        dict with keys:
            search_paths: the paths searched
            detected_embeddings: [{name, path}, ...]
            missing_embeddings: [{name, reason}, ...]
    """
    from pathlib import Path as _Path

    detected = []
    missing = []

    valid_paths = [p for p in search_paths if _Path(p).is_dir()]
    if not valid_paths:
        return {
            "search_paths": search_paths,
            "detected_embeddings": [],
            "missing_embeddings": [
                {"name": c, "reason": "no_valid_search_paths"}
                for c in _EMBEDDING_CANDIDATES
            ],
        }

    for candidate in _EMBEDDING_CANDIDATES:
        found = False
        for search_path in valid_paths:
            search_dir = _Path(search_path)
            for ext in _EMBEDDING_EXTENSIONS:
                file_path = search_dir / f"{candidate}{ext}"
                if file_path.exists():
                    detected.append({"name": candidate, "path": str(file_path)})
                    found = True
                    break
            if found:
                break
        if not found:
            missing.append({"name": candidate, "reason": "not_found"})

    return {
        "search_paths": search_paths,
        "detected_embeddings": detected,
        "missing_embeddings": missing,
    }


def resolve_embedding_injection(
    profile_name: str,
    embedding_capability: dict,
    *,
    search_paths: Optional[List[str]] = None,
) -> dict:
    """Decide which detected embeddings to inject based on profile configuration.

    Rules:
    1. Not detected → NOT injected (recorded as skipped with reason "not_found").
    2. Detected but profile does not allow → NOT injected (skipped: "profile_disallowed").
    3. Detected and profile allows → injected into embedding_negative_triggers.

    Args:
        profile_name: Checkpoint profile name.
        embedding_capability: Result from detect_available_embeddings().
            If None or empty, runs detection with provided search_paths.
        search_paths: Fallback search paths if capability is None/empty.

    Returns:
        dict with keys:
            injected_embeddings: [str, ...]  — trigger tokens to inject
            optional_embedding_suggestions: [{name, reason}, ...]
            skipped_embeddings: [{name, reason}, ...]
            embedding_trace: full trace dict
    """
    # Normalize: if no capability provided, run detection
    if not embedding_capability or not embedding_capability.get("detected_embeddings", []):
        if search_paths:
            embedding_capability = detect_available_embeddings(search_paths)
        else:
            embedding_capability = {"detected_embeddings": [], "missing_embeddings": []}

    profile = get_profile(profile_name)
    allowed = set(t.lower() for t in profile.get("allowed_embeddings", []))

    detected_map = {e["name"].lower(): e for e in embedding_capability.get("detected_embeddings", [])}
    missing_names = {e["name"].lower() for e in embedding_capability.get("missing_embeddings", [])}

    injected = []
    optional_suggestions = []
    skipped = []

    for candidate in _EMBEDDING_CANDIDATES:
        c_lower = candidate.lower()

        if c_lower in detected_map:
            # Detected — check profile permission
            if c_lower in allowed:
                injected.append(candidate)
            else:
                skipped.append({"name": candidate, "reason": "profile_disallowed"})
        elif c_lower in missing_names:
            skipped.append({"name": candidate, "reason": "not_found"})
            optional_suggestions.append({
                "name": candidate,
                "reason": (
                    "not_found — install this embedding to improve hand/anatomy quality. "
                    "Place in ComfyUI/models/embeddings/"
                ),
            })
        else:
            # Not in capability results — search paths invalid or not scanned
            skipped.append({"name": candidate, "reason": "not_scanned"})

    trace = {
        "search_paths": embedding_capability.get("search_paths", search_paths or []),
        "detected_embeddings": embedding_capability.get("detected_embeddings", []),
        "injected_embeddings": [
            {"name": n} for n in injected
        ],
        "optional_embedding_suggestions": optional_suggestions,
        "skipped_embeddings": skipped,
    }

    return {
        "injected_embeddings": injected,
        "optional_embedding_suggestions": optional_suggestions,
        "skipped_embeddings": skipped,
        "embedding_trace": trace,
    }

