"""
C5.5 — Release Clean Scanner.

Scans the codebase for third-party data leaks in release bundles.
Integrated into Patrol as a first-class issue type (release_pollution).

Blueprint ref: §C5.5 Provider Replace / Detach + Release Clean Patrol
"""

from __future__ import annotations

import os
from typing import Any, Dict, List, Optional

from .schemas import ReleaseCleanSummary


# ── Known third-party asset patterns to scan for ────────────────────────────

THIRD_PARTY_PATTERNS = [
    # Artist index
    "artist_anchor.jsonl",
    "artist_anchor.jsonl.gz",
    "anima_artist_index.json.gz",
    "ARTIST_TAGS.csv",
    # Site tags
    "site_tags.json",
    "site_tags.parquet",
    "site_tags_snapshot.parquet",
    "char_index.parquet",
    # Character index
    "character_index.json",
    "character_index.parquet",
    "recognition_profiles",
    # External provider data
    "gchar_sidecar",
    "danbooru_cache",
    "live_cache.db",
    # CDN / external images
    "cdn_images",
    "external_assets",
    # Unknown logs (should not be in release)
    "unknown_character_queries.jsonl",
]


def scan_release_boundary(
    repo_root: str,
    scan_paths: Optional[List[str]] = None,
) -> ReleaseCleanSummary:
    """Scan the repo for third-party data that shouldn't be in release.

    AR-17: release-clean is a Patrol continuous assertion.
    release_pollution is a BLOCK issue.

    Args:
        repo_root: Root directory of the repository.
        scan_paths: Optional specific paths to scan. If None, scans common locations.

    Returns:
        ReleaseCleanSummary with scan results.
    """
    if scan_paths is None:
        scan_paths = [
            os.path.join(repo_root, "app"),
            os.path.join(repo_root, "anima_assets"),
            os.path.join(repo_root, "data"),
        ]

    third_party_files: List[str] = []
    external_source_assets: List[str] = []

    for scan_path in scan_paths:
        if not os.path.isdir(scan_path):
            continue

        for root, dirs, files in os.walk(scan_path):
            # Skip __pycache__, node_modules, .git, venv, etc.
            dirs[:] = [d for d in dirs if d not in (
                "__pycache__", "node_modules", ".git", "venv", ".venv",
                "env", ".env", "dist", "build", ".next", ".nuxt",
            )]

            for fname in files:
                # Check for exact matches
                if fname in THIRD_PARTY_PATTERNS:
                    full_path = os.path.relpath(os.path.join(root, fname), repo_root)
                    third_party_files.append(full_path)
                    continue

                # Check for pattern matches
                for pattern in THIRD_PARTY_PATTERNS:
                    if pattern in fname and fname not in third_party_files:
                        full_path = os.path.relpath(os.path.join(root, fname), repo_root)
                        third_party_files.append(full_path)
                        break

            # Check for directories that are third-party assets
            for dname in dirs:
                for pattern in THIRD_PARTY_PATTERNS:
                    if pattern.replace(".jsonl", "").replace(".gz", "").replace(".parquet", "") in dname:
                        full_path = os.path.relpath(os.path.join(root, dname), repo_root)
                        # Skip if it's the source code itself (not data)
                        if "provider" not in full_path.lower() and "test" not in full_path.lower():
                            external_source_assets.append(full_path)
                        break

    # Check for unknown logs
    unknown_logs_present = False
    unknown_log_path = os.path.join(repo_root, "data", "unknown_character_queries.jsonl")
    if os.path.isfile(unknown_log_path):
        unknown_logs_present = True
        third_party_files.append(os.path.relpath(unknown_log_path, repo_root))

    clean = len(third_party_files) == 0 and len(external_source_assets) == 0

    notes = ""
    if not clean:
        notes = (
            f"Found {len(third_party_files)} third-party file(s) and "
            f"{len(external_source_assets)} external source asset(s) in release scope."
        )

    return ReleaseCleanSummary(
        scanned=True,
        clean=clean,
        third_party_files=third_party_files,
        external_source_assets=external_source_assets,
        unknown_logs_present=unknown_logs_present,
        notes=notes,
    )
