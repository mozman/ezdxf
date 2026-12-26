# Copyright (c) 2018-2026 Manfred Moitzi
# License: MIT License
from __future__ import annotations
from typing import (
    Iterable,
    Tuple,
    List,
    Sequence,
    Any,
    Optional,
)
from typing_extensions import TypeAlias
import abc

from functools import lru_cache
import math
import operator
import reprlib

import numpy as np
import numpy.typing as npt
from ezdxf.acc import USE_C_EXT

from .typesafe import as_float, as_float_list, as_tolerance


__all__ = [
    "Matrix",
    "Solver",
    "numpy_vector_solver",
    "numpy_matrix_solver",
    "NumpySolver",
    "tridiagonal_vector_solver",
    "tridiagonal_matrix_solver",
    "detect_banded_matrix",
    "compact_banded_matrix",
    "BandedMatrixLU",
    "banded_matrix",
    "quadratic_equation",
    "cubic_equation",
    "binomial_coefficient",
]


MatrixData: TypeAlias = List[List[float]]
Shape: TypeAlias = Tuple[int, int]
NDArray: TypeAlias = npt.NDArray[np.float64]

_MAX_C_INT = 2_147_483_647


def _as_non_negative_index(value: Any, name: str, *, max_value: int | None) -> int:
    try:
        result = operator.index(value)
    except TypeError:
        raise TypeError(f"{name} must be an integer") from None
    if result < 0:
        raise ValueError(f"{name} must be >= 0")
    if max_value is not None and result > max_value:
        raise ValueError(f"{name} is too large")
    return result


def _as_shape(shape: Any) -> Shape:
    if isinstance(shape, (str, bytes, bytearray)):
        raise TypeError("shape must be a 2-tuple of non-negative integers")
    try:
        values = tuple(shape)
    except TypeError:
        raise TypeError("shape must be a 2-tuple of non-negative integers") from None
    if len(values) != 2:
        raise ValueError("shape must be a 2-tuple of non-negative integers")
    rows = _as_non_negative_index(values[0], "row count", max_value=_MAX_C_INT)
    cols = _as_non_negative_index(values[1], "column count", max_value=_MAX_C_INT)
    return rows, cols


def _is_real_dtype(dtype: np.dtype) -> bool:
    return np.issubdtype(dtype, np.floating) or np.issubdtype(dtype, np.integer)


def _is_row_like(value: Any) -> bool:
    if isinstance(value, (str, bytes, bytearray)):
        return False
    try:
        iter(value)
    except TypeError:
        return False
    return True


def _reshape_array(array: NDArray, shape: Shape) -> NDArray:
    if array.size != shape[0] * shape[1]:
        raise ValueError(
            f"cannot reshape matrix with {array.size} values into shape {shape}"
        )
    return array.reshape(shape)


def _validate_finite_array(array: NDArray, name: str) -> None:
    if not np.isfinite(array).all():
        raise ValueError(f"{name} must contain finite values")


def _copy_finite_array(array: NDArray, name: str) -> NDArray:
    _validate_finite_array(array, name)
    return np.array(array, dtype=np.float64, order="C", copy=True)


def _as_2d_array(value: Any, name: str) -> NDArray:
    if isinstance(value, Matrix):
        value = value.matrix
    if isinstance(value, np.ndarray):
        if not _is_real_dtype(value.dtype):
            raise TypeError(f"{name} must contain real numbers")
        array = np.asarray(value, dtype=np.float64)
        if array.ndim != 2:
            raise ValueError(f"{name} must be a 2D array")
        if not np.isfinite(array).all():
            raise ValueError(f"{name} must contain finite values")
        return array
    try:
        rows = list(value)
    except TypeError:
        raise TypeError(f"{name} must be a 2D array or an iterable of rows") from None
    if not rows:
        return np.empty((0, 0), dtype=np.float64)
    if not _is_row_like(rows[0]):
        raise ValueError(f"{name} must be a 2D array or an iterable of rows")
    result: list[list[float]] = []
    width: int | None = None
    for row in rows:
        if isinstance(row, (str, bytes, bytearray)):
            raise TypeError(f"{name} must contain rows of real numbers")
        if not _is_row_like(row):
            raise ValueError(f"{name} must contain rows of real numbers")
        values = as_float_list(row)
        if width is None:
            width = len(values)
        elif len(values) != width:
            raise ValueError(f"{name} must not contain ragged rows")
        result.append(values)
    return np.array(result, dtype=np.float64)


def _as_1d_array(value: Any, name: str) -> NDArray:
    if isinstance(value, np.ndarray):
        if not _is_real_dtype(value.dtype):
            raise TypeError(f"{name} must contain real numbers")
        array = np.asarray(value, dtype=np.float64)
        if array.ndim != 1:
            raise ValueError(f"{name} must be a 1D array")
        if not np.isfinite(array).all():
            raise ValueError(f"{name} must contain finite values")
        return array
    if isinstance(value, (str, bytes, bytearray)):
        raise TypeError(f"{name} must contain real numbers")
    try:
        items = list(value)
    except TypeError:
        raise TypeError(f"{name} must be an iterable of real numbers") from None
    if items and _is_row_like(items[0]):
        raise ValueError(f"{name} must be a 1D array")
    return np.array(as_float_list(items), dtype=np.float64)


def _as_square_matrix(value: Any, name: str) -> NDArray:
    array = _as_2d_array(value, name)
    if array.shape[0] != array.shape[1]:
        raise ValueError(f"{name} must be a square matrix")
    return array


def _as_broadcast_values(items: Any, count: int) -> list[float]:
    try:
        iterator = iter(items)
    except TypeError:
        value = as_float(items)
        return [value] * count
    values = as_float_list(iterator)
    if len(values) != count:
        raise ValueError("Invalid item count")
    return values


@lru_cache(maxsize=128)
def binomial_coefficient(k: int, i: int) -> float:
    # (c) Onur Rauf Bingol <orbingol@gmail.com>, NURBS-Python, MIT-License
    """Computes the binomial coefficient (denoted by `k choose i`).

    Args:
        k: size of the set of distinct elements
        i: size of the subsets

    Returns:
        Binomial coefficient as a float value.

    Raises:
        TypeError: `k` or `i` is not an integer.
        ValueError: `k` or `i` is negative.
        OverflowError: the binomial coefficient is too large for a float.

    """
    k_value = _as_non_negative_index(k, "k", max_value=None)
    i_value = _as_non_negative_index(i, "i", max_value=None)
    if i_value > k_value:
        return 0.0
    i_value = min(i_value, k_value - i_value)
    result = 1.0
    for j in range(1, i_value + 1):
        try:
            factor = (k_value - i_value + j) / j
        except OverflowError:
            raise OverflowError("binomial coefficient is too large") from None
        result *= factor
        if not math.isfinite(result):
            raise OverflowError("binomial coefficient is too large")
    return result


class Matrix:
    """Basic matrix implementation based on :class:`numpy.ndarray`.

    Matrix data is stored in row-major order as a 2D ``float64`` array. All
    values must be finite real numbers. An empty matrix has shape ``(0, 0)``.

    Initialization:

        - ``Matrix(shape=(rows, cols))`` creates a matrix filled with zeros.
        - ``Matrix(matrix[, shape=(rows, cols)])`` copies matrix data and
          optionally reshapes the copy.
        - ``Matrix([[row_0], [row_1], ..., [row_n]])`` creates a matrix from
          rows of real numbers.
        - ``Matrix([a1, a2, ..., an], shape=(rows, cols))`` creates a matrix
          from a 1D sequence of real numbers.

    .. versionchanged:: 1.2
        Implementation based on :class:`numpy.ndarray`.

    Attributes:
        matrix: matrix data as :class:`numpy.ndarray`

    Raises:
        TypeError: an input contains non-real numbers or has an invalid type.
        ValueError: an input is not finite, has an invalid shape, contains
            ragged rows, or has an invalid item count.

    """

    __slots__ = ("matrix", "_abs_tol")

    def __init__(
        self,
        items: Any = None,
        shape: Optional[Shape] = None,
        matrix: Optional[MatrixData | NDArray] = None,
    ):
        self._abs_tol: float = 1e-12
        self.matrix: NDArray = np.empty((0, 0), dtype=np.float64)
        target_shape = None if shape is None else _as_shape(shape)
        if matrix is not None:
            data = _as_2d_array(matrix, "matrix")
            if target_shape is not None:
                data = _reshape_array(data, target_shape)
            self.matrix = _copy_finite_array(data, "matrix")
            return

        if items is None:
            if target_shape is not None:
                self.matrix = np.zeros(target_shape, dtype=np.float64)
            return
        elif isinstance(items, Matrix):
            data = items.matrix
            if target_shape is not None:
                data = _reshape_array(data, target_shape)
            self.matrix = _copy_finite_array(data, "matrix")
        elif isinstance(items, np.ndarray):
            if not _is_real_dtype(items.dtype):
                raise TypeError("items must contain real numbers")
            data = np.asarray(items, dtype=np.float64)
            if data.ndim == 1:
                if target_shape is None:
                    raise ValueError("shape is required for 1D matrix data")
                data = _reshape_array(data, target_shape)
            elif data.ndim == 2:
                if target_shape is not None:
                    data = _reshape_array(data, target_shape)
            else:
                raise ValueError(
                    "matrix data must be a 2D array or a 1D array with shape"
                )
            self.matrix = _copy_finite_array(data, "matrix")
        else:
            try:
                values = list(items)
            except TypeError:
                raise TypeError("items must be iterable") from None
            if not values:
                data = np.empty((0, 0), dtype=np.float64)
                if target_shape is not None:
                    data = _reshape_array(data, target_shape)
                self.matrix = data
                return
            if _is_row_like(values[0]):
                rows: list[list[float]] = []
                width: int | None = None
                for row in values:
                    if not _is_row_like(row):
                        raise ValueError(
                            "matrix rows must be iterables of real numbers"
                        )
                    row_values = as_float_list(row)
                    if width is None:
                        width = len(row_values)
                    elif len(row_values) != width:
                        raise ValueError("matrix data must not contain ragged rows")
                    rows.append(row_values)
                data = np.array(rows, dtype=np.float64)
                if target_shape is not None:
                    data = _reshape_array(data, target_shape)
            else:
                if target_shape is None:
                    raise ValueError("shape is required for a 1D sequence")
                flat_values = as_float_list(values)
                data = _reshape_array(
                    np.array(flat_values, dtype=np.float64), target_shape
                )
            self.matrix = _copy_finite_array(data, "matrix")

    @property
    def abs_tol(self) -> float:
        """Absolute tolerance value for :meth:`isclose` comparisons."""
        return self._abs_tol

    @abs_tol.setter
    def abs_tol(self, value: Any) -> None:
        self._abs_tol = as_tolerance(value)

    def __iter__(self) -> NDArray:
        return np.ravel(self.matrix)

    def __copy__(self) -> "Matrix":
        m = Matrix(matrix=self.matrix)
        m._abs_tol = self._abs_tol
        return m

    def __str__(self) -> str:
        return str(self.matrix)

    def __repr__(self) -> str:
        return f"Matrix({reprlib.repr(self.matrix)})"

    @staticmethod
    def reshape(items: Iterable[float], shape: Shape) -> Matrix:
        """Returns a new matrix for iterable `items` in the configuration of
        `shape`.

        Args:
            items: iterable of real numbers
            shape: target shape as a 2-tuple of non-negative integers

        Raises:
            TypeError: `items` or `shape` has an invalid type.
            ValueError: `items` contains non-finite values, `shape` is
                invalid, or the item count does not match `shape`.

        """
        target_shape = _as_shape(shape)
        values = as_float_list(items)
        data = _reshape_array(np.array(values, dtype=np.float64), target_shape)
        return Matrix(matrix=data)

    @property
    def nrows(self) -> int:
        """Count of matrix rows."""
        return self.matrix.shape[0]

    @property
    def ncols(self) -> int:
        """Count of matrix columns."""
        return self.matrix.shape[1]

    @property
    def shape(self) -> Shape:
        """Shape of matrix as (n, m) tuple for n rows and m columns."""
        return self.matrix.shape  # type: ignore

    def row(self, index: int) -> list[float]:
        """Returns row `index` as list of floats."""
        return self.matrix[index].tolist()

    def col(self, index: int) -> list[float]:
        """Return column `index` as list of floats."""
        return self.matrix[:, index].tolist()

    def diag(self, index: int) -> list[float]:
        """Returns diagonal `index` as list of floats.

        An `index` of 0 specifies the main diagonal, negative values specify
        diagonals below the main diagonal and positive values specify
        diagonals above the main diagonal.

        For example, a 4x4 matrix has these diagonals:

        - index 0 is [00, 11, 22, 33]
        - index -1 is [10, 21, 32]
        - index +1 is [01, 12, 23]

        """
        return self.matrix.diagonal(index).tolist()

    def rows(self) -> list[list[float]]:
        """Return a list of all rows."""
        return self.matrix.tolist()

    def cols(self) -> list[list[float]]:
        """Return a list of all columns."""
        return [self.col(i) for i in range(self.ncols)]

    def set_row(self, index: int, items: float | Iterable[float] = 1.0) -> None:
        """Set row values to a fixed value or from an iterable of floats.

        Raises:
            TypeError: `items` contains non-real numbers.
            ValueError: `items` contains non-finite values or has an invalid
                item count.
            IndexError: `index` is out of range.

        """
        values = _as_broadcast_values(items, self.ncols)
        self.matrix[index] = values

    def set_col(self, index: int, items: float | Iterable[float] = 1.0) -> None:
        """Set column values to a fixed value or from an iterable of floats.

        Raises:
            TypeError: `items` contains non-real numbers.
            ValueError: `items` contains non-finite values or has an invalid
                item count.
            IndexError: `index` is out of range.

        """
        values = _as_broadcast_values(items, self.nrows)
        self.matrix[:, index] = values

    def set_diag(self, index: int = 0, items: float | Iterable[float] = 1.0) -> None:
        """Set diagonal values to a fixed value or from an iterable of floats.

        An `index` of ``0`` specifies the main diagonal, negative values
        specify diagonals below the main diagonal and positive values specify
        diagonals above the main diagonal.

        For example, a 4x4 matrix has these diagonals:

        - index ``0`` is [00, 11, 22, 33]
        - index ``-1`` is [10, 21, 32]
        - index ``+1`` is [01, 12, 23]

        Extra items in an iterable are ignored. The method validates all items
        before it changes the matrix.

        Raises:
            TypeError: `items` contains non-real numbers.
            ValueError: `items` contains non-finite values.

        """
        diagonal_index = operator.index(index)
        if diagonal_index >= 0:
            diag_len = max(
                min(self.nrows, self.ncols - diagonal_index),
                0,
            )
            col_offset = diagonal_index
            row_offset = 0
        else:
            diag_len = max(
                min(self.nrows + diagonal_index, self.ncols),
                0,
            )
            col_offset = 0
            row_offset = -diagonal_index
        candidate: Any = items
        try:
            iterator = iter(candidate)
        except TypeError:
            value = as_float(items)
            values = [value] * diag_len
        else:
            values = as_float_list(iterator)[:diag_len]
        for i, value in enumerate(values):
            self.matrix[i + row_offset, i + col_offset] = value

    @classmethod
    def identity(cls, shape: Shape) -> Matrix:
        """Returns the identity matrix for configuration `shape`."""
        m = Matrix(shape=shape)
        m.set_diag(0, 1.0)
        return m

    def append_row(self, items: Sequence[float]) -> None:
        """Append a row to the matrix.

        Raises:
            TypeError: `items` contains non-real numbers.
            ValueError: `items` contains non-finite values or has an invalid
                item count.

        """
        values = as_float_list(items)
        if self.nrows == 0 and self.ncols == 0:
            self.matrix = np.array([values], dtype=np.float64)
        elif len(values) == self.ncols:
            row = np.array([values], dtype=np.float64)
            self.matrix = np.concatenate((self.matrix, row), axis=0)
        else:
            raise ValueError("Invalid item count.")

    def append_col(self, items: Sequence[float]) -> None:
        """Append a column to the matrix.

        Raises:
            TypeError: `items` contains non-real numbers.
            ValueError: `items` contains non-finite values or has an invalid
                item count.

        """
        values = as_float_list(items)
        if self.nrows == 0 and self.ncols == 0:
            self.matrix = np.array(values, dtype=np.float64).reshape(-1, 1)
        elif len(values) == self.nrows:
            column = np.array(values, dtype=np.float64).reshape(-1, 1)
            self.matrix = np.concatenate((self.matrix, column), axis=1)
        else:
            raise ValueError("Invalid item count.")

    def freeze(self) -> Matrix:
        """Returns a frozen matrix, all data is stored in immutable tuples."""
        m = self.__copy__()
        m.matrix.flags.writeable = False
        return m

    def __getitem__(self, item: tuple[int, int]) -> float:
        """Get value by (row, col) index tuple, fancy slicing as known from
        numpy is not supported.
        """
        return float(self.matrix[item])

    def __setitem__(self, item: tuple[int, int], value: float):
        """Set value by (row, col) index tuple, fancy slicing as known from
        numpy is not supported.

        Raises:
            TypeError: `value` is not a real number.
            ValueError: `value` is non-finite or the matrix is frozen.

        """
        self.matrix[item] = as_float(value)

    def __eq__(self, other: object) -> bool:
        """Returns ``True`` if matrices are equal."""
        if not isinstance(other, Matrix):
            raise TypeError("Matrix class required.")
        if self.shape != other.shape:
            raise TypeError("Matrices have different shapes.")
        return bool(np.all(self.matrix == other.matrix))

    def isclose(self, other: object) -> bool:
        """Returns ``True`` if matrices are close to equal.

        The comparison uses the absolute tolerance value :attr:`Matrix.abs_tol`
        and no relative tolerance.

        Raises:
            TypeError: `other` is not a :class:`Matrix` or has a different
                shape.

        """
        if not isinstance(other, Matrix):
            raise TypeError("Matrix class required.")
        if self.shape != other.shape:
            raise TypeError("Matrices have different shapes.")
        return bool(
            np.all(
                np.isclose(
                    self.matrix,
                    other.matrix,
                    rtol=0.0,
                    atol=self._abs_tol,
                )
            )
        )

    def _matrix_result(self, result: NDArray) -> Matrix:
        if not np.isfinite(result).all():
            raise ValueError("matrix operation produces non-finite values")
        return Matrix(matrix=result)

    def __mul__(self, other: Matrix | float) -> Matrix:
        """Matrix multiplication by another matrix or a float, returns a new
        matrix.

        Raises:
            TypeError: `other` is not a :class:`Matrix` or a real number.
            ValueError: the matrix shapes do not match, `other` is non-finite,
                or the result is non-finite.

        """
        if isinstance(other, Matrix):
            if self.ncols != other.nrows:
                raise ValueError("Matrix shapes do not match.")
            with np.errstate(over="ignore", invalid="ignore"):
                result = np.matmul(self.matrix, other.matrix)
            return self._matrix_result(result)
        factor = as_float(other)
        with np.errstate(over="ignore", invalid="ignore"):
            result = self.matrix * factor
        return self._matrix_result(result)

    __imul__ = __mul__

    def __add__(self, other: Matrix | float) -> Matrix:
        """Matrix addition by another matrix or a float, returns a new matrix.

        Raises:
            TypeError: `other` is not a :class:`Matrix` or a real number.
            ValueError: the matrix shapes do not match, `other` is non-finite,
                or the result is non-finite.

        """
        if isinstance(other, Matrix):
            if self.shape != other.shape:
                raise ValueError("Matrix shapes do not match.")
            with np.errstate(over="ignore", invalid="ignore"):
                result = self.matrix + other.matrix
            return self._matrix_result(result)
        scalar = as_float(other)
        with np.errstate(over="ignore", invalid="ignore"):
            result = self.matrix + scalar
        return self._matrix_result(result)

    __iadd__ = __add__

    def __sub__(self, other: Matrix | float) -> Matrix:
        """Matrix subtraction by another matrix or a float, returns a new
        matrix.

        Raises:
            TypeError: `other` is not a :class:`Matrix` or a real number.
            ValueError: the matrix shapes do not match, `other` is non-finite,
                or the result is non-finite.

        """
        if isinstance(other, Matrix):
            if self.shape != other.shape:
                raise ValueError("Matrix shapes do not match.")
            with np.errstate(over="ignore", invalid="ignore"):
                result = self.matrix - other.matrix
            return self._matrix_result(result)
        scalar = as_float(other)
        with np.errstate(over="ignore", invalid="ignore"):
            result = self.matrix - scalar
        return self._matrix_result(result)

    __isub__ = __sub__

    def transpose(self) -> Matrix:
        """Returns a new transposed matrix."""
        return Matrix(matrix=self.matrix.T)

    def inverse(self) -> Matrix:
        """Returns inverse of matrix as new object.

        Raises:
            TypeError: the matrix is not square.
            ValueError: the matrix or the result contains non-finite values.
            ZeroDivisionError: the matrix is singular.

        """
        if self.nrows != self.ncols:
            raise TypeError("Inverse of non-square matrix not supported.")
        _validate_finite_array(self.matrix, "matrix")
        try:
            with np.errstate(over="ignore", invalid="ignore"):
                result = np.linalg.inv(self.matrix)
        except np.linalg.LinAlgError:
            raise ZeroDivisionError("singular matrix") from None
        if not np.isfinite(result).all():
            raise ValueError("inverse matrix contains non-finite values")
        return Matrix(matrix=result)

    def determinant(self) -> float:
        """Returns determinant of matrix.

        Returns ``0.0`` if the matrix is singular or the determinant
        underflows to zero.

        Raises:
            TypeError: the matrix is not square.
            ValueError: the matrix or the determinant is not finite.

        """
        if self.nrows != self.ncols:
            raise TypeError("Determinant of non-square matrix not supported.")
        _validate_finite_array(self.matrix, "matrix")
        with np.errstate(over="ignore", invalid="ignore"):
            det = float(np.linalg.det(self.matrix))
        if not math.isfinite(det):
            raise ValueError("determinant is not finite")
        if det == 0.0:
            return 0.0
        return det


class Solver(abc.ABC):
    @abc.abstractmethod
    def solve_matrix(self, B: MatrixData | NDArray) -> Matrix: ...

    @abc.abstractmethod
    def solve_vector(self, B: Iterable[float]) -> list[float]: ...


def quadratic_equation(a: float, b: float, c: float, abs_tol=1e-12) -> Sequence[float]:
    """Returns the real solutions for the quadratic equation
    ``a*x^2 + b*x + c = 0``.

    The function normalizes the coefficients by their maximum magnitude before
    it applies `abs_tol` and calculates the discriminant. It uses a stable
    formula for the roots to avoid cancellation.

    Returns 0-2 real solutions as a tuple of floats in the normal root order.
    The function returns an empty tuple for complex solutions and constant
    non-zero polynomials. The all-zero polynomial returns ``(0.0,)`` as a
    single representative solution.

    Args:
        a: quadratic coefficient
        b: linear coefficient
        c: constant coefficient
        abs_tol: non-negative tolerance for zero coefficients

    Returns:
        Tuple of 0-2 real solutions.

    Raises:
        TypeError: a coefficient or `abs_tol` is not a real number.
        ValueError: a coefficient or `abs_tol` is non-finite, `abs_tol` is
            negative, or a root is not finite.

    """
    a_value = as_float(a, "a")
    b_value = as_float(b, "b")
    c_value = as_float(c, "c")
    tolerance = as_tolerance(abs_tol)
    scale = max(abs(a_value), abs(b_value), abs(c_value))
    if scale == 0.0:
        return (0.0,)
    a_norm = a_value / scale
    b_norm = b_value / scale
    c_norm = c_value / scale
    if abs(a_norm) < tolerance or a_norm == 0.0:
        if abs(b_norm) < tolerance or b_norm == 0.0:
            return ()
        root = -c_norm / b_norm
        if not math.isfinite(root):
            raise ValueError("quadratic equation root is not finite")
        return (root,)
    discriminant = b_norm * b_norm - 4.0 * a_norm * c_norm
    if discriminant < 0.0:
        return ()
    sqrt_disc = math.sqrt(discriminant)
    if sqrt_disc == 0.0:
        root = -b_norm / (2.0 * a_norm)
        if not math.isfinite(root):
            raise ValueError("quadratic equation root is not finite")
        return (root, root)
    q = -0.5 * (b_norm + math.copysign(sqrt_disc, b_norm))
    if math.copysign(1.0, b_norm) > 0.0:
        roots = (c_norm / q, q / a_norm)
    else:
        roots = (q / a_norm, c_norm / q)
    if not all(math.isfinite(root) for root in roots):
        raise ValueError("quadratic equation root is not finite")
    return roots


_math_cbrt: Any = getattr(math, "cbrt", None)


def _cbrt(value: float) -> float:
    if value == 0.0:
        return value
    if _math_cbrt is not None:
        return float(_math_cbrt(value))
    return math.copysign(abs(value) ** (1.0 / 3.0), value)


def _scale_depressed_cubic(Q: float, R: float) -> tuple[float, float, float]:
    """Rescale ``t**3 + 3*Q*t - 2*R = 0`` by ``t = scale * u``.

    Returns the power-of-two `scale` and the scaled coefficients. The scaling
    prevents underflow and overflow in the discriminant ``Q**3 + R**2``.
    """
    exponents: list[int] = []
    if Q != 0.0:
        exponents.append((math.frexp(abs(Q))[1] + 1) // 2)
    if R != 0.0:
        exponents.append((math.frexp(abs(R))[1] + 2) // 3)
    if not exponents:
        return 1.0, Q, R
    exponent = max(exponents)
    return (
        math.ldexp(1.0, exponent),
        math.ldexp(Q, -2 * exponent),
        math.ldexp(R, -3 * exponent),
    )


# noinspection PyPep8Naming
def cubic_equation(a: float, b: float, c: float, d: float) -> Sequence[float]:
    """Returns the real solutions for the cubic equation
    ``a*x^3 + b*x^2 + c*x + d = 0``.

    The function normalizes the coefficients by their maximum magnitude before
    it checks the polynomial degree and sets up the Cardano formula.

    Returns 0-3 real solutions as a tuple of floats. The function preserves
    duplicate roots for a zero polynomial discriminant. It returns an empty
    tuple for complex solutions. The all-zero polynomial returns ``(0.0,)``
    as a single representative solution.

    Args:
        a: cubic coefficient
        b: quadratic coefficient
        c: linear coefficient
        d: constant coefficient

    Returns:
        Tuple of 0-3 real solutions.

    Raises:
        TypeError: a coefficient is not a real number.
        ValueError: a coefficient is non-finite.

    """
    a_value = as_float(a, "a")
    b_value = as_float(b, "b")
    c_value = as_float(c, "c")
    d_value = as_float(d, "d")
    scale = max(abs(a_value), abs(b_value), abs(c_value), abs(d_value))
    if scale == 0.0:
        return (0.0,)
    a_norm = a_value / scale
    b_norm = b_value / scale
    c_norm = c_value / scale
    d_norm = d_value / scale
    if abs(a_norm) < 1e-12 or a_norm == 0.0:
        return quadratic_equation(b_norm, c_norm, d_norm)
    A = b_norm / a_norm
    B = c_norm / a_norm
    C = d_norm / a_norm
    AA = A * A
    A3 = A / 3.0

    Q = (3.0 * B - AA) / 9.0
    R = (9.0 * A * B - 27.0 * C - 2.0 * (AA * A)) / 54.0
    cubic_scale, Q_scaled, R_scaled = _scale_depressed_cubic(Q, R)
    QQQ = Q_scaled * Q_scaled * Q_scaled
    D = QQQ + (R_scaled * R_scaled)  # polynomial discriminant

    if D > 0.0:  # one real root and complex conjugate roots
        sqrtD = math.sqrt(D)
        S = _cbrt(R_scaled + sqrtD)
        T = _cbrt(R_scaled - sqrtD)
        return (-A3 + cubic_scale * (S + T),)
    if D == 0.0:  # duplicate roots
        S = _cbrt(R_scaled)
        root = -A3 + cubic_scale * 2.0 * S
        duplicate = -A3 - cubic_scale * S
        return (root, duplicate, duplicate)
    if QQQ == 0.0:  # defensive guard, D < 0 implies Q < 0
        return ()
    argument = max(-1.0, min(1.0, R_scaled / math.sqrt(-QQQ)))
    th = math.acos(argument)
    sqrtQ2 = math.sqrt(-Q_scaled) * 2.0
    return (
        cubic_scale * sqrtQ2 * math.cos(th / 3.0) - A3,
        cubic_scale * sqrtQ2 * math.cos((th + 2.0 * math.pi) / 3.0) - A3,
        cubic_scale * sqrtQ2 * math.cos((th + 4.0 * math.pi) / 3.0) - A3,
    )


def numpy_matrix_solver(A: MatrixData | NDArray, B: MatrixData | NDArray) -> Matrix:
    """Solves the linear equation system ``A . x = B`` by
    :func:`numpy.linalg.solve`.

    Args:
        A: square matrix with n rows and n columns
        B: right-hand side matrix with n rows and m columns

    Returns:
        Solution matrix as :class:`Matrix` object.

    Raises:
        TypeError: `A` or `B` contains non-real numbers.
        ValueError: `A` is not a finite square matrix, `B` is not a finite 2D
            matrix, the row counts do not match, or the result is non-finite.
        numpy.linalg.LinAlgError: singular matrix

    """
    return NumpySolver(A).solve_matrix(B)


def numpy_vector_solver(A: MatrixData | NDArray, B: Iterable[float]) -> list[float]:
    """Solves the linear equation system ``A . x = B`` by
    :func:`numpy.linalg.solve`.

    Args:
        A: square matrix with n rows and n columns
        B: right-hand side vector with n elements

    Returns:
        Solution vector as list of floats.

    Raises:
        TypeError: `A` or `B` contains non-real numbers.
        ValueError: `A` is not a finite square matrix, `B` is not a finite 1D
            vector, the row count does not match the vector length, or the
            result is non-finite.
        numpy.linalg.LinAlgError: singular matrix

    """
    return NumpySolver(A).solve_vector(B)


class NumpySolver(Solver):
    """Replaces in v1.2 the :class:`LUDecomposition` solver.

    Args:
        A: finite square matrix with n rows and n columns

    Raises:
        TypeError: `A` contains non-real numbers.
        ValueError: `A` is not a finite square matrix.

    """

    def __init__(self, A: MatrixData | NDArray) -> None:
        matrix_a = _as_square_matrix(A, "A")
        self.mat_A = np.array(matrix_a, dtype=np.float64, order="C", copy=True)

    def solve_matrix(self, B: MatrixData | NDArray) -> Matrix:
        """Solves the linear equation system ``A . x = B`` with a matrix `B`.

        Args:
            B: finite right-hand side matrix with n rows and m columns

        Returns:
            Solution matrix as :class:`Matrix` object.

        Raises:
            TypeError: `B` contains non-real numbers.
            ValueError: `B` is not a finite 2D matrix, the row count does not
                match matrix `A`, or the result is non-finite.
            numpy.linalg.LinAlgError: singular matrix

        """
        matrix_b = _as_2d_array(B, "B")
        if matrix_b.shape[0] != self.mat_A.shape[0]:
            raise ValueError("Row count of matrices A and B has to match.")
        with np.errstate(over="ignore", invalid="ignore"):
            solution = np.linalg.solve(self.mat_A, matrix_b)
        if not np.isfinite(solution).all():
            raise ValueError("solution contains non-finite values")
        return Matrix(matrix=solution)

    def solve_vector(self, B: Iterable[float]) -> list[float]:
        """Solves the linear equation system ``A . x = B`` with a vector `B`.

        Args:
            B: finite right-hand side vector with n elements

        Returns:
            Solution vector as list of floats.

        Raises:
            TypeError: `B` contains non-real numbers.
            ValueError: `B` is not a finite 1D vector, the length does not
                match matrix `A`, or the result is non-finite.
            numpy.linalg.LinAlgError: singular matrix

        """
        vector = _as_1d_array(B, "B")
        if vector.shape[0] != self.mat_A.shape[0]:
            raise ValueError(
                "Item count of vector B has to be equal to matrix A row count."
            )
        with np.errstate(over="ignore", invalid="ignore"):
            solution = np.linalg.solve(self.mat_A, vector)
        if not np.isfinite(solution).all():
            raise ValueError("solution contains non-finite values")
        return solution.tolist()


def _as_tridiagonal(
    A: Iterable[Iterable[float]],
) -> tuple[list[float], list[float], list[float]]:
    try:
        diagonals = list(A)
    except TypeError:
        raise TypeError("A must contain three diagonals") from None
    if len(diagonals) != 3:
        raise ValueError("A must contain three diagonals")
    a, b, c = (as_float_list(diagonal) for diagonal in diagonals)
    n = len(b)
    if len(a) != n:
        raise ValueError(
            "lower diagonal a must have the same length as central diagonal b"
        )
    if len(c) not in (n - 1, n):
        raise ValueError("upper diagonal c must have n-1 or n items")
    return a, b, c


def tridiagonal_vector_solver(A: MatrixData, B: Iterable[float]) -> list[float]:
    """Solves the linear equation system ``A . x = B`` for a tri-diagonal
    matrix `A` and a right-hand side vector `B`.

    Matrix `A` is defined by the three diagonals ``[a, b, c]`` for the lower,
    central and upper diagonal. The first lower item ``a0`` is not used but
    must be present. The upper diagonal `c` accepts n-1 items or n items. The
    last upper item is ignored.

    If the solver raises :class:`ZeroDivisionError`, the equation system can
    possibly be solved by :code:`BandedMatrixLU(A, 1, 1).solve_vector(B)`.

    Args:
        A: three diagonals ``[[a0..an-1], [b0..bn-1], [c0..cn-1]]``
        B: iterable of n real numbers

    Returns:
        Solution vector as list of floats.

    Raises:
        TypeError: `A` or `B` contains non-real numbers or has an invalid
            structure.
        ValueError: a diagonal has an invalid length, `B` has an invalid
            length, a value is non-finite, or the solver produces non-finite
            values.
        ZeroDivisionError: singular matrix

    """
    a, b, c = _as_tridiagonal(A)
    if isinstance(B, np.ndarray) and B.ndim != 1:
        raise ValueError(f"vector must be a 1D array, got {B.ndim}D")
    r = as_float_list(B)
    if len(r) != len(b):
        raise ValueError(
            "item count of vector must match matrix row count: "
            f"expected {len(b)}, got {len(r)}"
        )
    return _solve_tridiagonal_matrix_validated(a, b, c, r)


def tridiagonal_matrix_solver(
    A: MatrixData | NDArray, B: MatrixData | NDArray
) -> Matrix:
    """Solves the linear equation system ``A . x = B`` for a tri-diagonal
    matrix `A` and a right-hand side matrix `B`.

    Matrix `A` is defined by the three diagonals ``[a, b, c]`` for the lower,
    central and upper diagonal. The first lower item ``a0`` is not used but
    must be present. The upper diagonal `c` accepts n-1 items or n items. The
    last upper item is ignored.

    If the solver raises :class:`ZeroDivisionError`, the equation system can
    possibly be solved by :code:`BandedMatrixLU(A, 1, 1)`.

    Args:
        A: three diagonals ``[[a0..an-1], [b0..bn-1], [c0..cn-1]]``
        B: right-hand side matrix with n rows

    Returns:
        Solution matrix as :class:`Matrix` object.

    Raises:
        TypeError: `A` or `B` contains non-real numbers or has an invalid
            structure.
        ValueError: a diagonal has an invalid length, `B` has an invalid row
            count, a value is non-finite, or the solver produces non-finite
            values.
        ZeroDivisionError: singular matrix

    """
    a, b, c = _as_tridiagonal(A)
    matrix_b = _as_2d_array(B, "B")
    n = len(b)
    if matrix_b.shape[0] != n:
        raise ValueError("Row count of matrices A and B has to match.")
    column_count = matrix_b.shape[1]
    result = np.empty((n, column_count), dtype=np.float64)
    for col_index in range(column_count):
        result[:, col_index] = _solve_tridiagonal_matrix_validated(
            a, b, c, matrix_b[:, col_index].tolist()
        )
    return Matrix(matrix=result)


def _solve_tridiagonal_matrix(
    a: list[float], b: list[float], c: list[float], r: list[float]
) -> list[float]:
    """Solves the linear equation system ``Matrix(a, b, c) . x = r``.

    This is the internal validated tri-diagonal solver. The upper diagonal `c`
    accepts n-1 items or n items. The last upper item is ignored.

    Args:
        a: lower diagonal ``[a0 .. an-1]``, ``a0`` is not used
        b: central diagonal ``[b0 .. bn-1]``
        c: upper diagonal ``[c0 .. cn-1]`` or ``[c0 .. cn-2]``
        r: right-hand side quantities

    Returns:
        vector x as list of floats

    Raises:
        ValueError: input has invalid lengths, values are non-finite, or the
            solver produces non-finite values.
        ZeroDivisionError: singular matrix

    """
    a_values = as_float_list(a)
    b_values = as_float_list(b)
    c_values = as_float_list(c)
    r_values = as_float_list(r)
    n = len(b_values)
    if len(a_values) != n:
        raise ValueError(
            "lower diagonal a must have the same length as central diagonal b"
        )
    if len(c_values) not in (n - 1, n):
        raise ValueError("upper diagonal c must have n-1 or n items")
    if len(r_values) != n:
        raise ValueError(
            "item count of vector must match matrix row count: "
            f"expected {n}, got {len(r_values)}"
        )
    return _solve_tridiagonal_matrix_validated(a_values, b_values, c_values, r_values)


def _solve_tridiagonal_matrix_validated(
    a: list[float], b: list[float], c: list[float], r: list[float]
) -> list[float]:
    n = len(b)
    if n == 0:
        return []
    u = [0.0] * n
    gam = [0.0] * n
    bet = b[0]
    if bet == 0.0:
        raise ZeroDivisionError("singular matrix")
    value = r[0] / bet
    if not math.isfinite(value):
        raise ValueError("tridiagonal solver produces non-finite values")
    u[0] = value
    for j in range(1, n):
        gam_j = c[j - 1] / bet
        if not math.isfinite(gam_j):
            raise ValueError("tridiagonal solver produces non-finite values")
        gam[j] = gam_j
        bet = b[j] - a[j] * gam_j
        if not math.isfinite(bet):
            raise ValueError("tridiagonal solver produces non-finite values")
        if bet == 0.0:
            raise ZeroDivisionError("singular matrix")
        value = (r[j] - a[j] * u[j - 1]) / bet
        if not math.isfinite(value):
            raise ValueError("tridiagonal solver produces non-finite values")
        u[j] = value

    for j in range(n - 2, -1, -1):
        u[j] -= gam[j + 1] * u[j + 1]
        if not math.isfinite(u[j]):
            raise ValueError("tridiagonal solver produces non-finite values")
    return u


def _validate_square_matrix(A: Any) -> Matrix:
    if not isinstance(A, Matrix):
        raise TypeError("A must be a Matrix")
    if A.nrows != A.ncols:
        raise TypeError("Square matrix required.")
    if not np.isfinite(A.matrix).all():
        raise ValueError("A must contain finite values")
    return A


def banded_matrix(A: Matrix, check_all=True) -> tuple[Matrix, int, int]:
    """Transform matrix `A` into a compact banded matrix representation.

    Returns the compact representation as :class:`Matrix` object and the
    lower and upper band counts `m1` and `m2`.

    Args:
        A: finite square input :class:`Matrix`
        check_all: check all diagonals if ``True``, or stop after the first
            all-zero diagonal if ``False``

    Raises:
        TypeError: `A` is not a square :class:`Matrix`.
        ValueError: `A` contains non-finite values.

    """
    m1, m2 = detect_banded_matrix(A, check_all)
    m = compact_banded_matrix(A, m1, m2)
    return m, m1, m2


def detect_banded_matrix(A: Matrix, check_all=True) -> tuple[int, int]:
    """Returns lower and upper band counts `m1` and `m2`.

    Args:
        A: finite square input :class:`Matrix`
        check_all: check all diagonals if ``True``, or stop after the first
            all-zero diagonal if ``False``

    Raises:
        TypeError: `A` is not a square :class:`Matrix`.
        ValueError: `A` contains non-finite values.

    """
    matrix = _validate_square_matrix(A)

    def detect_m2() -> int:
        m2: int = 0
        for d in range(1, matrix.ncols):
            if any(matrix.diag(d)):
                m2 = d
            elif not check_all:
                break
        return m2

    def detect_m1() -> int:
        m1: int = 0
        for d in range(1, matrix.nrows):
            if any(matrix.diag(-d)):
                m1 = d
            elif not check_all:
                break
        return m1

    return detect_m1(), detect_m2()


def compact_banded_matrix(A: Matrix, m1: int, m2: int) -> Matrix:
    """Returns compact banded matrix representation as :class:`Matrix` object.

    The function caps `m1` and `m2` to the row count of matrix `A`.

    Args:
        A: finite square matrix to transform
        m1: lower band count, excluding the main matrix diagonal
        m2: upper band count, excluding the main matrix diagonal

    Raises:
        TypeError: `A` is not a square :class:`Matrix`, or `m1` or `m2` is
            not an integer.
        ValueError: `A` contains non-finite values, `m1` or `m2` is negative,
            `m1` or `m2` is too large, or `A` contains non-zero entries
            outside the requested band.

    """
    matrix = _validate_square_matrix(A)
    n = matrix.nrows
    m1_value = min(_as_band_width(m1, "m1"), n)
    m2_value = min(_as_band_width(m2, "m2"), n)
    data = matrix.matrix
    for row_index in range(n):
        if row_index > m1_value and np.any(
            data[row_index, : row_index - m1_value] != 0.0
        ):
            raise ValueError(
                "matrix contains non-zero entries outside the requested band"
            )
        upper_start = row_index + m2_value + 1
        if upper_start < n and np.any(data[row_index, upper_start:] != 0.0):
            raise ValueError(
                "matrix contains non-zero entries outside the requested band"
            )

    compact = np.zeros((n, m1_value + m2_value + 1), dtype=np.float64)
    col = 0
    for d in range(m1_value, 0, -1):
        compact[d:, col] = data.diagonal(-d)
        col += 1
    compact[:, col] = data.diagonal(0)
    col += 1
    for d in range(1, m2_value + 1):
        compact[: n - d, col] = data.diagonal(d)
        col += 1
    return Matrix(matrix=compact)


class BandedMatrixLU(Solver):
    """Represents an LU decomposition of a compact banded matrix.

    The `m1` and `m2` arguments must be non-negative integers. The `m1`
    argument must not be greater than the row count of the matrix. The
    `index` attribute is a NumPy array of dtype ``int32`` that contains
    1-based pivot row indices.

    Args:
        A: compact banded :class:`Matrix` with shape ``(n, m1 + m2 + 1)``
        m1: lower band count, excluding the main matrix diagonal
        m2: upper band count, excluding the main matrix diagonal

    Raises:
        TypeError: `A` is not a :class:`Matrix`, or `m1` or `m2` is not an
            integer.
        ValueError: `A` has non-finite values or an invalid shape, or `m1`
            or `m2` is out of range.
        ZeroDivisionError: the matrix is singular.

    """

    def __init__(self, A: Matrix, m1: int, m2: int):
        if not isinstance(A, Matrix):
            raise TypeError("A must be a Matrix")
        lu_decompose = _lu_decompose
        if USE_C_EXT:
            # import error shows an installation issue
            from ezdxf.acc.np_support import lu_decompose  # type: ignore

        self.m1: int = _as_band_width(m1, "m1")
        self.m2: int = _as_band_width(m2, "m2")
        self.upper, self.lower, self.index = lu_decompose(A.matrix, self.m1, self.m2)

    @property
    def nrows(self) -> int:
        """Count of matrix rows."""
        return self.upper.shape[0]

    def solve_vector(self, B: Iterable[float]) -> list[float]:
        """Solve the linear equation system for a vector.

        Args:
            B: 1D vector with :attr:`nrows` elements. Accepts any iterable
                of floats or a 1D NumPy array.

        Returns:
            Solution vector as list of floats.

        Raises:
            TypeError: `B` contains non-real numbers.
            ValueError: `B` is not finite, is not 1D, or its length does not
                match :attr:`nrows`, or the solution contains non-finite
                values.
            ZeroDivisionError: the matrix is singular.

        """
        solve_vector_banded_matrix = _solve_vector_banded_matrix
        if USE_C_EXT:
            # import error shows an installation issue
            from ezdxf.acc.np_support import (  # type: ignore
                solve_vector_banded_matrix,
            )

        return list(
            solve_vector_banded_matrix(
                B, self.upper, self.lower, self.index, self.m1, self.m2
            )
        )

    def solve_matrix(self, B: MatrixData | NDArray) -> Matrix:
        """Solve the linear equation system for a matrix.

        Args:
            B: finite right-hand side matrix with :attr:`nrows` rows.

        Returns:
            Solution matrix as :class:`Matrix` object.

        Raises:
            TypeError: `B` contains non-real numbers.
            ValueError: `B` is not a finite 2D matrix, does not have
                :attr:`nrows` rows, or the solution contains non-finite
                values.
            ZeroDivisionError: the matrix is singular.

        """
        matrix_b = _as_2d_array(B, "B")
        n, m1_value, m2_value = _validate_banded_decomposition(
            self.upper, self.lower, self.index, self.m1, self.m2
        )
        if matrix_b.shape[0] != n:
            raise ValueError("Row count of self and matrix B has to match.")

        column_count = matrix_b.shape[1]
        result = np.empty((n, column_count), dtype=np.float64)
        if USE_C_EXT:
            from ezdxf.acc.np_support import (  # type: ignore
                _solve_vector_banded_matrix_unchecked,
            )

            for col_index in range(column_count):
                result[:, col_index] = _solve_vector_banded_matrix_unchecked(
                    matrix_b[:, col_index],
                    self.upper,
                    self.lower,
                    self.index,
                    m1_value,
                    m2_value,
                )
        else:
            upper_data = self.upper.tolist()
            lower_data = self.lower.tolist()
            index_data = self.index.tolist()
            for col_index in range(column_count):
                result[:, col_index] = _solve_banded_vector_data(
                    matrix_b[:, col_index].tolist(),
                    upper_data,
                    lower_data,
                    index_data,
                    m1_value,
                    m2_value,
                )
        return Matrix(matrix=result)


def _as_band_width(value: Any, name: str) -> int:
    return _as_non_negative_index(value, name, max_value=_MAX_C_INT)


def _validate_float64_array(
    array: Any, name: str, ndim: int, *, c_contiguous: bool
) -> None:
    if not isinstance(array, np.ndarray):
        raise TypeError(f"{name} must be a numpy.ndarray")
    if array.ndim != ndim:
        raise ValueError(f"{name} must be a {ndim}D array, got {array.ndim}D")
    if array.dtype != np.float64:
        raise ValueError(f"{name} must have dtype float64, got {array.dtype}")
    if c_contiguous and not array.flags.c_contiguous:
        raise ValueError(f"{name} must be a C-contiguous array")


def _validate_index_array(index: Any) -> None:
    if not isinstance(index, np.ndarray):
        raise TypeError("index must be a numpy.ndarray")
    if index.ndim != 1:
        raise ValueError(f"index must be a 1D array, got {index.ndim}D")
    if index.dtype != np.int32:
        raise ValueError(f"index must have dtype int32, got {index.dtype}")
    if not index.flags.c_contiguous:
        raise ValueError("index must be a C-contiguous array")


def _validate_vector(x: Any, n: int) -> None:
    if x.ndim != 1:
        raise ValueError(f"vector must be a 1D array, got {x.ndim}D")
    if x.shape[0] != n:
        raise ValueError(
            "item count of vector must match matrix row count: "
            f"expected {n}, got {x.shape[0]}"
        )


def _validate_banded_decomposition(
    upper: NDArray,
    lower: NDArray,
    index: NDArray,
    m1: int,
    m2: int,
) -> tuple[int, int, int]:
    m1_value = _as_band_width(m1, "m1")
    m2_value = _as_band_width(m2, "m2")
    _validate_float64_array(upper, "upper", 2, c_contiguous=True)
    _validate_float64_array(lower, "lower", 2, c_contiguous=True)
    _validate_index_array(index)
    n: int = upper.shape[0]
    if n > _MAX_C_INT:
        raise ValueError("row count of upper is too large")
    if m1_value > n:
        raise ValueError("m1 must not be greater than the row count of upper")
    mm: int = m1_value + m2_value + 1
    if mm > _MAX_C_INT:
        raise ValueError("band width is too large")
    if upper.shape[1] != mm:
        raise ValueError(f"upper must have shape ({n}, {mm}), got {upper.shape}")
    if lower.shape != (n, m1_value):
        raise ValueError(f"lower must have shape ({n}, {m1_value}), got {lower.shape}")
    if index.shape[0] != n:
        raise ValueError(f"index must have shape ({n},), got {index.shape}")
    if not np.isfinite(upper).all():
        raise ValueError("upper must contain finite values")
    if not np.isfinite(lower).all():
        raise ValueError("lower must contain finite values")
    return n, m1_value, m2_value


def _lu_decompose(A: NDArray, m1: int, m2: int) -> tuple[NDArray, NDArray, NDArray]:
    """Decompose a compact banded matrix into an LU decomposition.

    `A` must be a 2D NumPy array of dtype ``float64`` with shape
    ``(n, m1 + m2 + 1)``. The array can have any memory layout and can be
    read-only. The function copies `A` into a C-contiguous array.

    Args:
        A: finite compact banded matrix with shape ``(n, m1 + m2 + 1)``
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
    _validate_float64_array(A, "A", 2, c_contiguous=False)
    n: int = A.shape[0]
    if n > _MAX_C_INT:
        raise ValueError("row count of A is too large")
    if m1_value > n:
        raise ValueError("m1 must not be greater than the row count of A")
    mm: int = m1_value + m2_value + 1
    if mm > _MAX_C_INT:
        raise ValueError("band width is too large")
    if A.shape[1] != mm:
        raise ValueError(f"A must have shape ({n}, {mm}), got {A.shape}")
    if not np.isfinite(A).all():
        raise ValueError("A must contain finite values")

    # Use Python float lists to keep the fallback warning-clean. The Cython
    # implementation checks the final arrays for non-finite values as well.
    upper_data: list[list[float]] = A.tolist()
    lower_data: list[list[float]] = [[0.0] * m1_value for _ in range(n)]
    index_data: list[int] = [0] * n

    l: int = m1_value
    for i in range(m1_value):
        row = upper_data[i]
        for j in range(m1_value - i, mm):
            row[j - l] = row[j]
        l -= 1
        for j in range(mm - l - 1, mm):
            row[j] = 0.0

    l = m1_value
    for k in range(n):
        row_k = upper_data[k]
        dum = row_k[0]
        pivot_row = k
        if l < n:
            l += 1
        for j in range(k + 1, l):
            if abs(upper_data[j][0]) > abs(dum):
                dum = upper_data[j][0]
                pivot_row = j
        index_data[k] = pivot_row + 1
        if pivot_row != k:
            row_pivot = upper_data[pivot_row]
            for j in range(mm):
                row_k[j], row_pivot[j] = row_pivot[j], row_k[j]

        pivot = row_k[0]
        if pivot == 0.0:
            raise ZeroDivisionError("singular matrix")
        if k + 1 < l:
            for i in range(k + 1, l):
                row_i = upper_data[i]
                dum = row_i[0] / pivot
                lower_data[k][i - k - 1] = dum
                for j in range(1, mm):
                    row_i[j - 1] = row_i[j] - dum * row_k[j]
                row_i[mm - 1] = 0.0

    if not all(math.isfinite(value) for row in upper_data for value in row) or not all(
        math.isfinite(value) for row in lower_data for value in row
    ):
        raise ValueError("matrix decomposition produces non-finite values")
    upper = np.array(upper_data, dtype=np.float64, order="C").reshape(n, mm)
    lower = np.array(lower_data, dtype=np.float64, order="C").reshape(n, m1_value)
    index: Any = np.array(index_data, dtype=np.int32).reshape(n)
    return upper, lower, index


def _solve_banded_vector_data(
    x_data: list[float],
    upper_data: list[list[float]],
    lower_data: list[list[float]],
    index_data: list[int],
    m1_value: int,
    m2_value: int,
) -> list[float]:
    n = len(x_data)
    mm = m1_value + m2_value + 1
    l: int = m1_value
    for k in range(n):
        pivot_index = index_data[k]
        if pivot_index <= k or pivot_index > n or pivot_index - k - 1 > m1_value:
            raise ValueError(f"invalid pivot index at row {k}: {pivot_index}")
        swap_row = pivot_index - 1
        if swap_row != k:
            x_data[k], x_data[swap_row] = x_data[swap_row], x_data[k]
        if l < n:
            l += 1
        for j in range(k + 1, l):
            x_data[j] -= lower_data[k][j - k - 1] * x_data[k]

    l = 1
    for i in range(n - 1, -1, -1):
        dum = x_data[i]
        row = upper_data[i]
        for k in range(1, l):
            dum -= row[k] * x_data[k + i]
        divisor = row[0]
        if divisor == 0.0:
            raise ZeroDivisionError("singular matrix")
        x_data[i] = dum / divisor
        if l < mm:
            l += 1

    if not all(math.isfinite(value) for value in x_data):
        raise ValueError("solution contains non-finite values")
    return x_data


def _solve_vector_banded_matrix(
    x: Iterable[float] | NDArray,
    upper: NDArray,
    lower: NDArray,
    index: NDArray,
    m1: int,
    m2: int,
) -> NDArray:
    """Solve a banded linear equation system for one vector.

    The function reads `upper`, `lower`, and `index` from a previous
    :func:`_lu_decompose` call. These arrays must be C-contiguous NumPy arrays
    with the required shapes and dtypes. Read-only arrays are accepted. The
    function copies `x` into a writable, C-contiguous array of dtype
    ``float64`` and does not modify the input.

    Args:
        x: finite 1D vector with `n` elements. Accepts any iterable of floats
            or a 1D NumPy array.
        upper: finite upper triangular matrix with shape
            ``(n, m1 + m2 + 1)`` and dtype ``float64``.
        lower: finite lower triangular matrix with shape ``(n, m1)`` and
            dtype ``float64``.
        index: 1D pivot array with shape ``(n,)`` and dtype ``int32``. The
            entries are 1-based pivot row indices produced by
            :func:`_lu_decompose`.
        m1: lower band count, excluding the main diagonal. The value must be
            an integer in the range [0, n].
        m2: upper band count, excluding the main diagonal. The value must be
            a non-negative integer.

    Returns:
        Solution vector as a new NumPy array of dtype ``float64`` with shape
        ``(n,)``.

    Raises:
        TypeError: `upper`, `lower`, or `index` is not a NumPy array, `x`
            contains non-real numbers, or `m1` or `m2` is not an integer.
        ValueError: an array has an invalid shape, dtype, or layout, `x` is
            not 1D, the length of `x` does not match `n`, `m1` or `m2` is out
            of range, a value is non-finite, `index` contains an invalid
            pivot index, or the solution contains non-finite values.
        ZeroDivisionError: the matrix is singular.

    """
    n, m1_value, m2_value = _validate_banded_decomposition(upper, lower, index, m1, m2)
    if isinstance(x, np.ndarray):
        _validate_vector(x, n)
        if not _is_real_dtype(x.dtype):
            raise TypeError("vector must contain real numbers")
        if not np.isfinite(x).all():
            raise ValueError("vector must contain finite values")
        x_data = x.tolist()
    else:
        x_data = as_float_list(x)
        if len(x_data) != n:
            raise ValueError(
                "item count of vector must match matrix row count: "
                f"expected {n}, got {len(x_data)}"
            )
    result = _solve_banded_vector_data(
        x_data,
        upper.tolist(),
        lower.tolist(),
        index.tolist(),
        m1_value,
        m2_value,
    )
    return np.array(result, dtype=np.float64, order="C")
