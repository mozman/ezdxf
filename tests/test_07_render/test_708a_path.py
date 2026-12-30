# Copyright (c) 2020-2023, Manfred Moitzi
# License: MIT License
import pytest
import math

from ezdxf.path import (
    Path,
    make_path,
    converter,
    Command,
    tools,
)
from ezdxf.math import (
    ABS_TOL,
    Vec3,
    Vec2,
    Matrix44,
    Bezier4P,
    Bezier3P,
    ConstructionEllipse,
    close_vectors,
    OCS,
)
from ezdxf.entities import (
    factory,
    DXFEntity,
    Polymesh,
    LWPolyline,
    PolylinePath,
    EdgePath,
    Hatch,
    MPolygon,
)


def test_init():
    path = Path()
    assert path.start == (0, 0)
    assert len(path) == 0
    assert path.end == (0, 0)


def test_if_path_is_empty():
    path = Path()
    assert bool(path) is False, "should work in boolean tests"
    assert not len(path), "len() should work in boolean tests"
    assert len(path) == 0, "len() should be 0"


def test_if_path_is_not_empty():
    path = Path(start=(1, 0))
    path.line_to((2, 0))
    assert bool(path) is True, "should work in boolean tests"
    assert len(path), "len() should work boolean tests"
    assert len(path) > 0, "len() should be > 0"


def test_init_start():
    path = Path(start=(1, 2))
    assert path.start == (1, 2)


def test_if_path_with_only_a_start_point_is_still_empty():
    # Path() can not represent a point with any command
    path = Path(start=(1, 1))
    assert bool(path) is False, "should work in boolean tests"
    assert not len(path), "len() should work in boolean tests"
    assert len(path) == 0, "len() should be 0"


def test_line_to():
    path = Path()
    path.line_to((1, 2, 3))
    assert path[0] == (Vec3(1, 2, 3),)
    assert path.end == (1, 2, 3)


def test_path_requires_a_command_to_represent_a_point():
    path = Path((1, 1))
    path.line_to((1, 1))
    assert bool(path)
    assert len(path) > 0


def test_curve3_to():
    path = Path()
    path.curve3_to((10, 0), (5, 5))
    assert path[0] == ((10, 0), (5, 5))
    assert path.end == (10, 0)


def test_curve4_to():
    path = Path()
    path.curve4_to((1, 2, 3), (0, 1, 0), (0, 2, 0))
    assert path[0] == ((1, 2, 3), (0, 1, 0), (0, 2, 0))
    assert path.end == (1, 2, 3)


def test_user_data_is_none_by_default():
    assert Path().user_data is None


def test_set_and_get_user_data():
    path = Path()
    path.user_data = [1, 2, 3]
    assert path.user_data == [1, 2, 3]


def test_path_clones_share_user_data():
    path = Path()
    data = [1, 2, 3]
    path.user_data = data
    assert path.clone().user_data is data


def test_reversed_path_preserves_user_data():
    path = Path()
    path.user_data = "data"
    path.line_to((1, 2, 3))
    assert path.reversed().user_data == "data"


def test_transformed_path_preserves_user_data():
    path = Path()
    path.user_data = "data"
    path.line_to((1, 2, 3))
    assert path.transform(Matrix44()).user_data == "data"


def test_sub_paths_inherit_parent_user_data():
    path = Path()
    path.user_data = "data"
    path.line_to((1, 2, 3))
    path.move_to((7, 8, 9))
    path.line_to((7, 8, 9))
    assert path.has_sub_paths is True
    for p in path.sub_paths():
        assert p.user_data == "data"


def test_add_curves3():
    path = Path()
    c1 = Bezier3P(Vec2.list(((0, 0), (1, 1), (2, 0))))
    c2 = Bezier3P(Vec2.list(((2, 0), (1, -1), (0, 0))))
    tools.add_bezier3p(path, [c1, c2])
    assert len(path) == 2
    assert path.end == (0, 0)


def test_add_curves4():
    path = Path()
    c1 = Bezier4P(Vec2.list(((0, 0), (0, 1), (2, 1), (2, 0))))
    c2 = Bezier4P(Vec2.list(((2, 0), (2, -1), (0, -1), (0, 0))))
    tools.add_bezier4p(path, [c1, c2])
    assert len(path) == 2
    assert path.end == (0, 0)


def test_add_curves3_with_gap():
    path = Path()
    c1 = Bezier3P(Vec2.list(((0, 0), (1, 1), (2, 0))))
    c2 = Bezier3P(Vec2.list(((2, -1), (3, -2), (0, -1))))
    tools.add_bezier3p(path, [c1, c2])
    assert len(path) == 3  # added a line segment between curves
    assert path.end == (0, -1)


def test_add_curves4_with_gap():
    path = Path()
    c1 = Bezier4P(Vec3.list(((0, 0, 0), (0, 1, 0), (2, 1, 0), (2, 0, 0))))
    c2 = Bezier4P(Vec3.list(((2, -1, 0), (2, -2, 0), (0, -2, 0), (0, -1, 0))))
    tools.add_bezier4p(path, [c1, c2])
    assert len(path) == 3  # added a line segment between curves
    assert path.end == (0, -1, 0)


def test_add_curves3_to_empty_path_does_not_reverse():
    path = Path(start=(0, 0))
    c1 = Bezier3P(Vec2.list(((2, 0), (1, 1), (0, 0))))
    tools.add_bezier3p(path, [c1])
    assert [cmd.type for cmd in path] == [Command.LINE_TO, Command.CURVE3_TO]
    assert path.end == (0, 0, 0)


def test_add_curves4_to_empty_path_does_not_reverse():
    path = Path(start=(0, 0, 0))
    c1 = Bezier4P(Vec3.list(((2, 0, 0), (2, 1, 0), (0, 1, 0), (0, 0, 0))))
    tools.add_bezier4p(path, [c1])
    assert [cmd.type for cmd in path] == [Command.LINE_TO, Command.CURVE4_TO]
    assert path.end == (0, 0, 0)


def test_add_curves3_reverse_connects_to_existing_path_end():
    path = Path((1, 0))
    path.line_to((0, 0))
    c1 = Bezier3P(Vec2.list(((2, 0), (1, 1), (0, 0))))
    tools.add_bezier3p(path, [c1])
    assert [cmd.type for cmd in path] == [Command.LINE_TO, Command.CURVE3_TO]
    assert path.end == (2, 0, 0)


def test_add_curves4_reverse_connects_to_existing_path_end():
    path = Path((1, 0))
    path.line_to((0, 0))
    c1 = Bezier4P(Vec3.list(((2, 0, 0), (2, 1, 0), (0, 1, 0), (0, 0, 0))))
    tools.add_bezier4p(path, [c1])
    assert [cmd.type for cmd in path] == [Command.LINE_TO, Command.CURVE4_TO]
    assert path.end == (2, 0, 0)


class TestSubPath:
    def simple_multi_path(self):
        path = Path(start=(1, 0, 0))
        path.line_to((2, 0, 0))
        path.move_to((3, 0, 0))
        return path

    def test_has_no_sub_paths_by_default(self):
        path = Path()
        assert path.has_sub_paths is False

    def test_first_move_to(self):
        path = Path(start=(1, 0, 0))
        path.move_to((2, 0, 0))
        assert path.start.isclose((2, 0, 0)), "should reset the start point"
        assert len(path) == 0, "should not add a MOVETO cmd as first cmd"
        assert path.has_sub_paths is False

    def test_multiple_first_move_to(self):
        path = Path(start=(1, 0, 0))
        path.move_to((2, 0, 0))
        path.move_to((3, 0, 0))
        path.move_to((4, 0, 0))
        assert path.start.isclose((4, 0, 0)), "should reset the start point"
        assert len(path) == 0, "should not add a MOVETO cmd as first cmd"
        assert path.has_sub_paths is False

    def test_move_to_creates_a_multi_path_object(self):
        path = Path(start=(1, 0, 0))
        path.line_to((2, 0, 0))
        path.move_to((3, 0, 0))
        assert len(path) == 2, "should add a MOVETO cmd as last cmd"
        assert path.has_sub_paths is True, "should be a multi path object"
        assert path.end.isclose((3, 0, 0)), "should end at the MOVETO location"

    def test_merge_multiple_move_to_commands_at_the_end(self):
        path = self.simple_multi_path()
        path.move_to((4, 0, 0))
        path.move_to((4, 0, 0))
        assert (
            len(path) == 2
        ), "should merge multiple MOVETO commands at the end of the path"

    def test_clone_multi_path_object(self):
        path = self.simple_multi_path()
        path2 = path.clone()
        assert path2.has_sub_paths
        assert path.end == path2.end

    def test_cant_detect_orientation_of_multi_path_object(self):
        path = self.simple_multi_path()
        pytest.raises(TypeError, path.has_clockwise_orientation)

    def test_cant_convert_multi_path_object_to_clockwise_orientation(self):
        path = self.simple_multi_path()
        pytest.raises(TypeError, path.clockwise)

    def test_cant_convert_multi_path_object_to_ccw_orientation(self):
        path = self.simple_multi_path()
        pytest.raises(TypeError, path.counter_clockwise)

    def test_approximate_multi_path_object(self):
        path = self.simple_multi_path()
        vertices = list(path.approximate())
        assert len(vertices) == 3

    def test_flatten_multi_path_object(self):
        path = self.simple_multi_path()
        vertices = list(path.flattening(0.1))
        assert len(vertices) == 3

    def test_multi_path_object_to_wcs(self):
        path = self.simple_multi_path()
        path.to_wcs(OCS(), 0)
        assert path.end.isclose((3, 0, 0))

    def test_transform_multi_path_object(self):
        path = self.simple_multi_path()
        m = Matrix44.translate(1, 1, 1)
        path2 = path.transform(m)
        assert path.end.isclose((3, 0, 0))
        assert path2.has_sub_paths is True
        assert path2.end.isclose((4, 1, 1))

    def test_sub_paths_from_single_path_object(self):
        path = Path(start=(1, 2, 3))
        paths = list(path.sub_paths())
        assert len(paths) == 1
        s0 = paths[0]
        assert s0.start == (1, 2, 3)
        assert s0.end == (1, 2, 3)
        assert s0.has_sub_paths is False
        assert len(s0) == 0

    def test_sub_paths_from_multi_path_object(self):
        path = self.simple_multi_path()
        s0, s1 = path.sub_paths()
        assert s0.start == (1, 0, 0)
        assert s0.end == (2, 0, 0)
        assert s0.has_sub_paths is False
        assert len(s0) == 1

        assert s1.start == (3, 0, 0)
        assert s1.end == (3, 0, 0)
        assert len(s1) == 0
        assert s1.has_sub_paths is False


def test_add_spline():
    from ezdxf.math import BSpline

    spline = BSpline.from_fit_points([(2, 0), (4, 1), (6, -1), (8, 0)])
    path = Path()
    tools.add_spline(path, spline)
    assert path.start == (2, 0)
    assert path.end == (8, 0)

    # set start point to end of spline
    path = Path(start=(8, 0))
    # an empty path is not reversed, but connected by a line segment
    tools.add_spline(path, spline, reset=False)
    assert path.start == (8, 0)
    assert path.end == (8, 0)
    assert path[0].type == Command.LINE_TO
    assert path[0].end == (2, 0)

    path = Path()
    # add a line segment from (0, 0) to start of spline
    tools.add_spline(path, spline, reset=False)
    assert path.start == (0, 0)
    assert path.end == (8, 0)


def test_from_spline():
    spline = factory.new("SPLINE")
    spline.fit_points = [(2, 0), (4, 1), (6, -1), (8, 0)]
    path = make_path(spline)
    assert path.start.isclose((2, 0))
    assert path.end.isclose((8, 0))


def test_add_ellipse():
    from ezdxf.math import ConstructionEllipse

    ellipse = ConstructionEllipse(
        center=(3, 0),
        major_axis=(1, 0),
        ratio=0.5,
        start_param=0,
        end_param=math.pi,
    )
    path = Path()
    tools.add_ellipse(path, ellipse)
    assert path.start.isclose((4, 0))
    assert path.end.isclose((2, 0))

    # set start point to end of ellipse
    path = Path(start=(2, 0))
    # an empty path is not reversed, but connected by a line segment
    tools.add_ellipse(path, ellipse, reset=False)
    assert path.start.isclose((2, 0))
    assert path.end.isclose((2, 0))
    assert path[0].type == Command.LINE_TO
    assert path[0].end.isclose((4, 0))

    path = Path()
    # add a line segment from (0, 0) to start of ellipse
    tools.add_ellipse(path, ellipse, reset=False)
    assert path.start.isclose((0, 0))
    assert path.end.isclose((2, 0))


def test_raises_type_error_for_unsupported_objects():
    with pytest.raises(TypeError):
        make_path(DXFEntity())
    with pytest.raises(TypeError):
        make_path(Polymesh.new(dxfattribs={"flags": Polymesh.POLYMESH}))
    with pytest.raises(TypeError):
        make_path(Polymesh.new(dxfattribs={"flags": Polymesh.POLYFACE}))


def test_from_ellipse():
    ellipse = factory.new(
        "ELLIPSE",
        dxfattribs={
            "center": (3, 0),
            "major_axis": (1, 0),
            "ratio": 0.5,
            "start_param": 0,
            "end_param": math.pi,
        },
    )
    path = make_path(ellipse)
    assert path.start.isclose((4, 0))
    assert path.end.isclose((2, 0))


def test_from_arc():
    arc = factory.new(
        "ARC",
        dxfattribs={
            "center": (1, 0, 0),
            "radius": 1,
            "start_angle": 0,
            "end_angle": 180,
        },
    )
    path = make_path(arc)
    assert path.start.isclose((2, 0))
    assert path.end.isclose((0, 0))


@pytest.mark.parametrize("radius", [1, -1])
def test_from_circle(radius):
    circle = factory.new(
        "CIRCLE",
        dxfattribs={
            "center": (1, 0, 0),
            "radius": radius,
        },
    )
    path = make_path(circle)
    assert path.start.isclose((2, 0))
    assert path.end.isclose((2, 0))
    assert path.is_closed is True


def test_from_circle_with_zero_radius():
    circle = factory.new(
        "CIRCLE",
        dxfattribs={
            "center": (1, 0, 0),
            "radius": 0,
        },
    )
    path = make_path(circle)
    assert len(path) == 0


def test_from_line():
    start = Vec3(1, 2, 3)
    end = Vec3(4, 5, 6)
    line = factory.new("LINE", dxfattribs={"start": start, "end": end})
    path = make_path(line)
    assert path.start.isclose(start)
    assert path.end.isclose(end)


@pytest.mark.parametrize("dxftype", ["SOLID", "TRACE", "3DFACE"])
def test_from_quadrilateral_with_4_points(dxftype):
    entity = factory.new(dxftype)
    entity.dxf.vtx0 = (0, 0, 0)
    entity.dxf.vtx1 = (1, 0, 0)
    entity.dxf.vtx2 = (1, 1, 0)
    entity.dxf.vtx3 = (0, 1, 0)
    path = make_path(entity)
    assert path.start == (0, 0, 0)
    assert path.is_closed is True
    assert len(list(path.approximate())) == 5


@pytest.mark.parametrize("dxftype", ["SOLID", "TRACE", "3DFACE"])
def test_from_quadrilateral_with_3_points(dxftype):
    entity = factory.new(dxftype)
    entity.dxf.vtx0 = (0, 0, 0)
    entity.dxf.vtx1 = (1, 0, 0)
    entity.dxf.vtx2 = (1, 1, 0)
    entity.dxf.vtx3 = (1, 1, 0)  # last two points are equal
    path = make_path(entity)
    assert path.is_closed is True
    assert len(list(path.approximate())) == 4


def test_lwpolyline_lines():
    from ezdxf.entities import LWPolyline

    pline = LWPolyline()
    pline.append_points([(1, 1), (2, 1), (2, 2)], format="xy")
    path = make_path(pline)
    assert path.start.isclose((1, 1))
    assert path.end.isclose((2, 2))
    assert len(path) == 2

    pline.dxf.elevation = 1.0
    path = make_path(pline)
    assert path.start.isclose((1, 1, 1))
    assert path.end.isclose((2, 2, 1))


POINTS = [
    (0, 0, 0),
    (3, 0, -1),
    (6, 0, 0),
    (9, 0, 0),
    (9, -3, 0),
]


def test_make_path_from_lwpolyline_with_bulges():
    pline = LWPolyline()
    pline.closed = True
    pline.append_points(POINTS, format="xyb")
    path = make_path(pline)
    assert path.start == (0, 0)
    assert path.end == (0, 0)  # closed
    assert any(cmd.type == Command.CURVE4_TO for cmd in path)


def test_make_path_from_full_circle_lwpolyline():
    pline = LWPolyline()
    pline.closed = True
    pline.append_points([(0, 0, 1), (1, 0, 1)], format="xyb")
    path = make_path(pline)
    assert path.start.isclose((0, 0))
    assert path.end.isclose((0, 0))
    assert len(path) == 4
    assert any(cmd.type == Command.CURVE4_TO for cmd in path)
    vertices = list(path.flattening(0.1, segments=16))
    assert len(vertices) == 65


def test_make_path_from_full_circle_lwpolyline_issue_424():
    pline = LWPolyline()
    pline.closed = True
    points = [
        (39_482_129.9462793, 3_554_328.753243976, 1.0),
        (39_482_129.95781776, 3_554_328.753243976, 1.0),
    ]
    pline.append_points(points, format="xyb")
    path = make_path(pline)
    assert len(path) == 4


S_SHAPE = [
    (0, 0, 0),
    (5, 0, 1),
    (5, 1, 0),
    (0, 1, -1),
    (0, 2, 0),
    (5, 2, 0),
]


def test_lwpolyline_s_shape():
    from ezdxf.entities import LWPolyline

    pline = LWPolyline()
    pline.append_points(S_SHAPE, format="xyb")
    path = make_path(pline)
    assert path.start == (0, 0)
    assert path.end == (5, 2)  # closed
    assert any(cmd.type == Command.CURVE4_TO for cmd in path)


def test_polyline_lines():
    from ezdxf.entities import Polyline

    pline = Polyline()
    pline.append_formatted_vertices([(1, 1), (2, 1), (2, 2)], format="xy")
    path = make_path(pline)
    assert path.start == (1, 1)
    assert path.end == (2, 2)
    assert len(path) == 2

    pline.dxf.elevation = (0, 0, 1)
    path = make_path(pline)
    assert path.start == (1, 1, 1)
    assert path.end == (2, 2, 1)


def test_polyline_with_bulges():
    from ezdxf.entities import Polyline

    pline = Polyline()
    pline.close(True)
    pline.append_formatted_vertices(POINTS, format="xyb")
    path = make_path(pline)
    assert path.start == (0, 0)
    assert path.end == (0, 0)  # closed
    assert any(cmd.type == Command.CURVE4_TO for cmd in path)


def test_3d_polyline():
    from ezdxf.entities import Polyline

    pline = Polyline.new(dxfattribs={"flags": Polyline.POLYLINE_3D})
    pline.append_vertices([(1, 1, 1), (2, 1, 3), (2, 2, 2)])
    path = make_path(pline)
    assert path.start == (1, 1, 1)
    assert path.end == (2, 2, 2)
    assert len(path) == 2


@pytest.mark.parametrize("flags", [0, 8])  # 2D and 3D polyline
def test_polyline_ignores_spline_frame_control_points(flags):
    from ezdxf.entities import Polyline

    pline = Polyline.new(
        dxfattribs={"flags": flags | Polyline.SPLINE_FIT_VERTICES_ADDED}
    )
    # vertex flags: 8 = curve vertex, 16 = spline frame control point
    pline.append_vertices([(0, 0), (2, 1), (4, 0)], dxfattribs={"flags": 8})
    pline.append_vertices([(0, 0), (2, 2), (4, 0)], dxfattribs={"flags": 16})

    path = make_path(pline)
    assert list(path.control_vertices()) == Vec3.list([(0, 0), (2, 1), (4, 0)])


POLYLINE_POINTS = [
    # x, y, b
    (0, 0, 0),
    (2, 2, -1),
    (4, 0, 1),
    (6, 0, 0),
]


class TestPathFromBoundaryWithElevationAndFlippedExtrusion:
    @pytest.fixture
    def hatch(self):
        return Hatch.new(
            dxfattribs={
                "elevation": (0, 0, 4),
                "extrusion": (0, 0, -1),
            }
        )

    def test_from_hatch_polyline_path(self, hatch):
        hatch.paths.add_polyline_path(POLYLINE_POINTS)
        path = make_path(hatch)
        assert path.has_curves is True
        assert len(path) > 5
        assert all(math.isclose(v.z, -4) for v in path.control_vertices())


def test_approximate_lines():
    path = Path()
    path.line_to((1, 1))
    path.line_to((2, 0))
    vertices = list(path.approximate())
    assert len(vertices) == 3
    assert vertices[0] == path.start == (0, 0)
    assert vertices[2] == path.end == (2, 0)


def test_approximate_curves():
    path = Path()
    path.curve3_to((2, 0), (1, 1))
    path.curve4_to((3, 0), (2, 1), (3, 1))
    vertices = list(path.approximate(20))
    assert len(vertices) == 41
    assert vertices[0] == (0, 0)
    assert vertices[-1] == (3, 0)


def test_path_from_hatch_polyline_path_without_bulge():
    polyline_path = PolylinePath()
    polyline_path.set_vertices([(0, 0), (0, 1), (1, 1), (1, 0)], is_closed=False)
    path = converter.from_hatch_polyline_path(polyline_path)
    assert len(path) == 3
    assert path.start == (0, 0)
    assert path.end == (1, 0)

    polyline_path.is_closed = True
    path = converter.from_hatch_polyline_path(polyline_path)
    assert len(path) == 4
    assert path.start == (0, 0)
    assert path.end == (0, 0)


def test_path_from_hatch_polyline_path_with_bulge():
    polyline_path = PolylinePath()
    polyline_path.set_vertices([(0, 0), (1, 0, 0.5), (2, 0), (3, 0)], is_closed=False)
    path = converter.from_hatch_polyline_path(polyline_path)
    assert len(path) == 4
    assert path.start == (0, 0)
    assert path.end == (3, 0)

    assert path[1].type == Command.CURVE4_TO
    assert path[1].end.isclose((1.5, -0.25))


@pytest.fixture
def p1():
    path = Path()
    path.line_to((2, 0))
    path.curve4_to((4, 0), (2, 1), (4, 1))  # end, ctrl1, ctrl2
    path.curve3_to((6, 0), (5, -1))  # end, ctrl
    return path


def test_path_cloning(p1):
    p2 = p1.clone()
    for cmd1, cmd2 in zip(p1, p2):
        assert cmd1 == cmd2

    # but have different command lists:
    p2.line_to((4, 4))
    assert len(p2) == len(p1) + 1


def test_approximate_line_curves(p1):
    vertices = list(p1.approximate(20))
    assert len(vertices) == 42
    assert vertices[0].isclose((0, 0))
    assert vertices[-1].isclose((6, 0))


def test_transform(p1):
    p2 = p1.transform(Matrix44.translate(1, 1, 0))
    assert p2.start.isclose((1, 1))
    assert p2[0].end.isclose((3, 1))  # line to location
    assert p2[1].end.isclose((5, 1))  # cubic to location
    assert p2[1].ctrl1.isclose((3, 2))  # cubic ctrl1
    assert p2[1].ctrl2.isclose((5, 2))  # cubic ctrl2
    assert p2[2].end.isclose((7, 1))  # quadratic to location
    assert p2[2].ctrl.isclose((6, 0))  # quadratic ctrl
    assert p2.end.isclose((7, 1))


def test_control_vertices(p1):
    vertices = list(p1.control_vertices())
    assert close_vectors(
        vertices, [(0, 0), (2, 0), (2, 1), (4, 1), (4, 0), (5, -1), (6, 0)]
    )
    path = Path()
    assert len(list(path.control_vertices())) == 0
    assert list(path.control_vertices()) == list(path.approximate(2))
    path = converter.from_vertices([(0, 0), (1, 0)])
    assert len(list(path.control_vertices())) == 2


def test_has_clockwise_orientation():
    # basic has_clockwise_orientation() function is tested in:
    # test_617_clockwise_orientation
    path = converter.from_vertices([(0, 0), (1, 0), (1, 1), (0, 1)])
    assert path.has_clockwise_orientation() is False

    path = Path()
    path.line_to((2, 0))
    path.curve4_to((4, 0), (2, 1), (4, 1))  # end, ctrl1, ctrl2
    assert path.has_clockwise_orientation() is True


class TestReversePath:
    def test_reversing_empty_path(self):
        p = Path()
        assert len(p.reversed()) == 0

    def test_reversing_one_line(self):
        p = Path()
        p.line_to((1, 0))
        p2 = list(p.reversed().control_vertices())
        assert close_vectors(p2, [(1, 0), (0, 0)])

    def test_reversing_one_curve3(self):
        p = Path()
        p.curve3_to((3, 0), (1.5, 1))
        p2 = list(p.reversed().control_vertices())
        assert close_vectors(p2, [(3, 0), (1.5, 1), (0, 0)])

    def test_reversing_one_curve4(self):
        p = Path()
        p.curve4_to((3, 0), (1, 1), (2, 1))
        p2 = list(p.reversed().control_vertices())
        assert close_vectors(p2, [(3, 0), (2, 1), (1, 1), (0, 0)])

    def test_reversing_path_ctrl_vertices(self, p1):
        p2 = p1.reversed()
        assert close_vectors(
            p2.control_vertices(), reversed(list(p1.control_vertices()))
        )

    def test_reversing_path_approx(self, p1):
        p2 = p1.reversed()
        v1 = list(p1.approximate())
        v2 = list(p2.approximate())
        assert close_vectors(v1, reversed(v2))

    def test_reversing_multi_path(self):
        p = Path()
        p.line_to((1, 0, 0))
        p.move_to((2, 0, 0))
        p.line_to((3, 0, 0))
        r = p.reversed()
        assert r.has_sub_paths is True
        assert len(r) == 3
        assert r.start == (3, 0, 0)
        assert r.end == (0, 0, 0)

        r0, r1 = r.sub_paths()
        assert r0.start == (3, 0, 0)
        assert r0.end == (2, 0, 0)
        assert r1.start == (1, 0, 0)
        assert r1.end == (0, 0, 0)

    def test_reversing_multi_path_with_a_move_to_cmd_at_the_end(self):
        p = Path()
        p.line_to((1, 0, 0))
        p.move_to((2, 0, 0))
        # The last move_to will become the first move_to.
        # A move_to as first command just moves the start point.
        r = p.reversed()
        assert len(r) == 1
        assert r.start == (1, 0, 0)
        assert r.end == (0, 0, 0)
        assert r.has_sub_paths is False


def test_cw_and_ccw_orientation(p1):
    from ezdxf.math import has_clockwise_orientation

    cw_path = p1.clockwise()
    ccw_path = p1.counter_clockwise()
    assert has_clockwise_orientation(cw_path.control_vertices()) is True
    assert has_clockwise_orientation(ccw_path.control_vertices()) is False


@pytest.fixture
def edge_path():
    ep = EdgePath()
    ep.add_line(
        (70.79594401862802, 38.81021154906707),
        (61.49705431814723, 38.81021154906707),
    )
    ep.add_ellipse(
        center=(49.64089977339618, 36.43095770602131),
        major_axis=(16.69099826506408, 6.96203799241026),
        ratio=0.173450304570581,
        start_angle=348.7055398636587,
        end_angle=472.8737032507014,
        ccw=True,
    )
    ep.add_line(
        (47.21845383585098, 38.81021154906707),
        (32.00406637283394, 38.81021154906707),
    )
    ep.add_arc(
        center=(27.23255482392775, 37.32841621274949),
        radius=4.996302620946588,
        start_angle=17.25220809399113,
        end_angle=162.7477919060089,
        ccw=True,
    )
    ep.add_line(
        (22.46104327502155, 38.81021154906707),
        (15.94617981131185, 38.81021154906707),
    )
    ep.add_line(
        (15.94617981131185, 38.81021154906707),
        (15.94617981131185, 17.88970141145027),
    )
    ep.add_line(
        (15.94617981131185, 17.88970141145027),
        (22.07965616927404, 17.88970141145026),
    )
    ep.add_spline(
        control_points=[
            (22.07965616927404, 17.88970141145027),
            (23.44151487263461, 19.56130038573538),
            (28.24116384863678, 24.26061858002495),
            (35.32501805918895, 14.41241846270862),
            (46.6153937930182, 11.75667640124574),
            (47.53794331191931, 23.11460620899234),
            (51.8076764251228, 12.06821526039212),
            (60.37405963053161, 14.60131364832752),
            (63.71393926002737, 20.24075830571701),
            (67.36423789268184, 19.07462271006858),
            (68.72358721334537, 17.88970141145026),
        ],
        knot_values=[
            2.825276861104652,
            2.825276861104652,
            2.825276861104652,
            2.825276861104652,
            8.585563484895022,
            22.93271064560279,
            29.77376253023298,
            35.89697937194972,
            41.26107011625705,
            51.23489795733507,
            54.82267350174899,
            59.57512798605262,
            59.57512798605262,
            59.57512798605262,
            59.57512798605262,
        ],
        degree=3,
        periodic=0,
    )
    ep.add_line(
        (68.72358721334535, 17.88970141145027),
        (70.79594401862802, 17.88970141145027),
    )
    ep.add_line(
        (70.79594401862802, 17.88970141145027),
        (70.79594401862802, 38.81021154906707),
    )
    return ep


def test_from_edge_path(edge_path):
    path = converter.from_hatch_edge_path(edge_path)
    assert path.has_sub_paths is False
    assert len(path) == 19


def test_from_edge_path_with_two_closed_loops():
    ep = EdgePath()
    # 1st loop: closed segments
    ep.add_line((0, 0), (0, 1))
    ep.add_line((0, 1), (1, 1))
    ep.add_line((1, 1), (0, 1))
    ep.add_line((0, 1), (0, 0))

    # 2nd loop: closed segments
    ep.add_line((2, 0), (3, 0))
    ep.add_line((3, 0), (3, 1))
    ep.add_line((3, 1), (2, 1))
    ep.add_line((2, 1), (2, 0))
    path = converter.from_hatch_edge_path(ep)
    assert path.has_sub_paths is True, "should return a multi-path"
    assert len(list(path.sub_paths())) == 2, "expected two sub paths"


LOOP = Vec2(0, 0), Vec2(1, 0), Vec2(1, 1), Vec2(0, 1)
A, B, C, D = LOOP


def test_edge_path_loops_with_gaps_should_be_closed():
    # behavior based on issue #706
    ep = EdgePath()
    ep.add_line(A, B)  # gap B -> C
    ep.add_line(C, D)  # gap D -> A
    path = converter.from_hatch_edge_path(ep)
    assert len(path) == 4
    assert path.is_closed is True, "expected a closed loop"


@pytest.mark.parametrize(
    "e0,e1,e2,e3",
    [
        [(A, B), (B, C), (C, D), (D, A)],  # case 0: consecutive order
        #    0---->  1---->  2---->        # end - start
        # <--------------------------3
        [(D, C), (C, B), (B, A), (A, D)],  # case 1: reversed order
        [(A, B), (C, B), (C, D), (D, A)],  # case 2
        #    0------->       2---->        # 0: end - end, reversing (C, B)
        #         1------->                # 1: end - start
        # <--------------------------3
        [(A, B), (C, B), (D, C), (D, A)],  # case 3
        #    0------->    2------->        # 0: end - end, reversing (C, B)
        #         1---------->             # 1: end - end
        # <--------------------------3
        [(A, B), (D, A), (D, C), (B, C)],  # case 4
        # 0---------->       2------->     # 0: start - end; 2: end - end, rev: B, C
        #         1------->                # 1: start - start
        #    <--------------------3
        [(A, B), (D, A), (D, C), (C, B)],  # case 5
        # 0---------->       2---->        # 0: start - end
        #         1------->                # 1: start - start
        #    <-----------------------3
        [(A, B), (D, A), (C, D), (B, C)],  # case 6
        # 0---------->    2---------->     # 0: start - end
        #         1---------->             # 1: start - end
        #    <--------------------3
        [(A, B), (B, C), (A, D), (C, D)],  # case 7
        #    0---->          2------->     # 0: start - end
        # <---------------1                # 1: start - start
        #            <------------3
    ],
)
def test_edge_path_closed_loop(e0, e1, e2, e3):
    ep = EdgePath()
    ep.add_line(e0[0], e0[1])
    ep.add_line(e1[0], e1[1])
    ep.add_line(e2[0], e2[1])
    ep.add_line(e3[0], e3[1])
    path = converter.from_hatch_edge_path(ep)
    assert len(list(path.sub_paths())) == 1, "expected one closed loop"
    assert len(list(path.control_vertices())) == 5
    assert path.is_closed is True, "expected a closed loop"


class TestPathFromEdgePathWithElevationAndFlippedExtrusion:
    def test_line_edge(self):
        ep = EdgePath()
        ep.add_line(A, B)
        ep.add_line(B, C)
        ep.add_line(C, D)
        ep.add_line(D, A)
        path = converter.from_hatch_edge_path(ep, ocs=OCS((0, 0, -1)), elevation=4)
        assert len(list(path.sub_paths())) == 1, "expected one closed loop"
        assert len(list(path.control_vertices())) == 5
        assert all(math.isclose(v.z, -4) for v in path.control_vertices())
        assert path.is_closed is True, "expected a closed loop"

    def test_arc_edge(self):
        ep = EdgePath()
        ep.add_arc(
            center=(5.0, 5.0),
            radius=5.0,
            start_angle=0,
            end_angle=90,
            ccw=True,
        )
        ep.add_line((5, 10), (10, 5))
        path = converter.from_hatch_edge_path(ep, ocs=OCS((0, 0, -1)), elevation=4)
        assert len(path) == 2
        assert all(math.isclose(v.z, -4) for v in path.control_vertices())

    def test_ellipse_edge(self):
        ep = EdgePath()
        ep.add_ellipse(
            center=(5.0, 5.0),
            major_axis=(5.0, 0.0),
            ratio=1,
            start_angle=0,
            end_angle=90,
            ccw=True,
        )
        ep.add_line((5, 10), (10, 5))
        path = converter.from_hatch_edge_path(ep, ocs=OCS((0, 0, -1)), elevation=4)
        assert len(path) == 2
        assert all(math.isclose(v.z, -4) for v in path.control_vertices())

    def test_spline_edge(self):
        ep = EdgePath()
        ep.add_spline(fit_points=[(10, 5), (8, 5), (6, 8), (5, 10)])
        ep.add_line((5, 10), (10, 5))
        path = converter.from_hatch_edge_path(ep, ocs=OCS((0, 0, -1)), elevation=4)
        assert len(path) > 2
        assert all(math.isclose(v.z, -4) for v in path.control_vertices())

    def test_from_complex_edge_path(self, edge_path):
        path = converter.from_hatch_edge_path(
            edge_path, ocs=OCS((0, 0, -1)), elevation=4
        )
        assert path.has_sub_paths is False
        assert len(path) == 19
        assert all(math.isclose(v.z, -4) for v in path.control_vertices())


def test_extend_path_by_another_none_empty_path():
    p0 = Path((1, 0, 0))
    p0.line_to((2, 0, 0))
    p1 = Path((3, 0, 0))
    p1.line_to((3, 0, 0))
    p0.extend_multi_path(p1)
    assert p0.has_sub_paths is True
    assert p0.start == (1, 0, 0)
    assert p0.end == (3, 0, 0)


def test_extend_path_by_another_single_path():
    path = Path((1, 0, 0))
    path.line_to((2, 0, 0))
    p1 = Path((3, 0, 0))
    p1.line_to((4, 0, 0))
    path.extend_multi_path(p1)
    assert path.has_sub_paths is True
    assert path.start == (1, 0, 0)
    assert path.end == (4, 0, 0)


def test_extend_path_by_another_multi_path():
    path = Path((1, 0, 0))
    path.line_to((2, 0, 0))
    p1 = Path((3, 0, 0))
    p1.line_to((4, 0, 0))
    p1.move_to((5, 0, 0))
    path.extend_multi_path(p1)
    assert path.has_sub_paths is True
    assert path.start == (1, 0, 0)
    assert path.end == (5, 0, 0)


def test_append_empty_path():
    path = Path((1, 0, 0))
    path.line_to((2, 0, 0))
    start = path.start
    end = path.end
    path.append_path(Path())
    assert start == path.start and end == path.end, "path should be unchanged"


@pytest.mark.parametrize("method_name", ["append_path", "extend_multi_path"])
def test_rejects_self_concatenation(method_name):
    path = Path((0, 0))
    path.line_to((1, 0))
    path.curve3_to((2, 0), (1.5, 1))
    path.move_to((3, 0))
    path.line_to((4, 0))
    state = _path_state(path)
    with pytest.raises(ValueError, match="cannot append a path to itself"):
        getattr(path, method_name)(path)
    assert _path_state(path) == state


@pytest.mark.parametrize("method_name", ["append_path", "extend_multi_path"])
def test_rejects_self_concatenation_of_empty_path(method_name):
    path = Path((1, 2))
    with pytest.raises(ValueError):
        getattr(path, method_name)(path)
    assert len(path) == 0
    assert path.start == (1, 2)


def test_append_path_preserves_curves_and_sub_paths():
    path = Path((0, 0))
    path.curve3_to((2, 0), (1, 1))
    other = Path((2, 0))
    other.curve4_to((4, 0), (2.5, 1), (3.5, 1))
    other.move_to((5, 0))
    other.line_to((6, 0))
    path.append_path(other)
    assert path.command_codes() == [
        Command.CURVE3_TO,
        Command.CURVE4_TO,
        Command.MOVE_TO,
        Command.LINE_TO,
    ]
    assert path._start_index == [1, 3, 6, 7]
    assert path.has_sub_paths is True
    assert path.end == (6, 0)


def test_sub_paths_preserves_curves():
    path = Path((1, 2))
    path.curve3_to((3, 4), (2, 5))
    path.move_to((6, 7))
    path.curve4_to((9, 8), (7, 1), (8, 9))
    sub0, sub1 = path.sub_paths()
    assert sub0.command_codes() == [Command.CURVE3_TO]
    assert sub0.control_vertices() == [Vec3(1, 2), Vec3(2, 5), Vec3(3, 4)]
    assert sub0.user_data is path.user_data
    assert sub1.command_codes() == [Command.CURVE4_TO]
    assert sub1.control_vertices() == [
        Vec3(6, 7),
        Vec3(7, 1),
        Vec3(8, 9),
        Vec3(9, 8),
    ]
    assert sub1.user_data is path.user_data


def test_append_path_without_a_gap():
    p1 = Path((1, 0, 0))
    p1.line_to((2, 0, 0))
    p2 = Path((2, 0, 0))
    p2.line_to((3, 0, 0))
    p1.append_path(p2)
    assert p1.start == (1, 0)
    assert p1.end == (3, 0)
    assert len(p1) == 2


def test_append_path_with_a_gap():
    p1 = Path((1, 0, 0))
    p1.line_to((2, 0, 0))
    p2 = Path((3, 0, 0))
    p2.line_to((4, 0, 0))
    p1.append_path(p2)
    assert p1.start == (1, 0)
    assert p1.end == (4, 0)
    assert len(p1) == 3


class TestCloseSubPath:
    def test_close_last_sub_path(self):
        p = Path()
        p.line_to((1, 0, 0))
        p.move_to((2, 0, 0))
        p.line_to((3, 0, 0))
        p.close_sub_path()
        assert p.end == (2, 0, 0)

    def test_does_nothing_if_last_sub_path_is_closed(self):
        p = Path()
        p.line_to((1, 0, 0))
        p.move_to((2, 0, 0))
        p.line_to((3, 0, 0))
        p.line_to((2, 0, 0))
        assert len(p) == 4
        p.close_sub_path()
        assert len(p) == 4
        assert p.end == (2, 0, 0)

    def test_does_nothing_if_last_sub_path_is_empty(self):
        p = Path()
        p.line_to((1, 0, 0))
        p.move_to((2, 0, 0))
        assert len(p) == 2
        p.close_sub_path()
        assert len(p) == 2
        assert p.end == (2, 0, 0)

    def test_close_single_path(self):
        p = Path((1, 0, 0))
        p.line_to((3, 0, 0))
        p.close_sub_path()
        assert p.end == (1, 0, 0)


@pytest.mark.parametrize("method_name", ["close", "close_sub_path"])
@pytest.mark.parametrize("start", [(0, 0), (1, 2)])
def test_close_does_nothing_for_empty_path(start, method_name):
    path = Path(start)
    getattr(path, method_name)()
    assert len(path) == 0
    assert path.has_lines is False
    assert path.is_closed is False
    assert path.start == Vec3(start)


def _path_state(path):
    return (
        path.start,
        path.end,
        path.command_codes(),
        path.control_vertices(),
    )


def _line_path():
    path = Path()
    path.line_to((1, 0))
    return path


def _curve_path():
    path = Path()
    path.curve3_to((2, 0), (1, 1))
    return path


NON_FINITE_POINTS = [
    (math.nan, 0, 0),
    (0, math.inf, 0),
    (0, 0, -math.inf),
]


@pytest.mark.parametrize("point", NON_FINITE_POINTS)
def test_path_rejects_non_finite_start(point):
    with pytest.raises(ValueError):
        Path(point)


def test_path_rejects_invalid_start_type():
    with pytest.raises(TypeError):
        Path("invalid")


@pytest.mark.parametrize("point", NON_FINITE_POINTS)
def test_start_setter_rejects_non_finite_point(point):
    path = Path((1, 2))
    with pytest.raises(ValueError):
        path.start = point
    assert path.start == (1, 2)

    path = Path()
    with pytest.raises(ValueError):
        path.start = point
    assert path.start == (0, 0)


@pytest.mark.parametrize("point", NON_FINITE_POINTS)
def test_line_to_rejects_non_finite_point(point):
    path = Path((1, 2))
    path.line_to((3, 4))
    state = _path_state(path)
    with pytest.raises(ValueError):
        path.line_to(point)
    assert _path_state(path) == state


@pytest.mark.parametrize("point", NON_FINITE_POINTS)
def test_move_to_rejects_non_finite_point(point):
    path = Path((1, 2))
    path.line_to((3, 4))
    state = _path_state(path)
    with pytest.raises(ValueError):
        path.move_to(point)
    assert _path_state(path) == state

    path = Path((1, 2))
    with pytest.raises(ValueError):
        path.move_to(point)
    assert path.start == (1, 2)


@pytest.mark.parametrize("point", NON_FINITE_POINTS)
@pytest.mark.parametrize("index", [0, 1])
def test_curve3_to_rejects_non_finite_coordinate(point, index):
    args = [(2, 0), (1, 1)]
    args[index] = point
    path = Path((1, 2))
    path.line_to((3, 4))
    state = _path_state(path)
    with pytest.raises(ValueError):
        path.curve3_to(*args)
    assert _path_state(path) == state


@pytest.mark.parametrize("point", NON_FINITE_POINTS)
@pytest.mark.parametrize("index", [0, 1, 2])
def test_curve4_to_rejects_non_finite_coordinate(point, index):
    args = [(2, 0), (1, 1), (1, 2)]
    args[index] = point
    path = Path((1, 2))
    path.line_to((3, 4))
    state = _path_state(path)
    with pytest.raises(ValueError):
        path.curve4_to(*args)
    assert _path_state(path) == state


def test_append_path_element_rejects_non_finite_coordinate():
    from ezdxf.path import LineTo

    path = Path((1, 2))
    path.line_to((3, 4))
    state = _path_state(path)
    with pytest.raises(ValueError):
        path.append_path_element(LineTo((math.nan, 0)))
    assert _path_state(path) == state


def test_from_vertices_and_commands_preserves_user_data_for_empty_path():
    data = ["data"]
    path = Path.from_vertices_and_commands([], [], user_data=data)
    assert len(path) == 0
    assert path.user_data is data


def test_close_sub_path_rejects_inconsistent_multi_path_state():
    path = Path((0, 0))
    path.line_to((1, 0))
    path._has_sub_paths = True
    with pytest.raises(ValueError, match="required MOVE_TO command not found"):
        path.close_sub_path()


def test_start_setter_checks_empty_path_before_point_validation():
    path = Path((1, 2))
    path.line_to((3, 4))
    state = _path_state(path)
    for location in [(math.nan, 0), "invalid"]:
        with pytest.raises(ValueError, match=r"^Requires an empty path\.$"):
            path.start = location
    assert _path_state(path) == state


@pytest.mark.parametrize("segments", [0, -2, 1_000_001])
def test_approximate_rejects_invalid_segments(segments):
    for path in (Path(), _line_path(), _curve_path()):
        with pytest.raises(ValueError):
            path.approximate(segments)


@pytest.mark.parametrize("segments", [2.5, "4", None])
def test_approximate_rejects_invalid_segment_type(segments):
    for path in (Path(), _line_path(), _curve_path()):
        with pytest.raises(TypeError):
            path.approximate(segments)


def test_approximate_validates_before_iteration():
    path = _curve_path()
    iterator = None
    with pytest.raises(ValueError):
        iterator = path.approximate(0)
    assert iterator is None


@pytest.mark.parametrize("distance", [0.0, -1.0, math.nan, math.inf, -math.inf])
def test_flattening_rejects_invalid_distance(distance):
    for path in (Path(), _line_path(), _curve_path()):
        with pytest.raises(ValueError):
            path.flattening(distance)


@pytest.mark.parametrize("distance", ["0.1", None])
def test_flattening_rejects_invalid_distance_type(distance):
    for path in (Path(), _line_path(), _curve_path()):
        with pytest.raises(TypeError):
            path.flattening(distance)


@pytest.mark.parametrize("segments", [0, -2, 1_000_001])
def test_flattening_rejects_invalid_segments(segments):
    for path in (Path(), _line_path(), _curve_path()):
        with pytest.raises(ValueError):
            path.flattening(0.1, segments)


@pytest.mark.parametrize("segments", [2.5, "4", None])
def test_flattening_rejects_invalid_segment_type(segments):
    for path in (Path(), _line_path(), _curve_path()):
        with pytest.raises(TypeError):
            path.flattening(0.1, segments)


def test_flattening_validates_before_iteration():
    path = _curve_path()
    iterator = None
    with pytest.raises(ValueError):
        iterator = path.flattening(0.0)
    assert iterator is None


def test_empty_and_line_paths_accept_valid_limits():
    assert list(Path().approximate(1_000_000)) == []
    assert list(Path().flattening(1.0, 1_000_000)) == []
    assert list(_line_path().approximate(1)) == [(0, 0), (1, 0)]


@pytest.mark.parametrize("origin", [1e9, -1e9])
def test_is_closed_uses_absolute_tolerance(origin):
    path = Path((origin, 0))
    path.line_to((origin + 0.5, 0))
    assert path.is_closed is False
    path.close()
    assert len(path) == 2
    assert path.end == path.start
    assert path.is_closed is True


@pytest.mark.parametrize("origin", [1e9, -1e9])
def test_close_does_nothing_for_exact_closed_path(origin):
    path = Path((origin, 0))
    path.line_to((origin + 1.0, 0))
    path.line_to((origin, 0))
    assert path.is_closed is True
    path.close()
    assert len(path) == 2


@pytest.mark.parametrize("origin", [1e9, -1e9])
def test_close_sub_path_uses_absolute_tolerance(origin):
    path = Path((origin, 0))
    path.line_to((origin + 1.0, 0))
    path.move_to((origin + 2.0, 0))
    path.line_to((origin + 2.5, 0))
    path.close_sub_path()
    assert len(path) == 4
    assert path.end == (origin + 2.0, 0)

    path = Path((origin, 0))
    path.line_to((origin + 1.0, 0))
    path.move_to((origin + 2.0, 0))
    path.line_to((origin + 2.0, 0))
    path.close_sub_path()
    assert len(path) == 3


@pytest.mark.parametrize("origin", [1e9, -1e9])
def test_append_path_uses_absolute_tolerance(origin):
    path = Path((origin, 0))
    path.line_to((origin + 1.0, 0))
    other = Path((origin + 1.5, 0))
    other.line_to((origin + 2.0, 0))
    path.append_path(other)
    assert len(path) == 3
    assert path.end == (origin + 2.0, 0)

    path = Path((origin, 0))
    path.line_to((origin + 1.0, 0))
    other = Path((origin + 1.0, 0))
    other.line_to((origin + 2.0, 0))
    path.append_path(other)
    assert len(path) == 2
    assert path.end == (origin + 2.0, 0)


@pytest.mark.parametrize("curve_type", ["curve3", "curve4"])
@pytest.mark.parametrize("method", ["approximate", "flattening"])
def test_curve_approximation_far_from_origin(curve_type, method):
    origin = (1e9, -1e9)
    local = Path((0, 0))
    far = Path(origin)
    if curve_type == "curve3":
        local.curve3_to((10, 0), (5, 10))
        far.curve3_to((origin[0] + 10, origin[1]), (origin[0] + 5, origin[1] + 10))
    else:
        local.curve4_to((10, 0), (3, 10), (7, 10))
        far.curve4_to(
            (origin[0] + 10, origin[1]),
            (origin[0] + 3, origin[1] + 10),
            (origin[0] + 7, origin[1] + 10),
        )

    if method == "approximate":
        local_vertices = list(local.approximate(8))
        far_vertices = list(far.approximate(8))
    else:
        local_vertices = list(local.flattening(0.01))
        far_vertices = list(far.flattening(0.01))

    assert len(far_vertices) == len(local_vertices)
    for local_vertex, far_vertex in zip(local_vertices, far_vertices):
        expected = Vec3(local_vertex.x + origin[0], local_vertex.y + origin[1])
        assert far_vertex.distance(expected) <= 1e-6


@pytest.mark.parametrize(
    "matrix",
    [
        Matrix44.translate(math.nan, 0, 0),
        Matrix44.translate(math.inf, 0, 0),
        Matrix44.scale(1, -math.inf, 1),
    ],
)
def test_transform_rejects_non_finite_matrix(matrix):
    path = Path((1, 2))
    path.line_to((3, 4))
    state = _path_state(path)
    with pytest.raises(ValueError):
        path.transform(matrix)
    assert _path_state(path) == state


class _FakeMatrix:
    is_finite = True

    def transform_vertices(self, vertices):
        return vertices


@pytest.mark.parametrize("matrix", [None, object(), _FakeMatrix()])
def test_transform_rejects_invalid_matrix_type(matrix):
    path = Path((1, 2))
    path.line_to((3, 4))
    state = _path_state(path)
    with pytest.raises(TypeError, match="^m must be a Matrix44 object$"):
        path.transform(matrix)
    assert _path_state(path) == state


@pytest.mark.parametrize("elevation", [math.nan, math.inf, -math.inf])
def test_to_wcs_rejects_non_finite_elevation(elevation):
    path = Path((1, 2))
    path.line_to((3, 4))
    state = _path_state(path)
    with pytest.raises(ValueError):
        path.to_wcs(OCS(), elevation)
    assert _path_state(path) == state


def test_to_wcs_rejects_string_elevation():
    path = Path((1, 2))
    path.line_to((3, 4))
    state = _path_state(path)
    with pytest.raises(TypeError):
        path.to_wcs(OCS(), "3")
    assert _path_state(path) == state


def test_npshapes_path_roundtrip():
    from ezdxf import npshapes

    source = Path((1, 2))
    source.line_to((3, 4))
    source.curve3_to((5, 6), (7, 8))
    source.move_to((9, 10))
    source.curve4_to((11, 12), (13, 14), (15, 16))
    result = npshapes.NumpyPath2d(source).to_path()
    assert result.command_codes() == source.command_codes()
    assert result.control_vertices() == source.control_vertices()
    assert result.commands() == source.commands()
    assert result.has_sub_paths == source.has_sub_paths


@pytest.mark.parametrize("origin", [1e9, -1e9])
def test_from_vertices_uses_absolute_tolerance(origin):
    path = converter.from_vertices([(origin, origin), (origin + 0.1, origin)])
    assert len(path) == 1
    assert path.end.isclose((origin + 0.1, origin), rel_tol=0.0, abs_tol=1e-6)

    closed = converter.from_vertices(
        [
            (origin, origin),
            (origin + 0.1, origin),
            (origin + 0.1, origin + 0.1),
            (origin, origin + 0.1),
        ],
        close=True,
    )
    assert len(closed) == 4
    assert closed.is_closed is True


def test_from_vertices_preserves_duplicate_removal_and_closure():
    assert len(converter.from_vertices([(0, 0), (0, 0)])) == 0
    assert converter.from_vertices([(0, 0), (0, 0)]).start == (0, 0)
    path = converter.from_vertices([(0, 0), (0, 0), (1, 0), (1, 0)], close=True)
    assert len(path) == 2
    assert path.start == (0, 0)
    assert path.end == (0, 0)


def test_from_vertices_duplicate_removal_uses_resolution_floor():
    origin = 1e9
    ulp = math.ulp(origin)
    path = converter.from_vertices([(origin, origin), (origin + 2 * ulp, origin)])
    assert len(path) == 0
    path = converter.from_vertices([(origin, origin), (origin + 0.1, origin)])
    assert len(path) == 1


@pytest.mark.parametrize("origin", [1e9, -1e9])
def test_from_vertices_snaps_near_closed_endpoint(origin):
    ulp = math.ulp(origin)
    path = converter.from_vertices(
        [
            (origin, origin),
            (origin + 10, origin),
            (origin + 10, origin + 10),
            (origin + 2 * ulp, origin),
        ],
        close=True,
    )
    assert len(path) == 3
    assert path.is_closed is True
    assert path.start == Vec3(origin, origin)
    assert path.end == path.start


@pytest.mark.parametrize(
    "vertices",
    [
        [(math.nan, 0)],
        [(0, 0), (math.inf, 0)],
        [(10**400, 0)],
    ],
)
def test_from_vertices_validates_before_length_check(vertices):
    with pytest.raises(ValueError):
        converter.from_vertices(vertices)


def test_from_vertices_rejects_invalid_point_type():
    with pytest.raises(TypeError):
        converter.from_vertices(["invalid"])


@pytest.mark.parametrize("origin", [1e9, -1e9])
def test_make_path_from_lwpolyline_far_from_origin(origin):
    pline = LWPolyline.new()
    pline.closed = True
    pline.append_points(
        [
            (origin, origin),
            (origin + 10, origin),
            (origin + 10, origin + 10),
            (origin + 0.1, origin),
        ],
        format="xy",
    )
    path = make_path(pline)
    assert len(path) == 4
    assert path.is_closed is True


@pytest.mark.parametrize("origin", [1e9, -1e9])
def test_make_path_from_2d_polyline_far_from_origin(origin):
    from ezdxf.entities import Polyline

    pline = Polyline.new()
    pline.close(True)
    pline.append_formatted_vertices(
        [
            (origin, origin, 0),
            (origin + 10, origin, 0),
            (origin + 10, origin + 10, 0),
            (origin + 0.1, origin, 0),
        ],
        format="xyb",
    )
    path = make_path(pline)
    assert len(path) == 4
    assert path.is_closed is True


@pytest.mark.parametrize("origin", [1e9, -1e9])
def test_make_path_from_hatch_polyline_far_from_origin(origin):
    hatch = Hatch.new()
    hatch.paths.add_polyline_path(
        [
            (origin, origin),
            (origin + 10, origin),
            (origin + 10, origin + 10),
            (origin + 0.1, origin),
        ],
        is_closed=True,
    )
    path = make_path(hatch)
    assert len(path) == 4
    assert path.is_closed is True


@pytest.mark.parametrize("edge_type", ["arc", "ellipse"])
def test_make_path_from_hatch_edge_uses_segments(edge_type):
    hatch = Hatch.new()
    edge_path = hatch.paths.add_edge_path()
    if edge_type == "arc":
        edge_path.add_arc(center=(0, 0), radius=1, start_angle=0, end_angle=360)
    else:
        edge_path.add_ellipse(
            center=(0, 0),
            major_axis=(2, 0),
            ratio=0.5,
            start_angle=0,
            end_angle=360,
        )
    assert len(make_path(hatch)) == 4
    assert len(make_path(hatch, segments=8)) == 8
    assert len(make_path(hatch, 16)) == 16


def test_make_path_from_hatch_polyline_bulge_uses_segments():
    hatch = Hatch.new()
    hatch.paths.add_polyline_path([(0, 0, 1), (1, 0, 1)], is_closed=True)
    assert len(make_path(hatch)) == 4
    assert len(make_path(hatch, segments=12)) == 8
    assert len(make_path(hatch, 16)) == 12


def test_make_path_from_hatch_spline_edge_uses_level():
    hatch = Hatch.new()
    edge_path = hatch.paths.add_edge_path()
    edge_path.add_spline(
        control_points=[(0, 0), (1, 2), (2, 0)],
        knot_values=[0, 0, 0, 1, 1, 1],
        degree=2,
    )
    assert len(make_path(hatch, level=2)) != len(make_path(hatch, level=4))


@pytest.mark.parametrize("origin", [1e9, -1e9])
def test_from_hatch_polyline_path_with_bulge_far_from_origin(origin):
    polyline_path = PolylinePath()
    polyline_path.set_vertices(
        [(origin, origin, 0.5), (origin + 0.1, origin, 0)], is_closed=False
    )
    path = converter.from_hatch_polyline_path(polyline_path)
    assert len(path) > 0
    assert path.start == (origin, origin)
    assert path.end == (origin + 0.1, origin)


@pytest.mark.parametrize("origin", [1e6, 1e9])
@pytest.mark.parametrize(
    "angle,bulge",
    [
        (math.radians(123.456), 0.5),
        (math.radians(-37.2), -0.5),
        (math.radians(71.3), 1.0),
    ],
)
def test_from_hatch_polyline_path_bulge_exact_vertices_far_from_origin(
    origin, angle, bulge
):
    p1 = (origin, origin)
    p2 = (origin + math.cos(angle) * 10.0, origin + math.sin(angle) * 10.0)
    polyline_path = PolylinePath()
    polyline_path.set_vertices(
        [(p1[0], p1[1], bulge), (p2[0], p2[1], 0)], is_closed=False
    )
    path = converter.from_hatch_polyline_path(polyline_path)
    assert path.start == Vec3(p1)
    assert path.end == Vec3(p2)
    assert all(cmd.type == Command.CURVE4_TO for cmd in path)


@pytest.mark.parametrize("origin", [1e6, 1e9])
@pytest.mark.parametrize(
    "extrusion,start_angle,end_angle",
    [
        ((1, 1, 1), 17.3, 234.5),
        ((0.3, -0.5, 0.8), -123.4, 45.6),
    ],
)
def test_add_ellipse_far_from_origin_rotated_ocs(
    origin, extrusion, start_angle, end_angle
):
    ellipse = ConstructionEllipse.from_arc(
        center=(origin, -origin),
        radius=123.45,
        extrusion=extrusion,
        start_angle=start_angle,
        end_angle=end_angle,
    )
    path = Path()
    tools.add_ellipse(path, ellipse, segments=1, reset=True)
    assert all(cmd.type == Command.CURVE4_TO for cmd in path)
    assert path.start == ellipse.start_point


@pytest.mark.parametrize("origin", [1e6, 1e9])
@pytest.mark.parametrize("extrusion", [(1, 1, 1), (0.3, -0.5, 0.8)])
@pytest.mark.parametrize("ccw", [True, False])
def test_from_hatch_edge_path_rotated_ocs_no_spurious_lines(origin, extrusion, ccw):
    ep = EdgePath()
    arc = ep.add_arc(
        center=(origin, -origin),
        radius=12.345,
        start_angle=23.4,
        end_angle=201.7,
        ccw=ccw,
    )
    corner = (origin + 5.0, -origin + 5.0)
    ep.add_line(arc.real_end_point, corner)
    ep.add_line(corner, arc.real_start_point)
    path = converter.from_hatch_edge_path(ep, ocs=OCS(extrusion), elevation=2.0)
    assert [cmd.type for cmd in path].count(Command.LINE_TO) == 2
    assert path.is_closed is True
    assert path.start == path.end


def test_from_hatch_edge_path_gap_closing_far_from_origin():
    origin = 1e9
    ep = EdgePath()
    ep.add_line((origin, origin), (origin + 0.1, origin))
    ep.add_line((origin + 0.2, origin + 0.1), (origin, origin + 0.1))
    path = converter.from_hatch_edge_path(ep)
    assert len(path) == 4
    assert path.is_closed is True
    assert path.start == (origin, origin)


def test_from_hatch_edge_path_keeps_touching_loops_separate():
    ep = EdgePath()
    for start, end in [
        ((0, 0), (1, 0)),
        ((1, 0), (1, 1)),
        ((1, 1), (0, 1)),
        ((0, 1), (0, 0)),
        ((0, 0), (-1, 0)),
        ((-1, 0), (-1, -1)),
        ((-1, -1), (0, -1)),
        ((0, -1), (0, 0)),
    ]:
        ep.add_line(start, end)
    path = converter.from_hatch_edge_path(ep)
    sub_paths = list(path.sub_paths())
    assert len(sub_paths) == 2
    assert all(sub_path.is_closed for sub_path in sub_paths)
    assert [len(sub_path) for sub_path in sub_paths] == [4, 4]


def test_from_hatch_edge_path_respects_clockwise_arc_orientation():
    ep = EdgePath()
    edge = ep.add_arc(center=(0, 0), radius=1, start_angle=90, end_angle=180, ccw=False)
    path = converter.from_hatch_edge_path(ep)
    assert path.start.distance(Vec3(edge.real_start_point)) <= ABS_TOL
    assert path[0].end.distance(Vec3(edge.real_end_point)) <= ABS_TOL


def test_from_hatch_edge_path_respects_clockwise_ellipse_orientation():
    ep = EdgePath()
    edge = ep.add_ellipse(
        center=(0, 0),
        major_axis=(2, 0),
        ratio=0.5,
        start_angle=90,
        end_angle=180,
        ccw=False,
    )
    path = converter.from_hatch_edge_path(ep)
    assert path.start.distance(Vec3(edge.real_start_point)) <= ABS_TOL
    assert path[0].end.distance(Vec3(edge.real_end_point)) <= ABS_TOL


@pytest.mark.parametrize("polygon_cls", [Hatch, MPolygon])
@pytest.mark.parametrize("extrusion", [(0, 0, 1), (0, 0, -1)])
def test_from_hatch_and_from_hatch_ocs_apply_tuple_offset(polygon_cls, extrusion):
    polygon = polygon_cls.new(
        dxfattribs={"extrusion": extrusion, "elevation": (0, 0, 3)}
    )
    polygon.paths.add_polyline_path([(0, 0), (4, 0), (4, 2), (0, 2)], is_closed=True)
    offset = (10, 20)
    ocs = polygon.ocs()
    expected_wcs = ocs.to_wcs(Vec3(10, 20, 3))

    wcs_path = next(converter.from_hatch(polygon, offset=offset))
    assert wcs_path.start.isclose(expected_wcs, rel_tol=0.0, abs_tol=1e-12)

    ocs_path = next(converter.from_hatch_ocs(polygon, offset=offset))
    assert ocs_path.start.isclose((10, 20, 3), rel_tol=0.0, abs_tol=1e-12)


def test_from_hatch_boundary_path_applies_offset_without_ocs():
    hatch = Hatch.new()
    hatch.paths.add_polyline_path([(0, 0), (4, 0), (4, 2), (0, 2)], is_closed=True)
    path = converter.from_hatch_boundary_path(hatch.paths[0], offset=(10, 20))
    assert path.start.isclose((10, 20), rel_tol=0.0, abs_tol=1e-12)


def _line_hatch():
    hatch = Hatch.new(dxfattribs={"elevation": (0, 0, 0)})
    hatch.paths.add_polyline_path([(0, 0), (1, 0)], is_closed=False)
    return hatch


@pytest.mark.parametrize("offset", [(math.nan, 0), (0, math.inf), (0, -math.inf)])
@pytest.mark.parametrize("func", [converter.from_hatch, converter.from_hatch_ocs])
def test_from_hatch_generators_reject_non_finite_offset(func, offset):
    iterator = func(_line_hatch(), offset=offset)
    with pytest.raises(ValueError):
        next(iterator)


@pytest.mark.parametrize("func", [converter.from_hatch, converter.from_hatch_ocs])
def test_from_hatch_generators_reject_invalid_offset_type(func):
    iterator = func(_line_hatch(), offset="invalid")
    with pytest.raises(TypeError):
        next(iterator)


@pytest.mark.parametrize("elevation", [math.nan, math.inf, -math.inf])
def test_from_hatch_path_converters_reject_non_finite_elevation(elevation):
    polyline_path = PolylinePath()
    polyline_path.set_vertices([(0, 0), (1, 0)], is_closed=False)
    with pytest.raises(ValueError):
        converter.from_hatch_boundary_path(polyline_path, elevation=elevation)
    with pytest.raises(ValueError):
        converter.from_hatch_polyline_path(polyline_path, elevation=elevation)
    with pytest.raises(ValueError):
        converter.from_hatch_edge_path(EdgePath(), elevation=elevation)


def test_from_hatch_path_converters_reject_invalid_argument_types():
    polyline_path = PolylinePath()
    polyline_path.set_vertices([(0, 0), (1, 0)], is_closed=False)
    with pytest.raises(TypeError):
        converter.from_hatch_boundary_path(object())  # type: ignore
    with pytest.raises(TypeError):
        converter.from_hatch_boundary_path(polyline_path, ocs="invalid")  # type: ignore
    with pytest.raises(TypeError):
        converter.from_hatch_polyline_path(polyline_path, elevation="1")  # type: ignore
    with pytest.raises(TypeError):
        converter.from_hatch_edge_path(EdgePath(), ocs="invalid")  # type: ignore
    with pytest.raises(TypeError):
        converter.from_hatch_boundary_path(polyline_path, offset="invalid")  # type: ignore


@pytest.mark.parametrize("segments", [0, -1, 1_000_001])
def test_make_path_rejects_invalid_segments(segments):
    pline = LWPolyline.new()
    pline.append_points([(0, 0), (1, 0)], format="xy")
    line = factory.new("LINE")
    for entity in (pline, line):
        with pytest.raises(ValueError):
            make_path(entity, segments=segments)


@pytest.mark.parametrize("segments", [1.5, "x", None])
def test_make_path_rejects_invalid_segment_type(segments):
    line = factory.new("LINE")
    with pytest.raises(TypeError):
        make_path(line, segments=segments)  # type: ignore


@pytest.mark.parametrize("level", [0, -1, 1_000_001])
def test_make_path_rejects_invalid_level_for_exact_cubic_spline(level):
    from ezdxf.entities import Spline

    spline = Spline.new(dxfattribs={"degree": 3})
    spline.control_points = [(0, 0), (1, 1), (2, 1), (3, 0)]
    spline.knot_values = [0, 0, 0, 0, 1, 1, 1, 1]
    assert len(make_path(spline)) == 1
    with pytest.raises(ValueError):
        make_path(spline, level=level)


@pytest.mark.parametrize("level", [1.5, "x", None])
def test_make_path_rejects_invalid_level_type(level):
    line = factory.new("LINE")
    with pytest.raises(TypeError):
        make_path(line, level=level)  # type: ignore


def test_make_path_accepts_positional_segments_and_level():
    from ezdxf.entities import Spline

    circle = factory.new("CIRCLE", dxfattribs={"center": (1, 0, 0), "radius": 1})
    assert make_path(circle, 8).commands() == make_path(circle, segments=8).commands()
    assert len(make_path(circle, 8)) == 8

    spline = Spline.new(dxfattribs={"degree": 2})
    spline.control_points = [(0, 0), (1, 2), (2, 0)]
    spline.knot_values = [0, 0, 0, 1, 1, 1]
    expected = make_path(spline, segments=1, level=2)
    assert make_path(spline, 1, 2).commands() == expected.commands()
    assert len(expected) != len(make_path(spline, 1, 4))


def test_make_path_rejects_unknown_keyword():
    line = factory.new("LINE")
    with pytest.raises(TypeError):
        make_path(line, unknown=True)


def _failing_paths():
    raise AssertionError("paths must not be consumed before validation")
    yield Path()  # pragma: no cover


@pytest.mark.parametrize(
    "func,kwargs",
    [
        (converter.to_lwpolylines, {"distance": -1}),
        (converter.to_lwpolylines, {"segments": 0}),
        (converter.to_lwpolylines, {"extrusion": (math.nan, 0, 0)}),
        (converter.to_polylines2d, {"distance": -1}),
        (converter.to_polylines2d, {"segments": 0}),
        (converter.to_hatches, {"distance": -1}),
        (converter.to_hatches, {"segments": 0}),
        (converter.to_hatches, {"g1_tol": -1, "edge_path": False}),
        (converter.to_hatches, {"extrusion": (math.inf, 0, 0)}),
        (converter.to_hatches, {"extrusion": (0, 0, 0)}),
        (converter.to_mpolygons, {"distance": -1}),
        (converter.to_mpolygons, {"segments": 0}),
        (converter.to_polylines3d, {"distance": -1}),
        (converter.to_polylines3d, {"segments": 0}),
        (converter.to_lines, {"distance": -1}),
        (converter.to_lines, {"segments": 0}),
        (converter.to_splines_and_polylines, {"g1_tol": -1}),
        (converter.to_bsplines_and_vertices, {"g1_tol": -1}),
    ],
)
def test_to_entity_converters_validate_before_iteration(func, kwargs):
    path = Path()
    path.curve4_to((1, 0), (0, 1), (1, 1))
    if func is converter.to_bsplines_and_vertices:
        iterator = func(path, **kwargs)
    else:
        iterator = func(_failing_paths(), **kwargs)
    with pytest.raises(ValueError):
        next(iterator)


@pytest.mark.parametrize(
    "func,kwargs",
    [
        (converter.to_lwpolylines, {"segments": "x"}),
        (converter.to_polylines2d, {"distance": "x"}),
        (converter.to_hatches, {"g1_tol": "x"}),
        (converter.to_mpolygons, {"segments": "x"}),
        (converter.to_polylines3d, {"distance": "x"}),
        (converter.to_lines, {"segments": "x"}),
        (converter.to_splines_and_polylines, {"g1_tol": "x"}),
        (converter.to_bsplines_and_vertices, {"g1_tol": "x"}),
        (converter.to_polylines2d, {"extrusion": "invalid"}),
        (converter.to_mpolygons, {"extrusion": "invalid"}),
    ],
)
def test_to_entity_converters_reject_invalid_argument_types(func, kwargs):
    path = Path()
    path.curve4_to((1, 0), (0, 1), (1, 1))
    if func is converter.to_bsplines_and_vertices:
        iterator = func(path, **kwargs)
    else:
        iterator = func(_failing_paths(), **kwargs)
    with pytest.raises(TypeError):
        next(iterator)


if __name__ == "__main__":
    pytest.main([__file__])
