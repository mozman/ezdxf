#  Copyright (c) 2020, Manfred Moitzi
#  License: MIT License

import math
import pytest
from ezdxf.math import Matrix44
from ezdxf.render.forms import square, translate
from ezdxf.path import Path, nesting, from_vertices, shapes
from ezdxf.npshapes import NumpyPath2d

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


# Two separated holes, like the two parts of the hole in glyph "Ø". The center of
# the bounding box of the smaller hole is inside the bounding box of the larger hole.
UPPER_HOLE_PATH = from_vertices([(-3, -3), (3, 3), (-3, 3)], close=True)
LOWER_HOLE_PATH = from_vertices([(-2, -3), (3, -3), (3, 2)], close=True)

# Overlapping paths, like the overlapping strokes of a glyph. The center of the
# bounding box of the crossbar is inside the bounding box of the stroke.
STROKE_PATH = from_vertices([(0, 0), (6, 0), (6, 10), (0, 10)], close=True)
CROSSBAR_PATH = from_vertices([(2, 4), (9, 4), (9, 6), (2, 6)], close=True)


def test_separated_holes_with_overlapping_bounding_boxes():
    result = nesting.make_polygon_structure(
        [EXT1_PATH, UPPER_HOLE_PATH, LOWER_HOLE_PATH]
    )
    assert result == [[EXT1_PATH, [UPPER_HOLE_PATH], [LOWER_HOLE_PATH]]]


def test_overlapping_paths_are_not_nested():
    result = nesting.make_polygon_structure([STROKE_PATH, CROSSBAR_PATH])
    assert result == [[STROKE_PATH], [CROSSBAR_PATH]]


def test_crossbar_with_vertices_inside_of_overlapping_path():
    # Like glyph "A" with overlapping contours: all corners of the crossbar are
    # inside the "Λ" shaped path, but the crossbar crosses the gap between the legs.
    lambda_path = from_vertices(
        [(0, 0), (2, 0), (5, 7), (8, 0), (10, 0), (6, 10), (4, 10)], close=True
    )
    crossbar = from_vertices([(1.5, 2.5), (8.5, 2.5), (8.5, 3), (1.5, 3)], close=True)
    result = nesting.make_polygon_structure([lambda_path, crossbar])
    assert result == [[lambda_path], [crossbar]]


def test_stroke_overlaps_hole():
    # Like glyph "Ø" with overlapping contours: the stroke overlaps the hole and
    # the ring, the stroke is a filled area.
    ring = from_vertices(list(translate(square(10), (-5, -5))), close=True)
    hole = from_vertices(list(translate(square(6), (-3, -3))), close=True)
    stroke = from_vertices(
        [(-2.5, -3.5), (-1.5, -3.5), (2.5, 3.5), (1.5, 3.5)], close=True
    )
    result = nesting.make_polygon_structure([ring, hole, stroke])
    assert result == [[ring, [hole, [stroke]]]]


def test_numpy_paths_with_overlapping_bounding_boxes():
    ext, upper, lower = (
        NumpyPath2d(p) for p in (EXT1_PATH, UPPER_HOLE_PATH, LOWER_HOLE_PATH)
    )
    result = nesting.make_polygon_structure([ext, upper, lower])
    assert result == [[ext, [upper], [lower]]]


def test_hole_touches_exterior():
    hole = from_vertices([(-5, -2), (0, -2), (0, 2), (-5, 2)], close=True)
    assert nesting.make_polygon_structure([EXT1_PATH, hole]) == [[EXT1_PATH, [hole]]]


def test_curved_hole_touches_curved_exterior():
    # The control vertices of the hole are outside the exterior circle.
    exterior = shapes.unit_circle(transform=Matrix44.scale(5))
    hole = shapes.unit_circle(
        start_angle=math.radians(30),
        end_angle=math.radians(390),
        transform=Matrix44.chain(Matrix44.scale(2), Matrix44.translate(3, 0, 0)),
    )
    assert nesting.make_polygon_structure([exterior, hole]) == [[exterior, [hole]]]


@pytest.mark.parametrize("protrusion", [1e-12, 0.005, 0.02, 0.1, 0.3])
def test_island_crosses_exterior_by_a_small_amount(protrusion):
    # A HATCH island that crosses the boundary path by a small amount is a hole.
    exterior = from_vertices([(0, 0), (10, 0), (10, 10), (0, 10)], close=True)
    x = 10 + protrusion
    island = from_vertices([(3, 3), (x, 3), (x, 7), (3, 7)], close=True)
    result = nesting.make_polygon_structure([exterior, island])
    assert result == [[exterior, [island]]]


def test_island_crosses_exterior_by_a_large_amount():
    exterior = from_vertices([(0, 0), (10, 0), (10, 10), (0, 10)], close=True)
    island = from_vertices([(3, 3), (11, 3), (11, 7), (3, 7)], close=True)
    result = nesting.make_polygon_structure([exterior, island])
    assert result == [[exterior], [island]]


class BBoxOnly:
    # supports only the SupportsBoundingBox protocol
    def __init__(self, path: Path):
        self._bbox = path.bbox()

    def bbox(self):
        return self._bbox


def test_mixed_paths_with_and_without_flattening_support():
    hole = BBoxOnly(from_vertices(list(translate(square(2), (-1, -1)))))
    result = nesting.make_polygon_structure([EXT1_PATH, hole])
    assert result == [[EXT1_PATH, [hole]]]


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
        pytest.param(
            [[EXT1_PATH, [CH1_PATH]]], 2, id="1 polygon 1 nested sub-polygon"
        ),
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


if __name__ == "__main__":
    pytest.main([__file__])
