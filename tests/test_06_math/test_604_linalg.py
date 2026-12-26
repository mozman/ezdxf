# Copyright (c) 2018-2026 Manfred Moitzi
# License: MIT License
from typing import Iterable
import copy
import warnings
import pytest
import math
import numpy as np
from ezdxf.math.linalg import (
    Matrix,
    NumpySolver,
    numpy_matrix_solver,
    numpy_vector_solver,
    tridiagonal_vector_solver,
    tridiagonal_matrix_solver,
    quadratic_equation,
    cubic_equation,
    binomial_coefficient,
)
from ezdxf.math.legacy import (
    gauss_matrix_solver,
    gauss_vector_solver,
    gauss_jordan_solver,
    gauss_jordan_inverse,
    LUDecomposition,
)


@pytest.fixture
def X():
    return Matrix([[12, 7], [4, 5], [3, 8]])


def matrix_init(X):
    Y = Matrix([12, 7, 4, 5, 3, 8], shape=(3, 2))
    assert X.shape == X.nrows, X.ncols
    assert Y.shape == (3, 2)
    assert X == Y

    Y = Matrix(shape=(3, 3))
    assert Y == Matrix([[0, 0, 0], [0, 0, 0], [0, 0, 0]])

    Y = Matrix(X)
    assert Y == X
    Y[0, 0] = -1
    assert Y != X, "should not share the same list objects"

    Y = Matrix(X, shape=(2, 3))
    assert Y.rows() == [[12, 7, 4], [5, 3, 8]]


def test_matrix_getter(X):
    assert X[0, 0] == 12
    assert X[2, 1] == 8


def test_matrix_setter(X):
    X[0, 0] = -7
    X[2, 1] = 1.5
    assert X[0, 0] == -7
    assert X[2, 1] == 1.5


def test_row(X):
    a = list(X.row(0))
    assert list(X.row(0)) == [12, 7]
    assert list(X.row(1)) == [4, 5]
    assert list(X.row(2)) == [3, 8]
    assert list(X.rows()) == [[12, 7], [4, 5], [3, 8]]


def test_set_row(X):
    X.set_row(0, [1, 1])
    X.set_row(2, [2, 2])
    assert X.row(0) == [1, 1]
    assert X.row(2) == [2, 2]
    assert list(X.rows()) == [[1, 1], [4, 5], [2, 2]]

    X.set_row(-1, [7, 7])
    assert X.row(2) == [7, 7]


def test_set_row_error(X):
    with pytest.raises(IndexError):
        X.set_row(5, [1, 1])


def test_col(X):
    assert X.col(0) == [12, 4, 3]
    assert X.col(1) == [7, 5, 8]
    assert list(X.cols()) == [[12, 4, 3], [7, 5, 8]]


def test_set_col(X):
    X.set_col(0, [1, 1, 1])
    X.set_col(1, [2, 2, 2])
    assert X.col(0) == [1, 1, 1]
    assert X.col(1) == [2, 2, 2]
    assert list(X.cols()) == [[1, 1, 1], [2, 2, 2]]

    X.set_col(-1, [3, 3, 3])
    assert X.col(1) == [3, 3, 3]


def test_set_col_error(X):
    with pytest.raises(IndexError):
        X.set_col(2, [1, 1, 1])


def test_freeze_matrix(X):
    m = X.freeze()
    assert m == X
    assert m[0, 0] == 12
    assert m[2, 1] == 8
    with pytest.raises(ValueError):
        m[0, 0] = 1.0


def test_mul():
    X = Matrix(
        [
            [12, 7, 3],
            [4, 5, 6],
            [7, 8, 9],
        ]
    )

    Y = Matrix(
        [
            [5, 8, 1, 2],
            [6, 7, 3, 0],
            [4, 5, 9, 1],
        ]
    )

    R = Matrix(
        [
            [114, 160, 60, 27],
            [74, 97, 73, 14],
            [119, 157, 112, 23],
        ]
    )

    assert X * Y == R


def test_imul():
    X = Matrix(
        [
            [12, 7, 3],
            [4, 5, 6],
            [7, 8, 9],
        ]
    )
    Y = X
    Y *= 10

    assert Y == Matrix(
        [
            [120, 70, 30],
            [40, 50, 60],
            [70, 80, 90],
        ]
    )
    assert X[0, 0] != Y[0, 0]


def test_transpose(X):
    R = Matrix(
        [
            (12, 4, 3),
            (7, 5, 8),
        ]
    )
    T = X.transpose()
    assert T == R
    # is T mutable?
    T[0, 0] = 99
    assert T[0, 0] == 99


def test_add(X):
    R = X + X
    assert R == Matrix([[24, 14], [8, 10], [6, 16]])

    R = R + 10
    assert R == Matrix([[34, 24], [18, 20], [16, 26]])


def test_iadd(X):
    Y = X
    Y += Y
    assert Y == Matrix([[24, 14], [8, 10], [6, 16]])
    assert Y[0, 0] != X[0, 0]
    Z = Y
    Z += 10
    assert Z == Matrix([[34, 24], [18, 20], [16, 26]])
    assert Y[0, 0] != Z[0, 0]


def test_sub(X):
    R = X - X
    assert R == Matrix([[0, 0], [0, 0], [0, 0]])

    R = X - 10
    assert R == Matrix([[2, -3], [-6, -5], [-7, -2]])


def test_build_matrix_by_rows():
    m = Matrix()
    m.append_row([1, 2, 3])
    assert m.nrows == 1
    assert m.ncols == 3


def test_build_matrix_by_cols():
    m = Matrix()
    m.append_col([1, 2, 3])
    assert m.nrows == 3
    assert m.ncols == 1


DIAG = [
    [1, 2, 5, 7],
    [5, 2, 3, 6],
    [7, 4, 3, 4],
    [8, 6, 3, 4],
]


def test_diag():
    m = Matrix(DIAG)
    assert m.diag(0) == [1, 2, 3, 4]
    assert m.diag(1) == [2, 3, 4]
    assert m.diag(2) == [5, 6]
    assert m.diag(3) == [7]
    assert m.diag(4) == []
    assert m.diag(-1) == [5, 4, 3]
    assert m.diag(-2) == [7, 6]
    assert m.diag(-3) == [8]
    assert m.diag(-4) == []


def test_set_diag_float():
    m = Matrix(shape=(4, 4))
    m.set_diag(0, 2)
    for i in range(4):
        assert m[i, i] == 2.0


def test_set_diag_above():
    m = Matrix(shape=(4, 4))
    m.set_diag(1, 2)
    for i in range(3):
        assert m[i, i + 1] == 2.0


def test_set_diag_below():
    m = Matrix(shape=(4, 4))
    m.set_diag(-1, 2)
    for i in range(3):
        assert m[i + 1, i] == 2.0


def test_set_diag_iterable():
    m = Matrix(shape=(4, 4))
    m.set_diag(0, range(5))
    for i in range(4):
        assert m[i, i] == i


def test_identity():
    m = Matrix.identity((3, 4))
    for i in range(3):
        assert m[i, i] == 1.0


A = [
    [2, 3, 2, 5, 6],
    [5, 1, 4, 5, 3],
    [1, 12, 3, 1, 12],
    [7, 3, 2, 2, 6],
    [9, 4, 2, 13, 6],
]
B1 = [6, 9, 5, 4, 8]
B2 = [5, 10, 6, 3, 2]
B3 = [1, 7, 3, 9, 12]

SOLUTION_B1 = [
    -0.14854771784232382,
    -0.3128630705394192,
    1.7966804979253113,
    0.41908713692946065,
    0.2578146611341633,
]


def test_gauss_vector_solver():
    result = gauss_vector_solver(A, B1)
    assert result == SOLUTION_B1


def is_close_vectors(v0, v1) -> bool:
    return all(math.isclose(c0, c1) for c0, c1 in zip(v0, v1))


def test_gauss_matrix_solver():
    result = gauss_matrix_solver(A, zip(B1, B2, B3))
    assert is_close_vectors(result.col(0), gauss_vector_solver(A, B1))
    assert is_close_vectors(result.col(1), gauss_vector_solver(A, B2))
    assert is_close_vectors(result.col(2), gauss_vector_solver(A, B3))


def are_close_vectors(v1: Iterable[float], v2: Iterable[float], abs_tol: float = 1e-12):
    for i, j in zip(v1, v2):
        assert math.isclose(i, j, abs_tol=abs_tol)


def test_gauss_jordan_vector_solver():
    B = Matrix(items=B1, shape=(5, 1))
    result_A, result_B = gauss_jordan_solver(A, B)
    are_close_vectors(result_B.col(0), SOLUTION_B1)


def test_gauss_jordan_matrix_solver():
    result_A, result_B = gauss_jordan_solver(A, zip(B1, B2, B3))
    are_close_vectors(result_B.col(0), gauss_vector_solver(A, B1))
    are_close_vectors(result_B.col(1), gauss_vector_solver(A, B2))
    are_close_vectors(result_B.col(2), gauss_vector_solver(A, B3))


EXPECTED_INVERSE = [
    [
        -0.16390041493775933617,
        -0.002489626556016597522,
        -0.007468879668049792526,
        0.13651452282157676342,
        0.043568464730290456478,
    ],
    [
        -0.33402489626556016593,
        0.05062240663900414948,
        0.15186721991701244817,
        -0.10912863070539419082,
        0.11410788381742738587,
    ],
    [
        -0.05394190871369294633,
        0.34854771784232365142,
        0.04564315352697095431,
        -0.11203319502074688787,
        -0.099585062240663900493,
    ],
    [
        0.06016597510373443986,
        -0.00414937759336099577,
        -0.012448132780082987519,
        -0.10580912863070539416,
        0.072614107883817427371,
    ],
    [
        0.35615491009681881048,
        -0.13720608575380359624,
        -0.078284923928077455093,
        0.13457814661134163205,
        -0.098893499308437067754,
    ],
]


def test_gauss_jordan_inverse():
    result = gauss_jordan_inverse(A)
    assert result.nrows == len(A)
    assert result.ncols == len(A[0])
    m = Matrix(matrix=EXPECTED_INVERSE)
    assert result.isclose(m)


def test_LU_decomposition_solve_vector():
    R = LUDecomposition(A).solve_vector(B1)
    are_close_vectors(R, SOLUTION_B1)


def test_LU_decomposition_solve_matrix():
    lu = LUDecomposition(A)
    result = lu.solve_matrix(zip(B1, B2, B3))
    are_close_vectors(result.col(0), gauss_vector_solver(A, B1))
    are_close_vectors(result.col(1), gauss_vector_solver(A, B2))
    are_close_vectors(result.col(2), gauss_vector_solver(A, B3))


def test_LU_decomposition_inverse():
    m = Matrix(matrix=EXPECTED_INVERSE)
    assert m.isclose(LUDecomposition(A).inverse())


def test_determinant():
    from ezdxf.math import Matrix44

    A = [
        [2, 3, 2, 5],
        [5, 1, 4, 5],
        [1, 12, 3, 1],
        [7, 3, 2, 2],
    ]
    det = LUDecomposition(A).determinant()
    chk = Matrix44(*A)
    assert math.isclose(chk.determinant(), det)


TRI_DIAGONAL = [
    [2, 3, 0, 0, 0],
    [5, 1, 4, 0, 0],
    [0, 9, 3, 1, 0],
    [0, 0, 2, 2, 6],
    [0, 0, 0, 4, 6],
]


def tri_solution():
    return gauss_matrix_solver(TRI_DIAGONAL, zip(B1, B2, B3))


@pytest.fixture
def tridiag():
    m = Matrix(TRI_DIAGONAL)
    a = [0]  # a0 is not used but must be present
    a.extend(m.diag(-1))
    b = m.diag(0)
    c = m.diag(+1)
    return a, b, c


def test_tridiagonal_vector_solver(tridiag):
    result = tridiagonal_vector_solver(tridiag, B1)
    are_close_vectors(result, tri_solution().col(0))


def test_tridiagonal_matrix_solver(tridiag):
    result = tridiagonal_matrix_solver(tridiag, zip(B1, B2, B3))
    assert result.isclose(tri_solution())


class TestMatrixValidation:
    def test_default_matrix_is_empty_2d(self):
        m = Matrix()
        assert m.shape == (0, 0)
        assert m.nrows == 0
        assert m.ncols == 0
        assert Matrix([]).shape == (0, 0)

    def test_empty_matrix_with_shape(self):
        assert Matrix(shape=(0, 3)).shape == (0, 3)
        assert Matrix(shape=(3, 0)).shape == (3, 0)
        assert Matrix([], shape=(0, 3)).shape == (0, 3)

    @pytest.mark.parametrize(
        "shape, exception",
        [
            ((3,), ValueError),
            ((3, 2, 1), ValueError),
            ((-1, 2), ValueError),
            ((3, -1), ValueError),
            ((3.0, 2), TypeError),
            (("3", 2), TypeError),
            ("32", TypeError),
        ],
    )
    def test_rejects_invalid_shapes(self, shape, exception):
        with pytest.raises(exception):
            Matrix(shape=shape)

    @pytest.mark.parametrize(
        "items, exception",
        [
            ([1, 2, 3], ValueError),
            ([[1, 2], [3]], ValueError),
            ([[1, 2], [3, math.nan]], ValueError),
            ([[1, 2], [3, math.inf]], ValueError),
            ([["1", "2"]], TypeError),
        ],
    )
    def test_rejects_invalid_items(self, items, exception):
        with pytest.raises(exception):
            Matrix(items)

    def test_accepts_flat_items_with_shape(self):
        m = Matrix([1, 2, 3, 4], shape=(2, 2))
        assert m.rows() == [[1.0, 2.0], [3.0, 4.0]]

    def test_accepts_ndarray_items(self):
        array = np.array([[1, 2], [3, 4]], dtype=np.int64)
        m = Matrix(array)
        assert m.rows() == [[1.0, 2.0], [3.0, 4.0]]
        m[0, 0] = 99.0
        assert array[0, 0] == 1
        assert Matrix(array, shape=(4, 1)).shape == (4, 1)

    def test_rejects_1d_ndarray_without_shape(self):
        with pytest.raises(ValueError):
            Matrix(np.array([1.0, 2.0]))

    @pytest.mark.parametrize(
        "value",
        [
            np.array([[1.0, math.nan]]),
            np.array([[1.0, math.inf]]),
            np.array([["1.0"]], dtype=object),
        ],
    )
    def test_rejects_invalid_ndarray_items(self, value):
        with pytest.raises((TypeError, ValueError)):
            Matrix(value)

    def test_matrix_argument_reshapes_to_shape(self):
        source = Matrix([[1, 2], [3, 4]])
        m = Matrix(matrix=source.matrix, shape=(4, 1))
        assert m.shape == (4, 1)
        assert m.col(0) == [1.0, 2.0, 3.0, 4.0]
        with pytest.raises(ValueError):
            Matrix(matrix=source.matrix, shape=(3, 1))

    def test_matrix_argument_validates_items(self):
        with pytest.raises(ValueError):
            Matrix(matrix=[[1.0, math.nan]])
        with pytest.raises(ValueError):
            Matrix(matrix=[[1.0, 2.0], [3.0]])
        with pytest.raises(TypeError):
            Matrix(matrix=[["1.0"]])

    def test_reshape_validates_items_and_shape(self):
        m = Matrix.reshape(range(6), (2, 3))
        assert m.rows() == [[0.0, 1.0, 2.0], [3.0, 4.0, 5.0]]
        with pytest.raises(ValueError):
            Matrix.reshape([1.0, 2.0, 3.0], (2, 2))
        with pytest.raises(ValueError):
            Matrix.reshape([1.0, math.nan], (1, 2))
        with pytest.raises(ValueError):
            Matrix.reshape([1.0, 2.0], (2,))


class TestMatrixMutationValidation:
    def test_set_row_accepts_scalar_and_generator(self):
        m = Matrix(shape=(2, 3))
        m.set_row(0, 2.0)
        m.set_row(1, (value for value in (1, 2, 3)))
        assert m.rows() == [[2.0, 2.0, 2.0], [1.0, 2.0, 3.0]]

    def test_set_row_rejects_invalid_values_without_mutation(self):
        m = Matrix([[1, 2], [3, 4]])
        with pytest.raises(ValueError, match="Invalid item count"):
            m.set_row(0, [1])
        with pytest.raises(ValueError):
            m.set_row(0, [1, math.nan])
        with pytest.raises(TypeError):
            m.set_row(0, ["1", "2"])
        assert m.rows() == [[1.0, 2.0], [3.0, 4.0]]

    def test_set_col_rejects_wrong_length_scalar(self):
        m = Matrix([[1, 2], [3, 4], [5, 6]])
        with pytest.raises(ValueError, match="Invalid item count"):
            m.set_col(0, [1])
        with pytest.raises(ValueError):
            m.set_col(0, [1, 2, math.nan])
        with pytest.raises(TypeError):
            m.set_col(0, "123")
        assert m.col(0) == [1.0, 3.0, 5.0]

    def test_set_col_accepts_scalar_and_generator(self):
        m = Matrix(shape=(3, 2))
        m.set_col(0, 5.0)
        m.set_col(1, (value for value in (1, 2, 3)))
        assert m.cols() == [[5.0, 5.0, 5.0], [1.0, 2.0, 3.0]]

    def test_set_diag_ignores_extra_items(self):
        m = Matrix(shape=(4, 4))
        m.set_diag(0, range(5))
        assert m.diag(0) == [0.0, 1.0, 2.0, 3.0]

    def test_set_diag_validates_before_mutation(self):
        m = Matrix([[1, 2], [3, 4]])
        with pytest.raises(ValueError):
            m.set_diag(0, [9.0, math.nan])
        with pytest.raises(ValueError):
            m.set_diag(0, math.inf)
        with pytest.raises(TypeError):
            m.set_diag(0, "12")
        assert m.rows() == [[1.0, 2.0], [3.0, 4.0]]

    def test_set_diag_is_noop_outside_matrix(self):
        m = Matrix([[1, 2], [3, 4]])
        m.set_diag(5, [9.0, 9.0])
        m.set_diag(-5, [9.0, 9.0])
        assert m.rows() == [[1.0, 2.0], [3.0, 4.0]]

    def test_setitem_validates_value(self):
        m = Matrix([[1.0]])
        with pytest.raises(ValueError):
            m[0, 0] = math.nan
        with pytest.raises(ValueError):
            m[0, 0] = math.inf
        with pytest.raises(TypeError):
            m[0, 0] = "2"
        assert m[0, 0] == 1.0

    def test_append_row_validates_item_count_for_empty_matrix(self):
        m = Matrix(shape=(0, 3))
        with pytest.raises(ValueError, match="Invalid item count"):
            m.append_row([1, 2])
        m.append_row([1, 2, 3])
        assert m.rows() == [[1.0, 2.0, 3.0]]
        with pytest.raises(ValueError):
            m.append_row([1, math.nan, 2])
        with pytest.raises(TypeError):
            m.append_row("123")

    def test_append_col_validates_item_count_for_empty_matrix(self):
        m = Matrix(shape=(3, 0))
        with pytest.raises(ValueError, match="Invalid item count"):
            m.append_col([1, 2])
        m.append_col([1, 2, 3])
        assert m.cols() == [[1.0, 2.0, 3.0]]
        with pytest.raises(ValueError):
            m.append_col([1, math.inf, 2])

    def test_append_to_default_matrix(self):
        rows = Matrix()
        rows.append_row([1, 2, 3])
        assert rows.shape == (1, 3)
        cols = Matrix()
        cols.append_col([1, 2, 3])
        assert cols.shape == (3, 1)
        empty_col = Matrix()
        empty_col.append_col([])
        assert empty_col.shape == (0, 1)


class TestMatrixIscloseAndArithmetic:
    def test_isclose_uses_absolute_tolerance_only(self):
        m1 = Matrix([[1.0]])
        m2 = Matrix([[1.000001]])
        assert m1.isclose(m2) is False
        m1.abs_tol = 0.01
        assert m1.isclose(m2) is True

    def test_abs_tol_validates_assignment(self):
        m = Matrix([[1.0]])
        assert m.abs_tol == 1e-12
        with pytest.raises(ValueError):
            m.abs_tol = -1.0
        with pytest.raises(ValueError):
            m.abs_tol = math.nan
        with pytest.raises(TypeError):
            m.abs_tol = "1"
        clone = copy.copy(m)
        assert clone.abs_tol == m.abs_tol

    @pytest.mark.parametrize(
        "operation",
        [
            lambda m: m * "2",
            lambda m: m + "2",
            lambda m: m - "2",
            lambda m: m * math.nan,
            lambda m: m + math.inf,
            lambda m: m - math.inf,
        ],
    )
    def test_rejects_invalid_scalar_operands(self, operation):
        m = Matrix([[1.0]])
        with pytest.raises((TypeError, ValueError)):
            operation(m)

    def test_rejects_shape_mismatch(self):
        a = Matrix([[1.0, 2.0]])
        b = Matrix([[1.0], [2.0]])
        with pytest.raises(ValueError):
            a * a
        with pytest.raises(ValueError):
            a + b
        with pytest.raises(ValueError):
            a - b

    def test_overflow_is_reported_without_warnings(self):
        m = Matrix([[1e308]])
        with warnings.catch_warnings():
            warnings.simplefilter("error", RuntimeWarning)
            with pytest.raises(ValueError, match="non-finite"):
                m * 10.0
            with pytest.raises(ValueError, match="non-finite"):
                m + m
            with pytest.raises(ValueError, match="non-finite"):
                m - Matrix([[-1e308]])
            with pytest.raises(ValueError, match="non-finite"):
                m * m

    def test_inverse_validation(self):
        with pytest.raises(TypeError):
            Matrix([[1.0, 2.0]]).inverse()
        with pytest.raises(ZeroDivisionError):
            Matrix([[1.0, 2.0], [2.0, 4.0]]).inverse()
        m = Matrix([[1.0, 2.0], [3.0, 4.0]])
        assert m.inverse().isclose(Matrix([[-2.0, 1.0], [1.5, -0.5]]))
        m.matrix[0, 0] = math.nan
        with warnings.catch_warnings():
            warnings.simplefilter("error", RuntimeWarning)
            with pytest.raises(ValueError, match="finite"):
                m.inverse()

    def test_determinant_validation(self):
        with pytest.raises(TypeError):
            Matrix([[1.0, 2.0]]).determinant()
        assert Matrix([[1.0, 2.0], [2.0, 4.0]]).determinant() == 0.0
        assert Matrix([[1.0, 2.0], [3.0, 4.0]]).determinant() == pytest.approx(-2.0)
        assert Matrix([[1e-200, 0.0], [0.0, 1e-200]]).determinant() == 0.0
        m = Matrix([[1.0, 2.0], [3.0, 4.0]])
        m.matrix[0, 0] = math.nan
        with warnings.catch_warnings():
            warnings.simplefilter("error", RuntimeWarning)
            with pytest.raises(ValueError, match="finite"):
                m.determinant()
            with pytest.raises(ValueError, match="finite"):
                Matrix([[1e308, 0.0], [0.0, 1e308]]).determinant()


class TestQuadraticEquation:
    def test_scale_invariant_coefficients(self):
        assert quadratic_equation(1e-13, 0.0, -1e-13) == pytest.approx((1.0, -1.0))

    def test_large_coefficients_do_not_overflow(self):
        roots = quadratic_equation(1.0, 1e200, 1.0, abs_tol=0.0)
        assert len(roots) == 2
        assert roots[0] == pytest.approx(-1e-200, rel=1e-12)
        assert roots[1] == pytest.approx(-1e200, rel=1e-12)

    def test_stable_formula_for_small_root(self):
        roots = quadratic_equation(1.0, 1e16, 1.0, abs_tol=0.0)
        assert len(roots) == 2
        assert roots[0] == pytest.approx(-1e-16, rel=1e-12)
        assert roots[1] == pytest.approx(-1e16, rel=1e-12)

    def test_duplicate_roots(self):
        assert quadratic_equation(1.0, 2.0, 1.0) == (-1.0, -1.0)

    def test_linear_constant_and_zero_polynomial(self):
        assert quadratic_equation(0.0, 1.0, -2.0) == (2.0,)
        assert quadratic_equation(0.0, 0.0, 1.0) == ()
        assert quadratic_equation(0.0, 0.0, 0.0) == (0.0,)

    def test_no_real_solution(self):
        assert quadratic_equation(1.0, 0.0, 1.0) == ()

    @pytest.mark.parametrize(
        "coefficients",
        [
            (1e-320, 1.0, 1.0),
            (0.0, 1e-320, 1.0),
        ],
    )
    def test_rejects_non_finite_roots(self, coefficients):
        with pytest.raises(ValueError, match="not finite"):
            quadratic_equation(*coefficients, abs_tol=0.0)

    @pytest.mark.parametrize("value", ["1", None, []])
    def test_rejects_invalid_coefficient_types(self, value):
        with pytest.raises(TypeError):
            quadratic_equation(value, 1.0, 1.0)

    @pytest.mark.parametrize("value", [math.nan, math.inf])
    def test_rejects_non_finite_coefficients(self, value):
        with pytest.raises(ValueError):
            quadratic_equation(1.0, value, 1.0)

    @pytest.mark.parametrize(
        "value, exception",
        [(-1.0, ValueError), (math.nan, ValueError), ("1", TypeError)],
    )
    def test_rejects_invalid_abs_tol(self, value, exception):
        with pytest.raises(exception):
            quadratic_equation(1.0, 0.0, -1.0, abs_tol=value)


class TestCubicEquation:
    def test_scale_invariant_coefficients(self):
        roots = cubic_equation(1e-13, 1e-13, 1e-13, -1e-13)
        assert len(roots) == 1
        assert roots[0] == pytest.approx(0.5436890126920764)

    def test_large_coefficients_do_not_overflow(self):
        roots = cubic_equation(1.0, 0.0, 0.0, -1.0)
        assert roots == pytest.approx((1.0,))
        assert cubic_equation(1e200, 0.0, 0.0, -1e200) == pytest.approx((1.0,))

    @pytest.mark.parametrize("epsilon", [1e-200, 1e-300, 1e-320])
    def test_tiny_terms_do_not_underflow(self, epsilon):
        roots = cubic_equation(1.0, 0.0, epsilon, epsilon)
        assert len(roots) == 1
        root = roots[0]
        terms = (root**3, epsilon * root, epsilon)
        residual = sum(terms)
        scale = max(abs(term) for term in terms)
        assert abs(residual) <= 1e-12 * scale

        roots = cubic_equation(1.0, 0.0, -epsilon, 0.0)
        assert len(roots) == 3
        expected = [-math.sqrt(epsilon), 0.0, math.sqrt(epsilon)]
        assert sorted(roots) == pytest.approx(expected, rel=1e-3)

    def test_tiny_linear_term_with_zero_constant(self):
        assert cubic_equation(1.0, 0.0, 1e-300, 0.0) == (0.0,)

    def test_triple_root(self):
        assert cubic_equation(1.0, -3.0, 3.0, -1.0) == pytest.approx((1.0, 1.0, 1.0))

    def test_three_real_roots(self):
        roots = cubic_equation(1.0, 0.0, -1.0, 0.0)
        assert len(roots) == 3
        assert sorted(roots) == pytest.approx([-1.0, 0.0, 1.0], abs=1e-12)

    def test_quadratic_fallback(self):
        roots = cubic_equation(0.0, 1.0, -3.0, 2.0)
        assert sorted(roots) == pytest.approx([1.0, 2.0])

    def test_zero_polynomial(self):
        assert cubic_equation(0.0, 0.0, 0.0, 0.0) == (0.0,)

    @pytest.mark.parametrize("value", ["1", None, []])
    def test_rejects_invalid_coefficient_types(self, value):
        with pytest.raises(TypeError):
            cubic_equation(value, 1.0, 1.0, 1.0)

    @pytest.mark.parametrize("value", [math.nan, math.inf])
    def test_rejects_non_finite_coefficients(self, value):
        with pytest.raises(ValueError):
            cubic_equation(1.0, value, 1.0, 1.0)


class TestBinomialCoefficient:
    @pytest.mark.parametrize(
        "k, i, expected",
        [(0, 0, 1.0), (5, 2, 10.0), (5, 3, 10.0), (5, 5, 1.0), (5, 7, 0.0)],
    )
    def test_known_values(self, k, i, expected):
        assert binomial_coefficient(k, i) == expected

    def test_large_k_with_small_i_is_fast(self):
        assert binomial_coefficient(1_000_000, 1) == 1_000_000.0
        assert binomial_coefficient(1_000_000, 999_999) == 1_000_000.0

    def test_overflow_raises_explicit_error(self):
        with pytest.raises(OverflowError, match="too large"):
            binomial_coefficient(1_000_000, 500_000)
        with pytest.raises(OverflowError, match="too large"):
            binomial_coefficient(10**400, 1)

    @pytest.mark.parametrize(
        "k, i, exception",
        [
            (-1, 1, ValueError),
            (1, -1, ValueError),
            (1.0, 1, TypeError),
            (1, 2.0, TypeError),
            ("1", 1, TypeError),
        ],
    )
    def test_rejects_invalid_arguments(self, k, i, exception):
        with pytest.raises(exception):
            binomial_coefficient(k, i)


class TestNumpySolvers:
    A = [[2.0, 1.0], [1.0, 3.0]]

    def test_solve_vector_and_matrix(self):
        expected_vector = [1.0, 2.0]
        b = [
            self.A[0][0] * expected_vector[0] + self.A[0][1] * expected_vector[1],
            self.A[1][0] * expected_vector[0] + self.A[1][1] * expected_vector[1],
        ]
        assert numpy_vector_solver(self.A, b) == pytest.approx(expected_vector)
        assert NumpySolver(self.A).solve_vector(iter(b)) == pytest.approx(
            expected_vector
        )
        matrix_b = np.array([[b[0], 2 * b[0]], [b[1], 2 * b[1]]], dtype=np.int64)
        result = numpy_matrix_solver(self.A, matrix_b)
        assert result.col(0) == pytest.approx(expected_vector)
        assert result.col(1) == pytest.approx([2.0, 4.0])

    def test_singular_matrix_raises_lin_alg_error(self):
        with pytest.raises(np.linalg.LinAlgError):
            numpy_vector_solver([[1.0, 2.0], [2.0, 4.0]], [1.0, 2.0])
        with pytest.raises(np.linalg.LinAlgError):
            numpy_matrix_solver([[1.0, 2.0], [2.0, 4.0]], [[1.0], [2.0]])
        with pytest.raises(np.linalg.LinAlgError):
            NumpySolver([[1.0, 2.0], [2.0, 4.0]]).solve_vector([1.0, 2.0])

    @pytest.mark.parametrize(
        "A, exception",
        [
            ([[1.0, 2.0]], ValueError),
            ([[1.0, 2.0], [3.0, math.nan]], ValueError),
            ([[1.0, 2.0], [3.0, math.inf]], ValueError),
            (np.array([1.0, 2.0]), ValueError),
            ([["1.0", "2.0"], ["3.0", "4.0"]], TypeError),
        ],
    )
    def test_validates_matrix_a(self, A, exception):
        with pytest.raises(exception):
            numpy_vector_solver(A, [1.0, 2.0])
        with pytest.raises(exception):
            NumpySolver(A)

    @pytest.mark.parametrize(
        "B, exception",
        [
            ([[1.0], [2.0], [3.0]], ValueError),
            ([1.0, 2.0, 3.0], ValueError),
            (np.array([[1.0], [2.0]]), ValueError),
            ([[1.0], [math.nan]], ValueError),
            ([[1.0], [math.inf]], ValueError),
            (["1", "2"], TypeError),
            ("12", TypeError),
        ],
    )
    def test_validates_vector_b(self, B, exception):
        with pytest.raises(exception):
            numpy_vector_solver(self.A, B)

    @pytest.mark.parametrize(
        "B, exception",
        [
            ([[1.0, 2.0]], ValueError),
            ([1.0, 2.0], ValueError),
            ([[1.0, 2.0], [math.nan, 3.0]], ValueError),
            ([[1.0, 2.0], [3.0, math.inf]], ValueError),
            ([[1.0, "2.0"], [3.0, 4.0]], TypeError),
        ],
    )
    def test_validates_matrix_b(self, B, exception):
        with pytest.raises(exception):
            numpy_matrix_solver(self.A, B)
        with pytest.raises(exception):
            NumpySolver(self.A).solve_matrix(B)


class TestTridiagonalValidation:
    def test_accepts_c_with_n_minus_1_and_n_items(self):
        expected = tridiagonal_vector_solver(([0, 1], [4, 4], [1]), [5, 5])
        assert tridiagonal_vector_solver(
            ([0, 1], [4, 4], [1, 99]), [5, 5]
        ) == pytest.approx(expected)

    def test_empty_system(self):
        assert tridiagonal_vector_solver(([], [], []), []) == []
        result = tridiagonal_matrix_solver(([], [], []), [])
        assert result.shape == (0, 0)

    @pytest.mark.parametrize(
        "A, B, exception",
        [
            ([], [1.0], ValueError),
            ([[0, 1]], [1.0], ValueError),
            ([[0, 1], [1], [1]], [1.0], ValueError),
            ([[0, 1], [1, 1], [1, 1, 1]], [1.0, 1.0], ValueError),
            ([[0, 1], [1, 1], [1]], [1.0, 2.0, 3.0], ValueError),
            ([[0, 1], [1, math.nan], [1]], [1.0, 2.0], ValueError),
            ([[0, 1], [1, 1], [1]], [1.0, math.inf], ValueError),
            ([[0, 1], [1, 1], [1]], ["1", "2"], TypeError),
            ([[0, 1], [1, 1], [1]], [[1.0, 2.0], [3.0, 4.0], [5.0, 6.0]], TypeError),
        ],
    )
    def test_rejects_invalid_input(self, A, B, exception):
        with pytest.raises(exception):
            tridiagonal_vector_solver(A, B)

    def test_matrix_solver_rejects_invalid_b(self):
        A = ([0, 1], [4, 4], [1])
        with pytest.raises(ValueError):
            tridiagonal_matrix_solver(A, [[1.0, 2.0]])
        with pytest.raises(ValueError):
            tridiagonal_matrix_solver(A, [[1.0, 2.0], [math.nan, 4.0]])
        with pytest.raises(ValueError):
            tridiagonal_matrix_solver(A, [1.0, 2.0])

    def test_singular_matrix_raises_zero_division_error(self):
        with pytest.raises(ZeroDivisionError, match="singular matrix"):
            tridiagonal_vector_solver(([0, 1], [0, 4], [1]), [5, 5])
        with pytest.raises(ZeroDivisionError, match="singular matrix"):
            tridiagonal_vector_solver(([0, 1], [4, 0], [0]), [5, 5])

    def test_overflow_is_reported_without_warnings(self):
        with warnings.catch_warnings():
            warnings.simplefilter("error", RuntimeWarning)
            with pytest.raises(ValueError, match="non-finite"):
                tridiagonal_vector_solver(([0], [1e-308], []), [1e308])
            with pytest.raises(ValueError, match="non-finite"):
                tridiagonal_matrix_solver(([0], [1e-308], []), np.array([[1e308]]))
