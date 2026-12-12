# poe2-filter-mcp

Standalone Model Context Protocol (MCP) server for **Path of Exile 2 (v1.0.0+)** loot filters.

Built with Python 3.11+, [MCP Python SDK](https://github.com/modelcontextprotocol/python-sdk) (`MCPServer` / `FastMCP`), `httpx`, and `pydantic`. Designed to run independently of the static GitHub Pages studio (`poe2-filter-codex`) while sharing the exact same JSON theme contract (`schemas/theme-schema.json`).

## Capabilities

### MCP Tools (7)
| Tool | Purpose |
| :--- | :--- |
| `list_neversink_filters` | Lists NeverSink PoE 2 strictness files, `(STYLE)` folders, and latest GitHub release metadata (6h cache). |
| `fetch_neversink_filter` | Downloads and caches a `.filter` file from `NeverSinkDev/NeverSink-Filter-for-PoE2` via `raw.githubusercontent.com`. |
| `inspect_filter_taxonomy` | Extracts every NeverSink `$type->` and `$tier->` header group with block counts, sample conditions, and current colors. |
| `apply_theme_to_filter` | Deterministically patches RGBA, font size, MinimapIcon, and PlayEffect directives using built-in themes (`obsidian_neon`, `gilded_classic`, `tactical_minimalist`), inline JSON, local files, or HTTPS URLs. Supports `console_safe=true`. |
| `validate_poe2_filter` | Static PoE 2 v1.0.0 syntax validator: checks block starters, RGBA bounds (`0–255`, rejects hex), font sizes (`18–45`), icon/beam enums, flags legacy PoE 1 keywords (`LinkedSockets`, `MapTier`, `ElderItem`), and checks console compatibility. |
| `diff_filters` | Semantic diff between two `.filter` files grouped by `$type->` and `$tier->` (added/removed blocks, visibility changes, `BaseType` deltas). |
| `generate_custom_rule_block` | Generates and validates a ready-to-prepend PoE 2 `Show`/`Hide`/`Minimal` rule block for custom crafting bases or build priorities. |

### MCP Resources (3)
- `poe2://syntax/keywords` — Machine-readable PoE 2 v1.0.0 keywords, operators, colors, and icon shapes.
- `poe2://themes/starters` — Bundled starter themes (**Obsidian Neon**, **Gilded Classic**, **Tactical Minimalist**).
- `poe2://schema/theme` — Shared `theme-schema.json` contract.

### MCP Prompts (2)
- `audit-my-filter` — End-to-end syntax, console-safety, and visual clutter audit.
- `build-custom-theme` — 3-question interactive workflow to generate a theme JSON and patch NeverSink's latest release.

## Guardrails
- **Strict Integer RGBA:** Never outputs hex codes in `.filter` files; all channels are bounded `0–255`.
- **Sound Preservation:** Never overwrites `PlayAlertSound`, `PlayAlertSoundPositional`, or `CustomAlertSound` unless `console_safe=true` (which converts PC-only `CustomAlertSound` to `PlayAlertSound 6 250` for Xbox/PS5 sync).
- **Zero BaseType Fabrication:** Upstream bases and taxonomy are sourced directly from `NeverSinkDev/NeverSink-Filter-for-PoE2`.

## Quick Start

### Install & Test Locally (`uv`)
```bash
git clone https://github.com/Demonad112/poe2-filter-mcp.git
cd poe2-filter-mcp
uv sync --extra dev
uv run pytest
```

### Run via `stdio` (Default for Claude Desktop, Claude Code, Gemini CLI, Cursor)
```bash
uv run poe2-filter-mcp
# or
python -m poe2_filter_mcp
```

### Run via Streamable HTTP (Optional Remote Deployment)
```bash
MCP_TRANSPORT=http PORT=8000 uv run poe2-filter-mcp
# or
uv run poe2-filter-mcp --transport streamable-http --host 0.0.0.0 --port 8000
```

### Inspect with Official MCP Inspector
```bash
npx @modelcontextprotocol/inspector uv run poe2-filter-mcp
```

### Client Configuration
Copy `mcp-config-example.json` into your MCP client configuration (Claude Desktop, `~/.claude.json`, or `~/.gemini/settings.json`) and update the repository path. Optionally set `GITHUB_TOKEN` to raise GitHub API limits from 60 to 5,000 req/hr.

## License
MIT
