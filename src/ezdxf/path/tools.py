# Copyright (c) 2020-2026, Manfred Moitzi
# License: MIT License
from __future__ import annotations
from typing import (
    TYPE_CHECKING,
    Any,
    Iterable,
    Iterator,
    Optional,
    Sequence,
)
import math

from ezdxf.math import (
    Vec2,
    Vec3,
    UVec,
    Z_AXIS,
    OCS,
    UCS,
    Matrix44,
    BoundingBox,
    ConstructionEllipse,
    cubic_bezier_from_ellipse,
    Bezier4P,
    Bezier3P,
    BSpline,
    reverse_bezier_curves,
    bulge_to_arc,
    linear_vertex_spacing,
    inscribe_circle_tangent_length,
    cubic_bezier_arc_parameters,
    cubic_bezier_bbox,
    quadratic_bezier_bbox,
)
from ezdxf.math.triangulation import mapbox_earcut_2d
from ezdxf.math.typesafe import as_float, as_int
from ezdxf.math.typesafe_vectors import as_vec3, as_vec3_list
from ezdxf.query import EntityQuery

from .path import (
    Path,
    MAX_DISTANCE,
    MIN_SEGMENTS,
    MAX_SEGMENTS,
    G1_TOL,
    _endpoint_tolerance,
    _points_coincident,
    _validate_distance,
    _validate_level,
    _validate_segments,
)
from .commands import Command
from . import converter, nesting

if TYPE_CHECKING:
    from ezdxf.eztypes import GenericLayoutType


__all__ = [
    "bbox",
    "precise_bbox",
    "fit_paths_into_box",
    "transform_paths",
    "transform_paths_to_ocs",
    "render_lwpolylines",
    "render_polylines2d",
    "render_polylines3d",
    "render_lines",
    "render_hatches",
    "render_mpolygons",
    "render_splines_and_polylines",
    "add_bezier4p",
    "add_bezier3p",
    "add_ellipse",
    "add_2d_polyline",
    "add_spline",
    "to_multi_path",
    "single_paths",
    "have_close_control_vertices",
    "lines_to_curve3",
    "lines_to_curve4",
    "fillet",
    "polygonal_fillet",
    "chamfer",
    "chamfer2",
    "triangulate",
    "is_rectangular",
]


def to_multi_path(paths: Iterable[Path]) -> Path:
    """Returns a multi-path object from all given paths and their sub-paths.
    Ignores paths without any commands (empty paths).
    """
    multi_path = Path()
    for p in paths:
        multi_path.extend_multi_path(p)
    return multi_path


def single_paths(paths: Iterable[Path]) -> Iterable[Path]:
    """Yields all given paths and their sub-paths as single path objects."""
    for p in paths:
        if p.has_sub_paths:
            yield from p.sub_paths()
        else:
            yield p


def transform_paths(paths: Iterable[Path], m: Matrix44) -> list[Path]:
    """Transform multiple path objects at once by transformation matrix `m`.

    Args:
        paths: iterable of :class:`Path` objects
        m: transformation matrix of type :class:`~ezdxf.math.Matrix44`

    Returns:
        list of transformed :class:`Path` objects

    """
    return [p.transform(m) for p in paths]


def transform_paths_to_ocs(paths: Iterable[Path], ocs: OCS) -> list[Path]:
    """Transform multiple :class:`Path` objects at once from WCS to OCS.

    Args:
        paths: iterable of :class:`Path` objects
        ocs: OCS transformation of type :class:`~ezdxf.math.OCS`

    Returns:
        list of transformed :class:`Path` objects

    """
    t = ocs.matrix.copy()
    t.transpose()
    return transform_paths(paths, t)


def bbox(paths: Iterable[Path], *, fast=False) -> BoundingBox:
    """Returns the :class:`~ezdxf.math.BoundingBox` for the given paths.

    Args:
        paths: iterable of :class:`Path` objects
        fast: calculates the precise bounding box of Bézier curves if
            ``False``, otherwise uses the control points of Bézier curves to
            determine their bounding box.

    Returns:
        :class:`~ezdxf.math.BoundingBox` object

    """
    box = BoundingBox()
    for p in paths:
        if fast:
            box.extend(p.control_vertices())
        else:
            bb = precise_bbox(p)
            if bb.has_data:
                box.extend((bb.extmin, bb.extmax))
    return box


def precise_bbox(path: Path) -> BoundingBox:
    """Returns the precise :class:`~ezdxf.math.BoundingBox` for the given paths."""
    if len(path) == 0:  # empty path
        return BoundingBox()
    start = path.start
    points: list[Vec3] = [start]
    for cmd in path.commands():
        if cmd.type == Command.LINE_TO:
            points.append(cmd.end)
        elif cmd.type == Command.CURVE4_TO:
            bb = cubic_bezier_bbox(
                Bezier4P((start, cmd.ctrl1, cmd.ctrl2, cmd.end))  # type: ignore
            )
            points.append(bb.extmin)
            points.append(bb.extmax)
        elif cmd.type == Command.CURVE3_TO:
            bb = quadratic_bezier_bbox(Bezier3P((start, cmd.ctrl, cmd.end)))  # type: ignore
            points.append(bb.extmin)
            points.append(bb.extmax)
        elif cmd.type == Command.MOVE_TO:
            points.append(cmd.end)
        start = cmd.end

    return BoundingBox(points)


def fit_paths_into_box(
    paths: Iterable[Path],
    size: tuple[float, float, float],
    uniform: bool = True,
    source_box: Optional[BoundingBox] = None,
) -> list[Path]:
    """Scale the given `paths` to fit into a box of the given `size`.

    The scaling ensures that all path vertices are inside the box borders.
    If `source_box` is ``None``, the function calculates the default source
    bounding box from the control points of the `paths`.

    A target dimension of 0 projects the `paths` onto the plane perpendicular
    to that axis. A z-size of 0 projects the `paths` into the xy-plane, an
    x-size of 0 projects them into the yz-plane, and a y-size of 0 projects
    them into the xz-plane.

    The function returns the paths unchanged for empty input and for a source
    box without data. It validates `size` only when it scales the paths.

    Args:
        paths: iterable of :class:`~ezdxf.path.Path` objects
        size: target box size as tuple of x-, y- and z-size values
        uniform: ``True`` for uniform scaling
        source_box: precalculated source bounding box, or ``None`` to
            calculate the default source bounding box from the control vertices

    Returns:
        list of transformed :class:`~ezdxf.path.Path` objects

    Raises:
        TypeError: if `size` is not a point compatible object when scaling
            is required
        ValueError: if `size` has non-finite or negative values, or if all
            dimensions are zero when scaling is required

    """
    paths = list(paths)
    if len(paths) == 0:
        return paths
    if source_box is None:
        current_box = bbox(paths, fast=True)
    else:
        current_box = source_box
    if not current_box.has_data or current_box.size == (0, 0, 0):
        return paths
    target_size = as_vec3(size, "size")
    if target_size == (0, 0, 0) or min(target_size) < 0.0:
        raise ValueError("invalid target size")

    if uniform:
        sx, sy, sz = _get_uniform_scaling(current_box.size, target_size)
    else:
        sx, sy, sz = _get_non_uniform_scaling(current_box.size, target_size)
    m = Matrix44.scale(sx, sy, sz)
    return transform_paths(paths, m)


def _get_uniform_scaling(
    current_size: Vec3, target_size: Vec3
) -> tuple[float, float, float]:
    scale_x = math.inf
    if current_size.x > 0.0 and target_size.x > 0.0:
        scale_x = target_size.x / current_size.x
    scale_y = math.inf
    if current_size.y > 0.0 and target_size.y > 0.0:
        scale_y = target_size.y / current_size.y
    scale_z = math.inf
    if current_size.z > 0.0 and target_size.z > 0.0:
        scale_z = target_size.z / current_size.z

    uniform_scale = min(scale_x, scale_y, scale_z)
    if math.isinf(uniform_scale):
        # No positive source extent requires scaling; keep the remaining
        # positive target axes unconstrained.
        uniform_scale = 1.0
    scale_x = uniform_scale if target_size.x > 0.0 else 0.0
    scale_y = uniform_scale if target_size.y > 0.0 else 0.0
    scale_z = uniform_scale if target_size.z > 0.0 else 0.0
    return scale_x, scale_y, scale_z


def _get_non_uniform_scaling(
    current_size: Vec3, target_size: Vec3
) -> tuple[float, float, float]:
    scale_x = 1.0
    if current_size.x > 0.0:
        scale_x = target_size.x / current_size.x
    scale_y = 1.0
    if current_size.y > 0.0:
        scale_y = target_size.y / current_size.y
    scale_z = 1.0
    if current_size.z > 0.0:
        scale_z = target_size.z / current_size.z
    return scale_x, scale_y, scale_z


# Path to entity converter and render utilities:


def render_lwpolylines(
    layout: GenericLayoutType,
    paths: Iterable[Path],
    *,
    distance: float = MAX_DISTANCE,
    segments: int = MIN_SEGMENTS,
    extrusion: UVec = Z_AXIS,
    dxfattribs=None,
) -> EntityQuery:
    """Render the given `paths` into `layout` as
    :class:`~ezdxf.entities.LWPolyline` entities.
    The `extrusion` vector is applied to all paths, all vertices are projected
    onto the plane normal to this extrusion vector. The default extrusion vector
    is the WCS z-axis. The plane elevation is the distance from the WCS origin
    to the start point of the first path.

    Args:
        layout: the modelspace, a paperspace layout or a block definition
        paths: iterable of :class:`Path` objects
        distance: maximum distance, see :meth:`Path.flattening`
        segments: minimum segment count per Bézier curve
        extrusion: extrusion vector for all paths
        dxfattribs: additional DXF attribs

    Returns:
        created entities in an :class:`~ezdxf.query.EntityQuery` object

    """
    lwpolylines = list(
        converter.to_lwpolylines(
            paths,
            distance=distance,
            segments=segments,
            extrusion=extrusion,
            dxfattribs=dxfattribs,
        )
    )
    for lwpolyline in lwpolylines:
        layout.add_entity(lwpolyline)
    return EntityQuery(lwpolylines)


def render_polylines2d(
    layout: GenericLayoutType,
    paths: Iterable[Path],
    *,
    distance: float = MAX_DISTANCE,
    segments: int = MIN_SEGMENTS,
    extrusion: UVec = Z_AXIS,
    dxfattribs=None,
) -> EntityQuery:
    """Render the given `paths` into `layout` as 2D
    :class:`~ezdxf.entities.Polyline` entities.
    The `extrusion` vector is applied to all paths, all vertices are projected
    onto the plane normal to this extrusion vector. The default extrusion
    vector is the WCS z-axis. The plane elevation is the distance from the WCS
    origin to the start point of the first path.

    Args:
        layout: the modelspace, a paperspace layout or a block definition
        paths: iterable of :class:`Path` objects
        distance: maximum distance, see :meth:`Path.flattening`
        segments: minimum segment count per Bézier curve
        extrusion: extrusion vector for all paths
        dxfattribs: additional DXF attribs

    Returns:
        created entities in an :class:`~ezdxf.query.EntityQuery` object

    """
    polylines2d = list(
        converter.to_polylines2d(
            paths,
            distance=distance,
            segments=segments,
            extrusion=extrusion,
            dxfattribs=dxfattribs,
        )
    )
    for polyline2d in polylines2d:
        layout.add_entity(polyline2d)
    return EntityQuery(polylines2d)


def render_hatches(
    layout: GenericLayoutType,
    paths: Iterable[Path],
    *,
    edge_path: bool = True,
    distance: float = MAX_DISTANCE,
    segments: int = MIN_SEGMENTS,
    g1_tol: float = G1_TOL,
    extrusion: UVec = Z_AXIS,
    dxfattribs=None,
) -> EntityQuery:
    """Render the given `paths` into `layout` as
    :class:`~ezdxf.entities.Hatch` entities.
    The `extrusion` vector is applied to all paths, all vertices are projected
    onto the plane normal to this extrusion vector. The default extrusion vector
    is the WCS z-axis. The plane elevation is the distance from the WCS origin
    to the start point of the first path.

    Args:
        layout: the modelspace, a paperspace layout or a block definition
        paths: iterable of :class:`Path` objects
        edge_path: ``True`` for edge paths build of LINE and SPLINE edges,
            ``False`` for only LWPOLYLINE paths as boundary paths
        distance: maximum distance, see :meth:`Path.flattening`
        segments: minimum segment count per Bézier curve to flatten polyline paths
        g1_tol: tolerance for G1 continuity check to separate SPLINE edges
        extrusion: extrusion vector for all paths
        dxfattribs: additional DXF attribs

    Returns:
        created entities in an :class:`~ezdxf.query.EntityQuery` object

    """
    hatches = list(
        converter.to_hatches(
            paths,
            edge_path=edge_path,
            distance=distance,
            segments=segments,
            g1_tol=g1_tol,
            extrusion=extrusion,
            dxfattribs=dxfattribs,
        )
    )
    for hatch in hatches:
        layout.add_entity(hatch)
    return EntityQuery(hatches)


def render_mpolygons(
    layout: GenericLayoutType,
    paths: Iterable[Path],
    *,
    distance: float = MAX_DISTANCE,
    segments: int = MIN_SEGMENTS,
    extrusion: UVec = Z_AXIS,
    dxfattribs=None,
) -> EntityQuery:
    """Render the given `paths` into `layout` as
    :class:`~ezdxf.entities.MPolygon` entities. The MPOLYGON entity supports
    only polyline boundary paths. All curves will be approximated.

    The `extrusion` vector is applied to all paths, all vertices are projected
    onto the plane normal to this extrusion vector. The default extrusion vector
    is the WCS z-axis. The plane elevation is the distance from the WCS origin
    to the start point of the first path.

    Args:
        layout: the modelspace, a paperspace layout or a block definition
        paths: iterable of :class:`Path` objects
        distance: maximum distance, see :meth:`Path.flattening`
        segments: minimum segment count per Bézier curve to flatten polyline paths
        extrusion: extrusion vector for all paths
        dxfattribs: additional DXF attribs

    Returns:
        created entities in an :class:`~ezdxf.query.EntityQuery` object

    """
    polygons = list(
        converter.to_mpolygons(
            paths,
            distance=distance,
            segments=segments,
            extrusion=extrusion,
            dxfattribs=dxfattribs,
        )
    )
    for polygon in polygons:
        layout.add_entity(polygon)
    return EntityQuery(polygons)


def render_polylines3d(
    layout: GenericLayoutType,
    paths: Iterable[Path],
    *,
    distance: float = MAX_DISTANCE,
    segments: int = MIN_SEGMENTS,
    dxfattribs=None,
) -> EntityQuery:
    """Render the given `paths` into `layout` as 3D
    :class:`~ezdxf.entities.Polyline` entities.

    Args:
        layout: the modelspace, a paperspace layout or a block definition
        paths: iterable of :class:`Path` objects
        distance: maximum distance, see :meth:`Path.flattening`
        segments: minimum segment count per Bézier curve
        dxfattribs: additional DXF attribs

    Returns:
        created entities in an :class:`~ezdxf.query.EntityQuery` object

    """

    polylines3d = list(
        converter.to_polylines3d(
            paths,
            distance=distance,
            segments=segments,
            dxfattribs=dxfattribs,
        )
    )
    for polyline3d in polylines3d:
        layout.add_entity(polyline3d)
    return EntityQuery(polylines3d)


def render_lines(
    layout: GenericLayoutType,
    paths: Iterable[Path],
    *,
    distance: float = MAX_DISTANCE,
    segments: int = MIN_SEGMENTS,
    dxfattribs=None,
) -> EntityQuery:
    """Render the given `paths` into `layout` as
    :class:`~ezdxf.entities.Line` entities.

    Args:
        layout: the modelspace, a paperspace layout or a block definition
        paths: iterable of :class:`Path` objects
        distance: maximum distance, see :meth:`Path.flattening`
        segments: minimum segment count per Bézier curve
        dxfattribs: additional DXF attribs

    Returns:
        created entities in an :class:`~ezdxf.query.EntityQuery` object

    """
    lines = list(
        converter.to_lines(
            paths,
            distance=distance,
            segments=segments,
            dxfattribs=dxfattribs,
        )
    )
    for line in lines:
        layout.add_entity(line)
    return EntityQuery(lines)


def render_splines_and_polylines(
    layout: GenericLayoutType,
    paths: Iterable[Path],
    *,
    g1_tol: float = G1_TOL,
    dxfattribs=None,
) -> EntityQuery:
    """Render the given `paths` into `layout` as :class:`~ezdxf.entities.Spline`
    and 3D :class:`~ezdxf.entities.Polyline` entities.

    Args:
        layout: the modelspace, a paperspace layout or a block definition
        paths: iterable of :class:`Path` objects
        g1_tol: tolerance for G1 continuity check
        dxfattribs: additional DXF attribs

    Returns:
        created entities in an :class:`~ezdxf.query.EntityQuery` object

    """
    entities = list(
        converter.to_splines_and_polylines(
            paths,
            g1_tol=g1_tol,
            dxfattribs=dxfattribs,
        )
    )
    for entity in entities:
        layout.add_entity(entity)
    return EntityQuery(entities)


def add_ellipse(
    path: Path, ellipse: ConstructionEllipse, segments=1, reset=True
) -> None:
    """Add an elliptical arc to `path` as multiple cubic Bézier curves.

    Use :meth:`~ezdxf.math.ConstructionEllipse.from_arc` of class
    :class:`~ezdxf.math.ConstructionEllipse` to add circular arcs.

    The function detects the connection point to `path` automatically. If
    neither the start- nor the end point of the ellipse is close to the path
    end point, the function adds a line segment from the path end point to the
    ellipse start point (see :func:`add_bezier4p`).

    By default, the function sets the start point of an **empty** path to the
    start point of the ellipse. Set `reset` to ``False`` to prevent this
    behavior.

    Args:
        path: :class:`~ezdxf.path.Path` object
        ellipse: ellipse parameters as :class:`~ezdxf.math.ConstructionEllipse`
            object
        segments: count of Bézier curve segments, at least one segment for
            each quarter (pi/2), ``1`` for the minimum count
        reset: set start point to the start of the ellipse if path is empty

    Raises:
        TypeError: if `segments` is not an integer
        ValueError: if `segments` is outside the range [1, 1000000]

    """
    segments = _validate_segments(segments)
    if abs(ellipse.param_span) < 1e-9:
        return
    curves = list(cubic_bezier_from_ellipse(ellipse, segments))
    if len(path) == 0 and reset:
        path.start = ellipse.start_point
    add_bezier4p(path, curves)


def add_bezier4p(path: Path, curves: Iterable[Bezier4P]) -> None:
    """Add multiple cubic Bézier curves to the given `path`.

    The function connects consecutive curves and checks connection points with
    a fixed absolute tolerance plus an 8-ULP coordinate resolution floor. The
    tolerance is not a relative tolerance. It adds a line segment if the start
    point of a curve does not match the end point of `path`.

    Args:
        path: :class:`~ezdxf.path.Path` object
        curves: iterable of :class:`~ezdxf.math.Bezier4P` objects

    """
    curves = list(curves)
    if not len(curves):
        return
    start = curves[0].control_points[0]
    end = curves[-1].control_points[-1]
    if (
        len(path) > 0
        and _points_coincident(path.end, end)
        and not _points_coincident(path.end, start)
    ):
        # connect to new curves end point
        curves = reverse_bezier_curves(curves)

    for curve in curves:
        start, ctrl1, ctrl2, end = curve.control_points
        if not _points_coincident(start, path.end):
            path.line_to(start)

        # add linear bezier segments as LINE_TO commands
        if _points_coincident(start, ctrl1) and _points_coincident(end, ctrl2):
            path.line_to(end)
        else:
            path.curve4_to(end, ctrl1, ctrl2)


def add_bezier3p(path: Path, curves: Iterable[Bezier3P]) -> None:
    """Add multiple quadratic Bézier curves to the given `path`.

    The function connects consecutive curves and checks connection points with
    a fixed absolute tolerance plus an 8-ULP coordinate resolution floor. The
    tolerance is not a relative tolerance. It adds a line segment if the start
    point of a curve does not match the end point of `path`.

    Args:
        path: :class:`~ezdxf.path.Path` object
        curves: iterable of :class:`~ezdxf.math.Bezier3P` objects

    """
    curves = list(curves)
    if not len(curves):
        return
    start = curves[0].control_points[0]
    end = curves[-1].control_points[-1]
    if (
        len(path) > 0
        and _points_coincident(path.end, end)
        and not _points_coincident(path.end, start)
    ):
        # connect to new curves end point
        curves = reverse_bezier_curves(curves)

    for curve in curves:
        start, ctrl, end = curve.control_points
        if not _points_coincident(start, path.end):
            path.line_to(start)

        if _points_coincident(start, ctrl) or _points_coincident(end, ctrl):
            path.line_to(end)
        else:
            path.curve3_to(end, ctrl)


def _validate_polyline_points(
    points: Iterable[Sequence[float]],
) -> list[tuple[float, float, float]]:
    result: list[tuple[float, float, float]] = []
    for point in points:
        try:
            x, y, bulge = point
        except TypeError:
            raise TypeError(
                "polyline point must be an iterable of (x, y, bulge) values"
            ) from None
        except ValueError:
            raise ValueError(
                "polyline point must contain exactly (x, y, bulge) values"
            ) from None
        result.append((as_float(x, "x"), as_float(y, "y"), as_float(bulge, "bulge")))
    return result


def add_2d_polyline(
    path: Path,
    points: Iterable[Sequence[float]],
    close: bool,
    ocs: OCS,
    elevation: float,
    segments: int = 1,
) -> None:
    """Internal API to add 2D polylines, which can contain bulges, to an
    **empty** path.

    The function checks endpoint coincidence with a fixed absolute tolerance
    plus an 8-ULP coordinate resolution floor. The tolerance is not a relative
    tolerance. If `close` is ``True`` and the last point coincides with the
    first point, the function snaps the last point to the exact start point.

    Args:
        path: empty :class:`~ezdxf.path.Path` object
        points: iterable of (x, y, bulge) points
        close: close the polyline if ``True``
        ocs: OCS transformation of type :class:`~ezdxf.math.OCS`
        elevation: elevation in OCS coordinates, must be a finite real number
        segments: count of Bézier curve segments per bulge in the range
            [1, 1000000]

    Raises:
        TypeError: if `ocs` is not an OCS object, `segments` is not an
            integer, `elevation` is not a real number, or a point is not an
            iterable of three real numbers
        ValueError: if `path` is not empty, `segments` is outside the range
            [1, 1000000], `elevation` is non-finite, or a point coordinate or
            bulge value is non-finite

    """

    def bulge_to(p1: Vec3, p2: Vec3, bulge: float, segments: int):
        if _points_coincident(p1, p2):
            return
        # each cubic_bezier adds 3 segments, need 1 minimum
        num_bez = math.ceil(segments / 3)
        center, start_angle, end_angle, radius = bulge_to_arc(p1, p2, bulge)
        # normalize angles into range 0 .. 2pi
        start_angle = start_angle % math.tau
        end_angle = end_angle % math.tau
        if start_angle > end_angle:
            end_angle += math.tau
        step = (end_angle - start_angle) / num_bez
        origin = Vec3(center)
        reverse = bulge < 0
        indices = range(num_bez - 1, -1, -1) if reverse else range(num_bez)
        pending: Optional[tuple[Vec3, Vec3, Vec3, Vec3]] = None
        first_curve = True

        def add_curve(curve: tuple[Vec3, Vec3, Vec3, Vec3], last: bool) -> None:
            nonlocal first_curve
            start, ctrl1, ctrl2, end = curve
            if first_curve:
                start = path.end
            if last:
                end = p2
            if _points_coincident(start, ctrl1) and _points_coincident(end, ctrl2):
                path.line_to(end)
            else:
                path.curve4_to(end, ctrl1, ctrl2)
            first_curve = False

        for i in indices:
            slice_start = start_angle + step * i
            slice_end = end_angle if i == num_bez - 1 else slice_start + step
            if reverse:
                slice_curves = list(cubic_bezier_arc_parameters(slice_start, slice_end))
                slice_curves.reverse()
            else:
                slice_curves = cubic_bezier_arc_parameters(slice_start, slice_end)
            for points in slice_curves:
                if reverse:
                    points = tuple(reversed(points))
                start, ctrl1, ctrl2, end = (origin + p * radius for p in points)
                if pending is not None:
                    add_curve(pending, False)
                pending = (start, ctrl1, ctrl2, end)
        if pending is not None:
            add_curve(pending, True)

    segments = _validate_segments(segments)
    if not isinstance(ocs, OCS):
        raise TypeError(f"ocs must be an OCS object, got {type(ocs).__name__}")
    elevation = as_float(elevation, "elevation")
    if len(path):
        raise ValueError("Requires an empty path.")
    validated_points = _validate_polyline_points(points)
    if close and len(validated_points) > 1:
        first_x, first_y, _ = validated_points[0]
        last_x, last_y, last_bulge = validated_points[-1]
        if _points_coincident(Vec3(first_x, first_y), Vec3(last_x, last_y)):
            validated_points[-1] = (first_x, first_y, last_bulge)

    prev_point: Optional[Vec3] = None
    prev_bulge: float = 0
    for x, y, bulge in validated_points:
        # Bulge values near 0 but != 0 cause crashes! #329
        if abs(bulge) < 1e-6:
            bulge = 0
        point = Vec3(x, y)
        if prev_point is None:
            path.start = point
            prev_point = point
            prev_bulge = bulge
            continue

        if prev_bulge:
            bulge_to(prev_point, point, prev_bulge, segments)
        else:
            path.line_to(point)
        prev_point = point
        prev_bulge = bulge

    if close and not _points_coincident(path.start, path.end):
        if prev_bulge:
            bulge_to(path.end, path.start, prev_bulge, segments)
        else:
            path.line_to(path.start)

    if ocs.transform or elevation:
        path.to_wcs(ocs, elevation)


def add_spline(path: Path, spline: BSpline, level=4, reset=True) -> None:
    """Add a B-spline to `path` as multiple cubic Bézier curves.

    Non-rational B-splines of 3rd degree get an exact conversion to cubic
    Bézier curves with a minimal count of curve segments. All other B-splines
    need more curve segments for approximation.

    The function detects the connection point to `path` automatically. If
    neither the start- nor the end point of the B-spline is close to the path
    end point, the function adds a line segment from the path end point to the
    B-spline start point (see :func:`add_bezier4p`).

    By default, the function sets the start point of an **empty** path to the
    start point of the spline. Set `reset` to ``False`` to prevent this
    behavior.

    Args:
        path: :class:`~ezdxf.path.Path` object
        spline: B-spline parameters as :class:`~ezdxf.math.BSpline` object
        level: subdivision level of approximation segments in the range
            [1, 1000000]
        reset: set start point to the start of the spline if path is empty

    Raises:
        TypeError: if `level` is not an integer
        ValueError: if `level` is outside the range [1, 1000000]

    """
    level = _validate_level(level)
    curves: list[Bezier4P]
    if spline.degree == 3 and not spline.is_rational and spline.is_clamped:
        curves = [Bezier4P(points) for points in spline.bezier_decomposition()]
    else:
        curves = list(spline.cubic_bezier_approximation(level=level))
    if len(path) == 0 and reset:
        path.start = spline.point(0)
    add_bezier4p(path, curves)


def have_close_control_vertices(
    a: Path, b: Path, *, rel_tol=1e-9, abs_tol=1e-12
) -> bool:
    """Return ``True`` if the control vertices of both paths are close.

    The paths must have the same count of control vertices.
    """
    vertices_a = a.control_vertices()
    vertices_b = b.control_vertices()
    if len(vertices_a) != len(vertices_b):
        return False
    return all(
        cp_a.isclose(cp_b, rel_tol=rel_tol, abs_tol=abs_tol)
        for cp_a, cp_b in zip(vertices_a, vertices_b)
    )


def lines_to_curve3(path: Path) -> Path:
    """Replaces all lines by quadratic Bézier curves.
    Returns a new :class:`Path` instance.
    """
    return _all_lines_to_curve(path, count=3)


def lines_to_curve4(path: Path) -> Path:
    """Replaces all lines by cubic Bézier curves.
    Returns a new :class:`Path` instance.
    """
    return _all_lines_to_curve(path, count=4)


def _all_lines_to_curve(path: Path, count: int = 4) -> Path:
    assert count == 4 or count == 3, f"invalid count: {count}"

    cmds = path.commands()
    size = len(cmds)
    if size == 0:  # empty path
        return Path()
    start = path.start
    line_to = Command.LINE_TO
    new_path = Path(path.start)
    for cmd in cmds:
        if cmd.type == line_to:
            if _points_coincident(start, cmd.end):
                if size == 1:
                    # Path has only one LINE_TO command which must not be
                    # removed:
                    # 1. can represent a point
                    # 2. removing the last segment turns the path into
                    #    an empty path - unexpected behavior?
                    new_path.append_path_element(cmd)
                    return new_path
                # else remove line segment (start==end)
            else:
                vertices = linear_vertex_spacing(start, cmd.end, count)
                if count == 3:
                    new_path.curve3_to(vertices[2], ctrl=vertices[1])
                else:  # count == 4
                    new_path.curve4_to(
                        vertices[3],
                        ctrl1=vertices[1],
                        ctrl2=vertices[2],
                    )
        else:
            new_path.append_path_element(cmd)
        start = cmd.end
    return new_path


def _get_local_fillet_ucs(p0, p1, p2, radius) -> tuple[Vec3, float, UCS]:
    dir1 = (p0 - p1).normalize()
    dir2 = (p2 - p1).normalize()
    if dir1.isclose(dir2) or dir1.isclose(-dir2):
        raise ZeroDivisionError

    # arc start- and end points:
    angle = dir1.angle_between(dir2)
    tangent_length = inscribe_circle_tangent_length(dir1, dir2, radius)
    # starting point of the fillet arc
    arc_start_point = p1 + (dir1 * tangent_length)

    # create local coordinate system:
    # origin = center of the fillet arc
    # x-axis = arc_center -> arc_start_point
    local_z_axis = dir2.cross(dir1)
    # radius_vec points from arc_start_point to the center of the fillet arc
    radius_vec = local_z_axis.cross(-dir1).normalize(radius)
    arc_center = arc_start_point + radius_vec
    ucs = UCS(origin=arc_center, ux=-radius_vec, uz=local_z_axis)
    return arc_start_point, math.pi - angle, ucs


def _validate_positive_float(value: Any, name: str) -> float:
    result = as_float(value, name)
    if result <= 0.0:
        raise ValueError(f"{name} must be a positive finite number")
    return result


def _validate_bevel_points(points: Iterable[UVec]) -> list[Vec3]:
    result = as_vec3_list(points, "points")
    if len(result) < 3:
        raise ValueError("at least 3 non-coincident points required")
    for p0, p1 in zip(result, result[1:]):
        if _points_coincident(p0, p1):
            raise ValueError("consecutive points must not coincide")
    return result


def _corner_directions(p0: Vec3, p1: Vec3, p2: Vec3) -> Optional[tuple[Vec3, Vec3]]:
    dir1 = (p0 - p1).normalize()
    dir2 = (p2 - p1).normalize()
    if dir1.isclose(dir2) or dir1.isclose(-dir2):
        return None
    return dir1, dir2


def _validate_bevel_offsets(
    points: Sequence[Vec3],
    incoming: Sequence[float],
    outgoing: Sequence[float],
) -> None:
    for index in range(len(points) - 1):
        required = outgoing[index] + incoming[index + 1]
        available = points[index].distance(points[index + 1])
        if required > available:
            raise ValueError("bevel size exceeds adjacent segment length")


def _validate_fillet_offsets(points: Sequence[Vec3], radius: float) -> None:
    offsets = [0.0] * len(points)
    for index in range(1, len(points) - 1):
        directions = _corner_directions(
            points[index - 1], points[index], points[index + 1]
        )
        if directions is None:
            continue
        dir1, dir2 = directions
        offsets[index] = inscribe_circle_tangent_length(dir1, dir2, radius)
    _validate_bevel_offsets(points, offsets, offsets)


def _chamfer_offset(dir1: Vec3, dir2: Vec3, length: float) -> float:
    angle = dir1.angle_between(dir2) / 2.0
    return abs((length / 2.0) / math.sin(angle))


def fillet(points: Sequence[Vec3], radius: float) -> Path:
    """Return a :class:`Path` with circular fillets of the given `radius`
    between straight line segments.

    Args:
        points: coordinates of the line segments as :class:`Vec3` compatible
            objects
        radius: fillet radius, must be positive and finite

    Returns:
        :class:`Path` object

    Raises:
        TypeError: if `radius` is not a real number or a point is not a point
            compatible object
        ValueError: if `radius` is not positive and finite, fewer than three
            points are given, consecutive points coincide, or a fillet needs
            more space than the adjacent segments provide

    """
    radius = _validate_positive_float(radius, "radius")
    pts = _validate_bevel_points(points)
    _validate_fillet_offsets(pts, radius)
    p = Path(pts[0])
    for index in range(1, len(pts) - 1):
        p0 = pts[index - 1]
        p1 = pts[index]
        p2 = pts[index + 1]
        try:
            start_point, angle, ucs = _get_local_fillet_ucs(p0, p1, p2, radius)
        except ZeroDivisionError:
            p.line_to(p1)
            continue

        # add path elements:
        p.line_to(start_point)
        for params in cubic_bezier_arc_parameters(0, angle):
            # scale arc parameters by radius:
            bez_points = tuple(ucs.points_to_wcs(v * radius for v in params))
            p.curve4_to(bez_points[-1], bez_points[1], bez_points[2])
    p.line_to(pts[-1])
    return p


def _segment_count(angle: float, count: int) -> int:
    count = max(4, count)
    return max(int(angle / (math.tau / count)), 1)


def polygonal_fillet(points: Sequence[Vec3], radius: float, count: int = 32) -> Path:
    """Return a :class:`Path` with polygonal fillets of the given `radius`
    between straight line segments.

    The `count` argument defines the vertex count of the fillet for a full
    circle. Values below 4 are clamped to 4.

    Args:
        points: coordinates of the line segments as :class:`Vec3` compatible
            objects
        radius: fillet radius, must be positive and finite
        count: polygon vertex count for a full circle, maximum is 1000000;
            values below 4, including negative values, are clamped to 4

    Returns:
        :class:`Path` object

    Raises:
        TypeError: if `radius` is not a real number, `count` is not an integer,
            or a point is not a point compatible object
        ValueError: if `radius` is not positive and finite, `count` is greater
            than 1000000, fewer than three points are given, consecutive points
            coincide, or a fillet needs more space than the adjacent segments
            provide

    """
    radius = _validate_positive_float(radius, "radius")
    count = as_int(count, "count")
    if count > MAX_SEGMENTS:
        raise ValueError(f"count must be <= {MAX_SEGMENTS}")
    count = max(4, count)
    pts = _validate_bevel_points(points)
    _validate_fillet_offsets(pts, radius)
    p = Path(pts[0])
    for index in range(1, len(pts) - 1):
        p0 = pts[index - 1]
        p1 = pts[index]
        p2 = pts[index + 1]
        try:
            _, angle, ucs = _get_local_fillet_ucs(p0, p1, p2, radius)
        except ZeroDivisionError:
            p.line_to(p1)
            continue
        segments = _segment_count(angle, count)
        delta = angle / segments
        # add path elements:
        for i in range(segments + 1):
            radius_vec = Vec3.from_angle(i * delta, radius)
            p.line_to(ucs.to_wcs(radius_vec))

    p.line_to(pts[-1])
    return p


def chamfer(points: Sequence[Vec3], length: float) -> Path:
    """Return a :class:`Path` with chamfers of the given `length` between
    straight line segments.

    Args:
        points: coordinates of the line segments as :class:`Vec3` compatible
            objects
        length: chamfer length, must be positive and finite

    Returns:
        :class:`Path` object

    Raises:
        TypeError: if `length` is not a real number or a point is not a point
            compatible object
        ValueError: if `length` is not positive and finite, fewer than three
            points are given, consecutive points coincide, or a chamfer needs
            more space than the adjacent segments provide

    """
    length = _validate_positive_float(length, "length")
    pts = _validate_bevel_points(points)
    offsets = [0.0] * len(pts)
    for index in range(1, len(pts) - 1):
        directions = _corner_directions(pts[index - 1], pts[index], pts[index + 1])
        if directions is not None:
            offsets[index] = _chamfer_offset(directions[0], directions[1], length)
    _validate_bevel_offsets(pts, offsets, offsets)
    p = Path(pts[0])
    for index in range(1, len(pts) - 1):
        p0 = pts[index - 1]
        p1 = pts[index]
        p2 = pts[index + 1]
        directions = _corner_directions(p0, p1, p2)
        if directions is None:
            p.line_to(p1)
            continue
        dir1, dir2 = directions
        a = _chamfer_offset(dir1, dir2, length)
        p.line_to(p1 + (dir1 * a))
        p.line_to(p1 + (dir2 * a))
    p.line_to(pts[-1])
    return p


def chamfer2(points: Sequence[Vec3], a: float, b: float) -> Path:
    """Return a :class:`Path` with chamfers at the given distances `a` and `b`
    from the segment points between straight line segments.

    Args:
        points: coordinates of the line segments as :class:`Vec3` compatible
            objects
        a: distance of the chamfer start point to the segment point, must be
            positive and finite
        b: distance of the chamfer end point to the segment point, must be
            positive and finite

    Returns:
        :class:`Path` object

    Raises:
        TypeError: if `a` or `b` is not a real number or a point is not a point
            compatible object
        ValueError: if `a` or `b` is not positive and finite, fewer than three
            points are given, consecutive points coincide, or a chamfer needs
            more space than the adjacent segments provide

    """
    a = _validate_positive_float(a, "a")
    b = _validate_positive_float(b, "b")
    pts = _validate_bevel_points(points)
    incoming = [0.0] * len(pts)
    outgoing = [0.0] * len(pts)
    for index in range(1, len(pts) - 1):
        directions = _corner_directions(pts[index - 1], pts[index], pts[index + 1])
        if directions is not None:
            incoming[index] = a
            outgoing[index] = b
    _validate_bevel_offsets(pts, incoming, outgoing)
    p = Path(pts[0])
    for index in range(1, len(pts) - 1):
        p0 = pts[index - 1]
        p1 = pts[index]
        p2 = pts[index + 1]
        directions = _corner_directions(p0, p1, p2)
        if directions is None:
            p.line_to(p1)
            continue
        dir1, dir2 = directions
        p.line_to(p1 + (dir1 * a))
        p.line_to(p1 + (dir2 * b))
    p.line_to(pts[-1])
    return p


def triangulate(
    paths: Iterable[Path], max_sagitta: float = 0.01, min_segments: int = 16
) -> Iterator[Sequence[Vec2]]:
    """Tessellate nested 2D paths into triangle faces.

    The function triangulates each even-depth exterior path with only its
    immediate odd-depth holes. Nested polygons are triangulated as separate
    solids. For 3D paths, the projection onto the xy-plane is triangulated.

    Args:
        paths: iterable of nested :class:`Path` objects
        max_sagitta: maximum distance from the center of the curve to the
            center of the line segment between two approximation points, must
            be a positive finite number
        min_segments: minimum segment count per Bézier curve in the range
            [1, 1000000]

    Yields:
        triangle faces as tuples of :class:`~ezdxf.math.Vec2` objects

    Raises:
        TypeError: if `max_sagitta` is not a real number or `min_segments` is
            not an integer
        ValueError: if `max_sagitta` is not positive and finite or
            `min_segments` is outside the range [1, 1000000]

    """
    max_sagitta = _validate_distance(max_sagitta, "max_sagitta")
    min_segments = _validate_segments(min_segments)

    def triangulate_polygon(polygon: Sequence[Any]) -> Iterator[Sequence[Vec2]]:
        exterior = polygon[0].flattening(max_sagitta, min_segments)
        holes = [hole[0].flattening(max_sagitta, min_segments) for hole in polygon[1:]]
        yield from mapbox_earcut_2d(exterior, holes)
        for hole in polygon[1:]:
            for nested_polygon in hole[1:]:
                yield from triangulate_polygon(nested_polygon)

    for polygon in nesting.make_polygon_structure(single_paths(paths)):
        yield from triangulate_polygon(polygon)


def is_rectangular(path: Path, aligned=True) -> bool:
    """Return ``True`` if `path` is a rectangular quadrilateral.

    A rectangular quadrilateral is a square or a rectangle. The function
    rejects paths with curves or sub-paths. If `aligned` is ``True``, all
    sides must be parallel to the x- or y-axis and must not have z-extent.
    """
    if path.has_curves or path.has_sub_paths:
        return False
    points = path.control_vertices()
    if len(points) < 4:
        return False
    if _points_coincident(points[0], points[-1]):
        points.pop()
    if len(points) != 4:
        return False
    for i in range(4):
        for j in range(i + 1, 4):
            if _points_coincident(points[i], points[j]):
                return False

    edges = [points[(i + 1) % 4] - points[i] for i in range(4)]
    lengths = [edge.magnitude for edge in edges]
    if any(length <= 0.0 for length in lengths):
        return False
    tol = 1e-9
    resolution = max(_endpoint_tolerance(point, point) for point in points)

    def linear_tolerance(length: float) -> float:
        return tol * length + resolution

    def pairwise_tolerance(length_a: float, length_b: float) -> float:
        return tol * length_a * length_b + resolution * (length_a + length_b)

    if aligned:
        for edge, length in zip(edges, lengths):
            limit = linear_tolerance(length)
            if abs(edge.z) > limit:
                return False
            if abs(edge.y) <= limit:
                continue  # parallel to the x-axis
            if abs(edge.x) <= limit:
                continue  # parallel to the y-axis
            return False

    # opposite edges must have equal length and opposite direction:
    if (edges[0] + edges[2]).magnitude > linear_tolerance(max(lengths[0], lengths[2])):
        return False
    if (edges[1] + edges[3]).magnitude > linear_tolerance(max(lengths[1], lengths[3])):
        return False
    # adjacent edges must be perpendicular:
    for i in range(4):
        j = (i + 1) % 4
        if abs(edges[i].dot(edges[j])) > pairwise_tolerance(lengths[i], lengths[j]):
            return False
    # all edge normals must point in the same in-plane direction:
    normals = [edges[i].cross(edges[(i + 1) % 4]) for i in range(4)]
    first_normal = normals[0]
    if first_normal.magnitude <= pairwise_tolerance(lengths[0], lengths[1]):
        return False
    for normal in normals[1:]:
        if normal.dot(first_normal) <= 0.0:
            return False
    return True
