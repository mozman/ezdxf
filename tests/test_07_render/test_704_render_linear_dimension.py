# Copyright (c) 2019-2021 Manfred Moitzi
# License: MIT License

import math

import ezdxf
import pytest

from ezdxf.entities import Dimension
from ezdxf.render.dimension import LinearDimension, DimStyleOverride
from ezdxf.render.dim_base import compile_mtext
from ezdxf.math import Vec3


@pytest.fixture(scope="module")
def dwg():
    return ezdxf.new("R2007", setup=True)


def test_linear_dimension_with_one_tolerance(dwg):
    msp = dwg.modelspace()
    dimline = msp.add_linear_dim(base=(0, 10), p1=(0, 0), p2=(100, 0))
    override = {
        "dimlfac": 1,
        "dimtol": 1,
        "dimtfac": 0.5,
        "dimtolj": 0,
        "dimtp": 0.01,
        "dimtm": 0.01,
    }
    style = DimStyleOverride(dimline.dimension, override)
    renderer = LinearDimension(dimline.dimension, override=style)
    assert renderer.measurement.text == "100"
    assert renderer.measurement.decimal_separator == "."
    assert renderer.tol.decimal_places == 2  # default value
    assert renderer.tol.text == "±0.01"
    assert renderer.tol.valign == 0
    assert (
        compile_mtext(renderer.measurement, renderer.tol) == r"\A0;100{\H0.50x;±0.01}"
    )


def test_linear_dimension_with_two_tolerances(dwg):
    msp = dwg.modelspace()
    dimline = msp.add_linear_dim(base=(0, 10), p1=(0, 0), p2=(101, 0))
    override = {
        "dimlfac": 1,
        "dimtol": 1,
        "dimtfac": 0.5,
        "dimtolj": 1,
        "dimtp": 0.02,
        "dimtm": 0.03,
    }
    style = DimStyleOverride(dimline.dimension, override)
    renderer = LinearDimension(dimline.dimension, override=style)
    assert renderer.measurement.text == "101"
    assert renderer.measurement.decimal_separator == "."
    assert renderer.tol.decimal_places == 2  # default value
    assert renderer.tol.text_upper == "+0.02"
    assert renderer.tol.text_lower == "-0.03"
    assert renderer.tol.valign == 1
    assert (
        compile_mtext(renderer.measurement, renderer.tol)
        == r"\A1;101{\H0.50x;\S+0.02^ -0.03;}"
    )


def test_linear_dimension_with_limits(dwg):
    msp = dwg.modelspace()
    dimline = msp.add_linear_dim(base=(0, 10), p1=(0, 0), p2=(101, 0))
    override = {
        "dimlfac": 1,
        "dimlim": 1,
        "dimtfac": 0.5,
        "dimtp": 0.02,
        "dimtm": 0.03,
    }
    style = DimStyleOverride(dimline.dimension, override)
    renderer = LinearDimension(dimline.dimension, override=style)
    assert renderer.measurement.text == "101"
    assert renderer.measurement.decimal_separator == "."
    assert renderer.tol.decimal_places == 2  # default value
    assert renderer.tol.text_upper == "101.02"
    assert renderer.tol.text_lower == "100.97"
    assert (
        compile_mtext(renderer.measurement, renderer.tol)
        == r"{\H0.50x;\S101.02^ 100.97;}"
    )


def test_dimension_insert_attribute_translates_the_block_content():
    doc = ezdxf.new()
    msp = doc.modelspace()
    dimline = msp.add_linear_dim(base=(0, 10), p1=(0, 0), p2=(100, 0))
    dimline.render()
    dim = dimline.dimension
    blk = dim.get_geometry_block()

    blk_points = blk.query("POINT")
    virtual_points = [e for e in dim.virtual_entities() if e.dxftype() == "POINT"]

    # without the insert attribute, the virtual points should be located at the
    # original location:
    for vpoint, blk_point in zip(virtual_points, blk_points):
        assert vpoint.dxf.location.isclose(blk_point.dxf.location)

    # set an insertion point for this dimension ...
    INSERT = Vec3(10, 10, 0)
    dim.dxf.insert = Vec3(INSERT)
    virtual_points = [e for e in dim.virtual_entities() if e.dxftype() == "POINT"]

    # ... and the virtual points should be translated by the insert vector
    for vpoint, blk_point in zip(virtual_points, blk_points):
        assert (vpoint.dxf.location - blk_point.dxf.location).isclose(INSERT)


def test_aligned_dim_near_vertical_measurement():
    # Regression test for issue #1300: an aligned dimension whose points are
    # only slightly non-vertical (a tiny x-difference) rendered a wrong
    # measurement (32 instead of 44) because ConstructionRay.intersect lost
    # precision on the near-vertical dimension-line ray.
    doc = ezdxf.new()
    msp = doc.modelspace()
    dim = msp.add_aligned_dim(
        p1=(250235.3373553778, 99368),
        p2=(250235.3373553779, 99412),
        distance=20,
    )
    dim.render()
    dimension = dim.dimension
    blk = dimension.get_geometry_block()
    mtext = [e for e in blk if e.dxftype() == "MTEXT"][0]
    assert mtext.text == "44"
    assert float(mtext.text) == dimension.get_measurement()


@pytest.mark.parametrize("color", [1, 7])
def test_override_all_colors(color):
    new_doc = ezdxf.new()
    new_msp = new_doc.modelspace()
    style_override = {"dimclrt": color, "dimclrd": color, "dimclre": color}
    dim_renderer = new_msp.add_linear_dim(
        base=(0, 10), p1=(0, 0), p2=(100, 0), override=style_override
    ).render()
    dimension = dim_renderer.dimension
    blk = dimension.get_geometry_block()
    for entity in blk:
        if entity.dxftype() == "POINT":
            continue
        assert entity.dxf.color == color


@pytest.mark.parametrize(
    "oblique_angle",
    [None, 0, 0.0, 180.0, -180.0, 360.0, 1e-11],
)
def test_linear_dim_parallel_oblique_angle_falls_back(oblique_angle):
    doc = ezdxf.new("R2007", setup=True)
    msp = doc.modelspace()
    baseline = msp.add_linear_dim(base=(0, 10), p1=(0, 0), p2=(100, 0), angle=30.0)
    baseline.set_text_align(halign="above1")
    base_renderer = LinearDimension(baseline.dimension, override=baseline)

    dxfattribs = {}
    if oblique_angle is not None:
        dxfattribs["oblique_angle"] = oblique_angle
    dim = msp.add_linear_dim(
        base=(0, 10),
        p1=(0, 0),
        p2=(100, 0),
        angle=30.0,
        dxfattribs=dxfattribs,
    )
    dim.set_text_align(halign="above1")
    renderer = LinearDimension(dim.dimension, override=dim)

    assert renderer.oblique_angle == 90.0
    assert math.isclose(renderer.ext_line_angle, base_renderer.ext_line_angle)
    assert math.isclose(
        renderer.measurement.text_rotation, base_renderer.measurement.text_rotation
    )
    assert renderer.dim_line_start.isclose(base_renderer.dim_line_start)
    assert renderer.dim_line_end.isclose(base_renderer.dim_line_end)

    dim.render()
    assert dim.dimension.dxf.hasattr("geometry") is True
    expected = 100.0 * math.cos(math.radians(30.0))
    assert math.isclose(dim.dimension.get_measurement(), expected)


@pytest.mark.parametrize("oblique_angle", [1e-9, 0.001, 70.0, 120.0, -45.0])
def test_linear_dimension_preserves_valid_oblique_angle(oblique_angle):
    doc = ezdxf.new("R2007", setup=True)
    msp = doc.modelspace()
    dim = msp.add_linear_dim(
        base=(0, 10),
        p1=(0, 0),
        p2=(100, 0),
        angle=15.0,
        dxfattribs={"oblique_angle": oblique_angle},
    )
    renderer = LinearDimension(dim.dimension, override=dim)
    assert math.isclose(renderer.oblique_angle, oblique_angle)
    assert math.isclose(renderer.ext_line_angle, 15.0 + oblique_angle)


def test_linear_dimension_from_dxf_with_explicit_zero_oblique_angle():
    raw_dim = Dimension.from_text(
        """  0
DIMENSION
100
AcDbEntity
  8
0
100
AcDbDimension
  3
Standard
 10
0.0
 20
10.0
 30
0.0
 70
32
  1
<>
 52
0.0
100
AcDbAlignedDimension
 13
0.0
 23
0.0
 33
0.0
 14
50.0
 24
0.0
 34
0.0
 50
0.0
100
AcDbRotatedDimension
"""
    )
    assert raw_dim.dxf.hasattr("oblique_angle") is True
    assert raw_dim.dxf.oblique_angle == 0.0
    assert raw_dim.dxf.hasattr("text_midpoint") is False

    doc = ezdxf.new("R2010", setup=True)
    doc.modelspace().add_entity(raw_dim)
    raw_dim.render()
    assert raw_dim.dxf.hasattr("geometry") is True
    assert math.isclose(raw_dim.get_measurement(), 50.0)
