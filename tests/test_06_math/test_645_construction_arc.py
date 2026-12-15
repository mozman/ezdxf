# Copyright (c) 2018-2026, Manfred Moitzi
# License: MIT License

import pytest
import ezdxf
import math
from ezdxf.math import (
    ConstructionArc,
    ConstructionCircle,
    ConstructionLine,
    ConstructionRay,
    UCS,
    Vec3,
    Vec2,
    arc_segment_count,
    arc_chord_length,
)
from math import isclose


def test_arc_from_2p_angle_complex():
    p1 = (-15.73335, 10.98719)
    p2 = (-12.67722, 8.76554)
    angle = 55.247230
    arc = ConstructionArc.from_2p_angle(start_point=p1, end_point=p2, angle=angle)

    arc_result = ConstructionArc(
        center=(-12.08260, 12.79635),
        radius=4.07443,
        start_angle=-153.638906,
        end_angle=-98.391676,
    )

    assert arc.center.isclose(arc_result.center, abs_tol=1e-5)
    assert isclose(arc.radius, arc_result.radius, abs_tol=1e-5)
    assert isclose(arc.start_angle, arc_result.start_angle, abs_tol=1e-4)
    assert isclose(arc.end_angle, arc_result.end_angle, abs_tol=1e-4)


def test_arc_from_2p_angle_simple():
    p1 = (2, 1)
    p2 = (0, 3)
    angle = 90

    arc = ConstructionArc.from_2p_angle(start_point=p1, end_point=p2, angle=angle)
    assert arc.center.isclose((0, 1))
    assert isclose(arc.radius, 2)
    assert isclose(arc.start_angle, 0, abs_tol=1e-12)
    assert isclose(arc.end_angle, 90)

    arc = ConstructionArc.from_2p_angle(start_point=p2, end_point=p1, angle=angle)
    assert arc.center.isclose((2, 3))
    assert isclose(arc.radius, 2)
    assert isclose(arc.start_angle, 180)
    assert isclose(arc.end_angle, -90)


def test_arc_from_2p_radius():
    p1 = (2, 1)
    p2 = (0, 3)
    radius = 2

    arc = ConstructionArc.from_2p_radius(start_point=p1, end_point=p2, radius=radius)
    assert arc.center.isclose((0, 1))
    assert isclose(arc.radius, radius)
    assert isclose(arc.start_angle, 0)
    assert isclose(arc.end_angle, 90)

    arc = ConstructionArc.from_2p_radius(start_point=p2, end_point=p1, radius=radius)
    assert arc.center.isclose((2, 3))
    assert isclose(arc.radius, radius)
    assert isclose(arc.start_angle, 180)
    assert isclose(arc.end_angle, -90)


def test_arc_from_3p():
    p1 = (-15.73335, 10.98719)
    p2 = (-12.67722, 8.76554)
    p3 = (-8.00817, 12.79635)
    arc = ConstructionArc.from_3p(start_point=p1, end_point=p2, def_point=p3)

    arc_result = ConstructionArc(
        center=(-12.08260, 12.79635),
        radius=4.07443,
        start_angle=-153.638906,
        end_angle=-98.391676,
    )

    assert arc.center.isclose(arc_result.center, abs_tol=1e-5)
    assert isclose(arc.radius, arc_result.radius, abs_tol=1e-5)
    assert isclose(arc.start_angle, arc_result.start_angle, abs_tol=1e-4)
    assert isclose(arc.end_angle, arc_result.end_angle, abs_tol=1e-4)


def test_spatial_arc_from_3p():
    start_point_wcs = Vec3(0, 1, 0)
    end_point_wcs = Vec3(1, 0, 0)
    def_point_wcs = Vec3(0, 0, 1)

    ucs = UCS.from_x_axis_and_point_in_xy(
        origin=def_point_wcs,
        axis=end_point_wcs - def_point_wcs,
        point=start_point_wcs,
    )
    start_point_ucs = ucs.from_wcs(start_point_wcs)
    end_point_ucs = ucs.from_wcs(end_point_wcs)
    def_point_ucs = Vec3(0, 0)

    arc = ConstructionArc.from_3p(start_point_ucs, end_point_ucs, def_point_ucs)
    dwg = ezdxf.new("R12")
    msp = dwg.modelspace()

    dxf_arc = arc.add_to_layout(msp, ucs)
    assert dxf_arc.dxftype() == "ARC"
    assert isclose(dxf_arc.dxf.radius, 0.81649658, abs_tol=1e-9)
    assert isclose(dxf_arc.dxf.start_angle, -30)
    assert isclose(dxf_arc.dxf.end_angle, -150)
    assert dxf_arc.dxf.extrusion.isclose(
        (0.57735027, 0.57735027, 0.57735027), abs_tol=1e-9
    )


def test_bounding_box():
    bbox = ConstructionArc(
        center=(0, 0), radius=1, start_angle=0, end_angle=90
    ).bounding_box
    assert bbox.extmin.isclose((0, 0))
    assert bbox.extmax.isclose((1, 1))

    bbox = ConstructionArc(
        center=(0, 0), radius=1, start_angle=0, end_angle=180
    ).bounding_box
    assert bbox.extmin.isclose((-1, 0))
    assert bbox.extmax.isclose((1, 1))

    bbox = ConstructionArc(
        center=(0, 0), radius=1, start_angle=270, end_angle=90
    ).bounding_box
    assert bbox.extmin.isclose((0, -1))
    assert bbox.extmax.isclose((1, 1))


def test_angles():
    arc = ConstructionArc(radius=1, start_angle=30, end_angle=60)
    assert tuple(arc.angles(2)) == (30, 60)
    assert tuple(arc.angles(3)) == (30, 45, 60)

    arc.start_angle = 180
    arc.end_angle = 0
    assert tuple(arc.angles(2)) == (180, 0)
    assert tuple(arc.angles(3)) == (180, 270, 0)

    arc.start_angle = -90
    arc.end_angle = -180
    assert tuple(arc.angles(2)) == (270, 180)
    assert tuple(arc.angles(4)) == (270, 0, 90, 180)


def test_angles_degenerate_arc():
    arc = ConstructionArc(radius=1, start_angle=30, end_angle=30)
    assert tuple(arc.angles(3)) == (30, 30, 30)


def test_vertices():
    angles = [0, 45, 90, 135, -45, -90, -135, 180]
    arc = ConstructionArc(center=(1, 1))
    vertices = list(arc.vertices(angles))
    for v, a in zip(vertices, angles):
        a = math.radians(a)
        assert v.isclose(Vec2((1 + math.cos(a), 1 + math.sin(a))))


def test_tangents():
    angles = [0, 45, 90, 135, -45, -90, -135, 180]
    sin45 = math.sin(math.pi / 4)
    result = [
        (0, 1),
        (-sin45, sin45),
        (-1, 0),
        (-sin45, -sin45),
        (sin45, sin45),
        (1, 0),
        (sin45, -sin45),
        (0, -1),
    ]
    arc = ConstructionArc(center=(1, 1))
    vertices = list(arc.tangents(angles))
    for v, r in zip(vertices, result):
        assert v.isclose(Vec2(r))


def test_angle_span():
    assert ConstructionArc(start_angle=30, end_angle=270).angle_span == 240
    # crossing 0-degree:
    assert (
        ConstructionArc(
            start_angle=30, end_angle=270, is_counter_clockwise=False
        ).angle_span
        == 120
    )
    # crossing 0-degree:
    assert ConstructionArc(start_angle=300, end_angle=60).angle_span == 120
    assert (
        ConstructionArc(
            start_angle=300, end_angle=60, is_counter_clockwise=False
        ).angle_span
        == 240
    )


def test_arc_segment_count():
    radius = 100
    max_sagitta = 2
    assert arc_segment_count(radius, math.tau, max_sagitta) == 16
    alpha = math.tau / 16
    l2 = math.sin(alpha / 2) * radius
    sagitta = radius - math.sqrt(radius**2 - l2**2)
    assert max_sagitta / 2 < sagitta < max_sagitta


class TestArcSegmentCountErrors:
    def test_radius_zero(self):
        assert arc_segment_count(radius=0, angle=math.tau, sagitta=1) == 1

    def test_angle_zero_or_negative(self):
        assert arc_segment_count(radius=1, angle=0, sagitta=0.5) == 1
        assert arc_segment_count(radius=1, angle=-math.pi, sagitta=0.5) == 1

    def test_sagitta_gt_radius(self):
        assert arc_segment_count(radius=1, angle=math.tau, sagitta=1.5) == 2
        assert arc_segment_count(radius=1, angle=math.pi, sagitta=1.5) == 1
        assert arc_segment_count(radius=1, angle=math.tau, sagitta=2) == 1


def test_arc_chord_length_domain_error():
    radius = 0.1
    assert arc_chord_length(radius, radius * 4) == 0.0


@pytest.mark.parametrize(
    "r, s, e, sagitta, count",
    [
        (1, 0, 180, 0.35, 3),
        (1, 0, 180, 0.10, 5),
        (0, 0, 360, 0.10, 0),  # radius 0 works but yields nothing
        (-1, 0, 180, 0.35, 3),  # negative radius same as positive radius
        (1, 270, 90, 0.10, 5),  # start angle > end angle
        (1, 90, -90, 0.10, 5),
        (1, 0, 0, 0.10, 0),  # angle span 0 works but yields nothing
        (1, -45, -45, 0.10, 0),
    ],
)
def test_flattening(r, s, e, sagitta, count):
    arc = ConstructionArc((0, 0), r, s, e)
    assert len(list(arc.flattening(sagitta))) == count


@pytest.mark.parametrize("p", [(2, 0), (2, 2), (0, 2), (2, -2), (0, -2)])
def test_point_is_in_arc_range(p):
    """
    Test if the angle defined by arc.center and point "p" is in the range
    arc.start_angle to arc.end_angle:
    """
    arc = ConstructionArc((0, 0), 1, -90, 90)
    assert arc._is_point_in_arc_range(Vec2(p)) is True


@pytest.mark.parametrize("p", [(-2, 0), (-2, 2), (-2, -2)])
def test_point_is_not_in_arc_range(p):
    """
    Test if the angle defined by arc.center and point "p" is NOT in the range
    arc.start_angle to arc.end_angle:
    """
    arc = ConstructionArc((0, 0), 1, -90, 90)
    assert arc._is_point_in_arc_range(Vec2(p)) is False


@pytest.mark.parametrize(
    "s, e",
    [
        [(0, 0), (2, 0)],  # touches the arc
        [(0, 0), (3, 0)],  # intersect
        [(0, 0), (0, 2)],  # touches the arc
        [(0, 0), (0, 3)],  # intersect
        [(0, 0), (2, 2)],  # intersect
        [(0, -1), (2, -1)],  # intersect
    ],
)
def test_arc_intersect_line_in_one_point(s, e):
    arc = ConstructionArc((0, 0), 2, -90, 90)
    assert len(arc.intersect_line(ConstructionLine(s, e))) == 1


@pytest.mark.parametrize(
    "s, e",
    [
        [(-2, 0), (2, 0)],  # touches
        [(-2, 1), (2, 1)],  # intersect
    ],
)
def test_arc_intersect_line_in_two_points(s, e):
    arc = ConstructionArc((0, 0), 2, 0, 180)
    assert len(arc.intersect_line(ConstructionLine(s, e))) == 2


@pytest.mark.parametrize(
    "s, e",
    [
        [(0, 2), (1, 2)],
        [(2, 0), (2, 1)],
        [(1, 1), (2, 2)],
    ],
)
def test_arc_does_not_intersect_line(s, e):
    arc = ConstructionArc((0, 0), 1, 0, 90)
    assert len(arc.intersect_line(ConstructionLine(s, e))) == 0


@pytest.mark.parametrize(
    "c, r",
    [
        [(0.0, 1.0), 1.0],
        [(0.0, 0.5), 0.5],
        [(2.0, 0.0), 1.0],
    ],
)
def test_arc_intersect_circle_in_one_point(c, r):
    arc = ConstructionArc((0, 0), 1, -90, 90)
    assert len(arc.intersect_circle(ConstructionCircle(c, r))) == 1


@pytest.mark.parametrize(
    "c, r",
    [
        [(1.0, 0.0), 1.0],
        [(0.5, 0.0), 1.0],
    ],
)
def test_arc_intersect_circle_in_two_points(c, r):
    arc = ConstructionArc((0, 0), 1, -90, 90)
    assert len(arc.intersect_circle(ConstructionCircle(c, r))) == 2


@pytest.mark.parametrize(
    "c, r",
    [
        [(0.0, 0.0), 0.5],  # concentric circle
        [(0.0, 0.0), 1.0],  # concentric circle
        [(0.0, 0.0), 2.0],  # concentric circle
        [(2.0, 0.0), 0.5],  # ) O
    ],
)
def test_arc_does_not_intersect_circle(c, r):
    arc = ConstructionArc((0, 0), 1, -90, 90)
    assert len(arc.intersect_circle(ConstructionCircle(c, r))) == 0


@pytest.mark.parametrize(
    "c, r, s, e",
    [
        [(2.0, 0.0), 1.0, 90, 270],  # touches in one point: )(
        [(1.5, 0.0), 1.0, 90, 180],  # intersect
    ],
)
def test_arc_intersect_arc_in_one_point(c, r, s, e):
    arc = ConstructionArc((0, 0), 1, -90, 90)
    assert len(arc.intersect_arc(ConstructionArc(c, r, s, e))) == 1


@pytest.mark.parametrize(
    "c, r, s, e",
    [
        [(0.5, 0.0), 1.0, 90, 270],  # intersect
        [(1.5, 0.0), 1.0, 90, 270],  # intersect
    ],
)
def test_arc_intersect_arc_in_two_points(c, r, s, e):
    arc = ConstructionArc((0, 0), 1, -90, 90)
    assert len(arc.intersect_arc(ConstructionArc(c, r, s, e))) == 2


@pytest.mark.parametrize(
    "c, r, s, e",
    [
        [(0.0, 0.0), 1.0, 90, 270],  # concentric arcs
        [(-0.5, 0.0), 1.0, 90, 270],  # insect circle but not arc: ( )
    ],
)
def test_arc_does_not_intersect_arc(c, r, s, e):
    arc = ConstructionArc((0, 0), 1, -90, 90)
    assert len(arc.intersect_arc(ConstructionArc(c, r, s, e))) == 0


def test_angle_span_full_circle():
    assert ConstructionArc(start_angle=0, end_angle=360).angle_span == 360
    assert ConstructionArc(start_angle=30, end_angle=390).angle_span == 360
    assert ConstructionArc(start_angle=360, end_angle=0).angle_span == 360
    assert ConstructionArc(start_angle=30, end_angle=30).angle_span == 0


@pytest.mark.parametrize("start_angle, end_angle", [(0, 360), (30, 390)])
def test_full_circle_bounding_box(start_angle, end_angle):
    arc = ConstructionArc((0, 0), 1, start_angle, end_angle)
    bbox = arc.bounding_box
    assert bbox.extmin.isclose((-1, -1), abs_tol=1e-9)
    assert bbox.extmax.isclose((1, 1), abs_tol=1e-9)


def test_full_circle_range_and_intersections():
    arc = ConstructionArc((0, 0), 1, 0, 360)
    assert len(list(arc.main_axis_points())) == 4

    line = ConstructionLine((0, 0), Vec2.from_deg_angle(45, 2))
    points = arc.intersect_line(line)
    assert len(points) == 1
    assert points[0].isclose(Vec2.from_deg_angle(45))

    points = arc.intersect_line(ConstructionLine((-2, 0), (2, 0)))
    assert len(points) == 2
    assert points[0].isclose((-1, 0))
    assert points[1].isclose((1, 0))

    points = arc.intersect_circle(ConstructionCircle((1, 0), 1))
    assert len(points) == 2
    assert any(point.isclose((0.5, math.sqrt(0.75))) for point in points)
    assert any(point.isclose((0.5, -math.sqrt(0.75))) for point in points)


def test_full_circle_flattening_is_closed():
    center = Vec2(2, 3)
    arc = ConstructionArc(center, 1, 0, 360)
    sagitta = 0.1
    count = arc_segment_count(1.0, math.tau, sagitta)
    vertices = list(arc.flattening(sagitta))
    assert len(vertices) == count + 1
    assert vertices[0].isclose(vertices[-1])
    for vertex in vertices:
        assert isclose(vertex.distance(center), 1.0, abs_tol=1e-9)


def test_start_end_point_and_radians():
    arc = ConstructionArc((1, 2), 3, 30, 120)
    assert arc.start_angle_rad == math.radians(30)
    assert arc.end_angle_rad == math.radians(120)
    assert arc.start_point.isclose(Vec2(1, 2) + Vec2.from_deg_angle(30, 3))
    assert arc.end_point.isclose(Vec2(1, 2) + Vec2.from_deg_angle(120, 3))


def test_circle_property():
    arc = ConstructionArc((1, 2), 3, 30, 120)
    circle = arc.circle
    assert circle.center.isclose((1, 2))
    assert circle.radius == 3


def test_transformations():
    arc = ConstructionArc((1, 2), 3, 30, 120)
    assert arc.translate(4, -1) is arc
    assert arc.center.isclose((5, 1))
    assert arc.scale_uniform(2) is arc
    assert arc.radius == 6
    assert arc.rotate_z(45) is arc
    assert arc.start_angle == 75
    assert arc.end_angle == 165


def test_angles_rejects_less_than_two_angles():
    arc = ConstructionArc((0, 0), 1, 0, 90)
    with pytest.raises(ValueError):
        list(arc.angles(1))


def test_intersect_ray_filters_by_arc_range():
    arc = ConstructionArc((0, 0), 2, -90, 90)
    ray = ConstructionRay((0, -1), angle=0)
    points = arc.intersect_ray(ray)
    assert len(points) == 1
    assert points[0].isclose((math.sqrt(3), -1))


def test_from_2p_angle_rejects_zero_and_multiple_of_360():
    for angle in (0, 360, -360, 1e-13, -1e-13):
        with pytest.raises(ValueError):
            ConstructionArc.from_2p_angle((0, 0), (2, 0), angle=angle)


@pytest.mark.parametrize(
    "angle, expected_span",
    [
        (-90, 270),
        (270, 270),
        (450, 90),
    ],
)
def test_from_2p_angle_normalizes_angle(angle, expected_span):
    arc = ConstructionArc.from_2p_angle((0, 0), (2, 0), angle=angle)
    assert arc.radius > 0.0
    assert isclose(arc.radius, math.sqrt(2))
    assert arc.start_point.isclose((0, 0), abs_tol=1e-9)
    assert arc.end_point.isclose((2, 0), abs_tol=1e-9)
    assert isclose(arc.angle_span, expected_span, abs_tol=1e-9)


def test_from_2p_angle_rejects_equal_points():
    with pytest.raises(ValueError):
        ConstructionArc.from_2p_angle((1, 1), (1, 1), angle=90)


def test_from_2p_angle_ccw_false_swaps_points():
    arc = ConstructionArc.from_2p_angle((2, 1), (0, 3), 90, ccw=False)
    assert arc.center.isclose((2, 3))
    assert isclose(arc.radius, 2)
    assert isclose(arc.start_angle, 180)
    assert isclose(arc.end_angle, -90)


def test_from_2p_radius_rejects_invalid_inputs():
    with pytest.raises(ValueError):
        ConstructionArc.from_2p_radius((1, 1), (1, 1), radius=2)
    with pytest.raises(ValueError):
        ConstructionArc.from_2p_radius((0, 0), (2, 0), radius=0)
    with pytest.raises(ValueError):
        ConstructionArc.from_2p_radius((0, 0), (2, 0), radius=-1)
    with pytest.raises(ValueError):
        ConstructionArc.from_2p_radius((0, 0), (4, 0), radius=1.999)


def test_from_2p_radius_accepts_tangent_points():
    arc = ConstructionArc.from_2p_radius((0, 0), (4, 0), radius=2)
    assert arc.center.isclose((2, 0))
    assert isclose(arc.radius, 2)


def test_from_3p_rejects_collinear_and_duplicate_points():
    with pytest.raises(ValueError):
        ConstructionArc.from_3p((0, 0), (1, 1), (2, 2))
    with pytest.raises(ValueError):
        ConstructionArc.from_3p((0, 0), (0, 0), (1, 1))
    with pytest.raises(ValueError):
        ConstructionArc.from_3p((0, 0), (1, 1), (1, 1))


def test_arc_chord_length():
    assert isclose(arc_chord_length(1.0, 1.0), 2.0)
    assert isclose(arc_chord_length(2.0, 0.5), 2.0 * math.sqrt(1.75))
    assert arc_chord_length(1.0, 0.0) == 0.0


def test_arc_segment_count_limits():
    assert arc_segment_count(radius=1, angle=math.tau, sagitta=0) == 1
    assert arc_segment_count(radius=1, angle=math.pi, sagitta=1) == 1
    assert arc_segment_count(radius=1, angle=math.pi, sagitta=0.5) == 2
    assert arc_segment_count(radius=1, angle=0, sagitta=0.5) == 1


@pytest.mark.parametrize(
    "start_angle, end_angle, expected",
    [
        (0, 360, True),
        (30, 390, True),
        (360, 0, True),
        (-30, 30, True),
        (300, 60, True),
        (30, 60, False),
        (30, 30, False),
        (10, 350, False),
    ],
)
def test_is_passing_zero(start_angle, end_angle, expected):
    arc = ConstructionArc((0, 0), 1, start_angle, end_angle)
    assert arc.is_passing_zero is expected
