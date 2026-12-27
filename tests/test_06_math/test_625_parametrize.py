# Copyright (c) 2026, Manfred Moitzi
# License: MIT License
from __future__ import annotations
import math
import warnings

import numpy as np
import pytest

from ezdxf.math import Vec3
from ezdxf.math.parametrize import (
    arc_distances,
    arc_t_vector,
    cardinal_interpolation,
    centripetal_t_vector,
    chord_length,
    create_t_vector,
    distance_t_vector,
    estimate_end_tangent_magnitude,
    estimate_tangents,
    finite_difference_interpolation,
    linear_distances,
    tangents_3_point_interpolation,
    tangents_5_point_interpolation,
    uniform_t_vector,
    _normalize_distances,
)

POINTS = [(0, 0), (3, 1), (5, 3), (0, 8)]
INVALID_POINTS = [
    [(0, 0), (math.nan, 0), (1, 1)],
    [(0, 0), (math.inf, 0), (1, 1)],
    [(0, 0), (0, -math.inf), (1, 1)],
]


class TestValidation:
    @pytest.mark.parametrize(
        "factory",
        [
            lambda points: create_t_vector(points, "chord"),
            distance_t_vector,
            centripetal_t_vector,
            arc_t_vector,
            lambda points: list(linear_distances(points)),
            lambda points: list(arc_distances(points)),
            chord_length,
            estimate_tangents,
            estimate_end_tangent_magnitude,
        ],
    )
    @pytest.mark.parametrize("points", INVALID_POINTS)
    def test_rejects_non_finite_points(self, factory, points):
        with pytest.raises(ValueError):
            factory(points)

    def test_create_t_vector_validates_uniform_points(self):
        with pytest.raises(ValueError):
            create_t_vector([(0, 0), (math.nan, 0)], "uniform")

    @pytest.mark.parametrize(
        "points",
        [
            ["12", "34", "56"],
            [(0, 0, 0, 0), (1, 1, 1, 1), (2, 2, 2, 2)],
        ],
    )
    @pytest.mark.parametrize(
        "factory",
        [
            create_t_vector,
            distance_t_vector,
            centripetal_t_vector,
            arc_t_vector,
            chord_length,
            estimate_tangents,
        ],
    )
    def test_rejects_invalid_point_types(self, factory, points):
        with pytest.raises(TypeError):
            factory(points)

    def test_generator_point_input(self):
        result = create_t_vector((point for point in POINTS), "uniform")
        assert result == [0.0, 1.0 / 3.0, 2.0 / 3.0, 1.0]

    @pytest.mark.parametrize(
        "factory",
        [
            lambda points: create_t_vector(points, "chord"),
            distance_t_vector,
            centripetal_t_vector,
            arc_t_vector,
            chord_length,
            lambda points: list(arc_distances(points)),
            estimate_tangents,
        ],
    )
    def test_accepts_2d_ndarray(self, factory):
        array = np.array(POINTS, dtype=np.float64)
        expected = factory(POINTS)
        actual = factory(array)
        if isinstance(expected, float):
            assert actual == pytest.approx(expected)
        else:
            assert len(actual) == len(expected)

    def test_method_validation(self):
        with pytest.raises(TypeError):
            create_t_vector(POINTS, 42)
        with pytest.raises(ValueError):
            create_t_vector(POINTS, "unknown")
        with pytest.raises(TypeError):
            estimate_tangents(POINTS, method=42)
        with pytest.raises(ValueError):
            estimate_tangents(POINTS, method="unknown")
        with pytest.raises(TypeError):
            estimate_end_tangent_magnitude(POINTS, method=42)
        with pytest.raises(ValueError):
            estimate_end_tangent_magnitude(POINTS, method="unknown")

    @pytest.mark.parametrize("length", [0, 1])
    def test_uniform_t_vector_short_length(self, length):
        assert uniform_t_vector(length) == []

    @pytest.mark.parametrize("length", [-1, -10])
    def test_uniform_t_vector_rejects_negative_length(self, length):
        with pytest.raises(ValueError):
            uniform_t_vector(length)

    @pytest.mark.parametrize("length", [1.5, "3", None])
    def test_uniform_t_vector_rejects_non_integer(self, length):
        with pytest.raises(TypeError):
            uniform_t_vector(length)


class TestGenerators:
    def test_linear_distances_validates_before_first_yield(self):
        generator = linear_distances([(0, 0), (1, 0), (math.nan, 0)])
        with pytest.raises(ValueError):
            next(generator)

    def test_arc_distances_validates_before_first_yield(self):
        generator = arc_distances([(0, 0), (1, 0), (math.nan, 0)])
        with pytest.raises(ValueError):
            next(generator)

    def test_validates_generator_point_iterables_before_first_yield(self):
        def points():
            yield (0, 0)
            yield (1, 0)
            yield (math.nan, 0)

        with pytest.raises(ValueError):
            next(linear_distances(points()))
        with pytest.raises(ValueError):
            next(arc_distances(points()))

    def test_generator_return_types(self):
        linear = linear_distances(POINTS)
        arc = arc_distances(POINTS)
        assert hasattr(linear, "__next__")
        assert hasattr(arc, "__next__")
        assert len(list(linear)) == 3
        assert len(list(arc)) == 3

    def test_linear_distances_rejects_late_overflow_before_first_yield(self):
        generator = linear_distances([(0, 0), (-1e308, 0), (1e308, 0)])
        with pytest.raises(ValueError):
            next(generator)

    def test_arc_distances_rejects_late_overflow_before_first_yield(self):
        generator = arc_distances([(0, 0), (-1e308, 0), (0, 1.7e308), (1e308, 0)])
        with pytest.raises(ValueError):
            next(generator)


class TestParameterization:
    @pytest.mark.parametrize(
        "method", ["uniform", "distance", "chord", "centripetal", "sqrt_chord", "arc"]
    )
    def test_parameter_vector_contract(self, method):
        params = create_t_vector(POINTS, method)
        assert len(params) == len(POINTS)
        assert params[0] == 0.0
        assert params[-1] == 1.0
        assert all(0.0 <= t <= 1.0 for t in params)
        assert all(t1 <= t2 for t1, t2 in zip(params, params[1:]))

    @pytest.mark.parametrize("method", ["distance", "centripetal", "arc"])
    def test_identical_points_return_empty_vector(self, method):
        assert create_t_vector([(0, 0), (0, 0)], method) == []

    def test_normalize_distances_is_monotonic(self):
        params = _normalize_distances([1e16, 1.0, 1.0, 1.0])
        assert params[0] == 0.0
        assert params[-1] == 1.0
        assert all(0.0 <= t <= 1.0 for t in params)
        assert all(t1 <= t2 for t1, t2 in zip(params, params[1:]))

    def test_zero_length_segment_is_preserved(self):
        params = distance_t_vector([(0, 0), (0, 0), (1, 0)])
        assert params == [0.0, 0.0, 1.0]

    @pytest.mark.parametrize(
        "method", ["uniform", "distance", "chord", "centripetal", "sqrt_chord", "arc"]
    )
    def test_create_t_vector_single_point_returns_empty(self, method):
        assert create_t_vector([(0, 0)], method) == []

    def test_centripetal_mixed_extreme_scales(self):
        params = centripetal_t_vector([(0, 0), (1e-300, 0), (1e300, 0)])
        assert params[0] == 0.0
        assert params[-1] == 1.0
        assert params[1] > 0.0
        assert params[1] == pytest.approx(1e-300, rel=1e-9, abs=0.0)
        assert all(0.0 <= t <= 1.0 for t in params)

    @pytest.mark.parametrize("tiny", [1e-200, 1e-300])
    def test_arc_mixed_extreme_scales(self, tiny):
        points = [(0, 0), (tiny, 0), (1e300, 0)]
        with warnings.catch_warnings():
            warnings.simplefilter("error")
            params = arc_t_vector(points)
        assert len(params) == len(points)
        assert params[0] == 0.0
        assert params[-1] == 1.0
        assert all(0.0 <= t <= 1.0 for t in params)
        assert all(t0 <= t1 for t0, t1 in zip(params, params[1:]))

    def test_centripetal_overflowing_chords(self):
        with warnings.catch_warnings():
            warnings.simplefilter("error")
            params = centripetal_t_vector([(-1.5e308, 0), (0, 1.5e308), (1.5e308, 0)])
        assert params == [0.0, 0.5, 1.0]


class TestArcDistances:
    def test_two_points_return_chord_distance(self):
        assert list(arc_distances([(0, 0), (3, 4)])) == [pytest.approx(5.0)]
        assert arc_t_vector([(0, 0), (3, 4)]) == [0.0, 1.0]

    def test_right_triangle(self):
        distances = list(arc_distances([(1, 0), (0, 1), (-1, 0)]))
        assert distances == [pytest.approx(math.pi / 2.0)] * 2

    @pytest.mark.parametrize(
        "points",
        [
            [(0, 0), (1, 0), (2, 0)],
            [(0, 0), (1, 0), (2, 1e-12)],
            [(0, 0), (1, 0), (2, 1e-300)],
        ],
    )
    def test_collinear_and_near_collinear_use_chord(self, points):
        distances = list(arc_distances(points))
        assert all(math.isfinite(d) for d in distances)
        assert distances[0] == pytest.approx(1.0)
        assert distances[1] == pytest.approx(1.0)

    def test_near_collinear_extreme_radius_is_finite(self):
        distances = list(arc_distances([(0, 0), (1, 0), (2, 1e-13)]))
        assert all(math.isfinite(d) for d in distances)
        assert distances[1] == pytest.approx(1.0)

    @pytest.mark.parametrize("tiny", [1e-100, 1e-200, 1e-300])
    def test_mixed_extreme_scales_preserve_tiny_first_segment(self, tiny):
        points = [(0, 0), (tiny, 0), (1e300, 0)]
        with warnings.catch_warnings():
            warnings.simplefilter("error")
            distances = list(arc_distances(points))
        assert len(distances) == 2
        assert all(math.isfinite(d) for d in distances)
        assert distances[0] > 0.0
        assert distances[0] == pytest.approx(tiny, rel=1e-9, abs=0.0)
        assert distances[1] == pytest.approx(1e300, rel=1e-9)

    @pytest.mark.parametrize("tiny", [1e-100, 1e-200, 1e-300])
    def test_mixed_extreme_scales_preserve_tiny_last_segment(self, tiny):
        points = [(0, 0), (1e300, 0), (1e300, tiny)]
        with warnings.catch_warnings():
            warnings.simplefilter("error")
            distances = list(arc_distances(points))
        assert len(distances) == 2
        assert all(math.isfinite(d) for d in distances)
        assert distances[-1] > 0.0
        assert distances[-1] == pytest.approx(tiny, rel=1e-9, abs=0.0)
        assert distances[0] == pytest.approx(math.pi / 2.0 * 1e300, rel=1e-6)

    def test_extreme_offsets_and_scales(self):
        for offset in (1e12, 1e15):
            shift = Vec3(offset, -offset, 0)
            points = [Vec3(x, y) + shift for x, y in POINTS]
            distances = list(arc_distances(points))
            assert len(distances) == len(POINTS) - 1
            assert all(math.isfinite(d) for d in distances)

        for scale in (1e-300, 1e300):
            points = [(x * scale, y * scale) for x, y in POINTS]
            distances = list(arc_distances(points))
            assert len(distances) == len(POINTS) - 1
            assert all(math.isfinite(d) for d in distances)


class TestTangentAlgorithms:
    @pytest.mark.parametrize("method", ["3-points", "5-points", "bezier"])
    def test_rejects_short_input(self, method):
        with pytest.raises(ValueError, match="At least 3 points required"):
            estimate_tangents([(0, 0), (1, 0)], method=method)

    def test_finite_difference_accepts_two_points(self):
        points = [(0, 0), (2, 2)]
        unit = (math.sqrt(0.5), math.sqrt(0.5), 0.0)
        tangents = estimate_tangents(points, method="diff")
        assert len(tangents) == 2
        assert all(tangent.isclose(unit) for tangent in tangents)
        assert all(
            tangent.isclose(unit) for tangent in finite_difference_interpolation(points)
        )
        assert all(
            tangent.isclose((1, 1, 0))
            for tangent in finite_difference_interpolation(points, normalize=False)
        )

    def test_finite_difference_rejects_single_point(self):
        with pytest.raises(ValueError, match="At least 2 points required"):
            estimate_tangents([(0, 0)], method="diff")

    @pytest.mark.parametrize("method", ["3-points", "5-points", "bezier", "diff"])
    def test_rejects_duplicate_consecutive_points(self, method):
        with pytest.raises(ValueError, match="distinct"):
            estimate_tangents([(0, 0), (1, 1), (1, 1), (2, 0)], method=method)

    @pytest.mark.parametrize(
        "function",
        [
            tangents_3_point_interpolation,
            tangents_5_point_interpolation,
        ],
    )
    def test_rejects_short_input(self, function):
        with pytest.raises(ValueError):
            function([(0, 0), (1, 0)])

    @pytest.mark.parametrize(
        "function",
        [
            tangents_3_point_interpolation,
            tangents_5_point_interpolation,
            finite_difference_interpolation,
        ],
    )
    def test_rejects_single_and_non_finite_input(self, function):
        with pytest.raises(ValueError):
            function([(0, 0)])
        with pytest.raises(ValueError):
            function([(0, 0), (1, 0), (math.nan, 0)])

    def test_5_point_straight_line(self):
        tangents = estimate_tangents(
            [(0, 0), (1, 0), (2, 0), (3, 0)], method="5-points"
        )
        assert all(tangent.isclose((1, 0)) for tangent in tangents)

    def test_5_point_parabola(self):
        points = [(-2, 4), (-1, 1), (0, 0), (1, 1), (2, 4)]
        tangents = estimate_tangents(points, method="5-points")
        assert len(tangents) == len(points)
        assert all(tangent.is_finite for tangent in tangents)
        assert all(tangent.x > 0.0 for tangent in tangents)

    @pytest.mark.parametrize("method", ["3-points", "5-points", "diff"])
    def test_zero_tangent_normalization_behavior(self, method):
        points = [(0, 0), (1, 0), (0, 0)]
        tangents = estimate_tangents(points, method=method, normalize=False)
        assert any(tangent == Vec3() for tangent in tangents)
        assert all(tangent.is_finite for tangent in tangents)
        with pytest.raises(ValueError, match="zero tangent"):
            estimate_tangents(points, method=method, normalize=True)

    def test_5_point_collinear_reversal(self):
        points = Vec3.list([(0, 0), (1, 0), (2, 0), (1, 0), (0, 0)])
        tangents = estimate_tangents(points, method="5-points", normalize=False)
        assert any(tangent == Vec3() for tangent in tangents)
        with pytest.raises(ValueError, match="zero tangent"):
            estimate_tangents(points, method="5-points")

    @pytest.mark.parametrize("scale", [1e-300, 1e300])
    def test_5_point_straight_detection_is_scale_safe(self, scale):
        base = [(0, 0), (1, 0), (2, 1), (3, 1), (4, 2)]
        scaled = [(x * scale, y * scale) for x, y in base]
        expected = estimate_tangents(base, method="5-points")
        actual = estimate_tangents(scaled, method="5-points")
        assert len(actual) == len(expected)
        for tangent, reference in zip(actual, expected):
            assert tangent.isclose(reference, abs_tol=1e-9)

    @pytest.mark.parametrize("method", ["3-points", "5-points", "bezier", "diff"])
    @pytest.mark.parametrize("offset", [1e12, 1e15])
    def test_far_from_origin(self, method, offset):
        shift = Vec3(offset, -offset, 0)
        points = [Vec3(x, y) + shift for x, y in POINTS]
        expected = estimate_tangents(POINTS, method=method)
        actual = estimate_tangents(points, method=method)
        assert all(a.isclose(b, abs_tol=1e-9) for a, b in zip(actual, expected))

    @pytest.mark.parametrize("method", ["3-points", "5-points", "bezier", "diff"])
    @pytest.mark.parametrize("scale", [1e-320, 1e-300, 5e-324, 1e300])
    def test_extreme_scales_are_warning_clean(self, method, scale):
        points = [(x * scale, y * scale) for x, y in POINTS]
        with warnings.catch_warnings():
            warnings.simplefilter("error")
            tangents = estimate_tangents(points, method=method)
        assert len(tangents) == len(points)
        assert all(tangent.is_finite for tangent in tangents)

    @pytest.mark.parametrize("method", ["3-points", "5-points", "bezier", "diff"])
    @pytest.mark.parametrize("scale", [1e-320, 5e-324])
    def test_subnormal_scales_preserve_tangent_direction(self, method, scale):
        points = [(x * scale, y * scale) for x, y in POINTS]
        expected = estimate_tangents(POINTS, method=method)
        with warnings.catch_warnings():
            warnings.simplefilter("error")
            actual = estimate_tangents(points, method=method)
        assert len(actual) == len(expected)
        for tangent, reference in zip(actual, expected):
            assert tangent.isclose(reference, abs_tol=1e-9)
            assert tangent.magnitude == pytest.approx(1.0)

    def test_non_normalized_tangents_reject_overflowing_magnitude(self):
        points = [(-1e308, 0), (0, 0), (1e308, 0)]
        with pytest.raises(ValueError):
            estimate_tangents(points, method="3-points", normalize=False)


class TestLengthEstimation:
    def test_two_point_chord_and_arc(self):
        points = [(0, 0), (3, 4)]
        assert chord_length(points) == pytest.approx(5.0)
        assert estimate_end_tangent_magnitude(points, "chord") == (
            pytest.approx(5.0),
            pytest.approx(5.0),
        )
        assert estimate_end_tangent_magnitude(points, "arc") == (
            pytest.approx(5.0),
            pytest.approx(5.0),
        )

    def test_rejects_single_overflowing_distance(self):
        points = [(-1e308, 0), (1e308, 0)]
        with pytest.raises(ValueError):
            chord_length(points)
        with pytest.raises(ValueError):
            estimate_end_tangent_magnitude(points, "chord")
        with pytest.raises(ValueError):
            estimate_end_tangent_magnitude(points, "arc")

    def test_rejects_overflowing_total(self):
        points = [(0, 0), (1e308, 0), (0, 0)]
        with pytest.raises(ValueError):
            chord_length(points)
        with pytest.raises(ValueError):
            estimate_end_tangent_magnitude(points, "chord")
        with pytest.raises(ValueError):
            estimate_end_tangent_magnitude(points, "arc")

    def test_bezier_method_count_validation(self):
        total, end = estimate_end_tangent_magnitude(POINTS, "bezier-2")
        assert total == end
        assert total > 0.0
        assert estimate_end_tangent_magnitude([(0, 0), (1, 1)], "bezier-2") == (
            0.0,
            0.0,
        )

    @pytest.mark.parametrize(
        "method",
        ["bezier-0", "bezier--1", "bezier-x", "bezier-", "bezier-1000001"],
    )
    def test_bezier_rejects_invalid_counts_before_early_return(self, method):
        with pytest.raises(ValueError):
            estimate_end_tangent_magnitude([(0, 0), (1, 1)], method)


class TestCardinalInterpolation:
    def test_tangent_direction(self):
        tangents = cardinal_interpolation([(0, 0), (1, 0), (2, 0)], 0.5)
        assert all(tangent.isclose((0.5, 0)) for tangent in tangents)

    @pytest.mark.parametrize(
        ("tension", "magnitude"),
        [(0.0, 1.0), (0.5, 0.5), (1.0, 0.0), (2.0, 1.0), (-1.0, 2.0)],
    )
    def test_tension_magnitude_and_direction(self, tension, magnitude):
        tangents = cardinal_interpolation([(0, 0), (1, 0), (2, 0)], tension)
        assert len(tangents) == 3
        assert all(
            tangent.isclose((magnitude, 0), abs_tol=1e-12) for tangent in tangents
        )

    def test_rejects_zero_direction_vector(self):
        with pytest.raises(ValueError, match="zero tangent direction"):
            cardinal_interpolation([(0, 0), (1, 0), (0, 0)], 0.5)

    def test_tension_validation(self):
        points = [(0, 0), (1, 0), (2, 0)]
        with pytest.raises(ValueError):
            cardinal_interpolation(points, math.nan)
        with pytest.raises(ValueError):
            cardinal_interpolation(points, math.inf)
        with pytest.raises(TypeError):
            cardinal_interpolation(points, "0.5")

    def test_point_validation(self):
        with pytest.raises(ValueError):
            cardinal_interpolation([(0, 0), (1, 0)], 0.5)
        with pytest.raises(ValueError):
            cardinal_interpolation([(0, 0), (1, 0), (1, 0)], 0.5)
        with pytest.raises(ValueError):
            cardinal_interpolation([(0, 0), (1, 0), (math.nan, 0)], 0.5)
