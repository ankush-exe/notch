"""Validation and Unicode normalization for organization labels."""

from __future__ import annotations

import unicodedata


def clean_name(name: str, kind: str) -> str:
    name = unicodedata.normalize("NFC", name.strip())
    if not name or len(name) > 64:
        raise ValueError(f"{kind} name must contain 1 to 64 characters.")
    return name


def name_key(name: str) -> str:
    return unicodedata.normalize("NFC", unicodedata.normalize("NFC", name).casefold())
