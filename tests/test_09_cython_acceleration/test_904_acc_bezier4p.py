#  Copyright (c) 2020, Manfred Moitzi
#  License: MIT License
# Test only basic features of Cython implementation,
# Full testing and compatibility check with Python implementation
# is located in test suite 630a.

import pytest
import math

bezier = pytest.importorskip("ezdxf.acc.bezier4p")
Bezier4P = bezier.Bezier4P
from ezdxf.acc.vector import Vec3, Vec2
from ezdxf.acc.matrix44 import Matrix44
from ezdxf.math.ellipse import ConstructionEllipse

POINTS = Vec2.list([(0, 0), (1, 0), (1, 1), (0, 1)])


def test_default_constructor():
    c = Bezier4P(POINTS)
    assert c.control_points == Vec3.tuple(POINTS)


def test_rejects_tuple_points():
    with pytest.raises(TypeError):
        Bezier4P([(0, 0), (1, 0), (1, 1), (0, 1)])


def test_rejects_mixed_vector_and_tuple_points():
    with pytest.raises(TypeError):
        Bezier4P([Vec2(0, 0), (1, 0), Vec2(1, 1), Vec2(0, 1)])


def test_flattening_validation_and_recursion_limit():
    curve = Bezier4P(POINTS)
    for distance in (0.0, -0.1, math.nan, math.inf):
        with pytest.raises(ValueError):
            curve.flattening(distance)
    for segments in (0, -1, 10**15, 10**16):
        with pytest.raises(ValueError):
            curve.flattening(0.1, segments)
    for segments in (1.5, "2", None):
        with pytest.raises(TypeError):
            curve.flattening(0.1, segments)
    bad_curve = Bezier4P(Vec3.list([(0, 0, 0), (math.inf, 0, 0), (1, 0, 0), (2, 0, 0)]))
    with pytest.raises(RecursionError):
        bad_curve.flattening(0.1)


def test_segment_count_validation():
    curve = Bezier4P(POINTS)
    for method in (curve.approximate, curve.approximated_length):
        for segments in (0, -1, 10**15):
            with pytest.raises(ValueError):
                method(segments)
        for segments in (1.5, "2", None):
            with pytest.raises(TypeError):
                method(segments)


def test_arc_and_ellipse_validation():
    for segments in (0, -1, 10**15):
        with pytest.raises(ValueError):
            bezier.cubic_bezier_arc_parameters(0, math.pi, segments)
        with pytest.raises(ValueError):
            bezier.cubic_bezier_from_arc(segments=segments)
    for segments in (1.5, "2", None):
        with pytest.raises(TypeError):
            bezier.cubic_bezier_arc_parameters(0, math.pi, segments)
        with pytest.raises(TypeError):
            bezier.cubic_bezier_from_arc(segments=segments)

    ellipse = ConstructionEllipse(
        center=(1, 2),
        major_axis=(2, 0),
        ratio=0.5,
        start_param=0,
        end_param=math.pi / 2,
    )
    for segments in (0, -1, 10**15):
        with pytest.raises(ValueError):
            bezier.cubic_bezier_from_ellipse(ellipse, segments)
    for segments in (1.5, "2", None):
        with pytest.raises(TypeError):
            bezier.cubic_bezier_from_ellipse(ellipse, segments)


def test_arc_scalar_validation():
    for value in ("1", b"1", None):
        with pytest.raises(TypeError):
            bezier.cubic_bezier_from_arc(radius=value)
        with pytest.raises(TypeError):
            bezier.cubic_bezier_from_arc(start_angle=value)
        with pytest.raises(TypeError):
            bezier.cubic_bezier_from_arc(end_angle=value)
    for value in (math.nan, math.inf, -math.inf):
        with pytest.raises(ValueError):
            bezier.cubic_bezier_from_arc(radius=value)
        with pytest.raises(ValueError):
            bezier.cubic_bezier_from_arc(start_angle=value)
        with pytest.raises(ValueError):
            bezier.cubic_bezier_from_arc(end_angle=value)


def test_from_arc_normalizes_start_angle():
    reference = list(bezier.cubic_bezier_from_arc(start_angle=0, end_angle=90))
    assert len(reference) == 1
    for start, end in ((360, 450), (720, 810)):
        curves = list(bezier.cubic_bezier_from_arc(start_angle=start, end_angle=end))
        assert len(curves) == 1
        for point, expected in zip(
            curves[0].control_points, reference[0].control_points
        ):
            assert point.isclose(expected)
    curves = list(bezier.cubic_bezier_from_arc(start_angle=1e10, end_angle=1e10 + 90))
    assert len(curves) == 1


@pytest.fixture
def curve():
    return Bezier4P(POINTS)


def test_point(curve):
    assert curve.point(0.5) == (0.75, 0.5)


def test_tangent(curve):
    assert curve.tangent(0.5) == (0.0, 1.5)


def test_approximate(curve):
    points = curve.approximate(10)
    assert len(points) == 11


def test_flattening(curve):
    points = curve.flattening(0.01)
    assert len(points) == 17


def test_approximated_length(curve):
    assert curve.approximated_length(32) == 1.999232961352048


def test_reverse(curve):
    r = curve.reverse()
    assert r.control_points == Vec3.tuple(reversed(POINTS))


def test_transform(curve):
    m = Matrix44.translate(1, 1, 0)
    r = curve.transform(m)
    assert r.control_points == Vec3.tuple([(1, 1), (2, 1), (2, 2), (1, 2)])


def test_transform_rejects_invalid_matrix(curve):
    for matrix in (object(), "translate", None):
        with pytest.raises(TypeError):
            curve.transform(matrix)


@pytest.mark.parametrize(
    "s, e",
    [
        (0, math.pi),
        (math.pi, math.tau),
        (0, math.tau),
    ],
)
def test_correctness_arc_parameters(s, e):
    result = list(bezier.cubic_bezier_arc_parameters(s, e))
    assert len(result) == int(math.ceil((e - s) / math.pi * 2.0))
    assert result[0][0].isclose(Vec3.from_angle(s))
    assert result[-1][3].isclose(Vec3.from_angle(e))
    for previous, current in zip(result, result[1:]):
        assert previous[3] == current[0]


@pytest.mark.parametrize(
    "s, e",
    [
        (0, 180),
        (180, 360),
        (0, 360),
    ],
)
def test_correctness_bezier_from_arc(s, e):
    result = list(
        bezier.cubic_bezier_from_arc(
            center=Vec3(1, 2),
            start_angle=s,
            end_angle=e,
        )
    )
    center = Vec3(1, 2)
    assert (
        result[0].control_points[0].isclose(center + Vec3.from_angle(math.radians(s)))
    )
    assert (
        result[-1].control_points[-1].isclose(center + Vec3.from_angle(math.radians(e)))
    )


@pytest.mark.parametrize(
    "span, expected",
    [(90, 1), (180, 2), (270, 3), (360, 4)],
)
def test_arc_segment_count_rounding(span, expected):
    for start in (33.78945123872456, 123.456789, 253.2591157543169):
        curves = list(
            bezier.cubic_bezier_from_arc(
                start_angle=start,
                end_angle=start + span,
            )
        )
        assert len(curves) == expected


@pytest.mark.parametrize(
    "s, e",
    [
        (0, math.pi),
        (math.pi, math.tau),
        (0, math.tau),
    ],
)
def test_correctness_bezier_from_ellipse(s, e):
    ellipse = ConstructionEllipse(
        center=(1, 2),
        major_axis=(2, 0),
        ratio=0.5,
        start_param=s,
        end_param=e,
    )
    result = list(bezier.cubic_bezier_from_ellipse(ellipse))
    assert result[0].control_points[0].isclose(ellipse.start_point)
    assert result[-1].control_points[-1].isclose(ellipse.end_point)


def test_full_ellipse_segment_count_rounding():
    for start in (
        0.0,
        0.123456789,
        0.429259255353,
        1.5707963267948966,
        1.716913564623,
        4.42,
    ):
        ellipse = ConstructionEllipse(
            center=(1, 2),
            major_axis=(2, 0),
            ratio=0.5,
            start_param=start,
            end_param=start + math.tau,
        )
        assert len(list(bezier.cubic_bezier_from_ellipse(ellipse))) == 4


if __name__ == "__main__":
    pytest.main([__file__])
