# Copyright (c) 2018-2024 Manfred Moitzi
# License: MIT License
from array import array
from decimal import Decimal, localcontext
import math
import warnings

import numpy as np
import pytest

from ezdxf.acc import USE_C_EXT
from ezdxf.lldxf.packedtags import TagArray, TagList, VertexArray
from ezdxf.lldxf.extendedtags import ExtendedTags
from ezdxf.lldxf.tagwriter import TagCollector
from ezdxf.math import UCS, Matrix44, Vec2, Vec3, close_vectors
from ezdxf.math._matrix44 import Matrix44 as PyMatrix44

matrix44_classes = [PyMatrix44]
if USE_C_EXT:
    from ezdxf.acc.matrix44 import Matrix44 as CMatrix44

    matrix44_classes.append(CMatrix44)


@pytest.fixture(params=matrix44_classes)
def matrix44_cls(request):
    return request.param


@pytest.fixture()
def numbers():
    return [1, 2, 3, 4]


def spline_vertices() -> VertexArray:
    tags = ExtendedTags.from_text(SPLINE).get_subclass("AcDbSpline")
    return VertexArray(tag.value for tag in tags if tag.code == 10)


class VertexArray2D(VertexArray):
    VERTEX_SIZE = 2


class VertexArray5(VertexArray):
    VERTEX_SIZE = 5


def test_tag_array_init(numbers):
    array = TagArray(data=numbers)
    for index, value in enumerate(array.values):
        assert value == numbers[index]


def test_tag_array_accepts_ndarray_and_generator():
    values = np.array([1, 2, 3, 4], dtype=np.int64)
    assert list(TagArray(data=values).values) == [1, 2, 3, 4]
    assert list(TagArray(data=(value for value in range(4))).values) == [0, 1, 2, 3]
    assert list(TagArray().values) == []


def test_tag_list_accepts_ndarray_and_generator():
    values = np.array([1, 2, 3], dtype=np.int64)
    assert TagList(data=values).values == [1, 2, 3]
    assert TagList(data=(value for value in range(3))).values == [0, 1, 2]
    assert TagList().values == []


def test_tag_array_clone(numbers):
    array = TagArray(data=numbers)
    array2 = array.clone()
    array2.values[-1] = 9999
    assert array.values[:-1] == array2.values[:-1]
    assert array.values[-1] != array2.values[-1]


def test_tag_list_clone_is_deep_copy():
    source = TagList(data=[array("B", [1, 2]), [3, 4]])
    cloned = source.clone()
    assert isinstance(cloned, TagList)
    cloned.values[0][0] = 9
    cloned.values[1].append(5)
    assert list(source.values[0]) == [1, 2]
    assert source.values[1] == [3, 4]


def test_inherited_array(numbers):
    class FloatArray(TagArray):
        DTYPE = "f"

    floats = FloatArray(data=numbers)
    for index, value in enumerate(floats.values):
        assert value == numbers[index]


def test_vertex_array_basics():
    vertices = spline_vertices()
    assert len(vertices) == 7
    points = list(vertices)
    assert len(points) == 7
    assert all(isinstance(vertex, tuple) for vertex in points)
    assert isinstance(vertices[0], tuple)
    assert isinstance(vertices[0:2], list)
    assert all(isinstance(vertex, tuple) for vertex in vertices[0:2])
    assert tuple(vertices[0]) == (0.0, 0.0, 0.0)
    assert tuple(vertices[1]) == (10.0, 10.0, 10.0)
    # test negative index
    assert tuple(vertices[-1]) == (60.0, 60.0, 60.0)
    with pytest.raises(IndexError):
        _ = vertices[-8]
    with pytest.raises(IndexError):
        _ = vertices[8]


def test_vertex_array_indexing_returns_copies():
    vertices = VertexArray(data=[(1, 2, 3)])
    row = vertices[0]
    with pytest.raises(TypeError):
        row[0] = 999  # type: ignore
    rows = vertices[0:1]
    with pytest.raises(TypeError):
        rows[0][0] = 999  # type: ignore
    for item in vertices:
        with pytest.raises(TypeError):
            item[0] = 999  # type: ignore
    assert vertices[0] == (1, 2, 3)


def test_vertex_array_accepts_ndarray_and_generator():
    source = np.array([[1.0, 2.0, 3.0], [4.0, 5.0, 6.0]])
    source.setflags(write=False)
    vertices = VertexArray(source)
    assert len(vertices) == 2
    assert vertices.values.dtype == np.float64
    assert vertices.values.flags.c_contiguous
    assert vertices.values.flags.writeable
    assert vertices[0] == (1, 2, 3)

    source = np.array([[1.0, 2.0, 3.0]])
    vertices = VertexArray(source)
    source[0, 0] = 99.0
    assert vertices[0] == (1, 2, 3)

    generated = VertexArray((tuple(row) for row in [(7, 8, 9), (10, 11, 12)]))
    assert generated[1] == (10, 11, 12)


def test_vertex_array_accepts_vector_rows():
    vertices = VertexArray(data=[Vec3(1, 2, 3), Vec3(4, 5, 6)])
    assert list(vertices) == [(1, 2, 3), (4, 5, 6)]
    vertices_2d = VertexArray2D(data=[Vec2(1, 2), Vec2(3, 4)])
    assert list(vertices_2d) == [(1, 2), (3, 4)]


def test_vertex_array_advanced():
    vertices = spline_vertices()
    # append()
    vertices.append((70, 70, 70))
    assert len(vertices) == 8
    assert tuple(vertices[-1]) == (70.0, 70.0, 70.0)

    # set vertex
    vertices[0] = (7, 6, 5)
    assert tuple(vertices[0]) == (7, 6, 5)
    assert len(vertices) == 8

    # clear()
    vertices.clear()
    assert len(vertices) == 0
    assert vertices.values.shape == (0, 3)

    # extend()
    vertices.extend([(0, 0, 0), (1, 2, 3), (4, 5, 6)])
    assert len(vertices) == 3
    assert tuple(vertices[0]) == (0, 0, 0)
    assert tuple(vertices[1]) == (1, 2, 3)
    assert tuple(vertices[2]) == (4, 5, 6)


def test_vertex_array_empty_storage(matrix44_cls):
    vertices = VertexArray()
    assert vertices.values.shape == (0, 3)
    vertices.extend([])
    assert vertices.values.shape == (0, 3)
    vertices.transform(matrix44_cls.translate(1, 2, 3))
    assert vertices.values.shape == (0, 3)

    vertices.extend([(1, 2, 3)])
    vertices.extend([])
    assert len(vertices) == 1
    del vertices[0]
    assert vertices.values.shape == (0, 3)
    vertices.transform(matrix44_cls.translate(1, 2, 3))
    assert vertices.values.shape == (0, 3)
    vertices.clear()
    assert vertices.values.shape == (0, 3)


def test_vertex_array_empty_ndarray_shape():
    vertices = VertexArray(data=np.empty((0, 3), dtype=np.float64))
    assert vertices.values.shape == (0, 3)
    with pytest.raises(ValueError):
        VertexArray(data=np.empty((0, 2), dtype=np.float64))
    with pytest.raises(ValueError):
        VertexArray(data=np.empty((0,), dtype=np.float64))


@pytest.mark.parametrize(
    "data",
    [
        [1, 2, 3],
        [(1, 2)],
        [(1, 2, 3, 4)],
        [[1, 2, 3], [4, 5]],
        np.empty((0, 2), dtype=np.float64),
        np.empty((0,), dtype=np.float64),
    ],
)
def test_vertex_array_rejects_invalid_constructor_shape(data):
    with pytest.raises(ValueError):
        VertexArray(data=data)


@pytest.mark.parametrize(
    "data",
    [
        np.array([[1 + 2j, 2, 3]]),
        np.array([[True, False, True]]),
        np.array([["1", "2", "3"]]),
        np.array([[1, 2, 3]], dtype=object),
        np.array([[1, 2, 3]], dtype="datetime64[D]"),
        np.array([[1, 2, 3]], dtype="timedelta64[D]"),
        [[1 + 2j, 2, 3]],
        [[True, False, True]],
        [[1, True, 2]],
        [[1.0, False, 3.0]],
        [["1", "2", "3"]],
        [[object(), 2, 3]],
        [np.array([1 + 2j, 2, 3])],
        [np.array([1, 2, 3], dtype="timedelta64[D]")],
    ],
)
def test_vertex_array_rejects_non_real_input(data):
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        with pytest.raises(TypeError):
            VertexArray(data=data)


@pytest.mark.parametrize(
    "dtype",
    ["bool", "complex128", "object", "S3", "U3", "datetime64[D]", "timedelta64[D]"],
)
def test_vertex_array_rejects_empty_ndarray_with_non_real_dtype(dtype):
    with pytest.raises(TypeError):
        VertexArray(data=np.empty((0, 3), dtype=dtype))


@pytest.mark.parametrize("data", ["abc", b"abc", bytearray(b"abc")])
def test_vertex_array_rejects_top_level_non_real_data(data):
    with pytest.raises(TypeError, match="vertex data must contain real numbers"):
        VertexArray(data=data)


def test_vertex_array_rejects_non_iterable_data():
    with pytest.raises(TypeError, match="iterable of vertex rows"):
        VertexArray(data=42)  # type: ignore


@pytest.mark.parametrize(
    "row",
    [
        {1, 2, 3},
        frozenset({1, 2, 3}),
        {1: 0, 2: 0, 3: 0},
    ],
)
def test_vertex_array_rejects_unordered_rows(row):
    with pytest.raises(TypeError, match="ordered sequence"):
        VertexArray(data=[row])
    vertices = VertexArray(data=[(1, 2, 3)])
    with pytest.raises(TypeError, match="ordered sequence"):
        vertices.append(row)  # type: ignore
    assert vertices[0] == (1, 2, 3)


@pytest.mark.parametrize(
    "point",
    [
        (1 + 2j, 2, 3),
        (True, False, True),
        ("1", "2", "3"),
        (object(), 2, 3),
    ],
)
def test_vertex_array_mutators_reject_non_real_input(point):
    vertices = VertexArray(data=[(1, 2, 3)])
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        with pytest.raises(TypeError):
            vertices.append(point)
        with pytest.raises(TypeError):
            vertices.extend([point])
        with pytest.raises(TypeError):
            vertices.insert(0, point)
        with pytest.raises(TypeError):
            vertices[0] = point
    assert vertices[0] == (1, 2, 3)


def test_vertex_array_rejects_invalid_shapes_in_mutators():
    vertices = VertexArray(data=[(1, 2, 3)])
    with pytest.raises(ValueError):
        vertices.extend([1, 2, 3])
    with pytest.raises(ValueError):
        vertices.extend([(1, 2)])
    with pytest.raises(ValueError):
        vertices.append((1, 2))
    with pytest.raises(ValueError):
        vertices.insert(0, (1, 2))
    with pytest.raises(ValueError):
        vertices[0] = (1, 2, 3, 4)
    with pytest.raises(TypeError):
        vertices[0:1] = [(1, 2, 3)]
    assert len(vertices) == 1
    assert vertices[0] == (1, 2, 3)


@pytest.mark.parametrize("value", [float("nan"), float("inf"), float("-inf")])
def test_vertex_array_rejects_non_finite_values(value):
    with pytest.raises(ValueError):
        VertexArray(data=[(value, 0, 0)])
    vertices = VertexArray(data=[(1, 2, 3)])
    with pytest.raises(ValueError):
        vertices.append((0, value, 0))
    with pytest.raises(ValueError):
        vertices.extend([(0, 0, value)])
    with pytest.raises(ValueError):
        vertices.insert(0, (value, 0, 0))
    with pytest.raises(ValueError):
        vertices[0] = (0, value, 0)
    assert vertices[0] == (1, 2, 3)


def test_vertex_array_delete():
    vertices = spline_vertices()
    assert len(vertices) == 7
    assert tuple(vertices[0]) == (0, 0, 0)
    del vertices[0]
    assert tuple(vertices[0]) == (10, 10, 10)
    assert len(vertices) == 6

    del vertices[1]  # (20, 20, 20)
    assert tuple(vertices[1]) == (30, 30, 30)
    assert len(vertices) == 5


def test_vertex_array_delete_negative_and_out_of_range():
    vertices = VertexArray(data=[(0, 0, 0), (1, 1, 1), (2, 2, 2)])
    del vertices[-1]
    assert list(vertices) == [(0, 0, 0), (1, 1, 1)]
    with pytest.raises(IndexError):
        del vertices[2]
    with pytest.raises(IndexError):
        del vertices[-3]
    del vertices[:]
    assert len(vertices) == 0
    assert vertices.values.shape == (0, 3)
    with pytest.raises(IndexError):
        del vertices[0]


def test_vertex_array_delete_slices():
    tags = ExtendedTags.from_text(SPLINE)
    vertices = VertexArray(
        tag.value for tag in tags.get_subclass("AcDbSpline") if tag.code == 10
    )
    del vertices[:2]
    assert len(vertices) == 5
    assert tuple(vertices[0]) == (20, 20, 20)

    vertices = spline_vertices()
    del vertices[::2]
    assert len(vertices) == 3
    assert tuple(vertices[0]) == (10, 10, 10)
    assert tuple(vertices[1]) == (30, 30, 30)
    assert tuple(vertices[2]) == (50, 50, 50)


def test_vertex_array_insert():
    vertices = spline_vertices()
    assert tuple(vertices[0]) == (0, 0, 0)
    assert tuple(vertices[1]) == (10, 10, 10)
    vertices.insert(1, (-1, -2, -3))
    assert tuple(vertices[0]) == (0, 0, 0)
    assert tuple(vertices[1]) == (-1, -2, -3)
    assert tuple(vertices[2]) == (10, 10, 10)
    assert len(vertices) == 8


def test_vertex_array_insert_empty_negative_and_end():
    vertices = VertexArray()
    vertices.insert(0, (1, 2, 3))
    assert list(vertices) == [(1, 2, 3)]

    vertices = VertexArray(data=[(0, 0, 0), (1, 1, 1), (2, 2, 2)])
    vertices.insert(-1, (9, 9, 9))
    assert list(vertices) == [(0, 0, 0), (1, 1, 1), (9, 9, 9), (2, 2, 2)]
    vertices.insert(-100, (8, 8, 8))
    assert vertices[0] == (8, 8, 8)
    vertices.insert(100, (7, 7, 7))
    assert vertices[-1] == (7, 7, 7)
    assert len(vertices) == 6

    with pytest.raises(TypeError):
        vertices.insert(1.5, (0, 0, 0))
    with pytest.raises(TypeError):
        _ = vertices[1.5]
    with pytest.raises(TypeError):
        del vertices[1.5]
    with pytest.raises(TypeError):
        vertices[1.5] = (0, 0, 0)


def test_vertex_array_to_dxf_tags():
    vertices = spline_vertices()
    tags = TagCollector.dxftags(vertices)
    assert len(tags) == 7 * 3
    assert tags[0] == (10, 0.0)
    assert tags[3] == (10, 10.0)
    assert tags[-1] == (30, 60.0)


def test_vertex_array_export_dxf_2d_and_3d():
    collector = TagCollector()
    VertexArray2D(data=[(1, 2)]).export_dxf(collector, code=12)
    assert [(tag.code, tag.value) for tag in collector.tags] == [
        (12, 1.0),
        (22, 2.0),
    ]
    assert all(type(tag.value) is float for tag in collector.tags)

    collector = TagCollector()
    VertexArray(data=[(1, 2, 3)]).export_dxf(collector)
    assert [(tag.code, tag.value) for tag in collector.tags] == [
        (10, 1.0),
        (20, 2.0),
        (30, 3.0),
    ]
    assert all(type(tag.value) is float for tag in collector.tags)


def test_vertext_array_transform_by_ucs():
    vertices = VertexArray()
    vertices.extend([(0, 0, 0), (1, 0, 0), (1, 1, 0)])
    ucs = UCS(origin=(0, 0, 1))
    vertices.transform(ucs.matrix)
    assert Vec3(0, 0, 1).isclose(vertices[0])
    assert Vec3(1, 0, 1).isclose(vertices[1])
    assert Vec3(1, 1, 1).isclose(vertices[2])


def test_vertext_transform():
    vertices = VertexArray()
    vertices.extend([(0, 0, 0), (1, 0, 0), (1, 1, 0)])
    m = Matrix44.translate(0, 0, 1)
    vertices.transform(m)
    assert Vec3(0, 0, 1).isclose(vertices[0])
    assert Vec3(1, 0, 1).isclose(vertices[1])
    assert Vec3(1, 1, 1).isclose(vertices[2])


def test_vertex_array_2d_transform(matrix44_cls):
    vertices = VertexArray2D(data=[(0, 0), (1, 0), (1, 1)])
    vertices.transform(matrix44_cls.translate(2, 3, 0))
    assert list(vertices) == [(2.0, 3.0), (3.0, 3.0), (3.0, 4.0)]
    assert vertices.values.shape == (3, 2)


def test_vertex_array_rejects_unsupported_vertex_size():
    vertices = VertexArray5(data=[(1, 2, 3, 4, 5)])
    with pytest.raises(ValueError):
        vertices.transform(Matrix44.translate(1, 2, 3))
    with pytest.raises(ValueError):
        vertices.export_dxf(TagCollector())
    assert vertices[0] == (1, 2, 3, 4, 5)


@pytest.mark.parametrize(
    "vertex_size, points",
    [
        (2, ((1e7, -2e7), (1e7 + 1.5, -2e7 + 2.5))),
        (
            3,
            (
                (1e7, -2e7, 3e7),
                (1e7 + 1.5, -2e7 + 2.5, 3e7 - 3.5),
            ),
        ),
    ],
)
def test_vertex_array_transform_far_origin(matrix44_cls, vertex_size, points):
    array_class = VertexArray2D if vertex_size == 2 else VertexArray
    vertices = array_class(data=points)
    matrix = matrix44_cls.chain(
        matrix44_cls.z_rotate(angle=np.pi / 7),
        matrix44_cls.translate(100.0, -200.0, 300.0),
    )
    if vertex_size == 2:
        control = list(matrix.fast_2d_transform(points))
    else:
        control = list(matrix.transform_vertices(points))
    vertices.transform(matrix)
    assert close_vectors(control, vertices) is True


@pytest.mark.parametrize(
    "vertex_size, point",
    [
        (2, (1e7 + 1.5, -2e7 + 2.5)),
        (3, (1e7 + 1.5, -2e7 + 2.5, 3e7 - 3.5)),
    ],
)
def test_vertex_array_transform_far_origin_decimal_reference(
    matrix44_cls, vertex_size, point
):
    array_class = VertexArray2D if vertex_size == 2 else VertexArray
    vertices = array_class(data=[point])
    matrix = matrix44_cls.chain(
        matrix44_cls.z_rotate(math.atan2(4.0, 3.0)),
        matrix44_cls.translate(100.0, -200.0, 300.0),
    )
    vertices.transform(matrix)

    with localcontext() as ctx:
        ctx.prec = 40
        x = Decimal(str(point[0]))
        y = Decimal(str(point[1]))
        cos_a = Decimal(3) / Decimal(5)
        sin_a = Decimal(4) / Decimal(5)
        expected = [
            x * cos_a - y * sin_a + Decimal(100),
            x * sin_a + y * cos_a - Decimal(200),
        ]
        if vertex_size == 3:
            expected.append(Decimal(str(point[2])) + Decimal(300))
        for actual, reference in zip(vertices[0], expected):
            assert abs(Decimal(str(actual)) - reference) < Decimal("1e-6")


ROOTDICT = """0
DICTIONARY
5
C
330
0
100
AcDbDictionary
281
1
3
ACAD_COLOR
350
73
3
ACAD_GROUP
350
D
3
ACAD_LAYOUT
350
1A
3
ACAD_MATERIAL
350
72
3
ACAD_MLEADERSTYLE
350
D7
3
ACAD_MLINESTYLE
350
17
3
ACAD_PLOTSETTINGS
350
19
3
ACAD_PLOTSTYLENAME
350
E
3
ACAD_SCALELIST
350
B6
3
ACAD_TABLESTYLE
350
86
3
ACAD_VISUALSTYLE
350
99
3
ACDB_RECOMPOSE_DATA
350
40F
3
AcDbVariableDictionary
350
66
3
DWGPROPS
350
410
"""

SPLINE = """0
SPLINE
5
697
102
{ACAD_REACTORS
330
6E8
102
}
330
1F
100
AcDbEntity
8
1
370
20
100
AcDbSpline
210
0.0
220
0.0
230
1.0
70
8
71
3
72
11
73
7
74
0
42
0.000000001
43
0.0000000001
40
0.0
40
0.0
40
0.0
40
0.0
40
1.0
40
2.0
40
3.0
40
3.0
40
3.0
40
3.0
40
3.0
10
0.0
20
0.0
30
0.0
10
10.
20
10.
30
10.
10
20.
20
20.
30
20.
10
30.
20
30.
30
30.
10
40.
20
40.
30
40.
10
50.
20
50.
30
50.
10
60.
20
60.
30
60.
"""
