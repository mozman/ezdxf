# Copyright (c) 2026, Manfred Moitzi
# License: MIT License
from __future__ import annotations
import math

import numpy as np
import pytest

from ezdxf.math import Vec2, Vec3
from ezdxf.math import _construct as py_construct
from ezdxf.acc import USE_C_EXT


class CustomPoint:
    def __init__(self, x, y):
        self.x = x
        self.y = y


IMPLEMENTATIONS = [pytest.param(py_construct, id="python")]
ORIENTATION_IMPLEMENTATIONS = [
    pytest.param(py_construct.has_clockwise_orientation, id="python")
]
if USE_C_EXT:
    try:
        from ezdxf.acc import construct as cy_construct

        IMPLEMENTATIONS.append(pytest.param(cy_construct, id="cython"))
        ORIENTATION_IMPLEMENTATIONS.append(
            pytest.param(cy_construct.has_clockwise_orientation, id="cython")
        )
    except ImportError:
        pass
    try:
        from ezdxf.acc import np_support
    except ImportError:
        pass
    else:

        def _np_orientation(vertices):
            return np_support.has_clockwise_orientation(
                np.array(vertices, dtype=np.float64)
            )

        ORIENTATION_IMPLEMENTATIONS.append(
            pytest.param(_np_orientation, id="cython-np_support")
        )


@pytest.fixture(params=IMPLEMENTATIONS)
def construct(request):
    return request.param


@pytest.fixture(params=ORIENTATION_IMPLEMENTATIONS)
def orientation(request):
    return request.param


class TestHasClockwiseOrientation:
    @pytest.mark.parametrize(
        "offset,size",
        [(0.0, 1.0), (1e8, 1e-3), (-123456789.123, 1.0)],
    )
    def test_orientation_of_translated_polygon(self, orientation, offset, size):
        ccw = [
            (offset, offset),
            (offset + size, offset),
            (offset + size, offset + size),
            (offset, offset + size),
        ]
        cw = list(reversed(ccw))
        assert orientation(ccw) is False
        assert orientation(cw) is True

    def test_closed_and_open_polygon(self, orientation):
        ccw = [(0, 0), (1, 0), (1, 1), (0, 1)]
        cw = [(0, 0), (0, 1), (1, 1), (1, 0)]
        for polygon in (ccw, ccw + [ccw[0]]):
            assert orientation(polygon) is False
        for polygon in (cw, cw + [cw[0]]):
            assert orientation(polygon) is True

    def test_requires_at_least_three_vertices(self, orientation):
        with pytest.raises(ValueError):
            orientation([(0, 0), (1, 0)])

    @pytest.mark.parametrize("offset", [1e9, 1e12])
    def test_open_polygon_with_close_endpoints_at_large_offset(
        self, orientation, offset
    ):
        local = [(0.0, 0.0), (1.0, 0.8), (0.5, 0.5)]
        translated = [(offset + x, offset + y) for x, y in local]
        assert orientation(local) is False
        assert orientation(translated) is False

    def test_accepts_custom_point_objects(self, construct):
        polygon = [CustomPoint(x, y) for x, y in ((0, 0), (1, 0), (1, 1), (0, 1))]
        assert construct.has_clockwise_orientation(polygon) is False


class TestIntersectionLineLine2d:
    def test_accepts_tuples_and_iterables(self, construct):
        line1 = iter(((0, 0), (2, 2)))
        line2 = (Vec3(0, 2, 0), Vec3(2, 0, 0))
        point = construct.intersection_line_line_2d(line1, line2)
        assert point.isclose((1, 1))

    def test_rejects_wrong_point_count(self, construct):
        line1 = ((0, 0), (2, 2), (3, 3))
        line2 = ((0, 2), (2, 0))
        with pytest.raises(ValueError):
            construct.intersection_line_line_2d(line1, line2)

    def test_short_perpendicular_segments_intersect(self, construct):
        line1 = ((0, 0), (1e-6, 0))
        line2 = ((5e-7, -5e-7), (5e-7, 5e-7))
        point = construct.intersection_line_line_2d(line1, line2)
        assert point.isclose((5e-7, 0))

    def test_long_near_parallel_lines_are_parallel(self, construct):
        line1 = ((0, 0), (1e9, 0))
        line2 = ((0, 1), (1e9, 1.001))
        assert construct.intersection_line_line_2d(line1, line2) is None

    def test_zero_length_line_is_parallel(self, construct):
        line1 = ((0, 0), (0, 0))
        line2 = ((0, 1), (1, 1))
        assert (
            construct.intersection_line_line_2d(
                line1, line2, virtual=False, abs_tol=-1.0
            )
            is None
        )

    def test_endpoint_touching_segments_intersect(self, construct):
        hor = ((1, 1), (3, 1))
        vert = ((3, 1), (3, 5))
        point = construct.intersection_line_line_2d(hor, vert, virtual=False)
        assert point.isclose((3, 1))

    def test_segment_intersection_is_exact(self, construct):
        hor = ((1, 1), (3, 1))
        vert = ((3.001, 1), (3.001, 5))
        assert construct.intersection_line_line_2d(hor, vert, virtual=False) is None

    def test_accepts_custom_point_objects(self, construct):
        line1 = (CustomPoint(0, 0), CustomPoint(2, 2))
        line2 = (CustomPoint(0, 2), CustomPoint(2, 0))
        point = construct.intersection_line_line_2d(line1, line2)
        assert point.isclose((1, 1))


class TestIntersectionRayRay3d:
    def test_accepts_tuple_and_vec2_points(self, construct):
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

    def test_parallel_rays_return_empty_tuple(self, construct):
        ray1 = ((0, 0, 0), (1, 0, 0))
        ray2 = ((0, 1, 0), (1, 1, 0))
        assert construct.intersection_ray_ray_3d(ray1, ray2) == tuple()

    def test_near_parallel_ray_threshold(self, construct):
        ray1 = ((0, 0, 0), (1, 0, 0))
        ray2 = ((0, 1, 0), (1, 1 + 1e-6, 0))
        assert construct.intersection_ray_ray_3d(ray1, ray2) == tuple()
        result = construct.intersection_ray_ray_3d(ray1, ray2, abs_tol=1e-15)
        assert len(result) > 0

    def test_zero_length_ray_raises_zero_division_error(self, construct):
        ray1 = ((0, 0, 0), (0, 0, 0))
        ray2 = ((0, 0, 0), (1, 0, 0))
        with pytest.raises(ZeroDivisionError):
            construct.intersection_ray_ray_3d(ray1, ray2)

    def test_large_world_coordinates(self, construct):
        offset = 1e8
        ray1 = (
            (offset, offset + 1.0, offset),
            (offset + 1.0, offset + 1.0, offset),
        )
        ray2 = (
            (offset + 0.5, offset, offset),
            (offset + 0.5, offset + 2.0, offset),
        )
        result = construct.intersection_ray_ray_3d(ray1, ray2)
        assert len(result) == 1
        assert result[0].isclose((offset + 0.5, offset + 1.0, offset), abs_tol=1e-6)

    def test_skew_rays_far_from_origin(self, construct):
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


class TestArcAngleSpan:
    @pytest.mark.parametrize(
        "start,end,expected",
        [
            (0, 0, 0),
            (0, 90, 90),
            (30, -30, 300),
            (0, 360, 360),
            (180, -180, 360),
        ],
    )
    def test_degrees(self, construct, start, end, expected):
        assert construct.arc_angle_span_deg(start, end) == pytest.approx(expected)

    @pytest.mark.parametrize(
        "start,end,expected",
        [
            (0, 0, 0),
            (0, math.pi / 2, math.pi / 2),
            (math.pi, -math.pi, math.tau),
        ],
    )
    def test_radians(self, construct, start, end, expected):
        assert construct.arc_angle_span_rad(start, end) == pytest.approx(expected)

    @pytest.mark.parametrize(
        "start,end,is_zero",
        [
            (math.inf, math.inf, True),
            (-math.inf, -math.inf, True),
            (math.inf, 0.0, False),
            (-math.inf, 0.0, False),
            (math.nan, 0.0, False),
            (0.0, math.nan, False),
        ],
    )
    def test_non_finite_degrees(self, construct, start, end, is_zero):
        result = construct.arc_angle_span_deg(start, end)
        if is_zero:
            assert result == 0.0
        else:
            assert math.isnan(result)

    @pytest.mark.parametrize(
        "start,end,is_zero",
        [
            (math.inf, math.inf, True),
            (-math.inf, -math.inf, True),
            (math.inf, 0.0, False),
            (-math.inf, 0.0, False),
            (math.nan, 0.0, False),
            (0.0, math.nan, False),
        ],
    )
    def test_non_finite_radians(self, construct, start, end, is_zero):
        result = construct.arc_angle_span_rad(start, end)
        if is_zero:
            assert result == 0.0
        else:
            assert math.isnan(result)

    def test_large_angles_with_small_spans(self, construct):
        assert construct.arc_angle_span_deg(1e9, 1e9 + 0.5) == pytest.approx(0.5)
        assert construct.arc_angle_span_deg(1e12, 1e12 + 100.0) == pytest.approx(100.0)
        assert construct.arc_angle_span_rad(1e9, 1e9 + 0.5) == pytest.approx(0.5)


class TestIsPointInPolygon2d:
    def test_accepts_point_and_polygon_tuples(self, construct):
        polygon = [(0, 0), (1, 0), (1, 1), (0, 1)]
        assert construct.is_point_in_polygon_2d((0.5, 0.5), polygon) == 1

    def test_requires_list_for_polygon(self, construct):
        polygon = ((0, 0), (1, 0), (0, 1))
        with pytest.raises(TypeError):
            construct.is_point_in_polygon_2d(Vec2(0.5, 0.5), polygon)

    def test_invalid_polygon_elements_raise_type_error(self, construct):
        polygon = [object(), object(), object()]
        with pytest.raises(TypeError):
            construct.is_point_in_polygon_2d(Vec2(0, 0), polygon)

    def test_boundary_tolerance_axis_aligned_edges(self, construct):
        square = Vec2.list([(0, 0), (1, 0), (1, 1), (0, 1)])
        assert construct.is_point_in_polygon_2d(Vec2(0.5, 5e-11), square) == 0
        assert construct.is_point_in_polygon_2d(Vec2(0.5, -5e-11), square) == 0
        assert construct.is_point_in_polygon_2d(Vec2(5e-11, 0.5), square) == 0
        assert construct.is_point_in_polygon_2d(Vec2(-5e-11, 0.5), square) == 0

    def test_short_edge_tolerance_is_distance_based(self, construct):
        size = 1e-6
        square = Vec2.list([(0, 0), (size, 0), (size, size), (0, size)])
        # 5e-8 away from the edge is outside the 1e-10 tolerance:
        assert construct.is_point_in_polygon_2d(Vec2(5e-7, 5e-8), square) == 1

    def test_long_edge_tolerance_is_distance_based(self, construct):
        size = 1e6
        square = Vec2.list([(0, 0), (size, 0), (size, size), (0, size)])
        # Within the 1e-10 distance tolerance of the bottom edge:
        assert construct.is_point_in_polygon_2d(Vec2(0.5, 5e-11), square) == 0

    @pytest.mark.parametrize("edge", range(4))
    def test_boundary_of_translated_diamond(self, construct, edge):
        offset = 123456789.123
        diamond = Vec2.list(
            [
                (offset, offset),
                (offset + 1.0, offset + 1.0),
                (offset, offset + 2.0),
                (offset - 1.0, offset + 1.0),
            ]
        )
        start = diamond[edge]
        end = diamond[(edge + 1) % 4]
        mid = Vec2((start.x + end.x) * 0.5, (start.y + end.y) * 0.5)
        assert construct.is_point_in_polygon_2d(mid, diamond) == 0

    def test_degenerated_polygon(self, construct):
        assert construct.is_point_in_polygon_2d(Vec2(0, 0), []) == -1
        assert (
            construct.is_point_in_polygon_2d(Vec2(0, 0), Vec2.list([(0, 0), (1, 0)]))
            == -1
        )
        closed = Vec2.list([(0, 0), (1, 0), (0, 0)])
        assert construct.is_point_in_polygon_2d(Vec2(0, 0), closed) == -1

    def test_accepts_custom_point_objects(self, construct):
        polygon = [CustomPoint(x, y) for x, y in ((0, 0), (1, 0), (1, 1), (0, 1))]
        assert construct.is_point_in_polygon_2d(CustomPoint(0.5, 0.5), polygon) == 1

    def test_ignores_non_finite_z_axis_of_vec3(self, construct):
        polygon = Vec2.list([(0, 0), (1, 0), (1, 1), (0, 1)])
        assert construct.is_point_in_polygon_2d(Vec3(0.5, 0.5, math.inf), polygon) == 1
        polygon3 = [
            Vec3(0, 0, math.nan),
            Vec3(1, 0, 0),
            Vec3(1, 1, 0),
            Vec3(0, 1, 0),
        ]
        assert construct.is_point_in_polygon_2d(Vec2(0.5, 0.5), polygon3) == 1


class TestIsConvexPolygon2d:
    def test_collinear_vertices_with_strict_mode_and_zero_epsilon(self, construct):
        polygon = [(0, 0), (1, 0), (2, 0), (2, 1)]
        assert (
            construct.is_convex_polygon_2d(polygon, strict=True, epsilon=0.0) is False
        )
        assert (
            construct.is_convex_polygon_2d(polygon, strict=False, epsilon=0.0) is True
        )

    def test_sharp_convex_triangle_is_not_treated_as_collinear(self, construct):
        polygon = [(0.0, 0.0), (1.0, 0.0), (0.5, 3e-7)]
        assert construct.is_convex_polygon_2d(polygon) is True
        assert construct.is_convex_polygon_2d(polygon, strict=True) is True

    def test_rejects_degenerate_180_degree_reversal(self, construct):
        polygon = [(0, 0), (1, 0), (0, 0), (0, 1)]
        assert construct.is_convex_polygon_2d(polygon) is False
        assert construct.is_convex_polygon_2d(polygon, strict=True) is False
        polygon.reverse()
        assert construct.is_convex_polygon_2d(polygon) is False
        assert construct.is_convex_polygon_2d(polygon, strict=True) is False

    def test_accepts_custom_point_objects(self, construct):
        polygon = [CustomPoint(x, y) for x, y in ((0, 0), (1, 0), (1, 1), (0, 1))]
        assert construct.is_convex_polygon_2d(polygon, strict=True) is True


class TestWgs84Transform:
    @pytest.mark.parametrize(
        "longitude,latitude",
        [(15, 47), (-15, 47), (15, -47), (-15, -47), (0, 0)],
    )
    def test_round_trip(self, construct, longitude, latitude):
        gps = Vec2(longitude, latitude)
        projected = Vec2(construct.gps_to_world_mercator(longitude, latitude))
        assert construct.gps_to_world_mercator(15, 47) == pytest.approx(
            (1669792.36, 5910809.62), abs=0.01
        )
        result = Vec2(construct.world_mercator_to_gps(projected.x, projected.y))
        assert result.isclose(gps, abs_tol=1e-6)

    @pytest.mark.parametrize(
        "longitude,latitude",
        [
            (0, -90),
            (0, 90),
            (0, -91),
            (0, 91),
            (0, math.nan),
            (math.nan, 0),
            (math.inf, 0),
            (0, math.inf),
        ],
    )
    def test_gps_to_world_mercator_rejects_invalid_input(
        self, construct, longitude, latitude
    ):
        with pytest.raises(ValueError):
            construct.gps_to_world_mercator(longitude, latitude)

    @pytest.mark.parametrize(
        "x,y,tol",
        [
            (math.nan, 0, 1e-6),
            (0, math.nan, 1e-6),
            (math.inf, 0, 1e-6),
            (0, math.inf, 1e-6),
            (0, 0, 0.0),
            (0, 0, -1.0),
            (0, 0, math.nan),
            (0, 0, math.inf),
            (0, -1e10, 1e-6),
            (0, 239_000_000, 1e-6),
            (0, -239_000_000, 1e-6),
            (0, 1e10, 1e-6),
        ],
    )
    def test_world_mercator_to_gps_rejects_invalid_input(self, construct, x, y, tol):
        with pytest.raises(ValueError):
            construct.world_mercator_to_gps(x, y, tol)

    def test_world_mercator_to_gps_stays_inside_latitude_domain(self, construct):
        _, latitude = construct.world_mercator_to_gps(0, 200_000_000)
        assert -90.0 < latitude < 90.0

    def test_world_mercator_to_gps_small_tol_converges(self, construct):
        x, y = construct.gps_to_world_mercator(15, 47)
        result = construct.world_mercator_to_gps(x, y, tol=1e-9)
        assert Vec2(result).isclose((15, 47), abs_tol=1e-9)
