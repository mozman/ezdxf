# Copyright (c) 2027, Manfred Moitzi
# License: MIT License
import pytest

from ezdxf.tools.strip import safe_rename, strip

STRIPPED = b"0\nSECTION\n2\nENTITIES\n0\nENDSEC\n0\nEOF\n"
DXF = b"999\ncomment\n" + STRIPPED


@pytest.mark.parametrize("name", ["old.bak", "plan.txt"])
def test_strip_rejects_files_without_dxf_extension(name, tmp_path, capsys):
    file = tmp_path / name
    file.write_bytes(DXF)

    strip(str(file))

    assert 'has no ".dxf" extension' in capsys.readouterr().out
    assert file.read_bytes() == DXF


def test_strip_ignores_case_of_extension(tmp_path):
    dxf_file = tmp_path / "PLAN.DXF"
    dxf_file.write_bytes(DXF)

    strip(str(dxf_file))

    assert dxf_file.read_bytes() == STRIPPED


def test_strip_with_backup_replaces_existing_bak_file(tmp_path):
    dxf_file = tmp_path / "plan.dxf"
    dxf_file.write_bytes(DXF)
    bak_file = tmp_path / "plan.bak"
    bak_file.write_bytes(b"old backup")

    strip(str(dxf_file), backup=True)

    assert dxf_file.read_bytes() == STRIPPED
    assert bak_file.read_bytes() == DXF


@pytest.mark.parametrize("backup", [True, False])
@pytest.mark.parametrize("name", ["old.bak", "OLD.BAK"])
def test_safe_rename_does_not_replace_bak_file(name, backup, tmp_path):
    source = tmp_path / "old.tmp"
    source.write_bytes(STRIPPED)
    target = tmp_path / name
    target.write_bytes(DXF)

    assert safe_rename(source, target, backup=backup) is False
    assert source.read_bytes() == STRIPPED
    assert target.read_bytes() == DXF
