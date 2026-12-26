# Copyright (c) 2010-2026 Manfred Moitzi
# License: MIT License
from __future__ import annotations
import math
from typing import Iterable, NamedTuple

from ezdxf.math import Bezier4P, UVec, Vec3
from .typesafe_vectors import as_vec3_list

# These are low-level interpolation tools for B-splines, which can not be
# integrated into other curve related modules!
__all__ = ["cubic_bezier_interpolation", "tangents_cubic_bezier_interpolation"]


class _Mapping(NamedTuple):
    origin: Vec3
    local_scale: float
    world_scale: float

    def to_world(self, point: Vec3) -> Vec3:
        result = self.origin + point * self.local_scale
        if self.world_scale != 1.0:
            result = result * self.world_scale
        if not result.is_finite:
            raise ValueError("interpolation produces non-finite control points")
        return result

    def tangent_to_world(self, tangent: Vec3) -> Vec3:
        result = tangent * self.local_scale
        if self.world_scale != 1.0:
            result = result * self.world_scale
        if not result.is_finite:
            raise ValueError("interpolation produces non-finite tangents")
        return result


class _LocalControlPoints(NamedTuple):
    points: list[Vec3]
    control_points_1: list[Vec3]
    control_points_2: list[Vec3]
    mapping: _Mapping


def cubic_bezier_interpolation(
    points: Iterable[UVec],
) -> Iterable[Bezier4P[Vec3]]:
    """Yields an interpolation curve for the given data `points` as cubic
    Bézier curves.

    The function yields ``n - 1`` cubic Bézier curves for ``n`` data points.
    Curve ``i`` goes from point ``i`` to point ``i + 1``. The curves use the
    original input points as start and end points. Valid input with fewer than
    3 points yields no curves.

    The function validates `points` when iteration starts, before it yields
    the first curve.

    Args:
        points: data points as :class:`Vec2` or :class:`Vec3` compatible
            objects, or a 2D NumPy array with at least 2 columns

    Yields:
        cubic Bézier curves as :class:`Bezier4P` objects

    Raises:
        TypeError: if an item is not a point compatible object, or a NumPy
            array does not contain real numbers
        ValueError: if coordinates are non-finite, a NumPy array has an
            invalid shape, or interpolation produces non-finite values

    """
    # Source: https://towardsdatascience.com/b%C3%A9zier-interpolation-8033e9a262c2
    pnts = as_vec3_list(points, "points")
    if len(pnts) < 3:
        return

    data = _local_control_points(pnts)
    control_points_1 = [data.mapping.to_world(cp) for cp in data.control_points_1]
    control_points_2 = [data.mapping.to_world(cp) for cp in data.control_points_2]

    for defpoints in zip(pnts, control_points_1, control_points_2, pnts[1:]):
        yield Bezier4P(defpoints)


def tangents_cubic_bezier_interpolation(
    fit_points: Iterable[UVec], normalize: bool = True
) -> list[Vec3]:
    """Returns tangents for the cubic Bézier interpolation of `fit_points`.

    The function returns one tangent for each fit point. Zero tangents are
    preserved if `normalize` is ``False``. A zero tangent raises a
    :class:`ValueError` if `normalize` is ``True``.

    Args:
        fit_points: fit points as :class:`Vec2` or :class:`Vec3` compatible
            objects, or a 2D NumPy array with at least 2 columns
        normalize: normalize tangents to unit vectors if ``True``

    Returns:
        list of tangent vectors as :class:`Vec3` objects

    Raises:
        TypeError: if an item is not a point compatible object, or a NumPy
            array does not contain real numbers
        ValueError: if coordinates are non-finite, a NumPy array has an
            invalid shape, fewer than 3 points are provided, interpolation
            produces non-finite values, or a zero tangent is normalized

    """
    pnts = as_vec3_list(fit_points, "fit_points")
    if len(pnts) < 3:
        raise ValueError("At least 3 points required")

    data = _local_control_points(pnts)
    local_tangents = _local_tangents(data)
    tangents: list[Vec3] = []
    if normalize:
        for tangent in local_tangents:
            if tangent == Vec3():
                raise ValueError("zero tangent vector cannot be normalized")
            result = tangent.normalize()
            if not result.is_finite:
                raise ValueError("interpolation produces non-finite tangents")
            tangents.append(result)
    else:
        tangents = [data.mapping.tangent_to_world(t) for t in local_tangents]
    return tangents


def _local_tangents(data: _LocalControlPoints) -> list[Vec3]:
    tangents = [
        control_point - point
        for control_point, point in zip(data.control_points_1, data.points)
    ]
    tangents.append(data.points[-1] - data.control_points_2[-1])
    for tangent in tangents:
        if not tangent.is_finite:
            raise ValueError("interpolation produces non-finite values")
    return tangents


def _local_control_points(points: list[Vec3]) -> _LocalControlPoints:
    local_points, mapping = _localize_points(points)
    num = len(points) - 1
    if mapping.local_scale == 0.0:
        control_points_1 = [Vec3() for _ in range(num)]
        control_points_2 = [Vec3() for _ in range(num)]
        return _LocalControlPoints(
            local_points, control_points_1, control_points_2, mapping
        )

    # Setup tri-diagonal matrix (a, b, c).
    b = [4.0] * num
    a = [1.0] * num
    c = [1.0] * num
    b[0] = 2.0
    b[num - 1] = 7.0
    a[num - 1] = 2.0

    # Setup right-hand side quantities in local coordinates:
    rhs = [local_points[0] + 2.0 * local_points[1]]
    rhs.extend(
        (2.0 * local_points[i] + local_points[i + 1]) * 2.0 for i in range(1, num - 1)
    )
    rhs.append(8.0 * local_points[num - 1] + local_points[num])

    control_points_1 = _solve_tridiagonal(a, b, c, rhs)
    control_points_2 = [
        local_points[i + 1] * 2.0 - control_points_1[i + 1] for i in range(num - 1)
    ]
    control_points_2.append((control_points_1[num - 1] + local_points[num]) / 2.0)
    for point in control_points_2:
        if not point.is_finite:
            raise ValueError("interpolation produces non-finite values")
    return _LocalControlPoints(
        local_points, control_points_1, control_points_2, mapping
    )


def _localize_points(points: list[Vec3]) -> tuple[list[Vec3], _Mapping]:
    origin = points[0]
    local = [point - origin for point in points]
    if all(point.is_finite for point in local):
        scale = _max_abs_coordinate(local)
        if scale == 0.0:
            local_points = [Vec3() for _ in points]
            return local_points, _Mapping(origin, 0.0, 1.0)
        return [point / scale for point in local], _Mapping(origin, scale, 1.0)

    # The subtraction itself overflowed. Pre-scale absolute coordinates before
    # subtracting the scaled origin, like offset2d._localize_vertices().
    abs_scale = _max_abs_coordinate(points)
    scaled_origin = origin / abs_scale
    local = [point / abs_scale - scaled_origin for point in points]
    scale = _max_abs_coordinate(local)
    if scale == 0.0:
        local_points = [Vec3() for _ in points]
        return local_points, _Mapping(scaled_origin, 0.0, abs_scale)
    return [point / scale for point in local], _Mapping(scaled_origin, scale, abs_scale)


def _max_abs_coordinate(points: list[Vec3]) -> float:
    # The maximum component is a safe scale factor that cannot overflow.
    scale = 0.0
    for point in points:
        scale = max(scale, abs(point.x), abs(point.y), abs(point.z))
    return scale


def _solve_tridiagonal(
    a: list[float], b: list[float], c: list[float], rhs: list[Vec3]
) -> list[Vec3]:
    n = len(b)
    u = [Vec3() for _ in range(n)]
    gamma = [0.0] * n
    bet = b[0]
    if bet == 0.0:
        raise ZeroDivisionError("singular matrix")
    value = rhs[0] / bet
    if not value.is_finite:
        raise ValueError("interpolation produces non-finite values")
    u[0] = value
    for j in range(1, n):
        gamma_j = c[j - 1] / bet
        if not math.isfinite(gamma_j):
            raise ValueError("interpolation produces non-finite values")
        gamma[j] = gamma_j
        bet = b[j] - a[j] * gamma_j
        if not math.isfinite(bet):
            raise ValueError("interpolation produces non-finite values")
        if bet == 0.0:
            raise ZeroDivisionError("singular matrix")
        value = (rhs[j] - u[j - 1] * a[j]) / bet
        if not value.is_finite:
            raise ValueError("interpolation produces non-finite values")
        u[j] = value
    for j in range(n - 2, -1, -1):
        value = u[j] - u[j + 1] * gamma[j + 1]
        if not value.is_finite:
            raise ValueError("interpolation produces non-finite values")
        u[j] = value
    return u
