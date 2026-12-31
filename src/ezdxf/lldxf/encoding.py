# Copyright (c) 2016-2026, Manfred Moitzi
# License: MIT License
r"""DXF text encoding helpers.

This module encodes and decodes DXF string values. DXF uses these Unicode
escape formats:

- CIF (``\U+XXXX``) uses four hexadecimal digits that represent one UTF-16
  code unit.
- A non-BMP character uses two CIF escapes that form a UTF-16 surrogate pair.
  For example, ``\U+D83D\U+DE00`` represents U+1F600.
- MIF (``\M+nXXXX``) uses a code page index ``n`` and two code page bytes as
  four hexadecimal digits.

Encoders emit lowercase hexadecimal digits. Decoders accept lowercase and
uppercase digits.

Malformed tokens, lone surrogate escapes, and MIF tokens that cannot be
decoded remain unchanged as literal text. Decoders combine only adjacent high
and low surrogate escapes into one non-BMP character. CAD applications accept
CIF and MIF escapes that span MTEXT text chunk borders. The encoders and
decoders validate that input values are Python strings.
"""
from __future__ import annotations

import binascii
import codecs
import re
from typing import Callable

_CIF_PAIR_PATTERN = (
    r"\\U\+[Dd][89AaBb][0-9A-Fa-f]{2}" r"\\U\+[Dd][CcDdEeFf][0-9A-Fa-f]{2}"
)
_CIF_SINGLE_PATTERN = r"\\U\+[0-9A-Fa-f]{4}"
_MIF_TOKEN_PATTERN = r"\\M\+[1-5][0-9A-Fa-f]{4}"
CIF_PATTERN = re.compile(f"(?:{_CIF_PAIR_PATTERN}|{_CIF_SINGLE_PATTERN})")
MIF_PATTERN = re.compile(_MIF_TOKEN_PATTERN)
DXF_ESCAPE_PATTERN = re.compile(
    f"(?:{_CIF_PAIR_PATTERN}|{_CIF_SINGLE_PATTERN}|{_MIF_TOKEN_PATTERN})"
)
_CIF_ESCAPE_LENGTH = 7  # len(r"\U+XXXX")

MIF_CODE_PAGE = {
    # See https://docs.intellicad.org/files/oda/2021_11/oda_drawings_docs/frames.html?frmname=topic&frmfile=FontHandling.html
    "1": "cp932",  # Japanese (Shift-JIS)
    "2": "cp950",  # Traditional Chinese (Big 5)
    "3": "cp949",  # Wansung (KS C-5601-1987)
    "4": "cp1361",  # Johab (KS C-5601-1992)
    "5": "cp936",  # Simplified Chinese (GB 2312-80)
}
_MIF_DECODERS: dict[str, Callable[[bytes], tuple[str, int]]] = {
    index: codecs.getdecoder(code_page) for index, code_page in MIF_CODE_PAGE.items()
}


def _validate_string(s: str) -> None:
    if not isinstance(s, str):
        raise TypeError(f"expected str, got {type(s).__name__}")


def _escape_code_point(value: int) -> str:
    if value <= 0xFFFF:
        return f"\\U+{value:04x}"
    value -= 0x10000
    high = 0xD800 + (value >> 10)
    low = 0xDC00 + (value & 0x3FF)
    return f"\\U+{high:04x}\\U+{low:04x}"


def _replace_encode_error(exc: UnicodeEncodeError) -> tuple[bytes, int]:
    result = bytearray()
    for char in exc.object[exc.start : exc.end]:
        value = ord(char)
        if 0xDC80 <= value <= 0xDCFF:
            result.append(value - 0xDC00)
        else:
            result.extend(_escape_code_point(value).encode("ascii"))
    return bytes(result), exc.end


def _replace_translate_error(exc: UnicodeTranslateError) -> tuple[str, int]:
    parts: list[str] = []
    for char in exc.object[exc.start : exc.end]:
        value = ord(char)
        if 0xDC80 <= value <= 0xDCFF:
            # Translate replacements must be str. Keep the surrogateescape
            # code point so a later encode pass can emit the raw byte.
            parts.append(char)
        else:
            parts.append(_escape_code_point(value))
    return "".join(parts), exc.end


def dxf_backslash_replace(exc: Exception) -> tuple[str | bytes, int]:
    """Replace unencodable characters with DXF CIF escapes."""
    if isinstance(exc, UnicodeEncodeError):
        return _replace_encode_error(exc)
    if isinstance(exc, UnicodeTranslateError):
        return _replace_translate_error(exc)
    raise TypeError(f"Can't handle {exc.__class__.__name__}")


codecs.register_error("dxfreplace", dxf_backslash_replace)


def encode(s: str, encoding: str = "utf8") -> bytes:
    """Encode `s` with the ``dxfreplace`` error handler.

    Characters that the encoding cannot represent become CIF escapes. Non-BMP
    characters become UTF-16 surrogate pairs of CIF escapes. Surrogates in the
    range U+DC80 to U+DCFF become raw bytes.

    Args:
        s: Python string to encode
        encoding: target text encoding

    Returns:
        Encoded bytes

    Raises:
        TypeError: if `s` is not a string
        LookupError: if `encoding` is unknown
    """
    _validate_string(s)
    return s.encode(encoding, errors="dxfreplace")


def _decode_cif_token(token: str) -> str:
    if len(token) == 2 * _CIF_ESCAPE_LENGTH:
        high = int(token[3:_CIF_ESCAPE_LENGTH], 16)
        low = int(token[_CIF_ESCAPE_LENGTH + 3 :], 16)
        return chr(0x10000 + ((high - 0xD800) << 10) + (low - 0xDC00))
    code_point = int(token[3:], 16)
    if 0xD800 <= code_point <= 0xDFFF:
        return token
    return chr(code_point)


def _decode_mif_token(token: str) -> str:
    decoder = _MIF_DECODERS[token[3]]
    try:
        text, consumed = decoder(binascii.unhexlify(token[4:]))
    except UnicodeDecodeError:
        return token
    if consumed != 2 or len(text) != 1:
        return token
    return text


def _decode_cif_match(match: re.Match[str]) -> str:
    return _decode_cif_token(match.group(0))


def _decode_mif_match(match: re.Match[str]) -> str:
    return _decode_mif_token(match.group(0))


def _decode_escape_match(match: re.Match[str]) -> str:
    token = match.group(0)
    if token.startswith(r"\M+"):
        return _decode_mif_token(token)
    return _decode_cif_token(token)


def has_dxf_unicode(s: str) -> bool:
    """Return ``True`` if `s` contains a CIF escape (``\\U+XXXX``).

    Args:
        s: Python string to check

    Returns:
        ``True`` if `s` contains a CIF escape

    Raises:
        TypeError: if `s` is not a string
    """
    _validate_string(s)
    return CIF_PATTERN.search(s) is not None


def decode_dxf_unicode(s: str) -> str:
    """Decode CIF escapes in `s`.

    Each escape uses four hexadecimal digits and represents one UTF-16 code
    unit. Adjacent high and low surrogate escapes are combined into one
    non-BMP character. Lone surrogate escapes and malformed tokens remain
    unchanged as literal text.

    Args:
        s: Python string to decode

    Returns:
        Decoded Python string

    Raises:
        TypeError: if `s` is not a string
    """
    _validate_string(s)
    return CIF_PATTERN.sub(_decode_cif_match, s)


def has_mif_encoding(s: str) -> bool:
    """Return ``True`` if `s` contains a MIF escape (``\\M+nXXXX``).

    Args:
        s: Python string to check

    Returns:
        ``True`` if `s` contains a MIF escape

    Raises:
        TypeError: if `s` is not a string
    """
    _validate_string(s)
    return MIF_PATTERN.search(s) is not None


def decode_mif_to_unicode(s: str) -> str:
    """Decode MIF escapes in `s`.

    MIF escapes use the format ``\\M+nXXXX``. An escape with an invalid code
    page index, invalid bytes, or an undecodable byte sequence remains
    unchanged as literal text.

    Args:
        s: Python string to decode

    Returns:
        Decoded Python string

    Raises:
        TypeError: if `s` is not a string
    """
    _validate_string(s)
    return MIF_PATTERN.sub(_decode_mif_match, s)


def decode_dxf_escapes(s: str) -> str:
    """Decode CIF and MIF escapes in `s` in a single pass.

    Decoders do not scan decoded text again for escape sequences. Lone
    surrogate CIF escapes, malformed tokens, and undecodable MIF escapes
    remain unchanged as literal text.

    Args:
        s: Python string to decode

    Returns:
        Decoded Python string

    Raises:
        TypeError: if `s` is not a string
    """
    _validate_string(s)
    if "\\" not in s:
        return s
    return DXF_ESCAPE_PATTERN.sub(_decode_escape_match, s)
