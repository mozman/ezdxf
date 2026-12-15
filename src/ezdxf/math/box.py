# Copyright (c) 2019-2026, Manfred Moitzi
# License: MIT License
from __future__ import annotations
from typing import Sequence, Iterator, overload
import math
from ezdxf.math import Vec2, UVec
from .bbox import BoundingBox2d
from .line import ConstructionLine


ABS_TOL = 1e-12
_ULP_FACTOR = 4.0

__all__ = ["ConstructionBox"]


def _ulp_tolerance(value: float) -> float:
    return _ULP_FACTOR * math.ulp(max(1.0, abs(value)))


def _axis_tolerance(
    dimension: float, axis: Vec2, x_scale: float, y_scale: float
) -> float:
    coord_tol = abs(axis.x) * _ulp_tolerance(x_scale) + abs(axis.y) * _ulp_tolerance(
        y_scale
    )
    return ABS_TOL * max(1.0, abs(dimension)) + coord_tol


def _clip_interval(
    seg_min: float,
    seg_max: float,
    border_min: float,
    border_max: float,
    tol: float,
) -> tuple[float, ...]:
    lo = max(seg_min, border_min)
    hi = min(seg_max, border_max)
    if lo > hi:
        if lo - hi > tol:
            return ()
        return (min(max(lo, border_min), border_max),)
    return lo, hi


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
        self._corners: tuple[Vec2, ...] = tuple()
        self._axis_u: Vec2 = Vec2(1, 0)
        self._axis_v: Vec2 = Vec2(0, 1)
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
        """Updates the cached local axes and corner points after changes.

        (internal API)
        """
        if not self._tainted:
            return
        angle = math.radians(self._angle)
        cos_a = math.cos(angle)
        sin_a = math.sin(angle)
        self._axis_u = Vec2(cos_a, sin_a)
        self._axis_v = Vec2(-sin_a, cos_a)
        center = self._center
        w2 = self._axis_u * (self._width * 0.5)
        h2 = self._axis_v * (self._height * 0.5)
        self._corners = (
            center - w2 - h2,  # lower left
            center + w2 - h2,  # lower right
            center + w2 + h2,  # upper right
            center - w2 + h2,  # upper left
        )
        self._tainted = False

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

    @overload
    def __getitem__(self, corner: int) -> Vec2: ...

    @overload
    def __getitem__(self, corner: slice) -> tuple[Vec2, ...]: ...

    def __getitem__(self, corner: int | slice) -> Vec2 | tuple[Vec2, ...]:
        """Returns the corner point or corner points at `corner`.

        Slicing is supported like for a ``list``.

        Args:
            corner: corner index or slice

        """
        self.update()
        if isinstance(corner, slice):
            return self._corners[corner]
        return self._corners[corner]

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

        Negative values shrink the box. The resulting dimensions are clamped
        to 0.0.

        Args:
            dw: width change
            dh: height change

        """
        self._width = max(0.0, self._width + dw)
        self._height = max(0.0, self._height + dh)
        self._tainted = True

    def scale(self, sw: float, sh: float) -> None:
        """Scales the box by `sw` in width and by `sh` in height.

        Negative scale factors are converted to their absolute values. Scaling
        a box around its center cannot mirror its orientation.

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
        self.update()
        center = self._center
        offset = point - center
        x_scale = max(abs(point.x), abs(center.x))
        y_scale = max(abs(point.y), abs(center.y))
        tol_u = _axis_tolerance(self._width, self._axis_u, x_scale, y_scale)
        tol_v = _axis_tolerance(self._height, self._axis_v, x_scale, y_scale)
        return (
            abs(offset.dot(self._axis_u)) <= self._width * 0.5 + tol_u
            and abs(offset.dot(self._axis_v)) <= self._height * 0.5 + tol_v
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
        self.update()
        other.update()
        axes = (self._axis_u, self._axis_v, other._axis_u, other._axis_v)
        delta = other._center - self._center
        x_scale = max(abs(self._center.x), abs(other._center.x))
        y_scale = max(abs(self._center.y), abs(other._center.y))
        for axis in axes:
            radius = (
                abs(axis.dot(self._axis_u)) * self._width * 0.5
                + abs(axis.dot(self._axis_v)) * self._height * 0.5
                + abs(axis.dot(other._axis_u)) * other._width * 0.5
                + abs(axis.dot(other._axis_v)) * other._height * 0.5
            )
            tolerance = _axis_tolerance(radius, axis, x_scale, y_scale)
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

        Segments collinear with a border line return the endpoints of the
        clipped overlap. A zero-length line on the border returns this point.

        Args:
            line: line to intersect with the border lines

        Returns:
            Sorted list of intersection points as :class:`Vec2` objects. The
            list is sorted in lexicographic :class:`Vec2` order and not along
            the line direction.

            =========== ==========================================
            List length Description
            =========== ==========================================
            0           no intersection
            1           `line` touches the box at one point
            2           `line` intersects the border lines
            =========== ==========================================

        """
        self.update()
        u = self._axis_u
        v = self._axis_v
        center = self._center
        start = line.start
        end = line.end
        start_offset = start - center
        end_offset = end - center
        p0 = Vec2(start_offset.dot(u), start_offset.dot(v))
        p1 = Vec2(end_offset.dot(u), end_offset.dot(v))
        w2 = self._width * 0.5
        h2 = self._height * 0.5
        x_scale = max(abs(start.x), abs(end.x), abs(center.x))
        y_scale = max(abs(start.y), abs(end.y), abs(center.y))
        tol_u = _axis_tolerance(self._width, u, x_scale, y_scale)
        tol_v = _axis_tolerance(self._height, v, x_scale, y_scale)
        dx = p1.x - p0.x
        dy = p1.y - p0.y
        local_points: list[Vec2] = []

        if dx == 0.0 and dy == 0.0:
            if self._is_on_border(p0, w2, h2, tol_u, tol_v):
                return [start]
            return []

        seg_xmin = min(p0.x, p1.x) - tol_u
        seg_xmax = max(p0.x, p1.x) + tol_u
        seg_ymin = min(p0.y, p1.y) - tol_v
        seg_ymax = max(p0.y, p1.y) + tol_v

        # Intersect the line segment with the vertical border lines:
        if abs(dx) > tol_u:
            for x in (-w2, w2):
                if not (seg_xmin <= x <= seg_xmax):
                    continue
                t = (x - p0.x) / dx
                y = p0.y + t * dy
                if seg_ymin <= y <= seg_ymax and -h2 - tol_v <= y <= h2 + tol_v:
                    local_points.append(Vec2(x, min(max(y, -h2), h2)))
        else:
            # Collinear overlap with vertical border lines:
            for x in (-w2, w2):
                if abs(p0.x - x) <= tol_u and abs(p1.x - x) <= tol_u:
                    local_points.extend(
                        Vec2(x, y)
                        for y in _clip_interval(
                            min(p0.y, p1.y), max(p0.y, p1.y), -h2, h2, tol_v
                        )
                    )

        # Intersect the line segment with the horizontal border lines:
        if abs(dy) > tol_v:
            for y in (-h2, h2):
                if not (seg_ymin <= y <= seg_ymax):
                    continue
                t = (y - p0.y) / dy
                x = p0.x + t * dx
                if seg_xmin <= x <= seg_xmax and -w2 - tol_u <= x <= w2 + tol_u:
                    local_points.append(Vec2(min(max(x, -w2), w2), y))
        else:
            # Collinear overlap with horizontal border lines:
            for y in (-h2, h2):
                if abs(p0.y - y) <= tol_v and abs(p1.y - y) <= tol_v:
                    local_points.extend(
                        Vec2(x, y)
                        for x in _clip_interval(
                            min(p0.x, p1.x), max(p0.x, p1.x), -w2, w2, tol_u
                        )
                    )

        unique_points: list[Vec2] = []
        for local_point in local_points:
            if not any(
                abs(local_point.x - point.x) <= tol_u
                and abs(local_point.y - point.y) <= tol_v
                for point in unique_points
            ):
                unique_points.append(local_point)
        result = [center + u * point.x + v * point.y for point in unique_points]
        return sorted(result)

    @staticmethod
    def _is_on_border(
        point: Vec2, w2: float, h2: float, tol_u: float, tol_v: float
    ) -> bool:
        on_vertical = abs(abs(point.x) - w2) <= tol_u and (
            -h2 - tol_v <= point.y <= h2 + tol_v
        )
        on_horizontal = abs(abs(point.y) - h2) <= tol_v and (
            -w2 - tol_u <= point.x <= w2 + tol_u
        )
        return on_vertical or on_horizontal
