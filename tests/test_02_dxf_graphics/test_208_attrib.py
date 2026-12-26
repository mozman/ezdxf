# Copyright (c) 2019-2021 Manfred Moitzi
# License: MIT License
import pytest
import math
from io import StringIO

import ezdxf
from ezdxf.entities import AttDef, Attrib, MText
from ezdxf.entities.attrib import EmbeddedMText, EmbeddedMTextNS
from ezdxf.lldxf import const
from ezdxf.lldxf.tagwriter import TagCollector, basic_tags_from_text
from ezdxf.math import Matrix44, OCS, Vec3
from ezdxf.audit import Auditor

TEST_CLASS = Attrib
TEST_TYPE = "ATTRIB"

ENTITY_R12 = """0
ATTRIB
5
0
8
0
10
0.0
20
0.0
30
0.0
40
1.0
1
DEFAULTTEXT
50
0.0
51
0.0
7
STANDARD
41
1.0
72
0
11
0.0
21
0.0
31
0.0
71
0
2
TAG
70
0
74
0
"""

ENTITY_R2000 = """0
ATTRIB
5
0
330
0
100
AcDbEntity
8
0
100
AcDbText
10
0.0
20
0.0
30
0.0
40
1.0
1
DEFAULTTEXT
50
0.0
51
0.0
7
STANDARD
41
1.0
72
0
11
0.0
21
0.0
31
0.0
71
0
100
AcDbAttribute
2
TAG
70
0
73
0
74
0
"""


@pytest.fixture(scope="module")
def doc():
    return ezdxf.new()


@pytest.fixture(params=[ENTITY_R12, ENTITY_R2000])
def entity(request):
    return TEST_CLASS.from_text(request.param)


def test_registered():
    from ezdxf.entities.factory import ENTITY_CLASSES

    assert TEST_TYPE in ENTITY_CLASSES


def test_default_init():
    entity = TEST_CLASS()
    assert entity.dxftype() == TEST_TYPE


def test_default_new():
    entity = TEST_CLASS.new(
        handle="ABBA",
        owner="0",
        dxfattribs={
            "color": "7",
            "insert": (1, 2, 3),
        },
    )
    assert entity.dxf.layer == "0"
    assert entity.dxf.color == 7
    assert entity.dxf.linetype == "BYLAYER"
    assert entity.dxf.insert == (1, 2, 3)
    assert entity.dxf.insert.x == 1, "is not Vec3 compatible"
    assert entity.dxf.insert.y == 2, "is not Vec3 compatible"
    assert entity.dxf.insert.z == 3, "is not Vec3 compatible"
    # can set DXF R2007 value
    entity.dxf.shadow_mode = 1
    assert entity.dxf.shadow_mode == 1
    assert entity.dxf.extrusion == (0.0, 0.0, 1.0)
    assert entity.dxf.hasattr("extrusion") is False, "just the default value"


def test_load_from_text(entity):
    assert entity.dxf.layer == "0"
    assert entity.dxf.color == 256, "default color is 256 (by layer)"
    assert entity.dxf.insert == (0, 0, 0)


@pytest.mark.parametrize(
    "txt,ver", [(ENTITY_R2000, const.DXF2000), (ENTITY_R12, const.DXF12)]
)
def test_write_dxf(txt, ver):
    expected = basic_tags_from_text(txt)
    attdef = TEST_CLASS.from_text(txt)
    collector = TagCollector(dxfversion=ver, optional=True)
    attdef.export_dxf(collector)
    assert collector.tags == expected

    collector2 = TagCollector(dxfversion=ver, optional=False)
    attdef.export_dxf(collector2)
    assert collector.has_all_tags(collector2)


@pytest.mark.parametrize(
    "invalid_text",
    [
        "test\ntext\r",
        "test\r\ntext",
        "testtext^",
        "test\ntext^",
        "test\ntext^\r",
    ],
)
def test_removing_invalid_chars_at_setting_content(invalid_text):
    txt = Attrib()
    txt.dxf.text = invalid_text
    assert txt.dxf.text == "testtext"


class TestEmbeddedMTextSupport:
    @pytest.fixture
    def attrib(self) -> Attrib:
        return Attrib.from_text(EMBEDDED_MTEXT)

    def test_has_embedded_mtext(self, attrib):
        assert attrib.has_embedded_mtext_entity is True

    def test_get_plain_mtext(self, attrib):
        assert attrib.plain_mtext() == "TEST VENUE\nTEST FLOOR PLAN"

    def test_get_virtual_mtext_entity(self, attrib):
        mtext = attrib.virtual_mtext_entity()
        assert mtext.plain_text() == "TEST VENUE\nTEST FLOOR PLAN"

    def test_attrib_graphic_attributes(self, attrib):
        assert attrib.dxf.color == 7
        assert attrib.dxf.layer == "AttribLayer"

    def test_mtext_graphic_attributes_inherited_from_host(self, attrib):
        mtext = attrib.virtual_mtext_entity()
        assert mtext.dxf.color == 7
        assert mtext.dxf.layer == "AttribLayer"

    def test_mtext_entity_attributes(self, attrib):
        mtext = attrib.virtual_mtext_entity()
        # These seems to be the required DXF tag for the embedded MTEXT entity:
        assert mtext.dxf.insert.isclose((592.3, 962.6, 0))
        assert mtext.dxf.char_height == 3.0
        assert mtext.dxf.width == 0
        assert mtext.dxf.defined_height == 0
        assert mtext.dxf.attachment_point == 5
        assert mtext.dxf.flow_direction == 5
        assert mtext.dxf.style == "Arial_3 NARROW"
        assert mtext.dxf.line_spacing_style == 1
        assert mtext.dxf.line_spacing_factor == 1.0

    def test_dxf_export_matches_test_data(self, attrib):
        result = TagCollector.dxftags(attrib, dxfversion=ezdxf.const.DXF2018)
        expected = basic_tags_from_text(EMBEDDED_MTEXT)
        assert result == expected

    def test_set_mtext(self):
        attrib = Attrib.new(dxfattribs={"color": 3, "text": "TEST"})
        mtext = MText.new(dxfattribs={"color": 3})
        mtext.text = "LINE1\nLINE2"
        attrib.set_mtext(mtext)
        assert attrib.has_embedded_mtext_entity is True

    def test_discard_mtext(self, attrib):
        attrib.discard_mtext()
        assert attrib.has_embedded_mtext_entity is False
        assert attrib.dxf.attribute_type == const.ATTRIB_TYPE_SINGLE_LINE

    @pytest.mark.parametrize("cls", [Attrib, AttDef])
    def test_translate_embedded_mtext(self, cls):
        attrib = cls.new()
        mtext = MText.new(dxfattribs={"extrusion": (0, 0, -1)})
        mtext.text = "A\nB"
        mtext.set_location((5, 6, 7))
        attrib.set_mtext(mtext)

        assert attrib.translate(1, 2, 3) is attrib
        assert attrib.virtual_mtext_entity().dxf.insert.isclose((6, 8, 10))
        assert attrib.ocs().to_wcs(attrib.dxf.insert).isclose((6, 8, 10))

    def test_transformation_of_embedded_mtext(self):
        attrib = Attrib.new(dxfattribs={"color": 3, "text": "TEST"})
        mtext = MText.new(dxfattribs={"color": 3})
        mtext.text = "LINE1\nLINE2"
        mtext.set_location((5, 5))
        attrib.set_mtext(mtext)

        m = Matrix44.z_rotate(math.radians(45)) @ Matrix44.translate(-7, 3, 0)
        attrib.transform(m)
        mtext = attrib.virtual_mtext_entity()
        assert attrib.dxf.insert.isclose((-7.0, 10.071067811865476, 0.0)) is True
        assert attrib.dxf.insert.isclose(mtext.dxf.insert)
        assert attrib.dxf.rotation == pytest.approx(mtext.get_rotation())


class TestEmbeddedMText:
    def test_special_namespace(self):
        ns = EmbeddedMTextNS()
        assert "char_height" in ns.dxfattribs
        assert "color" not in ns.dxfattribs

    def test_setup(self):
        txt = EmbeddedMText()
        assert "char_height" in txt.dxf.dxfattribs
        assert "color" not in txt.dxf.dxfattribs

    def test_set_mtext_attribute(self):
        txt = EmbeddedMText()
        txt.dxf.char_height = 2.5
        assert txt.dxf.char_height == 2.5

    def test_set_invalid_mtext_attribute(self):
        txt = EmbeddedMText()
        assert txt.dxf.hasattr("color") is False
        with pytest.raises(AttributeError):
            txt.dxf.color = 3


@pytest.mark.parametrize("entity_class", [Attrib, AttDef])
@pytest.mark.parametrize("previous_normal", [(0, 1, 0), (0, 0, -1), (0, 0, 1)])
@pytest.mark.parametrize("replacement_normal", [(0, 0, 1), (0, 2, 0)])
def test_set_mtext_updates_existing_attribute_coordinate_system(
    entity_class, previous_normal, replacement_normal
):
    attrib = entity_class.new(dxfattribs={"text": "OLD", "extrusion": previous_normal})
    mtext = MText.new(
        dxfattribs={
            "insert": (5, 7, 3),
            "extrusion": replacement_normal,
            "text_direction": OCS(replacement_normal).to_wcs(Vec3.from_deg_angle(30)),
            "attachment_point": 5,
        }
    )
    mtext.text = "NEW\\PLABEL"
    source_attributes = mtext.dxfattribs()

    attrib.set_mtext(mtext)

    ocs = attrib.ocs()
    assert ocs.to_wcs(attrib.dxf.insert).isclose(mtext.dxf.insert)
    assert ocs.to_wcs(attrib.dxf.align_point).isclose(mtext.dxf.insert)
    direction = ocs.to_wcs(Vec3.from_deg_angle(attrib.dxf.rotation))
    assert direction.isclose(mtext.get_text_direction().normalize())
    assert attrib.dxf.text == "NEW"
    assert mtext.dxfattribs() == source_attributes
    assert mtext.text == "NEW\\PLABEL"


@pytest.mark.parametrize("entity_type", ["ATTRIB", "ATTDEF"])
@pytest.mark.parametrize("dxfversion", ["R2000", "R2018"])
@pytest.mark.parametrize("method", ["set_mtext", "embed_mtext"])
def test_replaced_mtext_keeps_fallback_placement_after_round_trip(
    entity_type, dxfversion, method
):
    doc = ezdxf.new(dxfversion)
    block = doc.blocks.new("LABEL")
    if entity_type == "ATTRIB":
        block.add_attdef("NAME", (0, 0), text="OLD")
        insert = doc.modelspace().add_blockref("LABEL", (0, 0))
        attrib = insert.add_attrib("NAME", "OLD", dxfattribs={"color": 3})
    else:
        attrib = block.add_attdef("NAME", (0, 0), text="OLD", dxfattribs={"color": 3})
    old_mtext = doc.modelspace().add_mtext(
        "OLD", dxfattribs={"extrusion": (0, 1, 0), "text_direction": (1, 0, 0)}
    )
    attrib.set_mtext(old_mtext, graphic_properties=False)
    mtext = doc.modelspace().add_mtext(
        "NEW\\PLABEL",
        dxfattribs={
            "insert": (5, 7, 3),
            "rotation": 30,
            "attachment_point": 5,
            "color": 5,
        },
    )
    getattr(attrib, method)(mtext, graphic_properties=False)
    stream = StringIO()
    doc.write(stream)

    reloaded = ezdxf.read(StringIO(stream.getvalue()))
    if entity_type == "ATTRIB":
        result = reloaded.modelspace().query("INSERT")[0].get_attrib("NAME")
    else:
        result = reloaded.blocks["LABEL"].query("ATTDEF")[0]
    assert result is not None
    assert result.ocs().to_wcs(result.dxf.insert).isclose((5, 7, 3))
    assert result.ocs().to_wcs(result.dxf.align_point).isclose((5, 7, 3))
    assert result.dxf.rotation == pytest.approx(30)
    assert result.dxf.text == "NEW"
    assert result.dxf.color == 3
    assert result.has_embedded_mtext_entity is (dxfversion == "R2018")
    if result.has_embedded_mtext_entity:
        assert result.virtual_mtext_entity().dxf.insert.isclose((5, 7, 3))
    assert old_mtext.is_alive
    assert mtext.is_alive is (method == "set_mtext")


@pytest.mark.parametrize("entity_class", [Attrib, AttDef])
def test_embedded_mtext_transform_returns_to_default_plane(entity_class):
    mtext = MText.new(dxfattribs={"insert": (5, 7, 3), "rotation": 30})
    mtext.text = "NEW\\PLABEL"
    attrib = entity_class.new()
    attrib.set_mtext(mtext)

    attrib.transform(Matrix44.x_rotate(math.pi / 2))
    attrib.transform(Matrix44.x_rotate(-math.pi / 2))

    assert attrib.virtual_mtext_entity().dxf.insert.isclose(mtext.dxf.insert)
    assert attrib.ocs().to_wcs(attrib.dxf.insert).isclose(mtext.dxf.insert)
    direction = attrib.ocs().to_wcs(Vec3.from_deg_angle(attrib.dxf.rotation))
    assert direction.isclose(mtext.get_text_direction())


def test_lock_position_and_ignore_version_tag():
    """Version tag and lock_position tags are present."""
    attrib = Attrib.from_text(LOCK_POSITION_AND_VERSION)
    assert attrib.dxf.lock_position == 2


def test_lock_position_without_version_tag():
    """Just the lock_position tag is present."""
    attrib = Attrib.from_text(LOCK_POSITION_WITHOUT_VERSION)
    assert attrib.dxf.lock_position == 2


def test_version_without_lock_position():
    """Only the version tag is present and the lock_position tag is missing.

    The version tag is always 0 and just for testing purposes set to 7:
    """
    attrib = Attrib.from_text(VERSION_WITHOUT_LOCK_POSITION)
    assert attrib.dxf.lock_position == 7


def test_audit_destroys_attrib_without_tag_attribute(doc):
    # Unbound entities cannot be audited!
    attrib = Attrib.new()
    doc.modelspace().add_entity(attrib)

    auditor = Auditor(doc)
    attrib.audit(auditor)
    auditor.empty_trashcan()

    assert len(auditor.fixes) == 1
    assert attrib.is_alive is False


LOCK_POSITION_AND_VERSION = """0
ATTRIB
5
2AE
330
2AD
100
AcDbEntity
8
AttribLayer
62
7
100
AcDbText
10
574.8
20
961.1
30
0.0
40
3.0
1
TEST VENUE
7
Arial_3 NARROW
72
1
11
592.3
21
962.6
31
0.0
100
AcDbAttribute
280
0
2
DRAWING-NAME
70
0
74
2
280
2
"""

LOCK_POSITION_WITHOUT_VERSION = """0
ATTRIB
5
2AE
330
2AD
100
AcDbEntity
8
AttribLayer
62
7
100
AcDbText
10
574.8
20
961.1
30
0.0
40
3.0
1
TEST VENUE
7
Arial_3 NARROW
72
1
11
592.3
21
962.6
31
0.0
100
AcDbAttribute
2
DRAWING-NAME
70
0
74
2
280
2
"""

VERSION_WITHOUT_LOCK_POSITION = """0
ATTRIB
5
2AE
330
2AD
100
AcDbEntity
8
AttribLayer
62
7
100
AcDbText
10
574.8
20
961.1
30
0.0
40
3.0
1
TEST VENUE
7
Arial_3 NARROW
72
1
11
592.3
21
962.6
31
0.0
100
AcDbAttribute
280
7
2
DRAWING-NAME
70
0
74
2
"""

EMBEDDED_MTEXT = r"""0
ATTRIB
5
2AE
330
2AD
100
AcDbEntity
8
AttribLayer
62
7
100
AcDbText
10
574.8
20
961.1
30
0.0
40
3.0
1
TEST VENUE
7
Arial_3 NARROW
72
1
11
592.3
21
962.6
31
0.0
100
AcDbAttribute
2
DRAWING-NAME
70
0
74
2
280
0
71
2
72
0
11
592.3
21
962.6
31
0.0
101
Embedded Object
10
592.3
20
962.6
30
0.0
40
3.0
41
0.0
46
0.0
71
5
72
5
1
TEST VENUE\PTEST FLOOR PLAN
7
Arial_3 NARROW
73
1
44
1.0
"""
