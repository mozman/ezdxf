# Copyright (c) 2019-2026, Manfred Moitzi
# License: MIT License
from __future__ import annotations
import math
import warnings

import numpy as np
import pytest

from ezdxf.math import Vec2, offset_vertices_2d

PRECISION = 1e-3


def test_0_offset():
    vertices = [(1, 2, 3), (5, 2, 3)]
    result = list(offset_vertices_2d(vertices, 0))
    assert result[0] == (1, 2)
    assert result[1] == (5, 2)


def test_2_horiz_vertices_left_offset():
    vertices = [(1, 2), (5, 2)]
    result = list(offset_vertices_2d(vertices, 1))
    assert result[0] == (1, 3)
    assert result[1] == (5, 3)


def test_2_horiz_vertices_right_offset():
    vertices = [(1, 2), (5, 2)]
    result = list(offset_vertices_2d(vertices, -1))
    assert result[0] == (1, 1)
    assert result[1] == (5, 1)


def test_2_vert_vertices_left_offset():
    vertices = [(1, 2), (1, 5)]
    result = list(offset_vertices_2d(vertices, 1))
    assert result[0] == (0, 2)
    assert result[1] == (0, 5)


def test_2_vert_vertices_right_offset():
    vertices = [(1, 2), (1, 5)]
    result = list(offset_vertices_2d(vertices, -1))
    assert result[0] == (2, 2)
    assert result[1] == (2, 5)


def test_3_horiz_collinear_vertices():
    vertices = [(1, 2), (5, 2), (9, 2)]
    result = list(offset_vertices_2d(vertices, 1))
    assert result[0] == (1, 3)
    assert result[1] == (5, 3)
    assert result[2] == (9, 3)


def test_3_vert_collinear_vertices():
    vertices = [(1, 2), (1, 5), (1, 9)]
    result = list(offset_vertices_2d(vertices, 1))
    assert result[0] == (0, 2)
    assert result[1] == (0, 5)
    assert result[2] == (0, 9)


def test_3_vertices():
    vertices = [(0, 0), (300, 150), (450, 50)]
    result = list(offset_vertices_2d(vertices, 10))
    assert result[0].isclose(Vec2((-4.4721, 8.9443)), abs_tol=PRECISION)
    assert result[1].isclose(Vec2((300.7184, 161.5396)), abs_tol=PRECISION)
    assert result[2].isclose(Vec2((455.547, 58.3205)), abs_tol=PRECISION)


def test_closed_square_inside():
    vertices = [(0, 0), (5, 0), (5, 5), (0, 5)]
    result = list(offset_vertices_2d(vertices, 1, closed=True))
    assert result[0] == (1, 1)
    assert result[1] == (4, 1)
    assert result[2] == (4, 4)
    assert result[3] == (1, 4)


def test_closed_triangle_inside():
    vertices = [(0, 0), (5, 0), (2.5, 5)]
    result = list(offset_vertices_2d(vertices, 1, closed=True))
    assert result[0].isclose(Vec2((1.618, 1)), abs_tol=PRECISION)
    assert result[1].isclose(Vec2((3.382, 1)), abs_tol=PRECISION)
    assert result[2].isclose(Vec2((2.5, 2.7639)), abs_tol=PRECISION)


def test_closed_shape_with_collinear_last_segment():
    vertices = [(0, 0), (5, 0), (5, 5), (-5, 5), (-5, 0)]
    result = list(offset_vertices_2d(vertices, 1, closed=True))
    assert len(result) == len(vertices)
    assert result[0] == (0, 1)
    assert result[1] == (4, 1)
    assert result[2] == (4, 4)
    assert result[3] == (-4, 4)
    assert result[4] == (-4, 1)


def test_3_horiz_collinear_vertices_closed():
    vertices = [(1, 2), (5, 2), (9, 2)]
    result = list(offset_vertices_2d(vertices, 1, closed=True))
    assert len(result) == len(vertices) + 2  # get 2 extra vertices
    # but the first vertex, would be expected as last vertex
    assert result[0] == (1, 1)
    assert result[1] == (1, 3)
    assert result[2] == (5, 3)
    # closing segment: (9, 2) -> (1, 2)
    assert result[3] == (9, 3)
    assert result[4] == (9, 1)


def test_shallow_angle_intersection():
    vertices = [(0, 0), (10, 0), (20, 1e-9)]
    result = list(offset_vertices_2d(vertices, 1))
    assert len(result) == 3
    assert result[0].isclose(Vec2(0, 1), abs_tol=1e-12)
    assert result[1].isclose(Vec2(9.9999999999, 1), abs_tol=1e-9)
    assert result[2].isclose(Vec2(19.9999999999, 1.000000001), abs_tol=1e-9)


class TestValidation:
    def test_accepts_numpy_array_input(self):
        vertices = np.array([[0, 0], [5, 0], [5, 5], [0, 5]], dtype=float)
        result = list(offset_vertices_2d(vertices, 1, closed=True))
        assert result == [Vec2(1, 1), Vec2(4, 1), Vec2(4, 4), Vec2(1, 4)]

    @pytest.mark.parametrize("vertices", [[], [(0, 0)]])
    def test_rejects_fewer_than_two_vertices(self, vertices):
        with pytest.raises(ValueError, match="2 or more vertices required"):
            list(offset_vertices_2d(vertices, 1))

    @pytest.mark.parametrize(
        "vertex",
        [
            (math.nan, 0),
            (0, math.nan),
            (math.inf, 0),
            (0, -math.inf),
        ],
    )
    def test_rejects_non_finite_vertices(self, vertex):
        with pytest.raises(ValueError):
            list(offset_vertices_2d([(0, 0), vertex], 1))

    @pytest.mark.parametrize(
        "vertices",
        [
            [("a", "b"), (1, 0)],
            [(0, 0), None],
            [object(), (1, 0)],
        ],
    )
    def test_rejects_invalid_vertex_types(self, vertices):
        with pytest.raises(TypeError):
            list(offset_vertices_2d(vertices, 1))

    @pytest.mark.parametrize(
        "offset",
        [math.nan, math.inf, -math.inf, 10**400],
    )
    def test_rejects_non_finite_offset(self, offset):
        with pytest.raises(ValueError):
            list(offset_vertices_2d([(0, 0), (1, 0)], offset))

    @pytest.mark.parametrize("offset", ["1", None, 1 + 2j])
    def test_rejects_invalid_offset_types(self, offset):
        with pytest.raises(TypeError):
            list(offset_vertices_2d([(0, 0), (1, 0)], offset))

    @pytest.mark.parametrize("dtype", [object, "U1", bool, complex])
    def test_rejects_numpy_array_with_invalid_dtype(self, dtype):
        vertices = np.zeros((2, 2), dtype=dtype)
        with pytest.raises(TypeError):
            list(offset_vertices_2d(vertices, 1))

    @pytest.mark.parametrize(
        "shape",
        [(2,), (2, 2, 2), (2, 1), (0, 1)],
    )
    def test_rejects_numpy_array_with_invalid_shape(self, shape):
        vertices = np.zeros(shape)
        with pytest.raises(ValueError):
            list(offset_vertices_2d(vertices, 1))

    def test_rejects_numpy_array_with_non_finite_values(self):
        vertices = np.array([[0.0, 0.0], [1.0, math.nan]])
        with pytest.raises(ValueError):
            list(offset_vertices_2d(vertices, 1))

    @pytest.mark.parametrize(
        "vertices, offset, error_type",
        [
            ([(0, 0), (math.nan, 0)], 1, ValueError),
            ([(0, 0), (1, 0)], math.inf, ValueError),
            ([(0, 0), (1, 0)], "1", TypeError),
            ([("a", "b"), (1, 0)], 1, TypeError),
            ([(0, 0)], 1, ValueError),
            (np.zeros((2, 1)), 1, ValueError),
        ],
    )
    def test_validates_before_first_yield(self, vertices, offset, error_type):
        result = offset_vertices_2d(vertices, offset)
        with pytest.raises(error_type):
            next(result)


class TestDuplicateVertices:
    def test_skips_duplicate_open_vertices(self):
        vertices = [(0, 0), (1, 0), (1, 0), (2, 0)]
        result = list(offset_vertices_2d(vertices, 1))
        assert result == [Vec2(0, 1), Vec2(1, 1), Vec2(2, 1)]

    def test_skips_duplicate_closed_vertices(self):
        vertices = [(0, 0), (5, 0), (5, 0), (5, 5), (0, 5)]
        result = list(offset_vertices_2d(vertices, 1, closed=True))
        assert result == [Vec2(1, 1), Vec2(4, 1), Vec2(4, 4), Vec2(1, 4)]

    def test_skips_duplicate_closing_vertex(self):
        vertices = [(0, 0), (5, 0), (5, 5), (0, 5), (0, 0)]
        result = list(offset_vertices_2d(vertices, 1, closed=True))
        assert result == [Vec2(1, 1), Vec2(4, 1), Vec2(4, 4), Vec2(1, 4)]

    @pytest.mark.parametrize(
        "vertices",
        [
            [(1, 1), (1, 1)],
            [(1, 1), (1, 1), (1, 1)],
        ],
    )
    @pytest.mark.parametrize("closed", [False, True])
    def test_all_identical_vertices_raise(self, vertices, closed):
        with pytest.raises(ValueError, match="distinct"):
            list(offset_vertices_2d(vertices, 1, closed=closed))


class TestLargeCoordinates:
    @pytest.mark.parametrize("add_closing_vertex", [False, True])
    def test_far_from_origin_rotated_closed_polygon(self, add_closing_vertex):
        angle = math.radians(30)
        cos_angle = math.cos(angle)
        sin_angle = math.sin(angle)
        base = Vec2(1e12, 1e12)
        vertices = []
        for x, y in [(0, 0), (10, 0), (10, 10), (0, 10)]:
            vertices.append(
                Vec2(
                    base.x + x * cos_angle - y * sin_angle,
                    base.y + x * sin_angle + y * cos_angle,
                )
            )
        if add_closing_vertex:
            vertices.append(vertices[0])

        result = list(offset_vertices_2d(vertices, 1, closed=True))
        assert len(result) == 4
        assert all(point.is_finite for point in result)
        assert all(point.distance(base) < 20 for point in result)

    def test_u_turn_at_large_coordinates_keeps_extra_vertex(self):
        base = 1e12
        vertices = [(base, base), (base + 10, base), (base, base)]
        result = list(offset_vertices_2d(vertices, 1))
        assert len(result) == 4
        assert result[0].isclose(Vec2(base, base + 1), abs_tol=1e-6)
        assert result[1].isclose(Vec2(base + 10, base + 1), abs_tol=1e-6)
        assert result[2].isclose(Vec2(base + 10, base - 1), abs_tol=1e-6)
        assert result[3].isclose(Vec2(base, base - 1), abs_tol=1e-6)

    @pytest.mark.parametrize(
        "vertices, offset, closed, expected",
        [
            pytest.param(
                [(-1.5e308, 0), (1.5e308, 0), (0, 1.5e308)],
                1.0,
                False,
                [(-1.5e308, 1.0), (1.5e308, 1.0), (0.0, 1.5e308)],
                id="huge-open-triangle",
            ),
            pytest.param(
                [(-1.5e308, 0), (1.5e308, 0), (0, 1.5e308)],
                1.0,
                True,
                [(-1.5e308, 1.0), (1.5e308, 1.0), (0.0, 1.5e308)],
                id="huge-closed-triangle",
            ),
            pytest.param(
                [(-1.5e308, 0), (1.5e308, 0), (1.5e308, 1.5e308)],
                1e300,
                False,
                [
                    (-1.5e308, 1e300),
                    (1.5e308 - 1e300, 1e300),
                    (1.5e308 - 1e300, 1.5e308),
                ],
                id="huge-offset-angle",
            ),
            pytest.param(
                [(0, 0), (1, 0)],
                1.7e308,
                False,
                [(0.0, 1.7e308), (1.0, 1.7e308)],
                id="huge-offset-open-line",
            ),
            pytest.param(
                [(0, 0), (1, 0), (0, 1)],
                1.7e308,
                True,
                "offset geometry produces a zero-length segment",
                id="huge-offset-closed-triangle",
            ),
            pytest.param(
                [(0, 0), (5e-324, 0)],
                1.0,
                False,
                [(0.0, 1.0), (5e-324, 1.0)],
                id="subnormal-geometry",
            ),
            pytest.param(
                [(0, 0), (1e-320, 0), (1e-320, 1e-320), (0, 1e-320)],
                1e-320,
                True,
                [
                    (1e-320, 1e-320),
                    (0.0, 1e-320),
                    (0.0, 0.0),
                    (1e-320, 0.0),
                ],
                id="subnormal-square",
            ),
            pytest.param(
                [(0, 0), (1e-300, 0), (1e-300, 1e-300), (0, 1e-300)],
                1e300,
                False,
                [
                    (0.0, 1e300),
                    (-1e300, 1e300),
                    (-1e300, -1e300),
                    (0.0, -1e300),
                ],
                id="tiny-shape-huge-offset",
            ),
        ],
    )
    def test_extreme_geometry_outcomes(self, vertices, offset, closed, expected):
        _assert_extreme_outcome(vertices, offset, closed, expected)

    def test_huge_offset_open_line(self):
        result = list(offset_vertices_2d([(0, 0), (1, 0)], 1e308))
        assert result == [Vec2(0, 1e308), Vec2(1, 1e308)]

    @pytest.mark.parametrize("offset", [5e-324, -5e-324])
    def test_non_zero_offset_underflow_raises(self, offset):
        vertices = [(0, 0), (-1.5e308, 0), (0, -1.5e308)]
        with pytest.raises(ValueError, match="offset geometry underflows to zero"):
            list(offset_vertices_2d(vertices, offset))

    @pytest.mark.parametrize(
        "vertices, offset, closed, expected",
        [
            pytest.param(
                [(0, 0), (5, 0), (5, 5), (0, 5)],
                1,
                True,
                [(1, 1), (4, 1), (4, 4), (1, 4)],
                id="square",
            ),
            pytest.param(
                [(-1.5e308, 0), (1.5e308, 0), (0, 1.5e308)],
                1,
                False,
                [(-1.5e308, 1.0), (1.5e308, 1.0), (0.0, 1.5e308)],
                id="huge-open-triangle",
            ),
            pytest.param(
                [(0, 0), (5e-324, 0)],
                1,
                False,
                [(0.0, 1.0), (5e-324, 1.0)],
                id="subnormal-geometry",
            ),
            pytest.param(
                [(0, 0), (1, 0)],
                1.7e308,
                False,
                [(0.0, 1.7e308), (1.0, 1.7e308)],
                id="huge-offset-open-line",
            ),
        ],
    )
    def test_extreme_cases_are_warning_clean(self, vertices, offset, closed, expected):
        with warnings.catch_warnings():
            warnings.simplefilter("error")
            _assert_extreme_outcome(vertices, offset, closed, expected)


def _assert_extreme_outcome(vertices, offset, closed, expected):
    if isinstance(expected, str):
        with pytest.raises(ValueError, match=expected):
            list(offset_vertices_2d(vertices, offset, closed=closed))
        return
    result = list(offset_vertices_2d(vertices, offset, closed=closed))
    assert len(result) == len(expected)
    for point, expected_point in zip(result, expected):
        assert point.is_finite
        assert point.isclose(Vec2(expected_point), rel_tol=1e-9, abs_tol=0.0)
