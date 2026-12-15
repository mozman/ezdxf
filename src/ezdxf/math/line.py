# Copyright (c) 2010-2026, Manfred Moitzi
# License: MIT License
from __future__ import annotations
import math
from ezdxf.math import Vec2, intersection_line_line_2d, UVec
from .construct2d import is_point_left_of_line, TOLERANCE
from .bbox import BoundingBox2d


__all__ = ["ConstructionRay", "ConstructionLine", "ParallelRaysError"]


class ParallelRaysError(ArithmeticError):
    """Raised when an operation requires intersecting rays, but the rays are
    parallel.
    """


HALF_PI = math.pi / 2.0
ABS_TOL = 1e-12


class ConstructionRay:
    """Construction tool for infinite 2D rays.

    Args:
        p1: definition point 1
        p2: 2nd point that defines the ray direction, or ``None``
        angle: ray direction as angle in radians, or ``None``

    Raises:
        ValueError: if `p2` and `angle` are both ``None`` or if `p1` and `p2`
            are the same point

    """

    def __init__(self, p1: UVec, p2: UVec | None = None, angle: float | None = None):
        self._location = Vec2(p1)
        self._direction: Vec2
        self._angle: float

        if p2 is not None:
            offset = Vec2(p2) - self._location
            if offset.magnitude == 0.0:
                raise ValueError("p1 and p2 are identical")
            self._direction = offset.normalize()
            self._angle = self._direction.angle
        elif angle is not None:
            self._angle = float(angle)
            self._direction = Vec2.from_angle(angle)
        else:
            raise ValueError("p2 or angle required.")

        self._slope: float | None
        if abs(self._direction.x) <= ABS_TOL:
            self._slope = None
        else:
            self._slope = self._direction.y / self._direction.x
        self._is_vertical = self._slope is None
        self._is_horizontal = abs(self._direction.y) <= ABS_TOL

    @property
    def location(self) -> Vec2:
        """Location point of the ray as :class:`Vec2` object."""
        return self._location

    @property
    def direction(self) -> Vec2:
        """Normalized direction vector of the ray as :class:`Vec2` object."""
        return self._direction

    @property
    def slope(self) -> float | None:
        """Slope of the ray, or ``None`` if the ray is vertical."""
        return self._slope

    @property
    def angle(self) -> float:
        """Angle between the x-axis and the ray in radians."""
        return self._angle

    @property
    def angle_deg(self) -> float:
        """Angle between the x-axis and the ray in degrees."""
        return math.degrees(self._angle)

    @property
    def is_vertical(self) -> bool:
        """Returns ``True`` if the ray is parallel to the y-axis."""
        return self._is_vertical

    @property
    def is_horizontal(self) -> bool:
        """Returns ``True`` if the ray is parallel to the x-axis."""
        return self._is_horizontal

    def __repr__(self) -> str:
        return (
            f"ConstructionRay(p1=({self._location.x:.3f}, "
            f"{self._location.y:.3f}), angle={self._angle:.5f})"
        )

    def is_parallel(self, other: ConstructionRay) -> bool:
        """Returns ``True`` if the ray is parallel to `other`."""
        d1 = self._direction
        d2 = other._direction
        # The cross product of unit direction vectors is the sine of the
        # enclosed angle. The tolerance accepts two rays that deviate from the
        # same axis by up to ABS_TOL each.
        return abs(d1.x * d2.y - d1.y * d2.x) <= 2.0 * ABS_TOL

    def intersect(self, other: ConstructionRay) -> Vec2:
        """Returns the intersection point of the ray and `other` as
        :class:`Vec2` object.

        Raises:
            ParallelRaysError: if the rays are parallel

        """
        if self.is_parallel(other):
            raise ParallelRaysError("Rays are parallel")

        if self._is_vertical:
            x = self._location.x
            if other._is_horizontal:
                y = other._location.y
            else:
                y = other.yof(x)
            return Vec2(x, y)
        if other._is_vertical:
            x = other._location.x
            if self._is_horizontal:
                y = self._location.y
            else:
                y = self.yof(x)
            return Vec2(x, y)
        if self._is_horizontal:
            y = self._location.y
            return Vec2(other.xof(y), y)
        if other._is_horizontal:
            y = other._location.y
            return Vec2(self.xof(y), y)

        d1 = self._direction
        d2 = other._direction
        # Parametric intersection relative to self._location. Computing the
        # intersection point relative to a nearby location avoids catastrophic
        # cancellation for near-axis-aligned rays with large coordinates.
        # The is_parallel() guard above guarantees that denom is not zero.
        delta = other._location - self._location
        denom = d1.x * d2.y - d1.y * d2.x
        t = (delta.x * d2.y - delta.y * d2.x) / denom
        return self._location + d1 * t

    def orthogonal(self, location: UVec) -> ConstructionRay:
        """Returns the orthogonal ray through `location`."""
        return ConstructionRay(location, angle=self._angle + HALF_PI)

    def yof(self, x: float) -> float:
        """Returns the y-value of the ray at the x-axis value `x`.

        Raises:
            ArithmeticError: if the ray is vertical

        """
        if self._slope is None:
            raise ArithmeticError("Ray is vertical")
        # compute relative to the location point to avoid cancellation for large
        # coordinates
        return self._location.y + (float(x) - self._location.x) * self._slope

    def xof(self, y: float) -> float:
        """Returns the x-value of the ray at the y-axis value `y`.

        Raises:
            ArithmeticError: if the ray is horizontal

        """
        if self._slope is None:  # vertical ray
            return self._location.x
        elif self._is_horizontal:
            raise ArithmeticError("Ray is horizontal")
        # compute relative to the location point to avoid cancellation for large
        # coordinates
        return self._location.x + (float(y) - self._location.y) / self._slope

    def bisectrix(self, other: ConstructionRay) -> ConstructionRay:
        """Returns the bisector ray between `self` and `other`.

        Raises:
            ParallelRaysError: if the rays are parallel

        """
        intersection = self.intersect(other)
        # The sum of the unit direction vectors points along the internal
        # bisector and handles the wrap-around at the x-axis correctly.
        direction = self._direction + other._direction
        return ConstructionRay(intersection, angle=direction.angle)


class ConstructionLine:
    """Construction tool for 2D lines.

    The :class:`ConstructionLine` class is similar to :class:`ConstructionRay`,
    but has a start- and an endpoint. The direction of the line goes from the
    start- to the endpoint. "Left of line" is always in relation to this
    direction.

    Args:
        start: start point of the line as :class:`Vec2` compatible object
        end: end point of the line as :class:`Vec2` compatible object

    """

    def __init__(self, start: UVec, end: UVec):
        self.start = Vec2(start)
        self.end = Vec2(end)

    def __repr__(self) -> str:
        return f"ConstructionLine({self.start}, {self.end})"

    @property
    def bounding_box(self) -> BoundingBox2d:
        """Bounding box of the line as :class:`BoundingBox2d` object."""
        return BoundingBox2d((self.start, self.end))

    def translate(self, dx: float, dy: float) -> None:
        """Move the line by `dx` along the x-axis and by `dy` along the y-axis.

        Args:
            dx: translation in x-axis direction
            dy: translation in y-axis direction

        """
        v = Vec2(dx, dy)
        self.start += v
        self.end += v

    @property
    def sorted_points(self) -> tuple[Vec2, Vec2]:
        """Returns the start- and endpoint sorted by their :class:`Vec2` order."""
        return (
            (self.end, self.start) if self.start > self.end else (self.start, self.end)
        )

    @property
    def ray(self) -> ConstructionRay:
        """Collinear :class:`ConstructionRay`.

        Raises:
            ValueError: if the start and end points are identical

        """
        return ConstructionRay(self.start, self.end)

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, ConstructionLine):
            return NotImplemented
        return self.sorted_points == other.sorted_points

    def __lt__(self, other: object) -> bool:
        if not isinstance(other, ConstructionLine):
            return NotImplemented
        return self.sorted_points < other.sorted_points

    def length(self) -> float:
        """Returns the length of the line."""
        return (self.end - self.start).magnitude

    def midpoint(self) -> Vec2:
        """Returns the midpoint of the line as :class:`Vec2` object."""
        return self.start.lerp(self.end)

    @property
    def is_vertical(self) -> bool:
        """Returns ``True`` if the line is parallel to the y-axis."""
        return math.isclose(self.start.x, self.end.x, rel_tol=0.0, abs_tol=TOLERANCE)

    @property
    def is_horizontal(self) -> bool:
        """Returns ``True`` if the line is parallel to the x-axis."""
        return math.isclose(self.start.y, self.end.y, rel_tol=0.0, abs_tol=TOLERANCE)

    def inside_bounding_box(self, point: UVec) -> bool:
        """Returns ``True`` if `point` is inside the line bounding box."""
        return self.bounding_box.inside(point)

    def intersect(
        self, other: ConstructionLine, abs_tol: float = TOLERANCE
    ) -> Vec2 | None:
        """Returns the intersection point of the line and `other` as
        :class:`Vec2` object, or ``None`` if the lines have no intersection
        point.

        Args:
            other: other :class:`ConstructionLine`
            abs_tol: absolute tolerance for the intersection test

        """
        return intersection_line_line_2d(
            (self.start, self.end),
            (other.start, other.end),
            virtual=False,
            abs_tol=abs_tol,
        )

    def has_intersection(
        self, other: ConstructionLine, abs_tol: float = TOLERANCE
    ) -> bool:
        """Returns ``True`` if the line intersects `other`.

        Args:
            other: other :class:`ConstructionLine`
            abs_tol: absolute tolerance for the intersection test

        """
        return self.intersect(other, abs_tol=abs_tol) is not None

    def is_point_left_of_line(self, point: UVec, colinear: bool = False) -> bool:
        """Returns ``True`` if `point` is left of the line in relation to the
        line direction from start to end.

        Args:
            point: point to test
            colinear: if ``True``, a collinear point is also left of the line

        """
        return is_point_left_of_line(point, self.start, self.end, colinear=colinear)
