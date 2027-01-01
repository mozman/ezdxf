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


def test_ngon_length_takes_priority_over_radius():
    ngon = shapes.ngon(4, length=1.0, radius=0.0)
    expected = shapes.ngon(4, length=1.0)
    assert list(ngon.control_vertices()) == list(expected.control_vertices())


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


NON_FINITE = (math.nan, math.inf, -math.inf)
INVALID_POSITIVE = NON_FINITE + (0.0, -1.0)
INVALID_REAL_TYPES = ("1", [])


@pytest.mark.parametrize(
    "factory",
    [
        lambda value: shapes.unit_circle(start_angle=value),
        lambda value: shapes.unit_circle(end_angle=value),
        lambda value: shapes.wedge(start_angle=value, end_angle=1.0),
        lambda value: shapes.wedge(start_angle=0.0, end_angle=value),
    ],
    ids=["unit-circle-start", "unit-circle-end", "wedge-start", "wedge-end"],
)
@pytest.mark.parametrize("value", NON_FINITE)
def test_arc_shapes_reject_non_finite_angles(factory, value):
    with pytest.raises(ValueError):
        factory(value)


@pytest.mark.parametrize(
    "factory",
    [
        lambda value: shapes.unit_circle(start_angle=value),
        lambda value: shapes.unit_circle(end_angle=value),
        lambda value: shapes.wedge(start_angle=value, end_angle=1.0),
        lambda value: shapes.wedge(start_angle=0.0, end_angle=value),
    ],
    ids=["unit-circle-start", "unit-circle-end", "wedge-start", "wedge-end"],
)
@pytest.mark.parametrize("value", INVALID_REAL_TYPES)
def test_arc_shapes_reject_invalid_angle_types(factory, value):
    with pytest.raises(TypeError):
        factory(value)


@pytest.mark.parametrize("segments", [0, -1, 1_000_001])
def test_arc_shapes_reject_invalid_segment_counts(segments):
    with pytest.raises(ValueError):
        shapes.unit_circle(segments=segments)
    with pytest.raises(ValueError):
        shapes.wedge(0, math.pi / 2, segments=segments)


@pytest.mark.parametrize("segments", [1.5, "1", None, math.nan])
def test_arc_shapes_reject_invalid_segment_count_types(segments):
    with pytest.raises(TypeError):
        shapes.unit_circle(segments=segments)
    with pytest.raises(TypeError):
        shapes.wedge(0, math.pi / 2, segments=segments)


@pytest.mark.parametrize(
    "factory",
    [
        lambda transform: shapes.unit_circle(transform=transform),
        lambda transform: shapes.wedge(0, math.pi / 2, transform=transform),
        lambda transform: shapes.rect(transform=transform),
        lambda transform: shapes.ngon(3, transform=transform),
        lambda transform: shapes.star(3, 1, 0.5, transform=transform),
        lambda transform: shapes.gear(3, 0.1, 0.2, 0.1, 1, transform=transform),
    ],
    ids=["unit-circle", "wedge", "rect", "ngon", "star", "gear"],
)
def test_shapes_reject_invalid_transforms(factory):
    with pytest.raises(TypeError):
        factory("not a matrix")
    with pytest.raises(ValueError):
        factory(Matrix44.translate(math.nan, 0, 0))


@pytest.mark.parametrize("name", ["radius", "ratio"])
@pytest.mark.parametrize("value", INVALID_POSITIVE + (0.999e-6,))
def test_elliptic_transformation_rejects_invalid_scale(name, value):
    with pytest.raises(ValueError):
        shapes.elliptic_transformation(**{name: value})


@pytest.mark.parametrize("name", ["radius", "ratio"])
@pytest.mark.parametrize("value", INVALID_REAL_TYPES + (None,))
def test_elliptic_transformation_rejects_invalid_scale_types(name, value):
    with pytest.raises(TypeError):
        shapes.elliptic_transformation(**{name: value})


@pytest.mark.parametrize("value", NON_FINITE)
def test_elliptic_transformation_rejects_non_finite_center_and_rotation(value):
    with pytest.raises(ValueError):
        shapes.elliptic_transformation(center=(value, 0, 0))
    with pytest.raises(ValueError):
        shapes.elliptic_transformation(rotation=value)


@pytest.mark.parametrize("value", INVALID_REAL_TYPES + (None,))
def test_elliptic_transformation_rejects_invalid_center_and_rotation_types(value):
    with pytest.raises(TypeError):
        shapes.elliptic_transformation(center=value)
    with pytest.raises(TypeError):
        shapes.elliptic_transformation(rotation=value)


def test_elliptic_transformation_preserves_minimum_values():
    assert shapes.elliptic_transformation(radius=1e-6).is_finite
    assert shapes.elliptic_transformation(ratio=1e-6).is_finite


def test_elliptic_transformation_large_coordinates():
    m = shapes.elliptic_transformation(
        center=(1e9, 1e9, 0), radius=3.0, ratio=0.5, rotation=math.pi / 2
    )
    ellipse = shapes.unit_circle(transform=m)
    extends = bbox([ellipse])
    assert extends.extmin.isclose((1e9 - 1.5, 1e9 - 3.0), abs_tol=1e-6)
    assert extends.extmax.isclose((1e9 + 1.5, 1e9 + 3.0), abs_tol=1e-6)


@pytest.mark.parametrize("name", ["width", "height"])
@pytest.mark.parametrize("value", INVALID_POSITIVE + (0.999e-9,))
def test_rect_rejects_invalid_dimensions(name, value):
    with pytest.raises(ValueError):
        shapes.rect(**{name: value})


@pytest.mark.parametrize("name", ["width", "height"])
@pytest.mark.parametrize("value", INVALID_REAL_TYPES + (None,))
def test_rect_rejects_invalid_dimension_types(name, value):
    with pytest.raises(TypeError):
        shapes.rect(**{name: value})


def test_rect_preserves_minimum_dimensions():
    rect = shapes.rect(1e-9, 1e-9)
    assert rect.is_closed is True


@pytest.mark.parametrize(
    "factory",
    [
        lambda count: shapes.ngon(count),
        lambda count: shapes.star(count, 1, 0.5),
        lambda count: shapes.gear(count, 0.1, 0.2, 0.1, 1),
    ],
    ids=["ngon", "star", "gear"],
)
@pytest.mark.parametrize("count", [0, 2, -1, 1_000_001])
def test_radial_shapes_reject_invalid_count(factory, count):
    with pytest.raises(ValueError):
        factory(count)


@pytest.mark.parametrize(
    "factory",
    [
        lambda count: shapes.ngon(count),
        lambda count: shapes.star(count, 1, 0.5),
        lambda count: shapes.gear(count, 0.1, 0.2, 0.1, 1),
    ],
    ids=["ngon", "star", "gear"],
)
@pytest.mark.parametrize("count", [3.0, "4", None])
def test_radial_shapes_reject_invalid_count_types(factory, count):
    with pytest.raises(TypeError):
        factory(count)


@pytest.mark.parametrize("name", ["length", "radius"])
@pytest.mark.parametrize("value", INVALID_POSITIVE)
def test_ngon_rejects_invalid_dimensions(name, value):
    with pytest.raises(ValueError):
        shapes.ngon(4, **{name: value})


@pytest.mark.parametrize("name", ["length", "radius"])
@pytest.mark.parametrize("value", INVALID_REAL_TYPES)
def test_ngon_rejects_invalid_dimension_types(name, value):
    with pytest.raises(TypeError):
        shapes.ngon(4, **{name: value})


@pytest.mark.parametrize("name", ["r1", "r2"])
@pytest.mark.parametrize("value", INVALID_POSITIVE)
def test_star_rejects_invalid_radii(name, value):
    kwargs = {"r1": 0.5, "r2": 0.5}
    kwargs[name] = value
    with pytest.raises(ValueError):
        shapes.star(4, **kwargs)


@pytest.mark.parametrize("name", ["r1", "r2"])
@pytest.mark.parametrize("value", INVALID_REAL_TYPES)
def test_star_rejects_invalid_radius_types(name, value):
    kwargs = {"r1": 0.5, "r2": 0.5}
    kwargs[name] = value
    with pytest.raises(TypeError):
        shapes.star(4, **kwargs)


@pytest.mark.parametrize(
    "name", ["top_width", "bottom_width", "height", "outside_radius"]
)
@pytest.mark.parametrize("value", INVALID_POSITIVE)
def test_gear_rejects_invalid_dimensions(name, value):
    kwargs = dict(top_width=0.1, bottom_width=0.2, height=0.1, outside_radius=1.0)
    kwargs[name] = value
    with pytest.raises(ValueError):
        shapes.gear(8, **kwargs)


@pytest.mark.parametrize(
    "name", ["top_width", "bottom_width", "height", "outside_radius"]
)
@pytest.mark.parametrize("value", INVALID_REAL_TYPES)
def test_gear_rejects_invalid_dimension_types(name, value):
    kwargs = dict(top_width=0.1, bottom_width=0.2, height=0.1, outside_radius=1.0)
    kwargs[name] = value
    with pytest.raises(TypeError):
        shapes.gear(8, **kwargs)


def test_gear_rejects_invalid_dimension_relations():
    with pytest.raises(ValueError):
        shapes.gear(8, top_width=0.1, bottom_width=0.2, height=1.0, outside_radius=1.0)
    with pytest.raises(ValueError):
        shapes.gear(8, top_width=2.1, bottom_width=0.2, height=0.1, outside_radius=1.0)
    with pytest.raises(ValueError):
        shapes.gear(8, top_width=0.1, bottom_width=1.9, height=0.1, outside_radius=1.0)


@pytest.mark.parametrize("value", INVALID_POSITIVE)
def test_helix_rejects_invalid_radius(value):
    with pytest.raises(ValueError):
        shapes.helix(radius=value, pitch=1, turns=1)


@pytest.mark.parametrize("value", INVALID_REAL_TYPES + (None,))
def test_helix_rejects_invalid_radius_types(value):
    with pytest.raises(TypeError):
        shapes.helix(radius=value, pitch=1, turns=1)


@pytest.mark.parametrize("value", NON_FINITE)
def test_helix_rejects_non_finite_pitch_and_turns(value):
    with pytest.raises(ValueError):
        shapes.helix(radius=1, pitch=value, turns=1)
    with pytest.raises(ValueError):
        shapes.helix(radius=1, pitch=1, turns=value)


@pytest.mark.parametrize("value", INVALID_REAL_TYPES + (None,))
def test_helix_rejects_invalid_pitch_and_turns_types(value):
    with pytest.raises(TypeError):
        shapes.helix(radius=1, pitch=value, turns=1)
    with pytest.raises(TypeError):
        shapes.helix(radius=1, pitch=1, turns=value)


@pytest.mark.parametrize("turns", [-1e-9, -0.5, -1.0])
def test_helix_rejects_negative_turns(turns):
    with pytest.raises(ValueError):
        shapes.helix(radius=1, pitch=1, turns=turns)


def test_helix_zero_turns_returns_start_only_path():
    h = shapes.helix(radius=2, pitch=1, turns=0)
    assert len(h) == 0
    assert h.start.isclose((2, 0, 0))
    assert h.end.isclose((2, 0, 0))


@pytest.mark.parametrize("segments", [0, -1, 1_000_001])
def test_helix_rejects_invalid_segments(segments):
    with pytest.raises(ValueError):
        shapes.helix(radius=1, pitch=1, turns=1, segments=segments)


@pytest.mark.parametrize("segments", [1.5, 1.0, "4", None, math.nan])
def test_helix_rejects_invalid_segment_types(segments):
    with pytest.raises(TypeError):
        shapes.helix(radius=1, pitch=1, turns=1, segments=segments)


def test_helix_rejects_excessive_curve_count():
    with pytest.raises(ValueError):
        shapes.helix(radius=1, pitch=1, turns=300_000)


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
