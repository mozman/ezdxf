# Copyright (c) 2026, Manfred Moitzi
# License: MIT License
from __future__ import annotations
import math
import warnings

import pytest

from ezdxf.acc import USE_C_EXT
from ezdxf.math import Vec2, BoundingBox2d, is_point_in_polygon_2d
from ezdxf.math import _construct as py_construct
from ezdxf.math.clipping import (
    ClippingRect2d,
    CohenSutherlandLineClipping2d,
    ConcaveClippingPolygon2d,
    ConvexClippingPolygon2d,
    GHPolygon,
    InvertedClippingPolygon2d,
    clip_arbitrary_polygons,
    find_closest_vertices,
    greiner_hormann,
    greiner_hormann_difference,
    greiner_hormann_intersection,
    greiner_hormann_union,
    has_collinear_edge,
    line_intersection,
    make_inverted_clipping_polygon,
    polygon_line_intersections_2d,
)

POINT_IN_POLYGON_IMPLEMENTATIONS = [pytest.param(py_construct, id="python")]
if USE_C_EXT:
    try:
        from ezdxf.acc import construct as cy_construct

        POINT_IN_POLYGON_IMPLEMENTATIONS.append(pytest.param(cy_construct, id="cython"))
    except ImportError:
        pass


def square(origin: Vec2, size: float) -> list[Vec2]:
    return [
        origin,
        origin + Vec2(size, 0),
        origin + Vec2(size, size),
        origin + Vec2(0, size),
    ]


@pytest.fixture(params=POINT_IN_POLYGON_IMPLEMENTATIONS)
def construct(request):
    return request.param


class TestValidation:
    @pytest.mark.parametrize(
        "factory",
        [
            lambda vertices: ConvexClippingPolygon2d(vertices),
            lambda vertices: ConcaveClippingPolygon2d(vertices),
        ],
    )
    def test_polygon_constructors_accept_tuples_and_reject_invalid_input(self, factory):
        clipper = factory([(0, 0), (2, 0), (2, 2), (0, 2)])
        assert clipper.is_inside(Vec2(1, 1))
        with pytest.raises(TypeError):
            factory([(0, 0), object(), (2, 2)])
        with pytest.raises(ValueError):
            factory([(0, 0), (math.nan, 0), (2, 2)])
        with pytest.raises(ValueError):
            factory([(0, 0), (math.inf, 0), (2, 2)])

    @pytest.mark.parametrize(
        "factory",
        [
            lambda **kw: ConvexClippingPolygon2d(square(Vec2(), 1), **kw),
            lambda **kw: ConcaveClippingPolygon2d(square(Vec2(), 1), **kw),
            lambda **kw: ClippingRect2d(Vec2(0, 0), Vec2(1, 1), **kw),
        ],
    )
    @pytest.mark.parametrize(
        "abs_tol",
        [math.nan, math.inf, -math.inf, -1.0, "1"],
        ids=["nan", "inf", "-inf", "negative", "string"],
    )
    def test_tolerance_validation(self, factory, abs_tol):
        if isinstance(abs_tol, str):
            with pytest.raises(TypeError):
                factory(abs_tol=abs_tol)
        else:
            with pytest.raises(ValueError):
                factory(abs_tol=abs_tol)

    @pytest.mark.parametrize(
        "factory",
        [
            lambda vertices: ConvexClippingPolygon2d(vertices),
            lambda vertices: ConcaveClippingPolygon2d(vertices),
        ],
    )
    @pytest.mark.parametrize(
        "vertices",
        [
            [],
            [(0, 0)],
            [(0, 0), (1, 0)],
            [(0, 0), (1, 0), (2, 0)],
            [(0, 0), (0, 0), (0, 0)],
        ],
        ids=["empty", "one", "two", "collinear", "duplicates"],
    )
    def test_degenerate_clipping_polygons_are_rejected(self, factory, vertices):
        with pytest.raises(ValueError):
            factory(vertices)

    def test_clipping_rect_rejects_non_finite_corners(self):
        for corner in (
            Vec2(math.nan, 0),
            Vec2(math.inf, 0),
            Vec2(0, -math.inf),
        ):
            with pytest.raises(ValueError):
                ClippingRect2d(corner, Vec2(1, 1))
        with pytest.raises(TypeError):
            ClippingRect2d((0, 0), object())  # type: ignore

    def test_clipping_rect_accepts_degenerate_rectangles(self):
        vertical = ClippingRect2d(Vec2(0, 0), Vec2(0, 1), abs_tol=0.0)
        assert vertical.clip_line(Vec2(-1, 0.5), Vec2(1, 0.5)) == (
            (Vec2(0, 0.5), Vec2(0, 0.5)),
        )
        assert vertical.clip_polygon(square(Vec2(-1, 0.25), 0.5)) == ([],)
        horizontal = ClippingRect2d(Vec2(0, 0), Vec2(1, 0), abs_tol=0.0)
        assert horizontal.clip_line(Vec2(0.5, -1), Vec2(0.5, 1)) == (
            (Vec2(0.5, 0), Vec2(0.5, 0)),
        )
        point = ClippingRect2d(Vec2(0, 0), Vec2(0, 0), abs_tol=0.0)
        assert point.clip_line(Vec2(-1, -1), Vec2(1, 1)) == ((Vec2(0, 0), Vec2(0, 0)),)

    def test_clipping_portal_accepts_collapsed_rect(self):
        from ezdxf.tools.clipping_portal import ClippingRect

        portal = ClippingRect([(0, 0), (0, 1)])
        assert portal.remove_all is True
        assert portal.clip_line(Vec2(-1, 0.5), Vec2(1, 0.5)) == tuple()

    def test_clipping_rect_accepts_swapped_corners(self):
        clipper = ClippingRect2d(Vec2(2, 2), Vec2(0, 0))
        assert clipper.is_inside(Vec2(1, 1))
        assert not clipper.is_inside(Vec2(3, 1))

    def test_clipping_rect_has_intersection_uses_tolerance(self):
        raw = ClippingRect2d(Vec2(0, 0), Vec2(2, 2))
        assert not raw.has_intersection(BoundingBox2d([(2, 0), (3, 1)]))
        clipper = ClippingRect2d(Vec2(0, 0), Vec2(2, 2), abs_tol=1.0)
        assert clipper.has_intersection(BoundingBox2d([(2.5, 0), (3, 1)]))
        assert not clipper.has_intersection(BoundingBox2d([(3.5, 0), (4, 1)]))
        with pytest.raises(TypeError):
            clipper.has_intersection(object())  # type: ignore

    def test_cohen_sutherland_validation(self):
        with pytest.raises(ValueError):
            CohenSutherlandLineClipping2d(Vec2(2, 0), Vec2(1, 1))
        with pytest.raises(ValueError):
            CohenSutherlandLineClipping2d(Vec2(0, math.nan), Vec2(1, 1))
        clipper = CohenSutherlandLineClipping2d(Vec2(0, 0), Vec2(1, 1))
        with pytest.raises(ValueError):
            clipper.clip_line(Vec2(0, 0), Vec2(math.inf, 0))
        with pytest.raises(TypeError):
            clipper.clip_line(Vec2(0, 0), object())  # type: ignore
        with pytest.raises(ValueError):
            clipper.encode(math.nan, 0)

    def test_greiner_hormann_rejects_degenerate_polygons(self):
        rect = square(Vec2(), 1)
        with pytest.raises(ValueError):
            greiner_hormann_union([], [])
        with pytest.raises(ValueError):
            greiner_hormann_union([(0, 0), (1, 0)], rect)
        with pytest.raises(ValueError):
            greiner_hormann_intersection([(0, 0), (1, 0), (2, 0)], rect)
        with pytest.raises(ValueError):
            greiner_hormann(rect, rect, "union")  # type: ignore

    def test_inverted_clipping_polygon_validation(self):
        inner = square(Vec2(1, 1), 1)
        with pytest.raises(ValueError):
            InvertedClippingPolygon2d(inner, BoundingBox2d())
        with pytest.raises(TypeError):
            InvertedClippingPolygon2d(inner, (Vec2(0, 0), Vec2(2, 2)))  # type: ignore
        with pytest.raises(ValueError):
            InvertedClippingPolygon2d(inner, BoundingBox2d([(2, 2), (4, 4)]))
        with pytest.raises(ValueError):
            InvertedClippingPolygon2d(
                [(0, 0), (1, 0), (2, 0)], BoundingBox2d([(-1, -1), (3, 3)])
            )
        with pytest.raises(ValueError):
            find_closest_vertices([], [Vec2()])
        with pytest.raises(ValueError):
            make_inverted_clipping_polygon(
                [(0, 0), (2, 0), (2, 2)], BoundingBox2d([(1, 1), (3, 3)])
            )

    def test_functions_validate_inputs(self):
        with pytest.raises(TypeError):
            has_collinear_edge([(0, 0), object(), (1, 0)], (0, 0), (1, 0))
        with pytest.raises(ValueError):
            has_collinear_edge(square(Vec2(), 1), Vec2(), Vec2(), abs_tol=math.nan)
        with pytest.raises(ValueError):
            polygon_line_intersections_2d(square(Vec2(), 1), (Vec2(),))  # type: ignore
        with pytest.raises(ValueError):
            line_intersection(Vec2(), Vec2(1, 0), Vec2(0, 1), Vec2(1, 1), tol=-1)
        with pytest.raises(ValueError):
            clip_arbitrary_polygons([], square(Vec2(), 1))


class TestAbsoluteTolerances:
    def test_far_from_origin_vertices_are_not_merged(self):
        offset = 1e12
        clipper = ConvexClippingPolygon2d(square(Vec2(offset, offset), 2.0))
        assert len(clipper._clipping_polygon) == 4
        assert clipper.is_inside(Vec2(offset + 1, offset + 1))
        assert not clipper.is_inside(Vec2(offset + 3, offset + 1))
        result = clipper.clip_polygon(square(Vec2(offset, offset), 2.0))[0]
        assert len(result) == 4

    def test_default_tolerance_does_not_offset_intersections(self):
        convex = ConvexClippingPolygon2d([(0, 0), (2, 0), (2, 2), (0, 2)])
        assert convex.clip_line(Vec2(-1, 1), Vec2(3, 1)) == ((Vec2(0, 1), Vec2(2, 1)),)
        rect = ClippingRect2d(Vec2(0, 0), Vec2(2, 2))
        assert rect.clip_line(Vec2(-1, 1), Vec2(3, 1)) == ((Vec2(0, 1), Vec2(2, 1)),)
        concave = ConcaveClippingPolygon2d([(0, 0), (2, 0), (2, 2), (0, 2)])
        assert concave.clip_line(Vec2(-1, 1), Vec2(3, 1)) == [(Vec2(0, 1), Vec2(2, 1))]

    def test_convex_tolerance_expands_half_planes(self):
        clipper = ConvexClippingPolygon2d([(0, 0), (2, 0), (2, 2), (0, 2)], abs_tol=1.0)
        assert clipper.is_inside(Vec2(-0.5, 1.0))
        assert not clipper.is_inside(Vec2(-1.5, 1.0))
        result = clipper.clip_line(Vec2(-0.5, 1), Vec2(1, 1))
        assert len(result) == 1
        assert result[0][0].isclose((-0.5, 1), abs_tol=1e-12)
        assert result[0][1].isclose((1, 1), abs_tol=1e-12)
        result = clipper.clip_line(Vec2(-0.5, 1), Vec2(-2, 1))
        assert len(result) == 1
        assert result[0][0].isclose((-0.5, 1), abs_tol=1e-12)
        assert result[0][1].isclose((-1, 1), abs_tol=1e-12)
        result = clipper.clip_line(Vec2(-1.5, 1), Vec2(1, 1))
        assert len(result) == 1
        assert result[0][0].isclose((-1, 1), abs_tol=1e-12)
        assert result[0][1].isclose((1, 1), abs_tol=1e-12)
        subject = Vec2.list([(-0.5, 0.5), (0.5, 0.5), (0.5, 1.5), (-0.5, 1.5)])
        result = clipper.clip_polygon(subject)[0]
        assert len(result) == 4
        assert set(result) == set(subject)

    def test_clipping_rect_tolerance_intersections(self):
        clipper = ClippingRect2d(Vec2(0, 0), Vec2(2, 2), abs_tol=1.0)
        assert clipper.is_inside(Vec2(-0.5, 1.0))
        result = clipper.clip_line(Vec2(-0.5, 1), Vec2(1, 1))
        assert len(result) == 1
        assert result[0][0].isclose((-0.5, 1), abs_tol=1e-12)
        assert result[0][1].isclose((1, 1), abs_tol=1e-12)
        result = clipper.clip_line(Vec2(2.9, 1), Vec2(3.5, 1))
        assert len(result) == 1
        assert result[0][0].isclose((2.9, 1), abs_tol=1e-12)
        assert result[0][1].isclose((3, 1), abs_tol=1e-12)
        result = clipper.clip_line(Vec2(2, 1), Vec2(2, 4))
        assert len(result) == 1
        assert result[0][0].isclose((2, 1), abs_tol=1e-12)
        assert result[0][1].isclose((2, 3), abs_tol=1e-12)
        polyline = clipper.clip_polyline(Vec2.list([(1, 1), (2, 2), (2, 3), (1, 3)]))
        assert len(polyline) == 1
        assert polyline[0][-1].isclose((1, 3), abs_tol=1e-12)

    def test_concave_tolerance_intersections(self):
        clipper = ConcaveClippingPolygon2d(
            [(0, 0), (2, 0), (2, 2), (0, 2)], abs_tol=1.0
        )
        result = clipper.clip_line(Vec2(-0.5, 1), Vec2(1, 1))
        assert len(result) == 1
        assert result[0][0].isclose((-0.5, 1), abs_tol=1e-12)
        assert result[0][1].isclose((1, 1), abs_tol=1e-12)
        result = clipper.clip_line(Vec2(-0.5, 1), Vec2(-2, 1))
        assert len(result) == 1
        assert result[0][0].isclose((-0.5, 1), abs_tol=1e-12)
        assert result[0][1].isclose((-1, 1), abs_tol=1e-12)
        result = clipper.clip_line(Vec2(-1.5, 1), Vec2(1, 1))
        assert len(result) == 1
        assert result[0][0].isclose((-1, 1), abs_tol=1e-12)
        assert result[0][1].isclose((1, 1), abs_tol=1e-12)
        polygon = [Vec2(0, 0), Vec2(1, 0), Vec2(1, 1)]
        assert has_collinear_edge(polygon, Vec2(0, 1e-4), Vec2(1, 1e-4), abs_tol=1e-3)
        assert not has_collinear_edge(
            polygon, Vec2(0, 1e-4), Vec2(1, 1e-4), abs_tol=1e-6
        )

    def test_concave_tolerance_closes_narrow_notch(self):
        polygon = [
            (0, 0),
            (10, 0),
            (10, 10),
            (6, 10),
            (6, 2),
            (4, 2),
            (4, 10),
            (0, 10),
        ]
        clipper = ConcaveClippingPolygon2d(polygon, abs_tol=1.1)
        assert clipper.is_inside(Vec2(5, 5))
        assert clipper.clip_line(Vec2(-1, 5), Vec2(11, 5)) == [
            (Vec2(-1, 5), Vec2(11, 5))
        ]
        larger = ConcaveClippingPolygon2d(polygon, abs_tol=2.0)
        assert larger.clip_line(Vec2(-1, 5), Vec2(11, 5)) == [
            (Vec2(-1, 5), Vec2(11, 5))
        ]

    def test_short_polygon_edges_survive_large_tolerance(self):
        polygon = [(0, 0), (10, 0), (10, 2), (2, 2), (2, 10), (0, 10)]
        clipper = ConcaveClippingPolygon2d(polygon, abs_tol=2.5)
        assert len(clipper._clipping_polygon) == 6
        assert clipper.is_inside(Vec2(1, 1))
        assert clipper.clip_line(Vec2(-1, 1), Vec2(11, 1)) == [
            (Vec2(-1, 1), Vec2(11, 1))
        ]

    def test_inverted_tolerance_closes_narrow_hole(self):
        clipper = InvertedClippingPolygon2d(
            [(1, 1), (2, 1), (2, 2), (1, 2)],
            BoundingBox2d([(0, 0), (3, 3)]),
            abs_tol=0.6,
        )
        assert clipper.clip_line(Vec2(0, 1.5), Vec2(3, 1.5)) == [
            (Vec2(0, 1.5), Vec2(3, 1.5))
        ]

    def test_convex_tolerance_huge_line_endpoints(self):
        clipper = ConvexClippingPolygon2d([(0, 0), (2, 0), (2, 2), (0, 2)], abs_tol=1.0)
        result = clipper.clip_line(Vec2(-1e308, -1e308), Vec2(1e308, 1e308))
        assert len(result) == 1
        assert result[0][0].isclose((-1, -1), abs_tol=1e-12)
        assert result[0][1].isclose((3, 3), abs_tol=1e-12)
        small = ConvexClippingPolygon2d([(0, 0), (2, 0), (2, 2), (0, 2)], abs_tol=0.1)
        result = small.clip_line(Vec2(-1e12, -1e12), Vec2(1e12, 1e12))
        assert len(result) == 1
        assert result[0][0].isclose((-0.1, -0.1), abs_tol=1e-12)
        assert result[0][1].isclose((2.1, 2.1), abs_tol=1e-12)

    def test_clipping_rect_and_convex_tolerance_consistency(self):
        convex = ConvexClippingPolygon2d([(0, 0), (2, 0), (2, 2), (0, 2)], abs_tol=0.1)
        rect = ClippingRect2d(Vec2(0, 0), Vec2(2, 2), abs_tol=0.1)
        start = Vec2(-1e12, -1e12)
        end = Vec2(1e12, 1e12)
        convex_result = convex.clip_line(start, end)
        rect_result = rect.clip_line(start, end)
        assert len(convex_result) == len(rect_result) == 1
        expected_segment = ((-0.1, -0.1), (2.1, 2.1))
        for index, expected in enumerate(expected_segment):
            assert convex_result[0][index].isclose(expected, abs_tol=1e-12)
            assert rect_result[0][index].isclose(expected, abs_tol=1e-12)

    def test_concave_tolerance_huge_line_endpoints(self):
        clipper = ConcaveClippingPolygon2d(
            [(0, 0), (2, 0), (2, 2), (0, 2)], abs_tol=1.0
        )
        for extent in (1e20, 1e200, 1e308):
            result = clipper.clip_line(Vec2(-extent, 1), Vec2(extent, 1))
            assert len(result) == 1
            assert result[0][0].isclose((-1, 1), abs_tol=1e-12)
            assert result[0][1].isclose((3, 1), abs_tol=1e-12)
        result = clipper.clip_line(Vec2(-1e308, -1e308), Vec2(1e308, 1e308))
        offset = math.sqrt(0.5)
        assert len(result) == 1
        assert result[0][0].isclose((-offset, -offset), abs_tol=1e-12)
        assert result[0][1].isclose((2 + offset, 2 + offset), abs_tol=1e-12)

    def test_inverted_tolerance_huge_line_endpoints(self):
        clipper = InvertedClippingPolygon2d(
            [(1, 1), (2, 1), (2, 2), (1, 2)],
            BoundingBox2d([(-2, -2), (4, 4)]),
            abs_tol=0.1,
        )
        for extent in (1e20, 1e200, 1e308):
            result = clipper.clip_line(Vec2(-extent, 1.5), Vec2(extent, 1.5))
            assert len(result) == 2
            assert result[0][0].isclose((-2.1, 1.5), abs_tol=1e-12)
            assert result[0][1].isclose((1.1, 1.5), abs_tol=1e-12)
            assert result[1][0].isclose((1.9, 1.5), abs_tol=1e-12)
            assert result[1][1].isclose((4.1, 1.5), abs_tol=1e-12)
        result = clipper.clip_line(Vec2(-1e308, -1e308), Vec2(1e308, 1e308))
        assert len(result) == 2
        assert result[0][0].isclose((-2.070710678, -2.070710678), abs_tol=1e-9)
        assert result[0][1].isclose((1.1, 1.1), abs_tol=1e-12)
        assert result[1][0].isclose((1.9, 1.9), abs_tol=1e-12)
        assert result[1][1].isclose((4.070710678, 4.070710678), abs_tol=1e-9)

    def test_line_intersection_tolerance_is_distance_based(self):
        s1, s2 = Vec2(0, 0), Vec2(10, 0)
        c1, c2 = Vec2(5, -2), Vec2(5, 2)
        point, us, uc = line_intersection(s1, s2, c1, c2, tol=0.6)
        assert point.isclose((5, 0))
        assert us == pytest.approx(0.5)
        assert uc == pytest.approx(0.5)
        assert line_intersection(s1, s2, c1, c2, tol=0.5)[0] is not None
        assert line_intersection(s1, s2, c1, c2, tol=2.0) == (
            None,
            0.0,
            0.0,
        )

    def test_thin_polygons_are_valid(self):
        thin = ConvexClippingPolygon2d([(0, 0), (1e10, 0), (1e10, 1e-6), (0, 1e-6)])
        assert len(thin._clipping_polygon) == 4
        assert thin.is_inside(Vec2(5e9, 5e-7))
        result = thin.clip_line(Vec2(-1, 5e-7), Vec2(2e10, 5e-7))
        assert len(result) == 1
        assert result[0][0].isclose((0, 5e-7), abs_tol=1e-9)
        assert result[0][1].isclose((1e10, 5e-7), abs_tol=1e-6)
        mixed = ConcaveClippingPolygon2d(
            [(1e-300, 0), (1e300, 0), (1e300, 1), (1e-300, 1)],
            abs_tol=0.0,
        )
        assert len(mixed._clipping_polygon) == 4
        assert mixed.is_inside(Vec2(1e299, 0.5))
        assert sum(1 for _ in GHPolygon.build([(0, 0), (1e10, 0), (1e10, 1e-6)])) == 3

    def test_extreme_mixed_scale_clipping(self):
        polygon = [(0, 0), (1e300, 0), (1e300, 1e-50), (0, 1e-50)]
        for clipper in (
            ConvexClippingPolygon2d(polygon, abs_tol=0.0),
            ConcaveClippingPolygon2d(polygon, abs_tol=0.0),
        ):
            assert not clipper.is_inside(Vec2(2e300, 5e-51))
            assert clipper.is_inside(Vec2(5e299, 5e-51))
            result = clipper.clip_line(Vec2(0, 5e-51), Vec2(1.5e300, 5e-51))
            assert len(result) == 1
            assert result[0][0].isclose((0, 5e-51), abs_tol=1e-60)
            assert result[0][1].isclose((1e300, 5e-51), rel_tol=1e-12, abs_tol=0.0)


class TestNumericStability:
    def test_convex_clipping_at_extreme_scales(self):
        with warnings.catch_warnings():
            warnings.simplefilter("error")
            for scale in (1e-200, 1e200, 1e300):
                clipper = ConvexClippingPolygon2d(square(Vec2(), scale), abs_tol=0.0)
                assert clipper.is_inside(Vec2(scale / 2, scale / 2))
                result = clipper.clip_line(
                    Vec2(-scale, -scale), Vec2(2 * scale, 2 * scale)
                )
                assert len(result) == 1
                start, end = result[0]
                assert start.isclose((0, 0), abs_tol=scale * 1e-12)
                assert end.isclose((scale, scale), rel_tol=1e-12, abs_tol=scale * 1e-12)

    def test_convex_clipping_overflowing_line(self):
        clipper = ConvexClippingPolygon2d([(0, 0), (1, 0), (1, 1), (0, 1)])
        for start, end, expected in [
            (
                Vec2(-1e308, -1e308),
                Vec2(1e308, 1e308),
                (Vec2(0, 0), Vec2(1, 1)),
            ),
            (
                Vec2(1e308, 1e308),
                Vec2(-1e308, -1e308),
                (Vec2(1, 1), Vec2(0, 0)),
            ),
        ]:
            result = clipper.clip_line(start, end)
            assert len(result) == 1
            assert result[0][0].isclose(expected[0], abs_tol=1e-12)
            assert result[0][1].isclose(expected[1], abs_tol=1e-12)

    def test_convex_polygon_clipping_duplicate_vertex(self):
        clipper = ConvexClippingPolygon2d(
            [(0, 0), (2, 0), (2, 0), (2, 2), (0, 2)], abs_tol=0.0
        )
        assert len(clipper._clipping_polygon) == 4
        result = clipper.clip_polygon(Vec2.list([(1, 1), (3, 1), (3, 3), (1, 3)]))[0]
        assert len(result) == 4

    def test_concave_and_inverted_at_far_origin_and_extreme_scales(self):
        with warnings.catch_warnings():
            warnings.simplefilter("error")
            for offset, scale in ((1e12, 1.0), (1e200, 1e185), (1e-200, 1e-200)):
                clipper = ConcaveClippingPolygon2d(
                    square(Vec2(offset, offset), scale),
                    abs_tol=scale * 1e-10,
                )
                assert clipper.is_inside(
                    Vec2(offset + scale * 0.5, offset + scale * 0.5)
                )
                result = clipper.clip_line(
                    Vec2(offset - scale, offset + scale * 0.5),
                    Vec2(offset + 2 * scale, offset + scale * 0.5),
                )
                assert len(result) == 1
                assert result[0][0].isclose(
                    (offset, offset + scale * 0.5), abs_tol=scale * 1e-6
                )
                assert result[0][1].isclose(
                    (offset + scale, offset + scale * 0.5),
                    abs_tol=scale * 1e-6,
                )

    def test_concave_extreme_line_overflow(self):
        clipper = ConcaveClippingPolygon2d([(0, 0), (1, 0), (1, 1), (0, 1)])
        result = clipper.clip_line(Vec2(-1e308, -1e308), Vec2(1e308, 1e308))
        assert len(result) == 1
        assert result[0][0].isclose((0, 0), abs_tol=1e-12)
        assert result[0][1].isclose((1, 1), abs_tol=1e-12)

    def test_cohen_sutherland_overflow_and_nan_rejection(self):
        clipper = CohenSutherlandLineClipping2d(Vec2(0, 0), Vec2(1, 1))
        result = clipper.clip_line(Vec2(-1e308, -1e308), Vec2(1e308, 1e308))
        assert result == (Vec2(0, 0), Vec2(1, 1))
        assert clipper.clip_line(Vec2(1e308, 1e308), Vec2(-1e308, -1e308)) == (
            Vec2(1, 1),
            Vec2(0, 0),
        )

    def test_cohen_sutherland_degenerate_windows(self):
        vertical = CohenSutherlandLineClipping2d(Vec2(0, 0), Vec2(0, 1))
        assert vertical.clip_line(Vec2(-1, 0.5), Vec2(1, 0.5)) == (
            Vec2(0, 0.5),
            Vec2(0, 0.5),
        )
        horizontal = CohenSutherlandLineClipping2d(Vec2(0, 0), Vec2(1, 0))
        assert horizontal.clip_line(Vec2(0.5, -1), Vec2(0.5, 1)) == (
            Vec2(0.5, 0),
            Vec2(0.5, 0),
        )
        point = CohenSutherlandLineClipping2d(Vec2(0, 0), Vec2(0, 0))
        assert point.clip_line(Vec2(-1, -1), Vec2(1, 1)) == (
            Vec2(0, 0),
            Vec2(0, 0),
        )

    def test_line_intersection_tiny_segments(self):
        scale = 1e-8
        point, us, uc = line_intersection(
            Vec2(0, 0),
            Vec2(scale, 0),
            Vec2(scale / 2, -scale),
            Vec2(scale / 2, scale),
        )
        assert point is not None
        assert point.isclose((scale / 2, 0), abs_tol=scale * 1e-12)
        assert us == pytest.approx(0.5)
        assert uc == pytest.approx(0.5)

    def test_polygon_line_intersections_extreme_scales_and_sorting(self):
        with warnings.catch_warnings():
            warnings.simplefilter("error")
            for scale in (1e-200, 1e200):
                polygon = square(Vec2(), scale)
                intersections = polygon_line_intersections_2d(
                    polygon,
                    (
                        Vec2(scale / 2, -scale),
                        Vec2(scale / 2, 2 * scale),
                    ),
                    abs_tol=scale * 1e-10,
                )
                assert len(intersections) == 2
                assert intersections[0].isclose((scale / 2, 0), abs_tol=scale * 1e-12)
                assert intersections[1].isclose(
                    (scale / 2, scale), abs_tol=scale * 1e-12
                )

    def test_find_closest_vertices_extreme_scales(self):
        assert find_closest_vertices(
            [Vec2(1e308, 1e308), Vec2(-1e308, -1e308)],
            [Vec2(1e308, 1e308)],
        ) == (0, 0)
        assert find_closest_vertices(
            [Vec2(1e-320, 0), Vec2(-1e-320, 0)],
            [Vec2(-1e-320, 0)],
        ) == (1, 0)
        assert find_closest_vertices(
            [Vec2(1e300, 0), Vec2(1e-300, 0)],
            [Vec2(1e-300, 0)],
        ) == (1, 0)

    @pytest.mark.parametrize("far", [1e12, 1e16, 1e100], ids=["1e12", "1e16", "1e100"])
    def test_endpoint_order_precision_convex_and_concave(self, far):
        polygon = [(0, 0), (4, 0), (4, 4), (0, 4)]
        far_point = Vec2(-far, -far + 2)
        near_point = Vec2(1, 3)

        def check(clipper, start_expected, end_expected):
            result = clipper.clip_line(far_point, near_point)
            assert len(result) == 1
            assert result[0][0].isclose(start_expected, abs_tol=1e-9)
            assert result[0][1].isclose(end_expected, abs_tol=1e-9)
            result = clipper.clip_line(near_point, far_point)
            assert len(result) == 1
            assert result[0][0].isclose(end_expected, abs_tol=1e-9)
            assert result[0][1].isclose(start_expected, abs_tol=1e-9)

        check(ConvexClippingPolygon2d(polygon), (0, 2), (1, 3))
        check(ConvexClippingPolygon2d(polygon, abs_tol=1.0), (-1, 1), (1, 3))
        check(ConcaveClippingPolygon2d(polygon), (0, 2), (1, 3))
        check(ConcaveClippingPolygon2d(polygon, abs_tol=1.0), (-1, 1), (1, 3))
        check(ClippingRect2d(Vec2(0, 0), Vec2(4, 4)), (0, 2), (1, 3))
        check(
            ClippingRect2d(Vec2(0, 0), Vec2(4, 4), abs_tol=1.0),
            (-1, 1),
            (1, 3),
        )

    @pytest.mark.parametrize("far", [1e12, 1e16, 1e100], ids=["1e12", "1e16", "1e100"])
    def test_endpoint_order_precision_inverted(self, far):
        far_point = Vec2(-far, -far + 2)
        near_point = Vec2(1, 3)
        inner = [(1, 1), (2, 1), (2, 2), (1, 2)]
        outer = BoundingBox2d([(-2, -2), (4, 4)])
        for abs_tol, expected_start in ((0.0, (-2, 0)), (0.1, (-2.1, -0.1))):
            clipper = InvertedClippingPolygon2d(inner, outer, abs_tol=abs_tol)
            result = clipper.clip_line(far_point, near_point)
            assert len(result) == 1
            assert result[0][0].isclose(expected_start, abs_tol=1e-9)
            assert result[0][1].isclose(near_point, abs_tol=1e-9)
            result = clipper.clip_line(near_point, far_point)
            assert len(result) == 1
            assert result[0][0].isclose(near_point, abs_tol=1e-9)
            assert result[0][1].isclose(expected_start, abs_tol=1e-9)

    @pytest.mark.parametrize("far", [1e12, 1e16, 1e100], ids=["1e12", "1e16", "1e100"])
    def test_polygon_line_intersections_endpoint_order(self, far):
        polygon = [(0, 0), (4, 0), (4, 4), (0, 4)]
        far_point = Vec2(-far, -far + 2)
        near_point = Vec2(1, 3)
        result = polygon_line_intersections_2d(polygon, (far_point, near_point))
        assert len(result) == 1
        assert result[0].isclose((0, 2), abs_tol=1e-9)
        result = polygon_line_intersections_2d(polygon, (near_point, far_point))
        assert len(result) == 1
        assert result[0].isclose((0, 2), abs_tol=1e-9)

    @pytest.mark.parametrize("far", [1e12, 1e16], ids=["1e12", "1e16"])
    def test_both_far_endpoint_offsets_diagonal(self, far):
        polygon = [(0, 0), (4, 0), (4, 4), (0, 4)]
        start = Vec2(-far, -far + 2)
        end = Vec2(far, far + 2)
        inner = [(1, 1), (2, 1), (2, 2), (1, 2)]
        outer = BoundingBox2d([(-2, -2), (4, 4)])

        def check(clipper, expected_start, expected_end):
            result = clipper.clip_line(start, end)
            assert len(result) == 1
            assert result[0][0].isclose(expected_start, abs_tol=1e-9)
            assert result[0][1].isclose(expected_end, abs_tol=1e-9)
            result = clipper.clip_line(end, start)
            assert len(result) == 1
            assert result[0][0].isclose(expected_end, abs_tol=1e-9)
            assert result[0][1].isclose(expected_start, abs_tol=1e-9)

        check(ConvexClippingPolygon2d(polygon), (0, 2), (2, 4))
        check(ConvexClippingPolygon2d(polygon, abs_tol=1.0), (-1, 1), (3, 5))
        check(ConcaveClippingPolygon2d(polygon), (0, 2), (2, 4))
        check(ConcaveClippingPolygon2d(polygon, abs_tol=1.0), (-1, 1), (3, 5))
        check(ClippingRect2d(Vec2(0, 0), Vec2(4, 4)), (0, 2), (2, 4))
        check(
            ClippingRect2d(Vec2(0, 0), Vec2(4, 4), abs_tol=1.0),
            (-1, 1),
            (3, 5),
        )
        check(InvertedClippingPolygon2d(inner, outer), (-2, 0), (2, 4))
        check(
            InvertedClippingPolygon2d(inner, outer, abs_tol=0.1),
            (-2.1, -0.1),
            (2.1, 4.1),
        )
        result = polygon_line_intersections_2d(polygon, (start, end))
        assert len(result) == 2
        assert result[0].isclose((0, 2), abs_tol=1e-9)
        assert result[1].isclose((2, 4), abs_tol=1e-9)
        result = polygon_line_intersections_2d(polygon, (end, start))
        assert len(result) == 2
        assert result[0].isclose((2, 4), abs_tol=1e-9)
        assert result[1].isclose((0, 2), abs_tol=1e-9)

    def test_both_far_endpoint_offsets_at_1e100(self):
        polygon = [(0, 0), (4, 0), (4, 4), (0, 4)]
        start = Vec2(-1e100, 1.0)
        end = Vec2(1e100, 1.0)
        inner = [(1, 1), (2, 1), (2, 2), (1, 2)]
        outer = BoundingBox2d([(-2, -2), (4, 4)])

        def check(clipper, expected_start, expected_end):
            result = clipper.clip_line(start, end)
            assert len(result) == 1
            assert result[0][0].isclose(expected_start, abs_tol=1e-9)
            assert result[0][1].isclose(expected_end, abs_tol=1e-9)
            result = clipper.clip_line(end, start)
            assert len(result) == 1
            assert result[0][0].isclose(expected_end, abs_tol=1e-9)
            assert result[0][1].isclose(expected_start, abs_tol=1e-9)

        check(ConvexClippingPolygon2d(polygon), (0, 1), (4, 1))
        check(ConvexClippingPolygon2d(polygon, abs_tol=1.0), (-1, 1), (5, 1))
        check(ConcaveClippingPolygon2d(polygon), (0, 1), (4, 1))
        check(ConcaveClippingPolygon2d(polygon, abs_tol=1.0), (-1, 1), (5, 1))
        check(
            ClippingRect2d(Vec2(0, 0), Vec2(4, 4), abs_tol=1.0),
            (-1, 1),
            (5, 1),
        )
        result = polygon_line_intersections_2d(polygon, (start, end))
        assert len(result) == 2
        assert result[0].isclose((0, 1), abs_tol=1e-9)
        assert result[1].isclose((4, 1), abs_tol=1e-9)

        horizontal_start = Vec2(-1e100, 0.5)
        horizontal_end = Vec2(1e100, 0.5)
        for clipper, expected_start, expected_end in (
            (
                InvertedClippingPolygon2d(inner, outer),
                (-2, 0.5),
                (4, 0.5),
            ),
            (
                InvertedClippingPolygon2d(inner, outer, abs_tol=0.1),
                (-2.1, 0.5),
                (4.1, 0.5),
            ),
        ):
            result = clipper.clip_line(horizontal_start, horizontal_end)
            assert len(result) == 1
            assert result[0][0].isclose(expected_start, abs_tol=1e-9)
            assert result[0][1].isclose(expected_end, abs_tol=1e-9)
            result = clipper.clip_line(horizontal_end, horizontal_start)
            assert len(result) == 1
            assert result[0][0].isclose(expected_end, abs_tol=1e-9)
            assert result[0][1].isclose(expected_start, abs_tol=1e-9)

    @pytest.mark.parametrize(
        "x_scale,y_offset",
        [
            (x_scale, y_offset)
            for x_scale in (1e20, 1e100, 1e308)
            for y_offset in (1e-10, 1e-200, 1e-300)
        ],
        ids=lambda value: f"{value:.0e}",
    )
    def test_mixed_scale_tiny_line_offsets(self, x_scale, y_offset):
        polygon = [(0, 0), (4, 0), (4, 4), (0, 4)]
        start = Vec2(-x_scale, y_offset)
        end = Vec2(x_scale, y_offset)
        inner = [(1, 1), (2, 1), (2, 2), (1, 2)]
        outer = BoundingBox2d([(-2, -2), (4, 4)])

        def check(clipper, expected_start_x, expected_end_x):
            result = clipper.clip_line(start, end)
            assert len(result) == 1
            assert math.isclose(
                result[0][0].x, expected_start_x, rel_tol=1e-12, abs_tol=1e-12
            )
            assert math.isclose(result[0][1].x, expected_end_x, abs_tol=1e-12)
            assert math.isclose(result[0][0].y, y_offset, rel_tol=1e-12, abs_tol=0.0)
            assert math.isclose(result[0][1].y, y_offset, rel_tol=1e-12, abs_tol=0.0)
            result = clipper.clip_line(end, start)
            assert len(result) == 1
            assert math.isclose(result[0][0].x, expected_end_x, abs_tol=1e-12)
            assert math.isclose(result[0][1].x, expected_start_x, abs_tol=1e-12)
            assert math.isclose(result[0][0].y, y_offset, rel_tol=1e-12, abs_tol=0.0)
            assert math.isclose(result[0][1].y, y_offset, rel_tol=1e-12, abs_tol=0.0)

        check(ConvexClippingPolygon2d(polygon), 0, 4)
        check(ConvexClippingPolygon2d(polygon, abs_tol=1.0), -1, 5)
        check(ConcaveClippingPolygon2d(polygon), 0, 4)
        check(ConcaveClippingPolygon2d(polygon, abs_tol=1.0), -1, 5)
        check(ClippingRect2d(Vec2(0, 0), Vec2(4, 4), abs_tol=1.0), -1, 5)
        check(InvertedClippingPolygon2d(inner, outer), -2, 4)
        check(InvertedClippingPolygon2d(inner, outer, abs_tol=0.1), -2.1, 4.1)
        result = polygon_line_intersections_2d(polygon, (start, end))
        assert len(result) == 2
        assert math.isclose(result[0].x, 0, abs_tol=1e-12)
        assert math.isclose(result[1].x, 4, abs_tol=1e-12)
        for point in result:
            assert math.isclose(point.y, y_offset, rel_tol=1e-12, abs_tol=0.0)

    def test_huge_span_clipping_polygons_construct(self):
        huge = [
            (-1e308, -1e308),
            (1e308, -1e308),
            (1e308, 1e308),
            (-1e308, 1e308),
        ]
        for clipper in (
            ConvexClippingPolygon2d(huge, abs_tol=0.0),
            ConcaveClippingPolygon2d(huge, abs_tol=0.0),
        ):
            assert len(clipper._clipping_polygon) == 4
        assert len(list(GHPolygon.build(huge))) == 4
        outer = BoundingBox2d([(-1.5e308, -1.5e308), (1.5e308, 1.5e308)])
        inverted = InvertedClippingPolygon2d(huge, outer, abs_tol=0.0)
        assert len(inverted._clipping_polygon) > 3

    def test_greiner_hormann_extreme_scales_and_far_origin(self):
        with warnings.catch_warnings():
            warnings.simplefilter("error")
            for scale in (1e-200, 1e200):
                r1 = Vec2.list(
                    [
                        (-scale, -scale),
                        (scale, -scale),
                        (scale, scale),
                        (-scale, scale),
                    ]
                )
                r2 = Vec2.list(
                    [
                        (0, 0),
                        (2 * scale, 0),
                        (2 * scale, 2 * scale),
                        (0, 2 * scale),
                    ]
                )
                result = greiner_hormann_union(r1, r2)
                assert len(result) == 1
                assert len(result[0]) == 9
            offset = 1e12
            r1 = Vec2.list(square(Vec2(offset - 1, offset - 1), 2))
            r2 = Vec2.list(square(Vec2(offset, offset), 2))
            result = greiner_hormann_intersection(r1, r2)
            assert len(result) == 1
            assert BoundingBox2d(result[0]).extmin.isclose((offset, offset))
            assert BoundingBox2d(result[0]).extmax.isclose((offset + 1, offset + 1))

    def test_gh_polygon_instances_are_independent(self):
        first = GHPolygon.build([(0, 0), (1, 0), (1, 1)])
        second = GHPolygon.build([(0, 0), (0, 1), (1, 1)])
        assert first.first is not second.first
        assert not hasattr(first, "max_x")
        with pytest.raises(ValueError):
            list(GHPolygon())


class TestZeroLengthAndBoundaryCases:
    def test_concave_zero_length_lines(self):
        clipper = ConcaveClippingPolygon2d([(0, 0), (2, 0), (2, 2), (0, 2)])
        assert clipper.clip_line(Vec2(1, 1), Vec2(1, 1)) == ((Vec2(1, 1), Vec2(1, 1)),)
        assert clipper.clip_line(Vec2(3, 1), Vec2(3, 1)) == tuple()
        assert clipper.clip_line(Vec2(0, 1), Vec2(0, 1)) == ((Vec2(0, 1), Vec2(0, 1)),)

    def test_inverted_zero_length_lines(self):
        clipper = InvertedClippingPolygon2d(
            [(1, 1), (2, 1), (2, 2), (1, 2)],
            BoundingBox2d([(0, 0), (3, 3)]),
        )
        assert clipper.clip_line(Vec2(0.5, 0.5), Vec2(0.5, 0.5)) == (
            (Vec2(0.5, 0.5), Vec2(0.5, 0.5)),
        )
        assert clipper.clip_line(Vec2(1.5, 1.5), Vec2(1.5, 1.5)) == tuple()

    def test_cohen_sutherland_endpoint_on_border(self):
        clipper = CohenSutherlandLineClipping2d(Vec2(0, 0), Vec2(1, 1))
        assert clipper.clip_line(Vec2(0, 0), Vec2(2, 2)) == (
            Vec2(0, 0),
            Vec2(1, 1),
        )
        assert clipper.clip_line(Vec2(0.5, 0), Vec2(0.5, 1)) == (
            Vec2(0.5, 0),
            Vec2(0.5, 1),
        )


class TestSharedPointInPolygon:
    def test_far_from_origin(self, construct):
        offset = 1e12
        polygon = square(Vec2(offset, offset), 1.0)
        assert (
            construct.is_point_in_polygon_2d(Vec2(offset + 0.5, offset + 0.5), polygon)
            == 1
        )
        assert (
            construct.is_point_in_polygon_2d(Vec2(offset + 1.5, offset + 0.5), polygon)
            == -1
        )

    def test_extreme_scales(self, construct):
        with warnings.catch_warnings():
            warnings.simplefilter("error")
            for scale in (1e-200, 1e200):
                polygon = square(Vec2(), scale)
                assert (
                    construct.is_point_in_polygon_2d(
                        Vec2(scale / 2, scale / 2), polygon, abs_tol=scale * 1e-10
                    )
                    == 1
                )
                assert (
                    construct.is_point_in_polygon_2d(
                        Vec2(2 * scale, scale / 2), polygon, abs_tol=scale * 1e-10
                    )
                    == -1
                )

    def test_closed_polygon_uses_absolute_tolerance(self, construct):
        offset = 1e12
        polygon = square(Vec2(offset, offset), 1.0)
        assert (
            construct.is_point_in_polygon_2d(Vec2(offset + 0.5, offset + 0.5), polygon)
            == 1
        )
        closed = polygon + [polygon[0]]
        assert (
            construct.is_point_in_polygon_2d(Vec2(offset + 0.5, offset + 0.5), closed)
            == 1
        )

    @pytest.mark.parametrize(
        "abs_tol",
        [math.nan, math.inf, -math.inf, -1.0],
        ids=["nan", "inf", "-inf", "negative"],
    )
    def test_rejects_invalid_tolerance(self, construct, abs_tol):
        with pytest.raises(ValueError):
            construct.is_point_in_polygon_2d(
                Vec2(0.5, 0.5), square(Vec2(), 1.0), abs_tol=abs_tol
            )
        with pytest.raises(TypeError):
            construct.is_point_in_polygon_2d(
                Vec2(0.5, 0.5), square(Vec2(), 1.0), abs_tol="1"
            )

    def test_validates_all_vertices_before_early_return(self, construct):
        polygon = [Vec2(0, 0), Vec2(1, 0), Vec2(1, 1), Vec2(math.nan, 0)]
        with pytest.raises(ValueError):
            construct.is_point_in_polygon_2d(Vec2(0, 0), polygon)
        polygon = [Vec2(0, 0), Vec2(1, 0), Vec2(1, 1), Vec2(math.inf, 0)]
        with pytest.raises(ValueError):
            construct.is_point_in_polygon_2d(Vec2(0.5, 0), polygon)
        with pytest.raises(ValueError):
            construct.is_point_in_polygon_2d(Vec2(math.nan, 0), square(Vec2(), 1.0))

    def test_matches_public_dispatch(self, construct):
        polygon = square(Vec2(), 1.0)
        assert construct.is_point_in_polygon_2d(
            Vec2(0.5, 0.5), polygon
        ) == is_point_in_polygon_2d(Vec2(0.5, 0.5), polygon)
