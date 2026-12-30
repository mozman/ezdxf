#  Copyright (c) 2021, Manfred Moitzi
#  License: MIT License

import pytest
import math
from ezdxf.math import basic_transformation, BoundingBox, Matrix44
from ezdxf.path import shapes, bbox, triangulate, from_vertices


def test_unit_circle():
    circle = shapes.unit_circle()
    assert circle.has_curves
    assert len(circle) == 4, "expected 4 cubic Bèzier segments"
    assert circle.start.isclose((1, 0, 0))
    assert circle.end.isclose((1, 0, 0))


def test_scale_circle():
    m = shapes.elliptic_transformation(radius=2)
    circle = shapes.unit_circle(transform=m)
    assert circle.start.isclose((2, 0, 0))


def test_move_circle():
    m = shapes.elliptic_transformation(center=(-1, 0, 0))
    circle = shapes.unit_circle(transform=m)
    assert circle.start.isclose((0, 0, 0))


def test_wedge():
    wedge = shapes.wedge(0, math.pi / 2)
    assert wedge.has_curves
    assert wedge.has_lines
    assert wedge.is_closed is True
    assert len(wedge) == 3, "expected 2 lines and 1 cubic Bèzier segment"
    assert wedge.start.isclose((0, 0, 0)), "has to start at the center"
    assert wedge.end.isclose((0, 0, 0)), "has to end at the center"
    extends = bbox([wedge])
    assert extends.extmin.isclose((0.0, 0.0))
    assert extends.extmax.isclose((1.0, 1.0))


def test_ellipse():
    m = shapes.elliptic_transformation(ratio=0.5)
    circle = shapes.unit_circle(transform=m)
    extends = bbox([circle])
    assert extends.extmin.isclose((-1.0, -0.5))
    assert extends.extmax.isclose((1.0, 0.5))


def test_rotated_ellipse():
    m = shapes.elliptic_transformation(ratio=0.5, rotation=math.pi / 2)
    circle = shapes.unit_circle(transform=m)
    extends = bbox([circle])
    assert extends.extmin.isclose((-0.5, -1.0))
    assert extends.extmax.isclose((0.5, 1.0))


@pytest.mark.parametrize(
    "w,h",
    [
        (0, 0),
        (1, 0),
        (0, 1),
        (-1, 1),
        (1, -1),
    ],
)
def test_invalid_rect_dimensions(w, h):
    with pytest.raises(ValueError):
        shapes.rect(w, h)


def test_rectangle():
    rect = shapes.rect(3, 2)
    extends = bbox([rect])
    assert extends.extmin.isclose((-1.5, -1.0))
    assert extends.extmax.isclose((1.5, 1.0))
    assert rect.is_closed is True


def test_transformed_rectangle():
    m = basic_transformation(z_rotation=math.pi / 2)
    rect = shapes.rect(3, 2, transform=m)
    extends = bbox([rect])
    assert extends.extmin.isclose((-1.0, -1.5))
    assert extends.extmax.isclose((1.0, 1.5))


def test_ngon():
    # basic ngon tool is tested here: test_702_render_forms.py
    square = shapes.ngon(4, length=1.0)
    # first vertex is on th x-axis => square is rotated about 45 deg:
    extends = bbox([square])
    d = math.sin(math.pi / 4)
    assert extends.extmin.isclose((-d, -d))
    assert extends.extmax.isclose((d, d))
    assert square.is_closed is True


def test_star():
    # basic star tool is tested here: test_702_render_forms.py
    star4 = shapes.star(4, r1=1, r2=0.5)
    # first vertex is on th x-axis!
    extends = bbox([star4])

    assert extends.extmin.isclose((-1, -1))
    assert extends.extmax.isclose((1, 1))
    assert star4.is_closed is True


def test_gear():
    # basic gear tool is tested here: test_702_render_forms.py
    gear = shapes.gear(16, 0.1, 0.3, 0.2, 1.0)
    # first vertex is on th x-axis!
    extends = bbox([gear])
    assert extends.extmin.isclose((-0.999, -0.999), abs_tol=1e-3)
    assert extends.extmax.isclose((0.999, 0.999), abs_tol=1e-3)
    assert gear.is_closed is True


@pytest.mark.parametrize("ccw", [True, False])
def test_helix_positive_pitch_goes_up(ccw):
    h = shapes.helix(radius=2.0, pitch=1.0, turns=10, ccw=ccw)
    bbox = BoundingBox(h.flattening(0.1))
    assert bbox.extmax.isclose((2, 2, 10))
    assert bbox.extmin.isclose((-2, -2, 0))
    assert h.end.isclose((2, 0, 10))


@pytest.mark.parametrize("ccw", [True, False])
def test_helix_negative_pitch_goes_down(ccw):
    h = shapes.helix(radius=2.0, pitch=-1.0, turns=10, ccw=ccw)
    bbox = BoundingBox(h.flattening(0.1))
    assert bbox.extmax.isclose((2, 2, 0))
    assert bbox.extmin.isclose((-2, -2, -10))
    assert h.end.isclose((2, 0, -10))


@pytest.mark.parametrize("segments", [1, 2, 3, 4, 5])
def test_helix_pitch_does_not_depend_on_segment_count(segments):
    h = shapes.helix(radius=2.0, pitch=1.0, turns=2.5, segments=segments)
    assert h.end.isclose((-2, 0, 2.5))
    for v in h.flattening(0.01):
        # z-axis is proportional to the turning angle
        turns = v.angle / math.tau
        delta = (v.z - turns + 0.5) % 1.0 - 0.5
        assert abs(delta) < 0.01


@pytest.mark.parametrize(
    "turns, count", [(0.25, 4), (0.5, 8), (0.7, 12), (1.0, 16), (2.5, 40)]
)
def test_partial_turn_of_helix_has_the_requested_segment_density(turns, count):
    h = shapes.helix(radius=100.0, pitch=1.0, turns=turns, segments=16)

    assert len(h) == count
    assert h.end.z == pytest.approx(turns)
    for v in h.flattening(1e-4, segments=8):
        assert math.hypot(v.x, v.y) == pytest.approx(100.0, abs=1e-4)


def test_triangulate_doughnut():
    circle0 = shapes.unit_circle(segments=8)
    circle1 = circle0.transform(Matrix44.scale(3))
    triangles = list(triangulate([circle1, circle0], 0.01))
    assert len(triangles) == 258


def _triangulation_area(triangles) -> float:
    area = 0.0
    for a, b, c in triangles:
        area += abs((b.x - a.x) * (c.y - a.y) - (b.y - a.y) * (c.x - a.x)) / 2.0
    return area


def test_triangulate_nested_island():
    outer = from_vertices([(0, 0), (10, 0), (10, 10), (0, 10)])
    hole = from_vertices([(2, 2), (2, 8), (8, 8), (8, 2)])
    island = from_vertices([(4, 4), (6, 4), (6, 6), (4, 6)])
    triangles = list(triangulate([outer, hole, island], 0.01))
    # 10 * 10 - 6 * 6 + 2 * 2 = 68
    assert _triangulation_area(triangles) == pytest.approx(68.0)


def _failing_triangulation_paths():
    raise AssertionError("paths must not be consumed before validation")
    yield  # pragma: no cover


@pytest.mark.parametrize("kwargs", [{"max_sagitta": 0.0}, {"max_sagitta": -1.0}])
def test_triangulate_rejects_invalid_max_sagitta(kwargs):
    with pytest.raises(ValueError):
        list(triangulate(_failing_triangulation_paths(), **kwargs))


@pytest.mark.parametrize(
    "kwargs", [{"max_sagitta": math.nan}, {"max_sagitta": math.inf}]
)
def test_triangulate_rejects_non_finite_max_sagitta(kwargs):
    with pytest.raises(ValueError):
        list(triangulate(_failing_triangulation_paths(), **kwargs))


@pytest.mark.parametrize("min_segments", [0, -1, 1_000_001])
def test_triangulate_rejects_invalid_min_segments(min_segments):
    with pytest.raises(ValueError):
        list(triangulate(_failing_triangulation_paths(), min_segments=min_segments))


@pytest.mark.parametrize("min_segments", [2.5, "4", None])
def test_triangulate_rejects_invalid_min_segments_type(min_segments):
    with pytest.raises(TypeError):
        list(triangulate(_failing_triangulation_paths(), min_segments=min_segments))


def test_triangulate_validates_empty_input():
    with pytest.raises(ValueError):
        list(triangulate([], max_sagitta=-1.0))
    with pytest.raises(ValueError):
        list(triangulate([], min_segments=0))


if __name__ == "__main__":
    pytest.main([__file__])
