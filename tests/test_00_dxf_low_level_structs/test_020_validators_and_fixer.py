# Copyright (c) 2020, Manfred Moitzi
# License: MIT License
import inspect
import io
import math

import pytest

from ezdxf import DXFStructureError, DXFValueError
from ezdxf.lldxf.const import LINEWEIGHT_DEFAULT
from ezdxf.lldxf.types import DXFTag
from ezdxf.lldxf.validator import (
    DXFInfo,
    dxf_info,
    dwg_version,
    header_validator,
    is_adsk_special_layer,
    is_binary_dxf_file,
    is_dwg_file,
    is_dxf_file,
    is_in_integer_range,
    is_valid_aci_color,
    is_valid_block_name,
    is_valid_layer_name,
    is_valid_lineweight,
    is_valid_style_name,
    is_valid_table_name,
    is_valid_vport_name,
    is_not_null_vector,
    is_positive,
    fix_lineweight,
    is_integer_bool,
    is_valid_one_line_text,
    fix_one_line_text,
    is_not_zero,
    is_not_negative,
    is_one_of,
    is_in_float_range,
    fit_into_float_range,
    fix_integer_bool,
    fit_into_integer_range,
    is_valid_bitmask,
    fix_bitmask,
    is_greater_or_equal_zero,
    is_handle,
    is_transparency,
    is_valid_rgb,
)
from ezdxf.entities.layer import is_valid_layer_color_index, fix_layer_color


def test_invalid_layer_name():
    assert is_valid_layer_name("Layer Layer") is True
    assert is_valid_layer_name("Layer/") is False
    assert is_valid_layer_name("Layer=") is False
    assert is_valid_layer_name("Layer;") is False
    assert is_valid_layer_name("Layer:") is False
    assert is_valid_layer_name("Layer<") is False
    assert is_valid_layer_name("Layer>") is False
    assert is_valid_layer_name("Layer`") is False
    assert is_valid_layer_name("\\Layer`") is False
    assert is_valid_layer_name('"Layer"') is False


def test_the_asterisk_in_layer_names():
    """The `*` as first letter is used by AutoCAD for internal layer names,
    which do not show up in the layers panel. Only the first letter can be a asterisk.
    """
    assert is_valid_layer_name("*Layer") is True
    assert is_valid_layer_name("*") is False
    assert is_valid_layer_name("L*ayer") is False
    assert is_valid_layer_name("Layer*") is False


def test_allow_dxf_unicode_encoding_in_layer_names():
    assert is_valid_layer_name(r"tschüss mit \U+00FC") is True


def test_allow_dxf_mplus_encoding_in_layer_names():
    # I don't know the real name of this encoding, so I call it "mplus" encoding
    assert is_valid_layer_name(r"\M+5D7DF\M+5CFDF\M+5BCDC") is True


def test_strange_but_valid_layer_name():
    assert is_valid_layer_name("Layer|Layer") is True


def test_is_adsk_special_layer():
    assert is_valid_layer_name("*adsk_xyz") is True
    assert is_valid_layer_name("*ADSK_xyz") is True
    assert is_valid_layer_name("ADSK_xyz*") is False


def test_is_valid_lineweight():
    assert is_valid_lineweight(0) is True
    assert is_valid_lineweight(50) is True
    assert is_valid_lineweight(211) is True
    assert is_valid_lineweight(-4) is False, "is too small"
    assert is_valid_lineweight(212) is False, "is too big"
    assert is_valid_lineweight(10) is False
    assert is_valid_lineweight(False) is False
    assert is_valid_lineweight(50.0) is False
    assert is_valid_lineweight("50") is False


def test_lineweight_fixer():
    assert fix_lineweight(-4) == -1, "too small, fix as BYLAYER"
    assert fix_lineweight(212) == 211, "too big, fix as biggest lineweight"
    assert fix_lineweight(10) == 13, "invalid, fix as next valid lineweight"


@pytest.mark.parametrize(
    "value", [math.nan, math.inf, -math.inf, 10.5, "10", None, True]
)
def test_lineweight_fixer_handles_non_integer_values(value):
    assert fix_lineweight(value) == LINEWEIGHT_DEFAULT


def test_is_valid_aci_color():
    assert is_valid_aci_color(-1) is False
    assert is_valid_aci_color(0) is True
    assert is_valid_aci_color(257) is True
    assert is_valid_aci_color(258) is False
    assert is_valid_aci_color(1.5) is False
    assert is_valid_aci_color(True) is False
    assert is_valid_aci_color("1") is False


def test_is_in_integer_range():
    validator = is_in_integer_range(1, 10)
    assert validator(0) is False
    assert validator(1) is True
    assert validator(9) is True
    assert validator(10) is False, "exclude end value"


def test_fit_into_integer_range():
    fixer = fit_into_integer_range(0, 6)
    assert fixer(-1) == 0
    assert fixer(0) == 0
    assert fixer(5) == 5
    assert fixer(6) == 5, "exclude end value"


def test_is_in_float_range():
    validator = is_in_float_range(1, 10)
    assert validator(0) is False
    assert validator(1) is True
    assert validator(9) is True
    assert validator(10) is True, "include end value"
    assert validator("x") is False
    assert validator(None) is False
    assert validator(True) is False


def test_fit_into_float_range():
    fixer = fit_into_float_range(0.25, 4.00)
    assert fixer(0.24) == 0.25
    assert fixer(0.25) == 0.25
    assert fixer(0.50) == 0.50
    assert fixer(4.00) == 4.00, "include end value"
    assert fixer(4.01) == 4.00


def test_is_not_null_vector():
    assert is_not_null_vector((0, 0, 1)) is True
    assert is_not_null_vector((0, 1, 0)) is True
    assert is_not_null_vector((1, 0, 0)) is True
    assert is_not_null_vector((0, 0, 0)) is False
    assert is_not_null_vector((math.nan, 0, 0)) is False
    assert is_not_null_vector((0, math.inf, 0)) is False
    assert is_not_null_vector((0, 0, -math.inf)) is False
    assert is_not_null_vector((1e-12, 0, 0)) is False
    assert is_not_null_vector((0.75e-12, 0.75e-12, 0.75e-12)) is True


def test_is_positive_value():
    assert is_positive(1) is True
    assert is_positive(0.5) is True
    assert is_positive(0) is False
    assert is_positive(0.0) is False
    assert is_positive(-1) is False


def test_is_integer_bool():
    assert is_integer_bool(0) is True
    assert is_integer_bool(1) is True
    assert is_integer_bool(2) is False
    assert is_integer_bool(-1) is False


def test_fix_integer_bool():
    assert fix_integer_bool(0) == 0
    assert fix_integer_bool(1) == 1
    assert fix_integer_bool(None) == 0
    assert fix_integer_bool("") == 0
    assert fix_integer_bool("A") == 1
    assert fix_integer_bool(2) == 1
    assert fix_integer_bool(-1) == 1


@pytest.mark.parametrize(
    "invalid_text",
    [
        "test\ntext\r",
        "test\r\ntext",
        "testtext^",
        "test\ntext^",
        "test\ntext^\r",
    ],
)
def test_is_valid_one_line_text(invalid_text):
    assert is_valid_one_line_text(invalid_text) is False


@pytest.mark.parametrize(
    "invalid_text",
    [
        "test\ntext\r",
        "test\r\ntext",
        "testtext^",
        "test\ntext^",
        "test\ntext^\r",
    ],
)
def test_fix_invalid_one_line_text(invalid_text):
    assert fix_one_line_text(invalid_text) == "testtext"


def test_is_not_negative():
    assert is_not_negative(-1) is False
    assert is_not_negative(-1e-9) is False
    assert is_not_negative(0) is True
    assert is_not_negative(1e-9) is True
    assert is_not_negative(1) is True


def test_is_not_zero():
    assert is_not_zero(-1) is True
    assert is_not_zero(-1e-9) is True
    assert is_not_zero(1e-9) is True
    assert is_not_zero(1) is True
    assert is_not_zero(0) is False
    assert is_not_zero(0.0) is False
    assert is_not_zero(1e-12) is False
    assert is_not_zero(-1e-12) is False
    assert is_not_zero(math.nan) is False
    assert is_not_zero(math.inf) is False
    assert is_not_zero(-math.inf) is False


def test_is_one_of():
    _validator = is_one_of({1, 3, 5})
    assert _validator(0) is False
    assert _validator(2) is False
    assert _validator(4) is False
    assert _validator(1) is True
    assert _validator(3) is True
    assert _validator(5) is True
    assert _validator(True) is False
    bool_validator = is_one_of({True, False})
    assert bool_validator(True) is True
    assert bool_validator(False) is True


def test_is_greater_or_equal_zero():
    assert is_greater_or_equal_zero(-1) is False
    assert is_greater_or_equal_zero(0) is True
    assert is_greater_or_equal_zero(1) is True


def test_is_valid_bitmask():
    validator = is_valid_bitmask(3)
    assert validator(0) is True
    assert validator(1) is True
    assert validator(2) is True
    assert validator(3) is True
    assert validator(4) is False


def test_fix_bitmask():
    fixer = fix_bitmask(3)
    assert fixer(0) == 0
    assert fixer(1) == 1
    assert fixer(2) == 2
    assert fixer(3) == 3
    assert fixer(4) == 0
    assert fixer(5) == 1


@pytest.mark.parametrize("aci", [255, -7, -1, 1, 7, 255])
def test_is_valid_layer_color(aci):
    assert is_valid_layer_color_index(aci) is True
    assert fix_layer_color(aci) == aci


@pytest.mark.parametrize("aci", [256, 0, 256])
def test_is_not_valid_layer_color(aci):
    assert is_valid_layer_color_index(aci) is False
    assert fix_layer_color(aci) == 7


@pytest.mark.parametrize("handle", ["0", "100", "FEFE"])
def test_is_a_handle(handle):
    assert is_handle(handle) is True


@pytest.mark.parametrize(
    "handle",
    [
        None,
        0,
        0x200000,
        True,
        b"100",
        "",
        "xyz",
        "-1",
        "0x20",
        " 1 ",
        "1_0",
        "FF GG",
        "１２",
    ],
)
def test_is_not_a_handle(handle):
    assert is_handle(handle) is False


@pytest.mark.parametrize(
    "t",
    [
        0x02000000,  # 100% transparent
        0x0200007F,  # 50% transparent
        0x020000FF,  # opaque
        0x01000000,  # ByBlock
    ],
)
def test_is_transparency(t):
    assert is_transparency(t) is True


@pytest.mark.parametrize(
    "t",
    [
        None,
        0,
        127,
        255,
        0x01000001,
        -1,
        0x02000100,
        0x030000FF,
        True,
        1.0,
    ],
)
def test_is_not_transparency(t):
    assert is_transparency(t) is False


@pytest.mark.parametrize(
    "rgb",
    [
        (0, 0, 0),
        [0, 0, 0],
        (255, 255, 255),
        [255, 255, 255],
    ],
)
def test_is_valid_rgb(rgb):
    assert is_valid_rgb(rgb) is True


@pytest.mark.parametrize(
    "rgb",
    [
        None,
        1,
        1.0,
        "1",
        (0,),
        (0, 0),
        (0, 0, 0, 0),
        (-1, 0, 0),
        (256, 0, 0),
        ("0", 0, 0),
        (0.0, 0, 0),  # no floats!
    ],
)
def test_is_not_valid_rgb(rgb):
    assert is_valid_rgb(rgb) is False


def test_encoded_forbidden_table_name_characters():
    assert is_valid_table_name(r"abc\U+002Fdef") is False
    assert is_valid_table_name(r"abc\U+003Adef") is False
    assert is_valid_table_name(r"abc\U+") is False
    assert is_valid_table_name(r"abc\U+00FC") is True


def test_table_name_length_limit():
    assert is_valid_table_name("x" * 255) is True
    assert is_valid_table_name("x" * 256) is False


def test_style_name_allows_empty_shape_file_name():
    assert is_valid_style_name("") is True
    assert is_valid_style_name("Standard") is True
    assert is_valid_style_name("Layer/") is False


@pytest.mark.parametrize(
    "validator",
    [
        is_valid_table_name,
        is_valid_layer_name,
        is_valid_block_name,
        is_valid_vport_name,
    ],
)
def test_empty_table_names_are_invalid(validator):
    assert validator("") is False


def test_asterisk_names_require_non_empty_suffix():
    assert is_valid_block_name("*") is False
    assert is_valid_vport_name("*") is False
    assert is_valid_layer_name("*") is False
    assert is_adsk_special_layer("*") is False
    assert is_valid_block_name("*Block") is True
    assert is_valid_vport_name("*ACTIVE") is True
    assert is_valid_vport_name("*active") is True


@pytest.mark.parametrize("factory", [is_in_integer_range, fit_into_integer_range])
@pytest.mark.parametrize("start, end", [(10, 1), (1, 1)])
def test_integer_range_factories_reject_invalid_bounds(factory, start, end):
    with pytest.raises(ValueError):
        factory(start, end)


@pytest.mark.parametrize(
    "factory",
    [
        is_in_integer_range,
        fit_into_integer_range,
        is_in_float_range,
        fit_into_float_range,
    ],
)
def test_range_factories_return_single_argument_callables(factory):
    func = factory(0, 10)
    assert len(inspect.signature(func).parameters) == 1


@pytest.mark.parametrize("factory", [is_in_float_range, fit_into_float_range])
def test_float_range_factories_reject_invalid_bounds(factory):
    with pytest.raises(ValueError):
        factory(10.0, 1.0)
    with pytest.raises(ValueError):
        factory(math.nan, 1.0)
    with pytest.raises(ValueError):
        factory(0.0, math.nan)
    with pytest.raises(ValueError):
        factory(0.0, math.inf)


def test_float_range_factories_accept_single_value_range():
    validator = is_in_float_range(1.0, 1.0)
    assert validator(1.0) is True
    assert validator(0.9) is False
    fixer = fit_into_float_range(1.0, 1.0)
    assert fixer(0.5) == 1.0
    assert fixer(1.0) == 1.0


def test_fit_into_float_range_rejects_nan_value():
    fixer = fit_into_float_range(0.25, 4.0)
    with pytest.raises(ValueError):
        fixer(math.nan)


def test_integer_validators_reject_bool_and_float():
    assert is_integer_bool(True) is False
    assert is_integer_bool(1.0) is False
    assert is_in_integer_range(0, 2)(True) is False
    assert is_in_integer_range(0, 2)(1.0) is False
    assert is_valid_bitmask(3)(True) is False
    assert is_valid_rgb((True, 0, 0)) is False
    assert is_valid_rgb(b"\x00\x00\x00") is False


def test_header_validator_rejects_trailing_variable_name():
    with pytest.raises(DXFStructureError):
        list(header_validator([DXFTag(9, "$ACADVER")]))
    with pytest.raises(DXFStructureError):
        list(
            header_validator(
                [
                    DXFTag(9, "$ACADVER"),
                    DXFTag(1, "AC1009"),
                    DXFTag(9, "$INSBASE"),
                ]
            )
        )


def test_header_validator_rejects_consecutive_variable_names():
    with pytest.raises(DXFStructureError):
        list(header_validator([DXFTag(9, "$ACADVER"), DXFTag(9, "$INSBASE")]))


def test_header_validator_rejects_incomplete_variable_name():
    with pytest.raises(DXFValueError):
        list(header_validator([DXFTag(9, "$"), DXFTag(1, "AC1009")]))


def test_header_validator_error_message():
    with pytest.raises(
        DXFStructureError, match=r"Invalid header variable tag \(100, foo\)\."
    ):
        list(header_validator([DXFTag(100, "foo"), DXFTag(1, "bar")]))


VALID_INFO_HEADER = """  0
SECTION
  2
HEADER
  9
$ACADVER
  1
AC1032
  9
$DWGCODEPAGE
  3
ANSI_1252
  9
$HANDSEED
  5
FF
  9
$INSUNITS
 70
6
  9
$INSBASE
 10
1.0
 20
2.0
 30
3.0
  0
ENDSEC
"""


def test_dxf_info_reads_header_variables():
    info = dxf_info(io.StringIO(VALID_INFO_HEADER))
    assert info.version == "AC1032"
    assert info.release == "R2018"
    assert info.encoding == "cp1252"
    assert info.handseed == "FF"
    assert info.insert_units == 6
    assert info.insert_base == (1.0, 2.0, 3.0)


@pytest.mark.parametrize(
    "text",
    [
        "",
        "0\nSECTION\n",
        "0\nSECTION\n2\nHEADER\n",
        "0\nSECTION\n2\nHEADER\n9\n$ACADVER\n",
        "0\nSECTION\n2\nHEADER\n9\n$ACADVER\n1\n",
        "0\nSECTION\n2\nHEADER\n9\n$INSBASE\n10\n1.0\n",
    ],
)
def test_dxf_info_handles_truncated_header(text):
    info = dxf_info(io.StringIO(text))
    assert info.version == "AC1009"
    assert info.release == "R12"
    assert info.insert_base == (0.0, 0.0, 0.0)


def test_dxf_info_does_not_trust_point_tag_codes():
    text = """  0
SECTION
  2
HEADER
  9
$INSBASE
 10
1.0
 30
3.0
 20
2.0
  0
ENDSEC
"""
    info = dxf_info(io.StringIO(text))
    assert info.insert_base == (0.0, 0.0, 0.0)


def test_dxf_info_accepts_2d_point_without_z():
    text = """  0
SECTION
  2
HEADER
  9
$INSBASE
 10
1.0
 20
2.0
  9
$ACADVER
  1
AC1032
  0
ENDSEC
"""
    info = dxf_info(io.StringIO(text))
    assert info.insert_base == (1.0, 2.0, 0.0)
    assert info.version == "AC1032"
    assert info.release == "R2018"


def test_dxf_info_ignores_unknown_version():
    info = DXFInfo()
    assert info.set_header_var("$ACADVER", "garbage") == 0
    assert info.version == "AC1009"
    assert info.release == "R12"
    text = """  0
SECTION
  2
HEADER
  9
$ACADVER
  1
AC9999
  0
ENDSEC
"""
    info = dxf_info(io.StringIO(text))
    assert info.version == "AC1009"
    assert info.release == "R12"


def test_dwg_version_missing_file(tmp_path):
    path = tmp_path / "missing.dwg"
    assert dwg_version(path) is None
    assert is_dwg_file(path) is False


def test_dxf_file_probes_missing_file(tmp_path):
    path = tmp_path / "missing.dxf"
    assert is_dxf_file(path) is False
    assert is_binary_dxf_file(path) is False


def test_dwg_version_reads_file_header(tmp_path):
    path = tmp_path / "test.dwg"
    path.write_bytes(b"AC1032" + b"\x00" * 20)
    assert dwg_version(path) == "AC1032"
    assert is_dwg_file(path) is True
    path.write_bytes(b"garbage data")
    assert dwg_version(path) is None


if __name__ == "__main__":
    pytest.main([__file__])
