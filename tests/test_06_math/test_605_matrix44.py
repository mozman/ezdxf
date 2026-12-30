# Copyright (c) 2010-2026, Manfred Moitzi
# License: MIT License
import pytest
import pickle
from math import radians, sin, cos, pi, isclose, nan, inf
import numpy as np

# Import from 'ezdxf.math._matrix44' to test Python implementation
from ezdxf.math import (
    Vec3,
    close_vectors,
    has_matrix_2d_stretching,
    has_matrix_3d_stretching,
)
from ezdxf.math._matrix44 import Matrix44
from ezdxf.acc import USE_C_EXT

m44_classes = [Matrix44]

if USE_C_EXT:
    from ezdxf.acc.matrix44 import Matrix44 as CMatrix44

    m44_classes.append(CMatrix44)


@pytest.fixture(params=m44_classes)
def m44(request):
    return request.param


def diag(values, m44_cls):
    m = m44_cls()
    for i, value in enumerate(values):
        m[i, i] = value
    return m


class OnlyIndex:
    def __init__(self, value: int):
        self.value = value

    def __index__(self):
        return self.value


def equal_matrix(m1, m2, abs_tol=1e-9):
    for row in range(4):
        for col in range(4):
            if not isclose(m1[row, col], m2[row, col], abs_tol=abs_tol):
                return False
    return True


class TestMatrix44:
    @pytest.mark.parametrize("index", [0, 1, 2, 3])
    def test_default_constructor(self, index, m44):
        matrix = m44()
        assert matrix[index, index] == 1.0

    def test_numbers_constructor(self, m44):
        matrix = m44([0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15])
        assert matrix.get_row(0) == (0.0, 1.0, 2.0, 3.0)
        assert matrix.get_row(1) == (4.0, 5.0, 6.0, 7.0)
        assert matrix.get_row(2) == (8.0, 9.0, 10.0, 11.0)
        assert matrix.get_row(3) == (12.0, 13.0, 14.0, 15.0)

    def test_row_constructor(self, m44):
        matrix = m44((0, 1, 2, 3), (4, 5, 6, 7), (8, 9, 10, 11), (12, 13, 14, 15))
        assert matrix.get_row(0) == (0.0, 1.0, 2.0, 3.0)
        assert matrix.get_row(1) == (4.0, 5.0, 6.0, 7.0)
        assert matrix.get_row(2) == (8.0, 9.0, 10.0, 11.0)
        assert matrix.get_row(3) == (12.0, 13.0, 14.0, 15.0)

    def test_invalid_row_constructor(self, m44):
        with pytest.raises(ValueError):
            m44((0, 1, 2, 3), (4, 5, 6, 7), (8, 9, 10, 11), (12, 13, 14, 15, 16))
        with pytest.raises(ValueError):
            m44(
                (0, 1, 2, 3),
                (4, 5, 6, 7),
                (8, 9, 10, 11),
                (
                    12,
                    13,
                    14,
                ),
            )

    def test_invalid_number_constructor(self, m44):
        pytest.raises(ValueError, m44, range(17))
        pytest.raises(ValueError, m44, range(15))

    def test_get_item_does_not_support_slicing(self, m44):
        with pytest.raises(TypeError):
            _ = m44()[:]

    def test_get_item_index_error(self, m44):
        with pytest.raises(IndexError):
            _ = m44()[(-1, -1)]
        with pytest.raises(IndexError):
            _ = m44()[(0, 4)]
        with pytest.raises(IndexError):
            _ = m44()[(1, -1)]
        with pytest.raises(IndexError):
            _ = m44()[4, 4]

    def test_set_item_does_not_support_slicing(self, m44):
        with pytest.raises(TypeError):
            m44()[:] = (1, 2)

    def test_set_item_index_error(self, m44):
        with pytest.raises(IndexError):
            m44()[-1, -1] = 0
        with pytest.raises(IndexError):
            m44()[4, 4] = 0

    def test_iter(self, m44):
        values = [0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15]
        matrix = m44(values)
        for v1, m1 in zip(values, matrix):
            assert v1 == m1

    def test_iter_reads_current_matrix_values(self, m44):
        matrix = m44(range(16))
        values = iter(matrix)
        assert next(values) == 0.0
        matrix[0, 1] = 99.0
        assert next(values) == 99.0

    def test_copy(self, m44):
        values = [0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15]
        m1 = m44(values)
        matrix = m1.copy()
        for v1, m1 in zip(values, matrix):
            assert v1 == m1

    def test_matrix_constructor(self, m44):
        values = [0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15]
        source = m44(values)
        matrix = m44(source)
        assert equal_matrix(matrix, source)
        # the new matrix is independent of the source matrix:
        matrix[0, 0] = 99
        assert source[0, 0] == 0

    def test_iterator_constructor(self, m44):
        values = [0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15]
        matrix = m44(iter(values))
        for v1, m1 in zip(values, matrix):
            assert v1 == m1

    def test_invalid_value_type_constructor(self, m44):
        # both implementations raise TypeError for non-numeric values
        with pytest.raises(TypeError):
            m44("0123456789abcdef")
        with pytest.raises(TypeError):
            m44([[0, 1, 2, 3], [4, 5, 6, 7], [8, 9, 10, 11], [12, 13, 14, 15]])
        with pytest.raises(TypeError):
            m44(5)

    def test_get_row_index_error(self, m44):
        with pytest.raises(IndexError):
            m44().get_row(-1)
        with pytest.raises(IndexError):
            m44().get_row(4)

    def test_get_row_rejects_index_only_object(self, m44):
        with pytest.raises(TypeError):
            m44().get_row(OnlyIndex(1))

    def test_set_row(self, m44):
        matrix = m44()
        matrix.set_row(0, (2.0, 3.0, 4.0, 5.0))
        assert matrix.get_row(0) == (2.0, 3.0, 4.0, 5.0)
        matrix.set_row(1, (6.0, 7.0, 8.0, 9.0))
        assert matrix.get_row(1) == (6.0, 7.0, 8.0, 9.0)
        matrix.set_row(2, (10.0, 11.0, 12.0, 13.0))
        assert matrix.get_row(2) == (10.0, 11.0, 12.0, 13.0)
        matrix.set_row(3, (14.0, 15.0, 16.0, 17.0))
        assert matrix.get_row(3) == (14.0, 15.0, 16.0, 17.0)

    def test_set_row_index_error(self, m44):
        with pytest.raises(IndexError):
            m44().set_row(-1, (0,))
        with pytest.raises(IndexError):
            m44().set_row(4, (0,))

    def test_get_col(self, m44):
        matrix = m44()
        assert matrix.get_col(0) == (1.0, 0.0, 0.0, 0.0)
        assert matrix.get_col(1) == (0.0, 1.0, 0.0, 0.0)
        assert matrix.get_col(2) == (0.0, 0.0, 1.0, 0.0)
        assert matrix.get_col(3) == (0.0, 0.0, 0.0, 1.0)

    def test_get_col_index_error(self, m44):
        with pytest.raises(IndexError, match="invalid col index"):
            m44().get_col(-1)
        with pytest.raises(IndexError, match="invalid col index"):
            m44().get_col(4)

    def test_set_col(self, m44):
        matrix = m44()
        matrix.set_col(0, (2.0, 3.0, 4.0, 5.0))
        assert matrix.get_col(0) == (2.0, 3.0, 4.0, 5.0)
        matrix.set_col(1, (6.0, 7.0, 8.0, 9.0))
        assert matrix.get_col(1) == (6.0, 7.0, 8.0, 9.0)
        matrix.set_col(2, (10.0, 11.0, 12.0, 13.0))
        assert matrix.get_col(2) == (10.0, 11.0, 12.0, 13.0)
        matrix.set_col(3, (14.0, 15.0, 16.0, 17.0))
        assert matrix.get_col(3) == (14.0, 15.0, 16.0, 17.0)

    def test_set_col_index_error(self, m44):
        with pytest.raises(IndexError, match="invalid col index"):
            m44().set_col(-1, (0,))
        with pytest.raises(IndexError, match="invalid col index"):
            m44().set_col(4, (0,))

    def test_set_row_accepts_partial_and_extra_values(self, m44):
        matrix = m44()
        matrix.set_row(0, ())
        assert matrix.get_row(0) == (1.0, 0.0, 0.0, 0.0)
        matrix.set_row(0, (2,))
        assert matrix.get_row(0) == (2.0, 0.0, 0.0, 0.0)
        matrix.set_row(0, (2, 3, 4, 5))
        assert matrix.get_row(0) == (2.0, 3.0, 4.0, 5.0)
        matrix.set_row(0, (6, 7, 8, 9, 10))
        assert matrix.get_row(0) == (6.0, 7.0, 8.0, 9.0)
        assert matrix.get_row(1) == (0.0, 1.0, 0.0, 0.0)
        matrix.set_row(0, (1, 2, 3, 4, "ignored"))
        assert matrix.get_row(0) == (1.0, 2.0, 3.0, 4.0)
        matrix.set_row(3, (10, 11, 12, 13, 14))
        assert matrix.get_row(3) == (10.0, 11.0, 12.0, 13.0)

    def test_set_col_accepts_partial_and_extra_values(self, m44):
        matrix = m44()
        matrix.set_col(1, ())
        assert matrix.get_col(1) == (0.0, 1.0, 0.0, 0.0)
        matrix.set_col(1, (2,))
        assert matrix.get_col(1) == (2.0, 1.0, 0.0, 0.0)
        matrix.set_col(1, (2, 3, 4, 5))
        assert matrix.get_col(1) == (2.0, 3.0, 4.0, 5.0)
        matrix.set_col(1, (6, 7, 8, 9, 10))
        assert matrix.get_col(1) == (6.0, 7.0, 8.0, 9.0)
        assert matrix.get_col(2) == (0.0, 0.0, 1.0, 0.0)
        matrix.set_col(1, (1, 2, 3, 4, "ignored"))
        assert matrix.get_col(1) == (1.0, 2.0, 3.0, 4.0)
        matrix.set_col(3, (10, 11, 12, 13, 14))
        assert matrix.get_col(3) == (10.0, 11.0, 12.0, 13.0)

    def test_is_orthogonal(self, m44):
        assert m44().is_orthogonal is True

    def test_is_cartesian(self, m44):
        assert m44().is_cartesian is True

    def test_is_finite(self, m44):
        assert m44().is_finite is True
        assert m44.translate(1, 2, 3).is_finite is True
        assert m44.scale(2, 3, 4).is_finite is True
        assert m44.x_rotate(0.5).is_finite is True
        assert m44.y_rotate(0.5).is_finite is True
        assert m44.z_rotate(0.5).is_finite is True

    @pytest.mark.parametrize("value", [nan, inf, -inf])
    @pytest.mark.parametrize("index", [(0, 0), (1, 1), (3, 3)])
    def test_is_finite_with_non_finite_entry(self, m44, value, index):
        matrix = m44()
        matrix[index] = value
        assert matrix.is_finite is False

    def test_is_finite_set_item(self, m44):
        matrix = m44()
        assert matrix.is_finite is True
        matrix[2, 1] = nan
        assert matrix.is_finite is False
        matrix[2, 1] = 0.0
        assert matrix.is_finite is True
        matrix[0, 3] = inf
        assert matrix.is_finite is False

    def test_is_finite_is_read_only(self, m44):
        matrix = m44()
        with pytest.raises(AttributeError):
            matrix.is_finite = False

    @pytest.mark.parametrize("axis", ["ux", "uy", "uz"])
    @pytest.mark.parametrize("attribute", ["is_orthogonal", "is_cartesian"])
    def test_degenerate_axis_raises_zero_division(self, m44, attribute, axis):
        matrix = m44.ucs(**{axis: (0, 0, 0)})
        with pytest.raises(ZeroDivisionError, match="^float division$"):
            getattr(matrix, attribute)

    def test_ucs_rejects_bytearray_axis(self, m44):
        with pytest.raises(TypeError):
            m44.ucs(ux=bytearray(b"123"))

    def test_ucs_accepts_2d_axis(self, m44):
        matrix = m44.ucs(ux=(1, 2))
        assert matrix.get_row(0) == (1.0, 2.0, 0.0, 0.0)

    def test_ucs_vertex_from_wcs_far_origin(self, m44):
        ucs = m44.ucs(
            ux=(0, 1, 0),
            uy=(-1, 0, 0),
            uz=(0, 0, 1),
            origin=(1e7, -2e7, 3e7),
        )
        local = Vec3(1.5, -2.5, 3.5)
        wcs = ucs.transform(local)
        assert ucs.ucs_vertex_from_wcs(wcs).isclose(local, abs_tol=1e-9)

    def test_skewed_basis_is_not_cartesian(self, m44):
        matrix = m44.ucs(ux=(0, 0, 1), uy=(1, 1, 0), uz=(0, 1, 0))
        assert matrix.is_orthogonal is False
        assert matrix.is_cartesian is False

    @pytest.mark.parametrize("scale", [(2, 2, 2), (2, 3, 4)])
    def test_scaled_matrix_is_cartesian(self, scale, m44):
        assert m44.scale(*scale).is_cartesian is True

    def test_mirrored_matrix_is_not_cartesian(self, m44):
        assert m44.scale(2, 2, -2).is_cartesian is False

    def test_near_orthogonal_right_handed_frame_is_cartesian(self, m44):
        matrix = m44.ucs(ux=(1, 0, 0), uy=(0, 1, 0), uz=(1e-10, 0, 1))
        assert matrix.is_orthogonal is True
        assert matrix.is_cartesian is True

    def test_near_orthogonal_mirrored_frame_is_not_cartesian(self, m44):
        matrix = m44.ucs(ux=(1, 0, 0), uy=(0, 1, 0), uz=(1e-10, 0, -1))
        assert matrix.is_orthogonal is True
        assert matrix.is_cartesian is False

    def test_translate(self, m44):
        t = m44.translate(10, 20, 30)
        x = diag((1.0, 1.0, 1.0, 1.0), m44)
        x[3, 0] = 10.0
        x[3, 1] = 20.0
        x[3, 2] = 30.0
        assert equal_matrix(t, x) is True

    def test_scale(self, m44):
        t = m44.scale(10, 20, 30)
        x = diag((10.0, 20.0, 30.0, 1.0), m44)
        assert equal_matrix(t, x) is True

    def test_perspective_projection(self, m44):
        m = m44.perspective_projection(0, 2, 1, 0, 1, 2)
        assert m.get_row(0) == (1.0, 0.0, 0.0, 0.0)
        assert m.get_row(1) == (0.0, 2.0, 0.0, 0.0)
        assert m.get_row(2) == (1.0, 1.0, -3.0, -1.0)
        assert m.get_row(3) == (0.0, 0.0, -4.0, 0.0)

    def test_perspective_projection_fov(self, m44):
        m = m44.perspective_projection_fov(pi / 2, 1.0, 1.0, 3.0)
        assert m.get_row(1)[0] == 0.0
        assert m[1, 1] > 0.0
        assert m[1, 1] == pytest.approx(1.0)
        assert m.get_row(1)[2:] == (0.0, 0.0)
        assert m.get_row(2)[2:] == (-2.0, -1.0)
        assert m.get_row(3) == (0.0, 0.0, -3.0, 0.0)

    def test_x_rotate(self, m44):
        alpha = radians(25)
        t = m44.x_rotate(alpha)
        x = diag((1.0, 1.0, 1.0, 1.0), m44)
        x[1, 1] = cos(alpha)
        x[2, 1] = -sin(alpha)
        x[1, 2] = sin(alpha)
        x[2, 2] = cos(alpha)
        assert equal_matrix(t, x) is True

    def test_y_rotate(self, m44):
        alpha = radians(25)
        t = m44.y_rotate(alpha)
        x = diag((1.0, 1.0, 1.0, 1.0), m44)
        x[0, 0] = cos(alpha)
        x[2, 0] = sin(alpha)
        x[0, 2] = -sin(alpha)
        x[2, 2] = cos(alpha)
        assert equal_matrix(t, x) is True

    def test_z_rotate(self, m44):
        alpha = radians(25)
        t = m44.z_rotate(alpha)
        x = diag((1.0, 1.0, 1.0, 1.0), m44)
        x[0, 0] = cos(alpha)
        x[1, 0] = -sin(alpha)
        x[0, 1] = sin(alpha)
        x[1, 1] = cos(alpha)
        assert equal_matrix(t, x) is True

    def test_chain(self, m44):
        s = m44.scale(10, 20, 30)
        t = m44.translate(10, 20, 30)

        c = m44.chain(s, t)
        x = diag((10.0, 20.0, 30.0, 1.0), m44)
        x[3, 0] = 10.0
        x[3, 1] = 20.0
        x[3, 2] = 30.0
        assert equal_matrix(c, x) is True

    def test_chain2(self, m44):
        s = m44.scale(10, 20, 30)
        t = m44.translate(10, 20, 30)
        r = m44.axis_rotate(angle=pi / 2, axis=(0.0, 0.0, 1.0))
        points = ((23.0, 97.0, 0.5), (2.0, 7.0, 13.0))

        p1 = s.transform_vertices(points)
        p1 = t.transform_vertices(p1)
        p1 = r.transform_vertices(p1)

        c = m44.chain(s, t, r)
        p2 = c.transform_vertices(points)
        assert close_vectors(p1, p2) is True

    def test_transform(self, m44):
        t = m44.scale(2.0, 0.5, 1.0)
        r = t.transform((10.0, 20.0, 30.0))
        assert r == (20.0, 10.0, 30.0)

    def test_multiply(self, m44):
        m1 = m44(range(16))
        m2 = m44(range(16))
        res = m1 * m2
        expected = m44(
            (56.0, 62.0, 68.0, 74.0),
            (152.0, 174.0, 196.0, 218.0),
            (248.0, 286.0, 324.0, 362.0),
            (344.0, 398.0, 452.0, 506.0),
        )
        assert equal_matrix(res, expected)
        # __matmul__()
        res = m1 @ m2
        assert equal_matrix(res, expected)

    def test_multiply_inplace_with_self(self, m44):
        matrix = m44(range(16))
        expected = matrix * matrix
        matrix *= matrix
        assert tuple(matrix) == tuple(expected)
        assert matrix.get_row(1) == (152.0, 174.0, 196.0, 218.0)

    def test_multiplication_rejects_non_matrix_operand(self, m44):
        matrix = m44()
        with pytest.raises(TypeError):
            _ = matrix * object()
        with pytest.raises(TypeError):
            _ = matrix @ object()
        with pytest.raises(TypeError):
            matrix *= object()

    def test_index_requires_tuple_and_ignores_extra_items(self, m44):
        matrix = m44(range(16))
        assert matrix[0, 1, 2] == matrix[0, 1]
        with pytest.raises(TypeError):
            _ = matrix[[0, 1]]
        assert matrix[0.5, 0] == matrix[0, 0]
        with pytest.raises(TypeError):
            matrix[[0, 1]] = 1.0
        changed = m44()
        changed[0.5, 0] = 99
        assert changed[0, 0] == 99.0

    def test_scalar_return_types(self, m44):
        matrix = m44(range(16))
        assert type(matrix[0, 0]) is float
        assert all(type(value) is float for value in matrix.get_row(0))
        assert all(type(value) is float for value in matrix.get_col(0))
        assert all(type(value) is float for value in matrix)
        assert type(matrix.determinant()) is float
        assert all(type(value) is float for value in matrix.get_2d_transformation())

    def test_subclass_operations_return_base_matrix(self, m44):
        class SubMatrix(m44):
            pass

        matrix = SubMatrix(range(16))
        assert type(matrix.copy()) is m44
        assert type(matrix * m44()) is m44
        assert type(matrix @ m44()) is m44
        assert type(SubMatrix.scale(2)) is m44
        assert type(SubMatrix.translate(1, 2, 3)) is m44
        assert type(SubMatrix.x_rotate(0.5)) is m44
        assert type(SubMatrix.y_rotate(0.5)) is m44
        assert type(SubMatrix.z_rotate(0.5)) is m44
        assert type(SubMatrix.axis_rotate((0, 0, 1), 0.5)) is m44
        assert type(SubMatrix.xyz_rotate(0.5, 0.5, 0.5)) is m44
        assert type(SubMatrix.shear_xy(0.5, 0.5)) is m44
        assert type(SubMatrix.perspective_projection(0, 2, 1, 0, 1, 2)) is m44
        assert type(SubMatrix.perspective_projection_fov(1, 1, 1, 3)) is m44
        assert type(SubMatrix.from_2d_transformation((1, 0, 0, 1, 0, 0))) is m44

    def test_transform_vertices_reads_current_matrix(self, m44):
        matrix = m44.translate(1, 0, 0)
        vertices = matrix.transform_vertices([(0, 0, 0), (0, 0, 0)])
        assert next(vertices) == (1, 0, 0)
        matrix.set_row(3, (2, 0, 0, 1))
        assert next(vertices) == (2, 0, 0)

    def test_transform_directions_reads_current_matrix(self, m44):
        matrix = m44()
        directions = matrix.transform_directions([(1, 1, 1), (1, 1, 1)])
        assert next(directions) == (1, 1, 1)
        matrix.set_row(0, (2, 0, 0, 0))
        matrix.set_row(1, (0, 2, 0, 0))
        matrix.set_row(2, (0, 0, 2, 0))
        assert next(directions) == (2, 2, 2)

    def test_transpose(self, m44):
        matrix = m44((0, 1, 2, 3), (4, 5, 6, 7), (8, 9, 10, 11), (12, 13, 14, 15))
        matrix.transpose()
        assert matrix.get_row(0) == (0.0, 4.0, 8.0, 12.0)
        assert matrix.get_row(1) == (1.0, 5.0, 9.0, 13.0)
        assert matrix.get_row(2) == (2.0, 6.0, 10.0, 14.0)
        assert matrix.get_row(3) == (3.0, 7.0, 11.0, 15.0)

    def test_inverse_error(self, m44):
        m = m44([1] * 16)
        pytest.raises(ZeroDivisionError, m.inverse)

    def test_determinant(self, m44):
        matrix = m44((3, 1, 3, 3), (5, 5, 6, 7), (8, 9, 0, 11), (12, 14, 14, 15))
        assert isclose(matrix.determinant(), 289.0)

    def test_axis_rotate_for_axis_normalization(self, m44):
        m1 = m44.axis_rotate((0, 0, 1), 1.23)
        m2 = m44.axis_rotate((0, 0, 0.5), 1.23)
        for a, b in zip(m1, m2):
            assert isclose(a, b)

    def test_assign_after_initialized(self, m44):
        matrix = m44()
        matrix[0, 0] = 12
        matrix2 = m44()
        assert matrix2[0, 0] == 1

        values = list(range(16))
        matrix = m44(values)
        matrix[0, 0] = 12
        assert values[0] == 0
        assert matrix[0, 0] == 12

    @pytest.mark.parametrize("protocol", range(pickle.HIGHEST_PROTOCOL + 1))
    def test_picklable(self, m44, protocol):
        matrix = m44((0.1, 1, 2, 3), (4, 5, 6, 7), (8, 9, 10, 11), (12, 13, 14, 15))
        pickled_matrix = pickle.loads(pickle.dumps(matrix, protocol=protocol))
        assert equal_matrix(matrix, pickled_matrix)
        assert type(matrix) is type(pickled_matrix)
        matrix[0, 0] = 12
        assert not equal_matrix(matrix, pickled_matrix)

    def test_shear_xy(self, m44):
        angle = pi / 4
        matrix = m44.shear_xy(angle_x=angle, angle_y=-angle)
        assert matrix[0, 1] == pytest.approx(-1.0)
        assert matrix[1, 0] == pytest.approx(1.0)

    def test_from_2d_transformation(self, m44):
        components = (2, 0, 0, 2, 10, 20)
        matrix = m44.from_2d_transformation(components)
        assert matrix.transform((1, 1)).isclose((12, 22))

    @pytest.mark.parametrize(
        "components",
        [
            [],
            [0, 1, 2, 3, 4],
            [0, 1, 2, 3, 4, 5, 6],
        ],
    )
    def test_from_2d_transformation_checks_component_count(self, m44, components):
        with pytest.raises(ValueError):
            m44.from_2d_transformation(components)

    @pytest.mark.parametrize(
        "value",
        ["2", b"2", bytearray(b"2"), memoryview(b"2")],
    )
    def test_rejects_invalid_numeric_values(self, m44, value):
        with pytest.raises(TypeError):
            m44([value] * 16)
        matrix = m44()
        with pytest.raises(TypeError):
            matrix.set_row(0, (value,))
        with pytest.raises(TypeError):
            matrix.set_col(0, (value,))
        with pytest.raises(TypeError):
            matrix[0, 0] = value
        with pytest.raises(TypeError):
            m44.from_2d_transformation((value,) * 6)
        with pytest.raises(TypeError):
            m44.scale(value)
        with pytest.raises(TypeError):
            m44.scale(2, value)
        with pytest.raises(TypeError):
            m44.scale(2, 3, value)
        with pytest.raises(TypeError):
            m44.translate(value, 1, 2)
        with pytest.raises(TypeError):
            m44.translate(1, value, 2)
        with pytest.raises(TypeError):
            m44.translate(1, 2, value)
        with pytest.raises(TypeError):
            m44.x_rotate(value)
        with pytest.raises(TypeError):
            m44.y_rotate(value)
        with pytest.raises(TypeError):
            m44.z_rotate(value)
        with pytest.raises(TypeError):
            m44.axis_rotate((0, 0, 1), value)
        with pytest.raises(TypeError):
            m44.xyz_rotate(value, 0, 0)
        with pytest.raises(TypeError):
            m44.shear_xy(value, 0)
        with pytest.raises(TypeError):
            m44.perspective_projection(value, 2, 1, 0, 1, 2)
        with pytest.raises(TypeError):
            m44.perspective_projection_fov(value, 1, 1, 3)

    def test_inverse_near_singular(self, m44):
        matrix = m44(
            (1, 0, 0, 0),
            (0, 1, 0, 0),
            (0, 0, 1, 0),
            (0, 0, 0, 1e-12),
        )
        assert matrix.determinant() == pytest.approx(1e-12)
        matrix.inverse()
        assert matrix[3, 3] == pytest.approx(1e12)

    def test_inverse_rounded_singular_matrix(self, m44):
        matrix = m44(
            (0.1, 0.2, 0.3, 0.4),
            (0.5, 0.6, 0.7, 0.8),
            (0.9, 1.0, 1.1, 1.3),
            (1.5, 1.8, 2.1, 2.5),
        )
        # Only an exact zero determinant is rejected, so this numerically
        # singular matrix inverts to very large values.
        assert matrix.determinant() != 0.0
        matrix.inverse()
        assert max(abs(value) for value in matrix) > 1e12

    def test_inverse_far_origin_round_trip(self, m44):
        matrix = m44.chain(
            m44.translate(1e7, -2e7, 3e7),
            m44.z_rotate(pi / 7),
            m44.scale(2, 3, 4),
        )
        inverse = matrix.copy()
        inverse.inverse()
        point = Vec3(1e7 + 1.5, -2e7 + 2.5, 3e7 - 3.5)
        result = inverse.transform(matrix.transform(point))
        assert result.isclose(point, abs_tol=1e-8)


def test_has_matrix_2d_stretching():
    """Note: Uniform scaling is not stretching in this context."""
    assert has_matrix_2d_stretching(Matrix44.scale(1, 1, 1)) is False
    assert has_matrix_2d_stretching(Matrix44.scale(2, 2, 2)) is False
    assert has_matrix_2d_stretching(Matrix44.scale(1, 1, 2)) is False, "ignore z-axis"
    assert has_matrix_2d_stretching(Matrix44.scale(2, 1, 1)) is True
    assert has_matrix_2d_stretching(Matrix44.scale(1, 2, 1)) is True


def test_has_matrix_3d_stretching():
    """Note: Uniform scaling is not stretching in this context."""
    assert has_matrix_3d_stretching(Matrix44.scale(1, 1, 1)) is False
    assert has_matrix_3d_stretching(Matrix44.scale(2, 2, 2)) is False
    assert has_matrix_3d_stretching(Matrix44.scale(2, 1, 1)) is True
    assert has_matrix_3d_stretching(Matrix44.scale(1, 2, 1)) is True
    assert has_matrix_3d_stretching(Matrix44.scale(1, 1, 2)) is True


class TestFast2dTransform:
    def test_fast_translate(self, m44):
        m = m44.translate(10, 20, 0)
        points = list(m.fast_2d_transform([(0, 0), (1, 1, 1)]))
        assert points[0].isclose((10, 20))
        assert points[1].isclose((11, 21))

    def test_fast_z_rotate(self, m44):
        m = m44.z_rotate(radians(90))
        points = list(m.fast_2d_transform([(10, 0), (0, 10, 1)]))
        assert points[0].isclose((0, 10))
        assert points[1].isclose((-10, 0))

    def test_fast_scale(self, m44):
        m = m44.scale(2, 3, 4)
        points = list(m.fast_2d_transform([(10, 10), (-20, -20, 1)]))
        assert points[0].isclose((20, 30))
        assert points[1].isclose((-40, -60))

    def test_fast_scale_rotate_translate(self, m44):
        m = m44.scale(2, 3, 4) @ m44.z_rotate(radians(90)) @ m44.translate(10, 20, 0)
        points = [(10, 10), (-20, -20, 1)]
        res_3d = list(m.transform_vertices(points))
        res_2d = list(m.fast_2d_transform(points))

        assert res_2d[0].isclose(res_3d[0])
        assert res_2d[1].isclose(res_3d[1])


class TestTransformArrayInplace:
    def test_ndim_2(self, m44):
        points = (23.0, 97.0), (2.0, 7.0)
        s = m44.scale(10, 20, 1)
        t = m44.translate(10, 20, 0)
        r = m44.z_rotate(angle=pi / 2)
        m = m44.chain(s, r, t)
        array = np.array(points, dtype=np.float64)

        control = list(m.fast_2d_transform(points))
        m.transform_array_inplace(array, ndim=2)
        assert close_vectors(control, array) is True

    def test_ndim_3(self, m44):
        points = (23.0, 97.0, 0.5), (2.0, 7.0, 13.0)
        s = m44.scale(10, 20, 30)
        t = m44.translate(10, 20, 30)
        r = m44.z_rotate(angle=pi / 2)
        m = m44.chain(s, r, t)
        array = np.array(points, dtype=np.float64)

        control = list(m.transform_vertices(points))
        m.transform_array_inplace(array, ndim=3)
        assert close_vectors(control, array) is True

    @pytest.mark.parametrize("dtype", [np.float32, np.int32])
    def test_rejects_wrong_dtype(self, m44, dtype):
        array = np.zeros((2, 2), dtype=dtype)
        # Only the exception type is part of the parity contract; error
        # messages contain platform-dependent dtype names.
        with pytest.raises(ValueError):
            m44().transform_array_inplace(array, ndim=2)

    def test_rejects_non_contiguous_and_fortran_arrays(self, m44):
        matrix = m44()
        with pytest.raises(ValueError):
            matrix.transform_array_inplace(
                np.zeros((4, 4), dtype=np.float64)[::2, :2], ndim=2
            )
        with pytest.raises(ValueError):
            matrix.transform_array_inplace(
                np.asfortranarray(np.zeros((2, 2), dtype=np.float64)), ndim=2
            )

    def test_rejects_read_only_array(self, m44):
        array = np.zeros((2, 2), dtype=np.float64)
        array.flags.writeable = False
        with pytest.raises(ValueError):
            m44().transform_array_inplace(array, ndim=2)

    def test_rejects_too_few_columns(self, m44):
        matrix = m44()
        with pytest.raises(AssertionError):
            matrix.transform_array_inplace(np.zeros((2, 1), dtype=np.float64), ndim=2)
        with pytest.raises(AssertionError):
            matrix.transform_array_inplace(np.zeros((2, 2), dtype=np.float64), ndim=3)
        with pytest.raises(IndexError):
            matrix.transform_array_inplace(np.zeros(4, dtype=np.float64), ndim=2)

    def test_rejects_wrong_array_dimensions(self, m44):
        with pytest.raises(ValueError):
            m44().transform_array_inplace(np.zeros((2, 2, 2), dtype=np.float64), ndim=2)

    def test_accepts_float_ndim(self, m44):
        points = (23.0, 97.0), (2.0, 7.0)
        matrix = m44.translate(10, 20, 0)
        array = np.array(points, dtype=np.float64)
        control = list(matrix.fast_2d_transform(points))
        matrix.transform_array_inplace(array, ndim=2.0)
        assert close_vectors(control, array) is True

    def test_accepts_index_only_ndim(self, m44):
        points = (23.0, 97.0), (2.0, 7.0)
        matrix = m44.translate(10, 20, 0)
        array = np.array(points, dtype=np.float64)
        control = list(matrix.fast_2d_transform(points))
        matrix.transform_array_inplace(array, ndim=OnlyIndex(2))
        assert close_vectors(control, array) is True

    def test_rejects_index_only_invalid_ndim(self, m44):
        array = np.zeros((2, 2), dtype=np.float64)
        with pytest.raises(ValueError):
            m44().transform_array_inplace(array, ndim=OnlyIndex(1))

    def test_rejects_invalid_ndim(self, m44):
        array = np.zeros((2, 2), dtype=np.float64)
        with pytest.raises(ValueError):
            m44().transform_array_inplace(array, ndim=4)
        with pytest.raises(TypeError):
            m44().transform_array_inplace(array, ndim="2")

    def test_extra_columns_are_unchanged(self, m44):
        matrix = m44.translate(1, 2, 3)
        array = np.array(
            [[0.0, 0.0, 0.0, 9.0, 8.0], [1.0, 1.0, 1.0, 7.0, 6.0]],
            dtype=np.float64,
        )
        matrix.transform_array_inplace(array, ndim=3)
        assert tuple(array[0]) == (1.0, 2.0, 3.0, 9.0, 8.0)
        assert tuple(array[1]) == (2.0, 3.0, 4.0, 7.0, 6.0)

    @pytest.mark.parametrize(
        "ndim, points",
        [
            (2, ((1e7, -2e7), (1e7 + 1.5, -2e7 + 2.5))),
            (
                3,
                (
                    (1e7, -2e7, 3e7),
                    (1e7 + 1.5, -2e7 + 2.5, 3e7 - 3.5),
                ),
            ),
        ],
    )
    def test_far_origin_coordinates(self, m44, ndim, points):
        matrix = m44.chain(
            m44.z_rotate(angle=pi / 7),
            m44.translate(100.0, -200.0, 300.0),
        )
        array = np.array(points, dtype=np.float64)
        if ndim == 2:
            control = list(matrix.fast_2d_transform(points))
        else:
            control = list(matrix.transform_vertices(points))
        matrix.transform_array_inplace(array, ndim=ndim)
        assert close_vectors(control, array) is True
