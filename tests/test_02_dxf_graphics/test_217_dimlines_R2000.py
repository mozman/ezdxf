# Copyright (c) 2018-2021 Manfred Moitzi
# License: MIT License
import pytest
import math
import ezdxf
from ezdxf.math import Vec3, Matrix44, UCS, Z_AXIS
from ezdxf.entities.dimension import Dimension
from ezdxf.protocols import SupportsVirtualEntities, query_virtual_entities


@pytest.fixture(scope="module")
def dxf2000():
    return ezdxf.new("R2000", setup="all")


@pytest.fixture(scope="module")
def dxf2007():
    return ezdxf.new("R2007", setup="all")


def test_dimstyle_standard_exist(dxf2000):
    assert "EZDXF" in dxf2000.dimstyles


def test_rotated_dimline(dxf2000):
    msp = dxf2000.modelspace()
    dxfattribs = {"dimtype": Dimension.LINEAR}
    dimline = msp.new_entity("DIMENSION", dxfattribs)
    assert dimline.dimtype == Dimension.LINEAR
    assert dimline.dxf.defpoint == (0, 0, 0)
    assert dimline.dxf.insert == (0, 0, 0)
    assert dimline.dxf.defpoint2 == (0, 0, 0)
    assert dimline.dxf.defpoint3 == (0, 0, 0)
    assert dimline.dxf.angle == 0.0
    assert dimline.dxf.oblique_angle == 0.0


def test_aligned_dimline(dxf2000):
    msp = dxf2000.modelspace()
    dxfattribs = {"dimtype": Dimension.ALIGNED}
    dimline = msp.new_entity("DIMENSION", dxfattribs)
    assert dimline.dimtype == Dimension.ALIGNED
    assert dimline.dxf.defpoint == (0, 0, 0)
    assert dimline.dxf.insert == (0, 0, 0)
    assert dimline.dxf.defpoint2 == (0, 0, 0)
    assert dimline.dxf.defpoint3 == (0, 0, 0)
    assert dimline.dxf.angle == 0.0
    assert dimline.dxf.oblique_angle == 0.0


def test_angular_dimline(dxf2000):
    msp = dxf2000.modelspace()
    dxfattribs = {"dimtype": Dimension.ANGULAR}
    dimline = msp.new_entity("DIMENSION", dxfattribs)
    assert dimline.dimtype == Dimension.ANGULAR
    assert dimline.dxf.defpoint == (0, 0, 0)
    assert dimline.dxf.defpoint2 == (0, 0, 0)
    assert dimline.dxf.defpoint3 == (0, 0, 0)
    assert dimline.dxf.defpoint4 == (0, 0, 0)
    assert dimline.dxf.defpoint5 == (0, 0, 0)


def test_angular_3p_dimline(dxf2000):
    msp = dxf2000.modelspace()
    dxfattribs = {"dimtype": Dimension.ANGULAR_3P}
    dimline = msp.new_entity("DIMENSION", dxfattribs)
    assert dimline.dimtype == Dimension.ANGULAR_3P


def test_radius_dimline(dxf2000):
    msp = dxf2000.modelspace()
    dxfattribs = {"dimtype": Dimension.RADIUS}
    dimline = msp.new_entity("DIMENSION", dxfattribs)
    assert dimline.dimtype == Dimension.RADIUS
    assert dimline.dxf.defpoint == (0, 0, 0)
    assert dimline.dxf.defpoint4 == (0, 0, 0)
    assert dimline.is_supported_dxf_attrib("leader_length")


def test_diameter_dimline(dxf2000):
    msp = dxf2000.modelspace()
    dxfattribs = {"dimtype": Dimension.DIAMETER}
    dimline = msp.new_entity("DIMENSION", dxfattribs)
    assert dimline.dimtype == Dimension.DIAMETER
    assert dimline.dxf.defpoint == (0, 0, 0)
    assert dimline.dxf.defpoint4 == (0, 0, 0)
    assert dimline.is_supported_dxf_attrib("leader_length")


def test_ordinate_dimline(dxf2000):
    msp = dxf2000.modelspace()
    dxfattribs = {"dimtype": Dimension.ORDINATE}
    dimline = msp.new_entity("DIMENSION", dxfattribs)
    assert dimline.dimtype == Dimension.ORDINATE
    assert dimline.dxf.defpoint == (0, 0, 0)
    assert dimline.dxf.defpoint2 == (0, 0, 0)
    assert dimline.dxf.defpoint3 == (0, 0, 0)


def add_linear_dimension(doc):
    msp = doc.modelspace()
    override = msp.add_linear_dim(
        base=(3, 2, 0),
        p1=(0, 0, 0),
        p2=(3, 0, 0),
    )
    override.render()
    return override.dimension


def test_add_horizontal_dimline(dxf2000):
    dimline = add_linear_dimension(dxf2000)
    assert dimline.dxf.dimstyle == "EZDXF"
    block_name = dimline.dxf.geometry
    assert block_name.startswith("*D")

    block = dimline.get_geometry_block()
    assert len(list(block.query("MTEXT"))) == 1
    assert len(list(block.query("INSERT"))) == 2
    assert len(list(block.query("LINE"))) == 3  # dimension line + 2 extension lines
    assert len(list(block.query("POINT"))) == 3  # def points


def test_virtual_entities_and_explode(dxf2000):
    dimline = add_linear_dimension(dxf2000)

    parts = list(dimline.virtual_entities())
    assert len(parts) == 9
    geometry = dimline.dxf.geometry
    parts = dimline.explode()
    assert len(list(parts.query("MTEXT"))) == 1
    assert len(list(parts.query("INSERT"))) == 2
    assert len(list(parts.query("LINE"))) == 3  # dimension line + 2 extension lines
    assert len(list(parts.query("POINT"))) == 3  # def points
    assert dimline.is_alive is False
    assert (
        geometry in dxf2000.blocks
    ), "Do not destroy anonymous block, may be used by block references."


def test_transformation_of_associated_anonymous_geometry_block(dxf2000):
    dimline = add_linear_dimension(dxf2000)
    dx, dy = 1, 1
    block = dimline.get_geometry_block()
    original_points = [e.dxf.location for e in block if e.dxftype() == "POINT"]
    dimline.translate(dx, dy, 0)
    transformed_points = [e.dxf.location for e in block if e.dxftype() == "POINT"]
    for o, t in zip(original_points, transformed_points):
        assert t.isclose(o + (dx, dy))


def test_copy_dimension_with_geometry_block(dxf2000):
    dimline = add_linear_dimension(dxf2000)
    vcopy = dimline.copy()
    assert vcopy.virtual_block_content is not None
    assert vcopy.dxf.hasattr("geometry") is False
    block = dimline.get_geometry_block()
    assert len(vcopy.virtual_block_content) == len(block)
    for copy, original in zip(vcopy.virtual_block_content, block):
        assert copy.is_virtual is True
        assert original.is_virtual is False
        assert copy.dxftype() == original.dxftype()


def test_destroy_virtual_dimension_copy(dxf2000):
    dimline = add_linear_dimension(dxf2000)
    dimline.destroy()
    assert hasattr(dimline, "virtual_block_content") is False


def test_transform_virtual_geometry_block(dxf2000):
    original = add_linear_dimension(dxf2000)

    original_points = [
        e.dxf.location for e in original.virtual_entities() if e.dxftype() == "POINT"
    ]
    vcopy = original.copy()
    dx, dy = 1, 1
    vcopy.translate(dx, dy, 0)
    transformed_points = [
        e.dxf.location for e in vcopy.virtual_entities() if e.dxftype() == "POINT"
    ]
    assert len(transformed_points) == len(original_points)
    for o, t in zip(original_points, transformed_points):
        assert t.isclose(o + (dx, dy))


def test_add_virtual_dimension_copy_to_layout(dxf2000):
    dimline = add_linear_dimension(dxf2000)
    vcopy = dimline.copy()
    msp = dxf2000.modelspace()
    content = vcopy.virtual_block_content
    msp.add_entity(vcopy)
    assert vcopy.is_virtual is False
    assert vcopy.virtual_block_content is None
    assert all(not e.is_virtual for e in content), "all entities should be non virtual"
    db = dxf2000.entitydb
    assert all(
        e.dxf.handle in db for e in content
    ), "all entities should be stored in the entity database"
    assert all(
        e.doc is dxf2000 for e in content
    ), "all entities should be bound to the document"


def _dim_points(dimension) -> list[Vec3]:
    """Returns the WCS locations of the POINT entities and the arrow blocks."""
    points: list[Vec3] = []
    for e in dimension.virtual_entities():
        if e.dxftype() == "POINT":
            points.append(e.dxf.location)
        elif e.dxftype() == "INSERT":
            points.append(e.ocs().to_wcs(e.dxf.insert))
    return points


def _add_3d_linear_dimension(layout):
    ucs = UCS(origin=(0, 0, 1)).rotate_local_x(math.radians(60))
    dimline = layout.add_linear_dim(base=(0, 2), p1=(0, 0), p2=(4, 0))
    dimline.render(ucs=ucs)
    return dimline.dimension


def test_virtual_copy_of_3d_dimension_is_not_transformed_twice(dxf2000):
    # The virtual block content of a copy is already located in the WCS.
    original = _add_3d_linear_dimension(dxf2000.modelspace())
    assert original.dxf.extrusion.isclose(Z_AXIS) is False

    vcopy = original.copy()
    original_points = _dim_points(original)
    copy_points = _dim_points(vcopy)
    assert len(copy_points) == len(original_points) == 5
    for o, c in zip(original_points, copy_points):
        assert c.isclose(o)


def test_3d_dimension_in_block_reference(dxf2000):
    block = dxf2000.blocks.new_anonymous_block()
    dimension = _add_3d_linear_dimension(block)
    original_points = _dim_points(dimension)

    blockref = dxf2000.modelspace().add_blockref(block.name, (0, 0))
    vdim = next(e for e in blockref.virtual_entities() if e.dxftype() == "DIMENSION")
    for o, c in zip(original_points, _dim_points(vdim)):
        assert c.isclose(o)


def test_dimension_in_mirrored_block_reference(dxf2000):
    block = dxf2000.blocks.new_anonymous_block()
    dimline = block.add_linear_dim(base=(3, 2), p1=(0, 0), p2=(3, 0))
    dimline.render()
    dimension = dimline.dimension
    original_points = _dim_points(dimension)

    blockref = dxf2000.modelspace().add_blockref(
        block.name, (0, 0), dxfattribs={"xscale": -1}
    )
    vdim = next(e for e in blockref.virtual_entities() if e.dxftype() == "DIMENSION")
    mirrored_points = _dim_points(vdim)
    assert len(mirrored_points) == len(original_points) == 5
    for o, m in zip(original_points, mirrored_points):
        assert m.isclose((-o.x, o.y, o.z))


@pytest.mark.parametrize("dxfattribs", [{}, {"xscale": -1}], ids=["plain", "mirrored"])
def test_explode_dimension_in_block_reference(dxf2000, dxfattribs):
    # explode() must not render the DIMENSION entity again, because rendering
    # discards the OCS of the DIMENSION entity:
    block = dxf2000.blocks.new_anonymous_block()
    dimline = block.add_linear_dim(base=(3, 2), p1=(0, 0), p2=(3, 0))
    dimline.render()
    blockref = dxf2000.modelspace().add_blockref(
        block.name, (0, 0), dxfattribs=dxfattribs
    )
    vdim = next(e for e in blockref.virtual_entities() if e.dxftype() == "DIMENSION")
    expected_points = _dim_points(vdim)

    dimension = blockref.explode().query("DIMENSION").first
    assert dimension.dxf.hasattr("geometry") is True
    points = _dim_points(dimension)
    assert len(points) == len(expected_points) == 5
    for e, p in zip(expected_points, points):
        assert p.isclose(e)


def test_explode_3d_dimension_in_block_reference(dxf2000):
    block = dxf2000.blocks.new_anonymous_block()
    _add_3d_linear_dimension(block)
    blockref = dxf2000.modelspace().add_blockref(block.name, (0, 0))
    vdim = next(e for e in blockref.virtual_entities() if e.dxftype() == "DIMENSION")
    assert vdim.dxf.extrusion.isclose(Z_AXIS) is False
    expected_points = _dim_points(vdim)

    dimension = blockref.explode().query("DIMENSION").first
    assert dimension.dxf.hasattr("geometry") is True
    points = _dim_points(dimension)
    assert len(points) == len(expected_points) == 5
    for e, p in zip(expected_points, points):
        assert p.isclose(e)


def test_explode_dimension_without_geometry_block():
    # A DIMENSION entity without a geometry block is still rendered by explode():
    doc = ezdxf.new("R2000", setup=True)
    block = doc.blocks.new_anonymous_block()
    dimline = block.add_linear_dim(base=(3, 2), p1=(0, 0), p2=(3, 0))
    dimline.render(discard=True)
    assert dimline.dimension.dxf.hasattr("geometry") is False
    blockref = doc.modelspace().add_blockref(block.name, (0, 0))

    dimension = blockref.explode().query("DIMENSION").first
    assert dimension.dxf.hasattr("geometry") is True
    assert len(_dim_points(dimension)) == 5


@pytest.mark.parametrize(
    "insert_attribs, expected_extrusion",
    [
        ({}, Z_AXIS),
        ({"rotation": 45.0}, Z_AXIS),
        ({"xscale": -1.0}, Vec3(0, 0, -1)),
        ({"extrusion": (0, -1, 1)}, Vec3(0, -1, 1).normalize()),
    ],
    ids=["plain", "rotated", "mirrored", "3d"],
)
def test_explode_unrendered_dimension_without_text_midpoint(
    insert_attribs, expected_extrusion
):
    doc = ezdxf.new("R2000", setup=True)
    block = doc.blocks.new_anonymous_block()
    dimline = block.add_linear_dim(
        base=(3, 2),
        p1=(0, 0),
        p2=(3, 0),
        dxfattribs={"oblique_angle": 0.0},
    )
    assert dimline.dimension.dxf.hasattr("text_midpoint") is False
    # virtual_entities() must not raise AttributeError when text_midpoint is absent
    list(dimline.dimension.virtual_entities())

    blockref = doc.modelspace().add_blockref(
        block.name, (10, 20), dxfattribs=insert_attribs
    )
    dimension = blockref.explode().query("DIMENSION").first
    assert dimension.dxf.hasattr("geometry") is True
    assert math.isclose(dimension.get_measurement(), 3.0)
    assert dimension.dxf.extrusion.isclose(expected_extrusion)
    assert len(_dim_points(dimension)) == 5


def test_dimension_virtual_entities_and_transform_with_none_attributes():
    doc = ezdxf.new("R2000", setup=True)
    dimline = doc.modelspace().add_linear_dim(base=(3, 2), p1=(0, 0), p2=(3, 0))
    dimline.render()
    dimension = dimline.dimension
    dimension.dxf.text_midpoint = None
    dimension.dxf.insert = None
    assert dimension.dxf.hasattr("text_midpoint") is True
    assert dimension.dxf.get("text_midpoint") is None
    assert dimension.dxf.hasattr("insert") is True
    assert dimension.dxf.get("insert") is None

    assert len(list(dimension.virtual_entities())) > 0
    dimension.transform(Matrix44.translate(5, 0, 0))
    assert dimension.dxf.defpoint2.isclose((5, 0, 0))
    assert dimension.dxf.defpoint3.isclose((8, 0, 0))


def test_explode_rendered_3d_dimension_missing_text_midpoint():
    doc = ezdxf.new("R2000", setup=True)
    block = doc.blocks.new_anonymous_block()
    dim = _add_3d_linear_dimension(block)
    dim.dxf.discard("text_midpoint")
    assert dim.dxf.hasattr("text_midpoint") is False

    vcopy = dim.copy()
    assert vcopy.virtual_block_content is not None
    expected_points = _dim_points(vcopy)
    assert len(expected_points) == 5

    blockref = doc.modelspace().add_blockref(block.name, (0, 0))
    exploded = blockref.explode().query("DIMENSION").first
    assert exploded.dxf.hasattr("geometry") is True
    points = _dim_points(exploded)
    assert len(points) == 5
    for expected, actual in zip(expected_points, points):
        assert actual.isclose(expected)


def test_explode_rendered_dimension_preserves_geometry_block():
    doc = ezdxf.new("R2000", setup=True)
    block = doc.blocks.new_anonymous_block()
    dimline = block.add_linear_dim(base=(3, 2), p1=(0, 0), p2=(3, 0))
    dimline.render()
    dim = dimline.dimension
    orig_block = dim.get_geometry_block()
    orig_count = len(orig_block)
    mtext = next(e for e in orig_block if e.dxftype() == "MTEXT")
    mtext.dxf.char_height = 330.0

    blockref = doc.modelspace().add_blockref(block.name, (0, 0))
    exploded = blockref.explode().query("DIMENSION").first
    exploded_block = exploded.get_geometry_block()
    assert len(exploded_block) == orig_count
    exploded_mtext = next(e for e in exploded_block if e.dxftype() == "MTEXT")
    assert math.isclose(exploded_mtext.dxf.char_height, 330.0)


@pytest.mark.parametrize(
    "m",
    [
        Matrix44.scale(-1, 1, 1),
        Matrix44.axis_rotate((1, 2, 3), math.radians(50)),
    ],
    ids=["mirror", "3d-rotation"],
)
def test_add_transformed_virtual_dimension_copy_to_layout(dxf2000, m):
    # The geometry block content has to be located in the OCS of the new
    # DIMENSION entity.
    msp = dxf2000.modelspace()
    original = add_linear_dimension(dxf2000)
    expected_points = list(m.transform_vertices(_dim_points(original)))

    vcopy = original.copy()
    vcopy.transform(m)
    msp.add_entity(vcopy)
    assert vcopy.dxf.extrusion.isclose(Z_AXIS) is False

    points = _dim_points(vcopy)
    assert len(points) == len(expected_points) == 5
    for e, p in zip(expected_points, points):
        assert p.isclose(e)


def test_supports_virtual_entities_protocol(dxf2000):
    dimline = add_linear_dimension(dxf2000)
    assert isinstance(dimline, SupportsVirtualEntities) is True
    assert len(query_virtual_entities(dimline)) > 0


def test_dimstyle_override(dxf2000):
    msp = dxf2000.modelspace()
    dimstyle = msp.add_linear_dim(
        base=(3, 2, 0),
        p1=(0, 0, 0),
        p2=(3, 0, 0),
        dxfattribs={
            "dimstyle": "EZDXF",
        },
    )
    dimline = dimstyle.dimension
    assert dimline.dxf.dimstyle == "EZDXF"
    if "TEST" not in dxf2000.styles:  # text style must exists
        dxf2000.styles.new("TEST")

    preset = {
        "dimtxsty": "TEST",
        "dimexe": 0.777,
    }
    dimstyle.update(preset)
    assert dimstyle["dimtxsty"] == "TEST"
    assert dimstyle["dimexe"] == 0.777

    assert dimstyle["invalid"] is None
    dimstyle.update({"invalid": 7})
    # ezdxf 0.10 and later uses internally only resource names not handles for dim style attributes
    # unknown attributes are ignored
    dstyle_orig = dimstyle.get_dstyle_dict()
    assert len(dstyle_orig) == 0

    dimstyle.commit()
    # ezdxf 0.10 and later uses internally only resource names not handles for dim style attributes
    dstyle = dimstyle.get_dstyle_dict()

    assert dstyle["dimexe"] == 0.777

    # handle attributes not available, just stored transparent in XDATA
    assert "dimtxsty_handle" not in dstyle

    assert dstyle["dimtxsty"] == "TEST"


def test_linetype_override_R2000(dxf2000):
    msp = dxf2000.modelspace()
    preset = {
        "dimltype": "DOT",
        "dimltex1": "DOT2",
        "dimltex2": "DOTX2",
    }
    dimstyle = msp.add_linear_dim(
        base=(3, 2, 0),
        p1=(0, 0, 0),
        p2=(3, 0, 0),
        dimstyle="EZDXF",
        override=preset,
    )
    assert dimstyle["dimltype"] == "DOT"
    assert dimstyle["dimltex1"] == "DOT2"
    assert dimstyle["dimltex2"] == "DOTX2"

    dimstyle.commit()
    # ezdxf 0.10 and later uses internally only resource names not handles for dim style attributes
    dstyle = dimstyle.get_dstyle_dict()

    # handle attributes not available, just stored transparent in XDATA
    assert "dimltype_handle" not in dstyle
    assert "dimltex1_handle" not in dstyle
    assert "dimltex2_handle" not in dstyle

    # line type not supported by DXF R2000
    assert "dimltype" not in dstyle
    assert "dimltex1" not in dstyle
    assert "dimltex2" not in dstyle


def test_linetype_override_R2007(dxf2007):
    msp = dxf2007.modelspace()
    preset = {
        "dimltype": "DOT",
        "dimltex1": "DOT2",
        "dimltex2": "DOTX2",
    }
    dimstyle = msp.add_linear_dim(
        base=(3, 2, 0),
        p1=(0, 0, 0),
        p2=(3, 0, 0),
        dimstyle="EZDXF",
        override=preset,
    )
    assert dimstyle["dimltype"] == "DOT"
    assert dimstyle["dimltex1"] == "DOT2"
    assert dimstyle["dimltex2"] == "DOTX2"

    dimstyle.commit()
    # ezdxf 0.10 and later uses internally only resource names not handles for dim style attributes
    dstyle = dimstyle.get_dstyle_dict()

    # handle attributes not available, just stored transparent in XDATA
    assert "dimltype_handle" not in dstyle
    assert "dimltex1_handle" not in dstyle
    assert "dimltex2_handle" not in dstyle

    assert dstyle["dimltype"] == "DOT"
    assert dstyle["dimltex1"] == "DOT2"
    assert dstyle["dimltex2"] == "DOTX2"


def test_dimstyle_override_arrows(dxf2000):
    msp = dxf2000.modelspace()
    arrows = ezdxf.ARROWS
    blocks = dxf2000.blocks

    arrows.create_block(blocks, arrows.dot_blank)
    arrows.create_block(blocks, arrows.box)
    arrows.create_block(blocks, arrows.closed)
    arrows.create_block(blocks, arrows.closed_filled)

    preset = {
        "dimblk": arrows.dot_blank,
        "dimblk1": arrows.box,
        "dimblk2": arrows.closed,
        "dimldrblk": arrows.closed_filled,  # virtual attribute
    }
    dimstyle = msp.add_linear_dim(
        base=(3, 2, 0),
        p1=(0, 0, 0),
        p2=(3, 0, 0),
        dimstyle="EZDXF",
        override=preset,
    )
    # still as block names stored
    assert dimstyle["dimblk"] == arrows.dot_blank
    assert dimstyle["dimblk1"] == arrows.box
    assert dimstyle["dimblk2"] == arrows.closed
    assert dimstyle["dimldrblk"] == arrows.closed_filled

    dstyle_orig = dimstyle.get_dstyle_dict()
    assert len(dstyle_orig) == 0

    dimstyle.commit()
    # ezdxf 0.10 and later uses internally only resource names not handles for dim style attributes
    dstyle = dimstyle.get_dstyle_dict()

    # handle attributes not available, just stored transparent in XDATA
    assert "dimblk_handle" not in dstyle
    assert "dimblk1_handle" not in dstyle
    assert "dimblk2_handle" not in dstyle
    assert "dimldrblk_handle" not in dstyle

    assert dstyle["dimblk"] == arrows.dot_blank
    assert dstyle["dimblk1"] == arrows.box
    assert dstyle["dimblk2"] == arrows.closed
    assert dstyle["dimldrblk"] == ""  # special handle for closed filled

    dimstyle.set_arrows(
        blk=arrows.closed,
        blk1=arrows.dot_blank,
        blk2=arrows.box,
        ldrblk=arrows.dot_small,
    )
    assert dimstyle["dimblk"] == arrows.closed
    assert dimstyle["dimblk1"] == arrows.dot_blank
    assert dimstyle["dimblk2"] == arrows.box
    assert dimstyle["dimldrblk"] == arrows.dot_small

    dimstyle.commit()
    # ezdxf 0.10 and later uses internally only resource names not handles for dim style attributes
    dstyle = dimstyle.get_dstyle_dict()
    assert dstyle["dimblk"] == arrows.closed
    assert dstyle["dimblk1"] == arrows.dot_blank
    assert dstyle["dimblk2"] == arrows.box
    # create acad arrows on demand
    assert dstyle["dimldrblk"] == arrows.dot_small


def test_export_extrusion_of_mirrored_dimension_copy_to_dxf_r12():
    import io

    doc = ezdxf.new("R12", setup=True)
    msp = doc.modelspace()
    dimline = msp.add_linear_dim(base=(3, 2), p1=(0, 0), p2=(3, 0))
    dimline.render()
    vcopy = dimline.dimension.copy()
    vcopy.transform(Matrix44.scale(-1, 1, 1))
    msp.add_entity(vcopy)
    expected_points = _dim_points(vcopy)

    stream = io.StringIO()
    doc.write(stream)
    doc2 = ezdxf.read(io.StringIO(stream.getvalue()))
    loaded = doc2.entitydb[vcopy.dxf.handle]
    assert loaded.dxf.extrusion.isclose((0, 0, -1))
    for e, p in zip(expected_points, _dim_points(loaded)):
        assert p.isclose(e)


@pytest.mark.parametrize(
    "m",
    [
        Matrix44.scale(-1, 1, 1),
        Matrix44.x_rotate(math.radians(180)),
        Matrix44.axis_rotate((1, 2, 3), math.radians(50)),
    ],
    ids=["mirror", "x-rotation", "3d-rotation"],
)
@pytest.mark.parametrize("is_3d", [False, True], ids=["2d", "3d"])
def test_transform_dimension_with_geometry_block(dxf2000, m, is_3d):
    # The content of the geometry block is located in the OCS of the DIMENSION
    # entity and has to be transformed from the old OCS into the new OCS.
    msp = dxf2000.modelspace()
    if is_3d:
        dimension = _add_3d_linear_dimension(msp)
    else:
        dimension = add_linear_dimension(dxf2000)
    expected_points = list(m.transform_vertices(_dim_points(dimension)))

    dimension.transform(m)
    points = _dim_points(dimension)
    assert len(points) == len(expected_points) == 5
    for e, p in zip(expected_points, points):
        assert p.isclose(e)


def test_transform_bound_dimension_copy_back_and_forth(dxf2000):
    msp = dxf2000.modelspace()
    original = add_linear_dimension(dxf2000)
    expected_points = _dim_points(original)

    vcopy = original.copy()
    vcopy.transform(Matrix44.x_rotate(math.radians(90)))
    msp.add_entity(vcopy)
    vcopy.transform(Matrix44.x_rotate(math.radians(-90)))

    points = _dim_points(vcopy)
    assert len(points) == len(expected_points) == 5
    for e, p in zip(expected_points, points):
        assert p.isclose(e)


def test_non_uniform_scaling_does_not_change_the_dimension(dxf2000):
    from ezdxf.math.transformtools import NonUniformScalingError

    dimension = _add_3d_linear_dimension(dxf2000.modelspace())
    attribs = dimension.dxfattribs()
    points = _dim_points(dimension)
    with pytest.raises(NonUniformScalingError):
        dimension.transform(Matrix44.scale(1, 1, 2))
    assert dimension.dxfattribs() == attribs
    for e, p in zip(points, _dim_points(dimension)):
        assert p.isclose(e)
