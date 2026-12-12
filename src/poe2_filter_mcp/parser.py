"""Parser and NeverSink $type-> / $tier-> taxonomy extractor for PoE 2 .filter files."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

BLOCK_SPLIT_RE = re.compile(r"(?m)(?=^(?:Show|Hide|Minimal)\b)")
BLOCK_HEADER_RE = re.compile(r"^(Show|Hide|Minimal)\b(.*)$")
TYPE_TAG_RE = re.compile(r"\$type->([^\s#]+)", re.IGNORECASE)
TIER_TAG_RE = re.compile(r"\$tier->([^\s#]+)", re.IGNORECASE)
QUOTED_STR_RE = re.compile(r'"([^"]+)"')

CONDITION_KEYS = {
    "Class",
    "BaseType",
    "Rarity",
    "ItemLevel",
    "AreaLevel",
    "DropLevel",
    "WaystoneTier",
    "UnidentifiedItemTier",
    "StackSize",
    "GemLevel",
    "Quality",
    "Sockets",
    "Corrupted",
    "Mirrored",
    "Identified",
    "Height",
    "Width",
    "HasExplicitMod",
    "HasImplicitMod",
    "AnyEnchantment",
    "HasEnchantment",
    "BaseArmour",
    "BaseEvasion",
    "BaseEnergyShield",
    "BaseDefencePercentile",
    "CorruptedMods",
    "HasVaalUniqueMod",
    "IsVaalUnique",
    "TwiceCorrupted",
}

STYLE_KEYS = {
    "SetTextColor",
    "SetBorderColor",
    "SetBackgroundColor",
    "SetFontSize",
    "MinimapIcon",
    "PlayEffect",
    "PlayAlertSound",
    "PlayAlertSoundPositional",
    "CustomAlertSound",
    "CustomAlertSoundOptional",
}


@dataclass
class FilterBlock:
    """Structured representation of a single PoE 2 Show/Hide/Minimal rule block."""

    index: int
    start_line: int
    action: str
    header_line: str
    type_tag: str | None
    tier_tag: str | None
    raw_text: str
    conditions: dict[str, list[str]] = field(default_factory=dict)
    styles: dict[str, str] = field(default_factory=dict)
    base_types: list[str] = field(default_factory=list)
    has_continue: bool = False

    @property
    def semantic_key(self) -> str:
        if self.type_tag or self.tier_tag:
            return f"$type->{self.type_tag or 'unknown'} | $tier->{self.tier_tag or 'none'}"
        cond_sig = "; ".join(
            f"{k}:{','.join(v)}" for k, v in sorted(self.conditions.items())
        )
        return f"untagged:{self.action}:{cond_sig[:120]}"


def load_filter_text(filter_path_or_text: str) -> str:
    """Resolve input as either a local file path or raw .filter text."""
    candidate = filter_path_or_text.strip()
    if not candidate:
        raise ValueError("Empty filter input provided.")

    if "\n" not in candidate and len(candidate) < 512:
        p = Path(candidate).expanduser()
        if p.exists() and p.is_file():
            return p.read_text(encoding="utf-8-sig")

    return filter_path_or_text


def parse_filter_blocks(raw_text: str) -> tuple[str, list[FilterBlock]]:
    """Split a .filter file into its leading preamble and structured FilterBlock objects."""
    if not raw_text:
        return "", []

    if raw_text.startswith("\ufeff"):
        raw_text = raw_text[1:]

    parts = BLOCK_SPLIT_RE.split(raw_text)
    preamble = ""
    blocks: list[FilterBlock] = []
    current_line = 1

    for part in parts:
        if not part:
            continue
        lines = part.splitlines()
        header = lines[0] if lines else ""
        match = BLOCK_HEADER_RE.match(header)
        if not match:
            preamble += part
            current_line += part.count("\n")
            continue

        action = match.group(1)
        type_m = TYPE_TAG_RE.search(header)
        tier_m = TIER_TAG_RE.search(header)

        conditions: dict[str, list[str]] = {}
        styles: dict[str, str] = {}
        base_types: list[str] = []
        has_continue = False

        for line in lines[1:]:
            stripped = line.split("#", 1)[0].strip()
            if not stripped:
                continue
            tokens = stripped.split(None, 1)
            key = tokens[0]
            val = tokens[1].strip() if len(tokens) > 1 else ""

            if key == "Continue":
                has_continue = True
            elif key in CONDITION_KEYS:
                conditions.setdefault(key, []).append(val)
                if key == "BaseType":
                    quoted = QUOTED_STR_RE.findall(val)
                    if quoted:
                        base_types.extend(quoted)
                    else:
                        cleaned = re.sub(r"^(?:==|=|!=)\s*", "", val).strip()
                        if cleaned:
                            base_types.append(cleaned)
            elif key in STYLE_KEYS:
                styles[key] = val

        blocks.append(
            FilterBlock(
                index=len(blocks),
                start_line=current_line,
                action=action,
                header_line=header.strip(),
                type_tag=type_m.group(1) if type_m else None,
                tier_tag=tier_m.group(1) if tier_m else None,
                raw_text=part,
                conditions=conditions,
                styles=styles,
                base_types=base_types,
                has_continue=has_continue,
            )
        )
        current_line += part.count("\n")

    return preamble, blocks


def extract_taxonomy(
    raw_text: str,
    type_filter: str | None = None,
) -> dict[str, Any]:
    """Group filter blocks by ($type->, $tier->, action) with sample conditions & colors."""
    _, blocks = parse_filter_blocks(raw_text)
    grouped: dict[tuple[str, str, str], dict[str, Any]] = {}

    tf = type_filter.strip().lower() if type_filter else None

    for blk in blocks:
        t_val = blk.type_tag or "untagged"
        tier_val = blk.tier_tag or "none"

        if tf and tf not in t_val.lower() and tf not in tier_val.lower():
            continue

        key = (t_val, tier_val, blk.action)
        if key not in grouped:
            sample_conds: list[str] = []
            for ck in ("Class", "BaseType", "WaystoneTier", "UnidentifiedItemTier", "Rarity", "GemLevel", "StackSize", "ItemLevel", "AreaLevel"):
                if ck in blk.conditions:
                    sample_conds.append(f"{ck} {blk.conditions[ck][0]}")
                if len(sample_conds) >= 4:
                    break

            grouped[key] = {
                "type": t_val,
                "tier": tier_val,
                "action": blk.action,
                "block_count": 0,
                "sample_conditions": sample_conds,
                "current_colors": {
                    k: blk.styles[k]
                    for k in (
                        "SetTextColor",
                        "SetBorderColor",
                        "SetBackgroundColor",
                        "SetFontSize",
                        "MinimapIcon",
                        "PlayEffect",
                    )
                    if k in blk.styles
                },
            }

        grouped[key]["block_count"] += 1

    entries = sorted(
        grouped.values(),
        key=lambda x: (x["type"] == "untagged", x["type"], x["tier"], x["action"]),
    )
    return {
        "total_blocks": len(blocks),
        "matched_groups": len(entries),
        "type_filter": type_filter,
        "taxonomy": entries,
    }
