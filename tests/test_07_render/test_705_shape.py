# Copyright (c) 2020-2026, Manfred Moitzi
# License: MIT License
import math
import warnings

import numpy as np
import pytest

from ezdxf.math import Vec2
from ezdxf.math.shape import Shape2d
from ezdxf.npshapes import EmptyShapeError


@pytest.fixture()
def square():
    return Shape2d([(0, 0), (1, 0), (1, 1), (0, 1)])


def test_init(square):

    # shape is list like
    assert len(square) == 4

    # elements are Vec2s?
    assert square[0].x == 0
    assert square[0].y == 0
    assert square[2].x == 1
    assert square[2].y == 1

    e = list(square)
    assert len(e) == 4

    square.append((3, 3))
    assert square[-1] == (3, 3)


def test_init_numpy_array():
    data = np.array([(0, 0, 9), (1, 0, 8), (1, 1, 7), (0, 1, 6)], dtype=np.float64)
    shape = Shape2d(data)
    assert shape.vertices == Vec2.list([(0, 0), (1, 0), (1, 1), (0, 1)])
    data[0, 0] = 99
    assert shape[0] == (0, 0)


@pytest.mark.parametrize("vertices", [None, [], (), np.empty((0, 2))])
def test_empty_shape_storage(vertices):
    shape = Shape2d(vertices)
    assert len(shape) == 0
    array = shape.np_vertices.np_vertices()
    assert array.shape == (0, 2)
    assert array.dtype == np.float64


def test_empty_shapes_do_not_share_storage():
    first = Shape2d()
    second = Shape2d([])
    assert first.np_vertices.np_vertices() is not second.np_vertices.np_vertices()
    assert first.np_vertices.np_vertices().base is None
    assert second.np_vertices.np_vertices().base is None


def test_empty_shape_bounding_box_raises_empty_shape_error():
    shape = Shape2d()
    with pytest.raises(EmptyShapeError):
        _ = shape.bounding_box


@pytest.mark.parametrize(
    "point",
    [
        (math.nan, 0),
        (0, math.nan),
        (math.inf, 0),
        (0, -math.inf),
    ],
)
def test_init_rejects_non_finite_vertices(point):
    with pytest.raises(ValueError, match="^vertices must have finite coordinates$"):
        Shape2d([point])
    with pytest.raises(ValueError, match="^vertices must have finite coordinates$"):
        Shape2d(np.array([point], dtype=np.float64))


@pytest.mark.parametrize(
    "array",
    [
        np.array([0.0, 1.0, 2.0]),
        np.array([]),
        np.empty((0,), dtype=np.float64),
    ],
)
def test_init_rejects_1d_numpy_array(array):
    with pytest.raises(ValueError, match="^vertices must be a 2D array$"):
        Shape2d(array)


def test_init_rejects_numpy_array_with_one_column():
    with pytest.raises(ValueError, match="^vertices must have at least 2 columns$"):
        Shape2d(np.ones((2, 1), dtype=np.float64))


def test_init_rejects_numpy_array_with_invalid_dtype():
    with pytest.raises(TypeError, match="^vertices must contain real numbers$"):
        Shape2d(np.array([["0", "0"], ["1", "0"]]))


def test_init_rejects_invalid_vertex_type():
    with pytest.raises(TypeError):
        Shape2d([(0, 0), "12"])


@pytest.mark.parametrize("vertex", [(math.nan, 0), (0, math.inf)])
def test_append_rejects_non_finite_vertex(square, vertex):
    original = square.vertices
    with pytest.raises(ValueError, match="finite"):
        square.append(vertex)
    assert square.vertices == original


def test_append_rejects_invalid_vertex_type(square):
    original = square.vertices
    with pytest.raises(TypeError):
        square.append("12")
    assert square.vertices == original


@pytest.mark.parametrize(
    "vertices",
    [
        [(2, 2), (math.nan, 0)],
        np.array([(2, 2), (0, math.inf)], dtype=np.float64),
    ],
)
def test_extend_rejects_non_finite_vertices_atomically(square, vertices):
    original = square.vertices
    with pytest.raises(ValueError, match="finite"):
        square.extend(vertices)
    assert square.vertices == original


def test_extend_rejects_invalid_iterable_atomically(square):
    def invalid_vertices():
        yield (2, 2)
        yield "12"

    original = square.vertices
    with pytest.raises(TypeError):
        square.extend(invalid_vertices())
    assert square.vertices == original


def test_extend_rejects_1d_numpy_array_atomically(square):
    original = square.vertices
    with pytest.raises(ValueError, match="^vertices must be a 2D array$"):
        square.extend(np.array([0.0, 1.0, 2.0]))
    assert square.vertices == original


def test_extend_list_and_generator(square):
    square.extend([(2, 2), (3, 3)])
    square.extend((x, x) for x in (4, 5))
    assert square[-4:] == Vec2.list([(2, 2), (3, 3), (4, 4), (5, 5)])


def test_extend_numpy_array(square):
    data = np.array([(2, 2, 9), (3, 3, 8)], dtype=np.float64)
    square.extend(data)
    assert square[-2:] == Vec2.list([(2, 2), (3, 3)])


def test_extend_numpy_array_from_empty_shape():
    shape = Shape2d()
    shape.extend(np.array([(1, 2), (3, 4)], dtype=np.float64))
    assert shape.vertices == Vec2.list([(1, 2), (3, 4)])


def test_extend_empty_arrays_keep_storage():
    shape = Shape2d()
    shape.extend([])
    shape.extend(np.empty((0, 2), dtype=np.float64))
    assert shape.np_vertices.np_vertices().shape == (0, 2)


def test_repeated_append_keeps_view_and_copy_independent():
    shape = Shape2d()
    for index in range(100):
        shape.append((index, index))
    array = shape.np_vertices.np_vertices()
    assert array.shape == (100, 2)
    assert len(shape) == 100
    shape.translate((1, 1))
    assert shape[99] == (100, 100)
    clone = shape.copy()
    clone.append((999, 999))
    assert len(shape) == 100
    assert len(clone) == 101
    assert clone[99] == (100, 100)
    assert clone[100] == (999, 999)


def test_append_reuses_storage_capacity():
    shape = Shape2d([(0, 0)])
    shape.append((1, 1))  # grows the backing storage from 1 to 4 rows
    storage = shape.np_vertices._storage
    assert len(storage) == 4
    shape.append((2, 2))
    shape.append((3, 3))
    assert shape.np_vertices._storage is storage
    assert shape.np_vertices.np_vertices().shape == (4, 2)
    shape.append((4, 4))  # grows the backing storage from 4 to 8 rows
    assert shape.np_vertices._storage is not storage
    assert len(shape.np_vertices._storage) == 8
    assert shape.np_vertices.np_vertices().shape == (5, 2)


def test_translate(square):
    square.translate((1, 0))
    assert square[0] == (1, 0)
    assert square[2] == (2, 1)


@pytest.mark.parametrize("vector", [(math.nan, 0), (0, math.inf)])
def test_translate_rejects_non_finite_vector(square, vector):
    original = square.vertices
    with pytest.raises(ValueError, match="^vector must have finite coordinates$"):
        square.translate(vector)
    assert square.vertices == original


@pytest.mark.parametrize("vector", ["12", None, 1.0, object()])
def test_translate_rejects_invalid_vector(square, vector):
    original = square.vertices
    with pytest.raises(TypeError):
        square.translate(vector)
    assert square.vertices == original


def test_scale(square):
    square.scale(sx=2, sy=3)
    assert square[0] == (0, 0)
    assert square[2] == (2, 3)


@pytest.mark.parametrize("kwargs", [{"sx": math.nan}, {"sy": math.inf}])
def test_scale_rejects_non_finite_arguments(square, kwargs):
    original = square.vertices
    with pytest.raises(ValueError):
        square.scale(**kwargs)
    assert square.vertices == original


@pytest.mark.parametrize("kwargs", [{"sx": "2"}, {"sy": None}])
def test_scale_rejects_invalid_arguments(square, kwargs):
    original = square.vertices
    with pytest.raises(TypeError):
        square.scale(**kwargs)
    assert square.vertices == original


def test_scale_uniform(square):
    square.scale_uniform(1.5)
    assert square[0] == (0, 0)
    assert square[2] == (1.5, 1.5)


@pytest.mark.parametrize("scale", [math.nan, math.inf, -math.inf])
def test_scale_uniform_rejects_non_finite_arguments(square, scale):
    original = square.vertices
    with pytest.raises(ValueError, match="^scale must be real number"):
        square.scale_uniform(scale)
    assert square.vertices == original


@pytest.mark.parametrize("scale", ["1.5", None, object()])
def test_scale_uniform_rejects_invalid_arguments(square, scale):
    original = square.vertices
    with pytest.raises(TypeError):
        square.scale_uniform(scale)
    assert square.vertices == original


def test_rotate(square):
    square.rotate(90)
    assert square[0].isclose((0, 0))
    assert square[2].isclose((-1, 1))
    square.rotate(90)
    assert square[0].isclose((0, 0))
    assert square[2].isclose((-1, -1))


def test_rotate_center(square):
    square.translate((2, 2))
    square.rotate(90, center=(2, 2))
    assert square[0].isclose((2, 2))
    assert square[2].isclose((1, 3))


@pytest.mark.parametrize("method_name", ["rotate", "rotate_rad"])
@pytest.mark.parametrize("angle", [math.nan, math.inf, -math.inf])
def test_rotate_rejects_non_finite_angle(square, method_name, angle):
    original = square.vertices
    with pytest.raises(ValueError, match="^angle must be real number"):
        getattr(square, method_name)(angle)
    assert square.vertices == original


@pytest.mark.parametrize("method_name", ["rotate", "rotate_rad"])
@pytest.mark.parametrize("angle", ["90", None, object()])
def test_rotate_rejects_invalid_angle(square, method_name, angle):
    original = square.vertices
    with pytest.raises(TypeError):
        getattr(square, method_name)(angle)
    assert square.vertices == original


@pytest.mark.parametrize("method_name", ["rotate", "rotate_rad"])
@pytest.mark.parametrize("center", [(math.nan, 0), (0, math.inf), "12", object()])
def test_rotate_rejects_invalid_center(square, method_name, center):
    angle = 90 if method_name == "rotate" else math.pi / 2
    original = square.vertices
    with pytest.raises((TypeError, ValueError)):
        getattr(square, method_name)(angle, center=center)
    assert square.vertices == original


@pytest.mark.parametrize(
    "method_name, angle",
    [("rotate", 90), ("rotate_rad", math.pi / 2)],
)
def test_rotate_around_far_center_keeps_precision(method_name, angle):
    x = 1e9
    shape = Shape2d([(x, x), (x + 1, x), (x + 1, x + 1), (x, x + 1)])
    getattr(shape, method_name)(angle, center=(x, x))
    assert shape[0] == Vec2(x, x)
    assert shape[1] == Vec2(x, x + 1)
    assert shape[2] == Vec2(x - 1, x + 1)
    assert shape[3] == Vec2(x - 1, x)


def test_getitem_numpy_integers(square):
    assert square[np.int64(1)] == Vec2(1, 0)
    assert square[np.int32(-1)] == Vec2(0, 1)


def test_getitem_slice(square):
    assert square[1:3] == Vec2.list([(1, 0), (1, 1)])
    assert square[::-1] == Vec2.list([(0, 1), (1, 1), (1, 0), (0, 0)])


def test_getitem_bool_matches_list_indexing(square):
    assert square[True] == square[1]
    assert square[False] == square[0]


@pytest.mark.parametrize("item", [1.0, np.float64(1), "1", None, (1, 2), object()])
def test_getitem_rejects_invalid_index(square, item):
    with pytest.raises(TypeError, match="^item must be an integer$"):
        _ = square[item]


def test_offset(square):
    result = square.offset(0.25, closed=True)
    assert isinstance(result, Shape2d)
    assert result.vertices == Vec2.list(
        [(0.25, 0.25), (0.75, 0.25), (0.75, 0.75), (0.25, 0.75)]
    )
    assert square[0] == (0, 0)


@pytest.mark.parametrize("offset", [math.nan, math.inf, -math.inf])
def test_offset_rejects_non_finite_offset(square, offset):
    with pytest.raises(ValueError, match="^offset must be real number"):
        square.offset(offset)


def test_offset_rejects_invalid_offset_type(square):
    with pytest.raises(TypeError, match="^offset must be real number, not str$"):
        square.offset("1")


def test_offset_rejects_insufficient_vertices():
    with pytest.raises(ValueError):
        Shape2d([(0, 0)]).offset(1.0)


def test_convex_hull(square):
    square.append((0.5, 0.5))
    result = square.convex_hull()
    assert isinstance(result, Shape2d)
    assert result[0] == result[-1]
    assert len(result) == 5


def test_convex_hull_rejects_too_few_unique_points():
    shape = Shape2d([(0, 0), (1, 0), (1, 0)])
    with pytest.raises(ValueError, match="3 or more unique points"):
        shape.convex_hull()


def test_convex_hull_rejects_non_finite_vertices():
    shape = Shape2d([(0, 0), (1, 0), (0, 1)])
    shape.np_vertices.np_vertices()[0, 0] = math.nan
    with pytest.raises(ValueError, match="finite"):
        shape.convex_hull()


def test_transform_overflow_is_warning_clean():
    shape = Shape2d([(1e308, 1e308)])
    with warnings.catch_warnings():
        warnings.simplefilter("error", RuntimeWarning)
        shape.translate((1e308, 1e308))
    assert math.isinf(shape[0].x)
    assert math.isinf(shape[0].y)
