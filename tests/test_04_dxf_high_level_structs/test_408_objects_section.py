# Copyright (c) 2011-2023, Manfred Moitzi
# License: MIT License
import io

import ezdxf
from ezdxf.audit import AuditError
from ezdxf.tools.test import load_entities
from ezdxf.sections.objects import ObjectsSection
from ezdxf.entities import Point
from ezdxf.lldxf.types import is_null_handle


def test_load_section():
    doc = ezdxf.new("R2000")
    ent = load_entities(TESTOBJECTS, "OBJECTS")

    section = ObjectsSection(doc, ent)
    assert len(section) == 6
    assert section[0].dxftype() == "DICTIONARY"


def test_load_document_with_empty_plot_style_dictionary():
    doc = ezdxf.new("R2007")
    plot_styles = doc.rootdict.add_new_dict("ACAD_PLOTSTYLENAME")
    for layer in doc.layers:
        layer.dxf.discard("plotstyle_handle")
    stream = io.StringIO()
    doc.write(stream)
    stream.seek(0)

    loaded_doc = ezdxf.read(stream)
    assert loaded_doc.plotstyles.dxf.handle == plot_styles.dxf.handle
    normal = loaded_doc.plotstyles["Normal"]
    assert normal.dxftype() == "ACDBPLACEHOLDER"
    assert normal.dxf.owner == plot_styles.dxf.handle
    layer_0 = loaded_doc.layers.get("0")
    assert is_null_handle(layer_0.dxf.plotstyle_handle)
    auditor = loaded_doc.audit()
    assert auditor.has_errors is False
    assert layer_0.dxf.plotstyle_handle == normal.dxf.handle
    assert any(
        fix.code == AuditError.INVALID_PLOTSTYLE_DICTIONARY for fix in auditor.fixes
    )
    assert loaded_doc.plotstyles.dxftype() == "ACDBDICTIONARYWDFLT"
    assert loaded_doc.plotstyles.dxf.owner == loaded_doc.rootdict.dxf.handle
    assert loaded_doc.plotstyles.dxf.default == normal.dxf.handle
    assert normal.dxf.owner == loaded_doc.plotstyles.dxf.handle


def test_audit_repairs_plotstyle_dictionary_and_layer_handles():
    doc = ezdxf.new("R2007")
    rootdict = doc.rootdict
    old = rootdict["ACAD_PLOTSTYLENAME"]
    normal = old["Normal"]
    rootdict.discard("ACAD_PLOTSTYLENAME")
    doc.objects.delete_entity(old)

    plain_dict = doc.objects.add_dictionary(owner=rootdict.dxf.handle, hard_owned=False)
    rootdict["ACAD_PLOTSTYLENAME"] = plain_dict
    normal.dxf.owner = plain_dict.dxf.handle
    plain_dict["Normal"] = normal
    for layer in doc.layers:
        layer.dxf.plotstyle_handle = plain_dict.dxf.handle

    auditor = doc.audit()
    assert auditor.has_errors is False
    assert any(
        fix.code == AuditError.INVALID_PLOTSTYLE_DICTIONARY for fix in auditor.fixes
    )
    assert sum(
        fix.code == AuditError.INVALID_PLOTSTYLE_HANDLE for fix in auditor.fixes
    ) == len(doc.layers)
    assert doc.plotstyles.dxftype() == "ACDBDICTIONARYWDFLT"
    assert doc.plotstyles.dxf.owner == rootdict.dxf.handle
    assert doc.plotstyles["Normal"] is normal
    assert normal.dxf.owner == doc.plotstyles.dxf.handle
    assert doc.plotstyles.dxf.default == normal.dxf.handle
    for layer in doc.layers:
        assert layer.dxf.plotstyle_handle == normal.dxf.handle

    second_auditor = doc.audit()
    assert len(second_auditor.errors) == 0
    assert len(second_auditor.fixes) == 0


def test_audit_repairs_missing_normal_in_existing_plotstyle_dictionary():
    doc = ezdxf.new("R2007")
    plotstyles = doc.plotstyles
    old_default_handle = plotstyles.dxf.default
    old_normal = plotstyles["Normal"]
    plotstyles.discard("Normal")
    doc.objects.delete_entity(old_normal)

    auditor = doc.audit()
    assert auditor.has_errors is False
    normal = plotstyles["Normal"]
    assert normal.dxftype() == "ACDBPLACEHOLDER"
    assert normal.dxf.owner == plotstyles.dxf.handle
    assert plotstyles.get("Normal") is normal
    assert plotstyles.dxf.default == normal.dxf.handle
    assert plotstyles.dxf.default != old_default_handle
    assert any(fix.code == AuditError.CREATED_MISSING_OBJECT for fix in auditor.fixes)
    assert len([e for e in doc.objects if e.dxftype() == "ACDBPLACEHOLDER"]) == 1
    for layer in doc.layers:
        assert layer.dxf.plotstyle_handle == normal.dxf.handle

    second_auditor = doc.audit()
    assert len(second_auditor.errors) == 0
    assert len(second_auditor.fixes) == 0


def test_audit_repairs_invalid_normal_in_existing_plotstyle_dictionary():
    doc = ezdxf.new("R2007")
    plotstyles = doc.plotstyles
    old_default_handle = plotstyles.dxf.default
    old_normal = plotstyles["Normal"]
    invalid_normal = doc.objects.add_xrecord(owner=plotstyles.dxf.handle)
    plotstyles["Normal"] = invalid_normal
    doc.objects.delete_entity(old_normal)

    auditor = doc.audit()
    assert auditor.has_errors is False
    normal = plotstyles["Normal"]
    assert normal is not invalid_normal
    assert normal.dxftype() == "ACDBPLACEHOLDER"
    assert normal.dxf.owner == plotstyles.dxf.handle
    assert plotstyles.get("Normal") is normal
    assert plotstyles.dxf.default == normal.dxf.handle
    assert plotstyles.dxf.default != old_default_handle
    assert invalid_normal.is_alive is False
    assert any(fix.code == AuditError.CREATED_MISSING_OBJECT for fix in auditor.fixes)
    assert len([e for e in doc.objects if e.dxftype() == "ACDBPLACEHOLDER"]) == 1
    for layer in doc.layers:
        assert layer.dxf.plotstyle_handle == normal.dxf.handle

    second_auditor = doc.audit()
    assert len(second_auditor.errors) == 0
    assert len(second_auditor.fixes) == 0


class TestAuditObjectSection:
    def test_auditor_removes_invalid_entities(self):
        doc = ezdxf.new()
        count = len(doc.objects)
        # hack hack hack!
        doc.objects._entity_space.add(Point())
        auditor = doc.audit()
        assert len(auditor.fixes) == 1
        assert len(doc.objects) == count, "should call purge() automatically"

    def test_audit_restores_deleted_owner_tag(self):
        doc = ezdxf.new()
        d = doc.rootdict.add_new_dict("TestMe")
        d.dxf.discard("owner")
        doc.audit()
        assert d.dxf.owner == doc.rootdict.dxf.handle, "expected rootdict as owner"

    def test_validate_known_dictionaries(self):
        doc = ezdxf.new()
        materials = doc.rootdict.get_required_dict("ACAD_MATERIAL")
        v1 = materials.add_dict_var("X", "VAR1")
        v2 = materials.add_dict_var("Y", "VAR2")
        assert len(doc.materials) == 5

        auditor = doc.audit()
        assert len(auditor.fixes) == 2
        assert len(doc.materials) == 3
        assert v1.is_alive is False
        assert v2.is_alive is False

    def test_remove_orphaned_dictionary_and_owned_entries(self):
        doc = ezdxf.new()
        orphaned_dict = doc.objects.add_dictionary("ABBA")
        d1 = orphaned_dict.add_dict_var("D1", "VAR1")

        doc.audit()
        assert orphaned_dict.is_alive is False
        assert d1.is_alive is False

    def test_remove_orphaned_dictionary_but_preserve_shared_entries(self):
        doc = ezdxf.new()
        valid_dict = doc.rootdict.add_new_dict("MyDict")
        d1 = valid_dict.add_dict_var("D1", "VAR1")
        orphaned_dict = doc.objects.add_dictionary("ABBA")
        orphaned_dict["D1"] = d1

        doc.audit()
        assert orphaned_dict.is_alive is False
        assert d1.is_alive is True


TESTOBJECTS = """  0
SECTION
  2
OBJECTS
  0
DICTIONARY
  5
C
330
0
100
AcDbDictionary
281
     1
  3
ACAD_COLOR
350
73
  3
ACAD_GROUP
350
D
  3
ACAD_LAYOUT
350
1A
  3
ACAD_MATERIAL
350
72
  3
ACAD_MLEADERSTYLE
350
D7
  3
ACAD_MLINESTYLE
350
17
  3
ACAD_PLOTSETTINGS
350
19
  3
ACAD_PLOTSTYLENAME
350
E
  3
ACAD_SCALELIST
350
B6
  3
ACAD_TABLESTYLE
350
86
  3
ACAD_VISUALSTYLE
350
99
  3
ACDB_RECOMPOSE_DATA
350
499
  3
AcDbVariableDictionary
350
66
  0
DICTIONARY
  5
2A2
330
2
100
AcDbDictionary
280
     1
281
     1
  3
ACAD_LAYERSTATES
360
2A3
  0
DICTIONARY
  5
E6
330
10
100
AcDbDictionary
280
     1
281
     1
  0
DICTIONARY
  5
15D
330
1F
100
AcDbDictionary
280
     1
281
     1
  0
DICTIONARY
  5
28C
330
28B
100
AcDbDictionary
280
     1
281
     1
  3
ASDK_XREC_ANNOTATION_SCALE_INFO
360
28D
  0
DICTIONARY
  5
291
330
290
100
AcDbDictionary
280
     1
281
     1
  3
ASDK_XREC_ANNOTATION_SCALE_INFO
360
292
  0
ENDSEC
"""
