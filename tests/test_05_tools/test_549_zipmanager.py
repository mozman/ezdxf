# Copyright (c) 2027, 404rez
# License: MIT License
import zipfile

import pytest

from ezdxf.tools.zipmanager import ZipReader, ctxZipReader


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
    member = None
    with pytest.raises(RuntimeError, match="read failed"):
        with ctxZipReader(str(archive)) as reader:
            member = reader.dxf_file
            raise RuntimeError("read failed")
    assert member is not None
    assert member.closed
    archive.unlink()


def test_rejected_member_closes_archive(tmp_path):
    path = tmp_path / "bad.zip"
    with zipfile.ZipFile(path, "w") as zf:
        zf.writestr("bad.dxf", "not a drawing")
    reader = ZipReader(str(path))
    with pytest.raises(IOError, match="not a DXF file"):
        reader.open()
    assert reader.dxf_file.closed
    assert reader.zip_archive.fp is None
    path.unlink()


def test_reopening_closes_previous_member(archive):
    with ctxZipReader(str(archive)) as reader:
        previous = reader.dxf_file
        reader.open()
        assert previous.closed
        assert reader.readline().strip() == "0"


def test_archive_closes_if_member_close_fails(archive, monkeypatch):
    reader = ZipReader(str(archive))
    reader.open()
    member = reader.dxf_file
    close = member.close

    def fail():
        close()
        raise IOError("close failed")

    monkeypatch.setattr(member, "close", fail)
    with pytest.raises(IOError, match="close failed"):
        reader.close()
    assert reader.zip_archive.fp is None
