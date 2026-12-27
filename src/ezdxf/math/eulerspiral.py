# Copyright (c) 2010-2026, Manfred Moitzi
# License: MIT License
"""Euler spiral (clothoid) curve tools."""
from __future__ import annotations
import math
import operator
from typing import Any, Iterable

from ezdxf.math import Vec3
from ezdxf.math.bspline import global_bspline_interpolation, BSpline
from .typesafe import as_float

__all__ = ["EulerSpiral"]

_SQRT_PI_OVER_2 = math.sqrt(math.pi) / 2.0
_SERIES_LIMIT = 6.5
_ASYMPTOTIC_LIMIT_Q = 1e16
_MAX_SERIES_TERMS = 400
_MAX_ASYMPTOTIC_TERMS = 512


def _as_int(value: Any, name: str) -> int:
    if isinstance(value, bool):
        raise TypeError(f"{name} must be an integer")
    try:
        return operator.index(value)
    except TypeError:
        raise TypeError(f"{name} must be an integer") from None


def _validate_curvature(curvature: Any) -> float:
    value = as_float(curvature, "curvature")
    if value <= 0.0:
        raise ValueError("curvature must be greater than 0")
    return value


def _validate_segments(segments: Any) -> int:
    count = _as_int(segments, "segments")
    if count < 1:
        raise ValueError("segments must be >= 1")
    return count


def _validate_degree(degree: Any) -> int:
    value = _as_int(degree, "degree")
    if value < 1 or value > 11:
        raise ValueError("degree must be in the range [1, 11]")
    return value


def _params(length: float, segments: int) -> Iterable[float]:
    for index in range(segments):
        yield length * (index / segments)
    yield length


def _fresnel_series(q: float) -> tuple[float, float]:
    """Return the dimensionless Fresnel integrals C(q) and S(q)."""
    q2 = q * q
    q4 = q2 * q2
    x_term = q
    y_term = q * q2 / 6.0
    x_sum = x_term
    y_sum = y_term
    for k in range(1, _MAX_SERIES_TERMS):
        x_term *= -q4 * (4 * k - 3) / (4.0 * (2 * k) * (2 * k - 1) * (4 * k + 1))
        y_term *= -q4 * (4 * k - 1) / (4.0 * (2 * k + 1) * (2 * k) * (4 * k + 3))
        next_x = x_sum + x_term
        next_y = y_sum + y_term
        if next_x == x_sum and next_y == y_sum:
            break
        x_sum = next_x
        y_sum = next_y
    return x_sum, y_sum


def _fresnel_asymptotic(q: float) -> tuple[float, float]:
    """Return the dimensionless Fresnel integrals C(q) and S(q)."""
    if q > _ASYMPTOTIC_LIMIT_Q:
        return _SQRT_PI_OVER_2, _SQRT_PI_OVER_2
    theta = 0.5 * q * q
    cos_theta = math.cos(theta)
    sin_theta = math.sin(theta)
    coefficient_real = 0.0
    coefficient_imag = 1.0
    sum_real = 0.0
    sum_imag = 0.0
    q_power = 1.0 / q
    inv_q2 = q_power * q_power
    previous_magnitude = math.inf
    for k in range(_MAX_ASYMPTOTIC_TERMS):
        term_real = coefficient_real * q_power
        term_imag = coefficient_imag * q_power
        magnitude = max(abs(term_real), abs(term_imag))
        if k > 0 and magnitude >= previous_magnitude:
            break
        sum_real += term_real
        sum_imag += term_imag
        if magnitude <= 1e-17:
            break
        previous_magnitude = magnitude
        factor = 2 * k + 1
        coefficient_real, coefficient_imag = (
            factor * coefficient_imag,
            -factor * coefficient_real,
        )
        q_power *= inv_q2
    tail_real = cos_theta * sum_real - sin_theta * sum_imag
    tail_imag = cos_theta * sum_imag + sin_theta * sum_real
    return _SQRT_PI_OVER_2 - tail_real, _SQRT_PI_OVER_2 - tail_imag


def _point_positive(t: float, curvature: float) -> Vec3:
    if t == 0.0:
        return Vec3(0.0, 0.0)
    q = t / curvature
    if q == 0.0:
        # t / curvature underflowed; the y-axis offset is below float range.
        return Vec3(t, 0.0)
    if math.isinf(q):
        limit = curvature * _SQRT_PI_OVER_2
        return Vec3(limit, limit)
    if q < 0.1:
        q2 = q * q
        q4 = q2 * q2
        q8 = q4 * q4
        x_factor = 1.0 - q4 / 40.0 + q8 / 3456.0 - q8 * q4 / 599040.0
        y = (t * q) * q / 6.0
        y *= 1.0 - q4 / 56.0 + q8 / 7040.0
        return Vec3(t * x_factor, y)
    if q <= _SERIES_LIMIT:
        x_dimless, y_dimless = _fresnel_series(q)
        return Vec3(t * (x_dimless / q), t * (y_dimless / q))
    x_dimless, y_dimless = _fresnel_asymptotic(q)
    return Vec3(curvature * x_dimless, curvature * y_dimless)


def _radius(t: float, curvature: float) -> float:
    if t == 0.0:
        return math.inf
    return curvature * (curvature / t)


def _tangent(t: float, curvature: float) -> Vec3:
    q = t / curvature
    angle = 0.5 * q * q
    if not math.isfinite(angle):
        raise ValueError("tangent angle is not finite")
    return Vec3.from_angle(angle)


def _approximate(length: float, segments: int, curvature: float) -> Iterable[Vec3]:
    for t in _params(length, segments):
        yield _point_positive(t, curvature)


class EulerSpiral:
    """Represent an Euler spiral (clothoid) as a parametric curve.

    The curve starts at the origin ``(0, 0)``. The `curvature` argument is the
    clothoid scale parameter ``A``. The radius of curvature at arc length `t`
    is ``A**2 / t`` for ``t > 0``. Typical civil engineering transition curves
    have lengths and radii between millimetres and a few kilometres and use an
    ``A`` value between one third and one times the end radius.

    The implementation evaluates the dimensionless parameter ``q = t / A``.
    It uses a convergent series for moderate ``abs(q)`` and an asymptotic
    expansion for large ``abs(q)``. The results are independent of the drawing
    unit scale for finite `curvature` and `t`. For very large ``abs(q)``, the
    point approaches the Fresnel limit and the tangent phase loses precision.

    Args:
        curvature: clothoid scale parameter ``A`` as a finite value greater
            than 0

    Raises:
        TypeError: if `curvature` is not a real number
        ValueError: if `curvature` is NaN, infinite or not greater than 0

    Attributes:
        curvature: clothoid scale parameter ``A``

    """

    def __init__(self, curvature: float = 1.0):
        self.curvature = _validate_curvature(curvature)

    def _scale(self) -> float:
        return _validate_curvature(self.curvature)

    def radius(self, t: float) -> float:
        """Return the radius of curvature at arc length `t`.

        The radius is ``A**2 / t``. The radius is infinite at ``t = 0``.

        Args:
            t: arc length along the spiral as a finite non-negative value

        Returns:
            radius of curvature as a float, or ``math.inf`` at ``t = 0``

        Raises:
            TypeError: if `t` is not a real number
            ValueError: if `t` is NaN, infinite or negative

        """
        t = as_float(t, "t")
        if t < 0.0:
            raise ValueError("t must be non-negative")
        return _radius(t, self._scale())

    def tangent(self, t: float) -> Vec3:
        """Return the unit tangent vector at arc length `t`.

        Args:
            t: signed arc length along the spiral as a finite value

        Returns:
            unit tangent as :class:`Vec3` object

        Raises:
            TypeError: if `t` is not a real number
            ValueError: if `t` is NaN or infinite, or the tangent angle cannot
                be represented as a finite float

        """
        t = as_float(t, "t")
        return _tangent(t, self._scale())

    def distance(self, radius: float) -> float:
        """Return the arc length from the origin for `radius`.

        Args:
            radius: radius of curvature as a finite value greater than 0

        Returns:
            arc length from the origin as a float

        Raises:
            TypeError: if `radius` is not a real number
            ValueError: if `radius` is NaN, infinite or not greater than 0

        """
        radius = as_float(radius, "radius")
        if radius <= 0.0:
            raise ValueError("radius must be greater than 0")
        curvature = self._scale()
        return curvature * (curvature / radius)

    def point(self, t: float) -> Vec3:
        """Return the point on the spiral at arc length `t`.

        The method preserves odd symmetry, so ``point(-t) == -point(t)``.

        Args:
            t: signed arc length along the spiral as a finite value

        Returns:
            point as :class:`Vec3` object

        Raises:
            TypeError: if `t` is not a real number
            ValueError: if `t` is NaN or infinite

        """
        t = as_float(t, "t")
        curvature = self._scale()
        if t < 0.0:
            return -_point_positive(-t, curvature)
        return _point_positive(t, curvature)

    def approximate(self, length: float, segments: int) -> Iterable[Vec3]:
        """Approximate the spiral of `length` with line segments.

        The method returns `segments` + 1 vertices as :class:`Vec3` objects.
        The first vertex is the origin and the last vertex is at `length`.
        The method validates all arguments when called.

        Args:
            length: arc length of the curve as a finite non-negative value
            segments: count of line segments as an integer not less than 1

        Returns:
            iterable of :class:`Vec3` objects

        Raises:
            TypeError: if `length` is not a real number, or `segments` is not
                an integer
            ValueError: if `length` is NaN, infinite or negative, or `segments`
                is less than 1

        """
        length = as_float(length, "length")
        if length < 0.0:
            raise ValueError("length must be non-negative")
        segments = _validate_segments(segments)
        return _approximate(length, segments, self._scale())

    def circle_center(self, t: float) -> Vec3:
        """Return the circle center at arc length `t`.

        The circle center is not defined at ``t = 0`` because the radius of
        curvature is infinite. The method requires ``t > 0``.

        Args:
            t: arc length along the spiral as a finite value greater than 0

        Returns:
            circle center as :class:`Vec3` object

        Raises:
            TypeError: if `t` is not a real number
            ValueError: if `t` is NaN, infinite or not greater than 0, or the
                circle center is not finite

        """
        t = as_float(t, "t")
        if t <= 0.0:
            raise ValueError("t must be greater than 0")
        curvature = self._scale()
        point = _point_positive(t, curvature)
        radius = _radius(t, curvature)
        center = point + _tangent(t, curvature).orthogonal() * radius
        if not center.is_finite:
            raise ValueError("circle center is not finite")
        return center

    def bspline(
        self,
        length: float,
        segments: int = 10,
        degree: int = 3,
        method: str = "uniform",
    ) -> BSpline:
        """Approximate the spiral as a B-spline.

        Args:
            length: arc length of the spiral as a finite value greater than 0
            segments: count of line segments used to create the fit points as
                an integer not less than 1
            degree: degree of the B-spline in the range [1, 11]
            method: calculation method for the parameter vector t

        Returns:
            :class:`BSpline`

        Raises:
            TypeError: if an argument has an invalid type
            ValueError: if an argument has an invalid value, or the fit points
                are not sufficient for the B-spline degree

        """
        length = as_float(length, "length")
        if length <= 0.0:
            raise ValueError("length must be greater than 0")
        segments = _validate_segments(segments)
        degree = _validate_degree(degree)
        curvature = self._scale()
        fit_points: list[Vec3] = []
        derivatives: list[Vec3] = []
        for t in _params(length, segments):
            fit_points.append(_point_positive(t, curvature))
            # Scaling derivatives by curve length is suggested by Piegl & Tiller.
            derivatives.append(_tangent(t, curvature) * length)
        spline = global_bspline_interpolation(
            fit_points, degree, method=method, tangents=derivatives
        )
        return BSpline(
            spline.control_points,
            spline.order,
            # Scale knot values to length:
            [v * length for v in spline.knots()],
        )
