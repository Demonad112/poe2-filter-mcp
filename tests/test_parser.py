"""Unit tests for poe2_filter_mcp.parser."""

from poe2_filter_mcp.parser import extract_taxonomy, parse_filter_blocks

SAMPLE_FILTER = """# Header comment
# NeverSink's PoE 2 Filter

Show # $type->currency $tier->t1 %D0
\tClass == "Currency"
\tBaseType == "Divine Orb" "Mirror of Kalandra"
\tSetFontSize 45
\tSetTextColor 255 0 0 255
\tSetBackgroundColor 255 255 255 255
\tPlayAlertSound 6 300

Show # $type->waystones $tier->t15
\tClass == "Waystones"
\tWaystoneTier >= 15
\tSetFontSize 40
\tSetBorderColor 255 42 84 255

Hide # $type->rare $tier->low
\tRarity == Rare
\tAreaLevel >= 65
\tSetFontSize 22
"""


def test_parse_filter_blocks_extracts_preamble_and_metadata():
    preamble, blocks = parse_filter_blocks(SAMPLE_FILTER)
    assert "NeverSink's PoE 2 Filter" in preamble
    assert len(blocks) == 3

    b0 = blocks[0]
    assert b0.action == "Show"
    assert b0.type_tag == "currency"
    assert b0.tier_tag == "t1"
    assert b0.base_types == ["Divine Orb", "Mirror of Kalandra"]
    assert b0.styles["SetFontSize"] == "45"
    assert b0.styles["PlayAlertSound"] == "6 300"

    b2 = blocks[2]
    assert b2.action == "Hide"
    assert b2.type_tag == "rare"
    assert b2.tier_tag == "low"


def test_extract_taxonomy_and_type_filter():
    tax = extract_taxonomy(SAMPLE_FILTER)
    assert tax["total_blocks"] == 3
    assert tax["matched_groups"] == 3

    filtered = extract_taxonomy(SAMPLE_FILTER, type_filter="waystones")
    assert filtered["matched_groups"] == 1
    assert filtered["taxonomy"][0]["type"] == "waystones"
    assert filtered["taxonomy"][0]["tier"] == "t15"
