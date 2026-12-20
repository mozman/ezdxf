# Copyright (c) 2010-2026 Manfred Moitzi
# License: MIT License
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
    1, where 0 is the first control point and 1 is the fourth control point.
    The class accepts :class:`Vec2` and :class:`Vec3` objects as input and
    stores all control points as :class:`Vec3` objects. The class instances are
    immutable.

    Args:
        defpoints: sequence of exactly four control points as :class:`Vec2`
            or :class:`Vec3` objects.

    Raises:
        ValueError: `defpoints` does not contain exactly four points.
        TypeError: a control point is not a :class:`Vec2` or :class:`Vec3`
            object.

    """

    __slots__ = ("_control_points", "_offset")

    def __init__(self, defpoints: Sequence[T]):
        if len(defpoints) != 4:
            raise ValueError("Four control points required.")
        p0, p1, p2, p3 = defpoints
        points = normalize_points((p0, p1, p2, p3))
        # The start point is the curve offset:
        offset = points[0]
        self._offset: Vec3 = offset
        # Moving the curve to the origin reduces floating point errors:
        self._control_points: tuple[Vec3, Vec3, Vec3, Vec3] = (
            points[0] - offset,
            points[1] - offset,
            points[2] - offset,
            points[3] - offset,
        )

    def __reduce__(self):
        return Bezier4P, (self.control_points,)

    @property
    def start_point(self) -> Vec3:
        """Start point of the curve as :class:`Vec3` object (read-only)."""
        return self._offset

    @property
    def end_point(self) -> Vec3:
        """End point of the curve as :class:`Vec3` object (read-only)."""
        return self._control_points[3] + self._offset

    @property
    def control_points(self) -> tuple[Vec3, Vec3, Vec3, Vec3]:
        """Control points as tuple of four :class:`Vec3` objects."""
        # ezdxf optimization: p0 is always (0, 0, 0)
        _, p1, p2, p3 = self._control_points
        offset = self._offset
        return offset, p1 + offset, p2 + offset, p3 + offset

    def tangent(self, t: float) -> Vec3:
        """Returns the direction vector of the tangent at parameter `t`.

        Args:
            t: curve parameter in the range [0, 1].

        Raises:
            ValueError: `t` is outside the range [0, 1].

        """
        if not (0 <= t <= 1.0):
            raise ValueError("t not in range [0 to 1]")
        return self._get_curve_tangent(t)

    def point(self, t: float) -> Vec3:
        """Returns the curve point at parameter `t`.

        Args:
            t: curve parameter in the range [0, 1].

        Raises:
            ValueError: `t` is outside the range [0, 1].

        """
        if not (0 <= t <= 1.0):
            raise ValueError("t not in range [0 to 1]")
        return self._get_curve_point(t)

    def approximate(self, segments: int) -> list[Vec3]:
        """Returns an approximation of the curve as a list of vertices.

        The result contains `segments` + 1 :class:`Vec3` points.

        Args:
            segments: count of approximation segments, must be >= 1.

        Returns:
            List of :class:`Vec3` points.

        Raises:
            TypeError: `segments` is not an integer.
            ValueError: `segments` is < 1.

        """
        return approximate_curve(self, segments)

    def flattening(self, distance: float, segments: int = 4) -> list[Vec3]:
        """Returns an adaptive recursive flattening of the curve.

        The method subdivides each initial segment until the distance from the
        curve midpoint to the chord midpoint is less than `distance`.

        Args:
            distance: maximum distance from the curve midpoint to the chord
                midpoint, must be a positive finite number.
            segments: minimum count of initial approximation segments, must be
                >= 1.

        Returns:
            List of :class:`Vec3` points.

        Raises:
            TypeError: a numeric argument has an invalid type.
            ValueError: `distance` is not positive and finite, or `segments` is
                < 1.
            RecursionError: the subdivision depth exceeds the recursion limit.
                Check the input coordinates for very large or non-finite values.

        """
        return flatten_curve(self, distance, segments)

    def _get_curve_point(self, t: float) -> Vec3:
        # 1st control point (p0) is always (0, 0, 0)
        # => p0 * a is always (0, 0, 0)
        # add offset at last - it is maybe very large
        _, p1, p2, p3 = self._control_points
        t2 = t * t
        _1_minus_t = 1.0 - t
        # a = _1_minus_t_square * _1_minus_t
        b = 3.0 * _1_minus_t * _1_minus_t * t
        c = 3.0 * _1_minus_t * t2
        d = t2 * t
        return p1 * b + p2 * c + p3 * d + self._offset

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
            segments: count of approximation segments, must be >= 1. The
                default is 128.

        Returns:
            Estimated curve length.

        Raises:
            TypeError: `segments` is not an integer.
            ValueError: `segments` is < 1.

        """
        return curve_length(self, segments)

    def reverse(self) -> Bezier4P[Vec3]:
        """Returns a new curve with the control points in reverse order."""
        return Bezier4P(tuple(reversed(self.control_points)))

    def transform(self, m: Matrix44) -> Bezier4P[Vec3]:
        """Returns a new transformed curve as 3D curve.

        Args:
            m: 4x4 transformation matrix (:class:`~ezdxf.math.Matrix44`).

        """
        defpoints = Vec3.generate(self.control_points)
        return Bezier4P(tuple(m.transform_vertices(defpoints)))


def cubic_bezier_from_arc(
    center: UVec = (0, 0, 0),
    radius: float = 1,
    start_angle: float = 0,
    end_angle: float = 360,
    segments: int = 1,
) -> Iterator[Bezier4P[Vec3]]:
    """Returns an approximation of a circular 2D arc by multiple cubic
    Bézier curves.

    Args:
        center: circle center as :class:`Vec3` compatible object
        radius: circle radius
        start_angle: start angle in degrees
        end_angle: end angle in degrees
        segments: count of Bézier curve segments. The value is at least one
            segment for each quarter (90 deg), 1 for as few as possible.

    """
    center_: Vec3 = Vec3(center)
    radius = float(radius)
    angle_span: float = arc_angle_span_deg(start_angle, end_angle)
    if abs(angle_span) < 1e-9:
        return

    s: float = start_angle
    start_angle = math.radians(s) % math.tau
    end_angle = math.radians(s + angle_span)
    while start_angle > end_angle:
        end_angle += math.tau

    for control_points in cubic_bezier_arc_parameters(start_angle, end_angle, segments):
        defpoints = [center_ + (p * radius) for p in control_points]
        yield Bezier4P(defpoints)


PI_2: float = math.pi / 2.0


def cubic_bezier_from_ellipse(
    ellipse: "ConstructionEllipse", segments: int = 1
) -> Iterator[Bezier4P[Vec3]]:
    """Returns an approximation of an elliptic arc by multiple cubic Bézier
    curves.

    Args:
        ellipse: ellipse parameters as :class:`~ezdxf.math.ConstructionEllipse`
            object
        segments: count of Bézier curve segments. The value is at least one
            segment for each quarter (π/2), 1 for as few as possible.

    """
    param_span: float = ellipse.param_span
    if abs(param_span) < 1e-9:
        return
    start_angle: float = ellipse.start_param % math.tau
    end_angle: float = start_angle + param_span
    while start_angle > end_angle:
        end_angle += math.tau

    def transform(points: Iterable[Vec3]) -> Iterator[Vec3]:
        center = Vec3(ellipse.center)
        x_axis: Vec3 = ellipse.major_axis
        y_axis: Vec3 = ellipse.minor_axis
        for p in points:
            yield center + x_axis * p.x + y_axis * p.y

    for defpoints in cubic_bezier_arc_parameters(start_angle, end_angle, segments):
        yield Bezier4P(tuple(transform(defpoints)))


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


def cubic_bezier_arc_parameters(
    start_angle: float, end_angle: float, segments: int = 1
) -> Iterator[tuple[Vec3, Vec3, Vec3, Vec3]]:
    """Yields cubic Bézier curve parameters for a circular 2D arc with center
    at (0, 0) and a radius of 1 in the form of [start point, 1. control point,
    2. control point, end point].

    Args:
        start_angle: start angle in radians
        end_angle: end angle in radians (end_angle > start_angle!)
        segments: count of Bézier curve segments. The value is at least one
            segment for each quarter (π/2).

    Raises:
        ValueError: `segments` is < 1 or `end_angle` is not greater than
            `start_angle`.

    """
    if segments < 1:
        raise ValueError("Invalid argument segments (>= 1).")
    delta_angle: float = end_angle - start_angle
    if delta_angle > 0:
        arc_count = max(math.ceil(delta_angle / math.pi * 2.0), segments)
    else:
        raise ValueError("Delta angle from start- to end angle has to be > 0.")

    segment_angle: float = delta_angle / arc_count
    tangent_length: float = TANGENT_FACTOR * math.tan(segment_angle / 4.0)

    angle: float = start_angle
    end_point: Vec3 = Vec3.from_angle(angle)
    for _ in range(arc_count):
        start_point = end_point
        angle += segment_angle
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
