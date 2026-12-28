# Copyright (c) 2026, Manfred Moitzi
# License: MIT License
"""Internal local coordinate mapping helpers."""
from __future__ import annotations
from typing import NamedTuple, Sequence

from ._ctypes import Vec3


class LocalMapping(NamedTuple):
    """Mapping between local unit-scale and world coordinates."""

    origin: Vec3
    local_scale: float

    def to_world(self, point: Vec3) -> Vec3:
        """Maps a local point to world coordinates."""
        return self.origin + point * self.local_scale

    def point_to_local(self, point: Vec3) -> Vec3:
        """Maps a world point to local coordinates."""
        result = point - self.origin
        if self.local_scale != 0.0:
            result = result / self.local_scale
        return result

    def vector_to_world(self, vector: Vec3) -> Vec3:
        """Maps a local vector to a world vector."""
        return vector * self.local_scale

    def vector_to_local(self, vector: Vec3) -> Vec3:
        """Maps a world vector to a local vector."""
        if self.local_scale != 0.0:
            return vector / self.local_scale
        return vector

    def scalar_to_world(self, value: float) -> float:
        """Maps a local scalar length to a world scalar length."""
        return value * self.local_scale

    def scalar_to_local(self, value: float) -> float:
        """Maps a world scalar length to a local scalar length."""
        if self.local_scale != 0.0:
            return value / self.local_scale
        return value


def max_abs_coordinate(points: Sequence[Vec3]) -> float:
    """Returns the maximum absolute coordinate of `points`."""
    scale = 0.0
    for point in points:
        scale = max(scale, abs(point.x), abs(point.y), abs(point.z))
    return scale


def localize_points(points: Sequence[Vec3]) -> tuple[list[Vec3], LocalMapping]:
    """Returns unit-scale local points and the mapping to world coordinates."""
    if not points:
        return [], LocalMapping(Vec3(), 0.0)
    origin = points[0]
    local = [point - origin for point in points]
    scale = max_abs_coordinate(local)
    if scale == 0.0:
        return [Vec3() for _ in points], LocalMapping(origin, 0.0)
    return [point / scale for point in local], LocalMapping(origin, scale)
