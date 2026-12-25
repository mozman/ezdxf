# Copyright (c) 2026, Manfred Moitzi
# License: MIT License
from __future__ import annotations
import math

import numpy as np
import pytest

from ezdxf.math import Vec2, Vec3
from ezdxf.math.typesafe_vectors import (
    as_vec2,
    as_vec3,
    as_non_null_vec3,
    as_vec2_list,
    as_vec3_list,
    as_vec2_array,
    as_vec3_array,
)


class TestAsVec2:
    @pytest.mark.parametrize(
        "point, expected",
        [
            ((1, 2), Vec2(1, 2)),
            ([1.5, -2.5], Vec2(1.5, -2.5)),
            (Vec2(3, 4), Vec2(3, 4)),
            (Vec3(3, 4, 5), Vec2(3, 4)),
            (range(2), Vec2(0, 1)),
        ],
    )
    def test_accepts_point_compatible_objects(self, point, expected):
        result = as_vec2(point)
        assert type(result) is Vec2
        assert result == expected

    def test_ignores_z_axis_like_vec2_constructor(self):
        point = (1, 2, 3)
        assert as_vec2(point) == Vec2(point)

    @pytest.mark.parametrize(
        "point",
        [
            (math.nan, 0),
            (0, math.nan),
            (math.inf, 0),
            (0, -math.inf),
            Vec2(math.nan, 0),
        ],
    )
    def test_rejects_non_finite_coordinates(self, point):
        with pytest.raises(ValueError, match="^point must have finite coordinates$"):
            as_vec2(point)

    def test_rejects_coordinate_overflow(self):
        with pytest.raises(ValueError, match="^point must have finite coordinates$"):
            as_vec2((10**400, 0))

    def test_rejects_non_finite_coordinates_with_custom_name(self):
        with pytest.raises(ValueError, match="^start must have finite coordinates$"):
            as_vec2((0, math.inf), "start")

    @pytest.mark.parametrize("point", ["12", None, 1.0, object()])
    def test_rejects_invalid_point_types(self, point):
        with pytest.raises(TypeError):
            as_vec2(point)


class TestAsVec3:
    @pytest.mark.parametrize(
        "point, expected",
        [
            ((1, 2, 3), Vec3(1, 2, 3)),
            ((1, 2), Vec3(1, 2)),
            ([1.5, -2.5, 0.5], Vec3(1.5, -2.5, 0.5)),
            (Vec2(3, 4), Vec3(3, 4)),
            (Vec3(3, 4, 5), Vec3(3, 4, 5)),
        ],
    )
    def test_accepts_point_compatible_objects(self, point, expected):
        result = as_vec3(point)
        assert type(result) is Vec3
        assert result == expected

    @pytest.mark.parametrize(
        "point",
        [
            (math.nan, 0, 0),
            (0, math.inf, 0),
            (0, 0, -math.inf),
            Vec3(0, 0, math.nan),
        ],
    )
    def test_rejects_non_finite_coordinates(self, point):
        with pytest.raises(ValueError, match="^point must have finite coordinates$"):
            as_vec3(point)

    def test_rejects_coordinate_overflow(self):
        with pytest.raises(ValueError, match="^point must have finite coordinates$"):
            as_vec3((10**400, 0, 0))

    def test_rejects_non_finite_coordinates_with_custom_name(self):
        with pytest.raises(ValueError, match="^base must have finite coordinates$"):
            as_vec3((math.inf, 0, 0), "base")

    @pytest.mark.parametrize("point", ["12", None, 1.0, object()])
    def test_rejects_invalid_point_types(self, point):
        with pytest.raises(TypeError):
            as_vec3(point)


class TestAsNonNullVec3:
    @pytest.mark.parametrize(
        "point, expected",
        [
            ((1, 2, 3), Vec3(1, 2, 3)),
            ((1, 2), Vec3(1, 2)),
            (Vec3(3, 4, 5), Vec3(3, 4, 5)),
            ((1e-200, 0, 0), Vec3(1e-200, 0, 0)),
            ((1e-308, 0, 0), Vec3(1e-308, 0, 0)),
            ((1e-320, 0, 0), Vec3(1e-320, 0, 0)),
            ((1e308, 0, 0), Vec3(1e308, 0, 0)),
        ],
    )
    def test_accepts_non_null_point_compatible_objects(self, point, expected):
        result = as_non_null_vec3(point, "axis")
        assert type(result) is Vec3
        assert result == expected

    def test_accepts_custom_default_argument_name(self):
        with pytest.raises(ValueError, match="^point must not be a null vector$"):
            as_non_null_vec3((0, 0, 0))

    def test_rejects_null_vector_with_custom_argument_name(self):
        with pytest.raises(ValueError, match="^axis must not be a null vector$"):
            as_non_null_vec3((0, 0, 0), "axis")

    @pytest.mark.parametrize(
        "point",
        [
            (math.nan, 0, 0),
            (0, math.inf, 0),
            (0, 0, -math.inf),
        ],
    )
    def test_rejects_non_finite_coordinates(self, point):
        with pytest.raises(ValueError, match="^axis must have finite coordinates$"):
            as_non_null_vec3(point, "axis")

    @pytest.mark.parametrize("point", ["12", None, 1.0, object()])
    def test_rejects_invalid_point_types(self, point):
        with pytest.raises(TypeError):
            as_non_null_vec3(point)


class TestAsVec2List:
    def test_accepts_generator_and_ignores_z_axis(self):
        vertices = [(0, 0, 5), (1, 0, 4), (1, 1, 3), (0, 1, 2)]
        result = as_vec2_list(Vec3(vertex) for vertex in vertices)
        assert result == [Vec2(0, 0), Vec2(1, 0), Vec2(1, 1), Vec2(0, 1)]
        assert all(type(vertex) is Vec2 for vertex in result)

    def test_accepts_ndarray_and_slices_extra_columns(self):
        data = np.array(
            [(0.0, 1.0, 9.0), (2.0, 3.0, 8.0), (4.0, 5.0, 7.0)],
            dtype=np.float32,
        )
        assert as_vec2_list(data) == [Vec2(0, 1), Vec2(2, 3), Vec2(4, 5)]

    @pytest.mark.parametrize("vertices", [[], iter(()), np.empty((0, 2))])
    def test_empty_input_returns_empty_list(self, vertices):
        assert as_vec2_list(vertices) == []

    def test_rejects_non_finite_coordinates(self):
        with pytest.raises(ValueError, match="^vertices must have finite coordinates$"):
            as_vec2_list([(0, 0), (1, 0), (math.nan, 1)])
        with pytest.raises(ValueError, match="^points must have finite coordinates$"):
            as_vec2_list(np.array([(math.inf, 0)]), "points")

    def test_rejects_coordinate_overflow(self):
        with pytest.raises(ValueError, match="^vertices must have finite coordinates$"):
            as_vec2_list([(0, 0), (10**400, 1)])

    def test_rejects_invalid_items_and_arrays(self):
        with pytest.raises(TypeError):
            as_vec2_list([(0, 0), "12"])
        with pytest.raises(ValueError):
            as_vec2_list(np.array([0.0, 1.0, 2.0]))
        with pytest.raises(TypeError):
            as_vec2_list(np.array([["0", "0"], ["1", "0"]], dtype=object))


class TestAsVec3List:
    def test_accepts_generator_and_preserves_z_axis(self):
        vertices = [(0, 0, 5), (1, 0, 4), (1, 1, 3), (0, 1, 2)]
        result = as_vec3_list(Vec3(vertex) for vertex in vertices)
        assert result == [Vec3(vertex) for vertex in vertices]
        assert all(type(vertex) is Vec3 for vertex in result)

    def test_accepts_two_column_ndarray_and_pads_z_axis(self):
        data = np.array([(0.0, 1.0), (2.0, 3.0)], dtype=np.float64)
        assert as_vec3_list(data) == [Vec3(0, 1, 0), Vec3(2, 3, 0)]

    @pytest.mark.parametrize(
        "vertices", [[], iter(()), np.empty((0, 3)), np.empty((0, 2))]
    )
    def test_empty_input_returns_empty_list(self, vertices):
        assert as_vec3_list(vertices) == []

    def test_rejects_non_finite_coordinates(self):
        with pytest.raises(ValueError, match="^vertices must have finite coordinates$"):
            as_vec3_list([(0, 0, 0), (1, 0, 0), (math.nan, 1, 0)])
        with pytest.raises(ValueError, match="^points must have finite coordinates$"):
            as_vec3_list(np.array([(0, 0, math.inf)]), "points")

    def test_rejects_coordinate_overflow(self):
        with pytest.raises(ValueError, match="^vertices must have finite coordinates$"):
            as_vec3_list([(0, 0, 0), (10**400, 1, 0)])

    def test_rejects_invalid_items_and_arrays(self):
        with pytest.raises(TypeError):
            as_vec3_list([(0, 0, 0), "12"])
        with pytest.raises(ValueError):
            as_vec3_list(np.array([[0.0], [1.0], [2.0]]))
        with pytest.raises(TypeError):
            as_vec3_list(np.array([["0", "0"], ["1", "0"]], dtype=object))


class TestAsVec2Array:
    def test_accepts_float_array_and_slices_extra_columns(self):
        data = np.array(
            [(0.0, 1.0, 9.0), (2.0, 3.0, 8.0), (4.0, 5.0, 7.0)],
            dtype=np.float32,
        )
        result = as_vec2_array(data)
        assert result.dtype == np.float64
        assert result.shape == (3, 2)
        assert np.array_equal(
            result, np.array([(0, 1), (2, 3), (4, 5)], dtype=np.float64)
        )

    def test_accepts_integer_array(self):
        data = np.array([(0, 1), (2, 3), (4, 5)], dtype=np.int32)
        result = as_vec2_array(data)
        assert result.dtype == np.float64
        assert np.array_equal(
            result, np.array([(0, 1), (2, 3), (4, 5)], dtype=np.float64)
        )

    def test_accepts_non_contiguous_slices(self):
        data = np.array(
            [
                [0.0, 99.0, 0.0],
                [1.0, 99.0, 0.0],
                [1.0, 99.0, 1.0],
                [0.0, 99.0, 1.0],
            ],
            dtype=np.float64,
        )
        view = data[:, ::2]
        assert not view.flags.c_contiguous
        result = as_vec2_array(view)
        assert result.dtype == np.float64
        assert result.shape == (4, 2)
        assert np.array_equal(result, data[:, [0, 2]])

    def test_accepts_generator_and_ignores_z_axis(self):
        vertices = [(0, 0, 5), (1, 0, 4), (1, 1, 3), (0, 1, 2)]
        result = as_vec2_array(Vec3(vertex) for vertex in vertices)
        assert result.dtype == np.float64
        assert result.shape == (4, 2)
        assert np.array_equal(
            result, np.array([(0, 0), (1, 0), (1, 1), (0, 1)], dtype=np.float64)
        )

    def test_accepts_sequence_and_iterator_input(self):
        vertices = [(0, 0), (1, 0), (1, 1)]
        result = as_vec2_array(iter(vertices))
        assert result.dtype == np.float64
        assert np.array_equal(result, np.array(vertices, dtype=np.float64))

    @pytest.mark.parametrize("vertices", [[], iter(())])
    def test_empty_iterable_returns_empty_array(self, vertices):
        result = as_vec2_array(vertices)
        assert result.dtype == np.float64
        assert result.shape == (0, 2)

    def test_numpy_array_can_be_empty_2d(self):
        result = as_vec2_array(np.empty((0, 2), dtype=np.float64))
        assert result.dtype == np.float64
        assert result.shape == (0, 2)

    @pytest.mark.parametrize(
        "vertices",
        [
            np.array([0.0, 1.0, 2.0]),
            np.array([]),
            np.empty((0,), dtype=np.float64),
        ],
    )
    def test_rejects_1d_arrays(self, vertices):
        with pytest.raises(ValueError, match="^vertices must be a 2D array$"):
            as_vec2_array(vertices)

    @pytest.mark.parametrize(
        "vertices",
        [
            np.array([[0.0], [1.0], [2.0]]),
            np.empty((0, 1), dtype=np.float64),
        ],
    )
    def test_rejects_arrays_with_one_column(self, vertices):
        with pytest.raises(ValueError, match="^vertices must have at least 2 columns$"):
            as_vec2_array(vertices)

    @pytest.mark.parametrize(
        "dtype",
        [object, "U4"],
    )
    def test_rejects_arrays_with_invalid_dtype(self, dtype):
        vertices = np.array([["0", "0"], ["1", "0"], ["1", "1"]], dtype=dtype)
        with pytest.raises(TypeError, match="^vertices must contain real numbers$"):
            as_vec2_array(vertices)

    @pytest.mark.parametrize(
        "vertices",
        [
            np.array([(0, 0), (1, 0), (math.nan, 1)], dtype=np.float64),
            np.array([(0, 0), (1, 0), (math.inf, 1)], dtype=np.float64),
            [(0, 0), (1, 0), (math.nan, 1)],
            [(0, 0), (1, 0), (math.inf, 1)],
        ],
    )
    def test_rejects_non_finite_coordinates(self, vertices):
        with pytest.raises(ValueError, match="^vertices must have finite coordinates$"):
            as_vec2_array(vertices)

    def test_uses_custom_argument_name(self):
        with pytest.raises(ValueError, match="^point must have finite coordinates$"):
            as_vec2_array([(math.nan, 0)], "point")
        with pytest.raises(ValueError, match="^points must have finite coordinates$"):
            as_vec2_array(np.array([(math.nan, 0)]), "points")

    def test_rejects_invalid_sequence_items(self):
        with pytest.raises(TypeError):
            as_vec2_array([(0, 0), "12"])

    def test_read_only_non_contiguous_array_is_not_mutated(self):
        data = np.arange(24, dtype=np.float64).reshape(4, 6)
        view = data[:, ::2]
        assert not view.flags.c_contiguous
        expected = view.copy()
        data.flags.writeable = False
        result = as_vec2_array(view)
        assert result.shape == (4, 2)
        assert np.array_equal(result, view[:, :2])
        assert np.array_equal(data, np.arange(24, dtype=np.float64).reshape(4, 6))
        assert np.array_equal(view, expected)


class TestAsVec3Array:
    def test_accepts_float_array_and_slices_extra_columns(self):
        data = np.array(
            [(0.0, 1.0, 2.0, 9.0), (2.0, 3.0, 4.0, 8.0)],
            dtype=np.float32,
        )
        result = as_vec3_array(data)
        assert result.dtype == np.float64
        assert result.shape == (2, 3)
        assert np.array_equal(
            result, np.array([(0, 1, 2), (2, 3, 4)], dtype=np.float64)
        )

    def test_accepts_integer_array(self):
        data = np.array([(0, 1, 2), (3, 4, 5)], dtype=np.int32)
        result = as_vec3_array(data)
        assert result.dtype == np.float64
        assert np.array_equal(
            result, np.array([(0, 1, 2), (3, 4, 5)], dtype=np.float64)
        )

    def test_two_column_array_pads_z_axis(self):
        data = np.array([(0, 1), (2, 3)], dtype=np.float64)
        result = as_vec3_array(data)
        assert result.shape == (2, 3)
        assert np.array_equal(
            result, np.array([(0, 1, 0), (2, 3, 0)], dtype=np.float64)
        )

    def test_accepts_generator_and_preserves_z_axis(self):
        vertices = [(0, 0, 5), (1, 0, 4), (1, 1, 3), (0, 1, 2)]
        result = as_vec3_array(Vec3(vertex) for vertex in vertices)
        assert result.dtype == np.float64
        assert result.shape == (4, 3)
        assert np.array_equal(result, np.array(vertices, dtype=np.float64))

    def test_accepts_sequence_and_iterator_input(self):
        vertices = [(0, 0), (1, 0), (1, 1)]
        result = as_vec3_array(iter(vertices))
        assert result.dtype == np.float64
        assert np.array_equal(
            result, np.array([(0, 0, 0), (1, 0, 0), (1, 1, 0)], dtype=np.float64)
        )

    @pytest.mark.parametrize("vertices", [[], iter(())])
    def test_empty_iterable_returns_empty_array(self, vertices):
        result = as_vec3_array(vertices)
        assert result.dtype == np.float64
        assert result.shape == (0, 3)

    @pytest.mark.parametrize(
        "shape",
        [(0, 3), (0, 2)],
    )
    def test_empty_numpy_array_returns_empty_array(self, shape):
        result = as_vec3_array(np.empty(shape, dtype=np.float64))
        assert result.dtype == np.float64
        assert result.shape == (0, 3)

    @pytest.mark.parametrize(
        "vertices",
        [
            np.array([0.0, 1.0, 2.0]),
            np.array([]),
            np.empty((0,), dtype=np.float64),
        ],
    )
    def test_rejects_1d_arrays(self, vertices):
        with pytest.raises(ValueError, match="^vertices must be a 2D array$"):
            as_vec3_array(vertices)

    @pytest.mark.parametrize(
        "vertices",
        [
            np.array([[0.0], [1.0], [2.0]]),
            np.empty((0, 1), dtype=np.float64),
        ],
    )
    def test_rejects_arrays_with_one_column(self, vertices):
        with pytest.raises(ValueError, match="^vertices must have at least 2 columns$"):
            as_vec3_array(vertices)

    @pytest.mark.parametrize("dtype", [object, "U4"])
    def test_rejects_arrays_with_invalid_dtype(self, dtype):
        vertices = np.array([["0", "0"], ["1", "0"], ["1", "1"]], dtype=dtype)
        with pytest.raises(TypeError, match="^vertices must contain real numbers$"):
            as_vec3_array(vertices)

    @pytest.mark.parametrize(
        "vertices",
        [
            np.array([(0, 0, 0), (1, 0, 0), (math.nan, 1, 0)], dtype=np.float64),
            np.array([(0, 0, 0), (1, 0, 0), (math.inf, 1, 0)], dtype=np.float64),
            [(0, 0, 0), (1, 0, 0), (math.nan, 1, 0)],
            [(0, 0, 0), (1, 0, 0), (math.inf, 1, 0)],
        ],
    )
    def test_rejects_non_finite_coordinates(self, vertices):
        with pytest.raises(ValueError, match="^vertices must have finite coordinates$"):
            as_vec3_array(vertices)

    def test_uses_custom_argument_name(self):
        with pytest.raises(ValueError, match="^point must have finite coordinates$"):
            as_vec3_array([(math.nan, 0, 0)], "point")

    def test_rejects_invalid_sequence_items(self):
        with pytest.raises(TypeError):
            as_vec3_array([(0, 0, 0), "12"])

    def test_read_only_non_contiguous_array_is_not_mutated(self):
        data = np.arange(24, dtype=np.float64).reshape(4, 6)
        view = data[:, ::2]
        assert not view.flags.c_contiguous
        expected = view.copy()
        data.flags.writeable = False
        result = as_vec3_array(view)
        assert result.shape == (4, 3)
        assert np.array_equal(result, view)
        assert np.array_equal(data, np.arange(24, dtype=np.float64).reshape(4, 6))
        assert np.array_equal(view, expected)
