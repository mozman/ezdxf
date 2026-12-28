#  Copyright (c) 2022, Manfred Moitzi
#  License: MIT License

import math
import warnings

import numpy as np
import pytest
from ezdxf.math import (
    ApproxParamT,
    Bezier3P,
    Bezier4P,
    BSpline,
    open_uniform_knot_vector,
    Vec2,
)


class TestGenericFeatures:
    @pytest.fixture
    def curve(self):
        return Bezier3P(Vec2.list([(0, 0), (1, 2), (2, 4)]))

    def test_access_to_construction_polyline(self, curve):
        approx = ApproxParamT(curve, segments=100)
        assert approx.polyline.length == pytest.approx(4.472135954999586)

    def test_get_max_t(self, curve):
        approx = ApproxParamT(curve, segments=100)
        assert approx.max_t == 1.0


class TestQuadraticBezier:
    @pytest.fixture
    def approx(self):
        return ApproxParamT(Bezier3P(Vec2.list([(0, 0), (1, 2), (2, 4)])))

    def test_start_param(self, approx):
        assert approx.param_t(0) == pytest.approx(0.0)

    def test_end_param(self, approx):
        assert approx.param_t(approx.polyline.length) == pytest.approx(1.0)

    def test_certain_distance(self, approx):
        t = 0.4472135954999581
        assert approx.param_t(2.0) == pytest.approx(t)
        assert approx.distance(t) == pytest.approx(2.0)


class TestCubicBezier:
    @pytest.fixture
    def approx(self):
        return ApproxParamT(Bezier4P(Vec2.list([(0, 0), (1, 2), (2, 4), (3, 1)])))

    def test_start_param(self, approx):
        assert approx.param_t(0) == pytest.approx(0.0)

    def test_end_param(self, approx):
        assert approx.param_t(approx.polyline.length) == pytest.approx(1.0)

    def test_certain_distance(self, approx):
        t = 0.31949832059570293
        assert approx.param_t(2.0) == pytest.approx(t)
        assert approx.distance(t) == pytest.approx(2.0)


class TestCubicSpline:
    @pytest.fixture
    def spline(self):
        points = [(0, 0), (1, 2), (2, 4), (3, 1), (4, 2)]
        # by default knot values are normalized in the range [0, 1],
        # this creates a not normalized knot vector in the range [0, 2]:
        knots = open_uniform_knot_vector(count=len(points), order=4)
        return BSpline(
            [(0, 0), (1, 2), (2, 4), (3, 1), (4, 2)],
            knots=knots,
        )

    @pytest.fixture
    def approx(self, spline):
        return ApproxParamT(spline, max_t=spline.max_t)

    def test_max_t_is_not_1(self, spline):
        """This class should test a different parameter range!"""
        assert spline.max_t == pytest.approx(2.0)

    def test_start_param(self, approx):
        assert approx.param_t(0) == pytest.approx(0.0)
        assert approx.distance(0.0) == pytest.approx(0.0)

    def test_end_param(self, approx):
        length = approx.polyline.length
        assert approx.param_t(length) == pytest.approx(2.0)
        assert approx.distance(2.0) == pytest.approx(length)

    def test_certain_distance(self, approx):
        t = 0.6692720686599521
        assert approx.param_t(3.0) == pytest.approx(t)
        assert approx.distance(t) == pytest.approx(3.0)


class ConstantCurve:
    def point(self, t):
        return (5, 5)


class TestValidation:
    @pytest.fixture
    def curve(self):
        return Bezier3P(Vec2.list([(0, 0), (1, 2), (2, 4)]))

    @pytest.mark.parametrize(
        "curve",
        [None, object(), type("NoPoint", (), {"point": 1})()],
    )
    def test_rejects_curve_without_callable_point_method(self, curve):
        with pytest.raises(TypeError, match="point"):
            ApproxParamT(curve)

    @pytest.mark.parametrize("max_t", [0.0, -1.0, math.nan, math.inf, -math.inf])
    def test_rejects_invalid_max_t(self, curve, max_t):
        with pytest.raises(ValueError, match="max_t"):
            ApproxParamT(curve, max_t=max_t)

    def test_infinite_max_t_raises_without_warning(self, curve):
        with warnings.catch_warnings():
            warnings.simplefilter("error")
            with pytest.raises(ValueError, match="max_t"):
                ApproxParamT(curve, max_t=math.inf)

    @pytest.mark.parametrize("segments", [0, -1])
    def test_rejects_invalid_segments_value(self, curve, segments):
        with pytest.raises(ValueError, match="segments"):
            ApproxParamT(curve, segments=segments)

    @pytest.mark.parametrize("segments", [1.5, "3", None])
    def test_rejects_invalid_segments_type(self, curve, segments):
        with pytest.raises(TypeError, match="segments"):
            ApproxParamT(curve, segments=segments)

    def test_accepts_numpy_integer_segments(self, curve):
        approx = ApproxParamT(curve, segments=np.int64(3))
        assert len(approx.polyline) == 4

    @pytest.mark.parametrize("value", [math.nan, math.inf, -math.inf])
    def test_rejects_non_finite_query_arguments(self, curve, value):
        approx = ApproxParamT(curve)
        with pytest.raises(ValueError):
            approx.param_t(value)
        with pytest.raises(ValueError):
            approx.distance(value)

    @pytest.mark.parametrize("value", ["1.0", None])
    def test_rejects_invalid_query_argument_type(self, curve, value):
        approx = ApproxParamT(curve)
        with pytest.raises(TypeError):
            approx.param_t(value)
        with pytest.raises(TypeError):
            approx.distance(value)


class TestEdgeCases:
    @pytest.fixture
    def curve(self):
        return Bezier3P(Vec2.list([(0, 0), (1, 2), (2, 4)]))

    def test_distance_near_max_t_does_not_raise(self, curve):
        approx = ApproxParamT(curve, segments=3)
        assert approx.distance(math.nextafter(1.0, 0.0)) == pytest.approx(
            approx.polyline.length
        )

    @pytest.mark.parametrize("segments", [1, 2, 3, 100])
    def test_distance_near_max_t_returns_curve_length(self, curve, segments):
        approx = ApproxParamT(curve, segments=segments)
        assert approx.distance(math.nextafter(1.0, 0.0)) == pytest.approx(
            approx.polyline.length
        )

    def test_zero_length_curve_param_t_zero(self):
        approx = ApproxParamT(ConstantCurve(), segments=3)
        assert approx.polyline.length == 0.0
        assert approx.param_t(0.0) == 0.0
        assert approx.param_t(-1.0) == 0.0
        assert approx.distance(0.0) == 0.0


if __name__ == "__main__":
    pytest.main([__file__])
