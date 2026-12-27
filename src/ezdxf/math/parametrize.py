# Copyright (c) 2020-2026, Manfred Moitzi
# License: MIT License
"""Parametrization and tangent estimation functions for interpolation curves."""
from __future__ import annotations
from typing import Any, Iterable, Sequence
import math
import operator

from ezdxf.math import UVec, Vec3
from .bezier_interpolation import (
    tangents_cubic_bezier_interpolation,
    cubic_bezier_interpolation,
)
from ._local_mapping import LocalMapping, localize_points, max_abs_coordinate
from .typesafe import as_float
from .typesafe_vectors import as_vec3_list

__all__ = [
    "estimate_tangents",
    "estimate_end_tangent_magnitude",
    "create_t_vector",
    "chord_length",
]

_MAX_SEGMENTS = 1_000_000
_STRAIGHT_TOLERANCE = 1e-12


def _as_int(value: Any, name: str) -> int:
    try:
        return operator.index(value)
    except TypeError:
        raise TypeError(f"{name} must be an integer") from None


def _sum_distances(distances: Iterable[float]) -> float:
    values = list(distances)
    if not values:
        return 0.0
    if any(not math.isfinite(d) or d < 0.0 for d in values):
        raise ValueError("distances must be finite and non-negative")
    scale = max(values)
    if scale == 0.0:
        return 0.0
    total = math.fsum(d / scale for d in values) * scale
    if not math.isfinite(total):
        raise ValueError("total distance is not finite")
    return total


def _validate_tangent_points(
    fit_points: Iterable[UVec], min_count: int = 3
) -> list[Vec3]:
    points = as_vec3_list(fit_points, "fit_points")
    if len(points) < min_count:
        raise ValueError(f"At least {min_count} points required")
    if any(p0 == p1 for p0, p1 in zip(points, points[1:])):
        raise ValueError("consecutive fit points must be distinct")
    return points


def _finish_tangents(
    local_tangents: Sequence[Vec3], mapping: LocalMapping, normalize: bool
) -> list[Vec3]:
    tangents: list[Vec3] = []
    if normalize:
        for tangent in local_tangents:
            if not tangent.is_finite:
                raise ValueError("tangent estimation produces non-finite values")
            if tangent.magnitude == 0.0:
                raise ValueError("zero tangent vector cannot be normalized")
            result = tangent.normalize()
            if not result.is_finite:
                raise ValueError("tangent estimation produces non-finite values")
            tangents.append(result)
    else:
        for tangent in local_tangents:
            if not tangent.is_finite:
                raise ValueError("tangent estimation produces non-finite values")
            tangents.append(
                mapping.vector_to_world(
                    tangent, "tangent estimation produces non-finite values"
                )
            )
    return tangents


def _parse_bezier_count(method: str) -> int:
    suffix = method[7:]
    if not suffix or not suffix.isascii() or not suffix.isdigit():
        raise ValueError(f"Unknown tangent magnitude calculation method: {method}")
    try:
        count = int(suffix)
    except ValueError:
        raise ValueError(
            f"Unknown tangent magnitude calculation method: {method}"
        ) from None
    if count < 1:
        raise ValueError("bezier segment count must be >= 1")
    if count > _MAX_SEGMENTS:
        raise ValueError(f"bezier segment count must be <= {_MAX_SEGMENTS}")
    return count


def create_t_vector(fit_points: Iterable[UVec], method: str) -> list[float]:
    """Returns a normalized parameter vector for `fit_points`.

    The function returns one parameter for each point with a start value of
    ``0.0`` and an end value of ``1.0``. It returns an empty list for fewer
    than 2 points. The length-based methods also return an empty list if the
    total length is zero. For the length-based methods, a tiny segment can
    produce a repeated parameter value if its length ratio to the total length
    is below float resolution.

    Available parametrization methods:

        - "uniform": equal parameter intervals
        - "distance", "chord": chord length based parameters
        - "centripetal", "sqrt_chord": square root of chord length parameters
        - "arc": arc length approximate parameters

    Args:
        fit_points: fit points as :class:`Vec2` or :class:`Vec3` compatible
            objects, or a 2D NumPy array with at least 2 columns
        method: parametrization method name

    Returns:
        list of parameter values as floats

    Raises:
        TypeError: if an item is not a point compatible object, a NumPy array
            does not contain real numbers, or `method` is not a string
        ValueError: if coordinates are non-finite, a NumPy array has an
            invalid shape, a distance is not finite, or `method` is unknown

    """
    points = as_vec3_list(fit_points, "fit_points")
    if not isinstance(method, str):
        raise TypeError("method must be a string")
    if method == "uniform":
        return uniform_t_vector(len(points))
    elif method in ("distance", "chord"):
        return distance_t_vector(points)
    elif method in ("centripetal", "sqrt_chord"):
        return centripetal_t_vector(points)
    elif method == "arc":
        return arc_t_vector(points)
    else:
        raise ValueError("Unknown method: {}".format(method))


def uniform_t_vector(length: int) -> list[float]:
    """Returns a uniform parameter vector with `length` values.

    The function returns an empty list for less than 2 values.

    Args:
        length: count of parameter values as non-negative integer

    Returns:
        list of equally spaced parameter values as floats

    Raises:
        TypeError: if `length` is not an integer
        ValueError: if `length` is negative

    """
    count = _as_int(length, "length")
    if count < 0:
        raise ValueError("length must be non-negative")
    if count < 2:
        return []
    n = float(count - 1)
    return [t / n for t in range(count)]


def distance_t_vector(fit_points: Iterable[UVec]) -> list[float]:
    """Returns a chord length based parameter vector for `fit_points`.

    The function returns an empty list if the total length is zero.

    Args:
        fit_points: fit points as :class:`Vec2` or :class:`Vec3` compatible
            objects, or a 2D NumPy array with at least 2 columns

    Returns:
        list of normalized parameter values as floats

    Raises:
        TypeError: if an item is not a point compatible object, or a NumPy
            array does not contain real numbers
        ValueError: if coordinates are non-finite, a NumPy array has an
            invalid shape, or a distance is not finite

    """
    points = as_vec3_list(fit_points, "fit_points")
    local_points, _ = localize_points(points)
    return _normalize_distances(list(_linear_distances(local_points)))


def centripetal_t_vector(fit_points: Iterable[UVec]) -> list[float]:
    """Returns a centripetal parameter vector for `fit_points`.

    The function returns an empty list if the total length is zero.

    Args:
        fit_points: fit points as :class:`Vec2` or :class:`Vec3` compatible
            objects, or a 2D NumPy array with at least 2 columns

    Returns:
        list of normalized parameter values as floats

    Raises:
        TypeError: if an item is not a point compatible object, or a NumPy
            array does not contain real numbers
        ValueError: if coordinates are non-finite, or a NumPy array has an
            invalid shape

    """
    points = as_vec3_list(fit_points, "fit_points")
    distances = [_sqrt_chord_distance(p0, p1) for p0, p1 in zip(points, points[1:])]
    return _normalize_distances(distances)


def _sqrt_chord_distance(p0: Vec3, p1: Vec3) -> float:
    """Returns the square root of the chord distance between `p0` and `p1`.

    The fallback scales both points before subtraction and applies the square
    root before re-scaling, so neither overflowing differences nor tiny
    segments lose precision.
    """
    delta = p1 - p0
    if delta.is_finite:
        distance = delta.magnitude
        if math.isfinite(distance):
            return math.sqrt(distance)
    scale = max_abs_coordinate((p0, p1))
    if scale == 0.0:
        return 0.0
    local_delta = p1 / scale - p0 / scale
    local_distance = local_delta.magnitude
    return math.sqrt(local_distance) * math.sqrt(scale)


def _normalize_distances(distances: Sequence[float]) -> list[float]:
    if not distances:
        return []
    if any(not math.isfinite(distance) or distance < 0.0 for distance in distances):
        raise ValueError("distances must be finite and non-negative")
    scale = max(distances)
    if scale == 0.0:
        return []
    scaled = [distance / scale for distance in distances]
    total_length = math.fsum(scaled)
    if total_length <= 0.0 or not math.isfinite(total_length):
        return []
    params: list[float] = [0.0]
    s = 0.0
    compensation = 0.0
    for distance in scaled[:-1]:
        t = s + distance
        if abs(s) >= abs(distance):
            compensation += (s - t) + distance
        else:
            compensation += (distance - t) + s
        s = t
        value = (s + compensation) / total_length
        if not math.isfinite(value):
            raise ValueError("invalid parametrization values")
        if value < params[-1]:
            value = params[-1]
        elif value > 1.0:
            value = 1.0
        params.append(value)
    params.append(1.0)
    return params


def _linear_distances(points: Sequence[Vec3]) -> Iterable[float]:
    for p0, p1 in zip(points, points[1:]):
        distance = p0.distance(p1)
        if not math.isfinite(distance):
            raise ValueError("distance is not finite")
        yield distance


def linear_distances(points: Iterable[UVec]) -> Iterable[float]:
    """Yields the distances between consecutive `points`.

    The function validates all points and computes all distances when
    iteration starts, before it yields the first distance.

    Args:
        points: points as :class:`Vec2` or :class:`Vec3` compatible objects,
            or a 2D NumPy array with at least 2 columns

    Yields:
        distances between consecutive points as floats

    Raises:
        TypeError: if an item is not a point compatible object, or a NumPy
            array does not contain real numbers
        ValueError: if coordinates are non-finite, a NumPy array has an
            invalid shape, or a distance is not finite

    """
    validated_points = as_vec3_list(points, "points")
    distances = list(_linear_distances(validated_points))
    yield from distances


def chord_length(points: Iterable[UVec]) -> float:
    """Returns the total chord length of `points`.

    Args:
        points: points as :class:`Vec2` or :class:`Vec3` compatible objects,
            or a 2D NumPy array with at least 2 columns

    Returns:
        total chord length as float

    Raises:
        TypeError: if an item is not a point compatible object, or a NumPy
            array does not contain real numbers
        ValueError: if coordinates are non-finite, a NumPy array has an
            invalid shape, a distance is not finite, or the total length is
            not finite

    """
    validated_points = as_vec3_list(points, "points")
    return _sum_distances(_linear_distances(validated_points))


def arc_t_vector(fit_points: Iterable[UVec]) -> list[float]:
    """Returns an arc length based parameter vector for `fit_points`.

    The function returns an empty list if the total length is zero. A tiny
    segment can produce a repeated parameter value if its length ratio to the
    total length is below float resolution.

    Args:
        fit_points: fit points as :class:`Vec2` or :class:`Vec3` compatible
            objects, or a 2D NumPy array with at least 2 columns

    Returns:
        list of normalized parameter values as floats

    Raises:
        TypeError: if an item is not a point compatible object, or a NumPy
            array does not contain real numbers
        ValueError: if coordinates are non-finite, a NumPy array has an
            invalid shape, or an arc distance is not finite

    """
    points = as_vec3_list(fit_points, "fit_points")
    distances = list(_arc_distances_world(points))
    return _normalize_distances(distances)


def _unit_delta(p0: Vec3, p1: Vec3) -> Vec3 | None:
    """Returns the unit direction vector from `p0` to `p1` or ``None``.

    The function rescales the points before subtraction if the difference
    overflows.
    """
    delta = p1 - p0
    if not delta.is_finite:
        scale = max_abs_coordinate((p0, p1))
        if scale == 0.0:
            return None
        delta = p1 / scale - p0 / scale
    if delta == Vec3():
        return None
    return delta.normalize()


def _arc_chord(p0: Vec3, p1: Vec3) -> float:
    distance = p0.distance(p1)
    if not math.isfinite(distance):
        raise ValueError("arc distance is not finite")
    return distance


def _arc_distance_world(a: Vec3, b: Vec3, opposite: Vec3) -> float:
    """Returns the approximate arc distance from `a` to `b`.

    The point `opposite` defines the circle through all three world points.
    """
    chord = _arc_chord(a, b)
    if chord == 0.0:
        return 0.0
    u = _unit_delta(opposite, a)
    v = _unit_delta(opposite, b)
    if u is None or v is None:
        return chord
    ratio = u.cross(v).magnitude
    if not math.isfinite(ratio) or ratio < 1e-8:
        return chord
    if ratio >= 1.0:
        if ratio <= 1.0 + 1e-12:
            ratio = 1.0
        else:
            return chord
    arc = chord * math.asin(ratio) / ratio
    if math.isfinite(arc):
        return arc
    raise ValueError("arc distance is not finite")


def _arc_distances_world(p: Sequence[Vec3]) -> Iterable[float]:
    n = len(p)
    if n < 2:
        return
    if n == 2:
        yield _arc_chord(p[0], p[1])
        return
    for k in range(n - 2):
        yield _arc_distance_world(p[k], p[k + 1], p[k + 2])
    yield _arc_distance_world(p[-2], p[-1], p[-3])


def arc_distances(fit_points: Iterable[UVec]) -> Iterable[float]:
    """Yields the approximate arc distances between consecutive `fit_points`.

    The function validates all points and computes all distances when
    iteration starts, before it yields the first distance. It yields the chord
    distance for collinear or degenerate triples and tiny arc angles. Two
    points yield one chord distance. A nonzero chord yields a nonzero distance
    for mixed extreme coordinate scales.

    Args:
        fit_points: fit points as :class:`Vec2` or :class:`Vec3` compatible
            objects, or a 2D NumPy array with at least 2 columns

    Yields:
        approximate arc distances as floats

    Raises:
        TypeError: if an item is not a point compatible object, or a NumPy
            array does not contain real numbers
        ValueError: if coordinates are non-finite, a NumPy array has an
            invalid shape, or an arc distance is not finite

    """
    points = as_vec3_list(fit_points, "fit_points")
    distances = list(_arc_distances_world(points))
    yield from distances


def estimate_tangents(
    points: Iterable[UVec], method: str = "5-points", normalize: bool = True
) -> list[Vec3]:
    """Estimate tangents for a curve defined by fit `points`.

    Available tangent estimation methods:

        - "3-points": 3 point interpolation
        - "5-points": 5 point interpolation
        - "bezier": tangents from an interpolated cubic Bézier curve
        - "diff": finite difference

    The function rejects duplicate consecutive points. Zero tangents are
    preserved if `normalize` is ``False``. A zero tangent raises
    :class:`ValueError` if `normalize` is ``True``.

    Args:
        points: start-, end- and passing points as :class:`Vec2` or
            :class:`Vec3` compatible objects, or a 2D NumPy array with at
            least 2 columns
        method: tangent estimation method name
        normalize: normalize tangents to unit vectors if ``True``

    Returns:
        tangents as list of :class:`Vec3` objects

    Raises:
        TypeError: if an item is not a point compatible object, a NumPy array
            does not contain real numbers, or `method` is not a string
        ValueError: if coordinates are non-finite, fewer points are provided
            than the method requires, consecutive points are equal, `method`
            is unknown, interpolation produces non-finite values, or a zero
            tangent is normalized

    """
    validated_points = as_vec3_list(points, "points")
    if not isinstance(method, str):
        raise TypeError("method must be a string")
    if any(p0 == p1 for p0, p1 in zip(validated_points, validated_points[1:])):
        raise ValueError("consecutive fit points must be distinct")
    name = method.lower()
    if name.startswith("bez"):
        return tangents_cubic_bezier_interpolation(
            validated_points, normalize=normalize
        )
    elif name.startswith("3-p"):
        return tangents_3_point_interpolation(validated_points, normalize=normalize)
    elif name.startswith("5-p"):
        return tangents_5_point_interpolation(validated_points, normalize=normalize)
    elif name.startswith("dif"):
        return finite_difference_interpolation(validated_points, normalize=normalize)
    else:
        raise ValueError(f"Unknown method: {name}")


def estimate_end_tangent_magnitude(
    points: Iterable[UVec], method: str = "chord"
) -> tuple[float, float]:
    """Estimate the tangent magnitude of the start and end tangents.

    Available estimation methods:

        - "chord": total chord length, curve approximation by straight segments
        - "arc": total arc length, curve approximation by arcs
        - "bezier-n": total length from cubic Bézier curve approximation with
          `n` segments per section

    Args:
        points: start-, end- and passing points as :class:`Vec2` or
            :class:`Vec3` compatible objects, or a 2D NumPy array with at
            least 2 columns
        method: tangent magnitude estimation method name

    Returns:
        2-tuple of start- and end tangent magnitudes as floats

    Raises:
        TypeError: if an item is not a point compatible object, a NumPy array
            does not contain real numbers, or `method` is not a string
        ValueError: if coordinates are non-finite, a NumPy array has an
            invalid shape, a distance or total length is not finite, or the
            method or segment count is invalid

    """
    validated_points = as_vec3_list(points, "points")
    if not isinstance(method, str):
        raise TypeError("method must be a string")
    if method == "chord":
        total_length = _sum_distances(_linear_distances(validated_points))
        return total_length, total_length
    elif method == "arc":
        total_length = _sum_distances(list(arc_distances(validated_points)))
        return total_length, total_length
    elif method.startswith("bezier-"):
        count = _parse_bezier_count(method)
        distances: list[float] = []
        for curve in cubic_bezier_interpolation(validated_points):
            distances.extend(_linear_distances(curve.approximate(count)))
        total_length = _sum_distances(distances)
        return total_length, total_length
    else:
        raise ValueError(f"Unknown tangent magnitude calculation method: {method}")


def tangents_3_point_interpolation(
    fit_points: Iterable[UVec], method: str = "chord", normalize: bool = True
) -> list[Vec3]:
    """Returns tangents from the 3 point interpolation of `fit_points`.

    Zero tangents are preserved if `normalize` is ``False``. A zero tangent
    raises :class:`ValueError` if `normalize` is ``True``.

    Args:
        fit_points: fit points as :class:`Vec2` or :class:`Vec3` compatible
            objects, or a 2D NumPy array with at least 2 columns
        method: parametrization method for the interpolation
        normalize: normalize tangents to unit vectors if ``True``

    Returns:
        list of tangent vectors as :class:`Vec3` objects

    Raises:
        TypeError: if an item is not a point compatible object, a NumPy array
            does not contain real numbers, or `method` is not a string
        ValueError: if coordinates are non-finite, fewer than 3 points are
            provided, consecutive points are equal, `method` is unknown,
            interpolation produces non-finite values, or a zero tangent is
            normalized

    """
    points = _validate_tangent_points(fit_points)
    local_points, mapping = localize_points(points)
    t = create_t_vector(local_points, method)
    if len(t) != len(local_points):
        raise ValueError("invalid parametrization")
    q = [p1 - p0 for p0, p1 in zip(local_points, local_points[1:])]
    delta_t = [t1 - t0 for t0, t1 in zip(t, t[1:])]
    d: list[Vec3] = []
    for qk, dtk in zip(q, delta_t):
        if dtk == 0.0:
            raise ValueError("parametrization contains duplicate values")
        d.append(qk / dtk)
    alpha: list[float] = []
    for dt0, dt1 in zip(delta_t, delta_t[1:]):
        denominator = dt0 + dt1
        if denominator == 0.0:
            alpha.append(0.5)
        else:
            alpha.append(dt0 / denominator)
    tangents: list[Vec3] = [Vec3()]  # placeholder
    tangents.extend(
        [(1.0 - value) * d[k] + value * d[k + 1] for k, value in enumerate(alpha)]
    )
    tangents[0] = 2.0 * d[0] - tangents[1]
    tangents.append(2.0 * d[-1] - tangents[-1])
    return _finish_tangents(tangents, mapping, normalize)


def _is_straight_chord_pair(a: Vec3, b: Vec3) -> bool:
    """Returns ``True`` if chords `a` and `b` are collinear and point in the
    same direction.
    """
    a_length = a.magnitude
    b_length = b.magnitude
    if a_length == 0.0 or b_length == 0.0:
        return False
    a_unit = a / a_length
    b_unit = b / b_length
    return (
        a_unit.cross(b_unit).magnitude <= _STRAIGHT_TOLERANCE
        and a_unit.dot(b_unit) > 0.0
    )


def _endpoint_tangent(chord: Vec3, neighbor: Vec3, straight: bool) -> Vec3:
    if straight:
        return chord
    extrapolated = 3.0 * chord - neighbor
    if extrapolated.dot(chord) <= _STRAIGHT_TOLERANCE * chord.magnitude_square:
        return chord
    return extrapolated * 0.5


def tangents_5_point_interpolation(
    fit_points: Iterable[UVec], normalize: bool = True
) -> list[Vec3]:
    """Returns tangents from the 5 point interpolation of `fit_points`.

    The function uses the chord direction for straight sections and balanced
    weights for corners between straight sections. An end tangent uses the
    first or last chord if the extrapolated tangent points backward. Zero
    tangents are preserved if `normalize` is ``False``. A zero tangent raises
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
        ValueError: if coordinates are non-finite, fewer than 3 points are
            provided, consecutive points are equal, interpolation produces
            non-finite values, or a zero tangent is normalized

    """
    points = _validate_tangent_points(fit_points)
    local_points, mapping = localize_points(points)
    q = [p1 - p0 for p0, p1 in zip(local_points, local_points[1:])]
    if any(not value.is_finite for value in q):
        raise ValueError("tangent estimation produces non-finite values")

    weights = [a.cross(b).magnitude for a, b in zip(q, q[1:])]
    straight = [_is_straight_chord_pair(a, b) for a, b in zip(q, q[1:])]
    # The extrapolated end chord 2*a - b has the same cross product magnitude
    # with a as b, so reuse the first and last weights. At a straight end
    # use the actual chord because 3*a - b can vanish or point backward.
    weights = [weights[0], *weights, weights[-1]]
    straight = [straight[0], *straight, straight[-1]]
    tangents: list[Vec3] = [_endpoint_tangent(q[0], q[1], straight[0])]
    for k in range(1, len(q)):
        if straight[k - 1] and straight[k + 1]:
            alpha = 0.5
        else:
            v1, v2 = weights[k - 1], weights[k + 1]
            denominator = v1 + v2
            if denominator == 0.0 or not math.isfinite(denominator):
                alpha = 0.5
            else:
                alpha = v1 / denominator
        tangents.append((1.0 - alpha) * q[k - 1] + alpha * q[k])
    tangents.append(_endpoint_tangent(q[-1], q[-2], straight[-1]))
    return _finish_tangents(tangents, mapping, normalize)


def finite_difference_interpolation(
    fit_points: Iterable[UVec], normalize: bool = True
) -> list[Vec3]:
    """Returns tangents by finite difference interpolation of `fit_points`.

    Zero tangents are preserved if `normalize` is ``False``. A zero tangent
    raises :class:`ValueError` if `normalize` is ``True``.

    Args:
        fit_points: fit points as :class:`Vec2` or :class:`Vec3` compatible
            objects, or a 2D NumPy array with at least 2 columns
        normalize: normalize tangents to unit vectors if ``True``

    Returns:
        list of tangent vectors as :class:`Vec3` objects

    Raises:
        TypeError: if an item is not a point compatible object, or a NumPy
            array does not contain real numbers
        ValueError: if coordinates are non-finite, fewer than 2 points are
            provided, consecutive points are equal, interpolation produces
            non-finite values, or a zero tangent is normalized

    """
    points = _validate_tangent_points(fit_points, min_count=2)
    local_points, mapping = localize_points(points)
    f = 2.0
    p = local_points

    t = [(p[1] - p[0]) / f]
    for k in range(1, len(p) - 1):
        t.append((p[k] - p[k - 1]) / f + (p[k + 1] - p[k]) / f)
    t.append((p[-1] - p[-2]) / f)
    return _finish_tangents(t, mapping, normalize)


def cardinal_interpolation(fit_points: Iterable[UVec], tension: float) -> list[Vec3]:
    """Returns cardinal spline tangents for `fit_points`.

    The start and end tangents point in the traversal direction. The magnitude
    of each tangent is ``abs(1.0 - tension)``. A tension of ``1.0`` produces
    zero tangents. The function is an internal helper and is not exported from
    :mod:`ezdxf.math`.

    Args:
        fit_points: fit points as :class:`Vec2` or :class:`Vec3` compatible
            objects, or a 2D NumPy array with at least 2 columns
        tension: finite cardinal tension value as real number

    Returns:
        list of tangent vectors as :class:`Vec3` objects

    Raises:
        TypeError: if an item is not a point compatible object, a NumPy array
            does not contain real numbers, or `tension` is not a real number
        ValueError: if coordinates or `tension` are non-finite, fewer than 3
            points are provided, consecutive points are equal, a direction
            vector is zero, or interpolation produces non-finite values

    """
    points = _validate_tangent_points(fit_points)
    tension = as_float(tension, "tension")
    local_points, _ = localize_points(points)
    scale = abs(1.0 - tension)

    def tangent(p_next: Vec3, p_prev: Vec3) -> Vec3:
        vector = p_next - p_prev
        if vector == Vec3():
            raise ValueError("zero tangent direction")
        result = vector.normalize() * scale
        if not result.is_finite:
            raise ValueError("tangent estimation produces non-finite values")
        return result

    t = [tangent(local_points[1], local_points[0])]
    for k in range(1, len(local_points) - 1):
        t.append(tangent(local_points[k + 1], local_points[k - 1]))
    t.append(tangent(local_points[-1], local_points[-2]))
    return t
