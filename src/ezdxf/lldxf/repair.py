# Copyright (c) 2016-2026, Manfred Moitzi
# License: MIT License
"""Repair helpers for loading damaged DXF tag streams.

This module supports :mod:`ezdxf.recover` and is internal API. It intentionally
accepts malformed legacy DXF data and repairs or removes invalid tags. These
helpers are not validators for the normal loading path.

Old DXF files from self-written exporters can contain invalid handles, point
coordinates, XDATA group codes, and entity structures. Keep the repair helpers
permissive so that :mod:`ezdxf.recover` can salvage these files. Do not replace
the legacy filters with strict validation intended for normal DXF loading.
"""
from __future__ import annotations
from typing import (
    Iterable,
    Optional,
    TYPE_CHECKING,
    Sequence,
    Any,
    Iterator,
)
from functools import partial
import logging
from .tags import DXFTag
from .types import POINT_CODES, NONE_TAG, VALID_XDATA_GROUP_CODES

if TYPE_CHECKING:
    from ezdxf.eztypes import Tags

logger = logging.getLogger("ezdxf")


def tag_reorder_layer(tagger: Iterable[DXFTag]) -> Iterator[DXFTag]:
    """Reorder coordinates of legacy DXF Entities, for now only LINE.

    Input Raw tag filter.

    Args:
        tagger: low level tagger

    """

    collector: Optional[list] = None
    for tag in tagger:
        if tag.code == 0:
            if collector is not None:
                # stop collecting if inside a supported entity
                entity = _s(collector[0].value)
                yield from COORDINATE_FIXING_TOOLBOX[entity](collector)  # type: ignore
                collector = None

            if _s(tag.value) in COORDINATE_FIXING_TOOLBOX:
                collector = [tag]
                # do not yield collected tag yet
                tag = NONE_TAG
        else:  # tag.code != 0
            if collector is not None:
                collector.append(tag)
                # do not yield collected tag yet
                tag = NONE_TAG
        if tag is not NONE_TAG:
            yield tag


# invalid point codes if not part of a point started with 1010, 1011, 1012, 1013
INVALID_Y_CODES = {code + 10 for code in POINT_CODES}
INVALID_Z_CODES = {code + 20 for code in POINT_CODES}
# A single group code 38 is an elevation tag (e.g. LWPOLYLINE)
# Is (18, 28, 38?) is a valid point code?
INVALID_Z_CODES.remove(38)
INVALID_CODES = INVALID_Y_CODES | INVALID_Z_CODES
X_CODES = POINT_CODES


def filter_invalid_point_codes(tagger: Iterable[DXFTag]) -> Iterable[DXFTag]:
    """Filter invalid and misplaced point group codes.

    - removes x-axis without following y-axis
    - removes y- and z-axis without leading x-axis

    Args:
        tagger: low level tagger

    """

    def entity() -> str:
        if handle_tag:
            return f"in entity #{_s(handle_tag[1])}"
        else:
            return ""

    expected_code = -1
    z_code = 0
    point: list[Any] = []
    handle_tag = None
    for tag in tagger:
        code = tag[0]
        if code == 5:  # ignore DIMSTYLE entity
            handle_tag = tag
        if point and code != expected_code:
            # at least x, y axis is required else ignore point
            if len(point) > 1:
                yield from point
            else:
                logger.info(f"remove misplaced x-axis tag: {str(point[0])}" + entity())
            point.clear()

        if code in X_CODES:
            expected_code = code + 10
            z_code = code + 20
            point.append(tag)
        elif code == expected_code:
            point.append(tag)
            expected_code += 10
            if expected_code > z_code:
                expected_code = -1
        else:
            # ignore point group codes without leading x-axis
            if code not in INVALID_CODES:
                yield tag
            else:
                axis = "y-axis" if code in INVALID_Y_CODES else "z-axis"
                logger.info(f"remove misplaced {axis} tag: {str(tag)}" + entity())

    if len(point) == 1:
        logger.info(f"remove misplaced x-axis tag: {str(point[0])}" + entity())
    elif len(point) > 1:
        yield from point


def fix_coordinate_order(tags: Tags, codes: Sequence[int] = (10, 11)):
    """Reorders coordinate tags of legacy DXF entities.

    This helper repairs coordinate order in old DXF tag streams and is used by
    :func:`tag_reorder_layer`. It does not validate missing coordinates.
    """

    def extend_codes():
        for code in codes:
            yield code  # x tag
            yield code + 10  # y tag
            yield code + 20  # z tag

    def get_coords(code: int):
        # if x or y coordinate is missing, it is a DXFStructureError
        # but here is not the location to validate the DXF structure
        try:
            yield coordinates[code]
        except KeyError:
            pass
        try:
            yield coordinates[code + 10]
        except KeyError:
            pass
        try:
            yield coordinates[code + 20]
        except KeyError:
            pass

    coordinate_codes = frozenset(extend_codes())
    coordinates = {}
    remaining_tags = []
    insert_pos = None
    for tag in tags:
        # separate tags
        if tag.code in coordinate_codes:
            coordinates[tag.code] = tag
            if insert_pos is None:
                insert_pos = tags.index(tag)
        else:
            remaining_tags.append(tag)

    if len(coordinates) == 0:
        # no coordinates found, this is probably a DXFStructureError,
        # but here is not the location to validate the DXF structure,
        # just do nothing.
        return tags

    ordered_coords = []
    for code in codes:
        ordered_coords.extend(get_coords(code))
    remaining_tags[insert_pos:insert_pos] = ordered_coords
    return remaining_tags


COORDINATE_FIXING_TOOLBOX = {
    "LINE": partial(fix_coordinate_order, codes=(10, 11)),
}


def filter_invalid_xdata_group_codes(
    tags: Iterable[DXFTag],
) -> Iterator[DXFTag]:
    """Yields tags with supported XDATA group codes.

    Removes unsupported XDATA group codes from untrusted input for the recover
    path or for export filtering.
    """
    return (tag for tag in tags if tag.code in VALID_XDATA_GROUP_CODES)


def _structure_name(tag: DXFTag) -> str:
    """Returns the normalized structure name of `tag`."""
    return _s(tag.value).strip().upper()


def _normalize_legacy_handle(value: Any) -> Any:
    """Returns a strict ASCII hex handle for legacy input or ``None``.

    Returns ``None`` for unparseable values and non-positive handle values.
    """
    try:
        number = int(value, 16)
    except (TypeError, ValueError):
        return None
    if number <= 0:
        return None
    if isinstance(value, bytes):
        if all(byte in b"0123456789abcdefABCDEF" for byte in value):
            return value
        return f"{number:X}".encode("ascii")
    if isinstance(value, str):
        if value and all(char in "0123456789abcdefABCDEF" for char in value):
            return value
        return f"{number:X}"
    return None


def filter_invalid_handles(tags: Iterable[DXFTag]) -> Iterator[DXFTag]:
    """Removes handle tags that cannot be parsed as hexadecimal values.

    This filter is intentionally lenient and is used only by
    :func:`ezdxf.recover.safe_tag_loader`. It accepts legacy handle syntax such
    as ``" 1"``, ``"+1"``, ``"1_0"``, and ``"0x20"``. It skips the HEADER
    section because the ``$HANDSEED`` header variable also uses group code 5.
    """
    line = -1
    handle_code = 5
    structure_tag = ""
    in_header = False
    expect_section_name = False
    for tag in tags:
        line += 2
        if tag.code == 0:
            structure_tag = tag.value
            name = _structure_name(tag)
            expect_section_name = name == "SECTION"
            if name in ("ENDSEC", "EOF"):
                in_header = False
            if name == "DIMSTYLE":
                handle_code = 105
            else:
                handle_code = 5
        elif expect_section_name:
            expect_section_name = False
            if tag.code == 2:
                in_header = _structure_name(tag) == "HEADER"
        elif tag.code == handle_code and not in_header:
            try:
                int(tag.value, 16)
            except ValueError:
                logger.warning(
                    f'skipped invalid handle "{_s(tag.value)}" in '
                    f'DXF entity "{_s(structure_tag)}" near line {line}'
                )
                continue
        yield tag


def normalize_legacy_handles(tags: Iterable[DXFTag]) -> Iterator[DXFTag]:
    """Normalizes legacy handle syntax in the recover tag stream.

    Rewrites values such as ``" 1"`` and ``"0x20"`` to strict ASCII
    hexadecimal handles and removes unparseable or non-positive handles. This
    helper is used only by :func:`ezdxf.recover.safe_tag_loader` and skips the
    HEADER section to preserve the ``$HANDSEED`` value.
    """
    line = -1
    handle_code = 5
    structure_tag = ""
    in_header = False
    expect_section_name = False
    for tag in tags:
        line += 2
        if tag.code == 0:
            structure_tag = tag.value
            name = _structure_name(tag)
            expect_section_name = name == "SECTION"
            if name in ("ENDSEC", "EOF"):
                in_header = False
            if name == "DIMSTYLE":
                handle_code = 105
            else:
                handle_code = 5
        elif expect_section_name:
            expect_section_name = False
            if tag.code == 2:
                in_header = _structure_name(tag) == "HEADER"
        elif tag.code == handle_code and not in_header:
            normalized = _normalize_legacy_handle(tag.value)
            if normalized is None:
                logger.warning(
                    f'skipped invalid handle "{_s(tag.value)}" in '
                    f'DXF entity "{_s(structure_tag)}" near line {line}'
                )
                continue
            if normalized != tag.value:
                logger.warning(
                    f'normalized legacy handle "{_s(tag.value)}" to '
                    f'"{_s(normalized)}" in DXF entity '
                    f'"{_s(structure_tag)}" near line {line}'
                )
                tag = DXFTag(handle_code, normalized)
        yield tag


def _s(b) -> str:
    if isinstance(b, bytes):
        return b.decode(encoding="ascii", errors="ignore")
    return b
