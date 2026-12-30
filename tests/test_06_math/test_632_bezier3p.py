#  Copyright (c) 2021-2026, Manfred Moitzi
#  License: MIT License
import math
import pickle
from decimal import Decimal
from fractions import Fraction

import pytest

from ezdxf.math import Matrix44, close_vectors
from ezdxf.math._bezier3p import Bezier3P
from ezdxf.math._matrix44 import Matrix44 as PyMatrix44
from ezdxf.math._vector import Vec2 as PyVec2
from ezdxf.math._vector import Vec3 as PyVec3
from ezdxf.acc import USE_C_EXT

# Each entry: curve class, Vec2 class, Vec3 class, result Vec3 class
IMPLEMENTATIONS = [
    pytest.param((Bezier3P, PyVec2, PyVec3, PyVec3), id="python"),
]
if USE_C_EXT:
    from ezdxf.acc.bezier3p import Bezier3P as CBezier3P
    from ezdxf.acc.vector import Vec2 as CVec2
    from ezdxf.acc.vector import Vec3 as CVec3

    IMPLEMENTATIONS.extend(
        [
            pytest.param((CBezier3P, CVec2, CVec3, CVec3), id="cython"),
        ]
    )

DEFPOINTS2D_COORDS = [(0.0, 0.0), (5.0, 5.0), (10.0, 0.0)]
DEFPOINTS3D_COORDS = [
    (0.0, 0.0, 0.0),
    (50.0, 50.0, 50.0),
    (100.0, 0.0, 0.0),
]
FRACTIONAL_COORDS = [
    (1e12 + 0.123456789, -1e12 + 0.987654321, 1.0 / 3.0),
    (2.1, 3.3, 4.4),
    (5.123456789, 6.987654321, 7.1),
]


@pytest.fixture(params=IMPLEMENTATIONS)
def bezier(request):
    return request.param


@pytest.fixture
def py_bezier():
    return Bezier3P, PyVec2, PyVec3


def defpoints2d(vec_cls):
    return vec_cls.list(DEFPOINTS2D_COORDS)


def defpoints3d(vec_cls):
    return vec_cls.list(DEFPOINTS3D_COORDS)


def test_accepts_2d_points(bezier):
    curve_cls, vec2_cls, _, result_cls = bezier
    curve = curve_cls(defpoints2d(vec2_cls))
    for index, chk in enumerate(POINTS2D):
        point = curve.point(index * 0.1)
        assert type(point) is result_cls
        assert point.isclose((*chk, 0.0))


def test_objects_are_immutable(bezier):
    curve_cls, _, vec3_cls, result_cls = bezier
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


def test_constructor_requires_three_points(bezier):
    curve_cls, _, vec3_cls, _ = bezier
    points = defpoints3d(vec3_cls)
    for defpoints in (
        [],
        points[:1],
        points[:2],
        points + [vec3_cls(1, 2, 3)],
    ):
        with pytest.raises(ValueError, match="Three control points required."):
            curve_cls(defpoints)


def test_mixed_2d_and_3d_points_are_normalized(bezier):
    curve_cls, vec2_cls, vec3_cls, result_cls = bezier
    curve = curve_cls([vec3_cls(0, 0, 1), vec2_cls(5, 5), vec3_cls(10, 0, 3)])
    assert all(type(point) is result_cls for point in curve.control_points)
    point = curve.point(0.5)
    assert type(point) is result_cls
    assert point.isclose((5, 2.5, 1.0))


def test_rejects_non_vector_points(bezier):
    curve_cls, _, vec3_cls, _ = bezier
    for defpoints in (
        [object(), object(), object()],
        ["a", "b", "c"],
        [1, 2, 3],
        [(0, 0), (5, 5), (10, 0)],
        [vec3_cls(0, 0), (5, 5), vec3_cls(10, 0)],
    ):
        with pytest.raises(TypeError):
            curve_cls(defpoints)


def test_rejects_spoofed_vector_type(py_bezier):
    Bezier3P_, _, _ = py_bezier

    class Vec3:
        pass

    with pytest.raises(TypeError):
        Bezier3P_([Vec3(), Vec3(), Vec3()])


def test_python_accepts_vector_subclasses(py_bezier):
    Bezier3P_, _, Vec3_ = py_bezier

    class MyVec3(Vec3_):
        pass

    curve = Bezier3P_([MyVec3(0, 0), MyVec3(5, 5), MyVec3(10, 0)])
    assert type(curve.point(0.5)) is Vec3_
    assert curve.point(0.5).isclose((5, 2.5, 0))


def test_rejects_tuple_points(bezier):
    curve_cls, _, _, _ = bezier
    with pytest.raises(TypeError):
        curve_cls([(0, 0), (5, 5), (10, 0)])


def test_approximate(bezier):
    curve_cls, vec2_cls, _, result_cls = bezier
    curve = curve_cls(defpoints2d(vec2_cls))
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
    assert result[1].isclose((10, 0, 0))

    result = curve.approximate(2)
    assert len(result) == 3
    assert all(type(point) is result_cls for point in result)
    assert result[0].isclose(POINTS2D[0])
    assert result[1].isclose(POINTS2D[5])
    assert result[2].isclose(POINTS2D[-1])


def test_first_derivative(bezier):
    curve_cls, vec2_cls, _, result_cls = bezier
    dbcurve = curve_cls(defpoints2d(vec2_cls))
    for index, chk in enumerate(TANGENTS2D):
        tangent = dbcurve.tangent(index * 0.1)
        assert type(tangent) is result_cls
        assert tangent.isclose(chk)


def test_point_and_tangent_validation(bezier):
    curve_cls, vec2_cls, _, _ = bezier
    curve = curve_cls(defpoints2d(vec2_cls))
    for t in (-0.1, 1.1, math.nan):
        with pytest.raises(ValueError):
            curve.point(t)
        with pytest.raises(ValueError):
            curve.tangent(t)
    for t in ("0.5", b"0.5", None):
        with pytest.raises(TypeError):
            curve.point(t)
        with pytest.raises(TypeError):
            curve.tangent(t)


def test_float_subclass_coercion_matches_cython(bezier):
    curve_cls, _, vec3_cls, _ = bezier

    class WeirdFloat(float):
        def __float__(self):
            return 100.0

    curve = curve_cls(vec3_cls.list(DEFPOINTS3D_COORDS))
    assert curve.point(WeirdFloat(0.5)).isclose(curve.point(0.5))
    assert curve.tangent(WeirdFloat(0.5)).isclose(curve.tangent(0.5))


def test_point_and_tangent_decimal_and_fraction_parameters(bezier):
    curve_cls, vec2_cls, _, result_cls = bezier
    curve = curve_cls(defpoints2d(vec2_cls))
    point = curve.point(0.5)
    tangent = curve.tangent(0.5)
    for value in (Decimal("0.5"), Fraction(1, 2)):
        assert type(curve.point(value)) is result_cls
        assert type(curve.tangent(value)) is result_cls
        assert curve.point(value).isclose(point)
        assert curve.tangent(value).isclose(tangent)


def test_point_endpoints_return_stored_points(bezier):
    curve_cls, _, vec3_cls, result_cls = bezier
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


def test_reverse_points(bezier):
    curve_cls, vec2_cls, _, result_cls = bezier
    curve = curve_cls(defpoints2d(vec2_cls))
    vertices = curve.approximate(10)
    rev_curve = curve.reverse()
    assert type(rev_curve) is curve_cls
    rev_vertices = rev_curve.approximate(10)
    assert close_vectors(reversed(vertices), rev_vertices)
    assert all(type(point) is result_cls for point in rev_vertices)


def _matrix_class(result_cls):
    return PyMatrix44 if result_cls is PyVec3 else Matrix44


def test_transformation_interface(bezier):
    curve_cls, _, vec3_cls, result_cls = bezier
    curve = curve_cls(defpoints3d(vec3_cls))
    matrix_cls = _matrix_class(result_cls)
    new = curve.transform(matrix_cls.translate(1, 2, 3))
    assert type(new) is curve_cls
    assert type(new.control_points[0]) is result_cls
    assert new.control_points[0].isclose((1, 2, 3))
    assert not new.control_points[0].isclose(
        curve.control_points[0]
    ), "expected a new object"


def test_transformation_returns_always_3d_curves(bezier):
    curve_cls, vec2_cls, _, result_cls = bezier
    curve = curve_cls(defpoints2d(vec2_cls))
    matrix_cls = _matrix_class(result_cls)
    new = curve.transform(matrix_cls.translate(1, 2, 3))
    assert len(new.control_points[0]) == 3
    assert type(new.control_points[0]) is result_cls
    assert new.control_points[0].z == pytest.approx(3.0)


def test_transformation_rejects_invalid_matrix(bezier):
    curve_cls, _, vec3_cls, _ = bezier
    curve = curve_cls(defpoints3d(vec3_cls))
    for matrix in (object(), "translate", None):
        with pytest.raises(TypeError):
            curve.transform(matrix)


def test_flattening(bezier):
    curve_cls, vec2_cls, _, result_cls = bezier
    curve = curve_cls(defpoints2d(vec2_cls))
    result = curve.flattening(1.0, segments=4)
    assert isinstance(result, list)
    assert len(result) == 5
    assert all(type(point) is result_cls for point in result)
    assert result[0].isclose((0, 0, 0))
    assert result[-1].isclose((10, 0, 0))

    result = curve.flattening(0.1, segments=4)
    assert isinstance(result, list)
    assert len(result) == 9
    assert all(type(point) is result_cls for point in result)


def test_flattening_monotone_collinear_curves(bezier):
    curve_cls, _, vec3_cls, result_cls = bezier
    for points in (
        [(0, 0, 0), (10, 0, 0), (10, 0, 0)],
        [(0, 0, 0), (10, 10, 0), (10, 10, 0)],
        [(0, 0, 0), (5, 5, 0), (10, 10, 0)],
    ):
        curve = curve_cls(vec3_cls.list(points))
        result = curve.flattening(0.01, segments=1)
        assert len(result) >= 2
        assert all(type(point) is result_cls for point in result)
        assert result[0] == curve.start_point
        assert result[-1] == curve.end_point
        chord = result[-1] - result[0]
        assert all(
            chord.cross(point - result[0]).magnitude
            <= 1e-12 * chord.magnitude_square
            for point in result
        )
        params = [(point - result[0]).dot(chord) for point in result]
        assert all(a <= b + 1e-12 for a, b in zip(params, params[1:]))


def test_flattening_near_collinear_curve_respects_distance(bezier):
    curve_cls, _, vec3_cls, _ = bezier
    curve = curve_cls(
        vec3_cls.list([(0, 0, 0), (1e9, 1e-6, 0), (2e9, 0, 0)])
    )
    assert len(curve.flattening(1e-7, segments=1)) > 2


def test_flattening_subdivides_backtracking_collinear_curves(bezier):
    curve_cls, _, vec3_cls, _ = bezier
    for points in (
        [(0, 0, 0), (10, 0, 0), (0, 0, 0)],
        [(0, 0, 0), (-5, 0, 0), (10, 0, 0)],
    ):
        curve = curve_cls(vec3_cls.list(points))
        assert len(curve.flattening(0.01, segments=1)) > 2


def test_flattening_for_equal_start_and_end_points(bezier):
    curve_cls, _, vec3_cls, result_cls = bezier
    curve = curve_cls(vec3_cls.list([(0, 0, 0), (1, 0, 0), (0, 0, 0)]))
    result = curve.flattening(0.1, segments=4)
    assert len(result) == 5
    assert all(type(point) is result_cls for point in result)
    assert result[0].isclose((0, 0, 0))
    assert result[-1].isclose((0, 0, 0))


@pytest.mark.parametrize("offset", [1e9, 1e12, 1e15])
def test_far_from_origin_flattening_and_length(bezier, offset):
    curve_cls, _, vec3_cls, result_cls = bezier
    shift = (offset, -offset, offset)
    far_points = vec3_cls.list(
        [
            (shift[0] + 0, shift[1] + 0, shift[2] + 0),
            (shift[0] + 3, shift[1] + 1, shift[2] + 0),
            (shift[0] + 5, shift[1] + 3, shift[2] + 0),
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


def test_flattening_rejects_invalid_distance(bezier):
    curve_cls, vec2_cls, _, _ = bezier
    curve = curve_cls(defpoints2d(vec2_cls))
    for distance in (0.0, -0.1, math.nan, math.inf, -math.inf):
        with pytest.raises(ValueError):
            curve.flattening(distance)


def test_flattening_rejects_invalid_segments(bezier):
    curve_cls, vec2_cls, _, _ = bezier
    curve = curve_cls(defpoints2d(vec2_cls))
    for segments in (0, -1):
        with pytest.raises(ValueError):
            curve.flattening(0.1, segments)
    for segments in (1.5, "2", None):
        with pytest.raises(TypeError):
            curve.flattening(0.1, segments)


def test_flattening_rejects_huge_segment_count(bezier):
    curve_cls, vec2_cls, _, _ = bezier
    curve = curve_cls(defpoints2d(vec2_cls))
    for segments in (10**15, 10**16):
        with pytest.raises(ValueError):
            curve.flattening(0.1, segments)


def test_flattening_recursion_limit_raises_quickly(bezier):
    curve_cls, _, vec3_cls, _ = bezier
    curve = curve_cls(vec3_cls.list([(0, 0, 0), (math.inf, 0, 0), (1, 0, 0)]))
    with pytest.raises(RecursionError, match="Bezier3P flattening error"):
        curve.flattening(0.1)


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
def test_flattening_big_z_coordinates(bezier, z):
    """Test based on issue #574"""
    curve_cls, _, vec3_cls, _ = bezier
    cp = vec3_cls.list(
        [
            (888, 770, z),
            (887, 623, z),
            (901, 478, z),
        ]
    )
    curve = curve_cls(cp)
    points = curve.flattening(0.01)
    # Don't care about the result, it should just not break!
    assert len(points) > 0


def test_approximated_length(bezier):
    curve_cls, _, vec3_cls, _ = bezier
    length = curve_cls(defpoints3d(vec3_cls)).approximated_length(64)
    assert isinstance(length, float)
    assert length == pytest.approx(127.12269127455725)


def test_approximated_length_validation(bezier):
    curve_cls, _, vec3_cls, _ = bezier
    curve = curve_cls(defpoints3d(vec3_cls))
    for segments in (0, -1):
        with pytest.raises(ValueError):
            curve.approximated_length(segments)
    for segments in (1.5, "2", None):
        with pytest.raises(TypeError):
            curve.approximated_length(segments)
    with pytest.raises(ValueError):
        curve.approximated_length(10**15)
    start = curve.start_point
    end = curve.end_point
    assert curve.approximated_length(1) == pytest.approx(start.distance(end))


def test_pickle_support(bezier):
    curve_cls, _, vec3_cls, result_cls = bezier
    curve = curve_cls(defpoints3d(vec3_cls))
    pickled_curve = pickle.loads(pickle.dumps(curve))
    assert type(pickled_curve) is curve_cls
    for index in range(3):
        point = pickled_curve.control_points[index]
        assert type(point) is result_cls
        assert point.isclose(DEFPOINTS3D_COORDS[index])


POINTS2D = [
    (0.0, 0.0),
    (1.0, 0.9),
    (2.0, 1.6),
    (3.0, 2.1),
    (4.0, 2.4),
    (5.0, 2.5),
    (6.0, 2.4),
    (7.0, 2.1),
    (8.0, 1.6),
    (9.0, 0.9),
    (10.0, 0.0),
]
TANGENTS2D = [
    (10.0, 10.0),
    (10.0, 8.0),
    (10.0, 6.0),
    (10.0, 4.0),
    (10.0, 2.0),
    (10.0, 0.0),
    (10.0, -2.0),
    (10.0, -4.0),
    (10.0, -6.0),
    (10.0, -8.0),
    (10.0, -10.0),
]


if __name__ == "__main__":
    pytest.main([__file__])
