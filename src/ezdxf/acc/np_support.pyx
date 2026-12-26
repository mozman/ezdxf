# cython: language_level=3
# cython: annotation_typing=False
# Copyright (c) 2023-2026, Manfred Moitzi
# License: MIT License
from collections.abc import Iterable
from typing_extensions import TypeAlias
import operator
import numpy as np
import numpy.typing as npt

import cython
from .vector cimport isclose

cdef extern from "constants.h":
    const double ABS_TOL
    const double REL_TOL


NDArray: TypeAlias = npt.NDArray[np.float64]

cdef int _MAX_C_INT = 2147483647


cdef int _as_band_width(object value, str name) except -1:
    cdef object result
    try:
        result = operator.index(value)
    except TypeError:
        raise TypeError(f"{name} must be an integer") from None
    if result < 0:
        raise ValueError(f"{name} must be >= 0")
    if result > _MAX_C_INT:
        raise ValueError(f"{name} is too large")
    return <int> result


cdef void _validate_float64_array(
    object array, str name, int ndim, bint require_c_contiguous
) except *:
    if not isinstance(array, np.ndarray):
        raise TypeError(f"{name} must be a numpy.ndarray")
    if array.ndim != ndim:
        raise ValueError(f"{name} must be a {ndim}D array, got {array.ndim}D")
    if array.dtype != np.float64:
        raise ValueError(f"{name} must have dtype float64, got {array.dtype}")
    if require_c_contiguous and not array.flags.c_contiguous:
        raise ValueError(f"{name} must be a C-contiguous array")


cdef void _validate_index_array(object index) except *:
    if not isinstance(index, np.ndarray):
        raise TypeError("index must be a numpy.ndarray")
    if index.ndim != 1:
        raise ValueError(f"index must be a 1D array, got {index.ndim}D")
    if index.dtype != np.int32:
        raise ValueError(f"index must have dtype int32, got {index.dtype}")
    if not index.flags.c_contiguous:
        raise ValueError("index must be a C-contiguous array")


cdef void _validate_vector(object x, int n) except *:
    if x.ndim != 1:
        raise ValueError(f"vector must be a 1D array, got {x.ndim}D")
    if x.shape[0] != n:
        raise ValueError(
            "item count of vector must match matrix row count: "
            f"expected {n}, got {x.shape[0]}"
        )


def has_clockwise_orientation(vertices: np.ndarray) -> bool:
    """Return ``True`` if the 2D `vertices` have clockwise orientation.
    The function ignores the z-axis of all vertices and closes open polygons.

    `vertices` must be a C-contiguous NumPy array of dtype ``float64`` with
    at least 3 rows and 2 columns. Read-only arrays are accepted.

    Args:
        vertices: 2D NumPy array of vertices.

    Returns:
        ``True`` if the polygon has clockwise orientation, otherwise ``False``.

    Raises:
        TypeError: `vertices` is not a NumPy array.
        ValueError: `vertices` has an invalid shape, dtype, or layout, or
            contains fewer than 3 vertices.

    """
    if not isinstance(vertices, np.ndarray):
        raise TypeError("vertices must be a numpy.ndarray")
    if vertices.ndim != 2:
        raise ValueError(f"vertices must be a 2D array, got {vertices.ndim}D")
    if vertices.shape[0] < 3:
        raise ValueError("At least 3 vertices required.")
    if vertices.shape[1] < 2:
        raise ValueError("At least 2 columns required.")
    if vertices.dtype != np.float64:
        raise ValueError(f"vertices must have dtype float64, got {vertices.dtype}")
    if not vertices.flags.c_contiguous:
        raise ValueError("vertices must be a C-contiguous array")

    return _has_clockwise_orientation(vertices, vertices.shape[0])


@cython.boundscheck(False)
@cython.wraparound(False)
cdef bint _has_clockwise_orientation(
    const double[:, ::1] vertices, Py_ssize_t size
):
    cdef Py_ssize_t index
    cdef Py_ssize_t last = size - 1
    cdef double s = 0.0
    cdef double origin_x = vertices[0][0]
    cdef double origin_y = vertices[0][1]
    cdef double x1 = 0.0
    cdef double y1 = 0.0
    cdef double x2, y2
    cdef bint closed = isclose(
        vertices[0][0], vertices[last][0], REL_TOL, ABS_TOL
    ) and isclose(vertices[0][1], vertices[last][1], REL_TOL, ABS_TOL)

    # Translate all vertices by the first vertex to reduce the loss of
    # precision for polygons far from the origin. Keep this algorithm in sync
    # with ezdxf.math._construct and ezdxf.acc.construct.
    for index in range(1, size):
        x2 = vertices[index][0] - origin_x
        y2 = vertices[index][1] - origin_y
        s += (x2 - x1) * (y2 + y1)
        x1 = x2
        y1 = y2
    if not closed:
        # Close an open polygon back to the translated first vertex (0, 0):
        s += (0.0 - x1) * (0.0 + y1)
    return s > 0.0


def lu_decompose(
    A: NDArray, m1: int, m2: int
) -> tuple[NDArray, NDArray, NDArray]:
    """Decompose a compact banded matrix into an LU decomposition.

    `A` must be a 2D NumPy array of dtype ``float64`` with shape
    ``(n, m1 + m2 + 1)``. The array can have any memory layout and can be
    read-only. The function copies `A` into a C-contiguous array.

    Args:
        A: finite compact banded matrix with shape ``(n, m1 + m2 + 1)``.
        m1: lower band count, excluding the main diagonal. The value must be
            an integer in the range [0, n].
        m2: upper band count, excluding the main diagonal. The value must be
            a non-negative integer.

    Returns:
        Tuple of `upper`, `lower`, and `index` arrays. The `upper` array has
        shape ``(n, m1 + m2 + 1)`` and dtype ``float64``. The `lower` array
        has shape ``(n, m1)`` and dtype ``float64``. The `index` array has
        shape ``(n,)`` and dtype ``int32``. The `index` entries are 1-based
        pivot row indices.

    Raises:
        TypeError: `A` is not a NumPy array, or `m1` or `m2` is not an
            integer.
        ValueError: `A` has an invalid shape or dtype, contains non-finite
            values, `m1` or `m2` is out of range, or the decomposition
            produces non-finite values.
        ZeroDivisionError: the matrix is singular and a zero pivot value
            occurs.

    """
    m1_value = _as_band_width(m1, "m1")
    m2_value = _as_band_width(m2, "m2")
    _validate_float64_array(A, "A", 2, False)
    n = A.shape[0]
    if n > _MAX_C_INT:
        raise ValueError("row count of A is too large")
    if m1_value > n:
        raise ValueError("m1 must not be greater than the row count of A")
    mm = m1_value + m2_value + 1
    if mm > _MAX_C_INT:
        raise ValueError("band width is too large")
    if A.shape[1] != mm:
        raise ValueError(f"A must have shape ({n}, {mm}), got {A.shape}")
    if not np.isfinite(A).all():
        raise ValueError("A must contain finite values")

    upper: np.ndarray = np.array(A, dtype=np.float64, order="C", copy=True)
    lower: np.ndarray = np.zeros((n, m1_value), dtype=np.float64)
    # The index array stores 1-based pivot row indices as int32 values:
    index: np.ndarray = np.zeros((n,), dtype=np.int32)
    _lu_decompose_cext(upper, lower, index, n, m1_value, m2_value)
    if not np.isfinite(upper).all() or not np.isfinite(lower).all():
        raise ValueError("matrix decomposition produces non-finite values")
    return upper, lower, index


@cython.boundscheck(False)
@cython.wraparound(False)
@cython.cdivision(True)
cdef void _lu_decompose_cext(
    double[:, ::1] upper,
    double[:, ::1] lower,
    int[::1] index,
    int n,
    int m1,
    int m2,
) except *:
    cdef int mm = m1 + m2 + 1
    cdef int l = m1
    cdef int i, j, k, pivot_row
    cdef double dum, pivot

    for i in range(m1):
        for j in range(m1 - i, mm):
            upper[i, j - l] = upper[i, j]
        l -= 1
        for j in range(mm - l - 1, mm):
            upper[i, j] = 0.0

    l = m1
    for k in range(n):
        dum = upper[k, 0]
        pivot_row = k
        if l < n:
            l += 1
        for j in range(k + 1, l):
            if abs(upper[j, 0]) > abs(dum):
                dum = upper[j, 0]
                pivot_row = j
        index[k] = pivot_row + 1
        if pivot_row != k:
            for j in range(mm):
                upper[k, j], upper[pivot_row, j] = (
                    upper[pivot_row, j],
                    upper[k, j],
                )

        pivot = upper[k, 0]
        if pivot == 0.0:
            raise ZeroDivisionError("singular matrix")
        if k + 1 < l:
            for i in range(k + 1, l):
                dum = upper[i, 0] / pivot
                lower[k, i - k - 1] = dum
                for j in range(1, mm):
                    upper[i, j - 1] = upper[i, j] - dum * upper[k, j]
                upper[i, mm - 1] = 0.0


def solve_vector_banded_matrix(
    x: Iterable[float] | NDArray,
    upper: NDArray,
    lower: NDArray,
    index: NDArray,
    m1: int,
    m2: int,
) -> NDArray:
    """Solve a banded linear equation system for one vector.

    The function reads `upper`, `lower`, and `index` from a previous
    :func:`lu_decompose` call. These arrays must be C-contiguous NumPy arrays
    with the required shapes and dtypes. Read-only arrays are accepted. The
    function copies `x` into a writable, C-contiguous array of dtype
    ``float64`` and does not modify the input.

    Args:
        x: finite 1D vector with `n` elements. Accepts any iterable of floats
            or a 1D NumPy array. The function converts the input to dtype
            ``float64``.
        upper: upper triangular matrix with shape ``(n, m1 + m2 + 1)`` and
            dtype ``float64``.
        lower: lower triangular matrix with shape ``(n, m1)`` and dtype
            ``float64``.
        index: 1D pivot array with shape ``(n,)`` and dtype ``int32``. The
            entries are 1-based pivot row indices produced by
            :func:`lu_decompose`.
        m1: lower band count, excluding the main diagonal. The value must be
            an integer in the range [0, n].
        m2: upper band count, excluding the main diagonal. The value must be
            a non-negative integer.

    Returns:
        Solution vector as a new NumPy array of dtype ``float64`` with shape
        ``(n,)``.

    Raises:
        TypeError: `upper`, `lower`, or `index` is not a NumPy array, or
            `m1` or `m2` is not an integer.
        ValueError: an array has an invalid shape, dtype, or layout, `x` is
            not 1D, the length of `x` does not match `n`, `m1` or `m2` is out
            of range, a value is non-finite, `index` contains an invalid
            pivot index, or the solution contains non-finite values.
        ZeroDivisionError: the matrix is singular.

    """
    m1_value = _as_band_width(m1, "m1")
    m2_value = _as_band_width(m2, "m2")
    _validate_float64_array(upper, "upper", 2, True)
    _validate_float64_array(lower, "lower", 2, True)
    _validate_index_array(index)
    n = upper.shape[0]
    if n > _MAX_C_INT:
        raise ValueError("row count of upper is too large")
    if m1_value > n:
        raise ValueError("m1 must not be greater than the row count of upper")
    mm = m1_value + m2_value + 1
    if mm > _MAX_C_INT:
        raise ValueError("band width is too large")
    if upper.shape[1] != mm:
        raise ValueError(f"upper must have shape ({n}, {mm}), got {upper.shape}")
    if lower.shape != (n, m1_value):
        raise ValueError(
            f"lower must have shape ({n}, {m1_value}), got {lower.shape}"
        )
    if index.shape[0] != n:
        raise ValueError(f"index must have shape ({n},), got {index.shape}")
    if not np.isfinite(upper).all():
        raise ValueError("upper must contain finite values")
    if not np.isfinite(lower).all():
        raise ValueError("lower must contain finite values")

    if isinstance(x, np.ndarray):
        _validate_vector(x, n)
        if not (
            np.issubdtype(x.dtype, np.floating)
            or np.issubdtype(x.dtype, np.integer)
        ):
            raise TypeError("vector must contain real numbers")
        if not np.isfinite(x).all():
            raise ValueError("vector must contain finite values")
        x_copy: np.ndarray = np.array(x, dtype=np.float64, order="C", copy=True)
    else:
        from ezdxf.math.typesafe import as_float_list

        values = as_float_list(x)
        if len(values) != n:
            raise ValueError(
                "item count of vector must match matrix row count: "
                f"expected {n}, got {len(values)}"
            )
        x_copy = np.array(values, dtype=np.float64, order="C", copy=True)
    _solve_vector_banded_matrix_cext(
        x_copy, upper, lower, index, n, m1_value, m2_value
    )
    if not np.isfinite(x_copy).all():
        raise ValueError("solution contains non-finite values")
    return x_copy


def _solve_vector_banded_matrix_unchecked(
    x: NDArray,
    upper: NDArray,
    lower: NDArray,
    index: NDArray,
    m1: int,
    m2: int,
) -> NDArray:
    """Solve one vector with an already validated decomposition.

    This is an internal fast path for :class:`ezdxf.math.linalg.BandedMatrixLU`.
    The caller must validate all array types, shapes, layouts and finite values
    before calling this function.
    """
    x_copy: np.ndarray = np.array(x, dtype=np.float64, order="C", copy=True)
    n = x_copy.shape[0]
    _solve_vector_banded_matrix_cext(
        x_copy, upper, lower, index, n, m1, m2
    )
    if not np.isfinite(x_copy).all():
        raise ValueError("solution contains non-finite values")
    return x_copy


@cython.boundscheck(False)
@cython.wraparound(False)
@cython.cdivision(True)
cdef void _solve_vector_banded_matrix_cext(
    double[::1] x,
    const double[:, ::1] au,
    const double[:, ::1] al,
    const int[::1] index,
    int n,
    int m1,
    int m2,
) except *:
    cdef int mm = m1 + m2 + 1
    cdef int l = m1
    cdef int i, j, k, pivot_index, swap_row
    cdef double dum, divisor

    for k in range(n):
        pivot_index = index[k]
        if pivot_index <= k or pivot_index > n or pivot_index - k - 1 > m1:
            raise ValueError(f"invalid pivot index at row {k}: {pivot_index}")
        swap_row = pivot_index - 1
        if swap_row != k:
            x[k], x[swap_row] = x[swap_row], x[k]
        if l < n:
            l += 1
        for j in range(k + 1, l):
            x[j] -= al[k, j - k - 1] * x[k]

    l = 1
    for i in range(n - 1, -1, -1):
        dum = x[i]
        for k in range(1, l):
            dum -= au[i, k] * x[k + i]
        divisor = au[i, 0]
        if divisor == 0.0:
            raise ZeroDivisionError("singular matrix")
        x[i] = dum / divisor
        if l < mm:
            l += 1
