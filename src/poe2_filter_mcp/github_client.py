"""Upstream GitHub client for NeverSink-Filter-for-PoE2 with 6-hour disk caching."""

from __future__ import annotations

import hashlib
import json
import os
import re
import time
from pathlib import Path
from typing import Any
from urllib.parse import quote

import httpx

UPSTREAM_OWNER = "NeverSinkDev"
UPSTREAM_REPO = "NeverSink-Filter-for-PoE2"
GITHUB_API_BASE = f"https://api.github.com/repos/{UPSTREAM_OWNER}/{UPSTREAM_REPO}"
RAW_BASE = f"https://raw.githubusercontent.com/{UPSTREAM_OWNER}/{UPSTREAM_REPO}"

DEFAULT_CACHE_DIR = Path(
    os.environ.get("POE2_FILTER_CACHE_DIR", Path.home() / ".cache" / "poe2-filter-mcp")
)
CACHE_TTL_SECONDS = 6 * 60 * 60  # 6 hours

VALID_STRICTNESS: tuple[str, ...] = (
    "0-SOFT",
    "1-REGULAR",
    "2-SEMI-STRICT",
    "3-STRICT",
    "4-VERY-STRICT",
    "5-UBER-STRICT",
    "6-UBER-PLUS-STRICT",
)

VALID_STYLES: tuple[str, ...] = (
    "NORMAL",
    "DARKMODE",
    "ZEN",
    "AURA",
    "COBALT",
    "MYTHIC",
    "NEBULA",
    "SUNPRISM",
    "VAAL",
    "CUSTOMSOUNDS",
)

USER_AGENT = "poe2-filter-mcp/1.0.0 (+https://github.com/Demonad112/poe2-filter-mcp)"


def _github_headers() -> dict[str, str]:
    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": USER_AGENT,
        "X-GitHub-Api-Version": "2022-11-28",
    }
    token = os.environ.get("GITHUB_TOKEN", "").strip()
    if token:
        headers["Authorization"] = f"Bearer {token}"
    return headers


def _is_cache_fresh(path: Path, ttl_seconds: int = CACHE_TTL_SECONDS) -> bool:
    if not path.exists():
        return False
    age = time.time() - path.stat().st_mtime
    return age < ttl_seconds


def _sanitize_segment(value: str) -> str:
    """Prevent path traversal when constructing cache filenames."""
    cleaned = re.sub(r"[^A-Za-z0-9._-]", "_", value.strip())
    if not cleaned or cleaned in {".", ".."}:
        raise ValueError(f"Invalid path segment: {value!r}")
    return cleaned


def build_raw_filter_url(strictness: str, base_style: str = "NORMAL", ref: str = "main") -> str:
    """Build the verified raw.githubusercontent.com URL for a NeverSink PoE 2 filter."""
    strictness_norm = strictness.strip().upper()
    if strictness_norm not in VALID_STRICTNESS:
        raise ValueError(
            f"Unsupported strictness {strictness!r}. Expected one of: {', '.join(VALID_STRICTNESS)}"
        )

    style_norm = base_style.strip().upper()
    if style_norm not in VALID_STYLES:
        raise ValueError(
            f"Unsupported base_style {base_style!r}. Expected one of: {', '.join(VALID_STYLES)}"
        )

    filename = f"NeverSink's filter 2 - {strictness_norm}.filter"
    encoded_ref = quote(ref.strip() or "main", safe="")
    encoded_file = quote(filename, safe="")

    if style_norm == "NORMAL":
        return f"{RAW_BASE}/{encoded_ref}/{encoded_file}"

    folder = quote(f"(STYLE) {style_norm}", safe="")
    return f"{RAW_BASE}/{encoded_ref}/{folder}/{encoded_file}"


async def list_neversink_filters_metadata(
    refresh_cache: bool = False,
    cache_dir: Path = DEFAULT_CACHE_DIR,
) -> dict[str, Any]:
    """Fetch latest release metadata, strictness files, and style folders from NeverSinkDev."""
    cache_dir.mkdir(parents=True, exist_ok=True)
    meta_cache = cache_dir / "metadata_index.json"

    if not refresh_cache and _is_cache_fresh(meta_cache):
        cached_data = json.loads(meta_cache.read_text(encoding="utf-8"))
        cached_data["cached"] = True
        return cached_data

    async with httpx.AsyncClient(timeout=20.0, follow_redirects=True) as client:
        headers = _github_headers()
        release_resp = await client.get(f"{GITHUB_API_BASE}/releases/latest", headers=headers)
        contents_resp = await client.get(f"{GITHUB_API_BASE}/contents", headers=headers)

    if release_resp.status_code == 403 and "rate limit" in release_resp.text.lower():
        raise RuntimeError(
            "GitHub API rate limit exceeded. Set the GITHUB_TOKEN environment variable for 5,000 req/hr."
        )
    release_resp.raise_for_status()
    contents_resp.raise_for_status()

    release_json = release_resp.json()
    contents_json = contents_resp.json()

    strictness_files: list[str] = []
    style_folders: list[str] = ["NORMAL"]

    for entry in contents_json:
        name = entry.get("name", "")
        entry_type = entry.get("type", "")
        if entry_type == "file" and name.endswith(".filter"):
            strictness_files.append(name)
        elif entry_type == "dir" and name.startswith("(STYLE) "):
            style_folders.append(name.replace("(STYLE) ", "", 1))

    strictness_files.sort()
    style_folders = ["NORMAL"] + sorted(s for s in style_folders if s != "NORMAL")

    result: dict[str, Any] = {
        "repository": f"{UPSTREAM_OWNER}/{UPSTREAM_REPO}",
        "latest_tag": release_json.get("tag_name", "unknown"),
        "release_name": release_json.get("name", ""),
        "published_at": release_json.get("published_at", ""),
        "release_url": release_json.get("html_url", ""),
        "strictness_levels": list(VALID_STRICTNESS),
        "strictness_files": strictness_files,
        "style_folders": style_folders,
        "cached": False,
    }

    meta_cache.write_text(json.dumps(result, indent=2), encoding="utf-8")
    return result


async def fetch_neversink_filter_file(
    strictness: str = "4-VERY-STRICT",
    base_style: str = "NORMAL",
    ref: str = "main",
    refresh_cache: bool = False,
    cache_dir: Path = DEFAULT_CACHE_DIR,
) -> dict[str, Any]:
    """Download and cache a NeverSink PoE 2 .filter file, returning path and metadata."""
    strictness_norm = strictness.strip().upper()
    style_norm = base_style.strip().upper()
    ref_clean = ref.strip() or "main"

    url = build_raw_filter_url(strictness_norm, style_norm, ref_clean)
    target_path = (
        cache_dir
        / _sanitize_segment(ref_clean)
        / _sanitize_segment(style_norm)
        / f"{_sanitize_segment(strictness_norm)}.filter"
    )
    target_path.parent.mkdir(parents=True, exist_ok=True)

    cached = False
    if not refresh_cache and _is_cache_fresh(target_path):
        text = target_path.read_text(encoding="utf-8")
        cached = True
    else:
        async with httpx.AsyncClient(timeout=30.0, follow_redirects=True) as client:
            resp = await client.get(url, headers={"User-Agent": USER_AGENT})
            if resp.status_code == 404:
                raise FileNotFoundError(
                    f"Filter not found at {url} (check ref={ref_clean!r}, style={style_norm!r}, strictness={strictness_norm!r})"
                )
            resp.raise_for_status()
            text = resp.text
        target_path.write_text(text, encoding="utf-8")

    lines = text.splitlines()
    block_count = sum(1 for line in lines if re.match(r"^(?:Show|Hide|Minimal)\b", line))
    sha256 = hashlib.sha256(text.encode("utf-8")).hexdigest()

    return {
        "cache_path": str(target_path),
        "source_url": url,
        "strictness": strictness_norm,
        "base_style": style_norm,
        "ref": ref_clean,
        "line_count": len(lines),
        "block_count": block_count,
        "sha256": sha256,
        "cached": cached,
    }


async def fetch_remote_json(url: str) -> Any:
    """Fetch a remote JSON document over HTTPS (e.g., GitHub Pages starter-themes.json)."""
    if not url.startswith(("https://", "http://")):
        raise ValueError(f"Expected HTTP(S) URL, got {url!r}")
    async with httpx.AsyncClient(timeout=20.0, follow_redirects=True) as client:
        resp = await client.get(url, headers={"User-Agent": USER_AGENT})
        resp.raise_for_status()
        return resp.json()
