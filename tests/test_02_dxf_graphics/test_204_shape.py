# Copyright (c) 2019-2022 Manfred Moitzi
# License: MIT License
import math
from io import StringIO

import pytest

import ezdxf
from ezdxf.entities.shape import Shape
from ezdxf.lldxf.const import DXF12, DXF2000
from ezdxf.lldxf.tagwriter import TagCollector, basic_tags_from_text
from ezdxf.math import Matrix44, OCS, Vec3

TEST_CLASS = Shape
TEST_TYPE = "SHAPE"

ENTITY_R12 = """0
SHAPE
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
2
NAME
50
0.0
41
1.0
51
0.0
"""

ENTITY_R2000 = """0
SHAPE
5
0
330
0
100
AcDbEntity
8
0
100
AcDbShape
10
0.0
20
0.0
30
0.0
40
1.0
2
NAME
50
0.0
41
1.0
51
0.0
"""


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


@pytest.mark.parametrize("txt,ver", [(ENTITY_R2000, DXF2000), (ENTITY_R12, DXF12)])
def test_write_dxf(txt, ver):
    expected = basic_tags_from_text(txt)
    shape = TEST_CLASS.from_text(txt)
    collector = TagCollector(dxfversion=ver, optional=True)
    shape.export_dxf(collector)
    assert collector.tags == expected

    collector2 = TagCollector(dxfversion=ver, optional=False)
    shape.export_dxf(collector2)
    assert collector.has_all_tags(collector2)


MALFORMED_SHAPE = """0
SHAPE
5
0
62
7
330
0
6
LT_EZDXF
8
LY_EZDXF
100
AcDbShape
10
1.0
20
2.0
30
3.0
40
1.0
2
NAME
50
0.0
41
1.0
100
AcDbEntity
51
7.0
"""


def test_load_malformed_shape():
    shape = Shape.from_text(MALFORMED_SHAPE)
    assert shape.dxf.layer == "LY_EZDXF"
    assert shape.dxf.linetype == "LT_EZDXF"
    assert shape.dxf.color == 7
    assert shape.dxf.insert.isclose((1, 2, 3))
    assert shape.dxf.oblique == 7.0


def test_load_legacy_elevation():
    tags = "0\nSECTION\n2\nHEADER\n9\n$ACADVER\n1\nAC1009\n0\nENDSEC\n"
    tags += "0\nSECTION\n2\nENTITIES\n0\nSHAPE\n8\n0\n38\n5.0\n10\n1.0\n20\n2.0\n"
    tags += "40\n1.0\n2\nCIRC1\n0\nENDSEC\n0\nEOF\n"
    doc = ezdxf.read(StringIO(tags))
    assert doc.modelspace()[0].dxf.insert.isclose((1, 2, 5))


def wcs_corners(shape: Shape) -> list[Vec3]:
    """Returns the transformed corners of the unit square of a shape definition."""
    dxf = shape.dxf
    slant = math.tan(math.radians(dxf.oblique))
    corners = [
        Vec3(x * dxf.xscale + y * slant, y) * dxf.size
        for x, y in [(0, 0), (1, 0), (1, 1), (0, 1)]
    ]
    m = Matrix44.z_rotate(math.radians(dxf.rotation))
    ocs = OCS(dxf.extrusion)
    return [dxf.insert + ocs.to_wcs(v) for v in m.transform_vertices(corners)]


@pytest.mark.parametrize("xscale", [1.0, 0.5, -2.0])
@pytest.mark.parametrize("rotation, oblique", [(0, 0), (30, 0), (200, 15)])
@pytest.mark.parametrize(
    "m",
    [
        Matrix44.translate(1, 2, 3),
        Matrix44.scale(2, 2, 2),
        Matrix44.z_rotate(1.0),
        Matrix44.xyz_rotate(0.3, 0.7, 1.1),
        Matrix44.scale(-1, 1, 1),
        Matrix44.scale(2, 0.5, 1),
        Matrix44.scale(-2, 0.5, 1) @ Matrix44.z_rotate(1.0),
    ],
    ids=["move", "scale", "rotate", "tilt", "mirror", "stretch", "mirror+stretch"],
)
def test_transform(m: Matrix44, rotation: float, oblique: float, xscale: float):
    shape = Shape.new(
        dxfattribs={
            "name": "CIRC1",
            "insert": (3, 4, 5),
            "size": 2,
            "rotation": rotation,
            "oblique": oblique,
            "xscale": xscale,
        }
    )
    expected = list(m.transform_vertices(wcs_corners(shape)))
    shape.transform(m)
    for a, b in zip(wcs_corners(shape), expected, strict=True):
        assert a.isclose(b, abs_tol=1e-9)


def test_explode_block_reference():
    doc = ezdxf.new()
    doc.blocks.new("BLK").add_shape("CIRC1", (1, 0), size=2)
    msp = doc.modelspace()
    insert = msp.add_blockref("BLK", (10, 0), {"xscale": 3, "yscale": 3, "zscale": 3})
    insert.explode()

    shape = msp[0]
    assert shape.dxf.insert.isclose((13, 0))
    assert shape.dxf.size == pytest.approx(6)
    assert shape.dxf.xscale == pytest.approx(1)
