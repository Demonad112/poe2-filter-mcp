"""Unit tests for poe2_filter_mcp.validator."""

from poe2_filter_mcp.validator import validate_filter_text

VALID_POE2_FILTER = """# Valid PoE 2 v1.0.0 filter
Import "custom_overrides.filter" Optional

Show # $type->waystones $tier->t15
\tClass == "Waystones"
\tWaystoneTier >= 15
\tCorrupted False
\tSetFontSize 40
\tSetTextColor 255 255 255 255
\tSetBorderColor 255 42 84 255
\tSetBackgroundColor 43 8 16 250
\tMinimapIcon 0 Red Square
\tPlayEffect Red
\tPlayAlertSound 6 250
\tContinue

Show # $type->rare $tier->t4
\tUnidentifiedItemTier >= 4
\tRarity >= Rare
\tSockets >= 2
\tSetFontSize 36
\tPlayEffect Green Temp
"""


def test_valid_poe2_filter_passes():
    report = validate_filter_text(VALID_POE2_FILTER, console_safe=True)
    assert report.valid is True
    assert report.error_count == 0
    assert report.warning_count == 0
    assert report.block_count == 2


def test_flags_poe1_legacy_keywords():
    bad_filter = """Show
\tLinkedSockets >= 5
\tSocketGroup RGB
\tMapTier >= 14
\tElderItem True
"""
    report = validate_filter_text(bad_filter)
    assert report.valid is False
    assert report.error_count == 4
    messages = " ".join(i.message for i in report.issues)
    assert "LinkedSockets" in messages
    assert "WaystoneTier" in messages


def test_flags_hex_colors_and_bounds():
    bad_colors = """Show
\tSetTextColor #FF00AA
\tSetBorderColor 300 0 0 255
\tSetFontSize 60
\tMinimapIcon 0 Neon Star
\tPlayEffect Red Permanent
"""
    report = validate_filter_text(bad_colors)
    assert report.valid is False
    assert report.error_count == 5


def test_console_safe_flags_custom_alert_sound():
    pc_only = """Show
\tBaseType == "Divine Orb"
\tCustomAlertSound "divine.mp3" 300
"""
    pc_report = validate_filter_text(pc_only, console_safe=False)
    assert pc_report.valid is True

    console_report = validate_filter_text(pc_only, console_safe=True)
    assert console_report.valid is False
    assert console_report.error_count == 1
    assert "PC-only" in console_report.issues[0].message
