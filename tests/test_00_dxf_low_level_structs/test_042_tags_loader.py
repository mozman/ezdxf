# Copyright (c) 2010-2019 Manfred Moitzi
# License: MIT License
import pytest
import struct
from io import BytesIO, StringIO

from ezdxf.recover import byte_tag_compiler, bytes_loader
from ezdxf.lldxf.tagger import (
    internal_tag_compiler,
    ascii_tags_loader,
    binary_tags_loader,
    tag_compiler,
    DXFStructureError,
)
from ezdxf.lldxf.types import (
    DXFBinaryTag,
    DXFTag,
    DXFVertex,
    dxftag,
    strtag,
    tuples_to_tags,
)
from ezdxf.math import Vec3


def test_strtag_int():
    assert "  1\n1\n" == strtag((1, 1))


def test_strtag_float():
    assert " 10\n3.1415\n" == strtag((10, 3.1415))


def test_strtag_str():
    assert "  0\nSECTION\n" == strtag((0, "SECTION"))


def test_strtag2_vector():
    assert " 10\n1.0\n 20\n2.0\n 30\n3.0\n" == DXFVertex(10, Vec3(1, 2, 3)).dxfstr()
    assert " 10\n1.0\n 20\n2.0\n 30\n3.0\n" == DXFVertex(10, Vec3((1, 2, 3))).dxfstr()
    assert " 10\n1.0\n 20\n2.0\n 30\n0.0\n" == DXFVertex(10, Vec3(1, 2)).dxfstr()
    assert " 10\n1.0\n 20\n2.0\n 30\n0.0\n" == DXFVertex(10, Vec3((1, 2))).dxfstr()


def test_strtag_tag():
    assert "  1\n1\n" == strtag(DXFTag(1, 1))
    assert "  0\nSECTION\n" == strtag(DXFTag(0, "SECTION"))


def test_strtag_vertex():
    assert " 10\n1.0\n 20\n2.0\n 30\n3.0\n" == strtag(DXFVertex(10, (1, 2, 3)))
    assert "1011\n1.0\n1021\n2.0\n" == strtag(DXFVertex(1011, (1, 2)))


def test_strtag_binary_tag():
    assert "310\nFFFF\n" == strtag(DXFBinaryTag(310, b"\xff\xff"))
    assert "310\nFEFE\n" == strtag(dxftag(310, "FEFE"))


def test_strtag_large_vertex_round_trip():
    coordinates = (123456789012345.67, -987654321098765.4, 1.2345678901234567e15)
    vertex = DXFVertex(10, coordinates)
    text = strtag(vertex)
    assert text == vertex.dxfstr()
    tags = list(internal_tag_compiler(text))
    assert len(tags) == 1
    assert tags[0] == vertex
    assert tags[0].value == coordinates


def test_dxftag_rejects_non_integer_group_code():
    with pytest.raises(TypeError):
        dxftag("310", "FF")


@pytest.mark.parametrize(
    "tag_def",
    [
        (40, "1.5"),
        (10, (1, 2, 3)),
        (1000, 123),
        (310, "FEFE"),
        (310, b"\xff\xff"),
    ],
)
def test_tuples_to_tags_matches_dxftag(tag_def):
    code, value = tag_def
    assert list(tuples_to_tags([tag_def])) == [dxftag(code, value)]


def test_tuples_to_tags_preserves_existing_tags():
    vertex = DXFVertex(10, (1, 2))
    binary = DXFBinaryTag(310, b"\xff")
    tag = DXFTag(70, 1)
    result = list(tuples_to_tags([vertex, binary, tag, (40, "2.5")]))
    assert result[0] is vertex
    assert result[1] is binary
    assert result[2] is tag
    assert result[3] == (40, 2.5)


def test_int_not_skip_comments():
    tags = list(internal_tag_compiler(TAGS1))
    assert 9 == len(tags)
    assert DXFTag(999, "comment") == tags[0]


def test_int_3d_coords():
    tags = list(internal_tag_compiler(TAGS_3D_COORDS))
    assert 2 == len(tags)
    assert DXFTag(10, (100, 200, 300)) == tags[1]


def test_int_2d_coords():
    tags = list(internal_tag_compiler(TAGS_2D_COORDS))
    assert 2 == len(tags)
    assert DXFTag(10, (100, 200)) == tags[1]


def test_int_multiple_2d_coords():
    tags = list(internal_tag_compiler(TAGS_2D_COORDS2))
    assert 3 == len(tags)
    assert DXFTag(10, (100, 200)) == tags[1]
    assert DXFTag(11, (1000, 2000)) == tags[2]


def test_int_no_line_break_at_eof():
    tags = list(internal_tag_compiler(TAGS_NO_LINE_BREAK_AT_EOF))
    assert 3 == len(tags)
    assert DXFTag(10, (100, 200)) == tags[1]
    assert DXFTag(11, (1000, 2000)) == tags[2]


def test_int_float_to_int():
    with pytest.raises(ValueError):
        # Floats as int not allowed for internal tag compiler.
        list(internal_tag_compiler(FLOAT_FOR_INT_TAGS))


def test_int_no_eof():
    tags = list(internal_tag_compiler(TEST_NO_EOF))
    assert 7 == len(tags)
    assert (0, "ENDSEC") == tags[-1]


def external_tag_compiler(text):
    return tag_compiler(ascii_tags_loader(StringIO(text)))


def test_low_level_tagger_skip_comments():
    tags = list(ascii_tags_loader(StringIO("999\ncomment\n0\nEOF\n")))
    assert (0, "EOF") == tags[0]
    assert len(tags) == 1


def test_low_level_tagger_not_skip_comments():
    tags = list(
        ascii_tags_loader(StringIO("999\ncomment\n0\nEOF\n"), skip_comments=False)
    )
    assert (999, "comment") == tags[0]
    assert (0, "EOF") == tags[1]
    assert len(tags) == 2


@pytest.fixture
def reader():
    return external_tag_compiler(TEST_TAGREADER)


def test_ext_next(reader):
    assert (0, "SECTION") == next(reader)


def test_ext_to_list(reader):
    assert 8 == len(list(reader))


def test_ext_one_point_reader():
    tags = list(external_tag_compiler(POINT_TAGS))
    point_tag = tags[1]
    assert (100, 200, 300) == point_tag.value


def test_xdata_coords():
    tags = list(external_tag_compiler(XDATA_COORDS))
    assert tags[0] == (1011, (100, 200, 300))
    assert len(tags) == 1


def test_ext_read_2D_points():
    stri = internal_tag_compiler(POINT_2D_TAGS)
    tags = list(stri)
    tag = tags[0]  # 2D point
    assert (100, 200) == tag.value
    tag = tags[1]  # check mark
    assert "check mark 1" == tag.value
    tag = tags[2]  # 3D point
    assert (100, 200, 300) == tag.value
    tag = tags[3]  # check mark
    assert "check mark 2" == tag.value


def test_ext_missing_y_tag_at_eof():
    with pytest.raises(DXFStructureError):
        list(external_tag_compiler(TAGS_WITH_ERROR))


def test_ext_single_2d_point_at_eof():
    tags = list(external_tag_compiler("10\n1\n20\n2\n"))
    assert tags == [(10, (1.0, 2.0))]


@pytest.mark.parametrize("text", ["10\n1\n", "0\nSECTION\n10\n1\n"])
def test_ext_missing_y_at_eof(text):
    with pytest.raises(DXFStructureError):
        list(external_tag_compiler(text))


def test_ascii_tags_loader_crlf_stream():
    tags = list(ascii_tags_loader(StringIO("0\r\nSECTION\r\n0\r\nEOF\r\n")))
    assert tags == [DXFTag(0, "SECTION"), DXFTag(0, "EOF")]


@pytest.mark.parametrize("code", ["-1", "1072", "1_0"])
def test_ascii_tags_loader_rejects_invalid_group_codes(code):
    with pytest.raises(DXFStructureError):
        list(ascii_tags_loader(StringIO(f"{code}\nVALUE\n")))


@pytest.mark.parametrize("text", ["10\n1\n20\n2\n30\n", "0\n"])
def test_ascii_tags_loader_rejects_dangling_group_code(text):
    with pytest.raises(DXFStructureError):
        list(ascii_tags_loader(StringIO(text)))


def test_ascii_tags_loader_accepts_empty_value_line():
    tags = list(ascii_tags_loader(StringIO("0\n\n")))
    assert tags == [DXFTag(0, "")]


def make_binary_dxf(
    payload: bytes = b"",
    version: str = "AC1009",
    codepage: str = "ANSI_1252",
    leading_comment: str = "",
) -> bytes:
    header = b"AutoCAD Binary DXF\r\n\x1a\x00"
    r12 = version <= "AC1009"

    def group_code(code: int) -> bytes:
        return bytes([code]) if r12 else struct.pack("<H", code)

    def string_tag(code: int, value: str) -> bytes:
        return group_code(code) + value.encode("ascii") + b"\x00"

    comment = string_tag(999, leading_comment) if leading_comment else b""
    return (
        header
        + comment
        + string_tag(0, "SECTION")
        + string_tag(2, "HEADER")
        + string_tag(9, "$ACADVER")
        + string_tag(1, version)
        + string_tag(9, "$DWGCODEPAGE")
        + string_tag(3, codepage)
        + string_tag(0, "ENDSEC")
        + payload
    )


def test_binary_tags_loader_valid_data():
    tags = list(binary_tags_loader(make_binary_dxf(b"\x00EOF\x00")))
    assert tags[0] == (0, "SECTION")
    assert tags[-1] == (0, "EOF")


def test_binary_tags_loader_accepts_leading_comment():
    data = make_binary_dxf(
        b"\x00\x00EOF\x00", version="AC1015", leading_comment="comment"
    )
    tags = list(binary_tags_loader(data))
    assert tags[0] == (999, "comment")
    assert tags[-1] == (0, "EOF")


def test_binary_tags_loader_ignores_data_after_eof():
    payload = b"\x00EOF\x00\x00SECTION\x00\xff"
    tags = list(binary_tags_loader(make_binary_dxf(payload)))
    assert tags[-1] == (0, "EOF")
    assert [tag for tag in tags if tag.code == 0] == [
        (0, "SECTION"),
        (0, "ENDSEC"),
        (0, "EOF"),
    ]


def test_binary_tags_loader_accepts_non_ansi_codepage():
    payload = b"\x01\xd6\xd0\xce\xc4\x00"  # GBK encoded "中文"
    data = make_binary_dxf(payload, version="AC1009", codepage="936")
    tags = list(binary_tags_loader(data))
    assert tags[-1] == (1, "中文")


def test_binary_tags_loader_ignores_header_markers_in_string_values():
    header = b"AutoCAD Binary DXF\r\n\x1a\x00"

    def string_tag(code: int, value: bytes) -> bytes:
        return bytes([code]) + value + b"\x00"

    data = (
        header
        + string_tag(0, b"SECTION")
        + string_tag(2, b"HEADER")
        + string_tag(1, b"text $ACADVER AC9999 $DWGCODEPAGE 936")
        + string_tag(9, b"$ACADVER")
        + string_tag(1, b"AC1009")
        + string_tag(9, b"$DWGCODEPAGE")
        + string_tag(3, b"ANSI_1252")
        + string_tag(0, b"ENDSEC")
        + string_tag(0, b"EOF")
    )
    tags = list(binary_tags_loader(data))
    assert tags[-1] == (0, "EOF")
    assert (1, "text $ACADVER AC9999 $DWGCODEPAGE 936") in tags


@pytest.mark.parametrize(
    "payload",
    [
        b"\x46\x01",  # truncated int16 value
        b"\x28\x00\x00\x00\x00",  # truncated double value
        b"\x5a\x01",  # truncated int32 value
        b"\xff\x36\x01",  # missing binary chunk length
        b"\xff\x36\x01\x05\x01\x02",  # binary chunk exceeds remaining data
        b"\x00abc",  # missing string terminator
        b"\xff\xd0\x07",  # out-of-range extended group code
    ],
)
def test_binary_tags_loader_rejects_truncated_data(payload):
    with pytest.raises(DXFStructureError):
        list(binary_tags_loader(make_binary_dxf(payload)))


def test_binary_tags_loader_rejects_truncated_group_code():
    with pytest.raises(DXFStructureError):
        list(binary_tags_loader(make_binary_dxf(b"\x00", version="AC1015")))


@pytest.mark.parametrize("value", [float("nan"), float("inf"), float("-inf")])
def test_binary_tags_loader_rejects_non_finite_doubles(value):
    payload = b"\x28" + struct.pack("<d", value)
    with pytest.raises(DXFStructureError):
        list(binary_tags_loader(make_binary_dxf(payload)))


@pytest.mark.parametrize("version", ["AC10x9", "XC1009", "AC100"])
def test_binary_tags_loader_rejects_invalid_version(version):
    with pytest.raises(DXFStructureError):
        list(binary_tags_loader(make_binary_dxf(version=version)))


def test_binary_tags_loader_rejects_unterminated_codepage():
    data = make_binary_dxf()
    marker = data.index(b"$DWGCODEPAGE")
    end = marker + len(b"$DWGCODEPAGE") + 2
    with pytest.raises(DXFStructureError):
        list(binary_tags_loader(data[:end] + b"ANSI_1252"))


def test_ext_float_to_int():
    with pytest.raises(DXFStructureError):
        list(external_tag_compiler(FLOAT_FOR_INT_TAGS))


def test_ext_coord_error_tag():
    with pytest.raises(DXFStructureError):
        list(external_tag_compiler(TAGS_WITH_COORD_ERROR))


@pytest.mark.parametrize("value", ["nan", "inf", "-inf"])
def test_ext_tag_compiler_rejects_non_finite_floats(value):
    with pytest.raises(DXFStructureError):
        list(external_tag_compiler(f"50\n{value}\n"))


@pytest.mark.parametrize(
    "tag",
    [
        DXFTag(70, float("inf")),
        DXFTag(70, float("-inf")),
        DXFTag(70, float("nan")),
        DXFTag(50, float("inf")),
    ],
)
def test_tag_compiler_rejects_non_finite_direct_scalars(tag):
    with pytest.raises(DXFStructureError):
        list(tag_compiler(iter([tag])))


@pytest.mark.parametrize(
    "text",
    [
        "10\n1\n20\n2\n30\n3\n0\nDUMMY\n",
        "10\n1\n20\n2\n11\n3\n21\n4\n",
        "10\n1\n20\n2\n",
        "310\nFEFE\n",
    ],
)
def test_tag_compiler_and_byte_tag_compiler_parity(text):
    strict_tags = list(external_tag_compiler(text))
    recover_tags = list(byte_tag_compiler(bytes_loader(BytesIO(text.encode("ascii")))))
    assert strict_tags == recover_tags


def test_tag_compiler_and_byte_tag_compiler_error_policies():
    text = "71\n1.5\n"
    with pytest.raises(DXFStructureError):
        list(external_tag_compiler(text))
    messages = []
    tags = list(
        byte_tag_compiler(
            bytes_loader(BytesIO(text.encode("ascii"))), messages=messages
        )
    )
    assert tags == [(71, 1)]
    assert len(messages) == 1


@pytest.mark.parametrize("value", ["nan", "inf", "-inf"])
def test_int_tag_compiler_rejects_non_finite_floats(value):
    with pytest.raises(ValueError):
        list(internal_tag_compiler(f"50\n{value}\n"))


@pytest.mark.parametrize(
    "text",
    [
        "10\nnan\n20\n0\n30\n0\n",
        "10\n0\n20\ninf\n30\n0\n",
        "10\n0\n20\n0\n30\n-inf\n",
        "10\nnan\n20\n0\n0\nEOF\n",
    ],
)
def test_ext_tag_compiler_rejects_non_finite_point_coordinates(text):
    with pytest.raises(DXFStructureError):
        list(external_tag_compiler(text))


@pytest.mark.parametrize(
    "text",
    [
        "10\nnan\n20\n0\n30\n0\n",
        "10\n0\n20\ninf\n",
        "10\n0\n20\n0\n30\n-inf\n",
    ],
)
def test_int_tag_compiler_rejects_non_finite_point_coordinates(text):
    with pytest.raises(ValueError):
        list(internal_tag_compiler(text))


@pytest.mark.parametrize("value", [float("nan"), float("inf"), float("-inf")])
def test_dxf_vertex_rejects_non_finite_coordinates(value):
    with pytest.raises(ValueError):
        DXFVertex(10, (0.0, value, 0.0))


def test_polyline_with_xdata():
    tags = list(tag_compiler(ascii_tags_loader(StringIO(POLYLINE_WITH_XDATA))))
    assert len(tags) == 49


TAGS1 = """999
comment
  0
SECTION
  2
HEADER
  9
$ACADVER
  1
AC1018
  9
$DWGCODEPAGE
  3
ANSI_1252
  0
ENDSEC
  0
EOF
"""

TAGS_3D_COORDS = """  9
$EXTMIN
 10
100
 20
200
 30
300
"""

XDATA_COORDS = """1011
100
1021
200
1031
300
"""

TAGS_2D_COORDS = """  9
$EXTMIN
 10
100
 20
200
"""

TAGS_2D_COORDS2 = """  9
$EXTMIN
 10
100
 20
200
 11
1000
 21
2000
"""

TAGS_NO_LINE_BREAK_AT_EOF = """  9
$EXTMIN
 10
100
 20
200
 11
1000
 21
2000"""

TEST_TAGREADER = """  0
SECTION
  2
HEADER
  9
$ACADVER
  1
AC1018
  9
$DWGCODEPAGE
  3
ANSI_1252
  0
ENDSEC
  0
EOF
"""

TEST_NO_EOF = """  0
SECTION
  2
HEADER
  9
$ACADVER
  1
AC1018
  9
$DWGCODEPAGE
  3
ANSI_1252
  0
ENDSEC
"""

TEST_TAGREADER_COMMENTS = """999
Comment0
  0
SECTION
  2
HEADER
  9
$ACADVER
999
Comment1
  1
AC1018
  9
$DWGCODEPAGE
  3
ANSI_1252
  0
ENDSEC
  0
EOF
"""

POINT_TAGS = """  9
$EXTMIN
 10
100
 20
200
 30
300
"""

POINT_2D_TAGS = """ 10
100
 20
200
  9
check mark 1
 10
100
 20
200
 30
300
  9
check mark 2
"""

FLOAT_FOR_INT_TAGS = """  71
1.0
"""

TAGS_WITH_ERROR = """  9
$EXTMIN
 10
100
 20
"""

TAGS_WITH_COORD_ERROR = """  9
$EXTMIN
 20
100
 10
100
 40
1.0  
"""

POLYLINE_WITH_XDATA = """  0
POLYLINE
  5
2A
  8
T-POLYFACE-3DS
 62
     3
 66
     1
 10
0.0
 20
0.0
 30
0.0
 70
    64
 71
     8
 72
    12
1001
AVE_FINISH
1002
{
1070
     0
1005
0
1002
}
1001
AVE_ENTITY_MATERIAL
1002
{
1000

1002
{
1071
        0
1070
     0
1070
     0
1002
{
1070
     0
1070
     0
1070
     0
1040
0.0
1002
}
1070
     0
1070
     0
1002
{
1002
}
1002
}
1002
{
1002
}
1002
{
1002
}
1011
0.0
1021
0.0
1031
0.0
1021
0.0
1031
0.0
1011
1.0
1021
0.0
1031
0.0
1021
0.0
1031
0.0
1011
0.0
1021
0.0
1031
0.0
1021
1.0
1031
0.0
1011
0.0
1021
0.0
1031
0.0
1021
0.0
1031
1.0
1002
}
"""
