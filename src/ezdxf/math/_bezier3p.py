# Copyright (c) 2021-2026 Manfred Moitzi
# License: MIT License
# IMPORTANT: This pure Python implementation must not import Cython objects
# from ezdxf.acc. Keep it independent of the optional acceleration modules.
from __future__ import annotations
from typing import Sequence, Generic, TypeVar

# The pure Python implementation can't import from ._ctypes or ezdxf.math!
from ._vector import Vec3, Vec2
from ._matrix44 import Matrix44
from ._bezier_utils import (
    as_float,
    approximate_curve,
    curve_length,
    flatten_curve,
    normalize_points,
)


__all__ = ["Bezier3P"]


def check_if_in_valid_range(t: float) -> float:
    t = as_float(t)
    if not 0.0 <= t <= 1.0:
        raise ValueError("t not in range [0 to 1]")
    return t


T = TypeVar("T", Vec2, Vec3)


class Bezier3P(Generic[T]):
    """Implements an optimized quadratic `Bézier curve`_ with three control
    points.

    The curve starts at the first control point and ends at the third control
    point. The class accepts :class:`Vec2` and :class:`Vec3` objects as input
    and stores all control points as :class:`Vec3` objects. The class instances
    are immutable.

    Args:
        defpoints: sequence of exactly three control points as :class:`Vec2`
            or :class:`Vec3` objects.

    Raises:
        ValueError: `defpoints` does not contain exactly three points.
        TypeError: a control point is not a :class:`Vec2` or :class:`Vec3`
            object.

    """

    __slots__ = ("_defpoints", "_control_points", "_offset")

    def __init__(self, defpoints: Sequence[T]):
        if len(defpoints) != 3:
            raise ValueError("Three control points required.")
        p0, p1, p2 = defpoints
        points = normalize_points((p0, p1, p2))
        self._defpoints: tuple[Vec3, Vec3, Vec3] = (
            points[0],
            points[1],
            points[2],
        )
        # The start point is the curve offset:
        offset = self._defpoints[0]
        self._offset: Vec3 = offset
        # Moving the curve to the origin reduces floating point errors:
        self._control_points: tuple[Vec3, Vec3, Vec3] = (
            self._defpoints[0] - offset,
            self._defpoints[1] - offset,
            self._defpoints[2] - offset,
        )

    def __reduce__(self):
        return Bezier3P, (self.control_points,)

    @property
    def start_point(self) -> Vec3:
        """Start point of the curve as :class:`Vec3` object (read-only)."""
        return self._defpoints[0]

    @property
    def end_point(self) -> Vec3:
        """End point of the curve as :class:`Vec3` object (read-only)."""
        return self._defpoints[2]

    @property
    def control_points(self) -> tuple[Vec3, Vec3, Vec3]:
        """Control points as tuple of three :class:`Vec3` objects."""
        return self._defpoints

    def tangent(self, t: float) -> Vec3:
        """Returns the direction vector of the tangent at parameter `t`.

        Args:
            t: curve parameter in the range [0, 1].

        Raises:
            TypeError: `t` is not a real number.
            ValueError: `t` is outside the range [0, 1].

        """
        t = check_if_in_valid_range(t)
        return self._get_curve_tangent(t)

    def point(self, t: float) -> Vec3:
        """Returns the curve point at parameter `t`.

        Args:
            t: curve parameter in the range [0, 1].

        Raises:
            TypeError: `t` is not a real number.
            ValueError: `t` is outside the range [0, 1].

        """
        t = check_if_in_valid_range(t)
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

    def flattening(self, distance: float, segments: int = 4) -> list[Vec3]:
        """Returns an adaptive recursive flattening of the curve.

        The method subdivides each initial segment until the distance from the
        curve midpoint to the chord midpoint is less than `distance`. Monotone
        collinear segments are accepted without subdivision.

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
        _, p1, p2 = self._control_points
        _1_minus_t = 1.0 - t
        # a = (1 - t) ** 2
        b = 2.0 * t * _1_minus_t
        c = t * t
        return p1 * b + p2 * c

    def _get_curve_point(self, t: float) -> Vec3:
        # add offset at last - it is maybe very large
        return self._get_curve_point_local(t) + self._offset

    def _get_curve_tangent(self, t: float) -> Vec3:
        # tangent vector is independent from offset location!
        # 1st control point (p0) is always (0, 0, 0)
        # => p0 * a is always (0, 0, 0)
        _, p1, p2 = self._control_points
        # a = -2 * (1 - t)
        b = 2.0 - 4.0 * t
        c = 2.0 * t
        return p1 * b + p2 * c

    def reverse(self) -> Bezier3P[Vec3]:
        """Returns a new curve with the control points in reverse order."""
        return Bezier3P(tuple(reversed(self.control_points)))

    def transform(self, m: Matrix44) -> Bezier3P[Vec3]:
        """Returns a new transformed curve as 3D curve.

        Args:
            m: 4x4 transformation matrix (:class:`~ezdxf.math.Matrix44`).

        Raises:
            TypeError: `m` is not a :class:`~ezdxf.math.Matrix44` object.

        """
        if not isinstance(m, Matrix44):
            raise TypeError("m must be a Matrix44 object")
        defpoints = Vec3.generate(self.control_points)
        return Bezier3P(tuple(m.transform_vertices(defpoints)))
