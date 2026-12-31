# Copyright (c) 2018-2019 Manfred Moitzi
# License: MIT License
import pytest

from ezdxf.lldxf.tagger import internal_tag_compiler
from ezdxf.lldxf.types import DXFTag, DXFVertex


def test_init():
    v = DXFVertex(10, (1, 2, 3))
    assert v.value == (1.0, 2.0, 3.0)


def test_clone():
    v = DXFVertex(10, (1, 2, 3))
    v2 = v.clone()
    assert v2.code == v.code
    assert v2.value == v.value


def test_dxf_tags():
    v = DXFVertex(10, (1, 2, 3))
    tags = tuple(v.dxftags())
    assert tags[0] == (10, 1.0)
    assert tags[1] == (20, 2.0)
    assert tags[2] == (30, 3.0)


def test_dxf_string():
    v = DXFVertex(10, (1, 2, 3))
    assert v.dxfstr() == " 10\n1.0\n 20\n2.0\n 30\n3.0\n"


def test_xdata_string():
    v = DXFVertex(1011, (1, 2, 3))
    assert v.dxfstr() == "1011\n1.0\n1021\n2.0\n1031\n3.0\n"


def test_hash_matches_tuple_and_tag_contract():
    v = DXFVertex(10, (1, 2, 3))
    tag = DXFTag(10, (1.0, 2.0, 3.0))
    assert v == (10, (1.0, 2.0, 3.0))
    assert v == tag
    assert hash(v) == hash((10, (1.0, 2.0, 3.0)))
    assert hash(v) == hash(tag)


def test_vertex_works_in_dicts_and_sets_with_equal_tags():
    v = DXFVertex(10, (1, 2, 3))
    tuple_key = (10, (1.0, 2.0, 3.0))
    tag_key = DXFTag(10, (1.0, 2.0, 3.0))
    assert {tuple_key: "tuple"}[v] == "tuple"
    assert {tag_key: "tag"}[v] == "tag"
    assert len({v, tuple_key, tag_key}) == 1
    assert len({DXFVertex(10, (1, 2)), (10, (1.0, 2.0))}) == 1


@pytest.mark.parametrize("coords", [(), (1,), (1, 2, 3, 4)])
def test_rejects_invalid_coordinate_count(coords):
    with pytest.raises(ValueError):
        DXFVertex(10, coords)


@pytest.mark.parametrize("values", [(1,), (1, 2, 3, 4), ()])
def test_rejects_invalid_generator_coordinate_count(values):
    with pytest.raises(ValueError):
        DXFVertex(10, (value for value in values))


@pytest.mark.parametrize("code", [0, 5, 40, 101, 999, 1001])
def test_rejects_non_point_group_code(code):
    with pytest.raises(ValueError):
        DXFVertex(code, (1, 2, 3))


def test_accepts_generator_coordinates():
    v = DXFVertex(10, (str(value) for value in (1, 2)))
    assert v.value == (1.0, 2.0)


@pytest.mark.parametrize("coords", ["12", b"12", bytearray(b"12"), memoryview(b"12")])
def test_rejects_string_and_bytes_coordinates(coords):
    with pytest.raises(TypeError):
        DXFVertex(10, coords)


def test_rejects_none_coordinates():
    with pytest.raises(TypeError):
        DXFVertex(10, None)


def test_large_coordinate_dxfstr_round_trip():
    coords = (123456789012345.67, -987654321098765.4, 1.2345678901234567e15)
    v = DXFVertex(10, coords)
    tags = list(internal_tag_compiler(v.dxfstr()))
    assert len(tags) == 1
    assert isinstance(tags[0], DXFVertex)
    assert tags[0].value == coords
