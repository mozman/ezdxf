# Copyright (c) 2014-2027, Manfred Moitzi
# License: MIT License
"""
DXF Types
=========

The DXF tag interface requires:

- property :attr:`code`: group code as int
- property :attr:`value`: tag value with a type that depends on the group code
- :meth:`dxfstr`: DXF string representation
- :meth:`clone`: copy of the tag

Marker group codes are defined in :mod:`ezdxf.lldxf.const` and re-exported
from this module.
"""

from __future__ import annotations
from typing import (
    Iterable,
    Sequence,
    Any,
)
from array import array
from itertools import chain
from binascii import unhexlify, hexlify
import reprlib
import math
from ezdxf.math import Vec3
from .const import (
    GENERAL_MARKER,
    SUBCLASS_MARKER,
    XDATA_MARKER,
    EMBEDDED_OBJ_MARKER,
    APP_DATA_MARKER,
    EXT_DATA_MARKER,
    NULL_HANDLE,
)

TAG_STRING_FORMAT = "%3d\n%s\n"
POINT_CODES = frozenset(
    {
        10,
        11,
        12,
        13,
        14,
        15,
        16,
        17,
        18,
        110,
        111,
        112,
        210,
        211,
        212,
        213,
        1010,
        1011,
        1012,
        1013,
    }
)

MAX_GROUP_CODE = 1071
GROUP_MARKERS = frozenset(
    {
        GENERAL_MARKER,
        SUBCLASS_MARKER,
        EMBEDDED_OBJ_MARKER,
        APP_DATA_MARKER,
        EXT_DATA_MARKER,
    }
)
HANDLE_CODES = frozenset({5, 105})
POINTER_CODES = frozenset(chain(range(320, 370), range(390, 400), (480, 481, 1005)))

# pointer group codes 320-329 are not translated during INSERT and XREF operations
TRANSLATABLE_POINTER_CODES = frozenset(
    chain(range(330, 370), range(390, 400), (480, 481, 1005))
)
HEX_HANDLE_CODES = frozenset(chain(HANDLE_CODES, POINTER_CODES))
BINARY_DATA = frozenset({310, 311, 312, 313, 314, 315, 316, 317, 318, 319, 1004})
EMBEDDED_OBJ_STR = "Embedded Object"

BYTES = frozenset(range(290, 300))  # bool

INT16 = frozenset(
    chain(
        range(60, 80),
        range(170, 180),
        range(270, 290),
        range(370, 390),
        range(400, 410),
        range(1060, 1071),
    )
)

INT32 = frozenset(
    chain(
        range(90, 100),
        range(420, 430),
        range(440, 450),
        range(450, 460),  # Long in DXF reference, ->signed<- or unsigned?
        [1071],
    )
)

INT64 = frozenset(range(160, 170))

DOUBLE = frozenset(
    chain(
        range(10, 60),
        range(110, 150),
        range(210, 240),
        range(460, 470),
        range(1010, 1060),
    )
)

VALID_XDATA_GROUP_CODES = frozenset(
    {
        1000,
        1001,
        1002,
        1003,
        1004,
        1005,
        1010,
        1011,
        1012,
        1013,
        1040,
        1041,
        1042,
        1070,
        1071,
    }
)


def _build_type_table(types):
    table = {}
    for caster, codes in types:
        for code in codes:
            table[code] = caster
    return table


def finite_float(s: Any) -> float:
    """Returns `s` as a finite ``float`` value.

    Raises:
        TypeError: `s` cannot be converted to a float
        ValueError: `s` is not a finite number
    """
    try:
        v = float(s)
    except OverflowError:
        raise ValueError("not a finite number") from None
    if not math.isfinite(v):
        raise ValueError("not a finite number")
    return v


TYPE_TABLE = _build_type_table(
    [
        # all group code < 0 are spacial tags for internal use
        (finite_float, DOUBLE),
        (int, BYTES),
        (int, INT16),
        (int, INT32),
        (int, INT64),
    ]
)


class DXFTag:
    """Immutable DXF tag.

    Args:
        code: group code as int
        value: tag value with a type that depends on the group code

    """

    __slots__ = ("_code", "_value")

    def __init__(self, code: int, value: Any):
        self._code: int = int(code)
        # Do not use _value, always use property value - overwritten in subclasses
        self._value = value

    def __str__(self) -> str:
        """Returns the content as ``'(code, value)'``."""
        return str((self._code, self.value))

    def __repr__(self) -> str:
        """Returns the representation as ``'DXFTag(code, value)'``."""
        return f"DXFTag{str(self)}"

    @property
    def code(self) -> int:
        return self._code

    @property
    def value(self) -> Any:
        return self._value

    def __getitem__(self, index: int):
        """Returns :attr:`code` for index 0 and :attr:`value` for index 1.

        This emulates a tuple.
        """
        return (self._code, self.value)[index]

    def __iter__(self):
        """Yields the group code and the tag value."""
        yield self._code
        yield self.value

    def __eq__(self, other) -> bool:
        """Returns ``True`` if `other` has the same group code and value."""
        return (self._code, self.value) == other

    def __hash__(self):
        """Returns a hash from the group code and the tag value.

        :class:`DXFTag` objects can be used in sets and as dict keys.
        """
        return hash((self._code, self._value))

    def dxfstr(self) -> str:
        """Returns the tag as DXF string, for example ``'  0\\nLINE\\n'``."""
        return TAG_STRING_FORMAT % (self.code, self._value)

    def clone(self) -> DXFTag:
        """Returns a copy of the tag."""
        return self  # immutable tags


# Special marker tag
NONE_TAG = DXFTag(0, 0)


def uniform_appid(appid: str) -> str:
    """Returns `appid` in the stored AppData key format ``"{APPID"``.

    The closing ``"}"`` is stored in a separate tag.

    Raises:
        TypeError: `appid` is not a string
        ValueError: `appid` is empty or contains ``"}"``
    """
    if not isinstance(appid, str):
        raise TypeError("appid must be a string")
    if not appid:
        raise ValueError("appid must not be empty")
    if "}" in appid:
        raise ValueError('appid must not contain "}"')
    name = appid[1:] if appid.startswith("{") else appid
    if not name:
        raise ValueError("appid must not be empty")
    return "{" + name


def is_app_data_marker(tag: DXFTag) -> bool:
    """Returns ``True`` if `tag` is an AppData opening tag."""
    return (
        tag.code == APP_DATA_MARKER
        and isinstance(tag.value, str)
        and tag.value.startswith("{")
    )


def is_embedded_object_marker(tag: DXFTag) -> bool:
    return tag.code == EMBEDDED_OBJ_MARKER and tag.value == EMBEDDED_OBJ_STR


def is_arbitrary_pointer(tag: DXFTag) -> bool:
    """Arbitrary object handles; handle values that are taken "as is".
    They are not translated during INSERT and XREF operations.
    """
    return 319 < tag.code < 330


def is_soft_pointer(tag: DXFTag) -> bool:
    """Soft-pointer handle; arbitrary soft pointers to other objects within same DXF
    file or drawing. Translated during INSERT and XREF operations.
    """
    return 329 < tag.code < 340 or tag.code == 1005


def is_hard_pointer(tag: DXFTag) -> bool:
    """Hard-pointer handle; arbitrary hard pointers to other objects within same DXF
    file or drawing. Translated during INSERT and XREF operations. Hard pointers
    protect an object from being purged.
    """
    code = tag.code
    return 339 < code < 350 or 389 < code < 400 or 479 < code < 482


def is_soft_owner(tag: DXFTag) -> bool:
    """Soft-owner handle; arbitrary soft ownership links to other objects within same
    DXF file or drawing. Translated during INSERT and XREF operations.
    """
    return 349 < tag.code < 360


def is_hard_owner(tag: DXFTag) -> bool:
    """Hard-owner handle; arbitrary hard ownership links to other objects within same
    DXF file or drawing. Translated during INSERT and XREF operations. Hard owner handle
    protect an object from being purged.
    """
    return 359 < tag.code < 370


def is_translatable_pointer(tag: DXFTag) -> bool:
    # pointer group codes 320-329 are not translated during INSERT and XREF operations
    return tag.code in TRANSLATABLE_POINTER_CODES


class DXFVertex(DXFTag):
    """Represents a 2D or 3D vertex.

    The tag stores only the group code of the x-axis component. The y-axis
    group code is the x-axis group code plus 10 and the z-axis group code is
    the x-axis group code plus 20.

    Args:
        code: x-axis group code, must be a point group code
        value: iterable of two or three finite coordinates

    Raises:
        TypeError: `value` is not iterable or is a string or bytes-like value
        ValueError: `code` is not a point group code, `value` does not contain
            two or three coordinates, or a coordinate is not finite
    """

    __slots__ = ()

    def __init__(self, code: int, value: Iterable[Any]):
        if code not in POINT_CODES:
            raise ValueError(f"Invalid point group code: {code!r}")
        if isinstance(value, (str, bytes, bytearray, memoryview)):
            raise TypeError("DXF vertex requires an iterable of coordinates")
        values = array("d", (finite_float(v) for v in value))
        if len(values) not in (2, 3):
            raise ValueError("DXF vertex requires two or three coordinates")
        super().__init__(code, values)

    def __str__(self) -> str:
        return str(self.value)

    def __repr__(self) -> str:
        return f"DXFVertex({self.code}, {str(self)})"

    def __hash__(self):
        return hash((self.code, self.value))

    @property
    def value(self) -> tuple[float, ...]:
        return tuple(self._value)

    def dxftags(self) -> Iterable[DXFTag]:
        """Yields all vertex components as separate :class:`DXFTag` objects."""
        code = self.code
        return (
            DXFTag(code + 10 * index, value) for index, value in enumerate(self._value)
        )

    def dxfstr(self) -> str:
        """Returns the DXF string for all vertex components."""
        code = self.code
        values = self._value
        if len(values) == 3:
            return (
                TAG_STRING_FORMAT % (code, values[0])
                + TAG_STRING_FORMAT % (code + 10, values[1])
                + TAG_STRING_FORMAT % (code + 20, values[2])
            )
        return TAG_STRING_FORMAT % (code, values[0]) + TAG_STRING_FORMAT % (
            code + 10,
            values[1],
        )


def _binary_bytes_from_value(value: Any) -> bytes:
    if isinstance(value, str):
        return unhexlify(value)
    if isinstance(value, (bytes, bytearray, memoryview)):
        return bytes(value)
    raise TypeError(
        "binary data requires bytes-like data or a hex string, "
        f"got {type(value).__name__}"
    )


def _binary_tag_from_value(code: int, value: Any) -> DXFBinaryTag:
    return DXFBinaryTag(code, _binary_bytes_from_value(value))


class DXFBinaryTag(DXFTag):
    """Immutable tag for binary data.

    Args:
        code: binary data group code
        value: binary data as ``bytes``

    Raises:
        TypeError: `value` is not ``bytes``
        ValueError: `code` is not a binary data group code
    """

    __slots__ = ()

    def __init__(self, code: int, value: bytes):
        if code not in BINARY_DATA:
            raise ValueError(f"Invalid binary data group code: {code!r}")
        if not isinstance(value, bytes):
            raise TypeError("DXFBinaryTag requires bytes data")
        super().__init__(code, value)

    def __str__(self) -> str:
        return f"({self.code}, {self.tostring()})"

    def __repr__(self) -> str:
        return f"DXFBinaryTag({self.code}, {reprlib.repr(self.tostring())})"

    def tostring(self) -> str:
        """Returns the binary value as an uppercase hexadecimal string."""
        return hexlify(self.value).upper().decode()

    def dxfstr(self) -> str:
        """Returns the DXF string for the binary tag."""
        return TAG_STRING_FORMAT % (self.code, self.tostring())

    @classmethod
    def from_string(cls, code: int, value: str | bytes) -> DXFBinaryTag:
        """Returns a binary tag from a hexadecimal string or bytes value.

        Raises:
            TypeError: `value` is not a string or bytes-like value
            ValueError: `code` is not a binary data group code or `value` is not
                valid hexadecimal data
        """
        if code not in BINARY_DATA:
            raise ValueError(f"Invalid binary data group code: {code!r}")
        return cls(code, unhexlify(value))


def dxftag(code: int, value: Any) -> DXFTag:
    """Returns a DXF tag for `code` and `value`.

    The factory requires an int group code in the range 0 to ``MAX_GROUP_CODE``
    and converts the value to the tag type for the group code:

    - Point group codes return :class:`DXFVertex` with finite coordinates.
    - Binary data group codes return :class:`DXFBinaryTag`. String values are
      decoded as hexadecimal data and bytes-like values are copied to ``bytes``.
    - Other group codes return :class:`DXFTag` with a scalar value.

    ``None`` values are rejected.

    Args:
        code: group code as int
        value: tag value

    Returns:
        :class:`DXFTag` or a subclass

    Raises:
        TypeError: `code` is not an int or is a bool, `value` is ``None``, or a
            binary value has an unsupported type
        ValueError: `code` is out of range or a point coordinate or scalar value
            is invalid

    """
    if not isinstance(code, int) or isinstance(code, bool):
        raise TypeError(f"group code requires int, got {type(code).__name__}")
    if not 0 <= code <= MAX_GROUP_CODE:
        raise ValueError(f"group code out of range: {code}")
    if value is None:
        raise TypeError(f"DXF value for group code {code} can not be None")
    if code in BINARY_DATA:
        return _binary_tag_from_value(code, value)
    if code in POINT_CODES:
        return DXFVertex(code, value)
    return DXFTag(code, cast_tag_value(code, value))


def tuples_to_tags(
    iterable: Iterable[tuple[int, Any] | DXFTag],
) -> Iterable[DXFTag]:
    """Yields DXF tags from an iterable of ``(code, value)`` tuples.

    Existing :class:`DXFTag` objects are yielded unchanged. Tuple input uses
    the same validation and value conversion as :func:`dxftag`.

    Args:
        iterable: iterable of ``(code, value)`` tuples or :class:`DXFTag` objects

    """
    for item in iterable:
        if isinstance(item, DXFTag):
            yield item
        else:
            yield dxftag(*item)


_HEX_DIGITS = frozenset("0123456789ABCDEFabcdef")


def is_valid_handle(handle: Any) -> bool:
    """Returns ``True`` if `handle` is one or more ASCII hexadecimal digits."""
    return (
        isinstance(handle, str)
        and bool(handle)
        and all(char in _HEX_DIGITS for char in handle)
    )


def is_null_handle(handle: Any) -> bool:
    """Returns ``True`` if `handle` is the null DXF handle ``"0"``.

    `None` is not a null handle.

    (internal API)
    """
    return isinstance(handle, str) and handle == NULL_HANDLE


def is_binary_data(code: int) -> bool:
    return code in BINARY_DATA


def is_pointer_code(code: int) -> bool:
    return code in POINTER_CODES


def is_point_code(code: int) -> bool:
    return code in POINT_CODES


def is_point_tag(tag: Sequence) -> bool:
    return tag[0] in POINT_CODES


def _cast_point_value(value: Any) -> Vec3:
    vec3 = Vec3(value)
    if vec3.is_finite:
        return vec3
    raise ValueError("not a finite vector")


def cast_tag_value(code: int, value: Any) -> Any:
    """Casts the value of a scalar DXF tag to the type for group `code`.

    Point group codes accept scalar coordinate values for component tags.
    Other point values, such as sequences or :class:`Vec3` objects, return a
    finite :class:`Vec3`. Binary data group codes return ``bytes``. ``None``
    values are rejected with a :class:`TypeError`.

    Use :func:`dxftag` to create point and binary data tags.

    Args:
        code: group code as int
        value: tag value

    Returns:
        Cast tag value

    Raises:
        TypeError: `value` is ``None`` or a binary value has an unsupported type
        ValueError: the value is not finite or not a valid number

    (internal API)
    """
    if value is None:
        raise TypeError(f"DXF value for group code {code} can not be None")
    if code in BINARY_DATA:
        return _binary_bytes_from_value(value)
    if code in POINT_CODES and not isinstance(value, (int, float, str)):
        return _cast_point_value(value)
    return TYPE_TABLE.get(code, str)(value)


def tag_type(code: int) -> Any:
    return TYPE_TABLE.get(code, str)


def strtag(tag: DXFTag | tuple[int, Any]) -> str:
    """Returns the DXF string for `tag`.

    :class:`DXFTag` objects and subclasses encode themselves. Plain
    ``(code, value)`` tuples use the generic scalar tag format.
    """
    if isinstance(tag, DXFTag):
        return tag.dxfstr()
    return TAG_STRING_FORMAT % tuple(tag)


def get_xcode_for(code: int) -> int:
    """Returns the XDATA group code for the DXF group `code`.

    Valid XDATA group codes are returned unchanged.

    Raises:
        ValueError: `code` is an INT64 group code without XDATA equivalent
    """
    if code in VALID_XDATA_GROUP_CODES:
        return code
    if code in HEX_HANDLE_CODES:
        return 1005
    if code in BINARY_DATA:
        return 1004
    if code in POINT_CODES:
        return 1010
    if code in INT64:
        raise ValueError(f"group code {code} has no XDATA equivalent")
    if code in INT32:
        return 1071
    if code in INT16 or code in BYTES:
        return 1070
    if code in DOUBLE:
        return 1040
    return 1000


def cast_value(code: int, value: Any) -> Any:
    """Casts a DXF attribute value to the type for group `code`.

    Point group codes return a finite :class:`Vec3`. Binary data group codes
    return ``bytes``. Other group codes use :func:`cast_tag_value`. ``None``
    values are rejected with a :class:`TypeError`.

    Args:
        code: group code as int
        value: DXF attribute value

    Returns:
        Cast attribute value

    Raises:
        TypeError: `value` is ``None`` or a binary value has an unsupported type
        ValueError: a point value is not finite or a scalar value is invalid

    (internal API)
    """
    if value is None:
        raise TypeError(f"DXF value for group code {code} can not be None")
    if code in POINT_CODES:
        return _cast_point_value(value)
    return cast_tag_value(code, value)


TAG_TYPES = {
    int: "<int>",
    finite_float: "<float>",
    str: "<str>",
}


def tag_type_str(code: int) -> str:
    if code in GROUP_MARKERS:
        return "<ctrl>"
    elif code in HANDLE_CODES:
        return "<handle>"
    elif code in POINTER_CODES:
        return "<ref>"
    elif is_point_code(code):
        return "<point>"
    elif is_binary_data(code):
        return "<bin>"
    else:
        return TAG_TYPES[tag_type(code)]


def render_tag(tag: DXFTag, col: int) -> Any:
    code, value = tag
    if col == 0:
        return str(code)
    elif col == 1:
        return tag_type_str(code)
    elif col == 2:
        if isinstance(tag, DXFBinaryTag):
            return tag.tostring()
        return str(value)
    else:
        raise IndexError(col)
