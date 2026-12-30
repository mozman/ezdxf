# cython: language_level=3
# Copyright (c) 2021-2026 Manfred Moitzi
# License: MIT License
from typing import TYPE_CHECKING, Sequence
from .vector cimport Vec3, isclose, v3_dist, v3_lerp, Vec2
from .matrix44 cimport Matrix44
from libc.math cimport isfinite
import operator

if TYPE_CHECKING:
    from ezdxf.math import UVec

__all__ = ['Bezier3P']

cdef extern from "constants.h":
    const double ABS_TOL
    const double REL_TOL

cdef int RECURSION_LIMIT = 1000
cdef Py_ssize_t MAX_SEGMENTS = 1_000_000
# Relative tolerance for treating a quadratic segment as collinear.
cdef double COLLINEAR_TOL = 16.0 * 2.220446049250313e-16
cdef double COLLINEAR_TOL_SQR = COLLINEAR_TOL * COLLINEAR_TOL


cdef Py_ssize_t _as_segment_count(object segments) except -1:
    cdef object count = operator.index(segments)
    if count < 1:
        raise ValueError("segments must be >= 1")
    if count > MAX_SEGMENTS:
        raise ValueError(f"segments must be <= {MAX_SEGMENTS}")
    return <Py_ssize_t> count


cdef inline void _validate_point(object point) except *:
    if not isinstance(point, (Vec2, Vec3)):
        raise TypeError(f"invalid point type: {type(point).__name__}")


cdef inline Vec3 _to_vec3(object point):
    cdef Vec3 result = Vec3()
    cdef Vec3 p3
    cdef Vec2 p2
    if isinstance(point, Vec3):
        p3 = <Vec3> point
        result.x = p3.x
        result.y = p3.y
        result.z = p3.z
    else:
        p2 = <Vec2> point
        result.x = p2.x
        result.y = p2.y
        result.z = 0.0
    return result


cdef class Bezier3P:
    """Implements an optimized quadratic Bézier curve with three control
    points.

    The curve starts at the first control point and ends at the third control
    point. The class accepts :class:`Vec2` and :class:`Vec3` objects as input
    and stores all control points as :class:`Vec3` objects. The class instances
    are immutable.

    Args:
        defpoints: sequence of exactly three control points as :class:`Vec2`
            or :class:`Vec3` objects.

    Raises:
        ValueError: `defpoints` does not contain exactly three points.
        TypeError: a control point is not a :class:`Vec2` or :class:`Vec3`
            object.

    """

    cdef:
        FastQuadCurve curve  # pyright: ignore
        readonly Vec3 start_point
        Vec3 cp1
        readonly Vec3 end_point

    def __cinit__(self, defpoints: Sequence[UVec]):
        cdef Py_ssize_t count = len(defpoints)
        if count != 3:
            raise ValueError("Three control points required.")
        p0, p1, p2 = defpoints
        cdef Vec3 v0, v1, v2
        _validate_point(p0)
        _validate_point(p1)
        _validate_point(p2)
        v0 = _to_vec3(p0)
        v1 = _to_vec3(p1)
        v2 = _to_vec3(p2)
        self.start_point = v0
        self.cp1 = v1
        self.end_point = v2
        self.curve = FastQuadCurve(v0, v1, v2)

    @property
    def control_points(self) -> tuple[Vec3, Vec3, Vec3]:
        """Control points as tuple of three :class:`Vec3` objects."""
        return self.start_point, self.cp1, self.end_point

    def __reduce__(self):
        return Bezier3P, (self.control_points,)

    def point(self, double t) -> Vec3:
        """Returns the curve point at parameter `t`.

        Args:
            t: curve parameter in the range [0, 1].

        Raises:
            TypeError: `t` is not a real number.
            ValueError: `t` is outside the range [0, 1].

        """
        if 0.0 <= t <= 1.0:
            if t == 0.0:
                return self.start_point
            if t == 1.0:
                return self.end_point
            return self.curve.point(t)
        else:
            raise ValueError("t not in range [0 to 1]")

    def tangent(self, double t) -> Vec3:
        """Returns the direction vector of the tangent at parameter `t`.

        Args:
            t: curve parameter in the range [0, 1].

        Raises:
            TypeError: `t` is not a real number.
            ValueError: `t` is outside the range [0, 1].

        """
        if 0.0 <= t <= 1.0:
            return self.curve.tangent(t)
        else:
            raise ValueError("t not in range [0 to 1]")

    def approximate(self, segments) -> list[Vec3]:
        """Returns an approximation of the curve as a list of vertices.

        The result contains `segments` + 1 :class:`Vec3` points.

        Args:
            segments: count of approximation segments in the range
                [1, 1000000].

        Returns:
            List of :class:`Vec3` points.

        Raises:
            TypeError: `segments` is not an integer.
            ValueError: `segments` is outside the range [1, 1000000].

        """
        cdef Py_ssize_t count = _as_segment_count(segments)
        cdef double delta_t = 1.0 / count
        cdef Py_ssize_t segment
        cdef list points = [self.start_point]

        for segment in range(1, count):
            points.append(self.curve.point(delta_t * segment))
        points.append(self.end_point)
        return points

    def flattening(self, double distance, segments = 4) -> list[Vec3]:
        """Returns an adaptive recursive flattening of the curve.

        The method subdivides each initial segment until the distance from the
        curve midpoint to the chord midpoint is less than `distance`. Monotone
        collinear segments are accepted without subdivision.

        A small `distance` can generate a very large output for untrusted input.
        The caller must limit `distance`, `segments` and the total curve size.

        Args:
            distance: maximum distance from the curve midpoint to the chord
                midpoint, must be a positive finite number.
            segments: minimum count of initial approximation segments in the
                range [1, 1000000].

        Returns:
            List of :class:`Vec3` points.

        Raises:
            TypeError: a numeric argument has an invalid type.
            ValueError: `distance` is not positive and finite, or `segments` is
                outside the range [1, 1000000].
            RecursionError: the subdivision depth exceeds the recursion limit.
                Check the input coordinates for very large or non-finite values.

        """
        if not isfinite(distance) or distance <= 0.0:
            raise ValueError("distance must be a positive finite number")
        cdef Py_ssize_t count = _as_segment_count(segments)
        cdef double dt = 1.0 / count
        cdef double t0 = 0.0, t1
        cdef _Flattening f = _Flattening(self, distance)
        cdef Vec3 local_start_point = self.curve.local_point(0.0)
        cdef Vec3 local_end_point
        while t0 < 1.0:
            t1 = t0 + dt
            if t1 <= t0:
                t1 = 1.0
            if isclose(t1, 1.0, REL_TOL, ABS_TOL):
                t1 = 1.0
                local_end_point = self.curve.local_point(1.0)
            else:
                local_end_point = self.curve.local_point(t1)
            f.reset_recursion_check()
            f.flatten(local_start_point, local_end_point, t0, t1)
            if f.has_recursion_error():
                raise RecursionError(
                    "Bezier3P flattening error, check for very large coordinates"
                )
            t0 = t1
            local_start_point = local_end_point
        return f.points

    def approximated_length(self, segments = 128) -> float:
        """Returns the estimated curve length as polyline approximation.

        Args:
            segments: count of approximation segments in the range
                [1, 1000000]. The default is 128.

        Returns:
            Estimated curve length.

        Raises:
            TypeError: `segments` is not an integer.
            ValueError: `segments` is outside the range [1, 1000000].

        """
        cdef Py_ssize_t count = _as_segment_count(segments)
        cdef double delta_t = 1.0 / count
        cdef double length = 0.0
        cdef Vec3 prev_point = self.curve.local_point(0.0)
        cdef Vec3 point
        cdef Py_ssize_t segment

        for segment in range(1, count):
            point = self.curve.local_point(delta_t * segment)
            length += v3_dist(prev_point, point)
            prev_point = point
        length += v3_dist(prev_point, self.curve.local_point(1.0))
        return length

    def reverse(self) -> Bezier3P:
        """Returns a new curve with the control points in reverse order."""
        return Bezier3P((self.end_point, self.cp1, self.start_point))

    def transform(self, Matrix44 m) -> Bezier3P:
        """Returns a new transformed curve as 3D curve.

        Args:
            m: 4x4 transformation matrix (:class:`~ezdxf.math.Matrix44`).

        Raises:
            TypeError: `m` is not a :class:`~ezdxf.math.Matrix44` object.

        """
        if not isinstance(m, Matrix44):
            raise TypeError("m must be a Matrix44 object")
        return Bezier3P(tuple(m.transform_vertices(self.control_points)))


cdef class _Flattening:
    cdef FastQuadCurve curve  # pyright: ignore
    cdef Vec3 curve_end_point
    cdef double distance
    cdef list points
    cdef int _recursion_level
    cdef int _recursion_error

    def __cinit__(self, Bezier3P curve, double distance):
        self.curve = curve.curve
        self.curve_end_point = curve.end_point
        self.distance = distance
        self.points = [curve.start_point]
        self._recursion_level = 0
        self._recursion_error = 0

    cdef bint has_recursion_error(self):
        return self._recursion_error != 0

    cdef void reset_recursion_check(self):
        self._recursion_level = 0
        self._recursion_error = 0

    cdef bint is_monotone_collinear(
        self, Vec3 start, Vec3 mid, Vec3 end
    ):
        cdef double dx = end.x - start.x
        cdef double dy = end.y - start.y
        cdef double dz = end.z - start.z
        cdef double chord_sqr = dx * dx + dy * dy + dz * dz
        if chord_sqr == 0.0:
            return False
        # The virtual control point of the quadratic segment at midpoint `mid`:
        cdef double rx = 2.0 * mid.x - 0.5 * (start.x + end.x) - start.x
        cdef double ry = 2.0 * mid.y - 0.5 * (start.y + end.y) - start.y
        cdef double rz = 2.0 * mid.z - 0.5 * (start.z + end.z) - start.z
        cdef double cx = dy * rz - dz * ry
        cdef double cy = dz * rx - dx * rz
        cdef double cz = dx * ry - dy * rx
        cdef double cross_sqr = cx * cx + cy * cy + cz * cz
        if cross_sqr > COLLINEAR_TOL_SQR * chord_sqr * (
            rx * rx + ry * ry + rz * rz
        ):
            return False
        cdef double mx = mid.x - start.x
        cdef double my = mid.y - start.y
        cdef double mz = mid.z - start.z
        cdef double mcx = dy * mz - dz * my
        cdef double mcy = dz * mx - dx * mz
        cdef double mcz = dx * my - dy * mx
        if mcx * mcx + mcy * mcy + mcz * mcz >= (
            self.distance * self.distance * chord_sqr
        ):
            return False
        cdef double projection = rx * dx + ry * dy + rz * dz
        return projection >= 0.0 and projection <= chord_sqr

    cdef void flatten(
        self,
        Vec3 start_point,
        Vec3 end_point,
        double start_t,
        double end_t
    ) except *:
        # Keep in sync with CPython implementation: ezdxf/math/_bezier_utils.py
        if self._recursion_error:
            return
        if self._recursion_level >= RECURSION_LIMIT:
            self._recursion_error = 1
            return
        self._recursion_level += 1
        cdef double mid_t = (start_t + end_t) * 0.5
        cdef Vec3 mid_point = self.curve.local_point(mid_t)
        cdef Vec3 chk_point = v3_lerp(start_point, end_point, 0.5)
        cdef double d = v3_dist(mid_point, chk_point)
        if d < self.distance or self.is_monotone_collinear(
            start_point, mid_point, end_point
        ):
            if end_t == 1.0:
                self.points.append(self.curve_end_point)
            else:
                self.points.append(self.curve.add_offset(end_point))
        else:
            self.flatten(start_point, mid_point, start_t, mid_t)
            if not self._recursion_error:
                self.flatten(mid_point, end_point, mid_t, end_t)
        self._recursion_level -= 1


cdef class FastQuadCurve:
    cdef:
        double[3] offset
        double[3] p1
        double[3] p2

    def __cinit__(self, Vec3 p0, Vec3 p1, Vec3 p2):
        self.offset[0] = p0.x
        self.offset[1] = p0.y
        self.offset[2] = p0.z

        # 1st control point (p0) is always (0, 0, 0)
        self.p1[0] = p1.x - p0.x
        self.p1[1] = p1.y - p0.y
        self.p1[2] = p1.z - p0.z

        self.p2[0] = p2.x - p0.x
        self.p2[1] = p2.y - p0.y
        self.p2[2] = p2.z - p0.z


    cdef Vec3 local_point(self, double t):
        # 1st control point (p0) is always (0, 0, 0)
        # => p0 * a is always (0, 0, 0)
        cdef:
            Vec3 result = Vec3()
            # double a = (1 - t) ** 2
            double b = 2.0 * t * (1.0 - t)
            double c = t * t

        iadd_mul(result, self.p1, b)
        iadd_mul(result, self.p2, c)

        return result

    cdef Vec3 add_offset(self, Vec3 local):
        cdef Vec3 result = Vec3()
        result.x = local.x + self.offset[0]
        result.y = local.y + self.offset[1]
        result.z = local.z + self.offset[2]
        return result

    cdef Vec3 point(self, double t):
        return self.add_offset(self.local_point(t))


    cdef Vec3 tangent(self, double t):
        # tangent vector is independent from offset location!
        cdef:
            Vec3 result = Vec3()
            # double a = -2 * (1 - t)
            double b = 2.0 - 4.0 * t
            double c = 2.0 * t

        iadd_mul(result, self.p1, b)
        iadd_mul(result, self.p2, c)

        return result


cdef void iadd_mul(Vec3 a, double[3] b, double c):
    a.x += b[0] * c
    a.y += b[1] * c
    a.z += b[2] * c
