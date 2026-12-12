"""MCP server entrypoint for poe2-filter-mcp (supports stdio and streamable-http)."""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
from typing import Any

try:
    from mcp.server.mcpserver import MCPServer
except ImportError:  # pragma: no cover - mcp 1.x fallback
    from mcp.server.fastmcp import FastMCP as MCPServer  # type: ignore[no-redef]

from poe2_filter_mcp.differ import diff_filter_texts
from poe2_filter_mcp.github_client import (
    fetch_neversink_filter_file,
    list_neversink_filters_metadata,
)
from poe2_filter_mcp.parser import extract_taxonomy, load_filter_text
from poe2_filter_mcp.patcher import (
    apply_theme_text,
    generate_rule_block,
    load_starter_bundle,
    load_theme_schema,
    resolve_theme,
)
from poe2_filter_mcp.validator import load_keywords_spec, validate_filter_text

mcp = MCPServer(
    "poe2-filter-mcp",
    instructions=(
        "Path of Exile 2 (v1.0.0+) loot filter MCP server. Fetch NeverSink releases, "
        "inspect $type->/$tier-> taxonomy, validate PoE 2 syntax, apply RGBA themes, "
        "diff filters semantically, and generate custom rule blocks."
    ),
)


async def _resolve_filter_source(source: str) -> str:
    """Resolve a filter source: 'neversink:<strictness>[:<style>[:<ref>]]', file path, or raw text."""
    s = source.strip()
    if s.lower().startswith("neversink:"):
        parts = s.split(":")
        strictness = parts[1] if len(parts) > 1 and parts[1] else "4-VERY-STRICT"
        base_style = parts[2] if len(parts) > 2 and parts[2] else "NORMAL"
        ref = parts[3] if len(parts) > 3 and parts[3] else "main"
        fetched = await fetch_neversink_filter_file(
            strictness=strictness,
            base_style=base_style,
            ref=ref,
        )
        return Path(fetched["cache_path"]).read_text(encoding="utf-8-sig")

    return load_filter_text(source)


# ---------------------------------------------------------------------------
# MCP Tools (7)
# ---------------------------------------------------------------------------


@mcp.tool()
async def list_neversink_filters(refresh_cache: bool = False) -> dict[str, Any]:
    """List available NeverSink PoE 2 strictness files, (STYLE) preset folders, and latest GitHub release metadata."""
    return await list_neversink_filters_metadata(refresh_cache=refresh_cache)


@mcp.tool()
async def fetch_neversink_filter(
    strictness: str = "4-VERY-STRICT",
    base_style: str = "NORMAL",
    ref: str = "main",
    refresh_cache: bool = False,
) -> dict[str, Any]:
    """Download and cache a raw .filter file from NeverSinkDev/NeverSink-Filter-for-PoE2 (6-hour local TTL)."""
    return await fetch_neversink_filter_file(
        strictness=strictness,
        base_style=base_style,
        ref=ref,
        refresh_cache=refresh_cache,
    )


@mcp.tool()
async def inspect_filter_taxonomy(
    filter_path_or_text: str,
    type_filter: str | None = None,
) -> dict[str, Any]:
    """Parse a .filter file and extract every NeverSink $type-> and $tier-> combination with block counts and sample conditions."""
    raw_text = await _resolve_filter_source(filter_path_or_text)
    return extract_taxonomy(raw_text, type_filter=type_filter)


@mcp.tool()
async def apply_theme_to_filter(
    filter_source: str,
    theme: str | dict[str, Any] = "obsidian_neon",
    console_safe: bool = False,
    output_path: str | None = None,
    theme_id: str | None = None,
) -> dict[str, Any]:
    """Deterministically patch a PoE 2 .filter file with a built-in theme, inline Theme JSON, local JSON file, or HTTPS URL."""
    raw_text = await _resolve_filter_source(filter_source)
    resolved_theme = await resolve_theme(theme, theme_id=theme_id)
    result = apply_theme_text(raw_text, resolved_theme, console_safe=console_safe)

    patched_text: str = result.pop("patched_text")
    written_path: str | None = None
    if output_path:
        dest = Path(output_path).expanduser()
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(patched_text, encoding="utf-8")
        written_path = str(dest)

    response: dict[str, Any] = {
        "output_path": written_path,
        "theme_id": result["theme_id"],
        "theme_name": result["theme_name"],
        "console_safe": result["console_safe"],
        "patched_blocks": result["patched_blocks"],
        "total_patched": result["total_patched"],
        "custom_sounds_replaced": result["custom_sounds_replaced"],
        "warnings": result["warnings"],
        "preview_snippet": result["preview_snippet"],
        "patched_text_length": len(patched_text),
    }
    if written_path is None and len(patched_text) <= 12000:
        response["patched_text"] = patched_text
    return response


@mcp.tool()
async def validate_poe2_filter(
    filter_path_or_text: str,
    console_safe: bool = False,
) -> dict[str, Any]:
    """Run strict static syntax validation tailored to Path of Exile 2 v1.0.0 loot filters."""
    raw_text = await _resolve_filter_source(filter_path_or_text)
    report = validate_filter_text(raw_text, console_safe=console_safe)
    return report.model_dump()


@mcp.tool()
async def diff_filters(
    filter_a: str,
    filter_b: str,
) -> dict[str, Any]:
    """Compare two PoE 2 .filter files semantically by NeverSink $type-> and $tier-> rule groups."""
    text_a = await _resolve_filter_source(filter_a)
    text_b = await _resolve_filter_source(filter_b)
    return diff_filter_texts(text_a, text_b)


@mcp.tool()
def generate_custom_rule_block(
    action: str = "Show",
    conditions: dict[str, Any] | None = None,
    style_preset: str = "obsidian_neon:currency_t1",
    comment: str = "",
    console_safe: bool = False,
) -> dict[str, Any]:
    """Generate and validate a syntactically valid PoE 2 Show/Hide/Minimal rule block ready to prepend."""
    return generate_rule_block(
        action=action,
        conditions=conditions,
        style_preset=style_preset,
        comment=comment,
        console_safe=console_safe,
    )


# ---------------------------------------------------------------------------
# MCP Resources (3)
# ---------------------------------------------------------------------------


@mcp.resource("poe2://syntax/keywords", mime_type="application/json")
def resource_syntax_keywords() -> str:
    """Machine-readable JSON of valid PoE 2 v1.0.0 filter keywords, operators, color enums, and icon shapes."""
    return json.dumps(load_keywords_spec(), indent=2)


@mcp.resource("poe2://themes/starters", mime_type="application/json")
def resource_starter_themes() -> str:
    """Starter theme bundle (Obsidian Neon, Gilded Classic, Tactical Minimalist)."""
    return load_starter_bundle().model_dump_json(indent=2)


@mcp.resource("poe2://schema/theme", mime_type="application/json")
def resource_theme_schema() -> str:
    """JSON Schema contract (schemas/theme-schema.json) shared with poe2-filter-codex."""
    return json.dumps(load_theme_schema(), indent=2)


# ---------------------------------------------------------------------------
# MCP Prompts (2)
# ---------------------------------------------------------------------------


@mcp.prompt("audit-my-filter")
def prompt_audit_my_filter(filter_source: str, console_safe: bool = False) -> str:
    """Guide an AI agent to audit a PoE 2 loot filter for syntax errors, console safety, and visual clutter."""
    return (
        f"Audit the Path of Exile 2 loot filter at `{filter_source}` (console_safe={console_safe}):\n"
        "1. Run `validate_poe2_filter` with the specified `console_safe` flag and report any errors, legacy PoE 1 keywords, or PC-only CustomAlertSound issues.\n"
        "2. Run `inspect_filter_taxonomy` and check for visual hierarchy hotspots:\n"
        "   - Are T15 Waystones visually distinct from T14 and below (dedicated red border + persistent beam)?\n"
        "   - Do Tier 4-5 identified-tier rares (`UnidentifiedItemTier >= 4`) stand out from generic yellow rares?\n"
        "   - Are inverted solid-fill plates reserved strictly for jackpot tiers (Currency T1, Uniques T1, Waystones T15)?\n"
        "   - Are small Gold piles and low currency de-emphasized with reduced background alpha?\n"
        "3. Provide a concise prioritized fix list and offer to apply a starter theme or generate custom override blocks."
    )


@mcp.prompt("build-custom-theme")
def prompt_build_custom_theme() -> str:
    """Interactive 3-question workflow to design a theme-schema.json payload and patch NeverSink's latest release."""
    return (
        "Help the user build a custom Path of Exile 2 loot filter theme conforming to `poe2://schema/theme`:\n"
        "1. Ask 3 focused questions in one message:\n"
        "   - Mapping speed & strictness target (`2-SEMI-STRICT` through `6-UBER-PLUS-STRICT`)?\n"
        "   - Screen brightness / visual aesthetic (dark high-contrast neon, classic jewel tones, or low-strain matte minimalist)?\n"
        "   - Build-specific crafting bases or uniques to highlight at the top of the filter (plus PC vs Console sync)?\n"
        "2. Read `poe2://themes/starters` as a baseline and produce a valid Theme JSON using strictly integer RGBA (0-255, no hex).\n"
        "3. Fetch NeverSink's latest filter with `fetch_neversink_filter`, verify tags with `inspect_filter_taxonomy`, "
        "apply the theme with `apply_theme_to_filter`, and run `validate_poe2_filter` on the output."
    )


# ---------------------------------------------------------------------------
# CLI Entrypoint
# ---------------------------------------------------------------------------


def main() -> None:
    parser = argparse.ArgumentParser(description="Run the poe2-filter-mcp server.")
    parser.add_argument(
        "--transport",
        choices=["stdio", "streamable-http", "http"],
        default=os.environ.get("MCP_TRANSPORT", "stdio"),
        help="Transport protocol (default: stdio; set MCP_TRANSPORT=http for streamable-http).",
    )
    parser.add_argument(
        "--host",
        default=os.environ.get("HOST", "0.0.0.0"),
        help="Bind host for streamable-http transport (default: 0.0.0.0).",
    )
    parser.add_argument(
        "--port",
        type=int,
        default=int(os.environ.get("PORT", "8000")),
        help="Bind port for streamable-http transport (default: 8000).",
    )
    args = parser.parse_args()

    if args.transport in {"http", "streamable-http"}:
        if hasattr(mcp, "settings"):
            mcp.settings.host = args.host
            mcp.settings.port = args.port
            mcp.run(transport="streamable-http")
        else:
            mcp.run(transport="streamable-http", host=args.host, port=args.port)
    else:
        mcp.run(transport="stdio")


if __name__ == "__main__":
    main()
