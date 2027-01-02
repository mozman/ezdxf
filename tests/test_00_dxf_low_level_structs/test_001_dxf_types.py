# Copyright (c) 2018-2019 Manfred Moitzi
# License: MIT License
import pytest

from ezdxf.lldxf import const
from ezdxf.lldxf import types
from ezdxf.lldxf.types import (
    DXFTag,
    cast_tag_value,
    cast_value,
    dxftag,
    finite_float,
    tuples_to_tags,
    get_xcode_for,
    is_app_data_marker,
    is_null_handle,
    is_valid_handle,
    uniform_appid,
)
from ezdxf.math import Vec3


def test_init():
    tag = DXFTag(1, "text")
    assert tag == (1, "text")

    tag2 = DXFTag(code=2, value="text2")
    assert tag2 == (2, "text2")


def test_immutability():
    tag = DXFTag(1, "text")
    with pytest.raises(AttributeError):
        tag.code = 2
    with pytest.raises(AttributeError):
        tag.value = "string"


def test_equality():
    assert (1, "text") == DXFTag(1, "text"), "should be equal to tuple"
    # Python 2.7 Issue
    assert ((1, "text") != DXFTag(1, "text")) is False

    assert (1, "text") != DXFTag(1, "text2"), "should be not equal to tuple"
    assert DXFTag(1, "text") == (1, "text"), "should be equal to tuple"
    assert DXFTag(1, "text") != (1, "text2"), "should be not equal to tuple"
    assert DXFTag(1, "text") == DXFTag(1, "text")
    assert DXFTag(1, "text") != DXFTag(1, "text2")


def test_index_able():
    tag = DXFTag(1, "text")
    assert tag[0] == 1
    assert tag[1] == "text"


def test_unpack():
    code, value = DXFTag(code=1, value="text")
    assert code == 1
    assert value == "text"


def test_iterable():
    tag = tuple(DXFTag(1, "text"))
    assert tag == (1, "text")


def test_public_attributes():
    tag = DXFTag(1, "text")
    assert tag.code == 1
    assert tag.value == "text"


def test_dxf_str():
    assert DXFTag(1, "text").dxfstr() == "  1\ntext\n"


def test_xcode_for():
    assert get_xcode_for(3) == 1000
    assert get_xcode_for(70) == 1070
    assert get_xcode_for(71) == 1070
    assert get_xcode_for(40) == 1040
    assert get_xcode_for(5) == 1005
    assert get_xcode_for(344) == 1005
    assert get_xcode_for(10) == 1010
    assert get_xcode_for(1010) == 1010
    assert get_xcode_for(310) == 1004
    assert get_xcode_for(1004) == 1004


def test_xcode_for_32bit_integer_group_codes():
    assert get_xcode_for(90) == 1071
    assert get_xcode_for(420) == 1071
    assert get_xcode_for(1070) == 1070
    assert get_xcode_for(1071) == 1071
    assert dxftag(1070, 32767) == (1070, 32767)
    assert dxftag(get_xcode_for(90), 32768) == (1071, 32768)


@pytest.mark.parametrize("code", [1001, 1002, 1003, 1011, 1012, 1013, 1041, 1042])
def test_xcode_for_preserves_existing_xdata_group_codes(code):
    assert get_xcode_for(code) == code


@pytest.mark.parametrize("code", [160, 161, 169])
def test_xcode_for_rejects_int64_group_codes(code):
    with pytest.raises(ValueError):
        get_xcode_for(code)


def test_finite_float_rejects_overflow():
    with pytest.raises(ValueError):
        finite_float(10**400)


@pytest.mark.parametrize("value", [float("nan"), float("inf"), float("-inf")])
def test_finite_float_rejects_non_finite_values(value):
    with pytest.raises(ValueError):
        finite_float(value)


def test_finite_float_accepts_finite_values():
    assert finite_float("1.5") == 1.5
    assert finite_float(2) == 2.0


@pytest.mark.parametrize("value", [None, object()])
def test_finite_float_rejects_non_convertible_values(value):
    with pytest.raises(TypeError):
        finite_float(value)


def test_finite_float_rejects_non_numeric_strings():
    with pytest.raises(ValueError):
        finite_float("invalid")


def test_cast_tag_value_supports_scalar_and_point_sequence():
    assert cast_tag_value(40, "1.5") == 1.5
    assert cast_tag_value(10, "2.5") == 2.5
    assert cast_tag_value(10, Vec3(1, 2, 3)) == Vec3(1, 2, 3)
    assert cast_tag_value(10, (1, 2, 3)) == Vec3(1, 2, 3)
    assert cast_tag_value(5, const.NULL_HANDLE) == const.NULL_HANDLE
    assert cast_tag_value(330, const.NULL_HANDLE) == const.NULL_HANDLE
    with pytest.raises(ValueError):
        cast_tag_value(40, 10**400)


def test_cast_helpers_normalize_binary_values():
    assert cast_tag_value(310, "FEFE") == b"\xfe\xfe"
    assert cast_tag_value(310, b"\xff") == b"\xff"
    assert cast_tag_value(310, bytearray(b"\x01")) == b"\x01"
    assert cast_tag_value(310, memoryview(b"\x02")) == b"\x02"
    assert cast_value(310, "FEFE") == b"\xfe\xfe"
    assert cast_value(310, b"\xff") == b"\xff"
    with pytest.raises(TypeError):
        cast_tag_value(310, 12)
    with pytest.raises(TypeError):
        cast_value(310, 12)


def test_cast_value_supports_point_and_scalar_values():
    assert cast_value(10, (1, 2, 3)) == Vec3(1, 2, 3)
    assert cast_value(40, "1.5") == 1.5
    assert cast_value(5, const.NULL_HANDLE) == const.NULL_HANDLE
    assert cast_value(330, const.NULL_HANDLE) == const.NULL_HANDLE
    with pytest.raises(ValueError):
        cast_value(10, (0.0, float("nan"), 0.0))


@pytest.mark.parametrize(
    "code", [1, 40, 70, 10, 110, 310, 5, 105, 330, 340, 360, 390, 1005]
)
def test_cast_functions_reject_none(code):
    with pytest.raises(TypeError, match=f"group code {code}"):
        cast_tag_value(code, None)
    with pytest.raises(TypeError, match=f"group code {code}"):
        cast_value(code, None)
    with pytest.raises(TypeError, match=f"group code {code}"):
        dxftag(code, None)


def test_tuples_to_tags_rejects_none_values():
    with pytest.raises(TypeError, match="group code 0"):
        list(tuples_to_tags([(0, None)]))


def test_dxftag_validates_group_code_type_and_range():
    with pytest.raises(TypeError):
        dxftag(0, None)
    with pytest.raises(TypeError):
        dxftag(True, "SECTION")
    with pytest.raises(ValueError):
        dxftag(-1, "invalid")
    with pytest.raises(ValueError):
        dxftag(types.MAX_GROUP_CODE + 1, "invalid")


def test_is_null_handle():
    assert is_null_handle(const.NULL_HANDLE) is True
    assert is_null_handle("0") is True


@pytest.mark.parametrize("value", [None, "", "00", "ABBA", 0, 1, 0.0])
def test_is_null_handle_rejects_non_null_handles(value):
    assert is_null_handle(value) is False


def test_is_valid_handle():
    assert (
        is_valid_handle("0") is True
    ), "0 is a valid handle, but not allowed as key in the entity database"
    assert is_valid_handle("ABBA") is True
    assert is_valid_handle("FEFE") is True
    assert is_valid_handle("abcdef") is True
    assert is_valid_handle(None) is False, "None is not a valid handle"
    assert is_valid_handle("") is False
    assert is_valid_handle("X") is False, "Not a valid hex value"
    assert is_valid_handle(1) is False, "Integer is not a valid handle"
    assert is_valid_handle(1.0) is False, "Float is not a valid handle"


@pytest.mark.parametrize(
    "handle",
    [" 1", "1 ", "+1", "-1", "1_0", "0x10", "\u0661", "\u00b2"],
)
def test_is_valid_handle_rejects_legacy_integer_syntax(handle):
    assert is_valid_handle(handle) is False


def test_uniform_appid_normalizes_opening_brace():
    assert uniform_appid("APP") == "{APP"
    assert uniform_appid("{APP") == "{APP"


@pytest.mark.parametrize("appid", ["", "{", "{APP}", "APP}"])
def test_uniform_appid_rejects_invalid_appid(appid):
    with pytest.raises(ValueError):
        uniform_appid(appid)


@pytest.mark.parametrize("appid", [None, 1])
def test_uniform_appid_requires_string(appid):
    with pytest.raises(TypeError):
        uniform_appid(appid)


def test_is_app_data_marker_requires_string_value():
    assert is_app_data_marker(DXFTag(102, "{APP")) is True
    assert is_app_data_marker(DXFTag(102, 1)) is False
    assert is_app_data_marker(DXFTag(102, None)) is False


def test_marker_constants_are_shared_with_const_module():
    assert types.GENERAL_MARKER == const.GENERAL_MARKER
    assert types.SUBCLASS_MARKER == const.SUBCLASS_MARKER
    assert types.EMBEDDED_OBJ_MARKER == const.EMBEDDED_OBJ_MARKER
    assert types.APP_DATA_MARKER == const.APP_DATA_MARKER
    assert types.XDATA_MARKER == const.XDATA_MARKER
    assert types.EXT_DATA_MARKER == const.EXT_DATA_MARKER
    assert types.XDATA_MARKER == types.EXT_DATA_MARKER
