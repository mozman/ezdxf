# Copyright (c) 2020, Manfred Moitzi
# License: MIT License
from typing import Iterable
import pytest
import ezdxf
from ezdxf import bbox
from ezdxf.render.trace import (
    MIN_MITER_RATIO,
    TraceBuilder,
    LinearTrace,
    CurvedTrace,
)
from ezdxf.entities import LWPolyline
from ezdxf.math import BSpline, UVec, Vec2, BoundingBox, close_vectors


def test_trace_builder_init():
    t = TraceBuilder()
    assert len(t) == 0


def test_add_station_2d():
    t = LinearTrace()
    t.add_station((0, 0), 1, 2)
    assert len(t) == 1
    assert t[0].vertex == (0, 0)
    assert t[0].start_width == 1
    assert t[0].end_width == 2
    t.add_station((1, 0), 1)
    assert len(t) == 2
    assert t[1].vertex == (1, 0)
    assert t[1].start_width == 1
    assert t[1].end_width == 1


def test_add_station_3d():
    # z-axis is ignored
    t = LinearTrace()
    t.add_station((0, 0, 0), 1, 2)
    assert t[0].vertex == (0, 0)


def test_add_spline_segment():
    t = CurvedTrace.from_spline(
        BSpline.from_fit_points([(1, 0), (3, 1), (5, -1), (6, 0)]),
        start_width=2,
        end_width=1,
        segments=10,
    )
    assert len(t) == 11


def test_square_face():
    t = LinearTrace()
    t.add_station((0, 0), 1, 1)
    t.add_station((1, 0), 0, 0)
    face = list(t.faces())[0]
    assert face[0].isclose(Vec2(0, +0.5))
    assert face[1].isclose(Vec2(0, -0.5))
    assert face[2].isclose(Vec2(1, -0.5))
    assert face[3].isclose(Vec2(1, +0.5))


def test_closed_linear_path():
    t = LinearTrace()
    t.add_station((0, 0), 1, 1)
    t.add_station((1, 0), 1, 1)
    t.add_station((1, 1), 1, 1)
    t.add_station((0, 1), 1, 1)
    t.add_station((0, 0), 1, 1)
    faces = list(t.faces())
    assert len(faces) == 4
    assert faces[0] == (
        Vec2(0.5, 0.5),
        Vec2(-0.5, -0.5),
        Vec2(1.5, -0.5),
        Vec2(0.5, 0.5),
    )
    assert faces[3] == (
        Vec2(0.5, 0.5),
        Vec2(-0.5, 1.5),
        Vec2(-0.5, -0.5),
        Vec2(0.5, 0.5),
    )


def test_two_straight_faces():
    t = LinearTrace()
    t.add_station((0, 0), 1, 1)
    t.add_station((2, 0), 1, 1)
    t.add_station((4, 0), 1, 1)
    face1, face2 = list(t.faces())
    assert face1[0].isclose(Vec2(0, +0.5))
    assert face1[1].isclose(Vec2(0, -0.5))
    assert face1[2].isclose(Vec2(2, -0.5))
    assert face1[3].isclose(Vec2(2, +0.5))
    assert face2[0].isclose(Vec2(2, +0.5))
    assert face2[1].isclose(Vec2(2, -0.5))
    assert face2[2].isclose(Vec2(4, -0.5))
    assert face2[3].isclose(Vec2(4, +0.5))


def test_two_angled_faces():
    t = LinearTrace()
    t.add_station((0, 0), 1, 0.5)
    t.add_station((2, 0), 1, 1)
    t.add_station((4, 2), 1, 1)
    face1, face2 = list(t.faces())
    assert face1[0].isclose(Vec2(0, +0.5))
    assert face1[1].isclose(Vec2(0, -0.5))
    assert face1[2].isclose(Vec2(2.5224077499274835, -0.18469903125906456))
    assert face1[3].isclose(Vec2(1.5936828611675133, 0.3007896423540608))
    assert face2[2].isclose(Vec2(4.353553390593274, 1.6464466094067263))
    assert face2[3].isclose(Vec2(3.646446609406726, 2.353553390593274))


def test_linear_trace_polygon():
    t = LinearTrace()
    t.add_station((0, 0), 1, 1)
    t.add_station((2, 0), 1, 1)
    t.add_station((4, 0), 1, 1)
    polygon = t.polygon()
    assert len(polygon) == 6
    assert polygon[0].isclose(Vec2(0, -0.5))
    assert polygon[-1].isclose(Vec2(0, +0.5))


def test_virtual_entities_added_to_entity_database():
    doc = ezdxf.new()
    msp = doc.modelspace()
    t = LinearTrace()
    t.add_station((0, 0), 1, 1)
    t.add_station((1, 0), 0, 0)

    dxfattribs = {"layer": "TEST"}
    solid = list(t.virtual_entities("SOLID", dxfattribs, doc))[0]
    assert solid.DXFTYPE == "SOLID"
    assert solid.dxf.layer == "TEST"
    assert solid.dxf.handle in doc.entitydb
    msp.add_entity(solid)

    trace = list(t.virtual_entities("TRACE", dxfattribs, doc))[0]
    assert trace.DXFTYPE == "TRACE"
    assert trace.dxf.layer == "TEST"
    assert trace.dxf.handle in doc.entitydb
    msp.add_entity(trace)

    face = list(t.virtual_entities("3DFACE", dxfattribs, doc))[0]
    assert face.DXFTYPE == "3DFACE"
    assert face.dxf.layer == "TEST"
    assert face.dxf.handle in doc.entitydb
    msp.add_entity(face)

    assert len(msp) == 3


def test_issue_191():
    from ezdxf.entities import factory

    e = factory.new(
        "LWPOLYLINE",
        dxfattribs={
            "flags": 1,
        },
    )
    e.set_points(
        [
            (421846.9857097387, -36908.41493252141, 0.0, 50.0, 0.52056705),
            (421846.9857097387, -36908.41493252139, 0.0, 50.0, 0.52056705),
        ]
    )
    trace = TraceBuilder.from_polyline(e, segments=64)
    assert len(trace) == 1
    assert len(list(trace.faces())) == 32


def test_nearly_horizontal_parallel_lines_in_linear_trace_builder():
    width = 30
    trace = LinearTrace()
    trace.add_station((100, 0), width, width)
    trace.add_station((100_000, 0), width, width)
    trace.add_station((0, 0.001), width, width)
    bbox = BoundingBox()
    for face in trace.faces():
        bbox.extend(face)
    assert bbox.extmin.x > -100


def test_nearly_vertical_parallel_lines_in_linear_trace_builder():
    width = 30
    trace = LinearTrace()
    trace.add_station((0, 100), width, width)
    trace.add_station((0, 100_000), width, width)
    trace.add_station((0.001, 0), width, width)
    bbox = BoundingBox()
    for face in trace.faces():
        bbox.extend(face)
    assert bbox.extmin.y > -100


def linear_trace(stations: Iterable[tuple[UVec, float, float]]) -> LinearTrace:
    trace = LinearTrace()
    for point, start_width, end_width in stations:
        trace.add_station(point, start_width, end_width)
    return trace


class TestWidthStepAtJoint:
    """The width changes in steps where the head of an arrow starts, #1352."""

    @pytest.mark.parametrize("width", [0, 0.2])
    def test_straight_arrow(self, width):
        trace = linear_trace([((0, 0), width, width), ((10, 0), 1, 0), ((13, 0), 0, 0)])
        shaft, head = trace.faces()
        w = width / 2
        assert close_vectors(shaft, [(0, w), (0, -w), (10, -w), (10, w)])
        assert close_vectors(head, [(10, 0.5), (10, -0.5), (13, 0), (13, 0)])

    def test_arrow_head_at_the_start(self):
        trace = linear_trace([((0, 0), 0, 1), ((3, 0), 0.2, 0.2), ((13, 0), 0, 0)])
        head, shaft = trace.faces()
        assert close_vectors(head, [(0, 0), (0, 0), (3, -0.5), (3, 0.5)])
        assert close_vectors(shaft, [(3, 0.1), (3, -0.1), (13, -0.1), (13, 0.1)])

    def test_slightly_bent_arrow(self):
        tip = Vec2(10, 0) + Vec2.from_deg_angle(8, 3)
        trace = linear_trace([((0, 0), 0.2, 0.2), ((10, 0), 1, 0), (tip, 0, 0)])
        shaft, head = trace.faces()
        assert close_vectors(shaft, [(0, 0.1), (0, -0.1), (10, -0.1), (10, 0.1)])
        up = Vec2.from_deg_angle(98, 0.5)
        assert close_vectors(head, [(10 + up.x, up.y), (10 - up.x, -up.y), tip, tip])

    def test_segment_without_width_has_no_miter(self):
        # 60 degree bend
        tip = Vec2(10, 0) + Vec2.from_deg_angle(60, 3)
        trace = linear_trace([((0, 0), 0, 0), ((10, 0), 1, 0), (tip, 0, 0)])
        head = list(trace.faces())[1]
        up = Vec2.from_deg_angle(150, 0.5)
        assert close_vectors(head, [(10 + up.x, up.y), (10 - up.x, -up.y), tip, tip])

    def test_segment_with_width_has_no_miter_before_segment_without_width(self):
        # 60 degree bend
        end = Vec2(10, 0) + Vec2.from_deg_angle(60, 3)
        trace = linear_trace([((0, 0), 1, 1), ((10, 0), 0, 0), (end, 0, 0)])
        face = list(trace.faces())[0]
        assert close_vectors(face, [(0, 0.5), (0, -0.5), (10, -0.5), (10, 0.5)])

    @pytest.mark.parametrize("angle", [43, -43])
    def test_big_step_has_no_miter_below_45_degrees(self, angle):
        end = Vec2(10, 0) + Vec2.from_deg_angle(angle, 5)
        trace = linear_trace([((0, 0), 0.7, 0.7), ((10, 0), 1, 1), (end, 0, 0)])
        shaft, _ = trace.faces()
        assert close_vectors(shaft[2:], [(10, -0.35), (10, 0.35)])

    @pytest.mark.parametrize("angle", [10, 43, -43])
    def test_small_step_has_a_miter_at_any_angle(self, angle):
        end = Vec2(10, 0) + Vec2.from_deg_angle(angle, 5)
        trace = linear_trace([((0, 0), 0.72, 0.72), ((10, 0), 1, 1), (end, 0, 0)])
        shaft, head = trace.faces()
        assert shaft[2].isclose(head[1])
        assert shaft[3].isclose(head[0])

    @pytest.mark.parametrize("angle", [47, -47])
    def test_corner_has_a_miter(self, angle):
        end = Vec2(10, 0) + Vec2.from_deg_angle(angle, 5)
        trace = linear_trace([((0, 0), 0.2, 0.2), ((10, 0), 1, 1), (end, 0, 0)])
        shaft, head = trace.faces()
        assert shaft[2].isclose(head[1])
        assert shaft[3].isclose(head[0])
        assert shaft[2].y == pytest.approx(-0.1)
        assert shaft[3].y == pytest.approx(0.1)

    @pytest.mark.parametrize("direction", range(0, 360, 15))
    @pytest.mark.parametrize("angle", [45, -45])
    def test_big_step_has_a_miter_at_exact_45_degrees(self, direction, angle):
        start = Vec2.from_deg_angle(direction, -10)
        end = Vec2.from_deg_angle(direction + angle, 5)
        trace = linear_trace([(start, 0.7, 0.7), ((0, 0), 1, 1), (end, 0, 0)])
        shaft, head = trace.faces()
        assert shaft[2].isclose(head[1])
        assert shaft[3].isclose(head[0])

    def test_exact_width_ratio_has_no_miter(self):
        end = Vec2(10, 0) + Vec2.from_deg_angle(30, 5)
        width = MIN_MITER_RATIO
        trace = linear_trace([((0, 0), width, width), ((10, 0), 1, 1), (end, 0, 0)])
        shaft, _ = trace.faces()
        assert close_vectors(shaft[2:], [(10, -width / 2), (10, width / 2)])

    def test_next_bigger_width_ratio_has_a_miter(self):
        end = Vec2(10, 0) + Vec2.from_deg_angle(30, 5)
        width = MIN_MITER_RATIO + 1e-12
        trace = linear_trace([((0, 0), width, width), ((10, 0), 1, 1), (end, 0, 0)])
        shaft, head = trace.faces()
        assert shaft[2].isclose(head[1])
        assert shaft[3].isclose(head[0])

    def test_closing_joint(self):
        # The path starts and ends in the middle of the bottom edge:
        trace = linear_trace(
            [
                ((5, 0), 1, 1),
                ((10, 0), 1, 1),
                ((10, 5), 1, 1),
                ((0, 5), 1, 1),
                ((0, 0), 0.2, 0.2),
                ((5, 0), 0, 0),
            ]
        )
        faces = list(trace.faces())
        assert close_vectors(faces[0][:2], [(5, 0.5), (5, -0.5)])
        assert close_vectors(faces[-1][2:], [(5, -0.1), (5, 0.1)])


class TestHairlines:
    def test_straight_arrow(self):
        trace = linear_trace(
            [((0, 0), 0, 0), ((5, 0), 0, 0), ((10, 0), 1, 0), ((13, 0), 0, 0)]
        )
        lines = list(trace.hairlines())
        assert len(lines) == 1
        assert close_vectors(lines[0], [(0, 0), (5, 0), (10, 0)])

    def test_double_arrow_and_tail(self):
        trace = linear_trace(
            [((0, 0), 0, 0), ((4, 0), 0, 1), ((6, 0), 0, 0), ((9, 0), 0, 0)]
        )
        lines = list(trace.hairlines())
        assert len(lines) == 2
        assert close_vectors(lines[0], [(0, 0), (4, 0)])
        assert close_vectors(lines[1], [(6, 0), (9, 0)])

    def test_arc(self):
        polyline = LWPolyline()
        polyline.set_points([(0, 0, 0, 0, 1), (10, 0, 1, 0), (13, 0)])
        lines = list(TraceBuilder.from_polyline(polyline).hairlines())
        assert len(lines) == 1
        assert lines[0][0].isclose((0, 0))
        assert lines[0][-1].isclose((10, 0))
        assert all(v.distance((5, 0)) == pytest.approx(5) for v in lines[0])

    def test_trace_with_width(self):
        trace = linear_trace([((0, 0), 1, 0), ((5, 0), 0, 1), ((9, 0), 0, 0)])
        assert list(trace.hairlines()) == []

    def test_small_width_at_large_coordinates(self):
        trace = linear_trace(
            [((1e8 + x, 1e8), 0.01, 0.01) for x in (0, 10, 20)],
        )
        assert list(trace.hairlines()) == []

    def test_small_width_of_an_arc_at_large_coordinates(self):
        polyline = LWPolyline()
        polyline.set_points([(1e8, 1e8, 0.01, 0.01, 1), (1e8 + 10, 1e8)])
        assert list(TraceBuilder.from_polyline(polyline).hairlines()) == []

    def test_segment_without_width_at_large_coordinates(self):
        # The widths shrink to 0 at (3, 1) and grow from 0 at (7, 2):
        points = [(0, 0, 1, 0), (3, 1, 0, 0), (7, 2, 0, 1), (9, 7, 0, 0)]
        trace = linear_trace(
            [((1e8 + x, 1e8 + y), start, end) for x, y, start, end in points]
        )
        lines = list(trace.hairlines())
        assert len(lines) == 1
        assert close_vectors(lines[0], [(1e8 + 3, 1e8 + 1), (1e8 + 7, 1e8 + 2)])


def test_bounding_box_includes_the_arrow_head():
    arrow = LWPolyline()
    arrow.set_points([(0, 0, 0, 0), (10, 0, 1, 0), (13, 0, 0, 0)])
    extents = bbox.extents([arrow])
    assert extents.extmin.isclose((0, -0.5))
    assert extents.extmax.isclose((13, 0.5))


if __name__ == "__main__":
    pytest.main([__file__])
