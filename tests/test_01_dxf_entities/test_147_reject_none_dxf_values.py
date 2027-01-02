# Copyright (c) 2026, Manfred Moitzi
# License: MIT License
import ezdxf
import pytest

from ezdxf.entities import MText, factory
from ezdxf.entities.image import Image
from ezdxf.entities.line import Line
from ezdxf.lldxf.const import DXFValueError, NULL_HANDLE
from ezdxf.lldxf.extendedtags import ExtendedTags
from ezdxf.lldxf.tagwriter import TagCollector
from ezdxf.lldxf.types import is_null_handle


def test_mtext_width_rejects_none():
    mtext = MText.new()
    with pytest.raises(TypeError):
        mtext.dxf.width = None


def test_dxf_attribute_assignment_paths_reject_none():
    mtext = MText.new()
    with pytest.raises(TypeError):
        mtext.dxf.set("width", None)
    with pytest.raises(TypeError):
        mtext.set_dxf_attrib("width", None)
    with pytest.raises(TypeError):
        mtext.update_dxf_attribs({"width": None})
    with pytest.raises(TypeError):
        mtext.dxf.update({"width": None})
    with pytest.raises(TypeError):
        MText.new(dxfattribs={"width": None})


def test_callback_attribute_rejects_none():
    mtext = MText.new()
    with pytest.raises(TypeError):
        mtext.dxf.text = None


def test_optional_pointer_export_rules():
    line = Line.new(handle="ABBA", dxfattribs={"start": (0, 0, 0), "end": (1, 0, 0)})
    line.dxf.material_handle = NULL_HANDLE
    assert is_null_handle(line.dxf.material_handle)
    collector = TagCollector(optional=False)
    line.export_dxf(collector)
    assert (347, NULL_HANDLE) not in collector.tags
    collector = TagCollector(optional=True)
    line.export_dxf(collector)
    assert (347, NULL_HANDLE) in collector.tags
    line.dxf.discard("material_handle")
    assert is_null_handle(line.dxf.material_handle)
    collector = TagCollector(optional=True)
    line.export_dxf(collector)
    assert (347, NULL_HANDLE) not in collector.tags

    image = Image.new(handle="ABBA")
    collector = TagCollector(optional=False)
    image.export_dxf(collector)
    assert (340, NULL_HANDLE) in collector.tags
    assert (360, NULL_HANDLE) in collector.tags


def test_validation_error_message_uses_null_handle():
    line = Line.load(
        ExtendedTags.from_text(
            "  0\nLINE\n  8\n0\n 10\n0\n 20\n0\n 30\n0\n" " 11\n1\n 21\n1\n 31\n0\n"
        )
    )
    assert line.dxf.hasattr("handle") is False
    assert is_null_handle(line.dxf.handle)
    with pytest.raises(DXFValueError, match="#0"):
        line.dxf.layer = "Invalid*"


def test_unbound_entity_lifecycle_uses_null_handle():
    doc = ezdxf.new("R2007")
    line = Line.new(dxfattribs={"start": (0, 0, 0), "end": (1, 0, 0)})
    assert is_null_handle(line.dxf.handle)
    assert is_null_handle(line.dxf.owner)
    assert line.is_virtual is True
    clone = line.copy()
    assert is_null_handle(clone.dxf.handle)
    assert is_null_handle(clone.dxf.owner)
    assert clone.is_virtual is True

    line.dxf.handle = "ABBA"
    line.dxf.owner = "FEFE"
    line.remove_dependencies()
    assert is_null_handle(line.dxf.handle)
    assert is_null_handle(line.dxf.owner)

    entity = factory.new("POINT")
    factory.bind(entity, doc)
    assert not is_null_handle(entity.dxf.handle)
    doc.entitydb.discard(entity)
    assert is_null_handle(entity.dxf.handle)

    entity = factory.create_db_entry("POINT", {}, doc)
    factory.unbind(entity)
    assert is_null_handle(entity.dxf.handle)
    assert is_null_handle(entity.dxf.owner)
