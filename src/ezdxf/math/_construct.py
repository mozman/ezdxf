# Copyright (c) 2011-2026, Manfred Moitzi
# License: MIT License
# These are the pure Python implementations of the Cython accelerated
# construction tools: ezdxf/acc/construct.pyx
from __future__ import annotations
from typing import Iterable, Sequence, Optional, TYPE_CHECKING
import math

import numpy as np

# The pure Python implementation can't import from ._ctypes or ezdxf.math!
from ._vector import Vec2, Vec3
from .typesafe import as_tolerance

if TYPE_CHECKING:
    from ezdxf.math import UVec

TOLERANCE = 1e-10
RAD_ABS_TOL = 1e-15
DEG_ABS_TOL = 1e-13
MAX_ITERATIONS = 100
MAX_EXPONENT = 709.782712893384

_CLOSE_REL_TOL = 1e-9
_CLOSE_ABS_TOL = 1e-12


def _as_point(point):
    if hasattr(point, "x") and hasattr(point, "y"):
        return point
    return Vec2(point)


def _is_on_segment_fast(
    dx: float, dy: float, dxp: float, dyp: float, abs_tol: float
) -> bool:
    len_sq = dx * dx + dy * dy
    tol_sq = abs_tol * abs_tol
    if len_sq == 0.0:
        return dxp * dxp + dyp * dyp <= tol_sq
    proj = dxp * dx + dyp * dy
    if proj <= 0.0:
        return dxp * dxp + dyp * dyp <= tol_sq
    if proj >= len_sq:
        dxp -= dx
        dyp -= dy
        return dxp * dxp + dyp * dyp <= tol_sq
    cross = dxp * dy - dyp * dx
    return abs(cross) <= abs_tol * math.sqrt(len_sq)


def _is_on_segment(
    x: float,
    y: float,
    x1: float,
    y1: float,
    x2: float,
    y2: float,
    abs_tol: float,
) -> bool:
    if abs_tol < 0.0:
        return False
    dx = x2 - x1
    dy = y2 - y1
    dxp = x - x1
    dyp = y - y1
    max_abs = max(abs(dx), abs(dy), abs(dxp), abs(dyp), abs_tol)
    if 1e-100 < max_abs < 1e100:
        return _is_on_segment_fast(dx, dy, dxp, dyp, abs_tol)
    coord_max = max(abs(x), abs(y), abs(x1), abs(y1), abs(x2), abs(y2), abs_tol)
    if not math.isfinite(coord_max):
        return abs_tol > 0.0
    if coord_max == 0.0:
        return True
    exponent = math.frexp(coord_max)[1]
    sx = math.ldexp(x, -exponent)
    sy = math.ldexp(y, -exponent)
    sx1 = math.ldexp(x1, -exponent)
    sy1 = math.ldexp(y1, -exponent)
    sx2 = math.ldexp(x2, -exponent)
    sy2 = math.ldexp(y2, -exponent)
    tolerance = math.ldexp(abs_tol, -exponent)
    return _is_on_segment_fast(sx2 - sx1, sy2 - sy1, sx - sx1, sy - sy1, tolerance)


def _ray_crosses_fast(dx: float, dy: float, px: float, py: float) -> bool:
    cross = dx * py - dy * px
    return cross != 0.0 and ((cross > 0.0) == (dy > 0.0))


def _ray_crosses_point(
    x: float, y: float, x1: float, y1: float, x2: float, y2: float
) -> bool:
    dx = x2 - x1
    dy = y2 - y1
    px = x - x1
    py = y - y1
    max_abs = max(abs(dx), abs(dy), abs(px), abs(py))
    if 1e-100 < max_abs < 1e100:
        return _ray_crosses_fast(dx, dy, px, py)
    coord_max = max(abs(x), abs(y), abs(x1), abs(y1), abs(x2), abs(y2))
    if coord_max == 0.0:
        return False
    exponent = math.frexp(coord_max)[1]
    sx = math.ldexp(x, -exponent)
    sy = math.ldexp(y, -exponent)
    sx1 = math.ldexp(x1, -exponent)
    sy1 = math.ldexp(y1, -exponent)
    sx2 = math.ldexp(x2, -exponent)
    sy2 = math.ldexp(y2, -exponent)
    return _ray_crosses_fast(sx2 - sx1, sy2 - sy1, sx - sx1, sy - sy1)


def has_clockwise_orientation(vertices: Iterable[UVec]) -> bool:
    """Return ``True`` if the 2D `vertices` have clockwise orientation.
    The function ignores the z-axis of all vertices and closes open polygons.

    Args:
        vertices: iterable of :class:`Vec2` compatible objects.

    Returns:
        ``True`` if the polygon has clockwise orientation, otherwise ``False``.

    Raises:
        ValueError: fewer than 3 vertices are provided.

    """
    vertices = Vec2.list(vertices)
    if len(vertices) < 3:
        raise ValueError("At least 3 vertices required.")

    # close polygon:
    if not vertices[0].isclose(vertices[-1]):
        vertices.append(vertices[0])

    # Translate all vertices by the first vertex to reduce the loss of
    # precision for polygons far from the origin:
    origin_x = vertices[0].x
    origin_y = vertices[0].y
    x1 = 0.0
    y1 = 0.0
    s = 0.0
    for index in range(1, len(vertices)):
        p2 = vertices[index]
        x2 = p2.x - origin_x
        y2 = p2.y - origin_y
        s += (x2 - x1) * (y2 + y1)
        x1 = x2
        y1 = y2
    return s > 0.0


def intersection_line_line_2d(
    line1: Sequence[Vec2],
    line2: Sequence[Vec2],
    virtual=True,
    abs_tol=TOLERANCE,
) -> Optional[Vec2]:
    """Compute the intersection of two lines in the xy-plane.

    When `virtual` is ``False``, the intersection point must be on both closed
    line segments. The endpoint checks are exact and do not use `abs_tol`.

    Args:
        line1: start and end point of the first line as a sequence of two
            :class:`Vec2` compatible points, e.g. ``((x1, y1), (x2, y2))``
        line2: start and end point of the second line as a sequence of two
            :class:`Vec2` compatible points, e.g. ``((x3, y3), (x4, y4))``
        virtual: ``True`` returns any intersection point, ``False`` returns
            only real intersection points
        abs_tol: absolute tolerance for the parallel line test. The determinant
            is compared to ``abs_tol * length(line1) * length(line2)``.

    Returns:
        ``None`` if there is no intersection point (parallel lines) or the
        intersection point as :class:`Vec2`

    """
    # Algorithm based on: http://paulbourke.net/geometry/pointlineplane/
    # chapter: Intersection point of two line segments in 2 dimensions
    s1, s2 = line1
    c1, c2 = line2
    s1 = _as_point(s1)
    s2 = _as_point(s2)
    c1 = _as_point(c1)
    c2 = _as_point(c2)
    s1x = s1.x
    s1y = s1.y
    s2x = s2.x
    s2y = s2.y
    c1x = c1.x
    c1y = c1.y
    c2x = c2.x
    c2y = c2.y

    dx1 = s2x - s1x
    dy1 = s2y - s1y
    dx2 = c2x - c1x
    dy2 = c2y - c1y
    den = dy2 * dx1 - dx2 * dy1
    if den == 0.0 or math.fabs(den) <= (
        abs_tol * math.hypot(dx1, dy1) * math.hypot(dx2, dy2)
    ):
        return None

    us = (dx2 * (s1y - c1y) - dy2 * (s1x - c1x)) / den
    intersection_point = Vec2(s1x + us * dx1, s1y + us * dy1)
    if virtual:
        return intersection_point

    # 0 = intersection point is the start point of the line
    # 1 = intersection point is the end point of the line
    # otherwise: linear interpolation
    if 0.0 <= us <= 1.0:  # intersection point is on the subject line
        uc = (dx1 * (s1y - c1y) - dy1 * (s1x - c1x)) / den
        if 0.0 <= uc <= 1.0:  # intersection point is on the clipping line
            return intersection_point
    return None


def _determinant(v1: Vec3, v2: Vec3, v3: Vec3) -> float:
    """Returns the determinant of the three vectors. (internal API)"""
    e11, e12, e13 = v1
    e21, e22, e23 = v2
    e31, e32, e33 = v3

    return (
        e11 * e22 * e33
        + e12 * e23 * e31
        + e13 * e21 * e32
        - e13 * e22 * e31
        - e11 * e23 * e32
        - e12 * e21 * e33
    )


def intersection_ray_ray_3d(
    ray1: Sequence[Vec3], ray2: Sequence[Vec3], abs_tol=TOLERANCE
) -> Sequence[Vec3]:
    """Calculate the intersection of two 3D rays.

    Returns a 0-tuple for parallel rays, a 1-tuple for intersecting rays, and a
    2-tuple for skew rays. The 2-tuple contains the points of closest approach
    on each ray.

    Args:
        ray1: first ray as a sequence of two :class:`Vec3` compatible points
        ray2: second ray as a sequence of two :class:`Vec3` compatible points
        abs_tol: absolute tolerance for comparisons. This value is the threshold
            for the squared magnitude of the cross product of the normalized
            ray directions to detect parallel rays. It is also the absolute
            distance tolerance to test if the closest points intersect. The
            point comparison uses a fixed relative tolerance of 1e-9.

    Returns:
        0-tuple for parallel rays, 1-tuple for intersecting rays, or a 2-tuple
        with the points of closest approach on each ray

    Raises:
        ZeroDivisionError: a ray has zero length

    """
    # source: http://www.realtimerendering.com/intersections.html#I304
    o1, p1 = Vec3(ray1[0]), Vec3(ray1[1])
    o2, p2 = Vec3(ray2[0]), Vec3(ray2[1])
    d1 = (p1 - o1).normalize()
    d2 = (p2 - o2).normalize()
    d1xd2 = d1.cross(d2)
    denominator = d1xd2.magnitude_square
    if denominator <= abs_tol:
        # ray1 is parallel to ray2
        return tuple()
    else:
        o2_o1 = o2 - o1
        det1 = _determinant(o2_o1, d2, d1xd2)
        det2 = _determinant(o2_o1, d1, d1xd2)
        p1 = o1 + d1 * (det1 / denominator)
        p2 = o2 + d2 * (det2 / denominator)
        if p1.isclose(p2, abs_tol=abs_tol):
            # ray1 and ray2 have an intersection point
            return (p1,)
        else:
            # ray1 and ray2 do not have an intersection point,
            # p1 and p2 are the points of closest approach on each ray
            return p1, p2


def arc_angle_span_deg(start: float, end: float) -> float:
    """Returns the counter-clockwise angle span from `start` to `end` in degrees.

    Returns the angle span in the range of [0, 360]. 360 is a full circle.
    Full circle handling is a special case, because normalization of angles
    which describe a full circle would return 0 if treated as regular angles.
    For example, (0, 360) → 360, (0, -360) → 360, and (180, -180) → 360.
    Input angles with the same value always return 0 by definition: (0, 0) → 0,
    (-180, -180) → 0, and (360, 360) → 0.

    """
    # Input values are equal, returns 0 by definition:
    if math.isclose(start, end, abs_tol=DEG_ABS_TOL):
        return 0.0

    # Normalized start- and end angles are equal, but input values are
    # different, returns 360 by definition:
    start %= 360.0
    if math.isclose(start, end % 360.0, abs_tol=DEG_ABS_TOL):
        return 360.0

    # Special treatment for end angle == 360 deg:
    if not math.isclose(end, 360.0, abs_tol=DEG_ABS_TOL):
        end %= 360.0

    if end < start:
        end += 360.0
    return end - start


def arc_angle_span_rad(start: float, end: float) -> float:
    """Returns the counter-clockwise angle span from `start` to `end` in radians.

    Returns the angle span in the range of [0, 2π]. 2π is a full circle.
    Full circle handling is a special case, because normalization of angles
    which describe a full circle would return 0 if treated as regular angles.
    For example, (0, 2π) → 2π, (0, -2π) → 2π, and (π, -π) → 2π.
    Input angles with the same value always return 0 by definition: (0, 0) → 0,
    (-π, -π) → 0, and (2π, 2π) → 0.

    """
    tau = math.tau
    # Input values are equal, returns 0 by definition:
    if math.isclose(start, end, abs_tol=RAD_ABS_TOL):
        return 0.0

    # Normalized start- and end angles are equal, but input values are
    # different, returns 360 by definition:
    start %= tau
    if math.isclose(start, end % tau, abs_tol=RAD_ABS_TOL):
        return tau

    # Special treatment for end angle == 2π:
    if not math.isclose(end, tau, abs_tol=RAD_ABS_TOL):
        end %= tau

    if end < start:
        end += tau
    return end - start


def _as_vec2_polygon(polygon: Iterable[Vec2]) -> list[Vec2]:
    if isinstance(polygon, np.ndarray):
        if not (
            np.issubdtype(polygon.dtype, np.floating)
            or np.issubdtype(polygon.dtype, np.integer)
        ):
            raise TypeError("vertices must contain real numbers")
        array = np.asarray(polygon, dtype=np.float64)
        if array.ndim != 2:
            raise ValueError("vertices must be a 2D array")
        if array.shape[1] < 2:
            raise ValueError("vertices must have at least 2 columns")
        array = array[:, :2]
        if not np.isfinite(array).all():
            raise ValueError("vertices must have finite coordinates")
        return [Vec2(float(x), float(y)) for x, y in array]
    vertices: list[Vec2] = []
    for item in polygon:
        vertex = Vec2(item)
        if not vertex.is_finite:
            raise ValueError("vertices must have finite coordinates")
        vertices.append(vertex)
    return vertices


def is_convex_polygon_2d(
    polygon: Iterable[Vec2], *, strict: bool = False, epsilon: float = 1e-6
) -> bool:
    """Return ``True`` if the 2D `polygon` is convex.

    The function supports open and closed polygons with clockwise or
    counter-clockwise vertex orientation. It ignores the z-axis of all
    vertices. Coincident vertices within ``TOLERANCE`` are skipped. The
    `epsilon` argument only controls the normalized turn test. If `strict` is
    ``True``, polygons with collinear vertices are not convex. The function
    works only for simple non-self-intersecting polygons.

    Args:
        polygon: iterable of polygon vertices as :class:`Vec2` compatible
            objects or a 2D NumPy array
        strict: reject polygons with collinear vertices if ``True``
        epsilon: non-negative tolerance for the normalized turn-angle test

    Returns:
        ``True`` if the polygon is convex, otherwise ``False``

    Raises:
        TypeError: `polygon` contains invalid vertices
        ValueError: `polygon` contains non-finite coordinates, or `epsilon` is
            not finite or negative

    """
    tolerance = as_tolerance(epsilon, "epsilon")
    vertices = _as_vec2_polygon(polygon)
    if len(vertices) < 3:
        return False

    filtered: list[Vec2] = []
    previous = vertices[-1]
    for vertex in vertices:
        if math.hypot(vertex.x - previous.x, vertex.y - previous.y) > TOLERANCE:
            filtered.append(vertex)
        previous = vertex
    if len(filtered) < 3:
        return False

    # Translate to relative coordinates before scaling to preserve precision
    # for polygons far from the origin. Fall back to absolute pre-scaling only
    # when subtraction from the origin overflows:
    origin_x = filtered[0].x
    origin_y = filtered[0].y
    coordinate_scale = 0.0
    relative_ok = True
    for vertex in filtered:
        dx = vertex.x - origin_x
        dy = vertex.y - origin_y
        if not (math.isfinite(dx) and math.isfinite(dy)):
            relative_ok = False
            break
        coordinate_scale = max(coordinate_scale, abs(dx), abs(dy))
    if not relative_ok:
        origin_x = 0.0
        origin_y = 0.0
        coordinate_scale = max(max(abs(vertex.x), abs(vertex.y)) for vertex in filtered)
    if coordinate_scale == 0.0:
        return False

    global_sign = 0
    size = len(filtered)
    prev_v = filtered[-1]
    curr_v = filtered[0]
    px = (prev_v.x - origin_x) / coordinate_scale
    py = (prev_v.y - origin_y) / coordinate_scale
    cx = (curr_v.x - origin_x) / coordinate_scale
    cy = (curr_v.y - origin_y) / coordinate_scale
    for index in range(size):
        next_v = filtered[index + 1 if index + 1 < size else 0]
        nx = (next_v.x - origin_x) / coordinate_scale
        ny = (next_v.y - origin_y) / coordinate_scale
        e1x = cx - px
        e1y = cy - py
        e2x = nx - cx
        e2y = ny - cy
        lengths = math.hypot(e1x, e1y) * math.hypot(e2x, e2y)
        if lengths > 0.0:
            normalized = (e1x * e2y - e1y * e2x) / lengths
        else:
            normalized = 0.0
        if abs(normalized) >= tolerance:
            if normalized != 0.0:
                current_sign = 1 if normalized > 0.0 else -1
                if global_sign == 0:
                    global_sign = current_sign
                elif global_sign != current_sign:
                    return False
        elif strict:
            return False
        px, py = cx, cy
        cx, cy = nx, ny
    return global_sign != 0


def is_point_in_polygon_2d(point: Vec2, polygon: list[Vec2], abs_tol=TOLERANCE) -> int:
    """Test if `point` is inside `polygon`.

    Returns ``+1`` for inside, ``0`` for on the boundary, and ``-1`` for
    outside. The function uses an absolute distance tolerance for the boundary
    test and works for far-from-origin and extreme coordinate scales.

    Supports convex and concave polygons with clockwise or counter-clockwise
    orientation. Does not raise an exception for degenerated polygons with
    fewer than 3 vertices.

    Args:
        point: 2D point to test as :class:`Vec2` compatible object
        polygon: list of 2D points as :class:`Vec2` compatible objects
        abs_tol: non-negative absolute distance tolerance for the boundary test

    Returns:
        +1 for inside, 0 for on the boundary, or -1 for outside

    Raises:
        TypeError: `polygon` is not a list, or an input is not a point
            compatible object
        ValueError: a point has non-finite coordinates, or `abs_tol` is not
            finite or negative

    """
    # Source: http://www.faqs.org/faqs/graphics/algorithms-faq/
    # Subject 2.03: How do I find if a point lies within a polygon?
    # polygon: the Cython implementation needs a list as input to be fast!
    if not isinstance(polygon, list):
        raise TypeError("polygon must be a list of Vec2 compatible objects")
    tolerance = as_tolerance(abs_tol)
    p = _as_point(point)
    if not p.is_finite:
        raise ValueError("point must have finite coordinates")
    points = []
    for item in polygon:
        vertex = _as_point(item)
        if not vertex.is_finite:
            raise ValueError("polygon must have finite coordinates")
        points.append(vertex)
    size = len(points)
    if size < 3:  # fewer than 3 vertices
        return -1
    first = points[0]
    last = points[size - 1]
    if math.isclose(first.x, last.x, rel_tol=0.0, abs_tol=tolerance) and math.isclose(
        first.y, last.y, rel_tol=0.0, abs_tol=tolerance
    ):
        size -= 1  # open polygon is required
    if size < 3:
        return -1

    x = p.x
    y = p.y
    inside = False
    prev = points[size - 1]
    x1 = prev.x
    y1 = prev.y
    for index in range(size):
        cur = points[index]
        x2 = cur.x
        y2 = cur.y
        # is the point on the polygon boundary line?
        if _is_on_segment(x, y, x1, y1, x2, y2, tolerance):
            return 0  # on boundary line
        if (y1 <= y < y2) or (y2 <= y < y1):
            if _ray_crosses_point(x, y, x1, y1, x2, y2):
                inside = not inside
        x1 = x2
        y1 = y2
    if inside:
        return 1  # inside polygon
    else:
        return -1  # outside polygon


# Values stored in GeoData RSS tag are not precise enough to match
# control calculation at epsg.io:
# Semi Major Axis: 6.37814e+06
# Semi Minor Axis: 6.35675e+06
WGS84_SEMI_MAJOR_AXIS = 6378137
# The eccentricity is derived from the GeoData axes a=6378137 and
# b=6356752.3142. It differs slightly from the official WGS84 eccentricity and
# is kept for compatibility with existing transformations.
WGS84_ELLIPSOID_ECCENTRIC = 0.08181919092890624
CONST_PI_2 = 1.5707963267948966  # math.pi / 2.0
CONST_PI_4 = 0.7853981633974483  # math.pi / 4.0


def gps_to_world_mercator(longitude: float, latitude: float) -> tuple[float, float]:
    """Transform GPS (longitude and latitude) to World Mercator.

    Transform a WGS84 `EPSG:4326 <https://epsg.io/4326>`_ location from decimal
    degrees as used by GPS to World Mercator cartesian 2D coordinates in meters
    `EPSG:3395 <https://epsg.io/3395>`_.

    Args:
        longitude: longitude value (East-West) in decimal degrees
        latitude: latitude value (North-South) in decimal degrees. Valid values
            are in the open interval (-90, 90).

    Returns:
        World Mercator x- and y-coordinates in meters

    Raises:
        ValueError: an input value is not finite, `latitude` is not in the
            range (-90, 90), or a finite `longitude` overflows the projection

    .. versionadded:: 1.3.0

    """
    # From: https://epsg.io/4326
    # EPSG:4326 WGS84 - World Geodetic System 1984, used in GPS
    # To: https://epsg.io/3395
    # EPSG:3395 - World Mercator
    # Source: https://gis.stackexchange.com/questions/259121/transformation-functions-for-epsg3395-projection-vs-epsg3857
    if not math.isfinite(longitude) or not math.isfinite(latitude):
        raise ValueError("longitude and latitude must be finite")
    if latitude <= -90.0 or latitude >= 90.0:
        raise ValueError("latitude must be in the range (-90, 90)")

    longitude = math.radians(longitude)  # east
    latitude = math.radians(latitude)  # north
    a = WGS84_SEMI_MAJOR_AXIS
    e = WGS84_ELLIPSOID_ECCENTRIC
    e_sin_lat = math.sin(latitude) * e
    c = math.pow((1.0 - e_sin_lat) / (1.0 + e_sin_lat), e / 2.0)  # 7-7 p.44
    y = a * math.log(math.tan(CONST_PI_4 + latitude / 2.0) * c)  # 7-7 p.44
    x = a * longitude
    if not math.isfinite(x) or not math.isfinite(y):
        raise ValueError("longitude is out of range")
    return x, y


def world_mercator_to_gps(x: float, y: float, tol: float = 1e-6) -> tuple[float, float]:
    """Transform World Mercator to GPS.

    Transform a WGS84 World Mercator `EPSG:3395 <https://epsg.io/3395>`_
    location from cartesian 2D coordinates x and y in meters to WGS84 decimal
    degrees as longitude and latitude `EPSG:4326 <https://epsg.io/4326>`_ as
    used by GPS.

    Args:
        x: x-coordinate in WGS84 World Mercator meters
        y: y-coordinate in WGS84 World Mercator meters
        tol: maximum absolute latitude difference between iterations in
            radians. Must be a positive finite number. The default is 1e-6
            radians.

    Returns:
        Longitude and latitude in decimal degrees

    Raises:
        ValueError: an input value is not finite, `tol` is not positive, the
            resulting latitude is not in the range (-90, 90), or the latitude
            iteration does not converge

    .. versionadded:: 1.3.0

    """
    # From: https://epsg.io/3395
    # EPSG:3395 - World Mercator
    # To: https://epsg.io/4326
    # EPSG:4326 WGS84 - World Geodetic System 1984, used in GPS
    # Source: Map Projections - A Working Manual
    # https://pubs.usgs.gov/pp/1395/report.pdf
    if not math.isfinite(x) or not math.isfinite(y):
        raise ValueError("x and y must be finite")
    if not math.isfinite(tol) or tol <= 0.0:
        raise ValueError("tol must be a positive finite number")

    a = WGS84_SEMI_MAJOR_AXIS
    e = WGS84_ELLIPSOID_ECCENTRIC
    e2 = e / 2.0
    pi2 = CONST_PI_2
    exponent = -y / a
    if exponent > MAX_EXPONENT:
        raise ValueError("y is out of range")
    t = math.exp(exponent)  # 7-10 p.44
    latitude_prev = pi2 - 2.0 * math.atan(t)  # 7-11 p.45
    latitude = latitude_prev
    for _ in range(MAX_ITERATIONS):
        e_sin_lat = math.sin(latitude_prev) * e
        latitude = pi2 - 2.0 * math.atan(
            t * math.pow((1.0 - e_sin_lat) / (1.0 + e_sin_lat), e2)
        )  # 7-9 p.44
        if math.fabs(latitude - latitude_prev) <= tol:
            break
        latitude_prev = latitude
    else:
        raise ValueError("latitude iteration did not converge")

    longitude_deg = math.degrees(x / a)  # 7-12 p.45
    latitude_deg = math.degrees(latitude)
    if not (-90.0 < latitude_deg < 90.0):
        raise ValueError("y is out of range")
    return longitude_deg, latitude_deg
