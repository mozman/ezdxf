# Copyright (c) 2011-2027, Manfred Moitzi
# License: MIT License
from __future__ import annotations
from enum import Enum, auto
from typing import Iterable, Iterator

from .tags import Tags, DXFTag
from .const import DXFStructureError, DXFValueError, DXFKeyError
from .types import (
    NONE_TAG,
    APP_DATA_MARKER,
    SUBCLASS_MARKER,
    XDATA_MARKER,
    EMBEDDED_OBJ_MARKER,
    is_app_data_marker,
    is_embedded_object_marker,
)
from .tagger import internal_tag_compiler

_MARKER_CODES = frozenset(
    {APP_DATA_MARKER, SUBCLASS_MARKER, EMBEDDED_OBJ_MARKER, XDATA_MARKER}
)


class _MarkerKind(Enum):
    DATA = auto()
    APP_DATA = auto()
    SUBCLASS = auto()
    XDATA = auto()
    EMBEDDED_OBJECT = auto()


def _classify_marker(tag: DXFTag, allow_app_data: bool = False) -> _MarkerKind:
    if allow_app_data and is_app_data_marker(tag):
        return _MarkerKind.APP_DATA
    if tag.code == SUBCLASS_MARKER:
        return _MarkerKind.SUBCLASS
    if tag.code == XDATA_MARKER:
        return _MarkerKind.XDATA
    if is_embedded_object_marker(tag):
        return _MarkerKind.EMBEDDED_OBJECT
    return _MarkerKind.DATA


def _validate_subclass_marker(tag: DXFTag) -> None:
    if not isinstance(tag.value, str) or not tag.value:
        raise DXFStructureError(f"Invalid subclass marker: {tag!r}")


def _validate_xdata_marker(tag: DXFTag) -> None:
    if not isinstance(tag.value, str) or not tag.value:
        raise DXFStructureError(f"Invalid XDATA marker: {tag!r}")


def _validate_appdata_marker(tag: DXFTag) -> None:
    value = tag.value
    if not isinstance(value, str) or len(value) < 2 or "}" in value:
        raise DXFStructureError(f"Invalid AppData marker: {tag!r}")


def _collect_class(
    xtags: ExtendedTags,
    data: Tags,
    tags: Iterator[DXFTag],
    allow_app_data: bool,
) -> DXFTag:
    """Collect a base class or subclass until the next structure marker."""
    for tag in tags:
        if tag.code not in _MARKER_CODES:
            data.append(tag)
            continue
        kind = _classify_marker(tag, allow_app_data)
        if kind == _MarkerKind.APP_DATA:
            _validate_appdata_marker(tag)
            _collect_app_data(xtags, tag, tags)
        elif kind == _MarkerKind.SUBCLASS:
            _validate_subclass_marker(tag)
            xtags.subclasses.append(data)
            return tag
        elif kind == _MarkerKind.XDATA:
            _validate_xdata_marker(tag)
            xtags.subclasses.append(data)
            return tag
        elif kind == _MarkerKind.EMBEDDED_OBJECT:
            xtags.subclasses.append(data)
            return tag
        else:
            data.append(tag)
    xtags.subclasses.append(data)
    return NONE_TAG


def _collect_base_class(xtags: ExtendedTags, tags: Iterator[DXFTag]) -> DXFTag:
    """Collect the base class tags.

    The base class contains AppData, but not XDATA and ends with a subclass
    marker, XDATA marker or embedded object marker.
    """
    # All subclasses begin with (100, subclass name) EXCEPT DIMASSOC
    # has a subclass starting with: (1, AcDbOsnapPointRef)
    # This special subclass is ignored by ezdxf, content is included in
    # the preceding subclass: (100, AcDbDimAssoc)
    # TEXT contains 2x the (100, AcDbText).
    #
    # Therefore it is not possible to use an (ordered) dict with
    # the subclass name as key, but usual use case is access by
    # numerical index.
    return _collect_class(xtags, Tags(), tags, allow_app_data=True)


def _collect_subclass(
    xtags: ExtendedTags, starttag: DXFTag, tags: Iterator[DXFTag]
) -> DXFTag:
    """Collect a subclass that starts with `starttag`.

    A subclass does not contain AppData or XDATA and ends with a subclass
    marker, XDATA marker or embedded object marker.
    """
    return _collect_class(xtags, Tags([starttag]), tags, allow_app_data=False)


def _collect_app_data(
    xtags: ExtendedTags, starttag: DXFTag, tags: Iterator[DXFTag]
) -> None:
    """Collect AppData in the base class."""
    data = Tags([starttag])
    closing_strings = ("}", starttag.value[1:] + "}")
    for tag in tags:
        if is_app_data_marker(tag):
            _validate_appdata_marker(tag)
            raise DXFStructureError(f"Nested AppData marker: {tag!r}")
        data.append(tag)
        if tag.code == APP_DATA_MARKER and tag.value in closing_strings:
            xtags.appdata.append(data)
            return
    raise DXFStructureError("Missing closing (102, '}') tag in appdata structure.")


def _collect_xdata(
    xtags: ExtendedTags, starttag: DXFTag, tags: Iterator[DXFTag]
) -> DXFTag:
    """Collect XDATA at the end of an entity."""
    data = Tags([starttag])
    for tag in tags:
        if tag.code == XDATA_MARKER:
            _validate_xdata_marker(tag)
            xtags.xdata.append(data)
            return tag
        data.append(tag)
    xtags.xdata.append(data)
    return NONE_TAG


def _collect_embedded_object(
    xtags: ExtendedTags, starttag: DXFTag, tags: Iterator[DXFTag]
) -> DXFTag:
    """Collect an embedded object starting with a (101, 'Embedded Object') tag."""
    if xtags.embedded_objects is None:
        xtags.embedded_objects = list()
    data = Tags([starttag])
    for tag in tags:
        if tag.code not in _MARKER_CODES:
            data.append(tag)
            continue
        kind = _classify_marker(tag)
        if kind == _MarkerKind.EMBEDDED_OBJECT or kind == _MarkerKind.XDATA:
            if kind == _MarkerKind.XDATA:
                _validate_xdata_marker(tag)
            xtags.embedded_objects.append(data)
            return tag
        data.append(tag)
    xtags.embedded_objects.append(data)
    return NONE_TAG


def _validate_pos(pos: int) -> None:
    if isinstance(pos, bool) or not isinstance(pos, int):
        raise TypeError("pos must be an int")
    if pos < 0:
        raise DXFValueError("pos must not be negative")


class ExtendedTags:
    """Manage the extended DXF tag structure of an entity.

    The structure contains the base class and subclasses, AppData, XDATA and
    embedded objects.

    Args:
        tags: iterable of DXFTag objects

    Raises:
        DXFValueError: `tags` is a string
        DXFStructureError: malformed structure markers or data
    """

    __slots__ = ("subclasses", "appdata", "xdata", "embedded_objects")

    def __init__(self, tags: Iterable[DXFTag] | None = None):
        if isinstance(tags, str):
            raise DXFValueError(
                "use ExtendedTags.from_text() to create tags from a string."
            )

        # code == 102, keys are "{<arbitrary name>", values are Tags()
        self.appdata: list[Tags] = list()

        # code == 100, keys are "subclass-name", values are Tags()
        self.subclasses: list[Tags] = list()

        # code >= 1000, keys are "APPID", values are Tags()
        self.xdata: list[Tags] = list()

        # Store embedded objects as list, but embedded objects are rare, so
        # storing an empty list for every DXF entity is waste of memory.
        # Support for multiple embedded objects is maybe future proof, but
        # for now only one embedded object per entity is used.
        self.embedded_objects: list[Tags] | None = None

        if tags is None:
            self.subclasses.append(Tags())
        else:
            self._setup(iter(tags))

    def entity_name(self) -> str:
        """Return the DXF type and handle as a string."""
        try:
            dxftype = self.dxftype()
        except DXFStructureError:
            dxftype = "<?>"
        try:
            handle = f"(#{self.get_handle()})"
        except DXFValueError:
            handle = ""
        return dxftype + handle

    def get_handle(self) -> str:
        """Return the DXF handle as a hex string.

        Raises:
            DXFValueError: no handle found
        """
        try:
            base_class = self.subclasses[0]
        except IndexError:
            raise DXFValueError("No handle found.") from None
        return base_class.get_handle()

    def dxftype(self) -> str:
        """Return the DXF type as a string, for example ``"LINE"``.

        Raises:
            DXFStructureError: base class is empty or malformed
        """
        try:
            base_class = self.subclasses[0]
            tag = base_class[0]
        except IndexError:
            raise DXFStructureError("base class is empty") from None
        if tag.code != 0 or not isinstance(tag.value, str) or not tag.value:
            raise DXFStructureError(f"Invalid base class tag: {tag!r}")
        return tag.value

    def _setup(self, tags: Iterator[DXFTag]) -> None:
        tag = _collect_base_class(self, tags)
        while tag.code == SUBCLASS_MARKER:
            tag = _collect_subclass(self, tag, tags)

        while is_embedded_object_marker(tag):
            tag = _collect_embedded_object(self, tag, tags)

        # XDATA appear after an embedded object.
        while tag.code == XDATA_MARKER:
            tag = _collect_xdata(self, tag, tags)

        if tag is not NONE_TAG:
            raise DXFStructureError("Unexpected tag '%r' at end of entity." % tag)

    def _find_subclass(self, name: str, pos: int = 0) -> Tags | None:
        _validate_pos(pos)
        for index in range(pos, len(self.subclasses)):
            subclass = self.subclasses[index]
            if not subclass:
                continue
            marker = subclass[0]
            if marker.code == SUBCLASS_MARKER and marker.value == name:
                return subclass
        return None

    def get_subclass(self, name: str, pos: int = 0) -> Tags:
        """Return the subclass `name`.

        Search from subclass index `pos` and include `pos` in the search.

        Args:
            name: subclass name as a string, for example "AcDbEntity"
            pos: start index for the search

        Raises:
            TypeError: `pos` is not an int
            DXFValueError: `pos` is negative
            DXFKeyError: subclass does not exist
        """
        subclass = self._find_subclass(name, pos)
        if subclass is None:
            raise DXFKeyError(f'Subclass "{name}" does not exist.')
        return subclass

    def has_subclass(self, name: str) -> bool:
        """Return ``True`` if subclass `name` exists."""
        return self._find_subclass(name) is not None

    @classmethod
    def from_text(cls, text: str) -> ExtendedTags:
        """Create :class:`ExtendedTags` from DXF text."""
        return cls(internal_tag_compiler(text))
