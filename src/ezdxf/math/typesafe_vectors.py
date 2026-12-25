# Copyright (c) 2026, Manfred Moitzi
# License: MIT License
"""Type-safe conversion helpers for 2D and 3D points.

The functions convert point compatible objects to finite vector types, finite
vector lists and finite vertex arrays. They reject invalid types, non-finite
coordinates and NumPy arrays with an invalid shape or dtype. Use the list
helpers to validate arbitrary point iterables for algorithms that operate on
:class:`Vec2` or :class:`Vec3` objects. Use the array helpers only for
consumers that require a NumPy array.
"""
from __future__ import annotations
from typing import Iterable

import numpy as np
import numpy.typing as npt

from ._ctypes import Vec2, Vec3, UVec

__all__ = [
    "as_vec2",
    "as_vec3",
    "as_non_null_vec3",
    "as_vec2_list",
    "as_vec3_list",
    "as_vec2_array",
    "as_vec3_array",
]


def as_vec2(point: UVec, name: str = "point") -> Vec2:
    """Return a finite :class:`Vec2` from a :class:`Vec2` compatible object.

    Args:
        point: 2D point compatible object
        name: argument name for error messages

    Returns:
        finite :class:`Vec2` object

    Raises:
        TypeError: if `point` is not a point compatible object
        ValueError: if `point` has non-finite coordinates or cannot be
            represented as a finite float

    """
    try:
        result = Vec2(point)
    except OverflowError:
        raise ValueError(f"{name} must have finite coordinates") from None
    if not result.is_finite:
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
        ValueError: if `point` has non-finite coordinates or cannot be
            represented as a finite float

    """
    try:
        result = Vec3(point)
    except OverflowError:
        raise ValueError(f"{name} must have finite coordinates") from None
    if not result.is_finite:
        raise ValueError(f"{name} must have finite coordinates")
    return result


def as_non_null_vec3(point: UVec, name: str = "point") -> Vec3:
    """Return a finite, non-null :class:`Vec3` from a :class:`Vec3` compatible
    object.

    Args:
        point: 3D point or direction compatible object
        name: argument name for error messages

    Returns:
        finite, non-null :class:`Vec3` object

    Raises:
        TypeError: if `point` is not a point compatible object
        ValueError: if `point` has non-finite coordinates or is a null vector

    """
    result = as_vec3(point, name)
    if result.magnitude == 0.0:
        raise ValueError(f"{name} must not be a null vector")
    return result


def as_vec2_list(vertices: Iterable[UVec], name: str = "vertices") -> list[Vec2]:
    """Return finite xy vertices as a list of :class:`Vec2` objects.

    A NumPy array input must have a floating or integer dtype and shape (n, m)
    with at least two columns. The function ignores columns after the second
    column. Other iterables are converted item by item to :class:`Vec2`
    objects and the z-axis is ignored. This helper validates point iterables
    without constructing an intermediate NumPy array.

    Args:
        vertices: iterable of vertices as :class:`Vec2` or :class:`Vec3`
            compatible objects, or a 2D NumPy array
        name: argument name for error messages

    Returns:
        list of finite :class:`Vec2` objects

    Raises:
        TypeError: if an item is not a point compatible object, or a NumPy
            array does not contain real numbers
        ValueError: if coordinates are non-finite or cannot be represented as
            a finite float, or a NumPy array is not a 2D array with at least
            2 columns

    """
    if isinstance(vertices, np.ndarray):
        array = as_vec2_array(vertices, name)
        return [Vec2(float(x), float(y)) for x, y in array]
    return [as_vec2(vertex, name) for vertex in vertices]


def as_vec3_list(vertices: Iterable[UVec], name: str = "vertices") -> list[Vec3]:
    """Return finite xyz vertices as a list of :class:`Vec3` objects.

    A NumPy array input must have a floating or integer dtype and shape (n, m)
    with at least two columns. Two-column arrays are padded with a zero z-axis.
    The function ignores columns after the third column. Other iterables are
    converted item by item to :class:`Vec3` objects. This helper validates
    point iterables without constructing an intermediate NumPy array.

    Args:
        vertices: iterable of vertices as :class:`Vec2` or :class:`Vec3`
            compatible objects, or a 2D NumPy array
        name: argument name for error messages

    Returns:
        list of finite :class:`Vec3` objects

    Raises:
        TypeError: if an item is not a point compatible object, or a NumPy
            array does not contain real numbers
        ValueError: if coordinates are non-finite or cannot be represented as
            a finite float, or a NumPy array is not a 2D array with at least
            2 columns

    """
    if isinstance(vertices, np.ndarray):
        array = as_vec3_array(vertices, name)
        return [Vec3(float(x), float(y), float(z)) for x, y, z in array]
    return [as_vec3(vertex, name) for vertex in vertices]


def as_vec2_array(
    vertices: Iterable[UVec], name: str = "vertices"
) -> npt.NDArray[np.float64]:
    """Return finite xy vertices as a ``float64`` array with shape (n, 2).

    A NumPy array input must have a floating or integer dtype and shape (n, m)
    with at least two columns. The function ignores columns after the second
    column. Other iterables are converted item by item to :class:`Vec2`
    objects and the z-axis is ignored. Use this helper only for consumers that
    require a NumPy array.

    Args:
        vertices: iterable of vertices as :class:`Vec2` or :class:`Vec3`
            compatible objects, or a 2D NumPy array
        name: argument name for error messages

    Returns:
        finite ``float64`` array with shape (n, 2)

    Raises:
        TypeError: if an item is not a point compatible object, or a NumPy
            array does not contain real numbers
        ValueError: if coordinates are non-finite or cannot be represented as
            a finite float, or a NumPy array is not a 2D array with at least
            2 columns

    """
    array: npt.NDArray[np.float64]
    if isinstance(vertices, np.ndarray):
        if not (
            np.issubdtype(vertices.dtype, np.floating)
            or np.issubdtype(vertices.dtype, np.integer)
        ):
            raise TypeError(f"{name} must contain real numbers")
        array = np.asarray(vertices, dtype=np.float64)
        if array.ndim != 2:
            raise ValueError(f"{name} must be a 2D array")
        if array.shape[1] < 2:
            raise ValueError(f"{name} must have at least 2 columns")
        array = array[:, :2]
    else:
        rows: list[tuple[float, float]] = []
        for vertex in vertices:
            point = as_vec2(vertex, name)
            rows.append((point.x, point.y))
        if rows:
            array = np.array(rows, dtype=np.float64)
        else:
            array = np.empty((0, 2), dtype=np.float64)
    if not np.isfinite(array).all():
        raise ValueError(f"{name} must have finite coordinates")
    return array


def as_vec3_array(
    vertices: Iterable[UVec], name: str = "vertices"
) -> npt.NDArray[np.float64]:
    """Return finite xyz vertices as a ``float64`` array with shape (n, 3).

    A NumPy array input must have a floating or integer dtype and shape (n, m)
    with at least two columns. Two-column arrays are padded with a zero z-axis.
    The function ignores columns after the third column. Other iterables are
    converted item by item to :class:`Vec3` objects. Use this helper only for
    consumers that require a NumPy array.

    Args:
        vertices: iterable of vertices as :class:`Vec2` or :class:`Vec3`
            compatible objects, or a 2D NumPy array
        name: argument name for error messages

    Returns:
        finite ``float64`` array with shape (n, 3)

    Raises:
        TypeError: if an item is not a point compatible object, or a NumPy
            array does not contain real numbers
        ValueError: if coordinates are non-finite or cannot be represented as
            a finite float, or a NumPy array is not a 2D array with at least
            2 columns

    """
    if isinstance(vertices, np.ndarray):
        if not (
            np.issubdtype(vertices.dtype, np.floating)
            or np.issubdtype(vertices.dtype, np.integer)
        ):
            raise TypeError(f"{name} must contain real numbers")
        array = np.asarray(vertices, dtype=np.float64)
        if array.ndim != 2:
            raise ValueError(f"{name} must be a 2D array")
        columns = array.shape[1]
        if columns < 2:
            raise ValueError(f"{name} must have at least 2 columns")
        if columns == 2:
            array = np.column_stack((array, np.zeros(len(array), dtype=np.float64)))
        elif columns > 3:
            array = array[:, :3]
        if not np.isfinite(array).all():
            raise ValueError(f"{name} must have finite coordinates")
        return array
    rows: list[tuple[float, float, float]] = []
    for vertex in vertices:
        point = as_vec3(vertex, name)
        rows.append((point.x, point.y, point.z))
    if rows:
        return np.array(rows, dtype=np.float64)
    return np.empty((0, 3), dtype=np.float64)
