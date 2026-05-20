"""Content fingerprinting for deduplication."""

from __future__ import annotations

import hashlib


def make_fingerprint(*values: str) -> str:
    """Generate a SHA256 fingerprint from one or more field values."""
    joined = "|".join(v.strip() if v else "" for v in values)
    return hashlib.sha256(joined.encode("utf-8")).hexdigest()
