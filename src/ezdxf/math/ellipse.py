# Copyright (c) 2020-2026, Manfred Moitzi
# License: MIT License
from __future__ import annotations
from typing import TYPE_CHECKING, Iterable, Any, NamedTuple

import math
from ezdxf.math import (
    Vec3,
    UVec,
    NULLVEC,
    X_AXIS,
    Z_AXIS,
    OCS,
    Matrix44,
    distance_point_line_3d,
    enclosing_angles,
)

if TYPE_CHECKING:
    from ezdxf.layouts import BaseLayout
    from ezdxf.entities import Ellipse

__all__ = [
    "ConstructionEllipse",
    "angle_to_param",
    "param_to_angle",
    "rytz_axis_construction",
]
QUARTER_PARAMS = [0, math.pi * 0.5, math.pi, math.pi * 1.5]
HALF_PI = math.pi / 2.0
_PARALLEL_TOL = 1e-12
_ORTHOGONAL_TOL = 1e-9
_DEGENERATE_TOL = 1e-12
_FULL_SPAN_ULP_TOL = 64


class _EllipseFrame(NamedTuple):
    x_axis: Vec3
    y_axis: Vec3
    radius_x: float
    radius_y: float

    def vertex(self, param: float) -> Vec3:
        return self.x_axis * (math.cos(param) * self.radius_x) + self.y_axis * (
            math.sin(param) * self.radius_y
        )


def _make_frame(major_axis: Vec3, minor_axis: Vec3, ratio: float) -> _EllipseFrame:
    radius_x = major_axis.magnitude
    return _EllipseFrame(
        x_axis=major_axis.normalize(),
        y_axis=minor_axis.normalize(),
        radius_x=radius_x,
        radius_y=radius_x * ratio,
    )


def _param_span(start_param: float, end_param: float) -> float:
    """Return the counter-clockwise parameter span from start to end.

    A span close to a non-zero integer multiple of 2π resolves to the full
    ellipse span 2π. The tolerance scales with the parameter magnitudes because
    subtracting large offset parameters loses precision.
    """
    if start_param == end_param:
        return 0.0
    raw_span = end_param - start_param
    magnitude = max(abs(start_param), abs(end_param))
    tolerance = _FULL_SPAN_ULP_TOL * math.ulp(magnitude)
    full_span_count = round(raw_span / math.tau)
    if full_span_count != 0 and math.isclose(
        raw_span, full_span_count * math.tau, rel_tol=0.0, abs_tol=tolerance
    ):
        return math.tau
    span = raw_span % math.tau
    if span >= math.tau:
        span = math.nextafter(math.tau, 0.0)
    return span


def _has_full_param_span(start_param: float, end_param: float) -> bool:
    return _param_span(start_param, end_param) == math.tau


class ConstructionEllipse:
    """Construction tool for 3D ellipses.

    The geometry attributes are public and mutable. If you change
    :attr:`major_axis`, :attr:`extrusion` or :attr:`ratio`, update the
    dependent attribute :attr:`minor_axis` to match.

    Args:
        center: 3D center point.
        major_axis: major axis as 3D vector.
        extrusion: normal vector of the ellipse plane.
        ratio: ratio of the minor axis to the major axis, must be > 0.
        start_param: start parameter in radians.
        end_param: end parameter in radians.
        ccw: counter-clockwise flag, swaps `start_param` and `end_param` if
            ``False``.

    Raises:
        ValueError: invalid `major_axis`, `extrusion` or `ratio`, or
            `major_axis` is parallel to `extrusion`.
    """

    def __init__(
        self,
        center: UVec = NULLVEC,
        major_axis: UVec = X_AXIS,
        extrusion: UVec = Z_AXIS,
        ratio: float = 1,
        start_param: float = 0,
        end_param: float = math.tau,
        ccw: bool = True,
    ):
        self.center = Vec3(center)
        self.major_axis = Vec3(major_axis)
        major_axis_length = self.major_axis.magnitude
        if major_axis_length == 0.0 or not math.isfinite(major_axis_length):
            raise ValueError("Invalid major axis (null vector).")
        extrusion = Vec3(extrusion)
        extrusion_length = extrusion.magnitude
        if extrusion_length == 0.0 or not math.isfinite(extrusion_length):
            raise ValueError("Invalid extrusion vector (null vector).")
        if (
            extrusion.cross(self.major_axis).magnitude
            <= _PARALLEL_TOL * major_axis_length * extrusion_length
        ):
            raise ValueError("Major axis is parallel to extrusion vector.")
        self.extrusion = extrusion.normalize()
        self.ratio = float(ratio)
        if not math.isfinite(self.ratio) or self.ratio <= 0.0:
            raise ValueError("ratio must be > 0.")
        self.start_param = float(start_param)
        self.end_param = float(end_param)
        if not ccw:
            self.start_param, self.end_param = self.end_param, self.start_param
        self.minor_axis = minor_axis(self.major_axis, self.extrusion, self.ratio)

    @classmethod
    def from_arc(
        cls,
        center: UVec = NULLVEC,
        radius: float = 1,
        extrusion: UVec = Z_AXIS,
        start_angle: float = 0,
        end_angle: float = 360,
        ccw: bool = True,
    ) -> ConstructionEllipse:
        """Create an ellipse from an ARC or CIRCLE definition.

        Arcs and circles are defined in OCS.

        Args:
            center: center point in OCS.
            radius: radius of the arc or circle, negative values use the
                absolute value.
            extrusion: OCS extrusion vector.
            start_angle: start angle in degrees.
            end_angle: end angle in degrees.
            ccw: arc curve goes counter-clockwise from start to end if
                ``True``.

        Raises:
            ValueError: invalid extrusion vector or radius is 0.
        """
        radius = abs(radius)
        if NULLVEC.isclose(extrusion):
            raise ValueError(f"Invalid extrusion: {str(extrusion)}")
        ratio = 1.0
        ocs = OCS(extrusion)
        center = ocs.to_wcs(center)
        # Major axis along the OCS x-axis.
        major_axis = ocs.to_wcs(Vec3(radius, 0, 0))
        # No further adjustment of start- and end angle required.
        start_param = math.radians(start_angle)
        end_param = math.radians(end_angle)
        return cls(
            center,
            major_axis,
            extrusion,
            ratio,
            start_param,
            end_param,
            bool(ccw),
        )

    def __copy__(self):
        return self.__class__(
            self.center,
            self.major_axis,
            self.extrusion,
            self.ratio,
            self.start_param,
            self.end_param,
        )

    def _frame(self) -> _EllipseFrame:
        return _make_frame(self.major_axis, self.minor_axis, self.ratio)

    @property
    def start_point(self) -> Vec3:
        """Return the start point of the ellipse as :class:`Vec3`."""
        return self.center + self._frame().vertex(self.start_param)

    @property
    def end_point(self) -> Vec3:
        """Return the end point of the ellipse as :class:`Vec3`."""
        return self.center + self._frame().vertex(self.end_param)

    def dxfattribs(self) -> dict[str, Any]:
        """Return the DXF attributes required to build an ELLIPSE entity.

        DXF ELLIPSE entities store the axis ratio in the range [1e-6, 1.0].
        This method clamps smaller ratios to 1e-6.

        Returns:
            Dictionary with the DXF attributes of the ELLIPSE entity.
        """
        if self.ratio > 1:
            e = self.__copy__()
            e.swap_axis()
        else:
            e = self
        start_param = e.start_param
        end_param = e.end_param
        if _has_full_param_span(start_param, end_param):
            start_param = 0.0
            end_param = math.tau
        return {
            "center": e.center,
            "major_axis": e.major_axis,
            "extrusion": e.extrusion,
            # DXF ELLIPSE entities require an axis ratio in [1e-6, 1.0]:
            "ratio": max(e.ratio, 1e-6),
            "start_param": start_param,
            "end_param": end_param,
        }

    def main_axis_points(self) -> Iterable[Vec3]:
        """Yield the main axis points between `start_param` and `end_param`.

        A full ellipse yields all four main axis points. A zero span yields no
        points.
        """
        start = self.start_param
        end = self.end_param
        frame = self._frame()
        full_span = _has_full_param_span(start, end)
        for param in QUARTER_PARAMS:
            if full_span or enclosing_angles(param, start, end):
                yield self.center + frame.vertex(param)

    def transform(self, m: Matrix44) -> None:
        """Transform the ellipse in place by the transformation matrix `m`.

        The result is the exact affine image of the source ellipse for all
        affine transformations. This includes non-uniform scaling, shearing
        and mirroring.

        The transformation rotates the parametrization of the ellipse. A point
        at parameter `t` of the source ellipse is located at parameter
        ``t - theta`` of the transformed ellipse, where `theta` is a constant
        angle. A circle keeps its parametrization because the rotation angle is
        not defined for a circle.

        Raises:
            ArithmeticError: the transformation collapses the ellipse into a
                line or a point.
        """
        center = m.transform(self.center)
        # The transformed curve is the ellipse with the conjugated
        # semi-diameters `u` and `v`:
        #   E(t) = center + cos(t) * u + sin(t) * v
        u, v = m.transform_directions((self.major_axis, self.minor_axis))
        # Entries of the Gram matrix of the conjugated semi-diameters:
        uu = u.dot(u)
        vv = v.dot(v)
        uv = u.dot(v)
        # The principal axes of the transformed ellipse have the length of the
        # singular values of the transformation and the direction of the
        # eigenvectors of the Gram matrix. The angle `theta` rotates the
        # parametric circle of the ellipse into the principal axis system:
        theta = _param_rotation(uu, vv, uv)
        cos_theta = math.cos(theta)
        sin_theta = math.sin(theta)
        new_major_axis = u * cos_theta + v * sin_theta
        new_minor_axis = v * cos_theta - u * sin_theta
        major_axis_length = new_major_axis.magnitude
        minor_axis_length = new_minor_axis.magnitude
        if minor_axis_length > major_axis_length:
            new_major_axis, new_minor_axis = new_minor_axis, -new_major_axis
            major_axis_length, minor_axis_length = (
                minor_axis_length,
                major_axis_length,
            )
            theta += HALF_PI
        if (
            not math.isfinite(major_axis_length)
            or not math.isfinite(minor_axis_length)
            or major_axis_length == 0.0
            or minor_axis_length <= _DEGENERATE_TOL * major_axis_length
        ):
            raise ArithmeticError("Invalid transformation, ellipse degenerates.")
        # The minor axis is never longer than the major axis:
        new_ratio = minor_axis_length / major_axis_length
        new_extrusion = new_major_axis.cross(new_minor_axis).normalize()
        # Params are rotated by the angle `theta`:
        start_param = (self.start_param - theta) % math.tau
        end_param = (self.end_param - theta) % math.tau
        # A full ellipse keeps the canonical param representation 0 ... 2π:
        if _has_full_param_span(self.start_param, self.end_param):
            start_param = 0.0
            end_param = math.tau

        # Original ellipse parameters stay untouched until end of transformation
        self.center = center
        self.major_axis = new_major_axis
        self.minor_axis = new_minor_axis
        self.extrusion = new_extrusion
        self.ratio = new_ratio
        self.start_param = start_param
        self.end_param = end_param

    @property
    def param_span(self) -> float:
        """Return the counter-clockwise parameter span from start to end.

        See also :func:`ezdxf.math.ellipse_param_span`.

        Returns:
            Parameter span in the range [0, 2π].
        """
        return _param_span(self.start_param, self.end_param)

    def params(self, num: int) -> Iterable[float]:
        """Yield `num` parameters from start to end in counter-clockwise order.

        All yielded parameters are normalized to the range [0, 2π). If
        `start_param` equals `end_param`, the parameter span is 0 and the
        method yields `num` copies of the start parameter.

        Args:
            num: number of parameters, must be >= 2.

        Raises:
            ValueError: `num` is less than 2.
        """
        yield from get_params(self.start_param, self.end_param, num)

    def vertices(self, params: Iterable[float]) -> Iterable[Vec3]:
        """Yield vertices on the ellipse in WCS for the given `params`.

        Args:
            params: iterable of parameters in radians in the range [0, 2π).
                The parameter goes counter-clockwise around the extrusion
                vector. The major axis is the local x-axis at parameter 0.
        """
        center = self.center
        frame = self._frame()
        for param in params:
            yield center + frame.vertex(param)

    def flattening(self, distance: float, segments: int = 4) -> Iterable[Vec3]:
        """Yield vertices that approximate the ellipse within `distance`.

        The method subdivides an initial approximation with `segments` line
        segments until the distance from the curve midpoint to the chord is
        less than `distance`. A full ellipse returns a closed polygon where
        the start vertex equals the end vertex. A zero parameter span yields no
        vertices.

        Args:
            distance: maximum distance from the curve to the chord, must be
                > 0.
            segments: minimum segment count, must be >= 2.

        Raises:
            ValueError: `distance` is not > 0 or `segments` is < 2.
        """
        if not (distance > 0.0):
            raise ValueError("distance must be > 0.")
        if segments < 2:
            raise ValueError("segments must be >= 2.")
        return self._flattening(distance, segments)

    def _flattening(self, distance: float, segments: int) -> Iterable[Vec3]:
        span = self.param_span
        delta = span / segments
        if delta == 0.0:
            return
        # Flattening happens near the origin and is moved to the final location.
        frame = self._frame()
        center = self.center
        param = self.start_param % math.tau
        end_param = param + span
        start_point = frame.vertex(param)
        yield center + start_point
        while param < end_param:
            next_end_param = param + delta
            if (
                next_end_param <= param
                or next_end_param >= end_param
                or math.isclose(next_end_param, end_param, rel_tol=1e-12, abs_tol=0.0)
            ):
                next_end_param = end_param
            end_point = frame.vertex(next_end_param)
            stack = [(start_point, end_point, param, next_end_param)]
            while stack:
                s, e, s_param, e_param = stack.pop()
                if s.isclose(e):
                    yield center + e
                    continue
                m_param = (s_param + e_param) * 0.5
                if m_param <= s_param or m_param >= e_param:
                    yield center + e
                    continue
                m = frame.vertex(m_param)
                if distance_point_line_3d(m, s, e) < distance:
                    yield center + e
                else:
                    stack.append((m, e, m_param, e_param))
                    stack.append((s, m, s_param, m_param))
            param = next_end_param
            start_point = end_point

    def params_from_vertices(self, vertices: Iterable[UVec]) -> Iterable[float]:
        """Yield ellipse parameters for the given `vertices`.

        The vertices do not have to be on the ellipse curve, in the parameter
        range or in the ellipse plane. The method projects each vertex onto
        the ellipse plane and calculates the parameter from the direction
        vector from the ellipse center.

        .. warning::

            The result for a start or end vertex at parameter 0 and 2π is
            unpredictable because of floating point inaccuracy. The result can
            be 0 or 2π.

        Args:
            vertices: iterable of 3D vertices.
        """
        frame = self._frame()
        x_axis = frame.x_axis
        y_axis = frame.y_axis
        ratio = self.ratio
        center = self.center
        for v in Vec3.generate(vertices):
            v -= center
            yield math.atan2(y_axis.dot(v) / ratio, x_axis.dot(v)) % math.tau

    def tangents(self, params: Iterable[float]) -> Iterable[Vec3]:
        """Yield tangent direction vectors in WCS for the given `params`.

        Args:
            params: iterable of parameters in radians in the range [0, 2π].
                The parameter goes counter-clockwise around the extrusion
                vector. The major axis is the local x-axis at parameter 0.
        """
        ratio = self.ratio
        frame = self._frame()
        x_axis = frame.x_axis
        y_axis = frame.y_axis

        for param in params:
            x = -math.sin(param) * x_axis
            y = math.cos(param) * ratio * y_axis
            yield (x + y).normalize()

    def swap_axis(self) -> None:
        """Swap the major and minor axis and adjust the start and end parameters.

        A full ellipse keeps the canonical parameter range from 0 to 2π.
        """
        self.major_axis = self.minor_axis
        ratio = 1.0 / self.ratio
        self.ratio = max(ratio, 1e-6)
        self.minor_axis = minor_axis(self.major_axis, self.extrusion, self.ratio)

        if _has_full_param_span(self.start_param, self.end_param):
            self.start_param = 0.0
            self.end_param = math.tau
            return
        self.start_param = (self.start_param - HALF_PI) % math.tau
        self.end_param = (self.end_param - HALF_PI) % math.tau

    def add_to_layout(self, layout: BaseLayout, dxfattribs=None) -> Ellipse:
        """Add the ellipse as DXF ELLIPSE entity to `layout`.

        Args:
            layout: destination layout as :class:`~ezdxf.layouts.BaseLayout`.
            dxfattribs: additional DXF attributes for the ELLIPSE entity.

        Returns:
            The created :class:`~ezdxf.entities.Ellipse` entity.
        """
        from ezdxf.entities import Ellipse

        dxfattribs = dict(dxfattribs or {})
        dxfattribs.update(self.dxfattribs())
        e = Ellipse.new(dxfattribs=dxfattribs, doc=layout.doc)
        layout.add_entity(e)
        return e

    def to_ocs(self) -> ConstructionEllipse:
        """Return the ellipse parameters in OCS representation.

        OCS elevation is stored in :attr:`center.z`.
        """
        ocs = OCS(self.extrusion)
        return self.__class__(
            center=ocs.from_wcs(self.center),
            major_axis=ocs.from_wcs(self.major_axis).replace(z=0.0),
            ratio=self.ratio,
            start_param=self.start_param,
            end_param=self.end_param,
        )


def minor_axis(major_axis: Vec3, extrusion: Vec3, ratio: float) -> Vec3:
    """Return the minor axis vector of an ellipse."""
    return extrusion.cross(major_axis).normalize(major_axis.magnitude * ratio)


def _param_rotation(uu: float, vv: float, uv: float) -> float:
    """Return the rotation angle of the ellipse parametrization.

    The arguments are the entries of the Gram matrix of the conjugated
    semi-diameters of the transformed ellipse. The angle rotates the parametric
    circle of the ellipse into the principal axis system.

    A circle has no unique principal axes. Any pair of orthogonal diameters
    are valid principal axes, and ``uu == vv`` and ``uv == 0``. Tiny values of
    `uv` from rounding errors can rotate the parametrization of a circle by an
    arbitrary angle. This degenerate case returns the angle 0 to keep the
    parametrization of a circle unchanged.
    """
    # Gram matrix entries of a circle differ only by rounding errors:
    if math.isclose(uu, vv, rel_tol=1e-12) and math.isclose(
        uv, 0.0, rel_tol=0.0, abs_tol=1e-12 * (uu + vv)
    ):
        return 0.0
    return 0.5 * math.atan2(2.0 * uv, uu - vv)


def vertex(
    param: float, major_axis: Vec3, minor_axis: Vec3, center: Vec3, ratio: float
) -> Vec3:
    """Return the vertex on an ellipse at parameter `param`.

    Args:
        param: ellipse parameter in radians.
        major_axis: major axis as 3D vector.
        minor_axis: minor axis as 3D vector.
        center: center point of the ellipse.
        ratio: ratio of the minor axis to the major axis.

    Returns:
        Vertex as :class:`Vec3` in WCS.
    """
    return center + _make_frame(major_axis, minor_axis, ratio).vertex(param)


def get_params(start: float, end: float, num: int) -> Iterable[float]:
    """Yield `num` parameters from start to end in counter-clockwise order.

    All yielded parameters are normalized to the range [0, 2π). A zero
    parameter span yields `num` copies of the start parameter.

    Args:
        start: start parameter in radians.
        end: end parameter in radians.
        num: number of parameters, must be >= 2.

    Raises:
        ValueError: `num` is less than 2.
    """
    if num < 2:
        raise ValueError("num must be >= 2.")
    span = _param_span(start, end)
    step = span / (num - 1)
    end_param = start + span
    for index in range(num):
        if index == num - 1:
            param = end_param
        else:
            param = start + step * index
        yield float(param % math.tau)


def _normalize_angle(angle: float) -> float:
    if angle < 0.0:
        angle += math.tau
        if angle >= math.tau:
            angle = 0.0
    return angle


def angle_to_param(ratio: float, angle: float) -> float:
    """Return the ellipse parameter for the given circle `angle`.

    Args:
        ratio: ratio of the minor axis to the major axis as stored in the
            ELLIPSE entity (always <= 1).
        angle: angle between the major axis and the line from the center to
            a point on the ellipse in radians.

    Returns:
        Ellipse parameter in the range [0, 2π).
    """
    return _normalize_angle(math.atan2(math.sin(angle) / ratio, math.cos(angle)))


def param_to_angle(ratio: float, param: float) -> float:
    """Return the circle angle for the given ellipse `param`.

    Args:
        ratio: ratio of the minor axis to the major axis as stored in the
            ELLIPSE entity (always <= 1).
        param: ellipse parameter in radians.

    Returns:
        Circle angle in the range [0, 2π).
    """
    return _normalize_angle(math.atan2(math.sin(param) * ratio, math.cos(param)))


def rytz_axis_construction(d1: Vec3, d2: Vec3) -> tuple[Vec3, Vec3, float]:
    """Return the principal axes from two conjugated half-diameters.

    The Rytz axis construction finds the major axis, minor axis and ratio from
    two conjugated half-diameters. The center of the ellipse is ``(0, 0, 0)``.
    The algorithm works with 2D and 3D vectors.

    Source: `Wikipedia <https://en.m.wikipedia.org/wiki/Rytz%27s_construction>`_

    Args:
        d1: conjugated half-diameter from the center to point P.
        d2: conjugated half-diameter from the center to point Q.

    Returns:
        Tuple of (major axis, minor axis, ratio). The axes are orthogonal
        :class:`Vec3` vectors with the length of the respective semi-axis. The
        ratio is in the range (0, 1].

    Raises:
        ArithmeticError: an input vector is a null vector, the input vectors
            are parallel, or the principal axes are degenerate.
    """
    d1 = Vec3(d1)
    d2 = Vec3(d2)
    length1 = d1.magnitude
    length2 = d2.magnitude
    if (
        length1 == 0.0
        or length2 == 0.0
        or not math.isfinite(length1)
        or not math.isfinite(length2)
    ):
        raise ArithmeticError("Invalid source data: null vector.")
    product = length1 * length2
    if d1.cross(d2).magnitude <= _PARALLEL_TOL * product:
        raise ArithmeticError("Invalid source data: parallel vectors.")
    dot = d1.dot(d2)
    if abs(dot) <= _ORTHOGONAL_TOL * product:
        # Fast path for orthogonal half-diameters, they are already the axes:
        if length1 >= length2:
            major_axis = d1
            minor_axis_vec = d2 - d1 * (dot / (length1 * length1))
        else:
            major_axis = d2
            minor_axis_vec = -(d1 - d2 * (dot / (length2 * length2)))
        major_axis_length = major_axis.magnitude
        minor_axis_length = minor_axis_vec.magnitude
    else:
        uu = d1.dot(d1)
        vv = d2.dot(d2)
        theta = _param_rotation(uu, vv, dot)
        cos_theta = math.cos(theta)
        sin_theta = math.sin(theta)
        major_axis = d1 * cos_theta + d2 * sin_theta
        minor_axis_vec = d2 * cos_theta - d1 * sin_theta
        major_axis_length = major_axis.magnitude
        minor_axis_length = minor_axis_vec.magnitude
        if minor_axis_length > major_axis_length:
            major_axis, minor_axis_vec = minor_axis_vec, -major_axis
            major_axis_length, minor_axis_length = (
                minor_axis_length,
                major_axis_length,
            )
    if (
        major_axis_length == 0.0
        or minor_axis_length == 0.0
        or not math.isfinite(major_axis_length)
        or not math.isfinite(minor_axis_length)
    ):
        raise ArithmeticError("Invalid source data: degenerate principal axes.")
    ratio = min(minor_axis_length / major_axis_length, 1.0)
    return major_axis, minor_axis_vec, ratio
