# Copyright (c) 2019-2026, Manfred Moitzi
# License: MIT License
import math
from itertools import permutations

import numpy as np
import pytest

from ezdxf.math import BoundingBox, BoundingBox2d, Vec2, Vec3
from ezdxf.math.bbox import extents2d, extents3d


class TestBoundingBox:
    def test_init(self):
        bbox = BoundingBox([(0, 0, 0), (10, 10, 10)])
        assert bbox.extmin == (0, 0, 0)
        assert bbox.extmax == (10, 10, 10)

        bbox = BoundingBox([(10, 10, 10), (0, 0, 0)])
        assert bbox.extmin == (0, 0, 0)
        assert bbox.extmax == (10, 10, 10)

        bbox = BoundingBox([(7, -2, 9), (-1, 8, -3)])
        assert bbox.extmin == (-1, -2, -3)
        assert bbox.extmax == (7, 8, 9)

    def test_init_none(self):
        bbox = BoundingBox()
        assert bbox.is_empty is True
        assert bbox.has_data is False

        bbox.extend([(0, 0, 0), (10, 10, 10)])
        assert bbox.size == (10, 10, 10)
        assert bbox.is_empty is False
        assert bbox.has_data is True

    def test_init_empty_list(self):
        bbox = BoundingBox([])
        assert bbox.has_data is False

    @pytest.mark.parametrize(
        "v",
        [
            [],
            [(0, 0, 0)],
            [(1, 0, 0), (2, 0, 0)],
            [(1, 1, 0), (2, 2, 0)],
            [(1, 1, 1), (1, 1, 1)],
        ],
    )
    def test_is_empty(self, v):
        """Volume is 0."""
        assert BoundingBox(v).is_empty is True

    def test_not_is_empty(self):
        """Volume is not 0."""
        assert BoundingBox([(0, 0, 0), (-1, -1, -1)]).is_empty is False

    def test_init_with_with_empty_list(self):
        assert BoundingBox([]).is_empty is True

    def test_inside(self):
        bbox = BoundingBox([(0, 0, 0), (10, 10, 10)])
        assert bbox.inside((0, 0, 0)) is True
        assert bbox.inside((-1, 0, 0)) is False
        assert bbox.inside((0, -1, 0)) is False
        assert bbox.inside((0, 0, -1)) is False

        assert bbox.inside((5, 5, 5)) is True

        assert bbox.inside((10, 10, 10)) is True
        assert bbox.inside((11, 10, 10)) is False
        assert bbox.inside((10, 11, 10)) is False
        assert bbox.inside((10, 10, 11)) is False

    def test_all_inside(self):
        bbox1 = BoundingBox([(0, 0, 0), (10, 10, 10)])
        bbox2 = BoundingBox([(1, 1, 1), (9, 9, 9)])
        empty = BoundingBox()
        assert bbox1.all_inside(bbox2) is True
        assert bbox2.all_inside(bbox1) is False
        assert bbox1.all_inside(empty) is False
        assert empty.all_inside(bbox1) is False

    def test_any_inside(self):
        bbox1 = BoundingBox([(0, 0, 0), (7, 7, 7)])
        bbox2 = BoundingBox([(1, 1, 1), (9, 9, 9)])
        empty = BoundingBox()
        assert bbox1.any_inside(bbox2) is True
        assert bbox2.any_inside(bbox1) is True
        assert bbox1.any_inside(empty) is False
        assert empty.any_inside(bbox1) is False

    def test_has_overlap_accepts_2d_bounding_box(self):
        bbox1 = BoundingBox([(0, 0, 0), (10, 10, 10)])
        bbox2 = BoundingBox2d([(1, 1), (9, 9)])  # z-axis are 0
        assert bbox1.has_overlap(bbox2) is True

    def test_has_intersection_accepts_2d_bounding_box(self):
        bbox1 = BoundingBox([(-1, -1, -1), (10, 10, 10)])
        bbox2 = BoundingBox2d([(1, 1), (9, 9)])  # z-axis are 0
        assert bbox1.has_intersection(bbox2) is True

    def test_do_intersect_and_overlap(self):
        bbox1 = BoundingBox([(0, 0, 0), (10, 10, 10)])
        bbox2 = BoundingBox([(1, 1, 1), (9, 9, 9)])
        bbox3 = BoundingBox([(-1, -1, -1), (1.001, 1.001, 1.001)])
        for a, b in permutations([bbox1, bbox2, bbox3], 2):
            assert a.has_intersection(b) is True
            assert a.has_overlap(b) is True

    def test_do_not_intersect_or_overlap(self):
        bbox1 = BoundingBox([(0, 0, 0), (3, 3, 3)])
        bbox2 = BoundingBox([(4, 4, 4), (9, 9, 9)])
        bbox3 = BoundingBox([(-2, -2, -2), (-1, -1, -1)])
        for a, b in permutations([bbox1, bbox2, bbox3], 2):
            assert a.has_intersection(b) is False
            assert a.has_overlap(b) is False

    def test_do_not_intersect_or_overlap_empty(self):
        bbox = BoundingBox([(0, 0, 0), (3, 3, 3)])
        empty = BoundingBox()
        assert bbox.has_intersection(empty) is False
        assert bbox.has_overlap(empty) is False
        assert empty.has_intersection(bbox) is False
        assert empty.has_overlap(bbox) is False
        assert empty.has_intersection(empty) is False
        assert empty.has_overlap(empty) is False

    def test_crossing_2d_boxes(self):
        # bboxes do overlap, but do not contain corner points of the other bbox
        bbox1 = BoundingBox2d([(0, 1), (3, 2)])
        bbox2 = BoundingBox2d([(1, 0), (2, 3)])
        assert bbox1.has_intersection(bbox2) is True
        assert bbox1.has_overlap(bbox2) is True

    def test_crossing_3d_boxes(self):
        # bboxes do overlap, but do not contain corner points of the other bbox
        bbox1 = BoundingBox([(0, 1, 0), (3, 2, 1)])
        bbox2 = BoundingBox([(1, 0, 0), (2, 3, 1)])
        assert bbox1.has_intersection(bbox2) is True
        assert bbox1.has_overlap(bbox2) is True

    def test_touching_2d_boxes(self):
        bbox1 = BoundingBox2d([(0, 0), (1, 1)])
        bbox2 = BoundingBox2d([(1, 1), (2, 2)])
        bbox3 = BoundingBox2d([(-1, -1), (0, 0)])
        assert bbox1.has_intersection(bbox2) is False
        assert bbox1.has_overlap(bbox2) is True
        assert bbox2.has_intersection(bbox1) is False
        assert bbox2.has_overlap(bbox1) is True
        assert bbox1.has_intersection(bbox3) is False
        assert bbox1.has_overlap(bbox3) is True
        assert bbox3.has_intersection(bbox1) is False
        assert bbox3.has_overlap(bbox1) is True

    def test_touching_3d_boxes(self):
        bbox1 = BoundingBox([(0, 0, 0), (1, 1, 1)])
        bbox2 = BoundingBox([(1, 1, 1), (2, 2, 2)])
        bbox3 = BoundingBox([(-1, -1, -1), (0, 0, 0)])
        assert bbox1.has_intersection(bbox2) is False
        assert bbox1.has_overlap(bbox2) is True
        assert bbox2.has_intersection(bbox1) is False
        assert bbox2.has_overlap(bbox1) is True
        assert bbox1.has_intersection(bbox3) is False
        assert bbox1.has_overlap(bbox3) is True
        assert bbox3.has_intersection(bbox1) is False
        assert bbox3.has_overlap(bbox1) is True

    def test_extend(self):
        bbox = BoundingBox([(0, 0, 0), (10, 10, 10)])
        bbox.extend([(5, 5, 5)])
        assert bbox.extmin == (0, 0, 0)
        assert bbox.extmax == (10, 10, 10)

        bbox.extend([(15, 16, 17)])
        assert bbox.extmin == (0, 0, 0)
        assert bbox.extmax == (15, 16, 17)

        bbox.extend([(-15, -16, -17)])
        assert bbox.extmin == (-15, -16, -17)
        assert bbox.extmax == (15, 16, 17)

    def test_extend_by_empty_list(self):
        bbox = BoundingBox([(0, 0, 0), (10, 10, 10)])
        bbox.extend([])
        assert bbox.extmin == (0, 0, 0)
        assert bbox.extmax == (10, 10, 10)

    def test_extend_by_bbox(self):
        bbox = BoundingBox([(0, 0, 0), (10, 10, 10)])
        bbox2 = BoundingBox([(5, 5, 5), (15, 16, 17)])
        bbox.extend(bbox2)
        assert bbox.extmin == (0, 0, 0)
        assert bbox.extmax == (15, 16, 17)

    def test_size(self):
        bbox = BoundingBox([(-2, -2, -2), (8, 8, 8)])
        assert bbox.size == (10, 10, 10)

    def test_center(self):
        bbox = BoundingBox([(-1, -1, -1), (9, 9, 9)])
        assert bbox.center == (4, 4, 4)

    def test_union_of_two_bounding_boxes(self):
        bbox1 = BoundingBox([(0, 0, 0), (10, 10, 10)])
        bbox2 = BoundingBox([(5, 5, 5), (15, 16, 17)])
        bbox = bbox1.union(bbox2)
        assert bbox.extmin == (0, 0, 0)
        assert bbox.extmax == (15, 16, 17)

    def test_union_bbox_with_empty_bbox(self):
        bbox1 = BoundingBox([(0, 0, 0), (10, 10, 10)])
        bbox = bbox1.union(BoundingBox())
        assert bbox.extmin == (0, 0, 0)
        assert bbox.extmax == (10, 10, 10)

    def test_union_empty_bbox_with_bbox(self):
        bbox1 = BoundingBox([(0, 0, 0), (10, 10, 10)])
        bbox = BoundingBox().union(bbox1)
        assert bbox.extmin == (0, 0, 0)
        assert bbox.extmax == (10, 10, 10)

    def test_union_empty_bounding_boxes(self):
        bbox = BoundingBox().union(BoundingBox())
        assert bbox.has_data is False
        assert bbox.is_empty is True

    def test_union_different_bounding_boxes(self):
        bbox1 = BoundingBox([(0, 0, 0), (10, 10, 10)])
        bbox2 = BoundingBox2d([(5, 5), (15, 16)])
        bbox = bbox1.union(BoundingBox(bbox2))
        assert bbox.extmin == (0, 0, 0)
        assert bbox.extmax == (15, 16, 10)

    def test_rect_vertices_for_empty_bbox_raises_value_error(self):
        with pytest.raises(ValueError):
            BoundingBox().rect_vertices()

    def test_cube_vertices_for_empty_bbox_raises_value_error(self):
        with pytest.raises(ValueError):
            BoundingBox().cube_vertices()

    def test_rect_vertices_returns_vertices_in_counter_clockwise_order(self):
        bbox = BoundingBox([(0, 0, 0), (1, 2, 3)])
        assert bbox.rect_vertices() == Vec2.tuple([(0, 0), (1, 0), (1, 2), (0, 2)])

    def test_cube_vertices_returns_vertices_in_counter_clockwise_order(self):
        bbox = BoundingBox([(0, 0, 0), (1, 2, 3)])
        assert bbox.cube_vertices() == Vec3.tuple(
            [
                (0, 0, 0),  # bottom layer
                (1, 0, 0),
                (1, 2, 0),
                (0, 2, 0),
                (0, 0, 3),  # top layer
                (1, 0, 3),
                (1, 2, 3),
                (0, 2, 3),
            ]
        )

    def test_contains_other_bounding_box(self):
        box_a = BoundingBox([(0, 0, 0), (10, 10, 10)])
        box_b = BoundingBox([(1, 1, 1), (9, 9, 9)])
        box_c = BoundingBox([(1, 1, 1), (11, 11, 11)])
        assert box_a.contains(box_b) is True
        assert box_a.contains(box_a) is True  # self contained
        assert box_b.contains(box_a) is False
        assert box_a.contains(box_c) is False

    def test_growing_empty_bounding_box_does_nothing(self):
        box = BoundingBox()
        box.grow(1)
        assert box.has_data is False

    def test_grow_bounding_box(self):
        box = BoundingBox([(0, 0, 0), (1, 1, 1)])
        box.grow(1)
        assert box.extmin.isclose((-1, -1, -1))
        assert box.extmax.isclose((2, 2, 2))

    def test_shrinking_to_zero_or_below_raises_exception(self):
        box = BoundingBox([(0, 0, 0), (1, 1, 1)])
        with pytest.raises(ValueError):
            box.grow(-0.5)

    def test_shrink_guard_does_not_use_overflowing_size(self):
        box = BoundingBox([(-1e308, -1e308, -1e308), (1e308, 1e308, 1e308)])
        with pytest.raises(ValueError, match="shrinking"):
            box.grow(-1e308)
        assert box.extmin == (-1e308, -1e308, -1e308)
        assert box.extmax == (1e308, 1e308, 1e308)

    def test_grow_rejects_non_finite_results(self):
        box = BoundingBox([(0, 0, 0), (1e308, 1e308, 1e308)])
        with pytest.raises(ValueError):
            box.grow(1e308)
        assert box.extmin == (0, 0, 0)
        assert box.extmax == (1e308, 1e308, 1e308)

    @pytest.mark.parametrize("value", [math.nan, math.inf, -math.inf])
    def test_grow_rejects_non_finite_value(self, value):
        box = BoundingBox([(0, 0, 0), (1, 1, 1)])
        with pytest.raises(ValueError):
            box.grow(value)
        assert box.extmin == (0, 0, 0)
        assert box.extmax == (1, 1, 1)

    def test_is_empty_does_not_underflow(self):
        box = BoundingBox([(0, 0, 0), (1e-200, 1e-200, 1e-200)])
        assert box.is_empty is False

    def test_center_does_not_overflow(self):
        box = BoundingBox([(-1e308, -1e308, -1e308), (1e308, 1e308, 1e308)])
        assert box.center == (0, 0, 0)

    def test_contains_empty_box_returns_false(self):
        box = BoundingBox([(0, 0, 0), (1, 1, 1)])
        assert box.contains(BoundingBox()) is False
        assert BoundingBox().contains(box) is False

    @pytest.mark.parametrize(
        "point",
        [(math.nan, 0, 0), (0, math.inf, 0), (0, 0, -math.inf)],
    )
    def test_inside_rejects_non_finite_coordinates(self, point):
        box = BoundingBox([(0, 0, 0), (1, 1, 1)])
        with pytest.raises(ValueError):
            box.inside(point)

    def test_inside_empty_box_validates_vertex(self):
        with pytest.raises(ValueError):
            BoundingBox().inside((math.nan, 0, 0))

    @pytest.mark.parametrize(
        "vertices",
        [
            [(0, 0, 0), (math.nan, 0, 0)],
            [(0, 0, 0), (math.inf, 0, 0)],
            np.array([(0, 0, 0), (np.nan, 0, 0)]),
            np.array([(0, 0, 0), (np.inf, 0, 0)]),
        ],
    )
    def test_extents3d_rejects_non_finite_coordinates(self, vertices):
        with pytest.raises(ValueError):
            extents3d(vertices)

    def test_extents3d_accepts_valid_ndarray(self):
        data = np.array([(0, 0, 0), (2, 3, 1)], dtype=np.float32)
        assert extents3d(data) == (Vec3(0, 0, 0), Vec3(2, 3, 1))

    def test_extents3d_rejects_invalid_ndarray(self):
        with pytest.raises(ValueError):
            extents3d(np.array([(0, 0, 0), (1, 1, 1)]).reshape(-1))
        with pytest.raises(ValueError):
            extents3d(np.zeros((2, 1)))
        with pytest.raises(TypeError):
            extents3d(np.array([("a", "b", "c")], dtype=object))

    def test_extents3d_rejects_invalid_point_shape(self):
        with pytest.raises(TypeError):
            extents3d([(0, 0, 0, 0)])

    def test_constructor_ignores_non_finite_vertices(self):
        assert BoundingBox([(0, 0, 0), (math.inf, 0, 0)]).has_data is False

    def test_constructor_propagates_type_error(self):
        with pytest.raises(TypeError):
            BoundingBox([(0, 0, 0, 0)])

    def test_constructor_ignores_invalid_ndarray_shape(self):
        assert BoundingBox(np.zeros((2, 1))).has_data is False

    def test_constructor_propagates_ndarray_type_error(self):
        with pytest.raises(TypeError):
            BoundingBox(np.array([("a", "b", "c")], dtype=object))

    def test_extend_rejects_non_finite_coordinates(self):
        box = BoundingBox([(0, 0, 0), (1, 1, 1)])
        with pytest.raises(ValueError):
            box.extend([(2, 2, 2), (math.inf, 0, 0)])
        assert box.extmin == (0, 0, 0)
        assert box.extmax == (1, 1, 1)

    def test_extend_generator_validation_before_mutation(self):
        box = BoundingBox([(0, 0, 0), (1, 1, 1)])
        vertices = (vertex for vertex in [(2, 2, 2), (math.nan, 0, 0)])
        with pytest.raises(ValueError):
            box.extend(vertices)
        assert box.extmin == (0, 0, 0)
        assert box.extmax == (1, 1, 1)

    def test_extend_accepts_valid_ndarray(self):
        box = BoundingBox([(0, 0, 0), (1, 1, 1)])
        box.extend(np.array([(2, 3, 4)], dtype=np.int64))
        assert box.extmin == (0, 0, 0)
        assert box.extmax == (2, 3, 4)

    def test_extend_rejects_invalid_ndarray(self):
        box = BoundingBox([(0, 0, 0), (1, 1, 1)])
        with pytest.raises(ValueError):
            box.extend(np.zeros((2, 1)))
        with pytest.raises(TypeError):
            box.extend(np.array([("a", "b", "c")], dtype=object))
        assert box.extmin == (0, 0, 0)
        assert box.extmax == (1, 1, 1)


class TestBoundingBox2d:
    def test_init(self):
        bbox = BoundingBox2d([(0, 0), (10, 10)])
        assert bbox.extmin == (0, 0)
        assert bbox.extmax == (10, 10)

        bbox = BoundingBox2d([(7, -2), (-1, 8)])
        assert bbox.extmin == (-1, -2)
        assert bbox.extmax == (7, 8)

    def test_init_with_with_empty_list(self):
        assert BoundingBox2d([]).is_empty is True

    def test_init_none(self):
        bbox = BoundingBox2d()
        assert bbox.has_data is False
        bbox.extend([(0, 0), (10, 10)])
        assert bbox.size == (10, 10)
        assert bbox.has_data is True

    @pytest.mark.parametrize(
        "v",
        [
            [],
            [(0, 0)],
            [(1, 0), (2, 0)],
            [(0, 1), (0, 2)],
            [(1, 1), (1, 1)],
        ],
    )
    def test_is_empty(self, v):
        """Area is 0."""
        assert BoundingBox2d(v).is_empty is True

    def test_not_is_empty(self):
        """Area is not 0."""
        assert BoundingBox2d([(0, 0), (-1, -1)]).is_empty is False

    def test_inside(self):
        bbox = BoundingBox2d([(0, 0), (10, 10)])
        assert bbox.inside((0, 0)) is True
        assert bbox.inside((-1, 0)) is False
        assert bbox.inside((0, -1)) is False

        assert bbox.inside((5, 5)) is True

        assert bbox.inside((10, 10)) is True
        assert bbox.inside((11, 10)) is False
        assert bbox.inside((10, 11)) is False

    def test_extend(self):
        bbox = BoundingBox2d([(0, 0), (10, 10)])
        bbox.extend([(5, 5)])
        assert bbox.extmin == (0, 0)
        assert bbox.extmax == (10, 10)

        bbox.extend([(15, 16)])
        assert bbox.extmin == (0, 0)
        assert bbox.extmax == (15, 16)

        bbox.extend([(-15, -16)])
        assert bbox.extmin == (-15, -16)
        assert bbox.extmax == (15, 16)

    def test_size(self):
        bbox = BoundingBox2d([(-2, -2), (8, 8)])
        assert bbox.size == (10, 10)

    def test_center(self):
        bbox = BoundingBox2d([(-1, -1), (9, 9)])
        assert bbox.center == (4, 4)

    def test_rect_vertices_for_empty_bbox_raises_value_error(self):
        with pytest.raises(ValueError):
            BoundingBox2d().rect_vertices()

    def test_rect_vertices_returns_vertices_in_counter_clockwise_order(self):
        bbox = BoundingBox2d([(0, 0, 0), (1, 2, 3)])
        assert bbox.rect_vertices() == Vec2.tuple([(0, 0), (1, 0), (1, 2), (0, 2)])

    def test_contains_other_bounding_box(self):
        box_a = BoundingBox2d([(0, 0), (10, 10)])
        box_b = BoundingBox2d([(1, 1), (9, 9)])
        box_c = BoundingBox2d([(1, 1), (11, 11)])
        assert box_a.contains(box_b) is True
        assert box_a.contains(box_a) is True  # self contained!
        assert box_b.contains(box_a) is False
        assert box_a.contains(box_c) is False

    def test_2d_box_contains_3d_box(self):
        # casting is required since v1.2 for valid type-checking
        box_a = BoundingBox2d(
            [(0, 0), (10, 10)]
        )  # this is flat-land, z-axis does not exist
        box_b = BoundingBox([(1, 1, 1), (9, 9, 9)])
        assert box_a.contains(BoundingBox2d(box_b)) is True, "z-axis should be ignored"

    def test_3d_box_contains_2d_box(self):
        # casting is required since v1.2 for valid type-checking
        box_a = BoundingBox2d([(1, 1), (9, 9)])  # lives in the xy-plane, z-axis is 0
        box_b = BoundingBox([(0, 0, 0), (10, 10, 10)])
        assert box_b.contains(BoundingBox(box_a)) is True, "xy-plane is included"
        box_c = BoundingBox([(0, 0, 1), (10, 10, 10)])
        assert box_c.contains(BoundingBox(box_a)) is False, "xy-plane is not included"

    def test_grow_bounding_box(self):
        box = BoundingBox2d([(0, 0), (1, 1)])
        box.grow(1)
        assert box.extmin.isclose((-1, -1))
        assert box.extmax.isclose((2, 2))

    def test_has_overlap_accepts_3d_bounding_box(self):
        bbox1 = BoundingBox([(0, 0, 10), (10, 10, 10)])  # z-axis are ignored
        bbox2 = BoundingBox2d([(1, 1), (9, 9)])
        assert bbox2.has_overlap(bbox1) is True

    def test_has_intersection_accepts_3d_bounding_box(self):
        bbox1 = BoundingBox([(0, 0, 10), (10, 10, 10)])  # z-axis are ignored
        bbox2 = BoundingBox2d([(1, 1), (9, 9)])
        assert bbox2.has_intersection(bbox1) is True

    def test_shrink_guard_does_not_use_overflowing_size(self):
        box = BoundingBox2d([(-1e308, -1e308), (1e308, 1e308)])
        with pytest.raises(ValueError, match="shrinking"):
            box.grow(-1e308)
        assert box.extmin == (-1e308, -1e308)
        assert box.extmax == (1e308, 1e308)

    def test_grow_rejects_non_finite_results(self):
        box = BoundingBox2d([(0, 0), (1e308, 1e308)])
        with pytest.raises(ValueError):
            box.grow(1e308)
        assert box.extmin == (0, 0)
        assert box.extmax == (1e308, 1e308)

    @pytest.mark.parametrize("value", [math.nan, math.inf, -math.inf])
    def test_grow_rejects_non_finite_value(self, value):
        box = BoundingBox2d([(0, 0), (1, 1)])
        with pytest.raises(ValueError):
            box.grow(value)
        assert box.extmin == (0, 0)
        assert box.extmax == (1, 1)

    def test_is_empty_does_not_underflow(self):
        box = BoundingBox2d([(0, 0), (1e-200, 1e-200)])
        assert box.is_empty is False

    def test_center_does_not_overflow(self):
        box = BoundingBox2d([(-1e308, -1e308), (1e308, 1e308)])
        assert box.center == (0, 0)

    def test_contains_empty_box_returns_false(self):
        box = BoundingBox2d([(0, 0), (1, 1)])
        assert box.contains(BoundingBox2d()) is False
        assert BoundingBox2d().contains(box) is False

    @pytest.mark.parametrize("point", [(math.nan, 0), (0, math.inf)])
    def test_inside_rejects_non_finite_coordinates(self, point):
        box = BoundingBox2d([(0, 0), (1, 1)])
        with pytest.raises(ValueError):
            box.inside(point)

    def test_inside_empty_box_validates_vertex(self):
        with pytest.raises(ValueError):
            BoundingBox2d().inside((math.nan, 0))

    @pytest.mark.parametrize(
        "vertices",
        [
            [(0, 0), (math.nan, 0)],
            [(0, 0), (math.inf, 0)],
            np.array([(0, 0), (np.nan, 0)]),
            np.array([(0, 0), (np.inf, 0)]),
        ],
    )
    def test_extents2d_rejects_non_finite_coordinates(self, vertices):
        with pytest.raises(ValueError):
            extents2d(vertices)

    def test_extents2d_accepts_valid_ndarray(self):
        data = np.array([(0, 0, 99), (2, 3, 88)], dtype=np.int64)
        assert extents2d(data) == (Vec2(0, 0), Vec2(2, 3))

    def test_extents2d_rejects_invalid_ndarray(self):
        with pytest.raises(ValueError):
            extents2d(np.array([(0, 0), (1, 1)]).reshape(-1))
        with pytest.raises(ValueError):
            extents2d(np.zeros((2, 1)))
        with pytest.raises(TypeError):
            extents2d(np.array([("a", "b")], dtype=object))

    def test_extents2d_rejects_invalid_point_shape(self):
        with pytest.raises(TypeError):
            extents2d([(0,)])

    def test_constructor_ignores_non_finite_vertices(self):
        assert BoundingBox2d([(0, 0), (math.inf, 0)]).has_data is False

    def test_constructor_propagates_type_error(self):
        with pytest.raises(TypeError):
            BoundingBox2d([(0,)])

    def test_constructor_ignores_invalid_ndarray_shape(self):
        assert BoundingBox2d(np.zeros((2, 1))).has_data is False

    def test_constructor_propagates_ndarray_type_error(self):
        with pytest.raises(TypeError):
            BoundingBox2d(np.array([("a", "b")], dtype=object))

    def test_extend_rejects_non_finite_coordinates(self):
        box = BoundingBox2d([(0, 0), (1, 1)])
        with pytest.raises(ValueError):
            box.extend([(2, 2), (math.inf, 0)])
        assert box.extmin == (0, 0)
        assert box.extmax == (1, 1)

    def test_extend_generator_validation_before_mutation(self):
        box = BoundingBox2d([(0, 0), (1, 1)])
        vertices = (vertex for vertex in [(2, 2), (math.nan, 0)])
        with pytest.raises(ValueError):
            box.extend(vertices)
        assert box.extmin == (0, 0)
        assert box.extmax == (1, 1)

    def test_extend_accepts_valid_ndarray(self):
        box = BoundingBox2d([(0, 0), (1, 1)])
        box.extend(np.array([(2, 3, 99)], dtype=np.int64))
        assert box.extmin == (0, 0)
        assert box.extmax == (2, 3)

    def test_extend_rejects_invalid_ndarray(self):
        box = BoundingBox2d([(0, 0), (1, 1)])
        with pytest.raises(ValueError):
            box.extend(np.zeros((2, 1)))
        with pytest.raises(TypeError):
            box.extend(np.array([("a", "b")], dtype=object))
        assert box.extmin == (0, 0)
        assert box.extmax == (1, 1)


class Test2DIntersection:
    def test_accept_3d_box(self):
        b1 = BoundingBox2d([(1, 1), (9, 9)])
        b2 = BoundingBox([(0, 0, 10), (10, 10, 10)])  # z-axis are ignored
        b = b1.intersection(b2)
        assert b.size.isclose((8, 8))

    def test_empty_box_intersection(self):
        b = BoundingBox2d().intersection(BoundingBox2d())
        assert b.is_empty is True

    def test_no_intersection(self):
        b1 = BoundingBox2d([(0, 0), (1, 1)])
        b2 = BoundingBox2d([(2, 2), (3, 3)])
        b = b1.intersection(b2)
        assert b.is_empty is True

    def test_touches_at_one_corner(self):
        b1 = BoundingBox2d([(0, 0), (1, 1)])
        b2 = BoundingBox2d([(1, 1), (2, 2)])
        b = b1.intersection(b2)
        assert b.is_empty is True

    def test_half_intersection(self):
        b1 = BoundingBox2d([(0, 0), (2, 2)])
        b2 = BoundingBox2d([(1, 1), (3, 3)])
        b = b1.intersection(b2)
        assert b.size.isclose((1, 1))
        assert b.extmin.isclose((1, 1))
        assert b.extmax.isclose((2, 2))

    @pytest.mark.parametrize(
        "v1, v2",
        [
            ([(0, 0), (2, 2)], [(1, 1), (3, 3)]),
            ([(-1, -1), (1, 1)], [(0, 0), (2, 2)]),
            ([(-2, -2), (0, 0)], [(-3, -3), (-1, -1)]),
        ],
    )
    def test_multiple_intersections(self, v1, v2):
        b1 = BoundingBox2d(v1)
        b2 = BoundingBox2d(v2)
        b = b1.intersection(b2)
        assert b.size.isclose((1, 1))

    def test_full_intersection(self):
        b1 = BoundingBox2d([(0, 0), (2, 2)])
        b = b1.intersection(b1)
        assert b.size.isclose((2, 2))
        assert b.extmin.isclose((0, 0))
        assert b.extmax.isclose((2, 2))

    def test_smaller_inside_bigger_intersection(self):
        b1 = BoundingBox2d([(0, 0), (3, 3)])
        b2 = BoundingBox2d([(1, 1), (2, 2)])
        b = b1.intersection(b2)
        assert b.size.isclose((1, 1))
        assert b.extmin.isclose((1, 1))
        assert b.extmax.isclose((2, 2))

    def test_intersection_box_without_an_area_is_empty(self):
        b1 = BoundingBox2d([(0, 0), (0, 3)])  # has no area
        b2 = BoundingBox2d([(-1, 1), (1, 1)])  # has no area

        b = b1.intersection(b2)
        assert b.is_empty is True  # intersection has no area


class Test3DIntersection:
    def test_accept_3d_box(self):
        b1 = BoundingBox([(0, 0, -1), (10, 10, 10)])
        b2 = BoundingBox2d([(1, 1), (9, 9)])  # z-axis is 0
        b = b1.intersection(b2)
        assert b.is_empty is True  # has no volume!

    def test_empty_box_intersection(self):
        b = BoundingBox().intersection(BoundingBox())
        assert b.is_empty is True

    def test_no_intersection(self):
        b1 = BoundingBox([(0, 0, 0), (1, 1, 1)])
        b2 = BoundingBox([(2, 2, 2), (3, 3, 3)])
        b = b1.intersection(b2)
        assert b.is_empty is True

    def test_touches_at_one_corner(self):
        b1 = BoundingBox([(0, 0, 0), (1, 1, 1)])
        b2 = BoundingBox([(1, 1, 1), (2, 2, 2)])
        b = b1.intersection(b2)
        assert b.is_empty is True

    def test_half_intersection(self):
        b1 = BoundingBox([(0, 0, 0), (2, 2, 2)])
        b2 = BoundingBox([(1, 1, 1), (3, 3, 3)])
        b = b1.intersection(b2)
        assert b.size.isclose((1, 1, 1))
        assert b.extmin.isclose((1, 1, 1))
        assert b.extmax.isclose((2, 2, 2))

    @pytest.mark.parametrize(
        "v1, v2",
        [
            ([(0, 0, 0), (2, 2, 2)], [(1, 1, 1), (3, 3, 3)]),
            ([(-1, -1, -1), (1, 1, 1)], [(0, 0, 0), (2, 2, 2)]),
            ([(-2, -2, -2), (0, 0, 0)], [(-3, -3, -3), (-1, -1, -1)]),
        ],
    )
    def test_multiple_intersections(self, v1, v2):
        b1 = BoundingBox(v1)
        b2 = BoundingBox(v2)
        b = b1.intersection(b2)
        assert b.size.isclose((1, 1, 1))

    def test_full_intersection(self):
        b1 = BoundingBox([(0, 0, 0), (2, 2, 2)])
        b = b1.intersection(b1)
        assert b.size.isclose((2, 2, 2))
        assert b.extmin.isclose((0, 0, 0))
        assert b.extmax.isclose((2, 2, 2))

    def test_smaller_inside_bigger_intersection(self):
        b1 = BoundingBox([(0, 0, 0), (3, 3, 3)])
        b2 = BoundingBox([(1, 1, 1), (2, 2, 2)])
        b = b1.intersection(b2)
        assert b.size.isclose((1, 1, 1))
        assert b.extmin.isclose((1, 1, 1))
        assert b.extmax.isclose((2, 2, 2))

    def test_intersection_box_without_a_volume_is_empty(self):
        b1 = BoundingBox2d([(0, 0, 0), (0, 3, 0)])  # has no volume
        b2 = BoundingBox2d([(-1, 1, 0), (1, 1, 0)])  # has no volume
        b = b1.intersection(b2)
        assert b.is_empty is True  # intersection has no volume
