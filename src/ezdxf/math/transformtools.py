# Copyright (c) 2020-2026, Manfred Moitzi
# License: MIT License
from __future__ import annotations
from typing import TYPE_CHECKING, Any
import math

from ezdxf.math import (
    Vec3,
    Vec2,
    UVec,
    X_AXIS,
    Y_AXIS,
    Z_AXIS,
    Matrix44,
    OCS,
    arc_angle_span_rad,
)
from .typesafe import as_float, as_tolerance
from .typesafe_vectors import as_non_null_vec3, as_vec2, as_vec3

if TYPE_CHECKING:
    from ezdxf.entities import DXFGraphic

__all__ = [
    "TransformError",
    "NonUniformScalingError",
    "InsertTransformationError",
    "transform_extrusion",
    "transform_thickness_and_extrusion_without_ocs",
    "OCSTransform",
    "WCSTransform",
    "InsertCoordinateSystem",
]

DEG = 180.0 / math.pi  # radians to degrees
RADIANS = math.pi / 180.0  # degrees to radians

# Relative and scale-aware absolute tolerance for scale comparisons:
_SCALE_REL_TOL = 1e-9
_SCALE_ABS_TOL = 1e-12
# Absolute tolerance for dot products of unit axis vectors:
_ORTHOGONALITY_ABS_TOL = 1e-9
# Absolute tolerance for detecting linearly dependent unit axes:
_DEGENERATE_AXIS_ABS_TOL = 1e-12
# Tolerance for comparisons of normalized direction vectors:
_DIRECTION_REL_TOL = 1e-9
_DIRECTION_ABS_TOL = 1e-12
# Widths at or below this threshold are treated as zero:
_WIDTH_ABS_TOL = 1e-12
# Tolerances for arc angle span classifications:
_ANGLE_SPAN_REL_TOL = 1e-9
_ANGLE_SPAN_ABS_TOL = 0.0
# Relative tolerance for comparing old and new arc angle spans (issue #702):
_ARC_ANGLE_REL_TOL = 1e-8
_ARC_ANGLE_ABS_TOL = 0.0
# Default tolerance for INSERT coordinate system orthogonality checks:
_INSERT_TOLERANCE = 1e-9


class TransformError(Exception):
    """Raised when a transformation produces an invalid result."""


class NonUniformScalingError(TransformError):
    """Raised when an entity does not support non-uniform scaling."""


class InsertTransformationError(TransformError):
    """Raised when a transformation cannot be represented by an INSERT entity."""


def _matrix_is_finite(matrix: Matrix44) -> bool:
    return all(map(math.isfinite, matrix))


def _validate_matrix(matrix: Matrix44, name: str = "m") -> None:
    if not isinstance(matrix, Matrix44):
        raise TypeError(f"{name} must be a Matrix44 object")
    if not _matrix_is_finite(matrix):
        raise ValueError(f"{name} must have finite entries")


def _is_finite_vec3(vec: Vec3) -> bool:
    return math.isfinite(vec.x) and math.isfinite(vec.y) and math.isfinite(vec.z)


def _magnitudes_close(a: float, b: float) -> bool:
    scale = max(a, b)
    return math.isclose(a, b, rel_tol=_SCALE_REL_TOL, abs_tol=_SCALE_ABS_TOL * scale)


def _is_orthogonal_dot(dot: float) -> bool:
    return math.isclose(dot, 0.0, rel_tol=0.0, abs_tol=_ORTHOGONALITY_ABS_TOL)


def _is_degenerate_cross(magnitude: float) -> bool:
    return math.isclose(magnitude, 0.0, rel_tol=0.0, abs_tol=_DEGENERATE_AXIS_ABS_TOL)


def _as_matrix(m: Matrix44 | None) -> Matrix44:
    if m is None:
        return Matrix44()
    _validate_matrix(m, "m")
    return m


def _as_scale_factors(scale: Any) -> tuple[float, float, float]:
    if isinstance(scale, (str, bytes, bytearray)):
        raise TypeError("scale must be a sequence of three real numbers")
    try:
        values = tuple(scale)
    except TypeError:
        raise TypeError("scale must be a sequence of three real numbers") from None
    if len(values) != 3:
        raise ValueError("scale must have exactly 3 values")
    return (
        as_float(values[0], "scale_factor_x"),
        as_float(values[1], "scale_factor_y"),
        as_float(values[2], "scale_factor_z"),
    )


def transform_thickness_and_extrusion_without_ocs(
    entity: DXFGraphic, m: Matrix44
) -> None:
    """Transform extrusion vector and thickness without an OCS.

    A null extrusion vector falls back to the WCS z-axis. Extrusion vectors
    are normalized before the thickness transformation. A collapsed transformed
    extrusion falls back to the WCS z-axis.

    Args:
        entity: DXF entity with optional ``extrusion`` and ``thickness``
            attributes
        m: transformation matrix

    Raises:
        TypeError: `m` is not a :class:`Matrix44` object, or an input has an
            invalid type
        ValueError: `m` has non-finite entries, or an input is non-finite
        TransformError: the transformed thickness or extrusion has non-finite
            coordinates

    """
    _validate_matrix(m, "m")
    extrusion = Z_AXIS
    if entity.dxf.hasattr("extrusion"):
        extrusion = as_vec3(entity.dxf.extrusion, "extrusion")
    if extrusion.is_null:  # invalid extrusion vector
        extrusion = Z_AXIS
    else:
        extrusion = extrusion.normalize()

    new_thickness: float | None = None
    if entity.dxf.hasattr("thickness"):
        thickness = as_float(entity.dxf.thickness, "thickness")
        if thickness:
            reflection = 1.0 if thickness > 0.0 else -1.0
            thickness_vec = m.transform_direction(extrusion * thickness)
            if not _is_finite_vec3(thickness_vec):
                raise TransformError(
                    "transformed thickness direction has non-finite coordinates"
                )
            new_thickness = thickness_vec.magnitude * reflection
            if not math.isfinite(new_thickness):
                raise TransformError("transformed thickness is not finite")

    new_extrusion = m.transform_direction(extrusion)
    if not _is_finite_vec3(new_extrusion):
        raise TransformError("transformed extrusion has non-finite coordinates")
    if new_extrusion.magnitude == 0.0:
        final_extrusion = Z_AXIS
    else:
        final_extrusion = new_extrusion.normalize()
        if not _is_finite_vec3(final_extrusion):
            raise TransformError("transformed extrusion is not finite")

    if new_thickness is not None:
        entity.dxf.thickness = new_thickness
    entity.dxf.extrusion = final_extrusion


def _transform_extrusion_axes(old_ocs: OCS, m: Matrix44) -> tuple[Vec3, bool]:
    x_axis = m.transform_direction(old_ocs.ux)
    y_axis = m.transform_direction(old_ocs.uy)
    if not (_is_finite_vec3(x_axis) and _is_finite_vec3(y_axis)):
        raise TransformError("transformed extrusion axes are not finite")
    mag_x = x_axis.magnitude
    mag_y = y_axis.magnitude
    if not (math.isfinite(mag_x) and math.isfinite(mag_y)):
        raise TransformError("transformed extrusion axes are not finite")
    if mag_x == 0.0 or mag_y == 0.0:
        raise TransformError("transformed extrusion axes are degenerate")
    unit_x = x_axis.normalize()
    unit_y = y_axis.normalize()
    is_uniform = _magnitudes_close(mag_x, mag_y) and _is_orthogonal_dot(
        unit_x.dot(unit_y)
    )
    normal = unit_x.cross(unit_y)
    normal_magnitude = normal.magnitude
    if not math.isfinite(normal_magnitude) or _is_degenerate_cross(normal_magnitude):
        raise TransformError("transformed extrusion axes are degenerate")
    new_extrusion = normal.normalize()
    if not _is_finite_vec3(new_extrusion):
        raise TransformError("transformed extrusion is not finite")
    return new_extrusion, is_uniform


def transform_extrusion(extrusion: UVec, m: Matrix44) -> tuple[Vec3, bool]:
    """Transform an old extrusion vector into a new extrusion vector.

    The new extrusion vector is perpendicular to the plane defined by the
    transformed old x- and y-axis. The boolean return value is ``True`` if the
    transformed x- and y-axis have equal magnitudes and are orthogonal.

    Args:
        extrusion: extrusion vector of the old OCS as :class:`Vec3`
            compatible object
        m: transformation matrix

    Returns:
        tuple of the normalized new extrusion vector and a boolean value that
        is ``True`` for a uniform scaled xy-plane

    Raises:
        TypeError: `extrusion` is not a point compatible object, or `m` is not
            a :class:`Matrix44` object
        ValueError: `extrusion` is a null vector or has non-finite coordinates,
            or `m` has non-finite entries
        TransformError: the transformed axes are degenerate or have non-finite
            coordinates

    """
    _validate_matrix(m, "m")
    old_ocs = OCS(extrusion)
    return _transform_extrusion_axes(old_ocs, m)


class OCSTransform:
    """Transform coordinates and directions from an old OCS into a new OCS.

    The transformation combines the old OCS, the transformation matrix, and
    the new OCS defined by the transformed extrusion vector. The combined
    transformation matrix is computed once during construction. The ``m``,
    ``old_ocs`` and ``new_ocs`` attributes are construction-time values. Do not
    change them after construction.

    Args:
        extrusion: old extrusion vector as :class:`Vec3` compatible object or
            ``None`` to use identity OCS values
        m: transformation matrix or ``None`` to use the identity matrix

    Raises:
        TypeError: `extrusion` is not a point compatible object, or `m` is not
            a :class:`Matrix44` object
        ValueError: `extrusion` is a null vector or has non-finite coordinates,
            or `m` has non-finite entries
        TransformError: `m` produces degenerate or non-finite transformed axes

    """

    def __init__(self, extrusion: UVec | None = None, m: Matrix44 | None = None):
        self.m = _as_matrix(m)
        self.scale_uniform: bool = True
        if extrusion is None:  # fill in identity values
            old_ocs = OCS()
            new_ocs = OCS()
            scale_uniform = True
        else:
            old_ocs = OCS(extrusion)
            new_extrusion, scale_uniform = _transform_extrusion_axes(old_ocs, self.m)
            new_ocs = OCS(new_extrusion)
        self._reset_ocs(old_ocs, new_ocs, scale_uniform)

    def _reset_ocs(self, old_ocs: OCS, new_ocs: OCS, scale_uniform: bool) -> None:
        self.old_ocs = old_ocs
        self.new_ocs = new_ocs
        self.scale_uniform = scale_uniform
        world_transform = old_ocs.matrix * self.m
        new_inverse = new_ocs.matrix.copy()
        new_inverse.transpose()
        matrix = world_transform * new_inverse
        if not (_matrix_is_finite(world_transform) and _matrix_is_finite(matrix)):
            raise TransformError("transformed coordinate system has non-finite values")
        self._matrix = matrix
        self._world_transform = world_transform
        self._scale_vector_axes_cache: tuple[float, float, float] | None = None

    @property
    def old_extrusion(self) -> Vec3:
        return self.old_ocs.uz

    @property
    def new_extrusion(self) -> Vec3:
        return self.new_ocs.uz

    @classmethod
    def from_ocs(
        cls,
        old: OCS,
        new: OCS,
        m: Matrix44 | None,
        scale_uniform=True,
    ) -> OCSTransform:
        """Create an OCS transformation from explicit OCS objects.

        Args:
            old: old OCS
            new: new OCS
            m: transformation matrix or ``None`` to use the identity matrix
            scale_uniform: ``True`` if the transformation has a uniform scaled
                xy-plane

        Returns:
            new :class:`OCSTransform` object

        Raises:
            TypeError: `m` is not a :class:`Matrix44` object
            ValueError: `m` has non-finite entries
            TransformError: the combined transformation has non-finite values

        """
        ocs = cls.__new__(cls)
        ocs.m = _as_matrix(m)
        ocs.scale_uniform = scale_uniform
        ocs._reset_ocs(old, new, scale_uniform)
        return ocs

    def _transform_direction(self, direction: Vec3, *, reject_null: bool) -> Vec3:
        result = self._matrix.transform_direction(direction)
        if not _is_finite_vec3(result):
            raise TransformError("transformed direction has non-finite coordinates")
        if reject_null and result.x == 0.0 and result.y == 0.0 and result.z == 0.0:
            raise TransformError("transformed direction is a null vector")
        return result

    def transform_length(self, length: UVec, reflection: float = 1.0) -> float:
        """Return the transformed magnitude of a direction vector.

        The magnitude is transformed from the old OCS into WCS. The optional
        `reflection` argument applies a sign correction.

        Args:
            length: direction vector as :class:`Vec3` compatible object
            reflection: sign source for the reflection correction

        Returns:
            transformed magnitude as ``float``

        Raises:
            TypeError: an input has an invalid type
            ValueError: `length` has non-finite coordinates, or `reflection` is
                not finite
            TransformError: a non-null direction collapses to a null vector or
                has non-finite coordinates

        """
        direction = as_vec3(length, "length")
        reflection_value = as_float(reflection, "reflection")
        reflection_sign = -1.0 if reflection_value < 0.0 else 1.0
        result = self._world_transform.transform_direction(direction)
        if not _is_finite_vec3(result):
            raise TransformError("transformed direction has non-finite coordinates")
        if (
            (direction.x != 0.0 or direction.y != 0.0 or direction.z != 0.0)
            and result.x == 0.0
            and result.y == 0.0
            and result.z == 0.0
        ):
            raise TransformError("transformed direction is a null vector")
        return result.magnitude * reflection_sign

    def transform_width(self, width: float) -> float:
        """Transform the width of a linear OCS entity.

        The transformation assumes a uniform xy-scaling and returns the
        largest transformed x- or y-axis width.

        Args:
            width: width value

        Returns:
            transformed width as ``float``, always non-negative

        Raises:
            TypeError: `width` is not a real number
            ValueError: `width` is not finite
            TransformError: a non-null direction collapses to a null vector or
                has non-finite coordinates

        """
        width_value = as_float(width, "width")
        abs_width = abs(width_value)
        if abs_width > _WIDTH_ABS_TOL:  # assume a uniform scaling!
            return max(
                self.transform_length((abs_width, 0, 0)),
                self.transform_length((0, abs_width, 0)),
            )
        return 0.0

    transform_scale_factor = transform_length

    def transform_ocs_direction(self, direction: UVec) -> Vec3:
        """Transform an OCS direction from the old OCS into the new OCS.

        Args:
            direction: direction vector as :class:`Vec3` compatible object

        Returns:
            transformed direction as :class:`Vec3` object

        Raises:
            TypeError: `direction` is not a point compatible object
            ValueError: `direction` has non-finite coordinates
            TransformError: a non-null direction collapses to a null vector or
                has non-finite coordinates

        """
        direction_vec = as_vec3(direction, "direction")
        reject_null = (
            direction_vec.x != 0.0 or direction_vec.y != 0.0 or direction_vec.z != 0.0
        )
        return self._transform_direction(direction_vec, reject_null=reject_null)

    def transform_thickness(self, thickness: float) -> float:
        """Transform the thickness attribute of an OCS entity.

        Thickness is always applied in the z-axis direction of the OCS, also
        known as the extrusion vector.

        Args:
            thickness: thickness value

        Returns:
            transformed thickness as ``float``

        Raises:
            TypeError: `thickness` is not a real number
            ValueError: `thickness` is not finite
            TransformError: a non-null direction collapses to a null vector or
                has non-finite coordinates

        """
        thickness_value = as_float(thickness, "thickness")
        if thickness_value == 0.0:
            return 0.0
        # Only the z-component of the transformed thickness vector is relevant
        # for the direction of the new OCS z-axis. The input and output
        # thickness can be negative.
        result = self._transform_direction(
            Vec3(0, 0, thickness_value), reject_null=True
        )
        return result.z

    def transform_vertex(self, vertex: UVec) -> Vec3:
        """Transform a vertex from the old OCS into the new OCS.

        Args:
            vertex: vertex as :class:`Vec3` compatible object

        Returns:
            transformed vertex as :class:`Vec3` object

        Raises:
            TypeError: `vertex` is not a point compatible object
            ValueError: `vertex` has non-finite coordinates
            TransformError: the transformed vertex has non-finite coordinates

        """
        point = as_vec3(vertex, "vertex")
        result = self._matrix.transform(point)
        if not _is_finite_vec3(result):
            raise TransformError("transformed vertex has non-finite coordinates")
        return result

    def transform_2d_vertex(self, vertex: UVec, elevation: float) -> Vec2:
        """Transform a 2D vertex from the old OCS into the new OCS.

        Args:
            vertex: 2D vertex as :class:`Vec2` compatible object
            elevation: elevation along the old OCS z-axis

        Returns:
            transformed 2D vertex as :class:`Vec2` object

        Raises:
            TypeError: an input has an invalid type
            ValueError: `vertex` has non-finite coordinates, or `elevation` is
                not finite
            TransformError: the transformed vertex has non-finite coordinates

        """
        point = as_vec2(vertex, "vertex")
        elevation_value = as_float(elevation, "elevation")
        result = self._matrix.transform(Vec3(point.x, point.y, elevation_value))
        if not _is_finite_vec3(result):
            raise TransformError("transformed vertex has non-finite coordinates")
        return Vec2(result.x, result.y)

    def transform_direction(self, direction: UVec) -> Vec3:
        """Transform a direction vector from the old OCS into the new OCS.

        Args:
            direction: direction as :class:`Vec3` compatible object

        Returns:
            transformed direction as :class:`Vec3` object

        Raises:
            TypeError: `direction` is not a point compatible object
            ValueError: `direction` has non-finite coordinates
            TransformError: a non-null direction collapses to a null vector or
                has non-finite coordinates

        """
        direction_vec = as_vec3(direction, "direction")
        reject_null = (
            direction_vec.x != 0.0 or direction_vec.y != 0.0 or direction_vec.z != 0.0
        )
        return self._transform_direction(direction_vec, reject_null=reject_null)

    def transform_angle(self, angle: float) -> float:
        """Transform an angle from the old OCS into the new OCS.

        Args:
            angle: angle in radians

        Returns:
            transformed angle in radians as ``float``

        Raises:
            TypeError: `angle` is not a real number
            ValueError: `angle` is not finite
            TransformError: the transformed direction is a null vector or has
                non-finite coordinates

        """
        angle_value = as_float(angle, "angle")
        direction = Vec3.from_angle(angle_value)
        return self._transform_direction(direction, reject_null=True).angle

    def transform_deg_angle(self, angle: float) -> float:
        """Transform an angle from the old OCS into the new OCS.

        Args:
            angle: angle in degrees

        Returns:
            transformed angle in degrees as ``float``

        Raises:
            TypeError: `angle` is not a real number
            ValueError: `angle` is not finite
            TransformError: the transformed direction is a null vector or has
                non-finite coordinates

        """
        angle_value = as_float(angle, "angle")
        return self.transform_angle(angle_value * RADIANS) * DEG

    def transform_ccw_arc_angles(self, start: float, end: float) -> tuple[float, float]:
        """Transform arc start- and end angles into counter-clockwise
        orientation.

        Args:
            start: start angle in radians
            end: end angle in radians

        Returns:
            tuple of transformed start- and end angle in radians

        Raises:
            TypeError: an angle is not a real number
            ValueError: an angle is not finite
            TransformError: a transformed direction is a null vector or has
                non-finite coordinates

        """
        start_value = as_float(start, "start")
        end_value = as_float(end, "end")
        old_angle_span = arc_angle_span_rad(start_value, end_value)  # always >= 0
        new_start = self.transform_angle(start_value)
        new_end = self.transform_angle(end_value)
        if math.isclose(
            old_angle_span,
            math.pi,
            rel_tol=_ANGLE_SPAN_REL_TOL,
            abs_tol=_ANGLE_SPAN_ABS_TOL,
        ):  # semicircle
            old_angle_span = 1.0  # arbitrary angle span
            check = self.transform_angle(start_value + old_angle_span)
            new_angle_span = arc_angle_span_rad(new_start, check)
        elif math.isclose(
            old_angle_span,
            math.tau,
            rel_tol=_ANGLE_SPAN_REL_TOL,
            abs_tol=_ANGLE_SPAN_ABS_TOL,
        ):
            # preserve full circle span
            return new_start, new_start + math.tau
        else:
            new_angle_span = arc_angle_span_rad(new_start, new_end)

        if math.isclose(
            old_angle_span,
            new_angle_span,
            rel_tol=_ARC_ANGLE_REL_TOL,
            abs_tol=_ARC_ANGLE_ABS_TOL,
        ):
            return new_start, new_end
        else:  # reversed angle orientation
            return new_end, new_start

    def transform_ccw_arc_angles_deg(
        self, start: float, end: float
    ) -> tuple[float, float]:
        """Transform arc start- and end angles into counter-clockwise
        orientation.

        Args:
            start: start angle in degrees
            end: end angle in degrees

        Returns:
            tuple of transformed start- and end angle in degrees

        Raises:
            TypeError: an angle is not a real number
            ValueError: an angle is not finite
            TransformError: a transformed direction is a null vector or has
                non-finite coordinates

        """
        start_value = as_float(start, "start")
        end_value = as_float(end, "end")
        new_start, new_end = self.transform_ccw_arc_angles(
            start_value * RADIANS, end_value * RADIANS
        )
        return new_start * DEG, new_end * DEG

    def _scale_vector_axes(self) -> tuple[float, float, float]:
        cached = self._scale_vector_axes_cache
        if cached is not None:
            return cached
        world = self._world_transform
        raw_axes = (world.ux, world.uy, world.uz)
        if not all(_is_finite_vec3(axis) for axis in raw_axes):
            raise TransformError("transformed coordinate system has non-finite values")
        magnitudes = tuple(axis.magnitude for axis in raw_axes)
        if not all(math.isfinite(value) for value in magnitudes):
            raise TransformError("transformed coordinate system has non-finite values")
        if any(value == 0.0 for value in magnitudes):
            raise TransformError("transformed coordinate system is degenerate")
        ux, uy, uz = (axis.normalize() for axis in raw_axes)
        expected_uy = uz.cross(ux)
        if _is_degenerate_cross(expected_uy.magnitude):
            raise TransformError("transformed coordinate system is degenerate")
        expected_uy = expected_uy.normalize()
        y_sign = (
            1.0
            if expected_uy.isclose(
                uy, rel_tol=_DIRECTION_REL_TOL, abs_tol=_DIRECTION_ABS_TOL
            )
            else -1.0
        )
        result = (magnitudes[0], magnitudes[1] * y_sign, magnitudes[2])
        self._scale_vector_axes_cache = result
        return result

    def transform_scale_vector(self, vec: UVec) -> Vec3:
        """Transform a scale vector from the old OCS into the new OCS.

        Args:
            vec: scale vector as :class:`Vec3` compatible object

        Returns:
            transformed scale vector as :class:`Vec3` object

        Raises:
            TypeError: `vec` is not a point compatible object
            ValueError: `vec` has non-finite coordinates
            TransformError: a transformed axis is degenerate or has non-finite
                values

        """
        scale_vec = as_vec3(vec, "vec")
        mag_x, mag_y, mag_z = self._scale_vector_axes()
        x_scale = mag_x * scale_vec.x
        y_scale = mag_y * scale_vec.y
        z_scale = mag_z * scale_vec.z
        if not (
            math.isfinite(x_scale) and math.isfinite(y_scale) and math.isfinite(z_scale)
        ):
            raise TransformError("transformed scale vector has non-finite values")
        return Vec3(x_scale, y_scale, z_scale)


class WCSTransform:
    """Transform WCS vectors and directions by a transformation matrix.

    The constructor transforms the WCS axes once and validates the results.
    Non-orthogonal transformations are allowed. Degenerate matrices, where any
    transformed axis is null, raise :class:`TransformError`. The ``m``
    attribute is a construction-time value. Do not change it after
    construction.

    Args:
        m: transformation matrix

    Raises:
        TypeError: `m` is not a :class:`Matrix44` object
        ValueError: `m` has non-finite entries
        TransformError: the transformed axes are degenerate or have non-finite
            coordinates

    Attributes:
        has_uniform_xy_scaling: ``True`` if the transformed x- and y-axis have
            equal magnitudes and are orthogonal
        has_uniform_xyz_scaling: ``True`` if all transformed axes have equal
            magnitudes and are pairwise orthogonal
        uniform_scale: magnitude of the transformed x-axis

    """

    def __init__(self, m: Matrix44):
        _validate_matrix(m, "m")
        self.m = m
        new_x = m.transform_direction(X_AXIS)
        new_y = m.transform_direction(Y_AXIS)
        new_z = m.transform_direction(Z_AXIS)
        if not (
            _is_finite_vec3(new_x) and _is_finite_vec3(new_y) and _is_finite_vec3(new_z)
        ):
            raise TransformError("transformed axes are not finite")
        magnitudes = (
            new_x.magnitude,
            new_y.magnitude,
            new_z.magnitude,
        )
        if not all(math.isfinite(value) for value in magnitudes):
            raise TransformError("transformed axes are not finite")
        if any(value == 0.0 for value in magnitudes):
            raise TransformError("transformed axes are degenerate")
        mag_x, mag_y, mag_z = magnitudes
        unit_x = new_x.normalize()
        unit_y = new_y.normalize()
        unit_z = new_z.normalize()
        determinant = abs(unit_x.cross(unit_y).dot(unit_z))
        if math.isclose(
            determinant,
            0.0,
            rel_tol=0.0,
            abs_tol=_DEGENERATE_AXIS_ABS_TOL,
        ):
            raise TransformError("transformed axes are degenerate")
        dot_xy = unit_x.dot(unit_y)
        dot_xz = unit_x.dot(unit_z)
        dot_yz = unit_y.dot(unit_z)
        self.has_uniform_xy_scaling = _magnitudes_close(
            mag_x, mag_y
        ) and _is_orthogonal_dot(dot_xy)
        self.has_uniform_xyz_scaling = (
            self.has_uniform_xy_scaling
            and _magnitudes_close(mag_x, mag_z)
            and _is_orthogonal_dot(dot_xz)
            and _is_orthogonal_dot(dot_yz)
        )
        self._axis_magnitudes = (mag_x, mag_y, mag_z)
        self.uniform_scale = mag_x

    def transform_length(self, value: float, axis: str = "x") -> float:
        """Return the transformed magnitude along one WCS axis.

        Args:
            value: length value
            axis: axis name, one of ``"x"``, ``"y"`` or ``"z"``

        Returns:
            transformed magnitude as ``float``

        Raises:
            TypeError: `value` is not a real number
            ValueError: `value` is not finite, or `axis` is invalid

        """
        length = as_float(value, "value")
        if axis == "x":
            scale = self._axis_magnitudes[0]
        elif axis == "y":
            scale = self._axis_magnitudes[1]
        elif axis == "z":
            scale = self._axis_magnitudes[2]
        else:
            raise ValueError(f"invalid axis '{axis}'")
        return abs(length) * scale


class InsertCoordinateSystem:
    """Define an INSERT coordinate system.

    Args:
        insert: insertion location as :class:`Vec3` compatible object
        scale: scaling factors for x-, y- and z-axis as sequence of three
            real numbers
        rotation: rotation angle around the extrusion vector in degrees
        extrusion: extrusion vector which defines the :ref:`OCS` as
            :class:`Vec3` compatible object

    Raises:
        TypeError: an input has an invalid type, or `scale` is not a sequence
            of real numbers
        ValueError: `scale` does not have exactly three values, or an input is
            non-finite or a null extrusion vector

    Attributes:
        insert: insertion location as :class:`Vec3` object
        scale_factor_x: x-axis scaling factor
        scale_factor_y: y-axis scaling factor
        scale_factor_z: z-axis scaling factor
        rotation: rotation angle in degrees
        extrusion: extrusion vector as :class:`Vec3` object

    """

    def __init__(
        self,
        insert: UVec,
        scale: tuple[float, float, float],
        rotation: float,
        extrusion: UVec,
    ):
        self.insert = as_vec3(insert, "insert")
        (
            self.scale_factor_x,
            self.scale_factor_y,
            self.scale_factor_z,
        ) = _as_scale_factors(scale)
        self.rotation = as_float(rotation, "rotation")
        self.extrusion = as_non_null_vec3(extrusion, "extrusion")

    def transform(
        self, m: Matrix44, tol: float = _INSERT_TOLERANCE
    ) -> InsertCoordinateSystem:
        """Return the transformed INSERT coordinate system.

        Args:
            m: transformation matrix
            tol: non-negative tolerance for the orthogonality and axis checks

        Returns:
            transformed :class:`InsertCoordinateSystem` object

        Raises:
            TypeError: an input has an invalid type
            ValueError: `m` has non-finite entries, `tol` is not finite or is
                negative, or an attribute is non-finite
            InsertTransformationError: the transformed coordinate system is
                degenerate, non-orthogonal or has non-finite values

        """
        _validate_matrix(m, "m")
        tolerance = as_tolerance(tol, "tol")
        insert = as_vec3(self.insert, "insert")
        scale_x = as_float(self.scale_factor_x, "scale_factor_x")
        scale_y = as_float(self.scale_factor_y, "scale_factor_y")
        scale_z = as_float(self.scale_factor_z, "scale_factor_z")
        rotation = as_float(self.rotation, "rotation")
        old_ocs = OCS(self.extrusion)
        ux = old_ocs.ux
        uy = old_ocs.uy
        # Transform source OCS axis into the target coordinate system:
        if rotation:
            # A transformative OCS (extrusion vector != Z_AXIS) requires a full
            # transformation of the rotated OCS x- and y-axis:
            rotated_ocs_x_axis = Vec3.from_deg_angle(rotation)
            rotated_ocs_y_axis = Vec3.from_deg_angle(rotation + 90)
            ux = old_ocs.to_wcs(rotated_ocs_x_axis)
            uy = old_ocs.to_wcs(rotated_ocs_y_axis)

        raw_axes = (
            m.transform_direction(ux),
            m.transform_direction(uy),
            m.transform_direction(old_ocs.uz),
        )
        if not all(_is_finite_vec3(axis) for axis in raw_axes):
            raise InsertTransformationError(
                "target coordinate system has non-finite axes"
            )
        magnitudes = tuple(axis.magnitude for axis in raw_axes)
        if not all(math.isfinite(value) for value in magnitudes):
            raise InsertTransformationError(
                "target coordinate system has non-finite axes"
            )
        if any(value == 0.0 for value in magnitudes):
            raise InsertTransformationError("target coordinate system is degenerate")
        ux, uy, uz = (axis.normalize() for axis in raw_axes)
        # check for orthogonal x-, y- and z-axis:
        if (
            abs(ux.dot(uz)) > tolerance
            or abs(ux.dot(uy)) > tolerance
            or abs(uz.dot(uy)) > tolerance
        ):
            raise InsertTransformationError("Non-orthogonal target system.")

        # Calculate new axis scaling factors:
        x_scale = magnitudes[0] * scale_x
        y_scale = magnitudes[1] * scale_y
        z_scale = magnitudes[2] * scale_z
        if not (
            math.isfinite(x_scale) and math.isfinite(y_scale) and math.isfinite(z_scale)
        ):
            raise InsertTransformationError(
                "target coordinate system has non-finite scale factors"
            )
        # expected y-axis for an orthogonal right-handed coordinate system:
        expected_uy = uz.cross(ux)
        if _is_degenerate_cross(expected_uy.magnitude):
            raise InsertTransformationError("target coordinate system is degenerate")
        expected_uy = expected_uy.normalize()
        if not expected_uy.isclose(uy, rel_tol=0.0, abs_tol=tolerance):
            # new y-axis points into opposite direction:
            y_scale = -y_scale

        try:
            ocs_transform = OCSTransform.from_ocs(old_ocs, OCS(uz), m)
            new_insert = ocs_transform.transform_vertex(insert)
            new_rotation = ocs_transform.transform_deg_angle(rotation)
        except TransformError as error:
            raise InsertTransformationError(
                f"target coordinate system is invalid: {error}"
            ) from None

        return InsertCoordinateSystem(
            insert=new_insert,
            scale=(x_scale, y_scale, z_scale),
            rotation=new_rotation,
            extrusion=uz,
        )
