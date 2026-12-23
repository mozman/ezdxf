# Copyright (c) 2026, Manfred Moitzi
# License: MIT License
import math
import random

import pytest

from ezdxf.math._mapbox_earcut import earcut as py_earcut
from ezdxf.render import forms

mapbox_earcut = pytest.importorskip("ezdxf.acc.mapbox_earcut")
cy_earcut = mapbox_earcut.earcut


class Point:
    __slots__ = ("x", "y")

    def __init__(self, x, y):
        self.x = x
        self.y = y


def square(size=4.0, center=True):
    return [Point(v.x, v.y) for v in forms.square(size, center=center)]


def triangle_signature(triangles):
    return [[(point.x, point.y) for point in triangle] for triangle in triangles]


def assert_exact_parity(exterior, holes=None):
    holes = [] if holes is None else holes
    py_triangles = py_earcut(exterior, holes)
    cy_triangles = cy_earcut(exterior, holes)
    assert triangle_signature(py_triangles) == triangle_signature(cy_triangles)
    return cy_triangles


def test_module_surface():
    assert mapbox_earcut.__all__ == ["earcut"]
    assert not hasattr(mapbox_earcut, "node_key")


def test_rejects_non_list_rings():
    exterior = square()
    with pytest.raises(TypeError, match="exterior must be a list"):
        cy_earcut(tuple(exterior), [])
    with pytest.raises(TypeError, match="holes must be a list"):
        cy_earcut(exterior, None)
    with pytest.raises(TypeError, match="holes must be a list"):
        cy_earcut(exterior, tuple())
    with pytest.raises(TypeError, match="each hole must be a list"):
        cy_earcut(exterior, [tuple(square(2))])


def test_rejects_invalid_hole_length():
    with pytest.raises(ValueError, match="Steiner point"):
        cy_earcut(square(), [[Point(1, 1), Point(2, 2)]])


@pytest.mark.parametrize("value", ["1.0", b"1.0", 1 + 2j, None, object()])
def test_rejects_non_numeric_coordinates(value):
    exterior = square()
    exterior[1].x = value
    with pytest.raises(TypeError, match="must be real number"):
        cy_earcut(exterior, [])


@pytest.mark.parametrize(
    "value",
    [math.nan, math.inf, -math.inf, 10**400],
)
def test_rejects_non_finite_coordinates(value):
    exterior = square()
    exterior[1].y = value
    with pytest.raises(ValueError, match="must be real number"):
        cy_earcut(exterior, [])


def test_preserves_original_points():
    exterior = square()
    triangles = cy_earcut(exterior, [])
    input_ids = {id(point) for point in exterior}
    output_ids = {id(point) for triangle in triangles for point in triangle}
    assert output_ids == input_ids


def test_hashed_path_hole_outside_bbox_parity():
    exterior = [Point(v.x, v.y) for v in forms.circle(100, radius=10)]
    hole = [Point(v.x + 10.0, v.y) for v in forms.square(6.0, center=True)]
    triangles = assert_exact_parity(exterior, [hole])
    assert len(triangles) > 0


def test_empty_hole_parity():
    no_hole = cy_earcut(square(), [])
    triangles = assert_exact_parity(square(), [[]])
    assert triangle_signature(triangles) == triangle_signature(no_hole)


def test_reversed_winding_and_holes_parity():
    exterior = list(
        reversed(
            list(
                forms.gear(32, top_width=1, bottom_width=3, height=2, outside_radius=10)
            )
        )
    )
    gear = [Point(v.x, v.y) for v in exterior]
    hole = square(2)
    assert_exact_parity(gear, [hole])


def test_deep_split_parity_stress():
    rng = random.Random(1234)
    exterior = [
        Point(rng.uniform(-10.0, 10.0), rng.uniform(-10.0, 10.0)) for _ in range(1000)
    ]
    triangles = assert_exact_parity(exterior, [])
    assert len(triangles) > 0
