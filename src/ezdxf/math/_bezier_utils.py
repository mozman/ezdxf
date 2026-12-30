# Copyright (c) 2026, Manfred Moitzi
# License: MIT License
# IMPORTANT: This pure Python implementation must not import Cython objects
# from ezdxf.acc. Keep it independent of the optional acceleration modules.
"""Internal helpers for the pure Python Bézier curve classes."""
from __future__ import annotations
import math
import operator
from typing import Any

from ._vector import ABS_TOL, REL_TOL, Vec2, Vec3

_VECTOR_TYPES = (Vec2, Vec3)
RECURSION_LIMIT = 1000
MAX_SEGMENTS = 1_000_000
# Relative tolerance for treating a quadratic segment as collinear.
_COLLINEAR_TOL = 16.0 * 2.220446049250313e-16
_COLLINEAR_TOL_SQR = _COLLINEAR_TOL * _COLLINEAR_TOL


def as_float(value: Any) -> float:
    """Converts `value` to a float like the Cython double conversion.

    Rejects strings and buffer objects which Python's ``float()`` function
    parses.
    """
    if type(value) is float:
        return value
    if isinstance(value, float):
        return float.__float__(value)
    value_type = type(value)
    if not (hasattr(value_type, "__float__") or hasattr(value_type, "__index__")):
        raise TypeError(f"must be real number, not {value_type.__name__}")
    return float(value)


def as_vec3(point: Any, vector_class: type = Vec3) -> Vec3:
    """Returns `point` as :class:`Vec3` object."""
    if not isinstance(point, _VECTOR_TYPES):
        raise TypeError(f"invalid point type: {type(point).__name__}")
    vec: Any = point
    if isinstance(point, Vec3):
        return vector_class(vec.x, vec.y, vec.z)
    return vector_class(vec.x, vec.y, 0.0)


def normalize_points(points) -> tuple[Vec3, ...]:
    """Returns `points` as tuple of :class:`Vec3` objects."""
    return tuple(as_vec3(point) for point in points)


def as_segment_count(segments) -> int:
    """Returns a validated segment count in the range [1, MAX_SEGMENTS]."""
    count = operator.index(segments)
    if count < 1:
        raise ValueError("segments must be >= 1")
    if count > MAX_SEGMENTS:
        raise ValueError(f"segments must be <= {MAX_SEGMENTS}")
    return count


def validate_distance(distance) -> float:
    """Returns `distance` as float and validates a positive finite number."""
    value = as_float(distance)
    if not math.isfinite(value) or value <= 0.0:
        raise ValueError("distance must be a positive finite number")
    return value


def approximate_curve(curve, segments) -> list[Vec3]:
    """Returns `segments` + 1 points of the curve."""
    count = as_segment_count(segments)
    cp = curve.control_points
    delta_t = 1.0 / count
    points: list[Vec3] = [cp[0]]
    for index in range(1, count):
        points.append(curve._get_curve_point(delta_t * index))
    points.append(cp[-1])
    return points


def curve_length(curve, segments) -> float:
    """Returns the estimated curve length."""
    count = as_segment_count(segments)
    prev_point = curve._get_curve_point_local(0.0)
    length = 0.0
    if count > 1:
        delta_t = 1.0 / count
        for index in range(1, count):
            point = curve._get_curve_point_local(delta_t * index)
            length += prev_point.distance(point)
            prev_point = point
    length += prev_point.distance(curve._get_curve_point_local(1.0))
    return length


def _is_monotone_collinear(
    start: Vec3, mid: Vec3, end: Vec3, distance: float
) -> bool:
    """Returns ``True`` if a quadratic segment is straight and monotone."""
    chord = end - start
    chord_sqr = chord.magnitude_square
    if chord_sqr == 0.0:
        return False
    # The virtual control point of the quadratic segment at midpoint `mid`:
    control = mid * 2.0 - (start + end) * 0.5
    offset = control - start
    cross = chord.cross(offset)
    if cross.magnitude_square > _COLLINEAR_TOL_SQR * chord_sqr * offset.magnitude_square:
        return False
    mid_offset = mid - start
    mid_cross = chord.cross(mid_offset)
    if mid_cross.magnitude_square >= distance * distance * chord_sqr:
        return False
    projection = offset.dot(chord)
    return 0.0 <= projection <= chord_sqr


def flatten_curve(curve, distance, segments) -> list[Vec3]:
    """Returns a flattened polyline approximation of the curve."""
    distance = validate_distance(distance)
    count = as_segment_count(segments)
    dt = 1.0 / count
    cp = curve.control_points
    allow_collinear = len(cp) == 3
    offset: Vec3 = cp[0]
    curve_end_point: Vec3 = cp[-1]
    points: list[Vec3] = [offset]
    local_end_point = curve._get_curve_point_local(1.0)
    local_start_point = curve._get_curve_point_local(0.0)
    t0 = 0.0
    while t0 < 1.0:
        t1 = t0 + dt
        if t1 <= t0:
            t1 = 1.0
        if math.isclose(t1, 1.0, rel_tol=REL_TOL, abs_tol=ABS_TOL):
            end_point = local_end_point
            t1 = 1.0
        else:
            end_point = curve._get_curve_point_local(t1)
        stack: list[tuple[float, float, Vec3, Vec3, int]] = [
            (t0, t1, local_start_point, end_point, 0)
        ]
        while stack:
            start_t, end_t, s_point, e_point, depth = stack.pop()
            if depth >= RECURSION_LIMIT:
                raise RecursionError(
                    f"{type(curve).__name__} flattening error, "
                    "check for very large coordinates"
                )
            mid_t = (start_t + end_t) * 0.5
            mid_point = curve._get_curve_point_local(mid_t)
            chk_point = s_point.lerp(e_point)
            if chk_point.distance(mid_point) < distance or (
                allow_collinear
                and _is_monotone_collinear(s_point, mid_point, e_point, distance)
            ):
                if end_t == 1.0:
                    points.append(curve_end_point)
                else:
                    points.append(e_point + offset)
            else:
                next_depth = depth + 1
                stack.append((mid_t, end_t, mid_point, e_point, next_depth))
                stack.append((start_t, mid_t, s_point, mid_point, next_depth))
        t0 = t1
        local_start_point = end_point
    return points
