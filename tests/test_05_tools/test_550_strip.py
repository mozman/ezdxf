# Copyright (c) 2027, Manfred Moitzi
# License: MIT License
from ezdxf.tools.strip import strip

STRIPPED = b"0\nSECTION\n2\nENTITIES\n0\nENDSEC\n0\nEOF\n"
DXF = b"999\ncomment\n" + STRIPPED


def test_strip_rejects_bak_file(tmp_path, capsys):
    bak_file = tmp_path / "old.bak"
    bak_file.write_bytes(DXF)

    strip(str(bak_file))

    assert "CANCELED" in capsys.readouterr().out
    assert bak_file.read_bytes() == DXF


def test_strip_with_backup_replaces_existing_bak_file(tmp_path):
    dxf_file = tmp_path / "plan.dxf"
    dxf_file.write_bytes(DXF)
    bak_file = tmp_path / "plan.bak"
    bak_file.write_bytes(b"old backup")

    strip(str(dxf_file), backup=True)

    assert dxf_file.read_bytes() == STRIPPED
    assert bak_file.read_bytes() == DXF
