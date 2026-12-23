# Ydsz Monorepo — Version Compatibility Matrix

This document tracks the tested and supported version combinations across the
five Python packages that make up the Ydsz Worker system.

> **Root package version scheme:** `ydsz-worker` uses `X.Y.YYMMDD` (release
> batch + build date), consistent with its image tag and Git tag. Sub-packages
> (`ydsz-harness`, `ydsz-gateway`, `ydsz-memory`, `ydsz-browser`) keep their own
> semantic versioning.

## Package overview

| Package | PyPI name | Current version | Role |
|---------|-----------|-----------------|------|
| ydsz-worker | `ydsz-worker` | `0.5.261223` | Root package (FastAPI server + CLI + dashboard) |
| ydsz-harness | `ydsz-harness` | `1.0.16` | Agent harness runtime (SOUL, skills, experts, plugins) |
| ydsz-gateway | `ydsz-gateway` | `1.0.8` | IM channel gateway (DingTalk, WeCom, Feishu, Telegram, QQ, Slack, WhatsApp) |
| ydsz-browser | `ydsz-browser` | `1.0.1` | Browser automation (CDP) |
| ydsz-memory | `ydsz-memory` | `1.0.9` | Memory system (episodic, semantic storage) |

## Root dependency constraints

From `pyproject.toml` (`[project.dependencies]`):

```
ydsz-harness[all] >= 1.0.16
ydsz-gateway     >= 1.0.8
ydsz-browser     >= 1.0.1
ydsz-memory      >= 1.0.9
```

Proxy-capable transports are pinned explicitly: `httpx[socks]>=0.27` (pulls
`socksio`) and `python-socks>=2.4` for websockets, so `ALL_PROXY=socks5h://…`
works for model calls, channel probes and browser CDP attachment.

## Cross-package dependency graph

```
ydsz-worker (root)
├── ydsz-harness[all] >= 1.0.16
│   ├── ydsz-browser  >= 1.0.1   (core dep)
│   └── ydsz-memory   >= 1.0.9   (core dep)
├── ydsz-gateway      >= 1.0.8
├── ydsz-browser      >= 1.0.1   (direct + via harness)
└── ydsz-memory       >= 1.0.9   (direct + via harness)
```

## Version compatibility rules

1. **Root always sets the floor.** The root package's `pyproject.toml` defines
   the minimum supported version of each sub-package. Sub-packages must not
   require a higher root version than what ships with them.

2. **Sub-package major version bumps require root major bump.** If harness
   goes from 1.x → 2.x (breaking API change), root must bump its major too.

3. **`mcp` pin must be aligned across all packages.** Root uses `>=1.9,<2`
   (workspace cap shared with `langchain-mcp-adapters`); harness uses
   `>=1.27.1,<3` upstream but the resolved workspace constraint must stay
   `<2`. Update all five `pyproject.toml` files together when this changes.

4. **`ruff` line-length should converge to 120.** Currently root uses 100 while
   sub-packages use 120. Plan to unify to 120 (or 100) across all packages.

## Release order

When shipping coordinated changes:

1. `ydsz-memory` (leaf — no sub-deps)
2. `ydsz-browser` (leaf — depends on memory only)
3. `ydsz-harness` (depends on browser + memory)
4. `ydsz-gateway` (independent of harness)
5. `ydsz-worker` (root — depends on all)

## CI checks

`.github/workflows/ci-versions.yml` runs on PRs that touch `pyproject.toml`
files and verifies dependency constraints parse without conflict.
