#  Copyright (c) 2023-2026, Manfred Moitzi
#  License: MIT License

import pytest
import math
import logging
import struct
from io import StringIO
from pathlib import Path

import ezdxf
from ezdxf.addons import r12export
from ezdxf import const, entities as ents
from ezdxf.proxygraphic import ProxyGraphicTypes
from ezdxf.render import forms
from ezdxf.tools.text import MTextEditor
from ezdxf.math import Vec2

DATA_DIR = Path(__file__).parent / "data"

DXFATTRIBS = {
    "layer": "EZDXF",
    "color": 144,
}


def test_export_empty_doc():
    doc = ezdxf.new("R2018")
    doc_r12 = r12export.convert(doc)
    assert doc_r12.dxfversion == ezdxf.DXF12


def test_export_dxf_primitives():
    doc = ezdxf.new("R2018")
    msp = doc.modelspace()
    msp.add_point((0, 0))
    msp.add_text("MyText")
    msp.add_line((0, 0), (1, 0))
    msp.add_circle((0, 0), radius=1)
    msp.add_arc((0, 0), radius=1, start_angle=30, end_angle=150)

    doc_r12 = r12export.convert(doc)
    assert len(doc_r12.modelspace()) == len(msp)


def test_export_lwpolyline_as_polyline():
    points = [(0, 0), (1, 0, 0.7), (2, 0), (2, 2)]
    doc = ezdxf.new("R2018")
    msp = doc.modelspace()
    msp.add_lwpolyline(points, format="xyb", dxfattribs=DXFATTRIBS)

    doc_r12 = r12export.convert(doc)
    polyline: ents.Polyline = doc_r12.modelspace()[0]
    assert isinstance(polyline, ents.Polyline)
    assert polyline.is_2d_polyline is True
    assert len(polyline.vertices) == 4
    assert polyline.vertices[1].dxf.bulge == 0.7
    assert polyline.dxf.layer == "EZDXF"
    assert polyline.dxf.color == 144


@pytest.mark.parametrize("width, expected", [(4, (4, 4)), (0, (1, 3))])
def test_export_lwpolyline_segment_widths(width, expected):
    doc = ezdxf.new("R2018")
    lwpolyline = doc.modelspace().add_lwpolyline([(0, 0, 1, 3, 0.5), (10, 0)])
    lwpolyline.dxf.const_width = width

    doc_r12 = r12export.convert(doc)
    polyline: ents.Polyline = doc_r12.modelspace()[0]
    vertex = polyline.vertices[0].dxf
    assert vertex.bulge == 0.5
    assert (
        vertex.get("start_width", polyline.dxf.default_start_width),
        vertex.get("end_width", polyline.dxf.default_end_width),
    ) == expected


def test_export_lwpolyline_preserves_elevation():
    doc = ezdxf.new("R2018")
    doc.modelspace().add_lwpolyline(
        [(0, 0), (5, 0), (5, 5)], close=True, dxfattribs={"elevation": 12.5}
    )

    doc_r12 = r12export.convert(doc)
    polyline: ents.Polyline = doc_r12.modelspace()[0]
    assert list(polyline.points_in_wcs()) == [(0, 0, 12.5), (5, 0, 12.5), (5, 5, 12.5)]


@pytest.mark.parametrize("thickness", [3.0, -3.0])
def test_export_lwpolyline_preserves_thickness(thickness):
    doc = ezdxf.new("R2018")
    doc.modelspace().add_lwpolyline(
        [(0, 0), (5, 0), (5, 5)], dxfattribs={"thickness": thickness}
    )

    doc_r12 = r12export.convert(doc)
    polyline: ents.Polyline = doc_r12.modelspace()[0]
    assert polyline.dxf.thickness == thickness


@pytest.mark.parametrize("close", [True, False])
def test_export_lwpolyline_preserves_linetype_generation(close):
    doc = ezdxf.new("R2018")
    lwpolyline = doc.modelspace().add_lwpolyline(
        [(0, 0), (5, 0), (5, 5)],
        dxfattribs={"flags": const.LWPOLYLINE_PLINEGEN},
    )
    lwpolyline.closed = close

    doc_r12 = r12export.convert(doc)
    polyline: ents.Polyline = doc_r12.modelspace()[0]
    assert polyline.get_flag_state(polyline.GENERATE_LINETYPE_PATTERN) is True
    assert polyline.is_closed is close


def test_export_mesh_as_polyface_mesh():
    doc = ezdxf.new("R2018")
    msp = doc.modelspace()
    cube = forms.cube()
    cube.render_mesh(msp, dxfattribs=DXFATTRIBS)

    doc_r12 = r12export.convert(doc)
    polyface: ents.Polyface = doc_r12.modelspace()[0]
    assert isinstance(polyface, ents.Polyface)
    assert polyface.is_poly_face_mesh is True
    assert polyface.dxf.layer == "EZDXF"
    assert polyface.dxf.color == 144


def test_export_mesh_followed_by_another_entity():
    doc = ezdxf.new("R2018")
    msp = doc.modelspace()
    forms.cube().render_mesh(msp)
    msp.add_line((0, 0), (1, 0))

    # The POLYLINE entity requires a SEQEND entity, otherwise the LINE entity
    # follows the VERTEX entities and the DXF file is invalid.
    doc_r12 = r12export.convert(doc)
    assert [e.dxftype() for e in doc_r12.modelspace()] == ["POLYLINE", "LINE"]


def test_export_ellipse_as_3d_polyline():
    doc = ezdxf.new("R2018")
    msp = doc.modelspace()
    msp.add_ellipse(
        (0, 0), (3, 0), 0.5, start_param=0, end_param=math.pi, dxfattribs=DXFATTRIBS
    )

    doc_r12 = r12export.convert(doc)
    polyline: ents.Polyline = doc_r12.modelspace()[0]
    assert isinstance(polyline, ents.Polyline)
    assert polyline.is_3d_polyline is True
    assert len(polyline.vertices) > 10
    assert polyline.dxf.layer == "EZDXF"
    assert polyline.dxf.color == 144


def test_export_spline_as_3d_polyline():
    doc = ezdxf.new("R2018")
    msp = doc.modelspace()
    msp.add_spline(fit_points=[(0, 0, 0), (2, 1, 1), (3, 5, -1)], dxfattribs=DXFATTRIBS)

    doc_r12 = r12export.convert(doc)
    polyline: ents.Polyline = doc_r12.modelspace()[0]
    assert isinstance(polyline, ents.Polyline)
    assert polyline.is_3d_polyline is True
    assert len(polyline.vertices) > 10
    assert polyline.dxf.layer == "EZDXF"
    assert polyline.dxf.color == 144


def test_export_helix_as_3d_polyline():
    doc = ezdxf.new("R2018")
    msp = doc.modelspace()
    msp.add_helix(radius=2, pitch=1, turns=3, dxfattribs=DXFATTRIBS)

    doc_r12 = r12export.convert(doc)
    assert len(doc_r12.modelspace()) == 1
    polyline: ents.Polyline = doc_r12.modelspace()[0]
    assert isinstance(polyline, ents.Polyline)
    assert polyline.is_3d_polyline is True
    assert polyline.dxf.layer == "EZDXF"
    assert polyline.dxf.color == 144

    points = list(polyline.points())
    assert points[0].isclose((2, 0, 0))
    assert points[-1].isclose((2, 0, 3))
    assert all(math.hypot(p.x, p.y) == pytest.approx(2, abs=0.02) for p in points)


def test_export_proxy_graphic():
    from ezdxf.lldxf.tags import Tags
    from ezdxf.proxygraphic import load_proxy_graphic

    doc = ezdxf.new("R2018")
    msp = doc.modelspace()
    proxy_entity = ents.ACADProxyEntity.new()
    proxy_entity.proxy_graphic = load_proxy_graphic(Tags.from_text(DATA))
    msp.add_entity(proxy_entity)

    doc_r12 = r12export.convert(doc)
    assert len(doc_r12.modelspace()) == 9


def proxy_graphic_mesh() -> bytes:
    data = struct.pack("<2L", 2, 2)  # rows, columns
    data += struct.pack("<12d", 0, 0, 0, 1, 0, 0, 0, 1, 0, 1, 1, 0)
    data += struct.pack("<3L", 0, 0, 0)  # edge-, face- and vertex traits
    return struct.pack("<2L", len(data) + 8, ProxyGraphicTypes.MESH) + data


def proxy_graphic_shell() -> bytes:
    data = struct.pack("<L", 3)  # vertex count
    data += struct.pack("<9d", 0, 0, 0, 1, 0, 0, 0, 1, 0)
    data += struct.pack("<L", 4)  # face entry count
    data += struct.pack("<l3L", 3, 0, 1, 2)
    data += struct.pack("<3L", 0, 0, 0)  # edge-, face- and vertex traits
    return struct.pack("<2L", len(data) + 8, ProxyGraphicTypes.SHELL) + data


@pytest.mark.parametrize("func", [proxy_graphic_mesh, proxy_graphic_shell])
def test_export_proxy_graphic_meshes_followed_by_another_entity(func):
    command = func()
    doc = ezdxf.new("R2018")
    msp = doc.modelspace()
    proxy_entity = ents.ACADProxyEntity.new()
    proxy_entity.proxy_graphic = struct.pack("<2L", len(command) + 8, 1) + command
    msp.add_entity(proxy_entity)
    msp.add_line((0, 0), (1, 0))

    doc_r12 = r12export.convert(doc)
    assert [e.dxftype() for e in doc_r12.modelspace()] == ["POLYLINE", "LINE"]


def test_export_mtext():
    doc = ezdxf.new("R2018")
    msp = doc.modelspace()
    editor = MTextEditor()
    editor.append("LINE0\n")
    editor.font("Open Sans")
    editor.append("LINE1")
    msp.add_mtext(editor.text, dxfattribs=DXFATTRIBS)

    doc_r12 = r12export.convert(doc)
    text0, text1 = doc_r12.modelspace()

    assert text0.dxf.text == "LINE0"
    assert text1.dxf.text == "LINE1"
    assert doc_r12.styles.has_entry("MTXPL_OPEN_SANS")
    assert doc_r12.styles.has_entry(
        "MTXPL_DEJAVU_SANS_CONDENSED"
    )  # default font for TXT


def test_export_virtual_entities():
    doc = ezdxf.new(setup=True)
    mleaderstyle = doc.mleader_styles.duplicate_entry("Standard", "EZDXF")
    mleaderstyle.set_mtext_style("OpenSans")
    msp = doc.modelspace()
    ml_builder = msp.add_multileader_mtext("EZDXF")
    ml_builder.quick_leader(
        "Line1\nLine2",
        target=Vec2(40, 15),
        segment1=Vec2.from_deg_angle(45, 14),
    )
    doc_r12 = r12export.convert(doc)
    assert len(doc_r12.modelspace()) == 5


@pytest.mark.parametrize("skip_invisible", [False, True])
def test_skip_invisible_entities(skip_invisible):
    # DXF R12 does not support the invisible flag
    doc = ezdxf.new()
    blk = doc.blocks.new("STATES")
    doc.modelspace().add_blockref("STATES", (0, 0))
    for layout in (doc.modelspace(), doc.paperspace(), blk):
        for invisible in (0, 1):
            attribs = {"invisible": invisible, "layer": f"INVISIBLE_{invisible}"}
            layout.add_line((0, 0), (1, 0), dxfattribs=attribs)
            layout.add_lwpolyline([(0, 0), (1, 0)], dxfattribs=attribs)
            layout.add_mtext("TEXT", dxfattribs=attribs)

    doc_r12 = r12export.convert(doc, skip_invisible=skip_invisible)
    for layout in (
        doc_r12.modelspace(),
        doc_r12.paperspace(),
        doc_r12.blocks.get("STATES"),
    ):
        assert len(layout.query('*[layer=="INVISIBLE_0"]')) == 3
        count = 0 if skip_invisible else 3
        assert len(layout.query('*[layer=="INVISIBLE_1"]')) == count


def test_skip_invisible_entities_is_off_by_default(tmp_path):
    doc = ezdxf.new()
    doc.modelspace().add_line((0, 0), (1, 0), dxfattribs={"invisible": 1})
    assert len(r12export.convert(doc).modelspace()) == 1

    filepath = tmp_path / "r12.dxf"
    r12export.saveas(doc, filepath)
    assert len(ezdxf.readfile(filepath).modelspace()) == 1
    r12export.saveas(doc, filepath, skip_invisible=True)
    assert len(ezdxf.readfile(filepath).modelspace()) == 0


@pytest.mark.parametrize("invisible", [0, 1])
def test_is_invisible_supports_tag_storage(invisible):
    # stored as DXFTagStorage
    entity = ents.DXFTagStorage.from_text(
        f"0\nUNKNOWN\n5\nFF\n330\n0\n100\nAcDbEntity\n8\n0\n60\n{invisible}\n"
    )
    assert r12export._is_invisible(entity) is bool(invisible)


def test_skip_invisible_entities_of_r12_document():
    doc = ezdxf.new("R12")
    doc.modelspace().add_line((0, 0), (1, 0), dxfattribs={"invisible": 1})
    assert len(r12export.convert(doc).modelspace()) == 1
    assert len(r12export.convert(doc, skip_invisible=True).modelspace()) == 0


def test_skip_invisible_insert_with_attribs():
    doc = ezdxf.new()
    doc.blocks.new("BLK")
    insert = doc.modelspace().add_blockref("BLK", (0, 0), dxfattribs={"invisible": 1})
    insert.add_attrib("TAG", "TEXT", (0, 0))
    msp = r12export.convert(doc).modelspace()
    assert len(msp.query("INSERT").first.attribs) == 1
    assert len(r12export.convert(doc, skip_invisible=True).modelspace()) == 0


def test_invisible_attribs_of_visible_insert_are_exported():
    doc = ezdxf.new()
    doc.blocks.new("BLK")
    insert = doc.modelspace().add_blockref("BLK", (0, 0))
    insert.add_attrib("GROUP_CODE_60", "TEXT", (0, 0)).dxf.invisible = 1
    insert.add_attrib("GROUP_CODE_70", "TEXT", (0, 0)).is_invisible = True

    msp = r12export.convert(doc, skip_invisible=True).modelspace()
    attribs = {a.dxf.tag: a for a in msp.query("INSERT").first.attribs}
    assert attribs["GROUP_CODE_60"].is_invisible is False
    assert attribs["GROUP_CODE_70"].is_invisible is True


def test_skip_invisible_does_not_check_the_layer_state():
    doc = ezdxf.new()
    doc.layers.add("OFF").off()
    doc.layers.add("FROZEN").freeze()
    for layer in ("OFF", "FROZEN"):
        doc.modelspace().add_line((0, 0), (1, 0), dxfattribs={"layer": layer})

    doc_r12 = r12export.convert(doc, skip_invisible=True)
    assert len(doc_r12.modelspace()) == 2
    assert doc_r12.layers.get("OFF").is_off() is True
    assert doc_r12.layers.get("FROZEN").is_frozen() is True


def test_export_hatch_pattern_fill():
    doc = ezdxf.new()
    msp = doc.modelspace()
    hatch = msp.add_hatch()
    hatch.paths.add_polyline_path([(0, 0), (10, 0), (10, 10), (0, 10)])
    hatch.set_pattern_fill("ANSI31", scale=0.5)

    doc_r12 = r12export.convert(doc)
    insert = doc_r12.modelspace()[0]
    block = doc_r12.blocks.get(insert.dxf.name)
    lines = block.query("LINE")
    assert len(lines) > 8


def test_export_mpolygon_outline():
    doc = ezdxf.new()
    polygon = doc.modelspace().add_mpolygon()
    polygon.paths.add_polyline_path([(0, 0), (4, 0), (0, 2)])

    doc_r12 = r12export.convert(doc)
    insert = doc_r12.modelspace()[0]
    (outline,) = insert.virtual_entities()
    assert list(outline.points_in_wcs()) == [
        (0, 0, 0),
        (4, 0, 0),
        (0, 2, 0),
        (0, 0, 0),
    ]


def test_export_mpolygon_offset_with_solid_fill():
    doc = ezdxf.new()
    polygon = doc.modelspace().add_mpolygon(
        fill_color=5,
        dxfattribs={
            "offset_vector": (10, 20),
            "elevation": (0, 0, 3),
            "extrusion": (0, 1, 0),
        },
    )
    polygon.paths.add_polyline_path([(0, 0), (4, 0), (0, 2)])

    doc_r12 = r12export.convert(doc)
    insert = doc_r12.modelspace()[0]
    outline, fill = insert.virtual_entities()
    points = [(-10, 3, 20), (-14, 3, 20), (-10, 3, 22)]
    assert list(outline.points_in_wcs()) == points + points[:1]
    assert sorted(tuple(p) for p in fill.wcs_vertices()) == sorted(points)


def test_export_mpolygon_offset_with_pattern_fill():
    doc = ezdxf.new()
    polygon = doc.modelspace().add_mpolygon(dxfattribs={"offset_vector": (10, 20)})
    polygon.paths.add_polyline_path([(0, 0), (4, 0), (4, 2), (0, 2)])
    polygon.set_pattern_fill("USER", definition=[(0, (0, 0.5), (0, 5), [])])

    doc_r12 = r12export.convert(doc)
    insert = doc_r12.modelspace()[0]
    outline, line = insert.virtual_entities()
    assert list(outline.points_in_wcs()) == [
        (10, 20, 0),
        (14, 20, 0),
        (14, 22, 0),
        (10, 22, 0),
        (10, 20, 0),
    ]
    assert tuple(line.dxf.start) == pytest.approx((10, 20.5, 0), abs=0.01)
    assert tuple(line.dxf.end) == pytest.approx((14, 20.5, 0), abs=0.01)


def test_export_modelspace_entities_stay_in_modelspace():
    doc = ezdxf.new("R2018")
    msp = doc.modelspace()
    msp.add_line((0, 0), (1, 0))
    msp.add_lwpolyline([(0, 0), (5, 0), (5, 5)], close=True)

    doc_r12 = r12export.convert(doc)
    assert len(doc_r12.paperspace()) == 0
    assert len(doc_r12.modelspace()) == 2


def test_export_paperspace_entities_stay_in_paperspace():
    doc = ezdxf.new("R2018")
    psp = doc.paperspace()
    psp.add_line((0, 0), (1, 0))
    psp.add_lwpolyline([(0, 0), (5, 0), (5, 5)], close=True)
    psp.add_spline([(0, 0), (1, 2), (3, 0), (5, 3)])
    psp.add_ellipse((0, 0), major_axis=(3, 0), ratio=0.5)
    psp.add_hatch(color=2).paths.add_polyline_path(
        [(0, 0), (5, 0), (5, 5)], is_closed=True
    )
    psp.add_mtext("Paperspace")  # single word: explodes into exactly one TEXT

    doc_r12 = r12export.convert(doc)
    # converted entities (POLYLINE, INSERT) and exploded MTEXT must stay in paperspace
    assert len(doc_r12.modelspace()) == 0
    assert len(doc_r12.paperspace()) == 6
    assert all(entity.dxf.get("paperspace", 0) == 1 for entity in doc_r12.paperspace())


def test_export_mixed_layouts_keep_entity_counts():
    doc = ezdxf.new("R2018")
    msp = doc.modelspace()
    msp.add_line((0, 0), (1, 0))
    msp.add_lwpolyline([(0, 0), (5, 0), (5, 5)], close=True)
    psp = doc.paperspace()
    psp.add_lwpolyline([(0, 0), (5, 0), (5, 5)], close=True)
    psp.add_spline([(0, 0), (1, 2), (3, 0), (5, 3)])

    doc_r12 = r12export.convert(doc)
    assert len(doc_r12.modelspace()) == 2
    assert len(doc_r12.paperspace()) == 2


def test_export_paperspace_hatch_block_content_is_not_paperspace():
    doc = ezdxf.new("R2018")
    hatch = doc.paperspace().add_hatch(color=2)
    hatch.paths.add_polyline_path([(0, 0), (5, 0), (5, 5)], is_closed=True)

    doc_r12 = r12export.convert(doc)
    insert = doc_r12.paperspace()[0]
    assert isinstance(insert, ents.Insert)
    block = doc_r12.blocks.get(insert.dxf.name)
    assert len(block) > 0
    # block content is not paperspace geometry and must not carry group code 67
    assert all(entity.dxf.get("paperspace", 0) == 0 for entity in block)


def test_export_does_not_modify_source_document():
    doc = ezdxf.new("R2018", setup=True)
    msp = doc.modelspace()
    msp.add_line((0, 0), (1, 0))
    psp = doc.paperspace()
    psp.add_lwpolyline([(0, 0), (5, 0), (5, 5)], close=True)
    psp.add_mtext("Paperspace Text")
    styles_table = doc.tables.styles
    msp_handles = [entity.dxf.handle for entity in msp]
    psp_handles = [entity.dxf.handle for entity in psp]

    r12export.convert(doc)

    assert doc.tables.styles is styles_table
    assert [entity.dxf.handle for entity in msp] == msp_handles
    assert [entity.dxf.handle for entity in psp] == psp_handles
    assert all(entity.dxf.get("paperspace", 0) == 1 for entity in psp)


def test_export_tables_restores_styles_after_error(monkeypatch):
    doc = ezdxf.new("R2018", setup=True)
    styles_table = doc.tables.styles
    style = doc.styles.get("OpenSans")

    def raise_error(tagwriter):
        raise RuntimeError("style export failed")

    monkeypatch.setattr(style, "export_dxf", raise_error)
    exporter = r12export.R12Exporter(doc)

    with pytest.raises(RuntimeError):
        exporter.export_tables_to_string()

    # the source document must survive a failed table export unchanged
    assert doc.tables.styles is styles_table
    assert doc.tables.styles.has_entry("OpenSans")
    assert exporter.tagwriter.skip_xdata is False


def test_to_string_is_idempotent():
    doc = ezdxf.new("R2018")
    doc.paperspace().add_mtext("Paperspace Text")
    doc.modelspace().add_hatch(color=1).paths.add_polyline_path(
        [(0, 0), (5, 0), (5, 5)], is_closed=True
    )
    exporter = r12export.R12Exporter(doc)

    assert exporter.to_string() == exporter.to_string()
    assert exporter.to_string() == r12export.R12Exporter(doc).to_string()


def test_export_dimblk_names_are_translated():
    doc = ezdxf.new("R2018")
    doc.blocks.new("arrow head")
    dimstyle = doc.dimstyles.new("MyDimStyle")
    dimstyle.dxf.dimblk = "arrow head"
    dimstyle.dxf.dimblk1 = "arrow head"
    dimstyle.dxf.dimblk2 = ""
    doc.header["$DIMBLK"] = "arrow head"
    doc.header["$DIMBLK1"] = "arrow head"
    doc.header["$DIMBLK2"] = ""

    doc_r12 = r12export.convert(doc)
    block_names = {name.upper() for name in doc_r12.blocks.block_names()}
    assert "ARROW_HEAD" in block_names

    dimstyle_r12 = doc_r12.dimstyles.get("MyDimStyle")
    assert dimstyle_r12.dxf.dimblk == "ARROW_HEAD"
    assert dimstyle_r12.dxf.dimblk1 == "ARROW_HEAD"
    assert dimstyle_r12.dxf.dimblk2 == ""
    assert doc_r12.header["$DIMBLK"] == "ARROW_HEAD"
    assert doc_r12.header["$DIMBLK1"] == "ARROW_HEAD"
    assert doc_r12.header["$DIMBLK2"] == ""

    # the source document keeps the original block references
    assert dimstyle.dxf.dimblk == "arrow head"
    assert doc.header["$DIMBLK"] == "arrow head"


def test_export_hatch_rendered_empty_logs_warning(caplog):
    doc = ezdxf.new("R2018")
    hatch = doc.modelspace().add_hatch()
    # a zero area path renders no pattern lines at all
    hatch.paths.add_polyline_path([(0, 0), (1, 1)], is_closed=True)
    hatch.set_pattern_fill("ANSI31", scale=0.5)

    with caplog.at_level(logging.WARNING, logger="ezdxf"):
        r12export.convert(doc)

    assert "rendered empty" in caplog.text


def test_export_acad_table_without_rendering_block(monkeypatch, caplog):
    doc = ezdxf.readfile(DATA_DIR / "acad_table_with_blk_ref.dxf")
    table = doc.modelspace().query("ACAD_TABLE").first
    # a table without a pre-rendered "*T" block can not be exported
    monkeypatch.setattr(table, "get_block_name", lambda: "MY_TABLE")

    with caplog.at_level(logging.DEBUG, logger="ezdxf"):
        doc_r12 = r12export.convert(doc)

    assert "missing rendering block" in caplog.text
    assert len(doc_r12.modelspace().query("INSERT")) == 0


def test_disable_exporter():
    doc = ezdxf.new("R2018")
    doc.modelspace().add_lwpolyline([(0, 0), (5, 0), (5, 5)], close=True)
    exporter = r12export.R12Exporter(doc)
    exporter.disable_exporter("LWPOLYLINE")
    exporter.disable_exporter("NOT_DEFINED")  # must not raise

    doc_r12 = ezdxf.read(StringIO(exporter.to_string()))
    assert len(doc_r12.modelspace()) == 0


DATA = """160
968
310
C80300000D000000540000002000000002000000033E695D8B227240B00D3CF1FB7B5540000000000000000082C85BAC2FDE7240FB1040429FB05740000000000000000000000000000000000000000000000000000000000000F03F5400000020000000020000004AF9442AE7FA60405A2D686189715A4000000000000000
310
00C0DC003571AE5F40043422DDA4515D40000000000000000000000000000000000000000000000000000000000000F03F64000000040000001EA72DF9806A69402CE3B4E7B59D34400000000000000000770FBC9D50855E4000000000000000000000000000000000000000000000F03FB634003D352CE93FB1DDE561C5C1
310
E33F00000000000000000418DC3967E1F83F000000000C0000001200000000000000D0000000260000001F8BC5F8B8B46A40197732241FF06140000000000000000000000000000000000000000000000000000000000000F03F0943D77B25BDEF3F417457E0C451C0BF00000000000000003100370032002C003400320000
310
00000006000000010000000000000000000440000000000000F03F0000000000000000000000000000F03F00000000000000000000000000000000000000000000000000000000000000000000000041007200690061006C00000061007200690061006C002E007400740066000000000000000C00000012000000FF7F0000
310
6400000004000000813C33FBB3606A400278BF21B8F4614000000000000000009AEFA7C64B37034000000000000000000000000000000000000000000000F03F0943D77B25BDEF3F437457E0C451C0BF0000000000000000182D4454FB210940000000000C00000010000000010000000C0000001700000000000000540000
310
0020000000020000001EA72DF9806A69402CE3B4E7B59D344000000000000000001EA72DF9806A69402CE3B4E7B59D3440000000000000000000000000000000000000000000000000000000000000F03F540000002000000002000000B296839B8D1A724001000000F06355400000000000000000B296839B8D1A72400100
310
0000F0635540000000000000000000000000000000000000000000000000000000000000F03F540000002000000002000000632D073753076140FFFFFFFF2F525A400000000000000000632D073753076140FFFFFFFF2F525A40000000000000000000000000000000000000000000000000000000000000F03F5400000020
310
000000020000000960E446A3456F405AF2DBF448AB604000000000000000000960E446A3456F405AF2DBF448AB6040000000000000000000000000000000000000000000000000000000000000F03F
"""

if __name__ == "__main__":
    pytest.main([__file__])
