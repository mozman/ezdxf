# Copyright (c) 2026, Manfred Moitzi
# License: MIT License
from ezdxf._options import Options


def test_read_custom_config_file_with_non_ascii_paths(tmp_path):
    support_dirs = ["/fönts", "/フォント"]
    path = tmp_path / "custom.ini"
    options = Options()
    options.support_dirs = support_dirs
    options.write_file(str(path))
    assert "/fönts".encode("utf8") in path.read_bytes()

    options = Options()
    options.read_file(str(path))
    assert options.support_dirs == support_dirs
    assert options.loaded_config_files[-1] == path


def test_config_file_with_another_encoding_is_not_loaded(tmp_path, capsys):
    path = tmp_path / "legacy.ini"
    path.write_bytes("[core]\nsupport_dirs = /fönts\n".encode("cp1252"))
    options = Options()
    support_dirs = options.support_dirs
    options.read_file(str(path))
    assert "UTF-8" in capsys.readouterr().out
    assert options.support_dirs == support_dirs
    assert path not in options.loaded_config_files


def test_missing_config_file_is_not_listed_as_loaded(tmp_path):
    path = tmp_path / "missing.ini"
    options = Options()
    options.read_file(str(path))
    assert path not in options.loaded_config_files
