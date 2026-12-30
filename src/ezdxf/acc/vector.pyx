# cython: language_level=3
# Copyright (c) 2020-2026, Manfred Moitzi
# License: MIT License
# The pure Python implementation (ezdxf.math._vector) and the Cython
# implementation (ezdxf.acc.vector) are never used together in practice.
# Mixing both implementations is a usage error by the library user, except
# in the test suite of this library.
from collections.abc import Sequence as AbcSequence
from typing import Iterable, List, Sequence, TYPE_CHECKING, Tuple, Iterator
from libc.math cimport (
    fabs,
    sin,
    cos,
    M_PI,
    atan2,
    sqrt,
    fmod,
    isfinite,
    isinf,
    isnan,
)
import operator
import random

cdef extern from "constants.h":
    const double ABS_TOL
    const double REL_TOL
    const double M_TAU

cdef double RAD2DEG = 180.0 / M_PI
cdef double DEG2RAD = M_PI / 180.0

if TYPE_CHECKING:
    from ezdxf.math import UVec

cdef bint isclose(double a, double b, double rel_tol, double abs_tol) except? -1:
    # Has to match the Python implementation!
    if rel_tol < 0.0 or abs_tol < 0.0:
        raise ValueError("tolerances must be non-negative")
    if a == b:
        return True
    if not isfinite(a) or not isfinite(b):
        return False
    cdef double diff = fabs(b - a)
    return diff <= fabs(rel_tol * b) or \
           diff <= fabs(rel_tol * a) or \
           diff <= abs_tol


cdef double normalize_rad_angle(double a):
    # Emulate the Python behavior of (a % math.tau)
    cdef double res = fmod(a, M_TAU)
    if res < 0.0:
        res += M_TAU
    return res

def _normalize_rad_angle(double angle):
    # just for testing
    return normalize_rad_angle(angle)

cdef double normalize_deg_angle(double a):
    # Emulate the Python behavior of (a % 360)
    cdef double res = fmod(a, 360.0)
    if res < 0.0:
        res += 360.0
    return res

def _normalize_deg_angle(double angle):
    # just for testing
    return normalize_deg_angle(angle)



cdef inline double v2_hypot(double x, double y):
    cdef double ax, ay, m
    if isnan(x) or isnan(y):
        return x + y
    ax = fabs(x)
    ay = fabs(y)
    m = ax if ax > ay else ay
    if m == 0.0:
        return 0.0
    if isinf(m):
        return m
    x /= m
    y /= m
    return m * sqrt(x * x + y * y)


cdef bint is_real_sequence(object other):
    if isinstance(other, (str, bytes, bytearray)):
        return False
    return isinstance(other, (tuple, list, AbcSequence))


cdef inline double v3_hypot(double x, double y, double z):
    cdef double ax, ay, az, m
    if isnan(x) or isnan(y) or isnan(z):
        return x + y + z
    ax = fabs(x)
    ay = fabs(y)
    az = fabs(z)
    m = ax if ax > ay else ay
    if az > m:
        m = az
    if m == 0.0:
        return 0.0
    if isinf(m):
        return m
    x /= m
    y /= m
    z /= m
    return m * sqrt(x * x + y * y + z * z)


cdef class Vec2:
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

    def __cinit__(self, *args):
        cdef Py_ssize_t count = len(args)

        if count == 0:  # fastest init - default constructor
            self.x = 0
            self.y = 0
            return

        if count == 1:
            arg = args[0]
            if isinstance(arg, Vec2):
                # fast init by Vec2()
                self.x = (<Vec2> arg).x
                self.y = (<Vec2> arg).y
                return
            if isinstance(arg, Vec3):
                # fast init by Vec3()
                self.x = (<Vec3> arg).x
                self.y = (<Vec3> arg).y
                return
            if isinstance(arg, (str, bytes, bytearray)):
                raise TypeError(f'must be real number, not {type(arg).__name__}')
            args = arg
            count = len(args)

        # ignore z-axis but raise error for invalid argument counts
        if count > 3 or count < 2:
            raise TypeError('invalid argument count')

        # slow init by sequence
        self.x = args[0]
        self.y = args[1]

    def __reduce__(self):
        return Vec2, (self.x, self.y)

    @property
    def vec3(self) -> Vec3:
        return Vec3(self)

    def round(self, ndigits=None) -> Vec2:
        # only used for testing
        return Vec2(round(self.x, ndigits), round(self.y, ndigits))

    @staticmethod
    def list(items: Iterable[UVec]) -> List[Vec2]:
        return list(Vec2.generate(items))

    @staticmethod
    def tuple(items: Iterable[UVec]) -> Sequence[Vec2]:
        return tuple(Vec2.generate(items))

    @staticmethod
    def generate(items: Iterable[UVec]) -> Iterator[Vec2]:
        return (Vec2(item) for item in items)

    @staticmethod
    def from_angle(double angle, double length = 1.0) -> Vec2:
        return v2_from_angle(angle, length)

    @staticmethod
    def from_deg_angle(double angle, double length = 1.0) -> Vec2:
        return v2_from_angle(angle * DEG2RAD, length)

    def __str__(self) -> str:
        return f'({self.x}, {self.y})'

    def __repr__(self)-> str:
        return "Vec2" + self.__str__()

    def __len__(self) -> int:
        return 2

    def __hash__(self) -> int:
        return hash((self.x, self.y))

    def copy(self) -> Vec2:
        return self  # immutable

    def __copy__(self) -> Vec2:
        return self  # immutable

    def __deepcopy__(self, memodict: dict) -> Vec2:
        return self  # immutable

    def __getitem__(self, index) -> float:
        index = operator.index(index)
        if index == 0:
            return self.x
        elif index == 1:
            return self.y
        else:
            raise IndexError(f'invalid index {index}')

    def __iter__(self) -> Iterator[float]:
        yield self.x
        yield self.y

    def __abs__(self) -> float:
        return v2_hypot(self.x, self.y)

    @property
    def magnitude(self) -> float:
        return v2_hypot(self.x, self.y)

    @property
    def is_null(self) -> bool:
        return fabs(self.x) <= ABS_TOL and fabs(self.y) <= ABS_TOL

    @property
    def is_finite(self) -> bool:
        return v2_is_finite(self)

    @property
    def angle(self) -> float:
        return atan2(self.y, self.x)

    @property
    def angle_deg(self) -> float:
        return atan2(self.y, self.x) * RAD2DEG

    def orthogonal(self, ccw: bool = True) -> Vec2:
        return v2_ortho(self, ccw)

    def lerp(self, other: UVec, double factor = 0.5) -> Vec2:
        cdef Vec2 o = Vec2(other)
        return v2_lerp(self, o, factor)

    def normalize(self, double length = 1.) -> Vec2:
        return v2_normalize(self, length)

    def project(self, other: UVec) -> Vec2:
        cdef Vec2 o = Vec2(other)
        return v2_project(self, o)

    def __neg__(self) -> Vec2:
        cdef Vec2 res = Vec2()
        res.x = -self.x
        res.y = -self.y
        return res

    reversed = __neg__

    def __bool__(self) -> bool:
        return not self.is_null

    def isclose(self, other: UVec, *, double rel_tol=REL_TOL,
                double abs_tol = ABS_TOL) -> bool:
        cdef Vec2 o = Vec2(other)
        return isclose(self.x, o.x, rel_tol, abs_tol) and \
               isclose(self.y, o.y, rel_tol, abs_tol)

    def __eq__(self, other):
        cdef Vec2 o
        if isinstance(other, Vec2):
            o = <Vec2> other
        elif isinstance(other, Vec3):
            if (<Vec3> other).z != 0.0:
                return NotImplemented
            o = Vec2(other)
        elif is_real_sequence(other):
            try:
                o = Vec2(other)
            except (TypeError, ValueError, OverflowError):
                return NotImplemented
        else:
            return NotImplemented
        return self.x == o.x and self.y == o.y

    def __lt__(self, other):
        if not isinstance(other, Vec2):
            return NotImplemented
        cdef Vec2 o = <Vec2> other
        if self.x == o.x:
            return self.y < o.y
        else:
            return self.x < o.x

    def __add__(self, other: UVec) -> Vec2:
        if not isinstance(other, Vec2):
            other = Vec2(other)
        return v2_add(self, <Vec2> other)

    # __radd__ not supported for Vec2

    __iadd__ = __add__  # immutable

    def __sub__(self, other: UVec) -> Vec2:
        if not isinstance(other, Vec2):
            other = Vec2(other)
        return v2_sub(self, <Vec2> other)

    # __rsub__ not supported for Vec2

    __isub__ = __sub__  # immutable

    def __mul__(self, double factor) -> Vec2:
        return v2_mul(self, factor)

    def __rmul__(self, double factor) -> Vec2:
        return v2_mul(self, factor)

    __imul__ = __mul__  # immutable

    def __truediv__(self, double factor) -> Vec2:
        return v2_div(self, factor)

    # __rtruediv__ not supported -> TypeError

    def dot(self, other: UVec) -> float:
        cdef Vec2 o = Vec2(other)
        return v2_dot(self, o)

    def det(self, other: UVec) -> float:
        cdef Vec2 o = Vec2(other)
        return v2_det(self, o)

    def distance(self, other: UVec) -> float:
        cdef Vec2 o = Vec2(other)
        return v2_dist(self, o)

    def angle_between(self, other: UVec) -> float:
        cdef Vec2 o = Vec2(other)
        return v2_angle_between(self, o)

    def rotate(self, double angle) -> Vec2:
        cdef double sin_angle = sin(angle)
        cdef double cos_angle = cos(angle)
        cdef Vec2 res = Vec2()
        res.x = self.x * cos_angle - self.y * sin_angle
        res.y = self.x * sin_angle + self.y * cos_angle
        return res

    def rotate_deg(self, double angle) -> Vec2:
        return self.rotate(angle * DEG2RAD)

    @staticmethod
    def sum(items: Iterable[UVec]) -> Vec2:
        cdef Vec2 res = Vec2()
        cdef Vec2 tmp
        res.x = 0.0
        res.y = 0.0
        for v in items:
            if isinstance(v, Vec2):
                tmp = <Vec2> v
            else:
                tmp = Vec2(v)
            res.x += tmp.x
            res.y += tmp.y
        return res


cdef Vec2 v2_add(Vec2 a, Vec2 b):
    res = Vec2()
    res.x = a.x + b.x
    res.y = a.y + b.y
    return res

cdef Vec2 v2_sub(Vec2 a, Vec2 b):
    res = Vec2()
    res.x = a.x - b.x
    res.y = a.y - b.y
    return res

cdef Vec2 v2_mul(Vec2 a, double factor):
    res = Vec2()
    res.x = a.x * factor
    res.y = a.y * factor
    return res

cdef Vec2 v2_div(Vec2 a, double factor):
    cdef Vec2 res = Vec2()
    res.x = a.x / factor
    res.y = a.y / factor
    return res

cdef double v2_dot(Vec2 a, Vec2 b):
    return a.x * b.x + a.y * b.y

cdef double v2_det(Vec2 a, Vec2 b):
    return a.x * b.y - a.y * b.x

cdef double v2_dist(Vec2 a, Vec2 b):
    cdef double dx = a.x - b.x
    cdef double dy = a.y - b.y
    return v2_hypot(dx, dy)

cdef Vec2 v2_from_angle(double angle, double length):
    cdef Vec2 res = Vec2()
    res.x = cos(angle) * length
    res.y = sin(angle) * length
    return res

cdef double v2_angle_between(Vec2 a, Vec2 b) except -1000:
    cdef double ax = a.x
    cdef double ay = a.y
    cdef double bx = b.x
    cdef double by = b.y
    if (ax == 0.0 and ay == 0.0) or (bx == 0.0 and by == 0.0):
        raise ZeroDivisionError("float division")
    return atan2(fabs(ax * by - ay * bx), ax * bx + ay * by)

cdef Vec2 v2_normalize(Vec2 a, double length):
    cdef double x = a.x
    cdef double y = a.y
    cdef double ratio
    cdef Vec2 res = Vec2()
    if x == 0.0 and y == 0.0:
        raise ZeroDivisionError("float division")
    ratio = length / v2_hypot(x, y)
    res.x = x * ratio
    res.y = y * ratio
    return res

cdef Vec2 v2_lerp(Vec2 a, Vec2 b, double factor):
    cdef Vec2 res = Vec2()
    if factor == 0.0:
        res.x = a.x
        res.y = a.y
    elif factor == 1.0:
        res.x = b.x
        res.y = b.y
    else:
        res.x = a.x + (b.x - a.x) * factor
        res.y = a.y + (b.y - a.y) * factor
    return res

cdef Vec2 v2_ortho(Vec2 a, bint ccw):
    cdef Vec2 res = Vec2()
    if ccw:
        res.x = -a.y
        res.y = a.x
    else:
        res.x = a.y
        res.y = -a.x
    return res

cdef Vec2 v2_project(Vec2 a, Vec2 b):
    cdef Vec2 uv = v2_normalize(a, 1.0)
    return v2_mul(uv, v2_dot(uv, b))

cdef bint v2_isclose(Vec2 a, Vec2 b, double rel_tol, double abs_tol) except? -1:
    return isclose(a.x, b.x, rel_tol, abs_tol) and \
           isclose(a.y, b.y, rel_tol, abs_tol)


cdef inline bint v2_is_finite(Vec2 a):
    return isfinite(a.x) and isfinite(a.y)


cdef class Vec3:
    """Immutable 3D vector class.

    This class is optimized for universality, not for speed. An instance is
    immutable: the x-, y- and z-axis cannot change after initialization.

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
    supported left and right-handed. Equality compares components exactly. A
    :class:`Vec3` compares equal to another :class:`Vec3` object, a
    :class:`Vec2` object with a zero z-axis, or a compatible sequence of
    length 2 or 3. Unsupported objects are not equal. Ordering compares
    vectors of the same type only. Use :meth:`isclose` for tolerance-based
    comparisons.

    Operations on subclasses return base :class:`Vec3` objects.

    """

    def __cinit__(self, *args):
        cdef Py_ssize_t count = len(args)
        if count == 0:  # fastest init - default constructor
            self.x = 0
            self.y = 0
            self.z = 0
            return

        if count == 1:
            arg0 = args[0]
            if isinstance(arg0, Vec3):
                # fast init by Vec3()
                self.x = (<Vec3> arg0).x
                self.y = (<Vec3> arg0).y
                self.z = (<Vec3> arg0).z
                return
            if isinstance(arg0, Vec2):
                # fast init by Vec2()
                self.x = (<Vec2> arg0).x
                self.y = (<Vec2> arg0).y
                self.z = 0
                return
            if isinstance(arg0, (str, bytes, bytearray)):
                raise TypeError(f'must be real number, not {type(arg0).__name__}')
            args = arg0
            count = len(args)

        if count > 3 or count < 2:
            raise TypeError('invalid argument count')

        # slow init by sequence
        self.x = args[0]
        self.y = args[1]
        if count > 2:
            self.z = args[2]
        else:
            self.z = 0.0

    def __reduce__(self):
        return Vec3, self.xyz

    @property
    def xy(self) -> Vec3:
        cdef Vec3 res = Vec3()
        res.x = self.x
        res.y = self.y
        return res

    @property
    def xyz(self) -> Tuple[float, float, float]:
        return self.x, self.y, self.z

    @property
    def vec2(self) -> Vec2:
        cdef Vec2 res = Vec2()
        res.x = self.x
        res.y = self.y
        return res

    def replace(self, x: float = None, y: float = None,
                z: float = None) -> Vec3:
        cdef Vec3 res = Vec3()
        res.x = self.x if x is None else x
        res.y = self.y if y is None else y
        res.z = self.z if z is None else z
        return res

    def round(self, ndigits: int | None = None) -> Vec3:
        return Vec3(
            round(self.x, ndigits),
            round(self.y, ndigits),
            round(self.z, ndigits),
        )

    @staticmethod
    def list(items: Iterable[UVec]) -> List[Vec3]:
        return list(Vec3.generate(items))

    @staticmethod
    def tuple(items: Iterable[UVec]) -> Sequence[Vec3]:
        return tuple(Vec3.generate(items))

    @staticmethod
    def generate(items: Iterable[UVec]) -> Iterator[Vec3]:
        return (Vec3(item) for item in items)

    @staticmethod
    def from_angle(double angle, double length = 1.0) -> Vec3:
        return v3_from_angle(angle, length)

    @staticmethod
    def from_deg_angle(double angle, double length = 1.0) -> Vec3:
        return v3_from_angle(angle * DEG2RAD, length)

    @staticmethod
    def decompose(*args) -> Tuple[float, float, float]:
        cdef Vec3 res = Vec3(*args)
        return res.x, res.y, res.z

    @staticmethod
    def random(double length = 1.0) -> Vec3:
        cdef Vec3 res = Vec3()
        uniform = random.uniform
        res.x = uniform(-1, 1)
        res.y = uniform(-1, 1)
        res.z = uniform(-1, 1)
        return v3_normalize(res, length)

    def __str__(self) -> str:
        return f'({self.x}, {self.y}, {self.z})'

    def __repr__(self)-> str:
        return "Vec3" + self.__str__()

    def __len__(self) -> int:
        return 3

    def __hash__(self) -> int:
        return hash(self.xyz)

    def copy(self) -> Vec3:
        return self  # immutable

    __copy__ = copy

    def __deepcopy__(self, memodict: dict) -> Vec3:
        return self  # immutable!

    def __getitem__(self, index) -> float:
        index = operator.index(index)
        if index == 0:
            return self.x
        elif index == 1:
            return self.y
        elif index == 2:
            return self.z
        else:
            raise IndexError(f'invalid index {index}')

    def __iter__(self) -> Iterator[float]:
        yield self.x
        yield self.y
        yield self.z

    def __abs__(self) -> float:
        return v3_magnitude(self)

    @property
    def magnitude(self) -> float:
        return v3_magnitude(self)

    @property
    def magnitude_xy(self) -> float:
        return v2_hypot(self.x, self.y)

    @property
    def magnitude_square(self) -> float:
        return v3_magnitude_sqr(self)

    @property
    def is_null(self) -> bool:
        return fabs(self.x) <= ABS_TOL and fabs(self.y) <= ABS_TOL and \
               fabs(self.z) <= ABS_TOL

    @property
    def is_finite(self) -> bool:
        return v3_is_finite(self)

    def is_parallel(self, other: UVec, *, double rel_tol=REL_TOL,
                    double abs_tol = ABS_TOL) -> bool:
        cdef Vec3 o = Vec3(other)
        cdef Vec3 v1 = v3_normalize(self, 1.0)
        cdef Vec3 v2 = v3_normalize(o, 1.0)
        cdef Vec3 neg_v2 = v3_reverse(v2)
        return v3_isclose(v1, v2, rel_tol, abs_tol) or \
               v3_isclose(v1, neg_v2, rel_tol, abs_tol)

    @property
    def spatial_angle(self) -> float:
        cdef double x = self.x
        cdef double y = self.y
        cdef double z = self.z
        if x == 0.0 and y == 0.0 and z == 0.0:
            raise ZeroDivisionError("float division")
        if not isfinite(x):
            # x * 0.0 produces NaN for both infinity and NaN.
            return x * 0.0
        return atan2(v2_hypot(y, z), x)

    @property
    def spatial_angle_deg(self) -> float:
        return self.spatial_angle * RAD2DEG

    @property
    def angle(self) -> float:
        return atan2(self.y, self.x)

    @property
    def angle_deg(self) -> float:
        return atan2(self.y, self.x) * RAD2DEG

    def orthogonal(self, ccw: bool = True) -> Vec3:
        return v3_ortho(self, ccw)

    def lerp(self, other: UVec, double factor=0.5) -> Vec3:
        if not isinstance(other, Vec3):
            other = Vec3(other)
        return v3_lerp(self, <Vec3> other, factor)

    def project(self, other: UVec) -> Vec3:
        if not isinstance(other, Vec3):
            other = Vec3(other)
        return v3_project(self, <Vec3> other)

    def normalize(self, double length = 1.) -> Vec3:
        return v3_normalize(self, length)

    def reversed(self) -> Vec3:
        return v3_reverse(self)

    def __neg__(self) -> Vec3:
        return v3_reverse(self)

    def __bool__(self) -> bool:
        return not self.is_null

    def isclose(self, other: UVec, *, double rel_tol = REL_TOL,
                double abs_tol = ABS_TOL) -> bool:
        if not isinstance(other, Vec3):
            other = Vec3(other)
        return v3_isclose(self, <Vec3> other, rel_tol, abs_tol)

    def __eq__(self, other):
        cdef Vec3 o
        if isinstance(other, Vec3):
            o = <Vec3> other
        elif isinstance(other, Vec2) or is_real_sequence(other):
            try:
                o = Vec3(other)
            except (TypeError, ValueError, OverflowError):
                return NotImplemented
        else:
            return NotImplemented
        return self.x == o.x and self.y == o.y and self.z == o.z

    def __lt__(self, other):
        if not isinstance(other, Vec3):
            return NotImplemented
        cdef Vec3 o = <Vec3> other
        if self.x == o.x:
            if self.y == o.y:
                return self.z < o.z
            return self.y < o.y
        else:
            return self.x < o.x

    def __add__(self, other: UVec) -> Vec3:
        if not isinstance(other, Vec3):
            other = Vec3(other)
        return v3_add(self, <Vec3> other)

    def __radd__(self, other: UVec) -> Vec3:
        return self.__add__(other)

    __iadd__ = __add__  # immutable

    def __sub__(self, other: UVec) -> Vec3:
        if not isinstance(other, Vec3):
            other = Vec3(other)
        return v3_sub(self, <Vec3> other)

    def __rsub__(self, other: UVec) -> Vec3:
        return v3_sub(Vec3(other), <Vec3> self)

    __isub__ = __sub__  # immutable

    def __mul__(self, double factor) -> Vec3:
        return v3_mul(self, factor)

    def __rmul__(self, double factor) -> Vec3:
        return v3_mul(self, factor)

    __imul__ = __mul__  # immutable

    def __truediv__(self, double factor) -> Vec3:
        return v3_div(self, factor)

    # __rtruediv__ not supported -> TypeError

    @staticmethod
    def sum(items: Iterable[UVec]) -> Vec3:
        cdef Vec3 res = Vec3()
        cdef Vec3 tmp
        for v in items:
            if isinstance(v, Vec3):
                tmp = <Vec3> v
            else:
                tmp = Vec3(v)
            res.x += tmp.x
            res.y += tmp.y
            res.z += tmp.z
        return res

    def dot(self, other: UVec) -> float:
        cdef Vec3 o = Vec3(other)
        return v3_dot(self, o)

    def cross(self, other: UVec) -> Vec3:
        cdef Vec3 o = Vec3(other)
        return v3_cross(self, o)

    def distance(self, other: UVec) -> float:
        cdef Vec3 o = Vec3(other)
        return v3_dist(self, o)

    def angle_between(self, other: UVec) -> float:
        cdef Vec3 o = Vec3(other)
        return v3_angle_between(self, o)

    def angle_about(self, base: UVec, target: UVec) -> float:
        cdef Vec3 b = Vec3(base)
        cdef Vec3 t = Vec3(target)
        return v3_angle_about(self, b, t)

    def rotate(self, double angle) -> Vec3:
        cdef double sin_angle = sin(angle)
        cdef double cos_angle = cos(angle)
        cdef Vec3 res = Vec3()
        res.x = self.x * cos_angle - self.y * sin_angle
        res.y = self.x * sin_angle + self.y * cos_angle
        res.z = self.z
        return res

    def rotate_deg(self, double angle) -> Vec3:
        return self.rotate(angle * DEG2RAD)


X_AXIS = Vec3(1, 0, 0)
Y_AXIS = Vec3(0, 1, 0)
Z_AXIS = Vec3(0, 0, 1)
NULLVEC = Vec3(0, 0, 0)

cdef Vec3 v3_add(Vec3 a, Vec3 b):
    res = Vec3()
    res.x = a.x + b.x
    res.y = a.y + b.y
    res.z = a.z + b.z
    return res

cdef Vec3 v3_sub(Vec3 a, Vec3 b):
    res = Vec3()
    res.x = a.x - b.x
    res.y = a.y - b.y
    res.z = a.z - b.z
    return res


cdef Vec3 v3_mul(Vec3 a, double factor):
    res = Vec3()
    res.x = a.x * factor
    res.y = a.y * factor
    res.z = a.z * factor
    return res


cdef Vec3 v3_div(Vec3 a, double factor):
    cdef Vec3 res = Vec3()
    res.x = a.x / factor
    res.y = a.y / factor
    res.z = a.z / factor
    return res


cdef Vec3 v3_reverse(Vec3 a):
    cdef Vec3 res = Vec3()
    res.x = -a.x
    res.y = -a.y
    res.z = -a.z
    return res


cdef double v3_dot(Vec3 a, Vec3 b):
    return a.x * b.x + a.y * b.y + a.z * b.z


cdef Vec3 v3_cross(Vec3 a, Vec3 b):
    res = Vec3()
    res.x = a.y * b.z - a.z * b.y
    res.y = a.z * b.x - a.x * b.z
    res.z = a.x * b.y - a.y * b.x
    return res


cdef inline double v3_magnitude_sqr(Vec3 a):
    return a.x * a.x + a.y * a.y + a.z * a.z


cdef inline double v3_magnitude(Vec3 a):
    return v3_hypot(a.x, a.y, a.z)


cdef double v3_dist(Vec3 a, Vec3 b):
    cdef double dx = a.x - b.x
    cdef double dy = a.y - b.y
    cdef double dz = a.z - b.z
    return v3_hypot(dx, dy, dz)


cdef Vec3 v3_from_angle(double angle, double length):
    cdef Vec3 res = Vec3()
    res.x = cos(angle) * length
    res.y = sin(angle) * length
    return res


cdef double v3_angle_between(Vec3 a, Vec3 b) except -1000:
    cdef double ax = a.x
    cdef double ay = a.y
    cdef double az = a.z
    cdef double bx = b.x
    cdef double by = b.y
    cdef double bz = b.z
    if (ax == 0.0 and ay == 0.0 and az == 0.0) or (
        bx == 0.0 and by == 0.0 and bz == 0.0
    ):
        raise ZeroDivisionError("float division")
    cdef double cx = ay * bz - az * by
    cdef double cy = az * bx - ax * bz
    cdef double cz = ax * by - ay * bx
    return atan2(v3_hypot(cx, cy, cz), ax * bx + ay * by + az * bz)


cdef double v3_angle_about(Vec3 a, Vec3 base, Vec3 target):
    cdef double cx = a.y * base.z - a.z * base.y
    cdef double cy = a.z * base.x - a.x * base.z
    cdef double cz = a.x * base.y - a.y * base.x
    if cx == 0.0 and cy == 0.0 and cz == 0.0:
        raise ZeroDivisionError("float division")
    cdef double c_norm = v3_hypot(cx, cy, cz)
    cdef double y_axis_x = cx / c_norm
    cdef double y_axis_y = cy / c_norm
    cdef double y_axis_z = cz / c_norm
    cdef double dx = cy * a.z - cz * a.y
    cdef double dy = cz * a.x - cx * a.z
    cdef double dz = cx * a.y - cy * a.x
    cdef double x_norm = v3_hypot(dx, dy, dz)
    if x_norm == 0.0:
        raise ZeroDivisionError("float division")
    cdef double x_axis_x = dx / x_norm
    cdef double x_axis_y = dy / x_norm
    cdef double x_axis_z = dz / x_norm
    cdef double target_projected_x = (
        x_axis_x * target.x + x_axis_y * target.y + x_axis_z * target.z
    )
    cdef double target_projected_y = (
        y_axis_x * target.x + y_axis_y * target.y + y_axis_z * target.z
    )
    return normalize_rad_angle(atan2(target_projected_y, target_projected_x))


cdef Vec3 v3_normalize(Vec3 a, double length):
    cdef double x = a.x
    cdef double y = a.y
    cdef double z = a.z
    cdef double ratio
    cdef Vec3 res = Vec3()
    if x == 0.0 and y == 0.0 and z == 0.0:
        raise ZeroDivisionError("float division")
    ratio = length / v3_hypot(x, y, z)
    res.x = x * ratio
    res.y = y * ratio
    res.z = z * ratio
    return res


cdef Vec3 v3_lerp(Vec3 a, Vec3 b, double factor):
    cdef Vec3 res = Vec3()
    if factor == 0.0:
        res.x = a.x
        res.y = a.y
        res.z = a.z
    elif factor == 1.0:
        res.x = b.x
        res.y = b.y
        res.z = b.z
    else:
        res.x = a.x + (b.x - a.x) * factor
        res.y = a.y + (b.y - a.y) * factor
        res.z = a.z + (b.z - a.z) * factor
    return res


cdef Vec3 v3_ortho(Vec3 a, bint ccw):
    cdef Vec3 res = Vec3()
    res.z = a.z
    if ccw:
        res.x = -a.y
        res.y = a.x
    else:
        res.x = a.y
        res.y = -a.x
    return res


cdef Vec3 v3_project(Vec3 a, Vec3 b):
    cdef Vec3 uv = v3_normalize(a, 1.0)
    return v3_mul(uv, v3_dot(uv, b))


cdef bint v3_isclose(Vec3 a, Vec3 b, double rel_tol, double abs_tol) except? -1:
    return isclose(a.x, b.x, rel_tol, abs_tol) and \
           isclose(a.y, b.y, rel_tol, abs_tol) and \
           isclose(a.z, b.z, rel_tol, abs_tol)


cdef inline bint v3_is_finite(Vec3 a):
    return isfinite(a.x) and isfinite(a.y) and isfinite(a.z)


def distance(p1: UVec, p2: UVec) -> float:
    cdef Vec3 a = Vec3(p1)
    cdef Vec3 b = Vec3(p2)
    return v3_dist(a, b)


def lerp(p1: UVec, p2: UVec, double factor = 0.5) -> Vec3:
    cdef Vec3 a = Vec3(p1)
    cdef Vec3 b = Vec3(p2)
    return v3_lerp(a, b, factor)
