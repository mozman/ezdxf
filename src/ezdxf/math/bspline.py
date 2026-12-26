# Copyright (c) 2012-2025, Manfred Moitzi
# License: MIT License
"""
B-Splines
=========

https://www.cl.cam.ac.uk/teaching/2000/AGraphHCI/SMEG/node4.html

Rational B-splines
==================

https://www.cl.cam.ac.uk/teaching/2000/AGraphHCI/SMEG/node5.html:

"The NURBS Book" by Les Piegl and Wayne Tiller

https://books.google.at/books/about/The_NURBS_Book.html?id=7dqY5dyAwWkC&redir_esc=y

"""
from __future__ import annotations
from typing import (
    Iterable,
    Iterator,
    Sequence,
    TYPE_CHECKING,
    Optional,
    Any,
    no_type_check,
)
import bisect
import math
import operator
import numpy as np

from ezdxf.math import (
    Vec3,
    UVec,
    NULLVEC,
    Basis,
    Evaluator,
    create_t_vector,
    estimate_end_tangent_magnitude,
    arc_angle_span_deg,
)
from .bbox import BoundingBox
from .typesafe import as_float, as_float_list, as_tolerance
from .typesafe_vectors import as_vec3, as_vec3_list, as_non_null_vec3
from ._local_mapping import localize_points
from ezdxf.math import linalg
from ezdxf.lldxf.const import DXFValueError

if TYPE_CHECKING:
    from ezdxf.math import (
        ConstructionArc,
        ConstructionEllipse,
        Matrix44,
        Bezier4P,
    )


__all__ = [
    # High level functions:
    "fit_points_to_cad_cv",
    "global_bspline_interpolation",
    "local_cubic_bspline_interpolation",
    "rational_bspline_from_arc",
    "rational_bspline_from_ellipse",
    "fit_points_to_cubic_bezier",
    "open_uniform_bspline",
    "closed_uniform_bspline",
    # B-spline representation with derivatives support:
    "BSpline",
    # Low level interpolation function:
    "unconstrained_global_bspline_interpolation",
    "global_bspline_interpolation_end_tangents",
    "cad_fit_point_interpolation",
    "global_bspline_interpolation_first_derivatives",
    "local_cubic_bspline_interpolation_from_tangents",
    # Low level knot parametrization functions:
    "knots_from_parametrization",
    "averaged_knots_unconstrained",
    "averaged_knots_constrained",
    "natural_knots_unconstrained",
    "natural_knots_constrained",
    "double_knots",
    # Low level knot function:
    "required_knot_values",
    "uniform_knot_vector",
    "open_uniform_knot_vector",
    "required_fit_points",
    "required_control_points",
    "round_knots",
]


MAX_SPLINE_ORDER = 12
_MAX_FLATTENING_DEPTH = 1000
_MAX_SEGMENTS = 1_000_000


def _as_int(value: Any, name: str) -> int:
    """Returns `value` as an integer by the :func:`operator.index` protocol."""
    try:
        return operator.index(value)
    except TypeError:
        raise TypeError(f"{name} must be an integer") from None


def _validate_order(value: Any, name: str = "order") -> int:
    """Returns a validated spline order in the range [2, 12]."""
    order = _as_int(value, name)
    if order < 2 or order > MAX_SPLINE_ORDER:
        raise ValueError(f"{name} must be in the range [2, {MAX_SPLINE_ORDER}]")
    return order


def _validate_degree(value: Any, name: str = "degree") -> int:
    """Returns a validated spline degree in the range [1, 11]."""
    degree = _as_int(value, name)
    if degree < 1 or degree >= MAX_SPLINE_ORDER:
        raise ValueError(f"{name} must be in the range [1, {MAX_SPLINE_ORDER - 1}]")
    return degree


def _validate_bounded_count(
    value: Any, name: str = "segments", minimum: int = 1
) -> int:
    """Returns an integer in the range [`minimum`, 1000000]."""
    count = _as_int(value, name)
    if count < minimum:
        raise ValueError(f"{name} must be >= {minimum}")
    if count > _MAX_SEGMENTS:
        raise ValueError(f"{name} must be <= {_MAX_SEGMENTS}")
    return count


def _validate_t_vector(t: Iterable[float], expected_length: int) -> list[float]:
    """Returns a finite, normalized and strictly increasing parameter vector."""
    if isinstance(t, (str, bytes, bytearray, memoryview)):
        raise TypeError("invalid float sequence")
    values = as_float_list(t)
    if len(values) != expected_length:
        raise ValueError(
            f"{expected_length} parametrization values required, got {len(values)}."
        )
    if len(values) < 2:
        raise ValueError("at least two parametrization values required")
    if values[0] != 0.0 or not math.isclose(values[-1], 1.0):
        raise ValueError("Parametrization vector t has to be normalized.")
    previous = values[0]
    for value in values[1:]:
        if value <= previous:
            raise ValueError("Parametrization vector t must be strictly increasing.")
        previous = value
    return values


def _validate_fit_points(
    fit_points: Iterable[UVec],
    *,
    min_count: int = 2,
    name: str = "fit_points",
    distinct_consecutive: bool = False,
) -> list[Vec3]:
    """Returns validated fit points and rejects all-coincident point sets."""
    points = as_vec3_list(fit_points, name)
    if len(points) < min_count:
        raise ValueError(f"{min_count} or more points required")
    if len(points) > 1 and all(point == points[0] for point in points[1:]):
        raise ValueError(f"{name} must not all coincide")
    if distinct_consecutive and any(p0 == p1 for p0, p1 in zip(points, points[1:])):
        raise ValueError("consecutive fit points must be distinct")
    return points


def _knot_tolerance(knots: Sequence[float]) -> float:
    """Returns a scale-aware absolute tolerance for knot comparisons."""
    first = float(knots[0])
    last = float(knots[-1])
    span = last - first
    if not math.isfinite(span):
        span = max(abs(first), abs(last))
    return span * 1e-12


def _is_equal_knot(a: float, b: float, tolerance: float) -> bool:
    """Returns ``True`` if two knot values differ by `tolerance` at most."""
    return abs(a - b) <= tolerance


def _spline_domain(spline: BSpline) -> tuple[float, float]:
    """Returns the active parameter domain of `spline` as a tuple."""
    knots = spline.knots()
    return float(knots[spline.order - 1]), float(knots[spline.count])


def _point_line_distance(point: Vec3, start: Vec3, end: Vec3) -> float:
    """Returns the distance from `point` to the line through `start` and `end`."""
    local_points, mapping = localize_points((start, end, point))
    s_point, e_point, p_point = local_points
    line = e_point - s_point
    offset = p_point - s_point
    length = line.magnitude
    if length == 0.0:
        local_distance = offset.magnitude
    else:
        local_distance = offset.cross(line).magnitude / length
    result = local_distance * mapping.local_scale
    if mapping.world_scale != 1.0:
        result = result * mapping.world_scale
    if not math.isfinite(result):
        raise ValueError("distance calculation is not finite")
    return result


def _create_validated_t_vector(fit_points: Sequence[Vec3], method: str) -> list[float]:
    """Returns a finite parameter vector for the given fit points."""
    values = as_float_list(create_t_vector(list(fit_points), method))
    if len(values) != len(fit_points):
        raise ValueError(
            "fit points are degenerate or too close together to create "
            "a parameter vector"
        )
    return values


def fit_points_to_cad_cv(
    fit_points: Iterable[UVec],
    tangents: Optional[Iterable[UVec]] = None,
) -> BSpline:
    """Returns a cubic :class:`BSpline` from fit points as close as possible
    to common CAD applications like BricsCAD.

    There exist infinite numerical correct solution for this setup, but some
    facts are known:

    - CAD applications use the global curve interpolation with start- and end
      derivatives if the end tangents are defined otherwise the equation system will
      be completed by setting the second derivatives of the start and end point to 0,
      for more information read this answer on stackoverflow: https://stackoverflow.com/a/74863330/6162864
    - The degree of the B-spline is always 3 regardless which degree is stored in the
      SPLINE entity, this is only valid for B-splines defined by fit points
    - Knot parametrization method is "chord"
    - Knot distribution is "natural"

    Args:
        fit_points: points the spline passes through
        tangents: optional start- and end tangent directions

    Raises:
        TypeError: an argument has an invalid type
        ValueError: an argument has an invalid value, consecutive fit points
            are equal, or all fit points coincide

    """
    # See also Spline class in ezdxf/entities/spline.py:
    points = _validate_fit_points(fit_points, distinct_consecutive=True)

    if tangents is None:
        control_points, knots = cad_fit_point_interpolation(points)
        return BSpline(control_points, order=4, knots=knots)
    tangent_vectors = as_vec3_list(tangents, "tangents")
    if len(tangent_vectors) != 2:
        raise ValueError("two tangents as start- and end tangent required")
    start_direction = as_non_null_vec3(tangent_vectors[0], "tangents")
    end_direction = as_non_null_vec3(tangent_vectors[1], "tangents")
    local_points, mapping = localize_points(points)
    m1, m2 = estimate_end_tangent_magnitude(local_points, method="chord")
    if m1 == 0.0 or m2 == 0.0:
        raise ValueError("fit points must not all coincide")
    m1 = mapping.scalar_to_world(m1, "tangent magnitude is not finite")
    m2 = mapping.scalar_to_world(m2, "tangent magnitude is not finite")
    start_tangent = start_direction.normalize(m1)
    end_tangent = end_direction.normalize(m2)

    return global_bspline_interpolation(
        points,
        degree=3,
        tangents=(start_tangent, end_tangent),
        method="chord",
    )


def fit_points_to_cubic_bezier(fit_points: Iterable[UVec]) -> BSpline:
    """Returns a cubic :class:`BSpline` from fit points **without** end
    tangents.

    This function uses the cubic Bèzier interpolation to create multiple Bèzier
    curves and combine them into a single B-spline, this works for short simple
    splines better than the :func:`fit_points_to_cad_cv`, but is worse
    for longer and more complex splines.

    Args:
        fit_points: points the spline passes through

    Raises:
        TypeError: `fit_points` is not an iterable of points
        ValueError: fewer than two points are given, a point is non-finite,
            or all points coincide

    """
    points = _validate_fit_points(fit_points)

    from ezdxf.math import cubic_bezier_interpolation, bezier_to_bspline

    bezier_curves = cubic_bezier_interpolation(points)
    return bezier_to_bspline(bezier_curves)


def global_bspline_interpolation(
    fit_points: Iterable[UVec],
    degree: int = 3,
    tangents: Optional[Iterable[UVec]] = None,
    method: str = "chord",
) -> BSpline:
    """`B-spline`_ interpolation by the `Global Curve Interpolation`_.
    Given are the fit points and the degree of the B-spline.
    The function provides 3 methods for generating the parameter vector t:

    - "uniform": creates a uniform t vector, from 0 to 1 evenly spaced, see
      `uniform`_ method
    - "chord", "distance": creates a t vector with values proportional to the
      fit point distances, see `chord length`_ method
    - "centripetal", "sqrt_chord": creates a t vector with values proportional
      to the fit point sqrt(distances), see `centripetal`_ method
    - "arc": creates a t vector with values proportional to the arc length
      between fit points.

    It is possible to constraint the curve by tangents, by start- and end
    tangent if only two tangents are given or by one tangent for each fit point.

    If tangents are given, they represent 1st derivatives. Scale them when
    they are unit vectors. If only start- and end tangents are given, the
    function :func:`~ezdxf.math.estimate_end_tangent_magnitude` helps with an
    educated guess. If all tangents are given, scaling by chord length is a
    reasonable choice (Piegl & Tiller).

    Args:
        fit_points: fit points of B-spline, as list of :class:`Vec3` compatible
            objects
        tangents: if only two vectors are given, take the first and the last
            vector as start- and end tangent constraints or if for all fit
            points a tangent is given use all tangents as interpolation
            constraints (optional)
        degree: integer degree of the B-spline in the range [1, 11]
        method: calculation method for parameter vector t

    Returns:
        :class:`BSpline`

    Raises:
        TypeError: an argument has an invalid type
        ValueError: an argument has an invalid value, fewer fit points than
            required are given, consecutive fit points are equal, or all fit
            points coincide

    """
    _fit_points = _validate_fit_points(fit_points, distinct_consecutive=True)
    degree = _validate_degree(degree)
    count = len(_fit_points)
    order: int = degree + 1
    _tangents: Optional[list[Vec3]] = None

    if tangents is not None:
        _tangents = as_vec3_list(tangents, "tangents")
        if len(_tangents) == 2:
            # Two control points for the end tangent constraints are added.
            count += 2
        elif len(_tangents) != len(_fit_points):
            raise ValueError(
                "Invalid count of tangents, two tangents as start- and end "
                "tangent constrains or one tangent for each fit point."
            )
        else:
            count *= 2
    if order > count:
        raise ValueError(f"More fit points required for degree {degree}")

    t_vector = _create_validated_t_vector(_fit_points, method)
    # natural knot generation for uneven degrees else averaged
    knot_generation_method = "natural" if degree % 2 else "average"
    if _tangents is not None:
        if len(_tangents) == 2:
            control_points, knots = global_bspline_interpolation_end_tangents(
                _fit_points,
                _tangents[0],
                _tangents[1],
                degree,
                t_vector,
                knot_generation_method,
            )
        else:
            (
                control_points,
                knots,
            ) = global_bspline_interpolation_first_derivatives(
                _fit_points, _tangents, degree, t_vector
            )
    else:
        control_points, knots = unconstrained_global_bspline_interpolation(
            _fit_points, degree, t_vector, knot_generation_method
        )
    bspline = BSpline(control_points, order=order, knots=knots)
    return bspline


def local_cubic_bspline_interpolation(
    fit_points: Iterable[UVec],
    method: str = "5-points",
    tangents: Optional[Iterable[UVec]] = None,
) -> BSpline:
    """`B-spline`_ interpolation by 'Local Cubic Curve Interpolation', which
    creates B-spline from fit points and estimated tangent direction at start-,
    end- and passing points.

    Source: Piegl & Tiller: "The NURBS Book" - chapter 9.3.4

    Available tangent estimation methods:

    - "3-points": 3 point interpolation
    - "5-points": 5 point interpolation
    - "bezier": cubic bezier curve interpolation
    - "diff": finite difference

    or pass pre-calculated tangents, which overrides tangent estimation. The
    function normalizes finite non-null tangents to unit vectors.

    Args:
        fit_points: all B-spline fit points as :class:`Vec3` compatible objects
        method: tangent estimation method
        tangents: tangents as :class:`Vec3` compatible objects (optional)

    Returns:
        :class:`BSpline`

    Raises:
        TypeError: an argument has an invalid type
        ValueError: an argument has an invalid value, fewer than three fit
            points are given, tangents are null vectors, consecutive fit
            points are equal, or all fit points coincide

    """
    from .parametrize import estimate_tangents

    _fit_points = _validate_fit_points(
        fit_points, min_count=3, distinct_consecutive=True
    )
    _validate_tangent_method(method)
    if tangents is not None:
        _tangents = as_vec3_list(tangents, "tangents")
        if len(_tangents) != len(_fit_points):
            raise ValueError("invalid tangent count")
    else:
        local_points, _ = localize_points(_fit_points)
        _tangents = estimate_tangents(local_points, method)
    control_points, knots = local_cubic_bspline_interpolation_from_tangents(
        _fit_points, _tangents
    )
    return BSpline(control_points, order=4, knots=knots)


def _validate_tangent_method(method: Any) -> None:
    if not isinstance(method, str):
        raise TypeError("method must be a string")
    name = method.lower()
    if not (
        name.startswith("bez")
        or name.startswith("3-p")
        or name.startswith("5-p")
        or name.startswith("dif")
    ):
        raise ValueError(f"Unknown method: {name}")


def required_knot_values(count: int, order: int) -> int:
    """Returns the count of required knot-values for a B-spline of `order` and
    `count` control points.

    Args:
        count: count of control points, in text-books referred as "n + 1"
        order: order of B-Spline, in text-books referred as "k"

    Relationship:

    "p" is the degree of the B-spline, text-book notation.

    - k = p + 1
    - 2 ≤ k ≤ n + 1

    """
    k = _as_int(order, "order")
    n = _as_int(count, "count") - 1
    p = k - 1
    if not (2 <= k <= (n + 1)):
        raise DXFValueError("Invalid count/order combination")
    # n + p + 2 = count + order
    return n + p + 2


def required_fit_points(order: int, tangents=True) -> int:
    """Returns the count of required fit points to calculate the spline
    control points.

    Args:
        order: spline order (degree + 1)
        tangents: start- and end tangent are given or estimated

    """
    order = _as_int(order, "order")
    if tangents:
        # If tangents are given or estimated two points for start- and end
        # tangent will be added automatically for the global bspline
        # interpolation. see function fit_points_to_cad_cv()
        order -= 2
    # required condition: order > count, see global_bspline_interpolation()
    return max(order, 2)


def required_control_points(order: int) -> int:
    """Returns the required count of control points for a valid B-spline.

    Args:
        order: spline order (degree + 1)

    Required condition: 2 <= order <= count, therefore:  count >= order

    """
    return max(_as_int(order, "order"), 2)


def normalize_knots(knots: Sequence[float]) -> list[float]:
    """Returns a knot vector normalized to the range [0, 1].

    Args:
        knots: sequence of finite, non-decreasing knot values with a positive
            span

    Returns:
        list of normalized knot values

    Raises:
        TypeError: `knots` is not an iterable of real numbers
        ValueError: `knots` has fewer than two values, contains non-finite
            values, is decreasing, or has no positive span

    """
    values = as_float_list(knots)
    if len(values) < 2:
        raise ValueError("at least two knot values required")
    previous = values[0]
    for value in values[1:]:
        if value < previous:
            raise ValueError("knots must be non-decreasing")
        previous = value
    min_val = values[0]
    max_val = values[-1]
    span = max_val - min_val
    if not math.isfinite(span):
        raise ValueError("knot vector span is not finite")
    if span <= 0.0:
        raise ValueError("knot vector must have a positive span")
    result = [(v - min_val) / span for v in values]
    if not all(math.isfinite(v) for v in result):
        raise ValueError("normalized knot values must be finite")
    return result


def _validate_knot_count_order(count: Any, order: Any) -> tuple[int, int]:
    count_value = _as_int(count, "count")
    order_value = _validate_order(order)
    if count_value < 1:
        raise ValueError("count must be >= 1")
    return count_value, order_value


def uniform_knot_vector(count: int, order: int, normalize=False) -> list[float]:
    """Returns a uniform knot vector for a B-spline of `order` and `count`
    control points.

    `order` = degree + 1

    Args:
        count: positive count of control points
        order: spline order in the range [2, 12]
        normalize: normalize values in range [0, 1] if ``True``

    Raises:
        TypeError: `count` or `order` is not an integer
        ValueError: `count` or `order` is outside the valid range

    """
    count, order = _validate_knot_count_order(count, order)
    if normalize:
        max_value = float(count + order - 1)
    else:
        max_value = 1.0
    return [knot_value / max_value for knot_value in range(count + order)]


def open_uniform_knot_vector(count: int, order: int, normalize=False) -> list[float]:
    """Returns an open (clamped) uniform knot vector for a B-spline of `order`
    and `count` control points.

    `order` = degree + 1

    Args:
        count: count of control points, must be >= `order`
        order: spline order in the range [2, 12]
        normalize: normalize values in range [0, 1] if ``True``

    Raises:
        TypeError: `count` or `order` is not an integer
        ValueError: `count` or `order` is outside the valid range

    """
    count, order = _validate_knot_count_order(count, order)
    if count < order:
        raise ValueError("count must be >= order")
    k = count - order
    if normalize:
        max_value = float(count - order + 1)
        tail = [1.0] * order
    else:
        max_value = 1.0
        tail = [1.0 + k] * order

    knots = [0.0] * order
    knots.extend((1.0 + v) / max_value for v in range(k))
    knots.extend(tail)
    return knots


def _validate_knot_helper_args(
    n: Any, p: Any, t: Iterable[float], t_offset: int, min_degree: int = 1
) -> tuple[int, int, list[float]]:
    n_value = _as_int(n, "n")
    p_value = _as_int(p, "p")
    if p_value < min_degree or p_value >= MAX_SPLINE_ORDER or p_value > n_value:
        raise ValueError("Invalid n/p combination, more fit points required.")
    expected_length = n_value + t_offset
    if expected_length < 2:
        raise ValueError("Invalid n/p combination, more fit points required.")
    values = _validate_t_vector(t, expected_length)
    return n_value, p_value, values


def knots_from_parametrization(
    n: int, p: int, t: Iterable[float], method="average", constrained=False
) -> list[float]:
    """Returns a 'clamped' knot vector for B-splines. All knot values are
    normalized in the range [0, 1].

    Args:
        n: count fit points - 1
        p: degree of spline
        t: parametrization vector, length(t_vector) == n, normalized [0, 1]
        method: "average", "natural"
        constrained: ``True`` for B-spline constrained by end derivatives

    Returns:
        List of n+p+2 knot values as floats

    Raises:
        TypeError: an argument has an invalid type
        ValueError: `t` is not finite, normalized, or strictly increasing,
            or the knot generation method is unknown
        DXFValueError: the `n`/`p` combination is invalid

    """
    n = _as_int(n, "n")
    p = _as_int(p, "p")
    order = p + 1
    if order < 2 or order > MAX_SPLINE_ORDER or order > (n + 1):
        raise DXFValueError("Invalid n/p combination, more fit points required.")

    expected_length = n - 1 if constrained else n + 1
    if expected_length < 2:
        raise ValueError("Invalid n/p combination, more fit points required.")
    t = _validate_t_vector(t, expected_length)

    if method == "average":
        return (
            averaged_knots_constrained(n, p, t)
            if constrained
            else averaged_knots_unconstrained(n, p, t)
        )
    elif method == "natural":
        return (
            natural_knots_constrained(n, p, t)
            if constrained
            else natural_knots_unconstrained(n, p, t)
        )
    else:
        raise ValueError(f"Unknown knot generation method: {method}")


def averaged_knots_unconstrained(n: int, p: int, t: Sequence[float]) -> list[float]:
    """Returns an averaged knot vector from parametrization vector `t` for an
    unconstrained B-spline.

    Args:
        n: count of control points - 1
        p: degree
        t: parametrization vector, normalized to [0, 1]

    Raises:
        TypeError: an argument has an invalid type
        ValueError: an argument has an invalid value or `t` is not normalized

    """
    n, p, t = _validate_knot_helper_args(n, p, t, t_offset=1)
    knots = [0.0] * (p + 1)
    knots.extend(sum(t[j : j + p]) / p for j in range(1, n - p + 1))
    if knots[-1] > 1.0:
        raise ValueError("Normalized [0, 1] values required")
    knots.extend([1.0] * (p + 1))
    return knots


def averaged_knots_constrained(n: int, p: int, t: Sequence[float]) -> list[float]:
    """Returns an averaged knot vector from parametrization vector `t` for a
    constrained B-spline.

    The interior knot values are the averages of `p` consecutive parameter
    values. The knot vector starts and ends with `order` equal values.

    Args:
        n: count of control points - 1
        p: degree
        t: parametrization vector, normalized to [0, 1]

    Raises:
        TypeError: an argument has an invalid type
        ValueError: an argument has an invalid value or `t` is not normalized

    """
    n, p, t = _validate_knot_helper_args(n, p, t, t_offset=-1)
    order = p + 1
    knots = [0.0] * order
    knots.extend(sum(t[j : j + p]) / p for j in range(n - p))
    knots.extend([1.0] * order)
    if len(knots) != n + p + 2:
        raise ValueError("invalid knot count")
    if any(not 0.0 < value < 1.0 for value in knots[order:-order]):
        raise ValueError("invalid interior knot multiplicity")
    return knots


def natural_knots_unconstrained(n: int, p: int, t: Sequence[float]) -> list[float]:
    """Returns a 'natural' knot vector from parametrization vector `t` for an
    unconstrained B-spline.

    Args:
        n: count of control points - 1
        p: degree
        t: parametrization vector, normalized to [0, 1]

    Raises:
        TypeError: an argument has an invalid type
        ValueError: an argument has an invalid value or `t` is not normalized

    """
    n, p, t = _validate_knot_helper_args(n, p, t, t_offset=1)
    knots = [0.0] * (p + 1)
    knots.extend(t[2 : n - p + 2])
    knots.extend([1.0] * (p + 1))
    return knots


def natural_knots_constrained(n: int, p: int, t: Sequence[float]) -> list[float]:
    """Returns a 'natural' knot vector from parametrization vector `t` for a
    constrained B-spline.

    Args:
        n: count of control points - 1
        p: degree
        t: parametrization vector, normalized to [0, 1]

    Raises:
        TypeError: an argument has an invalid type
        ValueError: an argument has an invalid value or `t` is not normalized

    """
    n, p, t = _validate_knot_helper_args(n, p, t, t_offset=-1)
    knots = [0.0] * (p + 1)
    knots.extend(t[1 : n - p + 1])
    knots.extend([1.0] * (p + 1))
    return knots


def double_knots(n: int, p: int, t: Sequence[float]) -> list[float]:
    """Returns a knot vector from parametrization vector `t` for B-spline
    constrained by first derivatives at all fit points.

    Args:
        n: count of fit points - 1
        p: degree of spline, at least 2
        t: parametrization vector, first value 0.0 and last value 1.0

    Raises:
        TypeError: an argument has an invalid type
        ValueError: an argument has an invalid value or `t` is not normalized

    """
    n, p, t = _validate_knot_helper_args(n, p, t, t_offset=1, min_degree=2)
    u = [0.0] * (p + 1)
    prev_t = 0.0

    u1 = []
    for t1 in t[1:-1]:
        if p == 2:
            # add one knot between prev_t and t
            u1.append((prev_t + t1) / 2.0)
            u1.append(t1)
        else:
            if prev_t == 0.0:  # first knot
                u1.append(t1 / 2)
            else:
                # add one knot at the 1st third and one knot
                # at the 2nd third between prev_t and t.
                u1.append((2 * prev_t + t1) / 3.0)
                u1.append((prev_t + 2 * t1) / 3.0)
        prev_t = t1
    u.extend(u1[: n * 2 - p])
    u.append((t[-2] + 1.0) / 2.0)  # last knot
    u.extend([1.0] * (p + 1))
    return u


def _get_best_solver(matrix: list | linalg.Matrix, degree: int) -> linalg.Solver:
    """Returns best suited linear equation solver depending on matrix configuration and
    python interpreter.
    """
    # v1.2: added NumpySolver
    #   Acceleration of banded diagonal matrix solver is still a thing but only for
    #   really big matrices N > 30 in pure Python and N > 20 for C-extension np_support
    # PyPy has no advantages when using the NumpySolver
    if not isinstance(matrix, linalg.Matrix):
        matrix = linalg.Matrix(matrix)

    if matrix.nrows < 20:  # use default equation solver
        return linalg.NumpySolver(matrix.matrix)
    else:
        # Theory: band parameters m1, m2 are at maximum degree-1, for
        # B-spline interpolation and approximation:
        # m1 = m2 = degree-1
        # But the speed gain is not that big and just to be sure:
        m1, m2 = linalg.detect_banded_matrix(matrix, check_all=False)
        A = linalg.compact_banded_matrix(matrix, m1, m2)
        return linalg.BandedMatrixLU(A, m1, m2)


def unconstrained_global_bspline_interpolation(
    fit_points: Sequence[UVec],
    degree: int,
    t_vector: Sequence[float],
    knot_generation_method: str = "average",
) -> tuple[list[Vec3], list[float]]:
    """Interpolates the control points for a B-spline by global interpolation
    from fit points without any constraints.

    Source: Piegl & Tiller: "The NURBS Book" - chapter 9.2.1

    Args:
        fit_points: points the B-spline has to pass
        degree: degree of spline >= 2
        t_vector: parametrization vector, first value has to be 0 and last
            value has to be 1
        knot_generation_method: knot generation method from parametrization
            vector, "average" or "natural"

    Returns:
        2-tuple of control points as list of Vec3 objects and the knot vector
        as list of floats

    Raises:
        TypeError: an argument has an invalid type
        ValueError: an argument has an invalid value, consecutive fit points
            are equal, or all fit points coincide

    """
    # Source: http://pages.mtu.edu/~shene/COURSES/cs3621/NOTES/INT-APP/CURVE-INT-global.html
    points = _validate_fit_points(fit_points, distinct_consecutive=True)
    degree = _validate_degree(degree)
    t_values = as_float_list(t_vector)
    if len(t_values) != len(points):
        raise ValueError("invalid parametrization vector length")
    knots = knots_from_parametrization(
        len(points) - 1,
        degree,
        t_values,
        knot_generation_method,
        constrained=False,
    )
    N = Basis(knots=knots, order=degree + 1, count=len(points))
    solver = _get_best_solver([N.basis_vector(t) for t in t_values], degree)
    local_points, mapping = localize_points(points)
    mat_B = np.array(local_points, dtype=np.float64)
    local_control_points = Vec3.list(solver.solve_matrix(mat_B).rows())
    control_points = [
        mapping.to_world(point, "interpolation produces non-finite control points")
        for point in local_control_points
    ]
    control_points[0] = points[0]
    control_points[-1] = points[-1]
    return control_points, knots


def global_bspline_interpolation_end_tangents(
    fit_points: list[Vec3],
    start_tangent: Vec3,
    end_tangent: Vec3,
    degree: int,
    t_vector: Sequence[float],
    knot_generation_method: str = "average",
) -> tuple[list[Vec3], list[float]]:
    """Calculates the control points for a B-spline by global interpolation
    from fit points and the 1st derivative of the start- and end point as constraints.
    These 'tangents' are 1st derivatives and not unit vectors, if an estimation
    of the magnitudes is required use the :func:`estimate_end_tangent_magnitude`
    function.

    Source: Piegl & Tiller: "The NURBS Book" - chapter 9.2.2

    Args:
        fit_points: points the B-spline has to pass
        start_tangent: 1st derivative as start constraint
        end_tangent: 1st derivative as end constrain
        degree: degree of spline >= 2
        t_vector: parametrization vector, first value has to be 0 and last
            value has to be 1
        knot_generation_method: knot generation method from parametrization
            vector, "average" or "natural"

    Returns:
        2-tuple of control points as list of Vec3 objects and the knot vector
        as list of floats

    Raises:
        TypeError: an argument has an invalid type
        ValueError: an argument has an invalid value, consecutive fit points
            are equal, or all fit points coincide

    """
    points = _validate_fit_points(fit_points, distinct_consecutive=True)
    start_tangent = as_vec3(start_tangent, "start_tangent")
    end_tangent = as_vec3(end_tangent, "end_tangent")
    degree = _validate_degree(degree)
    n = len(points) - 1
    p = degree
    t_values = as_float_list(t_vector)
    if len(t_values) != len(points):
        raise ValueError("invalid parametrization vector length")
    if degree > 3:
        # todo: 'average' produces weird results for degree > 3, 'natural' is
        #  better but also not good
        knot_generation_method = "natural"
    knots = knots_from_parametrization(
        n + 2, p, t_values, knot_generation_method, constrained=True
    )

    N = Basis(knots=knots, order=p + 1, count=n + 3)
    rows = [N.basis_vector(u) for u in t_values]
    spacing = [0.0] * (n + 1)
    rows.insert(1, [-1.0, +1.0] + spacing)
    rows.insert(-1, spacing + [-1.0, +1.0])
    local_points, mapping = localize_points(points)
    local_start = mapping.vector_to_local(
        start_tangent, "interpolation produces non-finite tangents"
    )
    local_end = mapping.vector_to_local(
        end_tangent, "interpolation produces non-finite tangents"
    )
    local_points.insert(1, local_start * (knots[p + 1] / p))
    local_points.insert(-1, local_end * ((1.0 - knots[-(p + 2)]) / p))

    solver = _get_best_solver(rows, degree)
    local_control_points = Vec3.list(solver.solve_matrix(local_points).rows())
    control_points = [
        mapping.to_world(point, "interpolation produces non-finite control points")
        for point in local_control_points
    ]
    control_points[0] = points[0]
    control_points[-1] = points[-1]
    return control_points, knots


def cad_fit_point_interpolation(
    fit_points: list[Vec3],
) -> tuple[list[Vec3], list[float]]:
    """Calculates the control points for a B-spline by global interpolation
    from fit points without any constraints in the same way as AutoCAD and BricsCAD.

    Source: https://stackoverflow.com/a/74863330/6162864

    Args:
        fit_points: points the B-spline has to pass

    Returns:
        2-tuple of control points as list of Vec3 objects and the knot vector
        as list of floats

    Raises:
        TypeError: an argument has an invalid type
        ValueError: fewer than two points are given, a point is non-finite,
            consecutive fit points are equal, or all points coincide

    """

    def coefficients1() -> list[float]:
        """Returns the coefficients for equation [1]."""
        # Piegl & Tiller: "The NURBS Book" formula (3.9)
        up1 = knots[p + 1]
        up2 = knots[p + 2]
        f = p * (p - 1) / up1
        return [
            f / up1,  # P0
            -f * (up1 + up2) / (up1 * up2),  # P1
            f / up2,  # P2
        ]

    def coefficients2() -> list[float]:
        """Returns the coefficients for equation [n-1]."""
        # Piegl & Tiller: "The NURBS Book" formula (3.10)
        m = len(knots) - 1
        ump1 = knots[m - p - 1]
        ump2 = knots[m - p - 2]
        f = p * (p - 1) / (1.0 - ump1)
        return [
            f / (1.0 - ump2),  # Pn-2
            -f * (2.0 - ump1 - ump2) / (1.0 - ump1) / (1.0 - ump2),  # Pn-1
            f / (1.0 - ump1),  # Pn
        ]

    points = _validate_fit_points(fit_points, distinct_consecutive=True)
    t_vector = _create_validated_t_vector(points, "chord")
    n = len(points) - 1
    p = 3
    knots = knots_from_parametrization(
        n + 2, p, t_vector, method="natural", constrained=True
    )

    N = Basis(knots=knots, order=p + 1, count=n + 3)
    rows = [N.basis_vector(u) for u in t_vector]
    spacing = [0.0] * n
    rows.insert(1, coefficients1() + spacing)
    rows.insert(-1, spacing + coefficients2())

    local_points, mapping = localize_points(points)
    # C"(0) == 0
    local_points.insert(1, Vec3(0, 0, 0))
    # C"(1) == 0
    local_points.insert(-1, Vec3(0, 0, 0))

    solver = _get_best_solver(rows, p)
    local_control_points = Vec3.list(solver.solve_matrix(local_points).rows())
    control_points = [
        mapping.to_world(point, "interpolation produces non-finite control points")
        for point in local_control_points
    ]
    control_points[0] = points[0]
    control_points[-1] = points[-1]
    return control_points, knots


def global_bspline_interpolation_first_derivatives(
    fit_points: list[Vec3],
    derivatives: list[Vec3],
    degree: int,
    t_vector: Sequence[float],
) -> tuple[list[Vec3], list[float]]:
    """Interpolates the control points for a B-spline by a global
    interpolation from fit points and 1st derivatives as constraints.

    Source: Piegl & Tiller: "The NURBS Book" - chapter 9.2.4

    Args:
        fit_points: points the B-spline has to pass
        derivatives: 1st derivatives as constrains, not unit vectors!
            Scaling by chord length is a reasonable choice (Piegl & Tiller).
        degree: degree of spline >= 2
        t_vector: parametrization vector, first value has to be 0 and last
            value has to be 1

    Returns:
        2-tuple of control points as list of Vec3 objects and the knot vector
        as list of floats

    Raises:
        TypeError: an argument has an invalid type
        ValueError: an argument has an invalid value, the derivative count
            does not match the fit point count, consecutive fit points are
            equal, or all fit points coincide

    """

    def nbasis(t: float):
        span = N.find_span(t)
        front = span - p
        back = count + p + 1 - span
        for basis in N.basis_funcs_derivatives(span, t, n=1):
            yield [0.0] * front + basis + [0.0] * back

    points = _validate_fit_points(fit_points, distinct_consecutive=True)
    derivative_values = as_vec3_list(derivatives, "derivatives")
    if len(derivative_values) != len(points):
        raise ValueError("invalid derivative count")
    p = _validate_degree(degree)
    t_values = as_float_list(t_vector)
    if len(t_values) != len(points):
        raise ValueError("invalid parametrization vector length")
    n = len(points) - 1
    knots = double_knots(n, p, t_values)
    count = len(points) * 2
    N = Basis(knots=knots, order=p + 1, count=count)
    A = [
        [1.0] + [0.0] * (count - 1),  # Q0
        [-1.0, +1.0] + [0.0] * (count - 2),  # D0
    ]
    ncols = len(A[0])
    for f in (nbasis(t) for t in t_values[1:-1]):
        A.extend([row[:ncols] for row in f])  # Qi, Di
    # swapped equations!
    A.append([0.0] * (count - 2) + [-1.0, +1.0])  # Dn
    A.append([0.0] * (count - 1) + [+1.0])  # Qn
    if len(set(len(row) for row in A)) != 1:
        raise ValueError("inhomogeneous matrix detected")

    local_points, mapping = localize_points(points)
    local_derivatives = [
        mapping.vector_to_local(
            derivative, "interpolation produces non-finite tangents"
        )
        for derivative in derivative_values
    ]
    # Build right handed matrix B
    B: list[Vec3] = []
    for rows in zip(local_points, local_derivatives):
        B.extend(rows)  # Qi, Di

    # also swap last rows!
    B[-1], B[-2] = B[-2], B[-1]  # Dn, Qn

    # modify equation for derivatives D0 and Dn
    B[1] *= knots[p + 1] / p
    B[-2] *= (1.0 - knots[-(p + 2)]) / p
    solver = _get_best_solver(A, p)
    local_control_points = Vec3.list(solver.solve_matrix(B).rows())
    control_points = [
        mapping.to_world(point, "interpolation produces non-finite control points")
        for point in local_control_points
    ]
    control_points[0] = points[0]
    control_points[-1] = points[-1]
    return control_points, knots


def local_cubic_bspline_interpolation_from_tangents(
    fit_points: list[Vec3], tangents: list[Vec3]
) -> tuple[list[Vec3], list[float]]:
    """Interpolates the control points for a cubic B-spline by local
    interpolation from fit points and tangents for each fit point. Use the
    :func:`estimate_tangents` function to estimate tangents.

    The function normalizes finite non-null tangents to unit vectors.

    Source: Piegl & Tiller: "The NURBS Book" - chapter 9.3.4

    Args:
        fit_points: curve definition points - curve has to pass all given fit
            points
        tangents: one tangent vector for each fit point, normalized to unit
            vectors

    Returns:
        2-tuple of control points as list of Vec3 objects and the knot vector
        as list of floats

    Raises:
        TypeError: an argument has an invalid type
        ValueError: an argument has an invalid value, fewer than three points
            are given, the tangent count does not match, tangents are null
            vectors, consecutive fit points are equal, or all fit points
            coincide

    """
    _fit_points = as_vec3_list(fit_points, "fit_points")
    _tangent_vectors = as_vec3_list(tangents, "tangents")
    if len(_fit_points) != len(_tangent_vectors):
        raise ValueError("invalid tangent count")
    if len(_fit_points) < 3:
        raise ValueError("three or more points required")
    if all(point == _fit_points[0] for point in _fit_points[1:]):
        raise ValueError("fit_points must not all coincide")
    if any(p0 == p3 for p0, p3 in zip(_fit_points, _fit_points[1:])):
        raise ValueError("consecutive fit points must be distinct")
    _tangents: list[Vec3] = []
    for tangent in _tangent_vectors:
        if tangent.magnitude == 0.0:
            raise ValueError("tangents must not contain null vectors")
        _tangents.append(tangent.normalize())

    degree = 3
    order = degree + 1
    local_points, mapping = localize_points(_fit_points)
    local_control_points = [local_points[0]]
    u = 0.0
    params = []
    for i in range(len(local_points) - 1):
        p0 = local_points[i]
        p3 = local_points[i + 1]
        t0 = _tangents[i]
        t3 = _tangents[i + 1]
        a = 16.0 - (t0 + t3).magnitude_square  # always > 0!
        b = 12.0 * (p3 - p0).dot(t0 + t3)
        c = -36.0 * (p3 - p0).magnitude_square
        roots = linalg.quadratic_equation(a, b, c)
        if len(roots) != 2:
            raise ValueError("invalid quadratic solution for local cubic segment")
        alpha = max(roots)
        if not math.isfinite(alpha) or alpha <= 0.0:
            raise ValueError("invalid quadratic solution for local cubic segment")
        p1 = p0 + alpha * t0 / 3.0
        p2 = p3 - alpha * t3 / 3.0
        local_control_points.extend((p1, p2))
        delta_u = 3.0 * (p1 - p0).magnitude
        if not math.isfinite(delta_u) or delta_u <= 0.0:
            raise ValueError("degenerate local cubic segment")
        u += delta_u
        params.append(u)
    local_control_points.append(local_points[-1])

    knots = [0.0] * order
    max_u = params[-1]
    if not math.isfinite(max_u) or max_u <= 0.0:
        raise ValueError("degenerate local cubic spline")
    for v in params[:-1]:
        knot = v / max_u
        knots.extend((knot, knot))
    knots.extend([1.0] * 4)

    control_points = [
        mapping.to_world(point, "interpolation produces non-finite control points")
        for point in local_control_points
    ]
    control_points[0] = _fit_points[0]
    control_points[-1] = _fit_points[-1]
    if len(knots) != required_knot_values(len(control_points), order):
        raise ValueError("invalid knot count")
    return control_points, knots


class BSpline:
    """B-spline construction tool.

    Internal representation of a `B-spline`_ curve. The default configuration
    of the knot vector is a uniform open `knot`_ vector ("clamped").

    Factory functions:

        - :func:`fit_points_to_cad_cv`
        - :func:`fit_points_to_cubic_bezier`
        - :func:`open_uniform_bspline`
        - :func:`closed_uniform_bspline`
        - :func:`rational_bspline_from_arc`
        - :func:`rational_bspline_from_ellipse`
        - :func:`global_bspline_interpolation`
        - :func:`local_cubic_bspline_interpolation`

    Args:
        control_points: iterable of control points as :class:`Vec3` compatible
            objects
        order: spline order (degree + 1) in the range [2, 12]
        knots: iterable of finite, non-decreasing knot values with a positive
            span
        weights: iterable of finite weight values, either empty or with one
            value for each control point

    Raises:
        TypeError: an argument has an invalid type
        ValueError: an argument has an invalid value, a knot vector is
            invalid, or a weight is not finite
        DXFValueError: `order` is greater than the control point count

    """

    __slots__ = ("_control_points", "_basis", "_clamped", "_evaluator")

    def __init__(
        self,
        control_points: Iterable[UVec],
        order: int = 4,
        knots: Optional[Iterable[float]] = None,
        weights: Optional[Iterable[float]] = None,
    ):
        self._control_points = tuple(as_vec3_list(control_points, "control_points"))
        count = len(self._control_points)
        order = _validate_order(order)
        if order > count:
            raise DXFValueError(
                f"got {count} control points, need {order} or more for order of {order}"
            )

        knot_values: list[float]
        if knots is None:
            knot_values = open_uniform_knot_vector(count, order, normalize=True)
        else:
            knot_values = as_float_list(knots)
            required_knot_count = count + order
            if len(knot_values) != required_knot_count:
                raise ValueError(
                    f"{required_knot_count} knot values required, got {len(knot_values)}."
                )
            if knot_values[0] != 0.0:
                knot_values = normalize_knots(knot_values)
        self._basis = Basis(knot_values, order, count, weights=weights)
        self._clamped = (
            len(set(knot_values[:order])) == 1 and len(set(knot_values[-order:])) == 1
        )
        self._evaluator: Optional[Evaluator] = None

    def __str__(self):
        return (
            f"BSpline degree={self.degree}, {self.count} "
            f"control points, {len(self.knots())} knot values, "
            f"{len(self.weights())} weights"
        )

    @property
    def control_points(self) -> Sequence[Vec3]:
        """Control points as tuple of :class:`~ezdxf.math.Vec3`"""
        return self._control_points

    @property
    def count(self) -> int:
        """Count of control points, (n + 1 in text book notation)."""
        return len(self._control_points)

    @property
    def max_t(self) -> float:
        """Biggest `knot`_ value."""
        return self._basis.max_t

    @property
    def order(self) -> int:
        """Order (k) of B-spline = p + 1"""
        return self._basis.order

    @property
    def degree(self) -> int:
        """Degree (p) of B-spline = order - 1"""
        return self._basis.degree

    @property
    def evaluator(self) -> Evaluator:
        evaluator = self._evaluator
        if evaluator is None:
            evaluator = Evaluator(self._basis, self._control_points)
            self._evaluator = evaluator
        return evaluator

    @property
    def is_rational(self):
        """Returns ``True`` if curve is a rational B-spline. (has weights)"""
        return self._basis.is_rational

    @property
    def is_clamped(self):
        """Returns ``True`` if curve is a clamped (open) B-spline."""
        return self._clamped

    @staticmethod
    def from_fit_points(points: Iterable[UVec], degree=3, method="chord") -> BSpline:
        """Returns :class:`BSpline` defined by fit points."""
        return global_bspline_interpolation(points, degree, method=method)

    @staticmethod
    def ellipse_approximation(ellipse: ConstructionEllipse, num: int = 16) -> BSpline:
        """Returns an ellipse approximation as :class:`BSpline` with `num`
        control points.

        """
        return global_bspline_interpolation(
            ellipse.vertices(ellipse.params(num)), degree=2
        )

    @staticmethod
    def arc_approximation(arc: ConstructionArc, num: int = 16) -> BSpline:
        """Returns an arc approximation as :class:`BSpline` with `num`
        control points.

        """
        return global_bspline_interpolation(arc.vertices(arc.angles(num)), degree=2)

    @staticmethod
    def from_ellipse(ellipse: ConstructionEllipse) -> BSpline:
        """Returns the ellipse as :class:`BSpline` of 2nd degree with as few
        control points as possible.

        """
        return rational_bspline_from_ellipse(ellipse, segments=1)

    @staticmethod
    def from_arc(arc: ConstructionArc) -> BSpline:
        """Returns the arc as :class:`BSpline` of 2nd degree with as few control
        points as possible.

        """
        return rational_bspline_from_arc(
            arc.center, arc.radius, arc.start_angle, arc.end_angle, segments=1
        )

    @staticmethod
    def from_nurbs_python_curve(curve) -> BSpline:
        """Interface to the `NURBS-Python <https://pypi.org/project/geomdl/>`_
        package.

        Returns a :class:`BSpline` object from a :class:`geomdl.BSpline.Curve`
        object.

        """
        return BSpline(
            control_points=curve.ctrlpts,
            order=curve.order,
            knots=curve.knotvector,
            weights=curve.weights,
        )

    def reverse(self) -> BSpline:
        """Returns a new :class:`BSpline` object with reversed control point
        order.

        """

        def reverse_knots():
            for k in reversed(normalize_knots(self.knots())):
                yield 1.0 - k

        return self.__class__(
            control_points=reversed(self.control_points),
            order=self.order,
            knots=reverse_knots(),
            weights=reversed(self.weights()) if self.is_rational else None,
        )

    def knots(self) -> Sequence[float]:
        """Returns a tuple of `knot`_ values as floats, the knot vector
        **always** has order + count values (n + p + 2 in text book notation).

        """
        return self._basis.knots

    def weights(self) -> Sequence[float]:
        """Returns a tuple of weights values as floats, one for each control
        point or an empty tuple.

        """
        return self._basis.weights

    def approximate(self, segments: int = 20) -> Iterable[Vec3]:
        """Approximates curve by vertices as :class:`Vec3` objects, vertices
        count = segments + 1.

        Args:
            segments: segment count in the range [0, 1000000]

        Raises:
            TypeError: `segments` is not an integer
            ValueError: `segments` is negative or greater than 1000000

        """
        return self.evaluator.points(self.params(segments))

    def params(self, segments: int) -> Iterable[float]:
        """Yield evenly spaced parameters for given segment count.

        Args:
            segments: segment count in the range [0, 1000000]

        Raises:
            TypeError: `segments` is not an integer
            ValueError: `segments` is negative or greater than 1000000

        """
        segments = _validate_bounded_count(segments, "segments", minimum=0)
        # works for clamped and unclamped curves
        knots = self.knots()
        lower_bound = knots[self.order - 1]
        upper_bound = knots[self.count]
        return np.linspace(lower_bound, upper_bound, segments + 1)

    def flattening(self, distance: float, segments: int = 4) -> Iterator[Vec3]:
        """Adaptive flattening of the B-spline.

        The method uses the active parameter domain and divides each knot
        interval into at least `segments` segments. It subdivides an
        approximation segment when the distance from the curve midpoint to the
        segment chord is greater than `distance`.

        Args:
            distance: maximum distance from the curve midpoint to the segment
                chord
            segments: minimum segment count between two knots in the range
                [1, 1000000]

        Raises:
            TypeError: an argument has an invalid type
            ValueError: `distance` is not positive and finite, `segments` is
                outside the range [1, 1000000], or a distance calculation is
                not finite
            RecursionError: the subdivision depth exceeds the recursion limit.
                Check the input coordinates for very large or non-finite values.

        """
        distance = as_float(distance, "distance")
        if distance <= 0.0:
            raise ValueError("distance must be a positive finite number")
        segments = _validate_bounded_count(segments, "segments")
        return self._flattening(distance, segments)

    def _flattening(self, distance: float, segments: int) -> Iterator[Vec3]:
        def flatten_segment(
            s: Vec3, e: Vec3, start_t: float, end_t: float
        ) -> Iterator[Vec3]:
            stack: list[tuple[Vec3, Vec3, float, float, int]] = [
                (s, e, start_t, end_t, 0)
            ]
            while stack:
                s_point, e_point, t0, t1, depth = stack.pop()
                if depth >= _MAX_FLATTENING_DEPTH:
                    raise RecursionError(
                        "B-spline flattening error, check for very large coordinates"
                    )
                mid_t = (t0 + t1) * 0.5
                m = evaluator.point(mid_t)
                dist = _point_line_distance(m, s_point, e_point)
                if dist < distance:
                    yield e_point
                else:
                    next_depth = depth + 1
                    stack.append((m, e_point, mid_t, t1, next_depth))
                    stack.append((s_point, m, t0, mid_t, next_depth))

        evaluator = self.evaluator
        start_t, end_t = _spline_domain(self)
        knots = sorted({knot for knot in self.knots() if start_t <= knot <= end_t})
        t = knots[0]
        start_point = evaluator.point(t)
        yield start_point
        for end_t in knots[1:]:
            interval_start = t
            interval_span = end_t - interval_start
            for step in range(1, segments + 1):
                next_t = (
                    end_t
                    if step == segments
                    else interval_start + interval_span * step / segments
                )
                end_point = evaluator.point(next_t)
                yield from flatten_segment(start_point, end_point, t, next_t)
                t = next_t
                start_point = end_point

    def point(self, t: float) -> Vec3:
        """Returns point  for parameter `t`.

        Args:
            t: finite parameter in range [0, max_t]

        Raises:
            TypeError: `t` is not a real number
            ValueError: `t` is non-finite

        """
        return self.evaluator.point(t)

    def points(self, t: Iterable[float]) -> Iterable[Vec3]:
        """Yields points for parameter vector `t`.

        The function validates all parameters before the first point is
        yielded.

        Args:
            t: iterable of finite parameters in range [0, max_t]

        Raises:
            TypeError: `t` is not an iterable of real numbers
            ValueError: a parameter is non-finite

        """
        return self.evaluator.points(t)

    def derivative(self, t: float, n: int = 2) -> list[Vec3]:
        """Return point and derivatives up to `n` <= degree for parameter `t`.

        e.g. n=1 returns point and 1st derivative. Values of `n` greater than
        the degree are clamped to the degree.

        Args:
            t: finite parameter in range [0, max_t]
            n: compute all derivatives up to n <= degree

        Returns:
            n+1 values as :class:`Vec3` objects

        Raises:
            TypeError: an argument has an invalid type
            ValueError: `t` is non-finite or `n` is negative

        """
        return self.evaluator.derivative(t, n)

    def derivatives(self, t: Iterable[float], n: int = 2) -> Iterable[list[Vec3]]:
        """Yields points and derivatives up to `n` <= degree for parameter
        vector `t`.

        e.g. n=1 returns point and 1st derivative. Values of `n` greater than
        the degree are clamped to the degree.

        The function validates all parameters before the first result is
        yielded.

        Args:
            t: iterable of finite parameters in range [0, max_t]
            n: compute all derivatives up to n <= degree

        Returns:
            List of n+1 values as :class:`Vec3` objects

        Raises:
            TypeError: an argument has an invalid type
            ValueError: a parameter is non-finite or `n` is negative

        """
        return self.evaluator.derivatives(t, n)

    def insert_knot(self, t: float) -> BSpline:
        """Insert an additional knot, without altering the shape of the curve.
        Returns a new :class:`BSpline` object.

        Args:
            t: finite position of the new knot inside the active domain,
                `knots[order - 1] < t < knots[count]`

        Raises:
            TypeError: `t` is not a real number
            ValueError: `t` is non-finite
            DXFValueError: `t` is outside the open active domain of the spline

        """
        if self._basis.is_rational:
            return self._insert_knot_rational(t)

        t = as_float(t, "t")
        start_t, end_t = _spline_domain(self)
        if t <= start_t or t >= end_t:
            raise DXFValueError("Invalid position t")

        k = self._basis.find_span(t)
        p = self.degree
        if k < p:
            raise DXFValueError("Invalid position t")

        knots = list(self._basis.knots)
        cpoints = list(self._control_points)
        local_points, mapping = localize_points(cpoints)

        def new_point(index: int) -> Vec3:
            denominator = knots[index + p] - knots[index]
            if denominator == 0.0:
                raise ValueError("invalid knot span")
            alpha = (t - knots[index]) / denominator
            previous = local_points[index - 1]
            current = local_points[index]
            local_point = previous + (current - previous) * alpha
            return mapping.to_world(
                local_point, "knot insertion produces non-finite control points"
            )

        cpoints[k - p + 1 : k] = [new_point(i) for i in range(k - p + 1, k + 1)]
        knots.insert(k + 1, t)  # knot[k] <= t < knot[k+1]
        return BSpline(cpoints, self.order, knots)

    def _insert_knot_rational(self, t: float) -> BSpline:
        """Knot insertion for rational B-splines."""
        if not self._basis.is_rational:
            raise TypeError("Requires a rational B-splines.")
        t = as_float(t, "t")
        start_t, end_t = _spline_domain(self)
        if t <= start_t or t >= end_t:
            raise DXFValueError("Invalid position t")

        k: int = self._basis.find_span(t)
        p: int = self.degree
        if k < p:
            raise DXFValueError("Invalid position t")

        knots: list[float] = list(self._basis.knots)
        points = list(self._control_points)
        weights = list(self.weights())
        max_abs_weight = max(abs(weight) for weight in weights)
        if max_abs_weight == 0.0:
            raise ValueError("weights must not all be zero")
        normalized_weights = [weight / max_abs_weight for weight in weights]
        local_points, mapping = localize_points(points)
        # homogeneous point representation: (x*w, y*w, z*w, w)
        hg_points = [
            (point.x * weight, point.y * weight, point.z * weight, weight)
            for point, weight in zip(local_points, normalized_weights)
        ]

        def new_point(index: int) -> tuple[float, float, float, float]:
            denominator = knots[index + p] - knots[index]
            if denominator == 0.0:
                raise ValueError("invalid knot span")
            alpha = (t - knots[index]) / denominator
            previous = hg_points[index - 1]
            current = hg_points[index]
            return (
                previous[0] + (current[0] - previous[0]) * alpha,
                previous[1] + (current[1] - previous[1]) * alpha,
                previous[2] + (current[2] - previous[2]) * alpha,
                previous[3] + (current[3] - previous[3]) * alpha,
            )

        new_hg_points = [new_point(i) for i in range(k - p + 1, k + 1)]
        new_points: list[Vec3] = []
        new_weights: list[float] = []
        for hg_point in new_hg_points:
            normalized_weight = hg_point[3]
            if not math.isfinite(normalized_weight):
                raise ValueError("inserted weight is not finite")
            if normalized_weight == 0.0:
                raise ValueError("inserted weight must not be zero")
            local_point = (
                Vec3(hg_point[0], hg_point[1], hg_point[2]) / normalized_weight
            )
            new_points.append(
                mapping.to_world(
                    local_point, "knot insertion produces non-finite control points"
                )
            )
            weight = normalized_weight * max_abs_weight
            if not math.isfinite(weight):
                raise ValueError("inserted weight is not finite")
            new_weights.append(weight)
        points[k - p + 1 : k] = new_points
        weights[k - p + 1 : k] = new_weights
        knots.insert(k + 1, t)  # knot[k] <= t < knot[k+1]
        return BSpline(points, self.order, knots=knots, weights=weights)

    def knot_refinement(self, u: Iterable[float]) -> BSpline:
        """Insert multiple knots, without altering the shape of the curve.
        Returns a new :class:`BSpline` object.

        Args:
            u: iterable of new knot values inside the active domain,
                `knots[order - 1] < t < knots[count]` for each value `t`

        Raises:
            TypeError: `u` is not an iterable of real numbers
            ValueError: a knot value is non-finite
            DXFValueError: a knot value is outside the open active domain

        """
        knot_values = as_float_list(u)
        spline = self
        for t in knot_values:
            spline = spline.insert_knot(t)
        return spline

    def transform(self, m: Matrix44) -> BSpline:
        """Returns a new :class:`BSpline` object transformed by a
        :class:`Matrix44` transformation matrix.

        """
        cpoints = m.transform_vertices(self.control_points)
        return BSpline(cpoints, self.order, self.knots(), self.weights())

    def bezier_decomposition(self) -> Iterable[list[Vec3]]:
        """Decompose a non-rational B-spline into multiple Bézier curves.

        This is the preferred method to represent the most common non-rational
        B-splines of 3rd degree by cubic Bézier curves, which are often supported
        by render backends. Knot values that differ by less than 1e-12 times
        the knot span are treated as equal.

        Returns:
            Yields control points of Bézier curves, each Bézier segment
            has degree+1 control points. For example, a B-spline of 3rd degree
            yields cubic Bézier curves of 4 control points.

        Raises:
            TypeError: the B-spline is rational or not clamped

        """
        if self._basis.is_rational:
            raise TypeError("Rational B-splines not supported.")
        if not self.is_clamped:
            raise TypeError("Clamped B-Spline required.")
        return self._bezier_decomposition()

    def _bezier_decomposition(self) -> Iterable[list[Vec3]]:
        # Source: "The NURBS Book": Algorithm A5.6
        n = self.count - 1
        p = self.degree
        knots = self._basis.knots  # U
        control_points = self._control_points  # Pw
        alphas = [0.0] * len(knots)
        knot_tol = _knot_tolerance(knots)

        m = n + p + 1
        a = p
        b = p + 1
        bezier_points = list(control_points[0 : p + 1])  # Qw

        while b < m:
            next_bezier_points = [NULLVEC] * (p + 1)
            i = b
            while b < m and _is_equal_knot(knots[b + 1], knots[b], knot_tol):
                b += 1
            mult = b - i + 1
            if mult < p:
                numer = knots[b] - knots[a]
                for j in range(p, mult, -1):
                    alphas[j - mult - 1] = numer / (knots[a + j] - knots[a])
                r = p - mult
                for j in range(1, r + 1):
                    save = r - j
                    s = mult + j
                    for k in range(p, s - 1, -1):
                        alpha = alphas[k - s]
                        previous = bezier_points[k - 1]
                        bezier_points[k] = (
                            previous + (bezier_points[k] - previous) * alpha
                        )
                    if b < m:
                        next_bezier_points[save] = bezier_points[p]
            yield bezier_points

            if b < m:
                for i in range(p - mult, p + 1):
                    next_bezier_points[i] = control_points[b - p + i]
                a = b
                b += 1
                bezier_points = next_bezier_points

    def cubic_bezier_approximation(
        self, level: int = 3, segments: Optional[int] = None
    ) -> Iterable[Bezier4P]:
        """Approximate arbitrary B-splines (degree != 3 and/or rational) by
        multiple segments of cubic Bézier curves. The choice of cubic Bézier
        curves is based on the widely support of this curves by many render
        backends. For cubic non-rational B-splines, which is maybe the most
        common used B-spline, is :meth:`bezier_decomposition` the better choice.

        1. approximation by `level`: an educated guess, the first level of
           approximation segments is based on the count of control points
           and their distribution along the B-spline, every additional level
           is a subdivision of the previous level.

        E.g. a B-Spline of 8 control points has 7 segments at the first level,
        14 at the 2nd level and 28 at the 3rd level, a level >= 3 is recommended.

        2. approximation by a given count of evenly distributed approximation
           segments.

        Args:
            level: integer subdivision level >= 1 of approximation segments
                (ignored if argument `segments` is not ``None``)
            segments: absolute count of approximation segments in the range
                [1, 1000000]

        Returns:
            Yields control points of cubic Bézier curves as :class:`Bezier4P`
            objects

        Raises:
            TypeError: `level` or `segments` is not an integer
            ValueError: `level` or `segments` is less than 1, `segments` is
                greater than 1000000, or the level requires more than 1000000
                approximation segments

        """
        level = _validate_bounded_count(level, "level")
        if segments is None:
            points = list(self.points(self.approximation_params(level)))
        else:
            segments = _validate_bounded_count(segments, "segments")
            points = list(self.approximate(segments))
        from .bezier_interpolation import cubic_bezier_interpolation

        return cubic_bezier_interpolation(points)

    def approximation_params(self, level: int = 3) -> Sequence[float]:
        """Returns an educated guess for approximation parameters.

        The first level of approximation segments is based on the count of
        control points and their distribution along the B-spline. Every
        additional level subdivides the previous level.

        For example, a B-spline with 8 control points has 7 segments at the
        first level, 14 at the second level and 28 at the third level. The
        parameters are mapped to the active parameter domain of the B-spline.

        Raises:
            TypeError: `level` is not an integer
            ValueError: `level` is less than 1 or the level requires more
                than 1000000 approximation segments

        """
        level = _validate_bounded_count(level, "level")
        if level > 20:
            raise ValueError("approximation segment count is too large")
        params = list(create_t_vector(list(self._control_points), "chord"))
        if len(params) == 0:
            return params
        segment_count = (len(params) - 1) * (1 << (level - 1))
        if segment_count > _MAX_SEGMENTS:
            raise ValueError("approximation segment count is too large")
        start_t, end_t = _spline_domain(self)
        if start_t != 0.0 or end_t != 1.0:
            span = end_t - start_t
            params = [start_t + p * span for p in params]
        for _ in range(level - 1):
            params = list(subdivide_params(params))
        return params

    def degree_elevation(self, t: int) -> BSpline:
        """Returns a new :class:`BSpline` with a `t`-times elevated degree.

        Degree elevation increases the degree of a curve without changing the
        shape of the curve. This method implements algorithm A5.9 of "The
        NURBS Book" by Piegl and Tiller. The method supports clamped B-splines
        only.

        Knot values that differ by less than 1e-12 times the knot span are
        treated as equal.

        Args:
            t: integer elevation count; values less than 1 return this spline

        Raises:
            TypeError: `t` is not an integer
            ValueError: the B-spline is not clamped, a weight is zero or
                non-finite, or the elevated order is greater than 12

        .. versionadded:: 1.4

        """
        return degree_elevation(self, t)

    def point_inversion(
        self, point: UVec, *, epsilon=1e-8, max_iterations=100, init=8
    ) -> float:
        """Returns the parameter `t` for a point on the curve that is closest
        to the input point.

        This is an iterative search using Newton's method, so there is no
        guarantee of success, especially for splines with many turns. The
        search uses local coordinates and the active parameter domain of this
        B-spline, and returns a finite parameter inside this domain.

        Args:
            point: point on the curve or near the curve
            epsilon: desired precision (distance input point to point on curve)
            max_iterations: maximum iteration count for Newton's method in the
                range [1, 1000000]
            init: count of points for the initialization phase in the range
                [1, 1000000]

        Raises:
            TypeError: an argument has an invalid type
            ValueError: an argument has an invalid value

        .. versionadded:: 1.4

        """
        point = as_vec3(point, "point")
        return point_inversion(
            self, point, epsilon=epsilon, max_iterations=max_iterations, init=init
        )

    def measure(self, segments: int = 100) -> Measurement:
        """Returns a B-spline measurement tool.

        All measurements are based on the approximated curve in the active
        parameter domain of the B-spline.

        Args:
            segments: count of segments for B-spline approximation in the
                range [1, 1000000]

        Raises:
            TypeError: `segments` is not an integer
            ValueError: `segments` is outside the range [1, 1000000]

        .. versionadded:: 1.4

        """
        return Measurement(self, segments)

    def split(self, t: float) -> tuple[BSpline, BSpline]:
        """Splits the B-spline at parameter `t` and returns two new B-splines.

        The parameter `t` has to be inside the domain of the B-spline, which is
        0 < t < max_t for clamped B-splines and
        knots[order-1] < t < knots[count] for unclamped B-splines. An existing
        knot replaces a nearly equal `t`. The split point can differ from `t`
        by 1e-12 or by 1e-12 times the domain span for tiny domains.

        Raises:
            TypeError: `t` is not a real number
            ValueError: `t` is non-finite or not inside the domain of the
                B-spline

        .. versionadded:: 1.4

        """

        return split_bspline(self, t)


def subdivide_params(p: list[float]) -> Iterable[float]:
    for i in range(len(p) - 1):
        yield p[i]
        yield (p[i] + p[i + 1]) / 2.0
    yield p[-1]


def open_uniform_bspline(
    control_points: Iterable[UVec],
    order: int = 4,
    weights: Optional[Iterable[float]] = None,
) -> BSpline:
    """Creates an open uniform (periodic) `B-spline`_ curve (`open curve`_).

    This is an unclamped curve, which means the curve passes none of the
    control points.

    Args:
        control_points: iterable of control points as :class:`Vec3` compatible
            objects
        order: spline order (degree + 1) in the range [2, 12]
        weights: iterable of finite weight values

    Raises:
        TypeError: an argument has an invalid type
        ValueError: an argument has an invalid value

    """
    _control_points = as_vec3_list(control_points, "control_points")
    knots = uniform_knot_vector(len(_control_points), order, normalize=False)
    return BSpline(_control_points, order=order, knots=knots, weights=weights)


def closed_uniform_bspline(
    control_points: Iterable[UVec],
    order: int = 4,
    weights: Optional[Iterable[float]] = None,
) -> BSpline:
    """Creates a closed uniform (periodic) `B-spline`_ curve (`open curve`_).

    This B-spline does not pass any of the control points.

    Args:
        control_points: iterable of control points as :class:`Vec3` compatible
            objects
        order: spline order (degree + 1) in the range [2, 12]
        weights: optional iterable of finite weight values with one value for
            each original control point

    Raises:
        TypeError: an argument has an invalid type
        ValueError: the control point count is less than `order`, the weight
            count does not match the control point count, or a value is
            invalid

    """
    _control_points = as_vec3_list(control_points, "control_points")
    order = _validate_order(order)
    if len(_control_points) < order:
        raise ValueError("at least order control points required")
    _weights: Optional[list[float]] = None
    if weights is not None:
        weight_values = as_float_list(weights)
        if len(weight_values) != len(_control_points):
            raise ValueError("invalid weight count")
        _weights = weight_values
    _control_points.extend(_control_points[: order - 1])
    if _weights is not None:
        _weights.extend(_weights[: order - 1])
    return open_uniform_bspline(_control_points, order, _weights)


def rational_bspline_from_arc(
    center: Vec3 = (0, 0),
    radius: float = 1,
    start_angle: float = 0,
    end_angle: float = 360,
    segments: int = 1,
) -> BSpline:
    """Returns a rational B-splines for a circular 2D arc.

    Args:
        center: circle center as :class:`Vec3` compatible object
        radius: finite circle radius > 0
        start_angle: finite start angle in degrees
        end_angle: finite end angle in degrees
        segments: count of spline segments, at least one segment for each
            quarter (90 deg), default is 1, for as few as needed.

    Raises:
        TypeError: an argument has an invalid type
        ValueError: an argument has an invalid value or a control point is
            non-finite

    """
    center = as_vec3(center, "center")
    radius = as_float(radius, "radius")
    if radius <= 0.0:
        raise ValueError("radius must be > 0")
    start_angle = as_float(start_angle, "start_angle")
    end_angle = as_float(end_angle, "end_angle")

    start_rad = math.radians(start_angle % 360)
    end_rad = start_rad + math.radians(arc_angle_span_deg(start_angle, end_angle))
    control_points, weights, knots = nurbs_arc_parameters(start_rad, end_rad, segments)
    transformed = [center + (p * radius) for p in control_points]
    if any(not point.is_finite for point in transformed):
        raise ValueError("control points must have finite coordinates")
    return BSpline(
        control_points=transformed,
        weights=weights,
        knots=knots,
        order=3,
    )


PI_2 = math.pi / 2.0


def rational_bspline_from_ellipse(
    ellipse: ConstructionEllipse, segments: int = 1
) -> BSpline:
    """Returns a rational B-splines for an elliptic arc.

    Args:
        ellipse: ellipse parameters as :class:`~ezdxf.math.ConstructionEllipse`
            object
        segments: count of spline segments, at least one segment for each
            quarter (π/2), default is 1, for as few as needed.

    Raises:
        TypeError: an argument has an invalid type
        ValueError: an argument has an invalid value or a control point is
            non-finite

    """
    start_angle = as_float(ellipse.start_param, "start_param") % math.tau
    end_angle = start_angle + as_float(ellipse.param_span, "param_span")
    center = as_vec3(ellipse.center, "center")
    x_axis = as_vec3(ellipse.major_axis, "major_axis")
    y_axis = as_vec3(ellipse.minor_axis, "minor_axis")

    control_points, weights, knots = nurbs_arc_parameters(
        start_angle, end_angle, segments
    )
    transformed = [center + x_axis * p.x + y_axis * p.y for p in control_points]
    if any(not point.is_finite for point in transformed):
        raise ValueError("control points must have finite coordinates")
    return BSpline(
        control_points=transformed,
        weights=weights,
        knots=knots,
        order=3,
    )


def nurbs_arc_parameters(start_angle: float, end_angle: float, segments: int = 1):
    """Returns rational B-spline parameters for a circular 2D arc with center
    at (0, 0) and a radius of 1.

    The function uses the absolute angle span to calculate the segment count.
    The resulting knot vector is clamped for every segment count.

    Args:
        start_angle: finite start angle in radians
        end_angle: finite end angle in radians
        segments: integer segment count >= 1, at least one segment for each
            quarter (π/2)

    Returns:
        Tuple of control points, weights and knot values.

    Raises:
        TypeError: an argument has an invalid type
        ValueError: an argument is non-finite, `segments` is less than 1, or
            the resulting segment count is greater than 1000000

    """
    # Source: https://www.researchgate.net/publication/283497458_ONE_METHOD_FOR_REPRESENTING_AN_ARC_OF_ELLIPSE_BY_A_NURBS_CURVE/citation/download
    start_angle = as_float(start_angle, "start_angle")
    end_angle = as_float(end_angle, "end_angle")
    segments = _as_int(segments, "segments")
    if segments < 1:
        raise ValueError("Invalid argument segments (>= 1).")
    delta_angle = end_angle - start_angle
    if not math.isfinite(delta_angle):
        raise ValueError("angle span must be finite")
    arc_count = max(math.ceil(abs(delta_angle) / PI_2), segments)
    if arc_count > _MAX_SEGMENTS:
        raise ValueError("arc segment count is too large")

    segment_angle = delta_angle / arc_count
    segment_angle_2 = segment_angle / 2
    arc_weight = math.cos(segment_angle_2)
    if arc_weight <= 0.0:
        raise ValueError("invalid arc segment angle")

    # First control point
    control_points = [Vec3(math.cos(start_angle), math.sin(start_angle))]
    weights = [1.0]

    angle = start_angle
    d = 1.0 / math.cos(segment_angle / 2.0)
    for _ in range(arc_count):
        # next control point between points on arc
        angle += segment_angle_2
        control_points.append(Vec3(math.cos(angle) * d, math.sin(angle) * d))
        weights.append(arc_weight)

        # next control point on arc
        angle += segment_angle_2
        control_points.append(Vec3(math.cos(angle), math.sin(angle)))
        weights.append(1.0)

    # Knot vector calculation for B-spline of order=3
    # Clamped B-Spline starts with `order` 0.0 knots and
    # ends with `order` 1.0 knots
    knots = [0.0, 0.0, 0.0]
    for index in range(1, arc_count):
        knot = index / arc_count
        knots.extend((knot, knot))
    knots.extend([1.0, 1.0, 1.0])
    if len(knots) != required_knot_values(len(control_points), 3):
        raise ValueError("invalid knot count")

    return control_points, weights, knots


def bspline_basis(u: float, index: int, degree: int, knots: Sequence[float]) -> float:
    """B-spline basis_vector function.

    Simple recursive implementation for testing and comparison.

    Args:
        u: finite curve parameter in range [0, max(knots)]
        index: non-negative control point index
        degree: non-negative degree of the B-spline
        knots: finite, non-decreasing knot vector

    Returns:
        float: basis_vector value N_i,p(u)

    Raises:
        TypeError: an argument has an invalid type
        ValueError: an argument has an invalid value or the knot vector is
            too short

    """
    u = as_float(u, "u")
    index = _as_int(index, "index")
    degree = _as_int(degree, "degree")
    if index < 0:
        raise ValueError("index must be >= 0")
    if degree < 0:
        raise ValueError("degree must be >= 0")
    knot_values = as_float_list(knots)
    if len(knot_values) < index + degree + 2:
        raise ValueError("not enough knot values")
    previous = knot_values[0]
    for value in knot_values[1:]:
        if value < previous:
            raise ValueError("knots must be non-decreasing")
        previous = value

    cache: dict[tuple[int, int], float] = {}

    def N(i: int, p: int) -> float:
        try:
            return cache[(i, p)]
        except KeyError:
            if p == 0:
                retval = 1 if knot_values[i] <= u < knot_values[i + 1] else 0.0
            else:
                dominator = knot_values[i + p] - knot_values[i]
                f1 = (
                    (u - knot_values[i]) / dominator * N(i, p - 1) if dominator else 0.0
                )

                dominator = knot_values[i + p + 1] - knot_values[i + 1]
                f2 = (
                    (knot_values[i + p + 1] - u) / dominator * N(i + 1, p - 1)
                    if dominator
                    else 0.0
                )

                retval = f1 + f2
            cache[(i, p)] = retval
            return retval

    return N(index, degree)


def bspline_basis_vector(
    u: float, count: int, degree: int, knots: Sequence[float]
) -> list[float]:
    """Create basis_vector vector at parameter u.

    Used with the bspline_basis() for testing and comparison.

    Args:
        u: finite curve parameter in range [0, max(knots)]
        count: positive control point count (n + 1)
        degree: non-negative degree of the B-spline (order = degree + 1)
        knots: finite, non-decreasing knot vector

    Returns:
        list[float]: basis_vector vector, len(basis_vector) == count

    Raises:
        TypeError: an argument has an invalid type
        ValueError: an argument has an invalid value or the knot count does
            not match `count` + `degree` + 1

    """
    u = as_float(u, "u")
    count = _as_int(count, "count")
    degree = _as_int(degree, "degree")
    if count < 1:
        raise ValueError("count must be >= 1")
    if degree < 0:
        raise ValueError("degree must be >= 0")
    knot_values = as_float_list(knots)
    if len(knot_values) != count + degree + 1:
        raise ValueError("invalid knot count")
    basis: list[float] = [
        bspline_basis(u, index, degree, knot_values) for index in range(count)
    ]
    # pick up last point ??? why is this necessary ???
    if math.isclose(u, knot_values[-1]):
        basis[-1] = 1.0
    return basis


@no_type_check
def degree_elevation(spline: BSpline, t: int) -> BSpline:
    """Returns a new :class:`BSpline` with a `t`-times elevated degree.

    Degree elevation increases the degree of a curve without changing the shape
    of the curve. This function implements algorithm A5.9 of "The NURBS Book"
    by Piegl and Tiller. The function supports clamped B-splines only.
    Knot values that differ by less than 1e-12 times the knot span are treated
    as equal.

    Args:
        spline: clamped B-spline curve
        t: integer elevation count; values less than 1 return `spline`

    Returns:
        New :class:`BSpline` object with elevated degree.

    Raises:
        TypeError: `spline` is not a :class:`BSpline` or `t` is not an
            integer
        ValueError: `spline` is not clamped, a weight is zero or non-finite,
            or the elevated order is greater than 12

    .. versionadded:: 1.4

    """
    # Naming and structure have been retained to facilitate comparison with the original
    # algorithm during debugging.
    if not isinstance(spline, BSpline):
        raise TypeError(f"BSpline instance expected, got {type(spline)}")
    t = _as_int(t, "t")
    if t < 1:
        return spline
    if not spline.is_clamped:
        raise ValueError("only clamped B-splines are supported")
    p = spline.degree  # degree of spline
    if p + t + 1 > MAX_SPLINE_ORDER:
        raise ValueError(f"elevated order must be <= {MAX_SPLINE_ORDER}")
    knot_tol = _knot_tolerance(spline.knots())
    control_points = list(spline.control_points)
    local_points, mapping = localize_points(control_points)
    weights_scale = 1.0
    # Pw: control points
    if spline.is_rational:
        # homogeneous point representation (x*w, y*w, z*w, w)
        dim = 4
        weights = list(spline.weights())
        weights_scale = max(abs(weight) for weight in weights)
        if weights_scale == 0.0:
            raise ValueError("weights must not all be zero")
        normalized_weights = [weight / weights_scale for weight in weights]
        Pw = np.array(
            [
                (point.x * weight, point.y * weight, point.z * weight, weight)
                for point, weight in zip(local_points, normalized_weights)
            ],
            dtype=np.float64,
        )
    else:
        # non-rational splines: (x, y, z)
        dim = 3
        Pw = np.array(local_points, dtype=np.float64)

    # knot vector:
    U = np.array(spline.knots())

    # n + 1: count of control points (text book definition)
    n = len(Pw) - 1
    m = n + p + 1
    ph = p + t
    ph2 = ph // 2

    # control points of the elevated B-spline
    Qw = np.zeros(shape=(len(Pw) * (2 + t), dim))  # size not known yet???

    # knot vector of the elevated B-spline
    Uh = np.zeros(m * (2 + t))  # size not known yet???

    # coefficients for degree elevating the Bezier segments
    bezalfs = np.zeros(shape=(p + t + 1, p + 1))

    # Bezier control points of the current segment
    bpts = np.zeros(shape=(p + 1, dim))

    # (p+t)th-degree Bezier control points of the current segment
    ebpts = np.zeros(shape=(p + t + 1, dim))

    # leftmost control points of the next Bezier segment
    Nextbpts = np.zeros(shape=(p - 1, dim))

    # knot insertion alphas
    alfs = np.zeros(p - 1)
    bezalfs[0, 0] = 1.0
    bezalfs[ph, p] = 1.0
    binom = linalg.binomial_coefficient
    for i in range(1, ph2 + 1):
        inv = 1.0 / binom(ph, i)
        mpi = min(p, i)
        for j in range(max(0, i - t), mpi + 1):
            bezalfs[i, j] = inv * binom(p, j) * binom(t, i - j)
    for i in range(ph2 + 1, ph):
        mpi = min(p, i)
        for j in range(max(0, i - t), mpi + 1):
            bezalfs[i, j] = bezalfs[ph - i, p - j]
    mh = ph
    kind = ph + 1
    r = -1
    a = p
    b = p + 1
    cind = 1
    ua = U[0]
    Qw[0] = Pw[0]

    # for i in range(0, ph + 1):
    #     Uh[i] = ua
    Uh[: ph + 1] = ua

    # for i in range(0, p + 1):
    #     bpts[i] = Pw[i]
    # initialize first Bezier segment
    bpts[: p + 1] = Pw[: p + 1]

    while b < m:  # big loop thru knot vector
        i = b
        while (b < m) and _is_equal_knot(float(U[b]), float(U[b + 1]), knot_tol):
            b += 1
        mul = b - i + 1
        mh = mh + mul + t
        ub = U[b]
        oldr = r
        r = p - mul
        # insert knot u(b) r-times
        if oldr > 0:
            lbz = (oldr + 2) // 2
        else:
            lbz = 1
        if r > 0:
            rbz = ph - (r + 1) // 2
        else:
            rbz = ph
        if r > 0:
            # insert knot to get Bezier segment
            numer = ub - ua
            for k in range(p, mul, -1):
                alfs[k - mul - 1] = numer / (U[a + k] - ua)
            for j in range(1, r + 1):
                save = r - j
                s = mul + j
                for k in range(p, s - 1, -1):
                    previous = bpts[k - 1]
                    bpts[k] = previous + (bpts[k] - previous) * alfs[k - s]
                Nextbpts[save] = bpts[p]
            # end of insert knot
        for i in range(lbz, ph + 1):
            # degree elevate bezier
            # only points lbz, .. ,ph are used below
            ebpts[i] = 0.0
            mpi = min(p, i)
            for j in range(max(0, i - t), mpi + 1):
                ebpts[i] = ebpts[i] + bezalfs[i, j] * bpts[j]
            # end degree elevate bezier
        if oldr > 1:
            # must remove knot u=U[a] oldr times
            first = kind - 2
            last = kind
            den = ub - ua
            bet = (ub - Uh[kind - 1]) / den
            for tr in range(1, oldr):
                # knot removal loop
                i = first
                j = last
                kj = j - kind + 1
                while j - i > tr:
                    # loop and compute new control points for one removal step
                    if i < cind:
                        alf = (ub - Uh[i]) / (ua - Uh[i])
                        Qw[i] = Qw[i - 1] + (Qw[i] - Qw[i - 1]) * alf
                    if j >= lbz:
                        if j - tr <= kind - ph + oldr:
                            gam = (ub - Uh[j - tr]) / den
                            ebpts[kj] = (
                                ebpts[kj + 1] + (ebpts[kj] - ebpts[kj + 1]) * gam
                            )
                        else:
                            ebpts[kj] = (
                                ebpts[kj + 1] + (ebpts[kj] - ebpts[kj + 1]) * bet
                            )
                    i += 1
                    j -= 1
                    kj -= 1
                first -= 1
                last += 1
            # end of removing knot, u=U[a]
        if a != p:
            # load the knot ua
            # for i in range(0, ph - oldr):
            #     Uh[kind] = ua
            i = ph - oldr
            Uh[kind : kind + i] = ua
            kind += i
        for j in range(lbz, rbz + 1):
            # load control points into Qw
            Qw[cind] = ebpts[j]
            cind += 1
        if b < m:
            # set up for next pass thru loop
            # for j in range(0, r):
            #     bpts[j] = Nextbpts[j]
            bpts[:r] = Nextbpts[:r]
            # for j in range(r, p + 1):
            #     bpts[j] = Pw[b - p + j]
            bpts[r : p + 1] = Pw[b - p + r : b + 1]
            a = b
            b += 1
            ua = ub
        else:  # end knot
            # for i in range(0, ph + 1):
            #     Uh[kind + i] = ub
            Uh[kind : kind + ph + 1] = ub

    nh = mh - ph - 1
    count_cpts = nh + 1  # text book n+1 == count of control points
    order = ph + 1
    knot_count = count_cpts + order
    if count_cpts < 1 or count_cpts > len(Qw):
        raise ValueError("invalid elevated control point count")
    if cind != count_cpts:
        raise ValueError("invalid elevated control point count")
    if knot_count > len(Uh):
        raise ValueError("invalid elevated knot count")
    elevated_knots = Uh[:knot_count]
    if any(elevated_knots[i] > elevated_knots[i + 1] for i in range(knot_count - 1)):
        raise ValueError("invalid elevated knot vector")

    weights = None
    if dim == 4:
        # homogeneous point representation (x*w, y*w, z*w, w)
        weight_values = Qw[:count_cpts, 3]
        if not np.isfinite(weight_values).all():
            raise ValueError("elevated weights must be finite")
        if np.any(weight_values == 0.0):
            raise ValueError("elevated weights must not be zero")
        local_cpoints = [
            Vec3(float(p[0]), float(p[1]), float(p[2])) / float(w)
            for p, w in zip(Qw[:count_cpts, :3], weight_values)
        ]
        weights = [float(w) * weights_scale for w in weight_values]
        if not all(math.isfinite(weight) for weight in weights):
            raise ValueError("elevated weights must be finite")
    else:
        local_cpoints = [
            Vec3(float(p[0]), float(p[1]), float(p[2])) for p in Qw[:count_cpts, :3]
        ]
    cpoints = [
        mapping.to_world(point, "degree elevation produces non-finite control points")
        for point in local_cpoints
    ]
    cpoints[0] = control_points[0]
    cpoints[-1] = control_points[-1]
    return BSpline(cpoints, order=order, weights=weights, knots=elevated_knots)


def to_homogeneous_points(spline: BSpline) -> np.typing.NDArray:
    """Returns the control points of `spline` as homogeneous points.

    Each row contains ``(x * w, y * w, z * w, w)``. Non-rational splines use a
    weight of 1.0 for each control point.

    Args:
        spline: B-spline curve

    Returns:
        ``float64`` array with shape (count, 4)

    Raises:
        TypeError: `spline` is not a :class:`BSpline` object
        ValueError: a homogeneous coordinate or weight is non-finite

    """
    if not isinstance(spline, BSpline):
        raise TypeError("BSpline instance expected")
    weights = spline.weights()
    if not weights:
        weights = (1.0,) * spline.count
    result = np.array(
        [
            (v.x * float(w), v.y * float(w), v.z * float(w), float(w))
            for v, w in zip(spline.control_points, weights)
        ],
        dtype=np.float64,
    )
    if not np.isfinite(result).all():
        raise ValueError("homogeneous points must be finite")
    return result


def from_homogeneous_points(
    hg_points: Iterable[Sequence[float]],
) -> tuple[list[Vec3], list[float]]:
    """Returns control points and weights from homogeneous points.

    Args:
        hg_points: iterable of homogeneous points with four finite values
            ``(x * w, y * w, z * w, w)`` each

    Returns:
        2-tuple of control points as list of :class:`Vec3` objects and weights
        as list of floats

    Raises:
        TypeError: an item is not an iterable of real numbers
        ValueError: an item is non-finite, has fewer than four values, has a
            zero weight, or produces a non-finite control point

    """
    points: list[Vec3] = []
    weights: list[float] = []
    for point in hg_points:
        values = as_float_list(point)
        if len(values) < 4:
            raise ValueError("homogeneous point requires 4 values")
        w = values[3]
        if w == 0.0:
            raise ValueError("homogeneous point weight must not be zero")
        point = Vec3(values[:3]) / w
        if not point.is_finite:
            raise ValueError("homogeneous point must have finite coordinates")
        points.append(point)
        weights.append(w)
    return points, weights


def point_inversion(
    spline: BSpline, point: Vec3, *, epsilon=1e-8, max_iterations=100, init=8
) -> float:
    """Returns the parameter `t` for a point on the curve that is closest to
    the input point.

    This is an iterative search using Newton's method, so there is no guarantee
    of success, especially for splines with many turns. The search uses local
    coordinates and the active parameter domain of `spline`, and returns a
    finite parameter inside this domain.

    Args:
        spline: B-spline curve
        point: point on the curve or near the curve
        epsilon: desired precision (distance input point to point on curve)
        max_iterations: maximum iteration count for Newton's method in the
            range [1, 1000000]
        init: count of points for the initialization phase in the range
            [1, 1000000]

    Raises:
        TypeError: an argument has an invalid type
        ValueError: an argument has an invalid value

    .. versionadded:: 1.4

    """
    if not isinstance(spline, BSpline):
        raise TypeError(f"BSpline instance expected, got {type(spline)}")
    point = as_vec3(point, "point")
    epsilon = as_tolerance(epsilon, "epsilon")
    max_iterations = _validate_bounded_count(max_iterations, "max_iterations")
    init = _validate_bounded_count(init, "init")
    start_t, end_t = _spline_domain(spline)
    span = end_t - start_t
    local_points, mapping = localize_points(list(spline.control_points))
    evaluator = Evaluator(spline._basis, local_points)
    local_target = mapping.point_to_local(point, "point is not finite after mapping")
    local_epsilon = mapping.scalar_to_local(
        epsilon, "epsilon is not finite after mapping"
    )
    prev_distance = float("inf")
    u = start_t + span * 0.5

    # Initialization phase
    t = np.linspace(start_t, end_t, init, endpoint=True)
    chk_points = list(evaluator.points(t))
    for u1, p in zip(t, chk_points):
        distance = local_target.distance(p)
        if distance < prev_distance:
            u = float(u1)
            prev_distance = distance

    no_progress_counter: int = 0
    for iteration in range(max_iterations):
        # Evaluate the B-spline curve at the current parameter value
        p, dpdu = evaluator.derivative(u, n=1)

        # Calculate the difference between the current point and the target point
        diff = p - local_target

        # Check if the difference is within the desired epsilon
        distance = diff.magnitude
        if distance < local_epsilon:
            break  # goal reached
        if math.isclose(prev_distance, distance):
            no_progress_counter += 1
            if no_progress_counter > 2:
                break
        else:
            no_progress_counter = 0
        prev_distance = distance

        # Update the parameter value using Newton's method
        derivative_scale = max(abs(dpdu.x), abs(dpdu.y), abs(dpdu.z))
        if derivative_scale == 0.0 or not math.isfinite(derivative_scale):
            break
        unit_derivative = dpdu / derivative_scale
        denominator = unit_derivative.dot(unit_derivative)
        if denominator == 0.0 or not math.isfinite(denominator):
            break
        numerator = diff.dot(unit_derivative)
        if not math.isfinite(numerator):
            break
        step = (numerator / denominator) / derivative_scale
        if math.isnan(step):
            break
        if math.isinf(step):
            next_u = start_t if step > 0.0 else end_t
        else:
            next_u = u - step
        if not math.isfinite(next_u):
            break

        # Clamp the parameter value within the valid range
        if next_u <= start_t:
            u = start_t
        elif next_u >= end_t:
            u = end_t
        else:
            u = next_u
    if not math.isfinite(u):
        return start_t
    return min(max(u, start_t), end_t)


class Measurement:
    """B-spline measurement tool.

    All measurements are based on the approximated curve. The approximation
    uses parameters from the active domain of the B-spline. The tool uses
    local coordinates and handles zero-length curves and collapsed parameter
    intervals.

    Args:
        spline: B-spline curve
        segments: integer segment count in the range [1, 1000000]

    Raises:
        TypeError: an argument has an invalid type
        ValueError: `segments` is outside the range [1, 1000000]

    .. versionadded:: 1.4

    """

    def __init__(self, spline: BSpline, segments: int) -> None:
        if not isinstance(spline, BSpline):
            raise TypeError(f"BSpline instance expected, got {type(spline)}")
        segments = _validate_bounded_count(segments, "segments")
        self._spline = spline
        start_t, end_t = _spline_domain(spline)
        self._parameters = np.linspace(start_t, end_t, segments + 1, endpoint=True)
        local_control_points, mapping = localize_points(list(spline.control_points))
        evaluator = Evaluator(spline._basis, local_control_points)
        local_points = list(evaluator.points(self._parameters))
        world_points = [
            mapping.to_world(point, "measurement produces non-finite points")
            for point in local_points
        ]
        bbox = BoundingBox(world_points)
        self.extmin = bbox.extmin
        self.extmax = bbox.extmax
        local_distances = self._measure(local_points)
        self._distances = np.array(
            [
                mapping.scalar_to_world(
                    float(distance), "measurement produces non-finite distances"
                )
                for distance in local_distances
            ],
            dtype=np.float64,
        )
        self._offsets = np.cumsum(self._distances)  # distance along curve from start

    @staticmethod
    def _measure(points: list[Vec3]) -> np.typing.NDArray:
        prev = points[0]
        distances = np.zeros(len(points), dtype=np.float64)
        for index, point in enumerate(points):
            distances[index] = prev.distance(point)
            prev = point
        return distances

    @property
    def length(self) -> float:
        """Returns the approximated length of the B-spline."""
        return float(self._offsets[-1])

    def distance(self, t: float) -> float:
        """Returns the distance along the curve from the start point for the
        given parameter `t`.

        Parameters outside the active domain return 0.0 or the total length.

        Raises:
            TypeError: `t` is not a real number
            ValueError: `t` is non-finite

        """
        t = as_float(t, "t")
        start_t, end_t = _spline_domain(self._spline)
        if t <= start_t:
            return 0.0
        if t >= end_t:
            return self.length
        params = self._parameters
        # params[index - 1] <= t < params[index]
        index = int(np.searchsorted(params, t, side="right"))
        if index >= len(params):
            return self.length
        t1 = params[index - 1]
        t2 = params[index]
        if t2 <= t1:
            return float(self._offsets[index - 1])
        distance = self._distances[index] * ((t - t1) / (t2 - t1))
        return float(self._offsets[index - 1] + distance)

    def param_at(self, distance: float) -> float:
        """Returns the parameter `t` for a given distance along the curve from
        the start point.

        Distances outside the curve length return the start or end parameter of
        the active domain. The method skips zero-length segments.

        Raises:
            TypeError: `distance` is not a real number
            ValueError: `distance` is non-finite

        """
        distance = as_float(distance, "distance")
        start_t, end_t = _spline_domain(self._spline)
        total_length = self.length
        if distance <= 0.0:
            return start_t
        if total_length <= 0.0 or distance >= total_length:
            return end_t
        index = int(np.searchsorted(self._offsets, distance, side="left"))
        if index <= 0:
            return start_t
        params = self._parameters
        if index >= len(params):
            return end_t
        prev = index - 1
        prev_distance = distance - self._offsets[prev]
        t1 = params[prev]
        t2 = params[index]
        segment_length = self._distances[index]
        if segment_length <= 0.0:
            return float(t1)
        return float(t1 + (t2 - t1) * (prev_distance / segment_length))

    def divide(self, count: int) -> list[float]:
        """Returns parameters for dividing the curve into `count` segments of
        equal length.

        The method returns only the dividing parameters. The start and end
        parameters of the active domain are not included. For example,
        dividing a B-spline by 3 returns two parameters [t1, t2] that divide
        the B-spline into 3 parts of equal length.

        Raises:
            TypeError: `count` is not an integer
            ValueError: `count` is less than 1

        """
        count = _as_int(count, "count")
        if count < 1:
            raise ValueError(f"invalid count: {count}")
        total_length: float = self.length
        if total_length <= 0.0:
            return []
        _, end_t = _spline_domain(self._spline)
        result: list[float] = []
        for index in range(1, count):
            t = self.param_at(total_length * index / count)
            if not math.isclose(end_t, t):
                result.append(t)
        return result


def split_bspline(spline: BSpline, t: float) -> tuple[BSpline, BSpline]:
    """Splits a B-spline at a parameter t.

    The parameter t has to be inside the domain of the B-spline, which is
    0 < t < max_t for clamped B-splines and knots[order-1] < t < knots[count]
    for unclamped B-splines. An existing knot replaces a nearly equal t. The
    split point can differ from t by 1e-12 or by 1e-12 times the domain span
    for tiny domains.

    Raises:
        TypeError: `t` is not a real number
        ValueError: `t` is non-finite or not inside the domain of the B-spline

    .. versionadded:: 1.4

    """
    if not isinstance(spline, BSpline):
        raise TypeError(f"BSpline instance expected, got {type(spline)}")
    order = spline.order
    source_knots = spline.knots()
    t = as_float(t, "t")
    start, end = _spline_domain(spline)
    domain_span = end - start
    tol = 1e-12
    if domain_span > 0.0 and math.isfinite(domain_span):
        tol = min(tol, domain_span * 1e-12)

    # Use the existing knot if t is nearly equal, this avoids tiny knot intervals
    nearest = min(source_knots, key=lambda k: abs(k - t))
    if math.isclose(nearest, t, rel_tol=0.0, abs_tol=tol):
        t = nearest

    if t <= start + tol or t >= end - tol:
        raise ValueError(f"t must be inside the spline domain: {start} < t < {end}")

    # Clamp spline at parameter t. Insert only the missing knots; existing knots
    # count toward the order.
    spline = spline.knot_refinement([t] * (order - source_knots.count(t)))

    knots = list(spline.knots())
    # Determine the knot span
    span = bisect.bisect_right(knots, t)

    # Calculate the new knot vectors
    knots1 = knots[:span]
    knots2 = [t] * order + knots[span:]

    # Split control points
    points = spline.control_points
    split_index = len(knots1) - order
    points1 = points[:split_index]
    points2 = points[split_index:]
    weights1: Sequence[float] = []
    weights2: Sequence[float] = []
    weights = spline.weights()
    if len(weights):
        weights1 = weights[:split_index]
        weights2 = weights[split_index:]
    return (
        BSpline(points1, order, knots=knots1, weights=weights1),
        BSpline(points2, order, knots=knots2, weights=weights2),
    )


def round_knots(knots: list[float], tolerance: float) -> list[float]:
    """Returns rounded knot-values.

    The `tolerance` defines the minimal difference between two knot values like
    1e-9. Non-positive tolerances and tolerances of 1.0 or greater return the
    input list unchanged.

    Args:
        knots: sequence of finite knot values
        tolerance: finite tolerance value

    Returns:
        list of rounded knot values, or the original `knots` list

    Raises:
        TypeError: an argument has an invalid type
        ValueError: `tolerance` is non-finite or `knots` contains non-finite
            values

    """
    tolerance = as_float(tolerance, "tolerance")
    knot_values = as_float_list(knots)
    if tolerance <= 0.0:
        return knots
    ndigits = -int(math.log10(tolerance))  # e.g. log10(0.0001) = -4.0
    if ndigits <= 0:
        return knots
    return [round(k, ndigits=ndigits) for k in knot_values]
