"""PoE 2 v1.0.0 static loot filter syntax validator."""

from __future__ import annotations

import json
import re
from importlib import resources
from typing import Any

from poe2_filter_mcp.models import ValidationIssue, ValidationReport

_KEYWORDS_CACHE: dict[str, Any] | None = None

HEX_COLOR_RE = re.compile(r"#[0-9a-fA-F]{3,8}\b")
IMPORT_RE = re.compile(r'^Import\s+"[^"]+"(?:\s+Optional)?\s*$')
OPERATORS = {"==", "=", "!=", ">=", "<=", ">", "<"}


def load_keywords_spec() -> dict[str, Any]:
    """Load bundled PoE 2 v1.0.0 keywords reference JSON."""
    global _KEYWORDS_CACHE
    if _KEYWORDS_CACHE is None:
        data_file = resources.files("poe2_filter_mcp.data").joinpath("poe2-keywords.json")
        _KEYWORDS_CACHE = json.loads(data_file.read_text(encoding="utf-8"))
    return _KEYWORDS_CACHE


def _strip_comment(line: str) -> str:
    """Strip inline `#` comments outside of double-quoted strings."""
    in_quotes = False
    for idx, ch in enumerate(line):
        if ch == '"':
            in_quotes = not in_quotes
        elif ch == "#" and not in_quotes:
            return line[:idx].strip()
    return line.strip()


def _parse_int(token: str) -> int | None:
    try:
        return int(token)
    except ValueError:
        return None


def validate_filter_text(
    raw_text: str,
    console_safe: bool = False,
) -> ValidationReport:
    """Run strict PoE 2 v1.0.0 static syntax validation on filter text."""
    spec = load_keywords_spec()
    block_starters = set(spec["block_starters"])
    valid_conditions: dict[str, Any] = spec["conditions"]
    legacy_poe1: dict[str, str] = spec["legacy_poe1_conditions"]
    valid_actions: dict[str, Any] = spec["actions"]
    valid_colors = set(spec["colors"])
    valid_shapes = set(spec["icon_shapes"])
    valid_rarities = set(spec["rarities"])
    valid_booleans = set(spec["booleans"])

    if raw_text.startswith("\ufeff"):
        raw_text = raw_text[1:]

    lines = raw_text.splitlines()
    issues: list[ValidationIssue] = []
    in_block = False
    block_count = 0

    for lineno, raw_line in enumerate(lines, start=1):
        stripped = _strip_comment(raw_line)
        if not stripped:
            continue

        tokens = stripped.split()
        key = tokens[0]
        args = tokens[1:]

        if key == "Import":
            if not IMPORT_RE.match(stripped):
                issues.append(
                    ValidationIssue(
                        line=lineno,
                        severity="error",
                        message='Invalid Import syntax. Expected: Import "<filename>" [Optional]',
                    )
                )
            continue

        if key in block_starters:
            if args:
                issues.append(
                    ValidationIssue(
                        line=lineno,
                        severity="error",
                        message=f"Block starter '{key}' cannot have non-comment arguments: {' '.join(args)}",
                    )
                )
            in_block = True
            block_count += 1
            continue

        if not in_block:
            issues.append(
                ValidationIssue(
                    line=lineno,
                    severity="error",
                    message=f"Directive '{key}' appears outside a Show/Hide/Minimal block.",
                )
            )
            continue

        if key == "Continue":
            if args:
                issues.append(
                    ValidationIssue(
                        line=lineno,
                        severity="error",
                        message=f"'Continue' takes no arguments, found: {' '.join(args)}",
                    )
                )
            continue

        if key in legacy_poe1:
            issues.append(
                ValidationIssue(
                    line=lineno,
                    severity="error",
                    message=f"Legacy PoE 1 keyword '{key}' is not valid in PoE 2: {legacy_poe1[key]}",
                )
            )
            continue

        if key in {"SetTextColor", "SetBorderColor", "SetBackgroundColor"}:
            if HEX_COLOR_RE.search(stripped):
                issues.append(
                    ValidationIssue(
                        line=lineno,
                        severity="error",
                        message=f"{key} uses hex color syntax; PoE 2 strictly requires 3 or 4 RGBA integers (0-255).",
                    )
                )
                continue
            if len(args) not in (3, 4):
                issues.append(
                    ValidationIssue(
                        line=lineno,
                        severity="error",
                        message=f"{key} requires 3 or 4 integer values (R G B [A]), got {len(args)}.",
                    )
                )
                continue
            for idx, tok in enumerate(args):
                val = _parse_int(tok)
                if val is None or not (0 <= val <= 255):
                    issues.append(
                        ValidationIssue(
                            line=lineno,
                            severity="error",
                            message=f"{key} channel {idx + 1} value {tok!r} is out of bounds (must be integer 0-255).",
                        )
                    )
            continue

        if key == "SetFontSize":
            if len(args) != 1:
                issues.append(
                    ValidationIssue(
                        line=lineno,
                        severity="error",
                        message=f"SetFontSize requires exactly 1 integer (18-45), got {len(args)}.",
                    )
                )
                continue
            val = _parse_int(args[0])
            if val is None or not (18 <= val <= 45):
                issues.append(
                    ValidationIssue(
                        line=lineno,
                        severity="error",
                        message=f"SetFontSize value {args[0]!r} must be an integer between 18 and 45.",
                    )
                )
            continue

        if key == "MinimapIcon":
            if not args:
                issues.append(
                    ValidationIssue(
                        line=lineno,
                        severity="error",
                        message="MinimapIcon requires '-1' or 'Size Color Shape'.",
                    )
                )
                continue
            size = _parse_int(args[0])
            if size == -1:
                if len(args) > 1:
                    issues.append(
                        ValidationIssue(
                            line=lineno,
                            severity="warning",
                            message="MinimapIcon -1 removes the icon; trailing arguments are ignored.",
                        )
                    )
                continue
            if size not in (0, 1, 2) or len(args) != 3:
                issues.append(
                    ValidationIssue(
                        line=lineno,
                        severity="error",
                        message="MinimapIcon requires Size (0, 1, or 2), Color, and Shape (or '-1').",
                    )
                )
                continue
            color, shape = args[1], args[2]
            if color not in valid_colors:
                issues.append(
                    ValidationIssue(
                        line=lineno,
                        severity="error",
                        message=f"Invalid MinimapIcon color {color!r}. Valid colors: {', '.join(sorted(valid_colors))}.",
                    )
                )
            if shape not in valid_shapes:
                issues.append(
                    ValidationIssue(
                        line=lineno,
                        severity="error",
                        message=f"Invalid MinimapIcon shape {shape!r}. Valid shapes: {', '.join(sorted(valid_shapes))}.",
                    )
                )
            continue

        if key == "PlayEffect":
            if not args or len(args) > 2:
                issues.append(
                    ValidationIssue(
                        line=lineno,
                        severity="error",
                        message="PlayEffect requires 'None' or 'Color [Temp]'.",
                    )
                )
                continue
            if args[0] == "None":
                if len(args) > 1:
                    issues.append(
                        ValidationIssue(
                            line=lineno,
                            severity="error",
                            message="PlayEffect None does not accept additional arguments.",
                        )
                    )
                continue
            if args[0] not in valid_colors:
                issues.append(
                    ValidationIssue(
                        line=lineno,
                        severity="error",
                        message=f"Invalid PlayEffect color {args[0]!r}. Valid colors: None, {', '.join(sorted(valid_colors))}.",
                    )
                )
            if len(args) == 2 and args[1] != "Temp":
                issues.append(
                    ValidationIssue(
                        line=lineno,
                        severity="error",
                        message=f"Invalid PlayEffect modifier {args[1]!r}; only 'Temp' is allowed.",
                    )
                )
            continue

        if key in {"PlayAlertSound", "PlayAlertSoundPositional"}:
            if not args or len(args) > 2:
                issues.append(
                    ValidationIssue(
                        line=lineno,
                        severity="error",
                        message=f"{key} requires 'None' or 'Id [Volume]'.",
                    )
                )
                continue
            if args[0] == "None":
                continue
            sound_id = _parse_int(args[0])
            if sound_id is None or not (1 <= sound_id <= 16):
                issues.append(
                    ValidationIssue(
                        line=lineno,
                        severity="error",
                        message=f"{key} ID {args[0]!r} must be 'None' or an integer 1-16.",
                    )
                )
            if len(args) == 2:
                vol = _parse_int(args[1])
                if vol is None or not (0 <= vol <= 300):
                    issues.append(
                        ValidationIssue(
                            line=lineno,
                            severity="error",
                            message=f"{key} volume {args[1]!r} must be an integer 0-300.",
                        )
                    )
            continue

        if key in {"CustomAlertSound", "CustomAlertSoundOptional"}:
            if not args:
                issues.append(
                    ValidationIssue(
                        line=lineno,
                        severity="error",
                        message=f'{key} requires a quoted audio filename (e.g. "alert.mp3").',
                    )
                )
            if console_safe:
                issues.append(
                    ValidationIssue(
                        line=lineno,
                        severity="error",
                        message=f"{key} is PC-only and incompatible with console_safe=true (Xbox/PS5). Replace with PlayAlertSound 1-16.",
                    )
                )
            continue

        if key in valid_actions:
            continue

        if key in valid_conditions:
            cond_meta = valid_conditions[key]
            cond_type = cond_meta["type"]
            if not args:
                issues.append(
                    ValidationIssue(
                        line=lineno,
                        severity="error",
                        message=f"Condition '{key}' is missing a value.",
                    )
                )
                continue

            if cond_type == "boolean":
                if len(args) != 1 or args[0] not in valid_booleans:
                    issues.append(
                        ValidationIssue(
                            line=lineno,
                            severity="error",
                            message=f"Boolean condition '{key}' expects True or False, got {' '.join(args)!r}.",
                        )
                    )
            elif cond_type == "rarity":
                idx = 1 if args[0] in OPERATORS else 0
                if idx >= len(args) or args[idx] not in valid_rarities:
                    issues.append(
                        ValidationIssue(
                            line=lineno,
                            severity="error",
                            message=f"Rarity expects one of {', '.join(sorted(valid_rarities))}, got {' '.join(args)!r}.",
                        )
                    )
            elif cond_type == "numeric":
                idx = 1 if args[0] in OPERATORS else 0
                if idx >= len(args) or _parse_int(args[idx]) is None:
                    issues.append(
                        ValidationIssue(
                            line=lineno,
                            severity="error",
                            message=f"Numeric condition '{key}' expects an integer value, got {' '.join(args)!r}.",
                        )
                    )
            continue

        issues.append(
            ValidationIssue(
                line=lineno,
                severity="warning",
                message=f"Unrecognized keyword '{key}' for PoE 2 v1.0.0; verify spelling or patch notes.",
            )
        )

    error_count = sum(1 for i in issues if i.severity == "error")
    warning_count = sum(1 for i in issues if i.severity == "warning")

    return ValidationReport(
        valid=error_count == 0,
        error_count=error_count,
        warning_count=warning_count,
        line_count=len(lines),
        block_count=block_count,
        issues=issues,
    )
