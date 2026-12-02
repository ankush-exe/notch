"""Typed records returned by the application core."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Note:
    id: str
    title: str
    content: str
    created_at: str
    updated_at: str
    pinned_at: str | None = None
    collection: str | None = None
    tags: tuple[str, ...] = ()
