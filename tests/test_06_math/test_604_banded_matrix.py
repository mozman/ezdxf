# Copyright (c) 2020-2026, Manfred Moitzi
# License: MIT License
from typing import Iterable
import warnings

import pytest
import math
import numpy as np

from ezdxf.math import linalg as py_linalg
from ezdxf.math.linalg import (
    Matrix,
    detect_banded_matrix,
    compact_banded_matrix,
    BandedMatrixLU,
    banded_matrix,
)
from ezdxf.math.legacy import gauss_vector_solver

try:
    from ezdxf.acc import np_support
except ImportError:
    np_support = None

BANDED_IMPLEMENTATIONS = [
    pytest.param(
        (
            py_linalg._lu_decompose,
            py_linalg._solve_vector_banded_matrix,
        ),
        id="python",
    )
]
if np_support is not None:
    BANDED_IMPLEMENTATIONS.append(
        pytest.param(
            (
                np_support.lu_decompose,
                np_support.solve_vector_banded_matrix,
            ),
            id="cython",
        )
    )


@pytest.fixture(params=BANDED_IMPLEMENTATIONS)
def banded_functions(request):
    return request.param


BANDED_MATRIX = Matrix(
    matrix=[
        [3, 1, 0, 0, 0, 0, 0],
        [4, 1, 5, 0, 0, 0, 0],
        [9, 2, 6, 5, 0, 0, 0],
        [0, 3, 5, 8, 9, 0, 0],
        [0, 0, 7, 9, 3, 2, 0],
        [0, 0, 0, 3, 8, 4, 6],
        [0, 0, 0, 0, 2, 4, 4],
    ]
)
TRICKY = Matrix(
    matrix=[
        [3, 1, 0, 0, 0, 0, 1],
        [4, 1, 5, 0, 0, 0, 0],
        [9, 2, 6, 5, 0, 0, 0],
        [0, 3, 5, 8, 9, 0, 0],
        [0, 0, 7, 9, 3, 2, 0],
        [0, 0, 0, 3, 8, 4, 6],
        [0, 1, 0, 0, 2, 4, 4],
    ]
)


def are_close_vectors(v1: Iterable[float], v2: Iterable[float], abs_tol: float = 1e-12):
    for i, j in zip(v1, v2):
        assert math.isclose(i, j, abs_tol=abs_tol)


def test_detect_banded_matrix():
    m1, m2 = detect_banded_matrix(BANDED_MATRIX)
    assert (m1, m2) == (2, 1)

    m1, m2 = detect_banded_matrix(TRICKY, check_all=False)
    assert (m1, m2) == (2, 1)

    m1, m2 = detect_banded_matrix(TRICKY, check_all=True)
    assert (m1, m2) == (5, 6)

    assert detect_banded_matrix(Matrix(shape=(10, 10))) == (0, 0)

    identity = Matrix.identity(shape=(10, 10))
    assert detect_banded_matrix(identity) == (0, 0)


def test_compact_banded_matrix():
    m1, m2 = detect_banded_matrix(BANDED_MATRIX)
    m = compact_banded_matrix(BANDED_MATRIX, m1, m2)
    assert m.ncols == 4
    assert m.nrows == 7
    assert m.col(0) == [0, 0, 9, 3, 7, 3, 2]
    assert m.col(1) == [0, 4, 2, 5, 9, 8, 4]
    assert m.col(2) == [3, 1, 6, 8, 3, 4, 4]
    assert m.col(3) == [1, 5, 5, 9, 2, 6, 0]


B1 = [5, 3, 2, 6, 8, 2, 1]
B2 = [9, 1, 7, 6, 4, 5, 0]
B3 = [0, 9, 3, 7, 1, 9, 9]

CHK1 = gauss_vector_solver(BANDED_MATRIX.matrix, B1)
CHK2 = gauss_vector_solver(BANDED_MATRIX.matrix, B2)
CHK3 = gauss_vector_solver(BANDED_MATRIX.matrix, B3)


def test_solve_banded_matrix_vector():
    m, m1, m2 = banded_matrix(BANDED_MATRIX)
    lu = BandedMatrixLU(m, m1, m2)
    are_close_vectors(lu.solve_vector(B1), CHK1)
    are_close_vectors(lu.solve_vector(B2), CHK2)
    are_close_vectors(lu.solve_vector(B3), CHK3)


def test_solve_banded_matrix_matrix():
    m, m1, m2 = banded_matrix(BANDED_MATRIX)
    lu = BandedMatrixLU(m, m1, m2)
    mat_B = np.array(list(zip(B1, B2, B3)))
    r = lu.solve_matrix(mat_B)
    are_close_vectors(r.col(0), CHK1)
    are_close_vectors(r.col(1), CHK2)
    are_close_vectors(r.col(2), CHK3)


def test_solve_banded_matrix_vector_rejects_2d_input():
    m, m1, m2 = banded_matrix(BANDED_MATRIX)
    lu = BandedMatrixLU(m, m1, m2)
    with pytest.raises(ValueError, match="vector must be a 1D array"):
        lu.solve_vector(np.array([[value] for value in B1]))


def test_solve_banded_matrix_vector_rejects_wrong_length():
    m, m1, m2 = banded_matrix(BANDED_MATRIX)
    lu = BandedMatrixLU(m, m1, m2)
    with pytest.raises(
        ValueError, match="item count of vector must match matrix row count"
    ):
        lu.solve_vector(B1[:-1])


def test_banded_matrix_lu_rejects_invalid_band_counts():
    m, m1, m2 = banded_matrix(BANDED_MATRIX)
    with pytest.raises(ValueError):
        BandedMatrixLU(m, m.nrows + 1, m2)
    with pytest.raises(ValueError):
        BandedMatrixLU(m, -1, m2)
    with pytest.raises(TypeError):
        BandedMatrixLU(m, 1.0, m2)


@pytest.mark.parametrize(
    "compact_matrix,m1,m2",
    [
        pytest.param(np.zeros((3, 3), dtype=np.float64), 1, 1, id="all-zero"),
        pytest.param(
            np.array([[1.0], [0.0]], dtype=np.float64),
            0,
            0,
            id="diagonal-final-zero-pivot",
        ),
        pytest.param(
            compact_banded_matrix(Matrix(matrix=np.diag([1.0, 1.0, 0.0])), 1, 1).matrix,
            1,
            1,
            id="banded-final-zero-pivot",
        ),
    ],
)
def test_banded_matrix_lu_raises_zero_division_error_for_singular_matrix(
    compact_matrix, m1, m2
):
    matrix = Matrix(matrix=compact_matrix)
    with warnings.catch_warnings():
        warnings.simplefilter("error", RuntimeWarning)
        with pytest.raises(ZeroDivisionError):
            BandedMatrixLU(matrix, m1, m2)


class TestBandedMatrixValidation:
    def test_accepts_fortran_order_and_read_only_input(self, banded_functions):
        lu_decompose, solve_vector = banded_functions
        m, m1, m2 = banded_matrix(BANDED_MATRIX)
        matrix = np.asfortranarray(m.matrix)
        matrix.flags.writeable = False
        upper, lower, index = lu_decompose(matrix, m1, m2)
        assert upper.flags.c_contiguous
        assert lower.flags.c_contiguous
        assert index.dtype == np.int32
        assert index.flags.c_contiguous
        result = solve_vector(np.array(B1), upper, lower, index, m1, m2)
        are_close_vectors(result, CHK1)

    def test_accepts_read_only_decomposition_arrays(self, banded_functions):
        lu_decompose, solve_vector = banded_functions
        m, m1, m2 = banded_matrix(BANDED_MATRIX)
        upper, lower, index = lu_decompose(m.matrix, m1, m2)
        for array in (upper, lower, index):
            array.flags.writeable = False
        vector = np.array(B1, dtype=np.float64)
        control = vector.copy()
        result = solve_vector(vector, upper, lower, index, m1, m2)
        are_close_vectors(result, CHK1)
        np.testing.assert_array_equal(vector, control)

    def test_solve_converts_vector_and_does_not_modify_input(self, banded_functions):
        lu_decompose, solve_vector = banded_functions
        m, m1, m2 = banded_matrix(BANDED_MATRIX)
        upper, lower, index = lu_decompose(m.matrix, m1, m2)
        for dtype in (np.int64, np.float32):
            vector = np.array(B1, dtype=dtype)
            control = vector.copy()
            result = solve_vector(vector, upper, lower, index, m1, m2)
            assert result.dtype == np.float64
            assert result.flags.c_contiguous
            assert result is not vector
            np.testing.assert_array_equal(vector, control)
            are_close_vectors(result, CHK1)
        result = solve_vector(list(B1), upper, lower, index, m1, m2)
        are_close_vectors(result, CHK1)

    @pytest.mark.parametrize(
        "shape,m1,m2",
        [
            ((3, 2), 2, 1),
            ((3, 4), 1, 1),
            ((3,), 0, 0),
            ((3, 3, 1), 0, 0),
            ((3, 6), 4, 1),
        ],
    )
    def test_lu_rejects_invalid_shapes(self, banded_functions, shape, m1, m2):
        lu_decompose, _ = banded_functions
        matrix = np.zeros(shape, dtype=np.float64)
        with pytest.raises(ValueError):
            lu_decompose(matrix, m1, m2)

    @pytest.mark.parametrize("dtype", [np.int32, np.float32])
    def test_lu_rejects_wrong_dtype(self, banded_functions, dtype):
        lu_decompose, _ = banded_functions
        matrix = np.zeros((3, 3), dtype=dtype)
        with pytest.raises(ValueError):
            lu_decompose(matrix, 1, 1)

    def test_lu_rejects_non_ndarray(self, banded_functions):
        lu_decompose, _ = banded_functions
        with pytest.raises(TypeError):
            lu_decompose([[1.0, 0.0, 0.0], [0.0, 1.0, 0.0], [0.0, 0.0, 1.0]], 1, 1)

    @pytest.mark.parametrize(
        "m1,m2,exception",
        [
            (-1, 0, ValueError),
            (0, -1, ValueError),
            (1.0, 0, TypeError),
            (0, "1", TypeError),
            (2**31, 0, ValueError),
            (2, 2**31 - 1, ValueError),
        ],
    )
    def test_lu_rejects_invalid_band_counts(self, banded_functions, m1, m2, exception):
        lu_decompose, _ = banded_functions
        matrix = np.zeros((3, 3), dtype=np.float64)
        with pytest.raises(exception):
            lu_decompose(matrix, m1, m2)

    def test_lu_raises_zero_division_error_for_singular_matrix(self, banded_functions):
        lu_decompose, _ = banded_functions
        matrix = np.zeros((3, 3), dtype=np.float64)
        with warnings.catch_warnings():
            warnings.simplefilter("error", RuntimeWarning)
            with pytest.raises(ZeroDivisionError):
                lu_decompose(matrix, 1, 1)

    @pytest.mark.parametrize(
        "matrix,m1,m2",
        [
            pytest.param(
                np.array([[1.0], [0.0]], dtype=np.float64),
                0,
                0,
                id="diagonal-final-zero-pivot",
            ),
            pytest.param(
                compact_banded_matrix(
                    Matrix(matrix=np.diag([1.0, 1.0, 0.0])), 1, 1
                ).matrix,
                1,
                1,
                id="banded-final-zero-pivot",
            ),
        ],
    )
    def test_lu_raises_zero_division_error_for_final_zero_pivot(
        self, banded_functions, matrix, m1, m2
    ):
        lu_decompose, _ = banded_functions
        with warnings.catch_warnings():
            warnings.simplefilter("error", RuntimeWarning)
            with pytest.raises(ZeroDivisionError):
                lu_decompose(matrix, m1, m2)

    @pytest.mark.parametrize(
        "matrix,m1,m2",
        [
            pytest.param(Matrix(matrix=np.diag([2.0, 3.0, 4.0])), 0, 0, id="m1=0-m2=0"),
            pytest.param(
                Matrix(
                    matrix=[
                        [2.0, 0.0, 0.0],
                        [1.0, 3.0, 0.0],
                        [0.0, 2.0, 4.0],
                    ]
                ),
                1,
                0,
                id="m1=1-m2=0",
            ),
            pytest.param(
                Matrix(
                    matrix=[
                        [2.0, 1.0, 0.0],
                        [0.0, 3.0, 2.0],
                        [0.0, 0.0, 4.0],
                    ]
                ),
                0,
                1,
                id="m1=0-m2=1",
            ),
        ],
    )
    def test_solve_banded_matrices_with_zero_band_width(
        self, banded_functions, matrix, m1, m2
    ):
        lu_decompose, solve_vector = banded_functions
        compact = compact_banded_matrix(matrix, m1, m2).matrix
        upper, lower, index = lu_decompose(compact, m1, m2)
        expected = np.ones(matrix.nrows, dtype=np.float64)
        rhs = matrix.matrix @ expected
        result = solve_vector(rhs, upper, lower, index, m1, m2)
        are_close_vectors(result, expected)

    def test_solve_rejects_invalid_arrays(self, banded_functions):
        lu_decompose, solve_vector = banded_functions
        m, m1, m2 = banded_matrix(BANDED_MATRIX)
        upper, lower, index = lu_decompose(m.matrix, m1, m2)
        n = upper.shape[0]
        vector = np.array(B1, dtype=np.float64)

        with pytest.raises(ValueError, match="vector must be a 1D array"):
            solve_vector(np.zeros((n, 1)), upper, lower, index, m1, m2)
        with pytest.raises(
            ValueError, match="item count of vector must match matrix row count"
        ):
            solve_vector(np.zeros(n - 1), upper, lower, index, m1, m2)
        with pytest.raises(ValueError):
            solve_vector(
                vector, np.zeros((n, 3), dtype=np.float64), lower, index, m1, m2
            )
        with pytest.raises(ValueError):
            solve_vector(
                vector, upper, np.zeros((n, 1), dtype=np.float64), index, m1, m2
            )
        with pytest.raises(ValueError):
            solve_vector(
                vector,
                upper,
                lower,
                np.zeros((n - 1,), dtype=np.int32),
                m1,
                m2,
            )
        with pytest.raises(ValueError):
            solve_vector(vector, upper.astype(np.int64), lower, index, m1, m2)
        with pytest.raises(ValueError):
            solve_vector(vector, upper, lower.astype(np.float32), index, m1, m2)
        with pytest.raises(ValueError):
            solve_vector(vector, upper, lower, index.astype(np.int64), m1, m2)

        upper_storage = np.zeros((n, upper.shape[1] * 2), dtype=np.float64)
        non_contiguous_upper = upper_storage[:, ::2]
        assert not non_contiguous_upper.flags.c_contiguous
        with pytest.raises(ValueError):
            solve_vector(vector, non_contiguous_upper, lower, index, m1, m2)
        with pytest.raises(ValueError):
            solve_vector(vector, np.asfortranarray(upper), lower, index, m1, m2)
        with pytest.raises(ValueError):
            solve_vector(vector, upper, np.asfortranarray(lower), index, m1, m2)
        index_storage = np.zeros(n * 2, dtype=np.int32)
        non_contiguous_index = index_storage[::2]
        assert not non_contiguous_index.flags.c_contiguous
        with pytest.raises(ValueError):
            solve_vector(vector, upper, lower, non_contiguous_index, m1, m2)

        with pytest.raises(TypeError):
            solve_vector(vector, upper.tolist(), lower, index, m1, m2)
        with pytest.raises(TypeError):
            solve_vector(vector, upper, lower.tolist(), index, m1, m2)
        with pytest.raises(TypeError):
            solve_vector(vector, upper, lower, index.tolist(), m1, m2)

        with pytest.raises(ValueError):
            solve_vector(vector, upper, lower, index, n + 1, m2)
        with pytest.raises(ValueError):
            solve_vector(vector, upper, lower, index, -1, m2)
        with pytest.raises(ValueError):
            solve_vector(vector, upper, lower, index, m1, -1)
        with pytest.raises(TypeError):
            solve_vector(vector, upper, lower, index, 1.0, m2)
        with pytest.raises(ValueError):
            solve_vector(vector, upper, lower, index, m1, 2**31)

    @pytest.mark.parametrize(
        "row,value",
        [(0, 0), (0, -2), (0, 4), (0, 7), (0, 8), (1, 1), (6, 1)],
    )
    def test_solve_rejects_invalid_pivot_indices(self, banded_functions, row, value):
        lu_decompose, solve_vector = banded_functions
        m, m1, m2 = banded_matrix(BANDED_MATRIX)
        upper, lower, index = lu_decompose(m.matrix, m1, m2)
        invalid_index = index.copy()
        invalid_index[row] = value
        with pytest.raises(ValueError):
            solve_vector(np.array(B1), upper, lower, invalid_index, m1, m2)

    def test_solve_raises_zero_division_error_for_singular_matrix(
        self, banded_functions
    ):
        _, solve_vector = banded_functions
        upper = np.array([[1.0, 0.0, 0.0], [0.0, 0.0, 0.0]])
        lower = np.zeros((2, 1), dtype=np.float64)
        index = np.array([1, 2], dtype=np.int32)
        with warnings.catch_warnings():
            warnings.simplefilter("error", RuntimeWarning)
            with pytest.raises(ZeroDivisionError):
                solve_vector(np.array([1.0, 2.0]), upper, lower, index, 1, 1)

    def test_pure_lu_output_works_with_cython_solver(self):
        if np_support is None:
            pytest.skip("Cython extension is not available")
        m, m1, m2 = banded_matrix(BANDED_MATRIX)
        upper, lower, index = py_linalg._lu_decompose(m.matrix, m1, m2)
        result = np_support.solve_vector_banded_matrix(
            np.array(B1), upper, lower, index, m1, m2
        )
        are_close_vectors(result, CHK1)

    def test_cython_lu_output_works_with_pure_solver(self):
        if np_support is None:
            pytest.skip("Cython extension is not available")
        m, m1, m2 = banded_matrix(BANDED_MATRIX)
        upper, lower, index = np_support.lu_decompose(m.matrix, m1, m2)
        result = py_linalg._solve_vector_banded_matrix(
            np.array(B1), upper, lower, index, m1, m2
        )
        are_close_vectors(result, CHK1)


class TestBandedHelpersValidation:
    def test_rejects_invalid_matrix(self):
        with pytest.raises(TypeError):
            detect_banded_matrix([[1.0]])
        with pytest.raises(TypeError):
            compact_banded_matrix([[1.0]], 0, 0)
        with pytest.raises(TypeError, match="Square matrix"):
            compact_banded_matrix(Matrix(shape=(2, 3)), 0, 0)
        with pytest.raises(TypeError, match="Square matrix"):
            detect_banded_matrix(Matrix(shape=(2, 3)))

    def test_rejects_non_finite_matrix(self):
        matrix = Matrix([[1.0, 0.0], [0.0, 1.0]])
        matrix.matrix[0, 0] = math.nan
        with pytest.raises(ValueError, match="finite"):
            detect_banded_matrix(matrix)
        with pytest.raises(ValueError, match="finite"):
            compact_banded_matrix(matrix, 0, 0)
        with pytest.raises(ValueError, match="finite"):
            banded_matrix(matrix)

    @pytest.mark.parametrize(
        "m1, m2, exception",
        [
            (-1, 0, ValueError),
            (0, -1, ValueError),
            (1.0, 0, TypeError),
            (0, "1", TypeError),
            (2**31, 0, ValueError),
            (0, 2**31, ValueError),
        ],
    )
    def test_rejects_invalid_band_widths(self, m1, m2, exception):
        matrix = Matrix(shape=(3, 3))
        with pytest.raises(exception):
            compact_banded_matrix(matrix, m1, m2)

    def test_caps_band_widths_to_matrix_size(self):
        matrix = Matrix(
            [
                [1.0, 2.0, 3.0],
                [4.0, 5.0, 6.0],
                [7.0, 8.0, 9.0],
            ]
        )
        compact = compact_banded_matrix(matrix, 100, 100)
        assert compact.shape == (3, 7)

    @pytest.mark.parametrize("m1, m2", [(0, 0), (0, 1), (1, 0)])
    def test_rejects_non_zero_entries_outside_band(self, m1, m2):
        matrix = Matrix([[1.0, 2.0], [3.0, 4.0]])
        with pytest.raises(ValueError, match="outside"):
            compact_banded_matrix(matrix, m1, m2)

    def test_empty_matrix(self):
        empty = Matrix()
        assert detect_banded_matrix(empty) == (0, 0)
        assert compact_banded_matrix(empty, 0, 0).shape == (0, 1)
        compact, m1, m2 = banded_matrix(empty)
        assert (m1, m2) == (0, 0)
        assert compact.shape == (0, 1)


class TestBandedFiniteValidation:
    def test_lu_rejects_non_finite_matrix(self, banded_functions):
        lu_decompose, _ = banded_functions
        m, m1, m2 = banded_matrix(BANDED_MATRIX)
        for value in (math.nan, math.inf):
            matrix = m.matrix.copy()
            matrix[0, 0] = value
            with pytest.raises(ValueError, match="finite"):
                lu_decompose(matrix, m1, m2)

    def test_solve_rejects_non_finite_rhs(self, banded_functions):
        _, solve_vector = banded_functions
        m, m1, m2 = banded_matrix(BANDED_MATRIX)
        upper, lower, index = py_linalg._lu_decompose(m.matrix, m1, m2)
        for value in (math.nan, math.inf):
            with pytest.raises(ValueError, match="finite"):
                solve_vector(
                    np.array([value] + B1[1:]),
                    upper,
                    lower,
                    index,
                    m1,
                    m2,
                )
            with pytest.raises(ValueError):
                solve_vector(
                    [value] + B1[1:],
                    upper,
                    lower,
                    index,
                    m1,
                    m2,
                )

    def test_solve_rejects_non_finite_decomposition(self, banded_functions):
        _, solve_vector = banded_functions
        m, m1, m2 = banded_matrix(BANDED_MATRIX)
        upper, lower, index = py_linalg._lu_decompose(m.matrix, m1, m2)
        for value in (math.nan, math.inf):
            bad_upper = upper.copy()
            bad_upper[0, 0] = value
            with pytest.raises(ValueError, match="upper must contain finite"):
                solve_vector(B1, bad_upper, lower, index, m1, m2)
            bad_lower = lower.copy()
            bad_lower[0, 0] = value
            with pytest.raises(ValueError, match="lower must contain finite"):
                solve_vector(B1, upper, bad_lower, index, m1, m2)

    def test_solve_accepts_generator_vector(self, banded_functions):
        _, solve_vector = banded_functions
        m, m1, m2 = banded_matrix(BANDED_MATRIX)
        upper, lower, index = py_linalg._lu_decompose(m.matrix, m1, m2)
        result = solve_vector((value for value in B1), upper, lower, index, m1, m2)
        are_close_vectors(result, CHK1)

    def test_overflow_is_reported_without_warnings(self, banded_functions):
        lu_decompose, solve_vector = banded_functions
        overflow_matrix = np.array(
            [[0.0, 1.0, -1e308], [1.0, 1e308, 0.0]], dtype=np.float64
        )
        with warnings.catch_warnings():
            warnings.simplefilter("error", RuntimeWarning)
            with pytest.raises(ValueError, match="non-finite"):
                lu_decompose(overflow_matrix, 1, 1)

        m, m1, m2 = banded_matrix(BANDED_MATRIX)
        upper, lower, index = lu_decompose(m.matrix, m1, m2)
        upper = upper.copy()
        lower = lower.copy()
        upper[0, 0] = 1e308
        lower[0, 0] = 1e308
        with warnings.catch_warnings():
            warnings.simplefilter("error", RuntimeWarning)
            with pytest.raises(ValueError, match="non-finite"):
                solve_vector(
                    np.full(m.nrows, 1e308),
                    upper,
                    lower,
                    index,
                    m1,
                    m2,
                )


class TestBandedMatrixLUSolveMatrixValidation:
    def test_solve_matrix_accepts_generator_and_ndarray(self):
        m, m1, m2 = banded_matrix(BANDED_MATRIX)
        lu = BandedMatrixLU(m, m1, m2)
        rows = ((B1[i], B2[i], B3[i]) for i in range(len(B1)))
        result = lu.solve_matrix(rows)
        are_close_vectors(result.col(0), CHK1)
        are_close_vectors(result.col(1), CHK2)
        are_close_vectors(result.col(2), CHK3)
        array_b = np.array(list(zip(B1, B2, B3)), dtype=np.int64)
        control = array_b.copy()
        result = lu.solve_matrix(array_b)
        are_close_vectors(result.col(0), CHK1)
        np.testing.assert_array_equal(array_b, control)

    def test_solve_matrix_validates_b(self):
        m, m1, m2 = banded_matrix(BANDED_MATRIX)
        lu = BandedMatrixLU(m, m1, m2)
        with pytest.raises(ValueError, match="Row count"):
            lu.solve_matrix(list(zip(B1, B2, B3))[:-1])
        with pytest.raises(ValueError):
            lu.solve_matrix(B1[:-1])
        with pytest.raises(ValueError):
            lu.solve_matrix(np.array(B1))
        bad = np.array(list(zip(B1, B2, B3)), dtype=np.float64)
        bad[0, 0] = math.nan
        with pytest.raises(ValueError, match="finite"):
            lu.solve_matrix(bad)
        with pytest.raises(ValueError, match="finite"):
            lu.solve_matrix([[math.inf, 1.0]] * len(B1))
        with pytest.raises(TypeError):
            lu.solve_matrix([["1", "2"]] * len(B1))

    def test_solve_matrix_validates_decomposition_once(self):
        m, m1, m2 = banded_matrix(BANDED_MATRIX)
        lu = BandedMatrixLU(m, m1, m2)
        lu.upper[0, 0] = math.nan
        with warnings.catch_warnings():
            warnings.simplefilter("error", RuntimeWarning)
            with pytest.raises(ValueError, match="upper must contain finite"):
                lu.solve_matrix(np.array(list(zip(B1, B2, B3))))

    def test_solve_matrix_pure_python_path(self, monkeypatch):
        m, m1, m2 = banded_matrix(BANDED_MATRIX)
        mat_b = np.array(list(zip(B1, B2, B3)), dtype=np.float64)
        monkeypatch.setattr(py_linalg, "USE_C_EXT", False)
        result = BandedMatrixLU(m, m1, m2).solve_matrix(mat_b)
        are_close_vectors(result.col(0), CHK1)
        are_close_vectors(result.col(1), CHK2)
        are_close_vectors(result.col(2), CHK3)

    def test_empty_banded_system(self):
        compact, m1, m2 = banded_matrix(Matrix())
        lu = BandedMatrixLU(compact, m1, m2)
        assert lu.nrows == 0
        assert lu.solve_vector([]) == []
        assert lu.solve_matrix([]).shape == (0, 0)
        assert lu.solve_matrix(np.empty((0, 3))).shape == (0, 3)


if __name__ == "__main__":
    pytest.main([__file__])
