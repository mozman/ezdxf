# Copyright (c) 2026, Manfred Moitzi
# License: MIT License
import math

import pytest

from ezdxf.math import Vec2

construct = pytest.importorskip("ezdxf.acc.construct")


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


def test_is_point_in_polygon_2d_accepts_tuples():
    polygon = [(0, 0), (1, 0), (1, 1), (0, 1)]
    assert construct.is_point_in_polygon_2d(Vec2(0.5, 0.5), polygon) == 1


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
