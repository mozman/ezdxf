# Copyright (c) 2021-2026, Manfred Moitzi
# License: MIT License
# Pure Python implementation of the B-spline basis function.
from __future__ import annotations
from typing import Iterable, Sequence, Optional, Any
import math
import bisect
import operator

import numpy as np

# The pure Python implementation can't import from ._ctypes or ezdxf.math!
from ._vector import Vec3, NULLVEC, ABS_TOL, REL_TOL
from .linalg import binomial_coefficient
from .typesafe import as_float, as_float_list, as_float_tuple

__all__ = ["Basis", "Evaluator"]

MAX_SPLINE_ORDER = 12
_as_float = as_float


def _as_int(value: Any) -> int:
    """Converts `value` to an int by the :func:`operator.index` protocol."""
    return operator.index(value)


def _as_float_tuple(values: Iterable[Any]) -> tuple[float, ...]:
    """Converts an iterable of real numbers to a tuple of finite floats."""
    if isinstance(values, (str, bytes, bytearray, memoryview)):
        raise TypeError("invalid float sequence")
    return as_float_tuple(values)


def _validate_knots(knots: tuple[float, ...], order: int, count: int) -> None:
    """Validates monotonic knots, positive domain span and multiplicities."""
    previous = knots[0]
    for value in knots[1:]:
        if value < previous:
            raise ValueError("knots must be non-decreasing")
        previous = value
    if knots[count] <= knots[order - 1]:
        raise ValueError("knot vector must have a positive domain span")
    run_value = knots[0]
    run_count = 1
    for value in knots[1:]:
        if value == run_value:
            run_count += 1
        else:
            if run_count > order:
                raise ValueError("invalid knot multiplicity")
            run_value = value
            run_count = 1
    if run_count > order:
        raise ValueError("invalid knot multiplicity")


def _validate_parameters(t: Iterable[float]):
    """Validates a parameter iterable or ndarray before iteration."""
    if isinstance(t, np.ndarray):
        if not (
            np.issubdtype(t.dtype, np.floating) or np.issubdtype(t.dtype, np.integer)
        ):
            raise TypeError("parameters must contain real numbers")
        if t.ndim != 1:
            raise ValueError("parameters must be a 1D array")
        if not np.isfinite(t).all():
            raise ValueError("parameters must have finite real values")
        return t
    if isinstance(t, (str, bytes, bytearray, memoryview)):
        raise TypeError("invalid float sequence")
    return as_float_list(t)


class Basis:
    """Immutable B-spline basis function class.

    The class implements the algorithms A2.2 and A2.3 from "The NURBS Book"
    by Piegl and Tiller.

    Args:
        knots: iterable of knot values. The knot vector must contain
            `order` + `count` values.
        order: spline order in the range [2, 12].
        count: count of control points, at least 2.
        weights: optional iterable of weights. The weight vector must be empty
            or contain `count` values.

    Raises:
        TypeError: an argument has an invalid type.
        ValueError: an argument has an invalid value, a knot or weight is
            non-finite, the knot vector is not non-decreasing, has no positive
            domain span, or has an invalid knot multiplicity.

    """

    __slots__ = ("_knots", "_weights", "_order", "_count")

    def __init__(
        self,
        knots: Iterable[float],
        order: int,
        count: int,
        weights: Optional[Sequence[float]] = None,
    ):
        order = _as_int(order)
        count = _as_int(count)
        if order < 2 or order > MAX_SPLINE_ORDER:
            raise ValueError("invalid order")
        if count < 2:
            raise ValueError("invalid count")
        if weights is None:
            weights_tuple: tuple[float, ...] = tuple()
        else:
            weights_tuple = _as_float_tuple(weights)
        if len(weights_tuple) != 0 and len(weights_tuple) != count:
            raise ValueError("invalid weight count")
        knots_tuple = _as_float_tuple(knots)
        if len(knots_tuple) != order + count:
            raise ValueError("invalid knot count")
        _validate_knots(knots_tuple, order, count)
        self._knots = knots_tuple
        self._weights = weights_tuple
        self._order = order
        self._count = count

    @property
    def max_t(self) -> float:
        """Returns the largest knot value."""
        return self._knots[-1]

    @property
    def order(self) -> int:
        """Returns the spline order (degree + 1)."""
        return self._order

    @property
    def degree(self) -> int:
        """Returns the spline degree (order - 1)."""
        return self._order - 1

    @property
    def count(self) -> int:
        """Returns the count of control points (n + 1 in text book notation)."""
        return self._count

    @property
    def knots(self) -> tuple[float, ...]:
        """Returns the knot vector as tuple of floats."""
        return self._knots

    @property
    def weights(self) -> tuple[float, ...]:
        """Returns the weight vector as tuple of floats, or an empty tuple."""
        return self._weights

    @property
    def is_rational(self) -> bool:
        """Returns ``True`` if the curve is a rational B-spline."""
        return bool(self._weights)

    def basis_vector(self, t: float) -> list[float]:
        """Returns the expanded basis vector for parameter `t`.

        Args:
            t: curve parameter.

        Returns:
            List of `count` floats.

        Raises:
            TypeError: `t` is not a real number.
            ValueError: `t` is non-finite.

        """
        t = _as_float(t)
        span = self._find_span(t)
        p = self._order - 1
        front = span - p
        back = self._count - span - 1
        basis = self._basis_funcs(span, t)
        result = [0.0] * front + basis + [0.0] * back
        if len(result) != self._count:
            raise RuntimeError("invalid basis vector length")
        return result

    def find_span(self, u: float) -> int:
        """Returns the knot span index for parameter `u`.

        Parameters outside the knot domain return the first or last span. The
        result is in the range [degree, count - 1].

        Args:
            u: curve parameter.

        Returns:
            Knot span index.

        Raises:
            TypeError: `u` is not a real number.
            ValueError: `u` is non-finite.

        """
        # Linear search is more reliable than binary search of the Algorithm A2.1
        # from The NURBS Book by Piegl & Tiller.
        u = _as_float(u)
        return self._find_span(u)

    def _find_span(self, u: float) -> int:
        knots = self._knots
        count = self._count  # text book: n+1
        p = self._order - 1
        if u >= knots[count]:  # special case
            return count - 1  # n
        # common clamped spline:
        if knots[p] == 0.0:  # use binary search
            # This is fast and works most of the time,
            # but Test 621 : test_weired_closed_spline()
            # goes into an infinity loop, because of
            # a weird knot configuration.
            span = bisect.bisect_right(knots, u, p, count) - 1
        else:  # use linear search
            span = 0
            while span < count and knots[span] <= u:
                span += 1
            span -= 1
        if span < p:
            span = p
        if span >= count:
            span = count - 1
        return span

    def basis_funcs(self, span: int, u: float) -> list[float]:
        """Returns the non-zero basis functions for `span` at parameter `u`.

        Args:
            span: knot span index in the range [degree, count - 1].
            u: curve parameter.

        Returns:
            List of `order` floats.

        Raises:
            TypeError: an argument has an invalid type.
            ValueError: `u` is non-finite or `span` is outside the valid
                range.

        """
        # Source: The NURBS Book: Algorithm A2.2
        span = _as_int(span)
        u = _as_float(u)
        order = self._order
        p = order - 1
        if span < p or span >= self._count:
            raise ValueError("invalid span")
        return self._basis_funcs(span, u)

    def _basis_funcs(self, span: int, u: float) -> list[float]:
        order = self._order
        knots = self._knots
        N = [0.0] * order
        left = list(N)
        right = list(N)
        N[0] = 1.0
        for j in range(1, order):
            left[j] = u - knots[max(0, span + 1 - j)]
            right[j] = knots[span + j] - u
            saved = 0.0
            for r in range(j):
                temp = N[r] / (right[r + 1] + left[j - r])
                N[r] = saved + right[r + 1] * temp
                saved = left[j - r] * temp
            N[j] = saved
        if self.is_rational:
            return self._span_weighting(N, span)
        return N

    def span_weighting(self, nbasis: list[float], span: int) -> list[float]:
        """Returns the weighted basis functions for `span`.

        Args:
            nbasis: non-zero basis functions for `span`.
            span: knot span index in the range [degree, count - 1].

        Returns:
            List of weighted basis functions.

        Raises:
            TypeError: `span` is not an integer.
            ValueError: `span` is outside the valid range, the basis has no
                weights, the basis function count is invalid, or the weighted
                sum is non-finite or zero.

        """
        span = _as_int(span)
        if span < self._order - 1 or span >= self._count:
            raise ValueError("invalid span")
        return self._span_weighting(nbasis, span)

    def _span_weighting(self, nbasis: list[float], span: int) -> list[float]:
        if not self._weights:
            raise ValueError("basis has no weights")
        size = len(nbasis)
        weights = self._weights[span - self._order + 1 : span + 1]
        if len(weights) != size:
            raise ValueError("invalid basis function count")

        max_abs_weight = max(abs(w) for w in weights)
        if not math.isfinite(max_abs_weight):
            raise ValueError("weighted basis sum is not finite")
        if max_abs_weight == 0.0:
            raise ValueError("weighted basis sum must not be zero")
        products = [nb * (w / max_abs_weight) for nb, w in zip(nbasis, weights)]
        if any(not math.isfinite(value) for value in products):
            raise ValueError("weighted basis sum is not finite")
        s = sum(products)
        if not math.isfinite(s):
            raise ValueError("weighted basis sum is not finite")
        if s == 0.0:
            raise ValueError("weighted basis sum must not be zero")
        return [value / s for value in products]

    def basis_funcs_derivatives(
        self, span: int, u: float, n: int = 1
    ) -> list[list[float]]:
        """Returns the derivatives of the basis functions for `span`.

        Args:
            span: knot span index in the range [degree, count - 1].
            u: curve parameter.
            n: highest derivative order in the range [0, degree]. Values
                greater than `degree` are clamped to `degree`. The default is
                1.

        Returns:
            List of derivative rows up to the clamped order, each row
            contains `order` floats.

        Raises:
            TypeError: an argument has an invalid type.
            ValueError: `u` is non-finite, `span` is outside the valid range,
                or `n` is negative.

        """
        # Source: The NURBS Book: Algorithm A2.3
        span = _as_int(span)
        u = _as_float(u)
        n = _as_int(n)
        order = self._order
        p = order - 1
        if span < p or span >= self._count:
            raise ValueError("invalid span")
        if n < 0:
            raise ValueError("n must be >= 0")
        n = min(n, p)
        return self._basis_funcs_derivatives(span, u, n)

    def _basis_funcs_derivatives(
        self, span: int, u: float, n: int
    ) -> list[list[float]]:
        order = self._order
        p = order - 1
        knots = self._knots
        left = [1.0] * order
        right = [1.0] * order
        ndu = [[1.0] * order for _ in range(order)]

        for j in range(1, order):
            left[j] = u - knots[max(0, span + 1 - j)]
            right[j] = knots[span + j] - u
            saved = 0.0
            for r in range(j):
                # lower triangle
                ndu[j][r] = right[r + 1] + left[j - r]
                temp = ndu[r][j - 1] / ndu[j][r]
                # upper triangle
                ndu[r][j] = saved + (right[r + 1] * temp)
                saved = left[j - r] * temp
            ndu[j][j] = saved

        # load the basis_vector functions
        derivatives = [[0.0] * order for _ in range(order)]
        for j in range(order):
            derivatives[0][j] = ndu[j][p]

        # loop over function index
        a = [[1.0] * order, [1.0] * order]
        for r in range(order):
            s1 = 0
            s2 = 1
            # alternate rows in array a
            a[0][0] = 1.0

            # loop to compute kth derivative
            for k in range(1, n + 1):
                d = 0.0
                rk = r - k
                pk = p - k
                if r >= k:
                    a[s2][0] = a[s1][0] / ndu[pk + 1][rk]
                    d = a[s2][0] * ndu[rk][pk]
                if rk >= -1:
                    j1 = 1
                else:
                    j1 = -rk
                if (r - 1) <= pk:
                    j2 = k - 1
                else:
                    j2 = p - r
                for j in range(j1, j2 + 1):
                    a[s2][j] = (a[s1][j] - a[s1][j - 1]) / ndu[pk + 1][rk + j]
                    d += a[s2][j] * ndu[rk + j][pk]
                if r <= pk:
                    a[s2][k] = -a[s1][k - 1] / ndu[pk + 1][r]
                    d += a[s2][k] * ndu[r][pk]
                derivatives[k][r] = d

                # Switch rows
                s1, s2 = s2, s1

        # Multiply through by the correct factors
        factor: float = p
        for k in range(1, n + 1):
            for j in range(order):
                derivatives[k][j] *= factor
            factor *= p - k
        return derivatives[: n + 1]


class Evaluator:
    """B-spline curve point and derivative evaluator.

    Args:
        basis: :class:`Basis` object of the B-spline.
        control_points: sequence of `basis.count` control points as
            :class:`Vec3` compatible objects. Foreign vector types are
            converted into :class:`Vec3` objects.

    Raises:
        TypeError: an argument has an invalid type.
        ValueError: the control point count does not match `basis.count` or a
            control point is non-finite.

    """

    __slots__ = ["_basis", "_control_points"]

    def __init__(self, basis: Basis, control_points: Sequence[Vec3]):
        if not isinstance(basis, Basis):
            raise TypeError("basis must be a Basis object")
        points: Sequence[Vec3]
        if type(control_points) is tuple and all(
            type(point) is Vec3 for point in control_points
        ):
            points = control_points
        else:
            points = Vec3.tuple(control_points)
        if len(points) != basis.count:
            raise ValueError("invalid control point count")
        if not all(point.is_finite for point in points):
            raise ValueError("control points must have finite coordinates")
        self._basis = basis
        self._control_points = points

    def point(self, u: float) -> Vec3:
        """Returns the curve point at parameter `u`.

        Args:
            u: curve parameter.

        Returns:
            Point as :class:`Vec3` object.

        Raises:
            TypeError: `u` is not a real number.
            ValueError: `u` is non-finite.

        """
        # Source: The NURBS Book: Algorithm A3.1
        return self._point(_as_float(u))

    def _point(self, u: float) -> Vec3:
        basis = self._basis
        control_points = self._control_points
        if math.isclose(u, basis.max_t, rel_tol=REL_TOL, abs_tol=ABS_TOL):
            u = basis.max_t

        p = basis.degree
        span = basis._find_span(u)
        N = basis._basis_funcs(span, u)
        return Vec3.sum(N[i] * control_points[span - p + i] for i in range(p + 1))

    def points(self, t: Iterable[float]) -> Iterable[Vec3]:
        """Yields curve points for parameter vector `t`.

        The function validates all parameters before the first point is
        yielded.

        Args:
            t: iterable of finite curve parameters.

        Returns:
            Iterator of :class:`Vec3` objects.

        Raises:
            TypeError: `t` is not an iterable of real numbers
            ValueError: a parameter is non-finite

        """
        params = _validate_parameters(t)
        if isinstance(params, np.ndarray):
            return (self._point(float(u)) for u in params)
        return (self._point(u) for u in params)

    def derivative(self, u: float, n: int = 1) -> list[Vec3]:
        """Returns the point and derivatives up to order `n` at parameter `u`.

        Derivative orders greater than the curve degree are clamped to the
        curve degree.

        Args:
            u: curve parameter.
            n: highest derivative order, must be >= 0. The default is 1.

        Returns:
            List of `n` + 1 :class:`Vec3` objects after clamping `n` to the
            curve degree.

        Raises:
            TypeError: an argument has an invalid type.
            ValueError: `u` is non-finite, `n` is negative, or a rational
                weighted sum is non-finite or zero.

        """
        # Source: The NURBS Book: Algorithm A3.2
        u = _as_float(u)
        n = _as_int(n)
        if n < 0:
            raise ValueError("n must be >= 0")
        return self._derivative(u, min(n, self._basis.degree))

    def _derivative(self, u: float, n: int) -> list[Vec3]:
        basis = self._basis
        control_points = self._control_points
        if math.isclose(u, basis.max_t, rel_tol=REL_TOL, abs_tol=ABS_TOL):
            u = basis.max_t

        p = basis.degree
        span = basis._find_span(u)
        basis_funcs_ders = basis._basis_funcs_derivatives(span, u, n)
        if basis.is_rational:
            # Homogeneous point representation required:
            # (x*w, y*w, z*w, w)
            weights = basis.weights
            active_weights = weights[span - p : span + 1]
            max_abs_weight = max(abs(w) for w in active_weights)
            if not math.isfinite(max_abs_weight):
                raise ValueError("weighted basis sum is not finite")
            if max_abs_weight == 0.0:
                raise ValueError("weighted basis sum must not be zero")
            normalized_weights = [weight / max_abs_weight for weight in active_weights]
            CKw: list[Vec3] = []
            wders: list[float] = []
            for k in range(n + 1):
                v = NULLVEC
                wder = 0.0
                for j in range(p + 1):
                    index = span - p + j
                    bas_func_weight = basis_funcs_ders[k][j] * normalized_weights[j]
                    if not math.isfinite(bas_func_weight):
                        raise ValueError("weighted basis sum is not finite")
                    v += control_points[index] * bas_func_weight
                    wder += bas_func_weight
                if not v.is_finite or not math.isfinite(wder):
                    raise ValueError("weighted basis sum is not finite")
                CKw.append(v)
                wders.append(wder)
            if wders[0] == 0.0:
                raise ValueError("weighted basis sum must not be zero")

            # Source: The NURBS Book: Algorithm A4.2
            CK: list[Vec3] = []
            for k in range(n + 1):
                v = CKw[k]
                for i in range(1, k + 1):
                    coefficient = binomial_coefficient(k, i) * wders[i]
                    if not math.isfinite(coefficient):
                        raise ValueError("weighted basis sum is not finite")
                    v -= coefficient * CK[k - i]
                v = v / wders[0]
                if not v.is_finite:
                    raise ValueError("derivative is not finite")
                CK.append(v)
        else:
            CK = [
                Vec3.sum(
                    basis_funcs_ders[k][j] * control_points[span - p + j]
                    for j in range(p + 1)
                )
                for k in range(n + 1)
            ]
        return CK

    def derivatives(self, t: Iterable[float], n: int = 1) -> Iterable[list[Vec3]]:
        """Yields the point and derivatives for parameter vector `t`.

        Derivative orders greater than the curve degree are clamped to the
        curve degree. The function validates all parameters before the first
        result is yielded.

        Args:
            t: iterable of finite curve parameters.
            n: highest derivative order, must be >= 0. The default is 1.

        Returns:
            Iterator of lists with `n` + 1 :class:`Vec3` objects.

        Raises:
            TypeError: an argument has an invalid type.
            ValueError: `n` is negative or a parameter is non-finite.

        """
        n = _as_int(n)
        if n < 0:
            raise ValueError("n must be >= 0")
        n = min(n, self._basis.degree)
        params = _validate_parameters(t)
        if isinstance(params, np.ndarray):
            return (self._derivative(float(u), n) for u in params)
        return (self._derivative(u, n) for u in params)
