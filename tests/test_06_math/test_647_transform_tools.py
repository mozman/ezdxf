# Copyright (c) 2020, Manfred Moitzi
# License: MIT License
import pytest
import math
from ezdxf.entities import Insert, Line, PdfUnderlay
from ezdxf.math import (
    Matrix44,
    OCS,
    Vec2,
    Vec3,
    X_AXIS,
    Y_AXIS,
    Z_AXIS,
    arc_angle_span_deg,
)
from ezdxf.math.transformtools import (
    InsertCoordinateSystem,
    InsertTransformationError,
    OCSTransform,
    TransformError,
    WCSTransform,
    transform_extrusion,
    transform_thickness_and_extrusion_without_ocs,
)


def test_transform_angle_without_ocs():
    ocs = OCSTransform(Vec3(0, 0, 1), Matrix44.z_rotate(math.pi / 2))
    assert math.isclose(ocs.transform_angle(0), math.pi / 2)


def test_transform_length_without_ocs():
    ocs = OCSTransform(Z_AXIS, Matrix44.scale(2, 3, 4))
    assert math.isclose(ocs.transform_length((2, 0, 0)), 2 * 2)
    assert math.isclose(ocs.transform_length((0, 2, 0)), 2 * 3)
    assert math.isclose(ocs.transform_length((0, 0, 2)), 2 * 4)


class TestTransformThickness:
    @pytest.mark.parametrize("thickness", [-2, 0, +2])
    def test_no_transformation(self, thickness):
        ocs = OCSTransform(Z_AXIS, Matrix44())
        assert ocs.transform_thickness(thickness) == pytest.approx(thickness)

    @pytest.mark.parametrize("thickness", [-2, 0, +2])
    def test_reflection_in_x_axis(self, thickness):
        ocs = OCSTransform(Z_AXIS, Matrix44.scale(-2, 1, 1))
        assert ocs.new_ocs.uz.isclose(-Z_AXIS)  # flip extrusion vector
        assert ocs.transform_thickness(thickness) == pytest.approx(
            -thickness
        ), "thickness value should be inverted"

    @pytest.mark.parametrize("thickness", [-2, 0, +2])
    def test_reflection_in_y_axis(self, thickness):
        ocs = OCSTransform(Z_AXIS, Matrix44.scale(1, -2, 1))
        assert ocs.new_ocs.uz.isclose(-Z_AXIS)  # flip extrusion vector
        assert ocs.transform_thickness(thickness) == pytest.approx(
            -thickness
        ), "thickness value should be inverted"

    @pytest.mark.parametrize("thickness", [-2, 0, +2])
    def test_reflection_in_z_axis(self, thickness):
        ocs = OCSTransform(Z_AXIS, Matrix44.scale(1, 1, -2))
        assert ocs.new_ocs.uz.isclose(Z_AXIS)  # extrusion vector unchanged
        assert ocs.transform_thickness(thickness) == pytest.approx(
            -2 * thickness
        ), "thickness value should be -2x"

    @pytest.mark.parametrize("thickness", [-2, 0, +2])
    def test_reflection_in_x_and_y_axis(self, thickness):
        ocs = OCSTransform(Z_AXIS, Matrix44.scale(-2, -2, 1))
        assert ocs.new_ocs.uz.isclose(Z_AXIS)  # extrusion vector unchanged
        assert ocs.transform_thickness(thickness) == pytest.approx(
            thickness
        ), "thickness value should be unchanged"

    @pytest.mark.parametrize("thickness", [-2, 0, +2])
    def test_reflection_in_x_and_z_axis(self, thickness):
        ocs = OCSTransform(Z_AXIS, Matrix44.scale(-2, 1, -2))
        assert ocs.new_ocs.uz.isclose(-Z_AXIS)  # flipped extrusion vector
        assert ocs.transform_thickness(thickness) == pytest.approx(
            2 * thickness
        ), "thickness value should be 2x"

    @pytest.mark.parametrize("thickness", [-2, 0, +2])
    def test_reflection_in_y_and_z_axis(self, thickness):
        ocs = OCSTransform(Z_AXIS, Matrix44.scale(1, -2, -2))
        assert ocs.new_ocs.uz.isclose(-Z_AXIS)  # flipped extrusion vector
        assert ocs.transform_thickness(thickness) == pytest.approx(
            2 * thickness
        ), "thickness value should be 2x"

    @pytest.mark.parametrize("thickness", [-2, 0, +2])
    def test_reflection_in_x_y_and_z_axis(self, thickness):
        ocs = OCSTransform(Z_AXIS, Matrix44.scale(-2, -2, -2))
        assert ocs.new_ocs.uz.isclose(Z_AXIS)  # unchanged extrusion vector
        assert ocs.transform_thickness(thickness) == pytest.approx(
            -2 * thickness
        ), "thickness value should be -2x"


class TestTransformWidth:
    @pytest.mark.parametrize("width", [-2, 0, +2])
    def test_no_transformation(self, width):
        ocs = OCSTransform(Z_AXIS, Matrix44())
        assert ocs.transform_width(width) == pytest.approx(abs(width))

    @pytest.mark.parametrize("width", [-2, 0, +2])
    def test_uniform_scaling_for_all_axis(self, width):
        ocs = OCSTransform(Z_AXIS, Matrix44.scale(-2, -2, -2))
        assert ocs.transform_width(width) == pytest.approx(
            2 * abs(width)
        ), "width should always be >= 0"

    @pytest.mark.parametrize("width", [-2, 0, +2])
    def test_x_scaling(self, width):
        ocs = OCSTransform(Z_AXIS, Matrix44.scale(2, 1, 1))
        assert ocs.transform_width(width) == pytest.approx(
            2 * abs(width)
        ), "current implementation scales by biggest x- or y-axis factor"

    @pytest.mark.parametrize("width", [-2, 0, +2])
    def test_y_scaling(self, width):
        ocs = OCSTransform(Z_AXIS, Matrix44.scale(1, 2, 1))
        assert ocs.transform_width(width) == pytest.approx(
            2 * abs(width)
        ), "current implementation scales by biggest x- or y-axis factor"

    @pytest.mark.parametrize("width", [-2, 0, +2])
    def test_non_uniform_xy_scaling_for_x(self, width):
        ocs = OCSTransform(Z_AXIS, Matrix44.scale(-3, -2, 1))
        assert ocs.transform_width(width) == pytest.approx(
            3 * abs(width)
        ), "current implementation scales by biggest x- or y-axis factor"

    @pytest.mark.parametrize("width", [-2, 0, +2])
    def test_non_uniform_xy_scaling_for_y(self, width):
        ocs = OCSTransform(Z_AXIS, Matrix44.scale(-2, -3, 1))
        assert ocs.transform_width(width) == pytest.approx(
            3 * abs(width)
        ), "current implementation scales by biggest x- or y-axis factor"


TEST_ANGLES = [
    (0, 0),
    (0, 90),
    (0, 180),
    (0, 360),
    (0, 0),
    (0, -90),
    (0, -180),
]


def normalize_angles(s, e):
    s = s % 360.0
    e = e % 360.0
    while e < s:
        e += 360
    return s, e


class TestTransformCCWAngles:
    @pytest.mark.parametrize("s,e", TEST_ANGLES)
    def test_no_transformation(self, s, e):
        ocs = OCSTransform(Z_AXIS, Matrix44())
        assert ocs.transform_ccw_arc_angles_deg(s, e) == pytest.approx([s, e])

    @pytest.mark.parametrize("s,e", TEST_ANGLES)
    @pytest.mark.parametrize("rotation", [45, 90, 180, 270, -45, -90, -180])
    def test_rotation(self, s, e, rotation):
        ocs = OCSTransform(Z_AXIS, Matrix44.z_rotate(math.radians(rotation)))
        new_angles = normalize_angles(*ocs.transform_ccw_arc_angles_deg(s, e))
        assert new_angles == pytest.approx(normalize_angles(s + rotation, e + rotation))

    @pytest.mark.parametrize("s,e", TEST_ANGLES)
    @pytest.mark.parametrize("rotation", [45, 90, 180, 270, -45, -90, -180, -270])
    @pytest.mark.parametrize(
        "sx,sy",
        [(-1, 1), (1, -1), (-1, -1)],
        ids=["x", "y", "xy"],
    )
    def test_reflections(self, s, e, rotation, sx, sy):
        m = Matrix44.chain(
            Matrix44.scale(sx, sy, 1),
            Matrix44.z_rotate(rotation),
        )
        expected_start = m.transform(Vec3.from_deg_angle(s))
        expected_end = m.transform(Vec3.from_deg_angle(e))
        expected_angle_span = arc_angle_span_deg(s, e)

        ocs = OCSTransform(Z_AXIS, m)
        new_s, new_e = ocs.transform_ccw_arc_angles_deg(s, e)
        wcs_start = ocs.new_ocs.to_wcs(Vec3.from_deg_angle(new_s))
        wcs_end = ocs.new_ocs.to_wcs(Vec3.from_deg_angle(new_e))
        assert arc_angle_span_deg(new_s, new_e) == pytest.approx(expected_angle_span)
        assert wcs_start.isclose(expected_start)
        assert wcs_end.isclose(expected_end)


class TestTransformExtrusion:
    @pytest.mark.parametrize(
        "m, expected",
        [
            (Matrix44.scale(1e-6, 2e-6, 1), False),
            (Matrix44.scale(1e-6, 1e-6, 1), True),
            (Matrix44.scale(1e308, 1e308, 1), True),
            (Matrix44.scale(2, 2, 3), True),
            (Matrix44.scale(2, 3, 1), False),
            (Matrix44.shear_xy(0.5, 0.5), False),
        ],
    )
    def test_uniform_scaling_detection(self, m, expected):
        new_extrusion, is_uniform = transform_extrusion(Z_AXIS, m)
        assert is_uniform is expected
        assert new_extrusion.magnitude == pytest.approx(1.0)
        assert new_extrusion.isclose(Z_AXIS)

    @pytest.mark.parametrize(
        "m",
        [
            Matrix44.scale(0, 1, 1),
            Matrix44.scale(1, 0, 1),
            Matrix44.scale(0, 0, 1),
            Matrix44(
                [
                    1,
                    0,
                    0,
                    0,
                    2,
                    0,
                    0,
                    0,
                    0,
                    0,
                    1,
                    0,
                    0,
                    0,
                    0,
                    1,
                ]
            ),
        ],
    )
    def test_rejects_degenerate_axes(self, m):
        with pytest.raises(TransformError):
            transform_extrusion(Z_AXIS, m)

    def test_rejects_non_finite_transformed_axes(self):
        m = Matrix44([1.5e308] * 16)
        with pytest.raises(TransformError):
            transform_extrusion((1, 1, 1), m)

    def test_validates_inputs(self):
        non_finite = Matrix44()
        non_finite[0, 0] = math.nan
        with pytest.raises(TypeError):
            transform_extrusion(Z_AXIS, "not a matrix")
        with pytest.raises(ValueError):
            transform_extrusion(Z_AXIS, non_finite)
        with pytest.raises(ValueError):
            transform_extrusion((0, 0, 0), Matrix44())
        with pytest.raises(ValueError):
            transform_extrusion((math.nan, 0, 1), Matrix44())

    def test_rejects_near_degenerate_axes(self):
        m = Matrix44([1, 0, 0, 0, 1, 1e-13, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1])
        with pytest.raises(TransformError):
            transform_extrusion(Z_AXIS, m)

    def test_accepts_axes_above_degeneracy_threshold(self):
        m = Matrix44([1, 0, 0, 0, 1, 1e-9, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1])
        extrusion, is_uniform = transform_extrusion(Z_AXIS, m)
        assert extrusion.isclose(Z_AXIS)
        assert is_uniform is False


class TestTransformThicknessAndExtrusionWithoutOCS:
    def test_normalizes_extrusion_before_thickness(self):
        line = Line.new(dxfattribs={"extrusion": (0, 0, 2), "thickness": 1})
        transform_thickness_and_extrusion_without_ocs(line, Matrix44())
        assert line.dxf.extrusion.isclose(Z_AXIS)
        assert line.dxf.thickness == pytest.approx(1.0)

    def test_negative_thickness_and_scaling(self):
        line = Line.new(dxfattribs={"extrusion": (0, 0, 2), "thickness": -3})
        transform_thickness_and_extrusion_without_ocs(line, Matrix44.scale(2, 2, 2))
        assert line.dxf.extrusion.isclose(Z_AXIS)
        assert line.dxf.thickness == pytest.approx(-6.0)

    def test_null_extrusion_falls_back_to_z_axis(self):
        line = Line.new(dxfattribs={"extrusion": (0, 0, 0), "thickness": 2})
        transform_thickness_and_extrusion_without_ocs(line, Matrix44())
        assert line.dxf.extrusion.isclose(Z_AXIS)
        assert line.dxf.thickness == pytest.approx(2.0)

    def test_collapsed_extrusion_falls_back_to_z_axis(self):
        line = Line.new(dxfattribs={"extrusion": Z_AXIS, "thickness": 2})
        transform_thickness_and_extrusion_without_ocs(line, Matrix44.scale(1, 1, 0))
        assert line.dxf.extrusion.isclose(Z_AXIS)
        assert line.dxf.thickness == pytest.approx(0.0)

    def test_rejects_invalid_thickness_and_matrix(self):
        line = Line.new(dxfattribs={"extrusion": Z_AXIS, "thickness": 1})
        with pytest.raises(TypeError):
            transform_thickness_and_extrusion_without_ocs(line, "not a matrix")
        non_finite = Matrix44()
        non_finite[0, 0] = math.inf
        with pytest.raises(ValueError):
            transform_thickness_and_extrusion_without_ocs(line, non_finite)
        line.dxf.thickness = math.nan
        with pytest.raises(ValueError):
            transform_thickness_and_extrusion_without_ocs(line, Matrix44())

    @pytest.mark.filterwarnings("ignore:overflow encountered:RuntimeWarning")
    def test_rejects_non_finite_transformed_extrusion(self):
        line = Line.new(dxfattribs={"extrusion": (1, 1, 1), "thickness": 0})
        m = Matrix44([1.5e308] * 16)
        with pytest.raises(TransformError):
            transform_thickness_and_extrusion_without_ocs(line, m)

    @pytest.mark.filterwarnings("ignore:overflow encountered:RuntimeWarning")
    def test_failed_transformation_does_not_mutate_entity(self):
        line = Line.new(dxfattribs={"extrusion": (1, 1, 1), "thickness": 1e-300})
        m = Matrix44([1.5e308] * 16)
        with pytest.raises(TransformError):
            transform_thickness_and_extrusion_without_ocs(line, m)
        assert line.dxf.thickness == pytest.approx(1e-300)
        assert line.dxf.extrusion.isclose((1, 1, 1))


class TestOCSTransformValidation:
    def test_default_matrix(self):
        ocs = OCSTransform(Z_AXIS)
        assert ocs.scale_uniform is True
        assert ocs.transform_vertex((1, 2, 3)) == Vec3(1, 2, 3)
        assert ocs.transform_direction((1, 0, 0)) == X_AXIS

    def test_does_not_share_identity_ocs(self):
        a = OCSTransform()
        b = OCSTransform()
        assert a.old_ocs is not b.old_ocs
        assert a.new_ocs is not b.new_ocs
        assert a.old_ocs is not a.new_ocs
        a.old_ocs.matrix.set_row(0, (2, 0, 0, 0))
        assert b.old_ocs.matrix.get_row(0) == (1, 0, 0, 0)

    def test_validates_constructor_inputs(self):
        with pytest.raises(TypeError):
            OCSTransform(Z_AXIS, "not a matrix")
        with pytest.raises(ValueError):
            OCSTransform((0, 0, 0))
        with pytest.raises(ValueError):
            OCSTransform((math.nan, 0, 1))
        invalid = Matrix44()
        invalid[0, 0] = math.inf
        with pytest.raises(ValueError):
            OCSTransform(Z_AXIS, invalid)
        with pytest.raises(TransformError):
            OCSTransform(Z_AXIS, Matrix44.scale(0, 1, 1))

    def test_transform_width_validates_scalar(self):
        ocs = OCSTransform(Z_AXIS, Matrix44())
        assert ocs.transform_width(0) == 0.0
        assert ocs.transform_width(1e-13) == 0.0
        for value in (math.nan, math.inf, -math.inf):
            with pytest.raises(ValueError):
                ocs.transform_width(value)
        with pytest.raises(TypeError):
            ocs.transform_width("1")

    @pytest.mark.parametrize("value", [math.nan, math.inf, -math.inf])
    def test_transform_angle_validates_scalar(self, value):
        ocs = OCSTransform(Z_AXIS, Matrix44())
        with pytest.raises(ValueError):
            ocs.transform_angle(value)
        with pytest.raises(ValueError):
            ocs.transform_deg_angle(value)
        with pytest.raises(ValueError):
            ocs.transform_ccw_arc_angles(value, 0)
        with pytest.raises(ValueError):
            ocs.transform_ccw_arc_angles(0, value)
        with pytest.raises(ValueError):
            ocs.transform_ccw_arc_angles_deg(value, 0)
        with pytest.raises(ValueError):
            ocs.transform_ccw_arc_angles_deg(0, value)
        with pytest.raises(ValueError):
            ocs.transform_thickness(value)

    def test_transform_scalars_reject_strings(self):
        ocs = OCSTransform(Z_AXIS, Matrix44())
        with pytest.raises(TypeError):
            ocs.transform_angle("1")
        with pytest.raises(TypeError):
            ocs.transform_deg_angle("1")
        with pytest.raises(TypeError):
            ocs.transform_ccw_arc_angles("0", "90")
        with pytest.raises(TypeError):
            ocs.transform_ccw_arc_angles_deg("0", "90")
        with pytest.raises(TypeError):
            ocs.transform_thickness("1")
        with pytest.raises(TypeError):
            ocs.transform_length(X_AXIS, "1")

    @pytest.mark.parametrize("reflection", [math.nan, math.inf, -math.inf])
    def test_transform_length_validates_reflection(self, reflection):
        ocs = OCSTransform(Z_AXIS, Matrix44())
        with pytest.raises(ValueError):
            ocs.transform_length(X_AXIS, reflection)

    def test_from_ocs_handles_none_matrix(self):
        ocs = OCSTransform.from_ocs(OCS(), OCS(), None)
        assert ocs.transform_vertex((1, 2, 3)) == Vec3(1, 2, 3)
        assert ocs.transform_direction((1, 0, 0)) == X_AXIS
        with pytest.raises(TypeError):
            OCSTransform.from_ocs(OCS(), OCS(), "not a matrix")
        non_finite = Matrix44()
        non_finite[0, 0] = math.nan
        with pytest.raises(ValueError):
            OCSTransform.from_ocs(OCS(), OCS(), non_finite)

    def test_transform_scale_vector_rejects_near_degenerate_axes(self):
        m = Matrix44([1, 0, 0, 0, 0, 1, 0, 0, 1, 1e-13, 0, 0, 0, 0, 0, 1])
        ocs = OCSTransform(m=m)
        with pytest.raises(TransformError):
            ocs.transform_scale_vector((1, 1, 1))

    def test_transform_vectors_validate_input(self):
        ocs = OCSTransform(Z_AXIS, Matrix44())
        for value in ((math.nan, 0, 0), (0, math.inf, 0)):
            with pytest.raises(ValueError):
                ocs.transform_vertex(value)
            with pytest.raises(ValueError):
                ocs.transform_2d_vertex(value, 0)
            with pytest.raises(ValueError):
                ocs.transform_direction(value)
            with pytest.raises(ValueError):
                ocs.transform_ocs_direction(value)
            with pytest.raises(ValueError):
                ocs.transform_length(value)
            with pytest.raises(ValueError):
                ocs.transform_scale_vector(value)
        with pytest.raises(ValueError):
            ocs.transform_2d_vertex((0, 0), math.nan)
        with pytest.raises(TypeError):
            ocs.transform_vertex("not a point")
        with pytest.raises(TypeError):
            ocs.transform_scale_vector("not a point")

    def test_transform_2d_vertex_returns_vec2(self):
        ocs = OCSTransform(Z_AXIS, Matrix44.translate(1, 2, 3))
        result = ocs.transform_2d_vertex((4, 5), 6)
        assert type(result) is Vec2
        assert result == Vec2(5, 7)

    @pytest.mark.parametrize(
        "m",
        [
            Matrix44.scale(0, 1, 1),
            Matrix44.scale(0, 0, 1),
        ],
    )
    def test_rejects_null_transformed_directions(self, m):
        ocs = OCSTransform(m=m)
        with pytest.raises(TransformError):
            ocs.transform_angle(0)
        with pytest.raises(TransformError):
            ocs.transform_direction((1, 0, 0))
        with pytest.raises(TransformError):
            ocs.transform_ocs_direction((1, 0, 0))
        with pytest.raises(TransformError):
            ocs.transform_length((1, 0, 0))
        with pytest.raises(TransformError):
            ocs.transform_scale_vector((1, 1, 1))

    def test_rejects_null_transformed_thickness(self):
        ocs = OCSTransform(m=Matrix44.scale(0, 0, 0))
        assert ocs.transform_thickness(0) == 0.0
        with pytest.raises(TransformError):
            ocs.transform_thickness(1)

    @pytest.mark.parametrize(
        "sx, sy, sz, y_sign",
        [
            (-1, 1, 1, -1),
            (1, -1, 1, -1),
            (-1, -1, 1, 1),
            (1, 1, -1, -1),
            (-1, 1, -1, 1),
            (1, -1, -1, 1),
            (-1, -1, -1, -1),
        ],
    )
    def test_transform_scale_vector_reflections(self, sx, sy, sz, y_sign):
        ocs = OCSTransform(Z_AXIS, Matrix44.scale(sx, sy, sz))
        result = ocs.transform_scale_vector((2, 3, 4))
        assert result == Vec3(2, y_sign * 3, 4)

    def test_transform_scale_vector_uses_axis_magnitudes(self):
        ocs = OCSTransform(Z_AXIS, Matrix44.scale(-2, 3, 4))
        assert ocs.transform_scale_vector((1, 2, 3)) == Vec3(2, -6, 12)


class TestWCSTransform:
    @pytest.mark.parametrize(
        "m, xy, xyz",
        [
            (Matrix44.scale(2, 2, 3), True, False),
            (Matrix44.scale(2, 2, 2), True, True),
            (Matrix44.scale(-2, 2, 2), True, True),
            (Matrix44.scale(2, 3, 1), False, False),
            (Matrix44.scale(1e-6, 2e-6, 1), False, False),
            (Matrix44.scale(1e308, 1e308, 1), True, False),
            (Matrix44.scale(1e308, 1e308, 1e308), True, True),
            (Matrix44.shear_xy(0.5, 0.5), False, False),
            (
                Matrix44(
                    [
                        1,
                        0,
                        0,
                        0,
                        0,
                        1,
                        0,
                        0,
                        0.5,
                        0,
                        math.sqrt(3) / 2,
                        0,
                        0,
                        0,
                        0,
                        1,
                    ]
                ),
                True,
                False,
            ),
        ],
    )
    def test_uniform_scaling_detection(self, m, xy, xyz):
        wcs = WCSTransform(m)
        assert wcs.has_uniform_xy_scaling is xy
        assert wcs.has_uniform_xyz_scaling is xyz

    def test_uniform_scale_and_length(self):
        wcs = WCSTransform(Matrix44.scale(2, 3, 4))
        assert wcs.uniform_scale == pytest.approx(2.0)
        assert wcs.transform_length(2) == pytest.approx(4.0)
        assert wcs.transform_length(2, "y") == pytest.approx(6.0)
        assert wcs.transform_length(-2, "z") == pytest.approx(8.0)

    def test_validates_matrix(self):
        with pytest.raises(TypeError):
            WCSTransform("not a matrix")
        non_finite = Matrix44()
        non_finite[0, 0] = math.nan
        with pytest.raises(ValueError):
            WCSTransform(non_finite)
        with pytest.raises(TransformError):
            WCSTransform(Matrix44.scale(0, 1, 1))
        with pytest.raises(TransformError):
            WCSTransform(
                Matrix44(
                    [
                        1,
                        0,
                        0,
                        0,
                        2,
                        0,
                        0,
                        0,
                        0,
                        0,
                        1,
                        0,
                        0,
                        0,
                        0,
                        1,
                    ]
                )
            )

    @pytest.mark.parametrize("value", [math.nan, math.inf, -math.inf])
    def test_transform_length_validates_value(self, value):
        wcs = WCSTransform(Matrix44())
        with pytest.raises(ValueError):
            wcs.transform_length(value)

    def test_transform_length_rejects_invalid_value_and_axis(self):
        wcs = WCSTransform(Matrix44())
        with pytest.raises(TypeError):
            wcs.transform_length("1")
        with pytest.raises(ValueError):
            wcs.transform_length(1, "w")


class TestInsertCoordinateSystem:
    def test_constructor_validation(self):
        with pytest.raises(ValueError):
            InsertCoordinateSystem((0, 0, 0), (1, 2), 0, Z_AXIS)
        with pytest.raises(ValueError):
            InsertCoordinateSystem((0, 0, 0), (1, 2, 3, 4), 0, Z_AXIS)
        with pytest.raises(TypeError):
            InsertCoordinateSystem((0, 0, 0), "123", 0, Z_AXIS)
        with pytest.raises(TypeError):
            InsertCoordinateSystem((0, 0, 0), ("1", "2", "3"), 0, Z_AXIS)
        with pytest.raises(TypeError):
            InsertCoordinateSystem((0, 0, 0), None, 0, Z_AXIS)
        with pytest.raises(ValueError):
            InsertCoordinateSystem((math.nan, 0, 0), (1, 1, 1), 0, Z_AXIS)
        with pytest.raises(ValueError):
            InsertCoordinateSystem((0, 0, 0), (1, math.inf, 1), 0, Z_AXIS)
        with pytest.raises(ValueError):
            InsertCoordinateSystem((0, 0, 0), (1, 1, 1), math.nan, Z_AXIS)
        with pytest.raises(ValueError):
            InsertCoordinateSystem((0, 0, 0), (1, 1, 1), 0, (0, 0, 0))
        with pytest.raises(ValueError):
            InsertCoordinateSystem((0, 0, 0), (1, 1, 1), 0, (0, math.nan, 1))
        with pytest.raises(TypeError):
            InsertCoordinateSystem("insert", (1, 1, 1), 0, Z_AXIS)

    def test_constructor_accepts_iterable_scale(self):
        system = InsertCoordinateSystem((1, 2, 3), [2, 3, 4], 45, (0, 0, 2))
        assert system.insert == Vec3(1, 2, 3)
        assert system.scale_factor_x == 2.0
        assert system.scale_factor_y == 3.0
        assert system.scale_factor_z == 4.0
        assert system.rotation == 45.0
        assert system.extrusion == Vec3(0, 0, 2)

    def test_transform_validates_matrix_and_tolerance(self):
        system = InsertCoordinateSystem((0, 0, 0), (1, 1, 1), 0, Z_AXIS)
        with pytest.raises(TypeError):
            system.transform("not a matrix")
        non_finite = Matrix44()
        non_finite[0, 0] = math.inf
        with pytest.raises(ValueError):
            system.transform(non_finite)
        for tol in (-1e-9, math.nan, math.inf):
            with pytest.raises(ValueError):
                system.transform(Matrix44(), tol)
        with pytest.raises(TypeError):
            system.transform(Matrix44(), "tol")

    @pytest.mark.parametrize(
        "m",
        [
            Matrix44.scale(0, 1, 1),
            Matrix44.scale(1, 0, 1),
            Matrix44.scale(1, 1, 0),
            Matrix44.scale(0, 0, 0),
        ],
    )
    def test_rejects_degenerate_target_system(self, m):
        system = InsertCoordinateSystem((0, 0, 0), (1, 1, 1), 0, Z_AXIS)
        with pytest.raises(InsertTransformationError):
            system.transform(m)

    def test_transforms_translation(self):
        system = InsertCoordinateSystem((0, 0, 0), (2, 3, 4), 0, Z_AXIS)
        target = system.transform(Matrix44.translate(1, 2, 3))
        assert target.insert.isclose((1, 2, 3))
        assert target.extrusion.isclose(Z_AXIS)
        assert target.rotation == pytest.approx(0.0)
        assert target.scale_factor_x == pytest.approx(2.0)
        assert target.scale_factor_y == pytest.approx(3.0)
        assert target.scale_factor_z == pytest.approx(4.0)

    def test_transforms_rotation(self):
        system = InsertCoordinateSystem((0, 0, 0), (2, 3, 4), 30, Z_AXIS)
        target = system.transform(Matrix44.z_rotate(math.pi / 2))
        assert target.insert.isclose((0, 0, 0))
        assert target.extrusion.isclose(Z_AXIS)
        assert target.rotation % 360.0 == pytest.approx(120.0)
        assert target.scale_factor_x == pytest.approx(2.0)
        assert target.scale_factor_y == pytest.approx(3.0)
        assert target.scale_factor_z == pytest.approx(4.0)

    def test_transforms_reflection(self):
        system = InsertCoordinateSystem((0, 0, 0), (2, 3, 4), 0, Z_AXIS)
        target = system.transform(Matrix44.scale(-1, 1, 1))
        assert target.extrusion.isclose(Z_AXIS)
        assert target.rotation % 360.0 == pytest.approx(180.0)
        assert target.scale_factor_x == pytest.approx(2.0)
        assert target.scale_factor_y == pytest.approx(-3.0)
        assert target.scale_factor_z == pytest.approx(4.0)

    def test_transforms_z_reflection(self):
        system = InsertCoordinateSystem((0, 0, 0), (2, 3, 4), 0, Z_AXIS)
        target = system.transform(Matrix44.scale(1, 1, -1))
        assert target.extrusion.isclose(-Z_AXIS)
        assert target.rotation % 360.0 == pytest.approx(180.0)
        assert target.scale_factor_x == pytest.approx(2.0)
        assert target.scale_factor_y == pytest.approx(-3.0)
        assert target.scale_factor_z == pytest.approx(4.0)

    def test_transforms_rotated_custom_extrusion(self):
        system = InsertCoordinateSystem((1, 2, 3), (2, 3, 4), 30, Y_AXIS)
        target = system.transform(Matrix44.z_rotate(math.pi / 2))
        expected_extrusion = Matrix44.z_rotate(math.pi / 2).transform_direction(Y_AXIS)
        assert target.extrusion.isclose(expected_extrusion)
        assert target.rotation == pytest.approx(30.0)
        assert target.scale_factor_x == pytest.approx(2.0)
        assert target.scale_factor_y == pytest.approx(3.0)
        assert target.scale_factor_z == pytest.approx(4.0)

    @pytest.mark.filterwarnings("ignore:overflow encountered:RuntimeWarning")
    def test_transform_wraps_ocs_transform_errors(self):
        system = InsertCoordinateSystem((1e308, 0, 0), (1, 1, 1), 0, Z_AXIS)
        with pytest.raises(
            InsertTransformationError, match="target coordinate system is invalid"
        ):
            system.transform(Matrix44.translate(1e308, 0, 0))

    @pytest.mark.filterwarnings("ignore:overflow encountered:RuntimeWarning")
    def test_entity_transforms_wrap_overflow_error(self):
        insert = Insert.new(dxfattribs={"name": "BLOCK", "insert": (1e308, 0, 0)})
        with pytest.raises(InsertTransformationError) as exc_info:
            insert.transform(Matrix44.translate(1e308, 0, 0))
        assert str(exc_info.value) == (
            "INSERT entity can not represent a non-orthogonal target "
            "coordinate system."
        )

        underlay = PdfUnderlay.new(dxfattribs={"insert": (1e308, 0, 0)})
        with pytest.raises(InsertTransformationError) as exc_info:
            underlay.transform(Matrix44.translate(1e308, 0, 0))
        assert str(exc_info.value) == (
            "UNDERLAY entity can not represent a non-orthogonal target "
            "coordinate system."
        )

    def test_transform_with_loose_tolerance_normalizes_expected_y_axis(self):
        m = Matrix44.ucs(
            Vec3(-2, -1, -1).normalize(),
            Vec3(-1, 2, 2).normalize(),
            Vec3(0, 1, -2).normalize(),
        )
        system = InsertCoordinateSystem((0, 0, 0), (2, 3, 4), 0, Z_AXIS)
        target = system.transform(m, tol=0.3)
        assert target.scale_factor_x == pytest.approx(2.0)
        assert target.scale_factor_y == pytest.approx(3.0)
        assert target.scale_factor_z == pytest.approx(4.0)
        assert target.extrusion.isclose(Vec3(0, 1, -2).normalize())

    def test_rejects_near_degenerate_target_system(self):
        m = Matrix44([1, 0, 0, 0, 0, 1, 0, 0, 1, 1e-13, 0, 0, 0, 0, 0, 1])
        system = InsertCoordinateSystem((0, 0, 0), (1, 1, 1), 0, Z_AXIS)
        with pytest.raises(InsertTransformationError, match="degenerate"):
            system.transform(m, tol=1.1)

    @pytest.mark.parametrize(
        "name, value",
        [
            ("insert", (math.nan, 0, 0)),
            ("scale_factor_x", math.inf),
            ("scale_factor_y", -math.inf),
            ("scale_factor_z", math.nan),
            ("rotation", math.inf),
            ("extrusion", (math.nan, 0, 1)),
            ("extrusion", (0, 0, 0)),
        ],
    )
    def test_transform_validates_mutated_attributes(self, name, value):
        system = InsertCoordinateSystem((0, 0, 0), (1, 1, 1), 0, Z_AXIS)
        setattr(system, name, value)
        with pytest.raises(ValueError):
            system.transform(Matrix44())

    def test_combined_rotation_reflection_and_custom_extrusion(self):
        extrusion = Vec3(1, 2, 3)
        old_ocs = OCS(extrusion)
        scale = (2.0, 3.0, 4.0)
        rotation = 30.0
        insert = Vec3(1, 2, 3)
        m = Matrix44.chain(
            Matrix44.translate(10, -5, 7),
            Matrix44.z_rotate(math.radians(45)),
            Matrix44.scale(-2, 2, 2),
        )
        system = InsertCoordinateSystem(insert, scale, rotation, extrusion)
        target = system.transform(m)

        new_extrusion = m.transform_direction(old_ocs.uz).normalize()
        new_ocs = OCS(new_extrusion)
        expected_insert = new_ocs.from_wcs(m.transform(old_ocs.to_wcs(insert)))
        assert target.insert.isclose(expected_insert)
        assert target.extrusion.isclose(new_extrusion)
        assert target.scale_factor_x == pytest.approx(4.0)
        assert target.scale_factor_y == pytest.approx(-6.0)
        assert target.scale_factor_z == pytest.approx(8.0)

        source_x = old_ocs.to_wcs(Vec3.from_deg_angle(rotation))
        source_y = old_ocs.to_wcs(Vec3.from_deg_angle(rotation + 90))
        expected_x = m.transform_direction(source_x) * scale[0]
        expected_y = m.transform_direction(source_y) * scale[1]
        expected_z = m.transform_direction(old_ocs.uz) * scale[2]
        target_x = (
            new_ocs.to_wcs(Vec3.from_deg_angle(target.rotation)) * target.scale_factor_x
        )
        target_y = (
            new_ocs.to_wcs(Vec3.from_deg_angle(target.rotation + 90))
            * target.scale_factor_y
        )
        target_z = new_ocs.uz * target.scale_factor_z
        assert target_x.isclose(expected_x)
        assert target_y.isclose(expected_y)
        assert target_z.isclose(expected_z)


if __name__ == "__main__":
    pytest.main([__file__])
