# Copyright (c) 2026, Manfred Moitzi
# License: MIT License
import math

import pytest

from ezdxf.math import Vec2, Vec3

construct = pytest.importorskip("ezdxf.acc.construct")


class CustomPoint:
    def __init__(self, x, y):
        self.x = x
        self.y = y


def test_arc_angle_span_non_finite_values():
    assert construct.arc_angle_span_deg(math.inf, math.inf) == 0.0
    assert construct.arc_angle_span_deg(math.inf, 0.0) != 0.0
    assert math.isnan(construct.arc_angle_span_deg(math.inf, 0.0))
    assert math.isnan(construct.arc_angle_span_rad(math.nan, 0.0))


def test_intersection_line_line_2d_accepts_tuples_and_iterables():
    line1 = iter(((0, 0), (2, 2)))
    line2 = ((0, 2), (2, 0))
    assert construct.intersection_line_line_2d(line1, line2).isclose((1, 1))


def test_intersection_ray_ray_3d_accepts_tuples_and_vec2():
    result = construct.intersection_ray_ray_3d(
        ((0, 0, 0), (1, 0, 0)), ((0, 0, 0), (0, 0, 1))
    )
    assert len(result) == 1
    assert result[0].isclose((0, 0, 0))

    result = construct.intersection_ray_ray_3d(
        (Vec2(0, 0), Vec2(1, 0)), (Vec2(0, 0), Vec2(0, 1))
    )
    assert len(result) == 1
    assert result[0].isclose((0, 0, 0))


def test_is_convex_polygon_2d_accepts_tuples_and_far_from_origin_coordinates():
    offset = 1e12
    polygon = [
        (offset, offset),
        (offset + 1, offset),
        (offset + 1, offset + 1),
        (offset, offset + 1),
    ]
    assert construct.is_convex_polygon_2d(polygon) is True
    assert construct.is_convex_polygon_2d(polygon, strict=True) is True


def test_is_convex_polygon_2d_collinear_with_strict_mode_and_zero_epsilon():
    polygon = [(0, 0), (1, 0), (2, 0), (2, 1)]
    assert construct.is_convex_polygon_2d(polygon, strict=True, epsilon=0.0) is False
    assert construct.is_convex_polygon_2d(polygon, strict=False, epsilon=0.0) is True


def test_is_convex_polygon_2d_sharp_convex_triangle():
    polygon = [(0.0, 0.0), (1.0, 0.0), (0.5, 3e-7)]
    assert construct.is_convex_polygon_2d(polygon) is True
    assert construct.is_convex_polygon_2d(polygon, strict=True) is True


def test_is_convex_polygon_2d_rejects_degenerate_180_degree_reversal():
    polygon = [(0, 0), (1, 0), (0, 0), (0, 1)]
    assert construct.is_convex_polygon_2d(polygon) is False
    assert construct.is_convex_polygon_2d(polygon, strict=True) is False
    polygon.reverse()
    assert construct.is_convex_polygon_2d(polygon) is False
    assert construct.is_convex_polygon_2d(polygon, strict=True) is False


def test_has_clockwise_orientation_open_polygon_far_from_origin():
    local = [(0.0, 0.0), (1.0, 0.8), (0.5, 0.5)]
    for offset in (1e9, 1e12):
        translated = [(offset + x, offset + y) for x, y in local]
        assert construct.has_clockwise_orientation(translated) is False


def test_intersection_ray_ray_3d_skew_rays_far_from_origin():
    offset = 1e8
    ray1 = ((offset, offset, offset), (offset + 1.0, offset, offset))
    ray2 = (
        (offset + 0.5, offset, offset + 0.01),
        (offset + 0.5, offset + 1.0, offset + 0.01),
    )
    result = construct.intersection_ray_ray_3d(ray1, ray2)
    assert len(result) == 2
    assert result[0].isclose((offset + 0.5, offset, offset), abs_tol=1e-6)
    assert result[1].isclose((offset + 0.5, offset, offset + 0.01), abs_tol=1e-6)


def test_arc_angle_span_large_angles_with_small_spans():
    assert construct.arc_angle_span_deg(1e9, 1e9 + 0.5) == pytest.approx(0.5)
    assert construct.arc_angle_span_deg(1e12, 1e12 + 100.0) == pytest.approx(100.0)
    assert construct.arc_angle_span_rad(1e9, 1e9 + 0.5) == pytest.approx(0.5)


def test_point_like_inputs_and_vec3_non_finite_z_parity():
    square = [CustomPoint(x, y) for x, y in ((0, 0), (1, 0), (1, 1), (0, 1))]
    assert construct.has_clockwise_orientation(square) is False
    assert construct.is_convex_polygon_2d(square, strict=True) is True
    assert construct.is_point_in_polygon_2d(CustomPoint(0.5, 0.5), square) == 1
    line1 = (CustomPoint(0, 0), CustomPoint(2, 2))
    line2 = (CustomPoint(0, 2), CustomPoint(2, 0))
    assert construct.intersection_line_line_2d(line1, line2).isclose((1, 1))
    polygon = Vec2.list([(0, 0), (1, 0), (1, 1), (0, 1)])
    assert construct.is_point_in_polygon_2d(Vec3(0.5, 0.5, math.inf), polygon) == 1


def test_is_point_in_polygon_2d_accepts_tuples():
    polygon = [(0, 0), (1, 0), (1, 1), (0, 1)]
    assert construct.is_point_in_polygon_2d(Vec2(0.5, 0.5), polygon) == 1
    polygon3 = [Vec3(0, 0, math.nan), Vec3(1, 0, 0), Vec3(1, 1, 0), Vec3(0, 1, 0)]
    assert construct.is_point_in_polygon_2d(Vec2(0.5, 0.5), polygon3) == 1


def test_is_point_in_polygon_2d_requires_list():
    polygon = ((0, 0), (1, 0), (0, 1))
    with pytest.raises(TypeError):
        construct.is_point_in_polygon_2d(Vec2(0.5, 0.5), polygon)


def test_is_point_in_polygon_2d_rejects_invalid_elements():
    polygon = [object(), object(), object()]
    with pytest.raises(TypeError):
        construct.is_point_in_polygon_2d(Vec2(0, 0), polygon)


def test_is_point_in_polygon_2d_rejects_non_sequence_element():
    polygon = [1, 2, 3]
    with pytest.raises(TypeError):
        construct.is_point_in_polygon_2d(Vec2(0, 0), polygon)


def test_wgs84_invalid_inputs_raise_value_error():
    with pytest.raises(ValueError):
        construct.gps_to_world_mercator(0, 90)
    with pytest.raises(ValueError):
        construct.world_mercator_to_gps(0, 0, tol=0)
    with pytest.raises(ValueError):
        construct.world_mercator_to_gps(0, -1e10)
    with pytest.raises(ValueError):
        construct.world_mercator_to_gps(0, 1e10)
    with pytest.raises(ValueError):
        construct.world_mercator_to_gps(0, 239_000_000)
