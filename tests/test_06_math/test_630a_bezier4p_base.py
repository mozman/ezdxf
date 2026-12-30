# Copyright (c) 2010-2026 Manfred Moitzi
# License: MIT License
import math
import pickle
from decimal import Decimal
from fractions import Fraction

import pytest

from ezdxf.math import ConstructionEllipse, close_vectors
from ezdxf.math._bezier4p import Bezier4P
from ezdxf.math._bezier4p import cubic_bezier_arc_parameters
from ezdxf.math._bezier4p import cubic_bezier_from_arc
from ezdxf.math._bezier4p import cubic_bezier_from_ellipse
from ezdxf.math._matrix44 import Matrix44 as PyMatrix44
from ezdxf.math._vector import Vec2 as PyVec2
from ezdxf.math._vector import Vec3 as PyVec3
from ezdxf.acc import USE_C_EXT

# Each entry:
# curve class, arc parameters function, arc function, ellipse function,
# Vec2 class, Vec3 class, result Vec3 class, factory result Vec3 class,
# matrix class
IMPLEMENTATIONS = [
    pytest.param(
        (
            Bezier4P,
            cubic_bezier_arc_parameters,
            cubic_bezier_from_arc,
            cubic_bezier_from_ellipse,
            PyVec2,
            PyVec3,
            PyVec3,
            PyVec3,
            PyMatrix44,
        ),
        id="python",
    )
]
if USE_C_EXT:
    from ezdxf.acc.bezier4p import Bezier4P as CBezier4P
    from ezdxf.acc.bezier4p import (
        cubic_bezier_arc_parameters as cython_arc_parameters,
    )
    from ezdxf.acc.bezier4p import cubic_bezier_from_arc as cython_arc_func
    from ezdxf.acc.bezier4p import (
        cubic_bezier_from_ellipse as cython_ellipse_func,
    )
    from ezdxf.acc.vector import Vec2 as CVec2
    from ezdxf.acc.vector import Vec3 as CVec3
    from ezdxf.acc.matrix44 import Matrix44 as CMatrix44

    IMPLEMENTATIONS.extend(
        [
            pytest.param(
                (
                    CBezier4P,
                    cython_arc_parameters,
                    cython_arc_func,
                    cython_ellipse_func,
                    CVec2,
                    CVec3,
                    CVec3,
                    CVec3,
                    CMatrix44,
                ),
                id="cython",
            ),
        ]
    )

DEFPOINTS2D_COORDS = [(0.0, 0.0), (3.0, 0.0), (7.0, 10.0), (10.0, 10.0)]
DEFPOINTS3D_COORDS = [
    (0.0, 0.0, 0.0),
    (10.0, 20.0, 20.0),
    (30.0, 10.0, 25.0),
    (40.0, 10.0, 25.0),
]
FRACTIONAL_COORDS = [
    (1e12 + 0.123456789, -1e12 + 0.987654321, 1.0 / 3.0),
    (2.1, 3.3, 4.4),
    (5.123456789, 6.987654321, 7.1),
    (1e9 + 0.1, 2e9 + 0.2, 3e9 + 0.3),
]


@pytest.fixture(params=IMPLEMENTATIONS)
def impl(request):
    return request.param


@pytest.fixture
def py_bezier():
    return Bezier4P, PyVec2, PyVec3


def defpoints2d(vec_cls):
    return vec_cls.list(DEFPOINTS2D_COORDS)


def defpoints3d(vec_cls):
    return vec_cls.list(DEFPOINTS3D_COORDS)


def test_accepts_2d_points(impl):
    curve_cls, _, _, _, vec2_cls, _, result_cls, _, _ = impl
    curve = curve_cls(defpoints2d(vec2_cls))
    for index, chk in enumerate(POINTS2D):
        point = curve.point(index * 0.1)
        assert type(point) is result_cls
        assert point.isclose((*chk, 0.0))


def test_objects_are_immutable(impl):
    curve_cls, _, _, _, _, vec3_cls, result_cls, _, _ = impl
    curve = curve_cls(defpoints3d(vec3_cls))
    with pytest.raises(TypeError):
        curve.control_points[0] = (1, 2, 3)
    with pytest.raises(AttributeError):
        curve.start_point = (1, 2, 3)
    with pytest.raises(AttributeError):
        curve.end_point = (1, 2, 3)
    assert type(curve.start_point) is result_cls
    assert type(curve.end_point) is result_cls
    assert curve.start_point.isclose(DEFPOINTS3D_COORDS[0])
    assert curve.end_point.isclose(DEFPOINTS3D_COORDS[-1])


def test_constructor_requires_four_points(impl):
    curve_cls, _, _, _, _, vec3_cls, _, _, _ = impl
    points = defpoints3d(vec3_cls)
    for defpoints in (
        [],
        points[:3],
        points + [vec3_cls(1, 2, 3)],
    ):
        with pytest.raises(ValueError, match="Four control points required."):
            curve_cls(defpoints)


def test_mixed_2d_and_3d_points_are_normalized(impl):
    curve_cls, _, _, _, vec2_cls, vec3_cls, result_cls, _, _ = impl
    curve = curve_cls(
        [
            vec3_cls(0, 0, 1),
            vec2_cls(3, 0),
            vec2_cls(7, 10),
            vec3_cls(10, 10, 3),
        ]
    )
    assert all(type(point) is result_cls for point in curve.control_points)
    point = curve.point(0.5)
    assert type(point) is result_cls
    assert point.isclose((5.0, 5.0, 0.5))


def test_rejects_non_vector_points(impl):
    curve_cls, _, _, _, _, vec3_cls, _, _, _ = impl
    for defpoints in (
        [object(), object(), object(), object()],
        ["a", "b", "c", "d"],
        [1, 2, 3, 4],
        [(0, 0), (3, 0), (7, 10), (10, 10)],
        [vec3_cls(0, 0), (3, 0), vec3_cls(7, 10), vec3_cls(10, 10)],
    ):
        with pytest.raises(TypeError):
            curve_cls(defpoints)


def test_rejects_spoofed_vector_type(py_bezier):
    Bezier4P_, _, _ = py_bezier

    class Vec3:
        pass

    with pytest.raises(TypeError):
        Bezier4P_([Vec3(), Vec3(), Vec3(), Vec3()])


def test_python_accepts_vector_subclasses(py_bezier):
    Bezier4P_, _, Vec3_ = py_bezier

    class MyVec3(Vec3_):
        pass

    curve = Bezier4P_(
        [
            MyVec3(0, 0),
            MyVec3(3, 0),
            MyVec3(7, 10),
            MyVec3(10, 10),
        ]
    )
    assert type(curve.point(0.5)) is Vec3_
    assert type(curve.control_points[0]) is Vec3_
    assert all(type(point) is Vec3_ for point in curve.control_points)
    assert curve.point(0.5).isclose((5.0, 5.0, 0.0))


def test_rejects_tuple_points(impl):
    curve_cls, _, _, _, _, _, _, _, _ = impl
    with pytest.raises(TypeError):
        curve_cls([(0, 0), (3, 0), (7, 10), (10, 10)])


def test_accepts_2d_tangent_computation(impl):
    curve_cls, _, _, _, vec2_cls, _, result_cls, _, _ = impl
    dbcurve = curve_cls(defpoints2d(vec2_cls))
    for index, chk in enumerate(TANGENTS2D):
        tangent = dbcurve.tangent(index * 0.1)
        assert type(tangent) is result_cls
        assert tangent.isclose(chk)


def test_approximate(impl):
    curve_cls, _, _, _, vec2_cls, _, result_cls, _, _ = impl
    curve = curve_cls(
        [
            vec2_cls(0, 0),
            vec2_cls(0, 1),
            vec2_cls(1, 1),
            vec2_cls(1, 0),
        ]
    )
    with pytest.raises(ValueError):
        curve.approximate(0)
    with pytest.raises(ValueError):
        curve.approximate(-1)
    for segments in (1.5, "2", None):
        with pytest.raises(TypeError):
            curve.approximate(segments)
    with pytest.raises(ValueError):
        curve.approximate(10**15)

    result = curve.approximate(1)
    assert isinstance(result, list)
    assert len(result) == 2
    assert all(type(point) is result_cls for point in result)
    assert result[0].isclose((0, 0, 0))
    assert result[1].isclose((1, 0, 0))

    result = curve.approximate(2)
    assert len(result) == 3
    assert all(type(point) is result_cls for point in result)
    assert result[0].isclose((0, 0, 0))
    assert result[1].isclose((0.5, 0.75, 0))
    assert result[2].isclose((1, 0, 0))


def test_point_and_tangent_validation(impl):
    curve_cls, _, _, _, vec2_cls, _, result_cls, _, _ = impl
    curve = curve_cls(defpoints2d(vec2_cls))
    for t in (-0.1, 1.1, math.nan, math.inf, -math.inf):
        with pytest.raises(ValueError):
            curve.point(t)
        with pytest.raises(ValueError):
            curve.tangent(t)
    for t in ("0.5", b"0.5", None):
        with pytest.raises(TypeError):
            curve.point(t)
        with pytest.raises(TypeError):
            curve.tangent(t)

    point = curve.point(0.5)
    tangent = curve.tangent(0.5)
    for value in (Decimal("0.5"), Fraction(1, 2)):
        assert type(curve.point(value)) is result_cls
        assert type(curve.tangent(value)) is result_cls
        assert curve.point(value).isclose(point)
        assert curve.tangent(value).isclose(tangent)


def test_float_subclass_coercion_matches_cython(impl):
    curve_cls, _, arc, _, _, vec3_cls, _, _, _ = impl

    class WeirdFloat(float):
        def __float__(self):
            return 100.0

    curve = curve_cls(vec3_cls.list(DEFPOINTS3D_COORDS))
    assert curve.point(WeirdFloat(0.5)).isclose(curve.point(0.5))
    curves = list(arc(radius=WeirdFloat(1.0)))
    assert curves[0].control_points[0].isclose((1.0, 0.0, 0.0))


def test_point_endpoints_return_stored_points(impl):
    curve_cls, _, _, _, _, vec3_cls, result_cls, _, _ = impl
    points = vec3_cls.list(FRACTIONAL_COORDS)
    curve = curve_cls(points)
    for index, point in enumerate(curve.control_points):
        assert type(point) is result_cls
        assert point == points[index]
    assert type(curve.start_point) is result_cls
    assert type(curve.end_point) is result_cls
    assert curve.start_point == points[0]
    assert curve.end_point == points[-1]
    assert type(curve.point(0.0)) is result_cls
    assert type(curve.point(1.0)) is result_cls
    assert curve.point(0.0) == points[0]
    assert curve.point(1.0) == points[-1]


def test_reverse(impl):
    curve_cls, _, _, _, vec2_cls, _, result_cls, _, _ = impl
    curve = curve_cls(defpoints2d(vec2_cls))
    vertices = curve.approximate(10)
    rev_curve = curve.reverse()
    assert type(rev_curve) is curve_cls
    assert rev_curve.control_points == tuple(reversed(curve.control_points))
    rev_vertices = rev_curve.approximate(10)
    assert close_vectors(reversed(vertices), rev_vertices)
    assert all(type(point) is result_cls for point in rev_vertices)


def test_transform_interface(impl):
    curve_cls, _, _, _, _, vec3_cls, result_cls, _, matrix_cls = impl
    curve = curve_cls(defpoints3d(vec3_cls))
    new = curve.transform(matrix_cls.translate(1, 2, 3))
    assert type(new) is curve_cls
    assert type(new.control_points[0]) is result_cls
    assert new.control_points[0].isclose(vec3_cls(DEFPOINTS3D_COORDS[0]) + (1, 2, 3))
    assert not new.control_points[0].isclose(
        curve.control_points[0]
    ), "expected a new object"


def test_transform_returns_always_3d_curves(impl):
    curve_cls, _, _, _, vec2_cls, _, result_cls, _, matrix_cls = impl
    curve = curve_cls(defpoints2d(vec2_cls))
    new = curve.transform(matrix_cls.translate(1, 2, 3))
    assert len(new.control_points[0]) == 3
    assert type(new.control_points[0]) is result_cls
    assert new.control_points[0].z == pytest.approx(3.0)


def test_transform_rejects_invalid_matrix(impl):
    curve_cls, _, _, _, _, vec3_cls, _, _, _ = impl
    curve = curve_cls(defpoints3d(vec3_cls))
    for matrix in (object(), "translate", None):
        with pytest.raises(TypeError):
            curve.transform(matrix)


def test_flattening(impl):
    curve_cls, _, _, _, vec2_cls, _, result_cls, _, _ = impl
    curve = curve_cls(
        [
            vec2_cls(0, 0),
            vec2_cls(1, 1),
            vec2_cls(2, -1),
            vec2_cls(3, 0),
        ]
    )
    result = curve.flattening(1.0, segments=4)
    assert isinstance(result, list)
    assert len(result) == 5
    assert all(type(point) is result_cls for point in result)
    result = curve.flattening(0.1, segments=4)
    assert isinstance(result, list)
    assert len(result) == 7
    assert all(type(point) is result_cls for point in result)


def test_flattening_for_equal_start_and_end_points(impl):
    curve_cls, _, _, _, vec2_cls, _, result_cls, _, _ = impl
    curve = curve_cls(
        [
            vec2_cls(0, 0),
            vec2_cls(1, 0),
            vec2_cls(1, 1),
            vec2_cls(0, 0),
        ]
    )
    result = curve.flattening(0.1, segments=4)
    assert len(result) == 5
    assert all(type(point) is result_cls for point in result)


def test_flattening_does_not_treat_curved_cubic_as_collinear(impl):
    curve_cls, _, _, _, _, vec3_cls, _, _, _ = impl
    curve = curve_cls(
        vec3_cls.list([(0, 0, 0), (5, 1, 0), (7, -1, 0), (10, 0, 0)])
    )
    result = curve.flattening(0.1, segments=1)
    assert len(result) > 2


@pytest.mark.parametrize("offset", [1e9, 1e12, 1e15])
def test_far_from_origin_flattening_and_length(impl, offset):
    curve_cls, _, _, _, _, vec3_cls, result_cls, _, _ = impl
    shift = (offset, -offset, offset)
    far_points = vec3_cls.list(
        [
            (shift[0] + 0, shift[1] + 0, shift[2] + 0),
            (shift[0] + 3, shift[1] + 1, shift[2] + 0),
            (shift[0] + 5, shift[1] + 3, shift[2] + 0),
            (shift[0] + 0, shift[1] + 8, shift[2] + 0),
        ]
    )
    far_curve = curve_cls(far_points)
    local_points = [point - far_points[0] for point in far_points]
    local_curve = curve_cls(local_points)
    far_result = far_curve.flattening(0.01, segments=4)
    local_result = local_curve.flattening(0.01, segments=4)
    assert len(far_result) == len(local_result)
    tolerance = 4.0 * math.ulp(offset)
    for point, local_point in zip(far_result, local_result):
        assert type(point) is result_cls
        assert point.isclose(
            far_points[0] + local_point, rel_tol=0.0, abs_tol=tolerance
        )
    assert far_curve.approximated_length(128) == pytest.approx(
        local_curve.approximated_length(128), rel=1e-12
    )


def test_flattening_with_large_elevation(impl):
    curve_cls, _, _, _, _, vec3_cls, _, _, _ = impl
    elevation = 1.391912e19
    curve = curve_cls(
        vec3_cls.list(
            [
                (0, 0, elevation),
                (1, 1, elevation),
                (2, -1, elevation),
                (3, 0, elevation),
            ]
        )
    )
    assert len(curve.flattening(0.1, segments=4)) > 3


def test_flattening_for_equal_start_and_end_points_large_elevation(impl):
    curve_cls, _, _, _, _, vec3_cls, _, _, _ = impl
    elevation = 1.391912e19
    curve = curve_cls(
        vec3_cls.list(
            [
                (0, 0, elevation),
                (1, 0, elevation),
                (1, 1, elevation),
                (0, 0, elevation),
            ]
        )
    )
    assert len(curve.flattening(0.1, segments=4)) == 5


@pytest.mark.parametrize(
    "z",
    [
        1e99,
        1e79,
        1e59,
        1e39,
        1e19,
        1e9,
        1e6,
        1000,
        0,
        -1e99,
        -1e79,
        -1e59,
        -1e39,
        -1e19,
        -1e9,
        -1e6,
        -1000,
    ],
)
def test_flattening_big_z_coordinates(impl, z):
    """Test based on issue #574"""
    curve_cls, _, _, _, _, vec3_cls, _, _, _ = impl
    cp = vec3_cls.list(
        [
            (888, 770, z),
            (887, 623, z),
            (901, 478, z),
            (930, 335, z),
        ]
    )
    curve = curve_cls(cp)
    points = curve.flattening(0.01)
    # Don't care about the result, it should just not break!
    assert len(points) > 0


def test_flattening_rejects_invalid_distance(impl):
    curve_cls, _, _, _, vec2_cls, _, _, _, _ = impl
    curve = curve_cls(defpoints2d(vec2_cls))
    for distance in (0.0, -0.1, math.nan, math.inf, -math.inf):
        with pytest.raises(ValueError):
            curve.flattening(distance)
    for distance in ("0.1", b"0.1", None):
        with pytest.raises(TypeError):
            curve.flattening(distance)


def test_flattening_rejects_invalid_segments(impl):
    curve_cls, _, _, _, vec2_cls, _, _, _, _ = impl
    curve = curve_cls(defpoints2d(vec2_cls))
    for segments in (0, -1, 10**15, 10**16):
        with pytest.raises(ValueError):
            curve.flattening(0.1, segments)
    for segments in (1.5, "2", None):
        with pytest.raises(TypeError):
            curve.flattening(0.1, segments)


def test_flattening_recursion_limit_raises_quickly(impl):
    curve_cls, _, _, _, _, vec3_cls, _, _, _ = impl
    curve = curve_cls(
        vec3_cls.list([(0, 0, 0), (math.inf, 0, 0), (1, 0, 0), (2, 0, 0)])
    )
    with pytest.raises(RecursionError, match="Bezier4P flattening error"):
        curve.flattening(0.1)


def test_approximated_length(impl):
    curve_cls, _, _, _, _, vec3_cls, _, _, _ = impl
    curve = curve_cls(defpoints3d(vec3_cls))
    length = curve.approximated_length(64)
    assert isinstance(length, float)
    assert length > 0.0
    start = curve.start_point
    end = curve.end_point
    assert curve.approximated_length(1) == pytest.approx(start.distance(end))


def test_approximated_length_validates_segments(impl):
    curve_cls, _, _, _, _, vec3_cls, _, _, _ = impl
    curve = curve_cls(defpoints3d(vec3_cls))
    for segments in (0, -1, 10**15):
        with pytest.raises(ValueError):
            curve.approximated_length(segments)
    for segments in (1.5, "2", None):
        with pytest.raises(TypeError):
            curve.approximated_length(segments)


def test_pickle_support(impl):
    curve_cls, _, _, _, _, vec3_cls, result_cls, _, _ = impl
    points = vec3_cls.list(FRACTIONAL_COORDS)
    curve = curve_cls(points)
    pickled_curve = pickle.loads(pickle.dumps(curve))
    assert type(pickled_curve) is curve_cls
    for index, point in enumerate(pickled_curve.control_points):
        assert type(point) is result_cls
        assert point == points[index]


def test_cubic_bezier_arc_parameters_computation(impl):
    _, arc_params, _, _, _, _, _, factory_result_cls, _ = impl
    parts = list(arc_params(0, math.tau))
    assert len(parts) == 4
    for part in parts:
        assert len(part) == 4
        assert all(type(point) is factory_result_cls for point in part)

    chk = 4.0 * (math.sqrt(2) - 1.0) / 3.0
    sp, cp1, cp2, ep = parts[0]
    assert sp.isclose((1, 0))
    assert cp1.isclose((1, chk))
    assert cp2.isclose((chk, 1))
    assert ep.isclose((0, 1))

    sp, cp1, cp2, ep = parts[1]
    assert sp.isclose((0, 1))
    assert cp1.isclose((-chk, 1))
    assert cp2.isclose((-1, chk))
    assert ep.isclose((-1, 0))

    sp, cp1, cp2, ep = parts[2]
    assert sp.isclose((-1, 0))
    assert cp1.isclose((-1, -chk))
    assert cp2.isclose((-chk, -1))
    assert ep.isclose((0, -1))

    sp, cp1, cp2, ep = parts[3]
    assert sp.isclose((0, -1))
    assert cp1.isclose((chk, -1))
    assert cp2.isclose((1, -chk))
    assert ep.isclose((1, 0))


def test_cubic_bezier_arc_parameters_validation(impl):
    _, arc_params, _, _, _, _, _, _, _ = impl
    for start, end in ((0, 0), (math.pi, 0), (math.tau, 0)):
        with pytest.raises(ValueError):
            arc_params(start, end)
    for start, end in (
        (math.nan, 1.0),
        (1.0, math.inf),
        (1.0, -math.inf),
        (1.0, math.nan),
    ):
        with pytest.raises(ValueError):
            arc_params(start, end)
    for segments in (0, -1, 10**15):
        with pytest.raises(ValueError):
            arc_params(0, math.pi, segments)
    for segments in (1.5, "2", None):
        with pytest.raises(TypeError):
            arc_params(0, math.pi, segments)
    with pytest.raises(ValueError):
        arc_params(0, math.pi * 4_000_001)
    for value in ("0", b"0", None):
        with pytest.raises(TypeError):
            arc_params(value, math.pi)
        with pytest.raises(TypeError):
            arc_params(0, value)


def test_from_circular_arc(impl):
    curve_cls, _, arc, _, _, _, _, factory_result_cls, _ = impl
    curves = list(arc(end_angle=90))
    assert len(curves) == 1

    bezier4p = curves[0]
    assert type(bezier4p) is curve_cls
    cpoints = bezier4p.control_points
    assert len(cpoints) == 4
    assert all(type(point) is factory_result_cls for point in cpoints)
    assert cpoints[0].isclose((1, 0, 0))
    assert cpoints[1].isclose((1.0, 0.5522847498307933, 0.0))
    assert cpoints[2].isclose((0.5522847498307935, 1.0, 0.0))
    assert cpoints[3].isclose((0, 1, 0))
    assert type(bezier4p.point(0.5)) is factory_result_cls


def test_from_circular_full_arc(impl):
    _, _, arc, _, _, _, _, _, _ = impl
    curves = list(arc(start_angle=180, end_angle=-180))
    assert len(curves) == 4


def test_from_circular_arc_normalizes_start_angle(impl):
    _, _, arc, _, _, _, _, _, _ = impl
    reference = list(arc(start_angle=0, end_angle=90))[0].control_points
    for start_angle, end_angle in ((360, 450), (720, 810)):
        curves = list(arc(start_angle=start_angle, end_angle=end_angle))
        assert len(curves) == 1
        for point, expected in zip(curves[0].control_points, reference):
            assert point.isclose(expected)

    start_angle = 1e10
    curves = list(arc(start_angle=start_angle, end_angle=start_angle + 90))
    assert len(curves) == 1
    angle = math.radians(start_angle) % math.tau
    assert curves[0].control_points[0].isclose((math.cos(angle), math.sin(angle), 0.0))
    assert (
        curves[0]
        .control_points[-1]
        .isclose((math.cos(angle + math.pi / 2), math.sin(angle + math.pi / 2), 0.0))
    )
    assert len(list(arc(start_angle=start_angle, end_angle=start_angle + 360))) == 4


@pytest.mark.parametrize(
    "span_angle, expected",
    [
        (90, 1),
        (180, 2),
        (270, 3),
        (360, 4),
    ],
)
def test_arc_segment_count_is_stable_for_quarter_multiples(
    impl, span_angle, expected
):
    _, _, arc, _, _, _, _, _, _ = impl
    start_angles = [float(degrees) for degrees in range(0, 360, 7)]
    start_angles.extend([33.78945123872456, 253.2591157543169, 10000000000.0])
    for start_angle in start_angles:
        curves = list(
            arc(start_angle=start_angle, end_angle=start_angle + span_angle)
        )
        assert len(curves) == expected


def test_from_circular_arc_validation(impl):
    _, _, arc, _, _, _, _, _, _ = impl
    for segments in (0, -1, 10**15):
        with pytest.raises(ValueError):
            arc(segments=segments)
    for segments in (1.5, "2", None):
        with pytest.raises(TypeError):
            arc(segments=segments)
    for value in ("1", b"1", None):
        with pytest.raises(TypeError):
            arc(radius=value)
        with pytest.raises(TypeError):
            arc(start_angle=value)
        with pytest.raises(TypeError):
            arc(end_angle=value)
    for value in (math.nan, math.inf, -math.inf):
        with pytest.raises(ValueError):
            arc(radius=value)
        with pytest.raises(ValueError):
            arc(start_angle=value)
        with pytest.raises(ValueError):
            arc(end_angle=value)

    curves = list(
        arc(
            radius=Decimal("1"),
            start_angle=Decimal("0"),
            end_angle=Decimal("90"),
        )
    )
    assert len(curves) == 1


def test_bezier_curves_from_simple_elliptic_arc(impl):
    curve_cls, _, _, ellipse, _, _, _, factory_result_cls, _ = impl
    ellipse_ = ConstructionEllipse(
        center=(1, 1),
        major_axis=(2, 0),
        ratio=0.5,
        start_param=0,
        end_param=math.pi / 2,
    )
    curves = list(ellipse(ellipse_))
    assert len(curves) == 1
    assert type(curves[0]) is curve_cls
    assert all(type(point) is factory_result_cls for point in curves[0].control_points)

    p1, p2, p3, p4 = curves[0].control_points
    assert p1.isclose((3, 1, 0))
    assert p2.isclose((3.0, 1.5522847498307932, 0))
    assert p3.isclose((2.104569499661587, 2.0, 0))
    assert p4.isclose((1, 2, 0))
    assert type(curves[0].point(0.5)) is factory_result_cls


@pytest.mark.parametrize(
    "start_param",
    [0.0, 0.123456789, 0.429259255353, 1.716913564623, math.pi / 2, 4.42],
)
def test_full_ellipse_segment_count_is_stable(impl, start_param):
    _, _, _, ellipse, _, _, _, _, _ = impl
    ellipse_ = ConstructionEllipse(
        center=(1, 2, 0),
        major_axis=(3, 0, 0),
        ratio=0.5,
        start_param=start_param,
        end_param=start_param + math.tau,
    )
    curves = list(ellipse(ellipse_))
    assert len(curves) == 4


def test_bezier_curves_from_complex_elliptic_arc(impl):
    curve_cls, _, _, ellipse, _, _, _, factory_result_cls, _ = impl
    ellipse_ = ConstructionEllipse(
        center=(49.64089977339618, 36.43095770602131, 0.0),
        major_axis=(16.69099826506408, 6.96203799241026, 0.0),
        ratio=0.173450304570581,
        start_param=5.427509144462117,
        end_param=7.927025930557775,
    )
    curves = list(ellipse(ellipse_))
    assert len(curves) == 2
    assert all(type(curve) is curve_cls for curve in curves)
    assert all(
        type(point) is factory_result_cls
        for curve in curves
        for point in curve.control_points
    )
    assert curves[0].control_points[0].isclose(ellipse_.start_point)
    assert curves[1].control_points[-1].isclose(ellipse_.end_point)


def test_bezier_curves_from_ellipse_validation(impl):
    _, _, _, ellipse, _, _, _, _, _ = impl
    ellipse_ = ConstructionEllipse(
        center=(1, 1),
        major_axis=(2, 0),
        ratio=0.5,
        start_param=0,
        end_param=math.pi / 2,
    )
    for segments in (0, -1, 10**15):
        with pytest.raises(ValueError):
            ellipse(ellipse_, segments)
    for segments in (1.5, "2", None):
        with pytest.raises(TypeError):
            ellipse(ellipse_, segments)

    zero_span_ellipse = ConstructionEllipse(
        center=(1, 1),
        major_axis=(2, 0),
        ratio=0.5,
        start_param=0,
        end_param=0,
    )
    assert list(ellipse(zero_span_ellipse)) == []


def test_arc_params_issue_708(impl):
    _, arc_params, _, _, _, _, _, _, _ = impl
    cpts = list(arc_params(-2.498091544796509, -0.6435011087932844))
    assert (
        all(
            a.isclose(b)
            for a, b in zip(
                cpts[0],
                (
                    (-0.8, -0.6, 0.0),
                    (-0.6111456180001683, -0.8518058426664423, 0.0),
                    (-0.3147573033330529, -1.0, 0.0),
                    (6.123233995736766e-17, -1.0, 0.0),
                ),
            )
        )
        is True
    )

    assert (
        all(
            a.isclose(b)
            for a, b in zip(
                cpts[1],
                (
                    (6.123233995736766e-17, -1.0, 0.0),
                    (0.314757303333053, -1.0, 0.0),
                    (0.6111456180001683, -0.8518058426664423, 0.0),
                    (0.8, -0.5999999999999999, 0.0),
                ),
            )
        )
        is True
    )


def test_bezier_curves_ellipse_issue_708(impl):
    _, _, _, ellipse, _, _, _, _, _ = impl
    ellipse_ = ConstructionEllipse(
        center=(1.5, 0.375, 0.0),
        major_axis=(0.625, 0.0, 0.0),
        ratio=1.0,
        start_param=-2.498091544796509,
        end_param=-0.6435011087932844,
    )
    curves = list(ellipse(ellipse_))
    assert (
        all(
            a.isclose(b)
            for a, b in zip(
                curves[0].control_points,
                (
                    (0.9999999999999999, 1.6653345369377348e-16, 0.0),
                    (1.1180339887498947, -0.15737865166652631, 0.0),
                    (1.3032766854168418, -0.2499999999999999, 0.0),
                    (1.4999999999999998, -0.25, 0.0),
                ),
            )
        )
        is True
    )
    assert (
        all(
            a.isclose(b)
            for a, b in zip(
                curves[1].control_points,
                (
                    (1.4999999999999998, -0.25, 0.0),
                    (1.696723314583158, -0.25, 0.0),
                    (1.881966011250105, -0.15737865166652654, 0.0),
                    (2.0, -5.551115123125783e-17, 0.0),
                ),
            )
        )
        is True
    )


POINTS2D = [
    (0.000, 0.000),
    (0.928, 0.280),
    (1.904, 1.040),
    (2.916, 2.160),
    (3.952, 3.520),
    (5.000, 5.000),
    (6.048, 6.480),
    (7.084, 7.840),
    (8.096, 8.960),
    (9.072, 9.720),
    (10.00, 10.00),
]

TANGENTS2D = [
    (9.0, 0.0),
    (9.5400000000000009, 5.3999999999999995),
    (9.9600000000000009, 9.6000000000000014),
    (10.26, 12.600000000000001),
    (10.440000000000001, 14.4),
    (10.5, 15.0),
    (10.44, 14.399999999999999),
    (10.260000000000002, 12.600000000000001),
    (9.9599999999999973, 9.5999999999999925),
    (9.5399999999999974, 5.399999999999995),
    (9.0, 0.0),
]
