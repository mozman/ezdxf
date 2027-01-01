# Copyright (C) 2016-2020, Manfred Moitzi
# License: MIT License
import pytest
from ezdxf.lldxf.encoding import (
    decode_dxf_unicode,
    dxf_backslash_replace,
    encode,
)
from pathlib import Path


def test_ascii_encoding():
    assert b"123\\U+6539" == encode("123改", "ascii")


@pytest.mark.parametrize(
    ["s", "e"],
    [
        ("300\n\udcb7\udc9e\udcff\n", b"300\n\xb7\x9e\xff\n"),
        ("123改", b"123\\U+6539"),
    ],
)
def test_surrogate_escape_support_in_dxf_replace_encoder(s, e):
    assert e == encode(s, "ascii")


@pytest.mark.parametrize("encoding", ["cp932", "gbk", "cp1251"])
def test_latin1_chars_missing_in_the_code_page(encoding):
    # The character "²" does not exist in these code pages.
    data = encode("m²", encoding)
    assert data == b"m\\U+00b2"
    assert decode_dxf_unicode(data.decode(encoding)) == "m²"


@pytest.mark.parametrize("encoding", ["ascii", "cp1252"])
def test_non_bmp_round_trip(encoding):
    data = encode("A😀B", encoding)
    assert data == b"A\\U+d83d\\U+de00B"
    assert decode_dxf_unicode(data.decode(encoding)) == "A😀B"


def test_utf8_keeps_non_bmp_characters_unescaped():
    assert encode("A😀B", "utf8") == "A😀B".encode("utf8")


@pytest.mark.parametrize("char", ["\ud7ff", "\ue000", "\U00010000", "\U0010ffff"])
def test_unicode_boundary_round_trip(char):
    data = encode(char, "ascii")
    assert decode_dxf_unicode(data.decode("ascii")) == char


@pytest.mark.parametrize("data", [b"\x80", b"\xff"])
def test_surrogateescape_boundary_round_trip(data):
    assert encode(data.decode("ascii", errors="surrogateescape"), "ascii") == data


@pytest.mark.parametrize(
    "s, expected",
    [
        ("\udcb7é", b"\xb7\\U+00e9"),
        ("é\udcb7", b"\\U+00e9\xb7"),
        (
            "\udcb7é中文\udcff",
            b"\xb7\\U+00e9\\U+4e2d\\U+6587\xff",
        ),
    ],
)
def test_mixed_surrogateescape_and_non_ascii_spans(s, expected):
    assert encode(s, "ascii") == expected


@pytest.mark.parametrize("func", [encode, decode_dxf_unicode])
def test_reject_non_string_input(func):
    with pytest.raises(TypeError):
        func(b"abc")


def test_error_handler_rejects_unknown_error():
    with pytest.raises(TypeError):
        dxf_backslash_replace(ValueError())


@pytest.mark.parametrize("n", [0, 1, 2])
def test_XRECORD_handling_of_dxf_replace_encoder(n):
    XRECORD = Path(__file__).parent / f"XRECORD_{n}.bin"
    with open(XRECORD, "rb") as f:
        data = f.read()
    s = data.decode("utf8", errors="surrogateescape")
    result = encode(s, encoding="utf8")
    assert data == result
