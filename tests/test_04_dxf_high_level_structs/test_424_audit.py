# Copyright (c) 2019-2024 Manfred Moitzi
# License: MIT License
from io import BytesIO, StringIO
import re

import pytest
import ezdxf
from ezdxf import recover
from ezdxf.audit import Auditor, AuditError, BlockCycleDetector
from ezdxf.entities import factory, DXFTagStorage, Attrib


def drawing_without_tables(version, table_names):
    stream = StringIO()
    ezdxf.new(version).write(stream)
    dxf = stream.getvalue()
    for name in table_names:
        dxf, count = re.subn(
            rf"^ *0\nTABLE\n *2\n{name}\n.*?^ *0\nENDTAB\n",
            "",
            dxf,
            flags=re.MULTILINE | re.DOTALL,
        )
        assert count == 1
    return dxf


@pytest.mark.parametrize("use_recover", (False, True))
@pytest.mark.parametrize(
    "version, missing", (("R2004", ("VIEW", "UCS", "DIMSTYLE")), ("R12", ("VIEW",)))
)
def test_audit_reports_missing_symbol_tables(version, missing, use_recover):
    dxf = drawing_without_tables(version, missing)
    if use_recover:
        doc, auditor = recover.read(BytesIO(dxf.encode("ascii")))
    else:
        doc = ezdxf.read(StringIO(dxf))
        auditor = doc.audit()

    assert not auditor.has_errors
    expected = () if version == "R12" else missing
    assert sorted((fix.code, fix.message) for fix in auditor.fixes) == sorted(
        (AuditError.TABLE_NOT_FOUND, f'Created missing "{name}" table.')
        for name in expected
    )
    assert len(doc.views) == 0
    assert not doc.audit().has_issues


def test_recover_reports_missing_header_for_view_record():
    source = ezdxf.new("R2004")
    source.views.new("SavedView")
    stream = StringIO()
    source.write(stream)
    dxf, count = re.subn(
        r"^ *0\nTABLE\n *2\nVIEW\n.*?(?=^ *0\nVIEW\n)",
        "",
        stream.getvalue(),
        flags=re.MULTILINE | re.DOTALL,
    )
    assert count == 1
    doc, auditor = recover.read(BytesIO(dxf.encode("ascii")))

    assert not auditor.has_errors
    assert "SavedView" in doc.views
    assert [
        fix.message for fix in auditor.fixes if fix.code == AuditError.TABLE_NOT_FOUND
    ] == ['Created missing "VIEW" table.']


@pytest.mark.parametrize("table_name", ("VIEW", "view"))
def test_recover_preserves_existing_empty_view_table(table_name):
    source = ezdxf.new("R2004")
    stream = StringIO()
    source.write(stream)
    view_header = "TABLE\n  2\nVIEW\n"
    assert stream.getvalue().count(view_header) == 1
    dxf = stream.getvalue().replace(view_header, f"TABLE\n  2\n{table_name}\n")
    doc, auditor = recover.read(BytesIO(dxf.encode("ascii")))

    assert not auditor.has_issues
    assert doc.views.head.dxf.handle == source.views.head.dxf.handle


@pytest.fixture(scope="module")
def doc():
    return ezdxf.new("R2000")


@pytest.fixture
def auditor(doc):
    return Auditor(doc)


@pytest.fixture
def entity(doc):
    return doc.modelspace().add_line((0, 0), (100, 0))


def test_color_index(entity, auditor):
    entity.dxf.__dict__["color"] = -1  # by pass 'set' validator
    auditor.check_entity_color_index(entity)
    assert len(auditor.fixes) == 1
    assert auditor.fixes[0].code == AuditError.INVALID_COLOR_INDEX

    auditor.reset()
    entity.dxf.__dict__["color"] = 258  # by pass 'set' validator
    auditor.check_entity_color_index(entity)
    assert len(auditor.fixes) == 1
    assert auditor.fixes[0].code == AuditError.INVALID_COLOR_INDEX


def test_lineweight_too_small(entity, auditor):
    entity.dxf.__dict__["lineweight"] = -5  # by pass 'set' validator
    auditor.check_entity_lineweight(entity)
    assert len(auditor.fixes) == 1
    assert auditor.fixes[0].code == AuditError.INVALID_LINEWEIGHT
    assert entity.dxf.lineweight == -1


def test_lineweight_too_big(entity, auditor):
    entity.dxf.__dict__["lineweight"] = 212  # by pass 'set' validator
    auditor.check_entity_lineweight(entity)
    assert len(auditor.fixes) == 1
    assert auditor.fixes[0].code == AuditError.INVALID_LINEWEIGHT
    assert entity.dxf.lineweight == 211


def test_invalid_lineweight(entity, auditor):
    entity.dxf.__dict__["lineweight"] = 10  # by pass 'set' validator
    auditor.check_entity_lineweight(entity)
    assert len(auditor.fixes) == 1
    assert auditor.fixes[0].code == AuditError.INVALID_LINEWEIGHT
    assert entity.dxf.lineweight == 13


def test_for_valid_layer_name(entity, auditor):
    entity.dxf.__dict__["layer"] = "Invalid/"  # by pass 'set' validator
    auditor.check_for_valid_layer_name(entity)
    assert len(auditor) == 1
    assert auditor.errors[0].code == AuditError.INVALID_LAYER_NAME


def test_if_layer_linetype_exist():
    doc = ezdxf.new()
    doc.layers.add("Layer0", linetype="DoesNotExist")
    auditor = doc.audit()
    assert len(auditor.fixes) == 1
    fix = auditor.fixes[0]
    assert fix.code == AuditError.UNDEFINED_LINETYPE


def test_for_existing_owner(entity, auditor):
    entity.dxf.owner = "FFFFFF"
    auditor.check_owner_exist(entity)
    auditor.empty_trashcan()
    assert len(auditor.fixes) == 1
    assert auditor.fixes[0].code == AuditError.INVALID_OWNER_HANDLE
    assert entity.is_alive is False, "delete entity without valid owner"


@pytest.mark.parametrize("TYPE", ("TEXT", "MTEXT", "ATTRIB", "ATTDEF"))
def test_for_existing_text_style(TYPE, auditor, doc):
    text = factory.new(TYPE, dxfattribs={"style": "UNDEFINED"}, doc=doc)
    auditor.check_text_style(text)
    assert len(auditor.fixes) == 1
    assert auditor.fixes[0].code == AuditError.UNDEFINED_TEXT_STYLE
    assert text.dxf.style == "Standard"


def test_block_cycle_detector_setup():
    doc = ezdxf.new()
    a = doc.blocks.new("a")
    b = doc.blocks.new("b")
    c = doc.blocks.new("c")
    a.add_blockref("b", (0, 0))
    a.add_blockref("c", (0, 0))
    b.add_blockref("c", (0, 0))
    c.add_blockref("a", (0, 0))  # cycle

    detector = BlockCycleDetector(doc)
    assert detector.has_cycle("a") is True
    assert detector.has_cycle("b") is True
    assert detector.has_cycle("c") is True

    auditor = Auditor(doc)
    auditor.check_block_reference_cycles()
    assert len(auditor.errors) == 3, "one entry for each involved block: 'a', 'b', 'c'"
    assert auditor.errors[0].code == AuditError.INVALID_BLOCK_REFERENCE_CYCLE
    assert auditor.errors[1].code == AuditError.INVALID_BLOCK_REFERENCE_CYCLE
    assert auditor.errors[2].code == AuditError.INVALID_BLOCK_REFERENCE_CYCLE


def test_block_cycle_detector(doc):
    detector = BlockCycleDetector(doc)
    data = {
        "a": set("bcd"),  # no cycle
        "b": set(),
        "c": set("x"),
        "d": set("xy"),
        "e": set("e"),  # short cycle
        "f": set("g"),
        "g": set("h"),
        "h": set("i"),
        "i": set("f"),  # long cycle
        "j": set("k"),
        "k": set("j"),  # short cycle
        "x": set(),
        "y": set(),
    }
    detector.blocks = data
    assert detector.has_cycle("a") is False
    assert detector.has_cycle("b") is False
    assert detector.has_cycle("c") is False
    assert detector.has_cycle("d") is False
    assert detector.has_cycle("e") is True
    assert detector.has_cycle("f") is True
    assert detector.has_cycle("g") is True
    assert detector.has_cycle("h") is True
    assert detector.has_cycle("i") is True
    assert detector.has_cycle("j") is True
    assert detector.has_cycle("k") is True
    assert detector.has_cycle("x") is False
    assert detector.has_cycle("y") is False


def test_broken_block_cycle_detector(doc):
    detector = BlockCycleDetector(doc)
    data = {
        "a": set("bcd"),  # 'd' does not exist
        "b": set(),
        "c": set(),
    }
    detector.blocks = data
    assert detector.has_cycle("a") is False
    assert detector.has_cycle("b") is False


def test_fix_invalid_leader(doc, auditor):
    msp = doc.modelspace()
    # no creator interface for LEADER (yet)
    leader = factory.new("LEADER", doc=doc)
    doc.entitydb.add(leader)
    msp.add_entity(leader)
    assert leader.is_alive is True

    leader.audit(auditor)
    assert leader.is_alive is False
    assert auditor.fixes[-1].code == AuditError.INVALID_VERTEX_COUNT


def test_fix_invalid_insert(doc, auditor):
    msp = doc.modelspace()
    insert = msp.add_blockref("TEST_INVALID_INSERT", (0, 0))
    insert.audit(auditor)
    auditor.empty_trashcan()  # explicit call required
    assert insert.is_alive is False
    assert auditor.fixes[-1].code == AuditError.UNDEFINED_BLOCK


def test_fix_insert_scale(doc, auditor):
    msp = doc.modelspace()
    test_block = "TEST_INSERT"
    if test_block not in doc.blocks:
        doc.blocks.new(test_block)
    insert = msp.add_blockref(
        test_block, (0, 0), dxfattribs={"xscale": 0, "yscale": 0, "zscale": 0}
    )
    insert.audit(auditor)
    assert insert.dxf.xscale == 1.0
    assert insert.dxf.xscale == 1.0
    assert insert.dxf.xscale == 1.0


def test_remove_invalid_entities_from_blocks():
    # The model space is just a BLOCK!
    doc = ezdxf.new()
    msp = doc.modelspace()
    # hack hack hack!
    msp.entity_space.add(DXFTagStorage())
    auditor = doc.audit()
    assert len(list(msp)) == 0
    assert len(auditor.fixes) == 1


def test_remove_standalone_attrib_entities_from_blocks():
    # The model space is just a BLOCK!
    doc = ezdxf.new()
    msp = doc.modelspace()
    # Missing tag is a different issue!
    msp.add_entity(Attrib.new(dxfattribs={"tag": "test"}))
    auditor = doc.audit()
    assert len(list(msp)) == 0
    assert len(auditor.fixes) == 1


def test_fix_invalid_transparency():
    doc = ezdxf.new()
    msp = doc.modelspace()
    line = msp.add_line((0, 0), (1, 0))
    # transparency value requires 0x02000000 bit set
    line.dxf.unprotected_set("transparency", 0x10000000)
    auditor = Auditor(doc)
    line.audit(auditor)
    assert line.dxf.hasattr("transparency") is False
    assert len(auditor.fixes) == 1


def test_fix_entities_with_invalid_owner_handle():
    doc = ezdxf.new()
    msp = doc.modelspace()
    line = msp.add_line((0, 0), (1, 0))

    block = doc.blocks.new("TEST")
    block.add_entity(line)

    result = doc.audit()
    fix = result.fixes[0]
    assert fix.code == AuditError.REMOVED_ENTITY_WITH_INVALID_OWNER_HANDLE

    assert len(block) == 1
    assert len(msp) == 0
    assert line.dxf.owner == block.dxf.handle


def test_destroyed_modelspace():
    """User destroyed modelspace layout?"""
    doc = ezdxf.new()
    msp = doc.modelspace()
    # You can shoot yourself in the foot if you want:
    msp.block_record.destroy()

    result = doc.audit()
    assert result.has_errors is True, "non-recoverable error expected"
    assert (
        any(error.code == AuditError.MODELSPACE_NOT_FOUND for error in result.errors)
        is True
    )


def test_destroyed_active_paperspace():
    """User destroyed paperspace layouts?"""
    doc = ezdxf.new()
    # You can shoot yourself in the foot if you want:
    for block in doc.blocks:
        if block.is_any_paperspace:
            block.block_record.destroy()

    result = doc.audit()
    assert result.has_errors is True, "non-recoverable error expected"
    assert (
        any(
            error.code == AuditError.ACTIVE_PAPERSPACE_LAYOUT_NOT_FOUND
            for error in result.errors
        )
        is True
    )


if __name__ == "__main__":
    pytest.main([__file__])
