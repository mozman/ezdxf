# Copyright (c) 2026, Manfred Moitzi
# License: MIT License
"""Type-safe conversion helpers for 2D and 3D points.

The functions convert point compatible objects to finite vector types and
finite vertex arrays. They reject invalid types, non-finite coordinates and
NumPy arrays with an invalid shape or dtype.
"""
from __future__ import annotations
from typing import Iterable

import math
import numpy as np
import numpy.typing as npt

from ._ctypes import Vec2, Vec3, UVec

__all__ = ["as_vec2", "as_vec3", "as_vertex_array"]


def as_vec2(point: UVec, name: str = "point") -> Vec2:
    """Return a finite :class:`Vec2` from a :class:`Vec2` compatible object.

    Args:
        point: 2D point compatible object
        name: argument name for error messages

    Returns:
        finite :class:`Vec2` object

    Raises:
        TypeError: if `point` is not a point compatible object
        ValueError: if `point` has non-finite coordinates

    """
    result = Vec2(point)
    if not (math.isfinite(result.x) and math.isfinite(result.y)):
        raise ValueError(f"{name} must have finite coordinates")
    return result


def as_vec3(point: UVec, name: str = "point") -> Vec3:
    """Return a finite :class:`Vec3` from a :class:`Vec3` compatible object.

    Args:
        point: 3D point compatible object
        name: argument name for error messages

    Returns:
        finite :class:`Vec3` object

    Raises:
        TypeError: if `point` is not a point compatible object
        ValueError: if `point` has non-finite coordinates

    """
    result = Vec3(point)
    if not (
        math.isfinite(result.x) and math.isfinite(result.y) and math.isfinite(result.z)
    ):
        raise ValueError(f"{name} must have finite coordinates")
    return result


def as_vertex_array(vertices: Iterable[UVec]) -> npt.NDArray[np.float64]:
    """Return finite xy vertices as a ``float64`` array with shape (n, 2).

    A NumPy array input must have a floating or integer dtype and shape (n, m)
    with at least two columns. The function ignores columns after the second
    column. Other iterables are converted item by item to :class:`Vec2`
    objects and the z-axis is ignored.

    Args:
        vertices: iterable of vertices as :class:`Vec2` or :class:`Vec3`
            compatible objects, or a 2D NumPy array

    Returns:
        finite ``float64`` array with shape (n, 2)

    Raises:
        TypeError: if an item is not a point compatible object, or a NumPy
            array does not contain real numbers
        ValueError: if coordinates are non-finite, or a NumPy array is not a
            2D array with at least 2 columns

    """
    array: npt.NDArray[np.float64]
    if isinstance(vertices, np.ndarray):
        if not (
            np.issubdtype(vertices.dtype, np.floating)
            or np.issubdtype(vertices.dtype, np.integer)
        ):
            raise TypeError("vertices must contain real numbers")
        array = np.asarray(vertices, dtype=np.float64)
        if array.ndim != 2:
            raise ValueError("vertices must be a 2D array")
        if array.shape[1] < 2:
            raise ValueError("vertices must have at least 2 columns")
        array = array[:, :2]
    else:
        rows: list[tuple[float, float]] = []
        for vertex in vertices:
            point = Vec2(vertex)
            rows.append((point.x, point.y))
        if rows:
            array = np.array(rows, dtype=np.float64)
        else:
            array = np.empty((0, 2), dtype=np.float64)
    if not np.isfinite(array).all():
        raise ValueError("vertices must have finite coordinates")
    return array
