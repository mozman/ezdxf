# Copyright (c) 2018-2026, Manfred Moitzi
# License: MIT License
from __future__ import annotations
from collections.abc import Sequence
from typing import (
    TYPE_CHECKING,
    Iterable,
    Iterator,
    Optional,
    Protocol,
    Tuple,
    TypeGuard,
)
import math
import operator
import random

if TYPE_CHECKING:
    from ezdxf.math import UVec

ABS_TOL = 1e-12
REL_TOL = 1e-9

__all__ = ["Vec3", "Vec2"]


def _as_float(value) -> float:
    """Convert `value` to float and reject strings and bytes."""
    if isinstance(value, (str, bytes, bytearray)):
        raise TypeError(f"must be real number, not {type(value).__name__}")
    return float(value)


def _hypot2(x: float, y: float) -> float:
    """Returns the Euclidean distance of (x, y) without intermediate
    overflow or underflow.
    """
    if math.isnan(x) or math.isnan(y):
        return x + y
    ax = math.fabs(x)
    ay = math.fabs(y)
    m = ax if ax > ay else ay
    if m == 0.0:
        return 0.0
    if math.isinf(m):
        return m
    x /= m
    y /= m
    return m * math.sqrt(x * x + y * y)


def _hypot3(x: float, y: float, z: float) -> float:
    """Returns the Euclidean distance of (x, y, z) without intermediate
    overflow or underflow.
    """
    if math.isnan(x) or math.isnan(y) or math.isnan(z):
        return x + y + z
    ax = math.fabs(x)
    ay = math.fabs(y)
    az = math.fabs(z)
    m = ax if ax > ay else ay
    if az > m:
        m = az
    if m == 0.0:
        return 0.0
    if math.isinf(m):
        return m
    x /= m
    y /= m
    z /= m
    return m * math.sqrt(x * x + y * y + z * z)


def _clamp_unit(value: float) -> float:
    """Clamp `value` to the range [-1.0, 1.0] without changing NaN."""
    if value < -1.0:
        return -1.0
    if value > 1.0:
        return 1.0
    return value


_ACC_VEC2: Optional[type] = None
_ACC_VEC3: Optional[type] = None
_ACC_VECTOR_CHECKED = False


class _AccVec2(Protocol):
    x: float
    y: float


class _AccVec3(_AccVec2, Protocol):
    z: float


def _get_acc_vector_classes() -> tuple[Optional[type], Optional[type]]:
    """Returns the accelerated Vec2 and Vec3 classes.

    Returns ``(None, None)`` if the accelerated implementation is not available.
    The import is lazy to avoid an import cycle between
    :mod:`ezdxf.math._vector` and :mod:`ezdxf.acc.vector`. A failed import is
    not cached and is retried by the next call.
    """
    global _ACC_VEC2, _ACC_VEC3, _ACC_VECTOR_CHECKED
    if not _ACC_VECTOR_CHECKED:
        try:
            from ezdxf.acc.vector import Vec2 as AccVec2, Vec3 as AccVec3
        except ImportError:
            return None, None
        # Assign the caches before setting the checked flag: concurrent threads
        # must never observe a checked flag with uninitialized caches.
        _ACC_VEC2 = AccVec2
        _ACC_VEC3 = AccVec3
        _ACC_VECTOR_CHECKED = True
    return _ACC_VEC2, _ACC_VEC3


def _is_acc_vec2(other: object) -> TypeGuard[_AccVec2]:
    """Returns ``True`` if `other` is an accelerated :class:`Vec2` object."""
    acc_vec2, _ = _get_acc_vector_classes()
    return acc_vec2 is not None and isinstance(other, acc_vec2)


def _is_acc_vec3(other: object) -> TypeGuard[_AccVec3]:
    """Returns ``True`` if `other` is an accelerated :class:`Vec3` object."""
    _, acc_vec3 = _get_acc_vector_classes()
    return acc_vec3 is not None and isinstance(other, acc_vec3)


def _is_real_sequence(other: object) -> bool:
    """Returns ``True`` for real sequences except strings and byte strings."""
    if isinstance(other, (str, bytes, bytearray)):
        return False
    return isinstance(other, (tuple, list, Sequence))


class Vec3:
    """Immutable 3D vector class.

    This class is optimized for universality, not for speed. An instance is
    immutable: the x-, y- and z-axis cannot change after initialization::

        v1 = Vec3(1, 2, 3)
        v2 = v1
        v2.z = 7  # raises AttributeError
        v2 = Vec3(v2.x, v2.y, 7)  # creates a new Vec3() object
        assert v1.z == 3  # v1 remains unchanged

    Construction rules:

        - ``Vec3()`` returns ``Vec3(0, 0, 0)``.
        - ``Vec3((x, y))`` returns ``Vec3(x, y, 0)``.
        - ``Vec3((x, y, z))`` returns ``Vec3(x, y, z)``.
        - ``Vec3(x, y)`` returns ``Vec3(x, y, 0)``.
        - ``Vec3(x, y, z)`` returns ``Vec3(x, y, z)``.
        - ``Vec3(other)`` copies a :class:`Vec2` or :class:`Vec3` object.
        - A sequence of length 2 or 3 is accepted as a single argument.
        - Keyword arguments raise ``TypeError``.
        - Sequences with length less than 2 or greater than 3 raise
          ``TypeError``.
        - Scalar components must be real numbers. Strings, bytes and objects
          without numeric conversion raise ``TypeError``.

    Addition, subtraction, scalar multiplication and scalar division are
    supported left and right-handed::

        v = Vec3(1, 2, 3)
        v + Vec3(1, 2, 3) == Vec3(2, 4, 6)
        Vec3(1, 2, 3) + v == Vec3(2, 4, 6)
        v - Vec3(1, 2, 3) == Vec3(0, 0, 0)
        v * 3 == Vec3(3, 6, 9)
        3 * v == Vec3(3, 6, 9)
        Vec3(3, 6, 9) / 3 == Vec3(1, 2, 3)
        -Vec3(1, 2, 3) == Vec3(-1, -2, -3)

    Equality compares components exactly. A :class:`Vec3` compares equal to
    another :class:`Vec3` object, a :class:`Vec2` object with a zero z-axis,
    or a compatible sequence of length 2 or 3. Unsupported objects are not
    equal. Ordering compares vectors of the same type only. Use
    :meth:`isclose` for tolerance-based comparisons::

        (Vec3(1, 2, 3) == Vec3(1, 2, 3)) is True
        (Vec3(1, 2, 3) == (1, 2, 3)) is True
        Vec3(1, 2, 3) < Vec3(2, 2, 2)
        bool(Vec3(1, 2, 3)) is True
        bool(Vec3(0, 0, 0)) is False

    Operations on subclasses return base :class:`Vec3` objects.

    """

    __slots__ = ("_x", "_y", "_z")

    def __init__(self, *args):
        self._x, self._y, self._z = Vec3.decompose(*args)

    @property
    def x(self) -> float:
        """x-axis value."""
        return self._x

    @property
    def y(self) -> float:
        """y-axis value."""
        return self._y

    @property
    def z(self) -> float:
        """z-axis value."""
        return self._z

    @property
    def xy(self) -> Vec3:
        """Vec3 as ``(x, y, 0)``, projected on the xy-plane."""
        return Vec3(self._x, self._y)

    @property
    def xyz(self) -> tuple[float, float, float]:
        """Vec3 as ``(x, y, z)`` tuple."""
        return self._x, self._y, self._z

    @property
    def vec2(self) -> Vec2:
        """Real 2D vector as :class:`Vec2` object."""
        return Vec2((self._x, self._y))

    def replace(
        self,
        x: Optional[float] = None,
        y: Optional[float] = None,
        z: Optional[float] = None,
    ) -> Vec3:
        """Returns a copy of vector with replaced x-, y- and/or z-axis.

        Args:
            x: new x-axis value or ``None`` to keep the current value
            y: new y-axis value or ``None`` to keep the current value
            z: new z-axis value or ``None`` to keep the current value

        """
        new_x = self._x if x is None else _as_float(x)
        new_y = self._y if y is None else _as_float(y)
        new_z = self._z if z is None else _as_float(z)
        return Vec3(new_x, new_y, new_z)

    def round(self, ndigits=None) -> Vec3:
        """Returns a new vector where all components are rounded to `ndigits`.

        Uses standard Python :func:`round` function for rounding.
        """
        return Vec3(
            round(self._x, ndigits),
            round(self._y, ndigits),
            round(self._z, ndigits),
        )

    @staticmethod
    def list(items: Iterable[UVec]) -> list[Vec3]:
        """Returns a list of :class:`Vec3` objects."""
        return list(Vec3.generate(items))

    @staticmethod
    def tuple(items: Iterable[UVec]) -> Sequence[Vec3]:
        """Returns a tuple of :class:`Vec3` objects."""
        return tuple(Vec3.generate(items))

    @staticmethod
    def generate(items: Iterable[UVec]) -> Iterator[Vec3]:
        """Returns an iterator of :class:`Vec3` objects."""
        return (Vec3(item) for item in items)

    @staticmethod
    def from_angle(angle: float, length: float = 1.0) -> Vec3:
        """Returns a :class:`Vec3` object from `angle` in radians in the
        xy-plane, z-axis = ``0``.

        Args:
            angle: angle in radians
            length: vector length

        """
        angle = _as_float(angle)
        length = _as_float(length)
        return Vec3(math.cos(angle) * length, math.sin(angle) * length, 0.0)

    @staticmethod
    def from_deg_angle(angle: float, length: float = 1.0) -> Vec3:
        """Returns a :class:`Vec3` object from `angle` in degrees in the
        xy-plane, z-axis = ``0``.

        Args:
            angle: angle in degrees
            length: vector length

        """
        angle = _as_float(angle)
        length = _as_float(length)
        return Vec3.from_angle(math.radians(angle), length)

    @staticmethod
    def decompose(*args) -> Tuple[float, float, float]:
        """Converts input into a (x, y, z) tuple.

        Valid arguments are:

            - no args: ``decompose()`` returns ``(0, 0, 0)``
            - 1 arg: ``decompose(arg)``, `arg` is a :class:`Vec2`,
              :class:`Vec3` or a sequence of length 2 or 3
            - 2 args: ``decompose(x, y)`` returns ``(x, y, 0)``
            - 3 args: ``decompose(x, y, z)`` returns ``(x, y, z)``

        Returns:
            (x, y, z) tuple

        (internal API)

        """
        length = len(args)
        if length == 0:
            return 0.0, 0.0, 0.0
        if length == 1:
            data = args[0]
            if isinstance(data, Vec3):
                return data._x, data._y, data._z
            if isinstance(data, Vec2):
                return data._x, data._y, 0.0
            if isinstance(data, (str, bytes, bytearray)):
                raise TypeError(f"must be real number, not {type(data).__name__}")
            length = len(data)
            if length == 2:
                x, y = data[0], data[1]
                z = 0.0
            elif length == 3:
                x, y, z = data[0], data[1], data[2]
            else:
                raise TypeError("invalid argument count")
            return _as_float(x), _as_float(y), _as_float(z)
        if length == 2:
            return _as_float(args[0]), _as_float(args[1]), 0.0
        if length == 3:
            return _as_float(args[0]), _as_float(args[1]), _as_float(args[2])
        raise TypeError("invalid argument count")

    @staticmethod
    def random(length: float = 1) -> Vec3:
        """Returns a random vector.

        Args:
            length: vector length

        """
        length = _as_float(length)
        x = random.uniform(-1, 1)
        y = random.uniform(-1, 1)
        z = random.uniform(-1, 1)
        return Vec3(x, y, z).normalize(length)

    def __str__(self) -> str:
        """Return ``'(x, y, z)'`` as string."""
        return "({0.x}, {0.y}, {0.z})".format(self)

    def __repr__(self) -> str:
        """Return ``'Vec3(x, y, z)'`` as string."""
        return "Vec3" + self.__str__()

    def __len__(self) -> int:
        """Returns always ``3``."""
        return 3

    def __hash__(self) -> int:
        """Returns hash value of vector, enables the usage of vector as key in
        ``set`` and ``dict``.
        """
        return hash(self.xyz)

    def copy(self) -> Vec3:
        """Returns the vector itself because it is immutable."""
        return self

    __copy__ = copy

    def __deepcopy__(self, memodict: dict) -> Vec3:
        """:func:`copy.deepcopy` support."""
        return self

    def __reduce__(self):
        """:mod:`pickle` support."""
        return Vec3, self.xyz

    def __getitem__(self, index) -> float:
        """Support for indexing:

        - v[0] is v.x
        - v[1] is v.y
        - v[2] is v.z

        Slicing is not supported.

        """
        index = operator.index(index)
        if index == 0:
            return self._x
        if index == 1:
            return self._y
        if index == 2:
            return self._z
        raise IndexError(f"invalid index {index}")

    def __iter__(self) -> Iterator[float]:
        """Returns iterable of x-, y- and z-axis."""
        yield self._x
        yield self._y
        yield self._z

    def __abs__(self) -> float:
        """Returns length (magnitude) of vector."""
        return self.magnitude

    @property
    def magnitude(self) -> float:
        """Length of vector."""
        return _hypot3(self._x, self._y, self._z)

    @property
    def magnitude_xy(self) -> float:
        """Length of vector in the xy-plane."""
        return _hypot2(self._x, self._y)

    @property
    def magnitude_square(self) -> float:
        """Square length of vector."""
        x, y, z = self._x, self._y, self._z
        return x * x + y * y + z * z

    @property
    def is_null(self) -> bool:
        """``True`` if all components are close to zero: ``Vec3(0, 0, 0)``.
        Has a fixed absolute testing tolerance of 1e-12!
        """
        return (
            abs(self._x) <= ABS_TOL
            and abs(self._y) <= ABS_TOL
            and abs(self._z) <= ABS_TOL
        )

    def is_parallel(
        self, other: UVec, *, rel_tol: float = REL_TOL, abs_tol: float = ABS_TOL
    ) -> bool:
        """Returns ``True`` if `self` and `other` are parallel vectors.

        Args:
            other: vector as :class:`Vec3` compatible object
            rel_tol: relative tolerance
            abs_tol: absolute tolerance

        """
        o = Vec3(other)
        v1 = self.normalize()
        v2 = o.normalize()
        return v1.isclose(v2, rel_tol=rel_tol, abs_tol=abs_tol) or v1.isclose(
            -v2, rel_tol=rel_tol, abs_tol=abs_tol
        )

    @property
    def spatial_angle(self) -> float:
        """Spatial angle between vector and x-axis in radians."""
        d = self.normalize().x
        return math.acos(_clamp_unit(d))

    @property
    def spatial_angle_deg(self) -> float:
        """Spatial angle between vector and x-axis in degrees."""
        return math.degrees(self.spatial_angle)

    @property
    def angle(self) -> float:
        """Angle between vector and x-axis in the xy-plane in radians."""
        return math.atan2(self._y, self._x)

    @property
    def angle_deg(self) -> float:
        """Returns angle of vector and x-axis in the xy-plane in degrees."""
        return math.degrees(self.angle)

    def orthogonal(self, ccw: bool = True) -> Vec3:
        """Returns orthogonal 2D vector, z-axis is unchanged.

        Args:
            ccw: counter-clockwise if ``True`` else clockwise

        """
        if ccw:
            return Vec3(-self._y, self._x, self._z)
        return Vec3(self._y, -self._x, self._z)

    def lerp(self, other: UVec, factor: float = 0.5) -> Vec3:
        """Returns linear interpolation between `self` and `other`.

        Args:
            other: end point as :class:`Vec3` compatible object
            factor: interpolation factor (0 = self, 1 = other,
                0.5 = mid point)

        """
        o = Vec3(other)
        factor = _as_float(factor)
        return Vec3(
            self._x + (o._x - self._x) * factor,
            self._y + (o._y - self._y) * factor,
            self._z + (o._z - self._z) * factor,
        )

    def project(self, other: UVec) -> Vec3:
        """Returns projected vector of `other` onto `self`."""
        o = Vec3(other)
        uv = self.normalize()
        return uv * uv.dot(o)

    def normalize(self, length: float = 1.0) -> Vec3:
        """Returns normalized vector, optional scaled by `length`."""
        length = _as_float(length)
        x, y, z = self._x, self._y, self._z
        magnitude = _hypot3(x, y, z)
        if (
            math.isinf(magnitude)
            and math.isfinite(x)
            and math.isfinite(y)
            and math.isfinite(z)
        ):
            scale = max(math.fabs(x), math.fabs(y), math.fabs(z))
            x /= scale
            y /= scale
            z /= scale
            magnitude = _hypot3(x, y, z)
        factor = length / magnitude
        return Vec3(x * factor, y * factor, z * factor)

    def reversed(self) -> Vec3:
        """Returns negated vector (-`self`)."""
        return Vec3(-self._x, -self._y, -self._z)

    __neg__ = reversed

    def __bool__(self) -> bool:
        """Returns ``True`` if vector is not (0, 0, 0)."""
        return not self.is_null

    def isclose(
        self, other: UVec, *, rel_tol: float = REL_TOL, abs_tol: float = ABS_TOL
    ) -> bool:
        """Returns ``True`` if `self` is close to `other`.
        Uses :func:`math.isclose` to compare all axis.

        Learn more about the :func:`math.isclose` function in
        `PEP 485 <https://www.python.org/dev/peps/pep-0485/>`_.

        """
        o = Vec3(other)
        rel_tol = _as_float(rel_tol)
        abs_tol = _as_float(abs_tol)
        return (
            math.isclose(self._x, o._x, rel_tol=rel_tol, abs_tol=abs_tol)
            and math.isclose(self._y, o._y, rel_tol=rel_tol, abs_tol=abs_tol)
            and math.isclose(self._z, o._z, rel_tol=rel_tol, abs_tol=abs_tol)
        )

    def __eq__(self, other: object) -> bool:
        """Equal operator.

        Args:
            other: :class:`Vec3` object or compatible sequence

        """
        if isinstance(other, Vec3):
            o = other
        elif (
            isinstance(other, Vec2)
            or _is_real_sequence(other)
            or _is_acc_vec2(other)
            or _is_acc_vec3(other)
        ):
            try:
                o = Vec3(other)
            except (TypeError, ValueError, OverflowError):
                return NotImplemented
        else:
            return NotImplemented
        return self._x == o._x and self._y == o._y and self._z == o._z

    def __lt__(self, other: object) -> bool:
        """Lower than operator.

        Args:
            other: :class:`Vec3` object

        """
        if not isinstance(other, Vec3):
            return NotImplemented
        if self._x == other._x:
            if self._y == other._y:
                return self._z < other._z
            return self._y < other._y
        return self._x < other._x

    def __add__(self, other: UVec) -> Vec3:
        """Add :class:`Vec3` operator: `self` + `other`."""
        x, y, z = Vec3.decompose(other)
        return Vec3(self._x + x, self._y + y, self._z + z)

    def __radd__(self, other: UVec) -> Vec3:
        """RAdd :class:`Vec3` operator: `other` + `self`."""
        return self.__add__(other)

    def __sub__(self, other: UVec) -> Vec3:
        """Sub :class:`Vec3` operator: `self` - `other`."""
        x, y, z = Vec3.decompose(other)
        return Vec3(self._x - x, self._y - y, self._z - z)

    def __rsub__(self, other: UVec) -> Vec3:
        """RSub :class:`Vec3` operator: `other` - `self`."""
        x, y, z = Vec3.decompose(other)
        return Vec3(x - self._x, y - self._y, z - self._z)

    def __mul__(self, other: float) -> Vec3:
        """Scalar Mul operator: `self` * `other`."""
        scalar = _as_float(other)
        return Vec3(self._x * scalar, self._y * scalar, self._z * scalar)

    def __rmul__(self, other: float) -> Vec3:
        """Scalar RMul operator: `other` * `self`."""
        return self.__mul__(other)

    def __truediv__(self, other: float) -> Vec3:
        """Scalar Div operator: `self` / `other`."""
        scalar = _as_float(other)
        return Vec3(self._x / scalar, self._y / scalar, self._z / scalar)

    @staticmethod
    def sum(items: Iterable[UVec]) -> Vec3:
        """Add all vectors in `items`."""
        x = y = z = 0.0
        for item in items:
            v = item if isinstance(item, Vec3) else Vec3(item)
            x += v._x
            y += v._y
            z += v._z
        return Vec3(x, y, z)

    def dot(self, other: UVec) -> float:
        """Dot operator: `self` . `other`

        Args:
            other: :class:`Vec3` compatible object
        """
        x, y, z = Vec3.decompose(other)
        return self._x * x + self._y * y + self._z * z

    def cross(self, other: UVec) -> Vec3:
        """Cross operator: `self` x `other`

        Args:
            other: :class:`Vec3` compatible object
        """
        x, y, z = Vec3.decompose(other)
        return Vec3(
            self._y * z - self._z * y,
            self._z * x - self._x * z,
            self._x * y - self._y * x,
        )

    def distance(self, other: UVec) -> float:
        """Returns distance between `self` and `other` vector."""
        o = Vec3(other)
        dx = self._x - o._x
        dy = self._y - o._y
        dz = self._z - o._z
        return _hypot3(dx, dy, dz)

    def angle_between(self, other: UVec) -> float:
        """Returns angle between `self` and `other` in radians. +angle is
        counter clockwise orientation.

        Args:
            other: :class:`Vec3` compatible object

        """
        o = Vec3(other)
        cos_theta = self.normalize().dot(o.normalize())
        # avoid domain errors caused by floating point imprecision:
        return math.acos(_clamp_unit(cos_theta))

    def angle_about(self, base: UVec, target: UVec) -> float:
        """Returns counter-clockwise angle in radians about `self` from `base`
        to `target` when projected onto the plane defined by `self` as the
        normal vector.

        The `base` vector must not be parallel to `self`. A parallel `base`
        vector raises ``ZeroDivisionError``.

        Args:
            base: base vector, defines angle 0
            target: target vector

        """
        # (c) 2020 by Matt Broadway, MIT License
        b = Vec3(base)
        t = Vec3(target)
        x_axis = (b - self.project(b)).normalize()
        y_axis = self.cross(x_axis).normalize()
        target_projected_x = x_axis.dot(t)
        target_projected_y = y_axis.dot(t)
        return math.atan2(target_projected_y, target_projected_x) % math.tau

    def rotate(self, angle: float) -> Vec3:
        """Returns vector rotated about `angle` around the z-axis.

        Args:
            angle: angle in radians

        """
        angle = _as_float(angle)
        x, y = self._x, self._y
        v = Vec3.from_angle(math.atan2(y, x) + angle, _hypot2(x, y))
        return Vec3(v._x, v._y, self._z)

    def rotate_deg(self, angle: float) -> Vec3:
        """Returns vector rotated about `angle` around the z-axis.

        Args:
            angle: angle in degrees

        """
        return self.rotate(math.radians(_as_float(angle)))


X_AXIS = Vec3(1, 0, 0)
Y_AXIS = Vec3(0, 1, 0)
Z_AXIS = Vec3(0, 0, 1)
NULLVEC = Vec3(0, 0, 0)


def distance(p1: UVec, p2: UVec) -> float:
    """Returns distance between points `p1` and `p2`.

    Args:
        p1: first point as :class:`Vec3` compatible object
        p2: second point as :class:`Vec3` compatible object

    """
    return Vec3(p1).distance(p2)


def lerp(p1: UVec, p2: UVec, factor: float = 0.5) -> Vec3:
    """Returns linear interpolation between points `p1` and `p2` as :class:`Vec3`.

    Args:
        p1: first point as :class:`Vec3` compatible object
        p2: second point as :class:`Vec3` compatible object
        factor:  interpolation factor (``0`` = `p1`, ``1`` = `p2`, ``0.5`` = mid point)

    """
    return Vec3(p1).lerp(p2, factor)


class Vec2:
    """Immutable 2D vector class.

    Construction rules:

        - ``Vec2()`` returns ``Vec2(0, 0)``.
        - ``Vec2((x, y))`` returns ``Vec2(x, y)``.
        - ``Vec2((x, y, z))`` returns ``Vec2(x, y)`` and ignores the z-axis.
        - ``Vec2(x, y)`` returns ``Vec2(x, y)``.
        - ``Vec2(x, y, z)`` returns ``Vec2(x, y)`` and ignores the z-axis.
        - ``Vec2(other)`` copies a :class:`Vec2` or :class:`Vec3` object.
        - A sequence of length 2 or 3 is accepted as a single argument.
        - Keyword arguments raise ``TypeError``.
        - Sequences with length less than 2 or greater than 3 raise
          ``TypeError``.
        - Scalar components must be real numbers. Strings, bytes and objects
          without numeric conversion raise ``TypeError``.

    Equality compares components exactly. A :class:`Vec2` compares equal to
    another :class:`Vec2` object, a :class:`Vec3` object with a zero z-axis,
    or a compatible sequence of length 2 or 3. Unsupported objects are not
    equal. Ordering compares vectors of the same type only. Use
    :meth:`isclose` for tolerance-based comparisons.

    :class:`Vec2` implements a subset of :class:`Vec3`.

    Operations on subclasses return base :class:`Vec2` objects.

    """

    __slots__ = ("_x", "_y")

    def __init__(self, *args):
        length = len(args)
        if length == 0:
            x, y = 0.0, 0.0
        elif length == 1:
            arg = args[0]
            if isinstance(arg, Vec2):
                x, y = arg._x, arg._y
            elif isinstance(arg, Vec3):
                x, y = arg._x, arg._y
            else:
                if isinstance(arg, (str, bytes, bytearray)):
                    raise TypeError(f"must be real number, not {type(arg).__name__}")
                count = len(arg)
                if count > 3 or count < 2:
                    raise TypeError("invalid argument count")
                x, y = arg[0], arg[1]
        elif length == 2:
            x, y = args
        elif length == 3:
            x, y = args[0], args[1]
        else:
            raise TypeError("invalid argument count")
        self._x = _as_float(x)
        self._y = _as_float(y)

    @property
    def x(self) -> float:
        """x-axis value."""
        return self._x

    @property
    def y(self) -> float:
        """y-axis value."""
        return self._y

    @property
    def vec3(self) -> Vec3:
        """Returns a 3D vector."""
        return Vec3(self._x, self._y, 0.0)

    def round(self, ndigits=None) -> Vec2:
        """Returns a new vector where all components are rounded to `ndigits`.

        Uses standard Python :func:`round` function for rounding.
        """
        return Vec2(round(self._x, ndigits), round(self._y, ndigits))

    @staticmethod
    def list(items: Iterable[UVec]) -> list[Vec2]:
        """Returns a list of :class:`Vec2` objects."""
        return list(Vec2.generate(items))

    @staticmethod
    def tuple(items: Iterable[UVec]) -> Sequence[Vec2]:
        """Returns a tuple of :class:`Vec2` objects."""
        return tuple(Vec2.generate(items))

    @staticmethod
    def generate(items: Iterable[UVec]) -> Iterator[Vec2]:
        """Returns an iterator of :class:`Vec2` objects."""
        return (Vec2(item) for item in items)

    @staticmethod
    def from_angle(angle: float, length: float = 1.0) -> Vec2:
        """Returns a :class:`Vec2` object from `angle` in radians.

        Args:
            angle: angle in radians
            length: vector length

        """
        angle = _as_float(angle)
        length = _as_float(length)
        return Vec2(math.cos(angle) * length, math.sin(angle) * length)

    @staticmethod
    def from_deg_angle(angle: float, length: float = 1.0) -> Vec2:
        """Returns a :class:`Vec2` object from `angle` in degrees.

        Args:
            angle: angle in degrees
            length: vector length

        """
        angle = _as_float(angle)
        length = _as_float(length)
        return Vec2.from_angle(math.radians(angle), length)

    def __str__(self) -> str:
        """Return ``'(x, y)'`` as string."""
        return "({0.x}, {0.y})".format(self)

    def __repr__(self) -> str:
        """Return ``'Vec2(x, y)'`` as string."""
        return "Vec2" + self.__str__()

    def __len__(self) -> int:
        """Returns always ``2``."""
        return 2

    def __hash__(self) -> int:
        """Returns hash value of vector, enables the usage of vector as key in
        ``set`` and ``dict``.
        """
        return hash((self._x, self._y))

    def copy(self) -> Vec2:
        """Returns the vector itself because it is immutable."""
        return self

    __copy__ = copy

    def __deepcopy__(self, memodict: dict) -> Vec2:
        """:func:`copy.deepcopy` support."""
        return self

    def __reduce__(self):
        """:mod:`pickle` support."""
        return Vec2, (self._x, self._y)

    def __getitem__(self, index) -> float:
        """Support for indexing:

        - v[0] is v.x
        - v[1] is v.y

        Slicing is not supported.

        """
        index = operator.index(index)
        if index == 0:
            return self._x
        if index == 1:
            return self._y
        raise IndexError(f"invalid index {index}")

    def __iter__(self) -> Iterator[float]:
        """Returns iterable of x- and y-axis."""
        yield self._x
        yield self._y

    def __abs__(self) -> float:
        """Returns length (magnitude) of vector."""
        return self.magnitude

    @property
    def magnitude(self) -> float:
        """Returns length of vector."""
        return _hypot2(self._x, self._y)

    @property
    def is_null(self) -> bool:
        """``True`` if all components are close to zero: ``Vec2(0, 0)``.
        Has a fixed absolute testing tolerance of 1e-12!
        """
        return abs(self._x) <= ABS_TOL and abs(self._y) <= ABS_TOL

    @property
    def angle(self) -> float:
        """Angle of vector in radians."""
        return math.atan2(self._y, self._x)

    @property
    def angle_deg(self) -> float:
        """Angle of vector in degrees."""
        return math.degrees(self.angle)

    def orthogonal(self, ccw: bool = True) -> Vec2:
        """Returns orthogonal 2D vector.

        Args:
            ccw: counter-clockwise if ``True`` else clockwise

        """
        if ccw:
            return Vec2(-self._y, self._x)
        return Vec2(self._y, -self._x)

    def lerp(self, other: UVec, factor: float = 0.5) -> Vec2:
        """Returns linear interpolation between `self` and `other`.

        Args:
            other: target vector/point
            factor: interpolation factor (0=self, 1=other, 0.5=mid point)

        """
        o = Vec2(other)
        factor = _as_float(factor)
        return Vec2(
            self._x + (o._x - self._x) * factor,
            self._y + (o._y - self._y) * factor,
        )

    def project(self, other: UVec) -> Vec2:
        """Returns projection of `other` onto `self`."""
        o = Vec2(other)
        uv = self.normalize()
        return uv * uv.dot(o)

    def normalize(self, length: float = 1.0) -> Vec2:
        """Returns normalized vector, optional scaled by `length`."""
        length = _as_float(length)
        x, y = self._x, self._y
        magnitude = _hypot2(x, y)
        if math.isinf(magnitude) and math.isfinite(x) and math.isfinite(y):
            scale = max(math.fabs(x), math.fabs(y))
            x /= scale
            y /= scale
            magnitude = _hypot2(x, y)
        factor = length / magnitude
        return Vec2(x * factor, y * factor)

    def reversed(self) -> Vec2:
        """Returns negated vector (-`self`)."""
        return Vec2(-self._x, -self._y)

    __neg__ = reversed

    def __bool__(self) -> bool:
        """Returns ``True`` if vector is not (0, 0)."""
        return not self.is_null

    def isclose(
        self, other: UVec, *, rel_tol: float = REL_TOL, abs_tol: float = ABS_TOL
    ) -> bool:
        """Returns ``True`` if `self` is close to `other`.
        Uses :func:`math.isclose` to compare all axis.

        Args:
            other: vector as :class:`Vec2` compatible object
            rel_tol: relative tolerance
            abs_tol: absolute tolerance

        """
        o = Vec2(other)
        rel_tol = _as_float(rel_tol)
        abs_tol = _as_float(abs_tol)
        return math.isclose(
            self._x, o._x, rel_tol=rel_tol, abs_tol=abs_tol
        ) and math.isclose(self._y, o._y, rel_tol=rel_tol, abs_tol=abs_tol)

    def __eq__(self, other: object) -> bool:
        """Equal operator.

        Args:
            other: :class:`Vec2` object or compatible sequence

        """
        if isinstance(other, Vec2):
            o = other
        elif isinstance(other, Vec3):
            if other._z != 0.0:
                return NotImplemented
            o = Vec2(other._x, other._y)
        elif _is_real_sequence(other):
            try:
                o = Vec2(other)
            except (TypeError, ValueError, OverflowError):
                return NotImplemented
        elif _is_acc_vec3(other):
            if other.z != 0.0:
                return NotImplemented
            o = Vec2(other.x, other.y)
        elif _is_acc_vec2(other):
            o = Vec2(other.x, other.y)
        else:
            return NotImplemented
        return self._x == o._x and self._y == o._y

    def __lt__(self, other: object) -> bool:
        """Lower than operator.

        Args:
            other: :class:`Vec2` object

        """
        if not isinstance(other, Vec2):
            return NotImplemented
        if self._x == other._x:
            return self._y < other._y
        return self._x < other._x

    def __add__(self, other: UVec) -> Vec2:
        """Add :class:`Vec2` operator: `self` + `other`."""
        o = other if isinstance(other, Vec2) else Vec2(other)
        return Vec2(self._x + o._x, self._y + o._y)

    def __sub__(self, other: UVec) -> Vec2:
        """Sub :class:`Vec2` operator: `self` - `other`."""
        o = other if isinstance(other, Vec2) else Vec2(other)
        return Vec2(self._x - o._x, self._y - o._y)

    def __mul__(self, other: float) -> Vec2:
        """Scalar Mul operator: `self` * `other`."""
        scalar = _as_float(other)
        return Vec2(self._x * scalar, self._y * scalar)

    def __rmul__(self, other: float) -> Vec2:
        """Scalar RMul operator: `other` * `self`."""
        return self.__mul__(other)

    def __truediv__(self, other: float) -> Vec2:
        """Scalar Div operator: `self` / `other`."""
        scalar = _as_float(other)
        return Vec2(self._x / scalar, self._y / scalar)

    def dot(self, other: UVec) -> float:
        """Dot operator: `self` . `other`."""
        o = Vec2(other)
        return self._x * o._x + self._y * o._y

    def det(self, other: UVec) -> float:
        """Returns determinant of `self` and `other`."""
        o = Vec2(other)
        return self._x * o._y - self._y * o._x

    def distance(self, other: UVec) -> float:
        """Returns distance between `self` and `other` vector."""
        o = Vec2(other)
        dx = self._x - o._x
        dy = self._y - o._y
        return _hypot2(dx, dy)

    def angle_between(self, other: UVec) -> float:
        """Calculate angle between `self` and `other` in radians. +angle is
        counter-clockwise orientation.

        Args:
            other: vector as :class:`Vec2` compatible object

        """
        o = Vec2(other)
        cos_theta = self.normalize().dot(o.normalize())
        # avoid domain errors caused by floating point imprecision:
        return math.acos(_clamp_unit(cos_theta))

    def rotate(self, angle: float) -> Vec2:
        """Rotate vector around origin.

        Args:
            angle: angle in radians

        """
        angle = _as_float(angle)
        x, y = self._x, self._y
        return Vec2.from_angle(math.atan2(y, x) + angle, _hypot2(x, y))

    def rotate_deg(self, angle: float) -> Vec2:
        """Rotate vector around origin.

        Args:
            angle: angle in degrees

        """
        return self.rotate(math.radians(_as_float(angle)))

    @staticmethod
    def sum(items: Iterable[UVec]) -> Vec2:
        """Add all vectors in `items`."""
        x = y = 0.0
        for item in items:
            v = item if isinstance(item, Vec2) else Vec2(item)
            x += v._x
            y += v._y
        return Vec2(x, y)
