import zipfile

import pytest

from ezdxf.tools.zipmanager import ctxZipReader


@pytest.fixture
def archive(tmp_path):
    path = tmp_path / "drawing.zip"
    with zipfile.ZipFile(path, "w") as zf:
        zf.writestr("plan.dxf", "0\nSECTION\n2\nENTITIES\n0\nENDSEC\n0\nEOF\n")
    return path


def test_closes_member_on_exit(archive):
    with ctxZipReader(str(archive)) as reader:
        member = reader.dxf_file
    assert member.closed
    archive.unlink()


def test_closes_member_on_error(archive):
    with pytest.raises(RuntimeError):
        with ctxZipReader(str(archive)) as reader:
            member = reader.dxf_file
            raise RuntimeError
    assert member.closed
    archive.unlink()
