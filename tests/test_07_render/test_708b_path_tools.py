#  Copyright (c) 2020-2022, Manfred Moitzi
#  License: MIT License
import pytest
import math
from ezdxf.layouts import VirtualLayout
from ezdxf.math import (
    BSpline,
    ConstructionEllipse,
    Matrix44,
    OCS,
    Vec3,
    Bezier3P,
    Bezier4P,
    close_vectors,
)
from ezdxf.path import (
    Path,
    tools,
    bbox,
    precise_bbox,
    fit_paths_into_box,
    transform_paths,
    transform_paths_to_ocs,
    to_polylines3d,
    to_lines,
    to_lwpolylines,
    to_polylines2d,
    to_hatches,
    to_mpolygons,
    to_bsplines_and_vertices,
    to_splines_and_polylines,
    from_vertices,
    to_multi_path,
    single_paths,
    lines_to_curve3,
    lines_to_curve4,
    is_rectangular,
)
from ezdxf.path import make_path, Command
from ezdxf.entities import BoundaryPathType, EdgeType
from ezdxf.render import forms


class TestTransformPaths:
    def test_empty_paths(self):
        result = transform_paths([], Matrix44())
        assert len(result) == 0

    def test_start_point_only_paths(self):
        result = transform_paths([Path((1, 2, 3))], Matrix44())
        assert len(result) == 1
        assert len(result[0]) == 0
        assert result[0].start == (1, 2, 3)

    def test_transformation_is_executed(self):
        # Real transformation is just tested once, because Matrix44
        # transformation is tested in 605:
        result = transform_paths([Path((1, 2, 3))], Matrix44.translate(1, 1, 1))
        assert result[0].start == (2, 3, 4)

    def test_one_path_line_to(self):
        path = Path()
        path.line_to((1, 0))
        result = transform_paths([path], Matrix44())
        path0 = result[0]
        assert path0[0].type == Command.LINE_TO
        assert path0.start == (0, 0)
        assert path0.end == (1, 0)

    def test_one_path_curve3_to(self):
        path = Path()
        path.curve3_to((2, 0), (1, 1))
        result = transform_paths([path], Matrix44())
        path0 = result[0]
        assert path0[0].type == Command.CURVE3_TO
        assert len(path0[0]) == 2
        assert path0.start == (0, 0)
        assert path0.end == (2, 0)

    def test_one_path_curve4_to(self):
        path = Path()
        path.curve4_to((2, 0), (0, 1), (2, 1))
        result = transform_paths([path], Matrix44())
        path0 = result[0]
        assert path0[0].type == Command.CURVE4_TO
        assert len(path0[0]) == 3
        assert path0.start == (0, 0)
        assert path0.end == (2, 0)

    def test_one_path_multiple_command(self):
        path = Path()
        path.line_to((1, 0))
        path.curve3_to((2, 0), (2.5, 1))
        path.curve4_to((3, 0), (2, 1), (3, 1))
        result = transform_paths([path], Matrix44())

        path0 = result[0]
        assert path0[0].type == Command.LINE_TO
        assert path0[1].type == Command.CURVE3_TO
        assert path0[2].type == Command.CURVE4_TO
        assert path0.start == (0, 0)
        assert path0.end == (3, 0)

    def test_two_paths_one_command(self):
        path_a = Path()
        path_a.line_to((1, 0))
        path_b = Path((2, 0))
        path_b.line_to((3, 0))
        result = transform_paths([path_a, path_b], Matrix44())

        path0 = result[0]
        assert path0[0].type == Command.LINE_TO
        assert path0.start == (0, 0)
        assert path0.end == (1, 0)

        path1 = result[1]
        assert path1[0].type == Command.LINE_TO
        assert path1.start == (2, 0)
        assert path1.end == (3, 0)

    def test_two_paths_multiple_commands(self):
        path_a = Path()
        path_a.line_to((1, 0))
        path_a.curve3_to((2, 0), (2.5, 1))
        path_a.curve4_to((3, 0), (2, 1), (3, 1))

        path_b = path_a.transform(Matrix44.translate(4, 0, 0))
        result = transform_paths([path_a, path_b], Matrix44())

        path0 = result[0]
        assert path0[0].type == Command.LINE_TO
        assert path0[1].type == Command.CURVE3_TO
        assert path0[2].type == Command.CURVE4_TO
        assert path0.start == (0, 0)
        assert path0.end == (3, 0)

        path1 = result[1]
        assert path1[0].type == Command.LINE_TO
        assert path1[1].type == Command.CURVE3_TO
        assert path1[2].type == Command.CURVE4_TO
        assert path1.start == (4, 0)
        assert path1.end == (7, 0)

    def test_multi_path_objects(self):
        path = Path()
        path.line_to((1, 0, 0))
        path.move_to((2, 0, 0))
        paths = transform_paths([path], Matrix44.translate(0, 1, 0))
        assert len(paths) == 1
        path2 = paths[0]
        assert path2.start.isclose((0, 1, 0))
        assert len(path2) == 2
        assert path2.end.isclose((2, 1, 0))
        assert path2.has_sub_paths is True

    def test_to_ocs(self):
        p = Path((0, 1, 1))
        p.line_to((0, 1, 3))
        ocs = OCS((1, 0, 0))  # x-Axis
        result = list(transform_paths_to_ocs([p], ocs))
        p0 = result[0]
        assert ocs.from_wcs((0, 1, 1)) == p0.start
        assert ocs.from_wcs((0, 1, 3)) == p0[0].end


class TestPreciseBoundingBox:
    def test_empty_path(self):
        result = precise_bbox(Path())
        assert result.has_data is False

    def test_line_to(self):
        p = Path()
        p.line_to((1, 2, 3))
        result = precise_bbox(p)
        assert result.size == (1, 2, 3)

    def test_curve3_to(self):
        p = Path()
        p.curve3_to((2, 0), (1, 1))  # end, ctrl
        result = precise_bbox(p)
        assert result.extmax.y == pytest.approx(0.5)  # parabola

    def test_curve4_to(self):
        p = Path()
        p.curve4_to((2, 0), (0, 1), (2, 1))  # end, ctrl1, ctrl2
        result = precise_bbox(p)
        assert result.extmax.y == pytest.approx(0.75)

    def test_move_to(self):
        p = Path()
        p.line_to((1, 0, 0))
        p.move_to((1, 2, 3))
        p.line_to((1, 0, 0))
        result = precise_bbox(p)
        assert result.size == (1, 2, 3)


class TestBoundingBox:
    def test_empty_paths(self):
        result = bbox([])
        assert result.has_data is False

    def test_one_path(self):
        p = Path()
        p.line_to((1, 2, 3))
        assert bbox([p]).size == (1, 2, 3)

    def test_two_path(self):
        p1 = Path()
        p1.line_to((1, 2, 3))
        p2 = Path()
        p2.line_to((-3, -2, -1))
        assert bbox([p1, p2]).size == (4, 4, 4)

    @pytest.fixture
    def quadratic(self):
        p = Path()
        p.curve3_to((2, 0), (1, 1))
        return p

    def test_not_precise_box(self, quadratic):
        result = bbox([quadratic], fast=True)
        assert result.extmax.y == pytest.approx(1)  # control point

    def test_precise_box(self, quadratic):
        result = bbox([quadratic], fast=False)
        assert result.extmax.y == pytest.approx(0.5)  # parabola


class TestFitPathsIntoBoxUniformScaling:
    @pytest.fixture
    def spath(self):
        p = Path()
        p.line_to((1, 2, 3))
        return p

    def test_empty_paths(self):
        assert fit_paths_into_box([], (0, 0, 0)) == []

    def test_uniform_stretch_paths_limited_by_z(self, spath):
        result = fit_paths_into_box([spath], (6, 6, 6))
        box = bbox(result)
        assert box.size == (2, 4, 6)

    def test_uniform_stretch_paths_limited_by_y(self, spath):
        result = fit_paths_into_box([spath], (6, 3, 6))
        box = bbox(result)
        # stretch factor: 1.5
        assert box.size == (1.5, 3, 4.5)

    def test_uniform_stretch_paths_limited_by_x(self, spath):
        result = fit_paths_into_box([spath], (1.2, 6, 6))
        box = bbox(result)
        # stretch factor: 1.2
        assert box.size.isclose((1.2, 2.4, 3.6))

    def test_uniform_shrink_paths(self, spath):
        result = fit_paths_into_box([spath], (1.5, 1.5, 1.5))
        box = bbox(result)
        assert box.size.isclose((0.5, 1, 1.5))

    def test_project_into_xy(self, spath):
        result = fit_paths_into_box([spath], (6, 6, 0))
        box = bbox(result)
        # Note: z-axis is also ignored by extent detection:
        # scaling factor = 3x
        assert box.size.isclose((3, 6, 0)), "z-axis should be ignored"

    def test_project_into_xz(self, spath):
        result = fit_paths_into_box([spath], (6, 0, 6))
        box = bbox(result)
        assert box.size.isclose((2, 0, 6)), "y-axis should be ignored"

    def test_project_into_yz(self, spath):
        result = fit_paths_into_box([spath], (0, 6, 6))
        box = bbox(result)
        assert box.size.isclose((0, 4, 6)), "x-axis should be ignored"

    def test_invalid_target_size(self, spath):
        with pytest.raises(ValueError):
            fit_paths_into_box([spath], (0, 0, 0))

    @pytest.mark.parametrize(
        "size",
        [
            (math.nan, 1, 1),
            (1, math.inf, 1),
            (1, 1, -math.inf),
            (1, -1, 1),
        ],
    )
    def test_invalid_target_size_values(self, spath, size):
        with pytest.raises(ValueError):
            fit_paths_into_box([spath], size)

    def test_rejects_invalid_target_size_type(self, spath):
        with pytest.raises(TypeError):
            fit_paths_into_box([spath], "invalid")  # type: ignore

    def test_stretches_tiny_paths(self):
        p = Path()
        p.line_to((1e-7, 2e-7, 1e-7))
        result = fit_paths_into_box([p], (2e-7, 4e-7, 2e-7))
        box = bbox(result)
        assert box.size.isclose((2e-7, 4e-7, 2e-7), rel_tol=1e-9, abs_tol=1e-18)

    def test_keeps_tiny_target_dimensions(self, spath):
        result = fit_paths_into_box([spath], (6, 1e-7, 6))
        box = bbox(result)
        assert box.size.isclose((5e-8, 1e-7, 1.5e-7), rel_tol=1e-9, abs_tol=1e-18)

    @pytest.mark.parametrize(
        "points,target",
        [
            (((10, 0, 0),), (0, 6, 6)),
            (((0, 10, 0),), (6, 0, 6)),
            (((0, 0, 10),), (6, 6, 0)),
        ],
    )
    def test_degenerate_line_projection(self, points, target):
        p = Path()
        p.line_to(points[0])
        result = fit_paths_into_box([p], target)
        box = bbox(result)
        assert box.size == (0, 0, 0)
        assert result[0].has_curves is False
        assert all(cmd.type == Command.LINE_TO for cmd in result[0])


class TestFitPathsIntoBoxNonUniformScaling:
    @pytest.fixture
    def spath(self):
        p = Path()
        p.line_to((1, 2, 3))
        return p

    def test_non_uniform_stretch_paths(self, spath):
        result = fit_paths_into_box([spath], (8, 7, 6), uniform=False)
        box = bbox(result)
        assert box.size == (8, 7, 6)

    def test_non_uniform_shrink_paths(self, spath):
        result = fit_paths_into_box([spath], (1.5, 1.5, 1.5), uniform=False)
        box = bbox(result)
        assert box.size == (1.5, 1.5, 1.5)

    def test_project_into_xy(self, spath):
        result = fit_paths_into_box([spath], (6, 6, 0), uniform=False)
        box = bbox(result)
        assert box.size == (6, 6, 0), "z-axis should be ignored"

    def test_project_into_xz(self, spath):
        result = fit_paths_into_box([spath], (6, 0, 6), uniform=False)
        box = bbox(result)
        assert box.size == (6, 0, 6), "y-axis should be ignored"

    def test_project_into_yz(self, spath):
        result = fit_paths_into_box([spath], (0, 6, 6), uniform=False)
        box = bbox(result)
        assert box.size == (0, 6, 6), "x-axis should be ignored"

    def test_scales_tiny_source_dimensions(self):
        p = Path()
        p.line_to((1e-7, 2e-7, 3e-7))
        result = fit_paths_into_box([p], (2e-7, 4e-7, 6e-7), uniform=False)
        box = bbox(result)
        assert box.size.isclose((2e-7, 4e-7, 6e-7), rel_tol=1e-9, abs_tol=1e-18)


class TestPathToBsplineAndVertices:
    def test_empty_path(self):
        result = list(to_bsplines_and_vertices(Path()))
        assert result == []

    def test_only_vertices(self):
        p = from_vertices([(1, 0), (2, 0), (3, 1)])
        result = list(to_bsplines_and_vertices(p))
        assert len(result) == 1, "expected one list of vertices"
        assert len(result[0]) == 3, "expected 3 vertices"

    def test_one_quadratic_bezier(self):
        p = Path()
        p.curve3_to((4, 0), (2, 2))
        result = list(to_bsplines_and_vertices(p))
        assert len(result) == 1, "expected one B-spline"
        cpnts = result[0].control_points
        # A quadratic bezier should be converted to cubic bezier curve, which
        # has a precise cubic B-spline representation.
        assert len(cpnts) == 4, "expected 4 control vertices"
        assert cpnts[0] == (0, 0)
        assert cpnts[3] == (4, 0)

    def test_one_cubic_bezier(self):
        p = Path()
        p.curve4_to((4, 0), (1, 2), (3, 2))
        result = list(to_bsplines_and_vertices(p))
        assert len(result) == 1, "expected one B-spline"
        # cubic bezier curve maps 1:1 to cubic B-spline curve
        # see tests: 630b for the bezier_to_bspline() function

    def test_adjacent_cubic_beziers_with_G1_continuity(self):
        p = Path()
        p.curve4_to((4, 0), (1, 2), (3, 2))
        p.curve4_to((8, 0), (5, -2), (7, -2))
        result = list(to_bsplines_and_vertices(p))
        assert len(result) == 1, "expected one B-spline"
        # cubic bezier curve maps 1:1 to cubic B-spline curve
        # see tests: 630b for the bezier_to_bspline() function

    def test_adjacent_cubic_beziers_without_G1_continuity(self):
        p = Path()
        p.curve4_to((4, 0), (1, 2), (3, 2))
        p.curve4_to((8, 0), (5, 2), (7, 2))
        result = list(to_bsplines_and_vertices(p))
        assert len(result) == 2, "expected two B-splines"

    def test_multiple_segments(self):
        p = Path()
        p.curve4_to((4, 0), (1, 2), (3, 2))
        p.line_to((6, 0))
        p.curve3_to((8, 0), (7, 1))
        result = list(to_bsplines_and_vertices(p))
        assert len(result) == 3, "expected three segments"


class TestToEntityConverter:
    @pytest.fixture
    def path(self):
        p = Path()
        p.line_to((4, 0, 0))
        p.curve4_to((0, 0, 0), (3, 1, 1), (1, 1, 1))
        return p

    @pytest.fixture
    def path1(self):
        p = Path((0, 0, 1))
        p.curve4_to((4, 0, 1), (1, 1, 1), (3, 1, 1))
        return p

    def test_empty_to_polylines3d(self):
        assert list(to_polylines3d([])) == []

    def test_to_polylines3d(self, path):
        polylines = list(to_polylines3d(path))
        assert len(polylines) == 1
        p0 = polylines[0]
        assert p0.dxftype() == "POLYLINE"
        assert p0.is_3d_polyline is True
        assert len(p0) == 18
        assert p0.vertices[0].dxf.location == (0, 0, 0)
        assert p0.vertices[-1].dxf.location == (0, 0, 0)

    def test_empty_to_lines(self):
        assert list(to_lines([])) == []

    def test_to_lines(self, path):
        lines = list(to_lines(path))
        assert len(lines) == 17
        l0 = lines[0]
        assert l0.dxftype() == "LINE"
        assert l0.dxf.start == (0, 0, 0)
        assert l0.dxf.end == (4, 0, 0)

    def test_empty_to_lwpolyline(self):
        assert list(to_lwpolylines([])) == []

    def test_empty_path_to_lwpolyline(self):
        assert list(to_lwpolylines([Path()])) == []

    def test_to_lwpolylines(self, path):
        polylines = list(to_lwpolylines(path))
        assert len(polylines) == 1
        p0 = polylines[0]
        assert p0.dxftype() == "LWPOLYLINE"
        assert tuple(p0[0]) == (0, 0, 0, 0, 0)  # x, y, swidth, ewidth, bulge
        assert tuple(p0[-1]) == (0, 0, 0, 0, 0)

    def test_to_lwpolylines_with_wcs_elevation(self, path1):
        polylines = list(to_lwpolylines(path1))
        p0 = polylines[0]
        assert p0.dxf.elevation == 1

    def test_to_lwpolylines_with_ocs(self, path1):
        m = Matrix44.x_rotate(math.pi / 4)
        path = path1.transform(m)
        extrusion = m.transform((0, 0, 1))
        polylines = list(to_lwpolylines(path, extrusion=extrusion))
        p0 = polylines[0]
        assert p0.dxf.elevation == pytest.approx(1)
        assert p0.dxf.extrusion.isclose(extrusion)
        assert (
            all(
                math.isclose(a, b, abs_tol=1e-12)
                for a, b in zip(p0[0], (0, 0, 0, 0, 0))
            )
            is True
        )
        assert (
            all(
                math.isclose(a, b, abs_tol=1e-12)
                for a, b in zip(p0[-1], (4, 0, 0, 0, 0))
            )
            is True
        )

    def test_multi_path_to_lwpolylines(self):
        path = Path()
        path.line_to((1, 0, 0))
        path.move_to((2, 0, 0))
        path.line_to((3, 0, 0))
        polylines = list(to_lwpolylines(path))
        assert len(polylines) == 2
        assert len(polylines[0]) == 2
        assert len(polylines[1]) == 2

    def test_empty_to_polylines2d(self):
        assert list(to_polylines2d([])) == []

    def test_to_polylines2d(self, path):
        polylines = list(to_polylines2d(path))
        assert len(polylines) == 1
        p0 = polylines[0]
        assert p0.dxftype() == "POLYLINE"
        assert p0.is_2d_polyline is True
        assert p0[0].dxf.location == (0, 0, 0)
        assert p0[-1].dxf.location == (0, 0, 0)

    def test_to_polylines2d_with_wcs_elevation(self, path1):
        polylines = list(to_polylines2d(path1))
        p0 = polylines[0]
        assert p0.dxf.elevation == (0, 0, 1)

    def test_to_polylines2d_with_ocs(self, path1):
        m = Matrix44.x_rotate(math.pi / 4)
        path = path1.transform(m)
        extrusion = m.transform((0, 0, 1))
        polylines = list(to_polylines2d(path, extrusion=extrusion))
        p0 = polylines[0]
        assert p0.dxf.elevation.isclose((0, 0, 1))
        assert p0.dxf.extrusion.isclose(extrusion)
        assert p0[0].dxf.location.isclose((0, 0, 1))
        assert p0[-1].dxf.location.isclose((4, 0, 1))

    def test_empty_to_hatches(self):
        assert list(to_hatches([])) == []

    def test_to_poly_path_hatches(self, path):
        hatches = list(to_hatches(path, edge_path=False))
        assert len(hatches) == 1
        h0 = hatches[0]
        assert h0.dxftype() == "HATCH"
        assert len(h0.paths) == 1

    def test_to_poly_path_hatches_with_wcs_elevation(self, path1):
        hatches = list(to_hatches(path1, edge_path=False))
        ho = hatches[0]
        assert ho.dxf.elevation.isclose((0, 0, 1))

    def test_to_poly_path_hatches_with_ocs(self, path1):
        m = Matrix44.x_rotate(math.pi / 4)
        path = path1.transform(m)
        extrusion = m.transform((0, 0, 1))
        hatches = list(to_hatches(path, edge_path=False, extrusion=extrusion))
        h0 = hatches[0]
        assert h0.dxf.elevation.isclose((0, 0, 1))
        assert h0.dxf.extrusion.isclose(extrusion)
        polypath0 = h0.paths[0]
        assert (
            all(abs(a) < 1e-12 for a in polypath0.vertices[0]) is True  # ~(0, 0, 0)
        )  # x, y, bulge
        assert (
            all(abs(a) < 1e-12 for a in polypath0.vertices[-1]) is True  # ~(0, 0, 0)
        ), "should be closed automatically"

    def test_to_edge_path_hatches(self, path):
        hatches = list(to_hatches(path, edge_path=True))
        assert len(hatches) == 1
        h0 = hatches[0]
        assert h0.dxftype() == "HATCH"
        assert len(h0.paths) == 1
        edge_path = h0.paths[0]
        assert edge_path.type == BoundaryPathType.EDGE
        line, spline = edge_path.edges
        assert line.type == EdgeType.LINE
        assert line.start == (0, 0)
        assert line.end == (4, 0)
        assert spline.type == EdgeType.SPLINE
        assert close_vectors(
            Vec3.generate(spline.control_points),
            [(4, 0), (3, 1), (1, 1), (0, 0)],
        )

    @pytest.mark.parametrize("converter", [to_hatches, to_mpolygons])
    def test_polygon_converters_do_not_close_the_source_paths(self, converter):
        outline = from_vertices([(0, 0), (9, 0), (9, 9)])
        hole = from_vertices([(6, 1), (8, 1), (8, 3)])
        polygon = list(converter([outline, hole]))[0]

        assert len(polygon.paths) == 2
        assert outline.end == (9, 9)
        assert hole.end == (8, 3)

    @pytest.mark.parametrize("converter", [to_hatches, to_mpolygons])
    def test_polygon_converters_preserve_nested_islands(self, converter):
        outer = from_vertices([(0, 0), (10, 0), (10, 10), (0, 10)])
        hole = from_vertices([(2, 2), (2, 8), (8, 8), (8, 2)])
        island = from_vertices([(4, 4), (6, 4), (6, 6), (4, 6)])
        polygons = list(converter([outer, hole, island]))

        assert len(polygons) == 2
        assert len(polygons[0].paths) == 2
        assert len(polygons[1].paths) == 1

    @pytest.mark.parametrize("converter", [to_hatches, to_mpolygons])
    def test_polygon_converters_preserve_deep_nesting(self, converter):
        outer = from_vertices([(0, 0), (10, 0), (10, 10), (0, 10)])
        hole = from_vertices([(1, 1), (1, 9), (9, 9), (9, 1)])
        island = from_vertices([(2, 2), (8, 2), (8, 8), (2, 8)])
        sub_hole = from_vertices([(3, 3), (3, 7), (7, 7), (7, 3)])
        inner_island = from_vertices([(4, 4), (6, 4), (6, 6), (4, 6)])
        polygons = list(converter([outer, hole, island, sub_hole, inner_island]))

        assert len(polygons) == 3
        assert len(polygons[0].paths) == 2
        assert len(polygons[1].paths) == 2
        assert len(polygons[2].paths) == 1

    def test_to_splines_and_polylines(self, path):
        entities = list(to_splines_and_polylines([path]))
        assert len(entities) == 2
        polyline = entities[0]
        spline = entities[1]
        assert polyline.dxftype() == "POLYLINE"
        assert spline.dxftype() == "SPLINE"
        assert polyline.vertices[0].dxf.location.isclose((0, 0))
        assert polyline.vertices[1].dxf.location.isclose((4, 0))
        assert close_vectors(
            Vec3.generate(spline.control_points),
            [(4, 0, 0), (3, 1, 1), (1, 1, 1), (0, 0, 0)],
        )

    def test_to_splines_and_polylines_creates_3d_polylines(self):
        p = Path((0, 0, 5))
        p.line_to((10, 0, 8))
        p.line_to((10, 10, 2))
        polyline = next(to_splines_and_polylines([p], dxfattribs={"layer": "A"}))
        assert polyline.is_3d_polyline is True
        assert polyline.dxf.layer == "A"
        # the segments of a 2D POLYLINE have no z-coordinate of their own
        assert [line.dxf.end for line in polyline.virtual_entities()] == [
            (10, 0, 8),
            (10, 10, 2),
        ]

    def test_to_mpolygons_returns_expected_dxf_type(self, path):
        # Works internally like to_hatches() but with polyline paths
        # as boundaries only.
        polygons = list(
            to_mpolygons(
                path,
                dxfattribs={
                    "color": 6,  # boundary line color
                    "fill_color": 1,
                },
            )
        )
        assert len(polygons) == 1
        mp = polygons[0]
        assert mp.dxftype() == "MPOLYGON"
        assert len(mp.paths) == 1
        assert mp.dxf.color == 6
        assert mp.dxf.fill_color == 1


# Issue #224 regression test
@pytest.fixture
def ellipse():
    layout = VirtualLayout()
    return layout.add_ellipse(
        center=(1999.488177113287, -1598.02265357955, 0.0),
        major_axis=(629.968069297, 0.0, 0.0),
        ratio=0.495263197,
        start_param=-1.261396328799999,
        end_param=-0.2505454928,
        dxfattribs={
            "layer": "0",
            "linetype": "Continuous",
            "color": 3,
            "extrusion": (0.0, 0.0, -1.0),
        },
    )


def test_to_multi_path():
    p0 = Path((1, 0, 0))
    p0.line_to((2, 0, 0))
    p0.move_to((3, 0, 0))  # will be replaced by move_to(4, 0, 0)
    p1 = Path((4, 0, 0))
    p1.line_to((5, 0, 0))
    p1.move_to((6, 0, 0))
    path = to_multi_path([p0, p1])
    assert path.has_sub_paths is True
    assert path.start == (1, 0, 0)
    assert path.end == (6, 0, 0)
    assert path[1].type == Command.MOVE_TO
    assert path[1].end == (4, 0, 0)


def test_to_multi_path_ignores_empty_paths():
    p0 = Path((1, 0, 0))
    p0.line_to((2, 0, 0))
    empty = Path((100, 0, 0))
    path = to_multi_path([p0, empty])
    assert len(path) == 1
    assert path.has_sub_paths is False
    assert path.end.isclose((2, 0, 0))


def test_single_paths_from_a_single_path_object():
    p = Path((1, 0, 0))
    assert len(list(single_paths([p]))) == 1


def test_single_paths_from_a_multi_path_object():
    p = Path((1, 0, 0))
    p.line_to((2, 0, 0))  # 1st sub-path
    p.move_to((3, 0, 0))  # 2nd sub-path
    p.line_to((4, 0, 0))
    p.move_to((5, 0, 0))  # 3rd sub-path
    paths = list(single_paths([p]))
    assert len(paths) == 3


def test_issue_224_end_points(ellipse):
    p = make_path(ellipse)

    assert ellipse.start_point.isclose(p.start)
    assert ellipse.end_point.isclose(p.end)

    # end point locations measured in BricsCAD:
    assert ellipse.start_point.isclose((2191.3054, -1300.8375), abs_tol=1e-4)
    assert ellipse.end_point.isclose((2609.7870, -1520.6677), abs_tol=1e-4)


def test_issue_494_make_path_from_spline_defined_by_fit_points_and_tangents():
    from ezdxf.entities import Spline

    spline = Spline.new(
        dxfattribs={
            "degree": 3,
            "start_tangent": (0.9920663924871818, 0.1257150464243202, 0.0),
            "end_tangent": (0.9999448476387669, -0.0105024606965807, 0.0),
        },
    )
    spline.fit_points = [
        (209.5080107190219, 206.963463282597, 0.0),
        (209.55254921431026, 206.96662062623636, 0.0),
    ]
    p = make_path(spline)
    assert len(p) > 0


class TestAllLinesToCurveConverter:
    def test_create_a_curve3_command(self):
        path = Path()
        path.line_to((1, 0))
        path = lines_to_curve3(path)
        assert path[0].type == Command.CURVE3_TO

    def test_create_a_curve4_command(self):
        path = Path()
        path.line_to((1, 0))
        path = lines_to_curve4(path)
        assert path[0].type == Command.CURVE4_TO

    @pytest.mark.parametrize(
        "func",
        [
            lines_to_curve3,
            lines_to_curve4,
        ],
    )
    def test_line_to_curve_creates_a_linear_segment(self, func):
        v1, v2 = 1, 2
        path = Path(start=(v1, v1, v1))
        path.line_to((v2, v2, v2))
        path = func(path)
        vertices = list(path.flattening(1))
        assert len(vertices) > 2
        assert all(
            [math.isclose(v.x, v.y) and math.isclose(v.x, v.z) for v in vertices]
        ), "all vertices have to be located along a line (x == y == z)"

    def test_remove_line_segments_of_zero_length_at_the_start(self):
        # CURVE3_TO and CURVE4_TO can not process zero length segments
        path = Path()
        path.line_to((0, 0))  # line segment of length==0 should be removed
        path.line_to((1, 0))
        path = lines_to_curve4(path)
        assert len(path) == 1
        assert path.start == (0, 0)
        assert path[0].type == Command.CURVE4_TO
        assert path[0].end == (1, 0)

    def test_remove_line_segments_of_zero_length_between_commands(self):
        # CURVE3_TO and CURVE4_TO can not process zero length segments
        path = Path()
        path.line_to((1, 0))
        path.line_to((1, 0))  # line segment of length==0 should be removed
        path.line_to((2, 0))
        path = lines_to_curve4(path)
        assert len(path) == 2
        assert path.start == (0, 0)
        assert path[0].type == Command.CURVE4_TO
        assert path[0].end == (1, 0)
        assert path[1].type == Command.CURVE4_TO
        assert path[1].end == (2, 0)

    def test_remove_line_segments_of_zero_length_at_the_end(self):
        # CURVE3_TO and CURVE4_TO can not process zero length segments
        path = Path()
        path.line_to((1, 0))
        path.line_to((1, 0))  # line segment of length==0 should be removed
        path = lines_to_curve4(path)
        assert len(path) == 1
        assert path.start == (0, 0)
        assert path[0].type == Command.CURVE4_TO
        assert path[0].end == (1, 0)

    def test_does_not_remove_a_line_representing_a_single_point(self):
        path = Path((1, 0))
        path.line_to((1, 0))  # represents the point (1, 0)
        path = lines_to_curve4(path)
        assert len(path) == 1
        assert path[0].type == Command.LINE_TO

    @pytest.mark.parametrize(
        "start,delta",
        [
            (0, 1e-11),
            (10, 1e-8),
        ],
    )
    def test_for_very_short_line_segments(self, start, delta):
        path = Path((start, 0, 0))
        path.line_to((start + delta, 0, 0))
        path = lines_to_curve4(path)
        assert len(path) == 1
        assert path[0].type == Command.CURVE4_TO
        assert len(list(path.flattening(1))) > 3

    @pytest.mark.parametrize(
        "start,delta",
        [
            (0, 1e-12),
            (10, 5e-13),
        ],
    )
    def test_which_length_is_too_short_to_create_a_curve(self, start, delta):
        path = Path((start, 0, 0))
        path.line_to((start + delta, 0, 0))
        path = lines_to_curve4(path)
        assert len(path) == 1
        assert (
            path[0].type == Command.LINE_TO
        ), "should not remove a single line segment representing a point"
        assert len(list(path.flattening(1))) == 2

    @pytest.mark.parametrize(
        "func,cmd_type",
        [
            (lines_to_curve3, Command.CURVE3_TO),
            (lines_to_curve4, Command.CURVE4_TO),
        ],
    )
    @pytest.mark.parametrize("origin", [1e9, -1e9])
    def test_keeps_visible_lines_far_from_origin(self, func, cmd_type, origin):
        path = Path((origin, 0, 0))
        path.line_to((origin + 1, 0, 0))
        path.line_to((origin + 2, 0, 0))
        result = func(path)
        assert len(result) == 2
        assert all(cmd.type == cmd_type for cmd in result)


class TestIsRectangular:
    def test_empty_path(self):
        assert is_rectangular(Path()) is False

    def test_less_than_four_corners(self):
        p = from_vertices([(0, 0), (1, 0), (1, 1)])
        assert is_rectangular(p) is False

    def test_open_square(self):
        p = from_vertices([(0, 0), (1, 0), (1, 1), (0, 1)])
        assert is_rectangular(p) is True

    def test_closed_square(self):
        p = from_vertices([(0, 0), (1, 0), (1, 1), (0, 1), (0, 0)])
        assert is_rectangular(p) is True

    def test_rectangle(self):
        p = from_vertices([(0, 0), (2, 0), (2, 1), (0, 1)])
        assert is_rectangular(p) is True

    def test_parallelogram(self):
        p = from_vertices([(0, 0), (2, 0), (3, 1), (1, 1)])
        assert is_rectangular(p) is False

    def test_non_aligned_square(self):
        p = from_vertices(forms.rotate(forms.square(2), 30))
        assert is_rectangular(p, aligned=False) is True

    def test_bowtie_is_not_a_rectangle(self):
        p = from_vertices([(0, 0), (1, 0), (0, 1), (1, 1)])
        assert is_rectangular(p) is False
        assert is_rectangular(p, aligned=False) is False

    def test_cubic_bezier_bowtie_is_not_a_rectangle(self):
        p = Path((0, 0))
        p.curve4_to((1, 1), (1, 0), (0, 1))
        assert is_rectangular(p) is False
        assert is_rectangular(p, aligned=False) is False

    def test_curved_path_is_not_a_rectangle(self):
        p = Path((0, 0))
        p.line_to((1, 0))
        p.line_to((1, 1))
        p.curve4_to((0, 1), (0.5, 1.2), (0.5, 0.8))
        assert is_rectangular(p, aligned=False) is False

    def test_multi_path_is_not_a_rectangle(self):
        p = from_vertices([(0, 0), (1, 0), (1, 1), (0, 1)])
        p.move_to((5, 5))
        p.line_to((6, 5))
        assert is_rectangular(p) is False

    def test_duplicate_corners_are_rejected(self):
        p = Path((0, 0))
        p.line_to((1, 0))
        p.line_to((1, 0))
        p.line_to((1, 1))
        assert is_rectangular(p) is False

    def test_aligned_rejects_skew_3d_rectangle(self):
        p = from_vertices([(0, 0, 0), (2, 0, 0), (2, 1, 0.5), (0, 1, 0.5)])
        assert is_rectangular(p, aligned=True) is False
        assert is_rectangular(p, aligned=False) is True

    def test_aligned_rejects_non_planar_quadrilateral(self):
        p = from_vertices([(0, 0, 0), (2, 0, 0), (2, 1, 0), (0, 1, 1)])
        assert is_rectangular(p, aligned=True) is False

    @pytest.mark.parametrize("origin", [1e9, -1e9])
    def test_far_origin_closed_rectangle(self, origin):
        ulp = math.ulp(origin)
        p = Path((origin, origin))
        p.line_to((origin + 10, origin))
        p.line_to((origin + 10, origin + 10))
        p.line_to((origin, origin + 10))
        p.line_to((origin + 2 * ulp, origin))
        assert is_rectangular(p) is True

    def test_far_origin_visible_closure_gap_is_not_a_rectangle(self):
        origin = 1e9
        p = Path((origin, origin))
        p.line_to((origin + 10, origin))
        p.line_to((origin + 10, origin + 10))
        p.line_to((origin, origin + 10))
        p.line_to((origin + 0.5, origin))
        assert is_rectangular(p) is False

    @pytest.mark.parametrize("origin", [1e6, 1e9, 1e10, 1e12])
    @pytest.mark.parametrize("angle", [17.5, 61.2, 123.4, -31.7])
    def test_rotated_far_origin_rectangle(self, origin, angle):
        points = [
            Vec3(point) + Vec3(origin, origin)
            for point in forms.rotate(forms.square(10), angle)
        ]
        p = from_vertices(points)
        assert is_rectangular(p, aligned=False) is True

    def test_far_origin_bowtie_is_not_a_rectangle(self):
        origin = 1e9
        points = [
            Vec3(point) + Vec3(origin, origin)
            for point in forms.rotate([(0, 0), (10, 0), (0, 10), (10, 10)], 61.2)
        ]
        p = from_vertices(points)
        assert is_rectangular(p, aligned=False) is False


def test_polyline_with_bulge_value_greater_one():
    msp = VirtualLayout()
    pline = msp.add_lwpolyline([(0, 0, 0, 0, 2), (1, 0)])
    p = make_path(pline, segments=12)

    assert len(p) == 4


def test_to_bsplines_and_vertices_processes_multi_path_lines_independently():
    path = Path((0, 0))
    path.line_to((1, 0))
    path.move_to((5, 5))
    path.line_to((6, 5))
    result = list(to_bsplines_and_vertices(path))
    assert result == [
        [Vec3(0, 0), Vec3(1, 0)],
        [Vec3(5, 5), Vec3(6, 5)],
    ]


def test_to_bsplines_and_vertices_processes_multi_path_curves_independently():
    from ezdxf.math import BSpline

    path = Path((0, 0))
    path.curve4_to((2, 0), (0.5, 1), (1.5, 1))
    path.move_to((2, 0))
    path.curve4_to((4, 0), (2.5, -1), (3.5, -1))
    result = list(to_bsplines_and_vertices(path))
    assert len(result) == 2
    assert all(isinstance(item, BSpline) for item in result)
    assert result[0].control_points[0].isclose((0, 0))
    assert result[0].control_points[-1].isclose((2, 0))
    assert result[1].control_points[0].isclose((2, 0))
    assert result[1].control_points[-1].isclose((4, 0))


def test_add_bezier4p_uses_absolute_tolerance_far_from_origin():
    origin = 1e9
    curve = Bezier4P(
        Vec3.list(
            [
                (origin, origin),
                (origin + 0.05, origin + 0.1),
                (origin + 0.5, origin + 0.1),
                (origin + 0.6, origin),
            ]
        )
    )
    path = Path((origin, origin))
    tools.add_bezier4p(path, [curve])
    assert len(path) == 1
    assert path[0].type == Command.CURVE4_TO
    assert path.end.isclose((origin + 0.6, origin), rel_tol=0.0, abs_tol=1e-6)


def test_add_bezier4p_ignores_ulp_gap_far_from_origin():
    origin = 1e9
    delta = 2.0 * math.ulp(origin)
    curve = Bezier4P(
        Vec3.list(
            [
                (origin + delta, origin),
                (origin + 1.0, origin + 1.0),
                (origin + 2.0, origin + 1.0),
                (origin + 3.0, origin),
            ]
        )
    )
    path = Path((origin, origin))
    tools.add_bezier4p(path, [curve])
    assert len(path) == 1
    assert path[0].type == Command.CURVE4_TO


def test_add_bezier4p_keeps_visible_gap_far_from_origin():
    origin = 1e9
    curve = Bezier4P(
        Vec3.list(
            [
                (origin + 0.05, origin),
                (origin + 1.0, origin + 1.0),
                (origin + 2.0, origin + 1.0),
                (origin + 3.0, origin),
            ]
        )
    )
    path = Path((origin, origin))
    tools.add_bezier4p(path, [curve])
    assert [cmd.type for cmd in path] == [Command.LINE_TO, Command.CURVE4_TO]
    assert path[0].end == Vec3(origin + 0.05, origin)


def test_add_bezier3p_ignores_ulp_gap_far_from_origin():
    origin = 1e9
    delta = 2.0 * math.ulp(origin)
    curve = Bezier3P(
        Vec3.list(
            [
                (origin + delta, origin),
                (origin + 1.0, origin + 1.0),
                (origin + 2.0, origin),
            ]
        )
    )
    path = Path((origin, origin))
    tools.add_bezier3p(path, [curve])
    assert len(path) == 1
    assert path[0].type == Command.CURVE3_TO


@pytest.mark.parametrize("origin", [1e9, -1e9])
def test_add_2d_polyline_uses_absolute_tolerance_far_from_origin(origin):
    path = Path()
    points = [
        (origin, origin, 0),
        (origin + 10, origin, 0),
        (origin + 10, origin + 10, 0),
        (origin + 0.1, origin, 0),
    ]
    tools.add_2d_polyline(path, points, close=True, ocs=OCS(), elevation=0)
    assert len(path) == 4
    assert path.is_closed is True


@pytest.mark.parametrize("origin", [0, 1e9])
def test_add_2d_polyline_bulge_far_from_origin(origin):
    path = Path()
    points = [(origin, origin, 0.5), (origin + 0.1, origin, 0)]
    tools.add_2d_polyline(path, points, close=False, ocs=OCS(), elevation=0)
    assert len(path) == 2
    assert all(cmd.type == Command.CURVE4_TO for cmd in path)
    assert path.start == (origin, origin, 0)
    assert path.end == Vec3(origin + 0.1, origin)


def test_have_close_control_vertices_rejects_length_mismatch():
    a = Path((0, 0))
    a.line_to((1, 0))
    b = Path((0, 0))
    b.line_to((1, 0))
    b.line_to((2, 0))
    assert tools.have_close_control_vertices(a, b) is False
    assert tools.have_close_control_vertices(b, a) is False


def test_have_close_control_vertices_accepts_equal_paths():
    a = from_vertices([(0, 0), (1, 0), (1, 1)])
    b = from_vertices([(0, 0), (1, 0), (1, 1)])
    assert tools.have_close_control_vertices(a, b) is True


class TestCurveAdditionOrientation:
    def test_make_path_from_circle_preserves_orientation(self):
        msp = VirtualLayout()
        circle = msp.add_circle((0, 0), 5)
        path = make_path(circle)
        assert path.has_clockwise_orientation() is False

    def test_make_path_from_full_ellipse_preserves_orientation(self):
        msp = VirtualLayout()
        ellipse = msp.add_ellipse((0, 0), major_axis=(5, 0), ratio=0.5)
        path = make_path(ellipse)
        assert path.has_clockwise_orientation() is False

    def test_add_far_origin_rotated_ellipse_preserves_orientation(self):
        ellipse = ConstructionEllipse.from_arc(
            center=(1e9, -1e9),
            radius=123.45,
            extrusion=(1, 1, 1),
            start_angle=0,
            end_angle=360,
        )
        path = Path()
        tools.add_ellipse(path, ellipse)
        assert path.has_clockwise_orientation() is False
        assert path.start == ellipse.start_point

    def test_add_closed_spline_preserves_orientation(self):
        spline = BSpline.from_fit_points([(0, 0), (1, -1), (2, 0), (1, 1), (0, 0)])
        path = Path()
        tools.add_spline(path, spline)
        assert path.is_closed is True
        assert path.has_clockwise_orientation() is False


class TestAddEllipseValidation:
    @pytest.mark.parametrize("segments", [0, -1, 1_000_001])
    def test_rejects_invalid_segments_on_tiny_span(self, segments):
        ellipse = ConstructionEllipse(start_param=0, end_param=1e-10)
        path = Path((5, 5, 0))
        with pytest.raises(ValueError):
            tools.add_ellipse(path, ellipse, segments=segments)
        assert len(path) == 0
        assert path.start == (5, 5, 0)

    @pytest.mark.parametrize("segments", [2.5, "1", None])
    def test_rejects_invalid_segment_type(self, segments):
        ellipse = ConstructionEllipse(start_param=0, end_param=1e-10)
        path = Path((5, 5, 0))
        with pytest.raises(TypeError):
            tools.add_ellipse(path, ellipse, segments=segments)
        assert len(path) == 0
        assert path.start == (5, 5, 0)

    def test_keeps_path_unchanged_on_generator_error(self):
        ellipse = ConstructionEllipse(start_param=0, end_param=math.pi)
        ellipse.end_param = math.nan
        path = Path((5, 5, 0))
        with pytest.raises(ValueError):
            tools.add_ellipse(path, ellipse)
        assert len(path) == 0
        assert path.start == (5, 5, 0)


class TestAddSplineValidation:
    @pytest.fixture
    def fast_spline(self):
        return BSpline.from_fit_points([(2, 0), (4, 1), (6, -1), (8, 0)])

    @pytest.mark.parametrize("level", [0, -1, 1_000_001])
    def test_rejects_invalid_level_on_fast_path(self, fast_spline, level):
        assert fast_spline.degree == 3
        assert fast_spline.is_rational is False
        assert fast_spline.is_clamped is True
        path = Path((5, 5, 0))
        with pytest.raises(ValueError):
            tools.add_spline(path, fast_spline, level=level)
        assert len(path) == 0
        assert path.start == (5, 5, 0)

    @pytest.mark.parametrize("level", [2.5, "4", None])
    def test_rejects_invalid_level_type(self, fast_spline, level):
        path = Path((5, 5, 0))
        with pytest.raises(TypeError):
            tools.add_spline(path, fast_spline, level=level)
        assert len(path) == 0
        assert path.start == (5, 5, 0)

    def test_rejects_invalid_level_on_approximation_path(self):
        spline = BSpline([(0, 0), (1, 1), (2, 0)], order=3)
        path = Path((5, 5, 0))
        with pytest.raises(ValueError):
            tools.add_spline(path, spline, level=0)
        assert len(path) == 0
        assert path.start == (5, 5, 0)


class TestAdd2dPolylineValidation:
    @pytest.mark.parametrize("segments", [0, -1, 1_000_001])
    def test_rejects_invalid_segments(self, segments):
        path = Path((5, 5, 0))
        points = [(0, 0, 0), (1, 0, 0.5)]
        with pytest.raises(ValueError):
            tools.add_2d_polyline(path, points, False, OCS(), 0, segments)
        assert len(path) == 0
        assert path.start == (5, 5, 0)

    @pytest.mark.parametrize("segments", [1.5, "1", None])
    def test_rejects_invalid_segment_type(self, segments):
        path = Path((5, 5, 0))
        points = [(0, 0, 0), (1, 0, 0.5)]
        with pytest.raises(TypeError):
            tools.add_2d_polyline(path, points, False, OCS(), 0, segments)
        assert len(path) == 0
        assert path.start == (5, 5, 0)

    @pytest.mark.parametrize(
        "points,error",
        [
            ([(0, 0, 0), (1, 0)], ValueError),
            ([(0, 0, 0), (math.nan, 0, 0)], ValueError),
            ([(0, 0, 0), (0, math.inf, 0)], ValueError),
            ([(0, 0, 0), (1, 0, math.nan)], ValueError),
            ([(0, 0, 0), (1, 0, "x")], TypeError),
            ([(0, 0, 0), "invalid"], ValueError),
        ],
    )
    def test_rejects_invalid_points_without_mutation(self, points, error):
        path = Path((5, 5, 0))
        with pytest.raises(error):
            tools.add_2d_polyline(path, points, False, OCS(), 0)
        assert len(path) == 0
        assert path.start == (5, 5, 0)

    @pytest.mark.parametrize("elevation", [math.nan, math.inf, -math.inf])
    def test_rejects_invalid_elevation(self, elevation):
        path = Path((5, 5, 0))
        points = [(0, 0, 0), (1, 0, 0)]
        with pytest.raises(ValueError):
            tools.add_2d_polyline(path, points, False, OCS(), elevation)
        assert len(path) == 0
        assert path.start == (5, 5, 0)

    @pytest.mark.parametrize("elevation", ["0", None])
    def test_rejects_invalid_elevation_type(self, elevation):
        path = Path((5, 5, 0))
        points = [(0, 0, 0), (1, 0, 0)]
        with pytest.raises(TypeError):
            tools.add_2d_polyline(path, points, False, OCS(), elevation)
        assert len(path) == 0
        assert path.start == (5, 5, 0)

    @pytest.mark.parametrize("ocs", [None, "invalid", object()])
    def test_rejects_invalid_ocs(self, ocs):
        path = Path((5, 5, 0))
        points = [(0, 0, 0), (1, 0, 0)]
        with pytest.raises(TypeError):
            tools.add_2d_polyline(path, points, False, ocs, 0)
        assert len(path) == 0
        assert path.start == (5, 5, 0)

    def test_rejects_non_empty_path_without_mutation(self):
        path = Path((0, 0))
        path.line_to((1, 0))
        points = [(0, 0, 0), (2, 0, 0)]
        with pytest.raises(ValueError):
            tools.add_2d_polyline(path, points, False, OCS(), 0)
        assert len(path) == 1
        assert path.end == (1, 0)

    @pytest.mark.parametrize("origin", [0, 1e9, -1e9])
    def test_snaps_near_closed_endpoint(self, origin):
        delta = 5e-13 if origin == 0 else 2.0 * math.ulp(origin)
        path = Path()
        points = [
            (origin, origin, 0),
            (origin + 10, origin, 0),
            (origin + 10, origin + 10, 0),
            (origin + delta, origin, 0),
        ]
        tools.add_2d_polyline(path, points, close=True, ocs=OCS(), elevation=0)
        assert len(path) == 3
        assert path.end == Vec3(origin, origin)
        assert path.end == path.start
        assert path.is_closed is True
