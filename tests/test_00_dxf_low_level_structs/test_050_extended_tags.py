# Created: 30.04.2011, 2018 rewritten for pytest
# Copyright (C) 2011-2027, Manfred Moitzi
# License: MIT License
import pytest
from io import StringIO

from ezdxf.lldxf.tags import Tags, DXFTag
from ezdxf.lldxf.extendedtags import ExtendedTags
from ezdxf.lldxf.const import DXFKeyError, DXFStructureError, DXFValueError
from ezdxf.lldxf.tagwriter import TagWriter


@pytest.fixture
def xtags1():
    return ExtendedTags.from_text(XTAGS1)


def test_init_appdata(xtags1):
    assert len(xtags1.appdata) == 1
    assert xtags1.appdata[0][0] == (102, "{ACAD_XDICTIONARY")


def test_init_with_tags():
    tags = Tags.from_text(XTAGS1)
    xtags = ExtendedTags(tags)
    assert 3 == len(xtags.subclasses)
    assert 1 == len(xtags.xdata)


def test_init_xdata(xtags1):
    assert len(xtags1.xdata) == 1
    assert xtags1.xdata[0][0] == (1001, "RAK")


def test_init_one_tag():
    xtags = ExtendedTags([DXFTag(0, "SECTION")])
    assert xtags.subclasses[0][0] == (0, "SECTION")


def test_appdata_content_count(xtags1):
    xdict = xtags1.appdata[0]
    assert 3 == len(xdict)


def test_appdata_content(xtags1):
    xdict = xtags1.appdata[0]
    assert xdict.get_first_value(360) == "63D5"


def test_tags_skips_appdata_content(xtags1):
    with pytest.raises(DXFValueError):
        xtags1.subclasses[0].get_first_value(360)


def test_xdata_content_count(xtags1):
    rak = xtags1.xdata[0]
    assert 17 == len(rak)


def test_tags_skips_xdata_content(xtags1):
    with pytest.raises(DXFValueError):
        xtags1.subclasses[0].get_first_value(1000)


def test_getitem_layer(xtags1):
    assert xtags1.subclasses[0][0] == (0, "LAYER")


def test_appdata_is_not_part_of_base_class(xtags1):
    assert (102, 0) not in xtags1.subclasses[0]
    assert len(xtags1.subclasses[0]) == 3


def test_getitem_parent(xtags1):
    assert xtags1.subclasses[0][2] == (330, "18")


def test_get_last_item(xtags1):
    assert xtags1.subclasses[0][-1] == (330, "18")


def test_tagscount(xtags1):
    assert 3 == len(xtags1.subclasses[0])


def test_subclass_AcDbSymbolTableRecord(xtags1):
    subclass = xtags1.get_subclass("AcDbSymbolTableRecord")
    assert 1 == len(subclass)


def test_subclass_AcDbLayerTableRecord(xtags1):
    subclass = xtags1.get_subclass("AcDbLayerTableRecord")
    assert 8 == len(subclass)


XTAGS1 = """  0
LAYER
  5
7
102
{ACAD_XDICTIONARY
360
63D5
102
}
330
18
100
AcDbSymbolTableRecord
100
AcDbLayerTableRecord
  2
0
 70
0
 62
7
  6
CONTINUOUS
370
-3
390
8
347
805
1001
RAK
1000
{75-LÄNGENSCHNITT-14
1070
0
1070
7
1000
CONTINUOUS
1071
-3
1071
1
1005
8
1000
75-LÄNGENSCHNITT-14}
1000
{75-LÄNGENSCHNITT-2005
1070
0
1070
7
1000
CONTINUOUS
1071
-3
1071
1
1005
8
1000
75-LÄNGENSCHNITT-2005}
"""


@pytest.fixture
def xtags2():
    return ExtendedTags.from_text(XTAGS2)


def find_xdata(xtags: ExtendedTags, appid: str) -> Tags:
    return next(xdata for xdata in xtags.xdata if xdata[0].value == appid)


def test_xdata_count(xtags2):
    assert 3 == len(xtags2.xdata)


def test_tags_count(xtags2):
    """3 xdata chunks and two 'normal' tag."""
    assert 2 == len(xtags2.subclasses[0])


def test_xdata3_tags(xtags2):
    xdata = find_xdata(xtags2, "XDATA3")
    assert xdata[0] == (1001, "XDATA3")
    assert xdata[1] == (1000, "TEXT-XDATA3")
    assert xdata[2] == (1070, 2)
    assert xdata[3] == (1070, 3)


def test_append_xdata(xtags2):
    xdata = find_xdata(xtags2, "MOZMAN")
    assert 4 == len(xdata)

    xdata.append(DXFTag(1000, "Extended Data String"))
    xdata = find_xdata(xtags2, "MOZMAN")
    assert 5 == len(xdata)

    assert DXFTag(1000, "Extended Data String") == xdata[4]


XTAGS2 = """  0
LAYER
  5
7
1001
RAK
1000
TEXT-RAK
1070
1
1070
1
1001
MOZMAN
1000
TEXT-MOZMAN
1070
2
1070
2
1001
XDATA3
1000
TEXT-XDATA3
1070
2
1070
3
"""


@pytest.fixture
def xtags3():
    return ExtendedTags.from_text(SPECIALCASE_TEXT)


def test_read_tags(xtags3):
    subclass2 = xtags3.get_subclass("AcDbText")
    assert (100, "AcDbText") == subclass2[0]


def test_read_tags_2(xtags3):
    subclass2 = xtags3.get_subclass("AcDbText")
    assert (100, "AcDbText") == subclass2[0]
    assert (1, "Title:") == subclass2[3]


def test_read_tags_3(xtags3):
    subclass2 = xtags3.get_subclass("AcDbText", 3)
    assert (100, "AcDbText") == subclass2[0]
    assert (73, 2) == subclass2[1]


def test_key_error(xtags3):
    with pytest.raises(DXFKeyError):
        xtags3.get_subclass("AcDbText", pos=4)


def test_skip_empty_subclass(xtags3):
    xtags3.subclasses[1] = Tags()  # create empty subclass
    subclass2 = xtags3.get_subclass("AcDbText")
    assert (100, "AcDbText") == subclass2[0]


def test_base_class_name_is_not_a_subclass(xtags3):
    assert xtags3.has_subclass("TEXT") is False
    with pytest.raises(DXFKeyError):
        xtags3.get_subclass("TEXT")


def test_has_subclass(xtags3):
    assert xtags3.has_subclass("AcDbText") is True
    assert xtags3.has_subclass("AcDbLine") is False


def test_get_subclass_requires_subclass_marker(xtags3):
    xtags3.subclasses[1][0] = DXFTag(101, "AcDbEntity")
    assert xtags3.has_subclass("AcDbEntity") is False
    with pytest.raises(DXFKeyError):
        xtags3.get_subclass("AcDbEntity")


@pytest.mark.parametrize("pos", [-1, -10])
def test_get_subclass_rejects_negative_pos(xtags3, pos):
    with pytest.raises(DXFValueError):
        xtags3.get_subclass("AcDbText", pos=pos)


@pytest.mark.parametrize("pos", [True, False, 1.0, "1", None])
def test_get_subclass_rejects_non_int_pos(xtags3, pos):
    with pytest.raises(TypeError):
        xtags3.get_subclass("AcDbText", pos=pos)


SPECIALCASE_TEXT = """  0
TEXT
5
8C9
330
6D
100
AcDbEntity
8
0
100
AcDbText
10
4.30
20
1.82
30
0.0
40
0.125
1
Title:
41
0.85
7
ARIALNARROW
100
AcDbText
73
2
"""


def test_group_code_1000_outside_XDATA():
    tags = ExtendedTags(Tags.from_text(BLOCKBASEPOINTPARAMETER_CVIL_3D_2018))
    assert tags.dxftype() == "BLOCKBASEPOINTPARAMETER"
    assert len(tags.subclasses) == 6
    block_base_point_parameter = tags.get_subclass("AcDbBlockBasepointParameter")
    assert len(block_base_point_parameter) == 3
    assert block_base_point_parameter[0] == (100, "AcDbBlockBasepointParameter")
    assert block_base_point_parameter[1] == (1011, (0.0, 0.0, 0.0))
    assert block_base_point_parameter[2] == (1012, (0.0, 0.0, 0.0))

    block_element = tags.get_subclass("AcDbBlockElement")
    assert block_element[4] == (1071, 0)

    stream = StringIO()
    tagwriter = TagWriter(stream)
    for subclass in tags.subclasses:
        tagwriter.write_tags(subclass)
    lines = stream.getvalue()
    stream.close()
    assert len(lines.split("\n")) == len(
        BLOCKBASEPOINTPARAMETER_CVIL_3D_2018.split("\n")
    )


BLOCKBASEPOINTPARAMETER_CVIL_3D_2018 = """0
BLOCKBASEPOINTPARAMETER
5
4C25
330
4C23
100
AcDbEvalExpr
90
1
98
33
99
4
100
AcDbBlockElement
300
Base Point
98
33
99
4
1071
0
100
AcDbBlockParameter
280
1
281
0
100
AcDbBlock1PtParameter
1010
-3.108080399920343
1020
-0.9562299080084814
1030
0.0
93
0
170
0
171
0
100
AcDbBlockBasepointParameter
1011
0.0
1021
0.0
1031
0.0
1012
0.0
1022
0.0
1032
0.0
"""


def test_xrecord_with_group_code_102():
    tags = ExtendedTags(Tags.from_text(XRECORD_WITH_GROUP_CODE_102))
    assert tags.dxftype() == "XRECORD"
    assert len(tags.appdata) == 1
    assert len(tags.subclasses[0]) == 3
    assert tags.appdata[0][0] == (102, "{ACAD_REACTORS")

    xrecord = tags.get_subclass("AcDbXrecord")
    assert xrecord[2] == (102, "ACAD_ROUNDTRIP_PRE2007_TABLESTYLE")


XRECORD_WITH_GROUP_CODE_102 = """0
XRECORD
5
D9B071D01A0CB6A5
102
{ACAD_REACTORS
330
D9B071D01A0CB69D
102
}
330
D9B071D01A0CB69D
100
AcDbXrecord
280
 1
102
ACAD_ROUNDTRIP_PRE2007_TABLESTYLE
90
    4
91
    0
1

92
    4
93
    0
2

94
    4
95
    0
3

"""


def test_xrecord_with_long_closing_tag():
    tags = ExtendedTags(Tags.from_text(XRECORD_APP_DATA_LONG_CLOSING_TAG))
    assert tags.dxftype() == "XRECORD"
    # real app data just exists only in the base class, app data marker in AcDbXrecord are just tags, interpreted by
    # the associated application
    assert len(tags.appdata) == 1
    assert len(tags.subclasses[1]) == 35


XRECORD_APP_DATA_LONG_CLOSING_TAG = """  0
XRECORD
5
2F9
102
{ACAD_REACTORS
330
2FF
102
}
330
2FF
100
AcDbXrecord
280
1
1
AcDb_Thumbnail_Schema
102
{ATTRRECORD
341
2FA
102
USUAL_102_TAG_INSIDE_APP_DATA
2
AcDbDs::TreatedAsObjectData
280
1
291
1
102
ATTRRECORD}
102
USUAL_102_TAG_OUTSIDE_APP_DATA
102
{ATTRRECORD
341
2FB
2
AcDbDs::Legacy
280
1
291
1
102
ATTRRECORD}
2
AcDbDs::ID
280
10
91
8
102
{ATTRRECORD
341
2FC
2
AcDs:Indexable
280
1
291
1
102
ATTRRECORD}
102
{ATTRRECORD
341
2FD
2
AcDbDs::HandleAttribute
280
7
282
1
102
ATTRRECORD}
2
Thumbnail_Data
280
15
91
0
"""


def test_literal_group_code_102_tag_is_preserved():
    tags = ExtendedTags([DXFTag(0, "LINE"), DXFTag(102, 0)])
    assert tags.subclasses[0][1] == (102, 0)
    assert tags.appdata == []


def test_empty_extended_tags_have_consistent_representation():
    for tags in (ExtendedTags(), ExtendedTags([]), ExtendedTags(Tags())):
        assert len(tags.subclasses) == 1
        assert len(tags.subclasses[0]) == 0
        with pytest.raises(DXFStructureError):
            tags.dxftype()
        assert tags.entity_name() == "<?>"


def test_malformed_base_class():
    tags = ExtendedTags([DXFTag(1, "LINE")])
    with pytest.raises(DXFStructureError):
        tags.dxftype()
    assert tags.entity_name() == "<?>"


@pytest.mark.parametrize(
    "tag",
    [
        DXFTag(100, ""),
        DXFTag(100, 100),
        DXFTag(1001, ""),
        DXFTag(1001, 1001),
        DXFTag(102, "{"),
        DXFTag(102, "{APP}"),
    ],
)
def test_invalid_structure_marker(tag):
    with pytest.raises(DXFStructureError) as exc_info:
        ExtendedTags([DXFTag(0, "LINE"), tag])
    assert repr(tag) in str(exc_info.value)


def test_nested_appdata_marker_raises():
    tags = [
        DXFTag(0, "LINE"),
        DXFTag(102, "{OUTER"),
        DXFTag(102, "{INNER"),
        DXFTag(102, "}"),
        DXFTag(102, "}"),
    ]
    with pytest.raises(DXFStructureError, match="Nested AppData marker"):
        ExtendedTags(tags)


@pytest.mark.parametrize("code", [5, 105])
def test_get_handle_with_only_handle_tag_in_base_class(code):
    tags = ExtendedTags([DXFTag(code, "FF")])
    assert tags.get_handle() == "FF"


POSITION_PREFIX = {
    "base": [DXFTag(0, "TEST")],
    "subclass": [DXFTag(0, "TEST"), DXFTag(100, "AcDbTest")],
    "embedded_object": [DXFTag(0, "TEST"), DXFTag(101, "Embedded Object")],
    "xdata": [DXFTag(0, "TEST"), DXFTag(1001, "APPID")],
}

MARKERS = {
    "subclass": [DXFTag(100, "AcDbNext")],
    "xdata": [DXFTag(1001, "NEXT_APP")],
    "embedded_object": [DXFTag(101, "Embedded Object")],
    "literal_101": [DXFTag(101, "Not Embedded Object")],
    "appdata": [DXFTag(102, "{APP"), DXFTag(102, "}")],
}


@pytest.mark.parametrize("marker", list(MARKERS))
@pytest.mark.parametrize("position", list(POSITION_PREFIX))
def test_marker_matrix(position, marker):
    before = DXFTag(1, "BEFORE")
    after = DXFTag(1, "AFTER")
    markers = MARKERS[marker]
    xtags = ExtendedTags([*POSITION_PREFIX[position], before, *markers, after])

    def current_container():
        if position == "base":
            return xtags.subclasses[0]
        if position == "subclass":
            return xtags.subclasses[1]
        if position == "embedded_object":
            return xtags.embedded_objects[0]
        return xtags.xdata[0]

    subclass_count = 1 + int(position == "subclass")
    appdata_count = 0
    embedded_count = 1 if position == "embedded_object" else 0
    xdata_count = 1 if position == "xdata" else 0

    if marker == "subclass":
        if position in ("base", "subclass"):
            subclass_count += 1
            marker_container = xtags.subclasses[-1]
            after_container = marker_container
        else:
            marker_container = after_container = current_container()
    elif marker == "xdata":
        xdata_count += 1
        marker_container = after_container = xtags.xdata[-1]
    elif marker == "embedded_object":
        if position == "xdata":
            marker_container = after_container = xtags.xdata[0]
        else:
            embedded_count += 1
            marker_container = after_container = xtags.embedded_objects[-1]
    elif marker == "literal_101":
        marker_container = after_container = current_container()
    else:
        if position == "base":
            appdata_count = 1
            marker_container = xtags.appdata[0]
            after_container = xtags.subclasses[0]
        else:
            marker_container = after_container = current_container()

    assert before in current_container()
    assert len(xtags.subclasses) == subclass_count
    assert len(xtags.appdata) == appdata_count
    assert (
        len(xtags.embedded_objects) if xtags.embedded_objects else 0
    ) == embedded_count
    assert len(xtags.xdata) == xdata_count
    for tag in markers:
        assert tag in marker_container
    assert after in after_container
    if marker_container is not current_container():
        for tag in markers:
            assert current_container().count(tag) == POSITION_PREFIX[position].count(
                tag
            )


@pytest.mark.parametrize(
    "prefix,tag",
    [
        ([DXFTag(0, "TEST")], DXFTag(100, "")),
        ([DXFTag(0, "TEST"), DXFTag(100, "AcDbTest")], DXFTag(100, "")),
        ([DXFTag(0, "TEST")], DXFTag(1001, "")),
        ([DXFTag(0, "TEST"), DXFTag(100, "AcDbTest")], DXFTag(1001, "")),
        ([DXFTag(0, "TEST"), DXFTag(101, "Embedded Object")], DXFTag(1001, "")),
        ([DXFTag(0, "TEST"), DXFTag(1001, "APPID")], DXFTag(1001, "")),
    ],
)
def test_invalid_markers_raise_at_all_structural_positions(prefix, tag):
    with pytest.raises(DXFStructureError):
        ExtendedTags([*prefix, tag])
