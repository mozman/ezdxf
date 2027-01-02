# Copyright (c) 2019-2021 Manfred Moitzi
# License: MIT License
import pytest
import math

import ezdxf
from ezdxf.math import Vec3, Matrix44, OCS
from ezdxf.entities.dimension import Dimension, linear_measurement
from ezdxf.lldxf.const import DXF12, DXF2000
from ezdxf.lldxf.tagwriter import TagCollector, basic_tags_from_text
from ezdxf.render.dim_base import format_text, DXFValueError, apply_dimpost
from ezdxf.render.dim_curved import format_angular_text

TEST_CLASS = Dimension
TEST_TYPE = "DIMENSION"

ENTITY_R12 = """0
DIMENSION
5
0
8
0
2
*D0
3
Standard
10
0.0
20
0.0
30
0.0
11
0.0
21
0.0
31
0.0
12
0.0
22
0.0
32
0.0
70
0
1

13
0.0
23
0.0
33
0.0
14
0.0
24
0.0
34
0.0
15
0.0
25
0.0
35
0.0
16
0.0
26
0.0
36
0.0
40
1.0
50
0.0
"""

ENTITY_R2000 = """  0
DIMENSION
5
0
330
0
100
AcDbEntity
8
0
100
AcDbDimension
2
*D0
3
Standard
10
0.0
20
0.0
30
0.0
11
0.0
21
0.0
31
0.0
70
32
71
5
42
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
0.0
 24
0.0
 34
0.0
50
0
100
AcDbRotatedDimension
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
            "defpoint": (1, 2, 3),
        },
    )
    assert entity.dxf.layer == "0"
    assert entity.dxf.color == 7
    assert entity.dxf.linetype == "BYLAYER"
    assert entity.dxf.defpoint == (1, 2, 3)
    assert entity.dxf.defpoint.x == 1, "is not Vec3 compatible"
    assert entity.dxf.defpoint.y == 2, "is not Vec3 compatible"
    assert entity.dxf.defpoint.z == 3, "is not Vec3 compatible"
    # can set DXF R2007 value
    entity.dxf.shadow_mode = 1
    assert entity.dxf.shadow_mode == 1


def test_load_from_text(entity):
    assert entity.dxf.layer == "0"
    assert entity.dxf.color == 256, "default color is 256 (by layer)"
    assert entity.dxf.defpoint == (0, 0, 0)


@pytest.mark.parametrize("txt,ver", [(ENTITY_R2000, DXF2000), (ENTITY_R12, DXF12)])
def test_write_dxf(txt, ver):
    expected = basic_tags_from_text(txt)
    dimension = TEST_CLASS.from_text(txt)
    collector = TagCollector(dxfversion=ver, optional=True)
    dimension.export_dxf(collector)
    assert collector.tags == expected

    collector2 = TagCollector(dxfversion=ver, optional=False)
    dimension.export_dxf(collector2)
    assert collector.has_all_tags(collector2)


def test_missing_block_geometry_name():
    doc = ezdxf.new()
    dim = Dimension.new(doc=doc)
    assert dim.get_geometry_block() is None


def test_dimarcsym_override_uses_32bit_xdata_group_code():
    doc = ezdxf.new("R2000")
    dimline = doc.modelspace().add_linear_dim(base=(0, 3), p1=(0, 0), p2=(10, 0))
    dimline.update({"dimarcsym": 2})
    dimline.commit()
    data = dimline.dimension.get_xdata_list("ACAD", "DSTYLE")
    assert (1070, 90) in data
    assert (1071, 2) in data
    assert dimline.get_dstyle_dict()["dimarcsym"] == 2


def test_zero_dimrnd_disables_increment_rounding():
    assert format_text(13.2, dimrnd=0.0, dimzin=8) == "13.2"
    assert format_text(-13.2, dimrnd=0.0) == "-13.20"


def test_linear_dimension_with_zero_dimrnd():
    doc = ezdxf.new()
    doc.dimstyles.new(
        "MM", dxfattribs={"dimrnd": 0.0, "dimdec": 2, "dimzin": 8, "dimdsep": 46}
    )
    dim = doc.modelspace().add_linear_dim((0, 3), (0, 0), (14.5, 0), dimstyle="MM")
    dim.render()
    block = dim.dimension.get_geometry_block()
    assert block.query("MTEXT")[0].plain_text() == "14.5"


def test_zero_dimrnd_preserves_minutes_and_seconds():
    angle = math.radians(12.375)
    options = dict(angle_units=1, dimdec=4, dimzin=0, dimdsep=".")
    expected = format_angular_text(angle, dimrnd=None, **options)
    assert expected == "12°22'30\""
    assert format_angular_text(angle, dimrnd=0.0, **options) == expected


def test_format_text():
    assert format_text(0, dimrnd=0, dimdec=1, dimzin=0) == "0.0"
    assert format_text(0, dimrnd=0, dimdec=1, dimzin=4) == "0"
    assert format_text(0, dimrnd=0, dimdec=1, dimzin=8) == "0"
    assert format_text(100, dimrnd=0.0, dimdec=0, dimzin=8) == "100"
    assert format_text(100, dimrnd=None, dimdec=0, dimzin=8) == "100"
    assert format_text(100, dimrnd=0, dimzin=8) == "100"
    assert format_text(100, dimrnd=None, dimzin=8) == "100"
    assert format_text(1.23, dimrnd=0.5, dimdec=1, dimzin=0) == "1.0"
    assert format_text(1.23, dimrnd=0.5, dimdec=1, dimzin=8) == "1"
    assert format_text(1.23, dimrnd=0.5, dimdec=1, dimzin=12) == "1"
    assert format_text(10.51, dimrnd=0.5, dimdec=2, dimzin=0) == "10.50"
    assert format_text(10.51, dimrnd=0.5, dimdec=2, dimzin=8) == "10.5"
    assert format_text(0.51, dimrnd=0.5, dimdec=2, dimzin=0 == "0.50")
    assert format_text(0.51, dimrnd=0.5, dimdec=2, dimzin=4) == ".50"
    assert format_text(-0.51, dimrnd=0.5, dimdec=2, dimzin=4) == "-.50"
    assert format_text(-0.11, dimrnd=0.1, dimdec=2, dimzin=4) == "-.10"
    assert format_text(-0.51, dimdsep=",") == "-0,51"


def test_apply_dimpost():
    assert apply_dimpost("0°", "<>") == "0°"
    assert apply_dimpost("30°", "x <>") == "x 30°"
    assert apply_dimpost("30°", "<> x") == "30° x"
    assert apply_dimpost("30°", "x <> x") == "x 30° x"
    assert apply_dimpost("-0,51", "! <> m") == "! -0,51 m"
    assert apply_dimpost("-0,51", "><>") == ">-0,51"
    assert apply_dimpost("-0,51", "<><>") == "-0,51<>"  # ignore stupid


@pytest.mark.parametrize(
    "dimpost, expected",
    [
        (r"<>{\H0.7x; mm}", r"300{\H0.7x; mm}"),  # MTEXT group as postfix
        (r"{\C1;<>}", r"{\C1;300}"),
        ("{<>}", "{300}"),
        ("<> {}", "300 {}"),
    ],
)
def test_dimpost_with_mtext_groups(dimpost, expected):
    assert apply_dimpost("300", dimpost) == expected


def test_render_linear_dimension_with_mtext_group_in_dimpost():
    doc = ezdxf.new(setup=True)
    dim = doc.modelspace().add_linear_dim(
        base=(0, 2),
        p1=(0, 0),
        p2=(3, 0),
        override={"dimpost": r"<>{\H0.7x; mm}"},
    )
    mtext = dim.render().dimension.get_geometry_block().query("MTEXT").first
    assert mtext.text == r"300{\H0.7x; mm}"
    assert mtext.plain_text() == "300 mm"


def test_apply_dimpost_raises_exception_for_invalid_text_format():
    with pytest.raises(DXFValueError):
        apply_dimpost("x", dimpost="")
    with pytest.raises(DXFValueError):
        apply_dimpost("x", dimpost="<")


def test_linear_measurement_without_ocs():
    measurement = linear_measurement(Vec3(0, 0, 0), Vec3(1, 0, 0))
    assert measurement == 1

    measurement = linear_measurement(
        Vec3(0, 0, 0), Vec3(1, 0, 0), angle=math.radians(45)
    )
    assert math.isclose(measurement, 1.0 / math.sqrt(2.0))

    measurement = linear_measurement(
        Vec3(0, 0, 0), Vec3(1, 0, 0), angle=math.radians(90)
    )
    assert math.isclose(measurement, 0, abs_tol=1e-12)


@pytest.mark.parametrize("dimtype", [1, 33, 129, 161])
@pytest.mark.parametrize(
    "p1, p2, expected",
    [
        ((7, -2, 0), (10, 2, 0), 5),
        ((8, -4, 0), (8, -1.5, 0), 2.5),
        ((7, -2, 0), (7, -2, 0), 0),
    ],
)
def test_aligned_dimension_measurement(dimtype, p1, p2, expected):
    dim = Dimension.new(
        dxfattribs={"dimtype": dimtype, "defpoint2": p1, "defpoint3": p2}
    )
    assert not dim.dxf.hasattr("angle")
    assert dim.get_measurement() == pytest.approx(expected)


@pytest.mark.parametrize("extrusion", [(0, 0, 1), (0, 0, -1), (0, 1, 1), (2, 3, 4)])
@pytest.mark.parametrize("reverse", [False, True])
def test_aligned_dimension_measurement_in_wcs(extrusion, reverse):
    # DXF definition points are WCS points in the plane normal to extrusion.
    # Equal OCS elevations ensure the points lie in the same plane.
    ocs = OCS(extrusion)
    p1 = ocs.to_wcs((7, -2, 3))
    p2 = ocs.to_wcs((10, 2, 3))
    if reverse:
        p1, p2 = p2, p1
    dim = Dimension.new(
        dxfattribs={
            "dimtype": 33,
            "defpoint2": p1,
            "defpoint3": p2,
            "extrusion": extrusion,
        }
    )
    assert not dim.dxf.hasattr("angle")
    assert dim.get_measurement() == pytest.approx(5)


@pytest.mark.parametrize(
    "angle, expected", [(0, 3), (90, 4), (math.degrees(math.atan2(4, 3)), 5)]
)
def test_linear_dimension_measurement_is_projected(angle, expected):
    dim = Dimension.new(
        dxfattribs={
            "dimtype": 32,
            "defpoint2": (7, -2, 0),
            "defpoint3": (10, 2, 0),
            "angle": angle,
        }
    )
    assert dim.get_measurement() == pytest.approx(expected)


def test_add_aligned_dim_keeps_linear_dimension_type():
    dim = (
        ezdxf.new()
        .modelspace()
        .add_aligned_dim(p1=(7, -2), p2=(10, 2), distance=2)
        .dimension
    )
    assert dim.dimtype == 0
    assert dim.dxf.angle == pytest.approx(math.degrees(math.atan2(4, 3)))
    assert dim.get_measurement() == pytest.approx(5)


def test_aligned_measurement_ignores_display_text_and_cached_measurement():
    dim = Dimension.new(
        dxfattribs={
            "dimtype": 33,
            "defpoint2": (7, -2, 0),
            "defpoint3": (10, 2, 0),
            "text": "display override",
            "actual_measurement": 9999,
        }
    )
    assert dim.get_measurement() == pytest.approx(5)


def test_dimension_transform_interface():
    dim = Dimension()
    dim.dxf.insert = (1, 0, 0)  # OCS point
    dim.dxf.defpoint = (0, 1, 0)  # WCS point
    dim.dxf.angle = 45

    dim.transform(Matrix44.translate(1, 2, 3))
    assert Vec3(2, 2, 3).isclose(dim.dxf.insert)
    assert Vec3(1, 3, 3).isclose(dim.dxf.defpoint)
    assert math.isclose(dim.dxf.angle, 45)

    dim.transform(Matrix44.z_rotate(math.radians(45)))
    assert math.isclose(dim.dxf.angle, 90)


@pytest.fixture(scope="module")
def doc():
    return ezdxf.new()


def test_audit_invalid_dimstyle(doc):
    msp = doc.modelspace()
    dim = msp.add_linear_dim((5, 2), (0, 0), (10, 0))
    dim.render()

    dim.dimension.dxf.dimstyle = "XYZ"
    auditor = doc.audit()
    assert len(auditor.fixes) == 1
    assert dim.dimension.dxf.dimstyle == "Standard"


def test_audit_invalid_geometry_block(doc):
    msp = doc.modelspace()
    dim = msp.add_linear_dim((5, 2), (0, 0), (10, 0))
    # no geometry block was created without calling dim.render()

    auditor = doc.audit()
    assert len(auditor.fixes) == 1
    assert dim.dimension.is_alive is False, "DIMENSION should be destroyed"


def test_audit_fake_dimensional_constraints(doc):
    msp = doc.modelspace()
    dim = msp.add_linear_dim((5, 2), (0, 0), (10, 0))
    # fake a dimensional constraint
    dimension = dim.dimension
    dimension.dxf.layer = "*ADSK_CONSTRAINTS"
    # no geometry block was created without calling dim.render()

    auditor = doc.audit()
    assert len(auditor.fixes) == 0
    assert dim.dimension.is_alive is True, "dimensional constraint should be preserved"


@pytest.mark.parametrize("extrusion", [(0, 0, -1), (0, -1, 0), (0, 1, 1), (2, 3, 4)])
class TestMeasurementOfTiltedDimensions:
    # DXF definition points are WCS points, angles are located in the OCS

    @pytest.mark.parametrize("angle, expected", [(0, 3), (90, 4)])
    def test_linear_dimension(self, extrusion, angle, expected):
        ocs = OCS(extrusion)
        dim = Dimension.new(
            dxfattribs={
                "dimtype": 32,
                "defpoint2": ocs.to_wcs((7, -2, 3)),
                "defpoint3": ocs.to_wcs((10, 2, 3)),
                "angle": angle,
                "extrusion": extrusion,
            }
        )
        assert dim.get_measurement() == pytest.approx(expected)

    def test_angular_dimension_from_2_lines(self, extrusion):
        ocs = OCS(extrusion)
        dim = Dimension.new(
            dxfattribs={
                "dimtype": 34,
                "defpoint2": ocs.to_wcs((1, 1, 3)),
                "defpoint3": ocs.to_wcs((6, 1, 3)),
                "defpoint4": ocs.to_wcs((1, 1, 3)),
                "defpoint": ocs.to_wcs((4, 5, 3)),
                "extrusion": extrusion,
            }
        )
        assert dim.get_measurement() == pytest.approx(53.130102)

    def test_angular_dimension_from_3_points(self, extrusion):
        ocs = OCS(extrusion)
        dim = Dimension.new(
            dxfattribs={
                "dimtype": 37,
                "defpoint4": ocs.to_wcs((1, 1, 3)),  # center
                "defpoint2": ocs.to_wcs((6, 1, 3)),
                "defpoint3": ocs.to_wcs((4, 5, 3)),
                "extrusion": extrusion,
            }
        )
        assert dim.get_measurement() == pytest.approx(53.130102)
