# Copyright (c) 2019-2021 Manfred Moitzi
# License: MIT License
from ezdxf.lldxf.types import is_null_handle
import math
import pytest

import ezdxf
from ezdxf.disassemble import to_primitives, to_vertices
from ezdxf.entities.leader import Leader
from ezdxf.lldxf.tagwriter import TagCollector, basic_tags_from_text
from ezdxf.layouts import VirtualLayout
from ezdxf.math import Matrix44, Vec3
from ezdxf.protocols import SupportsVirtualEntities, query_virtual_entities

LEADER = """0
LEADER
330
0
100
AcDbEntity
8
0
100
AcDbLeader
3
DIMSTYLE
73
3
40
1.0
41
1.0
76
3
10
0.0
20
0.0
30
0.0
10
0.0
20
0.0
30
0.0
10
0.0
20
0.0
30
0.0
340
FEFE
210
0.0
220
0.0
230
1.0
213
0.0
223
0.0
233
0.0
"""


@pytest.fixture
def entity():
    return Leader.from_text(LEADER)


def test_registered():
    from ezdxf.entities.factory import ENTITY_CLASSES

    assert "LEADER" in ENTITY_CLASSES


def test_default_init():
    entity = Leader()
    assert entity.dxftype() == "LEADER"
    assert is_null_handle(entity.dxf.handle)
    assert is_null_handle(entity.dxf.owner)


def test_default_new():
    entity = Leader.new(
        handle="ABBA",
        owner="0",
        dxfattribs={
            "color": 7,
        },
    )
    assert entity.dxf.layer == "0"
    assert entity.dxf.color == 7
    assert entity.dxf.dimstyle == "Standard"
    assert entity.dxf.has_arrowhead == 1
    assert entity.dxf.path_type == 0
    assert entity.dxf.annotation_type == 3
    assert entity.dxf.hookline_direction == 1
    assert entity.dxf.has_hookline == 1
    assert entity.dxf.text_height == 1
    assert entity.dxf.text_width == 1
    assert entity.dxf.block_color == 7
    assert entity.dxf.annotation_handle == "0"
    assert entity.dxf.normal_vector == (0, 0, 1)
    assert entity.dxf.horizontal_direction == (1, 0, 0)
    assert entity.dxf.leader_offset_block_ref == (0, 0, 0)
    assert entity.dxf.leader_offset_annotation_placement == (0, 0, 0)
    assert len(entity.vertices) == 0


def test_load_from_text(entity):
    assert entity.dxf.layer == "0"
    assert entity.dxf.color == 256, "default color is 256 (by layer)"
    assert entity.dxf.dimstyle == "DIMSTYLE"
    assert entity.dxf.has_arrowhead == 1
    assert entity.dxf.path_type == 0
    assert entity.dxf.annotation_type == 3
    assert entity.dxf.hookline_direction == 1
    assert entity.dxf.has_hookline == 1
    assert entity.dxf.text_height == 1
    assert entity.dxf.text_width == 1
    assert entity.dxf.block_color == 7
    assert entity.dxf.annotation_handle == "FEFE"
    assert entity.dxf.normal_vector == (0, 0, 1)
    assert entity.dxf.horizontal_direction == (1, 0, 0)
    assert entity.dxf.leader_offset_block_ref == (0, 0, 0)
    assert entity.dxf.leader_offset_annotation_placement == (0, 0, 0)
    assert len(entity.vertices) == 3
    assert all(isinstance(vertex, Vec3) for vertex in entity.vertices)


def test_write_dxf():
    entity = Leader.from_text(LEADER)
    result = TagCollector.dxftags(entity)
    expected = basic_tags_from_text(LEADER)
    assert result == expected


VERTICES = [
    (0, 0, 0),
    (1, 1, 0),
    (2, 1, 0),
]


def test_add_leader():
    msp = VirtualLayout()
    leader = msp.add_leader(vertices=VERTICES)
    assert leader.dxftype() == "LEADER"
    assert leader.dxf.annotation_type == 3
    assert len(leader.vertices) == 3
    assert leader.vertices == VERTICES


def test_supports_virtual_entities_protocol():
    leader = Leader.new()
    leader.vertices = VERTICES
    assert isinstance(leader, SupportsVirtualEntities)
    assert len(query_virtual_entities(leader)) == 2


def test_virtual_spline_uses_leader_properties_and_dimstyle_overrides():
    msp = ezdxf.new().modelspace()
    leader = msp.add_leader(
        VERTICES,
        dxfattribs={"path_type": 1, "has_arrowhead": 0, "layer": "NOTES", "color": 1},
        override={"dimclrd": 3, "dimltype": "Continuous", "dimlwd": 50},
    )

    (spline,) = leader.virtual_entities()

    assert spline.dxftype() == "SPLINE"
    assert spline.dxf.layer == "NOTES"
    assert spline.dxf.color == 3
    assert spline.dxf.linetype == "Continuous"
    assert spline.dxf.lineweight == 50


def test_virtual_sub_entities_source_tracking():
    leader = Leader.new()
    leader.vertices = VERTICES

    result = set(e.source_of_copy for e in leader.virtual_entities())
    assert len(result) == 1, "only one source of copy expected"
    assert leader in result, "lwpolyline should be the source of copy"


def test_arrow_has_the_elevation_of_the_leader():
    msp = ezdxf.new().modelspace()
    leader = msp.add_leader([(1, 2, 5), (4, 6, 5), (8, 6, 5)])
    arrow = list(leader.virtual_entities())[-1]
    assert arrow.dxftype() == "SOLID"

    vertices = arrow.wcs_vertices()
    assert any(v.isclose((1, 2, 5)) for v in vertices) is True
    assert all(v.z == pytest.approx(5) for v in vertices) is True


@pytest.mark.parametrize(
    "annotation_type, offset",
    [(2, "leader_offset_block_ref"), (0, "leader_offset_annotation_placement")],
)
def test_transformed_offset_connects_the_annotation_to_the_last_vertex(
    annotation_type, offset
):
    leader = VirtualLayout().add_leader(
        VERTICES, dxfattribs={"annotation_type": annotation_type, offset: (1, -2, 0)}
    )
    anchor = leader.vertices[-1] - leader.dxf.get(offset)
    m = Matrix44.scale(2) @ Matrix44.x_rotate(math.pi / 2) @ Matrix44.translate(3, 4, 5)

    leader.transform(m)

    assert (m.transform(anchor) + leader.dxf.get(offset)).isclose(leader.vertices[-1])


@pytest.mark.parametrize(
    "matrix, block_offset, annotation_offset",
    [
        (Matrix44.translate(1, 2, 3), (1, -2, 3), (-4, 5, 6)),
        (Matrix44.scale(-2, 3, 4), (-2, -6, 12), (8, 15, 24)),
    ],
)
def test_transform_both_offsets_independently(
    entity, matrix, block_offset, annotation_offset
):
    entity.dxf.leader_offset_block_ref = (1, -2, 3)
    entity.dxf.leader_offset_annotation_placement = (-4, 5, 6)

    entity.transform(matrix)

    assert entity.dxf.leader_offset_block_ref == block_offset
    assert entity.dxf.leader_offset_annotation_placement == annotation_offset


def test_transform_does_not_add_missing_annotation_offsets():
    leader = VirtualLayout().add_leader(VERTICES)

    leader.transform(Matrix44.translate(1, 2, 3))

    assert not leader.dxf.hasattr("leader_offset_block_ref")
    assert not leader.dxf.hasattr("leader_offset_annotation_placement")


@pytest.mark.parametrize("arrow_name", ["", "OPEN30", "DOT", "OBLIQUE", "MY_ARROW"])
def test_transformed_leader_includes_the_arrow(arrow_name):
    doc = ezdxf.new()
    arrow_block = doc.blocks.new("MY_ARROW")
    arrow_block.add_lwpolyline([(-1, 0.3), (0, 0), (-1, -0.3)])
    leader = doc.modelspace().add_leader(
        [(1, 2), (4, 6), (8, 6)], override={"dimldrblk": arrow_name}
    )
    # front view, not located in the origin
    m = Matrix44.x_rotate(math.pi / 2) @ Matrix44.translate(1, 2, 3)
    expected = list(m.transform_vertices(wcs_vertices(leader)))

    leader.transform(m)
    vertices = wcs_vertices(leader)
    assert len(vertices) == len(expected)
    assert all(a.isclose(b) for a, b in zip(vertices, expected)) is True


def wcs_vertices(leader):
    return list(to_vertices(to_primitives(leader.virtual_entities())))
