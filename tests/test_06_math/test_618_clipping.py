#  Copyright (c) 2021-2024, Manfred Moitzi
#  License: MIT License
from __future__ import annotations
import math
import pytest
from ezdxf.math import Vec2, BoundingBox2d
from ezdxf.math.clipping import (
    CohenSutherlandLineClipping2d,
    ConvexClippingPolygon2d,
    ClippingRect2d,
    Clipping,
)
from ezdxf.render.forms import circle


class CheckedClipper(CohenSutherlandLineClipping2d):
    """Fail the test if clipping loops at a corner."""

    def __init__(self, w_min: Vec2, w_max: Vec2) -> None:
        super().__init__(w_min, w_max)
        self.calls = 0

    def encode(self, x: float, y: float) -> int:
        self.calls += 1
        # Two endpoints and at most one intersection per rectangle edge.
        assert self.calls <= 6, "clipping did not converge"
        return super().encode(x, y)


@pytest.mark.parametrize("start, end", [(1, 0), (0, 1)])
def test_clip_diagonal_through_opposite_corners(start, end):
    lower = Vec2(0.1, 0.1)
    upper = Vec2(0.5, 0.5)
    clipper = CheckedClipper(lower, upper)
    a, b = clipper.clip_line(Vec2(start, start), Vec2(end, end))
    first, last = (lower, upper) if start < end else (upper, lower)
    assert a.isclose(first)
    assert b.isclose(last)
    assert all(0.1 <= v.x <= 0.5 and 0.1 <= v.y <= 0.5 for v in (a, b))


@pytest.mark.parametrize("lower", [Vec2(1e-18, 0), Vec2(0, 1e-18)])
def test_clip_line_near_origin(lower):
    clipper = CheckedClipper(lower, Vec2(1, 1))
    start = Vec2(0.1, 0.1)
    a, b = clipper.clip_line(start, Vec2(0, 0))
    assert a == start
    assert b.x >= lower.x and b.y >= lower.y
    assert b.isclose((1e-18, 1e-18), abs_tol=0.0)


def test_clip_line_touching_corner():
    corner = Vec2(0.125, 0.125)
    clipper = CheckedClipper(corner, Vec2(1, 1))
    assert clipper.clip_line(Vec2(0.25, 0), Vec2(0, 0.25)) == (corner, corner)


def test_clip_line_missing_corner():
    clipper = CheckedClipper(Vec2(0.125, 0.125), Vec2(1, 1))
    offset = math.nextafter(0.25, 0)
    assert not clipper.clip_line(Vec2(offset, 0), Vec2(0, offset))


def test_clip_line_with_overflowing_product():
    end = Vec2(1e200, 1e200)
    clipper = CheckedClipper(Vec2(0, 0), end)
    assert clipper.clip_line(Vec2(-1e200, 0), end) == (Vec2(0, 5e199), end)


class TestClipSingleLineAtConvexBoundary:
    @pytest.fixture(scope="class", params=["polygon", "rect"])
    @classmethod
    def clipper(cls, request):
        if request.param == "polygon":
            return ConvexClippingPolygon2d(
                Vec2.list([(0, 0), (2, 0), (2, 2), (0, 2)]), abs_tol=0.0
            )
        else:
            return ClippingRect2d(Vec2(0, 0), Vec2(2, 2), abs_tol=0.0)

    def test_no_clipping(self, clipper):
        assert len(clipper.clip_line(Vec2(-1, 3), Vec2(3, 3))) == 0  # above
        assert len(clipper.clip_line(Vec2(-1, -1), Vec2(3, -1))) == 0  # below
        assert len(clipper.clip_line(Vec2(-1, 0), Vec2(-1, 2))) == 0  # left
        assert len(clipper.clip_line(Vec2(3, 0), Vec2(3, 2))) == 0  # right

    def test_regular_clip_inside_outside(self, clipper: Clipping):
        s, e = clipper.clip_line(Vec2(1, 1), Vec2(3, 1))[0]
        assert s.isclose((1, 1))
        assert e.isclose((2, 1))

    def test_regular_clip_outside_inside(self, clipper: Clipping):
        s, e = clipper.clip_line(Vec2(3, 1), Vec2(1, 1))[0]
        assert s.isclose((2, 1))
        assert e.isclose((1, 1))

    def test_crossing_horizontal_left_to_right(self, clipper: Clipping):
        s, e = clipper.clip_line(Vec2(-1, 1), Vec2(3, 1))[0]
        assert s.isclose((0, 1))
        assert e.isclose((2, 1))

    def test_crossing_horizontal_right_to_left(self, clipper: Clipping):
        s, e = clipper.clip_line(Vec2(3, 1), Vec2(-1, 1))[0]
        assert s.isclose((2, 1))
        assert e.isclose((0, 1))

    def test_crossing_vertical(self, clipper: Clipping):
        s, e = clipper.clip_line(Vec2(1, -1), Vec2(1, 3))[0]
        assert s.isclose((1, 0))
        assert e.isclose((1, 2))

    def test_crossing_diagonal(self, clipper: Clipping):
        s, e = clipper.clip_line(Vec2(-1, 0), Vec2(2, 3))[0]
        assert s.isclose((0, 1))
        assert e.isclose((1, 2))

    def test_crossing_diagonal_edge_to_edge(self, clipper: Clipping):
        s, e = clipper.clip_line(Vec2(0, 0), Vec2(2, 2))[0]
        assert s.isclose((0, 0))
        assert e.isclose((2, 2))

    @pytest.mark.parametrize("y", [0, 2], ids=["bottom", "top"])
    def test_colinear_horizontal_edge(self, clipper: Clipping, y: int):
        s, e = clipper.clip_line(Vec2(-1, y), Vec2(3, y))[0]
        assert s.isclose((0, y))
        assert e.isclose((2, y))

    @pytest.mark.parametrize("x", [0, 2], ids=["left", "right"])
    def test_colinear_vertical_edge(self, clipper: Clipping, x: int):
        s, e = clipper.clip_line(Vec2(x, -1), Vec2(x, 3))[0]
        assert s.isclose((x, 0))
        assert e.isclose((x, 2))


class TestClipPolylineAtConvexBoundary:
    @pytest.fixture(scope="class", params=["polygon", "rect"])
    @classmethod
    def clipper(cls, request):
        if request.param == "polygon":
            return ConvexClippingPolygon2d(
                Vec2.list([(0, 0), (8, 0), (8, 2), (0, 2)]), abs_tol=0.0
            )
        else:
            return ClippingRect2d(Vec2(0, 0), Vec2(8, 2), abs_tol=0.0)

    def test_crossing_zigzag(self, clipper: Clipping):
        p0, p1 = clipper.clip_polyline(Vec2.list([(0, -1), (4, 3), (8, -1)]))
        assert p0[0].isclose((1, 0))
        assert p0[1].isclose((3, 2))
        assert p1[0].isclose((5, 2))
        assert p1[1].isclose((7, 0))

    def test_closed_rectangle(self):
        # 9  ...+--f...
        # 8  .d-x==x-c.
        # 7  .|.|..|.|.
        # 6  .|.|..|.|.
        # 5  .|.|..|.|.
        # 4  .|.|..|.|.
        # 3  .|.|..|.|.
        # 2  .|.|..|.|.
        # 1  .a-x==x-b.
        # 0  ...e--+...
        #    0123456789
        #                  a       b       c       d       a
        rect = Vec2.list([(1, 1), (8, 1), (8, 8), (1, 8), (1, 1)])
        #                             e           f
        clipper = ClippingRect2d(Vec2(3, 0), Vec2(6, 9))
        result = clipper.clip_polyline(rect)
        assert len(result) == 2

        bbox = BoundingBox2d(result[0])
        assert bbox.extmin.isclose((3, 1))
        assert bbox.extmax.isclose((6, 1))

        bbox = BoundingBox2d(result[1])
        assert bbox.extmin.isclose((3, 8))
        assert bbox.extmax.isclose((6, 8))


class TestClipPolygonAtConvexBoundary:
    @pytest.fixture(scope="class", params=["polygon", "rect"])
    @classmethod
    def clipper(cls, request):
        if request.param == "polygon":
            return ConvexClippingPolygon2d(
                Vec2.list([(-1, -1), (1, -1), (1, 1), (-1, 1)]), abs_tol=0.0
            )
        else:
            return ClippingRect2d(Vec2(-1, -1), Vec2(1, 1), abs_tol=0.0)

    @pytest.fixture
    def rect(self):
        return Vec2.list([(-1, -1), (1, -1), (1, 1), (-1, 1)])

    @pytest.fixture
    def overlapping(self):  # overlapping
        return Vec2.list([(0, 0), (2, 0), (2, 2), (0, 2)])

    @pytest.fixture
    def inside(self):  # complete inside
        return Vec2.list([(0, 0), (0.5, 0), (0.5, 0.5), (0, 0.5)])

    @pytest.fixture
    def outside(self):  # complete outside
        return Vec2.list([(1, 1), (2, 1), (2, 2), (1, 2)])

    def test_subject_do_overlap_clipping_rect(
        self, clipper: Clipping, overlapping: list[Vec2]
    ):
        result = clipper.clip_polygon(overlapping)[0]
        assert len(result) == 4
        assert Vec2(0, 0) in result
        assert Vec2(1, 0) in result
        assert Vec2(1, 1) in result
        assert Vec2(0, 1) in result

    def test_subject_is_inside_rect(self, clipper: Clipping, inside: list[Vec2]):
        result = clipper.clip_polygon(inside)[0]
        assert len(result) == 4
        for v in inside:
            assert any(r.isclose(v) for r in result) is True

    def test_clockwise_oriented_clipping_rect(
        self, rect: list[Vec2], inside: list[Vec2]
    ):
        rect.reverse()
        clipper = ConvexClippingPolygon2d(rect)
        result = clipper.clip_polygon(inside)[0]
        assert len(result) == 4
        for v in inside:
            assert any(r.isclose(v) for r in result) is True

    def test_subject_is_outside_rect(self, clipper: Clipping, outside: list[Vec2]):
        result = clipper.clip_polygon(outside)[0]
        assert len(result) == 0

    def test_circle_outside_rect(self, clipper: Clipping, rect: list[Vec2]):
        c = Vec2.list(circle(16, 3))
        result = clipper.clip_polygon(c)[0]
        assert len(result) == 4
        for v in rect:
            assert any(r.isclose(v) for r in result) is True

    def test_circle_inside_rect(self, clipper: Clipping):
        c = Vec2.list(circle(16, 0.7))
        result = clipper.clip_polygon(c)[0]
        assert len(result) == 16
        for v in c:
            assert any(r.isclose(v) for r in result) is True

    def test_rect_outside_circle(self, rect: list[Vec2]):
        c = Vec2.list(circle(16, 0.7))
        clipper = ConvexClippingPolygon2d(c)
        result = clipper.clip_polygon(rect)[0]
        assert len(result) == 16
        for v in c:
            assert any(r.isclose(v) for r in result) is True

    def test_rect_inside_circle(self, rect: list[Vec2]):
        c = Vec2.list(circle(16, 3))
        clipper = ConvexClippingPolygon2d(c)
        result = clipper.clip_polygon(rect)[0]
        assert len(result) == 4
        for v in rect:
            assert any(r.isclose(v) for r in result) is True


def test_imprecisions_in_edge_intersection():
    clipper = ConvexClippingPolygon2d(
        [
            Vec2(8.000000000000455, 9.000000000000165),
            Vec2(15.000000000000887, 9.000000000000165),
            Vec2(15.000000000000887, 11.000000000000834),
            Vec2(8.000000000000455, 11.000000000000834),
        ]
    )
    polygon = [
        Vec2(8.000000000000435, 9.000000000000169),
        Vec2(15.000000000000874, 9.000000000000169),
        Vec2(15.000000000000895, 11.00000000000084),
        Vec2(8.000000000000464, 11.00000000000084),
        Vec2(8.000000000000435, 9.000000000000377),
        Vec2(8.000000000000435, 9.000000000000169),
    ]
    result = clipper.clip_polygon(polygon)
    assert len(result) > 0


if __name__ == "__main__":
    pytest.main([__file__])
