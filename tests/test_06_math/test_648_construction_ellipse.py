# Copyright (c) 2019-2024 Manfred Moitzi
# License: MIT License
import random

import pytest
import math
import numpy as np

from ezdxf.math import (
    Vec3,
    angle_to_param,
    param_to_angle,
    ConstructionEllipse,
    ellipse_param_span,
    Matrix44,
)
from ezdxf.math.ellipse import _param_rotation


def test_default_init():
    e = ConstructionEllipse()
    assert e.center == (0, 0, 0)
    assert e.major_axis == (1, 0, 0)
    assert e.minor_axis == (0, 1, 0)
    assert e.extrusion == (0, 0, 1)
    assert e.ratio == 1.0
    assert e.start_param == 0
    assert e.end_param == math.tau


def test_dxfattribs():
    e = ConstructionEllipse()
    attribs = e.dxfattribs()
    assert attribs["center"] == (0, 0, 0)
    assert attribs["major_axis"] == (1, 0, 0)
    assert "minor_axis" not in attribs
    assert attribs["extrusion"] == (0, 0, 1)
    assert attribs["ratio"] == 1.0
    assert attribs["start_param"] == 0
    assert attribs["end_param"] == math.tau


def test_get_start_and_end_vertex():
    ellipse = ConstructionEllipse(
        center=(1, 2, 3),
        major_axis=(4, 3, 0),
        extrusion=(0, 0, -1),
        ratio=0.7,
        start_param=math.pi / 2,
        end_param=math.pi,
    )

    start, end = list(
        ellipse.vertices(
            [
                ellipse.start_param,
                ellipse.end_param,
            ]
        )
    )
    # test values from BricsCAD
    assert start.isclose(Vec3(3.1, -0.8, 3), abs_tol=1e-6)
    assert end.isclose(Vec3(-3, -1, 3), abs_tol=1e-6)

    # for convenience, but vertices() is much more efficient:
    assert ellipse.start_point.isclose(Vec3(3.1, -0.8, 3), abs_tol=1e-6)
    assert ellipse.end_point.isclose(Vec3(-3, -1, 3), abs_tol=1e-6)


@pytest.mark.parametrize(
    "kwargs",
    [
        {"major_axis": (0, 0, 0)},
        {"extrusion": (0, 0, 0)},
        {"ratio": 0.0},
        {"ratio": -0.5},
        {"ratio": math.nan},
        {"major_axis": (0, 0, 1)},  # parallel to the default extrusion
        {"major_axis": (1, 0, 0), "extrusion": (2, 0, 0)},
    ],
)
def test_constructor_rejects_invalid_data(kwargs):
    with pytest.raises(ValueError):
        ConstructionEllipse(**kwargs)


def test_constructor_normalizes_extrusion():
    ellipse = ConstructionEllipse(extrusion=(0, 0, 5))
    assert ellipse.extrusion.isclose((0, 0, 1))
    assert ellipse.minor_axis.isclose((0, 1, 0))


def test_from_arc():
    ellipse = ConstructionEllipse.from_arc(center=(2, 2, 2), radius=3)
    assert ellipse.center == (2, 2, 2)
    assert ellipse.major_axis == (3, 0, 0)
    assert ellipse.ratio == 1
    assert ellipse.start_param == 0
    assert math.isclose(ellipse.end_param, math.tau)


def test_swap_axis_full_ellipse():
    ellipse = ConstructionEllipse(
        major_axis=(5, 0, 0),
        ratio=2,
    )
    assert ellipse.minor_axis.isclose((0, 10, 0))

    ellipse.swap_axis()
    assert ellipse.ratio == 0.5
    assert ellipse.major_axis == (0, 10, 0)
    assert ellipse.minor_axis == (-5, 0, 0)
    assert ellipse.start_param == 0
    assert ellipse.end_param == math.pi * 2


def test_swap_axis_half_ellipse():
    ellipse = ConstructionEllipse(
        major_axis=(5, 0, 0),
        ratio=2,
        start_param=math.pi / 2.0,
        end_param=math.pi / 2.0 * 3.0,
    )
    assert ellipse.minor_axis.isclose((0, 10, 0))

    ellipse.swap_axis()
    assert ellipse.ratio == 0.5
    assert ellipse.major_axis == (0, 10, 0)
    assert ellipse.minor_axis == (-5, 0, 0)
    assert ellipse.start_param == 0
    assert ellipse.end_param == math.pi


def non_zero_random(limit=10):
    return random.uniform(0.001, limit) * random.choice((1, -1))


def test_swap_axis_arbitrary_params():
    random_tests_count = 100
    random.seed(0)

    for _ in range(random_tests_count):
        ellipse = ConstructionEllipse(
            # avoid (0, 0, 0) as major axis
            major_axis=(non_zero_random(), non_zero_random(), 0),
            ratio=2,
            start_param=random.uniform(0, math.tau),
            end_param=random.uniform(0, math.tau),
            extrusion=(0, 0, random.choice((1, -1))),
        )

        # Test if coordinates of start- and end point stay at the same location
        # before and after swapping axis.
        start_point = ellipse.start_point
        end_point = ellipse.end_point
        minor_axis = ellipse.minor_axis
        ellipse.swap_axis()
        assert ellipse.major_axis.isclose(minor_axis, abs_tol=1e-9)
        assert ellipse.start_point.isclose(start_point, abs_tol=1e-9)
        assert ellipse.end_point.isclose(end_point, abs_tol=1e-9)


def test_params():
    count = 9
    e = ConstructionEllipse(start_param=math.pi / 2, end_param=-math.pi / 2)
    params = list(e.params(count))
    expected = list(np.linspace(math.pi / 2, math.pi / 2.0 * 3.0, count))
    assert params == expected


def test_params_of_zero_span_ellipse():
    e = ConstructionEllipse(start_param=1.0, end_param=1.0)
    assert e.param_span == 0.0
    assert list(e.params(5)) == [1.0, 1.0, 1.0, 1.0, 1.0]
    assert list(e.flattening(0.1)) == []


@pytest.mark.parametrize("start", [0.0, 0.5])
def test_main_axis_points_of_full_ellipse(start):
    e = ConstructionEllipse(
        major_axis=(2, 0), ratio=0.5, start_param=start, end_param=start + math.tau
    )
    points = list(e.main_axis_points())
    assert len(points) == 4
    assert points[0].isclose((2, 0, 0))
    assert points[1].isclose((0, 1, 0))
    assert points[2].isclose((-2, 0, 0))
    assert points[3].isclose((0, -1, 0))


def test_main_axis_points_of_zero_span_ellipse():
    e = ConstructionEllipse(start_param=0.5, end_param=0.5)
    assert list(e.main_axis_points()) == []


def test_main_axis_points_of_partial_ellipse():
    e = ConstructionEllipse(
        major_axis=(2, 0), ratio=0.5, start_param=0.0, end_param=math.pi
    )
    points = list(e.main_axis_points())
    assert len(points) == 3
    assert points[0].isclose((2, 0, 0))
    assert points[1].isclose((0, 1, 0))
    assert points[2].isclose((-2, 0, 0))


def test_main_axis_points_of_near_full_ellipse():
    start = 0.5
    e = ConstructionEllipse(
        major_axis=(2, 0),
        ratio=0.5,
        start_param=start,
        end_param=start + math.tau + 1e-14,
    )
    assert len(list(e.main_axis_points())) == 4


def test_params_of_full_ellipse():
    e = ConstructionEllipse(major_axis=(3, 0), ratio=0.5)
    assert list(e.params(5)) == pytest.approx(
        [0.0, math.pi / 2, math.pi, math.pi * 1.5, 0.0]
    )


def test_param_to_angle_range():
    for ratio in (0.25, 1.0):
        for param in (0.0, 0.5, math.pi, 1.5 * math.pi, math.tau - 0.1):
            angle = param_to_angle(ratio, param)
            assert 0.0 <= angle < math.tau
            assert math.isclose(
                angle_to_param(ratio, angle), param % math.tau, abs_tol=1e-12
            )
    assert math.isclose(param_to_angle(0.5, 1.5 * math.pi), 1.5 * math.pi)


@pytest.mark.parametrize("ratio", [0.5, 1.0])
@pytest.mark.parametrize("value", [math.tau, -1e-16, -math.tau, 0.0])
def test_param_angle_conversion_boundary_range(ratio, value):
    assert 0.0 <= param_to_angle(ratio, value) < math.tau
    assert 0.0 <= angle_to_param(ratio, value) < math.tau


def test_angle_to_param():
    random_tests_count = 100
    random.seed(0)

    angle = 1.23
    assert math.isclose(angle_to_param(1.0, angle), angle)

    angle = 1.23 + math.pi / 2
    assert math.isclose(angle_to_param(1.0, angle), angle)

    angle = 1.23 + math.pi
    assert math.isclose(angle_to_param(1.0, angle), angle)

    angle = 1.23 + 3 * math.pi / 2
    assert math.isclose(angle_to_param(1.0, angle), angle)

    angle = math.pi / 2 + 1e-15
    assert math.isclose(angle_to_param(1.0, angle), angle)

    for _ in range(random_tests_count):
        ratio = random.uniform(1e-6, 1)
        angle = random.uniform(0, math.tau)
        param = angle_to_param(ratio, angle)
        ellipse = ConstructionEllipse(
            # avoid (0, 0, 0) as major axis
            major_axis=(non_zero_random(), non_zero_random(), 0),
            ratio=ratio,
            start_param=0,
            end_param=param,
            extrusion=(0, 0, random.choice((1, -1))),
        )
        calculated_angle = ellipse.extrusion.angle_about(
            ellipse.major_axis, ellipse.end_point
        )
        calculated_angle_without_direction = ellipse.major_axis.angle_between(
            ellipse.end_point
        )
        assert math.isclose(calculated_angle, angle, abs_tol=1e-9)
        assert math.isclose(
            calculated_angle, calculated_angle_without_direction
        ) or math.isclose(
            math.tau - calculated_angle, calculated_angle_without_direction
        )


def test_vertices():
    e = ConstructionEllipse(
        center=(3, 3),
        major_axis=(2, 0),
        ratio=0.5,
        start_param=0,
        end_param=math.pi * 1.5,
    )
    params = list(e.params(7))
    result = [
        (5.0, 3.0, 0.0),
        (4.414213562373095, 3.7071067811865475, 0.0),
        (3.0, 4.0, 0.0),
        (1.585786437626905, 3.7071067811865475, 0.0),
        (1.0, 3.0, 0.0),
        (1.5857864376269046, 2.2928932188134525, 0.0),
        (3.0, 2.0, 0.0),
    ]
    for v, r in zip(e.vertices(params), result):
        assert v.isclose(r)

    v1, v2 = e.vertices([0, math.tau])
    assert v1.isclose(v2)


def test_tangents():
    e = ConstructionEllipse(
        center=(3, 3),
        major_axis=(2, 0),
        ratio=0.5,
        start_param=0,
        end_param=math.pi * 1.5,
    )
    params = list(e.params(7))
    result = [
        (0.0, 1.0, 0.0),
        (-0.894427190999916, 0.447213595499958, 0.0),
        (-1.0, 3.061616997868383e-17, 0.0),
        (-0.894427190999916, -0.4472135954999579, 0.0),
        (-2.4492935982947064e-16, -1.0, 0.0),
        (0.8944271909999159, -0.44721359549995804, 0.0),
        (1.0, 0.0, 0.0),
    ]
    for v, r in zip(e.tangents(params), result):
        assert v.isclose(r)


def test_params_from_vertices_random():
    center = Vec3.random(5)
    major_axis = Vec3.random(5)
    extrusion = Vec3.random()
    ratio = 0.75
    e = ConstructionEllipse(center, major_axis, extrusion, ratio)

    params = [random.uniform(0.0001, math.tau - 0.0001) for _ in range(20)]
    vertices = e.vertices(params)
    new_params = e.params_from_vertices(vertices)
    for expected, param in zip(params, new_params):
        assert math.isclose(expected, param)

    # This creates the same vertex as v1 and v2
    v1, v2 = e.vertices([0, math.tau])
    assert v1.isclose(v2)

    # This should create the same param for v1 and v2, but
    # floating point inaccuracy produces unpredictable results:
    p1, p2 = e.params_from_vertices((v1, v2))

    assert math.isclose(p1, 0, abs_tol=1e-9) or math.isclose(p1, math.tau, abs_tol=1e-9)
    assert math.isclose(p2, 0, abs_tol=1e-9) or math.isclose(p2, math.tau, abs_tol=1e-9)


def test_to_ocs():
    e = ConstructionEllipse().to_ocs()
    assert e.center == (0, 0)


@pytest.mark.parametrize(
    "s, e, distance, count",
    [
        # known tests from ARC
        (0, 180, 0.35, 3),
        (0, 180, 0.10, 5),
        (270, 90, 0.10, 5),  # start angle > end angle
        (90, -90, 0.10, 5),
        (0, 0, 0.10, 0),  # angle span 0 works but yields nothing
        (-45, -45, 0.10, 0),
    ],
)
def test_flattening(s, e, distance, count):
    ellipse = ConstructionEllipse(
        start_param=math.radians(s),
        end_param=math.radians(e),
    )
    assert len(list(ellipse.flattening(distance, segments=2))) == count


def test_flattening_ellipse():
    # Visually checked in BricsCAD:
    e = ConstructionEllipse(major_axis=(3, 0), ratio=0.25)
    assert len(list(e.flattening(0.1))) == 13
    assert len(list(e.flattening(0.01))) == 37


@pytest.mark.parametrize("distance", [0.0, -0.1, math.nan])
def test_flattening_rejects_invalid_distance(distance):
    e = ConstructionEllipse()
    with pytest.raises(ValueError):
        e.flattening(distance)


@pytest.mark.parametrize("segments", [1, 0, -1])
def test_flattening_rejects_invalid_segments(segments):
    e = ConstructionEllipse()
    with pytest.raises(ValueError):
        e.flattening(0.1, segments=segments)


def test_flattening_with_tiny_delta_terminates():
    e = ConstructionEllipse(start_param=1.0, end_param=2.0)
    vertices = list(e.flattening(1.0, segments=10**16))
    assert len(vertices) >= 2
    assert vertices[0].isclose(e.start_point)
    assert vertices[-1].isclose(e.end_point)


def test_swap_axis_full_ellipse_with_offset_params():
    e = ConstructionEllipse(
        major_axis=(5, 0),
        ratio=2,
        start_param=0.5,
        end_param=0.5 + math.tau,
    )
    e.swap_axis()
    assert e.start_param == 0.0
    assert e.end_param == math.tau
    assert math.isclose(e.param_span, math.tau, abs_tol=1e-12)
    assert math.isclose(e.ratio, 0.5)
    assert e.major_axis.isclose((0, 10, 0))
    assert e.minor_axis.isclose((-5, 0, 0))


def test_dxfattribs_of_offset_full_ellipse_with_ratio_gt_one():
    e = ConstructionEllipse(
        major_axis=(5, 0),
        ratio=2,
        start_param=0.5,
        end_param=0.5 + math.tau,
    )
    attribs = e.dxfattribs()
    assert attribs["start_param"] == 0.0
    assert math.isclose(attribs["end_param"], math.tau)
    assert math.isclose(attribs["ratio"], 0.5)
    assert attribs["major_axis"].isclose((0, 10, 0))


@pytest.mark.parametrize("start_param", [500.0, 1000.0, 1e6])
def test_swap_axis_full_ellipse_with_large_offset_params(start_param):
    e = ConstructionEllipse(
        major_axis=(5, 0),
        ratio=2,
        start_param=start_param,
        end_param=start_param + math.tau,
    )
    e.swap_axis()
    assert e.start_param == 0.0
    assert e.end_param == math.tau
    assert math.isclose(e.param_span, math.tau, abs_tol=1e-12)
    assert math.isclose(e.ratio, 0.5)


@pytest.mark.parametrize("start_param", [500.0, 1000.0, 1e6])
def test_dxfattribs_of_full_ellipse_with_large_offset_params(start_param):
    e = ConstructionEllipse(
        major_axis=(5, 0),
        ratio=2,
        start_param=start_param,
        end_param=start_param + math.tau,
    )
    attribs = e.dxfattribs()
    assert attribs["start_param"] == 0.0
    assert attribs["end_param"] == math.tau
    assert math.isclose(e.param_span, math.tau, abs_tol=1e-12)


@pytest.mark.parametrize(
    "start_param, end_param, expected_span",
    [
        (1.0, 1.0 + 1e-10, 1e-10),
        (0.0, 1e-10, 1e-10),
        (0.0, 1e-14, 1e-14),
    ],
)
def test_tiny_arc_param_span_params_and_flattening(
    start_param, end_param, expected_span
):
    e = ConstructionEllipse(
        major_axis=(3, 0),
        ratio=0.5,
        start_param=start_param,
        end_param=end_param,
    )
    assert math.isclose(e.param_span, expected_span, rel_tol=1e-6)
    assert len(list(e.params(3))) == 3
    assert len(list(e.flattening(0.1))) >= 2


@pytest.mark.parametrize(
    "start_param, end_param, expected_span",
    [
        (0.0, 1e-14, 1e-14),
        (1.0, 1.0 + 1e-10, 1e-10),
    ],
)
def test_transformation_does_not_promote_tiny_arc(
    start_param, end_param, expected_span
):
    e = ConstructionEllipse(
        major_axis=(3, 0),
        ratio=0.5,
        start_param=start_param,
        end_param=end_param,
    )
    e.transform(Matrix44.translate(1, 2, 3))

    assert not (e.start_param == 0.0 and e.end_param == math.tau)
    assert e.start_param != e.end_param
    assert math.isclose(e.param_span, expected_span, rel_tol=1e-6)


def test_transformation_accepts_uniform_contraction():
    e = ConstructionEllipse(major_axis=(1e12, 0, 0), ratio=0.5)
    e.transform(Matrix44.scale(1e-12, 1e-12, 1))
    assert e.major_axis.isclose((1, 0, 0))
    assert e.minor_axis.isclose((0, 0.5, 0))
    assert math.isclose(e.ratio, 0.5)


def base_ellipse(
    m: Matrix44 | None = None, start_param: float = 0.2, end_param: float = 1.0
) -> ConstructionEllipse:
    e = ConstructionEllipse(
        major_axis=(3, 0), ratio=0.5, start_param=start_param, end_param=end_param
    )
    if m is not None:
        e.transform(m)
    return e


# Affine transformations, the scaling is applied first and the rotation last:
MATRICES = [
    Matrix44.translate(1, 2, 3),
    Matrix44.scale(2, 0.5, 1) @ Matrix44.z_rotate(0.6) @ Matrix44.translate(1, 1, 1),
    Matrix44.scale(2, 0.5, 1.5) @ Matrix44.x_rotate(0.3) @ Matrix44.y_rotate(0.5),
    Matrix44.scale(-1.2, 1.5, 0.7)
    @ Matrix44.x_rotate(1.1)
    @ Matrix44.z_rotate(-0.4)
    @ Matrix44.translate(1, 2, 3),
    # rotation first and scaling last shears the conjugated diameters:
    Matrix44.z_rotate(0.4) @ Matrix44.scale(2, 0.5, 1),
    # scaling along the minor axis swaps major- and minor axis:
    Matrix44.scale(1, 4, 1),
    # shear matrix:
    Matrix44([1, 0, 0, 0, 0.5, 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1]),
    # mirroring in the ellipse plane:
    Matrix44.scale(-0.8, 1, 1) @ Matrix44.z_rotate(0.3) @ Matrix44.translate(1, 2, 3),
]
IDS = [
    "translated",
    "xy-rotated",
    "xyz-rotated",
    "mirrored",
    "scale-after-rotate",
    "axis-swap",
    "sheared",
    "in-plane-mirror",
]

# Similarity transformations do not rotate the parametrization of the ellipse:
SIMILARITY_MATRICES = [
    Matrix44(),
    Matrix44.translate(1, 2, 3),
    Matrix44.scale(2) @ Matrix44.z_rotate(0.6) @ Matrix44.translate(1, 1, 1),
    Matrix44.scale(0.5) @ Matrix44.x_rotate(0.3),
]
SIMILARITY_IDS = ["identity", "translated", "uniform-scale", "uniform-scale-3d"]

PARAM_SPANS = [
    (0.2, 1.0),
    (0.0, math.pi),
    (0.3, 3.4),
    (5.5, 0.5),
    (0.0, math.tau),
    (0.5, 0.5 + math.tau),
]
PARAM_SPANS_IDS = [
    "open-arc",
    "span-pi",
    "span-gt-pi",
    "span-crosses-0",
    "full",
    "full-offset",
]


def param_offset(a: float, b: float) -> float:
    """Returns the signed param offset from `a` to `b` in the range [-π, π)."""
    return (a - b + math.pi) % math.tau - math.pi


def assert_affine_image(ellipse: ConstructionEllipse, m: Matrix44) -> None:
    """Verifies that `m` transforms `ellipse` into its exact affine image.

    An affine transformation rotates the parametrization of the ellipse by a
    constant angle, therefore vertices of the source- and the transformed
    ellipse can not be compared at equal params.

    """
    params = list(ellipse.params(10))
    original_vertices = list(ellipse.vertices(params))
    center = ellipse.center
    start_point = ellipse.start_point
    end_point = ellipse.end_point
    param_span = ellipse.param_span
    is_full_ellipse = math.isclose(param_span, math.tau, abs_tol=1e-12)

    ellipse.transform(m)

    # The result is a valid ELLIPSE representation:
    assert ellipse.ratio <= 1.0
    major_axis, minor_axis = ellipse.major_axis, ellipse.minor_axis
    assert math.isclose(
        major_axis.normalize().dot(minor_axis.normalize()), 0.0, abs_tol=1e-12
    )
    assert math.isclose(minor_axis.magnitude, major_axis.magnitude * ellipse.ratio)
    assert math.isclose(ellipse.extrusion.magnitude, 1.0)
    assert math.isclose(
        major_axis.normalize().dot(ellipse.extrusion), 0.0, abs_tol=1e-12
    )

    # Center, start- and end point are the images of the source points and the
    # params span is unchanged:
    assert ellipse.center.isclose(m.transform(center))
    if is_full_ellipse:
        # a full ellipse has no meaningful start- and end point:
        assert ellipse.start_param == 0.0
        assert math.isclose(ellipse.end_param, math.tau)
        assert math.isclose(ellipse.param_span, math.tau, abs_tol=1e-12)
    else:
        assert ellipse.start_point.isclose(m.transform(start_point), abs_tol=1e-9)
        assert ellipse.end_point.isclose(m.transform(end_point), abs_tol=1e-9)
        assert math.isclose(ellipse.param_span, param_span, abs_tol=1e-9)

    # All transformed vertices are located on the transformed ellipse and the
    # param offset is constant:
    expected_vertices = list(m.transform_vertices(original_vertices))
    new_params = list(ellipse.params_from_vertices(expected_vertices))
    offsets = [param_offset(p, q) for p, q in zip(params, new_params)]
    for expected, new_param in zip(expected_vertices, new_params):
        vertex = list(ellipse.vertices([new_param]))[0]
        assert vertex.isclose(expected, abs_tol=1e-9)
    for offset in offsets:
        assert math.isclose(offset, offsets[0], abs_tol=1e-9)


@pytest.mark.parametrize("m", MATRICES, ids=IDS)
def test_non_uniform_transformation_2d_to_3d(m):
    assert_affine_image(base_ellipse(), m)


@pytest.mark.parametrize("m", MATRICES, ids=IDS)
def test_non_uniform_transformation_3d_to_3d(m):
    assert_affine_image(
        base_ellipse(Matrix44.x_rotate(0.3) @ Matrix44.y_rotate(0.5)), m
    )


@pytest.mark.parametrize("m", MATRICES, ids=IDS)
@pytest.mark.parametrize("start_param, end_param", PARAM_SPANS, ids=PARAM_SPANS_IDS)
def test_transformation_of_param_spans(m, start_param, end_param):
    # spans of exactly π, larger than π, crossing the 0 param and full ellipses
    # are transformed as accurate as any other param span:
    assert_affine_image(base_ellipse(None, start_param, end_param), m)


@pytest.mark.parametrize("m", SIMILARITY_MATRICES, ids=SIMILARITY_IDS)
def test_similarity_transformation_keeps_params(m):
    # a similarity transformation does not rotate the parametrization:
    ellipse = base_ellipse()
    params = list(ellipse.params(10))
    expected_vertices = list(m.transform_vertices(ellipse.vertices(params)))

    ellipse.transform(m)

    for vertex, expected in zip(ellipse.vertices(params), expected_vertices):
        assert vertex.isclose(expected, abs_tol=1e-9)


@pytest.mark.parametrize("m", SIMILARITY_MATRICES, ids=SIMILARITY_IDS)
def test_transformation_keeps_circle(m):
    ellipse = ConstructionEllipse(
        major_axis=(3, 0), ratio=1.0, start_param=0.2, end_param=1.0
    )
    params = list(ellipse.params(10))
    expected_vertices = list(m.transform_vertices(ellipse.vertices(params)))

    ellipse.transform(m)

    assert math.isclose(ellipse.ratio, 1.0, abs_tol=1e-12)
    assert math.isclose(ellipse.minor_axis.magnitude, ellipse.major_axis.magnitude)
    for vertex, expected in zip(ellipse.vertices(params), expected_vertices):
        assert vertex.isclose(expected, abs_tol=1e-9)


def test_circle_parametrization_is_not_rotated_by_rounding_errors():
    # The Gram matrix entries of a circle are `uu == vv` and `uv == 0`. The
    # fused multiply-add instruction of the C-extensions returns a tiny
    # non-zero `uv` for a circle, which must not rotate the parametrization by
    # ±π/4 (values from a failing CI run):
    assert _param_rotation(36.00000000000001, 36.00000000000001, -1.3e-15) == 0.0
    assert _param_rotation(36.0, 36.0, 1.3e-15) == 0.0


def test_param_rotation_of_equal_length_diameters():
    # equal length and not orthogonal diameters have principal axes rotated by
    # π/4, this is not the degenerate circle case:
    assert math.isclose(_param_rotation(1.0, 1.0, 1.0), math.pi / 4)


def test_transformation_of_circle_to_ellipse():
    # non-uniform scaling turns a circle into an ellipse, the params stay
    # unchanged because the source axes are parallel to the world axes:
    ellipse = ConstructionEllipse(
        major_axis=(3, 0), ratio=1.0, start_param=0.2, end_param=1.0
    )

    ellipse.transform(Matrix44.scale(2, 0.5, 1))

    assert ellipse.major_axis.isclose((6, 0, 0))
    assert ellipse.minor_axis.isclose((0, 1.5, 0))
    assert math.isclose(ellipse.ratio, 0.25)
    assert math.isclose(ellipse.start_param, 0.2)
    assert math.isclose(ellipse.end_param, 1.0)


@pytest.mark.parametrize("m", MATRICES, ids=IDS)
def test_transformation_of_ellipse_with_ratio_greater_than_one(m):
    # ConstructionEllipse() accepts a ratio > 1, the transformed ellipse is
    # stored with a ratio <= 1 and the major axis as major axis:
    ellipse = ConstructionEllipse(
        major_axis=(5, 0), ratio=2, start_param=0.2, end_param=1.0
    )
    assert ellipse.minor_axis.magnitude > ellipse.major_axis.magnitude

    assert_affine_image(ellipse, m)


def test_transformation_swaps_major_and_minor_axis():
    # scaling along the minor axis makes the minor axis the new major axis:
    ellipse = base_ellipse()

    ellipse.transform(Matrix44.scale(1, 4, 1))

    assert ellipse.major_axis.isclose((0, 6, 0))
    assert math.isclose(ellipse.ratio, 0.5)
    # the params are rotated by π/2:
    assert math.isclose(ellipse.start_param, (0.2 - math.pi / 2) % math.tau)
    assert math.isclose(ellipse.end_param, (1.0 - math.pi / 2) % math.tau)


@pytest.mark.parametrize(
    "m",
    [
        Matrix44.scale(1, 0, 1),  # collapses the minor axis
        Matrix44.scale(0, 0, 0),  # collapses the ellipse into a point
        Matrix44([1, 0, 0, 0, 0, 0, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1]),  # projection
    ],
    ids=["collapse-minor-axis", "collapse-to-point", "projection"],
)
def test_transformation_with_singular_matrix_raises(m):
    ellipse = base_ellipse()

    with pytest.raises(ArithmeticError):
        ellipse.transform(m)

    # the ellipse is unchanged:
    assert ellipse.major_axis == (3, 0, 0)
    assert ellipse.ratio == 0.5
    assert ellipse.start_param == 0.2
    assert ellipse.end_param == 1.0


def test_identity_transformation_of_tiny_ellipse():
    ellipse = ConstructionEllipse(major_axis=(1e-13, 0, 0), ratio=0.5)
    ellipse.transform(Matrix44())
    assert ellipse.major_axis.isclose((1e-13, 0, 0))
    assert ellipse.minor_axis.isclose((0, 5e-14, 0))
    assert math.isclose(ellipse.ratio, 0.5)


def test_transformation_rejects_ill_conditioned_ellipse():
    ellipse = ConstructionEllipse(major_axis=(1e12, 0, 0), ratio=0.5)
    with pytest.raises(ArithmeticError):
        ellipse.transform(Matrix44.scale(1, 2.1e-24, 1))


def test_transformation_does_not_promote_tiny_arc_to_full_ellipse():
    ellipse = ConstructionEllipse(
        major_axis=(3, 0),
        ratio=0.5,
        start_param=1.0,
        end_param=1.0 + 1e-10,
    )
    m = Matrix44.scale(2, 0.5, 1) @ Matrix44.z_rotate(0.3)
    expected_start = m.transform(ellipse.start_point)
    expected_end = m.transform(ellipse.end_point)

    ellipse.transform(m)

    assert not (ellipse.start_param == 0.0 and ellipse.end_param == math.tau)
    assert ellipse.start_param != ellipse.end_param
    assert ellipse.start_point.isclose(expected_start, abs_tol=1e-12)
    assert ellipse.end_point.isclose(expected_end, abs_tol=1e-12)
    assert ellipse.start_point.distance(ellipse.end_point) > 1e-12


def test_transformation_roundtrip():
    ellipse = base_ellipse()
    params = list(ellipse.params(10))
    original_vertices = list(ellipse.vertices(params))
    start_param, end_param = ellipse.start_param, ellipse.end_param
    m = (
        Matrix44.scale(2, 0.5, 1.5)
        @ Matrix44.x_rotate(0.3)
        @ Matrix44.translate(1, 2, 3)
    )
    inverse = m.copy()
    inverse.inverse()

    ellipse.transform(m)
    ellipse.transform(inverse)

    for vertex, expected in zip(ellipse.vertices(params), original_vertices):
        assert vertex.isclose(expected, abs_tol=1e-9)
    assert math.isclose(ellipse.start_param, start_param, abs_tol=1e-9)
    assert math.isclose(ellipse.end_param, end_param, abs_tol=1e-9)


@pytest.mark.parametrize("m", MATRICES, ids=IDS)
def test_transformation_of_tangents(m):
    # tangents are transformed by the linear part of the matrix, this verifies
    # the mapping of the params to the transformed ellipse:
    ellipse = base_ellipse()
    params = list(ellipse.params(7))
    original_vertices = list(ellipse.vertices(params))
    original_tangents = list(ellipse.tangents(params))

    ellipse.transform(m)

    new_params = list(
        ellipse.params_from_vertices(m.transform_vertices(original_vertices))
    )
    for new_param, tangent in zip(new_params, original_tangents):
        expected = list(m.transform_directions([tangent]))[0].normalize()
        assert next(ellipse.tangents([new_param])).isclose(expected, abs_tol=1e-9)


if __name__ == "__main__":
    pytest.main([__file__])
