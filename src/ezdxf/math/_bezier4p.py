# Copyright (c) 2010-2026 Manfred Moitzi
# License: MIT License
# IMPORTANT: This pure Python implementation must not import Cython objects
# from ezdxf.acc. Keep it independent of the optional acceleration modules.
from __future__ import annotations
from typing import (
    TYPE_CHECKING,
    Iterable,
    Iterator,
    Sequence,
    TypeVar,
    Generic,
)
import math

# The pure Python implementation can't import from ._ctypes or ezdxf.math!
from ._vector import Vec3, Vec2
from ._matrix44 import Matrix44
from ._construct import arc_angle_span_deg
from ._bezier_utils import (
    MAX_SEGMENTS,
    as_float,
    as_segment_count,
    approximate_curve,
    curve_length,
    flatten_curve,
    normalize_points,
)

if TYPE_CHECKING:
    from ezdxf.math import UVec
    from ezdxf.math.ellipse import ConstructionEllipse

__all__ = [
    "Bezier4P",
    "cubic_bezier_arc_parameters",
    "cubic_bezier_from_arc",
    "cubic_bezier_from_ellipse",
]

T = TypeVar("T", Vec2, Vec3)


class Bezier4P(Generic[T]):
    """Implements an optimized cubic `Bézier curve`_ with four control points.

    A `Bézier curve`_ is a parametric curve. The parameter `t` goes from 0 to
    1. At 0 the curve passes the first control point, and at 1 it passes the
    fourth control point. The class accepts :class:`Vec2` and :class:`Vec3`
    objects as input and stores all control points as :class:`Vec3` objects.
    Instances are immutable.

    Args:
        defpoints: sequence of exactly four control points as :class:`Vec2`
            or :class:`Vec3` objects.

    Raises:
        ValueError: `defpoints` does not contain exactly four points.
        TypeError: a control point is not a :class:`Vec2` or :class:`Vec3`
            object.

    """

    __slots__ = ("_defpoints", "_control_points", "_offset")

    def __init__(self, defpoints: Sequence[T]):
        if len(defpoints) != 4:
            raise ValueError("Four control points required.")
        p0, p1, p2, p3 = defpoints
        points = normalize_points((p0, p1, p2, p3))
        self._defpoints: tuple[Vec3, Vec3, Vec3, Vec3] = (
            points[0],
            points[1],
            points[2],
            points[3],
        )
        # The start point is the curve offset:
        offset = self._defpoints[0]
        self._offset: Vec3 = offset
        # Moving the curve to the origin reduces floating point errors:
        self._control_points: tuple[Vec3, Vec3, Vec3, Vec3] = (
            self._defpoints[0] - offset,
            self._defpoints[1] - offset,
            self._defpoints[2] - offset,
            self._defpoints[3] - offset,
        )

    def __reduce__(self):
        return Bezier4P, (self.control_points,)

    @property
    def start_point(self) -> Vec3:
        """Start point of the curve as :class:`Vec3` object (read-only)."""
        return self._defpoints[0]

    @property
    def end_point(self) -> Vec3:
        """End point of the curve as :class:`Vec3` object (read-only)."""
        return self._defpoints[3]

    @property
    def control_points(self) -> tuple[Vec3, Vec3, Vec3, Vec3]:
        """Control points as tuple of four :class:`Vec3` objects."""
        return self._defpoints

    def tangent(self, t: float) -> Vec3:
        """Returns the direction vector of the tangent at parameter `t`.

        Args:
            t: curve parameter in the range [0, 1].

        Raises:
            TypeError: `t` is not a real number.
            ValueError: `t` is outside the range [0, 1].

        """
        t = as_float(t)
        if not (0 <= t <= 1.0):
            raise ValueError("t not in range [0 to 1]")
        return self._get_curve_tangent(t)

    def point(self, t: float) -> Vec3:
        """Returns the curve point at parameter `t`.

        Args:
            t: curve parameter in the range [0, 1].

        Raises:
            TypeError: `t` is not a real number.
            ValueError: `t` is outside the range [0, 1].

        """
        t = as_float(t)
        if not (0 <= t <= 1.0):
            raise ValueError("t not in range [0 to 1]")
        if t == 0.0:
            return self.start_point
        if t == 1.0:
            return self.end_point
        return self._get_curve_point(t)

    def approximate(self, segments: int) -> list[Vec3]:
        """Returns an approximation of the curve as a list of vertices.

        The result contains `segments` + 1 :class:`Vec3` points.

        Args:
            segments: count of approximation segments in the range
                [1, 1000000].

        Returns:
            List of :class:`Vec3` points.

        Raises:
            TypeError: `segments` is not an integer.
            ValueError: `segments` is outside the range [1, 1000000].

        """
        return approximate_curve(self, segments)

    def flattening(self, distance: float, segments: int = 4) -> list[Vec3]:
        """Returns an adaptive recursive flattening of the curve.

        The method subdivides each initial segment until the distance from the
        curve midpoint to the chord midpoint is less than `distance`.

        A small `distance` can generate a very large output for untrusted input.
        The caller must limit `distance`, `segments` and the total curve size.

        Args:
            distance: maximum distance from the curve midpoint to the chord
                midpoint, must be a positive finite number.
            segments: minimum count of initial approximation segments in the
                range [1, 1000000].

        Returns:
            List of :class:`Vec3` points.

        Raises:
            TypeError: a numeric argument has an invalid type.
            ValueError: `distance` is not positive and finite, or `segments` is
                outside the range [1, 1000000].
            RecursionError: the subdivision depth exceeds the recursion limit.
                Check the input coordinates for very large or non-finite values.

        """
        return flatten_curve(self, distance, segments)

    def _get_curve_point_local(self, t: float) -> Vec3:
        # 1st control point (p0) is always (0, 0, 0)
        # => p0 * a is always (0, 0, 0)
        _, p1, p2, p3 = self._control_points
        t2 = t * t
        _1_minus_t = 1.0 - t
        # a = _1_minus_t_square * _1_minus_t
        b = 3.0 * _1_minus_t * _1_minus_t * t
        c = 3.0 * _1_minus_t * t2
        d = t2 * t
        return p1 * b + p2 * c + p3 * d

    def _get_curve_point(self, t: float) -> Vec3:
        # add offset at last - it is maybe very large
        return self._get_curve_point_local(t) + self._offset

    def _get_curve_tangent(self, t: float) -> Vec3:
        # tangent vector is independent from offset location!
        # 1st control point (p0) is always (0, 0, 0)
        # => p0 * a is always (0, 0, 0)
        _, p1, p2, p3 = self._control_points
        t2 = t * t
        # a = -3.0 * (1.0 - t) ** 2
        b = 3.0 * (1.0 - 4.0 * t + 3.0 * t2)
        c = 3.0 * t * (2.0 - 3.0 * t)
        d = 3.0 * t2
        return p1 * b + p2 * c + p3 * d

    def approximated_length(self, segments: int = 128) -> float:
        """Returns the estimated curve length as polyline approximation.

        Args:
            segments: count of approximation segments in the range
                [1, 1000000]. The default is 128.

        Returns:
            Estimated curve length.

        Raises:
            TypeError: `segments` is not an integer.
            ValueError: `segments` is outside the range [1, 1000000].

        """
        return curve_length(self, segments)

    def reverse(self) -> Bezier4P[Vec3]:
        """Returns a new curve with the control points in reverse order."""
        return Bezier4P(tuple(reversed(self.control_points)))

    def transform(self, m: Matrix44) -> Bezier4P[Vec3]:
        """Returns a new transformed curve as 3D curve.

        Args:
            m: 4x4 transformation matrix (:class:`~ezdxf.math.Matrix44`).

        Raises:
            TypeError: `m` is not a :class:`~ezdxf.math.Matrix44` object.

        """
        if not isinstance(m, Matrix44):
            raise TypeError("m must be a Matrix44 object")
        defpoints = Vec3.generate(self.control_points)
        return Bezier4P(tuple(m.transform_vertices(defpoints)))


def cubic_bezier_from_arc(
    center: UVec = (0, 0, 0),
    radius: float = 1,
    start_angle: float = 0,
    end_angle: float = 360,
    segments: int = 1,
) -> Iterator[Bezier4P[Vec3]]:
    """Returns an approximation of a circular 2D arc as cubic Bézier curves.

    The function normalizes the start angle to the range [0, 2π) and measures
    the arc counter-clockwise from the start angle to the end angle.

    Args:
        center: circle center as :class:`Vec3` compatible object.
        radius: circle radius.
        start_angle: start angle in degrees.
        end_angle: end angle in degrees.
        segments: count of Bézier curve segments in the range
            [1, 1000000]. The arc uses at least one segment for each quarter
            (90 deg).

    Returns:
        Iterator of :class:`Bezier4P` objects.

    Raises:
        TypeError: a point or numeric argument has an invalid type.
        ValueError: `radius` or an angle is not finite, or `segments` is
            outside the range [1, 1000000].

    """
    center_ = Vec3(center)
    radius_ = as_float(radius)
    start_ = as_float(start_angle)
    end_ = as_float(end_angle)
    count = as_segment_count(segments)
    if not math.isfinite(radius_):
        raise ValueError("radius must be finite")
    if not math.isfinite(start_) or not math.isfinite(end_):
        raise ValueError("start_angle and end_angle must be finite numbers")
    return _cubic_bezier_from_arc(center_, radius_, start_, end_, count)


def _cubic_bezier_from_arc(
    center: Vec3,
    radius: float,
    start_angle: float,
    end_angle: float,
    segments: int,
) -> Iterator[Bezier4P[Vec3]]:
    angle_span = arc_angle_span_deg(start_angle, end_angle)
    if abs(angle_span) < 1e-9:
        return

    start_angle = math.radians(start_angle) % math.tau
    end_angle = start_angle + math.radians(angle_span)
    for control_points in cubic_bezier_arc_parameters(start_angle, end_angle, segments):
        defpoints = [center + (p * radius) for p in control_points]
        yield Bezier4P(defpoints)


def cubic_bezier_from_ellipse(
    ellipse: "ConstructionEllipse", segments: int = 1
) -> Iterator[Bezier4P[Vec3]]:
    """Returns an approximation of an elliptic arc as cubic Bézier curves.

    Args:
        ellipse: ellipse parameters as :class:`~ezdxf.math.ConstructionEllipse`
            object.
        segments: count of Bézier curve segments in the range
            [1, 1000000]. The arc uses at least one segment for each quarter
            (π/2).

    Returns:
        Iterator of :class:`Bezier4P` objects.

    Raises:
        TypeError: `segments` is not an integer.
        ValueError: `segments` is outside the range [1, 1000000].

    """
    count = as_segment_count(segments)
    return _cubic_bezier_from_ellipse(ellipse, count)


def _cubic_bezier_from_ellipse(
    ellipse: "ConstructionEllipse", segments: int
) -> Iterator[Bezier4P[Vec3]]:
    param_span = as_float(ellipse.param_span)
    if abs(param_span) < 1e-9:
        return
    start_angle = as_float(ellipse.start_param) % math.tau
    end_angle = start_angle + param_span
    while start_angle > end_angle:
        end_angle += math.tau

    center = Vec3(ellipse.center)
    x_axis = Vec3(ellipse.major_axis)
    y_axis = Vec3(ellipse.minor_axis)
    for defpoints in cubic_bezier_arc_parameters(start_angle, end_angle, segments):
        yield Bezier4P(tuple(center + x_axis * p.x + y_axis * p.y for p in defpoints))


# Circular arc to Bezier curve:
# Source: https://stackoverflow.com/questions/1734745/how-to-create-circle-with-b%C3%A9zier-curves
# Optimization: https://spencermortensen.com/articles/bezier-circle/
# actual c = 0.5522847498307935  = 4.0/3.0*(sqrt(2)-1.0) and max. deviation of ~0.03%
DEFAULT_TANGENT_FACTOR = 4.0 / 3.0  # 1.333333333333333333
# optimal c = 0.551915024494 and max. deviation of ~0.02%
OPTIMIZED_TANGENT_FACTOR = 1.3324407374108935
# Not sure if this is the correct way to apply this optimization,
# so i stick to the original version for now:
TANGENT_FACTOR = DEFAULT_TANGENT_FACTOR

_HALF_PI = math.pi / 2.0
_FLOAT_EPSILON = 2.220446049250313e-16
_SNAP_ULP_FACTOR = 64.0


def cubic_bezier_arc_parameters(
    start_angle: float, end_angle: float, segments: int = 1
) -> Iterator[tuple[Vec3, Vec3, Vec3, Vec3]]:
    """Yields the control points of cubic Bézier curves for a circular 2D arc.

    The arc has its center at (0, 0) and a radius of 1. Each tuple contains
    the start point, the first control point, the second control point and
    the end point.

    Args:
        start_angle: start angle in radians.
        end_angle: end angle in radians, must be greater than `start_angle`.
        segments: count of Bézier curve segments in the range
            [1, 1000000]. The arc uses at least one segment for each quarter
            (π/2).

    Returns:
        Iterator of control point tuples.

    Raises:
        TypeError: a numeric argument has an invalid type.
        ValueError: an angle is not finite, `segments` is outside the range
            [1, 1000000], the angle span requires more than 1000000 curve
            segments, or `end_angle` is not greater than `start_angle`.

    """
    start = as_float(start_angle)
    end = as_float(end_angle)
    count = as_segment_count(segments)
    if not math.isfinite(start) or not math.isfinite(end):
        raise ValueError("start_angle and end_angle must be finite numbers")
    delta_angle = end - start
    if not math.isfinite(delta_angle) or delta_angle <= 0.0:
        raise ValueError("Delta angle from start- to end angle has to be > 0.")
    ratio = delta_angle / _HALF_PI
    nearest = math.floor(ratio + 0.5)
    arc_count = math.ceil(ratio)
    if nearest >= 1:
        magnitude = max(abs(delta_angle), abs(nearest * _HALF_PI))
        # Snap quarter-multiple spans within a few ULPs to compensate for
        # rounding in angles derived from start and end angles.
        if abs(delta_angle - nearest * _HALF_PI) <= (
            _SNAP_ULP_FACTOR * _FLOAT_EPSILON * magnitude
        ):
            arc_count = nearest
    if arc_count > MAX_SEGMENTS:
        raise ValueError(f"arc segment count must be <= {MAX_SEGMENTS}")
    arc_count = max(arc_count, count)
    return _cubic_bezier_arc_parameters(start, delta_angle, arc_count)


def _cubic_bezier_arc_parameters(
    start_angle: float, delta_angle: float, arc_count: int
) -> Iterator[tuple[Vec3, Vec3, Vec3, Vec3]]:
    segment_angle = delta_angle / arc_count
    tangent_length = TANGENT_FACTOR * math.tan(segment_angle / 4.0)
    end_angle = start_angle + delta_angle
    start_point = Vec3.from_angle(start_angle)

    for index in range(1, arc_count + 1):
        if index == arc_count:
            angle = end_angle
        else:
            angle = start_angle + segment_angle * index
        end_point = Vec3.from_angle(angle)
        control_point_1 = start_point + (
            -start_point.y * tangent_length,
            start_point.x * tangent_length,
        )
        control_point_2 = end_point + (
            end_point.y * tangent_length,
            -end_point.x * tangent_length,
        )
        yield start_point, control_point_1, control_point_2, end_point
        start_point = end_point
