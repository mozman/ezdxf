# Copyright (c) 2026, Manfred Moitzi
# License: MIT License
from __future__ import annotations
import math
import warnings

import numpy as np
import pytest

from ezdxf.math import (
    Matrix44,
    Vec2,
    Vec3,
    area,
    circle_radius_3p,
    closest_point,
    convex_hull_2d,
    decdeg2dms,
    distance_point_line_2d,
    ellipse_param_span,
    enclosing_angles,
    has_matrix_2d_stretching,
    is_axes_aligned_rectangle_2d,
    is_convex_polygon_2d,
    is_point_left_of_line,
    is_point_on_line_2d,
    np_area,
    point_to_line_relation,
    sign,
)


class TestScalarValidation:
    @pytest.mark.parametrize("value,expected", [(-2.0, -1.0), (0.0, 1.0), (3.0, 1.0)])
    def test_sign(self, value, expected):
        assert sign(value) == expected

    @pytest.mark.parametrize("value", [math.nan, math.inf, -math.inf])
    def test_sign_rejects_non_finite(self, value):
        with pytest.raises(ValueError):
            sign(value)

    def test_sign_rejects_string(self):
        with pytest.raises(TypeError):
            sign("1")

    @pytest.mark.parametrize("value", [math.nan, math.inf, -math.inf, 1e308])
    def test_decdeg2dms_rejects_non_finite(self, value):
        with pytest.raises(ValueError):
            decdeg2dms(value)

    def test_decdeg2dms_rejects_string(self):
        with pytest.raises(TypeError):
            decdeg2dms("1")

    def test_ellipse_param_span_rejects_string(self):
        with pytest.raises(TypeError):
            ellipse_param_span("0", "1")

    @pytest.mark.parametrize("value", [math.inf, -math.inf, math.nan])
    def test_ellipse_param_span_rejects_non_finite(self, value):
        with pytest.raises(ValueError):
            ellipse_param_span(value, 0.0)
        with pytest.raises(ValueError):
            ellipse_param_span(0.0, value)

    def test_rejects_scalar_overflow(self):
        with pytest.raises(ValueError):
            sign(10**400)
        with pytest.raises(ValueError):
            decdeg2dms(10**400)
        with pytest.raises(ValueError):
            ellipse_param_span(10**400, 0.0)


class TestClosestPoint:
    def test_rejects_non_finite_base(self):
        with pytest.raises(ValueError):
            closest_point((math.nan, 0), [])

    def test_rejects_non_finite_point(self):
        with pytest.raises(ValueError):
            closest_point((0, 0), [(1, 1), (math.inf, 0)])

    def test_accepts_tuples_and_vec3(self):
        assert closest_point((0, 0, 0), [(1, 1, 1), Vec3(0, 0, 2)]) == Vec3(1, 1, 1)


class TestConvexHull:
    def test_accepts_lists_and_duplicate_z_values(self):
        points = [[0, 0], [1, 0], [0, 1], [0, 0, 5]]
        hull = convex_hull_2d(points)
        assert hull[0] == hull[-1]
        assert set(hull) == {Vec2(0, 0), Vec2(1, 0), Vec2(0, 1)}

    def test_rejects_non_finite_points(self):
        with pytest.raises(ValueError):
            convex_hull_2d([(0, 0), (1, 0), (math.nan, 1)])

    def test_collinear_points_return_degenerate_closed_hull(self):
        hull = convex_hull_2d([(0, 0), (1, 0), (2, 0)])
        assert hull[0] == hull[-1]
        assert len(hull) == 3


class TestEnclosingAngles:
    @pytest.mark.parametrize("angle", [45.0, 90.0, 135.0])
    def test_includes_start_and_end_angles(self, angle):
        assert (
            enclosing_angles(math.radians(angle), math.radians(45), math.radians(135))
            is True
        )

    @pytest.mark.parametrize("angle", [135.0, 270.0, 45.0])
    def test_includes_wrapping_boundaries(self, angle):
        assert (
            enclosing_angles(math.radians(angle), math.radians(135), math.radians(45))
            is True
        )

    def test_wrapping_span(self):
        start = math.radians(300)
        end = math.radians(10)
        assert enclosing_angles(math.radians(350), start, end) is True
        assert enclosing_angles(math.radians(0), start, end) is True
        assert enclosing_angles(math.radians(10), start, end) is True
        assert enclosing_angles(math.radians(20), start, end) is False
        assert enclosing_angles(math.radians(200), start, end) is False

    def test_equal_angles_across_full_rotation(self):
        assert enclosing_angles(0.0, math.tau, 0.0, ccw=True) is True
        assert enclosing_angles(math.tau, 0.0, math.tau, ccw=False) is True
        assert enclosing_angles(1e-3, 0.0, math.tau, ccw=True) is False

    def test_tolerance_is_absolute(self):
        assert (
            enclosing_angles(math.tau - 1e-11, math.tau, math.tau, abs_tol=1e-10)
            is True
        )
        assert (
            enclosing_angles(math.tau - 1e-8, math.tau, math.tau, abs_tol=1e-10)
            is False
        )

    @pytest.mark.parametrize("value", [math.nan, math.inf, -math.inf])
    def test_rejects_non_finite_angles(self, value):
        with pytest.raises(ValueError):
            enclosing_angles(value, 0.0, 1.0)

    @pytest.mark.parametrize("value", [-1.0, math.nan, math.inf])
    def test_rejects_invalid_tolerance(self, value):
        with pytest.raises(ValueError):
            enclosing_angles(0.0, 0.0, 1.0, abs_tol=value)

    def test_rejects_string_angle(self):
        with pytest.raises(TypeError):
            enclosing_angles("0", 0.0, 1.0)

    @pytest.mark.parametrize(
        "angle,expected",
        [(0.0, False), (math.pi / 2.0, False), (math.pi, True)],
    )
    def test_ccw_false_boundaries(self, angle, expected):
        assert enclosing_angles(angle, 0.0, math.pi / 2.0, ccw=False) is expected

    def test_ccw_false_uses_tolerance_at_boundaries(self):
        start = 0.0
        end = math.pi / 2.0
        assert enclosing_angles(math.tau - 5e-11, start, end, abs_tol=1e-10) is True
        assert (
            enclosing_angles(math.tau - 5e-11, start, end, ccw=False, abs_tol=1e-10)
            is False
        )
        assert (
            enclosing_angles(math.pi / 2.0 + 5e-11, start, end, abs_tol=1e-10) is True
        )
        assert (
            enclosing_angles(
                math.pi / 2.0 + 5e-11, start, end, ccw=False, abs_tol=1e-10
            )
            is False
        )


class TestLineFunctions:
    def test_point_on_zero_length_line(self):
        assert is_point_on_line_2d((5e-11, 0), (0, 0), (0, 0)) is True
        assert is_point_on_line_2d((5e-11, 0), (0, 0), (0, 0), ray=False) is True
        assert is_point_on_line_2d((1.0, 0), (0, 0), (0, 0)) is False
        assert is_point_on_line_2d((1.0, 0), (0, 0), (0, 0), ray=False) is False

    def test_point_on_line_tolerance_is_distance_based(self):
        assert is_point_on_line_2d((0, 1e-4), (0, 0), (1e-6, 0)) is False
        assert is_point_on_line_2d((0, 2e-10), (0, 0), (1e6, 0)) is False
        assert is_point_on_line_2d((0, 5e-11), (0, 0), (1e6, 0)) is True

    def test_point_on_line_accepts_tuples_and_vec3(self):
        assert is_point_on_line_2d((0.5, 0, 1), (0, 0), (1, 0)) is True

    def test_point_on_line_segment_bounds(self):
        assert is_point_on_line_2d((-1, 0), (0, 0), (1, 0), ray=False) is False
        assert is_point_on_line_2d((0.5, 0), (0, 0), (1, 0), ray=False) is True

    def test_point_to_line_relation_tolerance_is_distance_based(self):
        assert point_to_line_relation((0, 1e-4), (0, 0), (1e-6, 0)) == -1
        assert point_to_line_relation((0, -1e-4), (0, 0), (1e-6, 0)) == +1
        assert point_to_line_relation((0, 5e-11), (0, 0), (1e6, 0)) == 0

    def test_point_to_line_relation_accepts_tuples(self):
        assert point_to_line_relation((0.5, 1), (0, 0), (1, 0)) == -1
        assert is_point_left_of_line((0.5, 1), (0, 0), (1, 0)) is True

    def test_point_to_line_relation_rejects_zero_length_line(self):
        with pytest.raises(ZeroDivisionError):
            point_to_line_relation((1, 0), (0, 0), (0, 0))

    def test_is_point_left_of_line_with_colinear_point(self):
        assert is_point_left_of_line((0.5, 0), (0, 0), (1, 0)) is False
        assert is_point_left_of_line((0.5, 0), (0, 0), (1, 0), colinear=True) is True
        assert is_point_left_of_line((0.5, -1), (0, 0), (1, 0), colinear=True) is False

    def test_is_point_left_of_line_rejects_zero_length_line(self):
        with pytest.raises(ZeroDivisionError):
            is_point_left_of_line((1, 0), (0, 0), (0, 0))

    def test_distance_point_line_short_line_at_large_coordinates(self):
        start = (1e9, 1e9)
        end = (1e9 + 1.0, 1e9)
        point = (1e9 + 0.5, 1e9 + 1.0)
        assert distance_point_line_2d(point, start, end) == pytest.approx(1.0)

    def test_distance_point_line_rejects_zero_length_line(self):
        with pytest.raises(ZeroDivisionError):
            distance_point_line_2d((1, 0), (0, 0), (0, 0))

    def test_line_functions_reject_non_finite_points(self):
        with pytest.raises(ValueError):
            is_point_on_line_2d((math.nan, 0), (0, 0), (1, 0))
        with pytest.raises(ValueError):
            distance_point_line_2d((0, 0), (0, 0), (math.inf, 0))

    def test_line_functions_reject_negative_tolerance(self):
        with pytest.raises(ValueError):
            is_point_on_line_2d((0, 0), (0, 0), (1, 0), abs_tol=-1.0)
        with pytest.raises(ValueError):
            point_to_line_relation((0, 0), (0, 0), (1, 0), abs_tol=-1.0)


class TestArea:
    def test_area_of_translated_unit_square(self):
        x = 1e8
        square = [(x, x), (x + 1, x), (x + 1, x + 1), (x, x + 1)]
        assert area(square) == pytest.approx(1.0)

    def test_area_accepts_generator_and_ndarray(self):
        square = [(0, 0), (1, 0), (1, 1), (0, 1)]
        assert area(iter(square)) == pytest.approx(1.0)
        assert area(square + [square[0]]) == pytest.approx(1.0)
        array = np.array(square, dtype=np.float64)
        assert area(array) == pytest.approx(1.0)

    def test_area_ignores_z_axis(self):
        square = [(0, 0, 5), (1, 0, 4), (1, 1, 3), (0, 1, 2)]
        assert area(square) == pytest.approx(1.0)

    def test_area_returns_zero_for_fewer_than_three_vertices(self):
        assert area([]) == 0.0
        assert area([(0, 0), (1, 0)]) == 0.0

    def test_area_rejects_invalid_vertices(self):
        with pytest.raises(ValueError):
            area([(0, 0), (1, 0), (math.nan, 1)])
        with pytest.raises(ValueError):
            area([(0, 0), (1, 0), (math.inf, 1)])
        with pytest.raises(ValueError):
            area(np.array([0.0, 1.0, 2.0]))
        with pytest.raises(ValueError):
            area(np.array([]))
        with pytest.raises(TypeError):
            area(np.array([["0", "0"], ["1", "0"], ["1", "1"]]))

    def test_np_area_accepts_open_and_closed_polygons(self):
        square = np.array([(0, 0), (1, 0), (1, 1), (0, 1)], dtype=np.float64)
        assert np_area(square) == pytest.approx(1.0)
        assert np_area(np.vstack([square, square[0]])) == pytest.approx(1.0)

    def test_np_area_returns_python_float(self):
        square = np.array([(0, 0), (1, 0), (1, 1), (0, 1)], dtype=np.float64)
        result = np_area(square)
        assert type(result) is float

    def test_np_area_accepts_integer_array(self):
        square = np.array([(0, 0), (1, 0), (1, 1), (0, 1)], dtype=np.int32)
        assert np_area(square) == pytest.approx(1.0)

    def test_np_area_handles_non_contiguous_slices(self):
        data = np.array(
            [
                [0.0, 99.0, 0.0],
                [1.0, 99.0, 0.0],
                [1.0, 99.0, 1.0],
                [0.0, 99.0, 1.0],
            ],
            dtype=np.float64,
        )
        view = data[:, ::2]
        assert not view.flags.c_contiguous
        assert np_area(view) == pytest.approx(1.0)

    def test_np_area_translated_square(self):
        x = 1e8
        square = np.array(
            [(x, x), (x + 1, x), (x + 1, x + 1), (x, x + 1)],
            dtype=np.float64,
        )
        assert np_area(square) == pytest.approx(1.0)

    def test_np_area_returns_zero_for_fewer_than_three_vertices(self):
        assert np_area(np.empty((0, 2), dtype=np.float64)) == 0.0
        assert np_area(np.array([(0, 0), (1, 0)], dtype=np.float64)) == 0.0

    @pytest.mark.parametrize(
        "vertices",
        [
            np.array([0.0, 1.0, 2.0]),
            np.array([[0.0], [1.0], [2.0]]),
        ],
    )
    def test_np_area_rejects_invalid_shape(self, vertices):
        with pytest.raises(ValueError):
            np_area(vertices)

    def test_np_area_rejects_non_finite_values(self):
        square = np.array([(0, 0), (1, 0), (math.nan, 1)], dtype=np.float64)
        with pytest.raises(ValueError):
            np_area(square)

    def test_np_area_rejects_non_numeric_values(self):
        square = np.array([["0", "0"], ["1", "0"], ["1", "1"]])
        with pytest.raises(TypeError):
            np_area(square)

    def test_area_does_not_warn_for_very_large_coordinates(self):
        size = 1e300
        square = [(-size, -size), (size, -size), (size, size), (-size, size)]
        array = np.array(square, dtype=np.float64)
        with warnings.catch_warnings():
            warnings.simplefilter("error", RuntimeWarning)
            assert math.isinf(area(square))
            assert math.isinf(area(array))
            assert math.isinf(np_area(array))

    def test_area_handles_large_finite_result(self):
        size = 1e150
        square = [
            (size, size),
            (2 * size, size),
            (2 * size, 2 * size),
            (size, 2 * size),
        ]
        array = np.array(square, dtype=np.float64)
        with warnings.catch_warnings():
            warnings.simplefilter("error", RuntimeWarning)
            assert area(square) == pytest.approx(1e300, rel=1e-12)
            assert area(array) == pytest.approx(1e300, rel=1e-12)
            assert np_area(array) == pytest.approx(1e300, rel=1e-12)

    def test_area_ndarray_threshold_path_handles_translated_polygon(self):
        base = 1e12
        square = [(0, 0), (1, 0), (1, 1), (0, 1)]
        points = []
        for i in range(4):
            ax, ay = square[i]
            bx, by = square[(i + 1) % 4]
            for j in range(5):
                t = j / 5.0
                points.append((base + ax + (bx - ax) * t, base + ay + (by - ay) * t))
        array = np.array(points, dtype=np.float64)
        assert len(array) > 16
        assert area(array) == pytest.approx(1.0)
        assert np_area(array) == pytest.approx(1.0)


class TestCircleRadius3P:
    def test_radius_of_right_triangle(self):
        radius = circle_radius_3p((0, 0), (1, 0), (0, 1))
        assert radius == pytest.approx(math.sqrt(2.0) * 0.5)

    @pytest.mark.parametrize(
        "points",
        [
            ((0, 0), (0, 0), (1, 0)),
            ((0, 0), (1, 0), (2, 0)),
        ],
    )
    def test_rejects_collinear_or_coincident_points(self, points):
        a, b, c = points
        with pytest.raises(ZeroDivisionError):
            circle_radius_3p(a, b, c)

    def test_rejects_non_finite_points(self):
        with pytest.raises(ValueError):
            circle_radius_3p((0, 0), (1, 0), (math.nan, 1))


class TestMatrixStretching:
    def test_rejects_non_finite_transformation(self):
        matrix = Matrix44.scale(math.nan, 1.0, 1.0)
        with pytest.raises(ValueError):
            has_matrix_2d_stretching(matrix)


class TestConvexPolygon:
    def test_tiny_convex_polygon(self):
        size = 1e-4
        polygon = Vec2.list([(0, 0), (size, 0), (size, size), (0, size)])
        assert is_convex_polygon_2d(polygon) is True

    def test_translated_convex_polygon(self):
        offset = 1e9
        polygon = Vec2.list(
            [
                (offset, offset),
                (offset + 1, offset),
                (offset + 1, offset + 1),
                (offset, offset + 1),
            ]
        )
        assert is_convex_polygon_2d(polygon) is True

    def test_duplicate_vertices_at_large_coordinates(self):
        offset = 1e9
        polygon = Vec2.list(
            [
                (offset, offset),
                (offset + 1, offset),
                (offset + 1, offset),
                (offset + 1, offset + 1),
                (offset, offset + 1),
                (offset, offset),
            ]
        )
        assert is_convex_polygon_2d(polygon) is True
        assert is_convex_polygon_2d(polygon, strict=True) is True

    def test_rejects_non_finite_vertices(self):
        polygon = Vec2.list([(0, 0), (1, 0), (1, 1)])
        polygon[1] = Vec2(math.nan, 0)
        with pytest.raises(ValueError):
            is_convex_polygon_2d(polygon)

    @pytest.mark.parametrize("epsilon", [-1.0, math.nan, math.inf])
    def test_rejects_invalid_epsilon(self, epsilon):
        polygon = Vec2.list([(0, 0), (1, 0), (1, 1)])
        with pytest.raises(ValueError):
            is_convex_polygon_2d(polygon, epsilon=epsilon)

    def test_very_large_coordinates_do_not_overflow_or_warn(self):
        size = 1e300
        polygon = Vec2.list(
            [(-size, -size), (size, -size), (size, size), (-size, size)]
        )
        with warnings.catch_warnings():
            warnings.simplefilter("error", RuntimeWarning)
            assert is_convex_polygon_2d(polygon) is True
            assert is_convex_polygon_2d(polygon, strict=True) is True
            polygon.reverse()
            assert is_convex_polygon_2d(polygon) is True
            assert is_convex_polygon_2d(polygon, strict=True) is True

    def test_far_from_origin_convex_polygon(self):
        polygon = [
            (999999999999.9885, 1000000000000.0101),
            (999999999999.9854, 1000000000000.0045),
            (999999999999.9817, 999999999999.9978),
            (999999999999.9885, 999999999999.9984),
        ]
        assert is_convex_polygon_2d(polygon) is True
        assert is_convex_polygon_2d(polygon, strict=True) is True

    @pytest.mark.parametrize("extent", [1e-1, 1e-2])
    def test_translated_convex_polygon_small_extent(self, extent):
        base = 1e12
        polygon = [
            (base, base),
            (base + extent, base),
            (base + extent, base + extent),
            (base, base + extent),
        ]
        assert is_convex_polygon_2d(polygon) is True
        assert is_convex_polygon_2d(polygon, strict=True) is True


class TestAxesAlignedRectangle:
    def test_empty_input_is_not_a_rectangle(self):
        assert is_axes_aligned_rectangle_2d([]) is False

    @pytest.mark.parametrize(
        "points",
        [
            [(0, 0), (0, 0), (1, 0), (1, 0)],
            [(0, 0), (1, 0), (2, 0), (3, 0)],
        ],
    )
    def test_degenerate_input_is_not_a_rectangle(self, points):
        assert is_axes_aligned_rectangle_2d(Vec2.list(points)) is False

    def test_five_point_open_input_is_not_a_rectangle(self):
        points = Vec2.list([(0, 0), (1, 0), (1, 1), (0, 1), (0, 2)])
        assert is_axes_aligned_rectangle_2d(points) is False

    def test_non_finite_point_is_not_a_rectangle(self):
        points = [(0, 0), (1, 0), (1, 1), (math.nan, 0)]
        assert is_axes_aligned_rectangle_2d(points) is False

    @pytest.mark.parametrize("closed", [False, True])
    def test_rectangle_at_large_coordinates(self, closed):
        offset = 1e9
        points = [
            (offset, offset),
            (offset + 1, offset),
            (offset + 1, offset + 1),
            (offset, offset + 1),
        ]
        if closed:
            points.append(points[0])
        assert is_axes_aligned_rectangle_2d(Vec2.list(points)) is True
