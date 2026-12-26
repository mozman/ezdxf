#  Copyright (c) 2021, Manfred Moitzi
#  License: MIT License

import pytest
import math
import ezdxf
from ezdxf.upright import upright, _flip_deg_angle
from ezdxf import path
from ezdxf.entities import (
    Circle,
    Arc,
    DXFEntity,
    Text,
    Solid,
    Trace,
    Ellipse,
    LWPolyline,
    Hatch,
    MPolygon,
)
from ezdxf.math import Z_AXIS, Matrix44, OCS, OCSTransform, Vec3
from ezdxf.render import hatching


@pytest.mark.parametrize(
    "angle",
    [
        0.0,
        30.0,
        60.0,
        90.0,
        180.0,
        270.0,
        -30.0,
        -60.0,
        -90.0,
        -180.0,
        -270.0,
    ],
)
def test_flip_deg_angle(angle):
    t = OCSTransform.from_ocs(
        OCS(-Z_AXIS),
        OCS(Z_AXIS),
        Matrix44(),
    )
    control_value = t.transform_deg_angle(angle)
    assert _flip_deg_angle(angle) == pytest.approx(control_value)


@pytest.fixture
def circle():
    return Circle.new(
        dxfattribs={"center": (3, 4), "radius": 2.0, "extrusion": (0, 0, -1)}
    )


def test_safety_checks(circle):
    # invalid entities should be ignored silently
    upright(None)  # ignore None values
    upright(DXFEntity())  # ignore invalid DXF entity types
    upright(Text())  # ignore unsupported DXF entity types
    circle.destroy()
    upright(circle)  # ignore destroyed entities
    assert True is True


def test_upright_circle_dxf_attributes(circle):
    upright(circle)
    assert circle.dxf.extrusion.isclose(Z_AXIS)
    assert circle.dxf.center.isclose((-3, 4))
    assert circle.dxf.radius == 2.0


def test_upright_circle_geometry(circle):
    circle.dxf.center = (0, 0)  # required for rotation!
    p0 = path.make_path(circle)
    upright(circle)
    # IMPORTANT: Circle has a different WCS representation as Path object
    # Rotated around the z-axis by 180 degrees AND reversed order, because
    # the start point is always at 0 degrees, determined by the OCS x-axis!
    p1 = path.make_path(circle).transform(Matrix44.z_rotate(math.pi))
    assert path.have_close_control_vertices(p0, p1.reversed())


@pytest.fixture
def arc():
    return Arc.new(
        dxfattribs={
            "center": (3, 4, 5),
            "radius": 2.0,
            "start_angle": 15,
            "end_angle": 75,
            "extrusion": (0, 0, -1),
        }
    )


def test_upright_arc_dxf_attributes(arc):
    upright(arc)
    assert arc.dxf.extrusion.isclose(Z_AXIS)
    assert arc.dxf.center.isclose((-3, 4, -5))
    assert arc.dxf.radius == 2.0
    assert arc.dxf.start_angle == pytest.approx(105.0)
    assert arc.dxf.end_angle == pytest.approx(165.0)


def test_upright_arc_geometry(arc):
    p0 = path.make_path(arc)
    upright(arc)
    # ARC angles are always in counter-clockwise orientation around the
    # extrusion vector, therefore a reversed path vertex order:
    p1 = path.make_path(arc).reversed()
    assert path.have_close_control_vertices(p0, p1)


@pytest.mark.parametrize("cls", [Solid, Trace])
def test_upright_quadrilaterals(cls):
    solid = cls.new(
        dxfattribs={
            "vtx0": (1, 1),
            "vtx1": (2, 1),
            "vtx2": (2, 2),
            "vtx3": (1, 2),
            "extrusion": (0, 0, -1),
        }
    )
    p0 = path.make_path(solid)
    assert len(p0) == 4

    upright(solid)
    assert solid.dxf.extrusion.isclose(Z_AXIS)
    p1 = path.make_path(solid)
    # same vertex order as source entity
    assert path.have_close_control_vertices(p0, p1)


def test_upright_ellipse():
    ellipse = Ellipse.new(
        dxfattribs={
            "center": (5, 5, 5),
            "major_axis": (5, 0, 0),
            "ratio": 0.5,
            "start_param": 0.5,
            "end_param": 1.5,
            "extrusion": (0, 0, -1),
        }
    )
    p0 = path.make_path(ellipse)
    assert p0.has_curves is True

    upright(ellipse)
    assert ellipse.dxf.extrusion.isclose(Z_AXIS)
    p1 = path.make_path(ellipse)
    # has reversed vertex order of source entity:
    assert path.have_close_control_vertices(p0, p1.reversed())


POLYLINE_POINTS = [
    # x, y, s, e, b
    (0, 0, 0, 0, 0),
    (2, 2, 1, 2, -1),
    (4, 0, 2, 1, 1),
    (6, 0, 0, 0, 0),
]


def lwpolyline():
    pline = LWPolyline.new(
        dxfattribs={
            "elevation": 4,
            "extrusion": (0, 0, -1),
        }
    )
    pline.set_points(POLYLINE_POINTS)
    return pline


def polyline2d():
    from ezdxf.layouts import VirtualLayout

    layout = VirtualLayout()
    return layout.add_polyline2d(
        POLYLINE_POINTS,
        format="xyseb",
        dxfattribs={
            "elevation": (0, 0, 4),
            "extrusion": (0, 0, -1),
        },
    )


@pytest.mark.parametrize("factory", [lwpolyline, polyline2d])
def test_upright_polyline(factory):
    polyline = factory()
    p0 = path.make_path(polyline)
    assert p0.has_curves is True

    upright(polyline)
    assert polyline.dxf.extrusion.isclose(Z_AXIS)
    p1 = path.make_path(polyline)
    # vertex order do not change:
    assert path.have_close_control_vertices(p0, p1)


def test_upright_hatch_with_polyline_path():
    hatch = Hatch.new(
        dxfattribs={
            "elevation": (0, 0, 4),
            "extrusion": (0, 0, -1),
        }
    )
    hatch.paths.add_polyline_path([(x, y, b) for x, y, s, e, b in POLYLINE_POINTS])
    p0 = path.make_path(hatch)
    assert p0.has_curves is True

    upright(hatch)
    assert hatch.dxf.extrusion.isclose(Z_AXIS)
    p1 = path.make_path(hatch)
    assert path.have_close_control_vertices(p0, p1)


def test_upright_hatch_with_edge_path(all_edge_types_hatch):
    hatch = all_edge_types_hatch
    hatch.dxf.elevation = Vec3(0, 0, 4)
    hatch.dxf.extrusion = Vec3(0, 0, -1)
    assert hatch.dxf.extrusion.isclose(-Z_AXIS)

    p0 = path.make_path(hatch)
    assert p0.has_curves is True

    upright(hatch)
    assert hatch.dxf.extrusion.isclose(Z_AXIS)
    p1 = path.make_path(hatch)
    assert path.have_close_control_vertices(p0, p1)


@pytest.mark.parametrize("cls", [Hatch, MPolygon])
@pytest.mark.parametrize("ccw", [True, False])
@pytest.mark.parametrize(
    "start, end", [(30, 200), (300, 45), (-90, 90), (0, 90), (90, 360)]
)
def test_upright_partial_ellipse_edge(cls, ccw, start, end):
    hatch = cls.new(dxfattribs={"extrusion": (0, 0, -1)})
    edge_path = hatch.paths.add_edge_path()
    edge = edge_path.add_ellipse((8, 1), (3, 1), 0.5, start, end, ccw=ccw)
    ocs = hatch.ocs()
    start_point = ocs.to_wcs(Vec3(edge.real_start_point))
    end_point = ocs.to_wcs(Vec3(edge.real_end_point))
    param_span = edge.construction_tool().param_span

    upright(hatch)
    assert Vec3(edge.real_start_point).isclose(start_point, abs_tol=1e-9)
    assert Vec3(edge.real_end_point).isclose(end_point, abs_tol=1e-9)
    assert math.isclose(edge.construction_tool().param_span, param_span)
    assert 0 <= edge.start_angle < 360
    assert 0 <= edge.end_angle < 360


@pytest.mark.parametrize("cls", [Hatch, MPolygon])
@pytest.mark.parametrize(
    "start, end",
    [
        (0, 360),
        (180, 540),
        (90, 450),
        (10, 370),
        # the difference is not exactly 360 as float
        (152.71428571428572, 152.71428571428572 + 360.0),
    ],
)
def test_upright_full_ellipse_edge(cls, start, end):
    hatch = cls.new(dxfattribs={"extrusion": (0, 0, -1)})
    edge_path = hatch.paths.add_edge_path()
    edge = edge_path.add_ellipse((8, 1), (3, 1), 0.5, start, end)

    upright(hatch)
    assert math.isclose(edge.construction_tool().param_span, math.tau)


def rendered_pattern_lines(polygon):
    # The jiggle offset is applied in OCS and would change by flipping the OCS.
    lines = hatching.hatch_entity(polygon, jiggle_origin=False)
    # The start- and end point of a solid line can be swapped.
    return sorted(sorted((s.round(6).xyz, e.round(6).xyz)) for s, e in lines)


@pytest.mark.parametrize("cls", [Hatch, MPolygon])
@pytest.mark.parametrize("name", ["ANSI31", "ANSI33", "BRICK", "AR-CONC"])
@pytest.mark.parametrize("angle", [0, 30, 200])
def test_upright_keeps_the_hatch_pattern(cls, name, angle):
    polygon = cls.new(dxfattribs={"elevation": (0, 0, 4), "extrusion": (0, 0, -1)})
    polygon.set_pattern_fill(name, scale=0.5, angle=angle)
    polygon.paths.add_polyline_path([(1.1, 2.3), (31.7, 3.1), (28.3, 24.9)])
    if cls is MPolygon:
        polygon.dxf.offset_vector = (7, 3)
    before = rendered_pattern_lines(polygon)
    assert len(before) > 0

    upright(polygon)
    after = rendered_pattern_lines(polygon)
    assert len(after) == len(before)
    for (s0, e0), (s1, e1) in zip(before, after):
        assert s1 == pytest.approx(s0, abs=1e-5)
        assert e1 == pytest.approx(e0, abs=1e-5)


def test_upright_mirrors_the_pattern_definition():
    hatch = Hatch.new(dxfattribs={"extrusion": (0, 0, -1), "pattern_angle": 30})
    hatch.set_pattern_definition([(75, (1, 2), (-3, 4), (1, -0.5))])

    upright(hatch)
    line = hatch.pattern.lines[0]
    assert line.angle == pytest.approx(105)
    assert line.base_point.isclose((-1, 2))
    assert line.offset.isclose((3, 4))
    assert line.dash_length_items == [1, -0.5]
    assert hatch.dxf.pattern_angle == pytest.approx(330)


@pytest.mark.parametrize("cls", [Hatch, MPolygon])
@pytest.mark.parametrize("rotation", [0, 30, 90, 200, -30])
def test_upright_keeps_the_gradient_direction(cls, rotation):
    def wcs_direction(entity):
        return entity.ocs().to_wcs(Vec3.from_deg_angle(entity.gradient.rotation))

    polygon = cls.new(dxfattribs={"extrusion": (0, 0, -1)})
    polygon.set_gradient(rotation=rotation)
    before = wcs_direction(polygon)
    upright(polygon)
    assert polygon.dxf.extrusion.isclose(Z_AXIS)
    assert wcs_direction(polygon).isclose(before)


def test_upright_keeps_the_location_of_the_seed_points():
    hatch = Hatch.new(dxfattribs={"extrusion": (0, 0, -1), "elevation": (0, 0, 4)})
    hatch.set_seed_points([(1, 2), (-3, 4)])
    upright(hatch)
    assert hatch.seeds == [(-1, 2), (3, 4)]


def test_upright_mpolygon_offset_vector():
    polygon = MPolygon.new(
        dxfattribs={"extrusion": (0, 0, -1), "offset_vector": (7, 3)}
    )
    upright(polygon)
    assert Vec3(polygon.dxf.offset_vector).isclose((-7, 3))


def test_upright_insert():
    doc = ezdxf.new()
    blk = doc.blocks.new("example")
    blk.add_arc(
        center=(5, 0, 2),
        radius=3,
        start_angle=30,
        end_angle=150,
    )
    blk.add_lwpolyline(POLYLINE_POINTS)
    msp = doc.modelspace()
    blk_ref = msp.add_blockref(
        name="example",
        insert=(0, 0, 4),
        dxfattribs={
            "extrusion": (0, 0, -1),
            "rotation": -37,
        },
    )
    blk_ref_copy = blk_ref.copy()
    upright(blk_ref_copy)
    msp.add_entity(blk_ref_copy)

    assert blk_ref_copy.dxf.extrusion.isclose(Z_AXIS)
    for e0, e1 in zip(blk_ref.virtual_entities(), blk_ref_copy.virtual_entities()):
        assert e0.dxftype() == e1.dxftype(), "same DXF type expected"
        p0 = path.make_path(e0)
        assert len(p0) > 0, "source path cannot be empty"
        p1 = path.make_path(e1)
        assert len(p1) > 0, "upright path cannot be empty"
        assert path.have_close_control_vertices(
            p0, p1
        ), "expected same WCS representation"


@pytest.mark.parametrize("rotation", [0, 30])
def test_upright_minsert(rotation):
    doc = ezdxf.new()
    blk = doc.blocks.new("example")
    blk.add_line((0, 0), (2, 1))
    blk_ref = doc.modelspace().add_blockref(
        name="example",
        insert=(3, 4, 5),
        dxfattribs={
            "extrusion": (0, 0, -1),
            "rotation": rotation,
            "xscale": 2,
        },
    )
    blk_ref.grid(size=(2, 3), spacing=(5, 7))
    flipped = blk_ref.copy()
    upright(flipped)

    def lines(insert):
        return [
            (line.dxf.start, line.dxf.end)
            for ref in insert.multi_insert()
            for line in ref.virtual_entities()
        ]

    expected = lines(blk_ref)
    assert len(expected) == 6
    assert flipped.dxf.extrusion.isclose(Z_AXIS)
    for (s0, e0), (s1, e1) in zip(expected, lines(flipped), strict=True):
        assert s0.isclose(s1)
        assert e0.isclose(e1)


if __name__ == "__main__":
    pytest.main([__file__])
