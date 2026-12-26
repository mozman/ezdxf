# Copyright (c) 2019 Manfred Moitzi
# License: MIT License
# created 2019-02-15
import math
import pytest
import ezdxf
from ezdxf.entities.helix import Helix
from ezdxf.lldxf.tagwriter import TagCollector, basic_tags_from_text
from ezdxf.math import Matrix44, Vec3

HELIX = """0
HELIX
5
0
330
0
100
AcDbEntity
8
0
100
AcDbSpline
70
0
71
3
72
0
73
0
74
0
100
AcDbHelix
90
29
91
63
10
0.0
20
0.0
30
0.0
11
1.0
21
0.0
31
0.0
12
0.0
22
0.0
32
1.0
40
1.0
41
1.0
42
1.0
290
1
280
1
"""


@pytest.fixture
def entity():
    return Helix.from_text(HELIX)


def test_registered():
    from ezdxf.entities.factory import ENTITY_CLASSES

    assert "HELIX" in ENTITY_CLASSES


def test_default_init():
    entity = Helix()
    assert entity.dxftype() == "HELIX"
    assert entity.dxf.handle is None
    assert entity.dxf.owner is None


def test_default_new():
    entity = Helix.new(
        handle="ABBA",
        owner="0",
        dxfattribs={
            "color": 7,
            "axis_base_point": (1, 2, 3),
            "start_point": (4, 5, 6),
            "axis_vector": (7, 7, 7),
            "radius": 20,
            "turns": 5,
            "handedness": 0,
            "constrain": 2,
        },
    )
    assert entity.dxf.layer == "0"
    assert entity.dxf.color == 7
    assert entity.dxf.major_release_number == 29
    assert entity.dxf.maintenance_release_number == 63
    assert entity.dxf.axis_base_point == (1, 2, 3)
    assert entity.dxf.start_point == (4, 5, 6)
    assert entity.dxf.axis_vector == (7, 7, 7)
    assert entity.dxf.radius == 20
    assert entity.dxf.turns == 5
    assert entity.dxf.handedness == 0
    assert entity.dxf.constrain == 2


def test_load_from_text(entity):
    assert entity.dxf.layer == "0"
    assert entity.dxf.color == 256, "default color is 256 (by layer)"
    assert entity.dxf.major_release_number == 29
    assert entity.dxf.maintenance_release_number == 63
    assert entity.dxf.axis_base_point == (0, 0, 0)
    assert entity.dxf.start_point == (1, 0, 0)
    assert entity.dxf.axis_vector == (0, 0, 1)
    assert entity.dxf.radius == 1
    assert entity.dxf.turns == 1
    assert entity.dxf.handedness == 1
    assert entity.dxf.constrain == 1


def test_write_dxf():
    entity = Helix.from_text(HELIX)
    result = TagCollector.dxftags(entity)
    expected = basic_tags_from_text(HELIX)
    assert result == expected


def test_generic_helix():
    doc = ezdxf.new()
    msp = doc.modelspace()
    helix = msp.new_entity("HELIX", {})
    assert helix.dxftype() == "HELIX"
    assert helix.dxf.major_release_number == 29
    assert helix.dxf.degree == 3


def test_transform_uniform_scale():
    doc = ezdxf.new()
    helix = doc.modelspace().add_helix(radius=1.0, pitch=2.0, turns=3.0, ccw=True)
    helix.transform(Matrix44.scale(10.0))
    assert helix.dxf.radius == pytest.approx(10.0)
    assert helix.dxf.turn_height == pytest.approx(20.0)
    assert helix.dxf.turns == pytest.approx(3.0)
    assert helix.dxf.handedness == 1
    pts = list(helix.construction_tool().flattening(0.01))
    height = (pts[-1] - pts[0]).dot(helix.dxf.axis_vector.normalize())
    assert height == pytest.approx(helix.dxf.turns * helix.dxf.turn_height, abs=1e-2)


def test_transform_translate_and_rotate_preserve_pitch_and_handedness():
    doc = ezdxf.new()
    helix = doc.modelspace().add_helix(radius=1.5, pitch=2.5, turns=2.0, ccw=True)
    m = Matrix44.axis_rotate(Vec3(1, 1, 0), math.pi / 3) @ Matrix44.translate(5, -7, 11)
    helix.transform(m)
    assert helix.dxf.radius == pytest.approx(1.5)
    assert helix.dxf.turn_height == pytest.approx(2.5)
    assert helix.dxf.handedness == 1


@pytest.mark.parametrize(
    "matrix, expected_handedness",
    [
        (Matrix44.scale(-1, 1, 1), 0),  # mirror X
        (Matrix44.scale(1, 1, -1), 0),  # mirror Z
        (Matrix44.scale(-1, -1, -1), 0),  # point inversion
        (Matrix44.scale(-1, -1, 1), 1),  # 180 deg rotation around Z
    ],
)
def test_transform_reflection_updates_handedness(matrix, expected_handedness):
    doc = ezdxf.new()
    helix = doc.modelspace().add_helix(radius=1.0, pitch=2.0, turns=3.0, ccw=True)
    helix.transform(matrix)
    assert helix.dxf.handedness == expected_handedness
    assert helix.dxf.turn_height == pytest.approx(2.0)
    assert helix.dxf.radius == pytest.approx(1.0)
    pts = list(helix.construction_tool().flattening(0.01))
    axis = helix.dxf.axis_vector.normalize()
    r0 = pts[0] - helix.dxf.axis_base_point
    r1 = pts[1] - helix.dxf.axis_base_point
    assert helix.dxf.handedness == (1 if r0.cross(r1).dot(axis) > 0 else 0)


def test_transform_x_axis_scaling():
    doc = ezdxf.new()
    helix_x = doc.modelspace().add_helix(radius=2.0, pitch=2.0, turns=3.0, ccw=True)
    helix_x.rotate_y(math.pi / 2)
    axial = helix_x.copy()
    axial.scale(5.0, 1.0, 1.0)
    assert axial.dxf.turn_height == pytest.approx(10.0)
    assert axial.dxf.radius == pytest.approx(2.0)
    radial = helix_x.copy()
    radial.scale(1.0, 5.0, 5.0)
    assert radial.dxf.turn_height == pytest.approx(2.0)
    assert radial.dxf.radius == pytest.approx(10.0)
