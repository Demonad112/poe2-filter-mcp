"""Unit tests for poe2_filter_mcp.differ."""

from poe2_filter_mcp.differ import diff_filter_texts

FILTER_A = """Show # $type->currency $tier->t1
\tBaseType == "Divine Orb" "Mirror of Kalandra"

Show # $type->currency $tier->t5
\tBaseType == "Orb of Transmutation"

Show # $type->waystones $tier->t10
\tWaystoneTier == 10
"""

FILTER_B = """Show # $type->currency $tier->t1
\tBaseType == "Divine Orb" "Mirror of Kalandra" "Perfect Jeweller's Orb"

Hide # $type->currency $tier->t5
\tBaseType == "Orb of Transmutation"

Show # $type->waystones $tier->t15
\tWaystoneTier >= 15
"""


def test_semantic_diff_detects_visibility_and_basetype_deltas():
    diff = diff_filter_texts(FILTER_A, FILTER_B)
    assert diff["summary"]["added_group_count"] == 1
    assert diff["summary"]["removed_group_count"] == 1
    assert diff["summary"]["visibility_change_count"] == 1
    assert diff["summary"]["base_type_delta_count"] == 1

    assert diff["added_blocks"][0]["semantic_key"] == "$type->waystones | $tier->t15"
    assert diff["removed_blocks"][0]["semantic_key"] == "$type->waystones | $tier->t10"
    assert diff["visibility_changes"][0]["from_actions"] == ["Show"]
    assert diff["visibility_changes"][0]["to_actions"] == ["Hide"]
    assert diff["base_type_deltas"][0]["added_base_types"] == ["Perfect Jeweller's Orb"]
