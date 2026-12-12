"""Integration smoke tests for FastMCP tool, resource, and prompt registration."""

import json

import pytest

from poe2_filter_mcp.server import (
    apply_theme_to_filter,
    diff_filters,
    generate_custom_rule_block,
    inspect_filter_taxonomy,
    mcp,
    resource_starter_themes,
    resource_syntax_keywords,
    resource_theme_schema,
    validate_poe2_filter,
)


@pytest.mark.asyncio
async def test_mcp_registers_all_tools_resources_and_prompts():
    tools = await mcp.list_tools()
    tool_names = {t.name for t in tools}
    assert tool_names == {
        "list_neversink_filters",
        "fetch_neversink_filter",
        "inspect_filter_taxonomy",
        "apply_theme_to_filter",
        "validate_poe2_filter",
        "diff_filters",
        "generate_custom_rule_block",
    }

    resources = await mcp.list_resources()
    resource_uris = {str(r.uri) for r in resources}
    assert resource_uris == {
        "poe2://syntax/keywords",
        "poe2://themes/starters",
        "poe2://schema/theme",
    }

    prompts = await mcp.list_prompts()
    prompt_names = {p.name for p in prompts}
    assert prompt_names == {"audit-my-filter", "build-custom-theme"}


@pytest.mark.asyncio
async def test_end_to_end_local_tools_workflow(tmp_path):
    sample = (
        'Show # $type->currency $tier->t1\n'
        '\tBaseType == "Divine Orb"\n'
        '\tCustomAlertSound "divine.mp3" 300\n'
    )
    out_file = tmp_path / "patched.filter"

    tax = await inspect_filter_taxonomy(sample)
    assert tax["total_blocks"] == 1

    patched = await apply_theme_to_filter(
        filter_source=sample,
        theme="tactical_minimalist",
        console_safe=True,
        output_path=str(out_file),
    )
    assert out_file.exists()
    assert patched["total_patched"] == 1
    assert patched["custom_sounds_replaced"] == 1

    val = await validate_poe2_filter(str(out_file), console_safe=True)
    assert val["valid"] is True

    d = await diff_filters(sample, str(out_file))
    assert d["summary"]["blocks_in_a"] == 1
    assert d["summary"]["blocks_in_b"] == 1

    custom = generate_custom_rule_block(
        action="Show",
        conditions={"Class": "Waystones", "WaystoneTier": 15},
        style_preset="gilded_classic:waystones_t15",
        comment="T15 priority",
    )
    assert custom["valid"] is True

    assert "WaystoneTier" in json.loads(resource_syntax_keywords())["conditions"]
    assert len(json.loads(resource_starter_themes())["themes"]) == 3
    assert json.loads(resource_theme_schema())["title"] == "PoE2FilterThemeBundle"
