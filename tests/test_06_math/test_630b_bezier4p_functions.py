# Copyright (c) 2010-2026 Manfred Moitzi
# License: MIT License
import math
import warnings

import numpy as np
import pytest
import random

from ezdxf.math import (
    cubic_bezier_interpolation,
    tangents_cubic_bezier_interpolation,
    Vec3,
    Vec2,
    Bezier3P,
    quadratic_to_cubic_bezier,
    Bezier4P,
    have_bezier_curves_g1_continuity,
    bezier_to_bspline,
    split_bezier,
    quadratic_bezier_from_3p,
    cubic_bezier_from_3p,
    reverse_bezier_curves,
    close_vectors,
    cubic_bezier_bbox,
    quadratic_bezier_bbox,
    intersection_ray_cubic_bezier_2d,
)
from ezdxf.math.curvetools import intersection_params_ray_cubic_bezier


def test_vertex_interpolation():
    points = [(0, 0), (3, 1), (5, 3), (0, 8)]
    result = list(cubic_bezier_interpolation(points))
    assert len(result) == 3
    c1, c2, c3 = result
    p = c1.control_points
    assert p[0].isclose((0, 0))
    assert p[1].isclose((0.9333333333333331, 0.3111111111111111))
    assert p[2].isclose((1.8666666666666663, 0.6222222222222222))
    assert p[3].isclose((3, 1))

    p = c2.control_points
    assert p[0].isclose((3, 1))
    assert p[1].isclose((4.133333333333334, 1.3777777777777778))
    assert p[2].isclose((5.466666666666667, 1.822222222222222))
    assert p[3].isclose((5, 3))

    p = c3.control_points
    assert p[0].isclose((5, 3))
    assert p[1].isclose((4.533333333333333, 4.177777777777778))
    assert p[2].isclose((2.2666666666666666, 6.088888888888889))
    assert p[3].isclose((0, 8))


def test_invalid_bezier_interpolation():
    """At least 3 points are required."""
    assert len(list(cubic_bezier_interpolation([(0, 0)]))) == 0
    assert len(list(cubic_bezier_interpolation([(0, 0), (1, 0)]))) == 0


class TestCubicBezierInterpolation:
    def test_yields_no_curves_for_fewer_than_three_points(self):
        assert list(cubic_bezier_interpolation([])) == []
        assert list(cubic_bezier_interpolation([(0, 0)])) == []
        assert list(cubic_bezier_interpolation([(0, 0), (1, 0)])) == []

    @pytest.mark.parametrize(
        "point",
        [
            (math.nan, 0),
            (0, math.inf),
            (0, -math.inf),
            (10**400, 0),
        ],
    )
    def test_rejects_non_finite_short_input(self, point):
        with pytest.raises(ValueError):
            list(cubic_bezier_interpolation([point, (1, 1)]))

    @pytest.mark.parametrize(
        "points",
        [
            ["12", "34", "56"],
            [(0, 0, 0, 0), (1, 1, 1, 1), (2, 2, 2, 2)],
        ],
    )
    def test_rejects_invalid_points(self, points):
        with pytest.raises(TypeError):
            list(cubic_bezier_interpolation(points))

    def test_validates_points_before_first_yield(self):
        gen = cubic_bezier_interpolation([(0, 0), (1, 1), (math.nan, 0)])
        with pytest.raises(ValueError):
            next(gen)

    def test_validates_generator_input_before_first_yield(self):
        def points():
            yield (0, 0)
            yield (1, 1)
            yield (math.nan, 0)

        gen = cubic_bezier_interpolation(points())
        with pytest.raises(ValueError):
            next(gen)

    @pytest.mark.parametrize(
        "fit_points",
        [[], [(0, 0)], [(0, 0), (1, 1)]],
    )
    def test_tangents_require_at_least_three_points(self, fit_points):
        with pytest.raises(ValueError, match="At least 3 points required"):
            tangents_cubic_bezier_interpolation(fit_points)

    def test_tangents_reject_non_finite_short_input(self):
        with pytest.raises(ValueError):
            tangents_cubic_bezier_interpolation([(math.nan, 0), (1, 1)])

    def test_tangents_reject_invalid_points(self):
        with pytest.raises(TypeError):
            tangents_cubic_bezier_interpolation(["12", "34", "56"])

    @pytest.mark.parametrize("dtype", [np.float64, np.float32, np.int64])
    def test_accepts_2d_ndarray(self, dtype):
        data = np.array([(0, 0), (3, 1), (5, 3)], dtype=dtype)
        points = [(0, 0), (3, 1), (5, 3)]
        curves = list(cubic_bezier_interpolation(data))
        expected = list(cubic_bezier_interpolation(points))
        assert len(curves) == 2
        for curve, reference in zip(curves, expected):
            assert close_vectors(curve.control_points, reference.control_points)
        tangents = tangents_cubic_bezier_interpolation(data, normalize=False)
        expected_tangents = tangents_cubic_bezier_interpolation(points, normalize=False)
        assert close_vectors(tangents, expected_tangents)

    def test_accepts_extra_columns_and_pads_2d_ndarrays(self):
        data = np.array(
            [(0, 0, 7, 100), (3, 1, 8, 200), (5, 3, 9, 300)],
            dtype=np.float64,
        )
        curves = list(cubic_bezier_interpolation(data))
        expected = list(cubic_bezier_interpolation([(0, 0, 7), (3, 1, 8), (5, 3, 9)]))
        for curve, reference in zip(curves, expected):
            assert close_vectors(curve.control_points, reference.control_points)

        data = np.array([(0, 0), (3, 1), (5, 3)], dtype=np.int32)
        curves = list(cubic_bezier_interpolation(data))
        assert all(point.z == 0.0 for curve in curves for point in curve.control_points)

    @pytest.mark.parametrize(
        "array",
        [
            np.array([0.0, 1.0, 2.0]),
            np.zeros((3, 1)),
            np.zeros((3, 2, 2)),
        ],
    )
    def test_rejects_invalid_ndarray_shapes(self, array):
        with pytest.raises(ValueError):
            list(cubic_bezier_interpolation(array))
        with pytest.raises(ValueError):
            tangents_cubic_bezier_interpolation(array)

    @pytest.mark.parametrize(
        "array",
        [
            np.array([("0", "0"), ("1", "1"), ("2", "2")]),
            np.array([("0", "0"), ("1", "1"), ("2", "2")], dtype=object),
            np.array([(True, False)] * 3, dtype=bool),
        ],
    )
    def test_rejects_invalid_ndarray_dtypes(self, array):
        with pytest.raises(TypeError):
            list(cubic_bezier_interpolation(array))
        with pytest.raises(TypeError):
            tangents_cubic_bezier_interpolation(array)

    @pytest.mark.parametrize(
        "array",
        [
            np.array([(0, 0), (1, 1), (np.nan, 2)]),
            np.array([(0, 0), (1, 1), (np.inf, 2)]),
        ],
    )
    def test_rejects_non_finite_ndarray(self, array):
        with pytest.raises(ValueError):
            list(cubic_bezier_interpolation(array))
        with pytest.raises(ValueError):
            tangents_cubic_bezier_interpolation(array)

    def test_tangents_preserve_unnormalized_magnitudes(self):
        points = [(0, 0), (3, 1), (5, 3), (0, 8)]
        curves = list(cubic_bezier_interpolation(points))
        expected = [
            curve.control_points[1] - curve.control_points[0] for curve in curves
        ]
        last_points = curves[-1].control_points
        expected.append(last_points[3] - last_points[2])
        assert close_vectors(
            tangents_cubic_bezier_interpolation(points, normalize=False), expected
        )
        normalized = tangents_cubic_bezier_interpolation(points)
        assert len(normalized) == len(points)
        assert all(tangent.magnitude == pytest.approx(1.0) for tangent in normalized)

    def test_duplicate_point_tangents(self):
        points = [(0, 0), (1, 0), (0, 0)]
        tangents = tangents_cubic_bezier_interpolation(points, normalize=False)
        assert close_vectors(tangents, [(0.5, 0, 0), (0, 0, 0), (-0.5, 0, 0)])
        with pytest.raises(ValueError, match="zero tangent"):
            tangents_cubic_bezier_interpolation(points, normalize=True)

    def test_all_identical_points(self):
        point = Vec3(1e308, -1e308, 1e308)
        points = [point, point, point]
        with warnings.catch_warnings():
            warnings.simplefilter("error")
            curves = list(cubic_bezier_interpolation(points))
            tangents = tangents_cubic_bezier_interpolation(points, normalize=False)
        assert len(curves) == 2
        for curve in curves:
            assert curve.control_points == (point, point, point, point)
        assert tangents == [Vec3(), Vec3(), Vec3()]
        with pytest.raises(ValueError, match="zero tangent"):
            tangents_cubic_bezier_interpolation(points, normalize=True)

    def test_endpoint_exactness_and_c1_continuity(self):
        points = [
            Vec3(1, 2, 3),
            Vec3(4, 1, 2),
            Vec3(7, 5, 1),
            Vec3(2, 8, 4),
        ]
        curves = list(cubic_bezier_interpolation(points))
        assert len(curves) == 3
        for index, curve in enumerate(curves):
            assert curve.start_point == points[index]
            assert curve.end_point == points[index + 1]
            assert curve.control_points[0] == points[index]
            assert curve.control_points[3] == points[index + 1]
        for curve, next_curve in zip(curves, curves[1:]):
            assert curve.tangent(1.0).isclose(next_curve.tangent(0.0))

    @pytest.mark.parametrize("offset", [1e12, 1e15])
    def test_far_from_origin_control_points_and_tangents(self, offset):
        base_points = [
            Vec3(0, 0, 0),
            Vec3(3, 1, 0),
            Vec3(5, 3, 0),
            Vec3(0, 8, 0),
        ]
        shift = Vec3(offset, -offset, offset)
        points = [point + shift for point in base_points]
        local_points = [point - points[0] for point in points]
        curves = list(cubic_bezier_interpolation(points))
        local_curves = list(cubic_bezier_interpolation(local_points))
        base_curves = list(cubic_bezier_interpolation(base_points))
        tolerance = 4.0 * math.ulp(offset)
        for curve, local_curve, base_curve in zip(curves, local_curves, base_curves):
            for point, local_point in zip(
                curve.control_points, local_curve.control_points
            ):
                assert point.isclose(
                    points[0] + local_point, rel_tol=0.0, abs_tol=tolerance
                )
            for point, base_point in zip(
                curve.control_points, base_curve.control_points
            ):
                assert point.isclose(base_point + shift, rel_tol=0.0, abs_tol=tolerance)

        tangents = tangents_cubic_bezier_interpolation(points, normalize=False)
        local_tangents = tangents_cubic_bezier_interpolation(
            local_points, normalize=False
        )
        base_tangents = tangents_cubic_bezier_interpolation(
            base_points, normalize=False
        )
        assert close_vectors(tangents, local_tangents, abs_tol=1e-12)
        assert close_vectors(tangents, base_tangents, abs_tol=1e-12)
        normalized = tangents_cubic_bezier_interpolation(points)
        base_normalized = tangents_cubic_bezier_interpolation(base_points)
        assert close_vectors(normalized, base_normalized, abs_tol=1e-12)

    def test_huge_span_uses_overflow_safe_fallback(self):
        points = [(-1e308, 0, 0), (0, 0, 0), (1e308, 0, 0)]
        with warnings.catch_warnings():
            warnings.simplefilter("error")
            curves = list(cubic_bezier_interpolation(points))
            tangents = tangents_cubic_bezier_interpolation(points, normalize=False)
        assert len(curves) == 2
        expected_control_points = [
            [(-1.0, 0, 0), (-2.0 / 3.0, 0, 0), (-1.0 / 3.0, 0, 0), (0, 0, 0)],
            [(0, 0, 0), (1.0 / 3.0, 0, 0), (2.0 / 3.0, 0, 0), (1.0, 0, 0)],
        ]
        for curve, expected in zip(curves, expected_control_points):
            for point, value in zip(curve.control_points, expected):
                assert point.is_finite
                assert point.isclose(Vec3(value) * 1e308, rel_tol=1e-12, abs_tol=0.0)
        expected_tangent = Vec3(1.0 / 3.0, 0, 0) * 1e308
        for tangent in tangents:
            assert tangent.is_finite
            assert tangent.isclose(expected_tangent, rel_tol=1e-12, abs_tol=0.0)

    @pytest.mark.parametrize(
        "points",
        [
            [(-1e308, -1e308, 0), (0, 0, 0), (1e308, 1e308, 0)],
            [(1e308, -1e308, 0), (1e308, 0, 0), (1e308, 1e308, 0)],
            [(0, 0), (1e-320, 0), (0, 1e-320)],
            [(0, 0), (5e-324, 0), (0, 5e-324)],
        ],
        ids=[
            "diagonal-huge-span",
            "vertical-huge-span",
            "subnormal",
            "min-subnormal",
        ],
    )
    def test_extreme_coordinates_are_finite_and_warning_clean(self, points):
        with warnings.catch_warnings():
            warnings.simplefilter("error")
            curves = list(cubic_bezier_interpolation(points))
            tangents = tangents_cubic_bezier_interpolation(points, normalize=False)
            normalized = tangents_cubic_bezier_interpolation(points, normalize=True)
        assert len(curves) == 2
        assert all(
            point.is_finite for curve in curves for point in curve.control_points
        )
        assert all(tangent.is_finite for tangent in tangents)
        assert all(tangent.is_finite for tangent in normalized)
        assert all(tangent.magnitude == pytest.approx(1.0) for tangent in normalized)

    def test_rejects_overflowing_control_points(self):
        points = [
            (1.7e308, 0, 0),
            (1.7e308, 0, 0),
            (-1.7e308, 0, 0),
        ]
        with warnings.catch_warnings():
            warnings.simplefilter("error")
            with pytest.raises(ValueError, match="non-finite control points"):
                list(cubic_bezier_interpolation(points))


def test_quadratic_to_cubic_bezier():
    r = random.Random(0)

    def random_vec() -> Vec3:
        return Vec3(r.uniform(-10, 10), r.uniform(-10, 10), r.uniform(-10, 10))

    for i in range(1000):
        quadratic = Bezier3P((random_vec(), random_vec(), random_vec()))
        quadratic_approx = list(quadratic.approximate(10))
        cubic = quadratic_to_cubic_bezier(quadratic)
        cubic_approx = list(cubic.approximate(10))

        assert len(quadratic_approx) == len(cubic_approx)
        for p1, p2 in zip(quadratic_approx, cubic_approx):
            assert p1.isclose(p2)


# G1 continuity: normalized end-tangent == normalized start-tangent of next curve
B1 = Bezier4P(Vec2.list([(0, 0), (1, 1), (2, 1), (3, 0)]))

# B1/B2 has G1 continuity:
B2 = Bezier4P(Vec2.list([(3, 0), (4, -1), (5, -1), (6, 0)]))

# B1/B3 has no G1 continuity:
B3 = Bezier4P(Vec2.list([(3, 0), (4, 1), (5, 1), (6, 0)]))

# B1/B4 G1 continuity off tolerance:
B4 = Bezier4P(Vec2.list([(3, 0), (4, -1.03), (5, -1.0), (6, 0)]))

# B1/B5 has a gap between B1 end and B5 start:
B5 = Bezier4P(Vec2.list([(4, 0), (5, -1), (6, -1), (7, 0)]))


def test_g1_continuity_for_bezier_curves():
    assert have_bezier_curves_g1_continuity(B1, B2) is True
    assert have_bezier_curves_g1_continuity(B1, B3) is False
    assert (
        have_bezier_curves_g1_continuity(B1, B4, g1_tol=1e-4) is False
    ), "should be outside of tolerance "
    assert (
        have_bezier_curves_g1_continuity(B1, B5) is False
    ), "end- and start point should match"


D1 = Bezier4P(Vec2.list([(0, 0), (1, 1), (3, 0), (3, 0)]))
D2 = Bezier4P(Vec2.list([(3, 0), (3, 0), (5, -1), (6, 0)]))


def test_g1_continuity_for_degenerated_bezier_curves():
    assert have_bezier_curves_g1_continuity(D1, B2) is False
    assert have_bezier_curves_g1_continuity(B1, D2) is False
    assert have_bezier_curves_g1_continuity(D1, D2) is False


@pytest.mark.parametrize("curve", [D1, D2])
def test_flatten_degenerated_bezier_curves(curve):
    # Degenerated Bezier curves behave like regular curves!
    assert len(list(curve.flattening(0.1))) > 4


@pytest.mark.parametrize(
    "b1,b2",
    [
        (B1, B2),  # G1 continuity, the common case
        (B1, B3),  # without G1 continuity is also a regular B-spline
        (B1, B5),  # regular B-spline, but first control point of B5 is lost
    ],
    ids=["G1", "without G1", "gap"],
)
def test_bezier_curves_to_bspline(b1, b2):
    bspline = bezier_to_bspline([b1, b2])
    # Remove duplicate control point between two adjacent curves:
    expected = list(b1.control_points) + list(b2.control_points)[1:]
    assert bspline.degree == 3, "should be a cubic B-spline"
    assert bspline.control_points == tuple(expected)


def test_quality_of_bezier_to_bspline_conversion_1():
    # This test shows the close relationship between cubic Bézier- and
    # cubic B-spline curves.
    points0 = B1.approximate(10)
    points1 = bezier_to_bspline([B1]).approximate(10)
    for p0, p1 in zip(points0, points1):
        assert p0.isclose(p1) is True, "conversion should be perfect"


def test_quality_of_bezier_to_bspline_conversion_2():
    # This test shows the close relationship between cubic Bézier- and
    # cubic B-spline curves.
    # Remove duplicate point between the two curves:
    points0 = list(B1.approximate(10)) + list(B2.approximate(10))[1:]
    points1 = bezier_to_bspline([B1, B2]).approximate(20)
    for p0, p1 in zip(points0, points1):
        assert p0.isclose(p1) is True, "conversion should be perfect"


def test_bezier_curves_to_bspline_error():
    with pytest.raises(ValueError):
        bezier_to_bspline([])  # one or more curves expected


class TestSplitBezier:
    @pytest.fixture
    def points3(self):
        return Vec2.list([(0, 0), (0, 1), (1.5, 0.75), (2, 2)])

    @pytest.mark.parametrize("t", [-1, 2])
    def test_t_validation(self, points3, t):
        with pytest.raises(ValueError):
            split_bezier(points3, t)

    def test_control_point_validation(self):
        with pytest.raises(ValueError):
            split_bezier([Vec2(0, 0)], 0.5)

    def test_split_cubic_bezier(self, points3):
        left, right = split_bezier(points3, 0.5)
        assert (
            close_vectors(
                left,
                [(0.0, 0.0), (0.0, 0.5), (0.375, 0.6875), (0.8125, 0.90625)],
            )
            is True
        )

        assert (
            close_vectors(
                right,
                [(2.0, 2.0), (1.75, 1.375), (1.25, 1.125), (0.8125, 0.90625)],
            )
            is True
        )


def test_quadratic_bezier_from_3_points():
    qbez = quadratic_bezier_from_3p((0, 0), (3, 2), (6, 0))
    assert qbez.point(0.5).isclose((3, 2))


def test_cubic_bezier_from_3_points():
    cbez = cubic_bezier_from_3p((0, 0), (3, 2), (6, 0))
    assert cbez.point(0.5).isclose((3, 2))


class TestBezierCurveBoundingBox:
    def test_linear_curve(self):
        bbox = cubic_bezier_bbox(Bezier4P(Vec2.list([(0, 0), (1, 1), (2, 2), (3, 3)])))
        assert bbox.extmin == (0, 0, 0)
        assert bbox.extmax == (3, 3, 0)

    def test_reverse_linear_curve(self):
        bbox = cubic_bezier_bbox(
            Bezier4P(Vec2.list([(3, 3), (2, 2), (-2, -2), (-3, -3)]))
        )
        assert bbox.extmin == (-3, -3, 0)
        assert bbox.extmax == (3, 3, 0)

    def test_cubic_bezier_curve_with_one_extrema(self):
        curve = Bezier4P(Vec2.list([(0, 0), (0, 1), (2, 1), (2, 0)]))
        bbox = cubic_bezier_bbox(curve)
        assert bbox.extmax.y == pytest.approx(0.75)

    def test_cubic_bezier_curve_with_two_extrema(self):
        curve = Bezier4P(Vec2.list([(0, 0), (0, 1), (2, -1), (2, 0)]))
        bbox = cubic_bezier_bbox(curve)
        assert bbox.extmin.y == pytest.approx(-0.28867513459481287)
        assert bbox.extmax.y == pytest.approx(+0.28867513459481287)

    def test_closed_3d_cubic_bezier_curve(self):
        curve = Bezier4P(Vec3.list([(0, 0, -1), (2, 3, 0), (-2, 3, 0), (0, 0, -1)]))
        bbox = cubic_bezier_bbox(curve)
        assert bbox.extmin.x == pytest.approx(-0.5773502691896258)
        assert bbox.extmin.z == pytest.approx(-1.0)
        assert bbox.extmax.x == pytest.approx(+0.5773502691896258)
        assert bbox.extmax.y == pytest.approx(+2.25)
        assert bbox.extmax.z == pytest.approx(-0.25)

    def test_quadratic_bezier_curve_box(self):
        curve = Bezier3P(Vec2.list([(0, 0), (1, 1), (2, 0)]))
        bbox = quadratic_bezier_bbox(curve)
        assert bbox.extmax.y == pytest.approx(0.5)


class TestRayCubicBezierCurve2dIntersection:
    @pytest.fixture
    def curve(self):
        return Bezier4P(Vec2.list([(0, -2), (2, 6), (4, -6), (6, 2)]))

    def test_no_intersection(self, curve):
        assert len(intersection_ray_cubic_bezier_2d((0, -6), (1, -6), curve)) == 0

    def test_one_intersection_point(self, curve):
        points = intersection_ray_cubic_bezier_2d((3, -6), (3, 6), curve)
        assert len(points) == 1
        assert points[0].isclose((3, 0))

    def test_two_intersection_points(self, curve):
        points = intersection_ray_cubic_bezier_2d((-1.4, -2.5), (7.1, 3.9), curve)
        assert len(points) == 2
        expected = (
            (0.18851028511733303, -1.3039451970881237),
            (2.5249135145844264, 0.4552289992165126),
        )
        assert all(p.isclose(e) for e, p in zip(expected, points)) is True

    def test_three_intersection_points(self, curve):
        points = intersection_ray_cubic_bezier_2d((0, 0), (1, 0), curve)
        assert len(points) == 3
        expected = (
            (0.6762099922755492, 0.0),
            (3.0, 0.0),
            (5.323790007724451, 0.0),
        )
        assert all(p.isclose(e) for e, p in zip(expected, points)) is True

    def test_collinear_ray_and_curve(self):
        curve = Bezier4P(Vec2.list([(0, 0), (1, 0), (2, 0), (3, 0)]))
        ip = intersection_ray_cubic_bezier_2d((0, 0), (1, 0), curve)
        assert len(ip) == 1
        assert ip[0].isclose((0, 0))  # ???

    @pytest.mark.parametrize("x", [0, 0.5, 1, 3])
    def test_linear_ray_and_curve(self, x):
        curve = Bezier4P(Vec2.list([(0, 0), (1, 0), (2, 0), (3, 0)]))
        # ray defined in +y direction
        ip = intersection_ray_cubic_bezier_2d((x, -1), (x, 0), curve)
        assert len(ip) == 1
        assert ip[0].isclose((x, 0))
        # ray defined in -y direction
        ip = intersection_ray_cubic_bezier_2d((x, 2), (x, 1), curve)
        assert len(ip) == 1
        assert ip[0].isclose((x, 0))


class _MalformedCurve:
    def __init__(self, points):
        self.control_points = points


def _non_finite_vec2() -> Vec2:
    return Vec2(math.nan, 0.0)


def _non_finite_vec3() -> Vec3:
    return Vec3(math.inf, 0.0, 0.0)


class TestCurveToolsValidation:
    def test_quadratic_to_cubic_bezier_validation(self):
        quadratic = Bezier3P(Vec2.list([(0, 0), (1, 2), (3, 0)]))
        cubic = Bezier4P(Vec2.list([(0, 0), (1, 2), (2, 2), (3, 0)]))
        with pytest.raises(TypeError):
            quadratic_to_cubic_bezier(object())
        with pytest.raises(ValueError):
            quadratic_to_cubic_bezier(cubic)
        malformed = Bezier3P([Vec3(), _non_finite_vec3(), Vec3(1, 0, 0)])
        with pytest.raises(ValueError):
            quadratic_to_cubic_bezier(malformed)
        converted = quadratic_to_cubic_bezier(quadratic)
        assert len(converted.control_points) == 4
        assert converted.point(0.5).isclose(quadratic.point(0.5))

    def test_quadratic_to_cubic_bezier_overflow_fallback(self):
        curve = Bezier3P(
            Vec3.list([(-1.7e308, 0, 0), (1.7e308, 0, 0), (1.7e308, 0, 0)])
        )
        with warnings.catch_warnings():
            warnings.simplefilter("error")
            result = quadratic_to_cubic_bezier(curve)
        assert all(point.is_finite for point in result.control_points)

    def test_bezier_to_bspline_validation(self):
        cubic = Bezier4P(Vec2.list([(0, 0), (1, 2), (2, 2), (3, 0)]))
        bad_points = _MalformedCurve((Vec3(), Vec3(1, 0, 0)))
        with pytest.raises(TypeError):
            bezier_to_bspline([object()])
        with pytest.raises(ValueError):
            bezier_to_bspline([bad_points])
        non_finite = Bezier4P(
            [Vec3(), _non_finite_vec3(), Vec3(2, 0, 0), Vec3(3, 0, 0)]
        )
        with pytest.raises(ValueError):
            bezier_to_bspline([cubic, non_finite])
        assert bezier_to_bspline([cubic]).degree == 3

    def test_reverse_bezier_curves_validation(self):
        cubic = Bezier4P(Vec2.list([(0, 0), (1, 2), (2, 2), (3, 0)]))
        quadratic = Bezier3P(Vec2.list([(0, 0), (1, 2), (3, 0)]))
        with pytest.raises(TypeError):
            reverse_bezier_curves([object()])
        with pytest.raises(TypeError):
            reverse_bezier_curves(
                [_MalformedCurve((Vec3(), Vec3(1, 0, 0), Vec3(2, 0, 0)))]
            )
        with pytest.raises(ValueError):
            reverse_bezier_curves([_MalformedCurve((Vec3(), Vec3(1, 0, 0)))])
        non_finite = Bezier3P([Vec3(), _non_finite_vec3(), Vec3(1, 0, 0)])
        with pytest.raises(ValueError):
            reverse_bezier_curves([non_finite])
        result = reverse_bezier_curves([quadratic, cubic])
        assert result[0].control_points == tuple(reversed(cubic.control_points))
        assert result[1].control_points == tuple(reversed(quadratic.control_points))

    def test_g1_continuity_validation(self):
        b1 = Bezier4P(Vec2.list([(0, 0), (1, 1), (2, 1), (3, 0)]))
        b2 = Bezier4P(Vec2.list([(3, 0), (4, -1), (5, -1), (6, 0)]))
        with pytest.raises(TypeError):
            have_bezier_curves_g1_continuity(object(), b2)
        with pytest.raises(ValueError):
            have_bezier_curves_g1_continuity(b1, b1, g1_tol=math.nan)
        with pytest.raises(ValueError):
            have_bezier_curves_g1_continuity(b1, b2, g1_tol=-1e-4)
        with pytest.raises(ValueError):
            have_bezier_curves_g1_continuity(b1, b2, g1_tol=math.inf)
        with pytest.raises(TypeError):
            have_bezier_curves_g1_continuity(b1, b2, g1_tol="1e-4")
        malformed = Bezier4P([Vec3(), _non_finite_vec3(), Vec3(2, 0, 0), Vec3(3, 0, 0)])
        with pytest.raises(ValueError):
            have_bezier_curves_g1_continuity(b1, malformed)

    @pytest.mark.parametrize("offset", [1e12, 1e15])
    def test_g1_continuity_endpoint_tolerance_is_scale_independent(self, offset):
        b1 = Bezier4P(
            Vec3.list(
                [
                    (offset, offset, 0),
                    (offset + 1, offset + 1, 0),
                    (offset + 2, offset + 1, 0),
                    (offset + 3, offset, 0),
                ]
            )
        )
        b2 = Bezier4P(
            Vec3.list(
                [
                    (offset + 3, offset, 0),
                    (offset + 4, offset - 1, 0),
                    (offset + 5, offset - 1, 0),
                    (offset + 6, offset, 0),
                ]
            )
        )
        gap = Bezier4P(
            Vec3.list(
                [
                    (offset + 1003, offset, 0),
                    (offset + 1004, offset - 1, 0),
                    (offset + 1005, offset - 1, 0),
                    (offset + 1006, offset, 0),
                ]
            )
        )
        assert have_bezier_curves_g1_continuity(b1, b2) is True
        assert have_bezier_curves_g1_continuity(b1, gap) is False

    def test_g1_continuity_subnormal_tangents(self):
        eps = 5e-324
        b1 = Bezier4P(Vec3.list([(-eps, 0, 0), (-eps, 0, 0), (-eps, 0, 0), (0, 0, 0)]))
        b2 = Bezier4P(Vec3.list([(0, 0, 0), (eps, 0, 0), (eps, 0, 0), (eps, 0, 0)]))
        with warnings.catch_warnings():
            warnings.simplefilter("error")
            assert have_bezier_curves_g1_continuity(b1, b2) is True


class TestSplitBezierValidation:
    def test_parameter_validation(self):
        points = Vec2.list([(0, 0), (0, 1), (1.5, 0.75), (2, 2)])
        for value in (math.nan, math.inf, -math.inf, -1.0, 2.0):
            with pytest.raises(ValueError):
                split_bezier(points, value)
        with pytest.raises(TypeError):
            split_bezier(points, "0.5")
        with pytest.raises(ValueError):
            split_bezier([Vec2(0, 0)], 0.5)

    def test_point_validation(self):
        with pytest.raises(TypeError):
            split_bezier([Vec2(0, 0), "invalid"], 0.5)
        with pytest.raises(TypeError):
            split_bezier([Vec2(0, 0), Vec3(1, 0, 0)], 0.5)
        with pytest.raises(ValueError):
            split_bezier([Vec2(0, 0), _non_finite_vec2()], 0.5)
        with pytest.raises(ValueError):
            split_bezier([Vec3(), _non_finite_vec3()], 0.5)

    def test_preserves_vec2_and_vec3_types(self):
        points2 = Vec2.list([(0, 0), (1, 2), (3, 0)])
        left2, right2 = split_bezier(points2, 0.25)
        assert all(isinstance(point, Vec2) for point in left2 + right2)
        points3 = Vec3.list([(0, 0, 1), (1, 2, 1), (3, 0, 1)])
        left3, right3 = split_bezier(points3, 0.25)
        assert all(isinstance(point, Vec3) for point in left3 + right3)

    def test_high_degree_curve_is_not_recursive(self):
        points = [Vec2(float(index), float(index % 2)) for index in range(1050)]
        left, right = split_bezier(points, 0.5)
        assert len(left) == 1050
        assert len(right) == 1050
        assert all(point.is_finite for point in left + right)

    def test_far_from_origin_split(self):
        offset = 1e15
        local = Vec2.list([(0, 0), (0, 4), (8, 4), (8, 0)])
        local_left, local_right = split_bezier(local, 0.5)
        far = [Vec2(offset + point.x, offset + point.y) for point in local]
        left, right = split_bezier(far, 0.5)
        tolerance = 4.0 * math.ulp(offset)
        for point, reference in zip(left + right, local_left + local_right):
            expected = Vec2(offset + reference.x, offset + reference.y)
            assert point.isclose(expected, rel_tol=0.0, abs_tol=tolerance)

    def test_overflow_split_is_finite(self):
        points = Vec2.list([(-1.7e308, 0), (1.7e308, 0)])
        with warnings.catch_warnings():
            warnings.simplefilter("error")
            left, right = split_bezier(points, 0.5)
        assert all(point.is_finite for point in left + right)
        assert left[1].isclose((0, 0))
        assert right[1].isclose((0, 0))


class TestQuadraticAndCubicBezierFrom3P:
    def test_input_validation(self):
        with pytest.raises(TypeError):
            quadratic_bezier_from_3p(("a", "b"), (3, 2), (6, 0))
        with pytest.raises(ValueError):
            quadratic_bezier_from_3p((math.nan, 0), (3, 2), (6, 0))
        with pytest.raises(ValueError):
            quadratic_bezier_from_3p((0, 0), (math.inf, 2), (6, 0))
        with pytest.raises(ValueError):
            cubic_bezier_from_3p((0, 0), (3, math.nan), (6, 0))
        with pytest.raises(TypeError):
            cubic_bezier_from_3p((0, 0), (3, 2), ("6", 0))

    @pytest.mark.parametrize(
        "p1,p2,p3,expected_control",
        [
            ((1, 1), (1, 1), (6, 0), (1, 1)),
            ((0, 0), (3, 2), (3, 2), (3, 2)),
            ((2, 2), (2, 2), (2, 2), (2, 2)),
        ],
    )
    def test_degenerate_geometry_produces_finite_curve(
        self, p1, p2, p3, expected_control
    ):
        with warnings.catch_warnings():
            warnings.simplefilter("error")
            quadratic = quadratic_bezier_from_3p(p1, p2, p3)
            cubic = cubic_bezier_from_3p(p1, p2, p3)
        assert quadratic.control_points[1].isclose(expected_control)
        assert all(point.is_finite for point in quadratic.control_points)
        assert all(point.is_finite for point in cubic.control_points)

    def test_p2_extremely_close_to_p1(self):
        with warnings.catch_warnings():
            warnings.simplefilter("error")
            curve = quadratic_bezier_from_3p((0, 0), (1e-320, 0), (1, 0))
        assert all(point.is_finite for point in curve.control_points)
        assert curve.control_points[1].isclose((0.5, 0, 0))

    def test_min_subnormal_p2(self):
        with warnings.catch_warnings():
            warnings.simplefilter("error")
            curve = quadratic_bezier_from_3p((0, 0), (5e-324, 0), (1, 0))
        assert all(point.is_finite for point in curve.control_points)
        assert curve.control_points[1].isclose((0.5, 0, 0))

    def test_extreme_scale_fallback(self):
        with warnings.catch_warnings():
            warnings.simplefilter("error")
            curve = quadratic_bezier_from_3p((-1.7e308, 0), (0, 0), (1.7e308, 0))
            cubic = cubic_bezier_from_3p((-1.7e308, 0), (0, 0), (1.7e308, 0))
        assert all(point.is_finite for point in curve.control_points)
        assert curve.control_points[1].isclose((0, 0))
        assert all(point.is_finite for point in cubic.control_points)

    def test_rejects_control_point_beyond_float_range(self):
        with warnings.catch_warnings():
            warnings.simplefilter("error")
            with pytest.raises(ValueError):
                quadratic_bezier_from_3p((0, 0), (1.7e308, 0), (0, 0))


class TestBezierCurveBoundingBoxValidation:
    def test_input_validation(self):
        cubic2 = Bezier4P(Vec2.list([(0, 0), (1, 1), (2, 1), (3, 0)]))
        cubic3 = Bezier3P(Vec2.list([(0, 0), (1, 1), (2, 0)]))
        with pytest.raises(TypeError):
            cubic_bezier_bbox(object())
        with pytest.raises(ValueError):
            cubic_bezier_bbox(cubic3)
        with pytest.raises(ValueError):
            quadratic_bezier_bbox(cubic2)
        non_finite_cubic = Bezier4P(
            [Vec3(), _non_finite_vec3(), Vec3(2, 0, 0), Vec3(3, 0, 0)]
        )
        with pytest.raises(ValueError):
            cubic_bezier_bbox(non_finite_cubic)
        non_finite_quadratic = Bezier3P([Vec3(), _non_finite_vec3(), Vec3(1, 0, 0)])
        with pytest.raises(ValueError):
            quadratic_bezier_bbox(non_finite_quadratic)
        for value in (math.nan, math.inf, -1e-12):
            with pytest.raises(ValueError):
                cubic_bezier_bbox(cubic2, abs_tol=value)
            with pytest.raises(ValueError):
                quadratic_bezier_bbox(cubic3, abs_tol=value)
        with pytest.raises(TypeError):
            cubic_bezier_bbox(cubic2, abs_tol="1e-12")
        assert cubic_bezier_bbox(cubic2, abs_tol=0.0).has_data

    def test_tiny_curve_keeps_extrema(self):
        cubic = Bezier4P(Vec2.list([(0, 0), (0, 1e-13), (2e-13, 1e-13), (2e-13, 0)]))
        quadratic = Bezier3P(Vec2.list([(0, 0), (1e-13, 1e-13), (2e-13, 0)]))
        assert cubic_bezier_bbox(cubic).extmax.y == pytest.approx(0.75e-13, rel=1e-9)
        assert quadratic_bezier_bbox(quadratic).extmax.y == pytest.approx(
            0.5e-13, rel=1e-9
        )

    def test_far_from_origin_bbox(self):
        offset = 1e15
        local = Bezier4P(Vec2.list([(0, 0), (0, 4), (8, 4), (8, 0)]))
        shifted = Bezier4P(
            [
                Vec3(point.x + offset, point.y + offset, 0)
                for point in local.control_points
            ]
        )
        local_bbox = cubic_bezier_bbox(local)
        bbox = cubic_bezier_bbox(shifted)
        tolerance = 4.0 * math.ulp(offset)
        assert bbox.extmin.x == pytest.approx(offset, rel=0.0, abs=tolerance)
        assert bbox.extmax.x == pytest.approx(
            offset + local_bbox.extmax.x, rel=0.0, abs=tolerance
        )
        assert bbox.extmax.y == pytest.approx(
            offset + local_bbox.extmax.y, rel=0.0, abs=tolerance
        )

    def test_huge_coordinates_bbox_is_finite(self):
        cubic = Bezier4P(
            Vec3.list(
                [
                    (-1e308, -1e308, 0),
                    (-1e308, 1e308, 0),
                    (1e308, -1e308, 0),
                    (1e308, 1e308, 0),
                ]
            )
        )
        with warnings.catch_warnings():
            warnings.simplefilter("error")
            bbox = cubic_bezier_bbox(cubic)
        assert bbox.extmin.is_finite
        assert bbox.extmax.is_finite
        assert bbox.extmin.x == pytest.approx(-1e308, rel=1e-12)
        assert bbox.extmax.x == pytest.approx(1e308, rel=1e-12)

    def test_quadratic_bbox_uses_linear_derivative(self):
        quadratic = Bezier3P(Vec2.list([(0, 0), (0, 1), (2, 0)]))
        bbox = quadratic_bezier_bbox(quadratic)
        assert bbox.extmin.x == pytest.approx(0.0)
        assert bbox.extmin.y == pytest.approx(0.0)
        assert bbox.extmax.x == pytest.approx(2.0)
        assert bbox.extmax.y == pytest.approx(0.5)


class TestRayCubicBezierIntersectionValidation:
    @pytest.fixture
    def curve(self):
        return Bezier4P(Vec2.list([(0, -2), (2, 6), (4, -6), (6, 2)]))

    def test_input_validation(self, curve):
        with pytest.raises(ValueError):
            intersection_ray_cubic_bezier_2d((0, 0), (0, 0), curve)
        with pytest.raises(ValueError):
            intersection_ray_cubic_bezier_2d((math.nan, 0), (1, 0), curve)
        with pytest.raises(ValueError):
            intersection_ray_cubic_bezier_2d((0, 0), (math.inf, 0), curve)
        with pytest.raises(TypeError):
            intersection_ray_cubic_bezier_2d((0, 0), (1, 0), object())
        with pytest.raises(ValueError):
            intersection_ray_cubic_bezier_2d(
                (0, 0), (1, 0), Bezier3P(Vec2.list([(0, 0), (1, 1), (2, 0)]))
            )
        non_finite = Bezier4P(
            [Vec3(), _non_finite_vec3(), Vec3(2, 0, 0), Vec3(3, 0, 0)]
        )
        with pytest.raises(ValueError):
            intersection_ray_cubic_bezier_2d((0, 0), (1, 0), non_finite)
        with pytest.raises(ValueError):
            intersection_params_ray_cubic_bezier(
                (0, 0), (1, 0), [(0, 0), (1, 1), (2, 0)]
            )
        with pytest.raises(ValueError):
            intersection_params_ray_cubic_bezier((0, 0), (0, 0), curve.control_points)
        with pytest.raises(ValueError):
            intersection_params_ray_cubic_bezier(
                (0, 0), (1, 0), [(0, 0), (1, 1), (2, 0), (math.nan, 0)]
            )

    @pytest.mark.parametrize("scale", [1e-200, 1e155, 1e16])
    def test_uniform_scale_preserves_intersections(self, curve, scale):
        expected = (
            (0.6762099922755492, 0.0),
            (3.0, 0.0),
            (5.323790007724451, 0.0),
        )
        scaled_curve = Bezier4P(
            [
                Vec3(point.x * scale, point.y * scale, 0)
                for point in curve.control_points
            ]
        )
        with warnings.catch_warnings():
            warnings.simplefilter("error")
            points = intersection_ray_cubic_bezier_2d((0, 0), (scale, 0), scaled_curve)
        assert len(points) == 3
        tolerance = abs(scale) * 1e-12
        for point, reference in zip(points, expected):
            assert point.x == pytest.approx(
                reference[0] * scale, rel=1e-12, abs=tolerance
            )
            assert point.y == pytest.approx(0.0, abs=tolerance)

    def test_far_from_origin_intersections(self, curve):
        offset = 1e16
        scale = 10.0
        shifted_curve = Bezier4P(
            [
                Vec3(
                    offset + point.x * scale,
                    offset + point.y * scale,
                    0,
                )
                for point in curve.control_points
            ]
        )
        points = intersection_ray_cubic_bezier_2d(
            (offset, offset), (offset + scale, offset), shifted_curve
        )
        assert len(points) == 3
        expected_x = (0.6762099922755492, 3.0, 5.323790007724451)
        tolerance = 2.0 * math.ulp(offset) / scale
        for point, reference_x in zip(points, expected_x):
            local_x = (point.x - offset) / scale
            local_y = (point.y - offset) / scale
            assert local_x == pytest.approx(reference_x, rel=0.0, abs=tolerance)
            assert local_y == pytest.approx(0.0, rel=0.0, abs=tolerance)

    def test_intersection_evaluation_handles_overflowing_spans(self):
        curve = Bezier4P(
            Vec3.list(
                [
                    (-1e308, -1e308, 0),
                    (-1e308, 1e308, 0),
                    (1e308, -1e308, 0),
                    (1e308, 1e308, 0),
                ]
            )
        )
        with warnings.catch_warnings():
            warnings.simplefilter("error")
            points = intersection_ray_cubic_bezier_2d((0, 0), (1, 0), curve)
        assert len(points) >= 1
        assert all(point.is_finite for point in points)

    def test_params_ignore_z_axis(self, curve):
        params_2d = intersection_params_ray_cubic_bezier(
            (0, 0), (1, 0), curve.control_points
        )
        params_3d = intersection_params_ray_cubic_bezier(
            (0, 0, 5), (1, 0, -3), curve.control_points
        )
        assert params_2d == params_3d


class TestCurveToolsReviewFollowUp:
    @pytest.mark.parametrize("scale", [1e-200, 1e-150, 1e-75, 1.0, 1e200])
    def test_endpoint_intersection_roots_across_scales(self, scale):
        control_points = [(0, 0), (1, 1), (2, -1), (3, 0)]
        curve = Bezier4P([Vec2(scale * x, scale * y) for x, y in control_points])
        with warnings.catch_warnings():
            warnings.simplefilter("error")
            params = intersection_params_ray_cubic_bezier(
                (0, 0), (scale, 0), curve.control_points
            )
            points = intersection_ray_cubic_bezier_2d((0, 0), (scale, 0), curve)
        assert len(params) == 3
        assert params[0] == 0.0
        assert params[1] == pytest.approx(0.5)
        assert params[-1] == 1.0
        assert len(points) == 3
        expected = ((0.0, 0.0), (1.5 * scale, 0.0), (3.0 * scale, 0.0))
        tolerance = abs(scale) * 1e-12
        for point, reference in zip(points, expected):
            assert point.x == pytest.approx(reference[0], rel=1e-9, abs=tolerance)
            assert point.y == pytest.approx(0.0, abs=tolerance)

    @pytest.mark.parametrize("z_value", [math.nan, math.inf, -math.inf])
    def test_2d_intersection_ignores_non_finite_z(self, z_value):
        values = ((0, -2), (2, 6), (4, -6), (6, 2))
        curve = Bezier4P([Vec3(x, y, z_value) for x, y in values])
        with warnings.catch_warnings():
            warnings.simplefilter("error")
            points = intersection_ray_cubic_bezier_2d((0, 0), (1, 0), curve)
            params = intersection_params_ray_cubic_bezier(
                Vec3(0, 0, z_value), Vec3(1, 0, z_value), curve.control_points
            )
        assert len(points) == 3
        assert len(params) == 3
        assert all(point.is_finite for point in points)
        with pytest.raises(ValueError):
            cubic_bezier_bbox(curve)

    @pytest.mark.parametrize(
        "points",
        [
            [(0, 0), (1, 1), (2, 0)],
            [Vec2(0, 0), (1, 1), (2, 0)],
            [Vec3(0, 0, 0), (1, 1, 0), (2, 0, 0)],
            [Vec2(0, 0), Vec3(1, 1, 0)],
            [Vec3(0, 0, 0), Vec2(1, 1)],
        ],
    )
    def test_split_rejects_plain_and_mixed_points(self, points):
        with pytest.raises(TypeError):
            split_bezier(points, 0.5)

    def test_g1_continuity_uses_absolute_tolerance(self):
        angle = 3e-5
        b1 = Bezier4P(Vec2.list([(-3, 0), (-2, 0), (-1, 0), (0, 0)]))
        b2 = Bezier4P(
            Vec2.list(
                [
                    (0, 0),
                    (math.cos(angle), math.sin(angle)),
                    (1, 1),
                    (2, 0),
                ]
            )
        )
        assert have_bezier_curves_g1_continuity(b1, b2, g1_tol=1e-9) is True
        assert have_bezier_curves_g1_continuity(b1, b2, g1_tol=1e-12) is False
        same = Bezier4P(Vec2.list([(0, 0), (1, 0), (2, 1), (3, 0)]))
        assert have_bezier_curves_g1_continuity(b1, same, g1_tol=1e-12) is True

    def test_reverse_validates_callability_before_reversing(self):
        calls = []

        class CurveWithReverse:
            control_points = (Vec3(), Vec3(1, 0, 0), Vec3(2, 0, 0))

            def reverse(self):
                calls.append("reverse")
                return Bezier3P(self.control_points)

        class CurveWithoutReverse:
            control_points = (Vec3(), Vec3(1, 0, 0), Vec3(2, 0, 0))

        with pytest.raises(TypeError):
            reverse_bezier_curves([CurveWithReverse(), CurveWithoutReverse()])
        assert calls == []
