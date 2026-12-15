# Copyright (c) 2026, Manfred Moitzi
# License: MIT License
"""Integration tests for the iterdxf addon.

Tests the high level features: entity iteration, type filtering, single pass
iteration, the binary tagger, export round trips and invalid file handling.
"""
import io
from pathlib import Path

import ezdxf
import pytest

from ezdxf.addons import iterdxf
from ezdxf.lldxf.const import DXFStructureError

DATA = Path(__file__).parent / "data"

POINTS = [(0, 0, 0), (100, 0, 0), (100, 50, 0), (50, 100, 0)]


@pytest.fixture
def source_dxf(tmp_path):
    """Small AC1027 file with LINE, TEXT, CIRCLE and POLYLINE entities."""
    filename = tmp_path / "source.dxf"
    doc = ezdxf.new("AC1027")
    msp = doc.modelspace()
    msp.add_line((0, 0), (10, 0))
    msp.add_line((0, 0), (0, 10))
    msp.add_text("hello", dxfattribs={"insert": (5, 5)})
    msp.add_circle((0, 0), 5)
    msp.add_polyline3d(POINTS)
    doc.saveas(filename)
    return filename


def dxftypes(entities):
    return [entity.dxftype() for entity in entities]


def test_opendxf_modelspace(source_dxf):
    doc = iterdxf.opendxf(source_dxf)
    entities = list(doc.modelspace())
    assert dxftypes(entities) == ["LINE", "LINE", "TEXT", "CIRCLE", "POLYLINE"]
    assert len(list(entities[4].points())) == len(POINTS)
    doc.close()


def test_module_level_modelspace_parity(source_dxf):
    # regression: single_pass_modelspace dropped the last entity of ENTITIES
    seekable = dxftypes(iterdxf.modelspace(source_dxf))
    quick = dxftypes(iterdxf.modelspace(source_dxf, errors="surrogateescape"))
    single = dxftypes(iterdxf.single_pass_modelspace(io.open(source_dxf, "rb")))
    assert seekable == quick == single == ["LINE", "LINE", "TEXT", "CIRCLE", "POLYLINE"]


def test_type_filtering(source_dxf):
    doc = iterdxf.opendxf(source_dxf)
    assert dxftypes(doc.modelspace(types=["LINE"])) == ["LINE", "LINE"]
    assert dxftypes(doc.modelspace(types=["CIRCLE"])) == ["CIRCLE"]
    # POLYLINE pulls in VERTEX and SEQEND, the linker hides them
    assert dxftypes(doc.modelspace(types=["POLYLINE"])) == ["POLYLINE"]
    doc.close()


def test_binary_tagger_reads_to_eof(source_dxf):
    with open(source_dxf, "rb") as fp:
        tags = list(iterdxf.binary_tagger(fp))
    assert len(tags) > 0
    # the stream ends cleanly, no DXFStructureError at EOF


def test_binary_tagger_invalid_group_code(tmp_path):
    filename = tmp_path / "junk.dxf"
    filename.write_bytes(b"  0\r\nSECTION\r\nnot_a_number\r\n  2\r\nHEADER\r\n")
    with open(filename, "rb") as fp:
        with pytest.raises(DXFStructureError):
            list(iterdxf.binary_tagger(fp))


def test_export_round_trip(source_dxf, tmp_path):
    target = tmp_path / "export.dxf"
    doc = iterdxf.opendxf(source_dxf)
    exporter = doc.export(target)
    for entity in doc.modelspace():
        exporter.write(entity)
    exporter.close()
    doc.close()

    newdoc = ezdxf.readfile(target)
    assert dxftypes(newdoc.modelspace()) == [
        "LINE",
        "LINE",
        "TEXT",
        "CIRCLE",
        "POLYLINE",
    ]
    assert len(list(newdoc.modelspace()[4].points())) == len(POINTS)
    assert newdoc.modelspace()[2].dxf.text == "hello"


def test_export_insert_attribs(tmp_path):
    source = tmp_path / "insert.dxf"
    doc = ezdxf.new("AC1027")
    msp = doc.modelspace()
    insert = msp.add_blockref("BLK", (0, 0))
    insert.add_attrib("TAG1", "value1")
    doc.saveas(source)

    target = tmp_path / "export.dxf"
    loader = iterdxf.opendxf(source)
    exporter = loader.export(target)
    for entity in loader.modelspace():
        exporter.write(entity)
    exporter.close()
    loader.close()

    newdoc = ezdxf.readfile(target)
    inserts = [e for e in newdoc.modelspace() if e.dxftype() == "INSERT"]
    assert len(inserts) == 1
    assert inserts[0].get_attrib_text("TAG1") == "value1"


def test_surrogate_round_trip(tmp_path):
    source = tmp_path / "surrogate.dxf"
    doc = ezdxf.new("AC1027")
    doc.modelspace().add_text("ZZSURROGATEZZ")
    doc.saveas(source)

    # inject an invalid UTF-8 byte into the TEXT value
    data = source.read_bytes().replace(b"ZZSURROGATEZZ", b"Bad\xfeText")
    source.write_bytes(data)

    loader = iterdxf.opendxf(source)  # default: errors="surrogateescape"
    entities = list(loader.modelspace())
    assert entities[0].dxf.text == "Bad\udcfeText"

    target = tmp_path / "export.dxf"
    exporter = loader.export(target)
    for entity in entities:
        exporter.write(entity)
    exporter.close()
    loader.close()

    # the surrogate must survive the write side
    newdoc = iterdxf.opendxf(target)
    assert list(newdoc.modelspace())[0].dxf.text == "Bad\udcfeText"
    newdoc.close()


def test_missing_entities_section(tmp_path):
    filename = tmp_path / "no_entities.dxf"
    filename.write_bytes(
        b"  0\r\nSECTION\r\n  2\r\nHEADER\r\n"
        b"  9\r\n$ACADVER\r\n  1\r\nAC1009\r\n"
        b"  0\r\nENDSEC\r\n  0\r\nEOF\r\n"
    )
    with pytest.raises(DXFStructureError):
        iterdxf.opendxf(filename)


def test_missing_objects_section(tmp_path):
    filename = tmp_path / "no_objects.dxf"
    filename.write_bytes(
        b"  0\r\nSECTION\r\n  2\r\nHEADER\r\n"
        b"  9\r\n$ACADVER\r\n  1\r\nAC1027\r\n"
        b"  0\r\nENDSEC\r\n"
        b"  0\r\nSECTION\r\n  2\r\nENTITIES\r\n"
        b"  0\r\nENDSEC\r\n  0\r\nEOF\r\n"
    )
    with pytest.raises(DXFStructureError):
        iterdxf.opendxf(filename)


def test_r12_export_round_trip(tmp_path):
    source = DATA / "ASCII_R12.dxf"
    target = tmp_path / "export_r12.dxf"
    doc = iterdxf.opendxf(source)
    exporter = doc.export(target)
    count = 0
    for entity in doc.modelspace():
        exporter.write(entity)
        count += 1
    exporter.close()
    doc.close()

    newdoc = ezdxf.readfile(target)
    assert len(newdoc.modelspace()) == count
