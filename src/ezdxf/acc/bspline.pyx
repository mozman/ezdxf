# cython: language_level=3
# Copyright (c) 2021-2026, Manfred Moitzi
# License: MIT License
from typing import Iterable, Sequence, Iterator
import cython
import operator
from cpython.mem cimport PyMem_Malloc, PyMem_Free
from libc.limits cimport INT_MAX
from .vector cimport Vec3, isclose, v3_mul, v3_sub

__all__ = ['Basis', 'Evaluator']

cdef extern from "constants.h":
    const double ABS_TOL
    const double REL_TOL
    const int MAX_SPLINE_ORDER

# factorial from 0 to 18
cdef double[19] FACTORIAL = [
    1., 1., 2., 6., 24., 120., 720., 5040., 40320., 362880., 3628800.,
    39916800., 479001600., 6227020800., 87178291200., 1307674368000.,
    20922789888000., 355687428096000., 6402373705728000.
]


cdef double _as_float(object value) except *:
    cdef type value_type
    if type(value) is float:
        return <double> value
    value_type = type(value)
    if not (hasattr(value_type, "__float__") or hasattr(value_type, "__index__")):
        raise TypeError(f"must be real number, not {value_type.__name__}")
    return <double> value


cdef object _as_int(object value):
    return operator.index(value)


cdef tuple _as_float_tuple(object values):
    if isinstance(values, (str, bytes, bytearray, memoryview)):
        raise TypeError("invalid float sequence")
    cdef list result = []
    cdef double value
    for item in values:
        value = _as_float(item)
        result.append(value)
    return tuple(result)


@cython.cdivision(True)
cdef double binomial_coefficient(int k, int i) except? -1:
    if k < 0 or k > 18 or i < 0:
        raise ValueError("invalid binomial coefficient")
    if i > k:
        return 0.0
    cdef double k_fact = FACTORIAL[k]
    cdef double i_fact = FACTORIAL[i]
    cdef double k_i_fact = FACTORIAL[k - i]
    return k_fact / (k_i_fact * i_fact)


@cython.boundscheck(False)
cdef int bisect_right(double *a, double x, int lo, int hi):
    cdef int mid
    while lo < hi:
        mid = (lo + hi) // 2
        if x < a[mid]:
            hi = mid
        else:
            lo = mid + 1
    return lo


cdef reset_double_array(double *a, int count, double value):
    cdef int i
    for i in range(count):
        a[i] = value


cdef class Basis:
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
        ValueError: `order`, `count`, the weight count, or the knot count is
            invalid.

    """
    # public:
    cdef readonly int order
    cdef readonly int count
    cdef readonly double max_t
    cdef tuple weights_  # public attribute for Cython Evaluator
    # private:
    cdef tuple knots_
    cdef double *_knots
    cdef int knot_count

    def __cinit__(
            self, knots: Iterable[float],
            object order,
            object count,
            weights: Sequence[float] = None
        ):
        order = _as_int(order)
        count = _as_int(count)
        if order < 2 or order > MAX_SPLINE_ORDER:
            raise ValueError('invalid order')
        if count < 2:
            raise ValueError('invalid count')
        if weights is None:
            self.weights_ = tuple()
        else:
            self.weights_ = _as_float_tuple(weights)

        cdef Py_ssize_t i = len(self.weights_)
        if i != 0 and i != count:
            raise ValueError('invalid weight count')

        self.knots_ = _as_float_tuple(knots)
        if len(self.knots_) != order + count:
            raise ValueError('invalid knot count')
        if order + count > INT_MAX:
            raise ValueError('invalid knot count')

        self.order = <int> order
        self.count = <int> count
        self.knot_count = self.order + self.count
        self._knots = <double *> PyMem_Malloc(self.knot_count * sizeof(double))
        if self._knots == NULL:
            raise MemoryError("memory allocation failed")
        for i in range(self.knot_count):
            self._knots[i] = <double> self.knots_[i]
        self.max_t = self._knots[self.knot_count - 1]

    def __dealloc__(self):
        PyMem_Free(self._knots)

    @property
    def degree(self) -> int:
        """Returns the spline degree (order - 1)."""
        return self.order - 1

    @property
    def knots(self) -> tuple[float, ...]:
        """Returns the knot vector as tuple of floats."""
        return self.knots_

    @property
    def weights(self) -> tuple[float, ...]:
        """Returns the weight vector as tuple of floats, or an empty tuple."""
        return self.weights_

    @property
    def is_rational(self) -> bool:
        """Returns ``True`` if the curve is a rational B-spline."""
        return bool(self.weights_)

    cpdef list basis_vector(self, double t):
        """Returns the expanded basis vector for parameter `t`.

        Args:
            t: curve parameter.

        Returns:
            List of `count` floats.

        Raises:
            TypeError: `t` is not a real number.

        """
        cdef int span = self.find_span(t)
        cdef int p = self.order - 1
        cdef int front = span - p
        cdef int back = self.count - span - 1
        cdef list result = [0.0] * front
        result.extend(self._basis_funcs(span, t))
        if back > 0:
            result.extend([0.0] * back)
        assert len(result) == self.count
        return result

    cpdef int find_span(self, double u):
        """Returns the knot span index for parameter `u`.

        Parameters outside the knot domain return the first or last span. The
        result is in the range [degree, count - 1].

        Args:
            u: curve parameter.

        Returns:
            Knot span index.

        Raises:
            TypeError: `u` is not a real number.

        """
        # Linear search is more reliable than binary search of the Algorithm A2.1
        # from The NURBS Book by Piegl & Tiller.
        cdef double *knots = self._knots
        cdef int count = self.count  # text book: n+1
        cdef int p = self.order - 1
        cdef int span
        if u >= knots[count]:  # special case
            return count - 1

        # common clamped spline:
        if knots[p] == 0.0:  # use binary search
            # This is fast and works most of the time,
            # but Test 621 : test_weired_closed_spline()
            # goes into an infinity loop, because of
            # a weird knot configuration.
            span = bisect_right(knots, u, p, count) - 1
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

    cpdef list basis_funcs(self, object span, double u):
        """Returns the non-zero basis functions for `span` at parameter `u`.

        Args:
            span: knot span index in the range [degree, count - 1].
            u: curve parameter.

        Returns:
            List of `order` floats.

        Raises:
            TypeError: an argument has an invalid type.
            ValueError: `span` is outside the valid range.

        """
        # Source: The NURBS Book: Algorithm A2.2
        cdef int p = self.order - 1
        cdef int span_index
        span = _as_int(span)
        if span < p or span >= self.count:
            raise ValueError("invalid span")
        span_index = <int> span
        return self._basis_funcs(span_index, u)

    cdef list _basis_funcs(self, int span_index, double u):
        cdef int order = self.order
        cdef double *knots = self._knots
        cdef double[MAX_SPLINE_ORDER] N, left, right  # pyright: ignore
        cdef list result
        cdef int j, r, i1
        cdef double temp, saved, temp_r, temp_l
        reset_double_array(N, order, 0.0)
        reset_double_array(left, order, 0.0)
        reset_double_array(right, order, 0.0)

        N[0] = 1.0
        for j in range(1, order):
            i1 = span_index + 1 - j
            if i1 < 0:
                i1 = 0
            left[j] = u - knots[i1]
            right[j] = knots[span_index + j] - u
            saved = 0.0
            for r in range(j):
                temp_r = right[r + 1]
                temp_l = left[j - r]
                temp = N[r] / (temp_r + temp_l)
                N[r] = saved + temp_r * temp
                saved = temp_l * temp
            N[j] = saved
        result = [x for x in N[:order]]
        if self.is_rational:
            return self._span_weighting(result, span_index)
        else:
            return result

    cpdef list span_weighting(self, nbasis: list[float], object span):
        """Returns the weighted basis functions for `span`.

        Args:
            nbasis: non-zero basis functions for `span`.
            span: knot span index in the range [degree, count - 1].

        Returns:
            List of weighted basis functions.

        Raises:
            TypeError: `span` is not an integer.
            ValueError: `span` is outside the valid range.

        """
        cdef int degree = self.order - 1
        cdef int span_index
        span = _as_int(span)
        if span < degree or span >= self.count:
            raise ValueError("invalid span")
        span_index = <int> span
        return self._span_weighting(nbasis, span_index)

    cdef list _span_weighting(self, list nbasis, int span_index):
        cdef list products
        products = [
            nb * w for nb, w in zip(
                nbasis,
                self.weights_[span_index - self.order + 1: span_index + 1]
            )
        ]
        if len(products) != len(nbasis):
            return nbasis
        s = sum(products)
        if s != 0:
            return [value / s for value in products]
        else:
            return nbasis

    cpdef list basis_funcs_derivatives(self, object span, double u, object n = 1):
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
            ValueError: `span` is outside the valid range or `n` is negative.

        """
        cdef int order = self.order
        cdef int p = order - 1
        cdef int span_index, n_index
        span = _as_int(span)
        n = _as_int(n)
        if span < p or span >= self.count:
            raise ValueError("invalid span")
        if n < 0:
            raise ValueError("n must be >= 0")
        if n > p:
            n = p
        span_index = <int> span
        n_index = <int> n
        return self._basis_funcs_derivatives(span_index, u, n_index)

    cdef list _basis_funcs_derivatives(
        self, int span_index, double u, int n_index
    ):
        # pyright: reportUndefinedVariable=false
        # pyright flags Cython multi-arrays incorrect:
        # cdef double[4][4] a  # this is a valid array definition in Cython!
        # https://cython.readthedocs.io/en/latest/src/userguide/language_basics.html#c-arrays
        # Source: The NURBS Book: Algorithm A2.3
        cdef int order = self.order
        cdef int p = order - 1
        cdef double *knots = self._knots
        cdef double[MAX_SPLINE_ORDER] left, right  # pyright: ignore
        cdef double[MAX_SPLINE_ORDER][MAX_SPLINE_ORDER] ndu  # pyright: ignore
        cdef double[MAX_SPLINE_ORDER][MAX_SPLINE_ORDER] derivatives  # pyright: ignore
        cdef double[2][MAX_SPLINE_ORDER] a  # pyright: ignore
        cdef int j, r, i1, s1, s2, k, rk, pk, j1, j2, t
        cdef double temp, saved, tmp_r, tmp_l, d, rr
        cdef list result, row
        reset_double_array(left, order, 1.0)
        reset_double_array(right, order, 1.0)
        reset_double_array(<double *> ndu, order * MAX_SPLINE_ORDER, 1.0)

        for j in range(1, order):
            i1 = span_index + 1 - j
            if i1 < 0:
                i1 = 0
            left[j] = u - knots[i1]
            right[j] = knots[span_index + j] - u
            saved = 0.0
            for r in range(j):
                # lower triangle
                tmp_r = right[r + 1]
                tmp_l = left[j - r]
                ndu[j][r] = tmp_r + tmp_l
                temp = ndu[r][j - 1] / ndu[j][r]
                # upper triangle
                ndu[r][j] = saved + (tmp_r * temp)
                saved = tmp_l * temp
            ndu[j][j] = saved

        # load the basis_vector functions
        reset_double_array(
            <double *> derivatives, order * MAX_SPLINE_ORDER, 0.0
        )
        for j in range(order):
            derivatives[0][j] = ndu[j][p]

        # loop over function index
        for r in range(order):
            s1 = 0
            s2 = 1
            # alternate rows in array a
            a[0][0] = 1.0

            # loop to compute kth derivative
            for k in range(1, n_index + 1):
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
                    d += (a[s2][j] * ndu[rk + j][pk])
                if r <= pk:
                    a[s2][k] = -a[s1][k - 1] / ndu[pk + 1][r]
                    d += (a[s2][k] * ndu[r][pk])
                derivatives[k][r] = d

                # Switch rows
                t = s1
                s1 = s2
                s2 = t

        # Multiply through by the correct factors
        rr = p
        for k in range(1, n_index + 1):
            for j in range(order):
                derivatives[k][j] *= rr
            rr *= (p - k)

        # return result as Python lists
        result = []
        for k in range(0, n_index + 1):
            row = []
            result.append(row)
            for j in range(order):
                row.append(derivatives[k][j])
        return result

cdef class Evaluator:
    """B-spline curve point and derivative evaluator.

    Args:
        basis: :class:`Basis` object of the B-spline.
        control_points: sequence of `basis.count` control points as
            :class:`Vec3` compatible objects. Foreign vector types are
            converted into Cython :class:`Vec3` objects.

    Raises:
        TypeError: an argument has an invalid type.
        ValueError: the control point count does not match `basis.count`.

    """
    cdef Basis _basis
    cdef tuple _control_points

    def __cinit__(self, basis: Basis, control_points: Sequence[Vec3]):
        cdef bint reuse = type(control_points) is tuple
        cdef object point
        self._basis = basis
        if reuse:
            for point in control_points:
                if type(point) is not Vec3:
                    reuse = False
                    break
        if reuse:
            self._control_points = <tuple> control_points
        else:
            self._control_points = Vec3.tuple(control_points)
        if len(self._control_points) != basis.count:
            raise ValueError("invalid control point count")

    cpdef Vec3 point(self, double u):
        """Returns the curve point at parameter `u`.

        Args:
            u: curve parameter.

        Returns:
            Point as :class:`Vec3` object.

        Raises:
            TypeError: `u` is not a real number.

        """
        # Source: The NURBS Book: Algorithm A3.1
        cdef Basis basis = self._basis
        if isclose(u, basis.max_t, REL_TOL, ABS_TOL):
            u = basis.max_t
        cdef:
            int p = basis.order - 1
            int span = basis.find_span(u)
            list N = basis._basis_funcs(span, u)
            int i
            Vec3 cpoint, v3_sum = Vec3()
            tuple control_points = self._control_points
            double factor

        for i in range(p + 1):
            factor = <double> N[i]
            # _control_points contains only exact Vec3 instances because
            # __cinit__ validates or converts the input.
            cpoint = <Vec3> control_points[span - p + i]
            v3_sum.x += cpoint.x * factor
            v3_sum.y += cpoint.y * factor
            v3_sum.z += cpoint.z * factor
        return v3_sum

    def points(self, t: Iterable[float]) -> Iterator[Vec3]:
        """Yields curve points for parameter vector `t`.

        Args:
            t: iterable of curve parameters.

        Returns:
            Iterator of :class:`Vec3` objects.

        """
        cdef double u
        for u in t:
            yield self.point(u)

    cpdef list derivative(self, double u, object n = 1):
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
            ValueError: `n` is negative.

        """
        cdef int p = self._basis.order - 1
        n = _as_int(n)
        if n < 0:
            raise ValueError("n must be >= 0")
        if n > p:
            n = p
        return self._derivative(u, <int> n)

    cdef list _derivative(self, double u, int n_deriv):
        # Source: The NURBS Book: Algorithm A3.2
        cdef Basis basis = self._basis
        cdef int p = basis.order - 1
        cdef list CK = [], CKw = [], wders = []
        cdef tuple control_points = self._control_points
        cdef tuple weights
        cdef Vec3 cpoint, v3_sum
        cdef double wder, bas_func_weight, bas_func
        cdef int k, j, i, span
        cdef list basis_funcs_ders
        if isclose(u, basis.max_t, REL_TOL, ABS_TOL):
            u = basis.max_t
        span = basis.find_span(u)
        basis_funcs_ders = basis._basis_funcs_derivatives(span, u, n_deriv)

        if basis.is_rational:
            # Homogeneous point representation required:
            # (x*w, y*w, z*w, w)
            weights = basis.weights_
            for k in range(n_deriv + 1):
                v3_sum = Vec3()
                wder = 0.0
                for j in range(p + 1):
                    i = span - p + j
                    bas_func_weight = basis_funcs_ders[k][j] * weights[i]
                    # control_point * weight * bas_func_der = (x*w, y*w, z*w) * bas_func_der
                    # _control_points contains only exact Vec3 instances because
                    # __cinit__ validates or converts the input.
                    cpoint = <Vec3> control_points[i]
                    v3_sum.x += cpoint.x * bas_func_weight
                    v3_sum.y += cpoint.y * bas_func_weight
                    v3_sum.z += cpoint.z * bas_func_weight
                    wder += bas_func_weight
                CKw.append(v3_sum)
                wders.append(wder)

            # Source: The NURBS Book: Algorithm A4.2
            for k in range(n_deriv + 1):
                v3_sum = CKw[k]
                for j in range(1, k + 1):
                    bas_func_weight = binomial_coefficient(k, j) * wders[j]
                    v3_sum = v3_sub(
                        v3_sum,
                        v3_mul(CK[k - j], bas_func_weight)
                    )
                CK.append(v3_sum / wders[0])
        else:
            for k in range(n_deriv + 1):
                v3_sum = Vec3()
                for j in range(p + 1):
                    bas_func = basis_funcs_ders[k][j]
                    # _control_points contains only exact Vec3 instances because
                    # __cinit__ validates or converts the input.
                    cpoint = <Vec3> control_points[span - p + j]
                    v3_sum.x += cpoint.x * bas_func
                    v3_sum.y += cpoint.y * bas_func
                    v3_sum.z += cpoint.z * bas_func
                CK.append(v3_sum)
        return CK

    def derivatives(self, t: Iterable[float], object n = 1) -> Iterator[list[Vec3]]:
        """Yields the point and derivatives for parameter vector `t`.

        Derivative orders greater than the curve degree are clamped to the
        curve degree.

        Args:
            t: iterable of curve parameters.
            n: highest derivative order, must be >= 0. The default is 1.

        Returns:
            Iterator of lists with `n` + 1 :class:`Vec3` objects.

        Raises:
            TypeError: an argument has an invalid type.
            ValueError: `n` is negative.

        """
        cdef double u
        cdef int n_deriv
        cdef int max_n = self._basis.order - 1
        n = _as_int(n)
        if n < 0:
            raise ValueError("n must be >= 0")
        if n > max_n:
            n = max_n
        n_deriv = <int> n
        for u in t:
            yield self._derivative(u, n_deriv)
