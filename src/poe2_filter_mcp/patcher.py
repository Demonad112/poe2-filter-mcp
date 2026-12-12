"""Deterministic RGBA theme patcher and custom PoE 2 rule block generator."""

from __future__ import annotations

import json
import re
from importlib import resources
from pathlib import Path
from typing import Any

from poe2_filter_mcp.github_client import fetch_remote_json
from poe2_filter_mcp.models import RuleStyle, Theme, ThemeBundle
from poe2_filter_mcp.parser import BLOCK_SPLIT_RE
from poe2_filter_mcp.validator import validate_filter_text

CUSTOM_SOUND_RE = re.compile(r"^\s*CustomAlertSound(?:Optional)?\b")
PLAY_ALERT_SOUND_RE = re.compile(r"^\s*PlayAlertSound(?:Positional)?\b")
STRING_LIST_CONDITIONS = {"Class", "BaseType", "HasExplicitMod", "HasEnchantment"}
NUMERIC_CONDITIONS = {
    "WaystoneTier",
    "UnidentifiedItemTier",
    "ItemLevel",
    "AreaLevel",
    "DropLevel",
    "StackSize",
    "GemLevel",
    "Quality",
    "Sockets",
    "Height",
    "Width",
    "BaseArmour",
    "BaseEvasion",
    "BaseEnergyShield",
    "BaseDefencePercentile",
    "CorruptedMods",
}
BOOLEAN_CONDITIONS = {
    "Corrupted",
    "Mirrored",
    "Identified",
    "HasImplicitMod",
    "AnyEnchantment",
    "HasVaalUniqueMod",
    "IsVaalUnique",
    "TwiceCorrupted",
}


def load_starter_bundle() -> ThemeBundle:
    """Load the bundled starter-themes.json validated against ThemeBundle."""
    data_file = resources.files("poe2_filter_mcp.data").joinpath("starter-themes.json")
    raw = json.loads(data_file.read_text(encoding="utf-8"))
    return ThemeBundle.model_validate(raw)


def load_theme_schema() -> dict[str, Any]:
    """Load the bundled schemas/theme-schema.json."""
    data_file = resources.files("poe2_filter_mcp.data").joinpath("theme-schema.json")
    return json.loads(data_file.read_text(encoding="utf-8"))


def _extract_theme_from_payload(payload: dict[str, Any], theme_id: str | None = None) -> Theme:
    """Validate and extract a Theme from either a ThemeBundle or single Theme dict."""
    if "themes" in payload:
        bundle = ThemeBundle.model_validate(payload)
        if theme_id:
            for t in bundle.themes:
                if t.id == theme_id:
                    return t
            available = ", ".join(t.id for t in bundle.themes)
            raise ValueError(f"Theme '{theme_id}' not found in bundle. Available: {available}")
        return bundle.themes[0]
    return Theme.model_validate(payload)


async def resolve_theme(theme: str | dict[str, Any], theme_id: str | None = None) -> Theme:
    """Resolve a built-in theme name, inline dict/JSON string, local file path, or HTTPS URL."""
    if isinstance(theme, dict):
        return _extract_theme_from_payload(theme, theme_id=theme_id)

    raw_str = theme.strip()
    if not raw_str:
        raise ValueError("Theme argument cannot be empty.")

    if raw_str.startswith(("https://", "http://")):
        payload = await fetch_remote_json(raw_str)
        if not isinstance(payload, dict):
            raise ValueError(f"Expected JSON object at {raw_str}")
        return _extract_theme_from_payload(payload, theme_id=theme_id)

    if raw_str.startswith("{"):
        payload = json.loads(raw_str)
        if not isinstance(payload, dict):
            raise ValueError("Inline theme JSON must be an object.")
        return _extract_theme_from_payload(payload, theme_id=theme_id)

    path = Path(raw_str).expanduser()
    if path.exists() and path.is_file():
        payload = json.loads(path.read_text(encoding="utf-8"))
        return _extract_theme_from_payload(payload, theme_id=theme_id)

    starter = load_starter_bundle()
    lookup_id = raw_str.lower()
    for t in starter.themes:
        if t.id == lookup_id:
            return t

    available = ", ".join(t.id for t in starter.themes)
    raise ValueError(
        f"Theme {theme!r} not found. Use a built-in theme ({available}), a JSON file path, an inline JSON object, or an HTTPS URL."
    )


def upsert_directive(lines: list[str], key: str, value: str | None) -> list[str]:
    """Replace an existing directive in a rule block, remove if value is None, or append if missing."""
    pattern = re.compile(rf"^\s*{re.escape(key)}\b")
    out: list[str] = []
    replaced = False

    for line in lines:
        if pattern.match(line):
            if value is not None and not replaced:
                out.append(f"\t{key} {value}\n")
            replaced = True
        else:
            out.append(line)

    if not replaced and value is not None:
        insert_idx = len(out)
        while insert_idx > 1 and not out[insert_idx - 1].strip():
            insert_idx -= 1
        if out and not out[insert_idx - 1].endswith("\n"):
            out[insert_idx - 1] += "\n"
        out.insert(insert_idx, f"\t{key} {value}\n")

    return out


def strip_custom_sounds(lines: list[str]) -> tuple[list[str], int]:
    """Replace PC-only CustomAlertSound lines with console-safe built-in PlayAlertSound."""
    has_builtin_sound = any(PLAY_ALERT_SOUND_RE.match(line) for line in lines)
    out: list[str] = []
    replaced_count = 0

    for line in lines:
        if CUSTOM_SOUND_RE.match(line):
            replaced_count += 1
            if not has_builtin_sound:
                out.append("\tPlayAlertSound 6 250\n")
                has_builtin_sound = True
        else:
            out.append(line)
    return out, replaced_count


def apply_theme_text(
    raw_filter_text: str,
    theme: Theme,
    console_safe: bool = False,
) -> dict[str, Any]:
    """Deterministically patch a .filter string with a validated Theme object."""
    if raw_filter_text.startswith("\ufeff"):
        raw_filter_text = raw_filter_text[1:]

    blocks = BLOCK_SPLIT_RE.split(raw_filter_text)
    stats: dict[str, int] = {r.id: 0 for r in theme.rules}
    warnings: list[str] = []
    patched_blocks: list[str] = []
    custom_sounds_replaced = 0
    compiled_rules: list[tuple[RuleStyle, re.Pattern[str]]] = [
        (r, re.compile(r.header_regex, re.IGNORECASE)) for r in theme.rules
    ]
    sample_patched_snippets: list[str] = []

    for block in blocks:
        if not block:
            continue
        lines = block.splitlines(keepends=True)
        if console_safe:
            lines, replaced = strip_custom_sounds(lines)
            custom_sounds_replaced += replaced

        if not block.startswith("Show"):
            patched_blocks.append("".join(lines))
            continue

        header = lines[0]
        matched_rule: RuleStyle | None = None
        for rule, pattern in compiled_rules:
            if pattern.search(header):
                matched_rule = rule
                lines = upsert_directive(lines, "SetTextColor", rule.text.to_poe_string())
                lines = upsert_directive(
                    lines,
                    "SetBorderColor",
                    rule.border.to_poe_string() if rule.border is not None else None,
                )
                lines = upsert_directive(lines, "SetBackgroundColor", rule.background.to_poe_string())
                if rule.font_size is not None:
                    lines = upsert_directive(lines, "SetFontSize", str(rule.font_size))
                if rule.minimap_icon is not None:
                    lines = upsert_directive(lines, "MinimapIcon", rule.minimap_icon.to_poe_string())
                if rule.play_effect is not None:
                    lines = upsert_directive(lines, "PlayEffect", rule.play_effect.to_poe_string())
                stats[rule.id] += 1
                break

        rendered = "".join(lines)
        patched_blocks.append(rendered)
        if matched_rule is not None and len(sample_patched_snippets) < 3:
            sample_patched_snippets.append(rendered.strip())

    for rule_id, count in stats.items():
        if count == 0:
            warnings.append(
                f"Rule '{rule_id}' matched 0 blocks. Run inspect_filter_taxonomy to verify $type->/$tier-> tags."
            )

    if console_safe and custom_sounds_replaced > 0:
        warnings.append(
            f"console_safe=true replaced {custom_sounds_replaced} CustomAlertSound directive(s) with PlayAlertSound 6 250."
        )

    patched_text = "".join(patched_blocks)
    preview_snippet = "\n\n".join(sample_patched_snippets) if sample_patched_snippets else patched_text[:800]

    return {
        "patched_text": patched_text,
        "theme_id": theme.id,
        "theme_name": theme.name,
        "console_safe": console_safe,
        "patched_blocks": stats,
        "total_patched": sum(stats.values()),
        "custom_sounds_replaced": custom_sounds_replaced,
        "warnings": warnings,
        "preview_snippet": preview_snippet,
    }


def _format_condition_line(key: str, value: Any) -> str:
    """Format a single PoE 2 condition key/value pair into valid .filter syntax."""
    if isinstance(value, bool):
        return f"\t{key} {'True' if value else 'False'}"

    if key in STRING_LIST_CONDITIONS:
        if isinstance(value, list):
            quoted = " ".join(f'"{item}"' for item in value)
            return f"\t{key} == {quoted}"
        s = str(value).strip()
        if s.startswith(("==", "=", "!=")) or '"' in s:
            return f"\t{key} {s}"
        return f'\t{key} == "{s}"'

    if key in NUMERIC_CONDITIONS:
        if isinstance(value, int):
            return f"\t{key} >= {value}"
        return f"\t{key} {str(value).strip()}"

    if key in BOOLEAN_CONDITIONS:
        s = str(value).strip().lower()
        return f"\t{key} {'True' if s in {'true', '1', 'yes'} else 'False'}"

    return f"\t{key} {str(value).strip()}"


def generate_rule_block(
    action: str = "Show",
    conditions: dict[str, Any] | None = None,
    style_preset: str = "obsidian_neon:currency_t1",
    comment: str = "",
    console_safe: bool = False,
) -> dict[str, Any]:
    """Generate and validate a ready-to-prepend PoE 2 Show/Hide/Minimal rule block."""
    if action not in {"Show", "Hide", "Minimal"}:
        raise ValueError(f"Invalid action {action!r}. Must be 'Show', 'Hide', or 'Minimal'.")

    header = f"{action} # {comment.strip()}" if comment.strip() else action
    lines: list[str] = [header]

    for key, val in (conditions or {}).items():
        lines.append(_format_condition_line(key, val))

    preset_clean = style_preset.strip().lower()
    if preset_clean and preset_clean != "none":
        starter = load_starter_bundle()
        if ":" in preset_clean:
            t_id, r_id = preset_clean.split(":", 1)
        else:
            t_id, r_id = "obsidian_neon", preset_clean

        theme = next((t for t in starter.themes if t.id == t_id), None)
        if not theme:
            available = ", ".join(t.id for t in starter.themes)
            raise ValueError(f"Unknown theme '{t_id}' in style_preset. Available: {available}")
        rule = next((r for r in theme.rules if r.id == r_id), None)
        if not rule:
            available_rules = ", ".join(r.id for r in theme.rules)
            raise ValueError(
                f"Unknown rule '{r_id}' in theme '{t_id}'. Available rules: {available_rules}"
            )

        lines.append(f"\tSetTextColor {rule.text.to_poe_string()}")
        if rule.border is not None:
            lines.append(f"\tSetBorderColor {rule.border.to_poe_string()}")
        lines.append(f"\tSetBackgroundColor {rule.background.to_poe_string()}")
        if rule.font_size is not None:
            lines.append(f"\tSetFontSize {rule.font_size}")
        if rule.minimap_icon is not None:
            lines.append(f"\tMinimapIcon {rule.minimap_icon.to_poe_string()}")
        if rule.play_effect is not None:
            lines.append(f"\tPlayEffect {rule.play_effect.to_poe_string()}")

    rule_block = "\n".join(lines) + "\n"
    validation = validate_filter_text(rule_block, console_safe=console_safe)

    return {
        "rule_block": rule_block,
        "valid": validation.valid,
        "validation": validation.model_dump(),
    }
