# Copyright (c) 2020-2021, Manfred Moitzi
# License: MIT License
from ezdxf.lldxf.types import is_null_handle
from typing import cast, Union, List

import pytest
import ezdxf
import math

from ezdxf.entities import Ellipse, Point, Arc, DXFEntity, Insert
from ezdxf.math import Vec2, Vec3
from ezdxf.render.mleader import ConnectionSide


@pytest.fixture(scope="module")
def doc():
    d = ezdxf.new()
    blk = d.blocks.new("Test1")
    blk.add_line((0, 0), (1, 0))
    blk.add_line((0, 0), (0, 1))
    msp = d.modelspace()
    msp.add_blockref("Test1", (10, 10))
    msp.add_blockref("Test1", (20, 10), dxfattribs={"xscale": 2})  # yscale and zscale
    return d


@pytest.fixture(scope="module")
def msp(doc):
    return doc.modelspace()


@pytest.fixture(scope="module")
def entitydb(doc):
    return doc.entitydb


def test_virtual_entities_owner_and_handle(msp):
    blockrefs = msp.query("INSERT")
    blockref = blockrefs.first

    virtual_entities = list(blockref.virtual_entities())
    assert len(virtual_entities) == 2
    for e in virtual_entities:
        # Virtual entities should not be stored in the entity database.
        assert is_null_handle(e.dxf.handle), "handle should be None"
        # Virtual entities should not reside in a layout.
        assert is_null_handle(e.dxf.owner), "owner should be None"
        # Virtual entities should be assigned to the same document as the block reference.
        assert e.doc is blockref.doc


def test_virtual_entities_source_block_reference(msp):
    blockrefs = msp.query("INSERT")
    blockref = blockrefs.first

    for e in blockref.virtual_entities():
        entity = cast(DXFEntity, e)
        assert entity.has_source_block_reference is True
        assert entity.source_block_reference is blockref


def test_copying_entities_from_block_reference_removes_source_context(msp):
    """Copying an entity from a block reference, takes it out of context of
    this block reference!
    """
    blockrefs = msp.query("INSERT")
    for e in blockrefs.first.virtual_entities():
        copy = e.copy()
        assert copy.source_block_reference is None


def test_virtual_entities_transformation(msp):
    blockrefs = msp.query("INSERT")
    blockref = blockrefs[0]

    virtual_entities = list(blockref.virtual_entities())
    assert len(virtual_entities) == 2

    e = virtual_entities[0]
    assert e.dxftype() == "LINE"
    assert e.dxf.start == blockref.dxf.insert
    assert e.dxf.end == blockref.dxf.insert + (1, 0)

    e = virtual_entities[1]
    assert e.dxftype() == "LINE"
    assert e.dxf.start == blockref.dxf.insert
    assert e.dxf.end == blockref.dxf.insert + (0, 1)

    blockref = blockrefs[1]
    virtual_entities = list(blockref.virtual_entities())

    e = virtual_entities[0]
    assert e.dxftype() == "LINE"
    assert e.dxf.start == blockref.dxf.insert
    assert e.dxf.end == blockref.dxf.insert + (2, 0), "should apply xscale 2"

    e = virtual_entities[1]
    assert e.dxftype() == "LINE"
    assert e.dxf.start == blockref.dxf.insert
    assert e.dxf.end == blockref.dxf.insert + (0, 1), "should apply yscale 1"


def test_explode_blockrefs(doc, msp, entitydb):
    blockrefs = msp.query("INSERT")
    blockref = blockrefs.first
    blockref_owner = blockref.dxf.owner
    blockref_insert = blockref.dxf.insert

    assert len(msp) == 2  # 2 INSERT
    exploded_entities = blockref.explode()
    assert blockref.is_alive is False, "Exploded block reference should be destroyed."
    assert len(exploded_entities) == 2
    assert len(msp) == 3  # 2 INSERT - 1 exploded INSERT + 2 LINE

    e = exploded_entities[0]
    # Exploded entities should be stored in the entity database.
    assert not is_null_handle(e.dxf.handle), "entity should have a handle"
    assert e.dxf.handle in entitydb
    # Exploded entities should reside in a layout.
    assert not is_null_handle(e.dxf.owner), "entity should have an owner"
    assert e.dxf.owner is blockref_owner
    # Exploded entities should be assigned to the same document as the block reference.
    assert e.doc is doc

    assert e.dxftype() == "LINE"
    assert e.dxf.start == blockref_insert
    assert e.dxf.end == blockref_insert + (1, 0)

    e = exploded_entities[1]
    assert e.dxftype() == "LINE"
    assert e.dxf.start == blockref_insert
    assert e.dxf.end == blockref_insert + (0, 1)


def test_explode_polyline_bulge(doc, msp):
    blk = doc.blocks.new("Test03")
    blk.add_lwpolyline([(0, 0), (3, 0, 0.5), (6, 0), (9, 0)], format="xyb")
    block_ref = msp.add_blockref(
        "Test03",
        insert=(0, 0),
        dxfattribs={
            "yscale": 0.5,
        },
    )
    entities = list(block_ref.virtual_entities())
    assert len(entities) == 3

    e = entities[0]
    assert e.dxftype() == "LINE"
    assert e.dxf.start == (0, 0)
    assert e.dxf.end == (3, 0)

    e = entities[1]
    e = cast(Ellipse, e)
    assert e.dxftype() == "ELLIPSE"
    assert e.dxf.center.isclose((4.5, 0.5625, 0))
    assert e.dxf.major_axis.isclose((1.875, 0.0, 0))
    assert e.dxf.ratio == 0.5
    assert math.isclose(e.dxf.start_param, -2.498091544796509 % math.tau)
    assert math.isclose(e.dxf.end_param, -0.6435011087932843 % math.tau)
    assert e.start_point.isclose(Vec3(3, 0, 0))
    assert e.end_point.isclose(Vec3(6, 0, 0), abs_tol=1e-5)

    e = entities[2]
    assert e.dxftype() == "LINE"
    assert e.dxf.start == (6, 0)
    assert e.dxf.end == (9, 0)


def test_explode_blockref_with_attrib(msp):
    blockref = msp.add_blockref("Test1", (20, 10))  # with attrib
    blockref.add_attrib(tag="TAG", text="Text", insert=(1.5, 2.6))
    assert len(blockref.attribs) == 1, "Error in add_attrib()"
    attrib = blockref.attribs[0]

    exploded_entities = blockref.explode()
    assert blockref.is_alive is False, "Exploded block reference should be destroyed."
    assert attrib.is_alive is False, "Exploded attribs should be destroyed."
    assert len(exploded_entities) == 3, "2x LINE and 1x TEXT"
    text = exploded_entities[-1]
    assert text.dxftype() == "TEXT"
    assert text.dxf.text == "Text"
    assert text.dxf.insert == (1.5, 2.6), "ATTRIB already located in WCS"


def test_examine_uniform_scaled_ellipse(doc, msp):
    blk = doc.blocks.new("EllipseBlk")
    blk.add_ellipse((0, 0), major_axis=(2, 0), ratio=0.5)
    blkref = msp.add_blockref("EllipseBlk", insert=(2, 2)).set_scale(2)
    ellipse = list(blkref.virtual_entities())[0]
    assert ellipse.dxftype() == "ELLIPSE"
    assert ellipse.dxf.center == (2, 2)
    assert ellipse.dxf.major_axis == (4, 0)
    assert ellipse.dxf.ratio == 0.5


def test_skipped_entities_callback(doc, msp):
    blk = doc.blocks.new("test_block")
    hatch = blk.add_hatch()
    edge_path = hatch.paths.add_edge_path()
    edge_path.add_arc((0, 0))
    blk.add_line((0, 0), (1, 0))
    blkref = msp.add_blockref("test_block", insert=(0, 0)).place((0, 0), (1, 2, 3))
    skipped_entities = []

    def on_entity_skipped(entity, reason):
        skipped_entities.append((entity, reason))

    assert not blkref.has_uniform_scaling
    assert hatch.paths.has_critical_elements()
    entities = list(blkref.virtual_entities(skipped_entity_callback=on_entity_skipped))

    assert len(entities) == 2
    assert entities[0].dxftype() == "HATCH"
    assert entities[1].dxftype() == "LINE"
    assert len(skipped_entities) == 0


def _get_transformed_curve(
    scale_factors: Vec3, rotation: float, is_arc: bool
) -> Union[Ellipse, Arc]:
    doc = ezdxf.new()
    blk = doc.blocks.new("block")
    if is_arc:
        blk.add_arc(
            (0, 0), radius=1, start_angle=0, end_angle=math.degrees(math.pi / 2)
        )
    else:
        blk.add_ellipse(
            (0, 0),
            major_axis=(1, 0),
            ratio=1,
            start_param=0,
            end_param=math.pi / 2,
        )

    assert blk[0].start_point.isclose(Vec3(1, 0, 0))
    assert blk[0].end_point.isclose(Vec3(0, 1, 0))

    blk.add_point((1, 0))
    blk.add_point((0, 1))
    block_ref = doc.modelspace().add_blockref(
        "block",
        insert=(0, 0),
        dxfattribs={
            "xscale": scale_factors.x,
            "yscale": scale_factors.y,
            "zscale": scale_factors.z,
            "rotation": math.degrees(rotation),
        },
    )
    entities = list(block_ref.virtual_entities())
    assert len(entities) == 3
    ellipse = cast(Union[Ellipse, Arc], entities[0])

    # points should have been transformed the same as the ellipse
    assert entities[1].dxftype() == "POINT"
    start_point = cast(Point, entities[1])
    assert start_point.dxf.location.isclose(ellipse.start_point)
    assert entities[2].dxftype() == "POINT"
    end_point = cast(Point, entities[2])
    assert end_point.dxf.location.isclose(ellipse.end_point)

    return ellipse


def _check_curve(
    ellipse: Ellipse,
    expected_start: Vec3,
    expected_end: Vec3,
    expected_extrusion: Vec3,
):
    assert ellipse.start_point.isclose(expected_start)
    assert ellipse.end_point.isclose(expected_end)
    assert ellipse.dxf.extrusion.is_parallel(expected_extrusion)


@pytest.mark.parametrize(
    "zscale,is_arc",
    [(1, False), (0.5, False), (1, True), (0.5, True), (-1, False), (-1, True)],
)
def test_rotated_and_reflected_curves(zscale, is_arc):
    scale = Vec3(1, 1, zscale)

    ellipse = _get_transformed_curve(scale, 0.0, is_arc)
    _check_curve(ellipse, Vec3(1, 0, 0), Vec3(0, 1, 0), Vec3(0, 0, zscale))

    ellipse = _get_transformed_curve(scale, math.pi / 2, is_arc)
    _check_curve(ellipse, Vec3(0, 1, 0), Vec3(-1, 0, 0), Vec3(0, 0, zscale))

    ellipse = _get_transformed_curve(scale, math.pi, is_arc)
    _check_curve(ellipse, Vec3(-1, 0, 0), Vec3(0, -1, 0), Vec3(0, 0, zscale))

    ellipse = _get_transformed_curve(scale, 3 * math.pi / 2, is_arc)
    _check_curve(ellipse, Vec3(0, -1, 0), Vec3(1, 0, 0), Vec3(0, 0, zscale))

    scale = Vec3(1, -1, zscale)

    ellipse = _get_transformed_curve(scale, 0.0, is_arc)
    _check_curve(ellipse, Vec3(1, 0, 0), Vec3(0, -1, 0), Vec3(0, 0, zscale))

    ellipse = _get_transformed_curve(scale, math.pi / 2, is_arc)
    _check_curve(ellipse, Vec3(0, 1, 0), Vec3(1, 0, 0), Vec3(0, 0, zscale))

    ellipse = _get_transformed_curve(scale, math.pi, is_arc)
    _check_curve(ellipse, Vec3(-1, 0, 0), Vec3(0, 1, 0), Vec3(0, 0, zscale))

    ellipse = _get_transformed_curve(scale, 3 * math.pi / 2, is_arc)
    _check_curve(ellipse, Vec3(0, -1, 0), Vec3(-1, 0, 0), Vec3(0, 0, zscale))

    scale = Vec3(-1, 1, zscale)

    ellipse = _get_transformed_curve(scale, 0.0, is_arc)
    _check_curve(ellipse, Vec3(-1, 0, 0), Vec3(0, 1, 0), Vec3(0, 0, zscale))

    ellipse = _get_transformed_curve(scale, math.pi / 2, is_arc)
    _check_curve(ellipse, Vec3(0, -1, 0), Vec3(-1, 0, 0), Vec3(0, 0, zscale))

    ellipse = _get_transformed_curve(scale, math.pi, is_arc)
    _check_curve(ellipse, Vec3(1, 0, 0), Vec3(0, -1, 0), Vec3(0, 0, zscale))

    ellipse = _get_transformed_curve(scale, 3 * math.pi / 2, is_arc)
    _check_curve(ellipse, Vec3(0, 1, 0), Vec3(1, 0, 0), Vec3(0, 0, zscale))

    scale = Vec3(-1, -1, zscale)

    ellipse = _get_transformed_curve(scale, 0.0, is_arc)
    _check_curve(ellipse, Vec3(-1, 0, 0), Vec3(0, -1, 0), Vec3(0, 0, zscale))

    ellipse = _get_transformed_curve(scale, math.pi / 2, is_arc)
    _check_curve(ellipse, Vec3(0, -1, 0), Vec3(1, 0, 0), Vec3(0, 0, zscale))

    ellipse = _get_transformed_curve(scale, math.pi, is_arc)
    _check_curve(ellipse, Vec3(1, 0, 0), Vec3(0, 1, 0), Vec3(0, 0, zscale))

    ellipse = _get_transformed_curve(scale, 3 * math.pi / 2, is_arc)
    _check_curve(ellipse, Vec3(0, 1, 0), Vec3(-1, 0, 0), Vec3(0, 0, zscale))


@pytest.mark.parametrize("stretch,is_arc", [(0.5, False), (0.5, True)])
def test_rotated_and_reflected_and_stretched_curves(stretch, is_arc):
    scale = Vec3(1, stretch, 1)

    ellipse = _get_transformed_curve(scale, 0.0, is_arc)
    _check_curve(ellipse, Vec3(1, 0, 0), Vec3(0, stretch, 0), Vec3(0, 0, 1))

    ellipse = _get_transformed_curve(scale, math.pi / 2, is_arc)
    _check_curve(ellipse, Vec3(0, 1, 0), Vec3(-stretch, 0, 0), Vec3(0, 0, 1))

    ellipse = _get_transformed_curve(scale, math.pi, is_arc)
    _check_curve(ellipse, Vec3(-1, 0, 0), Vec3(0, -stretch, 0), Vec3(0, 0, 1))

    ellipse = _get_transformed_curve(scale, 3 * math.pi / 2, is_arc)
    _check_curve(ellipse, Vec3(0, -1, 0), Vec3(stretch, 0, 0), Vec3(0, 0, 1))

    scale = Vec3(1, -stretch, 1)

    ellipse = _get_transformed_curve(scale, 0.0, is_arc)
    _check_curve(ellipse, Vec3(1, 0, 0), Vec3(0, -stretch, 0), Vec3(0, 0, 1))

    ellipse = _get_transformed_curve(scale, math.pi / 2, is_arc)
    _check_curve(ellipse, Vec3(0, 1, 0), Vec3(stretch, 0, 0), Vec3(0, 0, 1))

    ellipse = _get_transformed_curve(scale, math.pi, is_arc)
    _check_curve(ellipse, Vec3(-1, 0, 0), Vec3(0, stretch, 0), Vec3(0, 0, 1))

    ellipse = _get_transformed_curve(scale, 3 * math.pi / 2, is_arc)
    _check_curve(ellipse, Vec3(0, -1, 0), Vec3(-stretch, 0, 0), Vec3(0, 0, 1))

    scale = Vec3(-1, stretch, 1)

    ellipse = _get_transformed_curve(scale, 0.0, is_arc)
    _check_curve(ellipse, Vec3(-1, 0, 0), Vec3(0, stretch, 0), Vec3(0, 0, 1))

    ellipse = _get_transformed_curve(scale, math.pi / 2, is_arc)
    _check_curve(ellipse, Vec3(0, -1, 0), Vec3(-stretch, 0, 0), Vec3(0, 0, 1))

    ellipse = _get_transformed_curve(scale, math.pi, is_arc)
    _check_curve(ellipse, Vec3(1, 0, 0), Vec3(0, -stretch, 0), Vec3(0, 0, 1))

    ellipse = _get_transformed_curve(scale, 3 * math.pi / 2, is_arc)
    _check_curve(ellipse, Vec3(0, 1, 0), Vec3(stretch, 0, 0), Vec3(0, 0, 1))

    scale = Vec3(-1, -stretch, 1)

    ellipse = _get_transformed_curve(scale, 0.0, is_arc)
    _check_curve(ellipse, Vec3(-1, 0, 0), Vec3(0, -stretch, 0), Vec3(0, 0, 1))

    ellipse = _get_transformed_curve(scale, math.pi / 2, is_arc)
    _check_curve(ellipse, Vec3(0, -1, 0), Vec3(stretch, 0, 0), Vec3(0, 0, 1))

    ellipse = _get_transformed_curve(scale, math.pi, is_arc)
    _check_curve(ellipse, Vec3(1, 0, 0), Vec3(0, stretch, 0), Vec3(0, 0, 1))

    ellipse = _get_transformed_curve(scale, 3 * math.pi / 2, is_arc)
    _check_curve(ellipse, Vec3(0, 1, 0), Vec3(-stretch, 0, 0), Vec3(0, 0, 1))


def test_explode_xref(doc, msp):
    doc.add_xref_def("test.dxf", "xref_test")
    xref = msp.add_blockref("xref_test", (0, 0))
    assert xref.is_xref() is True

    result = xref.explode()
    assert len(result) == 0


class TestSourceBlockReferenceFromNestedBlockReferences:
    @pytest.fixture(scope="class")
    @classmethod
    def doc(cls):
        doc_ = ezdxf.new()
        blk0 = doc_.blocks.new("BLK0")
        blk1 = doc_.blocks.new("BLK1")
        blk2 = doc_.blocks.new("BLK2")

        blk2.add_point((2, 2))
        blk1.add_point((1, 1))
        # block reference 2
        blk1.add_blockref("BLK2", (2, 2))
        blk0.add_point((0, 0))
        # block reference 1
        blk0.add_blockref("BLK1", (1, 1))
        # block reference 0
        doc_.modelspace().add_blockref("BLK0", (0, 0))
        return doc_

    def test_virtual_entities_from_block_ref_0(self, doc):
        blkref0 = cast(Insert, doc.modelspace()[0])
        assert isinstance(blkref0, Insert) is True
        entities: List[DXFEntity] = list(blkref0.virtual_entities())
        point0 = cast(Point, entities[0])
        assert point0.dxftype() == "POINT"
        assert point0.source_block_reference is blkref0

        # An INSERT entity is a just a simple DXF entity
        blkref1 = cast(Insert, entities[1])
        assert blkref1.dxftype() == "INSERT"
        assert blkref1.source_block_reference is blkref0

    def test_virtual_entities_from_block_ref_1(self, doc):
        blkref0 = cast(Insert, doc.modelspace()[0])
        entities: List[DXFEntity] = list(blkref0.virtual_entities())
        blkref1 = cast(Insert, entities[1])
        entities = list(blkref1.virtual_entities())

        point1 = cast(Point, entities[0])
        assert point1.dxftype() == "POINT"
        assert point1.source_block_reference is blkref1

        blkref2 = cast(Insert, entities[1])
        assert blkref2.dxftype() == "INSERT"
        assert blkref2.source_block_reference is blkref1

    def test_virtual_entities_from_block_ref_2(self, doc):
        blkref0 = cast(Insert, doc.modelspace()[0])
        entities: List[DXFEntity] = list(blkref0.virtual_entities())
        blkref1 = cast(Insert, entities[1])
        entities = list(blkref1.virtual_entities())
        blkref2 = cast(Insert, entities[1])

        for point in blkref2.virtual_entities():
            assert point.dxftype() == "POINT"
            assert point.source_block_reference is blkref2


class TestEntitiesInRedrawOrder:
    @pytest.fixture(scope="class")
    @classmethod
    def blk(cls):
        d = ezdxf.new()
        blk = d.blocks.new("BLK0")
        line0 = blk.add_line((0, 0), (1, 0))
        line1 = blk.add_line((0, 0), (0, 1))
        line2 = blk.add_line((0, 0), (1, 1))
        # shuffle entities
        e = blk.entity_space.entities
        e[0] = line2
        e[1] = line0
        e[2] = line1
        msp = d.modelspace()
        msp.add_blockref("Test1", (10, 10))
        return blk

    def test_ascending_redraw_order(self, blk):
        entities = list(blk.entities_in_redraw_order())
        handles = [e.dxf.handle for e in entities]
        assert handles[0] < handles[1] < handles[2]

    def test_descending_redraw_order(self, blk):
        entities = list(blk.entities_in_redraw_order(reverse=True))
        handles = [e.dxf.handle for e in entities]
        assert handles[0] > handles[1] > handles[2]


class TestNonUniformScalingOfAnnotations:
    """DIMENSION and MULTILEADER can not represent non-uniform scaling, the block
    reference has to yield their graphical representation.
    """

    @staticmethod
    def virtual_entities(doc):
        insert = doc.modelspace().add_blockref(
            "TEST", (10, 20), dxfattribs={"xscale": 2, "yscale": 3}
        )
        skipped = []
        entities = list(
            insert.virtual_entities(
                skipped_entity_callback=lambda e, reason: skipped.append(e)
            )
        )
        assert len(skipped) == 0
        return entities

    def test_dimension(self):
        doc = ezdxf.new()
        blk = doc.blocks.new("TEST")
        blk.add_linear_dim(base=(0, 4), p1=(0, 0), p2=(7, 0)).render()

        entities = self.virtual_entities(doc)
        assert any(e.dxftype() == "MTEXT" for e in entities) is True
        points = [e.dxf.location for e in entities if e.dxftype() == "POINT"]
        # definition points of the dimension
        assert any(p.isclose((10, 20)) for p in points) is True
        assert any(p.isclose((24, 20)) for p in points) is True
        assert any(p.isclose((10, 32)) for p in points) is True

    def test_multileader(self):
        doc = ezdxf.new()
        blk = doc.blocks.new("TEST")
        builder = blk.add_multileader_mtext()
        builder.set_content("TEXT")
        builder.add_leader_line(ConnectionSide.left, [Vec2(-8, 5)])
        builder.build(insert=Vec2(3, 0))

        entities = self.virtual_entities(doc)
        mtext = [e for e in entities if e.dxftype() == "MTEXT"]
        assert len(mtext) == 1
        assert mtext[0].text == "TEXT"
        lines = [e for e in entities if e.dxftype() == "LINE"]
        assert any(e.dxf.start.isclose((-6, 35)) for e in lines) is True


if __name__ == "__main__":
    pytest.main([__file__])
