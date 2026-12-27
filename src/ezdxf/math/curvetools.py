# Copyright (c) 2021-2026, Manfred Moitzi
# License: MIT License
from __future__ import annotations
from typing import Any, Iterable, Sequence, TypeVar, Union, cast
import math

from ezdxf.math import (
    BSpline,
    Bezier4P,
    Bezier3P,
    UVec,
    Vec3,
    Vec2,
    AnyVec,
    BoundingBox,
)
from ezdxf.math.linalg import cubic_equation
from ._vector import ABS_TOL
from .typesafe import as_float, as_tolerance
from .typesafe_vectors import as_vec2, as_vec3, as_vec2_list, as_vec3_list

__all__ = [
    "bezier_to_bspline",
    "quadratic_to_cubic_bezier",
    "have_bezier_curves_g1_continuity",
    "AnyBezier",
    "reverse_bezier_curves",
    "split_bezier",
    "quadratic_bezier_from_3p",
    "cubic_bezier_from_3p",
    "cubic_bezier_bbox",
    "quadratic_bezier_bbox",
    "intersection_ray_cubic_bezier_2d",
]


T = TypeVar("T", bound=AnyVec)

AnyBezier = Union[Bezier3P, Bezier4P]

_MACHINE_EPSILON = 2.220446049250313e-16


def _max_abs_coordinate(points: Iterable[AnyVec]) -> float:
    scale = 0.0
    for point in points:
        scale = max(scale, abs(point.x), abs(point.y))
        z = getattr(point, "z", None)
        if z is not None:
            scale = max(scale, abs(z))
    return scale


def _power_of_two_scale(max_abs: float) -> float:
    if max_abs == 0.0:
        return 1.0
    exponent = math.frexp(max_abs)[1]
    return math.ldexp(1.0, min(exponent - 1, 1023))


def _curve_control_points(curve: Any, name: str) -> Any:
    try:
        return curve.control_points
    except AttributeError:
        raise TypeError(f"{name} must be a Bézier curve") from None


def _validate_control_point_count(
    points: Sequence[Any],
    expected_count: int | tuple[int, ...] | None,
    name: str,
) -> None:
    if expected_count is None:
        return
    allowed = (expected_count,) if isinstance(expected_count, int) else expected_count
    if len(points) not in allowed:
        if len(allowed) == 1:
            raise ValueError(f"{name} must have {allowed[0]} control points")
        counts = " or ".join(str(count) for count in allowed)
        raise ValueError(f"{name} must have {counts} control points")


def _validate_curve(
    curve: Any,
    expected_count: int | tuple[int, ...] | None,
    name: str = "curve",
) -> tuple[Vec3, ...]:
    control_points = _curve_control_points(curve, name)
    points = tuple(as_vec3_list(control_points, f"{name}.control_points"))
    _validate_control_point_count(points, expected_count, name)
    return points


def _validate_curve_2d(
    curve: Any,
    expected_count: int | tuple[int, ...] | None,
    name: str = "curve",
) -> tuple[Vec2, ...]:
    control_points = _curve_control_points(curve, name)
    points = tuple(as_vec2_list(control_points, f"{name}.control_points"))
    _validate_control_point_count(points, expected_count, name)
    return points


def _lerp_point(p: T, q: T, t: float) -> T:
    if t == 0.0:
        return p
    if t == 1.0:
        return q
    delta = q - p
    if delta.is_finite:
        result = p + delta * t
        if result.is_finite:
            return result
    # The direct subtraction or interpolation overflowed. Pre-scale absolute
    # coordinates before the local-origin interpolation.
    scale = _power_of_two_scale(_max_abs_coordinate((p, q)))
    scaled_p = p / scale
    scaled_q = q / scale
    result = (scaled_p + (scaled_q - scaled_p) * t) * scale
    if not result.is_finite:
        raise ValueError("Bézier curve point is not finite")
    return cast(T, result)


def _evaluate_bezier(control_points: Sequence[T], t: float) -> T:
    if t == 0.0:
        return control_points[0]
    if t == 1.0:
        return control_points[-1]
    origin = control_points[0]
    relative = [point - origin for point in control_points]
    if all(point.is_finite for point in relative):
        abs_scale = 1.0
        base = origin
        use_abs_scale = False
    else:
        # Pre-scale absolute coordinates when relative subtraction overflows.
        abs_scale = _power_of_two_scale(_max_abs_coordinate(control_points))
        base = origin / abs_scale
        relative = [point / abs_scale - base for point in control_points]
        use_abs_scale = True
    local_scale = _power_of_two_scale(_max_abs_coordinate(relative))
    work = [point / local_scale for point in relative]
    degree = len(work) - 1
    for level in range(degree):
        for index in range(degree - level):
            start = work[index]
            end = work[index + 1]
            work[index] = start + (end - start) * t
    local_result = work[0]
    if use_abs_scale:
        result = (base + local_result * local_scale) * abs_scale
    else:
        result = base + local_result * local_scale
    if not result.is_finite:
        raise ValueError("Bézier curve point is not finite")
    return cast(T, result)


def _interpolate_control_point(start: Vec3, control: Vec3, fraction: float) -> Vec3:
    result = start + (control - start) * fraction
    if result.is_finite:
        return result
    # Overflow fallback with a weighted sum.
    result = start * (1.0 - fraction) + control * fraction
    if not result.is_finite:
        raise ValueError("Bézier control point is not finite")
    return result


def _quadratic_to_cubic_points(
    points: tuple[Vec3, ...],
) -> tuple[Vec3, ...]:
    start, control, end = points
    fraction = 2.0 / 3.0
    control_1 = _interpolate_control_point(start, control, fraction)
    control_2 = _interpolate_control_point(end, control, fraction)
    return start, control_1, control_2, end


def quadratic_to_cubic_bezier(curve: Bezier3P) -> Bezier4P:
    """Convert a quadratic Bézier curve into a cubic Bézier curve.

    Args:
        curve: quadratic Bézier curve as :class:`Bezier3P` object

    Returns:
        cubic Bézier curve as :class:`Bezier4P` object

    Raises:
        TypeError: `curve` is not a Bézier curve or a control point has an
            invalid type.
        ValueError: `curve` has no three control points, a control point is
            not finite, or a computed control point is not finite.

    """
    points = _validate_curve(curve, 3, "curve")
    result = Bezier4P(_quadratic_to_cubic_points(points))
    _validate_curve(result, 4, "result")
    return result


def bezier_to_bspline(curves: Iterable[AnyBezier]) -> BSpline:
    """Convert quadratic and cubic Bézier curves into one cubic B-spline.

    The first control point of every curve after the first curve is removed.
    This behavior supports curves with a gap at the connection point. For good
    results, adjacent curves must have G1 continuity or better.

    Args:
        curves: iterable of quadratic or cubic Bézier curves

    Returns:
        cubic B-spline as :class:`BSpline` object

    Raises:
        TypeError: an item is not a Bézier curve or a control point has an
            invalid type.
        ValueError: no curves are given, a curve has no three or four control
            points, a control point is not finite, or a computed control point
            is not finite.

    """
    # Source: https://math.stackexchange.com/questions/2960974/convert-continuous-bezier-curve-to-b-spline
    bezier_curve_points: list[tuple[Vec3, ...]] = []
    for index, curve in enumerate(curves):
        points = _validate_curve(curve, (3, 4), f"curves[{index}]")
        if len(points) == 3:
            points = _quadratic_to_cubic_points(points)
        bezier_curve_points.append(points)
    if not bezier_curve_points:
        raise ValueError("one or more Bézier curves required")
    # Control points of the B-spline are the same as of the Bézier curves.
    # Remove duplicate control points at start and end of the curves.
    control_points = list(bezier_curve_points[0])
    for points in bezier_curve_points[1:]:
        control_points.extend(points[1:])
    knots = [0, 0, 0, 0]  # multiplicity of the 1st and last control point is 4
    n = len(bezier_curve_points)
    for k in range(1, n):
        knots.extend((k, k, k))  # multiplicity of the inner control points is 3
    knots.extend((n, n, n, n))
    return BSpline(control_points, order=4, knots=knots)


def _points_close_in_absolute_difference(a: Vec3, b: Vec3, tolerance: float) -> bool:
    dx = a.x - b.x
    dy = a.y - b.y
    dz = a.z - b.z
    return (
        math.isfinite(dx)
        and math.isfinite(dy)
        and math.isfinite(dz)
        and abs(dx) <= tolerance
        and abs(dy) <= tolerance
        and abs(dz) <= tolerance
    )


def _unit_tangent(start: Vec3, end: Vec3) -> Vec3 | None:
    dx = end.x - start.x
    dy = end.y - start.y
    dz = end.z - start.z
    if not (math.isfinite(dx) and math.isfinite(dy) and math.isfinite(dz)):
        scale = _power_of_two_scale(_max_abs_coordinate((start, end)))
        dx = end.x / scale - start.x / scale
        dy = end.y / scale - start.y / scale
        dz = end.z / scale - start.z / scale
    max_component = max(abs(dx), abs(dy), abs(dz))
    if max_component == 0.0 or not math.isfinite(max_component):
        return None
    normalized = Vec3(dx / max_component, dy / max_component, dz / max_component)
    magnitude = normalized.magnitude
    if magnitude == 0.0 or not math.isfinite(magnitude):
        return None
    result = normalized / magnitude
    if not result.is_finite:
        return None
    return result


def have_bezier_curves_g1_continuity(
    b1: AnyBezier, b2: AnyBezier, g1_tol: float = 1e-4
) -> bool:
    """Return ``True`` if two adjacent Bézier curves have G1 continuity.

    The end point of `b1` and the start point of `b2` must be equal within a
    distance of ``1e-12`` on each axis. This test does not depend on the
    coordinate scale. A degenerate end tangent or start tangent returns
    ``False``.

    Args:
        b1: first quadratic or cubic Bézier curve
        b2: second quadratic or cubic Bézier curve
        g1_tol: non-negative absolute tolerance for the tangent dot product
            error

    Returns:
        ``True`` if the curves have G1 continuity, otherwise ``False``

    Raises:
        TypeError: `b1` or `b2` is not a Bézier curve, `g1_tol` is not a real
            number, or a control point has an invalid type.
        ValueError: a curve has no three or four control points, a control
            point is not finite, or `g1_tol` is NaN, infinite, or negative.

    """
    tolerance = as_tolerance(g1_tol, "g1_tol")
    b1_points = _validate_curve(b1, (3, 4), "b1")
    b2_points = _validate_curve(b2, (3, 4), "b2")

    if not _points_close_in_absolute_difference(b1_points[-1], b2_points[0], ABS_TOL):
        return False  # start- and end point are not close enough

    te = _unit_tangent(b1_points[-2], b1_points[-1])
    if te is None:
        return False  # tangent calculation not possible

    ts = _unit_tangent(b2_points[0], b2_points[1])
    if ts is None:
        return False  # tangent calculation not possible

    dot = te.dot(ts)
    if not math.isfinite(dot):
        return False
    # 0 = normal; 1 = same direction; -1 = opposite direction
    return math.isclose(dot, 1.0, rel_tol=0.0, abs_tol=tolerance)


def reverse_bezier_curves(curves: list[AnyBezier]) -> list[AnyBezier]:
    """Reverse a sequence of Bézier curves.

    The function reverses the control points of each curve and reverses the
    order of the curves.

    Args:
        curves: iterable of quadratic or cubic Bézier curves

    Returns:
        list of reversed Bézier curves

    Raises:
        TypeError: an item is not a Bézier curve, has no ``reverse()``
            method, or a control point has an invalid type.
        ValueError: a curve has no three or four control points, a control
            point is not finite, or a reversed curve is not finite.

    """
    validated: list[tuple[AnyBezier, int]] = []
    for index, curve in enumerate(curves):
        points = _validate_curve(curve, (3, 4), f"curves[{index}]")
        if not callable(getattr(curve, "reverse", None)):
            raise TypeError(f"curves[{index}] must be a Bézier curve")
        validated.append((curve, len(points)))
    result: list[AnyBezier] = []
    for index, (curve, count) in enumerate(validated):
        reversed_curve = curve.reverse()
        _validate_curve(reversed_curve, count, f"curves[{index}].reverse()")
        result.append(reversed_curve)
    result.reverse()
    return result


def _validate_split_points(control_points: Iterable[UVec]) -> list[AnyVec]:
    raw_points = list(control_points)
    if len(raw_points) < 2:
        raise ValueError("2 or more control points required")
    if isinstance(raw_points[0], Vec2):
        if not all(isinstance(point, Vec2) for point in raw_points):
            raise TypeError(
                "control_points must contain only Vec2 or only Vec3 objects"
            )
        return list(as_vec2_list(raw_points, "control_points"))
    if isinstance(raw_points[0], Vec3):
        if not all(isinstance(point, Vec3) for point in raw_points):
            raise TypeError(
                "control_points must contain only Vec2 or only Vec3 objects"
            )
        return list(as_vec3_list(raw_points, "control_points"))
    raise TypeError("control_points must contain Vec2 or Vec3 objects")


def split_bezier(control_points: Sequence[T], t: float) -> tuple[list[T], list[T]]:
    """Split a Bézier curve at parameter `t`.

    The function returns the control points for two new Bézier curves of the
    same degree and vector type as the input curve. (source: `pomax-1`_)

    Args:
        control_points: control points of the Bézier curve as :class:`Vec2`
            or :class:`Vec3` objects. The sequence must contain only
            :class:`Vec2` objects or only :class:`Vec3` objects. A curve
            requires two or more points.
        t: parameter where to split the curve in the range [0, 1]

    Returns:
        tuple of left and right control point lists. Both lists contain
        :class:`Vec2` objects for 2D input and :class:`Vec3` objects for 3D
        input.

    Raises:
        TypeError: a control point has an invalid type, mixes 2D and 3D
            points, or `t` is not a real number.
        ValueError: fewer than two control points are given, a control point
            is not finite, `t` is NaN or infinite, or `t` is outside the
            range [0, 1].

    .. _pomax-1: https://pomax.github.io/bezierinfo/#splitting

    """
    t_value = as_float(t, "t")
    if t_value < 0.0 or t_value > 1.0:
        raise ValueError("parameter `t` must be in range [0, 1]")
    points = _validate_split_points(control_points)
    degree = len(points) - 1
    work = list(points)
    left = [work[0]]
    right = [work[degree]]
    for level in range(1, degree + 1):
        last = degree - level
        for index in range(last + 1):
            work[index] = _lerp_point(work[index], work[index + 1], t_value)
        left.append(work[0])
        right.append(work[last])
    return cast(tuple[list[T], list[T]], (left, right))


def quadratic_bezier_from_3p(p1: UVec, p2: UVec, p3: UVec) -> Bezier3P:
    """Return a quadratic Bézier curve from three points.

    The curve starts at `p1`, passes through `p2` and ends at `p3`.
    If `p1 == p2` or `p2 == p3`, the curve is degenerate and uses `p2` as
    control point. (source: `pomax-2`_)

    Args:
        p1: start point
        p2: point on the curve
        p3: end point

    Returns:
        quadratic Bézier curve as :class:`Bezier3P` object

    Raises:
        TypeError: a point has an invalid type.
        ValueError: a point is not finite or the computed control point is
            not finite.

    .. _pomax-2: https://pomax.github.io/bezierinfo/#pointcurves

    """
    s = as_vec3(p1, "p1")
    b = as_vec3(p2, "p2")
    e = as_vec3(p3, "p3")
    scale = _power_of_two_scale(_max_abs_coordinate((s, b, e)))
    local_s = s / scale
    local_b = b / scale
    local_e = e / scale
    vector_s = local_s - local_b
    vector_e = local_e - local_b
    distance_s = vector_s.magnitude
    distance_e = vector_e.magnitude
    if distance_s == 0.0 or distance_e == 0.0:
        control = b
    else:
        unit_s = vector_s.normalize()
        unit_e = vector_e.normalize()
        if not (unit_s.is_finite and unit_e.is_finite):
            raise ValueError("Bézier control point is not finite")
        local_control = local_b - (unit_s * distance_e + unit_e * distance_s) * 0.5
        if not local_control.is_finite:
            raise ValueError("Bézier control point is not finite")
        control = local_control * scale
        if not control.is_finite:
            raise ValueError("Bézier control point is not finite")
    result = Bezier3P((s, control, e))
    _validate_curve(result, 3, "result")
    return result


def cubic_bezier_from_3p(p1: UVec, p2: UVec, p3: UVec) -> Bezier4P:
    """Return a cubic Bézier curve from three points.

    The curve starts at `p1`, passes through `p2` and ends at `p3`.
    Degenerate input follows :func:`quadratic_bezier_from_3p`.
    (source: `pomax-2`_)

    Args:
        p1: start point
        p2: point on the curve
        p3: end point

    Returns:
        cubic Bézier curve as :class:`Bezier4P` object

    Raises:
        TypeError: a point has an invalid type.
        ValueError: a point is not finite or a computed control point is not
            finite.

    .. _pomax-2: https://pomax.github.io/bezierinfo/#pointcurves

    """
    quadratic = quadratic_bezier_from_3p(p1, p2, p3)
    return quadratic_to_cubic_bezier(quadratic)


def _scaled_axis_values(values: Sequence[float]) -> list[float]:
    scale = _power_of_two_scale(max(abs(value) for value in values))
    return [value / scale for value in values]


def _adjacent_differences(values: Sequence[float]) -> list[float]:
    return [values[index + 1] - values[index] for index in range(len(values) - 1)]


def _cubic_derivative_coefficients(
    values: Sequence[float],
) -> tuple[float, float, float]:
    for source in (values, _scaled_axis_values(values)):
        differences = _adjacent_differences(source)
        if not all(math.isfinite(value) for value in differences):
            continue
        d0, d1, d2 = differences
        a = d0 - 2.0 * d1 + d2
        b = 2.0 * (d1 - d0)
        c = d0
        if all(math.isfinite(value) for value in (a, b, c)):
            return a, b, c
    raise ValueError("Bézier curve derivative is not finite")


def _quadratic_derivative_coefficients(
    values: Sequence[float],
) -> tuple[float, float]:
    for source in (values, _scaled_axis_values(values)):
        differences = _adjacent_differences(source)
        if not all(math.isfinite(value) for value in differences):
            continue
        d0, d1 = differences
        a = d1 - d0
        b = d0
        if math.isfinite(a) and math.isfinite(b):
            return a, b
    raise ValueError("Bézier curve derivative is not finite")


def _valid_unit_interval_roots(
    roots: Iterable[float],
) -> list[float]:
    return [root for root in roots if math.isfinite(root) and 0.0 < root < 1.0]


def _linear_roots(a: float, b: float, abs_tol: float) -> list[float]:
    scale = max(abs(a), abs(b))
    if scale == 0.0:
        return []
    a /= scale
    b /= scale
    if abs(a) < abs_tol or a == 0.0:
        return []
    return _valid_unit_interval_roots((-b / a,))


def _quadratic_roots(a: float, b: float, c: float, abs_tol: float) -> list[float]:
    scale = max(abs(a), abs(b), abs(c))
    if scale == 0.0:
        return []
    a /= scale
    b /= scale
    c /= scale
    if abs(a) < abs_tol or a == 0.0:
        if abs(b) < abs_tol or b == 0.0:
            return []
        return _valid_unit_interval_roots((-c / b,))
    discriminant = b * b - 4.0 * a * c
    if discriminant < 0.0:
        roundoff = 8.0 * _MACHINE_EPSILON * max(abs(b * b), abs(4.0 * a * c))
        if discriminant >= -roundoff:
            discriminant = 0.0
        else:
            return []
    sqrt_discriminant = math.sqrt(discriminant)
    if sqrt_discriminant == 0.0:
        return _valid_unit_interval_roots((-b / (2.0 * a),))
    q = -0.5 * (b + math.copysign(sqrt_discriminant, b))
    return _valid_unit_interval_roots((q / a, c / q))


def _bbox_from_roots(
    control_points: Sequence[Vec3], roots: Iterable[float]
) -> BoundingBox:
    points = [control_points[0], control_points[-1]]
    for t in roots:
        point = _evaluate_bezier(control_points, t)
        if not point.is_finite:
            raise ValueError("Bézier curve point is not finite")
        points.append(point)
    return BoundingBox(points)


def cubic_bezier_bbox(curve: Bezier4P, *, abs_tol=1e-12) -> BoundingBox:
    """Return the bounding box of a cubic Bézier curve.

    The curve requires exactly four control points. The function translates
    each axis to a local origin before it forms the derivative coefficients.
    It normalizes coefficients before it applies `abs_tol` and calculates the
    roots.

    Args:
        curve: cubic Bézier curve as :class:`Bezier4P` object
        abs_tol: non-negative tolerance for normalized derivative coefficients

    Returns:
        bounding box as :class:`BoundingBox` object

    Raises:
        TypeError: `curve` is not a Bézier curve, `abs_tol` is not a real
            number, or a control point has an invalid type.
        ValueError: `curve` has no four control points, a control point is
            not finite, `abs_tol` is NaN, infinite, or negative, or a curve
            point is not finite.

    """
    tolerance = as_tolerance(abs_tol, "abs_tol")
    control_points = _validate_curve(curve, 4, "curve")
    roots: list[float] = []
    for values in (
        tuple(point.x for point in control_points),
        tuple(point.y for point in control_points),
        tuple(point.z for point in control_points),
    ):
        a, b, c = _cubic_derivative_coefficients(values)
        roots.extend(_quadratic_roots(a, b, c, tolerance))
    return _bbox_from_roots(control_points, roots)


def quadratic_bezier_bbox(curve: Bezier3P, *, abs_tol=1e-12) -> BoundingBox:
    """Return the bounding box of a quadratic Bézier curve.

    The curve requires exactly three control points. The function translates
    each axis to a local origin before it forms the linear derivative
    coefficients. It normalizes coefficients before it applies `abs_tol` and
    calculates the roots.

    Args:
        curve: quadratic Bézier curve as :class:`Bezier3P` object
        abs_tol: non-negative tolerance for normalized derivative coefficients

    Returns:
        bounding box as :class:`BoundingBox` object

    Raises:
        TypeError: `curve` is not a Bézier curve, `abs_tol` is not a real
            number, or a control point has an invalid type.
        ValueError: `curve` has no three control points, a control point is
            not finite, `abs_tol` is NaN, infinite, or negative, or a curve
            point is not finite.

    """
    tolerance = as_tolerance(abs_tol, "abs_tol")
    control_points = _validate_curve(curve, 3, "curve")
    roots: list[float] = []
    for values in (
        tuple(point.x for point in control_points),
        tuple(point.y for point in control_points),
        tuple(point.z for point in control_points),
    ):
        a, b = _quadratic_derivative_coefficients(values)
        roots.extend(_linear_roots(a, b, tolerance))
    return _bbox_from_roots(control_points, roots)


def _bezier4poly(a: float, b: float, c: float, d: float):
    a3 = a * 3.0
    b3 = b * 3.0
    c3 = c * 3.0
    return -a + b3 - c3 + d, a3 - b * 6.0 + c3, -a3 + b3, a


def _relative_points_2d(origin: Vec2, points: Sequence[Vec2]) -> list[Vec2]:
    relative = [point - origin for point in points]
    if all(point.is_finite for point in relative):
        return relative
    # The subtraction overflowed. Pre-scale the absolute coordinates first.
    scale = _power_of_two_scale(_max_abs_coordinate((origin, *points)))
    scaled_origin = origin / scale
    return [point / scale - scaled_origin for point in points]


def _normalize_direction_2d(vector: Vec2) -> Vec2:
    scale = _power_of_two_scale(max(abs(vector.x), abs(vector.y)))
    return vector / scale


def _normalize_points_2d(points: Sequence[Vec2]) -> list[Vec2]:
    if not points:
        return []
    scale = _power_of_two_scale(_max_abs_coordinate(points))
    return [point / scale for point in points]


def _intersection_params_2d(
    p0: Vec2, p1: Vec2, control_points: Sequence[Vec2]
) -> list[float]:
    if p0.x == p1.x and p0.y == p1.y:
        raise ValueError("ray direction must not be zero")
    ray_vector = _relative_points_2d(p0, (p1,))[0]
    if ray_vector.x == 0.0 and ray_vector.y == 0.0:
        raise ValueError("ray direction must not be zero")
    ray = _normalize_direction_2d(ray_vector)
    local_points = _normalize_points_2d(_relative_points_2d(p0, control_points))
    c0, c1, c2, c3 = local_points
    bx = _bezier4poly(c0.x, c1.x, c2.x, c3.x)
    by = _bezier4poly(c0.y, c1.y, c2.y, c3.y)
    coefficients = [ray.y * bx[index] - ray.x * by[index] for index in range(4)]
    scale = max(abs(value) for value in coefficients)
    if scale == 0.0:
        return [0.0]
    coefficients = [value / scale for value in coefficients]
    return _intersection_roots(coefficients)


def _intersection_roots(coefficients: Sequence[float]) -> list[float]:
    roots = cubic_equation(*coefficients)
    coefficient_scale = math.fsum(abs(value) for value in coefficients)
    residual_tol = 64.0 * _MACHINE_EPSILON * coefficient_scale
    has_start = abs(coefficients[3]) <= residual_tol
    has_end = abs(math.fsum(coefficients)) <= residual_tol
    snap_tol = 64.0 * _MACHINE_EPSILON
    result: list[float] = []
    has_start_root = False
    has_end_root = False
    for root in roots:
        if not math.isfinite(root):
            continue
        if root < 0.0:
            if has_start and root >= -snap_tol:
                root = 0.0
            else:
                continue
        elif root > 1.0:
            if has_end and root <= 1.0 + snap_tol:
                root = 1.0
            else:
                continue
        elif has_start and root <= snap_tol:
            root = 0.0
        elif has_end and root >= 1.0 - snap_tol:
            root = 1.0
        result.append(root)
        if root == 0.0:
            has_start_root = True
        elif root == 1.0:
            has_end_root = True
    if has_start and not has_start_root:
        result.append(0.0)
    if has_end and not has_end_root:
        result.append(1.0)
    return sorted(result)


# noinspection PyPep8Naming
def intersection_params_ray_cubic_bezier(
    p0: AnyVec, p1: AnyVec, cp: Sequence[AnyVec]
) -> list[float]:
    """Return curve parameters of intersections between a ray and a cubic
    Bézier curve.

    The function uses the xy-plane and ignores the z-axis of all points,
    including non-finite z coordinates. The ray starts at `p0` and points
    towards `p1`. The cubic Bézier curve is defined by four control points
    `cp`. The result is sorted by curve parameter. A tangency point can
    appear more than once in the result.

    Args:
        p0: start point of the ray
        p1: direction point of the ray, must differ from `p0`
        cp: four control points of the cubic Bézier curve

    Returns:
        sorted list of curve parameters in the range [0, 1]

    Raises:
        TypeError: a point has an invalid type.
        ValueError: an x or y coordinate is not finite, `p0` equals `p1`, or
            `cp` does not contain exactly four points.

    """
    start = as_vec2(p0, "p0")
    direction_point = as_vec2(p1, "p1")
    control_points = as_vec2_list(cp, "cp")
    if len(control_points) != 4:
        raise ValueError("cp must have 4 control points")
    return _intersection_params_2d(start, direction_point, control_points)


def intersection_ray_cubic_bezier_2d(
    p0: UVec,
    p1: UVec,
    curve: Bezier4P,
) -> Sequence[Vec2]:
    """Return intersection points between a ray and a cubic Bézier curve.

    The function uses the xy-plane and ignores the z-axis of all points,
    including non-finite z coordinates. The ray starts at `p0` and points
    towards `p1`. The cubic Bézier curve is defined by `curve`. The result is
    sorted from curve start to curve end. A tangency point can appear more
    than once in the result.

    Args:
        p0: start point of the ray
        p1: direction point of the ray, must differ from `p0`
        curve: cubic Bézier curve as :class:`Bezier4P` object

    Returns:
        tuple of 0-3 intersection points as :class:`Vec2` objects

    Raises:
        TypeError: a point has an invalid type, `curve` is not a Bézier curve,
            or a control point has an invalid type.
        ValueError: an x or y coordinate is not finite, `p0` equals `p1`, or
            `curve` has no four control points.

    """
    start = as_vec2(p0, "p0")
    direction_point = as_vec2(p1, "p1")
    control_points = _validate_curve_2d(curve, 4, "curve")
    params = _intersection_params_2d(start, direction_point, control_points)
    return Vec2.tuple(_evaluate_bezier(control_points, t) for t in params)
