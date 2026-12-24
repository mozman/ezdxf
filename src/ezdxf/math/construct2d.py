# Copyright (c) 2011-2026, Manfred Moitzi
# License: MIT License
"""2D construction and geometric helper functions.

A zero-length line is a point for :func:`is_point_on_line_2d` and raises
:class:`ZeroDivisionError` for :func:`point_to_line_relation` and
:func:`distance_point_line_2d`.
"""
from __future__ import annotations
from typing import Any, Iterable

import math
import numpy as np
import numpy.typing as npt

from ezdxf.math import (
    Vec3,
    Vec2,
    UVec,
    Matrix44,
    X_AXIS,
    Y_AXIS,
    arc_angle_span_rad,
)

TOLERANCE = 1e-10
RADIANS_90 = math.pi / 2.0
RADIANS_180 = math.pi
RADIANS_270 = RADIANS_90 * 3.0
RADIANS_360 = 2.0 * math.pi

__all__ = [
    "closest_point",
    "convex_hull_2d",
    "distance_point_line_2d",
    "is_convex_polygon_2d",
    "is_axes_aligned_rectangle_2d",
    "is_point_on_line_2d",
    "is_point_left_of_line",
    "point_to_line_relation",
    "enclosing_angles",
    "sign",
    "area",
    "np_area",
    "circle_radius_3p",
    "TOLERANCE",
    "has_matrix_2d_stretching",
    "decdeg2dms",
    "ellipse_param_span",
]


def _as_float(value: Any, name: str) -> float:
    if isinstance(value, (str, bytes, bytearray)):
        raise TypeError(f"{name} must be a real number, not {type(value).__name__}")
    try:
        return float(value)
    except OverflowError:
        raise ValueError(f"{name} is out of range") from None
    except (TypeError, ValueError):
        raise TypeError(f"{name} must be a real number") from None


def _as_finite_float(value: Any, name: str) -> float:
    number = _as_float(value, name)
    if not math.isfinite(number):
        raise ValueError(f"{name} must be finite")
    return number


def _as_tolerance(value: Any, name: str = "abs_tol") -> float:
    tolerance = _as_finite_float(value, name)
    if tolerance < 0.0:
        raise ValueError(f"{name} must be non-negative")
    return tolerance


def _as_vec2(point: UVec, name: str) -> Vec2:
    result = Vec2(point)
    if not (math.isfinite(result.x) and math.isfinite(result.y)):
        raise ValueError(f"{name} must have finite coordinates")
    return result


def _as_vec3(point: UVec, name: str) -> Vec3:
    result = Vec3(point)
    if not (
        math.isfinite(result.x) and math.isfinite(result.y) and math.isfinite(result.z)
    ):
        raise ValueError(f"{name} must have finite coordinates")
    return result


def _as_vertex_array(vertices: Iterable[UVec]) -> npt.NDArray[np.float64]:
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


def _line_vector(start: Vec2, end: Vec2) -> tuple[float, float, float]:
    dx = end.x - start.x
    dy = end.y - start.y
    return dx, dy, math.hypot(dx, dy)


def _polygon_area(vertices: npt.NDArray[np.float64]) -> float:
    if len(vertices) < 3:
        return 0.0
    x = vertices[:, 0] - vertices[0, 0]
    y = vertices[:, 1] - vertices[0, 1]
    area2 = np.sum(x[:-1] * y[1:] - x[1:] * y[:-1])
    return float(abs(area2) * 0.5)


def sign(f: float) -> float:
    """Return the sign of the real number `f` as -1.0 or +1.0.

    The value 0.0 returns +1.0.

    Args:
        f: real number

    Returns:
        -1.0 for negative values, otherwise +1.0

    Raises:
        TypeError: `f` is not a real number
        ValueError: `f` is not finite or out of range

    """
    value = _as_finite_float(f, "f")
    return -1.0 if value < 0.0 else +1.0


def decdeg2dms(value: float) -> tuple[float, float, float]:
    """Convert decimal degrees to degrees, minutes and seconds.

    Args:
        value: angle in decimal degrees

    Returns:
        tuple of (degrees, minutes, seconds)

    Raises:
        TypeError: `value` is not a real number
        ValueError: `value` is not finite or out of range, or the converted
            seconds are not finite

    """
    degrees = _as_finite_float(value, "value")
    seconds = degrees * 3600.0
    if not math.isfinite(seconds):
        raise ValueError("value is too large")
    mnt, sec = divmod(seconds, 60.0)
    deg, mnt = divmod(mnt, 60.0)
    return deg, mnt, sec


def ellipse_param_span(start_param: float, end_param: float) -> float:
    """Return the counter-clockwise parameter span of an elliptic arc.

    The span runs from `start_param` to `end_param` in the range [0, 2π]. A span
    of 2π represents a full ellipse. A full ellipse is a special case because
    normalized equal parameters return 0.

    Examples:
        ``(0, 2π)`` returns 2π, ``(0, -2π)`` returns 2π and ``(π, -π)``
        returns 2π. Equal input parameters always return 0: ``(0, 0)``,
        ``(-π, -π)`` and ``(2π, 2π)`` return 0.

    This function is an alias for
    :func:`ezdxf.math.arc_angle_span_rad`.

    Args:
        start_param: start parameter in radians
        end_param: end parameter in radians

    Returns:
        counter-clockwise parameter span in the range [0, 2π]

    Raises:
        TypeError: a parameter is not a real number
        ValueError: a parameter is out of range

    """
    start = _as_float(start_param, "start_param")
    end = _as_float(end_param, "end_param")
    return arc_angle_span_rad(start, end)


def closest_point(base: UVec, points: Iterable[UVec]) -> Vec3 | None:
    """Return the point closest to the given `base` point.

    Args:
        base: base point as :class:`Vec3` compatible object
        points: iterable of points as :class:`Vec3` compatible objects

    Returns:
        the closest point as :class:`Vec3` object or ``None`` if `points` is
        empty

    Raises:
        TypeError: an input is not a point compatible object
        ValueError: an input has non-finite coordinates

    """
    base_point = _as_vec3(base, "base")
    min_dist_sq: float | None = None
    found: Vec3 | None = None
    for point in points:
        p = _as_vec3(point, "point")
        dx = p.x - base_point.x
        dy = p.y - base_point.y
        dz = p.z - base_point.z
        dist_sq = dx * dx + dy * dy + dz * dz
        if (min_dist_sq is None) or (dist_sq < min_dist_sq):
            min_dist_sq = dist_sq
            found = p
    return found


def convex_hull_2d(points: Iterable[UVec]) -> list[Vec2]:
    """Return the 2D convex hull of the given `points`.

    The function ignores the z-axis of the input points. The result is a
    closed polyline; the first vertex is equal to the last vertex. Three or
    more collinear points return a degenerate closed hull.

    Args:
        points: iterable of points, the z-axis is ignored

    Returns:
        closed convex hull as list of :class:`Vec2` objects

    Raises:
        TypeError: an input is not a point compatible object
        ValueError: an input has non-finite coordinates or fewer than 3 unique
            2D points are provided

    """
    array = _as_vertex_array(points)
    vertices = np.unique(array, axis=0)
    if len(vertices) < 3:
        raise ValueError("Convex hull calculation requires 3 or more unique points.")

    def cross(o, a, b) -> float:
        return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])

    n = len(vertices)
    hull: list[tuple[float, float]] = [(0.0, 0.0)] * (2 * n)
    k = 0
    for i in range(n):
        point = (float(vertices[i, 0]), float(vertices[i, 1]))
        while k >= 2 and cross(hull[k - 2], hull[k - 1], point) <= 0.0:
            k -= 1
        hull[k] = point
        k += 1
    t = k + 1
    for i in range(n - 2, -1, -1):
        point = (float(vertices[i, 0]), float(vertices[i, 1]))
        while k >= t and cross(hull[k - 2], hull[k - 1], point) <= 0.0:
            k -= 1
        hull[k] = point
        k += 1
    return [Vec2(x, y) for x, y in hull[:k]]


def enclosing_angles(
    angle: float,
    start_angle: float,
    end_angle: float,
    ccw: bool = True,
    abs_tol: float = TOLERANCE,
) -> bool:
    """Return ``True`` if `angle` is enclosed by the angle span.

    All angles are in radians and are normalized to the interval [0, 2π). The
    span starts at `start_angle` and ends at `end_angle`. The start and end
    angles are included in the counter-clockwise span. If the start and end
    angles are equal, the function tests whether `angle` equals that angle,
    independent of `ccw`.

    Args:
        angle: angle to test in radians
        start_angle: start angle of the span in radians
        end_angle: end angle of the span in radians
        ccw: ``True`` tests the counter-clockwise span, ``False`` returns the
            complement of the counter-clockwise span
        abs_tol: absolute tolerance for angle comparisons

    Returns:
        ``True`` if `angle` is enclosed by the span, otherwise ``False``

    Raises:
        TypeError: an angle or `abs_tol` is not a real number
        ValueError: an angle or `abs_tol` is not finite, or `abs_tol` is
            negative

    """
    a = _as_finite_float(angle, "angle") % math.tau
    s = _as_finite_float(start_angle, "start_angle") % math.tau
    e = _as_finite_float(end_angle, "end_angle") % math.tau
    tol = _as_tolerance(abs_tol)

    if math.isclose(s, e, rel_tol=0.0, abs_tol=tol):
        delta = math.fabs(a - s)
        return min(delta, math.tau - delta) <= tol

    span = (e - s) % math.tau
    delta = (a - s) % math.tau
    inside = (
        delta <= span
        or min(delta, math.tau - delta) <= tol
        or math.fabs(delta - span) <= tol
    )
    return inside if ccw else not inside


def is_point_on_line_2d(
    point: Vec2,
    start: Vec2,
    end: Vec2,
    ray: bool = True,
    abs_tol: float = TOLERANCE,
) -> bool:
    """Return ``True`` if `point` is on the line defined by `start` and `end`.

    The line can be a zero-length line. In this case the function tests
    whether `point` is within `abs_tol` of `start`.

    Args:
        point: 2D point to test as :class:`Vec2` compatible object
        start: line definition point as :class:`Vec2` compatible object
        end: line definition point as :class:`Vec2` compatible object
        ray: if ``True``, test against the infinite line; if ``False``, test
            against the line segment
        abs_tol: absolute tolerance for the distance to the line

    Returns:
        ``True`` if `point` is on the line, otherwise ``False``

    Raises:
        TypeError: an input is not a point compatible object
        ValueError: an input has non-finite coordinates, or `abs_tol` is not
            finite or negative

    """
    p = _as_vec2(point, "point")
    s = _as_vec2(start, "start")
    e = _as_vec2(end, "end")
    tol = _as_tolerance(abs_tol)

    dx, dy, length = _line_vector(s, e)
    if length == 0.0:
        return p.distance(s) <= tol
    cross = dx * (p.y - s.y) - dy * (p.x - s.x)
    if math.fabs(cross) > tol * length:
        return False
    if ray:
        return True
    return (
        min(s.x, e.x) - tol <= p.x <= max(s.x, e.x) + tol
        and min(s.y, e.y) - tol <= p.y <= max(s.y, e.y) + tol
    )


def point_to_line_relation(
    point: Vec2, start: Vec2, end: Vec2, abs_tol: float = TOLERANCE
) -> int:
    """Return the relation of `point` to the directed line `start` to `end`.

    Args:
        point: 2D point to test as :class:`Vec2` compatible object
        start: line start point as :class:`Vec2` compatible object
        end: line end point as :class:`Vec2` compatible object
        abs_tol: absolute distance tolerance for the on-line test

    Returns:
        -1 if `point` is left of the line, +1 if `point` is right of the line,
        and 0 if `point` is on the line

    Raises:
        TypeError: an input is not a point compatible object
        ValueError: an input has non-finite coordinates, or `abs_tol` is not
            finite or negative
        ZeroDivisionError: the line has zero length

    """
    p = _as_vec2(point, "point")
    s = _as_vec2(start, "start")
    e = _as_vec2(end, "end")
    tol = _as_tolerance(abs_tol)

    dx, dy, length = _line_vector(s, e)
    if length == 0.0:
        raise ZeroDivisionError("Line has zero length.")
    rel = dx * (p.y - s.y) - dy * (p.x - s.x)
    if math.fabs(rel) <= tol * length:
        return 0
    if rel < 0.0:
        return +1
    return -1


def is_point_left_of_line(
    point: Vec2, start: Vec2, end: Vec2, colinear: bool = False
) -> bool:
    """Return ``True`` if `point` is left of the line from `start` to `end`.

    A collinear point is also left of the line if `colinear` is ``True``.

    Args:
        point: 2D point to test as :class:`Vec2` compatible object
        start: line start point as :class:`Vec2` compatible object
        end: line end point as :class:`Vec2` compatible object
        colinear: treat a collinear point as left of the line if ``True``

    Returns:
        ``True`` if `point` is left of the line, otherwise ``False``

    Raises:
        TypeError: an input is not a point compatible object
        ValueError: an input has non-finite coordinates
        ZeroDivisionError: the line has zero length

    """
    rel = point_to_line_relation(point, start, end)
    if colinear:
        return rel < 1
    return rel < 0


def distance_point_line_2d(point: Vec2, start: Vec2, end: Vec2) -> float:
    """Return the normal distance from `point` to the 2D line.

    The line is defined by the points `start` and `end`.

    Args:
        point: 2D point as :class:`Vec2` compatible object
        start: line start point as :class:`Vec2` compatible object
        end: line end point as :class:`Vec2` compatible object

    Returns:
        normal distance from `point` to the line

    Raises:
        TypeError: an input is not a point compatible object
        ValueError: an input has non-finite coordinates
        ZeroDivisionError: the line has zero length

    """
    p = _as_vec2(point, "point")
    s = _as_vec2(start, "start")
    e = _as_vec2(end, "end")
    dx, dy, length = _line_vector(s, e)
    if length == 0.0:
        raise ZeroDivisionError("Line has zero length.")
    return math.fabs(dx * (p.y - s.y) - dy * (p.x - s.x)) / length


def circle_radius_3p(a: Vec3, b: Vec3, c: Vec3) -> float:
    """Return the radius of the circle defined by three points.

    Args:
        a: first point as :class:`Vec3` compatible object
        b: second point as :class:`Vec3` compatible object
        c: third point as :class:`Vec3` compatible object

    Returns:
        radius of the circle through the three points

    Raises:
        TypeError: an input is not a point compatible object
        ValueError: an input has non-finite coordinates
        ZeroDivisionError: the points are collinear or coincident

    """
    a = _as_vec3(a, "a")
    b = _as_vec3(b, "b")
    c = _as_vec3(c, "c")
    ba = b - a
    ca = c - a
    cb = c - b
    upper = ba.magnitude * ca.magnitude * cb.magnitude
    lower = ba.cross(ca).magnitude * 2.0
    if lower == 0.0:
        raise ZeroDivisionError("Points are collinear or coincident.")
    return upper / lower


def area(vertices: Iterable[UVec]) -> float:
    """Return the area of a polygon.

    The function returns the projected area in the xy-plane. It ignores the
    z-axis of all vertices. Open and closed polygons are supported.

    Args:
        vertices: iterable of vertices as :class:`Vec2` or :class:`Vec3`
            compatible objects

    Returns:
        area of the polygon or 0.0 for fewer than 3 vertices

    Raises:
        TypeError: an input is not a point compatible object, or a NumPy
            array does not contain real numbers
        ValueError: an input has non-finite coordinates, or a NumPy array
            does not have a 2D shape with at least 2 columns

    """
    return _polygon_area(_as_vertex_array(vertices))


def np_area(vertices: npt.NDArray) -> float:
    """Return the area of a polygon stored in a NumPy array.

    The function returns the projected area in the xy-plane. It ignores the
    z-axis of all vertices. Open and closed polygons are supported. The input
    must be a 2D array with at least 2 columns.

    Args:
        vertices: NumPy array with shape [:, n], n > 1

    Returns:
        area of the polygon as Python float, or 0.0 for fewer than 3 vertices

    Raises:
        TypeError: `vertices` does not contain real numbers
        ValueError: `vertices` is not a 2D array with at least 2 columns, or
            contains non-finite values

    """
    return _polygon_area(_as_vertex_array(vertices))


def has_matrix_2d_stretching(m: Matrix44) -> bool:
    """Return ``True`` if matrix `m` performs a non-uniform xy-scaling.

    Uniform scaling is not stretching in this context. The function does not
    check whether the target coordinate system is a Cartesian coordinate
    system. Use the :attr:`~ezdxf.math.Matrix44.is_cartesian` property of
    :class:`~ezdxf.math.Matrix44` for that check.

    Args:
        m: transformation matrix

    Returns:
        ``True`` if the matrix stretches along the x-axis or y-axis, otherwise
        ``False``

    Raises:
        ValueError: the transformed axis directions are not finite

    """
    ux = m.transform_direction(X_AXIS)
    uy = m.transform_direction(Y_AXIS)
    if not all(math.isfinite(value) for value in (ux.x, ux.y, ux.z, uy.x, uy.y, uy.z)):
        raise ValueError("matrix transformation produces non-finite directions")
    return not math.isclose(
        ux.magnitude_square, uy.magnitude_square, rel_tol=1e-9, abs_tol=0.0
    )


def is_convex_polygon_2d(
    polygon: list[Vec2], *, strict: bool = False, epsilon: float = 1e-6
) -> bool:
    """Return ``True`` if the 2D `polygon` is convex.

    The function supports open and closed polygons with clockwise or
    counter-clockwise vertex orientation. It ignores the z-axis of all
    vertices. Coincident vertices within ``TOLERANCE`` are skipped. The
    `epsilon` argument only controls the normalized turn test. If `strict` is
    ``True``, polygons with collinear vertices are not convex. The function
    works only for simple non-self-intersecting polygons.

    Args:
        polygon: sequence of polygon vertices as :class:`Vec2` compatible
            objects
        strict: reject polygons with collinear vertices if ``True``
        epsilon: non-negative tolerance for the normalized turn-angle test

    Returns:
        ``True`` if the polygon is convex, otherwise ``False``

    Raises:
        TypeError: `polygon` contains invalid vertices
        ValueError: `polygon` contains non-finite coordinates, or `epsilon` is
            not finite or negative

    """
    # TODO: Cython implementation
    tolerance = _as_tolerance(epsilon, "epsilon")
    array = _as_vertex_array(polygon)
    if len(array) < 3:
        return False

    previous = np.roll(array, 1, axis=0)
    duplicate = (
        np.hypot(array[:, 0] - previous[:, 0], array[:, 1] - previous[:, 1])
        <= TOLERANCE
    )
    array = array[~duplicate]
    if len(array) < 3:
        return False

    edge1 = array - np.roll(array, 1, axis=0)
    edge2 = np.roll(array, -1, axis=0) - array
    cross = edge1[:, 0] * edge2[:, 1] - edge1[:, 1] * edge2[:, 0]
    lengths = np.hypot(edge1[:, 0], edge1[:, 1]) * np.hypot(edge2[:, 0], edge2[:, 1])
    normalized = np.divide(
        cross, lengths, out=np.zeros_like(cross), where=lengths > 0.0
    )
    significant = np.abs(normalized) >= tolerance
    if strict and not bool(np.all(significant)):
        return False
    if not bool(np.any(significant)):
        return False
    signs = np.sign(normalized[significant])
    signs = signs[signs != 0.0]
    if len(signs) == 0:
        return False
    return bool(np.all(signs == signs[0]))


def is_axes_aligned_rectangle_2d(points: list[Vec2]) -> bool:
    """Return ``True`` if the points represent an axis-aligned rectangle.

    The sides of the rectangle must be parallel to the x-axis and y-axis. The
    rectangle can be open or closed (first point equals the last point) and
    oriented clockwise or counter-clockwise. The function accepts only 4 or 5
    vertices. Rectangles with collinear or zero-length edges are not
    rectangles.

    Args:
        points: sequence of 4 or 5 points as :class:`Vec2` compatible objects

    Returns:
        ``True`` if the points form an axis-aligned rectangle, otherwise
        ``False``

    .. versionadded:: 1.2.0

    """
    if len(points) not in (4, 5):
        return False
    vertices: list[Vec2] = []
    for point in points:
        try:
            vertex = Vec2(point)
        except (TypeError, ValueError):
            return False
        if not (math.isfinite(vertex.x) and math.isfinite(vertex.y)):
            return False
        vertices.append(vertex)

    count = len(vertices)
    if vertices[0].distance(vertices[-1]) <= TOLERANCE:
        count -= 1
    if count != 4:
        return False
    p0, p1, p2, p3 = vertices[:4]

    def is_horizontal(a: Vec2, b: Vec2) -> bool:
        return math.fabs(a.y - b.y) <= TOLERANCE

    def is_vertical(a: Vec2, b: Vec2) -> bool:
        return math.fabs(a.x - b.x) <= TOLERANCE

    def is_rectangle(p0: Vec2, p1: Vec2, p2: Vec2, p3: Vec2) -> bool:
        if not (
            is_horizontal(p0, p1)
            and is_vertical(p1, p2)
            and is_horizontal(p2, p3)
            and is_vertical(p3, p0)
        ):
            return False
        width = math.fabs(p1.x - p0.x)
        height = math.fabs(p2.y - p1.y)
        return width > TOLERANCE and height > TOLERANCE

    if is_rectangle(p0, p1, p2, p3):
        return True
    return is_rectangle(p1, p2, p3, p0)
