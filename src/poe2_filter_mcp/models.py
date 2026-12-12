"""Pydantic models conforming to schemas/theme-schema.json and MCP tool payloads."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

ValidColor = Literal[
    "Red",
    "Green",
    "Blue",
    "Brown",
    "White",
    "Yellow",
    "Cyan",
    "Grey",
    "Orange",
    "Pink",
    "Purple",
]

ValidEffectColor = Literal[
    "None",
    "Red",
    "Green",
    "Blue",
    "Brown",
    "White",
    "Yellow",
    "Cyan",
    "Grey",
    "Orange",
    "Pink",
    "Purple",
]

ValidIconShape = Literal[
    "Circle",
    "Diamond",
    "Hexagon",
    "Square",
    "Star",
    "Triangle",
    "Cross",
    "Moon",
    "Raindrop",
    "Kite",
    "Pentagon",
    "UpsideDownHouse",
]

ValidBaseStyle = Literal[
    "NORMAL",
    "DARKMODE",
    "ZEN",
    "AURA",
    "COBALT",
    "MYTHIC",
    "NEBULA",
    "SUNPRISM",
    "VAAL",
]

StrictnessLevel = Literal[
    "0-SOFT",
    "1-REGULAR",
    "2-SEMI-STRICT",
    "3-STRICT",
    "4-VERY-STRICT",
    "5-UBER-STRICT",
    "6-UBER-PLUS-STRICT",
]


class RGBA(BaseModel):
    """RGBA color channel integers strictly bounded to 0-255."""

    model_config = ConfigDict(extra="forbid")

    r: int = Field(..., ge=0, le=255)
    g: int = Field(..., ge=0, le=255)
    b: int = Field(..., ge=0, le=255)
    a: int = Field(255, ge=0, le=255)

    def to_poe_string(self) -> str:
        """Render as PoE 2 integer RGBA format (never hex)."""
        r = max(0, min(255, int(self.r)))
        g = max(0, min(255, int(self.g)))
        b = max(0, min(255, int(self.b)))
        a = max(0, min(255, int(self.a)))
        return f"{r} {g} {b} {a}"


class MinimapIcon(BaseModel):
    """PoE 2 MinimapIcon directive model."""

    size: Literal[-1, 0, 1, 2]
    color: ValidColor
    shape: ValidIconShape

    def to_poe_string(self) -> str:
        if self.size == -1:
            return "-1"
        return f"{self.size} {self.color} {self.shape}"


class PlayEffect(BaseModel):
    """PoE 2 PlayEffect beam directive model."""

    color: ValidEffectColor
    temp: bool = False

    def to_poe_string(self) -> str:
        if self.color == "None":
            return "None"
        return f"{self.color} Temp" if self.temp else self.color


class RuleStyle(BaseModel):
    """Single visual rule mapped to NeverSink block headers via header_regex."""

    id: str = Field(..., min_length=1)
    label: str = Field(..., min_length=1)
    sample_item: str = ""
    header_regex: str = Field(..., min_length=1)
    font_size: int | None = Field(default=None, ge=18, le=45)
    text: RGBA
    border: RGBA | None = None
    background: RGBA
    minimap_icon: MinimapIcon | None = None
    play_effect: PlayEffect | None = None


class Theme(BaseModel):
    """Complete loot filter theme definition."""

    id: str = Field(..., pattern=r"^[a-z0-9_]+$")
    name: str = Field(..., min_length=1)
    tagline: str = ""
    recommended_base_style: ValidBaseStyle = "NORMAL"
    rules: list[RuleStyle] = Field(..., min_length=1)


class ThemeBundle(BaseModel):
    """Top-level theme bundle conforming to schemas/theme-schema.json."""

    schema_version: Literal["1.0.0"] = "1.0.0"
    game_version: str = "PoE2-1.0.0"
    themes: list[Theme] = Field(..., min_length=1)

    @field_validator("themes")
    @classmethod
    def check_unique_theme_ids(cls, v: list[Theme]) -> list[Theme]:
        seen: set[str] = set()
        for theme in v:
            if theme.id in seen:
                raise ValueError(f"Duplicate theme id in bundle: {theme.id}")
            seen.add(theme.id)
        return v


class ValidationIssue(BaseModel):
    """Single diagnostic issue returned by validate_poe2_filter."""

    line: int
    severity: Literal["error", "warning"]
    message: str


class ValidationReport(BaseModel):
    """Structured result from validate_poe2_filter."""

    valid: bool
    error_count: int
    warning_count: int
    line_count: int
    block_count: int
    issues: list[ValidationIssue]
