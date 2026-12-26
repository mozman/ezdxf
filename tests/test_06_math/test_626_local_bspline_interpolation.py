# Copyright (c) 2020-2026, Manfred Moitzi
# License: MIT License
import math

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
