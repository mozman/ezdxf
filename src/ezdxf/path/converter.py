# Copyright (c) 2020-2026, Manfred Moitzi
# License: MIT License
from __future__ import annotations
from typing import (
    Any,
    List,
    Iterable,
    Iterator,
    Sequence,
    Union,
    Optional,
    Callable,
    Type,
    TypeVar,
)
from typing_extensions import TypeAlias
from functools import singledispatch, partial
import logging

from ezdxf.math import (
    ABS_TOL,
    Vec2,
    Vec3,
    NULLVEC,
    Z_AXIS,
    OCS,
    Bezier3P,
    Bezier4P,
    ConstructionEllipse,
    BSpline,
    have_bezier_curves_g1_continuity,
    fit_points_to_cad_cv,
    UVec,
    Matrix44,
)
from ezdxf.math.typesafe import as_float, as_tolerance
from ezdxf.math.typesafe_vectors import as_non_null_vec3, as_vec3, as_vec3_list
from ezdxf.lldxf import const
from ezdxf.lldxf.types import is_null_handle
from ezdxf.entities import (
    LWPolyline,
    Polyline,
    Hatch,
    Line,
    Spline,
    Ellipse,
    Arc,
    Circle,
    Solid,
    Trace,
    Face3d,
    Viewport,
    Image,
    Helix,
    Wipeout,
    MPolygon,
    BoundaryPaths,
    AbstractBoundaryPath,
    PolylinePath,
    EdgePath,
    LineEdge,
    ArcEdge,
    EllipseEdge,
    SplineEdge,
)
from ezdxf.entities.polygon import DXFPolygon
from ezdxf.entities.polyline import DXFVertex
from .path import (
    Path,
    MAX_DISTANCE,
    MIN_SEGMENTS,
    G1_TOL,
    _points_coincident,
    _validate_distance,
    _validate_level,
    _validate_segments,
)
from .commands import Command
from . import tools
from .nesting import make_polygon_structure

__all__ = [
    "make_path",
    "to_lines",
    "to_polylines3d",
    "to_lwpolylines",
    "to_polylines2d",
    "to_hatches",
    "to_mpolygons",
    "to_bsplines_and_vertices",
    "to_splines_and_polylines",
    "from_hatch",
    "from_hatch_ocs",
    "from_hatch_boundary_path",
    "from_hatch_edge_path",
    "from_hatch_polyline_path",
    "from_vertices",
]

TPolygon = TypeVar("TPolygon", Hatch, MPolygon)
BoundaryFactory = Callable[[BoundaryPaths, Path, int], None]
logger = logging.getLogger("ezdxf")


def _get_validated_options(segments: int = 1, level: int = 4) -> tuple[int, int]:
    segments = _validate_segments(segments)
    level = _validate_level(level)
    return segments, level


def _validate_ocs(ocs: Optional[OCS]) -> Optional[OCS]:
    if ocs is not None and not isinstance(ocs, OCS):
        raise TypeError(f"ocs must be an OCS object, got {type(ocs).__name__}")
    return ocs


@singledispatch
def make_path(entity, segments: int = 1, level: int = 4) -> Path:
    """Create a single :class:`Path` object from a DXF entity.

    Args:
        entity: DXF entity
        segments: minimum count of cubic Bézier curves for elliptical arcs
            and HATCH curves in the range [1, 1000000]
        level: subdivision level for SPLINE approximation in the range
            [1, 1000000]

    Returns:
        :class:`Path` object

    Raises:
        TypeError: if `entity` is an unsupported DXF type, or `segments` or
            `level` is not an integer
        ValueError: if `segments` or `level` is outside the range
            [1, 1000000]

    """
    # Complete documentation is path.rst, because Sphinx auto-function
    # renders for each overloaded function a signature, which is ugly
    # and wrong signatures for multiple overloaded function
    # e.g. 3 equal signatures for type Solid.
    _get_validated_options(segments, level)
    raise TypeError(f"unsupported DXF type: {entity.dxftype()}")


@make_path.register(LWPolyline)
def _from_lwpolyline(lwpolyline: LWPolyline, segments: int = 1, level: int = 4) -> Path:
    segments, _ = _get_validated_options(segments, level)
    path = Path()
    tools.add_2d_polyline(
        path,
        lwpolyline.get_points("xyb"),
        close=lwpolyline.closed,
        ocs=lwpolyline.ocs(),
        elevation=lwpolyline.dxf.elevation,
        segments=segments,
    )
    return path


@make_path.register(Polyline)
def _from_polyline(polyline: Polyline, segments: int = 1, level: int = 4) -> Path:
    segments, _ = _get_validated_options(segments, level)
    if polyline.is_polygon_mesh or polyline.is_poly_face_mesh:
        raise TypeError("Unsupported DXF type PolyMesh or PolyFaceMesh")

    path = Path()
    vertices = _get_curve_vertices(polyline)
    if len(vertices) == 0:
        return path

    if polyline.is_3d_polyline:
        return from_vertices((v.dxf.location for v in vertices), polyline.is_closed)

    points = [vertex.format("xyb") for vertex in vertices]
    ocs = polyline.ocs()
    if polyline.dxf.hasattr("elevation"):
        elevation = Vec3(polyline.dxf.elevation).z
    else:
        # the elevation attribute is mandatory, but if it's missing
        # take the elevation value of the first vertex.
        elevation = Vec3(vertices[0].dxf.location).z
    tools.add_2d_polyline(
        path,
        points,
        close=polyline.is_closed,
        ocs=ocs,
        elevation=elevation,
        segments=segments,
    )
    return path


def _get_curve_vertices(polyline: Polyline) -> list[DXFVertex]:
    # DXF R12 and older files store a spline as a spline-fit POLYLINE. This POLYLINE
    # contains the vertices of the curve and the control points of the spline frame.
    # The control points are not part of the curve.
    if not polyline.dxf.flags & const.POLYLINE_SPLINE_FIT_VERTICES_ADDED:
        return polyline.vertices
    return [
        v
        for v in polyline.vertices
        if not v.dxf.flags & const.VTX_SPLINE_FRAME_CONTROL_POINT
    ]


@make_path.register(Helix)
@make_path.register(Spline)
def _from_spline(spline: Spline, segments: int = 1, level: int = 4) -> Path:
    _, level = _get_validated_options(segments, level)
    path = Path()
    tools.add_spline(path, spline.construction_tool(), level=level, reset=True)
    return path


@make_path.register(Ellipse)
def _from_ellipse(ellipse: Ellipse, segments: int = 1, level: int = 4) -> Path:
    segments, _ = _get_validated_options(segments, level)
    path = Path()
    tools.add_ellipse(path, ellipse.construction_tool(), segments=segments, reset=True)
    return path


@make_path.register(Line)
def _from_line(line: Line, segments: int = 1, level: int = 4) -> Path:
    _get_validated_options(segments, level)
    path = Path(line.dxf.start)
    path.line_to(line.dxf.end)
    return path


@make_path.register(Arc)
def _from_arc(arc: Arc, segments: int = 1, level: int = 4) -> Path:
    segments, _ = _get_validated_options(segments, level)
    path = Path()
    radius = abs(arc.dxf.radius)
    if radius > 1e-12:
        ellipse = ConstructionEllipse.from_arc(
            center=arc.dxf.center,
            radius=radius,
            extrusion=arc.dxf.extrusion,
            start_angle=arc.dxf.start_angle,
            end_angle=arc.dxf.end_angle,
        )
        tools.add_ellipse(path, ellipse, segments=segments, reset=True)
    return path


@make_path.register(Circle)
def _from_circle(circle: Circle, segments: int = 1, level: int = 4) -> Path:
    segments, _ = _get_validated_options(segments, level)
    path = Path()
    radius = abs(circle.dxf.radius)
    if radius > 1e-12:
        ellipse = ConstructionEllipse.from_arc(
            center=circle.dxf.center,
            radius=radius,
            extrusion=circle.dxf.extrusion,
        )
        tools.add_ellipse(path, ellipse, segments=segments, reset=True)
    return path


@make_path.register(Face3d)
@make_path.register(Trace)
@make_path.register(Solid)
def _from_quadrilateral(solid: "Solid", segments: int = 1, level: int = 4) -> Path:
    _get_validated_options(segments, level)
    vertices = solid.wcs_vertices()
    return from_vertices(vertices, close=True)


@make_path.register(Viewport)
def _from_viewport(vp: "Viewport", segments: int = 1, level: int = 4) -> Path:
    segments, level = _get_validated_options(segments, level)
    if vp.has_extended_clipping_path:
        handle = vp.dxf.clipping_boundary_handle
        if not is_null_handle(handle) and vp.doc:  # exist
            db = vp.doc.entitydb
            if db:  # exist
                # Many DXF entities can define a clipping path:
                clipping_entity = vp.doc.entitydb.get(handle)
                if clipping_entity:  # exist
                    return make_path(clipping_entity, segments=segments, level=level)
    # Return bounding box:
    return from_vertices(vp.clipping_rect_corners(), close=True)


@make_path.register(Wipeout)
@make_path.register(Image)
def _from_image(image: "Image", segments: int = 1, level: int = 4) -> Path:
    _get_validated_options(segments, level)
    return from_vertices(image.boundary_path_wcs(), close=True)


@make_path.register(MPolygon)
@make_path.register(Hatch)
def _from_hatch(hatch: Hatch, segments: int = 1, level: int = 4) -> Path:
    segments, level = _get_validated_options(segments, level)
    ocs = hatch.ocs()
    elevation = hatch.dxf.elevation.z
    offset = NULLVEC
    if isinstance(hatch, MPolygon):
        offset = Vec3(hatch.dxf.get("offset_vector", NULLVEC))
    try:
        paths = [
            _from_hatch_boundary_path(
                boundary, ocs, elevation, offset, segments=segments, level=level
            )
            for boundary in hatch.paths
        ]
    except const.DXFStructureError:
        # TODO: fix problems beforehand in audit process? see issue #1081
        logger.warning(f"invalid data in {str(hatch)}")
        return Path()
    # looses the boundary path state:
    return tools.to_multi_path(paths)


def from_hatch(hatch: DXFPolygon, offset: Vec3 = NULLVEC) -> Iterator[Path]:
    """Yield all HATCH and MPOLYGON boundary paths as separate :class:`Path`
    objects in WCS coordinates.

    The `offset` vector is in OCS coordinates and applies to all paths.

    Args:
        hatch: HATCH or MPOLYGON entity
        offset: offset vector in OCS coordinates

    Yields:
        boundary paths as :class:`Path` objects in WCS coordinates

    Raises:
        TypeError: if `offset` is not a point compatible object
        ValueError: if `offset` has non-finite coordinates

    """
    _offset = as_vec3(offset, "offset")
    ocs = hatch.ocs()
    elevation = hatch.dxf.elevation.z
    for boundary in hatch.paths:
        p = _from_hatch_boundary_path(boundary, ocs, elevation, _offset)
        if p.has_sub_paths:
            yield from p.sub_paths()
        else:
            yield p


def from_hatch_ocs(hatch: DXFPolygon, offset: Vec3 = NULLVEC) -> Iterator[Path]:
    """Yield all HATCH and MPOLYGON boundary paths as separate :class:`Path`
    objects in OCS coordinates.

    The function applies elevation and the `offset` vector to all vertices. The
    `offset` vector is in OCS coordinates and its z-axis value is ignored.

    .. versionadded:: 1.1

    Args:
        hatch: HATCH or MPOLYGON entity
        offset: offset vector in OCS coordinates

    Yields:
        boundary paths as :class:`Path` objects in OCS coordinates

    Raises:
        TypeError: if `offset` is not a point compatible object
        ValueError: if `offset` has non-finite coordinates

    """
    _offset = as_vec3(offset, "offset")
    elevation = hatch.dxf.elevation.z
    for boundary in hatch.paths:
        p = _from_hatch_boundary_path(boundary, None, elevation, _offset)
        if p.has_sub_paths:
            yield from p.sub_paths()
        else:
            yield p


def _from_hatch_boundary_path(
    boundary: AbstractBoundaryPath,
    ocs: Optional[OCS],
    elevation: float,
    offset: Vec3,
    segments: int = 1,
    level: int = 4,
) -> Path:
    if isinstance(boundary, EdgePath):
        p = _from_hatch_edge_path(boundary, ocs, elevation, segments, level)
    elif isinstance(boundary, PolylinePath):
        p = _from_hatch_polyline_path(boundary, ocs, elevation, segments)
    else:
        raise TypeError(
            "boundary must be an EdgePath or PolylinePath object, "
            f"got {type(boundary).__name__}"
        )

    if offset:
        # The offset vector is in OCS coordinates and only has 2D meaning.
        offset = offset.replace(z=0)
        if ocs is not None:
            offset = ocs.to_wcs(offset)
        p = p.transform(Matrix44.translate(offset.x, offset.y, offset.z))

    # attach path type information
    p.user_data = const.BoundaryPathState.from_flags(boundary.path_type_flags)
    return p


def from_hatch_boundary_path(
    boundary: AbstractBoundaryPath,
    ocs: Optional[OCS] = None,
    elevation: float = 0,
    offset: Vec3 = NULLVEC,
) -> Path:
    """Return a :class:`Path` object from a HATCH boundary path.

    The function checks endpoint coincidence with a fixed absolute tolerance
    plus an 8-ULP coordinate resolution floor. The tolerance is not a relative
    tolerance. For edge paths, the edges must follow boundary order.

    Args:
        boundary: polyline- or edge boundary path of a HATCH entity
        ocs: optional OCS transformation; the result uses WCS coordinates if
            set, otherwise the result uses OCS coordinates
        elevation: elevation in OCS coordinates
        offset: 2D offset vector in OCS coordinates

    Returns:
        :class:`Path` object

    Raises:
        TypeError: if `boundary` is not a PolylinePath or EdgePath object,
            `ocs` is not an OCS object, `elevation` is not a real number, or
            `offset` is not a point compatible object
        ValueError: if `elevation` is NaN or infinite, or `offset` has
            non-finite coordinates

    """
    _validate_ocs(ocs)
    elevation = as_float(elevation, "elevation")
    offset = as_vec3(offset, "offset")
    return _from_hatch_boundary_path(boundary, ocs, elevation, offset)


def _from_hatch_polyline_path(
    polyline: PolylinePath,
    ocs: Optional[OCS],
    elevation: float,
    segments: int = 1,
) -> Path:
    path = Path()
    tools.add_2d_polyline(
        path,
        polyline.vertices,  # list[(x, y, bulge)]
        close=polyline.is_closed,
        ocs=ocs or OCS(),
        elevation=elevation,
        segments=segments,
    )
    return path


def from_hatch_polyline_path(
    polyline: PolylinePath, ocs: Optional[OCS] = None, elevation: float = 0
) -> Path:
    """Return a :class:`Path` object from a HATCH polyline boundary path.

    The function checks endpoint coincidence with a fixed absolute tolerance
    plus an 8-ULP coordinate resolution floor. The tolerance is not a relative
    tolerance.

    Args:
        polyline: polyline boundary path of a HATCH entity
        ocs: optional OCS transformation; the result uses WCS coordinates if
            set, otherwise the result uses OCS coordinates
        elevation: elevation in OCS coordinates

    Returns:
        :class:`Path` object

    Raises:
        TypeError: if `ocs` is not an OCS object or `elevation` is not a real
            number
        ValueError: if `elevation` is NaN or infinite

    """
    _validate_ocs(ocs)
    elevation = as_float(elevation, "elevation")
    return _from_hatch_polyline_path(polyline, ocs, elevation)


def from_hatch_edge_path(
    edges: EdgePath,
    ocs: Optional[OCS] = None,
    elevation: float = 0,
) -> Path:
    """Return a :class:`Path` object from a HATCH edge boundary path.

    The function checks endpoint coincidence and loop closure with a fixed
    absolute tolerance plus an 8-ULP coordinate resolution floor. The tolerance
    is not a relative tolerance. Arc and ellipse edges follow the stored ``ccw``
    orientation flag. The edges must follow boundary order. Unordered edges can
    produce bridging lines or self-crossing paths.

    Args:
        edges: edge boundary path of a HATCH entity
        ocs: optional OCS transformation; the result uses WCS coordinates if
            set, otherwise the result uses OCS coordinates
        elevation: elevation in OCS coordinates

    Returns:
        :class:`Path` object

    Raises:
        TypeError: if `ocs` is not an OCS object, `elevation` is not a real
            number, or an edge has an unsupported type
        ValueError: if `elevation` is NaN or infinite

    """
    _validate_ocs(ocs)
    elevation = as_float(elevation, "elevation")
    return _from_hatch_edge_path(edges, ocs, elevation)


def _from_hatch_edge_path(
    edges: EdgePath,
    ocs: Optional[OCS],
    elevation: float,
    segments: int = 1,
    level: int = 4,
) -> Path:
    def line(edge: LineEdge):
        start = wcs(edge.start)
        end = wcs(edge.end)
        segment = Path(start)
        segment.line_to(end)
        return segment

    def arc(edge: ArcEdge):
        x, y, *_ = edge.center
        # ConstructionEllipse uses counter-clockwise angles. The stored
        # `ccw` flag preserves the logical edge orientation.
        ellipse = ConstructionEllipse.from_arc(
            center=(x, y, elevation),
            radius=edge.radius,
            extrusion=extrusion,
            start_angle=edge.start_angle,
            end_angle=edge.end_angle,
        )
        segment = Path()
        tools.add_ellipse(segment, ellipse, segments=segments, reset=True)
        if not edge.ccw:
            segment = segment.reversed()
        return segment

    def ellipse(edge: EllipseEdge):
        ocs_ellipse = edge.construction_tool()
        # ConstructionEllipse has WCS representation. ConstructionEllipse and
        # the start- and end parameters use counter-clockwise orientation. The
        # stored `ccw` flag preserves the logical edge orientation.
        ellipse = ConstructionEllipse(
            center=wcs(ocs_ellipse.center.replace(z=float(elevation))),
            major_axis=wcs_tangent(ocs_ellipse.major_axis),
            ratio=ocs_ellipse.ratio,
            extrusion=extrusion,
            start_param=ocs_ellipse.start_param,
            end_param=ocs_ellipse.end_param,
        )
        segment = Path()
        tools.add_ellipse(segment, ellipse, segments=segments, reset=True)
        if not edge.ccw:
            segment = segment.reversed()
        return segment

    def spline(edge: SplineEdge):
        control_points = [wcs(p) for p in edge.control_points]
        if len(control_points) == 0:
            fit_points = [wcs(p) for p in edge.fit_points]
            if len(fit_points):
                bspline = from_fit_points(edge, fit_points)
            else:
                # No control points and no fit points:
                # DXF structure error
                return
        else:
            bspline = from_control_points(edge, control_points)
        segment = Path()
        tools.add_spline(segment, bspline, level=level, reset=True)
        return segment

    def from_fit_points(edge: SplineEdge, fit_points):
        tangents = None
        if edge.start_tangent and edge.end_tangent:
            tangents = (
                wcs_tangent(edge.start_tangent),
                wcs_tangent(edge.end_tangent),
            )
        return fit_points_to_cad_cv(  # only a degree of 3 is supported
            fit_points,
            tangents=tangents,
        )

    def from_control_points(edge: SplineEdge, control_points):
        return BSpline(
            control_points=control_points,
            order=edge.degree + 1,
            knots=edge.knot_values,
            weights=edge.weights if edge.weights else None,
        )

    def wcs(vertex: UVec) -> Vec3:
        return _wcs(Vec3(vertex[0], vertex[1], elevation))

    def wcs_tangent(vertex: UVec) -> Vec3:
        return _wcs(Vec3(vertex[0], vertex[1], 0))

    def _wcs(vec3: Vec3) -> Vec3:
        if ocs and ocs.transform:
            return ocs.to_wcs(vec3)
        else:
            return vec3

    extrusion = ocs.uz if ocs else Z_AXIS
    path = Path()
    loop: Optional[Path] = None

    def finish_loop(loop: Path) -> None:
        if len(loop) and _points_coincident(loop.start, loop.end):
            if loop.end != loop.start:
                # snap the last endpoint to the exact start point
                loop._vertices[-1] = loop.start
        else:
            loop.close()
        path.extend_multi_path(loop)

    # The edge order defines the boundary path; unordered edges produce
    # bridging lines or self-crossing paths.
    for edge in edges:
        next_segment: Optional[Path] = None
        if isinstance(edge, LineEdge):
            next_segment = line(edge)
        elif isinstance(edge, ArcEdge):
            if abs(edge.radius) > ABS_TOL:
                next_segment = arc(edge)
        elif isinstance(edge, EllipseEdge):
            if not Vec2(edge.major_axis).is_null:
                next_segment = ellipse(edge)
        elif isinstance(edge, SplineEdge):
            next_segment = spline(edge)
        else:
            raise TypeError(f"unsupported edge type: {type(edge).__name__}")

        if next_segment is None:
            continue

        if loop is not None and loop.is_closed:
            finish_loop(loop)
            loop = None
        if loop is None:
            loop = next_segment
            continue

        if _points_coincident(loop.end, next_segment.start):
            # end of current loop connects to the start of the next segment
            loop.append_path(next_segment)
        elif _points_coincident(loop.end, next_segment.end):
            # end of current loop connects to the end of the next segment
            loop.append_path(next_segment.reversed())
        elif _points_coincident(loop.start, next_segment.end):
            # start of the current loop connects to the end of the next segment
            next_segment.append_path(loop)
            loop = next_segment
        elif _points_coincident(loop.start, next_segment.start):
            # start of the current loop connects to the start of the next segment
            loop = loop.reversed()
            loop.append_path(next_segment)
        else:  # gap between current loop and next segment
            # behavior changed in version v0.18 based on issue #706:
            # close the gap by a straight line and append the segment
            loop.append_path(next_segment)

    if loop is not None:
        finish_loop(loop)
    return path  # multi path


def from_vertices(vertices: Iterable[UVec], close=False) -> Path:
    """Return a :class:`Path` object from the given `vertices`.

    The function validates all vertices before it creates the path. It removes
    consecutive duplicate vertices and closes the path with a fixed absolute
    tolerance plus an 8-ULP coordinate resolution floor. The tolerance is not a
    relative tolerance.

    Args:
        vertices: iterable of points as :class:`Vec3` compatible objects, or a
            2D NumPy array
        close: close the path if ``True``

    Returns:
        :class:`Path` object

    Raises:
        TypeError: if a vertex is not a point compatible object, or a NumPy
            array does not contain real numbers
        ValueError: if a vertex has non-finite coordinates, or a NumPy array
            has an invalid shape

    """
    _vertices = as_vec3_list(vertices, "vertices")
    if len(_vertices) < 2:
        return Path()
    unique_vertices = [_vertices[0]]
    for vertex in _vertices[1:]:
        if not _points_coincident(unique_vertices[-1], vertex):
            unique_vertices.append(vertex)
    if close and len(unique_vertices) > 1:
        if not _points_coincident(unique_vertices[0], unique_vertices[-1]):
            unique_vertices.append(unique_vertices[0])
        elif unique_vertices[-1] != unique_vertices[0]:
            # snap the last endpoint to the exact start point
            unique_vertices[-1] = unique_vertices[0]
    commands = [Command.LINE_TO] * (len(unique_vertices) - 1)
    return Path.from_vertices_and_commands(unique_vertices, commands)


def to_lwpolylines(
    paths: Iterable[Path],
    *,
    distance: float = MAX_DISTANCE,
    segments: int = MIN_SEGMENTS,
    extrusion: UVec = Z_AXIS,
    dxfattribs=None,
) -> Iterator[LWPolyline]:
    """Convert the given `paths` into :class:`~ezdxf.entities.LWPolyline`
    entities.

    The function applies the `extrusion` vector to all paths and projects all
    vertices onto the plane normal to this vector. The default extrusion vector
    is the WCS z-axis. The plane elevation is the distance from the WCS origin
    to the start point of the first path.

    Args:
        paths: iterable of :class:`Path` objects
        distance: maximum distance, see :meth:`Path.flattening`
        segments: minimum segment count per Bézier curve
        extrusion: extrusion vector for all paths
        dxfattribs: additional DXF attribs

    Yields:
        :class:`~ezdxf.entities.LWPolyline` objects

    Raises:
        TypeError: if `distance` is not a real number, `segments` is not an
            integer, or `extrusion` is not a point compatible object
        ValueError: if `distance` is not positive and finite, `segments` is
            outside the range [1, 1000000], or `extrusion` has non-finite
            coordinates or is a null vector

    """
    distance = _validate_distance(distance)
    segments = _validate_segments(segments)
    extrusion = as_non_null_vec3(extrusion, "extrusion")
    if isinstance(paths, Path):
        paths = [paths]
    else:
        paths = list(paths)
    if len(paths) == 0:
        return
    reference_point = Vec3(paths[0].start)
    dxfattribs = dict(dxfattribs or {})
    if not Z_AXIS.isclose(extrusion):
        ocs, elevation = _get_ocs(extrusion, reference_point)
        paths = tools.transform_paths_to_ocs(paths, ocs)
        dxfattribs["elevation"] = elevation
        dxfattribs["extrusion"] = extrusion
    elif reference_point.z != 0:
        dxfattribs["elevation"] = reference_point.z

    for path in tools.single_paths(paths):
        if len(path) > 0:
            p = LWPolyline.new(dxfattribs=dxfattribs)
            p.append_points(path.flattening(distance, segments), format="xy")
            yield p


def _get_ocs(extrusion: Vec3, reference_point: Vec3) -> tuple[OCS, float]:
    ocs = OCS(extrusion)
    elevation = ocs.from_wcs(reference_point).z
    return ocs, elevation


def to_polylines2d(
    paths: Iterable[Path],
    *,
    distance: float = MAX_DISTANCE,
    segments: int = MIN_SEGMENTS,
    extrusion: UVec = Z_AXIS,
    dxfattribs=None,
) -> Iterator[Polyline]:
    """Convert the given `paths` into 2D :class:`~ezdxf.entities.Polyline`
    entities.

    The function applies the `extrusion` vector to all paths and projects all
    vertices onto the plane normal to this vector. The default extrusion vector
    is the WCS z-axis. The plane elevation is the distance from the WCS origin
    to the start point of the first path.

    Args:
        paths: iterable of :class:`Path` objects
        distance: maximum distance, see :meth:`Path.flattening`
        segments: minimum segment count per Bézier curve
        extrusion: extrusion vector for all paths
        dxfattribs: additional DXF attribs

    Yields:
        2D :class:`~ezdxf.entities.Polyline` objects

    Raises:
        TypeError: if `distance` is not a real number, `segments` is not an
            integer, or `extrusion` is not a point compatible object
        ValueError: if `distance` is not positive and finite, `segments` is
            outside the range [1, 1000000], or `extrusion` has non-finite
            coordinates or is a null vector

    """
    distance = _validate_distance(distance)
    segments = _validate_segments(segments)
    extrusion = as_non_null_vec3(extrusion, "extrusion")
    if isinstance(paths, Path):
        paths = [paths]
    else:
        paths = list(paths)
    if len(paths) == 0:
        return
    reference_point = Vec3(paths[0].start)
    dxfattribs = dict(dxfattribs or {})
    if not Z_AXIS.isclose(extrusion):
        ocs, elevation = _get_ocs(extrusion, reference_point)
        paths = tools.transform_paths_to_ocs(paths, ocs)
        dxfattribs["elevation"] = Vec3(0, 0, elevation)
        dxfattribs["extrusion"] = extrusion
    elif reference_point.z != 0:
        dxfattribs["elevation"] = Vec3(0, 0, reference_point.z)

    for path in tools.single_paths(paths):
        if len(path) > 0:
            p = Polyline.new(dxfattribs=dxfattribs)
            p.append_vertices(path.flattening(distance, segments))
            p.new_seqend()
            yield p


def to_hatches(
    paths: Iterable[Path],
    *,
    edge_path: bool = True,
    distance: float = MAX_DISTANCE,
    segments: int = MIN_SEGMENTS,
    g1_tol: float = G1_TOL,
    extrusion: UVec = Z_AXIS,
    dxfattribs=None,
) -> Iterator[Hatch]:
    """Convert the given `paths` into :class:`~ezdxf.entities.Hatch` entities.

    The function uses LWPOLYLINE paths for boundaries without curves. For
    boundaries with curves, it builds edge paths from LINE and SPLINE edges if
    `edge_path` is ``True``. The function applies the `extrusion` vector to all
    paths and projects all vertices onto the plane normal to this vector. The
    default extrusion vector is the WCS z-axis. The plane elevation is the
    distance from the WCS origin to the start point of the first path.

    Args:
        paths: iterable of :class:`Path` objects
        edge_path: ``True`` for edge paths built from LINE and SPLINE edges,
            ``False`` for LWPOLYLINE boundary paths only
        distance: maximum distance, see :meth:`Path.flattening`
        segments: minimum segment count per Bézier curve to flatten LWPOLYLINE
            paths
        g1_tol: non-negative absolute tolerance for G1 continuity checks that
            separate SPLINE edges
        extrusion: extrusion vector for all paths
        dxfattribs: additional DXF attribs

    Yields:
        :class:`~ezdxf.entities.Hatch` objects

    Raises:
        TypeError: if `distance`, `segments` or `g1_tol` has an invalid type,
            or `extrusion` is not a point compatible object
        ValueError: if `distance` is not positive and finite, `segments` is
            outside the range [1, 1000000], `g1_tol` is negative or non-finite,
            or `extrusion` has non-finite coordinates or is a null vector

    """
    distance = _validate_distance(distance)
    segments = _validate_segments(segments)
    g1_tol = as_tolerance(g1_tol, "g1_tol")
    extrusion = as_non_null_vec3(extrusion, "extrusion")
    boundary_factory: BoundaryFactory
    if edge_path:
        # noinspection PyTypeChecker
        boundary_factory = partial(
            build_edge_path, distance=distance, segments=segments, g1_tol=g1_tol
        )
    else:
        # noinspection PyTypeChecker
        boundary_factory = partial(
            build_poly_path, distance=distance, segments=segments
        )

    yield from _polygon_converter(Hatch, paths, boundary_factory, extrusion, dxfattribs)


def to_mpolygons(
    paths: Iterable[Path],
    *,
    distance: float = MAX_DISTANCE,
    segments: int = MIN_SEGMENTS,
    extrusion: UVec = Z_AXIS,
    dxfattribs=None,
) -> Iterator[MPolygon]:
    """Convert the given `paths` into :class:`~ezdxf.entities.MPolygon` entities.

    In contrast to HATCH, MPOLYGON supports only polyline boundary paths. The
    function approximates all curves. The function applies the `extrusion`
    vector to all paths and projects all vertices onto the plane normal to this
    vector. The default extrusion vector is the WCS z-axis. The plane elevation
    is the distance from the WCS origin to the start point of the first path.

    Args:
        paths: iterable of :class:`Path` objects
        distance: maximum distance, see :meth:`Path.flattening`
        segments: minimum segment count per Bézier curve to flatten LWPOLYLINE
            paths
        extrusion: extrusion vector for all paths
        dxfattribs: additional DXF attribs

    Yields:
        :class:`~ezdxf.entities.MPolygon` objects

    Raises:
        TypeError: if `distance` is not a real number, `segments` is not an
            integer, or `extrusion` is not a point compatible object
        ValueError: if `distance` is not positive and finite, `segments` is
            outside the range [1, 1000000], or `extrusion` has non-finite
            coordinates or is a null vector

    """
    distance = _validate_distance(distance)
    segments = _validate_segments(segments)
    extrusion = as_non_null_vec3(extrusion, "extrusion")
    # noinspection PyTypeChecker
    boundary_factory: BoundaryFactory = partial(
        build_poly_path, distance=distance, segments=segments
    )
    dxfattribs = dict(dxfattribs or {})
    dxfattribs.setdefault("fill_color", const.BYLAYER)

    yield from _polygon_converter(
        MPolygon, paths, boundary_factory, extrusion, dxfattribs
    )


def build_edge_path(
    boundaries: BoundaryPaths,
    path: Path,
    flags: int,
    distance: float,
    segments: int,
    g1_tol: float,
):
    if path.has_curves:  # Edge path with LINE and SPLINE edges
        edge_path = boundaries.add_edge_path(flags)
        for edge in _to_bsplines_and_vertices(path, g1_tol):
            if isinstance(edge, BSpline):
                edge_path.add_spline(
                    control_points=edge.control_points,
                    degree=edge.degree,
                    knot_values=edge.knots(),
                )
            else:  # add LINE edges
                prev = edge[0]
                for p in edge[1:]:
                    edge_path.add_line(prev, p)
                    prev = p
    else:  # Polyline boundary path
        boundaries.add_polyline_path(
            Vec2.generate(path.flattening(distance, segments)), flags=flags
        )


def build_poly_path(
    boundaries: BoundaryPaths,
    path: Path,
    flags: int,
    distance: float,
    segments: int,
):
    boundaries.add_polyline_path(
        # Vec2 removes the z-axis, which would be interpreted as bulge value!
        Vec2.generate(path.flattening(distance, segments)),
        flags=flags,
    )


def _polygon_converter(
    cls: Type[TPolygon],
    paths: Iterable[Path],
    add_boundary: BoundaryFactory,
    extrusion: Vec3 = Z_AXIS,
    dxfattribs=None,
) -> Iterator[TPolygon]:
    if isinstance(paths, Path):
        paths = [paths]
    else:
        paths = list(paths)
    if len(paths) == 0:
        return

    reference_point = paths[0].start
    _dxfattribs: dict = dict(dxfattribs or {})
    if not Z_AXIS.isclose(extrusion):
        ocs, elevation = _get_ocs(extrusion, reference_point)
        paths = tools.transform_paths_to_ocs(paths, ocs)
        _dxfattribs["elevation"] = Vec3(0, 0, elevation)
        _dxfattribs["extrusion"] = extrusion
    elif reference_point.z != 0:
        _dxfattribs["elevation"] = Vec3(0, 0, reference_point.z)
    _dxfattribs.setdefault("solid_fill", 1)
    _dxfattribs.setdefault("pattern_name", "SOLID")
    _dxfattribs.setdefault("color", const.BYLAYER)

    def add_path_to_boundary(boundaries: BoundaryPaths, path: Path, flags: int) -> None:
        # The paths can be the source objects of the caller, do not modify them.
        if not path.is_closed:
            path = path.clone()
            path.close()
        add_boundary(boundaries, path, flags)

    def polygon_entities(polygon: Sequence[Any]) -> Iterator[TPolygon]:
        if len(polygon) == 0:
            return
        entity = cls.new(dxfattribs=_dxfattribs)
        boundaries = entity.paths
        add_path_to_boundary(boundaries, polygon[0], 1)
        for hole_polygon in polygon[1:]:
            add_path_to_boundary(boundaries, hole_polygon[0], 0)
        yield entity
        for hole_polygon in polygon[1:]:
            for nested_polygon in hole_polygon[1:]:
                yield from polygon_entities(nested_polygon)

    for polygon in make_polygon_structure(tools.single_paths(paths)):
        yield from polygon_entities(polygon)


def to_polylines3d(
    paths: Iterable[Path],
    *,
    distance: float = MAX_DISTANCE,
    segments: int = MIN_SEGMENTS,
    dxfattribs=None,
) -> Iterator[Polyline]:
    """Convert the given `paths` into 3D :class:`~ezdxf.entities.Polyline`
    entities.

    Args:
        paths: iterable of :class:`Path` objects
        distance: maximum distance, see :meth:`Path.flattening`
        segments: minimum segment count per Bézier curve
        dxfattribs: additional DXF attribs

    Yields:
        3D :class:`~ezdxf.entities.Polyline` objects

    Raises:
        TypeError: if `distance` is not a real number or `segments` is not an
            integer
        ValueError: if `distance` is not positive and finite, or `segments`
            is outside the range [1, 1000000]

    """
    distance = _validate_distance(distance)
    segments = _validate_segments(segments)
    if isinstance(paths, Path):
        paths = [paths]

    dxfattribs = dict(dxfattribs or {})
    dxfattribs["flags"] = const.POLYLINE_3D_POLYLINE
    for path in tools.single_paths(paths):
        if len(path) > 0:
            p = Polyline.new(dxfattribs=dxfattribs)
            p.append_vertices(path.flattening(distance, segments))
            p.new_seqend()
            yield p


def to_lines(
    paths: Iterable[Path],
    *,
    distance: float = MAX_DISTANCE,
    segments: int = MIN_SEGMENTS,
    dxfattribs=None,
) -> Iterator[Line]:
    """Convert the given `paths` into :class:`~ezdxf.entities.Line` entities.

    Args:
        paths: iterable of :class:`Path` objects
        distance: maximum distance, see :meth:`Path.flattening`
        segments: minimum segment count per Bézier curve
        dxfattribs: additional DXF attribs

    Yields:
        :class:`~ezdxf.entities.Line` objects

    Raises:
        TypeError: if `distance` is not a real number or `segments` is not an
            integer
        ValueError: if `distance` is not positive and finite, or `segments`
            is outside the range [1, 1000000]

    """
    distance = _validate_distance(distance)
    segments = _validate_segments(segments)
    if isinstance(paths, Path):
        paths = [paths]
    dxfattribs = dict(dxfattribs or {})
    prev_vertex = None
    for path in tools.single_paths(paths):
        if len(path) == 0:
            continue
        for vertex in path.flattening(distance, segments):
            if prev_vertex is None:
                prev_vertex = vertex
                continue
            dxfattribs["start"] = prev_vertex
            dxfattribs["end"] = vertex
            yield Line.new(dxfattribs=dxfattribs)
            prev_vertex = vertex
        prev_vertex = None


PathParts: TypeAlias = Union[BSpline, List[Vec3]]


def to_bsplines_and_vertices(path: Path, g1_tol: float = G1_TOL) -> Iterator[PathParts]:
    """Convert a :class:`Path` object into cubic B-splines and polylines as
    lists of vertices.

    The function breaks adjacent Bézier curves without G1 continuity into
    separate B-splines. It processes every sub-path independently.

    Args:
        path: :class:`Path` object
        g1_tol: non-negative absolute tolerance for the G1 continuity check

    Yields:
        :class:`~ezdxf.math.BSpline` objects and lists of
        :class:`~ezdxf.math.Vec3` vertices

    Raises:
        TypeError: if `g1_tol` is not a real number
        ValueError: if `g1_tol` is NaN, infinite or negative, or a command is
            invalid

    """
    g1_tol = as_tolerance(g1_tol, "g1_tol")
    yield from _to_bsplines_and_vertices(path, g1_tol)


def _to_bsplines_and_vertices(path: Path, g1_tol: float) -> Iterator[PathParts]:
    from ezdxf.math import bezier_to_bspline

    def to_vertices(polyline):
        points = [polyline[0][0]]
        for line in polyline:
            points.append(line[1])
        return points

    def to_bspline(bezier):
        b1 = bezier[0]
        _g1_continuity_curves = [b1]
        for b2 in bezier[1:]:
            if have_bezier_curves_g1_continuity(b1, b2, g1_tol):
                _g1_continuity_curves.append(b2)
            else:
                yield bezier_to_bspline(_g1_continuity_curves)
                _g1_continuity_curves = [b2]
            b1 = b2

        if _g1_continuity_curves:
            yield bezier_to_bspline(_g1_continuity_curves)

    for sub_path in tools.single_paths([path]):
        bezier: list = []
        polyline: list = []
        prev = sub_path.start
        for cmd in sub_path:
            if cmd.type == Command.CURVE3_TO:
                curve = Bezier3P([prev, cmd.ctrl, cmd.end])  # type: ignore
            elif cmd.type == Command.CURVE4_TO:
                curve = Bezier4P([prev, cmd.ctrl1, cmd.ctrl2, cmd.end])  # type: ignore
            elif cmd.type == Command.LINE_TO:
                curve = (prev, cmd.end)
            else:
                raise ValueError(f"invalid command: {cmd.type}")
            prev = cmd.end
            if isinstance(curve, tuple):
                if bezier:
                    yield from to_bspline(bezier)
                    bezier.clear()
                polyline.append(curve)
            else:
                if polyline:
                    yield to_vertices(polyline)
                    polyline.clear()
                bezier.append(curve)

        if bezier:
            yield from to_bspline(bezier)
        if polyline:
            yield to_vertices(polyline)


def to_splines_and_polylines(
    paths: Iterable[Path],
    *,
    g1_tol: float = G1_TOL,
    dxfattribs=None,
) -> Iterator[Union[Spline, Polyline]]:
    """Convert the given `paths` into :class:`~ezdxf.entities.Spline` and 3D
    :class:`~ezdxf.entities.Polyline` entities.

    Args:
        paths: iterable of :class:`Path` objects
        g1_tol: non-negative absolute tolerance for the G1 continuity check
        dxfattribs: additional DXF attribs

    Yields:
        :class:`~ezdxf.entities.Spline` and 3D
        :class:`~ezdxf.entities.Polyline` objects

    Raises:
        TypeError: if `g1_tol` is not a real number
        ValueError: if `g1_tol` is NaN, infinite or negative

    """
    g1_tol = as_tolerance(g1_tol, "g1_tol")
    if isinstance(paths, Path):
        paths = [paths]
    dxfattribs = dict(dxfattribs or {})

    for path in tools.single_paths(paths):
        for data in _to_bsplines_and_vertices(path, g1_tol):
            if isinstance(data, BSpline):
                spline = Spline.new(dxfattribs=dxfattribs)
                spline.apply_construction_tool(data)
                yield spline
            else:
                attribs = dict(dxfattribs)
                attribs["flags"] = const.POLYLINE_3D_POLYLINE
                polyline = Polyline.new(dxfattribs=attribs)
                polyline.append_vertices(data)
                polyline.new_seqend()
                yield polyline
