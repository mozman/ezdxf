# Copyright (C) 2018-2027, Manfred Moitzi
# License: MIT License
"""Validation helpers for DXF data, tag streams, and DXF files.

The module provides predicates and fixers for DXF values, DXF tag streams and
DXF files. Name validators decode CIF and MIF escapes before they check the
decoded name.

The scalar zero check uses the fixed absolute tolerance ``ZERO_TOLERANCE``.
The null vector check compares the vector magnitude with the fixed absolute
tolerance ``NULL_VECTOR_TOLERANCE``. Both validators reject non-finite values.
"""

from __future__ import annotations
from typing import TextIO, Iterable, Optional, cast, Sequence, Iterator
import logging
import io
import bisect
import math
import string

from .const import (
    DXFStructureError,
    DXFError,
    DXFValueError,
    DXFTypeError,
    DXFAppDataError,
    DXFXDataError,
    APP_DATA_MARKER,
    HEADER_VAR_MARKER,
    XDATA_MARKER,
    INVALID_LAYER_NAME_CHARACTERS,
    acad_release,
    VALID_DXF_LINEWEIGHT_VALUES,
    VALID_DXF_LINEWEIGHTS,
    LINEWEIGHT_BYLAYER,
    LINEWEIGHT_DEFAULT,
    TRANSPARENCY_BYBLOCK,
)

from .encoding import decode_dxf_escapes
from .tagger import ascii_tags_loader, binary_tags_loader
from .types import is_embedded_object_marker, DXFTag, NONE_TAG
from ezdxf.tools.codepage import toencoding
from ezdxf.math import NULLVEC, Vec3

logger = logging.getLogger("ezdxf")

ZERO_TOLERANCE: float = 1e-12
NULL_VECTOR_TOLERANCE: float = 1e-12
MAX_TABLE_NAME_LENGTH: int = 255


def _is_int(value) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


class DXFInfo:
    """Contains basic information about a DXF document.

    Attributes:
        release: DXF release name, for example ``"R2018"``
        version: DXF version string, for example ``"AC1032"``
        encoding: Python codec name
        handseed: Next available handle as hexadecimal string
        insert_units: Drawing insertion units code
        insert_base: Insertion base point as :class:`~ezdxf.math.Vec3`
    """

    EXPECTED_COUNT = 5

    def __init__(self) -> None:
        self.release: str = "R12"
        self.version: str = "AC1009"
        self.encoding: str = "cp1252"
        self.handseed: str = "0"
        self.insert_units: int = 0  # unitless
        self.insert_base: Vec3 = NULLVEC

    def __str__(self) -> str:
        return "\n".join(self.data_strings())

    def data_strings(self) -> list[str]:
        """Return the information as a list of formatted strings."""
        from ezdxf import units

        return [
            f"release: {self.release}",
            f"version: {self.version}",
            f"encoding: {self.encoding}",
            f"next handle: 0x{self.handseed}",
            f"insert units: {self.insert_units} <{units.decode(self.insert_units)}>",
            f"insert base point: {self.insert_base}",
        ]

    def set_header_var(self, name: str, value) -> int:
        """Update the record from one HEADER variable.

        Args:
            name: HEADER variable name, for example ``"$ACADVER"``
            value: HEADER variable value

        Returns:
            1 if this record uses `name`, otherwise 0.
        """
        if name == "$ACADVER":
            version = str(value)
            release = acad_release.get(version)
            if release is None:
                return 0
            self.version = version
            self.release = release
        elif name == "$DWGCODEPAGE":
            self.encoding = toencoding(str(value))
        elif name == "$HANDSEED":
            self.handseed = str(value)
        elif name == "$INSUNITS":
            try:
                self.insert_units = int(value)
            except (ValueError, TypeError):
                pass
        elif name == "$INSBASE":
            try:
                self.insert_base = Vec3(value)
            except (ValueError, TypeError):
                pass
        else:
            return 0
        return 1


def dxf_info(stream: TextIO) -> DXFInfo:
    """Read basic information from the HEADER section of an ASCII DXF stream.

    Args:
        stream: text stream of an ASCII DXF document

    Returns:
        A :class:`DXFInfo` object with version, encoding, handle seed, units and
        insertion base point.
    """
    return _detect_dxf_info(ascii_tags_loader(stream))


def binary_dxf_info(data: bytes) -> DXFInfo:
    """Read basic information from the HEADER section of binary DXF data.

    Args:
        data: binary DXF document data

    Returns:
        A :class:`DXFInfo` object with version, encoding, handle seed, units and
        insertion base point.
    """
    return _detect_dxf_info(binary_tags_loader(data))


def _next_tag(tagger: Iterator[DXFTag]) -> DXFTag:
    try:
        return next(tagger, NONE_TAG)
    except DXFError:
        return NONE_TAG


def _read_header_point(
    x_value, tagger: Iterator[DXFTag]
) -> tuple[Optional[Vec3], DXFTag]:
    y_tag = _next_tag(tagger)
    if y_tag is NONE_TAG:
        return None, NONE_TAG
    if y_tag.code != 20:
        return None, y_tag
    z_value = 0.0
    next_tag = _next_tag(tagger)
    if next_tag is not NONE_TAG and next_tag.code == 30:
        z_tag = next_tag
        next_tag = _next_tag(tagger)
        try:
            z_value = float(z_tag.value)
        except (TypeError, ValueError):
            return None, next_tag
    try:
        x = float(x_value)
        y = float(y_tag.value)
    except (TypeError, ValueError):
        return None, next_tag
    return Vec3(x, y, z_value), next_tag


def _detect_dxf_info(tagger: Iterator[DXFTag]) -> DXFInfo:
    info = DXFInfo()
    # comments will be skipped
    if _next_tag(tagger) != (0, "SECTION"):
        # unexpected or invalid DXF structure
        return info
    if _next_tag(tagger) != (2, "HEADER"):
        # Without a leading HEADER section the document is processed as DXF R12 file
        # with only an ENTITIES section.
        return info
    tag = _next_tag(tagger)
    found: int = 0
    while tag is not NONE_TAG and tag != (0, "ENDSEC"):
        if tag.code != HEADER_VAR_MARKER:
            tag = _next_tag(tagger)
            continue
        var_name = str(tag.value)
        value_tag = _next_tag(tagger)
        if value_tag is NONE_TAG:
            break
        code, value = value_tag
        next_tag = NONE_TAG
        if code == 10:
            value, next_tag = _read_header_point(value, tagger)
            if value is None:
                tag = next_tag
                continue
        found += info.set_header_var(var_name, value)
        if found >= DXFInfo.EXPECTED_COUNT:
            break
        tag = next_tag if next_tag is not NONE_TAG else _next_tag(tagger)
    return info


def header_validator(tagger: Iterable[DXFTag]) -> Iterable[DXFTag]:
    """Check the tag structure of the content of the HEADER section.

    Do not include the ``(0, "SECTION")``, ``(2, "HEADER")`` and
    ``(0, "ENDSEC")`` tags. Each HEADER variable name must be followed by one
    value tag.

    Args:
        tagger: iterable of low-level tags or compiled tags

    Yields:
        The input tags.

    Raises:
        DXFStructureError: for invalid group codes or a missing value
        DXFValueError: for an invalid HEADER variable name
    """
    variable_name = ""
    expecting_value = False
    for tag in tagger:
        code, value = tag
        if expecting_value:
            if code == HEADER_VAR_MARKER:
                raise DXFStructureError(
                    f'Missing value for header variable "{variable_name}".'
                )
            expecting_value = False
        else:
            if code != HEADER_VAR_MARKER:
                raise DXFStructureError(
                    f"Invalid header variable tag ({code}, {value})."
                )
            if not isinstance(value, str) or not value.startswith("$"):
                raise DXFValueError(
                    f'Invalid header variable name "{value}", missing leading "$".'
                )
            if len(value) < 2:
                raise DXFValueError(
                    f'Invalid header variable name "{value}", '
                    f'missing name after "$".'
                )
            variable_name = value
            expecting_value = True
        yield tag
    if expecting_value:
        raise DXFStructureError(f'Missing value for header variable "{variable_name}".')


def entity_structure_validator(tags: list[DXFTag]) -> Iterable[DXFTag]:
    """Check the DXF entity tag structure.

    The validator checks these rules:

    - AppData markers cannot be nested. Every opening tag ``(102, "{...")``
      needs a closing tag.
    - Extended group codes (>= 1000) can appear before the XDATA section.
    - The XDATA section starts with ``(1001, APPID)`` and is always at the end
      of an entity.
    - The XDATA section accepts only group codes >= 1000.
    - XDATA control strings ``(1002, "{")`` and ``(1002, "}")`` must be
      balanced in each APPID group.
    - Embedded objects can follow XDATA.

    Group code 102 tags in XRECORD entities are data, not AppData markers, so
    the validator does not check them as AppData. The XDATA rules still apply
    to XRECORD entities.

    Args:
        tags: list of :class:`DXFTag`

    Yields:
        The input tags.

    Raises:
        DXFAppDataError: for invalid AppData
        DXFXDataError: for invalid XDATA
    """
    assert isinstance(tags, list)
    if not tags:
        return
    dxftype = cast(str, tags[0].value)
    is_xrecord = dxftype == "XRECORD"
    handle: str = "???"
    app_data: bool = False
    xdata: bool = False
    xdata_list_level: int = 0
    app_data_closing_tag: str = "}"
    embedded_object: bool = False
    for tag in tags:
        if tag.code == 5 and handle == "???":
            handle = cast(str, tag.value)

        if is_embedded_object_marker(tag):
            embedded_object = True

        if embedded_object:  # no further validation
            yield tag
            continue  # with next tag

        if xdata and not embedded_object:
            if tag.code < 1000:
                dxftype = cast(str, tags[0].value)
                raise DXFXDataError(
                    f"Invalid XDATA structure in entity {dxftype}(#{handle}), "
                    f"only group code >=1000 allowed in XDATA section"
                )
            if tag.code == 1002:
                value = cast(str, tag.value)
                if value == "{":
                    xdata_list_level += 1
                elif value == "}":
                    xdata_list_level -= 1
                else:
                    raise DXFXDataError(
                        f'Invalid XDATA control string (1002, "{value}") entity'
                        f" {dxftype}(#{handle})."
                    )
                if xdata_list_level < 0:  # more closing than opening tags
                    raise DXFXDataError(
                        f"Invalid XDATA structure in entity {dxftype}(#{handle}), "
                        f'unbalanced list markers, missing  (1002, "{{").'
                    )

        if tag.code == APP_DATA_MARKER and not is_xrecord:
            # Ignore control tags (102, ...) tags in XRECORD
            value = cast(str, tag.value)
            if value.startswith("{"):
                if app_data:  # already in app data mode
                    raise DXFAppDataError(
                        f"Invalid APP DATA structure in entity {dxftype}"
                        f"(#{handle}), APP DATA can not be nested."
                    )
                app_data = True
                # 'APPID}' is also a valid closing tag
                app_data_closing_tag = value[1:] + "}"
            elif value == "}" or value == app_data_closing_tag:
                if not app_data:
                    raise DXFAppDataError(
                        f"Invalid APP DATA structure in entity {dxftype}"
                        f'(#{handle}), found (102, "}}") tag without opening tag.'
                    )
                app_data = False
                app_data_closing_tag = "}"
            else:
                raise DXFAppDataError(
                    f'Invalid APP DATA structure tag (102, "{value}") in '
                    f"entity {dxftype}(#{handle})."
                )

        # XDATA section starts with (1001, APPID) and is always at the end of
        # an entity.
        if tag.code == XDATA_MARKER:
            if xdata:
                if xdata_list_level != 0:
                    raise DXFXDataError(
                        f"Invalid XDATA structure in entity {dxftype}(#{handle}), "
                        f'unbalanced list markers, missing  (1002, "}}").'
                    )
                xdata_list_level = 0
            else:
                xdata = True
                if app_data:
                    raise DXFAppDataError(
                        f"Invalid APP DATA structure in entity {dxftype}"
                        f'(#{handle}), missing closing tag (102, "}}").'
                    )
        yield tag

    if app_data:
        raise DXFAppDataError(
            f"Invalid APP DATA structure in entity {dxftype}(#{handle}), "
            f'missing closing tag (102, "}}").'
        )
    if xdata:
        if xdata_list_level < 0:
            raise DXFXDataError(
                f"Invalid XDATA structure in entity {dxftype}(#{handle}), "
                f'unbalanced list markers, missing  (1002, "{{").'
            )
        elif xdata_list_level > 0:
            raise DXFXDataError(
                f"Invalid XDATA structure in entity {dxftype}(#{handle}), "
                f'unbalanced list markers, missing  (1002, "}}").'
            )


def is_dxf_file(filename: str) -> bool:
    """Return ``True`` if `filename` is an ASCII DXF file.

    Return ``False`` if the file cannot be opened.
    """
    try:
        with io.open(filename, errors="ignore") as fp:
            return is_dxf_stream(fp)
    except OSError:
        return False


def is_binary_dxf_file(filename: str) -> bool:
    """Return ``True`` if `filename` is a binary DXF file.

    Return ``False`` if the file cannot be opened.
    """
    try:
        with open(filename, "rb") as fp:
            sentinel = fp.read(22)
    except OSError:
        return False
    return sentinel == b"AutoCAD Binary DXF\r\n\x1a\x00"


def is_dwg_file(filename: str) -> bool:
    """Return ``True`` if `filename` is a DWG file.

    Return ``False`` if the file cannot be opened.
    """
    return dwg_version(filename) is not None


def dwg_version(filename: str) -> Optional[str]:
    """Return the DWG version of `filename` as string or ``None``.

    The function returns ``None`` if the file cannot be opened or the file
    header does not contain a known DWG version.

    Args:
        filename: path to the DWG file

    Returns:
        DWG version string like ``"AC1032"`` or ``None``.
    """
    try:
        with open(str(filename), "rb") as fp:
            version = fp.read(6).decode(errors="ignore")
    except OSError:
        return None
    if version not in acad_release:
        return None
    return version


def is_dxf_stream(stream: TextIO) -> bool:
    """Return ``True`` if `stream` contains an ASCII DXF structure."""
    try:
        reader = ascii_tags_loader(stream)
    except DXFError:
        return False
    try:
        for tag in reader:
            # The common case for well formed DXF files
            if tag == (0, "SECTION"):
                return True
            # Accept/Ignore tags in front of first SECTION - like AutoCAD and
            # BricsCAD, but group code should be < 1000, until reality proofs
            # otherwise.
            if tag.code > 999:
                return False
    except DXFStructureError:
        pass
    return False


# Names used in symbol table records and in dictionaries must follow these rules:
#
# - Names can be any length in ObjectARX, but symbol names entered by users in
#   AutoCAD are limited to 255 characters.
# - AutoCAD preserves the case of names but does not use the case in
#   comparisons. For example, AutoCAD considers "Floor" to be the same symbol
#   as "FLOOR."
# - Names can be composed of all characters allowed by Windows or Mac OS for
#   filenames, except comma (,), backquote (‘), semi-colon (;), and equal
#   sign (=).
# http://help.autodesk.com/view/OARX/2018/ENU/?guid=GUID-83ABF20A-57D4-4AB3-8A49-D91E0F70DBFF


def is_valid_table_name(name: str) -> bool:
    """Return ``True`` if `name` is a valid DXF symbol table name.

    The validator decodes CIF and MIF escapes before it checks the name. The
    decoded name must contain 1 to 255 characters and must not contain
    forbidden characters.
    """
    if not name:
        return False
    decoded_name = decode_dxf_escapes(name)
    if not decoded_name or len(decoded_name) > MAX_TABLE_NAME_LENGTH:
        return False
    return not any(char in INVALID_LAYER_NAME_CHARACTERS for char in decoded_name)


def is_valid_style_name(name: str) -> bool:
    """Return ``True`` if `name` is a valid DXF text style name.

    SHX shape file entries use an empty name, so this validator accepts an
    empty string in addition to valid table names.
    """
    return name == "" or is_valid_table_name(name)


def make_table_key(name: str) -> str:
    """Return the case-insensitive table key for `name`.

    Raises:
        DXFTypeError: if `name` is not a string
    """
    if not isinstance(name, str):
        raise DXFTypeError(f"name has to be a string, got {type(name)}")
    return name.lower()


def is_valid_layer_name(name: str) -> bool:
    """Return ``True`` if `name` is a valid DXF layer name."""
    if is_adsk_special_layer(name):
        return True
    return is_valid_table_name(name)


def is_adsk_special_layer(name: str) -> bool:
    """Return ``True`` if `name` is an Autodesk special layer name."""
    if name.startswith("*") and len(name) > 1:
        # Special Autodesk layers starts with the otherwise invalid character *
        # These layers do not show up in the layer panel.
        # Only the first letter can be an asterisk.
        return is_valid_table_name(name[1:])
    return False


def is_valid_block_name(name: str) -> bool:
    """Return ``True`` if `name` is a valid DXF block name."""
    if name.startswith("*"):
        return len(name) > 1 and is_valid_table_name(name[1:])
    return is_valid_table_name(name)


def is_valid_vport_name(name: str) -> bool:
    """Return ``True`` if `name` is a valid DXF viewport name."""
    if name.startswith("*"):
        return len(name) > 1 and name.upper() == "*ACTIVE"
    return is_valid_table_name(name)


def is_valid_lineweight(lineweight: int) -> bool:
    """Return ``True`` if `lineweight` is a valid DXF lineweight value."""
    return _is_int(lineweight) and lineweight in VALID_DXF_LINEWEIGHT_VALUES


def fix_lineweight(lineweight: int) -> int:
    """Clamp and round `lineweight` to the next valid DXF lineweight value.

    Return ``LINEWEIGHT_DEFAULT`` if `lineweight` is not an integer.
    """
    if not _is_int(lineweight):
        return LINEWEIGHT_DEFAULT
    if lineweight in VALID_DXF_LINEWEIGHT_VALUES:
        return lineweight
    if lineweight < -3:
        return LINEWEIGHT_BYLAYER
    if lineweight > 211:
        return 211
    index = bisect.bisect(VALID_DXF_LINEWEIGHTS, lineweight)
    return VALID_DXF_LINEWEIGHTS[index]


def is_valid_aci_color(aci: int) -> bool:
    """Return ``True`` if `aci` is a valid ACI color index."""
    return _is_int(aci) and 0 <= aci <= 257


def is_valid_rgb(rgb) -> bool:
    """Return ``True`` if `rgb` is a sequence of three integer RGB values."""
    if not isinstance(rgb, Sequence) or isinstance(rgb, (str, bytes, bytearray)):
        return False
    if len(rgb) != 3:
        return False
    return all(_is_int(value) and 0 <= value <= 255 for value in rgb)


def _validate_integer_range_bounds(start: int, end: int) -> None:
    if start >= end:
        raise ValueError(f"start ({start}) must be less than end ({end})")


def _validate_float_range_bounds(start: float, end: float) -> None:
    if not math.isfinite(start) or not math.isfinite(end):
        raise ValueError(f"range bounds ({start}, {end}) must be finite")
    if start > end:
        raise ValueError(f"start ({start}) must not be greater than end ({end})")


def is_in_integer_range(start: int, end: int):
    """Return a validator for integer values in the range `start` <= value < `end`.

    Raises:
        ValueError: if `start` is not less than `end`
    """
    _validate_integer_range_bounds(start, end)

    def _validator(value: int) -> bool:
        return (
            isinstance(value, int)
            and not isinstance(value, bool)
            and start <= value < end
        )

    return _validator


def fit_into_integer_range(start: int, end: int):
    """Return a fixer that clamps integer values to `start` <= value < `end`.

    Raises:
        ValueError: if `start` is not less than `end`
    """
    _validate_integer_range_bounds(start, end)
    last = end - 1

    def _fixer(value: int) -> int:
        if start <= value < end:
            return value
        return start if value < start else last

    return _fixer


def fit_into_float_range(start: float, end: float):
    """Return a fixer that clamps float values to `start` <= value <= `end`.

    Raises:
        ValueError: if a bound is not finite, `start` is greater than `end`, or
            the input value is not finite
    """
    _validate_float_range_bounds(start, end)
    isfinite = math.isfinite

    def _fixer(value: float) -> float:
        if not isfinite(value):
            raise ValueError(f"value ({value}) must be finite")
        if value < start:
            return start
        if value > end:
            return end
        return value

    return _fixer


def is_in_float_range(start: float, end: float):
    """Return a validator for float values in the range `start` <= value <= `end`.

    The validator returns ``False`` for non-numeric values and ``bool`` values.

    Raises:
        ValueError: if a bound is not finite or `start` is greater than `end`
    """
    _validate_float_range_bounds(start, end)
    isfinite = math.isfinite

    def _validator(value: float) -> bool:
        if isinstance(value, bool):
            return False
        try:
            return isfinite(value) and start <= value <= end
        except TypeError:
            return False

    return _validator


def is_not_null_vector(v) -> bool:
    """Return ``True`` if `v` is finite and not a null vector.

    The validator compares the vector magnitude with the fixed absolute
    tolerance ``NULL_VECTOR_TOLERANCE``.
    """
    vec = Vec3(v)
    return vec.is_finite and vec.magnitude > NULL_VECTOR_TOLERANCE


def is_not_zero(v: float) -> bool:
    """Return ``True`` if `v` is finite and not close to zero.

    The validator compares the absolute value with the fixed absolute tolerance
    ``ZERO_TOLERANCE``.
    """
    return math.isfinite(v) and abs(v) > ZERO_TOLERANCE


def is_not_negative(v) -> bool:
    """Return ``True`` if `v` is not negative."""
    return v >= 0


is_greater_or_equal_zero = is_not_negative


def is_positive(v) -> bool:
    """Return ``True`` if `v` is greater than zero."""
    return v > 0


is_greater_zero = is_positive


def is_valid_bitmask(mask: int):
    """Return a validator for integer bitmasks that use only bits from `mask`."""

    def _validator(value: int) -> bool:
        return _is_int(value) and not bool(~mask & value)

    return _validator


def fix_bitmask(mask: int):
    """Return a fixer that keeps only bits from `mask`."""

    def _fixer(value: int) -> int:
        return mask & value

    return _fixer


def is_integer_bool(v) -> bool:
    """Return ``True`` if `v` is the integer value 0 or 1."""
    return _is_int(v) and v in (0, 1)


def fix_integer_bool(v) -> int:
    """Convert `v` to the integer boolean value 0 or 1."""
    return 1 if v else 0


def is_one_of(values: set):
    """Return a validator that checks membership in `values`.

    The validator rejects ``bool`` values if `values` contains no ``bool``
    values.
    """
    accepts_bool = any(isinstance(value, bool) for value in values)

    def _validator(v) -> bool:
        if isinstance(v, bool) and not accepts_bool:
            return False
        return v in values

    return _validator


def is_valid_one_line_text(text: str) -> bool:
    """Return ``True`` if `text` has no line break and does not end with ``^``."""
    return not text.endswith("^") and not any(char in "\n\r" for char in text)


def fix_one_line_text(text: str) -> str:
    """Remove line breaks and trailing ``^`` characters from `text`."""
    return text.replace("\n", "").replace("\r", "").rstrip("^")


def is_valid_attrib_tag(tag: str) -> bool:
    """Return ``True`` if `tag` is a valid DXF ATTRIB tag."""
    return is_valid_one_line_text(tag)


def fix_attrib_tag(tag: str) -> str:
    """Return a valid DXF ATTRIB tag from `tag`."""
    return fix_one_line_text(tag)


def is_handle(handle) -> bool:
    """Return ``True`` if `handle` is a non-empty ASCII hexadecimal string.

    The validator accepts ``"0"`` because DXF uses zero as a valid handle.
    """
    return (
        isinstance(handle, str)
        and bool(handle)
        and all(char in string.hexdigits for char in handle)
    )


def is_transparency(value) -> bool:
    """Return ``True`` if `value` is a valid DXF transparency value.

    Valid values are ``TRANSPARENCY_BYBLOCK`` and values in the inclusive range
    ``0x02000000`` to ``0x020000FF``.
    """
    if not _is_int(value):
        return False
    return value == TRANSPARENCY_BYBLOCK or 0x02000000 <= value <= 0x020000FF
