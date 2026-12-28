# Copyright (c) 2009-2026, Manfred Moitzi
# License: MIT License
import math
from math import isclose

import pytest

from ezdxf.math import (
    ConstructionRay,
    ConstructionLine,
    ConstructionCircle,
    Vec2,
    UVec,
)

HALF_PI = math.pi / 2.0


def test_init_circle():
    circle = ConstructionCircle((0.0, 0.0), 5)
    point = circle.point_at(HALF_PI)
    assert isclose(point[0], 0.0, abs_tol=1e-4)
    assert isclose(point[1], 5.0, abs_tol=1e-4)
    point = circle.point_at(HALF_PI / 2)
    assert isclose(point[0], 3.5355, abs_tol=1e-4)
    assert isclose(point[1], 3.5355, abs_tol=1e-4)


def test_within():
    circle = ConstructionCircle((0.0, 0.0), 5)
    p1 = (3.0, 2.0)
    p2 = (4.0, 5.0)
    assert circle.inside(p1) is True
    assert circle.inside(p2) is False


def test_tangent():
    circle = ConstructionCircle((0.0, 0.0), 5.0)
    tangent = circle.tangent(HALF_PI / 2)
    assert isclose(tangent._slope, -1, abs_tol=1e-4)
    tangent = circle.tangent(-HALF_PI / 2)
    assert isclose(tangent._slope, 1, abs_tol=1e-4)
    tangent = circle.tangent(0)
    assert tangent._is_vertical is True
    tangent = circle.tangent(HALF_PI)
    assert tangent._is_horizontal is True


def test_intersect_ray_pass():
    circle = ConstructionCircle((10.0, 10.0), 3)
    ray1_hor = ConstructionRay((10.0, 15.0), angle=0)
    ray2_hor = ConstructionRay((10.0, 5.0), angle=0)
    ray1_vert = ConstructionRay((5.0, 10.0), angle=HALF_PI)
    ray2_vert = ConstructionRay((15.0, 10.0), angle=-HALF_PI)
    ray3 = ConstructionRay((13.24, 14.95), angle=0.3992)
    assert len(circle.intersect_ray(ray1_hor)) == 0
    assert len(circle.intersect_ray(ray2_hor)) == 0
    assert len(circle.intersect_ray(ray1_vert)) == 0
    assert len(circle.intersect_ray(ray2_vert)) == 0
    assert len(circle.intersect_ray(ray3)) == 0


def test_intersect_ray_touch():
    def test_touch(testnum, x, y, _angle, abs_tol=1e-6):
        result = True
        ray = ConstructionRay((x, y), angle=_angle)
        points = circle.intersect_ray(ray, abs_tol=abs_tol)
        if len(points) != 1:
            result = False
        else:
            point = points[0]
            # print ("{0}: x= {1:.{places}f} y= {2:.{places}f} : x'= {3:.{places}f} y' = {4:.{places}f}".format(testnum, x, y, point[0], point[1], places=places))
            if not isclose(point[0], x, abs_tol=abs_tol):
                result = False
            if not isclose(point[1], y, abs_tol=abs_tol):
                result = False
        return result

    circle = ConstructionCircle((10.0, 10.0), 3)
    assert test_touch(1, 10.0, 13.0, 0) is True
    assert test_touch(2, 10.0, 7.0, 0) is True
    assert test_touch(3, 7.0, 10.0, HALF_PI) is True
    assert test_touch(4, 13.0, 10.0, -HALF_PI) is True
    assert test_touch(5, 8.8341, 12.7642, 0.3991568, abs_tol=1e-4) is True


class TestCircleInterectRay:
    @pytest.fixture
    def circle(self):
        return ConstructionCircle((10.0, 10.0), 3)

    def test_vertical_ray(self, circle):
        ray_vert = ConstructionRay((8.5, 10.0), angle=HALF_PI)
        cross_points = circle.intersect_ray(ray_vert)
        assert len(cross_points) == 2
        p1, p2 = cross_points
        if p1[1] > p2[1]:
            p1, p2 = p2, p1
        assert p1.isclose((8.5, 7.4019), abs_tol=1e-4)
        assert p2.isclose((8.5, 12.5981), abs_tol=1e-4)

    def test_horizontal_ray(self, circle):
        ray_hor = ConstructionRay((10, 8.5), angle=0.0)
        cross_points = circle.intersect_ray(ray_hor)
        assert len(cross_points) == 2
        p1, p2 = cross_points
        if p1[0] > p2[0]:
            p1, p2 = p2, p1
        assert p1.isclose((7.4019, 8.5), abs_tol=1e-4)
        assert p2.isclose((12.5981, 8.5), abs_tol=1e-4)

    def test_diagonal_ray(self, circle):
        ray_slope = ConstructionRay((5, 5), (16, 12))
        cross_points = circle.intersect_ray(ray_slope)
        assert len(cross_points) == 2
        p1, p2 = cross_points
        if p1[0] > p2[0]:
            p1, p2 = p2, p1
        assert p1.isclose((8.64840, 7.3217), abs_tol=1e-4)
        assert p2.isclose((12.9986, 10.0900), abs_tol=1e-4)

    def test_diagonal_ray_through_mid_point(self, circle):
        ray_slope = ConstructionRay((10, 10), angle=HALF_PI / 2)
        cross_points = circle.intersect_ray(ray_slope)
        assert len(cross_points) == 2
        p1, p2 = cross_points
        if p1[0] > p2[0]:
            p1, p2 = p2, p1
        # print (p1[0], p1[1], p2[0], p2[1])
        assert p1.isclose((7.8787, 7.8787), abs_tol=1e-4)
        assert p2.isclose((12.1213, 12.1213), abs_tol=1e-4)

    def test_horizontal_ray_through_mid_point(self, circle):
        ray_hor = ConstructionRay((10, 10), angle=0)
        cross_points = circle.intersect_ray(ray_hor)
        assert len(cross_points) == 2
        p1, p2 = cross_points
        if p1[0] > p2[0]:
            p1, p2 = p2, p1
        # print (p1[0], p1[1], p2[0], p2[1])
        assert p1.isclose((7, 10), abs_tol=1e-5)
        assert p2.isclose((13, 10), abs_tol=1e-5)

    def test_vertical_ray_through_mid_point(self, circle):
        ray_vert = ConstructionRay((10, 10), angle=HALF_PI)
        cross_points = circle.intersect_ray(ray_vert)
        assert len(cross_points) == 2
        p1, p2 = cross_points
        if p1[1] > p2[1]:
            p1, p2 = p2, p1
        # print (p1[0], p1[1], p2[0], p2[1])
        assert p1.isclose((10, 7), abs_tol=1e-5)
        assert p2.isclose((10, 13), abs_tol=1e-5)


def test_circles_do_not_intersect():
    M1 = (30, 30)
    M2 = (40, 40)
    M3 = (30.3, 30.3)
    circle1 = ConstructionCircle(M1, 5)
    circle2 = ConstructionCircle(M1, 3)
    circle3 = ConstructionCircle(M2, 3)
    circle4 = ConstructionCircle(M3, 3)

    cross_points = circle1.intersect_circle(circle2)
    assert len(cross_points) == 0
    cross_points = circle2.intersect_circle(circle3)
    assert len(cross_points) == 0
    cross_points = circle1.intersect_circle(circle4)
    assert len(cross_points) == 0


@pytest.mark.parametrize(
    "center, point",
    [
        ((26.5, 20.0), (25.0, 20.0)),
        ((20.0, 26.5), (20.0, 25.0)),
        ((13.5, 20.0), (15.0, 20.0)),
        ((20.0, 13.5), (20.0, 15.0)),
        ((23.5, 20.0), (25.0, 20.0)),
        ((20.0, 23.5), (20.0, 25.0)),
        ((16.5, 20.0), (15.0, 20.0)),
        ((20.0, 16.5), (20.0, 15.0)),
    ],
)
def test_two_circles_touching_at_one_point(center, point):
    circle1 = ConstructionCircle((20, 20), 5)
    circle2 = ConstructionCircle(center, 1.5)
    points = circle1.intersect_circle(circle2)
    assert len(points) == 1
    assert points[0].isclose(point, abs_tol=1e-9) is True


def test_intersect_circle_intersect():
    def check_intersection(m, p1, p2, abs_tol=1e-4):
        p1 = Vec2(p1)
        p2 = Vec2(p2)
        circle2 = ConstructionCircle(m, 1.5)
        points = circle1.intersect_circle(circle2, abs_tol=abs_tol)
        assert len(points) == 2
        a, b = points

        result1 = a.isclose(p1, abs_tol=abs_tol) and b.isclose(p2, abs_tol=abs_tol)
        result2 = a.isclose(p2, abs_tol=abs_tol) and b.isclose(p1, abs_tol=abs_tol)
        return result1 or result2

    circle1 = ConstructionCircle((40, 20), 5)
    assert (
        check_intersection((46.0, 20.0), (44.8958, 21.0153), (44.8958, 18.9847)) is True
    )
    assert (
        check_intersection((44.0, 20.0), (44.8438, 21.2402), (44.8438, 18.7598)) is True
    )
    assert (
        check_intersection((40.0, 26.0), (38.9847, 24.8958), (41.0153, 24.8958)) is True
    )
    assert (
        check_intersection((40.0, 24.0), (38.7598, 24.8438), (41.2402, 24.8438)) is True
    )
    assert (
        check_intersection((34.0, 20.0), (35.1042, 18.9847), (35.1042, 21.0153)) is True
    )
    # assert check_intersection( (36.,20.),  (35.1563, 18.7598),  (35.1563, 21.2402)))
    assert (
        check_intersection((40.0, 14.0), (38.9847, 15.1042), (41.0153, 15.1042)) is True
    )
    assert (
        check_intersection((40.0, 14.0), (38.9847, 15.1042), (41.0153, 15.1042)) is True
    )
    assert (
        check_intersection((36.8824, 17.4939), (35.4478, 17.9319), (37.0018, 15.9987))
        is True
    )
    assert (
        check_intersection((35.3236, 16.2408), (35.5481, 17.7239), (36.8203, 16.1413))
        is True
    )


@pytest.mark.parametrize(
    "center, expected",
    [
        [(1, 0), (-1, 0)],  # right of inner circle
        [(-1, 0), (1, 0)],  # left of inner circle
        [(0, 1), (0, -1)],  # above of inner circle
        [(0, -1), (0, 1)],  # below of inner circle
    ],
    ids=[
        "outer circle right of inner circle",
        "outer circle left of inner circle",
        "outer circle above of inner circle",
        "outer circle below of inner circle",
    ],
)
def test_inner_circle_touches_outer_circle_issue_982(center: UVec, expected: UVec):
    inner_circle = ConstructionCircle((0, 0), 1)
    outer_circle = ConstructionCircle(center, 2)
    pnt = inner_circle.intersect_circle(outer_circle)[0]
    assert pnt.isclose(expected)


def test_vertices():
    circle = ConstructionCircle((0, 0), 1.0)
    vertices = list(circle.vertices([0, math.pi * 0.5, math.pi, math.pi * 1.5]))
    assert vertices[0].isclose((1, 0))
    assert vertices[1].isclose((0, 1))
    assert vertices[2].isclose((-1, 0))
    assert vertices[3].isclose((0, -1))


@pytest.mark.parametrize("sagitta", [0.1, 0.2])
def test_flattening_small_circle_yields_a_closed_polygon(sagitta):
    circle = ConstructionCircle((0, 0), 0.1)
    vertices = list(circle.flattening(sagitta))
    assert vertices[0].isclose(vertices[-1])
    assert len(set(vertices[:-1])) >= 3


def test_flattening():
    circle = ConstructionCircle((0, 0), 1.0)
    vertices = list(circle.flattening(0.01))
    assert len(vertices) == 24
    assert vertices[0].isclose(vertices[-1]), "expected closed polygon"


def test_create_3P():
    p1 = (3.0, 3.0)
    p2 = (5.0, 7.0)
    p3 = (12.0, 5.0)
    circle = ConstructionCircle.from_3p(p1, p2, p3)
    assert isclose(circle.center[0], 7.6875, abs_tol=1e-4)
    assert isclose(circle.center[1], 3.15625, abs_tol=1e-4)
    assert isclose(circle.radius, 4.6901, abs_tol=1e-4)


@pytest.mark.parametrize(
    "start,end",
    [
        [(0.5, 2.0), (1.5, 2.0)],
        [(0.5, -2.0), (1.5, -2.0)],
        [(2.0, -2.0), (2.0, 2.0)],
        [(-2.0, -2.0), (-2.0, 2.0)],
    ],
)
def test_intersect_line_in_no_point(start, end):
    """The intersection calculation itself is based on intersect_ray() and is
    already tested.
    """
    circle = ConstructionCircle((0, 0), 1.0)
    assert len(circle.intersect_line(ConstructionLine(start, end))) == 0


@pytest.mark.parametrize(
    "start,end",
    [
        [(0.5, 0.5), (1.5, 1.5)],
        [(-0.5, -0.5), (-1.5, -1.5)],
        [(0.0, 1.0), (0.5, 1.0)],  # touches the circle at one point
    ],
)
def test_intersect_line_in_one_point(start, end):
    """The intersection calculation itself is based on intersect_ray() and is
    already tested.
    """
    circle = ConstructionCircle((0, 0), 1.0)
    assert len(circle.intersect_line(ConstructionLine(start, end))) == 1


@pytest.mark.parametrize(
    "start,end",
    [
        [(0.0, -2.0), (0.0, 2.0)],
        [(0.5, -2.0), (0.5, 2.0)],
        [(-2.0, 0.0), (2.0, 0.0)],
        [(-2.0, 0.5), (2.0, 0.5)],
        [(-2.0, -2.0), (2.0, 2.0)],
    ],
)
def test_intersect_line_in_two_points(start, end):
    circle = ConstructionCircle((0, 0), 1.0)
    assert len(circle.intersect_line(ConstructionLine(start, end))) == 2


@pytest.mark.parametrize("reverse", [False, True])
def test_intersect_line_keeps_both_ends_of_a_chord(reverse):
    circle = ConstructionCircle((0, 0), 25)
    start, end = (-24, -7), (-15, -20)
    if reverse:
        start, end = end, start
    points = circle.intersect_line(ConstructionLine(start, end))
    assert len(points) == 2
    assert any(p.isclose(start) for p in points)
    assert any(p.isclose(end) for p in points)


def test_intersect_line_keeps_tangent_at_endpoint():
    circle = ConstructionCircle((0, 0), 1)
    line = ConstructionLine((-0.5, 1), (0, 1))
    (point,) = circle.intersect_line(line)
    assert point.isclose((0, 1))


def test_intersect_line_uses_absolute_endpoint_tolerance():
    circle = ConstructionCircle((0, 0), 1)
    line = ConstructionLine((-1000, 1), (-1e-7, 1))
    assert not circle.intersect_line(line, abs_tol=1e-8)
    assert len(circle.intersect_line(line, abs_tol=1e-6)) == 1


@pytest.mark.parametrize(
    "radius", [0.0, -1.0, float("nan"), float("inf"), float("-inf")]
)
def test_invalid_radius(radius):
    with pytest.raises(ValueError):
        ConstructionCircle((0, 0), radius)


def test_bounding_box():
    circle = ConstructionCircle((1, 2), 3)
    bbox = circle.bounding_box
    assert bbox.extmin.isclose((-2, -1))
    assert bbox.extmax.isclose((4, 5))


def test_translate():
    circle = ConstructionCircle((1, 2), 3)
    circle.translate(4, -1)
    assert circle.center.isclose((5, 1))
    assert circle.bounding_box.extmin.isclose((2, -2))
    assert circle.bounding_box.extmax.isclose((8, 4))


def test_inside_includes_boundary():
    circle = ConstructionCircle((1, 2), 3)
    assert circle.inside(circle.point_at(0.5)) is True


def test_tangent_location_and_direction():
    circle = ConstructionCircle((1, 2), 3)
    ray = circle.tangent(0)
    assert ray.location.isclose((4, 2))
    assert isclose(ray.angle, HALF_PI)


def test_from_3p_rejects_duplicate_points():
    with pytest.raises(ValueError):
        ConstructionCircle.from_3p((0, 0), (0, 0), (1, 1))
    with pytest.raises(ValueError):
        ConstructionCircle.from_3p((0, 0), (1, 1), (0, 0))
    with pytest.raises(ValueError):
        ConstructionCircle.from_3p((0, 0), (1, 1), (1, 1))


def test_from_3p_rejects_coincident_points_within_tolerance():
    with pytest.raises(ValueError):
        ConstructionCircle.from_3p((0, 0), (1e-12, 0), (0, 1))
    circle = ConstructionCircle.from_3p((0, 0), (2e-12, 0), (0, 1))
    assert circle.center.isclose((1e-12, 0.5), abs_tol=1e-12)


def test_from_3p_rejects_collinear_points():
    with pytest.raises(ValueError):
        ConstructionCircle.from_3p((0, 0), (1, 1), (2, 2))


def test_from_3p_collinear_tolerance_boundary():
    with pytest.raises(ValueError):
        ConstructionCircle.from_3p((0, 0), (1, 0), (0.5, 4e-13))
    circle = ConstructionCircle.from_3p((0, 0), (1, 0), (0.5, 2e-12))
    assert math.isfinite(circle.radius)
    assert circle.radius > 0.0


def test_from_3p_is_point_order_independent():
    p1 = (3.0, 3.0)
    p2 = (5.0, 7.0)
    p3 = (12.0, 5.0)
    expected = ConstructionCircle.from_3p(p1, p2, p3)
    for points in ((p2, p3, p1), (p3, p1, p2)):
        circle = ConstructionCircle.from_3p(*points)
        assert circle.center.isclose(expected.center, abs_tol=1e-9)
        assert isclose(circle.radius, expected.radius, abs_tol=1e-9)


def test_from_3p_large_coordinates():
    circle = ConstructionCircle.from_3p(
        (1_000_000.0, 1_000_000.0),
        (1_000_001.0, 1_000_000.0),
        (1_000_000.0, 1_000_001.0),
    )
    assert circle.center.isclose((1_000_000.5, 1_000_000.5), abs_tol=1e-6)
    assert isclose(circle.radius, math.sqrt(0.5), abs_tol=1e-9)


def test_intersect_ray_near_tangent_inside_tolerance():
    circle = ConstructionCircle((0, 0), 2.0)
    ray = ConstructionRay((-3.0, 2.0 - 5e-11), angle=0)
    points = circle.intersect_ray(ray, abs_tol=1e-10)
    assert len(points) == 1
    assert isclose(points[0].distance(circle.center), 2.0, abs_tol=1e-12)


def test_intersect_ray_near_tangent_outside_tolerance():
    circle = ConstructionCircle((0, 0), 2.0)
    ray = ConstructionRay((-3.0, 2.0 + 5e-11), angle=0)
    points = circle.intersect_ray(ray, abs_tol=1e-10)
    assert len(points) == 1
    assert isclose(points[0].distance(circle.center), 2.0, abs_tol=1e-12)


def test_intersect_ray_absolute_tolerance_not_relative():
    radius = 1e6
    circle = ConstructionCircle((0, 0), radius)
    ray = ConstructionRay((-2 * radius, radius + 5e-4), angle=0)
    assert circle.intersect_ray(ray, abs_tol=1e-10) == ()


def test_intersect_ray_zero_tolerance_requires_exact_tangent():
    circle = ConstructionCircle((0, 0), 2.0)
    inside_ray = ConstructionRay((-3.0, 2.0 - 5e-11), angle=0)
    points = circle.intersect_ray(inside_ray, abs_tol=0.0)
    assert len(points) == 2
    for point in points:
        assert isclose(point.distance(circle.center), 2.0, abs_tol=1e-12)
    outside_ray = ConstructionRay((-3.0, 2.0 + 5e-11), angle=0)
    assert circle.intersect_ray(outside_ray, abs_tol=0.0) == ()
    tangent_ray = ConstructionRay((-3.0, 2.0), angle=0)
    points = circle.intersect_ray(tangent_ray, abs_tol=0.0)
    assert len(points) == 1
    assert points[0].isclose((0, 2), abs_tol=1e-12)


def test_intersect_ray_through_center_large_coordinates():
    center = Vec2(1e6, 2e6)
    circle = ConstructionCircle(center, 5.0)
    ray = ConstructionRay(center, angle=math.radians(89.999999999))
    points = circle.intersect_ray(ray)
    assert len(points) == 2
    for point in points:
        assert isclose(point.distance(center), 5.0, abs_tol=1e-9)


def test_intersect_circle_external_tangent_within_tolerance():
    circle1 = ConstructionCircle((0, 0), 3.0)
    circle2 = ConstructionCircle((6.0 + 5e-11, 0), 3.0)
    points = circle1.intersect_circle(circle2, abs_tol=1e-10)
    assert len(points) == 1
    assert points[0].isclose((3, 0), abs_tol=1e-9)


def test_intersect_circle_internal_tangent_within_tolerance():
    circle1 = ConstructionCircle((0, 0), 5.0)
    circle2 = ConstructionCircle((4.0 - 5e-11, 0), 1.0)
    points = circle1.intersect_circle(circle2, abs_tol=1e-10)
    assert len(points) == 1
    assert points[0].isclose((5, 0), abs_tol=1e-9)


def test_intersect_circle_absolute_tolerance_not_relative():
    radius = 1e6
    c1 = ConstructionCircle((0, 0), radius)
    c2 = ConstructionCircle((2 * radius + 1e-5, 0), radius)
    assert c1.intersect_circle(c2, abs_tol=1e-10) == ()


def test_intersect_circle_internal_absolute_tolerance_not_relative():
    radius = 1e6
    c1 = ConstructionCircle((0, 0), radius)
    c2 = ConstructionCircle((radius / 2 - 1e-5, 0), radius / 2)
    assert c1.intersect_circle(c2, abs_tol=1e-10) == ()


def test_intersect_circle_zero_tolerance_requires_exact_tangent():
    c1 = ConstructionCircle((0, 0), 2.0)
    inside = ConstructionCircle((4.0 - 5e-11, 0), 2.0)
    points = c1.intersect_circle(inside, abs_tol=0.0)
    assert len(points) == 2
    for point in points:
        assert isclose(point.distance(c1.center), 2.0, abs_tol=1e-12)
    outside = ConstructionCircle((4.0 + 5e-11, 0), 2.0)
    assert c1.intersect_circle(outside, abs_tol=0.0) == ()
    tangent = ConstructionCircle((4.0, 0), 2.0)
    points = c1.intersect_circle(tangent, abs_tol=0.0)
    assert len(points) == 1
    assert points[0].isclose((2, 0), abs_tol=1e-12)
    identical = ConstructionCircle((0, 0), 2.0)
    assert c1.intersect_circle(identical, abs_tol=0.0) == ()
