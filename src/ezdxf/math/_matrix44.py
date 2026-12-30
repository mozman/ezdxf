# original code from package: gameobjects
# Home-page: http://code.google.com/p/gameobjects/
# Author: Will McGugan
# Download-URL: http://code.google.com/p/gameobjects/downloads/list
# Copyright (c) 2011-2026 Manfred Moitzi
# License: MIT License
from __future__ import annotations
from typing import Any, Sequence, Iterable, Iterator, TYPE_CHECKING, Optional
import numpy as np
import numpy.typing as npt

from math import sin, cos, tan
from itertools import chain

# The pure Python implementation can't import from ._ctypes or ezdxf.math!
from ._vector import Vec3, X_AXIS, Y_AXIS, Z_AXIS, NULLVEC, Vec2

if TYPE_CHECKING:
    from ezdxf.math import UVec

__all__ = ["Matrix44"]


# removed array.array because array is optimized for space not speed, and space
# optimization is not needed


def _as_float(value: Any) -> float:
    """Converts `value` to a float like the Cython double conversion.

    Rejects strings and buffer objects which Python's ``float()`` function
    parses.
    """
    if type(value) is float:
        return value
    if isinstance(value, float):
        return float.__float__(value)
    value_type = type(value)
    if not (hasattr(value_type, "__float__") or hasattr(value_type, "__index__")):
        raise TypeError(f"must be real number, not {value_type.__name__}")
    return float(value)


def _as_int(value: Any) -> int:
    """Converts `value` to an int like the Cython int conversion."""
    if isinstance(value, (str, bytes, bytearray, memoryview)):
        raise TypeError("an integer is required")
    if type(value) is int:
        return value
    if not hasattr(type(value), "__int__"):
        raise TypeError("an integer is required")
    return int(value)


def _as_int_variable(value: Any) -> int:
    """Converts `value` to an int like the Cython int variable conversion."""
    if isinstance(value, (str, bytes, bytearray, memoryview)):
        raise TypeError("an integer is required")
    value_type = type(value)
    if not (hasattr(value_type, "__int__") or hasattr(value_type, "__index__")):
        raise TypeError("an integer is required")
    return int(value)


def _unpack_index(index: object) -> tuple[int, int]:
    if not isinstance(index, tuple):
        raise TypeError(
            "Argument 'index' has incorrect type "
            f"(expected tuple, got {type(index).__name__})"
        )
    return _as_int(index[0]), _as_int(index[1])


def _matrix_values(values: Iterable) -> npt.NDArray[np.float64]:
    """Returns the 16 matrix values as an array of doubles.

    Values are converted by the Cython double conversion rules. Strings,
    bytes, bytearray, and buffer objects are rejected.

    Raises:
        TypeError: a value is not a real number or `values` is not iterable.
        ValueError: the count of values is not 16.

    """
    result: list[float] = []
    count = 0
    for value in values:
        if count < 16:
            result.append(_as_float(value))
        count += 1
    if count != 16:
        raise ValueError("invalid argument count")
    return np.array(result, dtype=np.float64)


def _det4(m: Sequence[float]) -> float:
    return (
        m[0] * m[5] * m[10] * m[15]
        - m[0] * m[5] * m[11] * m[14]
        + m[0] * m[6] * m[11] * m[13]
        - m[0] * m[6] * m[9] * m[15]
        + m[0] * m[7] * m[9] * m[14]
        - m[0] * m[7] * m[10] * m[13]
        - m[1] * m[6] * m[11] * m[12]
        + m[1] * m[6] * m[8] * m[15]
        - m[1] * m[7] * m[8] * m[14]
        + m[1] * m[7] * m[10] * m[12]
        - m[1] * m[4] * m[10] * m[15]
        + m[1] * m[4] * m[11] * m[14]
        + m[2] * m[7] * m[8] * m[13]
        - m[2] * m[7] * m[9] * m[12]
        + m[2] * m[4] * m[9] * m[15]
        - m[2] * m[4] * m[11] * m[13]
        + m[2] * m[5] * m[11] * m[12]
        - m[2] * m[5] * m[8] * m[15]
        - m[3] * m[4] * m[9] * m[14]
        + m[3] * m[4] * m[10] * m[13]
        - m[3] * m[5] * m[10] * m[12]
        + m[3] * m[5] * m[8] * m[14]
        - m[3] * m[6] * m[8] * m[13]
        + m[3] * m[6] * m[9] * m[12]
    )


def _inv4(m: Sequence[float]) -> list[float]:
    det = _det4(m)
    if det == 0.0:
        raise ZeroDivisionError("float division")
    f = 1.0 / det
    # fmt: off
    return [
        (m[6] * m[11] * m[13] - m[7] * m[10] * m[13] + m[7] * m[9] * m[14]
         - m[5] * m[11] * m[14] - m[6] * m[9] * m[15] + m[5] * m[10] * m[15]) * f,
        (m[3] * m[10] * m[13] - m[2] * m[11] * m[13] - m[3] * m[9] * m[14]
         + m[1] * m[11] * m[14] + m[2] * m[9] * m[15] - m[1] * m[10] * m[15]) * f,
        (m[2] * m[7] * m[13] - m[3] * m[6] * m[13] + m[3] * m[5] * m[14]
         - m[1] * m[7] * m[14] - m[2] * m[5] * m[15] + m[1] * m[6] * m[15]) * f,
        (m[3] * m[6] * m[9] - m[2] * m[7] * m[9] - m[3] * m[5] * m[10]
         + m[1] * m[7] * m[10] + m[2] * m[5] * m[11] - m[1] * m[6] * m[11]) * f,
        (m[7] * m[10] * m[12] - m[6] * m[11] * m[12] - m[7] * m[8] * m[14]
         + m[4] * m[11] * m[14] + m[6] * m[8] * m[15] - m[4] * m[10] * m[15]) * f,
        (m[2] * m[11] * m[12] - m[3] * m[10] * m[12] + m[3] * m[8] * m[14]
         - m[0] * m[11] * m[14] - m[2] * m[8] * m[15] + m[0] * m[10] * m[15]) * f,
        (m[3] * m[6] * m[12] - m[2] * m[7] * m[12] - m[3] * m[4] * m[14]
         + m[0] * m[7] * m[14] + m[2] * m[4] * m[15] - m[0] * m[6] * m[15]) * f,
        (m[2] * m[7] * m[8] - m[3] * m[6] * m[8] + m[3] * m[4] * m[10]
         - m[0] * m[7] * m[10] - m[2] * m[4] * m[11] + m[0] * m[6] * m[11]) * f,
        (m[5] * m[11] * m[12] - m[7] * m[9] * m[12] + m[7] * m[8] * m[13]
         - m[4] * m[11] * m[13] - m[5] * m[8] * m[15] + m[4] * m[9] * m[15]) * f,
        (m[3] * m[9] * m[12] - m[1] * m[11] * m[12] - m[3] * m[8] * m[13]
         + m[0] * m[11] * m[13] + m[1] * m[8] * m[15] - m[0] * m[9] * m[15]) * f,
        (m[1] * m[7] * m[12] - m[3] * m[5] * m[12] + m[3] * m[4] * m[13]
         - m[0] * m[7] * m[13] - m[1] * m[4] * m[15] + m[0] * m[5] * m[15]) * f,
        (m[3] * m[5] * m[8] - m[1] * m[7] * m[8] - m[3] * m[4] * m[9]
         + m[0] * m[7] * m[9] + m[1] * m[4] * m[11] - m[0] * m[5] * m[11]) * f,
        (m[6] * m[9] * m[12] - m[5] * m[10] * m[12] - m[6] * m[8] * m[13]
         + m[4] * m[10] * m[13] + m[5] * m[8] * m[14] - m[4] * m[9] * m[14]) * f,
        (m[1] * m[10] * m[12] - m[2] * m[9] * m[12] + m[2] * m[8] * m[13]
         - m[0] * m[10] * m[13] - m[1] * m[8] * m[14] + m[0] * m[9] * m[14]) * f,
        (m[2] * m[5] * m[12] - m[1] * m[6] * m[12] - m[2] * m[4] * m[13]
         + m[0] * m[6] * m[13] + m[1] * m[4] * m[14] - m[0] * m[5] * m[14]) * f,
        (m[1] * m[6] * m[8] - m[2] * m[5] * m[8] + m[2] * m[4] * m[9]
         - m[0] * m[6] * m[9] - m[1] * m[4] * m[10] + m[0] * m[5] * m[10]) * f,
    ]
    # fmt: on


class Matrix44:
    """An optimized 4x4 `transformation matrix`_.

    The utility functions for constructing transformations and transforming
    vectors and points assumes that vectors are stored as row vectors, meaning
    when multiplied, transformations are applied left to right (e.g. vAB
    transforms v by A then by B).

    Matrix44 initialization:

        - ``Matrix44()`` returns the identity matrix.
        - ``Matrix44(values)`` values is an iterable with the 16 components of
          the matrix.
        - ``Matrix44(row1, row2, row3, row4)`` four rows, each row with four
          values.

    Raises ``TypeError`` for non-numeric values and ``ValueError`` if the count
    of values is not 16.

    .. _transformation matrix: https://en.wikipedia.org/wiki/Transformation_matrix

    """

    __slots__ = ("_matrix",)
    _matrix: npt.NDArray[np.float64]

    # fmt: off
    _identity = np.array([
        1.0, 0.0, 0.0, 0.0,
        0.0, 1.0, 0.0, 0.0,
        0.0, 0.0, 1.0, 0.0,
        0.0, 0.0, 0.0, 1.0
        ], dtype=np.float64
    )
    # fmt: on

    def __init__(self, *args):
        """
        Matrix44() is the identity matrix.

        Matrix44(values) values is an iterable with the 16 components of the matrix.

        Matrix44(row1, row2, row3, row4) four rows, each row with four values.

        """
        nargs = len(args)
        if nargs == 0:
            self._matrix = Matrix44._identity.copy()
        elif nargs == 1:
            self._matrix = _matrix_values(args[0])
        elif nargs == 4:
            self._matrix = _matrix_values(chain(*args))
        else:
            raise ValueError(
                "invalid argument count: 4 row vectors or iterable of 16 numbers"
            )

    def __reduce__(self):
        return Matrix44, (tuple(self),)

    def __repr__(self) -> str:
        """Returns the representation string of the matrix in row-major order:
        ``Matrix44((row0), (row1), (row2), (row3))``.
        """

        def format_row(row):
            return "(%s)" % ", ".join(str(value) for value in row)

        return "Matrix44(%s)" % ", ".join(format_row(row) for row in self.rows())

    def get_2d_transformation(self) -> tuple[float, ...]:
        """Returns a 2D transformation as a row-major matrix in a linear
        array (tuple).

        A more correct transformation could be implemented like so:
        https://stackoverflow.com/questions/10629737/convert-3d-4x4-rotation-matrix-into-2d
        """
        m = self._matrix
        return (
            float(m[0]),
            float(m[1]),
            0.0,
            float(m[4]),
            float(m[5]),
            0.0,
            float(m[12]),
            float(m[13]),
            1.0,
        )

    @staticmethod
    def from_2d_transformation(components: Sequence[float]) -> Matrix44:
        """Returns a :class:`Matrix44` object for an affine 2D (3x3)
        transformation matrix.

        Six real numbers define the matrix: m11, m12, m21, m22, m31, m32.

        Args:
            components: sequence of 6 real numbers.

        Raises:
            ValueError: the count of `components` is not 6.
            TypeError: a component is not a real number.

        """
        if len(components) != 6:
            raise ValueError(
                "First 2 columns of a 3x3 matrix required: m11, m12, m21, m22, m31, m32"
            )

        m44 = Matrix44()
        m = m44._matrix
        m[0] = _as_float(components[0])
        m[1] = _as_float(components[1])
        m[4] = _as_float(components[2])
        m[5] = _as_float(components[3])
        m[12] = _as_float(components[4])
        m[13] = _as_float(components[5])
        return m44

    def get_row(self, row: int) -> tuple[float, ...]:
        """Returns a row as a tuple of four float values.

        Args:
            row: row index in the range [0 .. 3].

        Raises:
            IndexError: `row` is out of range.

        """
        row = _as_int(row)
        if 0 <= row < 4:
            index = row * 4
            return tuple(self._matrix[index : index + 4].tolist())
        else:
            raise IndexError(f"invalid row index: {row}")

    def set_row(self, row: int, values: Sequence[float]) -> None:
        """Sets the values in a row.

        A sequence with less than four values changes only the leading
        entries. Values after the fourth entry are ignored.

        Args:
            row: row index in the range [0 .. 3].
            values: sequence of up to four real numbers.

        Raises:
            IndexError: `row` is out of range.
            TypeError: a value is not a real number or `values` has no length.

        """
        row = _as_int(row)
        count = len(values)
        if 0 <= row < 4:
            count = min(count, 4)
            start = row * 4
            m = self._matrix
            for i in range(count):
                m[start + i] = _as_float(values[i])
        else:
            raise IndexError(f"invalid row index: {row}")

    def get_col(self, col: int) -> tuple[float, ...]:
        """Returns a column as a tuple of four floats.

        Args:
            col: column index in the range [0 .. 3].

        Raises:
            IndexError: `col` is out of range.

        """
        col = _as_int(col)
        if 0 <= col < 4:
            m = self._matrix
            return (
                float(m[col]),
                float(m[col + 4]),
                float(m[col + 8]),
                float(m[col + 12]),
            )
        else:
            raise IndexError(f"invalid col index: {col}")

    def set_col(self, col: int, values: Sequence[float]):
        """Sets the values in a column.

        A sequence with less than four values changes only the leading
        entries. Values after the fourth entry are ignored.

        Args:
            col: column index in the range [0 .. 3].
            values: sequence of up to four real numbers.

        Raises:
            IndexError: `col` is out of range.
            TypeError: a value is not a real number or `values` has no length.

        """
        col = _as_int(col)
        count = len(values)
        if 0 <= col < 4:
            count = min(count, 4)
            m = self._matrix
            for i in range(count):
                m[col + i * 4] = _as_float(values[i])
        else:
            raise IndexError(f"invalid col index: {col}")

    def copy(self) -> Matrix44:
        """Returns a copy of the matrix as a :class:`Matrix44` object."""
        clone = Matrix44()
        clone._matrix = self._matrix.copy()
        return clone

    __copy__ = copy

    @property
    def origin(self) -> Vec3:
        m = self._matrix
        return Vec3(m[12], m[13], m[14])

    @origin.setter
    def origin(self, v: UVec) -> None:
        m = self._matrix
        m[12], m[13], m[14] = Vec3(v)

    @property
    def ux(self) -> Vec3:
        return Vec3(self._matrix[0:3])

    @property
    def uy(self) -> Vec3:
        return Vec3(self._matrix[4:7])

    @property
    def uz(self) -> Vec3:
        return Vec3(self._matrix[8:11])

    @property
    def is_finite(self) -> bool:
        """Returns ``True`` if all matrix entries are finite."""
        return bool(np.isfinite(self._matrix).all())

    @property
    def is_cartesian(self) -> bool:
        """Returns ``True`` if the target coordinate system is a right-handed
        orthogonal coordinate system.

        All three axes must be pairwise orthogonal.
        """
        if not self.is_orthogonal:
            return False
        return self.uy.cross(self.uz).dot(self.ux) > 0.0

    @property
    def is_orthogonal(self) -> bool:
        """Returns ``True`` if target coordinate system has orthogonal axis.

        Does not check for left- or right handed orientation, any orientation
        of the axis valid.

        """
        try:
            ux = self.ux.normalize()
            uy = self.uy.normalize()
            uz = self.uz.normalize()
        except ZeroDivisionError:
            # Match the Cython error message for zero-length axes.
            raise ZeroDivisionError("float division") from None
        return (
            abs(ux.dot(uy)) < 1e-9 and abs(ux.dot(uz)) < 1e-9 and abs(uy.dot(uz)) < 1e-9
        )

    @staticmethod
    def scale(
        sx: float, sy: Optional[float] = None, sz: Optional[float] = None
    ) -> Matrix44:
        """Returns a scaling transformation matrix. If `sy` is ``None``,
        `sy` = `sx`, and if `sz` is ``None`` `sz` = `sx`.

        """
        sx = _as_float(sx)
        sy = sx if sy is None else _as_float(sy)
        sz = sx if sz is None else _as_float(sz)
        # fmt: off
        m = Matrix44([
            sx, 0., 0., 0.,
            0., sy, 0., 0.,
            0., 0., sz, 0.,
            0., 0., 0., 1.
        ])
        # fmt: on
        return m

    @staticmethod
    def translate(dx: float, dy: float, dz: float) -> Matrix44:
        """Returns a translation matrix for translation vector (dx, dy, dz)."""
        dx = _as_float(dx)
        dy = _as_float(dy)
        dz = _as_float(dz)
        # fmt: off
        return Matrix44([
            1., 0., 0., 0.,
            0., 1., 0., 0.,
            0., 0., 1., 0.,
            dx, dy, dz, 1.
        ])
        # fmt: on

    @staticmethod
    def x_rotate(angle: float) -> Matrix44:
        """Returns a rotation matrix about the x-axis.

        Args:
            angle: rotation angle in radians

        """
        angle = _as_float(angle)
        cos_a = cos(angle)
        sin_a = sin(angle)
        # fmt: off
        return Matrix44([
            1., 0., 0., 0.,
            0., cos_a, sin_a, 0.,
            0., -sin_a, cos_a, 0.,
            0., 0., 0., 1.
        ])
        # fmt: on

    @staticmethod
    def y_rotate(angle: float) -> Matrix44:
        """Returns a rotation matrix about the y-axis.

        Args:
            angle: rotation angle in radians

        """
        angle = _as_float(angle)
        cos_a = cos(angle)
        sin_a = sin(angle)
        # fmt: off
        return Matrix44([
            cos_a, 0., -sin_a, 0.,
            0., 1., 0., 0.,
            sin_a, 0., cos_a, 0.,
            0., 0., 0., 1.
        ])
        # fmt: on

    @staticmethod
    def z_rotate(angle: float) -> Matrix44:
        """Returns a rotation matrix about the z-axis.

        Args:
            angle: rotation angle in radians

        """
        angle = _as_float(angle)
        cos_a = cos(angle)
        sin_a = sin(angle)
        # fmt: off
        return Matrix44([
            cos_a, sin_a, 0., 0.,
            -sin_a, cos_a, 0., 0.,
            0., 0., 1., 0.,
            0., 0., 0., 1.
        ])
        # fmt: on

    @staticmethod
    def axis_rotate(axis: UVec, angle: float) -> Matrix44:
        """Returns a rotation matrix about an arbitrary `axis`.

        Args:
            axis: rotation axis as ``(x, y, z)`` tuple or :class:`Vec3` object
            angle: rotation angle in radians

        """
        angle = _as_float(angle)
        c = cos(angle)
        s = sin(angle)
        omc = 1.0 - c
        x, y, z = Vec3(axis).normalize()
        # fmt: off
        return Matrix44([
            x * x * omc + c, y * x * omc + z * s, x * z * omc - y * s, 0.,
            x * y * omc - z * s, y * y * omc + c, y * z * omc + x * s, 0.,
            x * z * omc + y * s, y * z * omc - x * s, z * z * omc + c, 0.,
            0., 0., 0., 1.
        ])
        # fmt: on

    @staticmethod
    def xyz_rotate(angle_x: float, angle_y: float, angle_z: float) -> Matrix44:
        """Returns a rotation matrix for rotation about each axis.

        Args:
            angle_x: rotation angle about x-axis in radians
            angle_y: rotation angle about y-axis in radians
            angle_z: rotation angle about z-axis in radians

        """
        angle_x = _as_float(angle_x)
        angle_y = _as_float(angle_y)
        angle_z = _as_float(angle_z)
        cx = cos(angle_x)
        sx = sin(angle_x)
        cy = cos(angle_y)
        sy = sin(angle_y)
        cz = cos(angle_z)
        sz = sin(angle_z)

        sxsy = sx * sy
        cxsy = cx * sy
        # fmt: off
        return Matrix44([
            cy * cz, sxsy * cz + cx * sz, -cxsy * cz + sx * sz, 0.,
            -cy * sz, -sxsy * sz + cx * cz, cxsy * sz + sx * cz, 0.,
            sy, -sx * cy, cx * cy, 0.,
            0., 0., 0., 1.
        ])
        # fmt: on

    @staticmethod
    def shear_xy(angle_x: float = 0, angle_y: float = 0) -> Matrix44:
        """Returns a shear mapping matrix (visually similar to slanting) in
        the xy-plane.

        Args:
            angle_x: slanting angle in x direction in radians
            angle_y: slanting angle in y direction in radians

        """
        angle_x = _as_float(angle_x)
        angle_y = _as_float(angle_y)
        tx = tan(angle_x)
        ty = tan(angle_y)
        # fmt: off
        return Matrix44([
            1., ty, 0., 0.,
            tx, 1., 0., 0.,
            0., 0., 1., 0.,
            0., 0., 0., 1.
        ])
        # fmt: on

    @staticmethod
    def perspective_projection(
        left: float,
        right: float,
        top: float,
        bottom: float,
        near: float,
        far: float,
    ) -> Matrix44:
        """Returns a matrix for a 2D projection.

        Args:
            left: Coordinate of left of screen
            right: Coordinate of right of screen
            top: Coordinate of the top of the screen
            bottom: Coordinate of the bottom of the screen
            near: Coordinate of the near clipping plane
            far: Coordinate of the far clipping plane

        """
        left = _as_float(left)
        right = _as_float(right)
        top = _as_float(top)
        bottom = _as_float(bottom)
        near = _as_float(near)
        far = _as_float(far)
        # fmt: off
        return Matrix44([
            (2. * near) / (right - left), 0., 0., 0.,
            0., (2. * near) / (top - bottom), 0., 0.,
            (right + left) / (right - left), (top + bottom) / (top - bottom),
            -((far + near) / (far - near)), -1.,
            0., 0., -((2. * far * near) / (far - near)), 0.
        ])
        # fmt: on

    @staticmethod
    def perspective_projection_fov(
        fov: float, aspect: float, near: float, far: float
    ) -> Matrix44:
        """Returns a matrix for a 2D projection.

        Args:
            fov: The field of view (in radians)
            aspect: The aspect ratio of the screen (width / height)
            near: Coordinate of the near clipping plane
            far: Coordinate of the far clipping plane

        """
        fov = _as_float(fov)
        aspect = _as_float(aspect)
        near = _as_float(near)
        far = _as_float(far)
        vrange = near * tan(fov / 2.0)
        left = -vrange * aspect
        right = vrange * aspect
        bottom = -vrange
        top = vrange
        return Matrix44.perspective_projection(left, right, top, bottom, near, far)

    @staticmethod
    def chain(*matrices: Matrix44) -> Matrix44:
        """Compose a transformation matrix from one or more `matrices`."""
        transformation = Matrix44()
        for matrix in matrices:
            transformation *= matrix
        return transformation

    @staticmethod
    def ucs(
        ux: Vec3 = X_AXIS,
        uy: Vec3 = Y_AXIS,
        uz: Vec3 = Z_AXIS,
        origin: Vec3 = NULLVEC,
    ) -> Matrix44:
        """Returns a matrix for coordinate transformation from UCS to WCS.
        The reverse transformation from WCS to UCS is provided by
        :meth:`ucs_vertex_from_wcs` and :meth:`ucs_direction_from_wcs`.

        Args:
            ux: x-axis for UCS as unit vector
            uy: y-axis for UCS as unit vector
            uz: z-axis for UCS as unit vector
            origin: UCS origin as location vector

        """
        ux = Vec3(ux)
        uy = Vec3(uy)
        uz = Vec3(uz)
        origin = Vec3(origin)
        # fmt: off
        return Matrix44((
            ux.x, ux.y, ux.z, 0,
            uy.x, uy.y, uy.z, 0,
            uz.x, uz.y, uz.z, 0,
            origin.x, origin.y, origin.z, 1,
        ))
        # fmt: on

    def __setitem__(self, index: tuple[int, int], value: float):
        """Sets the (row, column) element.

        Args:
            index: tuple of row and column index values.
            value: real number value to set.

        Raises:
            TypeError: `index` is not a tuple or `value` is not a real number.
            IndexError: the index is out of range.

        """
        row, col = _unpack_index(index)
        value = _as_float(value)
        if 0 <= row < 4 and 0 <= col < 4:
            self._matrix[row * 4 + col] = value
        else:
            raise IndexError(f"index out of range: {index}")

    def __getitem__(self, index: tuple[int, int]) -> float:
        """Returns the (row, column) element.

        Args:
            index: tuple of row and column index values.

        Raises:
            TypeError: `index` is not a tuple.
            IndexError: the index is out of range.

        """
        row, col = _unpack_index(index)
        if 0 <= row < 4 and 0 <= col < 4:
            return float(self._matrix[row * 4 + col])
        else:
            raise IndexError(f"index out of range: {index}")

    def __iter__(self) -> Iterator[float]:
        """Iterates over all matrix values."""
        for i in range(16):
            yield float(self._matrix[i])

    def __mul__(self, other: Matrix44) -> Matrix44:
        """Returns a new matrix as result of the matrix multiplication with
        another matrix.
        """
        result = self.copy()
        return result.__imul__(other)

    # __matmul__ = __mul__ does not work!

    def __matmul__(self, other: Matrix44) -> Matrix44:
        """Returns a new matrix as result of the matrix multiplication with
        another matrix.
        """
        result = self.copy()
        return result.__imul__(other)

    def __imul__(self, other: Matrix44) -> Matrix44:
        """Inplace multiplication with another matrix."""
        if not isinstance(other, Matrix44):
            raise TypeError(
                "Argument 'other' has incorrect type "
                f"(expected Matrix44, got {type(other).__name__})"
            )
        m1 = self._matrix.reshape(4, 4)
        m2 = other._matrix.reshape(4, 4)
        result = np.matmul(m1, m2)
        self._matrix = np.ravel(result)
        return self

    def rows(self) -> Iterator[tuple[float, ...]]:
        """Iterate over rows as 4-tuples."""
        return (self.get_row(index) for index in (0, 1, 2, 3))

    def columns(self) -> Iterator[tuple[float, ...]]:
        """Iterate over columns as 4-tuples."""
        return (self.get_col(index) for index in (0, 1, 2, 3))

    def transform(self, vector: UVec) -> Vec3:
        """Returns a transformed vertex."""
        m = self._matrix
        x, y, z = Vec3(vector)
        # fmt: off
        return Vec3(
            x * m[0] + y * m[4] + z * m[8] + m[12],
            x * m[1] + y * m[5] + z * m[9] + m[13],
            x * m[2] + y * m[6] + z * m[10] + m[14]
        )
        # fmt: on

    def transform_direction(self, vector: UVec, normalize=False) -> Vec3:
        """Returns a transformed direction vector without translation."""
        m = self._matrix
        x, y, z = Vec3(vector)
        # fmt: off
        v = Vec3(
            x * m[0] + y * m[4] + z * m[8],
            x * m[1] + y * m[5] + z * m[9],
            x * m[2] + y * m[6] + z * m[10]
        )
        # fmt: on
        return v.normalize() if normalize else v

    ocs_to_wcs = transform_direction

    def transform_vertices(self, vectors: Iterable[UVec]) -> Iterator[Vec3]:
        """Returns an iterable of transformed vertices.

        The generator reads the current matrix values for each vector.
        """
        for vector in vectors:
            m = self._matrix
            x, y, z = Vec3(vector)
            # fmt: off
            yield Vec3(
                x * m[0] + y * m[4] + z * m[8] + m[12],
                x * m[1] + y * m[5] + z * m[9] + m[13],
                x * m[2] + y * m[6] + z * m[10] + m[14]
            )
            # fmt: on

    def fast_2d_transform(self, points: Iterable[UVec]) -> Iterator[Vec2]:
        """Fast transformation of 2D points. For 3D input points the z-axis will be
        ignored.  This only works reliable if only 2D transformations have been applied
        to the 4x4 matrix!

        Profiling results - speed gains over :meth:`transform_vertices`:

            - pure Python code: ~1.6x
            - Python with C-extensions: less than 1.1x
            - PyPy 3.8: ~4.3x

        But speed isn't everything, returning the processed input points as :class:`Vec2`
        instances is another advantage.

        .. versionadded:: 1.1

        """
        m = self._matrix
        m0 = m[0]
        m1 = m[1]
        m4 = m[4]
        m5 = m[5]
        m12 = m[12]
        m13 = m[13]
        for pnt in points:
            v = Vec2(pnt)
            x = v.x
            y = v.y
            yield Vec2(x * m0 + y * m4 + m12, x * m1 + y * m5 + m13)

    def transform_array_inplace(self, array: np.ndarray, ndim: int) -> None:
        """Transforms a NumPy array in place.

        The `ndim` argument defines the count of dimensions to transform. This
        allows 2D and 3D transformations of arrays with additional columns.
        For example, a polyline array can store points as (x, y, start_width,
        end_width, bulge) values.

        The `array` argument must be a writable, C-contiguous NumPy array of
        dtype ``float64`` with two dimensions and at least `ndim` columns.

        Args:
            array: NumPy array to transform.
            ndim: count of dimensions to transform, 2 or 3.

        Raises:
            ValueError: `array` has an invalid dtype, layout, or dimensions,
                or `ndim` is not 2 or 3.
            AssertionError: `array` has too few columns.
            TypeError: `ndim` cannot be converted to an integer.

        .. versionadded:: 1.1

        """
        # This implementation exist only for compatibility to the Cython implementation!
        # This version is 3.4x faster than the Cython version of Matrix44.fast_2d_transform()
        # for larger point arrays but 10.5x slower than the Cython version of this method.
        _ndim = _as_int_variable(ndim)
        if _ndim == 2:
            assert array.shape[1] > 1
        elif _ndim == 3:
            assert array.shape[1] > 2
        else:
            raise ValueError("ndim has to be 2 or 3")

        if array.ndim != 2:
            raise ValueError(
                "Buffer has wrong number of dimensions "
                f"(expected 2, got {array.ndim})"
            )
        if not array.flags.c_contiguous:
            raise ValueError("ndarray is not C-contiguous")
        if not array.flags.writeable:
            raise ValueError("buffer source array is read-only")
        if array.dtype != np.float64:
            raise ValueError(
                "Buffer dtype mismatch, "
                f"expected 'double' but got '{array.dtype.name}'"
            )

        # Extreme coordinate ranges are unsupported. Suppress the expected
        # floating-point limit warnings in this pure-Python fallback only.
        with np.errstate(over="ignore", under="ignore"):
            if _ndim == 2:
                m0, m1, _, m4, m5, _, m12, m13, _ = self.get_2d_transformation()
                x = array[:, 0].copy()
                y = array[:, 1].copy()
                array[:, 0] = x * m0 + y * m4 + m12
                array[:, 1] = x * m1 + y * m5 + m13
            else:
                m = self._matrix
                x = array[:, 0].copy()
                y = array[:, 1].copy()
                z = array[:, 2].copy()
                array[:, 0] = x * m[0] + y * m[4] + z * m[8] + m[12]
                array[:, 1] = x * m[1] + y * m[5] + z * m[9] + m[13]
                array[:, 2] = x * m[2] + y * m[6] + z * m[10] + m[14]

    def transform_directions(
        self, vectors: Iterable[UVec], normalize=False
    ) -> Iterator[Vec3]:
        """Returns an iterable of transformed direction vectors without
        translation.

        The generator reads the current matrix values for each vector.
        """
        for vector in vectors:
            m = self._matrix
            x, y, z = Vec3(vector)
            # fmt: off
            v = Vec3(
                x * m[0] + y * m[4] + z * m[8],
                x * m[1] + y * m[5] + z * m[9],
                x * m[2] + y * m[6] + z * m[10]
            )
            # fmt: on
            yield v.normalize() if normalize else v

    def ucs_vertex_from_wcs(self, wcs: Vec3) -> Vec3:
        """Returns an UCS vector from WCS vertex.

        Works only if matrix is used as cartesian UCS without scaling.

        (internal API)

        """
        return self.ucs_direction_from_wcs(wcs - self.origin)

    def ucs_direction_from_wcs(self, wcs: Vec3) -> Vec3:
        """Returns UCS direction vector from WCS direction.

        Works only if matrix is used as cartesian UCS without scaling.

        (internal API)

        """
        m0, m1, m2, m3, m4, m5, m6, m7, m8, m9, m10, *_ = self._matrix
        x, y, z = wcs
        # fmt: off
        return Vec3(
            x * m0 + y * m1 + z * m2,
            x * m4 + y * m5 + z * m6,
            x * m8 + y * m9 + z * m10,
        )
        # fmt: on

    ocs_from_wcs = ucs_direction_from_wcs

    def transpose(self) -> None:
        """Swaps the rows for columns inplace."""
        m = self._matrix.reshape(4, 4)
        self._matrix = np.ravel(m.T)

    def determinant(self) -> float:
        """Returns the determinant of the matrix."""
        return _det4(self._matrix.tolist())

    def inverse(self) -> None:
        """Calculates the inverse of the matrix in place.

        Only an exactly zero determinant is rejected. A rounded near-zero
        determinant can produce very large matrix entries.

        Raises:
            ZeroDivisionError: the matrix has no inverse.

        """
        self._matrix = np.array(_inv4(self._matrix.tolist()), dtype=np.float64)
