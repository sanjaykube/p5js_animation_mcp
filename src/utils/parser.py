"""
Utilities to parse raw LLM output into structured (code, metadata) pairs.
"""

from __future__ import annotations

import json
import re
from typing import Optional


def parse_generated_response(raw: str) -> tuple[str, dict]:
    """
    Extract (html_code, metadata_dict) from an LLM response that follows
    the <!-- META_START --> ... <!-- META_END --> convention.
    Falls back gracefully if metadata block is missing.
    """
    # ── split on meta block ──────────────────────────────────
    meta_pattern = re.compile(
        r"<!--\s*META_START\s*-->\s*(\{.*?\})\s*<!--\s*META_END\s*-->",
        re.DOTALL | re.IGNORECASE,
    )
    meta: dict = {}
    match = meta_pattern.search(raw)
    if match:
        try:
            meta = json.loads(match.group(1))
        except json.JSONDecodeError:
            pass
        # remove the meta block from the HTML
        code = meta_pattern.sub("", raw).strip()
    else:
        code = raw.strip()

    # ── strip stray markdown fences ──────────────────────────
    code = _strip_code_fences(code)

    # ── ensure starts with doctype ───────────────────────────
    if not code.lower().startswith("<!doctype"):
        # try to find the doctype inside the response
        doctype_idx = code.lower().find("<!doctype")
        if doctype_idx != -1:
            code = code[doctype_idx:]

    return code, meta


def _strip_code_fences(text: str) -> str:
    """Remove ```html ... ``` or ``` ... ``` wrappers."""
    text = re.sub(r"^```(?:html)?\s*\n?", "", text.strip(), flags=re.IGNORECASE)
    text = re.sub(r"\n?```$", "", text.strip())
    return text.strip()


def extract_title_from_html(html: str) -> Optional[str]:
    """Grab <title> tag content as a fallback title."""
    m = re.search(r"<title[^>]*>(.*?)</title>", html, re.IGNORECASE | re.DOTALL)
    return m.group(1).strip() if m else None


def validate_p5_code(code: str) -> list[str]:
    """
    Basic static checks on generated p5.js code.
    Returns a list of warning strings (empty = all good).
    """
    warnings: list[str] = []
    code_lower = code.lower()

    if "p5.js" not in code_lower and "p5.min.js" not in code_lower:
        warnings.append("p5.js CDN script tag not found.")
    if "function setup" not in code_lower and "setup()" not in code_lower:
        warnings.append("setup() function not found.")
    if "function draw" not in code_lower and "draw()" not in code_lower:
        warnings.append("draw() function not found.")
    if "<script" not in code_lower:
        warnings.append("No <script> tag found.")

    return warnings
