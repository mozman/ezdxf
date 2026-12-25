# Copyright (c) 2018-2026 Manfred Moitzi
# License: MIT License
"""Object and user coordinate system transformation classes.

The constructors and transformation methods validate numeric inputs and reject
non-finite values.
"""
from __future__ import annotations
from typing import TYPE_CHECKING, Sequence, Iterable, Optional, Iterator, cast
import math

import numpy as np

from ezdxf.math import Vec3, UVec, X_AXIS, Y_AXIS, Z_AXIS, Matrix44
from ezdxf.colors import RGB
from .typesafe import as_float
from .typesafe_vectors import (
    as_non_null_vec3,
    as_vec3,
    as_vec3_array,
    as_vec3_list,
)

if TYPE_CHECKING:
    from ezdxf.layouts import BaseLayout

__all__ = ["OCS", "UCS", "PassTroughUCS"]

_1_OVER_64 = 1.0 / 64.0
# An extrusion vector within these tolerances of the WCS z-axis uses the
# identity transformation:
_Z_AXIS_REL_TOL = 1e-9
_Z_AXIS_ABS_TOL = 1e-12


def _unit_vector(vec: Vec3, name: str) -> Vec3:
    x, y, z = vec.x, vec.y, vec.z
    if not (math.isfinite(x) and math.isfinite(y) and math.isfinite(z)):
        raise ValueError(f"{name} must have finite coordinates")
    scale = max(abs(x), abs(y), abs(z))
    if scale == 0.0:
        raise ValueError(f"{name} must not be a null vector")
    scaled = Vec3(x / scale, y / scale, z / scale)
    unit = scaled.normalize()
    if not (math.isfinite(unit.x) and math.isfinite(unit.y) and math.isfinite(unit.z)):
        raise ValueError(f"{name} cannot be normalized to a finite unit vector")
    return unit


def _derived_axis(first: Vec3, second: Vec3, first_name: str, second_name: str) -> Vec3:
    """Return the normalized cross product of two unit vectors."""
    axis = first.cross(second)
    if axis.magnitude == 0.0:
        raise ValueError(f"{first_name} and {second_name} must not be parallel")
    return _unit_vector(axis, f"{first_name}/{second_name} cross product")


def _cross_axis(axis: Vec3, direction: Vec3) -> Vec3:
    cross = _unit_vector(axis, "axis").cross(_unit_vector(direction, "point"))
    if cross.magnitude == 0.0:
        raise ValueError("point must not be collinear with the axis")
    return _unit_vector(cross, "point")


def render_axis(
    layout: BaseLayout,
    start: UVec,
    points: Sequence[UVec],
    colors: Sequence[int] = RGB(1, 3, 5),
) -> None:
    """Render lines from `start` to each point in `points`.

    Args:
        layout: target layout
        start: start point of the axis lines
        points: end points of the axis lines
        colors: color for each axis line, must match the count of `points`

    Raises:
        ValueError: `colors` has a different length than `points`

    """
    point_sequence = tuple(points)
    color_sequence = tuple(colors)
    if len(color_sequence) != len(point_sequence):
        raise ValueError("colors must match the number of points")
    for point, color in zip(point_sequence, color_sequence):
        layout.add_line(start, point, dxfattribs={"color": color})


class OCS:
    """Establish an :ref:`OCS` for a given extrusion vector.

    The arbitrary axis algorithm computes the x- and y-axis. The origin of the
    OCS is the WCS origin. An extrusion vector close to the WCS z-axis uses the
    identity transformation. The module constants ``_Z_AXIS_REL_TOL`` and
    ``_Z_AXIS_ABS_TOL`` define the tolerance for this test. The transformation
    matrix is stored in the ``matrix`` attribute.

    Args:
        extrusion: extrusion vector as :class:`Vec3` compatible object

    Raises:
        TypeError: `extrusion` is not a point compatible object
        ValueError: `extrusion` is a null vector or has non-finite coordinates

    """

    def __init__(self, extrusion: UVec = Z_AXIS):
        extrusion_vec = as_non_null_vec3(extrusion, "extrusion")
        Az = _unit_vector(extrusion_vec, "extrusion")
        self.matrix = Matrix44()
        self.transform = not Az.isclose(
            Z_AXIS, rel_tol=_Z_AXIS_REL_TOL, abs_tol=_Z_AXIS_ABS_TOL
        )
        if self.transform:
            if (abs(Az.x) < _1_OVER_64) and (abs(Az.y) < _1_OVER_64):
                Ax = Y_AXIS.cross(Az)
            else:
                Ax = Z_AXIS.cross(Az)
            Ax = _unit_vector(Ax, "extrusion")
            Ay = _unit_vector(Az.cross(Ax), "extrusion")
            self.matrix = Matrix44.ucs(Ax, Ay, Az)

    @property
    def ux(self) -> Vec3:
        """Unit vector of the x-axis."""
        return self.matrix.ux

    @property
    def uy(self) -> Vec3:
        """Unit vector of the y-axis."""
        return self.matrix.uy

    @property
    def uz(self) -> Vec3:
        """Unit vector of the z-axis."""
        return self.matrix.uz

    def from_wcs(self, point: UVec) -> Vec3:
        """Return the OCS vector for the WCS `point`.

        Args:
            point: WCS point as :class:`Vec3` compatible object

        Returns:
            OCS vector as :class:`Vec3` object

        Raises:
            TypeError: `point` is not a point compatible object
            ValueError: `point` has non-finite coordinates

        """
        p3 = as_vec3(point, "point")
        if self.transform:
            return self.matrix.ocs_from_wcs(p3)
        else:
            return p3

    def points_from_wcs(self, points: Iterable[UVec]) -> Iterator[Vec3]:
        """Yield OCS vectors for the WCS `points`.

        The method validates all points before it yields the first OCS vector.

        Args:
            points: iterable of WCS points as :class:`Vec3` compatible objects
                or a 2D NumPy array

        Yields:
            OCS vectors as :class:`Vec3` objects

        Raises:
            TypeError: a point is not a point compatible object, or a NumPy
                array does not contain real numbers
            ValueError: a point has non-finite coordinates, or a NumPy array
                has an invalid shape

        """
        if isinstance(points, np.ndarray):
            array = as_vec3_array(points, "points")
            if self.transform:
                ocs_from_wcs = self.matrix.ocs_from_wcs
                for row in array:
                    yield ocs_from_wcs(row)
            else:
                yield from (Vec3(x, y, z) for x, y, z in array)
            return
        vertices = as_vec3_list(points, "points")
        if self.transform:
            ocs_from_wcs = self.matrix.ocs_from_wcs
            for vertex in vertices:
                yield ocs_from_wcs(vertex)
        else:
            yield from vertices

    def to_wcs(self, point: UVec) -> Vec3:
        """Return the WCS vector for the OCS `point`.

        Args:
            point: OCS point as :class:`Vec3` compatible object

        Returns:
            WCS vector as :class:`Vec3` object

        Raises:
            TypeError: `point` is not a point compatible object
            ValueError: `point` has non-finite coordinates

        """
        p3 = as_vec3(point, "point")
        if self.transform:
            return self.matrix.ocs_to_wcs(p3)
        else:
            return p3

    def points_to_wcs(self, points: Iterable[UVec]) -> Iterator[Vec3]:
        """Yield WCS vectors for the OCS `points`.

        The method validates all points before it yields the first WCS vector.

        Args:
            points: iterable of OCS points as :class:`Vec3` compatible objects
                or a 2D NumPy array

        Yields:
            WCS vectors as :class:`Vec3` objects

        Raises:
            TypeError: a point is not a point compatible object, or a NumPy
                array does not contain real numbers
            ValueError: a point has non-finite coordinates, or a NumPy array
                has an invalid shape

        """
        if isinstance(points, np.ndarray):
            array = as_vec3_array(points, "points")
            if self.transform:
                yield from self.matrix.transform_directions(array)
            else:
                yield from (Vec3(x, y, z) for x, y, z in array)
            return
        vertices = as_vec3_list(points, "points")
        if self.transform:
            ocs_to_wcs = self.matrix.ocs_to_wcs
            for vertex in vertices:
                yield ocs_to_wcs(vertex)
        else:
            yield from vertices

    def render_axis(
        self,
        layout: BaseLayout,
        length: float = 1,
        colors: Sequence[int] = RGB(1, 3, 5),
    ) -> None:
        """Render the OCS axes as 3D lines in `layout`.

        Args:
            layout: target layout
            length: length of the axis lines
            colors: color for each axis line

        Raises:
            TypeError: `length` is not a real number
            ValueError: `length` is non-finite, or `colors` does not contain
                exactly three colors

        """
        axis_length = as_float(length, "length")
        render_axis(
            layout,
            start=(0, 0, 0),
            points=(
                self.to_wcs(X_AXIS * axis_length),
                self.to_wcs(Y_AXIS * axis_length),
                self.to_wcs(Z_AXIS * axis_length),
            ),
            colors=colors,
        )


class UCS:
    """Establish a user coordinate system (:ref:`UCS`).

    The UCS is defined by the origin and zero, two, or three axes in WCS. If two
    axes are given, the missing axis is the normalized cross product of the
    given axes. If no axis is given, the UCS uses the WCS axes. Exactly one axis
    is invalid.

    The constructor normalizes axis vectors. :meth:`copy` keeps the current
    transformation matrix exactly.

    Args:
        origin: UCS origin in WCS as :class:`Vec3` compatible object
        ux: x-axis vector in WCS as :class:`Vec3` compatible object or ``None``
        uy: y-axis vector in WCS as :class:`Vec3` compatible object or ``None``
        uz: z-axis vector in WCS as :class:`Vec3` compatible object or ``None``

    Raises:
        TypeError: an input is not a point compatible object
        ValueError: an input has non-finite coordinates, an axis is a null
            vector, exactly one axis is given, or two axes are parallel

    """

    def __init__(
        self,
        origin: UVec = (0, 0, 0),
        ux: Optional[UVec] = None,
        uy: Optional[UVec] = None,
        uz: Optional[UVec] = None,
    ):
        origin_vec = as_vec3(origin, "origin")
        axes = {
            name: as_non_null_vec3(value, name)
            for name, value in (("ux", ux), ("uy", uy), ("uz", uz))
            if value is not None
        }
        if len(axes) == 1:
            raise ValueError("UCS requires 0, 2 or 3 axis vectors")
        if not axes:
            _ux: Vec3 = X_AXIS
            _uy: Vec3 = Y_AXIS
            _uz: Vec3 = Z_AXIS
        elif len(axes) == 2:
            if "ux" not in axes:
                _uy = _unit_vector(axes["uy"], "uy")
                _uz = _unit_vector(axes["uz"], "uz")
                _ux = _derived_axis(_uy, _uz, "uy", "uz")
            elif "uy" not in axes:
                _ux = _unit_vector(axes["ux"], "ux")
                _uz = _unit_vector(axes["uz"], "uz")
                _uy = _derived_axis(_uz, _ux, "uz", "ux")
            else:
                _ux = _unit_vector(axes["ux"], "ux")
                _uy = _unit_vector(axes["uy"], "uy")
                _uz = _derived_axis(_ux, _uy, "ux", "uy")
        else:  # all axes are given
            _ux = _unit_vector(axes["ux"], "ux")
            _uy = _unit_vector(axes["uy"], "uy")
            _uz = _unit_vector(axes["uz"], "uz")

        self.matrix: Matrix44 = Matrix44.ucs(_ux, _uy, _uz, origin_vec)

    @property
    def ux(self) -> Vec3:
        """Unit vector of the x-axis."""
        return self.matrix.ux

    @property
    def uy(self) -> Vec3:
        """Unit vector of the y-axis."""
        return self.matrix.uy

    @property
    def uz(self) -> Vec3:
        """Unit vector of the z-axis."""
        return self.matrix.uz

    @property
    def origin(self) -> Vec3:
        """Origin of the UCS in WCS."""
        return self.matrix.origin

    @origin.setter
    def origin(self, v: UVec) -> None:
        """Set the origin of the UCS.

        Args:
            v: new origin in WCS as :class:`Vec3` compatible object

        Raises:
            TypeError: `v` is not a point compatible object
            ValueError: `v` has non-finite coordinates

        """
        self.matrix.origin = as_vec3(v, "origin")

    def copy(self) -> UCS:
        """Return an exact copy of this UCS including its transformation
        matrix.
        """
        clone = self.__class__.__new__(self.__class__)
        clone.matrix = self.matrix.copy()
        return clone

    def to_wcs(self, point: UVec) -> Vec3:
        """Return the WCS point for the UCS `point`.

        Args:
            point: UCS point as :class:`Vec3` compatible object

        Returns:
            WCS point as :class:`Vec3` object

        Raises:
            TypeError: `point` is not a point compatible object
            ValueError: `point` has non-finite coordinates

        """
        point_vec = as_vec3(point, "point")
        return self.matrix.transform(point_vec)

    def points_to_wcs(self, points: Iterable[UVec]) -> Iterator[Vec3]:
        """Yield WCS points for the UCS `points`.

        The method validates all points before it yields the first WCS point.

        Args:
            points: iterable of UCS points as :class:`Vec3` compatible objects
                or a 2D NumPy array

        Yields:
            WCS points as :class:`Vec3` objects

        Raises:
            TypeError: a point is not a point compatible object, or a NumPy
                array does not contain real numbers
            ValueError: a point has non-finite coordinates, or a NumPy array
                has an invalid shape

        """
        if isinstance(points, np.ndarray):
            array = as_vec3_array(points, "points")
            yield from self.matrix.transform_vertices(array)
            return
        vertices = as_vec3_list(points, "points")
        yield from self.matrix.transform_vertices(vertices)

    def direction_to_wcs(self, vector: UVec) -> Vec3:
        """Return the WCS direction for the UCS `vector` without origin
        adjustment.

        Args:
            vector: UCS direction as :class:`Vec3` compatible object

        Returns:
            WCS direction as :class:`Vec3` object

        Raises:
            TypeError: `vector` is not a point compatible object
            ValueError: `vector` has non-finite coordinates

        """
        vector_vec = as_vec3(vector, "vector")
        return self.matrix.transform_direction(vector_vec)

    def from_wcs(self, point: UVec) -> Vec3:
        """Return the UCS point for the WCS `point`.

        Args:
            point: WCS point as :class:`Vec3` compatible object

        Returns:
            UCS point as :class:`Vec3` object

        Raises:
            TypeError: `point` is not a point compatible object
            ValueError: `point` has non-finite coordinates

        """
        point_vec = as_vec3(point, "point")
        return self.matrix.ucs_vertex_from_wcs(point_vec)

    def points_from_wcs(self, points: Iterable[UVec]) -> Iterator[Vec3]:
        """Yield UCS points for the WCS `points`.

        The method validates all points before it yields the first UCS point.

        Args:
            points: iterable of WCS points as :class:`Vec3` compatible objects
                or a 2D NumPy array

        Yields:
            UCS points as :class:`Vec3` objects

        Raises:
            TypeError: a point is not a point compatible object, or a NumPy
                array does not contain real numbers
            ValueError: a point has non-finite coordinates, or a NumPy array
                has an invalid shape

        """
        ucs_vertex_from_wcs = self.matrix.ucs_vertex_from_wcs
        if isinstance(points, np.ndarray):
            array = as_vec3_array(points, "points")
            for row in array:
                yield ucs_vertex_from_wcs(Vec3(row))
            return
        vertices = as_vec3_list(points, "points")
        for vertex in vertices:
            yield ucs_vertex_from_wcs(vertex)

    def direction_from_wcs(self, vector: UVec) -> Vec3:
        """Return the UCS direction for the WCS `vector` without origin
        adjustment.

        Args:
            vector: WCS direction as :class:`Vec3` compatible object

        Returns:
            UCS direction as :class:`Vec3` object

        Raises:
            TypeError: `vector` is not a point compatible object
            ValueError: `vector` has non-finite coordinates

        """
        vector_vec = as_vec3(vector, "vector")
        return self.matrix.ucs_direction_from_wcs(vector_vec)

    def to_ocs(self, point: UVec) -> Vec3:
        """Return the OCS vector for the UCS `point`.

        The :class:`OCS` is defined by the z-axis of the :class:`UCS`.

        Args:
            point: UCS point as :class:`Vec3` compatible object

        Returns:
            OCS vector as :class:`Vec3` object

        Raises:
            TypeError: `point` is not a point compatible object
            ValueError: `point` has non-finite coordinates

        """
        wpoint = self.to_wcs(point)
        return OCS(self.uz).from_wcs(wpoint)

    def points_to_ocs(self, points: Iterable[UVec]) -> Iterator[Vec3]:
        """Yield OCS vectors for the UCS `points`.

        The :class:`OCS` is defined by the z-axis of the :class:`UCS`. The
        method validates all points before it yields the first OCS vector.

        Args:
            points: iterable of UCS vertices as :class:`Vec3` compatible
                objects or a 2D NumPy array

        Yields:
            OCS vectors as :class:`Vec3` objects

        Raises:
            TypeError: a point is not a point compatible object, or a NumPy
                array does not contain real numbers
            ValueError: a point has non-finite coordinates, or a NumPy array
                has an invalid shape

        """
        ocs = OCS(self.uz)
        ocs_inverse = ocs.matrix.copy()
        ocs_inverse.transpose()
        combined = self.matrix * ocs_inverse
        if isinstance(points, np.ndarray):
            array = as_vec3_array(points, "points")
            yield from combined.transform_vertices(array)
        else:
            vertices = as_vec3_list(points, "points")
            yield from combined.transform_vertices(vertices)

    def to_ocs_angle_deg(self, angle: float) -> float:
        """Transform `angle` from the current UCS to the parent coordinate
        system and to the OCS defined by :attr:`UCS.uz`.

        Args:
            angle: angle in UCS in degrees

        Returns:
            transformed angle in degrees

        Raises:
            TypeError: `angle` is not a real number
            ValueError: `angle` is non-finite

        """
        angle_deg = as_float(angle, "angle")
        return self.ucs_direction_to_ocs_direction(
            Vec3.from_deg_angle(angle_deg)
        ).angle_deg

    def to_ocs_angle_rad(self, angle: float) -> float:
        """Transform `angle` from the current UCS to the parent coordinate
        system and to the OCS defined by :attr:`UCS.uz`.

        Args:
            angle: angle in UCS in radians

        Returns:
            transformed angle in radians

        Raises:
            TypeError: `angle` is not a real number
            ValueError: `angle` is non-finite

        """
        angle_rad = as_float(angle, "angle")
        return self.ucs_direction_to_ocs_direction(Vec3.from_angle(angle_rad)).angle

    def ucs_direction_to_ocs_direction(self, direction: UVec) -> Vec3:
        """Transform a UCS `direction` vector into an OCS direction vector.

        The target OCS is defined by the z-axis of the UCS in the parent
        coordinate system (most likely the WCS).

        Args:
            direction: UCS direction as :class:`Vec3` compatible object

        Returns:
            OCS direction as :class:`Vec3` object

        Raises:
            TypeError: `direction` is not a point compatible object
            ValueError: `direction` has non-finite coordinates

        """
        direction_vec = as_vec3(direction, "direction")
        ocs = OCS(self.uz)
        return ocs.from_wcs(self.matrix.transform_direction(direction_vec))

    def rotate(self, axis: UVec, angle: float) -> UCS:
        """Return a new rotated UCS with the same origin as this UCS.

        The rotation axis is located at the origin and has WCS coordinates. For
        example, ``(0, 0, 1)`` is the WCS z-axis.

        Args:
            axis: rotation axis as :class:`Vec3` compatible object in WCS
            angle: rotation angle in radians

        Returns:
            New rotated :class:`UCS` object

        Raises:
            TypeError: `axis` is not a point compatible object, or `angle` is
                not a real number
            ValueError: `axis` is a null vector or has non-finite coordinates,
                or `angle` is non-finite

        """
        rotation_axis = as_non_null_vec3(axis, "axis")
        rotation_angle = as_float(angle, "angle")
        t = Matrix44.axis_rotate(rotation_axis, rotation_angle)
        ux, uy, uz = t.transform_vertices([self.ux, self.uy, self.uz])
        return UCS(origin=self.origin, ux=ux, uy=uy, uz=uz)

    def rotate_local_x(self, angle: float) -> UCS:
        """Return a new rotated UCS around the local x-axis.

        Args:
            angle: rotation angle in radians

        Returns:
            New rotated :class:`UCS` object

        Raises:
            TypeError: `angle` is not a real number
            ValueError: `angle` is non-finite, or a local axis is invalid

        """
        rotation_angle = as_float(angle, "angle")
        axis = as_non_null_vec3(self.ux, "x-axis")
        t = Matrix44.axis_rotate(axis, rotation_angle)
        uy, uz = t.transform_vertices([self.uy, self.uz])
        return UCS(origin=self.origin, ux=self.ux, uy=uy, uz=uz)

    def rotate_local_y(self, angle: float) -> UCS:
        """Return a new rotated UCS around the local y-axis.

        Args:
            angle: rotation angle in radians

        Returns:
            New rotated :class:`UCS` object

        Raises:
            TypeError: `angle` is not a real number
            ValueError: `angle` is non-finite, or a local axis is invalid

        """
        rotation_angle = as_float(angle, "angle")
        axis = as_non_null_vec3(self.uy, "y-axis")
        t = Matrix44.axis_rotate(axis, rotation_angle)
        ux, uz = t.transform_vertices([self.ux, self.uz])
        return UCS(origin=self.origin, ux=ux, uy=self.uy, uz=uz)

    def rotate_local_z(self, angle: float) -> UCS:
        """Return a new rotated UCS around the local z-axis.

        Args:
            angle: rotation angle in radians

        Returns:
            New rotated :class:`UCS` object

        Raises:
            TypeError: `angle` is not a real number
            ValueError: `angle` is non-finite, or a local axis is invalid

        """
        rotation_angle = as_float(angle, "angle")
        axis = as_non_null_vec3(self.uz, "z-axis")
        t = Matrix44.axis_rotate(axis, rotation_angle)
        ux, uy = t.transform_vertices([self.ux, self.uy])
        return UCS(origin=self.origin, ux=ux, uy=uy, uz=self.uz)

    def shift(self, delta: UVec) -> UCS:
        """Shift the current UCS by `delta` and return ``self``.

        Args:
            delta: shifting vector as :class:`Vec3` compatible object

        Returns:
            This :class:`UCS` object

        Raises:
            TypeError: `delta` is not a point compatible object
            ValueError: `delta` or the new origin has non-finite coordinates

        """
        delta_vec = as_vec3(delta, "delta")
        self.origin = self.origin + delta_vec
        return self

    def moveto(self, location: UVec) -> UCS:
        """Place the current UCS at the new origin `location` and return
        ``self``.

        Args:
            location: new origin in WCS as :class:`Vec3` compatible object

        Returns:
            This :class:`UCS` object

        Raises:
            TypeError: `location` is not a point compatible object
            ValueError: `location` has non-finite coordinates

        """
        self.origin = location
        return self

    def transform(self, m: Matrix44) -> UCS:
        """Apply a general inplace transformation and return ``self``.

        Args:
            m: 4x4 transformation matrix (:class:`ezdxf.math.Matrix44`)

        Returns:
            This :class:`UCS` object

        Raises:
            TypeError: `m` is not a :class:`Matrix44` object
            ValueError: `m` or the transformed matrix has non-finite entries

        """
        if not isinstance(m, Matrix44):
            raise TypeError("m must be a Matrix44 object")
        if not all(math.isfinite(value) for value in m):
            raise ValueError("matrix must have finite values")
        new_matrix = self.matrix * m
        if not all(math.isfinite(value) for value in new_matrix):
            raise ValueError("transformed matrix has non-finite values")
        self.matrix = new_matrix
        return self

    @property
    def is_cartesian(self) -> bool:
        """Return ``True`` if the coordinate system is Cartesian."""
        return self.matrix.is_cartesian

    @staticmethod
    def _ucs_from_axis_and_point(
        origin: UVec, axis: UVec, point: UVec
    ) -> tuple[Vec3, Vec3, Vec3]:
        origin_vec = as_vec3(origin, "origin")
        axis_vec = as_non_null_vec3(axis, "axis")
        point_vec = as_vec3(point, "point")
        direction = as_vec3(point_vec - origin_vec, "point")
        if direction.magnitude == 0.0:
            raise ValueError("point and origin must not coincide")
        return origin_vec, axis_vec, direction

    @staticmethod
    def from_x_axis_and_point_in_xy(origin: UVec, axis: UVec, point: UVec) -> UCS:
        """Return a new :class:`UCS` from the origin, the x-axis and a point in
        the xy-plane.

        Args:
            origin: UCS origin in WCS as :class:`Vec3` compatible object
            axis: x-axis vector in WCS as :class:`Vec3` compatible object
            point: point in the xy-plane as :class:`Vec3` compatible object

        Returns:
            New :class:`UCS` object

        Raises:
            TypeError: an input is not a point compatible object
            ValueError: an input has non-finite coordinates, `axis` is a null
                vector, `point` coincides with `origin`, or `point` is
                collinear with `axis`

        """
        origin_vec, x_axis, direction = UCS._ucs_from_axis_and_point(
            origin, axis, point
        )
        z_axis = _cross_axis(x_axis, direction)
        return UCS(origin=origin_vec, ux=x_axis, uz=z_axis)

    @staticmethod
    def from_x_axis_and_point_in_xz(origin: UVec, axis: UVec, point: UVec) -> UCS:
        """Return a new :class:`UCS` from the origin, the x-axis and a point in
        the xz-plane.

        Args:
            origin: UCS origin in WCS as :class:`Vec3` compatible object
            axis: x-axis vector in WCS as :class:`Vec3` compatible object
            point: point in the xz-plane as :class:`Vec3` compatible object

        Returns:
            New :class:`UCS` object

        Raises:
            TypeError: an input is not a point compatible object
            ValueError: an input has non-finite coordinates, `axis` is a null
                vector, `point` coincides with `origin`, or `point` is
                collinear with `axis`

        """
        origin_vec, x_axis, direction = UCS._ucs_from_axis_and_point(
            origin, axis, point
        )
        y_axis = _cross_axis(direction, x_axis)
        return UCS(origin=origin_vec, ux=x_axis, uy=y_axis)

    @staticmethod
    def from_y_axis_and_point_in_xy(origin: UVec, axis: UVec, point: UVec) -> UCS:
        """Return a new :class:`UCS` from the origin, the y-axis and a point in
        the xy-plane.

        Args:
            origin: UCS origin in WCS as :class:`Vec3` compatible object
            axis: y-axis vector in WCS as :class:`Vec3` compatible object
            point: point in the xy-plane as :class:`Vec3` compatible object

        Returns:
            New :class:`UCS` object

        Raises:
            TypeError: an input is not a point compatible object
            ValueError: an input has non-finite coordinates, `axis` is a null
                vector, `point` coincides with `origin`, or `point` is
                collinear with `axis`

        """
        origin_vec, y_axis, direction = UCS._ucs_from_axis_and_point(
            origin, axis, point
        )
        z_axis = _cross_axis(direction, y_axis)
        return UCS(origin=origin_vec, uy=y_axis, uz=z_axis)

    @staticmethod
    def from_y_axis_and_point_in_yz(origin: UVec, axis: UVec, point: UVec) -> UCS:
        """Return a new :class:`UCS` from the origin, the y-axis and a point in
        the yz-plane.

        Args:
            origin: UCS origin in WCS as :class:`Vec3` compatible object
            axis: y-axis vector in WCS as :class:`Vec3` compatible object
            point: point in the yz-plane as :class:`Vec3` compatible object

        Returns:
            New :class:`UCS` object

        Raises:
            TypeError: an input is not a point compatible object
            ValueError: an input has non-finite coordinates, `axis` is a null
                vector, `point` coincides with `origin`, or `point` is
                collinear with `axis`

        """
        origin_vec, y_axis, direction = UCS._ucs_from_axis_and_point(
            origin, axis, point
        )
        x_axis = _cross_axis(y_axis, direction)
        return UCS(origin=origin_vec, ux=x_axis, uy=y_axis)

    @staticmethod
    def from_z_axis_and_point_in_xz(origin: UVec, axis: UVec, point: UVec) -> UCS:
        """Return a new :class:`UCS` from the origin, the z-axis and a point in
        the xz-plane.

        Args:
            origin: UCS origin in WCS as :class:`Vec3` compatible object
            axis: z-axis vector in WCS as :class:`Vec3` compatible object
            point: point in the xz-plane as :class:`Vec3` compatible object

        Returns:
            New :class:`UCS` object

        Raises:
            TypeError: an input is not a point compatible object
            ValueError: an input has non-finite coordinates, `axis` is a null
                vector, `point` coincides with `origin`, or `point` is
                collinear with `axis`

        """
        origin_vec, z_axis, direction = UCS._ucs_from_axis_and_point(
            origin, axis, point
        )
        y_axis = _cross_axis(z_axis, direction)
        return UCS(origin=origin_vec, uy=y_axis, uz=z_axis)

    @staticmethod
    def from_z_axis_and_point_in_yz(origin: UVec, axis: UVec, point: UVec) -> UCS:
        """Return a new :class:`UCS` from the origin, the z-axis and a point in
        the yz-plane.

        Args:
            origin: UCS origin in WCS as :class:`Vec3` compatible object
            axis: z-axis vector in WCS as :class:`Vec3` compatible object
            point: point in the yz-plane as :class:`Vec3` compatible object

        Returns:
            New :class:`UCS` object

        Raises:
            TypeError: an input is not a point compatible object
            ValueError: an input has non-finite coordinates, `axis` is a null
                vector, `point` coincides with `origin`, or `point` is
                collinear with `axis`

        """
        origin_vec, z_axis, direction = UCS._ucs_from_axis_and_point(
            origin, axis, point
        )
        x_axis = _cross_axis(direction, z_axis)
        return UCS(origin=origin_vec, ux=x_axis, uz=z_axis)

    def render_axis(
        self,
        layout: BaseLayout,
        length: float = 1,
        colors: Sequence[int] = RGB(1, 3, 5),
    ) -> None:
        """Render the UCS axes as 3D lines in `layout`.

        Args:
            layout: target layout
            length: length of the axis lines
            colors: color for each axis line

        Raises:
            TypeError: `length` is not a real number
            ValueError: `length` is non-finite, or `colors` does not contain
                exactly three colors

        """
        axis_length = as_float(length, "length")
        render_axis(
            layout,
            start=self.origin,
            points=(
                self.to_wcs(X_AXIS * axis_length),
                self.to_wcs(Y_AXIS * axis_length),
                self.to_wcs(Z_AXIS * axis_length),
            ),
            colors=colors,
        )


class PassTroughUCS(UCS):
    """Pass-through UCS for the WCS and OCS with extrusion ``(0, 0, 1)``.

    (internal API)

    This class is an internal fast path without validation or transformation.
    Use it only where the UCS does not change later. The mutating methods raise
    :class:`NotImplementedError`. The non-mutating :meth:`rotate` and
    :meth:`rotate_local_x`, :meth:`rotate_local_y` and :meth:`rotate_local_z`
    methods return a new :class:`UCS` object and leave the pass-through class
    behind.

    """

    def __init__(self):
        """Initialize the pass-through UCS. (internal API)"""
        super().__init__()

    @property
    def origin(self) -> Vec3:
        """Return the origin. (internal API)"""
        return self.matrix.origin

    @origin.setter
    def origin(self, v: UVec) -> None:
        """Raise :class:`NotImplementedError`. (internal API)"""
        raise NotImplementedError("PassTroughUCS cannot be modified")

    def to_wcs(self, point: UVec) -> Vec3:
        """Return `point` unchanged. (internal API)"""
        return cast(Vec3, point)

    def points_to_wcs(self, points: Iterable[UVec]) -> Iterator[Vec3]:
        """Yield `points` unchanged. (internal API)"""
        return cast(Iterator[Vec3], iter(points))

    def to_ocs(self, point: UVec) -> Vec3:
        """Return `point` unchanged. (internal API)"""
        return cast(Vec3, point)

    def points_to_ocs(self, points: Iterable[UVec]) -> Iterator[Vec3]:
        """Yield `points` unchanged. (internal API)"""
        return cast(Iterator[Vec3], iter(points))

    def to_ocs_angle_deg(self, angle: float) -> float:
        """Return `angle` unchanged. (internal API)"""
        return angle

    def to_ocs_angle_rad(self, angle: float) -> float:
        """Return `angle` unchanged. (internal API)"""
        return angle

    def from_wcs(self, point: UVec) -> Vec3:
        """Return `point` unchanged. (internal API)"""
        return cast(Vec3, point)

    def points_from_wcs(self, points: Iterable[UVec]) -> Iterator[Vec3]:
        """Yield `points` unchanged. (internal API)"""
        return cast(Iterator[Vec3], iter(points))

    def direction_to_wcs(self, vector: UVec) -> Vec3:
        """Return `vector` unchanged. (internal API)"""
        return cast(Vec3, vector)

    def direction_from_wcs(self, vector: UVec) -> Vec3:
        """Return `vector` unchanged. (internal API)"""
        return cast(Vec3, vector)

    def ucs_direction_to_ocs_direction(self, direction: UVec) -> Vec3:
        """Return `direction` unchanged. (internal API)"""
        return cast(Vec3, direction)

    def shift(self, delta: UVec) -> UCS:
        """Raise :class:`NotImplementedError`. (internal API)"""
        raise NotImplementedError("PassTroughUCS cannot be modified")

    def moveto(self, location: UVec) -> UCS:
        """Raise :class:`NotImplementedError`. (internal API)"""
        raise NotImplementedError("PassTroughUCS cannot be modified")

    def transform(self, m: Matrix44) -> UCS:
        """Raise :class:`NotImplementedError`. (internal API)"""
        raise NotImplementedError("PassTroughUCS cannot be modified")
