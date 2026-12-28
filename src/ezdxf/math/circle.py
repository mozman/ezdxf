# Copyright (c) 2010-2026, Manfred Moitzi
# License: MIT License
from __future__ import annotations
from typing import Sequence, Iterator, Iterable
import math
import numpy as np

from ezdxf.math import Vec2, UVec
from .line import ConstructionRay, ConstructionLine
from .bbox import BoundingBox2d


HALF_PI = math.pi / 2.0
ABS_TOL = 1e-12

__all__ = ["ConstructionCircle"]


class ConstructionCircle:
    """Construction tool for 2D circles.

    Args:
        center: center point as :class:`Vec2` compatible object
        radius: circle radius, must be finite and > 0

    Raises:
        ValueError: if `radius` is not finite or <= 0

    """

    def __init__(self, center: UVec, radius: float = 1.0):
        self.center = Vec2(center)
        self.radius = float(radius)
        if not math.isfinite(self.radius) or self.radius <= 0.0:
            raise ValueError("Radius has to be finite and > 0.")

    def __str__(self) -> str:
        """Returns the string representation of the circle."""
        return f"ConstructionCircle({self.center}, {self.radius})"

    @staticmethod
    def from_3p(p1: UVec, p2: UVec, p3: UVec) -> ConstructionCircle:
        """Creates a circle from the three points `p1`, `p2` and `p3`.

        The points must be :class:`Vec2` compatible objects and must not be
        collinear.

        Args:
            p1: first point on the circle
            p2: second point on the circle
            p3: third point on the circle

        Returns:
            The new :class:`ConstructionCircle` object.

        Raises:
            ValueError: if the points are collinear, or if two points are
                coincident within tolerance

        """
        a = Vec2(p1)
        b = Vec2(p2) - a
        c = Vec2(p3) - a
        if b.is_null or c.is_null:
            raise ValueError("Duplicate points are not allowed.")
        cross = b.x * c.y - b.y * c.x
        if abs(cross) <= ABS_TOL * b.magnitude * c.magnitude:
            raise ValueError("Points are collinear.")
        b_length_squared = b.dot(b)
        c_length_squared = c.dot(c)
        # Circumcenter relative to p1:
        ux = (b_length_squared * c.y - b.y * c_length_squared) / (2.0 * cross)
        uy = (b.x * c_length_squared - b_length_squared * c.x) / (2.0 * cross)
        center = a + Vec2(ux, uy)
        return ConstructionCircle(center, center.distance(a))

    @property
    def bounding_box(self) -> BoundingBox2d:
        """Bounding box of the circle as :class:`BoundingBox2d` object."""
        radius = self.radius
        center = self.center
        return BoundingBox2d(
            (
                (center.x - radius, center.y - radius),
                (center.x + radius, center.y + radius),
            )
        )

    def translate(self, dx: float, dy: float) -> None:
        """Move the circle by `dx` along the x-axis and by `dy` along the
        y-axis.

        Args:
            dx: translation in x-axis direction
            dy: translation in y-axis direction

        """
        self.center += Vec2(dx, dy)

    def point_at(self, angle: float) -> Vec2:
        """Returns the point on the circle at `angle` as :class:`Vec2` object.

        Args:
            angle: angle in radians, counter-clockwise from the x-axis

        """
        return self.center + Vec2.from_angle(angle, self.radius)

    def vertices(self, angles: Iterable[float]) -> Iterator[Vec2]:
        """Yields the vertices of the circle for the `angles`.

        Args:
            angles: iterable of angles in radians, counter-clockwise from the
                x-axis

        """
        center = self.center
        radius = self.radius
        for angle in angles:
            yield center + Vec2.from_angle(angle, radius)

    def flattening(self, sagitta: float) -> Iterator[Vec2]:
        """Approximates the circle by vertices.

        Args:
            sagitta: maximum distance from the center of an arc segment to the
                center of its chord

        Yields:
            Vertices of a closed polygon. The first vertex is the same as the
            last vertex.

        """
        from .arc import arc_segment_count

        count = max(3, arc_segment_count(self.radius, math.tau, sagitta))
        yield from self.vertices(np.linspace(0.0, math.tau, count + 1))

    def inside(self, point: UVec) -> bool:
        """Returns ``True`` if `point` is inside or on the circle.

        Args:
            point: point to test as :class:`Vec2` compatible object

        """
        return self.radius >= self.center.distance(Vec2(point))

    def tangent(self, angle: float) -> ConstructionRay:
        """Returns the tangent at `angle` as :class:`ConstructionRay` object.

        Args:
            angle: angle in radians, counter-clockwise from the x-axis

        """
        point_on_circle = self.point_at(angle)
        return ConstructionRay(point_on_circle, angle=angle + HALF_PI)

    def intersect_ray(
        self, ray: ConstructionRay, abs_tol: float = 1e-10
    ) -> Sequence[Vec2]:
        """Returns the intersection points of the circle and `ray`.

        Args:
            ray: intersection ray
            abs_tol: absolute tolerance for the tangent test

        Returns:
            Tuple of intersection points as :class:`Vec2` objects:

            =========== ==========================================
            tuple size  Description
            =========== ==========================================
            0           no intersection
            1           ray touches the circle
            2           ray intersects the circle at two points
            =========== ==========================================

        """
        assert isinstance(ray, ConstructionRay)
        direction = ray.direction
        offset = self.center - ray.location
        # Normal vector from the closest point on the ray line to the center:
        normal_offset = offset - direction * offset.dot(direction)
        distance = normal_offset.magnitude
        closest = self.center - normal_offset
        if math.isclose(distance, self.radius, rel_tol=0.0, abs_tol=abs_tol):
            if distance == 0.0:
                return (self.point_at(ray.angle),)
            return (self.point_at((closest - self.center).angle),)
        if distance > self.radius:
            return ()
        half_chord = math.sqrt((self.radius - distance) * (self.radius + distance))
        return (
            closest - direction * half_chord,
            closest + direction * half_chord,
        )

    def intersect_line(
        self, line: ConstructionLine, abs_tol: float = 1e-10
    ) -> Sequence[Vec2]:
        """Returns the intersection points of the circle and `line`.

        Args:
            line: intersection line
            abs_tol: absolute tolerance for the tangent and endpoint tests

        Returns:
            Tuple of intersection points as :class:`Vec2` objects:

            =========== ==========================================
            tuple size  Description
            =========== ==========================================
            0           no intersection
            1           line intersects or touches the circle at one point
            2           line intersects the circle at two points
            =========== ==========================================

        """
        assert isinstance(line, ConstructionLine)
        return tuple(
            point
            for point in self.intersect_ray(line.ray, abs_tol=abs_tol)
            if is_point_in_line_range(line.start, line.end, point, abs_tol)
        )

    def intersect_circle(
        self, other: ConstructionCircle, abs_tol: float = 1e-10
    ) -> Sequence[Vec2]:
        """Returns the intersection points of the circle and `other`.

        Args:
            other: intersection circle
            abs_tol: absolute tolerance for the tangent test

        Returns:
            Tuple of intersection points as :class:`Vec2` objects:

            =========== ==========================================
            tuple size  Description
            =========== ==========================================
            0           no intersection
            1           the circles touch at one point
            2           the circles intersect at two points
            =========== ==========================================

        """
        assert isinstance(other, ConstructionCircle)
        r1 = self.radius
        r2 = other.radius
        offset = other.center - self.center
        distance = offset.magnitude
        if distance <= abs_tol:
            # Concentric circles do not intersect by definition.
            return ()
        d_max = r1 + r2
        d_min = abs(r1 - r2)
        external_tangent = math.isclose(distance, d_max, rel_tol=0.0, abs_tol=abs_tol)
        internal_tangent = math.isclose(distance, d_min, rel_tol=0.0, abs_tol=abs_tol)
        if not (d_min <= distance <= d_max or external_tangent or internal_tangent):
            return ()
        angle = offset.angle
        if external_tangent:
            return (self.point_at(angle),)
        if internal_tangent:
            if r1 >= r2:
                return (self.point_at(angle),)
            return (self.point_at(angle + math.pi),)

        unit = offset / distance
        # Distance from the circle center to the chord along the center line:
        base_distance = (distance * distance + (r1 - r2) * (r1 + r2)) / (2.0 * distance)
        half_chord_squared = (r1 - base_distance) * (r1 + base_distance)
        base = self.center + unit * base_distance
        if half_chord_squared <= 0.0:
            return (self.point_at((base - self.center).angle),)
        half_chord = math.sqrt(half_chord_squared)
        normal = unit.orthogonal()
        return (
            base + normal * half_chord,
            base - normal * half_chord,
        )


def is_point_in_line_range(
    start: Vec2, end: Vec2, point: Vec2, abs_tol: float = 0.0
) -> bool:
    """Returns ``True`` if `point` is in the range of the line from `start` to
    `end` or within `abs_tol` of an endpoint.
    """
    line_vector = end - start
    length_squared = line_vector.dot(line_vector)
    start_offset = point - start
    end_offset = point - end
    start_dist_sq = start_offset.dot(start_offset)
    end_dist_sq = end_offset.dot(end_offset)
    if start_dist_sq <= length_squared and end_dist_sq <= length_squared:
        return True
    # Rounding can move an intersection just past an endpoint.
    return min(start_dist_sq, end_dist_sq) <= abs_tol * abs_tol
