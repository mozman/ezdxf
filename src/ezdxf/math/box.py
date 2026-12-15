# Copyright (c) 2019-2026, Manfred Moitzi
# License: MIT License
from __future__ import annotations
from typing import Sequence, Iterable, Iterator
import math
from ezdxf.math import Vec2, UVec
from .bbox import BoundingBox2d
from .line import ConstructionLine


ABS_TOL = 1e-12

__all__ = ["ConstructionBox"]


class ConstructionBox:
    """Construction tool for 2D rectangles.

    The rectangle is defined by its center point, width, height and rotation
    angle in degrees.

    Args:
        center: center point as :class:`Vec2` compatible object
        width: width of the rectangle, the absolute value is used
        height: height of the rectangle, the absolute value is used
        angle: rotation angle in degrees

    """

    def __init__(
        self,
        center: UVec = (0, 0),
        width: float = 1,
        height: float = 1,
        angle: float = 0,
    ):
        self._center = Vec2(center)
        self._width: float = abs(width)
        self._height: float = abs(height)
        self._angle: float = angle  # in degrees
        # corners: lower left, lower right, upper right, upper left:
        self._corners: Sequence[Vec2] = tuple()
        self._tainted: bool = True

    @classmethod
    def from_points(cls, p1: UVec, p2: UVec) -> ConstructionBox:
        """Creates a box from two opposite corner points.

        The sides of the box are parallel to the x- and y-axis.

        Args:
            p1: first corner as :class:`Vec2` compatible object
            p2: second corner as :class:`Vec2` compatible object

        Returns:
            The new :class:`ConstructionBox` object.

        """
        _p1 = Vec2(p1)
        _p2 = Vec2(p2)
        width: float = abs(_p2.x - _p1.x)
        height: float = abs(_p2.y - _p1.y)
        center: Vec2 = _p1.lerp(_p2)
        return cls(center=center, width=width, height=height)

    def update(self) -> None:
        """Updates the cached corner points after changes."""
        if not self._tainted:
            return
        center = self.center
        u, v = self._local_axes()
        w2 = u * (self._width * 0.5)
        h2 = v * (self._height * 0.5)
        self._corners = (
            center - w2 - h2,  # lower left
            center + w2 - h2,  # lower right
            center + w2 + h2,  # upper right
            center - w2 + h2,  # upper left
        )
        self._tainted = False

    def _local_axes(self) -> tuple[Vec2, Vec2]:
        angle = math.radians(self._angle)
        cos_a = math.cos(angle)
        sin_a = math.sin(angle)
        return Vec2(cos_a, sin_a), Vec2(-sin_a, cos_a)

    def _local_tolerance(self) -> float:
        return ABS_TOL * max(1.0, self._width, self._height)

    @property
    def bounding_box(self) -> BoundingBox2d:
        """Returns the bounding box as :class:`BoundingBox2d` object."""
        return BoundingBox2d(self.corners)

    @property
    def center(self) -> Vec2:
        """Center point of the box as :class:`Vec2` object."""
        return self._center

    @center.setter
    def center(self, c: UVec) -> None:
        self._center = Vec2(c)
        self._tainted = True

    @property
    def width(self) -> float:
        """Width of the box."""
        return self._width

    @width.setter
    def width(self, w: float) -> None:
        self._width = abs(w)
        self._tainted = True

    @property
    def height(self) -> float:
        """Height of the box."""
        return self._height

    @height.setter
    def height(self, h: float) -> None:
        self._height = abs(h)
        self._tainted = True

    @property
    def incircle_radius(self) -> float:
        """Radius of the largest circle inside the box."""
        return min(self._width, self._height) * 0.5

    @property
    def circumcircle_radius(self) -> float:
        """Radius of the smallest circle around the box."""
        return math.hypot(self._width, self._height) * 0.5

    @property
    def angle(self) -> float:
        """Rotation angle of the box in degrees."""
        return self._angle

    @angle.setter
    def angle(self, a: float) -> None:
        self._angle = a
        self._tainted = True

    @property
    def corners(self) -> Sequence[Vec2]:
        """Returns the corner points as sequence of :class:`Vec2` objects.

        The corner order is lower-left, lower-right, upper-right and
        upper-left relative to the box orientation.
        """
        self.update()
        return self._corners

    def __iter__(self) -> Iterator[Vec2]:
        """Yields the corner points as :class:`Vec2` objects."""
        return iter(self.corners)

    def __getitem__(self, corner) -> Vec2:
        """Returns the corner point at `corner`.

        Slicing is supported like for a ``list``.
        """
        return self.corners[corner]

    def __repr__(self) -> str:
        """Returns the string representation of the box as
        ``ConstructionBox(center, width, height, angle)``.
        """
        return (
            f"ConstructionBox({self.center}, {self.width}, {self.height}, {self.angle})"
        )

    def translate(self, dx: float, dy: float) -> None:
        """Moves the box by `dx` along the x-axis and by `dy` along the y-axis.

        Args:
            dx: translation in x-axis direction
            dy: translation in y-axis direction

        """
        self.center += Vec2(dx, dy)

    def expand(self, dw: float, dh: float) -> None:
        """Expands the box by `dw` in width and by `dh` in height.

        Args:
            dw: width change
            dh: height change

        """
        self.width += dw
        self.height += dh

    def scale(self, sw: float, sh: float) -> None:
        """Scales the box by `sw` in width and by `sh` in height.

        Args:
            sw: width scale factor
            sh: height scale factor

        """
        self.width *= sw
        self.height *= sh

    def rotate(self, angle: float) -> None:
        """Rotates the box by `angle` degrees around its center.

        Args:
            angle: rotation angle in degrees

        """
        self.angle += angle

    def is_inside(self, point: UVec) -> bool:
        """Returns ``True`` if `point` is inside or on the border of the box.

        Args:
            point: point to test as :class:`Vec2` compatible object

        """
        point = Vec2(point)
        u, v = self._local_axes()
        offset = point - self._center
        tol = self._local_tolerance()
        return (
            abs(offset.dot(u)) <= self._width * 0.5 + tol
            and abs(offset.dot(v)) <= self._height * 0.5 + tol
        )

    def is_any_corner_inside(self, other: ConstructionBox) -> bool:
        """Returns ``True`` if any corner of `other` is inside this box.

        Args:
            other: other box

        """
        return any(self.is_inside(p) for p in other.corners)

    def is_overlapping(self, other: ConstructionBox) -> bool:
        """Returns ``True`` if this box and `other` box overlap or touch.

        Args:
            other: other box

        """
        axes = self._local_axes()
        other_axes = other._local_axes()
        delta = other.center - self.center
        tolerance = max(self._local_tolerance(), other._local_tolerance())
        for axis in (*axes, *other_axes):
            radius = (
                abs(axis.dot(axes[0])) * self._width * 0.5
                + abs(axis.dot(axes[1])) * self._height * 0.5
                + abs(axis.dot(other_axes[0])) * other._width * 0.5
                + abs(axis.dot(other_axes[1])) * other._height * 0.5
            )
            if abs(axis.dot(delta)) > radius + tolerance:
                return False
        return True

    def border_lines(self) -> Sequence[ConstructionLine]:
        """Returns the border lines of the box.

        Returns:
            Tuple of four :class:`ConstructionLine` objects in corner order.

        """
        p1, p2, p3, p4 = self.corners
        return (
            ConstructionLine(p1, p2),
            ConstructionLine(p2, p3),
            ConstructionLine(p3, p4),
            ConstructionLine(p4, p1),
        )

    def intersect(self, line: ConstructionLine) -> list[Vec2]:
        """Returns the intersection points of `line` and the box border lines.

        Args:
            line: line to intersect with the border lines

        Returns:
            Sorted list of intersection points as :class:`Vec2` objects:

            =========== ==========================================
            List length Description
            =========== ==========================================
            0           no intersection
            1           `line` touches the box at one point
            2           `line` intersects the border lines
            =========== ==========================================

        """
        u, v = self._local_axes()
        center = self._center
        start_offset = line.start - center
        end_offset = line.end - center
        p0 = Vec2(start_offset.dot(u), start_offset.dot(v))
        p1 = Vec2(end_offset.dot(u), end_offset.dot(v))
        w2 = self._width * 0.5
        h2 = self._height * 0.5
        tol = self._local_tolerance()
        dx = p1.x - p0.x
        dy = p1.y - p0.y
        local_points: list[Vec2] = []

        # Intersect the line segment with the vertical border lines:
        if abs(dx) > ABS_TOL:
            for x in (-w2, w2):
                t = (x - p0.x) / dx
                if -ABS_TOL <= t <= 1.0 + ABS_TOL:
                    y = p0.y + t * dy
                    if -h2 - tol <= y <= h2 + tol:
                        local_points.append(Vec2(x, y))

        # Intersect the line segment with the horizontal border lines:
        if abs(dy) > ABS_TOL:
            for y in (-h2, h2):
                t = (y - p0.y) / dy
                if -ABS_TOL <= t <= 1.0 + ABS_TOL:
                    x = p0.x + t * dx
                    if -w2 - tol <= x <= w2 + tol:
                        local_points.append(Vec2(x, y))

        result: list[Vec2] = []
        for local_point in local_points:
            point = center + u * local_point.x + v * local_point.y
            if not any(point.isclose(p, abs_tol=tol) for p in result):
                result.append(point)
        return sorted(result)
