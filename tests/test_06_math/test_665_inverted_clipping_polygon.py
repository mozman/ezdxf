# Copyright (c) 2024, Manfred Moitzi
# License: MIT License
from __future__ import annotations
import pytest

from ezdxf.math import (
    BoundingBox2d,
    Vec2,
    area,
    has_clockwise_orientation,
    is_point_in_polygon_2d,
)
from ezdxf.math.clipping import InvertedClippingPolygon2d as ICP
from ezdxf.math.clipping import (
    find_closest_vertices,
    make_inverted_clipping_polygon,
)

# The InvertedClippingPolygon2d is based on the ConcaveClippingPolygon2d,
# so not all clipping tests are replicated here. See test_664.


@pytest.mark.parametrize(
    "extmin,extmax,expected",
    [
        [(0, 0), (1, 1), (0, 0)],
        [(8, 1), (9, 2), (1, 1)],
        [(8, 8), (9, 9), (2, 2)],
        [(1, 8), (2, 9), (3, 3)],
    ],
    ids=["lower-left", "lower-right", "upper-right", "upper-left"],
)
def test_find_closest_vertices(extmin, extmax, expected):
    outer = BoundingBox2d([(0, 0), (10, 10)]).rect_vertices()
    inner = BoundingBox2d([extmin, extmax]).rect_vertices()
    assert find_closest_vertices(inner, outer) == expected


# 9  7........6
# 8  ......3-2.
# 7  ......|.|.
# 6  ......0-1.
# 5  ..........
# 4  ..........
# 3  ..........
# 2  ..........
# 1  ..........
# 0  4........5
#    0123456789
def test_make_inverted_clipping_polygon():
    #                                4       6
    outer_boundary = BoundingBox2d([(0, 0), (9, 9)])
    #                           0       1       2       3
    inner_polygon = Vec2.list([(6, 6), (8, 6), (8, 8), (6, 8)])
    result = make_inverted_clipping_polygon(inner_polygon, outer_boundary)
    assert len(result) == 11
    # closest vertices are: 2<->6 where the the inner polygon will be connected
    # to the outer boundary
    for num, point in enumerate(
        [
            (8, 8),  # 2: start inner path at closest vertex pair
            (6, 8),  # 3: walk in counter clockwise order
            (6, 6),  # 0
            (8, 6),  # 1
            (8, 8),  # 2: close inner path
            (9, 9),  # 6: connect to outer boundary
            (9, 0),  # 5: walk in clockwise order
            (0, 0),  # 4
            (0, 9),  # 7
            (9, 9),  # 6: closer outer boundary
            (8, 8),  # 2: connect to inner polygon
        ]
    ):
        assert result[num] == point


# The connection between inner polygon and outer bounds, is created
# automatically at setup! This creates a closed concave clipping shape.
#
#    0123456789
# 9  ..........
# 8  .+------5.
# 7  .|......|.
# 6  .|.3--2.|.
# 5  .|.|..|.|.
# 4  .|.|..|.|.
# 3  .|.0--1.|.
# 2  .|/.....|.
# 1  .4------+.
# 0  ..........
#    0123456789
INNER_POLYGON = Vec2.list(
    # 0       1       2       3
    [(3, 3), (6, 3), (6, 6), (3, 6)]
)


@pytest.fixture(scope="module")
def inverted_polygon():
    #                                         4       5
    return ICP(INNER_POLYGON, BoundingBox2d([(1, 1), (8, 8)]))


#    0123456789
# 9  ..........
# 8  .+------5.
# 7  .|d....c|.
# 6  .|.3--2.|.
# 5  .|.|..|.|.
# 4  .|.|..|.|.
# 3  .|.0--1.|.
# 2  .|a....b|.
# 1  .4------+.
# 0  ..........
#    0123456789
#                           a       b       c       d
POINTS_INSIDE = Vec2.list([(2, 2), (7, 2), (7, 7), (2, 7)])

#    0123456789
# 9  g...f....e
# 8  .+------5.
# 7  .|......|.
# 6  .|.3--2.|.
# 5  .|.|..|.|.
# 4  h|.|i.|.|d
# 3  .|.0--1.|.
# 2  .|......|.
# 1  .4------+.
# 0  a...b....c
#    0123456789

POINTS_OUTSIDE = Vec2.list(
    # a       b       c       d       e       f       g       h       i
    [(0, 0), (4, 0), (9, 0), (9, 4), (9, 9), (4, 9), (0, 9), (0, 4), (4, 4)]
)


@pytest.mark.parametrize("point", POINTS_INSIDE)
def test_point_is_inside_polygon(point: Vec2, inverted_polygon: ICP):
    assert inverted_polygon.is_inside(point) is True


@pytest.mark.parametrize("point", POINTS_OUTSIDE)
def test_point_is_outside_polygon(point: Vec2, inverted_polygon: ICP):
    assert inverted_polygon.is_inside(point) is False


class TestLineClipping:
    # just test the basics to see if the implementation runs, more tests in test_664.
    def test_basic_clipping(self, inverted_polygon: ICP):
        """Does the inside/outside detection work for inverted polygons?"""
        # 5  .|.|..|.|.
        # 4  ax=x..x=xb
        # 3  .|.0--1.|.
        # 2  .|/.....|.
        # 1  .4------+.
        # 0  ..........
        #    0123456789
        result = inverted_polygon.clip_line(Vec2(0, 4), Vec2(9, 4))
        assert len(result) == 2
        l1, l2 = result
        assert l1[0].isclose((1, 4))
        assert l1[1].isclose((3, 4))
        assert l2[0].isclose((6, 4))
        assert l2[1].isclose((8, 4))

    def test_is_point_inside_inverted_polygon(self, inverted_polygon: ICP):
        polygon = inverted_polygon._clipping_polygon
        assert is_point_in_polygon_2d(Vec2(1.5, 2), polygon) == 1
        assert is_point_in_polygon_2d(Vec2(7.5, 2), polygon) == 1

    @pytest.mark.parametrize(
        "s,e,xs,xe",
        [
            [(0, 2), (9, 2), (1, 2), (8, 2)],  # outside, outside
            [(1, 2), (8, 2), (1, 2), (8, 2)],  # border, border
            [(1.5, 2), (7.5, 2), (1.5, 2), (7.5, 2)],  # inside, inside
        ],
        ids=["outside, outside", "border, border", "inside, inside"],
    )
    def test_connection_line_create_intersection_point(
        self, s, e, xs, xe, inverted_polygon: ICP
    ):
        """A line should be clipped at the diagonal connection line between 4<->0.
        There are two clipping lines 4->0 and 4<-0. The zero-length segment between the
        real segments should not be returned.

        inside, inside: #1101 <https://github.com/mozman/ezdxf/issues/1101>
        """
        # 5  .|.|..|.|.
        # 4  .|.|..|.|.
        # 3  .|.0--1.|.
        # 2  axx=====xb
        # 1  .4------+.
        # 0  ..........
        #    0123456789
        result = inverted_polygon.clip_line(Vec2(s), Vec2(e))
        assert len(result) == 2
        l1, l2 = result
        assert l1[0].isclose(xs)
        assert l1[1].isclose((2, 2))
        # zero-length segment (2, 2) -> (2, 2) is ignored or outside!
        assert l2[0].isclose((2, 2))
        assert l2[1].isclose(xe)

    def test_line_touches_vertex_at_coincident_edge(self, inverted_polygon: ICP):
        """Intersection point at coincident edge."""
        # 4  .|a|..|.|.
        # 3  .|.x--1.|.
        # 2  .|/.b...|.
        # 1  .4------+.
        # 0  ..........
        #    0123456789
        result = inverted_polygon.clip_line(Vec2(2, 4), Vec2(4, 2))
        assert len(result) == 2

        s, e = result[0]
        assert s.isclose((2, 4))
        assert e.isclose((3, 3))

        s, e = result[1]
        assert s.isclose((3, 3))
        assert e.isclose((4, 2))

    def test_line_touches_vertex_inside_inside(self, inverted_polygon: ICP):
        """No intersection point at vertex 1."""
        # 4  .|.|..|a|.
        # 3  .|.0--1.|.
        # 2  .|/..b..|.
        # 1  .4------+.
        # 0  ..........
        #    0123456789
        result = inverted_polygon.clip_line(Vec2(7, 4), Vec2(5, 2))
        assert len(result) == 1

        s, e = result[0]
        assert s.isclose((7, 4))
        assert e.isclose((5, 2))

    def test_colinear_line(self, inverted_polygon: ICP):
        """Colinear line segments are inside per definition."""
        # 5  .|.|..|.|.
        # 4  .|.|..|.|.
        # 3  ax=x==x=xb
        # 2  .|/.....|.
        # 1  .4------+.
        # 0  ..........
        #    0123456789
        result = inverted_polygon.clip_line(Vec2(0, 3), Vec2(9, 3))
        assert len(result) == 3
        l1, l2, l3 = result
        assert l1[0].isclose((1, 3))
        assert l1[1].isclose((3, 3))
        # zero-length segment (3, 3) -> (3, 3) is ignored or outside!
        assert l2[0].isclose((3, 3))
        assert l2[1].isclose((6, 3))
        assert l3[0].isclose((6, 3))
        assert l3[1].isclose((8, 3))


class TestPolygonClipping:
    # just test the basics to see if the implementation runs, more tests in test_664.
    def test_polygon_outside(self, inverted_polygon: ICP):
        # 9  ..........
        # 8  .+------5.
        # 7  .|......|.
        # 6  .|.3--2.|.
        # 5  .|.|dc|.|.
        # 4  .|.|ab|.|.
        # 3  .|.0--1.|.
        # 2  .|/.....|.
        # 1  .4------+.
        # 0  ..........
        #    0123456789

        result = inverted_polygon.clip_polygon(
            #           a       b       c       d
            Vec2.list([(4, 4), (5, 4), (5, 5), (4, 5)])
        )
        assert len(result) == 0

    def test_polygon_clipping(self, inverted_polygon: ICP):
        # 5  .|.|..|.|.
        # 4  .|.|..|.|.
        # 3  .|.0--1.|.
        # 2  .|/d--c.|.
        # 1  .4-x--x-+.
        # 0  ...a--b...
        #    0123456789

        result = inverted_polygon.clip_polygon(
            #           a       b       c       d
            Vec2.list([(3, 0), (6, 0), (6, 2), (3, 2)])
        )
        assert len(result) == 1
        clipped_polygon = result[0]
        # The clipped polygon doesn't have to be closed, future implementation may
        # change and the results of the Greiner-Horman algorithm for "edge-cases" are
        # not consistent!
        assert len(clipped_polygon) in (4, 5)
        if len(clipped_polygon) == 5:
            assert clipped_polygon[0].isclose(clipped_polygon[-1])
        bbox = BoundingBox2d(clipped_polygon)
        assert bbox.extmin.isclose((3, 1))  # lower-left clipped vertex
        assert bbox.extmax.isclose((6, 2))  # vertex c


@pytest.mark.parametrize("size", [0, 5], ids=["equal", "covering"])
def test_clip_polygon_that_covers_the_outer_bounds(size):
    outer_bounds = BoundingBox2d([(0, 0), (9, 9)])
    clipper = ICP(Vec2.list([(6, 6), (8, 6), (8, 8), (6, 8)]), outer_bounds)
    polygon = BoundingBox2d([(-size, -size), (9 + size, 9 + size)]).rect_vertices()

    result = clipper.clip_polygon(polygon)
    assert len(result) == 1
    clipped = result[0]
    # returns an open polygon like the ConcaveClippingPolygon2d
    assert not clipped[0].isclose(clipped[-1])
    # the hole is subtracted
    assert abs(area(clipped)) == pytest.approx(81 - 4)
    assert is_point_in_polygon_2d(Vec2(7, 7), clipped) == -1
    assert is_point_in_polygon_2d(Vec2(3, 3), clipped) == 1


def rect(x0, y0, x1, y1):
    return BoundingBox2d([(x0, y0), (x1, y1)]).rect_vertices()


@pytest.mark.parametrize("reverse", [False, True], ids=["ccw", "cw"])
@pytest.mark.parametrize(
    "hole",
    [(5, 5, 7, 7), (5, 5, 7, 6), (3, 2, 8, 6)],
    ids=["corner on connection line", "crosses connection line", "shares edges"],
)
def test_clip_polygon_that_contains_the_hole(hole, reverse):
    clipper = ICP(rect(*hole), BoundingBox2d([(0, 0), (9, 9)]))
    polygon = list(rect(2, 2, 8, 8))
    if reverse:
        polygon.reverse()

    result = clipper.clip_polygon(polygon)
    assert len(result) == 1
    clipped = result[0]
    assert area(clipped) == pytest.approx(36 - area(rect(*hole)))
    assert is_point_in_polygon_2d(Vec2(6, 5.5), clipped) == -1
    assert is_point_in_polygon_2d(Vec2(2.5, 7.5), clipped) == 1
    assert has_clockwise_orientation(clipped) is reverse


@pytest.mark.parametrize(
    "polygon",
    [rect(5, 5, 7, 7), rect(10, 1, 12, 3), rect(9, 1, 12, 3), []],
    ids=[
        "equal to the hole",
        "outside of the outer bounds",
        "touches the outer bounds",
        "empty",
    ],
)
def test_clip_polygon_without_a_visible_part(polygon):
    clipper = ICP(rect(5, 5, 7, 7), BoundingBox2d([(0, 0), (9, 9)]))
    assert len(clipper.clip_polygon(polygon)) == 0


def closed(vertices, offset):
    return [*vertices, vertices[0] + Vec2(offset, 0)]


@pytest.mark.parametrize("offset", [0, 1e-12], ids=["exact", "within tolerance"])
@pytest.mark.parametrize(
    "close_hole, close_polygon",
    [(True, False), (False, True), (True, True)],
    ids=["closed hole", "closed polygon", "both closed"],
)
@pytest.mark.parametrize(
    "polygon, expected_area",
    [(rect(2, 2, 8, 8), 32), (rect(5, 2, 8, 8), 14), (rect(2, 4, 6, 6), 7)],
    ids=["contains the hole", "contains the hole, shares an edge", "overlaps the hole"],
)
def test_clip_polygon_with_closed_input(
    polygon, expected_area, close_hole, close_polygon, offset
):
    hole = rect(5, 5, 7, 7)
    if close_hole:
        hole = closed(hole, offset)
    if close_polygon:
        polygon = closed(polygon, offset)
    result = ICP(hole, BoundingBox2d([(0, 0), (9, 9)])).clip_polygon(polygon)
    assert len(result) == 1
    assert area(result[0]) == pytest.approx(expected_area)


@pytest.mark.xfail(
    strict=True,
    reason="The Greiner-Hormann algorithm does not support shared edges.",
)
def test_clip_polygon_that_overlaps_the_hole_and_shares_an_edge_line():
    clipper = ICP(rect(5, 5, 7, 7), BoundingBox2d([(0, 0), (9, 9)]))
    result = clipper.clip_polygon(rect(4, 5, 6, 6))
    # the right half of the polygon is inside the hole
    assert sum(area(p) for p in result) == pytest.approx(1)


def test_hole_fills_a_notch_of_the_polygon():
    clipper = ICP(rect(3, 4, 6, 8), BoundingBox2d([(0, 0), (9, 9)]))
    polygon = Vec2.list(
        [(2, 2), (8, 2), (8, 8), (6, 8), (6, 4), (3, 4), (3, 8), (2, 8)]
    )
    result = clipper.clip_polygon(polygon)
    assert len(result) == 1
    assert area(result[0]) == pytest.approx(area(polygon))


@pytest.mark.parametrize("reverse", [False, True], ids=["ccw", "cw"])
def test_clipped_parts_keep_the_orientation_of_the_polygon(reverse):
    clipper = ICP(rect(4, 1, 6, 8), BoundingBox2d([(0, 0), (9, 9)]))
    polygon = list(rect(2, 3, 8, 5))
    if reverse:
        polygon.reverse()
    result = clipper.clip_polygon(polygon)
    assert len(result) == 2
    assert all(has_clockwise_orientation(p) is reverse for p in result)


def test_polygon_and_hole_reach_the_same_side_of_the_outer_bounds():
    # The polygon crosses the right side of the bounds and the hole touches this side.
    clipper = ICP(rect(7, 1, 9, 5), BoundingBox2d([(0, 0), (9, 9)]))
    result = clipper.clip_polygon(rect(3, 3, 12, 7))
    assert len(result) == 1
    assert area(result[0]) == pytest.approx(24 - 4)


if __name__ == "__main__":
    pytest.main([__file__])
