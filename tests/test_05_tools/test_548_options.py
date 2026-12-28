# Copyright (c) 2026, Manfred Moitzi
# License: MIT License
from ezdxf._options import Options


def test_read_custom_config_file_with_non_ascii_paths(tmp_path):
    support_dirs = ["/fönts", "/フォント"]
    filename = str(tmp_path / "custom.ini")
    options = Options()
    options.support_dirs = support_dirs
    options.write_file(filename)

    options = Options()
    options.read_file(filename)
    assert options.support_dirs == support_dirs
