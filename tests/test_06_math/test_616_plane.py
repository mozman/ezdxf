# Copyright (c) 2020, Manfred Moitzi
# License: MIT License
import math
import pytest
from ezdxf.math import (
    Plane,
    Vec3,
    X_AXIS,
    BoundingBox,
    Z_AXIS,
    split_polygon_by_plane,
)
from ezdxf.render import forms


def test_init():
    p = Plane(Vec3(1, 0, 0), 5)
    assert p.normal == (1, 0, 0)
    assert p.distance_from_origin == 5


def test_init_form_3_colinear_points():
    with pytest.raises(ValueError):
        Plane.from_3p(Vec3(1, 0, 0), Vec3(1, 0, 0), Vec3(1, 0, 0))


def test_init_form_3p():
    p = Plane.from_3p(Vec3(5, 0, 0), Vec3(5, 1, 5), Vec3(5, 0, 1))


def test_equal():
    p1 = Plane.from_vector((5, 0, 0))
    p2 = Plane.from_vector((5, 0, 0))
    assert p1 is not p2
    assert p1 == p1


def test_init_form_vector():
    p = Plane.from_vector((5, 0, 0))
    assert p.normal == (1, 0, 0)
    assert p.distance_from_origin == 5

    with pytest.raises(ValueError):
        Plane.from_vector((0, 0, 0))


def test_signed_distance_to():
    p = Plane.from_vector((5, 0, 0))
    assert p.signed_distance_to(Vec3(10, 0, 0)) == 5
    assert p.signed_distance_to(Vec3(0, 0, 0)) == -5


def test_distance_to():
    p = Plane.from_vector((5, 0, 0))
    assert p.distance_to(Vec3(10, 0, 0)) == 5
    assert p.distance_to(Vec3(0, 0, 0)) == 5


def test_is_coplanar():
    p = Plane.from_vector((5, 0, 0))
    assert p.is_coplanar_vertex(Vec3(5, 5, 0)) is True
    assert p.is_coplanar_vertex(Vec3(5, 0, 5)) is True


def test_is_coplanar_plane():
    p1 = Plane.from_vector((5, 0, 0))
    p2 = Plane.from_vector((-1, 0, 0))
    assert p1.is_coplanar_plane(p2) is False
    p3 = Plane((-1, 0, 0), -5)
    assert p1.is_coplanar_plane(p3) is True
    assert p1.is_coplanar_plane(Plane((1, 0, 0), 5)) is True


class TestSplitConvexPolygon:
    def test_spit_horizontal_square(self):
        polygon = forms.square(center=True)
        plane = Plane(X_AXIS, 0)
        front, back = split_polygon_by_plane(polygon, plane)
        assert len(front) == 4
        assert len(back) == 4
        front_bbox = BoundingBox(front)
        assert front_bbox.extmin == (0, -0.5)
        assert front_bbox.extmax == (0.5, 0.5)
        back_bbox = BoundingBox(back)
        assert back_bbox.extmin == (-0.5, -0.5)
        assert back_bbox.extmax == (0, 0.5)

    def test_ignore_coplanar_square(self):
        polygon = forms.square(center=True)
        plane = Plane(Z_AXIS, 0)
        front, back = split_polygon_by_plane(polygon, plane, coplanar=False)
        assert len(front) == 0
        assert len(back) == 0

    def test_return_coplanar_square_front(self):
        polygon = forms.square(center=True)
        plane = Plane(Z_AXIS, 0)
        front, back = split_polygon_by_plane(polygon, plane, coplanar=True)
        assert len(front) == 4
        assert len(back) == 0

    def test_return_coplanar_square_back(self):
        polygon = forms.square(center=True)
        plane = Plane(-Z_AXIS, 0)
        front, back = split_polygon_by_plane(polygon, plane, coplanar=True)
        assert len(front) == 0
        assert len(back) == 4


class TestIntersectLine:
    @pytest.fixture
    def plane(self):
        return Plane(Z_AXIS, 5)

    def test_intersection_line(self, plane):
        ip = plane.intersect_line(Vec3(0, 0, 0), Vec3(0, 0, 10))
        assert ip.isclose((0, 0, 5))

    def test_line_above_plane(self, plane):
        ip = plane.intersect_line(Vec3(0, 0, 6), Vec3(0, 0, 10))
        assert ip is None

    def test_line_below_plane(self, plane):
        ip = plane.intersect_line(Vec3(0, 0, 0), Vec3(0, 0, 4))
        assert ip is None

    def test_colinear_start_point_intersection(self, plane):
        ip = plane.intersect_line(Vec3(0, 0, 5), Vec3(0, 0, 10))
        assert ip.isclose((0, 0, 5))

    def test_ignore_coplanar_start_point_intersection(self, plane):
        ip = plane.intersect_line(Vec3(0, 0, 5), Vec3(0, 0, 10), coplanar=False)
        assert ip is None

    def test_colinear_end_point_intersection(self, plane):
        ip = plane.intersect_line(Vec3(0, 0, 0), Vec3(0, 0, 5))
        assert ip.isclose((0, 0, 5))

    def test_ignore_coplanar_end_point_intersection(self, plane):
        ip = plane.intersect_line(Vec3(0, 0, 0), Vec3(0, 0, 5), coplanar=False)
        assert ip is None

    def test_coplanar_line_has_no_intersection(self, plane):
        ip = plane.intersect_line(Vec3(0, 0, 5), Vec3(1, 0, 5), coplanar=True)
        assert ip is None
        ip = plane.intersect_line(Vec3(0, 0, 5), Vec3(1, 0, 5), coplanar=False)
        assert ip is None


class TestIntersectRay:
    @pytest.fixture
    def plane(self):
        return Plane(Z_AXIS, 5)

    def test_intersection_line(self, plane):
        ip = plane.intersect_ray(Vec3(0, 0, 0), Vec3(0, 0, 10))
        assert ip.isclose((0, 0, 5))

    def test_coplanar_ray_has_no_intersection(self, plane):
        ip = plane.intersect_ray(Vec3(0, 0, 0), Vec3(1, 0, 0))
        assert ip is None

    def test_plane_parallel_to_yz(self):
        plane = Plane(Vec3(1, 0, 0), 3)
        ip = plane.intersect_ray(Vec3(0, 0, 2), Vec3(1, 0, 0))
        assert ip.isclose((3, 0, 2))


class TestPlaneValidation:
    def test_init_normalizes_non_unit_normal(self):
        plane = Plane(Vec3(0, 0, 2), 5)
        assert plane.normal == Vec3(0, 0, 1)
        assert plane.distance_from_origin == 5
        assert plane.signed_distance_to(Vec3(0, 0, 5)) == pytest.approx(0.0)

    @pytest.mark.parametrize(
        "normal",
        [
            Vec3(0, 0, 0),
            (math.nan, 0, 0),
            (math.inf, 0, 0),
            (-math.inf, 1, 0),
        ],
    )
    def test_init_rejects_invalid_normal(self, normal):
        with pytest.raises(ValueError):
            Plane(normal, 1)

    @pytest.mark.parametrize("distance", [math.nan, math.inf, -math.inf])
    def test_init_rejects_non_finite_distance(self, distance):
        with pytest.raises(ValueError):
            Plane(Z_AXIS, distance)

    def test_init_rejects_invalid_types(self):
        with pytest.raises(TypeError):
            Plane("invalid", 1)
        with pytest.raises(TypeError):
            Plane(Z_AXIS, "1")

    @pytest.mark.parametrize(
        "points",
        [
            ((math.nan, 0, 0), (1, 0, 0), (0, 1, 0)),
            ((0, 0, 0), (1, math.inf, 0), (0, 1, 0)),
            ((0, 0, 0), (1, 0, 0), (0, 1, math.nan)),
        ],
    )
    def test_from_3p_rejects_non_finite_points(self, points):
        with pytest.raises(ValueError):
            Plane.from_3p(*points)

    def test_from_3p_rejects_collinear_points(self):
        with pytest.raises(ValueError):
            Plane.from_3p((0, 0, 0), (1, 0, 0), (2, 0, 0))

    @pytest.mark.parametrize(
        "vector",
        [(math.nan, 0, 0), (0, math.inf, 0), (0, 0, -math.inf)],
    )
    def test_from_vector_rejects_non_finite_vector(self, vector):
        with pytest.raises(ValueError):
            Plane.from_vector(vector)

    def test_signed_distance_validates_vertex(self):
        plane = Plane(Z_AXIS, 5)
        with pytest.raises(ValueError):
            plane.signed_distance_to((math.nan, 0, 0))
        with pytest.raises(ValueError):
            plane.distance_to((0, math.inf, 0))

    def test_is_coplanar_vertex_validates_tolerance(self):
        plane = Plane(Z_AXIS, 5)
        with pytest.raises(ValueError):
            plane.is_coplanar_vertex((0, 0, 5), -1e-9)
        with pytest.raises(ValueError):
            plane.is_coplanar_vertex((0, 0, 5), math.inf)
        with pytest.raises(TypeError):
            plane.is_coplanar_vertex((0, 0, 5), "1e-9")

    @pytest.mark.parametrize("abs_tol", [-1.0, math.nan, math.inf])
    def test_is_coplanar_plane_validates_tolerance(self, abs_tol):
        p1 = Plane(Z_AXIS, 5)
        p2 = Plane(Z_AXIS, 5)
        with pytest.raises(ValueError):
            p1.is_coplanar_plane(p2, abs_tol)

    def test_is_coplanar_plane_rejects_invalid_type(self):
        plane = Plane(Z_AXIS, 5)
        with pytest.raises(TypeError):
            plane.is_coplanar_plane("invalid")

    def test_intersect_line_validates_inputs(self):
        plane = Plane(Z_AXIS, 5)
        with pytest.raises(ValueError):
            plane.intersect_line((math.nan, 0, 0), (0, 0, 10))
        with pytest.raises(ValueError):
            plane.intersect_line((0, 0, 0), (0, math.inf, 10))
        with pytest.raises(ValueError):
            plane.intersect_line((0, 0, 0), (0, 0, 10), abs_tol=-1.0)
        with pytest.raises(ValueError):
            plane.intersect_line((0, 0, 0), (0, 0, 10), abs_tol=math.inf)
        with pytest.raises(TypeError):
            plane.intersect_line((0, 0, 0), (0, 0, 10), abs_tol="1e-9")

    def test_intersect_ray_validates_inputs(self):
        plane = Plane(Z_AXIS, 5)
        with pytest.raises(ValueError):
            plane.intersect_ray((math.nan, 0, 0), Z_AXIS)
        with pytest.raises(ValueError):
            plane.intersect_ray((0, 0, 0), (0, math.inf, 0))

    def test_intersect_ray_null_direction_returns_none(self):
        plane = Plane(Z_AXIS, 5)
        assert plane.intersect_ray((0, 0, 0), (0, 0, 0)) is None

    def test_vertex_location_state_validates_inputs(self):
        plane = Plane(Z_AXIS, 5)
        with pytest.raises(ValueError):
            plane.vertex_location_state((math.nan, 0, 0))
        with pytest.raises(ValueError):
            plane.vertex_location_state((0, 0, 5), abs_tol=-1.0)
        with pytest.raises(ValueError):
            plane.vertex_location_state((0, 0, 5), abs_tol=math.inf)


class TestSplitPolygonValidation:
    @pytest.mark.parametrize("polygon", [[], [(0, 0, 0)], [(0, 0, 0), (1, 0, 0)]])
    def test_rejects_short_polygon(self, polygon):
        with pytest.raises(ValueError, match="3 or more vertices required"):
            split_polygon_by_plane(polygon, Plane(Z_AXIS, 0))

    def test_rejects_non_finite_vertex(self):
        polygon = [(0, 0, 0), (1, 0, 0), (math.nan, 1, 0)]
        with pytest.raises(ValueError):
            split_polygon_by_plane(polygon, Plane(Z_AXIS, 0))

    def test_rejects_invalid_plane_type(self):
        polygon = forms.square(center=True)
        with pytest.raises(TypeError, match="Plane"):
            split_polygon_by_plane(polygon, "invalid")

    @pytest.mark.parametrize("abs_tol", [-1.0, math.nan, math.inf])
    def test_rejects_invalid_tolerance(self, abs_tol):
        polygon = forms.square(center=True)
        with pytest.raises(ValueError):
            split_polygon_by_plane(polygon, Plane(Z_AXIS, 0), abs_tol=abs_tol)


if __name__ == "__main__":
    pytest.main([__file__])
