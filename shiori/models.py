"""Typed records returned by the application core."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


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
    parent_id: str | None = None
    path: str = ""
    metadata: dict[str, Any] | None = None


@dataclass(frozen=True)
class TreeNode:
    id: str
    workspace_id: str
    parent_id: str | None
    kind: str
    title: str
    sort_order: int
    created_at: str
    updated_at: str
    metadata: dict[str, Any] | None = None


@dataclass(frozen=True)
class Workspace:
    id: str
    name: str
    created_at: str
    updated_at: str
