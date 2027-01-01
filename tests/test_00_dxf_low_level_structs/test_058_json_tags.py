# Copyright (c) 2024, Manfred Moitzi
# License: MIT License
import pytest

import json
import ezdxf
from ezdxf.document import export_json_tags, load_json_tags
from ezdxf.lldxf.const import DXFStructureError
from ezdxf.lldxf.tagger import json_tag_loader


@pytest.fixture(scope="module")
def doc():
    return ezdxf.new()


def test_export_json_tags(doc):
    result = export_json_tags(doc, compact=False)
    data = json.loads(result)

    assert isinstance(data, list)
    assert data[0] == [0, "SECTION"]
    assert data[1] == [2, "HEADER"]
    assert data[2] == [9, "$ACADVER"]
    assert data[3] == [1, doc.dxfversion]
    assert data[-1] == [0, "EOF"]


def test_export_compact_json_tags(doc):
    result = export_json_tags(doc, compact=True)
    data = json.loads(result)

    assert isinstance(data, list)
    assert data[0] == [0, "SECTION"]
    assert data[1] == [2, "HEADER"]
    assert data[12] == [9, "$INSBASE"]
    assert data[13] == [10, [0, 0, 0]]
    assert data[-1] == [0, "EOF"]


@pytest.mark.parametrize("compact", [True, False])
def test_export_json_tags_escapes_string_values(compact):
    content = 'first\\Psecond "quoted"'
    doc = ezdxf.new()
    doc.modelspace().add_mtext(content)
    data = json.loads(export_json_tags(doc, compact=compact))
    loaded_doc = load_json_tags(data)

    assert loaded_doc.modelspace()[0].text == content


def test_load_json_tags(doc):
    data_str = export_json_tags(doc, compact=False)
    data = json.loads(data_str)
    tags = list(json_tag_loader(data))

    assert len(tags) == len(data)


def test_load_compact_json_tags():
    data = [[10, [1, 3, 5]]]
    tags = list(json_tag_loader(data))

    assert len(tags) == 3
    assert tags[0] == (10, 1)
    assert tags[1] == (20, 3)
    assert tags[2] == (30, 5)


def test_load_dxf_document_from_json_tags(doc):
    data_str = export_json_tags(doc, compact=False)
    data = json.loads(data_str)
    loaded_doc = load_json_tags(data)

    assert doc.dxfversion == loaded_doc.dxfversion


def test_load_dxf_document_from_compact_json_tags(doc):
    data_str = export_json_tags(doc, compact=True)
    data = json.loads(data_str)
    loaded_doc = load_json_tags(data)

    assert doc.dxfversion == loaded_doc.dxfversion


@pytest.mark.parametrize(
    "entry",
    [
        "not a pair",
        [1],
        [1, 2, 3],
        [],
        None,
        {"0": "EOF"},
    ],
)
def test_json_tag_loader_rejects_malformed_entries(entry):
    with pytest.raises(DXFStructureError):
        list(json_tag_loader([entry]))


def test_json_tag_loader_rejects_non_sequence_data():
    with pytest.raises(DXFStructureError):
        list(json_tag_loader(None))


@pytest.mark.parametrize("code", [True, False, -1, 1072, "0", 1.0, None])
def test_json_tag_loader_rejects_invalid_group_codes(code):
    with pytest.raises(DXFStructureError):
        list(json_tag_loader([[code, "VALUE"]]))


@pytest.mark.parametrize(
    "entry",
    [
        [0, None],
        [0, {"value": "x"}],
        [1, [1, 2]],
        [40, True],
        [40, float("nan")],
        [40, float("inf")],
        [310, b"FF"],
        [70, 1.5],
        [70, 1.0],
        [70, -2.5],
    ],
)
def test_json_tag_loader_rejects_invalid_values(entry):
    with pytest.raises(DXFStructureError):
        list(json_tag_loader([entry]))


def test_json_tag_loader_accepts_integer_for_integer_group_code():
    tags = list(json_tag_loader([[70, 1], [70, "2"]]))
    assert tags == [(70, 1), (70, "2")]


@pytest.mark.parametrize(
    "value",
    [
        [],
        [1],
        [1, 2, 3, 4],
        [1, "2"],
        [1, None],
        [1, True],
        [1, float("nan")],
        [1, float("inf")],
    ],
)
def test_json_tag_loader_rejects_invalid_point_coordinates(value):
    with pytest.raises(DXFStructureError):
        list(json_tag_loader([[10, value]]))


def test_json_tag_loader_accepts_two_coordinate_point():
    tags = list(json_tag_loader([[11, [1, 2]]]))
    assert tags == [(11, 1), (21, 2)]


if __name__ == "__main__":
    pytest.main([__file__])
