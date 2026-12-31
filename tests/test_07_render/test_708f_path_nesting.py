#  Copyright (c) 2020, Manfred Moitzi
#  License: MIT License

from __future__ import annotations
from collections.abc import Sequence
import math
import random
import sys
from types import SimpleNamespace

import pytest
from ezdxf.math import BoundingBox2d, Vec2
from ezdxf.render.forms import square, translate
from ezdxf.path import Path, nesting, from_vertices

EXTERIOR = list(translate(square(10), (-5, -5)))
EXT1_PATH = from_vertices(EXTERIOR)
EXT2_PATH = from_vertices(translate(EXTERIOR, (11, 0)))

CENTER_HOLE1 = list(translate(square(8), (-4, -4)))
CH1_PATH = from_vertices(CENTER_HOLE1)

CENTER_HOLE2 = list(translate(square(6), (-3, -3)))
CH2_PATH = from_vertices(CENTER_HOLE2)

LEFT_HOLE = list(translate(square(2.1), (-3, -1)))
LH_PATH = from_vertices(LEFT_HOLE)

RIGHT_HOLE = list(translate(square(2.0), (3, -1)))
RH_PATH = from_vertices(RIGHT_HOLE)

DETECTION_DATA = [
    pytest.param(
        # Each polygon is a list of paths
        [EXT1_PATH],
        [[EXT1_PATH]],
        id="1 path",
    ),
    pytest.param(
        # returns the path sorted by area, and reversed if equal sized
        [EXT1_PATH, EXT2_PATH],
        [[EXT2_PATH], [EXT1_PATH]],
        id="2 separated paths",
    ),
    pytest.param(
        [CH1_PATH, EXT1_PATH], [[EXT1_PATH, [CH1_PATH]]], id="1 nested sub-path"
    ),
    pytest.param(
        [CH1_PATH, EXT1_PATH, CH2_PATH],
        [[EXT1_PATH, [CH1_PATH, [CH2_PATH]]]],
        id="2 nested sub-path",
    ),
    pytest.param(
        [RH_PATH, LH_PATH, EXT1_PATH],
        [[EXT1_PATH, [LH_PATH], [RH_PATH]]],
        id="2 separated sub-paths",
    ),
]


@pytest.mark.parametrize("paths,polygons", DETECTION_DATA)
def test_fast_bbox_detection(paths, polygons):
    assert nesting.make_polygon_structure(paths) == polygons


@pytest.mark.parametrize(
    "polygons,exp_ccw,exp_cw",
    [
        pytest.param(
            [[EXT1_PATH]],
            [EXT1_PATH],  # ccw paths
            [],  # cw paths
            id="1 polygon",
        ),
        pytest.param(
            [[EXT1_PATH], [EXT1_PATH]],
            [EXT1_PATH, EXT1_PATH],  # ccw paths
            [],  # cw paths
            id="2 polygons",
        ),
        pytest.param(
            [[EXT1_PATH, [CH1_PATH]]],
            [EXT1_PATH],  # ccw paths
            [CH1_PATH],  # cw paths
            id="1 polygon 1 nested sub-polygon",
        ),
        pytest.param(
            [[EXT1_PATH, [CH1_PATH, [CH1_PATH]]]],
            [EXT1_PATH, CH1_PATH],  # ccw paths
            [CH1_PATH],  # cw paths
            id="1 polygon 2 nested sub-polygons",
        ),
        pytest.param(
            [[EXT1_PATH, [CH1_PATH], [CH1_PATH]]],
            [EXT1_PATH],  # ccw paths
            [CH1_PATH, CH1_PATH],  # cw paths
            id="1 polygon 2 separated sub-polygons",
        ),
    ],
)
def test_winding_deconstruction(polygons, exp_ccw, exp_cw):
    ccw, cw = nesting.winding_deconstruction(polygons)
    assert ccw == exp_ccw
    assert cw == exp_cw


@pytest.mark.parametrize(
    "polygons,n",
    [
        pytest.param([[EXT1_PATH]], 1, id="1 polygon"),
        pytest.param([[EXT1_PATH], [EXT1_PATH]], 2, id="2 polygons"),
        pytest.param([[EXT1_PATH, [CH1_PATH]]], 2, id="1 polygon 1 nested sub-polygon"),
        pytest.param(
            [[EXT1_PATH, [CH1_PATH, [CH1_PATH]]]],
            3,
            id="1 polygon 2 nested sub-polygons",
        ),
        pytest.param(
            [[EXT1_PATH, [CH1_PATH], [CH1_PATH]]],
            3,
            id="1 polygon 2 separated sub-polygons",
        ),
        pytest.param(
            [[EXT1_PATH, [CH1_PATH, [CH2_PATH]], [CH1_PATH, [CH2_PATH]]]],
            5,
            id="1 polygon 2 separated nested sub-polygons",
        ),
    ],
)
def test_flatten_polygons(polygons, n):
    nlists = 0
    npaths = 0
    for path in list(nesting.flatten_polygons(polygons)):
        if isinstance(path, Path):
            npaths += 1
        elif isinstance(path, list):
            nlists += 1
        else:
            raise TypeError("?")

    assert nlists == 0
    assert npaths == n


class FakePath:
    def __init__(self, bbox):
        self._bbox = bbox

    def bbox(self):
        return self._bbox


class FakeBBox:
    def __init__(self, extmin=None, extmax=None, has_data=True):
        self.has_data = has_data
        if extmin is not None:
            self.extmin = extmin
        if extmax is not None:
            self.extmax = extmax


class SequencePath(Sequence):
    def __init__(self, bbox):
        self._bbox = bbox

    def __getitem__(self, index):
        raise IndexError(index)

    def __len__(self):
        return 0

    def bbox(self):
        return self._bbox


@pytest.mark.parametrize(
    "candidate_extents",
    [
        pytest.param([(8, 4), (12, 6)], id="center inside, right side outside"),
        pytest.param([(5, 1), (15, 3)], id="center on border, extends outside"),
        pytest.param([(-1, 4), (11, 6)], id="long box crosses both sides"),
    ],
)
def test_partial_overlap_is_not_a_hole(candidate_extents):
    exterior = FakePath(BoundingBox2d([(0, 0), (10, 10)]))
    candidate = FakePath(BoundingBox2d(candidate_extents))

    result = nesting.make_polygon_structure([candidate, exterior])

    assert result == [[exterior], [candidate]]


def test_touching_borders():
    exterior = FakePath(BoundingBox2d([(0, 0), (10, 10)]))
    inner = FakePath(BoundingBox2d([(0, 0), (5, 5)]))
    adjacent = FakePath(BoundingBox2d([(10, 0), (15, 5)]))

    result = nesting.make_polygon_structure([inner, adjacent, exterior])

    assert result == [[exterior, [inner]], [adjacent]]


def test_duplicate_boxes():
    first = FakePath(BoundingBox2d([(0, 0), (10, 10)]))
    second = FakePath(BoundingBox2d([(0, 0), (10, 10)]))

    result = nesting.make_polygon_structure([first, second])

    assert result == [[second, [first]]]


def test_near_coincident_duplicate_boxes():
    first = FakePath(BoundingBox2d([(0, 0), (10, 10)]))
    second = FakePath(BoundingBox2d([(0, 0), (10 + 1e-12, 10 + 1e-12)]))

    result = nesting.make_polygon_structure([first, second])

    assert result == [[second, [first]]]


def test_mixed_scale_protrusion_is_not_a_hole():
    exterior = FakePath(BoundingBox2d([(-1e9, -1e9), (1e9, 1e9)]))
    candidate = FakePath(BoundingBox2d([(0, 0), (1e9 + 0.001, 1e8)]))

    result = nesting.make_polygon_structure([candidate, exterior])

    assert result == [[exterior], [candidate]]


def test_large_span_small_protrusion_is_not_a_hole():
    exterior = FakePath(BoundingBox2d([(0, 0), (1e6, 1e6)]))
    candidate = FakePath(BoundingBox2d([(1e6 - 100, 0), (1e6 + 1e-7, 100)]))

    result = nesting.make_polygon_structure([candidate, exterior])

    assert result == [[exterior], [candidate]]


def test_full_containment_at_large_coordinates():
    origin = 1e9
    exterior = FakePath(BoundingBox2d([(origin, origin), (origin + 10, origin + 10)]))
    near_edge = FakePath(
        BoundingBox2d(
            [
                (origin + 5, origin + 5),
                (math.nextafter(origin + 10, math.inf), origin + 10),
            ]
        )
    )
    outside = FakePath(
        BoundingBox2d([(origin + 5, origin + 5), (origin + 10 + 1e-3, origin + 10)])
    )

    result = nesting.make_polygon_structure([near_edge, outside, exterior])

    assert result == [[exterior, [near_edge]], [outside]]


def test_far_origin_small_hole():
    origin = 1e9
    exterior = from_vertices(translate(EXTERIOR, (origin, origin)))
    hole = from_vertices(translate(square(0.01), (origin + 2, origin + 2)))

    result = nesting.make_polygon_structure([hole, exterior])

    assert result == [[exterior, [hole]]]


def test_large_coordinate_center_on_border_is_not_contained():
    origin = 1e9
    exterior = FakePath(BoundingBox2d([(origin, origin), (origin + 10, origin + 10)]))
    candidate = FakePath(
        BoundingBox2d([(origin + 5, origin + 1), (origin + 15, origin + 3)])
    )

    result = nesting.make_polygon_structure([candidate, exterior])

    assert result == [[exterior], [candidate]]


def test_large_and_small_normal_spans():
    large = FakePath(BoundingBox2d([(0, 0), (1e6, 1e6)]))
    large_hole = FakePath(BoundingBox2d([(1, 1), (2, 2)]))
    small = FakePath(BoundingBox2d([(0, 0), (1e-6, 1e-6)]))
    small_hole = FakePath(BoundingBox2d([(1e-7, 1e-7), (2e-7, 2e-7)]))

    assert nesting.make_polygon_structure([large_hole, large]) == [
        [large, [large_hole]]
    ]
    assert nesting.make_polygon_structure([small_hole, small]) == [
        [small, [small_hole]]
    ]


class PathWithoutBBox:
    pass


class PathWithNonCallableBBox:
    bbox = BoundingBox2d([(0, 0), (1, 1)])


class NoneBBoxPath:
    def bbox(self):
        return None


class MissingHasDataPath:
    def bbox(self):
        return object()


class MissingExtentsPath:
    def bbox(self):
        return FakeBBox()


class InvalidCoordinatePath:
    def bbox(self):
        point = SimpleNamespace(x="invalid", y=0.0)
        return FakeBBox(point, Vec2(1, 1))


@pytest.mark.parametrize(
    "path",
    [
        pytest.param(PathWithoutBBox(), id="missing bbox()"),
        pytest.param(PathWithNonCallableBBox(), id="non-callable bbox"),
        pytest.param(NoneBBoxPath(), id="None bbox"),
        pytest.param(MissingHasDataPath(), id="missing has_data"),
        pytest.param(MissingExtentsPath(), id="missing extents"),
        pytest.param(InvalidCoordinatePath(), id="invalid coordinate"),
    ],
)
def test_invalid_bbox_objects_raise_type_error(path):
    with pytest.raises(TypeError):
        nesting.make_polygon_structure([path])


@pytest.mark.parametrize(
    "extmin,extmax",
    [
        pytest.param(Vec2(math.inf, 0), Vec2(1, 1), id="infinite minimum"),
        pytest.param(Vec2(0, math.nan), Vec2(1, 1), id="NaN minimum"),
        pytest.param(Vec2(0, 0), Vec2(math.inf, 1), id="infinite maximum"),
        pytest.param(Vec2(2, 2), Vec2(1, 1), id="inverted both axes"),
        pytest.param(Vec2(0, 2), Vec2(1, 1), id="inverted y-axis"),
        pytest.param(Vec2(-1e308, 0), Vec2(1e308, 1), id="infinite span"),
        pytest.param(Vec2(0, 0), Vec2(1e200, 1e200), id="infinite area"),
        pytest.param(Vec2(0, 0), Vec2(1e-200, 1e-200), id="underflow area"),
    ],
)
def test_invalid_bbox_extents_raise_value_error(extmin, extmax):
    path = FakePath(FakeBBox(extmin, extmax))
    with pytest.raises(ValueError):
        nesting.make_polygon_structure([path])


def test_zero_span_boxes():
    line = FakePath(BoundingBox2d([(0, 5), (10, 5)]))
    point = FakePath(BoundingBox2d([(5, 5), (5, 5)]))

    result = nesting.make_polygon_structure([point, line])

    assert result == [[line, [point]]]


def test_zero_span_boxes_are_order_independent():
    long_line = FakePath(BoundingBox2d([(0, 0), (10, 0)]))
    short_line = FakePath(BoundingBox2d([(2, 0), (5, 0)]))
    point = FakePath(BoundingBox2d([(5, 0), (5, 0)]))

    for paths in ([long_line, short_line], [short_line, long_line]):
        assert nesting.make_polygon_structure(paths) == [[long_line, [short_line]]]
    for paths in ([long_line, point], [point, long_line]):
        assert nesting.make_polygon_structure(paths) == [[long_line, [point]]]


def test_equal_area_positive_boxes_keep_stable_order():
    wide = FakePath(BoundingBox2d([(0, 0), (10, 1)]))
    tall = FakePath(BoundingBox2d([(20, 0), (25, 2)]))

    assert nesting.make_polygon_structure([wide, tall]) == [[tall], [wide]]
    assert nesting.make_polygon_structure([tall, wide]) == [[wide], [tall]]


def test_empty_bbox_is_ignored():
    empty_bbox = FakePath(BoundingBox2d())
    empty_custom = FakePath(FakeBBox(has_data=False))
    valid = FakePath(BoundingBox2d([(0, 0), (1, 1)]))

    result = nesting.make_polygon_structure([empty_bbox, empty_custom, valid])

    assert result == [[valid]]


def test_deep_nesting_beyond_recursion_limit():
    depth = sys.getrecursionlimit() + 50
    extent = 2 * depth + 2
    paths = [
        FakePath(BoundingBox2d([(index, index), (extent - index, extent - index)]))
        for index in range(depth)
    ]

    polygons = nesting.make_polygon_structure(paths)

    assert len(polygons) == 1
    polygon = polygons[0]
    count = 0
    while True:
        assert polygon[0] is paths[count]
        count += 1
        if len(polygon) == 1:
            break
        polygon = polygon[1]
    assert count == depth
    assert list(nesting.flatten_polygons(polygons)) == paths
    ccw, cw = nesting.winding_deconstruction(polygons)
    assert ccw == paths[::2]
    assert cw == paths[1::2]


def test_custom_sequence_path_is_not_a_container():
    path = SequencePath(BoundingBox2d([(0, 0), (10, 10)]))

    assert list(nesting.flatten_polygons([[path]])) == [path]
    assert nesting.winding_deconstruction([[path]]) == ([path], [])
    assert nesting.group_paths([path]) == [[path]]
    assert nesting.make_polygon_structure([path]) == [[path]]


class BoxPath:
    def __init__(self, x: float, y: float, width: float, height: float):
        self._bbox = BoundingBox2d([(x, y), (x + width, y + height)])

    def bbox(self):
        return self._bbox


def pairwise_polygon_structure(paths):
    """Reference implementation, compares all box pairs."""

    def build(remaining):
        result = []
        while remaining:
            exterior = remaining.pop()
            holes = [b for b in remaining if nesting._contains(exterior, b)]
            remaining = [b for b in remaining if not nesting._contains(exterior, b)]
            result.append([exterior.path] + build(holes))
        return result

    return build(sorted(map(nesting._make_box, paths), key=nesting._sort_key))


@pytest.mark.parametrize("offset", [0.0, -1e6])
@pytest.mark.parametrize("max_size", [0, 3, 40])
def test_many_paths_have_the_same_structure_as_pairwise_search(max_size, offset):
    # Includes nested, overlapping, touching, identical and zero-area boxes.
    rng = random.Random(max_size)
    paths = [
        BoxPath(
            offset + rng.randrange(40),
            offset + rng.randrange(40),
            rng.randint(0, max_size),
            rng.randint(0, max_size),
        )
        for _ in range(300)
    ]
    assert nesting.make_polygon_structure(paths) == pairwise_polygon_structure(paths)


def test_containment_tolerance_applies_to_many_paths():
    # The holes protrude from the exterior paths, but only within the tolerance.
    exteriors = [BoxPath(i * 4, 0, 2, 2) for i in range(40)]
    holes = [BoxPath(i * 4 - 1e-16 * (i == 0), -1e-16, 1, 1) for i in range(40)]
    polygons = nesting.make_polygon_structure(exteriors + holes)
    assert polygons == [[e, [h]] for e, h in zip(exteriors[::-1], holes[::-1])]


def test_separated_paths_are_not_compared_pairwise(monkeypatch):
    calls = 0
    contains = nesting._contains

    def count_calls(exterior, candidate):
        nonlocal calls
        calls += 1
        return contains(exterior, candidate)

    monkeypatch.setattr(nesting, "_contains", count_calls)
    count = 1000
    paths = [BoxPath(i % 40 * 2, i // 40 * 2, 1, 1) for i in range(count)]
    assert len(nesting.make_polygon_structure(paths)) == count
    assert calls < 20 * count  # all pairs: 499500


if __name__ == "__main__":
    pytest.main([__file__])
