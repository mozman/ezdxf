#  Copyright (c) 2025, Manfred Moitzi
#  License: MIT License
import pytest

import math
import warnings
from ezdxf.math import BSpline, Vec3
from ezdxf.math.bspline import (
    _point_line_distance,
    from_homogeneous_points,
    point_inversion,
    split_bspline,
    to_homogeneous_points,
)
import numpy as np

CONTROL_POINTS = [(0, 0), (1, -1), (2, 0), (3, 2), (4, 0), (5, -2)]
WEIGHTS = [1, 2, 3, 3, 2, 1]

# visually checked in BricsCAD
EXPECTED_POINTS = [
    (0.0, 0.0, 0.0),
    (0.75, -0.75, 0.0),
    (1.25, -0.75, 0.0),
    (1.9583333333333335, 0.04166666666666663, 0.0),
    (2.5, 1.0, 0.0),
    (3.041666666666666, 1.583333333333333, 0.0),
    (3.75, 0.5, 0.0),
    (4.25, -0.5, 0.0),
    (5.0, -2.0, 0.0),
]
EXPECTED_KNOTS = [
    0.0,
    0.0,
    0.0,
    0.0,
    0.0,
    0.3333333333333333,
    0.3333333333333333,
    0.6666666666666666,
    0.6666666666666666,
    1.0,
    1.0,
    1.0,
    1.0,
    1.0,
]

EXPECTED_POINTS_RATIONAL = [
    (0.0, 0.0, 0.0),
    (0.8571428571428571, -0.8571428571428571, 0.0),
    (1.3333333333333333, -0.6666666666666666, 0.0),
    (2.0, 0.08695652173913043, 0.0),
    (2.5, 1.0, 0.0),
    (2.999999999999999, 1.6521739130434785, 0.0),
    (3.6666666666666665, 0.6666666666666666, 0.0),
    (4.142857142857143, -0.2857142857142857, 0.0),
    (5.0, -2.0, 0.0),
]

EXPECTED_WEIGHTS = [1.0, 1.75, 2.25, 2.875, 3.0, 2.8749999999999996, 2.25, 1.75, 1.0]


class TestDegreeElevationNonRationalBSpline:
    @pytest.fixture
    def result(self):
        spline = BSpline(CONTROL_POINTS)
        return spline.degree_elevation(1)

    def test_degree_is_elevated(self, result: BSpline):
        assert result.degree == 4

    def test_clamped_start_and_end_points_are_preserved(self, result: BSpline):
        assert result.control_points[0].isclose(CONTROL_POINTS[0])
        assert result.control_points[-1].isclose(CONTROL_POINTS[-1])

    def test_expected_control_points(self, result: BSpline):
        assert (
            all(cp.isclose(e) for cp, e in zip(result.control_points, EXPECTED_POINTS))
            is True
        )

    def test_expected_knot_values(self, result: BSpline):
        assert (
            all(math.isclose(k, e) for k, e in zip(result.knots(), EXPECTED_KNOTS))
            is True
        )

    def test_elevation_0_times(self):
        spline = BSpline(CONTROL_POINTS)
        assert spline.degree_elevation(0) is spline
        assert spline.degree_elevation(-1) is spline


class TestDegreeElevationRationalBSpline:
    @pytest.fixture
    def result(self):
        spline = BSpline(CONTROL_POINTS, weights=WEIGHTS)
        return spline.degree_elevation(1)

    def test_degree_is_elevated(self, result: BSpline):
        assert result.degree == 4

    def test_clamped_start_and_end_points_are_preserved(self, result: BSpline):
        assert result.control_points[0].isclose(CONTROL_POINTS[0])
        assert result.control_points[-1].isclose(CONTROL_POINTS[-1])

    def test_expected_control_points(self, result: BSpline):
        assert (
            all(
                cp.isclose(e)
                for cp, e in zip(result.control_points, EXPECTED_POINTS_RATIONAL)
            )
            is True
        )

    def test_expected_knot_values(self, result: BSpline):
        assert (
            all(math.isclose(k, e) for k, e in zip(result.knots(), EXPECTED_KNOTS))
            is True
        )

    def test_expected_weights(self, result: BSpline):
        assert (
            all(math.isclose(w, e) for w, e in zip(result.weights(), EXPECTED_WEIGHTS))
            is True
        )


class TestHomogeneousPoints:
    def test_to_hg_points(self):
        bsp = BSpline(CONTROL_POINTS, weights=WEIGHTS)
        hp = to_homogeneous_points(bsp)
        assert len(hp) == len(CONTROL_POINTS)
        assert len(hp[0]) == 4
        assert tuple(hp[1]) == (2, -2, 0, 2)

    def test_to_hg_points_non_rational(self):
        bsp = BSpline(CONTROL_POINTS)
        hp = to_homogeneous_points(bsp)
        assert len(hp) == len(CONTROL_POINTS)
        assert len(hp[0]) == 4
        assert tuple(hp[1]) == (1, -1, 0, 1)

    def test_revert_hg_points(self):
        bsp = BSpline(CONTROL_POINTS, weights=WEIGHTS)
        hp = to_homogeneous_points(bsp)
        points, weights = from_homogeneous_points(hp)
        assert len(points) == len(CONTROL_POINTS)
        assert len(weights) == len(WEIGHTS)
        assert all(v.isclose(e) for v, e in zip(points, CONTROL_POINTS)) is True
        assert all(math.isclose(w, e) for w, e in zip(weights, WEIGHTS)) is True

    def test_revert_hg_points_rejects_invalid_values(self):
        with pytest.raises(ValueError):
            from_homogeneous_points([(1, 2, 3)])
        with pytest.raises(ValueError):
            from_homogeneous_points([(1, 2, 3, math.nan)])
        with pytest.raises(ValueError):
            from_homogeneous_points([(1, 2, math.inf, 1)])
        with pytest.raises(TypeError):
            from_homogeneous_points([(1, "2", 3, 1)])

    def test_revert_hg_points_rejects_zero_weight(self):
        with pytest.raises(ValueError, match="zero"):
            from_homogeneous_points([(1, 2, 3, 0)])

    def test_revert_hg_points_rejects_overflowed_control_point(self):
        with pytest.raises(ValueError, match="finite"):
            from_homogeneous_points([(1e308, 0, 0, 1e-308)])

    def test_to_hg_points_rejects_overflowed_result(self):
        spline = BSpline(
            [(1e308, 0, 0), (0, 0, 0), (1, 0, 0)],
            order=3,
            weights=[2, 1, 1],
        )
        with warnings.catch_warnings():
            warnings.simplefilter("error")
            with pytest.raises(ValueError, match="finite"):
                to_homogeneous_points(spline)


class TestPointInversion:
    @pytest.fixture
    def spline(self):
        return BSpline(CONTROL_POINTS)

    def test_start_point(self, spline):
        assert math.isclose(0, spline.point_inversion((0, 0)))

    def test_end_point(self, spline):
        result = spline.point_inversion(CONTROL_POINTS[-1])
        assert math.isclose(spline.max_t, result)

    def test_many_points(self, spline):
        t = np.linspace(0, spline.max_t, 13)
        points = spline.points(t)
        assert all(
            math.isclose(spline.point_inversion(p), u) for p, u in zip(points, t)
        )

    def test_point_inversion_validation(self, spline):
        with pytest.raises(ValueError):
            spline.point_inversion((math.nan, 0))
        with pytest.raises(ValueError):
            spline.point_inversion((0, math.inf))
        with pytest.raises(TypeError):
            spline.point_inversion("0,0")
        for epsilon in (math.nan, math.inf, -1e-8):
            with pytest.raises(ValueError):
                spline.point_inversion((0, 0), epsilon=epsilon)
        with pytest.raises(TypeError):
            spline.point_inversion((0, 0), max_iterations=2.0)
        with pytest.raises(ValueError):
            spline.point_inversion((0, 0), max_iterations=0)
        with pytest.raises(TypeError):
            spline.point_inversion((0, 0), init=2.0)
        with pytest.raises(ValueError):
            spline.point_inversion((0, 0), init=0)
        with pytest.raises(ValueError):
            spline.point_inversion((0, 0), max_iterations=1_000_001)
        with pytest.raises(ValueError):
            spline.point_inversion((0, 0), init=1_000_001)
        with pytest.raises(TypeError):
            point_inversion("not a spline", Vec3(0, 0))


class TestSplineMeasurement:
    # measurements done in BricsCAD v25
    total_length = 7.7842
    mid_length = total_length / 2
    mid_param = 0.6251460418169124

    @pytest.fixture
    def spline(self):
        return BSpline(CONTROL_POINTS)

    def test_measure_length(self, spline):
        mtool = spline.measure(100)
        # measurement diverges less than 1%
        assert mtool.length / self.total_length > 0.99

    def test_measure_length_by_0_segments(self, spline):
        with pytest.raises(ValueError):
            spline.measure(0)

    def test_get_param_for_mid_point(self, spline):
        mtool = spline.measure(100)
        t = mtool.param_at(self.mid_length)
        # measurement diverges less than 1%
        assert 0.99 < t / self.mid_param <= 1.0

    def test_params_out_of_range(self, spline):
        mtool = spline.measure(100)
        assert mtool.param_at(-1) == 0.0
        assert mtool.param_at(100) == spline.max_t

    def test_distance_from_start(self, spline):
        mtool = spline.measure(100)
        ratio = mtool.distance(self.mid_param) / self.mid_length
        # measurement diverges less than 1%
        assert 0.99 < ratio < 1.01

    def test_distance_out_of_range(self, spline):
        mtool = spline.measure(100)
        assert mtool.distance(-1) == 0.0
        assert mtool.distance(100) == mtool.length

    @pytest.mark.parametrize("t", [0.05, 0.42, 0.5, 0.62, 0.95])
    def test_param_at_is_inverse_of_distance(self, spline, t):
        mtool = spline.measure(10)
        assert math.isclose(mtool.param_at(mtool.distance(t)), t)

    def test_divide(self, spline):
        mtool = spline.measure(100)
        params = mtool.divide(7)
        assert len(params) == 6
        assert params[0] != 0.0
        assert params[-1] != spline.max_t

    def test_extents(self, spline):
        mtool = spline.measure()
        assert mtool.extmin.isclose((0, -2))
        assert mtool.extmax.isclose((5, 1.19263675))

    def test_measurement_validation(self, spline):
        with pytest.raises(TypeError):
            spline.measure(2.0)
        with pytest.raises(ValueError):
            spline.measure(-1)
        mtool = spline.measure(10)
        with pytest.raises(ValueError):
            mtool.distance(math.nan)
        with pytest.raises(ValueError):
            mtool.distance(math.inf)
        with pytest.raises(TypeError):
            mtool.distance("0.5")
        with pytest.raises(ValueError):
            mtool.param_at(math.nan)
        with pytest.raises(ValueError):
            mtool.param_at(math.inf)
        with pytest.raises(TypeError):
            mtool.divide(2.0)
        with pytest.raises(ValueError):
            mtool.divide(0)


def test_split_spline():
    spline = BSpline(CONTROL_POINTS)
    mid_t = spline.measure().divide(2)[0]
    sp1, sp2 = spline.split(mid_t)
    l1 = sp1.measure().length
    l2 = sp2.measure().length
    assert abs(l1 - l2) < 0.01


@pytest.mark.parametrize("weights", [None, [1, 2, 1, 3, 1, 2, 1]])
@pytest.mark.parametrize("multiplicity", [1, 2, 3, 4])
def test_split_spline_at_existing_knot(multiplicity, weights):
    points = Vec3.list([(0, 0), (1, 2), (3, 3), (5, 1), (7, 2), (8, 0), (9, 1)])
    spline = BSpline(points, order=4, weights=weights)
    t = 0.5
    assert spline.knots().count(t) == 1
    spline = spline.knot_refinement([t] * (multiplicity - 1))

    sp1, sp2 = spline.split(t)

    for u in (0.0, 0.25, 0.5, 0.75, 1.0):
        assert sp1.point(u * sp1.max_t).isclose(spline.point(u * t))
        assert sp2.point(u * sp2.max_t).isclose(spline.point(t + u * (1.0 - t)))


def test_split_spline_at_a_nearly_existing_knot():
    points = Vec3.list([(0, 0), (1, 2), (3, 3), (5, 1), (7, 2), (8, 0), (9, 1)])
    knots = [0, 0, 0, 0, 0.3, 0.6, 0.8, 1, 1, 1, 1]
    spline = BSpline(points, order=4, knots=knots)
    t = 0.1 * 6
    assert t != 0.6

    sp1, sp2 = spline.split(t)

    # same count of control points as for a split at the existing knot
    expected1, expected2 = spline.split(0.6)
    assert (sp1.count, sp2.count) == (expected1.count, expected2.count)
    assert sp1.point(sp1.max_t).isclose(spline.point(0.6))
    assert sp2.point(0).isclose(spline.point(0.6))


def test_degree_elevation_validation():
    spline = BSpline(CONTROL_POINTS)
    with pytest.raises(TypeError):
        spline.degree_elevation(1.0)
    with pytest.raises(TypeError):
        spline.degree_elevation("1")


def test_degree_elevation_rejects_unclamped_spline():
    spline = BSpline([(0, 9), (6, 1), (6, 8), (9, 7), (3, 3)], order=4, knots=range(9))
    with pytest.raises(ValueError, match="clamped"):
        spline.degree_elevation(1)


def test_degree_elevation_rejects_elevated_order_above_limit():
    spline = BSpline(CONTROL_POINTS)
    with pytest.raises(ValueError, match="order"):
        spline.degree_elevation(9)
    with pytest.raises(ValueError, match="order"):
        spline.degree_elevation(10**6)


def test_degree_elevation_handles_multiple_levels():
    spline = BSpline(CONTROL_POINTS)
    elevated = spline.degree_elevation(2)
    assert elevated.order == spline.order + 2
    for t in (0.0, 0.25, 0.5, 0.75, 1.0):
        assert elevated.point(t).isclose(spline.point(t), abs_tol=1e-8)


@pytest.mark.parametrize("scale", [1e-300, 1e-150, 1e150, 1e300])
def test_degree_elevation_handles_extreme_scales(scale):
    points = [
        Vec3(0, 0),
        Vec3(scale, 2 * scale),
        Vec3(2 * scale, 0),
        Vec3(3 * scale, scale),
    ]
    spline = BSpline(points, order=3)
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        elevated = spline.degree_elevation(1)
    assert all(point.is_finite for point in elevated.control_points)
    assert elevated.control_points[0] == points[0]
    assert elevated.control_points[-1] == points[-1]
    for t in (0.0, 0.25, 0.5, 0.75, 1.0):
        assert elevated.point(t).isclose(spline.point(t), abs_tol=scale * 1e-9)


@pytest.mark.parametrize("offset", [1e12, 1e15])
def test_degree_elevation_handles_far_from_origin(offset):
    shift = Vec3(offset, -offset, 0)
    points = [Vec3(x, y) + shift for x, y in CONTROL_POINTS]
    spline = BSpline(points)
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        elevated = spline.degree_elevation(1)
    assert elevated.control_points[0] == points[0]
    assert elevated.control_points[-1] == points[-1]
    tolerance = 64.0 * math.ulp(offset)
    for t in (0.0, 0.25, 0.5, 0.75, 1.0):
        assert elevated.point(t).isclose(
            spline.point(t), rel_tol=0.0, abs_tol=tolerance
        )


def test_degree_elevation_rejects_zero_weights():
    spline = BSpline(CONTROL_POINTS, weights=[0.0] * len(CONTROL_POINTS))
    with pytest.raises(ValueError, match="zero"):
        spline.degree_elevation(1)


def test_flattening_handles_degenerate_chord():
    spline = BSpline([(0, 0), (2, 3), (-2, 3), (0, 0)])
    points = list(spline.flattening(0.01, segments=1))
    assert len(points) > 2
    assert all(point.is_finite for point in points)
    assert points[0].isclose((0, 0))
    assert points[-1].isclose((0, 0))


def test_flattening_keeps_minimum_segments_for_tiny_knot_spans():
    knots = [0.0, 0.0, 0.0, 0.0, 1e-10, 2e-10, 3e-10, 3e-10, 3e-10, 3e-10]
    spline = BSpline(
        [(0, 0), (1, 0), (1, 1), (0, 1), (0, 0), (1, 1)],
        order=4,
        knots=knots,
    )
    points = list(spline.flattening(1e9, segments=4))
    assert len(points) == 13


def test_flattening_uses_active_domain_for_unclamped_spline():
    spline = BSpline([(0, 9), (6, 1), (6, 8), (9, 7), (3, 3)], order=4, knots=range(9))
    points = list(spline.flattening(0.1))
    assert points[0].isclose(spline.point(3.0))
    assert points[-1].isclose(spline.point(5.0))
    assert points[0].isclose((5.0, 3.5))


@pytest.mark.parametrize("scale", [1e-300, 1e-150, 1e150, 1e300])
def test_flattening_handles_extreme_scales(scale):
    points = [
        Vec3(0, 0),
        Vec3(3 * scale, scale),
        Vec3(5 * scale, 3 * scale),
        Vec3(0, 8 * scale),
    ]
    spline = BSpline.from_fit_points(points)
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        result = list(spline.flattening(scale * 0.01))
    assert len(result) > 2
    assert all(point.is_finite for point in result)
    assert result[0].isclose(points[0])
    assert result[-1].isclose(points[-1])


def test_flattening_rejects_non_finite_distance_calculation():
    point = Vec3(1.5e308, -1.5e308)
    start = Vec3(-1.5e308, -1.5e308)
    end = Vec3(1.5e308, 1.5e308)
    with pytest.raises(ValueError, match="not finite"):
        _point_line_distance(point, start, end)


def test_point_inversion_uses_active_domain_for_unclamped_spline():
    spline = BSpline([(0, 9), (6, 1), (6, 8), (9, 7), (3, 3)], order=4, knots=range(9))
    for t in (3.0, 3.5, 4.0, 4.5, 5.0):
        result = spline.point_inversion(spline.point(t))
        assert 3.0 <= result <= 5.0
        assert spline.point(result).isclose(spline.point(t), abs_tol=1e-6)


def test_point_inversion_handles_zero_derivative():
    spline = BSpline([(1, 1), (1, 1), (1, 1), (1, 1)])
    result = spline.point_inversion((2, 2))
    assert math.isfinite(result)
    assert 0.0 <= result <= spline.max_t


@pytest.mark.parametrize("scale", [1e-300, 1e-150, 1e150, 1e300])
def test_point_inversion_handles_extreme_scales(scale):
    points = Vec3.list([(0, 0), (scale, 2 * scale), (2 * scale, 0), (3 * scale, scale)])
    spline = BSpline.from_fit_points(points)
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        for t in (0.25, 0.5, 0.75):
            result = spline.point_inversion(spline.point(t), epsilon=scale * 1e-8)
            assert math.isfinite(result)
            assert 0.0 <= result <= spline.max_t
            assert result == pytest.approx(t, abs=1e-4)


@pytest.mark.parametrize("offset", [1e12, 1e15])
def test_point_inversion_handles_far_from_origin(offset):
    shift = Vec3(offset, -offset, 0)
    base_points = [Vec3(0, 0), Vec3(3, 1), Vec3(5, 3), Vec3(0, 8)]
    points = [point + shift for point in base_points]
    spline = BSpline.from_fit_points(points)
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        for t in (0.25, 0.5, 0.75):
            result = spline.point_inversion(spline.point(t))
            assert math.isfinite(result)
            assert 0.0 <= result <= spline.max_t
            assert result == pytest.approx(t, abs=1e-2)


def test_point_inversion_ignores_distant_target_for_local_scale():
    spline = BSpline([(0, 0), (1, 0)], order=2)
    target = spline.point(0.5) + Vec3(0, 1e300)
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        result = spline.point_inversion(target)
    assert math.isfinite(result)
    assert result == pytest.approx(0.5, abs=1e-6)


def test_measurement_uses_active_domain_for_unclamped_spline():
    spline = BSpline([(0, 9), (6, 1), (6, 8), (9, 7), (3, 3)], order=4, knots=range(9))
    mtool = spline.measure(20)
    assert mtool.distance(3.0) == 0.0
    assert math.isclose(mtool.distance(5.0), mtool.length)
    assert math.isclose(mtool.param_at(mtool.length), 5.0)
    assert math.isclose(mtool.param_at(0.0), 3.0)
    dividing = mtool.divide(3)
    assert len(dividing) == 2
    assert all(3.0 < t < 5.0 for t in dividing)


def test_measurement_handles_zero_length_curve():
    spline = BSpline([(0, 0), (0, 0), (0, 0), (0, 0)])
    mtool = spline.measure(10)
    assert mtool.length == 0.0
    assert mtool.distance(0.5) == 0.0
    assert mtool.param_at(0.0) == 0.0
    assert mtool.param_at(1.0) == spline.max_t
    assert mtool.divide(3) == []


def test_measurement_handles_zero_length_curve_away_from_origin():
    spline = BSpline([(1, 1), (1, 1), (1, 1), (1, 1)])
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        mtool = spline.measure(10)
        assert mtool.length == 0.0
        assert mtool.distance(0.5) == 0.0
        assert mtool.param_at(0.0) == 0.0
        assert mtool.param_at(1.0) == spline.max_t
        assert mtool.divide(3) == []
    assert mtool.extmin.isclose((1, 1))
    assert mtool.extmax.isclose((1, 1))


def test_measurement_handles_collapsed_parameter_intervals():
    knots = [0.0, 1e12, 1e12 + 5e-5, 1e12 + 1e-4, 1e18]
    spline = BSpline([(0, 0), (1, 0), (2, 0)], order=2, knots=knots)
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        mtool = spline.measure(1000)
        assert math.isfinite(mtool.length)
        assert math.isfinite(mtool.distance(mtool.param_at(mtool.length / 2.0)))
        assert all(math.isfinite(t) for t in mtool.divide(3))


def test_measurement_handles_repeated_offsets():
    spline = BSpline([(0, 0), (1, 0), (1, 0), (2, 0)], order=2)
    mtool = spline.measure(3)
    assert mtool.param_at(1.0) == pytest.approx(1.0 / 3.0)
    for distance in (0.5, 1.0, 1.5):
        assert math.isclose(mtool.distance(mtool.param_at(distance)), distance)


def test_approximation_params_uses_active_domain_for_unclamped_spline():
    spline = BSpline([(0, 9), (6, 1), (6, 8), (9, 7), (3, 3)], order=4, knots=range(9))
    params = spline.approximation_params(level=1)
    assert params[0] == pytest.approx(3.0)
    assert params[-1] == pytest.approx(5.0)
    assert all(3.0 <= t <= 5.0 for t in params)
    for earlier, later in zip(params, params[1:]):
        assert earlier <= later


@pytest.mark.parametrize("scale", [1.0, 1e9])
@pytest.mark.parametrize("t", [5e-10, 0.5 - 5e-10, 0.5 + 5e-10, 1.0 - 5e-10])
def test_split_spline_close_to_a_knot(t, scale):
    # the tolerance to snap to an existing knot is absolute
    points = Vec3.list([(0, 0), (1, 2), (3, 3), (5, 1), (7, 2), (8, 0), (9, 1)])
    knots = [k * scale for k in (0, 0, 0, 0, 0.25, 0.5, 0.75, 1, 1, 1, 1)]
    spline = BSpline(points, order=4, knots=knots)
    t *= scale

    sp1, sp2 = spline.split(t)

    assert sp1.max_t == t
    # BSpline.point() snaps to the end point close to max_t
    assert sp1.point(sp1.max_t).isclose(spline.point(t), abs_tol=1e-8)
    assert sp2.point(0).isclose(spline.point(t), abs_tol=1e-8)


def test_split_spline_at_a_float32_parameter():
    points = Vec3.list([(0, 0), (1, 2), (3, 3), (5, 1), (7, 2), (8, 0), (9, 1)])
    knots = [0, 0, 0, 0, 500, 1000.00001, 1500, 2000, 2000, 2000, 2000]
    spline = BSpline(points, order=4, knots=knots)

    sp1, sp2 = spline.split(np.float32(1000))

    # 1000 is not an existing knot
    expected1, expected2 = spline.split(1000.0)
    assert sp1.knots() == expected1.knots()
    assert sp2.knots() == expected2.knots()
    assert (sp1.count, sp2.count) == (expected1.count, expected2.count)


@pytest.mark.parametrize("t", [3.5, 4.0, 4.5])
def test_split_unclamped_spline(t):
    points = Vec3.list([(0, 9), (6, 1), (6, 8), (9, 7), (3, 3)])
    spline = BSpline(points, order=4, knots=range(9))

    sp1, sp2 = spline.split(t)

    # the domain of the source spline is 3 to 5
    start = sp1.knots()[3]
    for u in (0.0, 0.25, 0.5, 0.75, 1.0):
        v1 = sp1.point(start + u * (sp1.max_t - start))
        assert v1.isclose(spline.point(3.0 + u * (t - 3.0)))
    end = sp2.knots()[sp2.count]
    for u in (0.0, 0.25, 0.5, 0.75, 1.0):
        assert sp2.point(u * end).isclose(spline.point(t + u * (5.0 - t)))


@pytest.mark.parametrize("t", [-1.0, 0.0, 1.0, 3.0, 5.0, 6.0, 8.0, 9.0])
def test_split_unclamped_spline_outside_of_its_domain(t):
    points = Vec3.list([(0, 9), (6, 1), (6, 8), (9, 7), (3, 3)])
    spline = BSpline(points, order=4, knots=range(9))

    with pytest.raises(ValueError, match="inside the spline domain"):
        spline.split(t)


@pytest.mark.parametrize("t", [math.nan, math.inf])
def test_split_spline_rejects_non_finite_parameters(t):
    spline = BSpline(CONTROL_POINTS)
    with pytest.raises(ValueError):
        spline.split(t)
    with pytest.raises(ValueError):
        split_bspline(spline, t)


def test_split_spline_rejects_invalid_arguments():
    spline = BSpline(CONTROL_POINTS)
    with pytest.raises(TypeError):
        spline.split("0.5")
    with pytest.raises(TypeError):
        split_bspline("not a spline", 0.5)


def test_split_spline_tiny_domain():
    knots = [0.0, 0.0, 0.0, 0.0, 1e-15, 1e-15, 1e-15, 1e-15]
    spline = BSpline([(0, 0), (1, 2), (2, 0), (3, 2)], order=4, knots=knots)
    t = 5e-16
    sp1, sp2 = spline.split(t)
    assert sp1.max_t == t
    assert sp1.knots()[-4:] == (t, t, t, t)
    assert len(sp1.knots()) == sp1.count + sp1.order
    assert len(sp2.knots()) == sp2.count + sp2.order
    assert all(point.is_finite for point in sp1.control_points)
    assert all(point.is_finite for point in sp2.control_points)
    assert sp1.control_points[-1].isclose(sp2.control_points[0])
    assert sp1.control_points[0].isclose((0, 0))
    assert sp2.control_points[-1].isclose((3, 2))


if __name__ == "__main__":
    pytest.main([__file__])
