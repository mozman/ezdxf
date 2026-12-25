# Copyright (c) 2018 Manfred Moitzi
# License: MIT License
import math
import warnings
from math import isclose, radians, pi

import numpy as np
import pytest

from ezdxf.math import UCS, Vec3, X_AXIS, Y_AXIS, Z_AXIS, Matrix44


class Layout:
    def __init__(self):
        self.lines = []

    def add_line(self, start, end, dxfattribs):
        self.lines.append((start, end, dxfattribs))


def test_ucs_init():
    ucs = UCS()
    assert ucs.origin == (0, 0, 0)
    assert ucs.ux == (1, 0, 0)
    assert ucs.uy == (0, 1, 0)
    assert ucs.uz == (0, 0, 1)

    assert ucs.from_wcs(Vec3(3, 4, 5)) == (3, 4, 5)
    assert ucs.to_wcs(Vec3(5, 4, 3)) == (5, 4, 3)


def test_ucs_init_ux_uy():
    ucs = UCS(ux=X_AXIS, uy=Y_AXIS)
    assert ucs.uz == Z_AXIS
    ucs = UCS(ux=Y_AXIS, uy=X_AXIS)
    assert ucs.uz == -Z_AXIS


def test_ucs_init_ux_uz():
    ucs = UCS(ux=X_AXIS, uz=Z_AXIS)
    assert ucs.uy == Y_AXIS


def test_ucs_init_uy_uz():
    ucs = UCS(uy=Y_AXIS, uz=Z_AXIS)
    assert ucs.ux == X_AXIS
    ucs = UCS(uz=X_AXIS, uy=Z_AXIS)
    assert ucs.ux == Y_AXIS


def test_translation():
    ucs = UCS(origin=(3, 4, 5))
    assert ucs.origin == (3, 4, 5)
    assert ucs.ux == (1, 0, 0)
    assert ucs.uy == (0, 1, 0)
    assert ucs.uz == (0, 0, 1)
    assert ucs.from_wcs(Vec3(3, 4, 5)) == (0, 0, 0)
    assert ucs.to_wcs(Vec3(1, 1, 1)) == (4, 5, 6)


def test_rotation():
    # normalization is not necessary
    ux = Vec3(1, 2, 0)
    # only cartesian coord systems work
    uy = ux.rotate_deg(90)
    ucs = UCS(ux=ux, uy=uy)
    assert ucs.ux == ux.normalize()
    assert ucs.uy == uy.normalize()
    assert ucs.uz == (0, 0, 1)
    assert ucs.is_cartesian is True


def test_matrix44_rotation():
    # normalization is not necessary
    ux = Vec3(1, 2, 0)
    # only cartesian coord systems work
    uy = ux.rotate_deg(90)
    ucs = UCS(ux=ux, uy=uy)
    m = Matrix44.ucs(ux=ux.normalize(), uy=uy.normalize())
    assert m.ux == ux.normalize()
    assert m.uy == uy.normalize()
    assert m.uz == (0, 0, 1)
    assert m.is_cartesian
    v = m.transform((1, 2, 3))
    assert v == ucs.to_wcs((1, 2, 3))
    assert m.ucs_vertex_from_wcs(v).isclose((1, 2, 3))


def test_transformation():
    axis = Vec3.random()
    angle = 1.5
    ucs = UCS(origin=(3, 4, 5))
    m = Matrix44.axis_rotate(axis, angle)
    expected_origin = m.transform(ucs.origin)
    expected_ux = m.transform(ucs.ux)
    expected_uy = m.transform(ucs.uy)
    expected_uz = m.transform(ucs.uz)
    new = ucs.transform(m)

    assert new.origin.isclose(expected_origin)
    assert new.ux.isclose(expected_ux)
    assert new.uy.isclose(expected_uy)
    assert new.uz.isclose(expected_uz)


def test_none_cartesian():
    ucs = UCS(ux=(1, 2), uy=(0, 2))
    assert ucs.is_cartesian is False


def test_arbitrary_ucs():
    origin = Vec3(3, 3, 3)
    ux = Vec3(1, 2, 0)
    def_point_in_xy_plane = Vec3(3, 10, 4)
    uz = ux.cross(def_point_in_xy_plane - origin)
    ucs = UCS(origin=origin, ux=ux, uz=uz)
    m = Matrix44.ucs(ucs.ux, ucs.uy, ucs.uz, ucs.origin)
    def_point_in_ucs = ucs.from_wcs(def_point_in_xy_plane)

    assert ucs.ux == m.ux
    assert ucs.uy == m.uy
    assert ucs.uz == m.uz
    assert ucs.origin == m.origin

    assert def_point_in_ucs == m.ucs_vertex_from_wcs(def_point_in_xy_plane)
    assert def_point_in_ucs.z == 0
    assert ucs.to_wcs(def_point_in_ucs).isclose(def_point_in_xy_plane)
    assert ucs.is_cartesian is True


def test_ucs_direction_to_ocs_direction():
    ucs = UCS.from_x_axis_and_point_in_xy(
        origin=(1, 2, 3), axis=(2, 3, 4), point=(3, 2, 5)
    )
    assert ucs.is_cartesian is True
    expected = (-3.350073025395333, 2.9626020192591795, 6)
    assert ucs.ucs_direction_to_ocs_direction(Vec3(2, 4, 6)).isclose(expected)


def test_to_ocs():
    ucs = UCS(ux=(0, 0, -1), uz=(1, 0, 0))
    assert ucs.is_cartesian is True
    assert ucs.to_ocs((1, 0, 0)).isclose((0, -1, 0))


def test_points_to_ocs():
    ucs = UCS(ux=(0, 0, -1), uz=(1, 0, 0))
    points = [(1, 2, 3), (4, 5, 6), (9, 8, 7)]
    expected = [ucs.to_ocs(p) for p in points]
    result = list(ucs.points_to_ocs(points))
    assert result == expected


def test_to_ocs_angle_deg():
    ucs = UCS.from_x_axis_and_point_in_xy(
        origin=(1, 2, 3), axis=(2, 3, 4), point=(3, 2, 5)
    )
    expected = 120.077450607124
    assert isclose(ucs.to_ocs_angle_deg(45), expected)


def test_constructor_functions():
    # does not check the math, because this would just duplicate the implementation code
    origin = Vec3(3, 3, 3)
    axis = Vec3(1, 0, -1)
    def_point = Vec3(3, 10, 4)
    ucs = UCS.from_x_axis_and_point_in_xy(origin, axis=axis, point=def_point)
    assert ucs.is_cartesian
    assert isclose(ucs.from_wcs(def_point).z, 0)

    ucs = UCS.from_x_axis_and_point_in_xz(origin, axis=axis, point=def_point)
    assert ucs.is_cartesian
    assert isclose(ucs.from_wcs(def_point).y, 0)

    ucs = UCS.from_y_axis_and_point_in_xy(origin, axis=axis, point=def_point)
    assert ucs.is_cartesian
    assert isclose(ucs.from_wcs(def_point).z, 0)

    ucs = UCS.from_y_axis_and_point_in_yz(origin, axis=axis, point=def_point)
    assert ucs.is_cartesian
    assert isclose(ucs.from_wcs(def_point).x, 0)

    ucs = UCS.from_z_axis_and_point_in_xz(origin, axis=axis, point=def_point)
    assert ucs.is_cartesian
    assert isclose(ucs.from_wcs(def_point).y, 0)

    ucs = UCS.from_z_axis_and_point_in_yz(origin, axis=axis, point=def_point)
    assert ucs.is_cartesian
    assert isclose(ucs.from_wcs(def_point).x, 0)


def test_rotate_x_axis():
    ucs = UCS().rotate((1, 0, 0), radians(90))
    assert ucs.ux.isclose((1, 0, 0))
    assert ucs.uy.isclose((0, 0, 1))
    assert ucs.uz.isclose((0, -1, 0))


def test_rotate_y_axis():
    ucs = UCS().rotate((0, 1, 0), radians(90))
    assert ucs.ux.isclose((0, 0, -1))
    assert ucs.uy.isclose((0, 1, 0))
    assert ucs.uz.isclose((1, 0, 0))


def test_rotate_z_axis():
    ucs = UCS().rotate((0, 0, 1), radians(90))
    assert ucs.ux.isclose((0, 1, 0))
    assert ucs.uy.isclose((-1, 0, 0))
    assert ucs.uz.isclose((0, 0, 1))


def test_rotate_local_x():
    ucs = UCS()
    assert ucs.ux == (1, 0, 0)  # WCS x-axis
    assert ucs.uy == (0, 1, 0)  # WCS y-axis
    assert ucs.uz == (0, 0, 1)  # WCS z-axis
    ucs = ucs.rotate_local_x(pi / 2)
    assert ucs.ux.isclose((1, 0, 0))  # WCS x-axis
    assert ucs.uy.isclose((0, 0, 1))  # WCS z-axis
    assert ucs.uz.isclose((0, -1, 0))  # WCS -y-axis


def test_rotate_local_y():
    ucs = UCS()
    assert ucs.ux == (1, 0, 0)  # WCS x-axis
    assert ucs.uy == (0, 1, 0)  # WCS y-axis
    assert ucs.uz == (0, 0, 1)  # WCS z-axis
    ucs = ucs.rotate_local_y(pi / 2)
    assert ucs.ux.isclose((0, 0, -1))  # WCS -z-axis
    assert ucs.uy.isclose((0, 1, 0))  # WCS y-axis
    assert ucs.uz.isclose((1, 0, 0))  # WCS x-axis


def test_rotate_local_z():
    ucs = UCS()
    assert ucs.ux == (1, 0, 0)  # WCS x-axis
    assert ucs.uy == (0, 1, 0)  # WCS y-axis
    assert ucs.uz == (0, 0, 1)  # WCS z-axis
    ucs = ucs.rotate_local_z(pi / 2)
    assert ucs.ux.isclose((0, 1, 0))  # WCS y-axis
    assert ucs.uy.isclose((-1, 0, 0))  # WCS -x-axis
    assert ucs.uz.isclose((0, 0, 1))  # WCS z-axis


def test_shift_ucs():
    ucs = UCS()
    ucs.shift((1, 2, 3))
    assert ucs.origin == (1, 2, 3)
    ucs.shift((1, 2, 3))
    assert ucs.origin == (2, 4, 6)


def test_moveto():
    ucs = UCS()
    ucs.moveto((1, 2, 3))
    assert ucs.origin == (1, 2, 3)
    ucs.moveto((3, 2, 1))
    assert ucs.origin == (3, 2, 1)


def test_ucs_requires_zero_two_or_three_axes():
    for kwargs in ({"ux": X_AXIS}, {"uy": Y_AXIS}, {"uz": Z_AXIS}):
        with pytest.raises(ValueError):
            UCS(**kwargs)

    ucs = UCS(ux=(2, 0, 0), uy=(0, 3, 0), uz=(0, 0, 4))
    assert ucs.ux == X_AXIS
    assert ucs.uy == Y_AXIS
    assert ucs.uz == Z_AXIS


def test_ucs_init_validates_inputs():
    with pytest.raises(ValueError):
        UCS(origin=(math.nan, 0, 0))
    with pytest.raises(ValueError):
        UCS(ux=(math.inf, 0, 0), uy=Y_AXIS)
    with pytest.raises(ValueError):
        UCS(ux=(0, 0, 0), uy=Y_AXIS)
    with pytest.raises(ValueError):
        UCS(ux=X_AXIS, uy=(-2, 0, 0))
    with pytest.raises(TypeError):
        UCS(origin="not a vector")


def test_ucs_init_validates_inputs_before_axis_count():
    with pytest.raises(TypeError):
        UCS(ux="not a vector")
    with pytest.raises(ValueError, match="^ux must have finite coordinates$"):
        UCS(ux=(math.nan, 0, 0))
    with pytest.raises(ValueError, match="^origin must have finite coordinates$"):
        UCS(origin=(math.nan, 0, 0), ux=X_AXIS)


@pytest.mark.parametrize(
    "vec",
    [
        Vec3(math.nan, 0, 0),
        Vec3(0, math.nan, 0),
        Vec3(0, 0, math.nan),
        Vec3(0, math.inf, 0),
    ],
)
def test_unit_vector_rejects_non_finite_components(vec):
    from ezdxf.math.ucs import _unit_vector

    with pytest.raises(ValueError, match="^x must have finite coordinates$"):
        _unit_vector(vec, "x")


def test_two_axis_cross_product_uses_normalized_vectors():
    for scale in (1e200, 1e-200, 1e-320, 1e-308, 1e308):
        ucs = UCS(ux=(scale, 0, 0), uy=(0, scale, 0))
        assert ucs.ux.isclose(X_AXIS)
        assert ucs.uy.isclose(Y_AXIS)
        assert ucs.uz.isclose(Z_AXIS)

        ucs = UCS(uy=(0, scale, 0), uz=(0, 0, scale))
        assert ucs.ux.isclose(X_AXIS)
        assert ucs.uy.isclose(Y_AXIS)
        assert ucs.uz.isclose(Z_AXIS)

        ucs = UCS(ux=(scale, 0, 0), uz=(0, 0, scale))
        assert ucs.ux.isclose(X_AXIS)
        assert ucs.uy.isclose(Y_AXIS)
        assert ucs.uz.isclose(Z_AXIS)


@pytest.mark.parametrize("scale", [1e-320, 1e-308, 1e308])
def test_ucs_normalizes_extreme_magnitudes(scale):
    ucs = UCS(
        ux=(scale, 0, 0),
        uy=(0, scale, 0),
        uz=(0, 0, scale),
    )
    assert all(math.isfinite(value) for value in ucs.matrix)
    assert ucs.ux.isclose(X_AXIS)
    assert ucs.uy.isclose(Y_AXIS)
    assert ucs.uz.isclose(Z_AXIS)

    for axes in (
        {"ux": (scale, 0, 0), "uy": (0, scale, 0)},
        {"ux": (scale, 0, 0), "uz": (0, 0, scale)},
        {"uy": (0, scale, 0), "uz": (0, 0, scale)},
    ):
        ucs = UCS(**axes)
        assert all(math.isfinite(value) for value in ucs.matrix)
        assert ucs.ux.isclose(X_AXIS)
        assert ucs.uy.isclose(Y_AXIS)
        assert ucs.uz.isclose(Z_AXIS)

    diagonal = UCS(ux=(scale, scale, 0), uy=(-scale, scale, 0))
    assert all(math.isfinite(value) for value in diagonal.matrix)
    assert diagonal.ux.isclose(Vec3(1, 1, 0).normalize())
    assert diagonal.uy.isclose(Vec3(-1, 1, 0).normalize())
    assert diagonal.uz.isclose(Z_AXIS)


def test_copy_preserves_transformation_matrix():
    ucs = UCS(origin=(1, 2, 3))
    ucs.transform(Matrix44.scale(2, 3, 4))
    clone = ucs.copy()
    assert clone is not ucs
    assert tuple(clone.matrix) == tuple(ucs.matrix)
    assert clone.to_wcs((1, 1, 1)) == ucs.to_wcs((1, 1, 1))
    original_origin = ucs.origin
    clone.shift((1, 0, 0))
    assert clone.origin != ucs.origin
    assert ucs.origin == original_origin


def test_translation_methods_validate_inputs():
    with pytest.raises(ValueError):
        UCS().shift((math.nan, 0, 0))
    with pytest.raises(ValueError):
        UCS().shift((0, math.inf, 0))
    with pytest.raises(ValueError):
        UCS().moveto((0, 0, -math.inf))
    ucs = UCS()
    with pytest.raises(ValueError):
        ucs.origin = (math.nan, 0, 0)
    with pytest.raises(TypeError):
        UCS().shift("not a vector")
    with pytest.raises(ValueError):
        UCS(origin=(1e308, 0, 0)).shift((1e308, 0, 0))


def test_rotation_methods_validate_inputs():
    ucs = UCS()
    with pytest.raises(ValueError):
        ucs.rotate((0, 0, 0), 1)
    with pytest.raises(ValueError):
        ucs.rotate((math.nan, 0, 0), 1)
    with pytest.raises(ValueError):
        ucs.rotate(X_AXIS, math.nan)
    with pytest.raises(ValueError):
        ucs.rotate(X_AXIS, math.inf)
    for method in (ucs.rotate_local_x, ucs.rotate_local_y, ucs.rotate_local_z):
        with pytest.raises(ValueError):
            method(math.nan)
        with pytest.raises(ValueError):
            method(math.inf)
        with pytest.raises(TypeError):
            method("not a number")
    degenerate = UCS().transform(Matrix44.scale(0, 1, 1))
    with pytest.raises(ValueError):
        degenerate.rotate_local_x(1)


@pytest.mark.parametrize("scale", [1e-320, 1e-308, 1e308])
def test_rotate_extreme_axis_scales(scale):
    for axis in ((1, 0, 0), (1, 1, 0)):
        reference = UCS().rotate(axis, 1.0)
        ucs = UCS().rotate((axis[0] * scale, axis[1] * scale, 0), 1.0)
        assert ucs.origin == reference.origin
        assert ucs.ux.isclose(reference.ux)
        assert ucs.uy.isclose(reference.uy)
        assert ucs.uz.isclose(reference.uz)


def test_angle_methods_validate_inputs():
    ucs = UCS()
    for method in (ucs.to_ocs_angle_deg, ucs.to_ocs_angle_rad):
        with pytest.raises(ValueError):
            method(math.nan)
        with pytest.raises(ValueError):
            method(math.inf)
        with pytest.raises(TypeError):
            method("not a number")
    with pytest.raises(ValueError):
        ucs.ucs_direction_to_ocs_direction((math.nan, 0, 0))


def test_transform_rejects_non_finite_matrix():
    for m in (
        Matrix44.translate(math.nan, 0, 0),
        Matrix44.translate(0, math.inf, 0),
        Matrix44.scale(1, 1, -math.inf),
    ):
        ucs = UCS()
        with pytest.raises(ValueError, match="^matrix must have finite values$"):
            ucs.transform(m)
        assert tuple(ucs.matrix) == tuple(Matrix44())


def test_transform_rejects_non_finite_result():
    ucs = UCS()
    ucs.transform(Matrix44.scale(1e308, 1e308, 1e308))
    expected = tuple(ucs.matrix)
    with pytest.raises(ValueError, match="^transformed matrix has non-finite values$"):
        ucs.transform(Matrix44.scale(1e308, 1e308, 1e308))
    assert tuple(ucs.matrix) == expected


def test_transform_rejects_non_finite_translation_result():
    ucs = UCS()
    ucs.transform(Matrix44.translate(1e308, 0, 0))
    expected = tuple(ucs.matrix)
    with pytest.raises(ValueError, match="^transformed matrix has non-finite values$"):
        ucs.transform(Matrix44.translate(1e308, 0, 0))
    assert tuple(ucs.matrix) == expected


def test_transform_overflow_does_not_emit_runtime_warning():
    ucs = UCS()
    with warnings.catch_warnings():
        warnings.simplefilter("error", RuntimeWarning)
        ucs.transform(Matrix44.scale(1e308, 1e308, 1e308))
        with pytest.raises(
            ValueError, match="^transformed matrix has non-finite values$"
        ):
            ucs.transform(Matrix44.scale(1e308, 1e308, 1e308))


def test_transform_rejects_invalid_matrix_type():
    with pytest.raises(TypeError):
        UCS().transform("not a matrix")


def test_transformation_methods_validate_points():
    ucs = UCS(origin=(1, 2, 3))
    with pytest.raises(ValueError):
        ucs.to_wcs((math.nan, 0, 0))
    with pytest.raises(ValueError):
        ucs.from_wcs((0, math.inf, 0))
    with pytest.raises(ValueError):
        ucs.direction_to_wcs((0, 0, -math.inf))
    with pytest.raises(ValueError):
        ucs.direction_from_wcs((math.nan, 0, 0))
    with pytest.raises(ValueError):
        ucs.to_ocs((math.inf, 0, 0))
    with pytest.raises(ValueError):
        list(ucs.points_to_wcs([(0, 0, 0), (math.nan, 0, 0)]))
    with pytest.raises(ValueError):
        list(ucs.points_from_wcs([(0, 0, 0), (0, math.inf, 0)]))
    with pytest.raises(ValueError):
        list(ucs.points_to_ocs([(0, 0, 0), (0, 0, -math.inf)]))


def test_batch_point_transformations():
    ucs = UCS(origin=(1, 2, 3), ux=(1, 2, 0), uy=(-2, 1, 0))
    points = [(1, 2, 3), (4, 5, 6), (9, 8, 7)]

    wcs_points = list(ucs.points_to_wcs(points))
    expected = [ucs.to_wcs(point) for point in points]
    assert all(a.isclose(b) for a, b in zip(wcs_points, expected))

    ucs_points = list(ucs.points_from_wcs(points))
    expected = [ucs.from_wcs(point) for point in points]
    assert all(a.isclose(b) for a, b in zip(ucs_points, expected))

    ocs_points = list(ucs.points_to_ocs(points))
    expected = [ucs.to_ocs(point) for point in points]
    assert all(a.isclose(b) for a, b in zip(ocs_points, expected))


def test_batch_point_transformations_accept_numpy_arrays():
    ucs = UCS(origin=(1, 2, 3), ux=(1, 2, 0), uy=(-2, 1, 0))
    data = np.array([(1.0, 2.0, 3.0, 99.0), (4.0, 5.0, 6.0, 98.0)], dtype=np.float64)
    view = data[:, :3]
    assert not view.flags.c_contiguous
    expected = view.copy()
    result = list(ucs.points_to_wcs(view))
    assert len(result) == 2
    assert np.array_equal(view, expected)

    two_columns = np.array([[1.0, 2.0], [3.0, 4.0]], dtype=np.float64)
    result = list(ucs.points_from_wcs(two_columns))
    expected = [ucs.from_wcs((1, 2, 0)), ucs.from_wcs((3, 4, 0))]
    assert all(a.isclose(b) for a, b in zip(result, expected))


def test_batch_point_transformations_ndarray_matches_list_input():
    ucs = UCS(origin=(1, 2, 3), ux=(1, 2, 0), uy=(-2, 1, 0))
    points = [(1, 2, 3), (4, 5, 6), (9, 8, 7)]
    array = np.array(points, dtype=np.float64)
    for method_name in ("points_to_wcs", "points_from_wcs", "points_to_ocs"):
        method = getattr(ucs, method_name)
        expected = list(method(points))
        result = list(method(array))
        assert all(a.isclose(b) for a, b in zip(result, expected))


@pytest.mark.parametrize(
    "method_name", ["points_to_wcs", "points_from_wcs", "points_to_ocs"]
)
def test_batch_point_transformations_validate_before_yield(method_name):
    ucs = UCS(origin=(1, 2, 3), ux=(1, 2, 0), uy=(-2, 1, 0))
    method = getattr(ucs, method_name)
    with pytest.raises(ValueError):
        next(method([(1, 2, 3), (math.nan, 2, 3)]))
    bad_array = np.array([(1.0, 2.0, 3.0), (math.inf, 2.0, 3.0)])
    with pytest.raises(ValueError):
        next(method(bad_array))


@pytest.mark.parametrize(
    "constructor, axis, point",
    [
        (UCS.from_x_axis_and_point_in_xy, X_AXIS, Y_AXIS),
        (UCS.from_x_axis_and_point_in_xz, X_AXIS, Z_AXIS),
        (UCS.from_y_axis_and_point_in_xy, Y_AXIS, X_AXIS),
        (UCS.from_y_axis_and_point_in_yz, Y_AXIS, Z_AXIS),
        (UCS.from_z_axis_and_point_in_xz, Z_AXIS, X_AXIS),
        (UCS.from_z_axis_and_point_in_yz, Z_AXIS, Y_AXIS),
    ],
)
def test_constructor_functions_orientation(constructor, axis, point):
    ucs = constructor(origin=(1, 2, 3), axis=axis, point=Vec3(1, 2, 3) + point)
    assert ucs.is_cartesian
    assert ucs.origin == (1, 2, 3)
    assert ucs.ux.isclose(X_AXIS)
    assert ucs.uy.isclose(Y_AXIS)
    assert ucs.uz.isclose(Z_AXIS)


@pytest.mark.parametrize(
    "constructor",
    [
        UCS.from_x_axis_and_point_in_xy,
        UCS.from_x_axis_and_point_in_xz,
        UCS.from_y_axis_and_point_in_xy,
        UCS.from_y_axis_and_point_in_yz,
        UCS.from_z_axis_and_point_in_xz,
        UCS.from_z_axis_and_point_in_yz,
    ],
)
class TestConstructorFunctionValidation:
    def test_rejects_null_axis(self, constructor):
        with pytest.raises(ValueError):
            constructor((0, 0, 0), (0, 0, 0), (1, 0, 0))

    def test_rejects_coincident_point_and_origin(self, constructor):
        with pytest.raises(ValueError):
            constructor((1, 2, 3), (1, 0, 0), (1, 2, 3))

    def test_rejects_point_collinear_with_axis(self, constructor):
        with pytest.raises(ValueError):
            constructor((0, 0, 0), (1, 0, 0), (2, 0, 0))

    @pytest.mark.parametrize(
        "origin, axis, point",
        [
            ((math.nan, 0, 0), (1, 0, 0), (0, 1, 0)),
            ((0, 0, 0), (math.inf, 0, 0), (0, 1, 0)),
            ((0, 0, 0), (1, 0, 0), (0, -math.inf, 0)),
        ],
    )
    def test_rejects_non_finite_inputs(self, constructor, origin, axis, point):
        with pytest.raises(ValueError):
            constructor(origin, axis, point)

    def test_rejects_invalid_types(self, constructor):
        with pytest.raises(TypeError):
            constructor((0, 0, 0), "not a vector", (0, 1, 0))


def test_constructor_functions_handle_extreme_magnitudes():
    for scale in (1e200, 1e-200, 1e-320, 1e-308, 1e308):
        ucs = UCS.from_x_axis_and_point_in_xy((0, 0, 0), (scale, 0, 0), (0, scale, 0))
        assert ucs.ux.isclose(X_AXIS)
        assert ucs.uy.isclose(Y_AXIS)
        assert ucs.uz.isclose(Z_AXIS)


def test_render_axis():
    layout = Layout()
    ucs = UCS(origin=(1, 2, 3))
    ucs.render_axis(layout, length=2)
    assert len(layout.lines) == 3
    assert [line[2]["color"] for line in layout.lines] == [1, 3, 5]


def test_render_axis_validates_length_and_colors():
    layout = Layout()
    ucs = UCS()
    with pytest.raises(ValueError):
        ucs.render_axis(layout, length=math.inf)
    with pytest.raises(ValueError):
        ucs.render_axis(layout, colors=(1, 3))
