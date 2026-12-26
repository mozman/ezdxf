# Copyright (c) 2026, Manfred Moitzi
# License: MIT License
"""Internal local coordinate mapping helpers."""
from __future__ import annotations
from typing import NamedTuple, Sequence
import math

from ._ctypes import Vec3


class LocalMapping(NamedTuple):
    """Mapping between local unit-scale and world coordinates."""

    origin: Vec3
    local_scale: float
    world_scale: float

    def to_world(
        self, point: Vec3, error_message: str = "mapped point is not finite"
    ) -> Vec3:
        """Maps a local point to world coordinates."""
        result = self.origin + point * self.local_scale
        if self.world_scale != 1.0:
            result = result * self.world_scale
        if not result.is_finite:
            raise ValueError(error_message)
        return result

    def point_to_local(
        self, point: Vec3, error_message: str = "mapped point is not finite"
    ) -> Vec3:
        """Maps a world point to local coordinates."""
        result = point
        if self.world_scale != 1.0:
            result = result / self.world_scale
        result = result - self.origin
        if self.local_scale != 0.0:
            result = result / self.local_scale
        if not result.is_finite:
            raise ValueError(error_message)
        return result

    def vector_to_world(
        self, vector: Vec3, error_message: str = "mapped vector is not finite"
    ) -> Vec3:
        """Maps a local vector to a world vector."""
        result = vector * self.local_scale
        if self.world_scale != 1.0:
            result = result * self.world_scale
        if not result.is_finite:
            raise ValueError(error_message)
        return result

    def vector_to_local(
        self, vector: Vec3, error_message: str = "mapped vector is not finite"
    ) -> Vec3:
        """Maps a world vector to a local vector."""
        result = vector
        if self.world_scale != 1.0:
            result = result / self.world_scale
        if self.local_scale != 0.0:
            result = result / self.local_scale
        if not result.is_finite:
            raise ValueError(error_message)
        return result

    def scalar_to_world(
        self, value: float, error_message: str = "mapped value is not finite"
    ) -> float:
        """Maps a local scalar length to a world scalar length."""
        result = value * self.local_scale
        if self.world_scale != 1.0:
            result = result * self.world_scale
        if not math.isfinite(result):
            raise ValueError(error_message)
        return result

    def scalar_to_local(
        self, value: float, error_message: str = "mapped value is not finite"
    ) -> float:
        """Maps a world scalar length to a local scalar length."""
        result = value
        if self.world_scale != 1.0:
            result = result / self.world_scale
        if self.local_scale != 0.0:
            result = result / self.local_scale
        if not math.isfinite(result):
            raise ValueError(error_message)
        return result


def max_abs_coordinate(points: Sequence[Vec3]) -> float:
    """Returns the maximum absolute coordinate of `points`."""
    scale = 0.0
    for point in points:
        scale = max(scale, abs(point.x), abs(point.y), abs(point.z))
    return scale


def localize_points(points: Sequence[Vec3]) -> tuple[list[Vec3], LocalMapping]:
    """Returns unit-scale local points and the mapping to world coordinates."""
    if not points:
        return [], LocalMapping(Vec3(), 0.0, 1.0)
    origin = points[0]
    local = [point - origin for point in points]
    if all(point.is_finite for point in local):
        scale = max_abs_coordinate(local)
        if scale == 0.0:
            return [Vec3() for _ in points], LocalMapping(origin, 0.0, 1.0)
        return [point / scale for point in local], LocalMapping(origin, scale, 1.0)

    # The subtraction itself overflowed. Pre-scale absolute coordinates before
    # subtracting the scaled origin.
    abs_scale = max_abs_coordinate(points)
    if abs_scale == 0.0:
        return [Vec3() for _ in points], LocalMapping(origin, 0.0, 1.0)
    scaled_origin = origin / abs_scale
    local = [point / abs_scale - scaled_origin for point in points]
    scale = max_abs_coordinate(local)
    if scale == 0.0:
        return [Vec3() for _ in points], LocalMapping(scaled_origin, 0.0, abs_scale)
    return [point / scale for point in local], LocalMapping(
        scaled_origin, scale, abs_scale
    )
