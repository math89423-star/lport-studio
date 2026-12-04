# gchar Character Provider Sidecar

REST sidecar wrapping [narugo1992/gchar](https://github.com/narugo1992/gchar) for game character name lookup and disambiguation.

## Status

**EXTERNAL_OPTIONAL_NOT_BUNDLED** — this sidecar is NOT part of L-Port core. L-Port communicates via HTTP only. If this sidecar is down, the L-Port pipeline MUST NOT crash.

## Install

```bash
cd third/external_adapters/gchar_character_provider
python -m venv .venv
source .venv/bin/activate  # or .venv\Scripts\activate on Windows
pip install -r requirements.txt
```

## Run

```bash
python app.py --port 9101
```

## API

| Method | Endpoint | Purpose |
|--------|----------|---------|
| GET | `/health` | Health check + gchar availability |
| POST | `/api/character/name-lookup` | Exact name lookup (E1) |
| POST | `/api/character/fuzzy-search` | Fuzzy name search (E1) |
| POST | `/api/character/disambiguation` | Resolve ambiguity between candidates (E1) |

### Example

```bash
curl -X POST http://127.0.0.1:9101/api/character/name-lookup \
  -H "Content-Type: application/json" \
  -d '{"query": "大黑塔", "locale": "zh-CN", "franchise_hint": "崩坏星穹铁道"}'
```

## Limitations

- Evidence level is ALWAYS E1 (name only)
- NEVER returns `token_verified=true`
- Cannot be used as canonical token source
- P0 cases like 大黑塔/The Herta may miss (gchar coverage gap)
- Miss does NOT mean Node R failure — falls through to site_tags/Live
