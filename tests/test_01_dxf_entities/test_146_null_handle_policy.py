# Copyright (c) 2026, Manfred Moitzi
# License: MIT License
import ezdxf

from ezdxf.audit import Auditor
from ezdxf.entities import DXFEntity
from ezdxf.entities.factory import ENTITY_CLASSES
from ezdxf.entities.line import Line
from ezdxf.entitydb import EntityDB
from ezdxf.lldxf.attributes import XType
from ezdxf.lldxf.const import NULL_HANDLE
from ezdxf.lldxf.extendedtags import ExtendedTags
from ezdxf.lldxf.tagwriter import TagCollector
from ezdxf.lldxf.types import HANDLE_CODES, POINTER_CODES, is_null_handle
from ezdxf.xref import NO_BLOCK, _Registry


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


def test_xref_registry_add_handle_ignores_null_handle():
    sdoc = ezdxf.new()
    tdoc = ezdxf.new()
    registry = _Registry(sdoc, tdoc)
    registry.add_handle(NULL_HANDLE)
    registry.add_handle(None)
    assert registry.source_blocks[NO_BLOCK] == {}
    assert not registry.debug_messages
