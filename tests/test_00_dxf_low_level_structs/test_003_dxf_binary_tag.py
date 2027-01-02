# Copyright (c) 2018-2027 Manfred Moitzi
# License: MIT License
from binascii import unhexlify
import pytest

from ezdxf.lldxf.types import DXFBinaryTag, dxftag, tuples_to_tags
from ezdxf.lldxf.tags import binary_data_to_dxf_tags


def test_init():
    tag = DXFBinaryTag.from_string(310, "FFFF")
    assert tag == (310, b"\xff\xff")

    tag = DXFBinaryTag(310, b"\xff\xff")
    assert tag == (310, b"\xff\xff")

    tag2 = DXFBinaryTag.from_string(code=310, value="FFFF")
    assert tag2 == (310, b"\xff\xff")


def test_index_able():
    tag = DXFBinaryTag.from_string(310, "FFFF")
    assert tag[0] == 310
    assert tag[1] == b"\xff\xff"


def test_dxf_str():
    assert DXFBinaryTag.from_string(310, "FFFF").tostring() == "FFFF"
    assert DXFBinaryTag.from_string(310, "FFFF").dxfstr() == "310\nFFFF\n"


def test_long_string():
    tag = DXFBinaryTag.from_string(
        310,
        "414349532042696E61727946696C652855000000000000020000000C00000007104175746F6465736B204175746F434144071841534D203231392E302E302E3536303020556E6B6E6F776E071853756E204D61792020342031353A34373A3233203230313406000000000000F03F068DEDB5A0F7C6B03E06BBBDD7D9DF7CDB",
    )
    assert len(tag.value) == 127
    clone = tag.clone()
    assert tag.value == clone.value


def test_rejects_non_bytes_values_in_constructor():
    with pytest.raises(TypeError):
        DXFBinaryTag(310, "FFFF")
    with pytest.raises(TypeError):
        DXFBinaryTag(310, bytearray(b"\xff\xff"))
    with pytest.raises(TypeError):
        DXFBinaryTag(310, None)


@pytest.mark.parametrize("code", [0, 5, 10, 999, 1001])
def test_rejects_non_binary_group_codes(code):
    with pytest.raises(ValueError):
        DXFBinaryTag(code, b"\xff")
    with pytest.raises(ValueError):
        DXFBinaryTag.from_string(code, "FF")


def test_dxftag_normalizes_binary_values():
    assert dxftag(310, "FEFE") == (310, b"\xfe\xfe")
    assert dxftag(310, b"\xff\xff") == (310, b"\xff\xff")
    tag = dxftag(310, bytearray(b"\xff\xff"))
    assert isinstance(tag, DXFBinaryTag)
    assert tag.value == b"\xff\xff"
    assert type(tag.value) is bytes
    tag = dxftag(310, memoryview(b"\xfe\xfe"))
    assert tag.value == b"\xfe\xfe"
    assert type(tag.value) is bytes


def test_dxftag_rejects_unsupported_binary_value_type():
    with pytest.raises(TypeError):
        dxftag(310, 12)


def test_from_string_rejects_non_hex_values():
    with pytest.raises(ValueError):
        DXFBinaryTag.from_string(310, "FG")
    with pytest.raises(ValueError):
        DXFBinaryTag.from_string(310, b"\xff\xff")


def test_from_string_rejects_non_string_values():
    with pytest.raises(TypeError):
        DXFBinaryTag.from_string(310, None)


def test_from_string_rejects_non_binary_group_code():
    with pytest.raises(ValueError):
        DXFBinaryTag.from_string(10, "FF")


def test_from_string_validates_group_code_before_hex_data():
    with pytest.raises(ValueError, match="group code"):
        DXFBinaryTag.from_string(10, "FG")


def test_tuples_to_tags_normalizes_binary_values():
    tags = list(
        tuples_to_tags(
            [
                (310, b"\xff\xff"),
                (310, "FEFE"),
                (310, bytearray(b"\x01")),
                (310, memoryview(b"\x02")),
            ]
        )
    )
    assert all(isinstance(tag, DXFBinaryTag) for tag in tags)
    assert tags == [
        (310, b"\xff\xff"),
        (310, b"\xfe\xfe"),
        (310, b"\x01"),
        (310, b"\x02"),
    ]


def test_hexstr_to_bytes():
    import array

    s = "".join("%0.2X" % byte for byte in range(256))
    assert len(s) == 512
    bytes_ = unhexlify(s)
    assert len(bytes_) == 256
    for x, y in zip(array.array("B", bytes_), range(256)):
        assert x == y
    tag = DXFBinaryTag(310, bytes_)
    assert tag.tostring() == s


class TestBinaryDataToDXFTags:
    def test_for_preceding_length_tag(self):
        tags = binary_data_to_dxf_tags(b"0123456789")
        assert tags[0] == (160, 10)

    def test_if_data_tag_values_are_bytes(self):
        tags = binary_data_to_dxf_tags(b"0123456789")
        assert isinstance(tags[1].value, bytes)

    def test_if_empty_data_creates_a_length_tag(self):
        tags = binary_data_to_dxf_tags(b"")
        assert tags[0] == (160, 0)

    def test_if_tag_value_size_is_limited_to_chunk_size(self):
        data = b"0123456789" * 10
        tags = binary_data_to_dxf_tags(data, value_size=10)
        assert len(tags) == 11
        assert tags[0] == (160, 100)
        assert all(len(t.value) == 10 for t in tags[1:])

    def test_if_merged_tag_values_matches_source_data(self):
        data = b"0123456789" * 10
        tags = binary_data_to_dxf_tags(data, value_size=10)
        content = b"".join(t.value for t in tags[1:])
        assert data == content

    @pytest.mark.parametrize("value_size", [0, -1, 128])
    def test_rejects_invalid_value_size(self, value_size):
        with pytest.raises(ValueError):
            binary_data_to_dxf_tags(b"0123456789", value_size=value_size)

    @pytest.mark.parametrize("value_size", [True, 10.5])
    def test_rejects_non_integer_value_size(self, value_size):
        with pytest.raises(TypeError):
            binary_data_to_dxf_tags(b"0123456789", value_size=value_size)

    @pytest.mark.parametrize("data", ["0123456789", 123, None])
    def test_rejects_non_bytes_data(self, data):
        with pytest.raises(TypeError):
            binary_data_to_dxf_tags(data)

    @pytest.mark.parametrize(
        "data", [bytearray(b"0123456789"), memoryview(b"0123456789")]
    )
    def test_accepts_bytes_like_data(self, data):
        tags = binary_data_to_dxf_tags(data, value_size=4)
        assert tags[0] == (160, 10)
        assert b"".join(tag.value for tag in tags[1:]) == b"0123456789"
        assert all(type(tag.value) is bytes for tag in tags[1:])
