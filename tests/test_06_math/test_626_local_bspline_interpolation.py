# Copyright (c) 2020-2026, Manfred Moitzi
# License: MIT License
import math
import warnings

import numpy as np
import pytest

from ezdxf.math import (
    Vec3,
    estimate_tangents,
    local_cubic_bspline_interpolation,
)
from ezdxf.math.bspline import local_cubic_bspline_interpolation_from_tangents


POINTS1 = [(1, 1), (2, 4), (4, 1), (7, 6)]
POINTS2 = [(1, 1), (2, 4), (4, 1), (7, 6), (5, 8), (3, 3), (1, 7)]


def test_estimate_tangents_3p():
    tangents = estimate_tangents(Vec3.list(POINTS1), method="3-points")
    assert len(tangents) == 4


def test_estimate_tangents_5p():
    tangents = estimate_tangents(Vec3.list(POINTS1), method="5-points")
    assert len(tangents) == 4


@pytest.mark.parametrize("middle", [1, 3])
@pytest.mark.parametrize("step", [Vec3(1, 0), Vec3(3, 4, 5)])
def test_local_cubic_bspline_on_a_straight_line(middle, step):
    spline = local_cubic_bspline_interpolation([Vec3(), step * middle, step * 4])
    for index, point in enumerate(spline.approximate(4)):
        assert point.isclose(step * index)


@pytest.mark.parametrize("angle", [0, 0.5])
def test_estimate_tangents_at_a_corner_between_straight_runs(angle):
    points = Vec3.list([(0, 0), (1, 0), (2, 0), (2, 1), (2, 2)])
    tangents = estimate_tangents([point.rotate(angle) for point in points])
    assert tangents[2].isclose(Vec3(1, 1).normalize().rotate(angle))


@pytest.mark.parametrize("end", [(6, 5e-10), (4, 3e-5)])
def test_small_bend_preserves_tangent_direction(end):
    points = Vec3.list([(0, 0), (1, 0), end])
    angle = math.pi / 4
    tangent = estimate_tangents(points)[0]
    assert tangent.isclose(Vec3(1, 0))
    rotated = estimate_tangents([point.rotate(angle) for point in points])[0]
    assert rotated.isclose(tangent.rotate(angle))


def test_local_cubic_bspline_interpolation_from_tangents():
    points = Vec3.list(POINTS1)
    tangents = estimate_tangents(points)
    control_points, knots = local_cubic_bspline_interpolation_from_tangents(
        points, tangents
    )
    assert len(control_points) == 8
    assert len(knots) == 8 + 4  # count + order


def test_local_cubic_bspline_interpolation():
    bspline = local_cubic_bspline_interpolation(POINTS1, method="5-points")
    assert bspline.degree == 3
    assert len(bspline.control_points) == 8
    assert len(bspline.knots()) == 8 + 4  # count + order


def test_local_cubic_bspline_interpolation_validation():
    with pytest.raises(ValueError):
        local_cubic_bspline_interpolation([(0, 0), (1, 1)])
    with pytest.raises(ValueError):
        local_cubic_bspline_interpolation([(1, 1), (1, 1), (1, 1)])
    with pytest.raises(ValueError):
        local_cubic_bspline_interpolation([(0, 0), (1, math.nan), (2, 0), (3, 1)])
    with pytest.raises(ValueError):
        local_cubic_bspline_interpolation(POINTS1, method="unknown")
    with pytest.raises(TypeError):
        local_cubic_bspline_interpolation(POINTS1, method=42)
    with pytest.raises(ValueError):
        local_cubic_bspline_interpolation(POINTS1, tangents=[])
    with pytest.raises(ValueError):
        local_cubic_bspline_interpolation(
            POINTS1, tangents=[(1, 0), (1, 0), (math.nan, 0), (1, 0)]
        )


def test_local_cubic_bspline_interpolation_accepts_ndarray_tangents():
    tangents = np.array([(1.0, 0.0)] * len(POINTS1))
    bspline = local_cubic_bspline_interpolation(POINTS1, tangents=tangents)
    assert bspline.degree == 3
    assert len(bspline.control_points) == 8


def test_local_cubic_bspline_interpolation_from_tangents_validation():
    points = Vec3.list(POINTS1)
    tangents = estimate_tangents(points)
    with pytest.raises(ValueError):
        local_cubic_bspline_interpolation_from_tangents(points, tangents[:-1])
    with pytest.raises(ValueError):
        local_cubic_bspline_interpolation_from_tangents(points[:2], tangents[:2])
    with pytest.raises(ValueError):
        local_cubic_bspline_interpolation_from_tangents(
            [Vec3(1, 1)] * len(points), tangents
        )
    bad_points = list(points)
    bad_points[1] = Vec3(1, math.nan)
    with pytest.raises(ValueError):
        local_cubic_bspline_interpolation_from_tangents(bad_points, tangents)
    bad_tangents = list(tangents)
    bad_tangents[1] = Vec3(1, math.inf)
    with pytest.raises(ValueError):
        local_cubic_bspline_interpolation_from_tangents(points, bad_tangents)


def test_local_cubic_bspline_normalizes_tangents():
    points = Vec3.list(POINTS1)
    tangents = estimate_tangents(points)
    control_points, knots = local_cubic_bspline_interpolation_from_tangents(
        points, [tangent * 5.0 for tangent in tangents]
    )
    expected_points, expected_knots = local_cubic_bspline_interpolation_from_tangents(
        points, tangents
    )
    assert knots == pytest.approx(expected_knots)
    assert all(
        actual.isclose(expected)
        for actual, expected in zip(control_points, expected_points)
    )


def test_local_cubic_bspline_preserves_endpoints():
    points = Vec3.list(POINTS1)
    tangents = estimate_tangents(points)
    control_points, _ = local_cubic_bspline_interpolation_from_tangents(
        points, tangents
    )
    assert control_points[0] == points[0]
    assert control_points[-1] == points[-1]


def test_local_cubic_bspline_rejects_null_tangents():
    points = Vec3.list(POINTS1)
    tangents = estimate_tangents(points)
    tangents[1] = Vec3(0, 0)
    with pytest.raises(ValueError, match="null"):
        local_cubic_bspline_interpolation_from_tangents(points, tangents)
    with pytest.raises(ValueError, match="null"):
        local_cubic_bspline_interpolation(
            POINTS1, tangents=[(1, 0), (0, 0), (1, 0), (1, 0)]
        )


def test_local_cubic_bspline_rejects_duplicate_consecutive_points():
    points = Vec3.list([(0, 0), (1, 1), (1, 1), (2, 0)])
    tangents = [Vec3(1, 0)] * len(points)
    with pytest.raises(ValueError, match="distinct"):
        local_cubic_bspline_interpolation_from_tangents(points, tangents)
    with pytest.raises(ValueError, match="distinct"):
        local_cubic_bspline_interpolation(points, tangents=tangents)


@pytest.mark.parametrize("method", ["3-points", "5-points", "bezier", "diff"])
def test_local_cubic_bspline_rejects_duplicate_consecutive_points_without_tangents(
    method,
):
    points = [(0, 0), (1, 1), (1, 1), (2, 0)]
    with pytest.raises(ValueError, match="distinct"):
        local_cubic_bspline_interpolation(points, method=method)


@pytest.mark.parametrize("scale", [1e-300, 1e-150, 1e150, 1e300])
def test_local_cubic_bspline_handles_extreme_scales(scale):
    points = [(x * scale, y * scale) for x, y in [(1, 1), (2, 4), (4, 1), (7, 6)]]
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        spline = local_cubic_bspline_interpolation(points)
    assert all(point.is_finite for point in spline.control_points)
    assert spline.control_points[0].isclose((points[0][0], points[0][1]))
    assert spline.control_points[-1].isclose((points[-1][0], points[-1][1]))


@pytest.mark.parametrize("offset", [1e12, 1e15])
def test_local_cubic_bspline_handles_far_from_origin(offset):
    shift = Vec3(offset, -offset, 0)
    points = [Vec3(x, y) + shift for x, y in POINTS1]
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        spline = local_cubic_bspline_interpolation(points)
    assert all(point.is_finite for point in spline.control_points)
    assert spline.control_points[0] == points[0]
    assert spline.control_points[-1] == points[-1]
