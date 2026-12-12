"""Semantic block differ for PoE 2 .filter files grouped by NeverSink $type-> / $tier-> tags."""

from __future__ import annotations

from collections import defaultdict
from typing import Any

from poe2_filter_mcp.parser import FilterBlock, parse_filter_blocks


def _group_blocks(blocks: list[FilterBlock]) -> dict[str, list[FilterBlock]]:
    grouped: dict[str, list[FilterBlock]] = defaultdict(list)
    for blk in blocks:
        grouped[blk.semantic_key].append(blk)
    return grouped


def _actions_summary(blocks: list[FilterBlock]) -> list[str]:
    return sorted({b.action for b in blocks})


def _base_types_set(blocks: list[FilterBlock]) -> set[str]:
    result: set[str] = set()
    for blk in blocks:
        result.update(blk.base_types)
    return result


def diff_filter_texts(filter_a_text: str, filter_b_text: str) -> dict[str, Any]:
    """Compare two .filter files semantically by ($type->, $tier->) rule groups."""
    _, blocks_a = parse_filter_blocks(filter_a_text)
    _, blocks_b = parse_filter_blocks(filter_b_text)

    grouped_a = _group_blocks(blocks_a)
    grouped_b = _group_blocks(blocks_b)

    keys_a = set(grouped_a.keys())
    keys_b = set(grouped_b.keys())

    added_blocks: list[dict[str, Any]] = []
    for key in sorted(keys_b - keys_a):
        blks = grouped_b[key]
        added_blocks.append(
            {
                "semantic_key": key,
                "actions": _actions_summary(blks),
                "block_count": len(blks),
                "sample_header": blks[0].header_line,
            }
        )

    removed_blocks: list[dict[str, Any]] = []
    for key in sorted(keys_a - keys_b):
        blks = grouped_a[key]
        removed_blocks.append(
            {
                "semantic_key": key,
                "actions": _actions_summary(blks),
                "block_count": len(blks),
                "sample_header": blks[0].header_line,
            }
        )

    visibility_changes: list[dict[str, Any]] = []
    base_type_deltas: list[dict[str, Any]] = []

    for key in sorted(keys_a & keys_b):
        blks_a = grouped_a[key]
        blks_b = grouped_b[key]

        actions_a = _actions_summary(blks_a)
        actions_b = _actions_summary(blks_b)
        if actions_a != actions_b:
            visibility_changes.append(
                {
                    "semantic_key": key,
                    "from_actions": actions_a,
                    "to_actions": actions_b,
                    "count_a": len(blks_a),
                    "count_b": len(blks_b),
                }
            )

        bt_a = _base_types_set(blks_a)
        bt_b = _base_types_set(blks_b)
        added_bt = sorted(bt_b - bt_a)
        removed_bt = sorted(bt_a - bt_b)
        if added_bt or removed_bt:
            base_type_deltas.append(
                {
                    "semantic_key": key,
                    "added_base_types": added_bt,
                    "removed_base_types": removed_bt,
                }
            )

    return {
        "summary": {
            "blocks_in_a": len(blocks_a),
            "blocks_in_b": len(blocks_b),
            "semantic_groups_in_a": len(keys_a),
            "semantic_groups_in_b": len(keys_b),
            "added_group_count": len(added_blocks),
            "removed_group_count": len(removed_blocks),
            "visibility_change_count": len(visibility_changes),
            "base_type_delta_count": len(base_type_deltas),
        },
        "added_blocks": added_blocks,
        "removed_blocks": removed_blocks,
        "visibility_changes": visibility_changes,
        "base_type_deltas": base_type_deltas,
    }
