# Copyright (c) 2018-2026 Manfred Moitzi
# License: MIT License
from __future__ import annotations
from typing import TYPE_CHECKING, Iterable, Sequence, Iterator
import math
import numpy as np

from ezdxf.math import Vec2, UVec, arc_angle_span_deg
from .bbox import BoundingBox2d
from .circle import ConstructionCircle
from .line import ConstructionRay, ConstructionLine
from .ucs import UCS

if TYPE_CHECKING:
    from ezdxf.entities import Arc
    from ezdxf.layouts import BaseLayout

__all__ = ["ConstructionArc", "arc_chord_length", "arc_segment_count"]

QUARTER_ANGLES = [0, math.pi * 0.5, math.pi, math.pi * 1.5]
# Distance tolerance for lengths:
DIST_TOL = 1e-12
# Angle tolerance in degrees for validation and range tests. This value is
# close to the 1e-13 degree internal tolerance of arc_angle_span_deg() and
# avoids classifying near-full arcs as full circles:
ANGLE_TOL_DEG = 1e-12


class ConstructionArc:
    """Construction tool for 2D arcs.

    The :class:`ConstructionArc` class represents a 2D arc in the xy-plane.
    Use an :class:`UCS` to place a DXF :class:`~ezdxf.entities.Arc` entity in
    3D space, see :meth:`add_to_layout`.

    The class implements the 2D transformation tools :meth:`translate`,
    :meth:`scale_uniform` and :meth:`rotate_z`.

    Args:
        center: center point as :class:`Vec2` compatible object
        radius: arc radius
        start_angle: start angle in degrees
        end_angle: end angle in degrees
        is_counter_clockwise: swaps start- and end angle if ``False``

    """

    def __init__(
        self,
        center: UVec = (0, 0),
        radius: float = 1.0,
        start_angle: float = 0.0,
        end_angle: float = 360.0,
        is_counter_clockwise: bool | None = True,
    ):

        self.center = Vec2(center)
        self.radius = radius
        if is_counter_clockwise:
            self.start_angle = start_angle
            self.end_angle = end_angle
        else:
            self.start_angle = end_angle
            self.end_angle = start_angle

    @property
    def start_point(self) -> Vec2:
        """Returns the start point of the arc as :class:`Vec2` object."""
        return self.center + Vec2.from_deg_angle(self.start_angle, self.radius)

    @property
    def end_point(self) -> Vec2:
        """Returns the end point of the arc as :class:`Vec2` object."""
        return self.center + Vec2.from_deg_angle(self.end_angle, self.radius)

    @property
    def is_passing_zero(self) -> bool:
        """Returns ``True`` if the arc passes the x-axis (0 degree).

        A full circle always passes the x-axis.
        """
        span: float = self.angle_span
        if span >= 360.0 - ANGLE_TOL_DEG:
            return True
        start: float = self.start_angle % 360.0
        return start + span >= 360.0 - ANGLE_TOL_DEG

    @property
    def circle(self) -> ConstructionCircle:
        """Returns the arc as :class:`ConstructionCircle` object."""
        return ConstructionCircle(self.center, self.radius)

    @property
    def bounding_box(self) -> BoundingBox2d:
        """Returns the bounding box of the arc as :class:`BoundingBox2d` object."""
        bbox = BoundingBox2d((self.start_point, self.end_point))
        bbox.extend(self.main_axis_points())
        return bbox

    def angles(self, num: int) -> Iterator[float]:
        """Yields `num` angles from the start- to the end angle in degrees.

        The angles are in counter-clockwise order and are normalized to the
        range [0, 360). A degenerate arc yields `num` copies of the start
        angle.

        Args:
            num: number of angles, must be >= 2

        Raises:
            ValueError: if `num` is < 2

        """
        if num < 2:
            raise ValueError("num >= 2")
        start: float = self.start_angle % 360.0
        span: float = self.angle_span
        for angle in np.linspace(start, start + span, num=num, endpoint=True):
            yield angle % 360.0

    @property
    def angle_span(self) -> float:
        """Returns the counter-clockwise angle span in degrees.

        The angle span is in the range [0, 360]. A full circle returns 360.
        """
        return arc_angle_span_deg(self.start_angle, self.end_angle)

    def vertices(self, a: Iterable[float]) -> Iterator[Vec2]:
        """Yields vertices on the arc for the `a` angles in WCS.

        Args:
            a: iterable of angles in degrees in the range [0, 360). The arc
                goes counter-clockwise around the z-axis and the WCS x-axis is
                0 degrees.

        Yields:
            Vertices as :class:`Vec2` objects.

        """
        center = self.center
        radius = self.radius

        for angle in a:
            yield center + Vec2.from_deg_angle(angle, radius)

    def flattening(self, sagitta: float) -> Iterator[Vec2]:
        """Approximates the arc by vertices in WCS.

        Args:
            sagitta: maximum distance from the center of an arc segment to the
                center of its chord

        Yields:
            Vertices of the arc as :class:`Vec2` objects.

        """
        radius: float = abs(self.radius)
        if radius <= 0.0:
            return
        span: float = self.angle_span
        if span == 0.0:
            return
        start: float = self.start_angle % 360.0
        angle_span: float = math.radians(span)
        count = arc_segment_count(radius, angle_span, sagitta)
        yield from self.vertices(np.linspace(start, start + span, count + 1))

    def tangents(self, a: Iterable[float]) -> Iterator[Vec2]:
        """Yields tangents on the arc for the `a` angles in WCS.

        Args:
            a: iterable of angles in degrees in the range [0, 360). The arc
                goes counter-clockwise around the z-axis and the WCS x-axis is
                0 degrees.

        Yields:
            Tangents as :class:`Vec2` direction vectors.

        """
        for angle in a:
            r: float = math.radians(angle)
            yield Vec2((-math.sin(r), math.cos(r)))

    def main_axis_points(self) -> Iterator[Vec2]:
        """Yields the main axis points of the arc."""
        center: Vec2 = self.center
        radius: float = self.radius
        span: float = self.angle_span
        for angle in QUARTER_ANGLES:
            if self._is_angle_in_arc_range(math.degrees(angle), span):
                yield center + Vec2.from_angle(angle, radius)

    def translate(self, dx: float, dy: float) -> ConstructionArc:
        """Moves the arc by `dx` along the x-axis and by `dy` along the y-axis.

        Returns `self` to support chained calls.

        Args:
            dx: translation in x-axis direction
            dy: translation in y-axis direction

        """
        self.center += Vec2(dx, dy)
        return self

    def scale_uniform(self, s: float) -> ConstructionArc:
        """Scales the arc in place uniformly by `s` along the x- and y-axis.

        Returns `self` to support chained calls.

        Args:
            s: scaling factor

        """
        self.radius *= float(s)
        return self

    def rotate_z(self, angle: float) -> ConstructionArc:
        """Rotates the arc in place around the z-axis by `angle` degrees.

        Returns `self` to support chained calls.

        Args:
            angle: rotation angle in degrees

        """
        self.start_angle += angle
        self.end_angle += angle
        return self

    @property
    def start_angle_rad(self) -> float:
        """Returns the start angle in radians."""
        return math.radians(self.start_angle)

    @property
    def end_angle_rad(self) -> float:
        """Returns the end angle in radians."""
        return math.radians(self.end_angle)

    @staticmethod
    def validate_start_and_end_point(
        start_point: UVec, end_point: UVec
    ) -> tuple[Vec2, Vec2]:
        """Validates that `start_point` and `end_point` are different points.

        Args:
            start_point: start point as :class:`Vec2` compatible object
            end_point: end point as :class:`Vec2` compatible object

        Returns:
            The start- and end point as :class:`Vec2` objects.

        Raises:
            ValueError: if the points are identical

        """
        start_point = Vec2(start_point)
        end_point = Vec2(end_point)
        if start_point == end_point:
            raise ValueError("Start- and end point have to be different points.")
        return start_point, end_point

    @classmethod
    def from_2p_angle(
        cls,
        start_point: UVec,
        end_point: UVec,
        angle: float,
        ccw: bool = True,
    ) -> ConstructionArc:
        """Creates an arc from two points and an enclosing angle.

        The arc goes counter-clockwise from `start_point` to `end_point` by
        default. Set `ccw` to ``False`` to swap the start- and end point.
        The method normalizes `angle` to the range [0, 360) before validation.

        Args:
            start_point: start point as :class:`Vec2` compatible object
            end_point: end point as :class:`Vec2` compatible object
            angle: enclosing angle in degrees
            ccw: arc goes counter-clockwise if ``True``

        Returns:
            The new :class:`ConstructionArc` object.

        Raises:
            ValueError: if the points are identical or `angle` is 0 or a
                multiple of 360

        """
        _start_point, _end_point = cls.validate_start_and_end_point(
            start_point, end_point
        )
        angle %= 360.0
        if angle <= ANGLE_TOL_DEG or angle >= 360.0 - ANGLE_TOL_DEG:
            raise ValueError("Angle can not be 0 or a multiple of 360.")
        angle = math.radians(angle)
        if ccw is False:
            _start_point, _end_point = _end_point, _start_point
        alpha2: float = angle / 2.0
        distance: float = _end_point.distance(_start_point)
        distance2: float = distance / 2.0
        radius: float = distance2 / math.sin(alpha2)
        height: float = distance2 / math.tan(alpha2)
        mid_point: Vec2 = _end_point.lerp(_start_point, factor=0.5)

        distance_vector: Vec2 = _end_point - _start_point
        height_vector: Vec2 = distance_vector.orthogonal().normalize(height)
        center: Vec2 = mid_point + height_vector

        return ConstructionArc(
            center=center,
            radius=radius,
            start_angle=(_start_point - center).angle_deg,
            end_angle=(_end_point - center).angle_deg,
            is_counter_clockwise=True,
        )

    @classmethod
    def from_2p_radius(
        cls,
        start_point: UVec,
        end_point: UVec,
        radius: float,
        ccw: bool = True,
        center_is_left: bool = True,
    ) -> ConstructionArc:
        """Creates an arc from two points and a radius.

        The arc goes counter-clockwise from `start_point` to `end_point` by
        default. Set `ccw` to ``False`` to swap the start- and end point.

        The `center_is_left` parameter defines if the center point is left or
        right of the line from `start_point` to `end_point`. Setting `ccw` to
        ``False`` swaps the start- and end point and inverts the meaning of
        `center_is_left`.

        Args:
            start_point: start point as :class:`Vec2` compatible object
            end_point: end point as :class:`Vec2` compatible object
            radius: arc radius
            ccw: arc goes counter-clockwise if ``True``
            center_is_left: center point is left of the line from start- to
                end point if ``True``

        Returns:
            The new :class:`ConstructionArc` object.

        Raises:
            ValueError: if the points are identical, `radius` is <= 0, or
                `radius` is smaller than half the distance between the points

        """
        _start_point, _end_point = cls.validate_start_and_end_point(
            start_point, end_point
        )
        radius = float(radius)
        if radius <= 0.0:
            raise ValueError("Radius has to be > 0.")
        if ccw is False:
            _start_point, _end_point = _end_point, _start_point

        distance_vector = _end_point - _start_point
        distance: float = distance_vector.magnitude
        if distance > 2.0 * radius and not math.isclose(
            distance, 2.0 * radius, rel_tol=DIST_TOL, abs_tol=DIST_TOL
        ):
            raise ValueError(
                "Radius is too small for the distance between start- and end point."
            )
        mid_point: Vec2 = _start_point.lerp(_end_point, factor=0.5)
        distance2: float = distance / 2.0
        height: float = math.sqrt(max(0.0, radius * radius - distance2 * distance2))
        center: Vec2 = mid_point + distance_vector.orthogonal(
            ccw=center_is_left
        ).normalize(height)

        return ConstructionArc(
            center=center,
            radius=radius,
            start_angle=(_start_point - center).angle_deg,
            end_angle=(_end_point - center).angle_deg,
            is_counter_clockwise=True,
        )

    @classmethod
    def from_3p(
        cls,
        start_point: UVec,
        end_point: UVec,
        def_point: UVec,
        ccw: bool = True,
    ) -> ConstructionArc:
        """Creates an arc from three points.

        The three points define the circle of the arc. The arc goes
        counter-clockwise from `start_point` to `end_point` by default. Set
        `ccw` to ``False`` to reverse the orientation.

        Args:
            start_point: start point as :class:`Vec2` compatible object
            end_point: end point as :class:`Vec2` compatible object
            def_point: additional definition point as :class:`Vec2` compatible
                object
            ccw: arc goes counter-clockwise if ``True``

        Returns:
            The new :class:`ConstructionArc` object.

        Raises:
            ValueError: if the points are identical or collinear

        """
        start_point, end_point = cls.validate_start_and_end_point(
            start_point, end_point
        )
        def_point = Vec2(def_point)
        if def_point == start_point or def_point == end_point:
            raise ValueError("def_point has to be different to start- and end point")

        circle = ConstructionCircle.from_3p(start_point, end_point, def_point)
        center = Vec2(circle.center)
        return ConstructionArc(
            center=center,
            radius=circle.radius,
            start_angle=(start_point - center).angle_deg,
            end_angle=(end_point - center).angle_deg,
            is_counter_clockwise=ccw,
        )

    def add_to_layout(
        self, layout: BaseLayout, ucs: UCS | None = None, dxfattribs=None
    ) -> Arc:
        """Adds the arc as DXF :class:`~ezdxf.entities.Arc` entity to a layout.

        The method supports 3D arcs by using an :ref:`UCS`. A
        :class:`ConstructionArc` is always defined in the xy-plane. An
        arbitrary :class:`~ezdxf.math.UCS` places the arc in 3D space and
        includes the automatic OCS transformation.

        Args:
            layout: destination layout as :class:`~ezdxf.layouts.BaseLayout`
                object
            ucs: places the arc in 3D space, or ``None`` for the xy-plane
            dxfattribs: additional DXF attributes for the ARC entity

        Returns:
            The new DXF :class:`~ezdxf.entities.Arc` entity.

        """
        arc = layout.add_arc(
            center=self.center,
            radius=self.radius,
            start_angle=self.start_angle,
            end_angle=self.end_angle,
            dxfattribs=dxfattribs,
        )
        return arc if ucs is None else arc.transform(ucs.matrix)

    def intersect_ray(
        self, ray: ConstructionRay, abs_tol: float = 1e-10
    ) -> Sequence[Vec2]:
        """Returns the intersection points of the arc and `ray`.

        Args:
            ray: intersection ray
            abs_tol: absolute tolerance for the tangent test

        Returns:
            List of intersection points as :class:`Vec2` objects:

            =========== ==========================================
            List length Description
            =========== ==========================================
            0           no intersection
            1           ray intersects or touches the arc at one point
            2           ray intersects the arc at two points
            =========== ==========================================

        """
        assert isinstance(ray, ConstructionRay)
        span: float = self.angle_span
        return [
            point
            for point in self.circle.intersect_ray(ray, abs_tol)
            if self._is_point_in_arc_range(point, span)
        ]

    def intersect_line(
        self, line: ConstructionLine, abs_tol: float = 1e-10
    ) -> Sequence[Vec2]:
        """Returns the intersection points of the arc and `line`.

        Args:
            line: intersection line
            abs_tol: absolute tolerance for the tangent and line endpoint tests

        Returns:
            List of intersection points as :class:`Vec2` objects:

            =========== ==========================================
            List length Description
            =========== ==========================================
            0           no intersection
            1           line intersects or touches the arc at one point
            2           line intersects the arc at two points
            =========== ==========================================

        """
        assert isinstance(line, ConstructionLine)
        span: float = self.angle_span
        return [
            point
            for point in self.circle.intersect_line(line, abs_tol)
            if self._is_point_in_arc_range(point, span)
        ]

    def intersect_circle(
        self, circle: ConstructionCircle, abs_tol: float = 1e-10
    ) -> Sequence[Vec2]:
        """Returns the intersection points of the arc and `circle`.

        Args:
            circle: intersection circle
            abs_tol: absolute tolerance for the tangent test

        Returns:
            List of intersection points as :class:`Vec2` objects:

            =========== ==========================================
            List length Description
            =========== ==========================================
            0           no intersection
            1           circle intersects or touches the arc at one point
            2           circle intersects the arc at two points
            =========== ==========================================

        """
        assert isinstance(circle, ConstructionCircle)
        span: float = self.angle_span
        return [
            point
            for point in self.circle.intersect_circle(circle, abs_tol)
            if self._is_point_in_arc_range(point, span)
        ]

    def intersect_arc(
        self, other: ConstructionArc, abs_tol: float = 1e-10
    ) -> Sequence[Vec2]:
        """Returns the intersection points of the arc and `other`.

        Args:
            other: other intersection arc
            abs_tol: absolute tolerance for the tangent test

        Returns:
            List of intersection points as :class:`Vec2` objects:

            =========== ==========================================
            List length Description
            =========== ==========================================
            0           no intersection
            1           other arc intersects or touches the arc at one point
            2           other arc intersects the arc at two points
            =========== ==========================================

        """
        assert isinstance(other, ConstructionArc)
        span: float = self.angle_span
        other_span: float = other.angle_span
        return [
            point
            for point in self.circle.intersect_circle(other.circle, abs_tol)
            if self._is_point_in_arc_range(point, span)
            and other._is_point_in_arc_range(point, other_span)
        ]

    def _is_point_in_arc_range(self, point: Vec2, span: float | None = None) -> bool:
        # The point has to be on the circle defined by the arc, this is not
        # tested here! Helper tool to check intersections.
        angle: float = (point - self.center).angle_deg
        return self._is_angle_in_arc_range(angle, span)

    def _is_angle_in_arc_range(self, angle: float, span: float | None = None) -> bool:
        if span is None:
            span = self.angle_span
        if span >= 360.0 - ANGLE_TOL_DEG:
            return True
        start: float = self.start_angle % 360.0
        offset: float = (angle - start) % 360.0
        if offset <= span + ANGLE_TOL_DEG:
            return True
        return offset >= 360.0 - ANGLE_TOL_DEG


def arc_chord_length(radius: float, sagitta: float) -> float:
    """Returns the chord length of an arc segment.

    Args:
        radius: arc radius
        sagitta: distance from the center of the arc segment to the center of
            its chord

    Returns:
        The chord length, or 0.0 if the arguments do not define a chord.

    """
    radicand = 2.0 * radius * sagitta - sagitta * sagitta
    if radicand <= 0.0:
        return 0.0
    return 2.0 * math.sqrt(radicand)


def arc_segment_count(radius: float, angle: float, sagitta: float) -> int:
    """Returns the number of segments required to approximate an arc.

    The approximation uses the maximum `sagitta` as the tolerance.

    Args:
        radius: arc radius
        angle: angle span of the arc in radians
        sagitta: maximum distance from the center of an arc segment to the
            center of its chord, in the range (0, 2 * radius]

    Returns:
        The number of segments, at least 1. Returns 1 if `radius`, `angle`
        or `sagitta` is not positive, or if `sagitta` is greater than
        2 * radius.

    """
    if radius <= 0.0 or sagitta <= 0.0 or angle <= 0.0:
        return 1
    radicand = sagitta * (2.0 * radius - sagitta)
    if radicand < 0.0:
        return 1
    half_chord = math.sqrt(radicand)
    alpha = 2.0 * math.atan2(half_chord, radius - sagitta)
    return max(1, math.ceil(angle / alpha))
