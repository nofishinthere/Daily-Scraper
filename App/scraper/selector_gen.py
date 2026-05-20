"""CSS selector generation and scoring for stable element targeting."""

from __future__ import annotations

import re

# Anti-patterns for auto-generated IDs (e.g., React/Vue/Ember hashes)
AUTO_GEN_RE = re.compile(r"(\d{6,}|r\d+|[a-f0-9]{8,})", re.I)
SEMANTIC_TAGS = {
    "h1", "h2", "h3", "h4", "h5", "h6", "article", "time", "nav",
    "main", "header", "footer", "section", "aside", "figure", "figcaption",
    "address", "blockquote", "caption", "summary", "details",
}


def is_stable_id(id_value: str) -> bool:
    """Check if an HTML id looks human-written (stable) vs auto-generated."""
    if len(id_value) > 30:
        return False
    if AUTO_GEN_RE.search(id_value):
        return False
    return True


def score_selector(selector: str, match_count: int, tag: str) -> int:
    """Score a CSS selector by uniqueness, stability, and brevity.

    Higher score = better selector for long-term scraping.
    """
    score = 0

    # Uniqueness (most important)
    if match_count == 1:
        score += 40
    elif match_count <= 5:
        score += 20
    else:
        return 0  # too many matches, useless

    # Stability bonuses
    if "[data-" in selector:
        score += 30
    if "[aria-" in selector:
        score += 20
    if "[itemprop" in selector:
        score += 20

    # Semantic tag bonus
    if tag.lower() in SEMANTIC_TAGS:
        score += 15

    # Brevity bonus
    depth = selector.count(">")
    if depth <= 2:
        score += 10
    elif depth > 4:
        score -= 10

    # Positional penalties
    if ":nth-child" in selector:
        score -= 25
    if ":nth-of-type" in selector:
        score -= 15

    # ID quality penalty
    if "#" in selector:
        id_part = selector.split("#")[-1].split(".")[0].split("[")[0].split(":")[0].strip()
        if not is_stable_id(id_part):
            score -= 10

    return score


def build_candidates(element_info: dict) -> list[dict]:
    """Build scored selector candidates from element metadata.

    Args:
        element_info: Dict with keys: tag, id, className, attrs (list of {name,value})

    Returns:
        List of {selector, score, count} sorted by score descending.
    """
    # This is the Python-side version used by the engine.
    # The JS version in inject.js does the same thing inside the browser.
    candidates = []
    tag = element_info.get("tag", "div")
    classes = (element_info.get("className") or "").strip().split()
    attrs = element_info.get("attrs") or []

    # Strategy: data-* attributes
    for attr in attrs:
        name = attr.get("name", "")
        value = attr.get("value", "")
        if name.startswith("data-") and len(name) > 5 and value:
            candidates.append(f'[{name}="{value}"]')

    # Strategy: stable id
    el_id = element_info.get("id", "")
    if el_id and is_stable_id(el_id):
        candidates.append(f"#{el_id}")

    # Strategy: class-based
    if classes:
        stable_classes = [c for c in classes if re.match(r"^[a-z]", c, re.I)]
        if stable_classes:
            candidates.append(f"{tag}.{stable_classes[0]}")
        if len(stable_classes) >= 2:
            candidates.append(f"{tag}.{stable_classes[0]}.{stable_classes[1]}")

    # Strategy: itemscope/itemprop
    for attr in attrs:
        if attr.get("name") == "itemprop":
            candidates.append(f'[itemprop="{attr["value"]}"]')

    # Score and rank
    scored = []
    for sel in candidates:
        scored.append({"selector": sel, "score": score_selector(sel, 1, tag), "count": 1})

    scored.sort(key=lambda x: x["score"], reverse=True)
    return scored
