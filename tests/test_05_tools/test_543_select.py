# Copyright (c) 2024, Manfred Moitzi
# License: MIT License
from __future__ import annotations
import math

import numpy as np
import pytest

import ezdxf
from ezdxf.layouts import Modelspace
from ezdxf.math import BoundingBox2d
from ezdxf import bbox, select


@pytest.fixture(scope="module")
def msp():
    doc = ezdxf.new()
    msp_ = doc.modelspace()

    msp_.add_point((0, 1))
    msp_.add_circle((0, 0), radius=5)
    msp_.add_line((-1, -1), (1, 1))
    msp_.add_lwpolyline([(-2, -2), (2, -2), (2, 2), (-2, 2)], close=True)
    return msp_


class TestBoundingBoxVsWindow:
    """The selection functions are testing only the bounding boxes of entities.

    This is a design choice: performance and simplicity over accuracy
    """

    def test_all_inside(self, msp: Modelspace):
        window = select.Window((-5, -5), (5, 5))
        selection = select.bbox_inside(window, msp)
        assert len(selection) == 4

    def test_inside_select_point(self, msp: Modelspace):
        window = select.Window((-1, 0), (1, 2))
        selection = select.bbox_inside(window, msp)
        assert len(selection) == 1
        assert selection[0].dxftype() == "POINT"

    def test_inside_select_point_and_line(self, msp: Modelspace):
        window = select.Window((-1, -1), (1, 1))
        selection = select.bbox_inside(window, msp)
        assert len(selection) == 2
        assert selection[0].dxftype() == "POINT"
        assert selection[1].dxftype() == "LINE"

    def test_outside_none(self, msp: Modelspace):
        window = select.Window((-5, -5), (5, 5))
        selection = select.bbox_outside(window, msp)
        assert len(selection) == 0

    def test_outside_all(self, msp: Modelspace):
        window = select.Window((6, 6), (7, 7))
        selection = select.bbox_outside(window, msp)
        assert len(selection) == 4

    def test_overlaps_all(self, msp: Modelspace):
        """The window just overlaps the bounding boxes of the CIRCLE and the
        LWPOLYLINE not the geometry itself.
        """
        window = select.Window((0, 0), (2, 2))
        selection = select.bbox_overlap(window, msp)
        assert len(selection) == 4

    def test_overlap_selects_touching_entities(self, msp: Modelspace):
        """The window touches just the bounding box of the CIRCLE, not the curve itself."""
        window = select.Window((5, 5), (6, 6))
        selection = select.bbox_overlap(window, msp)
        assert len(selection) == 1
        assert selection[0].dxftype() == "CIRCLE"


class TestBoundingBoxVsCircle:
    """The selection functions are testing only the bounding boxes of selection.

    This is a design choice: performance and simplicity over accuracy
    """

    def test_all_inside(self, msp: Modelspace):
        circle = select.Circle((0, 0), 10)
        selection = select.bbox_inside(circle, msp)
        assert len(selection) == 4

    def test_all_outside(self, msp: Modelspace):
        circle = select.Circle((7, 7), 1)
        selection = select.bbox_outside(circle, msp)
        assert len(selection) == 4

    def test_none_outside(self, msp: Modelspace):
        circle = select.Circle((0, 0), 1)
        selection = select.bbox_outside(circle, msp)
        assert len(selection) == 0

    def test_outside_corner_case_point(self, msp: Modelspace):
        """Bounding boxes do overlap but point is outside circle.

        point = (0, 1)
        """
        circle = select.Circle((1, 0), 1)
        selection = select.bbox_outside(circle, msp.query("POINT"))
        assert len(selection) == 1

    def test_outside_corner_case_polyline(self, msp: Modelspace):
        """All vertices are outside circle but polyline is not outside.

        xCCx
        CCCC
        CCCC
        xCCx

        polyline corners = (-2, -2) ... (2, 2)
        """
        circle = select.Circle((0, 0), 2)
        selection = select.bbox_outside(circle, msp.query("LWPOLYLINE"))
        assert len(selection) == 0

    def test_overlap_all(self, msp: Modelspace):
        circle = select.Circle((0, 0), 1)
        selection = select.bbox_overlap(circle, msp)
        assert len(selection) == 4

    def test_overlap_none(self, msp: Modelspace):
        circle = select.Circle((7, 0), 1)
        selection = select.bbox_overlap(circle, msp)
        assert len(selection) == 0

    def test_is_overlapping_point(self, msp: Modelspace):
        circle = select.Circle((0, 0), 1)
        selection = select.bbox_overlap(circle, msp.query("POINT"))
        assert len(selection) == 1

    def test_is_overlapping_line(self, msp: Modelspace):
        """Bounding boxes do overlap but circle does not intersect line.
        overlap tests are performed on the bounding box of the line!

        CC.
        C#x
        .xx

        line = (-1, -1) (1, 1)
        """
        circle = select.Circle((-1, 1), 1)
        selection = select.bbox_overlap(circle, msp.query("LINE"))
        assert len(selection) == 1


class TestBoundingBoxVsPolygon:
    """The selection functions are testing only the bounding boxes of selection.

    This is a design choice: performance and simplicity over accuracy
    """

    @pytest.mark.parametrize(
        "vertices",
        [
            [],
            [(0, 0)],
            [(0, 0), (0, 0)],
            [(0, 0), (0, 0), (0, 0)],
        ],
    )
    def test_invalid_vertex_count(self, vertices):
        with pytest.raises(ValueError):
            select.Polygon(vertices)

    def test_all_inside(self, msp: Modelspace):
        polygon = select.Polygon([(-5, -5), (5, -5), (5, 5), (-5, 5)])
        selection = select.bbox_inside(polygon, msp)
        assert len(selection) == 4

    def test_circle_not_inside(self, msp: Modelspace):
        """Bounding boxes do overlap but all corner vertices of the CIRCLE bbox are
        outside.
        """
        polygon = select.Polygon([(-2, -2), (2, -2), (2, 2), (-2, 2)])
        selection = select.bbox_inside(polygon, msp.query("CIRCLE"))
        assert len(selection) == 0

    def test_circle_is_not_inside_concave_polygon(self, msp: Modelspace):
        """Bounding box of CIRCLE is completely inside the polygon, all edge vertices
        are inside the polygon but some edges do intersect with the polygon.
        CIRCLE is not complete inside!
        """
        polygon = select.Polygon([(-10, -10), (10, -10), (10, 10), (0, 0), (-10, 10)])
        selection = select.bbox_inside(polygon, msp.query("CIRCLE"))
        assert len(selection) == 0

        selection = select.bbox_outside(polygon, msp.query("CIRCLE"))
        assert len(selection) == 0

    def test_all_outside(self, msp: Modelspace):
        polygon = select.Polygon([(6, 6), (7, 6), (7, 7), (6, 7)])
        selection = select.bbox_outside(polygon, msp)
        assert len(selection) == 4

    def test_point_is_outside(self, msp: Modelspace):
        """Bounding boxes do overlap, all corner vertices of the POINT bbox are
        outside and POINT is outside the polygon.

        point: (0, 1)
        """
        polygon = select.Polygon([(0, 0), (1, 0), (1, 1)])
        selection = select.bbox_outside(polygon, msp.query("POINT"))
        assert len(selection) == 1

    def test_line_is_not_outside(self, msp: Modelspace):
        """Bounding boxes do overlap all corner vertices of the LINE bbox are
        outside but the LINE is overlap the polygon.

        line: (-2, -2) (2, 2)
        """
        polygon = select.Polygon([(-1, -3), (1, -3), (0, 3)])
        selection = select.bbox_outside(polygon, msp.query("LINE"))
        assert len(selection) == 0

    def test_all_overlap(self, msp: Modelspace):
        """All inside is also all overlap."""
        polygon = select.Polygon([(-5, -5), (5, -5), (5, 5), (-5, 5)])
        selection = select.bbox_overlap(polygon, msp)
        assert len(selection) == 4

    def test_point_not_overlaps(self, msp: Modelspace):
        """Bounding boxes do overlap, all corner vertices of the POINT bbox are
        outside and POINT is outside the polygon.

        point: (0, 1)
        """
        polygon = select.Polygon([(0, 0), (1, 0), (1, 1)])
        selection = select.bbox_overlap(polygon, msp.query("POINT"))
        assert len(selection) == 0

    def test_line_overlaps(self, msp: Modelspace):
        """Bounding boxes do overlap, all corner vertices of the LINE bbox are
        outside and the LINE is overlap the polygon.

        line: (-2, -2) (2, 2)
        """
        polygon = select.Polygon([(-1, -3), (1, -3), (0, 3)])
        selection = select.bbox_overlap(polygon, msp.query("LINE"))
        assert len(selection) == 1

    def test_circle_overlaps(self, msp: Modelspace):
        """All corner vertices of the CIRCLE bbox are outside and CIRCLE does overlap
        with polygon.  This is different to overlap selection in CAD applications!

        circle: (0, 0) radius=5
        """
        polygon = select.Polygon([(-1, -1), (1, -1), (1, 1), (-1, 1)])
        selection = select.bbox_overlap(polygon, msp.query("CIRCLE"))
        assert len(selection) == 1

    def test_concave(self, msp: Modelspace):
        polygon = select.Polygon(
            [(-10, -10), (-10, -20), (20, -20), (20, 20), (10, 20), (10, -10)]
        )
        # ...PP
        # .O.PP
        # ...PP
        # PPPPP
        # PPPPP
        selection = select.bbox_inside(polygon, msp.query("CIRCLE"))
        assert len(selection) == 0

        selection = select.bbox_outside(polygon, msp.query("CIRCLE"))
        assert len(selection) == 1

        selection = select.bbox_overlap(polygon, msp.query("CIRCLE"))
        assert len(selection) == 0


class TestSelectionShapeValidation:
    @pytest.mark.parametrize(
        "p1, p2",
        [
            ((math.nan, 0), (1, 1)),
            ((0, 0), (math.inf, 1)),
            ((10**400, 0), (1, 1)),
        ],
    )
    def test_window_rejects_invalid_coordinates(self, p1, p2):
        with pytest.raises(ValueError):
            select.Window(p1, p2)

    @pytest.mark.parametrize("point", [("a", "b"), (1,), None])
    def test_window_rejects_invalid_point_type(self, point):
        with pytest.raises(TypeError):
            select.Window(point, (1, 1))

    @pytest.mark.parametrize(
        "center", [(math.nan, 0), (0, math.inf), (10**400, 0)]
    )
    def test_circle_rejects_invalid_center(self, center):
        with pytest.raises(ValueError):
            select.Circle(center, 1)

    @pytest.mark.parametrize(
        "radius", [math.nan, math.inf, -math.inf, -1.0, 10**400]
    )
    def test_circle_rejects_invalid_radius(self, radius):
        with pytest.raises(ValueError):
            select.Circle((0, 0), radius)

    def test_circle_rejects_overflowing_box_corners(self):
        with pytest.raises(ValueError):
            select.Circle((1e308, 0), 1e308)

    @pytest.mark.parametrize(
        "center, radius",
        [
            (("a", "b"), 1),
            ((0, 0), "1"),
            ((0, 0), None),
        ],
    )
    def test_circle_rejects_invalid_types(self, center, radius):
        with pytest.raises(TypeError):
            select.Circle(center, radius)

    def test_circle_accepts_zero_radius(self):
        circle = select.Circle((2, 3), 0)
        assert circle.is_overlapping_bbox(BoundingBox2d([(1, 2), (10, 20)]))

    @pytest.mark.parametrize(
        "vertices",
        [
            [(0, 0), (1, 0), (math.nan, 1)],
            [(0, 0), (1, 0), (math.inf, 1)],
        ],
    )
    def test_polygon_rejects_non_finite_vertices(self, vertices):
        with pytest.raises(ValueError):
            select.Polygon(vertices)

    @pytest.mark.parametrize(
        "vertices",
        [
            [(0, 0), (1, 0), ("a", "b")],
            [(0, 0), (1, 0), (1,)],
        ],
    )
    def test_polygon_rejects_invalid_point_types(self, vertices):
        with pytest.raises(TypeError):
            select.Polygon(vertices)


class TestBoundingBoxIntersectsFence:
    @pytest.mark.parametrize("vertices", [[], [(0, 0)]])
    def test_invalid_vertex_count(self, vertices, msp: Modelspace):
        with pytest.raises(ValueError):
            select.bbox_crosses_fence(vertices, msp)

    def test_invalid_vertex_type(self, msp: Modelspace):
        with pytest.raises(TypeError):
            select.bbox_crosses_fence([(0, 0), ("a", "b")], msp)

    @pytest.mark.parametrize(
        "vertices",
        [
            np.zeros((2, 1)),
            np.array([(0.0, 0.0), (np.nan, 0.0)]),
        ],
    )
    def test_invalid_ndarray(self, msp: Modelspace, vertices):
        with pytest.raises(ValueError):
            select.bbox_crosses_fence(vertices, msp)

    def test_valid_ndarray_matches_vertex_list(self, msp: Modelspace):
        vertices = [(-5, 0), (5, 0)]
        expected = select.bbox_crosses_fence(vertices, msp)
        result = select.bbox_crosses_fence(np.array(vertices, dtype=np.float64), msp)
        assert list(result) == list(expected)

    def test_invalid_vertices_rejected_before_entities_consumed(self):
        def entities():
            raise AssertionError("entity iterable was consumed")
            yield  # pragma: no cover

        with pytest.raises(ValueError):
            select.bbox_crosses_fence([(0, 0), (np.nan, 0)], entities())

    def test_overlap_all_except_point(self, msp: Modelspace):
        selection = select.bbox_crosses_fence([(-5, 0), (5, 0)], msp)
        assert len(selection) == 3

    def test_segment_interior_does_not_select_point(self, msp: Modelspace):
        """The POINT at (0, 1) lies between two fence vertices."""
        selection = select.bbox_crosses_fence([(-5, 1), (5, 1)], msp.query("POINT"))
        assert len(selection) == 0

    @pytest.mark.parametrize("x", [float("nan"), float("-inf"), float("inf")])
    def test_non_finite_fence_bounds(self, msp: Modelspace, x):
        vertices = [(0, 1), (x, 1)]
        with pytest.raises(ValueError):
            select.bbox_crosses_fence(vertices, msp.query("POINT"))

    def test_select_nothing_inside_a_closed_fence(self, msp: Modelspace):
        """A closed fence does NOT work like a polygon selection!"""
        selection = select.bbox_crosses_fence(
            [(-9, -9), (-9, 9), (9, 9), (-9, 9), (-9, -9)], msp
        )
        assert len(selection) == 0

    def test_select_by_touching_bbox_corner(self, msp: Modelspace):
        """CIRCLE is selected by fence touching the CIRCLE bbox at one corner point.
        Does not cross the curve itself!

        circle: (0, 0), radius = 5
        """
        selection = select.bbox_crosses_fence([(0, 10), (10, 0)], msp)
        assert len(selection) == 1

    def test_crosses_every_segment_of_a_long_fence(self):
        msp = ezdxf.new().modelspace()
        # Each vertical line crosses exactly one segment, including the last
        # segment and the segments at the boundaries between sections.
        lines = [msp.add_line((x + 0.5, -1), (x + 0.5, 1)) for x in range(257)]
        cache = bbox.Cache()
        bbox.extents(lines, fast=True, cache=cache)
        entities = [*reversed(lines), lines[-1]]
        vertices = ((x, 0, 100) for x in range(len(lines) + 1))
        selection = select.bbox_crosses_fence(vertices, iter(entities), cache=cache)
        assert list(selection) == entities
        assert cache.hits == len(entities)

    @pytest.mark.parametrize("repeat", [1, 100])
    def test_point_like_boxes_require_a_fence_vertex(self, repeat):
        msp = ezdxf.new().modelspace()
        at_vertex = msp.add_point((0, 0))
        on_edge = msp.add_point((1, 0))
        tiny = msp.add_line((1, -1e-14), (1, 1e-14))
        vertices = [(-2, 0)] * repeat + [(0, 0)] + [(2, 0)] * repeat
        selection = select.bbox_crosses_fence(vertices, [on_edge, tiny, at_vertex])
        assert list(selection) == [at_vertex]

    @pytest.mark.parametrize(
        "vertices",
        [
            [(0, 10), (10, 0)],  # corner contact
            [(0, 11), (11, 0)],  # overlapping boxes without contact
            [(-8, -8), (-8, 8), (8, 8), (8, -8), (-8, -8)],  # closed
            [(-6, -6), (6, 6), (6, -6), (-6, 6)],  # self-intersection
        ],
    )
    def test_duplicate_vertices_do_not_change_selection(self, msp, vertices):
        expected = select.bbox_crosses_fence(vertices, msp)
        repeated = (v for v in vertices for _ in range(100))
        assert list(select.bbox_crosses_fence(repeated, msp)) == list(expected)


def test_point_selects_all(msp: Modelspace):
    """The point is inside of all entity bounding boxes."""
    selection = select.point_in_bbox((0, 1), msp)
    assert len(selection) == 4


@pytest.mark.parametrize(
    "location", [(math.nan, 0), (0, math.inf), (10**400, 0)]
)
def test_point_in_bbox_rejects_invalid_location(location):
    with pytest.raises(ValueError):
        select.point_in_bbox(location, [])


@pytest.mark.parametrize("location", [("a", "b"), (1,), None])
def test_point_in_bbox_rejects_invalid_point_type(location):
    with pytest.raises(TypeError):
        select.point_in_bbox(location, [])


def test_point_in_bbox_validates_before_consuming_entities():
    def entities():
        raise AssertionError("entity iterable was consumed")
        yield  # pragma: no cover

    with pytest.raises(ValueError):
        select.point_in_bbox((math.nan, 0), entities())


def test_all_entities_chained_by_bounding_boxes():
    doc = ezdxf.new()
    msp = doc.modelspace()
    for x in range(10):
        msp.add_line((x, 0), (x + 1.01, 1))

    start = msp[-1]
    selected = select.bbox_chained(start, msp)
    assert len(selected) == 10


class TestPlanarSearchIndex:
    def test_circle_select_radius_1(self, msp: Modelspace):
        psi = select.PlanarSearchIndex(msp)
        result = psi.detection_point_in_circle((0, 0), 1)
        assert len(result) == 1
        assert result[0].dxftype() == "POINT"
        # CIRCLE is not selected because, none of the bounding box vertices of the
        # CIRCLE is inside the section circle

    def test_circle_select_radius_2(self, msp: Modelspace):
        psi = select.PlanarSearchIndex(msp)
        result = psi.detection_point_in_circle((0, 0), 2)
        assert len(result) == 2
        types = {e.dxftype() for e in result}
        assert "POINT" in types
        assert "LINE" in types

    def test_circle_select_all(self, msp: Modelspace):
        psi = select.PlanarSearchIndex(msp)
        result = psi.detection_point_in_circle((0, 0), 8)
        assert len(result) == 4

    def test_rect_select(self, msp: Modelspace):
        psi = select.PlanarSearchIndex(msp)
        result = psi.detection_point_in_rect((-1, -1), (1, 1))
        assert len(result) == 2
        types = {e.dxftype() for e in result}
        assert "POINT" in types
        assert "LINE" in types

    def test_rect_select_all(self, msp: Modelspace):
        psi = select.PlanarSearchIndex(msp)
        result = psi.detection_point_in_rect((-5, -5), (5, 5))
        assert len(result) == 4

    @pytest.mark.parametrize(
        "center", [(math.nan, 0), (0, math.inf), (10**400, 0)]
    )
    def test_circle_query_rejects_invalid_center(self, msp: Modelspace, center):
        psi = select.PlanarSearchIndex(msp)
        with pytest.raises(ValueError):
            psi.detection_point_in_circle(center, 1)

    @pytest.mark.parametrize("radius", [math.nan, math.inf, -1.0, 10**400])
    def test_circle_query_rejects_invalid_radius(self, msp: Modelspace, radius):
        psi = select.PlanarSearchIndex(msp)
        with pytest.raises(ValueError):
            psi.detection_point_in_circle((0, 0), radius)

    @pytest.mark.parametrize(
        "center, radius",
        [
            (("a", "b"), 1),
            ((0, 0), "1"),
            ((0, 0), None),
        ],
    )
    def test_circle_query_rejects_invalid_types(
        self, msp: Modelspace, center, radius
    ):
        psi = select.PlanarSearchIndex(msp)
        with pytest.raises(TypeError):
            psi.detection_point_in_circle(center, radius)

    def test_circle_query_accepts_zero_radius(self, msp: Modelspace):
        psi = select.PlanarSearchIndex(msp)
        result = psi.detection_point_in_circle((0, 1), 0)
        assert [e.dxftype() for e in result] == ["POINT"]

    @pytest.mark.parametrize(
        "p1, p2",
        [
            ((math.nan, 0), (1, 1)),
            ((0, 0), (1, math.inf)),
            ((10**400, 0), (1, 1)),
        ],
    )
    def test_rect_query_rejects_invalid_coordinates(
        self, msp: Modelspace, p1, p2
    ):
        psi = select.PlanarSearchIndex(msp)
        with pytest.raises(ValueError):
            psi.detection_point_in_rect(p1, p2)

    @pytest.mark.parametrize("corner", [("a", "b"), (1,), None])
    def test_rect_query_rejects_invalid_point_type(
        self, msp: Modelspace, corner
    ):
        psi = select.PlanarSearchIndex(msp)
        with pytest.raises(TypeError):
            psi.detection_point_in_rect(corner, (1, 1))


if __name__ == "__main__":
    pytest.main([__file__])
