# Copyright (c) 2026, Manfred Moitzi
# License: MIT License
from io import StringIO

import pytest
import ezdxf

from ezdxf.audit import Auditor
from ezdxf.entities import DXFEntity
from ezdxf.entities.factory import ENTITY_CLASSES
from ezdxf.entities.line import Line
from ezdxf.entities.image import Image
from ezdxf.entities.mleader import BlockData, MTextData
from ezdxf.entities.table import TableHead
from ezdxf.entitydb import EntityDB
from ezdxf.lldxf.attributes import XType
from ezdxf.lldxf.const import DXF12, DXFStructureError, NULL_HANDLE
from ezdxf.lldxf.extendedtags import ExtendedTags
from ezdxf.lldxf.tagwriter import AbstractTagWriter, TagCollector, TagWriter
from ezdxf.lldxf.types import HANDLE_CODES, POINTER_CODES, is_null_handle
from ezdxf.xref import NO_BLOCK, _Registry, _Transfer


def test_handle_and_pointer_attributes_use_null_handle_default():
    codes = HANDLE_CODES | POINTER_CODES
    for dxftype, cls in ENTITY_CLASSES.items():
        for code, name in cls.DXFATTRIBS.build_group_code_items():
            if code not in codes:
                continue
            if dxftype == "DIMSTYLE" and name == "dimblk":
                # Group code 5 stores a block name for DIMSTYLE, not a handle.
                continue
            attrib = cls.DXFATTRIBS.get(name)
            assert attrib is not None
            if attrib.xtype == XType.callback:
                continue
            assert is_null_handle(attrib.default), f"{dxftype}.{name}"


def test_root_dict_and_table_head_null_owner_survives_audit():
    doc = ezdxf.new("R2007")
    tables = (
        doc.layers,
        doc.linetypes,
        doc.styles,
        doc.appids,
        doc.dimstyles,
        doc.views,
        doc.viewports,
        doc.ucs,
        doc.block_records,
    )
    assert is_null_handle(doc.rootdict.dxf.owner)
    for table in tables:
        assert is_null_handle(table.head.dxf.owner)

    auditor = doc.audit()
    assert auditor.has_errors is False
    assert is_null_handle(doc.rootdict.dxf.owner)
    for table in tables:
        assert is_null_handle(table.head.dxf.owner)


def test_auditor_accepts_null_owner_of_root_dict_and_table_heads():
    doc = ezdxf.new("R2007")
    auditor = Auditor(doc)
    auditor.check_owner_exist(doc.rootdict)
    for table in (doc.layers, doc.appids):
        auditor.check_owner_exist(table.head)
    assert len(auditor.errors) == 0
    assert len(auditor.fixes) == 0


def test_auditor_skips_entity_loaded_without_owner_tag():
    doc = ezdxf.new("R12")
    line = Line.load(
        ExtendedTags.from_text(
            "  0\nLINE\n  5\n1\n  8\n0\n 10\n0\n 20\n0\n 30\n0\n"
            " 11\n1\n 21\n1\n 31\n0\n"
        ),
        doc,
    )
    assert line.dxf.hasattr("owner") is False
    assert is_null_handle(line.dxf.owner)
    auditor = Auditor(doc)
    auditor.check_owner_exist(line)
    assert len(auditor.errors) == 0
    assert len(auditor.fixes) == 0


def test_entitydb_add_assigns_only_entity_handle_for_null_owner():
    db = EntityDB()
    entity = DXFEntity.new()
    assert is_null_handle(entity.dxf.handle)
    assert is_null_handle(entity.dxf.owner)
    db.add(entity)
    assert not is_null_handle(entity.dxf.handle)
    assert entity.dxf.handle in db
    assert is_null_handle(entity.dxf.owner)


def test_unbound_entity_export_skips_null_handle_and_keeps_null_owner():
    entity = DXFEntity.new()
    collector = TagCollector()
    entity.export_dxf(collector)
    assert (5, NULL_HANDLE) not in collector.tags
    assert (330, NULL_HANDLE) in collector.tags


def test_unbound_entity_formal_export_rejects_null_handle():
    entity = DXFEntity.new()
    with pytest.raises(DXFStructureError):
        entity.export_dxf(TagWriter(StringIO()))
    with pytest.raises(DXFStructureError):
        entity.export_dxf(TagWriter(StringIO(), dxfversion=DXF12))
    entity.export_dxf(TagWriter(StringIO(), dxfversion=DXF12, write_handles=False))


class CustomHandleCollector(AbstractTagWriter):
    allow_missing_handle = True

    def __init__(self):
        self.tags = []

    def write_tag(self, tag):
        self.tags.append(tuple(tag))

    def write_tag2(self, code, value):
        self.tags.append((code, value))

    def write_str(self, s):
        pass


def test_export_missing_handle_policy_is_writer_capability():
    entity = DXFEntity.new()
    collector = CustomHandleCollector()
    entity.export_dxf(collector)
    assert (5, NULL_HANDLE) not in collector.tags
    assert (330, NULL_HANDLE) in collector.tags


def test_table_head_export_requires_valid_handle():
    table_head = TableHead.new(dxfattribs={"name": "TEST"})
    assert is_null_handle(table_head.dxf.handle)
    with pytest.raises(DXFStructureError):
        table_head.export_dxf(TagCollector())


def test_loaded_null_handle_tag_is_treated_as_unassigned():
    line = Line.from_text(
        "0\nLINE\n5\n0\n8\n0\n10\n0\n20\n0\n30\n0\n11\n1\n21\n1\n31\n0\n"
    )
    assert is_null_handle(line.dxf.handle)
    db = EntityDB()
    db.add(line)
    assert not is_null_handle(line.dxf.handle)
    assert line.dxf.handle in db


def test_mleader_custom_handle_fields_use_null_handle_default():
    assert is_null_handle(MTextData().style_handle)
    assert is_null_handle(BlockData().block_record_handle)


def test_root_dict_without_owner_tag_is_repaired():
    doc = ezdxf.new("R2007")
    doc.rootdict.dxf.discard("owner")
    assert doc.rootdict.dxf.hasattr("owner") is False
    auditor = Auditor(doc)
    assert auditor.check_root_dict() is True
    assert doc.rootdict.dxf.hasattr("owner") is True
    assert is_null_handle(doc.rootdict.dxf.owner)
    assert len(auditor.fixes) == 1


def test_layer_set_required_attributes_preserves_explicit_null_pointers():
    doc = ezdxf.new("R2007")
    layer = doc.layers.add("TEST")
    layer.dxf.material_handle = NULL_HANDLE
    layer.dxf.plotstyle_handle = NULL_HANDLE
    layer.set_required_attributes()
    assert is_null_handle(layer.dxf.material_handle)
    assert is_null_handle(layer.dxf.plotstyle_handle)


def test_group_audit_skips_empty_handle():
    doc = ezdxf.new("R2007")
    group = doc.groups.new("TEST")
    line = doc.modelspace().add_line((0, 0), (1, 0))
    group.set_data([line])
    group.dxf.handle = ""
    auditor = Auditor(doc)
    group.audit(auditor)
    assert "" not in line.get_reactors()
    assert len(auditor.fixes) == 0


def test_block_data_export_handles_empty_block_record_handle():
    block = BlockData()
    block.block_record_handle = ""
    collector = TagCollector()
    block.export_dxf(collector)
    assert (341, NULL_HANDLE) in collector.tags


def test_xref_registry_add_handle_ignores_null_handle():
    sdoc = ezdxf.new()
    tdoc = ezdxf.new()
    registry = _Registry(sdoc, tdoc)
    registry.add_handle(NULL_HANDLE)
    registry.add_handle(None)
    assert registry.source_blocks[NO_BLOCK] == {}
    assert not registry.debug_messages


def test_xref_map_existing_handle_handles_null_handle():
    registry = _Registry(ezdxf.new(), ezdxf.new())
    transfer = _Transfer(registry, {NO_BLOCK: {}}, {}, {}, copy_errors=set())

    line = Line.new(handle="ABBA", dxfattribs={"start": (0, 0, 0), "end": (1, 0, 0)})
    assert line.dxf.hasattr("material_handle") is False
    clone = line.copy()
    transfer.map_existing_handle(line, clone, "material_handle", optional=True)
    assert clone.dxf.hasattr("material_handle") is False

    line.dxf.material_handle = NULL_HANDLE
    clone = line.copy()
    transfer.map_existing_handle(line, clone, "material_handle", optional=True)
    assert clone.dxf.hasattr("material_handle") is False

    image = Image.new(handle="ABBA")
    assert image.dxf.hasattr("image_def_handle") is False
    clone = image.copy()
    transfer.map_existing_handle(image, clone, "image_def_handle", optional=False)
    assert clone.dxf.hasattr("image_def_handle") is True
    assert is_null_handle(clone.dxf.image_def_handle)
