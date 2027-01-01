# Copyright (c) 2027, Manfred Moitzi
# License: MIT License
import pytest

from ezdxf.tools.strip import strip

STRIPPED = b"0\nSECTION\n2\nENTITIES\n0\nENDSEC\n0\nEOF\n"
DXF = b"999\ncomment\n" + STRIPPED


@pytest.fixture
def dxf_file(tmp_path):
    path = tmp_path / "plan.dxf"
    path.write_bytes(DXF)
    return path


def test_strip_without_backup(dxf_file):
    strip(str(dxf_file))

    assert dxf_file.read_bytes() == STRIPPED
    assert list(dxf_file.parent.iterdir()) == [dxf_file]


def test_strip_without_backup_keeps_existing_bak_file(dxf_file):
    bak_file = dxf_file.with_suffix(".bak")
    bak_file.write_bytes(b"other content")

    strip(str(dxf_file))

    assert dxf_file.read_bytes() == STRIPPED
    assert bak_file.read_bytes() == b"other content"


def test_strip_does_not_delete_a_source_file_with_bak_extension(tmp_path):
    bak_file = tmp_path / "old.bak"
    bak_file.write_bytes(DXF)

    strip(str(bak_file))

    assert bak_file.read_bytes() == STRIPPED


def test_strip_with_backup_overwrites_existing_bak_file(dxf_file):
    bak_file = dxf_file.with_suffix(".bak")
    bak_file.write_bytes(b"old backup")

    strip(str(dxf_file), backup=True)

    assert dxf_file.read_bytes() == STRIPPED
    assert bak_file.read_bytes() == DXF


def test_strip_with_backup_cancels_if_source_file_is_the_backup_file(tmp_path, capsys):
    bak_file = tmp_path / "old.bak"
    bak_file.write_bytes(DXF)

    strip(str(bak_file), backup=True)

    assert bak_file.read_bytes() == DXF
    assert "CANCELED" in capsys.readouterr().out
    assert list(tmp_path.iterdir()) == [bak_file]
