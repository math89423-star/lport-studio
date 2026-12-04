"""
Node R — ProviderFactory.

Builds real provider instances for production use.
Handles path resolution, graceful degradation, and healthcheck reporting.

Hard constraints:
  - No character data files created
  - No hardcoded character mappings
  - All data read-only from external sources
  - Provider failures never crash the pipeline
"""

from __future__ import annotations

import logging
import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional

from .providers.base import ResolverProvider
from .providers.empty_provider import EmptyProvider
from .providers.site_tags_provider import SiteTagsSnapshotProvider
from .providers.live_danbooru_provider import LiveDanbooruProvider
from .providers.gchar_provider import GcharProvider

_logger = logging.getLogger(__name__)

# ── Path constants ────────────────────────────────────────────────────────────

_PROJECT_ROOT = Path(__file__).parent.parent.parent.parent.parent.parent.parent

_SITE_TAGS_DIR = (
    _PROJECT_ROOT / "third" / "external_sources" / "character_provider_probe"
    / "deepghs_site_tags" / "danbooru.donmai.us"
)
_TAGS_JSON = _SITE_TAGS_DIR / "tags.json"
_TAG_ALIASES_PARQUET = _SITE_TAGS_DIR / "tag_aliases.parquet"


@dataclass
class ProviderManifestEntry:
    """Single provider entry for the manifest."""
    provider_id: str
    provider_type: str
    capabilities: List[str]
    mode: str
    enabled: bool
    fixture: bool
    mock: bool
    source: str
    snapshot_path: str = ""
    snapshot_version: str = ""
    health_status: str = "unchecked"
    last_checked_at: str = ""
    notes: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return {
            "provider_id": self.provider_id,
            "provider_type": self.provider_type,
            "capabilities": self.capabilities,
            "mode": self.mode,
            "enabled": self.enabled,
            "fixture": self.fixture,
            "mock": self.mock,
            "source": self.source,
            "snapshot_path": self.snapshot_path,
            "snapshot_version": self.snapshot_version,
            "health_status": self.health_status,
            "last_checked_at": self.last_checked_at,
            "notes": self.notes,
        }


@dataclass
class ProviderManifest:
    """Complete provider manifest for C6.1A."""
    entries: List[ProviderManifestEntry] = field(default_factory=list)
    generated_at: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return {
            "generated_at": self.generated_at,
            "providers": [e.to_dict() for e in self.entries],
        }


def build_real_providers(
    *,
    enable_live_danbooru: bool = True,
    live_danbooru_mode: str = "hybrid",
    enable_gchar: bool = True,
) -> List[ResolverProvider]:
    """Build the production provider list with real external data.

    Order matters: site_tags first (primary E2 verifier), then live (E3 fallback),
    then gchar (E1 name source).

    Each provider is constructed with graceful degradation:
    - site_tags: if tags.json missing → provider loads but returns MISS (healthcheck fail)
    - live: mode=offline → never calls network
    - gchar: sidecar unreachable → provider returns UNAVAILABLE

    Returns:
        Ordered list of ResolverProvider instances. Never empty — EmptyProvider
        is appended as ultimate fallback.
    """
    providers: List[ResolverProvider] = []

    # ── 1. site_tags snapshot (E2 — primary token verifier) ────────────────
    site_tags = _build_site_tags()
    providers.append(site_tags)

    # ── 2. Live Danbooru (E3/E4 — online token verifier) ──────────────────
    if enable_live_danbooru:
        live = LiveDanbooruProvider(mode=live_danbooru_mode)
        providers.append(live)

    # ── 3. gchar sidecar (E1 — name/disambiguation source, optional) ──────
    if enable_gchar:
        gchar = GcharProvider()
        providers.append(gchar)

    # ── 4. EmptyProvider (ultimate fallback — never crashes) ───────────────
    providers.append(EmptyProvider())

    return providers


def _build_site_tags() -> SiteTagsSnapshotProvider:
    """Build SiteTagsSnapshotProvider pointing at real snapshot data.

    Data lives at: third/external_sources/character_provider_probe/
                  deepghs_site_tags/danbooru.donmai.us/
    """
    tags_path = str(_TAGS_JSON) if _TAGS_JSON.exists() else ""
    aliases_path = str(_TAG_ALIASES_PARQUET) if _TAG_ALIASES_PARQUET.exists() else ""

    if not tags_path:
        _logger.warning(
            "[ProviderFactory] site_tags tags.json not found at %s — provider will be empty",
            _TAGS_JSON,
        )

    version = "site_tags@danbooru.donmai.us"
    if tags_path:
        try:
            mtime = os.path.getmtime(tags_path)
            from datetime import datetime, timezone
            dt = datetime.fromtimestamp(mtime, tz=timezone.utc)
            version = f"site_tags@danbooru.donmai.us@{dt.strftime('%Y-%m-%d')}"
        except OSError:
            pass

    return SiteTagsSnapshotProvider(
        tags_path=tags_path,
        aliases_path=aliases_path,
        snapshot_version=version,
    )


def generate_provider_manifest(providers: List[ResolverProvider]) -> ProviderManifest:
    """Generate a C6.1A provider manifest from a list of providers.

    Each provider is healthchecked and categorized by type/capabilities/mode.
    """
    from datetime import datetime, timezone

    entries: List[ProviderManifestEntry] = []
    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    for p in providers:
        provider_id = getattr(p, "id", "unknown")
        is_fixture = "fixture" in provider_id.lower()
        is_mock = "mock" in provider_id.lower() or "empty" in provider_id.lower()
        is_online = getattr(p, "is_online", False)

        # Capabilities
        caps = getattr(p, "capabilities", set())
        cap_strs = sorted([c.value if hasattr(c, "value") else str(c) for c in caps])

        # Healthcheck
        health_status = "unchecked"
        notes = ""
        try:
            health = p.healthcheck()
            health_status = "ok" if health.available else "unavailable"
            if not health.available and health.error_message:
                notes = health.error_message
        except Exception as e:
            health_status = "error"
            notes = str(e)

        # Provider type classification
        if is_fixture:
            ptype = "fixture"
        elif is_mock:
            ptype = "fallback"
        elif "site_tags" in provider_id:
            ptype = "canonical_token"
        elif "live" in provider_id:
            ptype = "canonical_token"
        elif "gchar" in provider_id:
            ptype = "name_lookup"
        elif "character_index" in provider_id:
            ptype = "appearance"
        else:
            ptype = "unknown"

        # Snapshot info for site_tags
        snapshot_path = ""
        snapshot_version = ""
        if "site_tags" in provider_id:
            snapshot_path = getattr(p, "tags_path", "")
            snapshot_version = getattr(p, "snapshot_version", "")

        # Mode
        mode = "real_snapshot" if "site_tags" in provider_id else ""
        if not mode:
            mode = getattr(p, "mode", "online" if is_online else "offline")

        entries.append(ProviderManifestEntry(
            provider_id=provider_id,
            provider_type=ptype,
            capabilities=cap_strs,
            mode=mode,
            enabled=True,
            fixture=is_fixture,
            mock=is_mock,
            source=_describe_source(p),
            snapshot_path=snapshot_path,
            snapshot_version=snapshot_version,
            health_status=health_status,
            last_checked_at=now,
            notes=notes,
        ))

    return ProviderManifest(entries=entries, generated_at=now)


def _describe_source(provider: Any) -> str:
    """Describe the external data source for a provider."""
    pid = getattr(provider, "id", "")
    if "site_tags" in pid:
        return "deepghs/site_tags Danbooru snapshot (tags.json + tag_aliases.parquet)"
    if "live" in pid:
        return "https://danbooru.donmai.us (public tag API)"
    if "gchar" in pid:
        return "narugo1992/gchar REST sidecar (http://127.0.0.1:9101)"
    if "character_index" in pid:
        return "deepghs/character_index snapshot"
    if "fixture" in pid:
        return "synthetic test data (CI only)"
    if "empty" in pid:
        return "null provider (always MISS, release-clean fallback)"
    return "unknown"
