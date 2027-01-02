# Copyright (c) 2011-2027, Manfred Moitzi
# License: MIT License
"""
Tags
----

:class:`Tags` is a list of :class:`~ezdxf.lldxf.types.DXFTag` objects and
inherits from the Python ``list`` class. Tag order can be important. Some
group codes can occur multiple times in one entity. For example,
:class:`~ezdxf.entities.material.Material` uses the same group codes for the
normal map and the diffuse map with different meanings.

"""
from __future__ import annotations
from typing import Callable, Iterable, Iterator, Any, Optional

from .const import DXFStructureError, DXFValueError, STRUCTURE_MARKER
from .types import DXFTag, dxftag, tuples_to_tags
from .tagger import internal_tag_compiler
from . import types

_MISSING = object()


def _normalize_range(start: int, end: Optional[int], length: int) -> tuple[int, int]:
    if isinstance(start, bool) or not isinstance(start, int):
        raise TypeError("start must be an int")
    if end is None:
        end = length
    elif isinstance(end, bool) or not isinstance(end, int):
        raise TypeError("end must be an int or None")
    if start < 0 or end < 0:
        raise ValueError("start and end must not be negative")
    return start, min(end, length)


class Tags(list):
    """Collection of :class:`~ezdxf.lldxf.types.DXFTag` objects as a flat list.

    Low-level tag container for advanced usage.

    """

    @classmethod
    def from_text(cls, text: str) -> Tags:
        """Returns a new :class:`Tags` object from DXF text."""
        return cls(internal_tag_compiler(text))

    @classmethod
    def from_tuples(cls, tags: Iterable[tuple[int, Any] | DXFTag]) -> Tags:
        """Constructor from ``(code, value)`` tuples.

        The constructor converts tuples with :func:`~ezdxf.lldxf.types.dxftag`
        and keeps existing :class:`~ezdxf.lldxf.types.DXFTag` objects unchanged.

        Args:
            tags: iterable of ``(code, value)`` tuples or
                :class:`~ezdxf.lldxf.types.DXFTag` objects

        """
        return cls(tuples_to_tags(tags))

    def __copy__(self) -> Tags:
        return self.__class__(tag.clone() for tag in self)

    clone = __copy__

    def get_handle(self) -> str:
        """Returns the DXF handle as a plain hex string, for example ``'FF00'``.

        Raises:
            DXFValueError: no handle found

        """
        try:
            code, handle = self[1]  # fast path for most common cases
        except IndexError:
            pass
        else:
            if code == 5 or code == 105:
                return handle

        for code, handle in self:
            if code == 5 or code == 105:
                return handle
        raise DXFValueError("No handle found.")

    def replace_handle(self, new_handle: str) -> None:
        """Replace the existing handle by `new_handle`.

        Args:
            new_handle: new handle as plain hex string, for example ``'FF00'``

        """
        for index, tag in enumerate(self):
            if tag.code in (5, 105):
                self[index] = DXFTag(tag.code, new_handle)
                return

    def dxftype(self) -> str:
        """Returns the DXF type as a string, for example ``'LINE'``.

        Raises:
            DXFStructureError: the tag list is empty or the first tag is not a
                valid DXF type tag

        """
        try:
            tag = self[0]
        except IndexError:
            raise DXFStructureError("tag list is empty") from None
        if tag.code != 0 or not isinstance(tag.value, str) or not tag.value:
            raise DXFStructureError(f"Invalid base class tag: {tag!r}")
        return tag.value

    def has_tag(self, code: int) -> bool:
        """Returns ``True`` if a tag with group `code` exists.

        Args:
            code: group code as int

        """
        return any(tag.code == code for tag in self)

    def get_first_value(self, code: int, default: Any = _MISSING) -> Any:
        """Returns the value of the first tag with group `code`.

        Returns `default` if no tag exists and `default` is given. Raises
        :class:`DXFValueError` if no tag exists and `default` is not given.

        Args:
            code: group code as int
            default: value returned if no tag exists

        Raises:
            DXFValueError: no tag with group `code` exists

        """
        for tag in self:
            if tag.code == code:
                return tag.value
        if default is _MISSING:
            raise DXFValueError(code)
        return default

    def get_first_tag(self, code: int, default: Any = _MISSING) -> Any:
        """Returns the first tag with group `code`.

        Returns `default` if no tag exists and `default` is given. Raises
        :class:`DXFValueError` if no tag exists and `default` is not given.

        Args:
            code: group code as int
            default: value returned if no tag exists

        Raises:
            DXFValueError: no tag with group `code` exists

        """
        for tag in self:
            if tag.code == code:
                return tag
        if default is _MISSING:
            raise DXFValueError(code)
        return default

    def _select(self, predicate: Callable[[DXFTag], bool]) -> Tags:
        return self.__class__(tag for tag in self if predicate(tag))

    def find_all(self, code: int) -> Tags:
        """Returns all tags with group `code` as :class:`Tags`.

        Args:
            code: group code as int

        """
        return self._select(lambda tag: tag.code == code)

    def tag_index(self, code: int, start: int = 0, end: Optional[int] = None) -> int:
        """Returns the index of the first tag with group `code`.

        The search range is from `start` to `end`. The `end` index is exclusive.

        Args:
            code: group code as int
            start: start index as int
            end: end index as int, ``None`` for ``len(self)``

        Raises:
            DXFValueError: no tag with group `code` exists in the range
            TypeError: `start` or `end` is not an int
            ValueError: `start` or `end` is negative

        """
        start, end = _normalize_range(start, end, len(self))
        index = start
        while index < end:
            if self[index].code == code:
                return index
            index += 1
        raise DXFValueError(code)

    def update(self, tag: DXFTag) -> None:
        """Replace the first tag with the same group code as `tag`.

        Args:
            tag: replacement tag

        Raises:
            DXFValueError: no tag with the group code of `tag` exists

        """
        index = self.tag_index(tag.code)
        self[index] = tag

    def remove_tags(self, codes: Iterable[int]) -> None:
        """Remove all tags with group codes in `codes` in place.

        Args:
            codes: iterable of group codes as int

        """
        excluded_codes = frozenset(codes)
        self[:] = [tag for tag in self if tag.code not in excluded_codes]

    def pop_tags(self, codes: Iterable[int]) -> Iterator[DXFTag]:
        """Remove all tags with group codes in `codes` and return an iterator.

        The method removes the tags before it returns the iterator.

        Args:
            codes: iterable of group codes as int

        Returns:
            iterator of removed tags

        """
        excluded_codes = frozenset(codes)
        popped: list[DXFTag] = []
        remaining: list[DXFTag] = []
        for tag in self:
            if tag.code in excluded_codes:
                popped.append(tag)
            else:
                remaining.append(tag)
        self[:] = remaining
        return iter(popped)

    def collect_consecutive_tags(
        self, codes: Iterable[int], start: int = 0, end: Optional[int] = None
    ) -> Tags:
        """Collect consecutive tags with group codes in `codes`.

        The collection starts at `start` and stops at the first tag with a code
        that is not in `codes`, or at `end`.

        Args:
            codes: iterable of group codes as int
            start: start index as int
            end: end index as int, ``None`` for ``len(self)``

        Returns:
            collected tags as :class:`Tags`

        Raises:
            TypeError: `start` or `end` is not an int
            ValueError: `start` or `end` is negative

        """
        wanted_codes = frozenset(codes)
        start, end = _normalize_range(start, end, len(self))
        bag = self.__class__()
        index = start

        while index < end:
            tag = self[index]
            if tag.code in wanted_codes:
                bag.append(tag)
                index += 1
            else:
                break
        return bag

    @classmethod
    def strip(cls, tags: Tags, codes: Iterable[int]) -> Tags:
        """Returns a new :class:`Tags` object without tags in `codes`.

        Args:
            tags: iterable of :class:`~ezdxf.lldxf.types.DXFTag`
            codes: iterable of group codes as int

        """
        excluded_codes = frozenset(codes)
        return cls((tag for tag in tags if tag.code not in excluded_codes))

    def get_soft_pointers(self) -> Tags:
        """Returns all soft-pointer tags.

        Soft pointers use group codes 330 to 339 and 1005 for XDATA.
        """
        return self._select(types.is_soft_pointer)

    def get_hard_pointers(self) -> Tags:
        """Returns all hard-pointer tags.

        Hard pointers use group codes 340 to 349, 390 to 399 and 480 to 481.
        Hard pointers protect an object from being purged.
        """
        return self._select(types.is_hard_pointer)

    def get_soft_owner_handles(self) -> Tags:
        """Returns all soft-owner tags in group code range 350 to 359."""
        return self._select(types.is_soft_owner)

    def get_hard_owner_handles(self) -> Tags:
        """Returns all hard-owner tags in group code range 360 to 369."""
        return self._select(types.is_hard_owner)

    def has_translatable_pointers(self) -> bool:
        """Returns ``True`` if the tag list contains a translatable pointer."""
        return any(types.is_translatable_pointer(tag) for tag in self)

    def get_translatable_pointers(self) -> Tags:
        """Returns all translatable pointer tags.

        These pointers must be translated during INSERT and XREF operations.
        """
        return self._select(types.is_translatable_pointer)


def group_tags(
    tags: Iterable[DXFTag], splitcode: int = STRUCTURE_MARKER
) -> Iterable[Tags]:
    """Group tags by split tags.

    A group starts with a tag with group code `splitcode` and ends before the
    next split tag. Tags before the first split tag are ignored.

    Args:
        tags: iterable of :class:`~ezdxf.lldxf.types.DXFTag`
        splitcode: group code of the split tag

    Yields:
        groups of tags as :class:`Tags`

    """
    current: Optional[Tags] = None
    for tag in tags:
        if tag.code == splitcode:
            if current is not None:
                yield current
            current = Tags([tag])
        elif current is not None:
            current.append(tag)
    if current is not None:
        yield current


def text_to_multi_tags(
    text: str, code: int = 303, size: int = 255, line_ending: str = "^J"
) -> Tags:
    """Split text into tags with group `code` and maximum length `size`.

    The function replaces line breaks by `line_ending`.

    Args:
        text: text to split
        code: group code as int
        size: maximum characters per tag, must be at least 1
        line_ending: replacement string for line breaks

    Returns:
        text tags as :class:`Tags`

    Raises:
        TypeError: `text` is not a string, `code` or `size` is not an int, or
            the tag value is not valid for `code`
        ValueError: `code` is out of range, `size` is less than 1, or the tag
            value is not valid for `code`

    """
    if not isinstance(text, str):
        raise TypeError(f"text must be a string, got {type(text).__name__}")
    if isinstance(size, bool) or not isinstance(size, int):
        raise TypeError("size must be an int")
    if size < 1:
        raise ValueError("size must be at least 1")
    text = text.replace("\n", line_ending)

    def chop():
        start = 0
        end = size
        while start < len(text):
            yield text[start:end]
            start = end
            end += size

    if not text:
        dxftag(code, "")  # validate the group code even without text chunks
        return Tags()
    return Tags(dxftag(code, part) for part in chop())


def multi_tags_to_text(tags: Tags, line_ending: str = "^J") -> str:
    """Join text tags into a single string.

    The function replaces `line_ending` by line breaks.

    Args:
        tags: iterable of text tags
        line_ending: string that represents line breaks

    Returns:
        joined text

    Raises:
        TypeError: a tag value is not a string

    """
    parts: list[str] = []
    for tag in tags:
        value = tag.value
        if not isinstance(value, str):
            raise TypeError(f"tag value must be a string, got {type(value).__name__}")
        parts.append(value)
    return "".join(parts).replace(line_ending, "\n")


_OPEN_LIST = (1002, "{")
_CLOSE_LIST = (1002, "}")


def xdata_list(name: str, xdata_tags: Iterable[DXFTag | tuple[int, Any]]) -> Tags:
    """Returns a new XDATA list with optional `name` and `xdata_tags`.

    Args:
        name: list name; the name tag is omitted if empty
        xdata_tags: list content as :class:`~ezdxf.lldxf.types.DXFTag`
            objects or ``(code, value)`` tuples

    Returns:
        XDATA list tags as :class:`Tags`

    """
    tags = Tags()
    if name:
        tags.append(dxftag(1000, name))
    tags.append(dxftag(*_OPEN_LIST))
    tags.extend(tuples_to_tags(xdata_tags))
    tags.append(dxftag(*_CLOSE_LIST))
    return tags


def remove_named_list_from_xdata(name: str, tags: Tags) -> Tags:
    """Remove the named list `name` from XDATA `tags` in place.

    The function returns the mutated `tags` object.

    Args:
        name: list name
        tags: XDATA tags

    Returns:
        the mutated `tags` object

    Raises:
        NotFoundException: list `name` does not exist
        DXFStructureError: the list is not closed

    """
    start, end = get_start_and_end_of_named_list_in_xdata(name, tags)
    del tags[start:end]
    return tags


def get_named_list_from_xdata(name: str, tags: Tags) -> Tags:
    """Returns the named list `name` from XDATA `tags` as new :class:`Tags`.

    Args:
        name: list name
        tags: XDATA tags

    Returns:
        list tags including the name and list braces

    Raises:
        NotFoundException: list `name` does not exist
        DXFStructureError: the list is not closed

    """
    start, end = get_start_and_end_of_named_list_in_xdata(name, tags)
    return Tags(tags[start:end])


class NotFoundException(Exception):
    """Raised if an XDATA list or tag group does not exist."""


def get_start_and_end_of_named_list_in_xdata(name: str, tags: Tags) -> tuple[int, int]:
    """Find the start and end index of the named XDATA list `name`.

    The end index is exclusive.

    Args:
        name: list name
        tags: XDATA tags

    Returns:
        tuple of start index and end index

    Raises:
        NotFoundException: list `name` does not exist
        DXFStructureError: the list is not closed

    """
    start: Optional[int] = None
    end: Optional[int] = None
    level = 0
    for index in range(len(tags)):
        tag = tags[index]

        if start is None and tag == (1000, name):
            if index + 1 < len(tags) and tags[index + 1] == _OPEN_LIST:
                start = index
                continue
        if start is not None:
            if tag == _OPEN_LIST:
                level += 1
            elif tag == _CLOSE_LIST:
                level -= 1
            if level == 0:
                end = index
                break

    if start is None:
        raise NotFoundException(name) from None
    if end is None:
        raise DXFStructureError('Invalid XDATA structure: missing (1002, "}").')
    return start, end + 1


def find_begin_and_end_of_encoded_xdata_tags(name: str, tags: Tags) -> tuple[int, int]:
    """Find the tag range of encoded XDATA between `name_BEGIN` and `name_END`.

    Encoded XDATA is surrounded by group code 1000 tags ``name_BEGIN`` and
    ``name_END``, for example the MTEXT column specification. The end index is
    exclusive.

    Args:
        name: base name of the encoded tag group
        tags: XDATA tags

    Returns:
        tuple of start index and end index

    Raises:
        NotFoundException: encoded tag group does not exist
        DXFStructureError: a begin or end tag is missing, a begin tag is
            duplicated, or an end tag occurs before the begin tag

    """
    begin_name = name + "_BEGIN"
    end_name = name + "_END"
    start: Optional[int] = None
    for index, (code, value) in enumerate(tags):
        if code != 1000:
            continue
        if value == begin_name:
            if start is not None:
                raise DXFStructureError(
                    f"Invalid XDATA structure: duplicate begin tag (1000, {begin_name})."
                )
            start = index
        elif value == end_name:
            if start is None:
                raise DXFStructureError(
                    f"Invalid XDATA structure: end tag (1000, {end_name}) "
                    f"before begin tag (1000, {begin_name})."
                )
            return start, index + 1
    if start is None:
        raise NotFoundException(name) from None
    raise DXFStructureError(
        f"Invalid XDATA structure: missing end tag (1000, {end_name})."
    )


def binary_data_to_dxf_tags(
    data: bytes | bytearray | memoryview,
    length_group_code: int = 160,
    value_group_code: int = 310,
    value_size: int = 127,
) -> Tags:
    """Convert binary data to a length tag and data chunk tags.

    Args:
        data: binary data as bytes-like object
        length_group_code: group code for the length tag
        value_group_code: group code for the data chunk tags
        value_size: maximum bytes per data tag, range 1 to 127

    Returns:
        tags as :class:`Tags`

    Raises:
        TypeError: `data` is not a bytes-like object or `value_size` is not
            an int
        ValueError: `value_size` is outside the range 1 to 127

    """
    if not isinstance(data, (bytes, bytearray, memoryview)):
        raise TypeError(
            f"binary data requires bytes-like data, got {type(data).__name__}"
        )
    if isinstance(value_size, bool) or not isinstance(value_size, int):
        raise TypeError("value_size must be an int")
    if not 1 <= value_size <= 127:
        raise ValueError("value_size must be in range 1 to 127")
    if not isinstance(data, bytes):
        data = bytes(data)
    tags = Tags()
    length = len(data)
    tags.append(dxftag(length_group_code, length))
    index = 0
    while index < length:
        chunk = data[index : index + value_size]
        tags.append(dxftag(value_group_code, chunk))
        index += value_size
    return tags
