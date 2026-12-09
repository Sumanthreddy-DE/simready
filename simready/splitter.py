"""Multi-body splitting helpers."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from simready.occ_compat import TopAbs_SOLID, TopExp_Explorer


@dataclass
class SplitResult:
    body_count: int
    bodies: list[Any]


def split_bodies(shape: Any) -> SplitResult:
    if TopExp_Explorer is None or TopAbs_SOLID is None:
        return SplitResult(body_count=1, bodies=[shape])

    explorer = TopExp_Explorer(shape, TopAbs_SOLID)
    bodies: list[Any] = []
    while explorer.More():
        bodies.append(explorer.Current())
        explorer.Next()

    if not bodies:
        return SplitResult(body_count=1, bodies=[shape])

    return SplitResult(body_count=len(bodies), bodies=bodies)
