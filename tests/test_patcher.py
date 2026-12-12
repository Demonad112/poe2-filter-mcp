"""Unit tests for poe2_filter_mcp.patcher."""

import pytest

from poe2_filter_mcp.patcher import (
    apply_theme_text,
    generate_rule_block,
    load_starter_bundle,
    resolve_theme,
)
from poe2_filter_mcp.validator import validate_filter_text

SAMPLE_FILTER = """Show # $type->currency $tier->t1
\tClass == "Currency"
\tBaseType == "Divine Orb"
\tSetFontSize 42
\tSetTextColor 255 0 0 255
\tSetBackgroundColor 255 255 255 255
\tCustomAlertSound "divine.mp3" 300

Show # $type->waystones $tier->t15
\tClass == "Waystones"
\tWaystoneTier >= 15
\tSetFontSize 36
\tPlayAlertSound 2 250

Hide # $type->gold $tier->small
\tBaseType == "Gold"
\tStackSize < 100
"""


@pytest.mark.asyncio
async def test_apply_theme_preserves_sounds_by_default():
    theme = await resolve_theme("obsidian_neon")
    result = apply_theme_text(SAMPLE_FILTER, theme, console_safe=False)

    patched = result["patched_text"]
    assert result["patched_blocks"]["currency_t1"] == 1
    assert result["patched_blocks"]["waystones_t15"] == 1
    assert 'CustomAlertSound "divine.mp3" 300' in patched
    assert "PlayAlertSound 2 250" in patched
    assert "SetTextColor 217 4 41 255" in patched
    assert "SetBorderColor 255 42 84 255" in patched
    assert "MinimapIcon 0 White Star" in patched
    assert "PlayEffect Red" in patched
    assert "#" not in "\n".join(
        line for line in patched.splitlines() if line.strip().startswith("Set")
    )


@pytest.mark.asyncio
async def test_apply_theme_console_safe_replaces_custom_sound():
    theme = await resolve_theme("gilded_classic")
    result = apply_theme_text(SAMPLE_FILTER, theme, console_safe=True)

    patched = result["patched_text"]
    assert result["custom_sounds_replaced"] == 1
    assert "CustomAlertSound" not in patched
    assert "PlayAlertSound 6 250" in patched

    report = validate_filter_text(patched, console_safe=True)
    assert report.valid is True
    assert report.error_count == 0


def test_starter_themes_bundle_contains_all_three():
    bundle = load_starter_bundle()
    ids = [t.id for t in bundle.themes]
    assert ids == ["obsidian_neon", "gilded_classic", "tactical_minimalist"]


def test_generate_custom_rule_block_validates_cleanly():
    res = generate_rule_block(
        action="Show",
        conditions={
            "Class": "Bows",
            "BaseType": ["Dualstring Bow", "Gemini Bow"],
            "ItemLevel": 82,
            "Rarity": ">= Rare",
        },
        style_preset="obsidian_neon:rare_t4_5",
        comment="Endgame bow bases",
        console_safe=True,
    )
    assert res["valid"] is True
    block = res["rule_block"]
    assert "Show # Endgame bow bases" in block
    assert 'BaseType == "Dualstring Bow" "Gemini Bow"' in block
    assert "ItemLevel >= 82" in block
    assert "SetTextColor 82 255 184 255" in block
