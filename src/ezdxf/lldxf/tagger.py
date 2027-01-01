# Copyright (c) 2016-2026, Manfred Moitzi
# License: MIT License
from __future__ import annotations
from typing import Iterable, TextIO, Iterator, Any, Optional, Sequence
import math
import struct
from .types import (
    DXFTag,
    DXFVertex,
    DXFBinaryTag,
    BYTES,
    INT16,
    INT32,
    INT64,
    DOUBLE,
    POINT_CODES,
    TYPE_TABLE,
    BINARY_DATA,
    MAX_GROUP_CODE,
    is_point_code,
)
from .const import DXFStructureError
from ezdxf.tools.codepage import toencoding


def internal_tag_compiler(s: str) -> Iterable[DXFTag]:
    """Yields DXF tags from a trusted DXF string.

    The compiler is the fast path for well-formed DXF data from internal
    sources. It does not validate group codes and does not skip comment tags
    (group code 999).

    Args:
        s: DXF text with lines separated by ``"\\n"``

    """
    assert isinstance(s, str)
    lines: list[str] = s.split("\n")
    # split() creates an extra item, if s ends with '\n',
    # but lines[-1] can be an empty string!!!
    if s.endswith("\n"):
        lines.pop()
    pos: int = 0
    count: int = len(lines)
    point: tuple[str, ...]
    while pos < count:
        code = int(lines[pos])
        value = lines[pos + 1]
        pos += 2
        if code in POINT_CODES:
            # next tag; y-axis is mandatory - internal_tag_compiler relies on
            # well formed DXF strings:
            y = lines[pos + 1]
            pos += 2
            if pos < count:
                # next tag; z coordinate just for 3d points
                z_code = int(lines[pos])
                z = lines[pos + 1]
            else:  # if string s ends with a 2d point
                z_code, z = -1, ""
            if z_code == code + 20:  # 3d point
                pos += 2
                point = (value, y, z)
            else:  # 2d point
                point = (value, y)
            yield DXFVertex(code, point)  # 2d/3d point
        elif code in BINARY_DATA:
            yield DXFBinaryTag.from_string(code, value)
        else:  # single value tag: int, float or string
            yield DXFTag(code, TYPE_TABLE.get(code, str)(value))


# No performance advantage by processing binary data!
#
# Profiling result for just reading DXF data (profiling/raw_data_reading.py):
# Loading the example file "torso_uniform.dxf" (50MB) by readline() from a
# text stream with decoding takes ~0.65 seconds longer than loading the same
# file as binary data.
#
# Text :1.30s vs Binary data: 0.65s)
# This is twice the time, but without any processing, ascii_tags_loader() takes
# ~5.3 seconds to process this file.
#
# And this performance advantage is more than lost by the necessary decoding
# of the binary data afterwards, even much fewer strings have to be decoded,
# because numeric data like group codes and vertices doesn't need to be
# decoded.
#
# I assume the runtime overhead for calling Python functions is the reason.


def ascii_tags_loader(stream: TextIO, skip_comments: bool = True) -> Iterator[DXFTag]:
    """Yields :class:`~ezdxf.lldxf.types.DXFTag` objects from a text `stream`.

    The text stream is an untrusted external source. The loader does not
    optimize point coordinates. It skips comment tags (group code 999) if
    `skip_comments` is ``True``. `DXFTag.code` is an ``int`` in the range 0 to
    ``MAX_GROUP_CODE``. `DXFTag.value` is a Unicode string without line
    endings. The loader supports file system streams and :class:`StringIO`
    streams. It requires only the :meth:`readline` method.

    Args:
        stream: text stream
        skip_comments: skip comment tags (group code 999) if ``True``

    Raises:
        DXFStructureError: invalid or out-of-range group code, or missing tag
            value

    """
    line: int = 1
    eof = False
    yield_comments = not skip_comments
    # localize attributes
    readline = stream.readline
    _DXFTag = DXFTag
    # readline() returns an empty string at EOF, not exception will be raised!
    while not eof:
        code: str = readline()
        if code:  # empty string indicates EOF
            try:
                group_code = int(code)
            except ValueError:
                raise DXFStructureError(
                    f'Invalid group code "{code.rstrip(chr(13) + chr(10))}" '
                    f"at line {line}."
                )
            if "_" in code or not 0 <= group_code <= MAX_GROUP_CODE:
                raise DXFStructureError(
                    f'Invalid group code "{code.rstrip(chr(13) + chr(10))}" '
                    f"at line {line}."
                )
        else:
            return

        value: str = readline()
        if value:  # empty string indicates EOF
            value = value.rstrip("\r\n")
            if group_code == 0 and value == "EOF":
                eof = True  # yield EOF tag but ignore any data beyond EOF
            if group_code != 999 or yield_comments:
                yield _DXFTag(group_code, value)
            line += 2
        else:
            raise DXFStructureError(
                f"Missing value for group code {group_code} at line {line}."
            )


def _iter_binary_tags(data: bytes, r12: bool) -> Iterator[tuple[int, Any]]:
    """Yields raw binary DXF tags as ``(code, value)`` tuples.

    String values are raw ``bytes``. Numeric values are decoded Python types.
    Binary chunks are ``bytes`` values.

    """
    data_length = len(data)
    index: int = 22
    unpack = struct.unpack_from
    value: Any

    while index < data_length:
        # decode next group code
        if r12:
            code = data[index]
            if code == 255:  # extended data
                if index + 3 > data_length:
                    raise DXFStructureError("Truncated group code in binary DXF data.")
                code = (data[index + 2] << 8) | data[index + 1]
                index += 3
            else:
                index += 1
        else:  # 2-byte group code
            if index + 2 > data_length:
                raise DXFStructureError("Truncated group code in binary DXF data.")
            code = (data[index + 1] << 8) | data[index]
            index += 2
        if not 0 <= code <= MAX_GROUP_CODE:
            raise DXFStructureError(f"Invalid group code {code} in binary DXF data.")

        # decode next value
        if code in BINARY_DATA:
            if index >= data_length:
                raise DXFStructureError(
                    "Truncated binary chunk length in binary DXF data."
                )
            length = data[index]
            index += 1
            end_index = index + length
            if end_index > data_length:
                raise DXFStructureError("Truncated binary chunk in binary DXF data.")
            value = data[index:end_index]
            index = end_index
        elif code in INT16:
            if index + 2 > data_length:
                raise DXFStructureError("Truncated tag value in binary DXF data.")
            value = unpack("<h", data, offset=index)[0]
            index += 2
        elif code in DOUBLE:
            if index + 8 > data_length:
                raise DXFStructureError("Truncated tag value in binary DXF data.")
            value = unpack("<d", data, offset=index)[0]
            index += 8
            if not math.isfinite(value):
                raise DXFStructureError(
                    "Non-finite floating point value in binary DXF data."
                )
        elif code in INT32:
            if index + 4 > data_length:
                raise DXFStructureError("Truncated tag value in binary DXF data.")
            value = unpack("<i", data, offset=index)[0]
            index += 4
        elif code in INT64:
            if index + 8 > data_length:
                raise DXFStructureError("Truncated tag value in binary DXF data.")
            value = unpack("<q", data, offset=index)[0]
            index += 8
        elif code in BYTES:
            if index >= data_length:
                raise DXFStructureError("Truncated tag value in binary DXF data.")
            value = data[index]
            index += 1
        else:  # zero terminated string
            start_index = index
            try:
                end_index = data.index(b"\x00", start_index)
            except ValueError:
                raise DXFStructureError("Missing string terminator in binary DXF data.")
            value = data[start_index:end_index]
            index = end_index + 1
        yield code, value


def binary_tags_loader(
    data: bytes, errors: str = "surrogateescape"
) -> Iterator[DXFTag]:
    """Yields :class:`~ezdxf.lldxf.types.DXFTag` or
    :class:`~ezdxf.lldxf.types.DXFBinaryTag` objects from binary DXF `data`.

    The binary data is an untrusted external source. The loader does not
    optimize point coordinates. It rejects non-finite floating point values
    and stops at the EOF tag. The loader ignores trailing data after the EOF
    tag. `DXFTag.code` is an ``int`` in the range 0 to ``MAX_GROUP_CODE``.
    `DXFTag.value` is a Unicode string, ``float``, ``int`` or ``bytes`` for
    binary chunks.

    Args:
        data: binary DXF data
        errors: decoding error handler for string values

            - ``"surrogateescape"`` preserves possible binary data (default)
            - ``"ignore"`` drops invalid data
            - ``"replace"`` replaces invalid data with U+FFFD
            - ``"strict"`` raises an :class:`UnicodeDecodeError`

    Raises:
        DXFStructureError: not a binary DXF data structure, invalid group code,
            truncated data, missing string terminator, invalid DXF version, or
            non-finite floating point value
        UnicodeDecodeError: if `errors` is ``"strict"`` and a decoding error occurs

    """
    if data[:22] != b"AutoCAD Binary DXF\r\n\x1a\x00":
        raise DXFStructureError("Not a binary DXF data structure.")

    def find_header_variable(
        tags: Iterator[tuple[int, Any]], name: bytes, value_code: int
    ) -> Optional[bytes]:
        variable: Optional[bytes] = None
        for code, value in tags:
            if code == 0 and value == b"ENDSEC":
                return None
            if variable == name and code == value_code and isinstance(value, bytes):
                return value
            variable = value if code == 9 and isinstance(value, bytes) else None
        return None

    def scan_version() -> Optional[bytes]:
        for candidate_r12 in (True, False):
            try:
                tags = _iter_binary_tags(data, candidate_r12)
                for code, value in tags:
                    if code == 999:
                        continue
                    if code == 0 and value == b"SECTION":
                        return find_header_variable(tags, b"$ACADVER", 1)
                    break
            except DXFStructureError:
                continue
        return None

    def scan_params() -> tuple[str, str]:
        dxfversion = "AC1009"
        encoding = "cp1252"

        version_raw = scan_version()
        if version_raw is not None:
            try:
                dxfversion = version_raw.decode("ascii")
            except UnicodeDecodeError:
                raise DXFStructureError("Invalid DXF version in binary DXF data.")
            if (
                len(dxfversion) != 6
                or not dxfversion.startswith("AC")
                or not dxfversion[2:].isdigit()
            ):
                raise DXFStructureError(
                    f'Invalid DXF version "{dxfversion}" in binary DXF data.'
                )

        if dxfversion >= "AC1021":
            encoding = "utf8"
        else:
            tags = _iter_binary_tags(data, dxfversion <= "AC1009")
            codepage_raw = find_header_variable(tags, b"$DWGCODEPAGE", 3)
            if codepage_raw is not None:
                try:
                    codepage = codepage_raw.decode("ascii")
                except UnicodeDecodeError:
                    raise DXFStructureError("Invalid code page in binary DXF data.")
                encoding = toencoding(codepage)

        return encoding, dxfversion

    encoding, dxfversion = scan_params()
    r12 = dxfversion <= "AC1009"
    for code, value in _iter_binary_tags(data, r12):
        if code in BINARY_DATA:
            yield DXFBinaryTag(code, value)
            continue
        if isinstance(value, bytes):
            value = value.decode(encoding, errors=errors)
        yield DXFTag(code, value)
        if code == 0 and value == "EOF":
            return


def tag_compiler(tags: Iterator[DXFTag]) -> Iterator[DXFTag]:
    """Compiles low-level DXF tags into typed tags.

    The function converts tag values created by :func:`ascii_tags_loader`,
    :func:`json_tag_loader` or :func:`binary_tags_loader` into Python types.
    It combines point component tags in x, y[, z] order into
    :class:`~ezdxf.lldxf.types.DXFVertex` objects.

    The function expects coordinates in x, y[, z] order. The DXF standard does
    not require this order. Older CAD applications can write LINE coordinates
    in x1, x2, y1, y2 order. Use
    :func:`ezdxf.lldxf.repair.tag_reorder_layer` for these files::

        tag_compiler(tag_reorder_layer(ascii_tags_loader(stream)))

    Args:
        tags: iterable of low-level DXF tags

    Raises:
        DXFStructureError: invalid tag, missing coordinate, or invalid point order

    """

    def error_msg(tag):
        return (
            f'Invalid tag (code={tag.code}, value="{tag.value}") ' f"near line: {line}."
        )

    undo_tag: Optional[DXFTag] = None
    line: int = 0
    point: tuple[Any, ...]
    # Silencing mypy by "type: ignore", because this is a work horse function
    # and should not be slowed down by isinstance(...) checks or unnecessary
    # cast() calls
    while True:
        if undo_tag is not None:
            x = undo_tag
            undo_tag = None
        else:
            try:
                x = next(tags)
            except StopIteration:
                return
            line += 2
        code: int = x.code
        if code in POINT_CODES:
            try:
                y = next(tags)
            except StopIteration:
                line += 2
                raise DXFStructureError(
                    f"Missing required y coordinate near line: {line}."
                )
            line += 2
            if y.code != code + 10:  # like 20 for base x-code 10
                raise DXFStructureError(
                    f"Missing required y coordinate near line: {line}."
                )
            try:
                z = next(tags)
            except StopIteration:
                point = (x.value, y.value)
                try:
                    yield DXFVertex(code, point)
                except (TypeError, ValueError):
                    raise DXFStructureError(
                        f"Invalid floating point values near line: {line}."
                    )
                return
            line += 2
            try:
                # z-axis like (30, 0.0) for base x-code 10
                if z.code == code + 20:
                    point = (x.value, y.value, z.value)
                else:
                    point = (x.value, y.value)
                    undo_tag = z
                yield DXFVertex(code, point)
            except (TypeError, ValueError):
                raise DXFStructureError(
                    f"Invalid floating point values near line: {line}."
                )
        elif code in BINARY_DATA:
            # Maybe pre compiled in low level tagger (binary DXF):
            if isinstance(x, DXFBinaryTag):
                tag = x
            else:
                try:
                    tag = DXFBinaryTag.from_string(code, x.value)
                except (TypeError, ValueError):
                    raise DXFStructureError(f"Invalid binary data near line: {line}.")
            yield tag
        else:  # Just a single tag
            try:
                # Fast path!
                if code == 0:
                    value = x.value.strip()
                else:
                    value = x.value
                yield DXFTag(code, TYPE_TABLE.get(code, str)(value))
            except (AttributeError, TypeError, ValueError, OverflowError):
                raise DXFStructureError(error_msg(x))


def _is_finite_number(value: Any) -> bool:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return False
    try:
        return math.isfinite(float(value))
    except (OverflowError, ValueError):
        return False


def _is_json_scalar(value: Any) -> bool:
    return isinstance(value, str) or _is_finite_number(value)


def json_tag_loader(
    data: Sequence[Any], skip_comments: bool = True
) -> Iterator[DXFTag]:
    """Yields :class:`~ezdxf.lldxf.types.DXFTag` objects from JSON tag `data`.

    The JSON data is an untrusted external source. The loader expects a
    sequence of ``[group-code, value]`` pairs. It supports the compact and
    verbose JSON tag formats. In verbose format, values are strings. In
    compact format, numeric values are numbers. Integer group codes require
    JSON integers in compact format. Point group codes with a list of two or
    three coordinates are split into separate component tags. The loader skips
    comment tags (group code 999) if `skip_comments` is ``True``.

    `DXFTag.code` is an ``int`` in the range 0 to ``MAX_GROUP_CODE``. Values
    must be strings or finite numbers. Point group codes can also have a list
    or tuple of two or three finite numeric coordinates.

    Args:
        data: JSON data structure as a sequence of ``[group-code, value]`` pairs
        skip_comments: skip comment tags (group code 999) if ``True``

    Raises:
        DXFStructureError: invalid tag entry, group code, value type, non-integer
            value for an integer group code, or point coordinate list

    """
    yield_comments = not skip_comments
    _DXFTag = DXFTag
    try:
        entries = iter(data)
    except TypeError:
        raise DXFStructureError("JSON tag data must be a sequence of tag pairs.")
    for tag_number, entry in enumerate(entries):
        if not isinstance(entry, (list, tuple)) or len(entry) != 2:
            raise DXFStructureError(
                f"Invalid tag entry at tag number {tag_number}; "
                "expected a [group-code, value] pair."
            )
        code, value = entry
        if isinstance(code, bool) or not isinstance(code, int):
            raise DXFStructureError(
                f'Invalid group code "{code}" in tag number {tag_number}.'
            )
        if not 0 <= code <= MAX_GROUP_CODE:
            raise DXFStructureError(
                f'Invalid group code "{code}" in tag number {tag_number}.'
            )
        if is_point_code(code) and isinstance(value, (list, tuple)):
            if len(value) not in (2, 3):
                raise DXFStructureError(
                    f"Point tag at tag number {tag_number} requires "
                    "two or three coordinates."
                )
            for index, coordinate in enumerate(value):
                if not _is_finite_number(coordinate):
                    raise DXFStructureError(
                        f"Invalid point coordinate at tag number {tag_number}."
                    )
                yield _DXFTag(code + index * 10, coordinate)
            continue
        if not _is_json_scalar(value):
            raise DXFStructureError(f"Invalid tag value at tag number {tag_number}.")
        if TYPE_TABLE.get(code) is int and isinstance(value, float):
            raise DXFStructureError(
                f"Invalid integer value at tag number {tag_number}."
            )
        if code != 999 or yield_comments:
            yield _DXFTag(code, value)
        if code == 0 and value == "EOF":
            return
