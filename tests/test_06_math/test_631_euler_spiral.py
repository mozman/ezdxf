# Copyright (c) 2010-2026, Manfred Moitzi
# License: MIT License
import math
import sys

import pytest

from ezdxf.math import Vec3, EulerSpiral

expected_points = [
    (0.0, 0.0),
    (0.4999511740825297, 0.0052079700401204115),
    (0.9984386298732051, 0.04162018680354727),
    (1.4881781381788683, 0.13983245006537945),
    (1.950575376400689, 0.32742809475140117),
    (2.3516635612082637, 0.6232038763353498),
    (2.6419211461129612, 1.0273042596599036),
    (2.7637603836444486, 1.508692266880192),
    (2.6703873925886734, 1.9952474226508425),
    (2.3560032436793246, 2.3764778085055416),
    (1.8881278295102397, 2.5308555736914045),
]

FRESNEL_REFERENCE = [
    (0.1, 0.09999975000028935, 0.0001666663690478558, 1e-11),
    (0.25, 0.24997558704126485, 0.0026039850200602057, 1e-11),
    (0.5, 0.49921931493660254, 0.020810093401773633, 1e-11),
    (1.0, 0.9752876882003445, 0.16371404737570058, 1e-11),
    (1.25, 1.1758317806041318, 0.3116019381676749, 1e-11),
    (2.0, 1.3351936962943367, 0.9976237113254213, 1e-11),
    (2.5, 0.9440639147551199, 1.2654277868457022, 1e-11),
    (3.0, 0.5764892491717597, 0.9863516107510187, 1e-11),
    (4.0, 1.1331319587833026, 0.9075134199533208, 1e-11),
    (5.0, 0.8652162301569503, 0.6880970902337671, 1e-11),
    (6.0, 0.758321618067156, 0.7798607994782989, 1e-9),
    (7.0, 0.7995146293633676, 0.7728810636962375, 1e-10),
    (8.0, 0.9534817329854551, 0.7809516234808856, 1e-12),
    (10.0, 0.8590337564750236, 0.7900211549833734, 1e-12),
]


def test_approximate():
    spiral = EulerSpiral(2.0)
    results = list(spiral.approximate(5, 10))
    assert len(results) == len(expected_points)
    for expected, result in zip(expected_points, results):
        assert Vec3(expected).isclose(result)


def test_approximate_endpoints_exact():
    spiral = EulerSpiral(2.0)
    results = list(spiral.approximate(5, 10))
    assert results[0] == Vec3(0, 0, 0)
    assert results[-1] == spiral.point(5)

    tiny_length = math.ulp(0.0)
    tiny_results = list(spiral.approximate(tiny_length, 3))
    assert len(tiny_results) == 4
    assert tiny_results[0] == Vec3(0, 0, 0)
    assert tiny_results[-1].x == tiny_length
    assert tiny_results[-1].y == 0.0

    huge_length = sys.float_info.max
    huge_results = list(spiral.approximate(huge_length, 3))
    assert len(huge_results) == 4
    assert all(point.is_finite for point in huge_results)
    assert huge_results[-1] == spiral.point(huge_length)


def test_radius():
    spiral = EulerSpiral(2.0)
    assert math.isclose(spiral.radius(1), 4.0)
    assert math.isinf(spiral.radius(0))


def test_tangent():
    spiral = EulerSpiral(2.0)
    assert math.isclose(spiral.tangent(1).angle, 0.125)


def test_distance():
    spiral = EulerSpiral(2.0)
    assert math.isclose(spiral.distance(10), 0.4)


def test_circle_midpoint():
    spiral = EulerSpiral(2.0)
    m = spiral.circle_center(2.0)
    assert m.isclose((0.9917242991922831, 2.0825932185321467, 0))


def test_as_bspline():
    spiral = EulerSpiral(2.0)
    spline = spiral.bspline(5, 10)
    assert spline.degree == 3
    assert spline.max_t == 5
    results = list(spline.approximate(10))
    assert len(results) == len(expected_points)
    for expected, result in zip(expected_points, results):
        assert Vec3(expected).isclose(result)


@pytest.mark.parametrize("q, expected_x, expected_y, rel_tol", FRESNEL_REFERENCE)
def test_dimensionless_accuracy(q, expected_x, expected_y, rel_tol):
    point = EulerSpiral(1.0).point(q)
    assert math.isclose(point.x, expected_x, rel_tol=rel_tol, abs_tol=0.0)
    assert math.isclose(point.y, expected_y, rel_tol=rel_tol, abs_tol=0.0)


@pytest.mark.parametrize("t", [0.25, 1.0, 3.0, 7.0, 100.0])
def test_odd_symmetry(t):
    spiral = EulerSpiral(1.0)
    assert spiral.point(-t) == -spiral.point(t)


@pytest.mark.parametrize("scale", [1e-200, 1e200])
def test_scale_invariance(scale):
    base = EulerSpiral(1.0)
    scaled = EulerSpiral(scale)
    expected_point = base.point(1.0)
    actual_point = scaled.point(scale)
    assert actual_point.is_finite
    assert math.isclose(
        actual_point.x, expected_point.x * scale, rel_tol=1e-14, abs_tol=0.0
    )
    assert math.isclose(
        actual_point.y, expected_point.y * scale, rel_tol=1e-14, abs_tol=0.0
    )
    assert scaled.radius(scale) == pytest.approx(scale, rel=1e-15, abs=0.0)
    assert scaled.distance(scale) == pytest.approx(scale, rel=1e-15, abs=0.0)
    assert math.isclose(scaled.tangent(scale).angle, base.tangent(1.0).angle)
    assert math.isfinite(scaled.tangent(scale).angle)


def test_extreme_mixed_scales():
    spiral = EulerSpiral(1e200)
    point = spiral.point(1e-200)
    assert point.x == 1e-200
    assert point.y == 0.0

    spiral = EulerSpiral(1e200)
    point = spiral.point(1e200)
    assert point.is_finite
    assert point.x == pytest.approx(9.752876882003446e199, rel=1e-14)
    assert point.y == pytest.approx(1.6371404737570057e199, rel=1e-14)

    spiral = EulerSpiral(1e-200)
    point = spiral.point(1e200)
    limit = 1e-200 * math.sqrt(math.pi) / 2.0
    assert point.is_finite
    assert point.x == pytest.approx(limit, rel=1e-14, abs=0.0)
    assert point.y == pytest.approx(limit, rel=1e-14, abs=0.0)


class TestValidation:
    @pytest.mark.parametrize("curvature", [0.0, -1.0, math.nan, math.inf, -math.inf])
    def test_invalid_curvature_value(self, curvature):
        with pytest.raises(ValueError):
            EulerSpiral(curvature)

    @pytest.mark.parametrize("curvature", ["1", None, object()])
    def test_invalid_curvature_type(self, curvature):
        with pytest.raises(TypeError):
            EulerSpiral(curvature)

    @pytest.mark.parametrize(
        "method_name", ["point", "tangent", "radius", "circle_center"]
    )
    @pytest.mark.parametrize("t", [math.nan, math.inf, -math.inf])
    def test_rejects_non_finite_t(self, method_name, t):
        spiral = EulerSpiral()
        with pytest.raises(ValueError):
            getattr(spiral, method_name)(t)

    @pytest.mark.parametrize(
        "method_name", ["point", "tangent", "radius", "circle_center"]
    )
    @pytest.mark.parametrize("t", ["1", None, object()])
    def test_rejects_invalid_t_type(self, method_name, t):
        spiral = EulerSpiral()
        with pytest.raises(TypeError):
            getattr(spiral, method_name)(t)

    @pytest.mark.parametrize("t", [-1.0, -0.5])
    def test_radius_rejects_negative_t(self, t):
        with pytest.raises(ValueError):
            EulerSpiral().radius(t)

    @pytest.mark.parametrize("t", [0.0, -1.0, -0.5])
    def test_circle_center_requires_positive_t(self, t):
        with pytest.raises(ValueError):
            EulerSpiral().circle_center(t)

    @pytest.mark.parametrize("radius", [0.0, -1.0, math.nan, math.inf, -math.inf])
    def test_invalid_distance_radius_value(self, radius):
        with pytest.raises(ValueError):
            EulerSpiral().distance(radius)

    @pytest.mark.parametrize("radius", ["1", None, object()])
    def test_invalid_distance_radius_type(self, radius):
        with pytest.raises(TypeError):
            EulerSpiral().distance(radius)

    @pytest.mark.parametrize("length", [-1.0, math.nan, math.inf, -math.inf])
    def test_approximate_invalid_length_value(self, length):
        with pytest.raises(ValueError):
            EulerSpiral().approximate(length, 10)

    @pytest.mark.parametrize("length", ["1", None, object()])
    def test_approximate_invalid_length_type(self, length):
        with pytest.raises(TypeError):
            EulerSpiral().approximate(length, 10)

    @pytest.mark.parametrize("segments", [0, -1, -10])
    def test_approximate_invalid_segments_value(self, segments):
        with pytest.raises(ValueError):
            EulerSpiral().approximate(1.0, segments)

    @pytest.mark.parametrize("segments", [True, False, 1.5, "1", None])
    def test_approximate_invalid_segments_type(self, segments):
        with pytest.raises(TypeError):
            EulerSpiral().approximate(1.0, segments)

    def test_approximate_validates_eagerly(self):
        spiral = EulerSpiral()
        with pytest.raises(ValueError):
            spiral.approximate(1.0, 0)
        with pytest.raises(ValueError):
            spiral.approximate(-1.0, 1)
        with pytest.raises(TypeError):
            spiral.approximate(1.0, True)

    @pytest.mark.parametrize("length", [0.0, -1.0, math.nan, math.inf, -math.inf])
    def test_bspline_invalid_length_value(self, length):
        with pytest.raises(ValueError):
            EulerSpiral().bspline(length)

    @pytest.mark.parametrize("length", ["1", None, object()])
    def test_bspline_invalid_length_type(self, length):
        with pytest.raises(TypeError):
            EulerSpiral().bspline(length)

    @pytest.mark.parametrize("segments", [0, -1])
    def test_bspline_invalid_segments_value(self, segments):
        with pytest.raises(ValueError):
            EulerSpiral().bspline(1.0, segments=segments)

    @pytest.mark.parametrize("segments", [True, False, 1.5, "1", None])
    def test_bspline_invalid_segments_type(self, segments):
        with pytest.raises(TypeError):
            EulerSpiral().bspline(1.0, segments=segments)

    @pytest.mark.parametrize("degree", [0, -1, 12])
    def test_bspline_invalid_degree_value(self, degree):
        with pytest.raises(ValueError):
            EulerSpiral().bspline(1.0, degree=degree)

    @pytest.mark.parametrize("degree", [True, False, 3.0, "3", None])
    def test_bspline_invalid_degree_type(self, degree):
        with pytest.raises(TypeError):
            EulerSpiral().bspline(1.0, degree=degree)

    def test_bspline_insufficient_fit_points(self):
        with pytest.raises(ValueError):
            EulerSpiral().bspline(1.0, segments=1, degree=5)


def test_cache_removed_and_curvature_mutation():
    spiral = EulerSpiral(1.0)
    assert not hasattr(spiral, "_cache")
    point = spiral.point(1.0)
    spiral.curvature = 2.0
    assert spiral.point(1.0) != point
    assert spiral.point(1.0) == EulerSpiral(2.0).point(1.0)
    spiral.curvature = math.nan
    with pytest.raises(ValueError):
        spiral.point(1.0)


def test_render_euler_spiral_validation():
    from ezdxf.render import EulerSpiral as RenderEulerSpiral

    with pytest.raises(ValueError):
        RenderEulerSpiral(0.0)
    with pytest.raises(TypeError):
        RenderEulerSpiral("1")


def test_forms_euler_spiral():
    from ezdxf.render.forms import euler_spiral

    points = list(euler_spiral(11, 5, 2, elevation=3))
    assert len(points) == len(expected_points)
    assert points[0] == Vec3(0, 0, 3)
    for expected, result in zip(expected_points, points):
        assert Vec3(expected[0], expected[1], 3).isclose(result)


class TestFormsEulerSpiralValidation:
    @pytest.mark.parametrize("count", [1, 0, -1])
    def test_invalid_count_value(self, count):
        from ezdxf.render.forms import euler_spiral

        generator = euler_spiral(count)
        with pytest.raises(ValueError, match="count"):
            next(generator)

    @pytest.mark.parametrize("count", [True, False, 2.5, "3", None])
    def test_invalid_count_type(self, count):
        from ezdxf.render.forms import euler_spiral

        generator = euler_spiral(count)
        with pytest.raises(TypeError, match="count"):
            next(generator)

    @pytest.mark.parametrize("length", [-1.0, math.nan, math.inf, -math.inf])
    def test_invalid_length_value(self, length):
        from ezdxf.render.forms import euler_spiral

        generator = euler_spiral(3, length=length)
        with pytest.raises(ValueError, match="length"):
            next(generator)

    @pytest.mark.parametrize("length", ["1", None, object()])
    def test_invalid_length_type(self, length):
        from ezdxf.render.forms import euler_spiral

        generator = euler_spiral(3, length=length)
        with pytest.raises(TypeError, match="length"):
            next(generator)

    @pytest.mark.parametrize("curvature", [0.0, -1.0, math.nan, math.inf])
    def test_invalid_curvature_value(self, curvature):
        from ezdxf.render.forms import euler_spiral

        generator = euler_spiral(3, curvature=curvature)
        with pytest.raises(ValueError, match="curvature"):
            next(generator)

    @pytest.mark.parametrize("curvature", ["1", None, object()])
    def test_invalid_curvature_type(self, curvature):
        from ezdxf.render.forms import euler_spiral

        generator = euler_spiral(3, curvature=curvature)
        with pytest.raises(TypeError, match="curvature"):
            next(generator)

    @pytest.mark.parametrize("elevation", [math.nan, math.inf, -math.inf])
    def test_invalid_elevation_value(self, elevation):
        from ezdxf.render.forms import euler_spiral

        generator = euler_spiral(3, elevation=elevation)
        with pytest.raises(ValueError, match="elevation"):
            next(generator)

    @pytest.mark.parametrize("elevation", ["3", None, object()])
    def test_invalid_elevation_type(self, elevation):
        from ezdxf.render.forms import euler_spiral

        generator = euler_spiral(3, elevation=elevation)
        with pytest.raises(TypeError, match="elevation"):
            next(generator)
