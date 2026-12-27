# cython: language_level=3
# Copyright (c) 2020-2026, Manfred Moitzi
# License: MIT License
from typing import Iterable, TYPE_CHECKING, Sequence, Optional
from libc.math cimport (
    fabs,
    M_PI,
    M_PI_2,
    M_PI_4,
    sin,
    tan,
    pow,
    atan,
    log,
    exp,
    hypot,
    sqrt,
    isfinite,
    frexp,
    ldexp,
)
from .vector cimport (
    isclose,
    Vec2,
    v2_isclose,
    v2_is_finite,
    Vec3,
    v3_sub,
    v3_add,
    v3_mul,
    v3_normalize,
    v3_cross,
    v3_magnitude_sqr,
    v3_isclose,
)

import cython
import numpy as np

if TYPE_CHECKING:
    from ezdxf.math import UVec

cdef extern from "constants.h":
    const double ABS_TOL
    const double REL_TOL
    const double M_TAU

cdef double RAD_ABS_TOL = 1e-15
cdef double DEG_ABS_TOL = 1e-13
cdef double TOLERANCE = 1e-10
cdef int MAX_ITERATIONS = 100
cdef double MAX_EXPONENT = 709.782712893384


cdef inline Vec2 _as_vec2(object point):
    if isinstance(point, Vec2):
        return <Vec2> point
    if hasattr(point, "x") and hasattr(point, "y"):
        return Vec2(point.x, point.y)
    return Vec2(point)


cdef inline bint _is_on_segment_fast(
    double dx,
    double dy,
    double dxp,
    double dyp,
    double abs_tol,
):
    cdef double len_sq = dx * dx + dy * dy
    cdef double tol_sq = abs_tol * abs_tol
    cdef double proj, cross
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
    return fabs(cross) <= abs_tol * sqrt(len_sq)


cdef inline bint _is_on_segment(
    double x,
    double y,
    double x1,
    double y1,
    double x2,
    double y2,
    double abs_tol,
):
    cdef double dx, dy, dxp, dyp, max_abs, coord_max, tolerance
    cdef double sx, sy, sx1, sy1, sx2, sy2
    cdef int exponent
    if abs_tol < 0.0:
        return False
    dx = x2 - x1
    dy = y2 - y1
    dxp = x - x1
    dyp = y - y1
    max_abs = fabs(dx)
    if fabs(dy) > max_abs:
        max_abs = fabs(dy)
    if fabs(dxp) > max_abs:
        max_abs = fabs(dxp)
    if fabs(dyp) > max_abs:
        max_abs = fabs(dyp)
    if fabs(abs_tol) > max_abs:
        max_abs = fabs(abs_tol)
    if 1e-100 < max_abs < 1e100:
        return _is_on_segment_fast(dx, dy, dxp, dyp, abs_tol)
    coord_max = fabs(x)
    if fabs(y) > coord_max:
        coord_max = fabs(y)
    if fabs(x1) > coord_max:
        coord_max = fabs(x1)
    if fabs(y1) > coord_max:
        coord_max = fabs(y1)
    if fabs(x2) > coord_max:
        coord_max = fabs(x2)
    if fabs(y2) > coord_max:
        coord_max = fabs(y2)
    if fabs(abs_tol) > coord_max:
        coord_max = fabs(abs_tol)
    if not isfinite(coord_max):
        return abs_tol > 0.0
    if coord_max == 0.0:
        return True
    frexp(coord_max, &exponent)
    sx = ldexp(x, -exponent)
    sy = ldexp(y, -exponent)
    sx1 = ldexp(x1, -exponent)
    sy1 = ldexp(y1, -exponent)
    sx2 = ldexp(x2, -exponent)
    sy2 = ldexp(y2, -exponent)
    tolerance = ldexp(abs_tol, -exponent)
    return _is_on_segment_fast(
        sx2 - sx1, sy2 - sy1, sx - sx1, sy - sy1, tolerance
    )


cdef inline bint _ray_crosses_fast(
    double dx, double dy, double px, double py
):
    cdef double cross = dx * py - dy * px
    return cross != 0.0 and ((cross > 0.0) == (dy > 0.0))


cdef inline bint _ray_crosses_point(
    double x,
    double y,
    double x1,
    double y1,
    double x2,
    double y2,
):
    cdef double dx, dy, px, py, max_abs, coord_max
    cdef double sx, sy, sx1, sy1, sx2, sy2
    cdef int exponent
    dx = x2 - x1
    dy = y2 - y1
    px = x - x1
    py = y - y1
    max_abs = fabs(dx)
    if fabs(dy) > max_abs:
        max_abs = fabs(dy)
    if fabs(px) > max_abs:
        max_abs = fabs(px)
    if fabs(py) > max_abs:
        max_abs = fabs(py)
    if 1e-100 < max_abs < 1e100:
        return _ray_crosses_fast(dx, dy, px, py)
    coord_max = fabs(x)
    if fabs(y) > coord_max:
        coord_max = fabs(y)
    if fabs(x1) > coord_max:
        coord_max = fabs(x1)
    if fabs(y1) > coord_max:
        coord_max = fabs(y1)
    if fabs(x2) > coord_max:
        coord_max = fabs(x2)
    if fabs(y2) > coord_max:
        coord_max = fabs(y2)
    if coord_max == 0.0:
        return False
    frexp(coord_max, &exponent)
    sx = ldexp(x, -exponent)
    sy = ldexp(y, -exponent)
    sx1 = ldexp(x1, -exponent)
    sy1 = ldexp(y1, -exponent)
    sx2 = ldexp(x2, -exponent)
    sy2 = ldexp(y2, -exponent)
    return _ray_crosses_fast(
        sx2 - sx1, sy2 - sy1, sx - sx1, sy - sy1
    )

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
    cdef list _vertices = [_as_vec2(v) for v in vertices]
    cdef Py_ssize_t index
    cdef Vec2 p1, p2
    cdef double s = 0.0
    cdef double origin_x, origin_y
    cdef double x1 = 0.0, y1 = 0.0, x2, y2

    if len(_vertices) < 3:
        raise ValueError("At least 3 vertices required.")

    p1 = <Vec2> _vertices[0]
    p2 = <Vec2> _vertices[-1]

    # close polygon:
    if not v2_isclose(p1, p2, REL_TOL, ABS_TOL):
        _vertices.append(p1)

    # Translate all vertices by the first vertex to reduce the loss of
    # precision for polygons far from the origin:
    origin_x = p1.x
    origin_y = p1.y
    for index in range(1, len(_vertices)):
        p2 = <Vec2> _vertices[index]
        x2 = p2.x - origin_x
        y2 = p2.y - origin_y
        s += (x2 - x1) * (y2 + y1)
        x1 = x2
        y1 = y2
    return s > 0.0


def intersection_line_line_2d(
        line1: Sequence[Vec2],
        line2: Sequence[Vec2],
        bint virtual=True,
        double abs_tol=TOLERANCE) -> Optional[Vec2]:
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
    cdef object s1_obj, s2_obj, c1_obj, c2_obj
    cdef Vec2 s1, s2, c1, c2, res
    cdef double s1x, s1y, s2x, s2y, c1x, c1y, c2x, c2y
    cdef double dx1, dy1, dx2, dy2, den, us, uc
    cdef double lwr = 0.0, upr = 1.0

    s1_obj, s2_obj = line1
    c1_obj, c2_obj = line2
    s1 = _as_vec2(s1_obj)
    s2 = _as_vec2(s2_obj)
    c1 = _as_vec2(c1_obj)
    c2 = _as_vec2(c2_obj)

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

    if den == 0.0 or fabs(den) <= (
        abs_tol * hypot(dx1, dy1) * hypot(dx2, dy2)
    ):
        return None

    # den near zero is checked by if-statement above:
    with cython.cdivision(True):
        us = (dx2 * (s1y - c1y) - dy2 * (s1x - c1x)) / den

    res = Vec2(s1x + us * dx1, s1y + us * dy1)
    if virtual:
        return res

    # 0 = intersection point is the start point of the line
    # 1 = intersection point is the end point of the line
    # otherwise: linear interpolation
    if lwr <= us <= upr:  # intersection point is on the subject line
        with cython.cdivision(True):
            uc = (dx1 * (s1y - c1y) - dy1 * (s1x - c1x)) / den
        if lwr <= uc <= upr:  # intersection point is on the clipping line
            return res
    return None


cdef double _determinant(Vec3 v1, Vec3 v2, Vec3 v3):
    return v1.x * v2.y * v3.z + v1.y * v2.z * v3.x + \
           v1.z * v2.x * v3.y - v1.z * v2.y * v3.x - \
           v1.x * v2.z * v3.y - v1.y * v2.x * v3.z


def intersection_ray_ray_3d(
        ray1: Sequence[Vec3],
        ray2: Sequence[Vec3],
        double abs_tol=TOLERANCE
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
    cdef:
        Vec3 o2_o1
        double det1, det2
        Vec3 o1 = Vec3(ray1[0])
        Vec3 p1 = Vec3(ray1[1])
        Vec3 o2 = Vec3(ray2[0])
        Vec3 p2 = Vec3(ray2[1])
        Vec3 d1 = v3_normalize(v3_sub(p1, o1), 1.0)
        Vec3 d2 = v3_normalize(v3_sub(p2, o2), 1.0)
        Vec3 d1xd2 = v3_cross(d1, d2)
        double denominator = v3_magnitude_sqr(d1xd2)

    if denominator <= abs_tol:
        # ray1 is parallel to ray2
        return tuple()
    else:
        o2_o1 = v3_sub(o2, o1)
        det1 = _determinant(o2_o1, d2, d1xd2)
        det2 = _determinant(o2_o1, d1, d1xd2)
        with cython.cdivision(True):  # denominator check is already done
            p1 = v3_add(o1, v3_mul(d1, (det1 / denominator)))
            p2 = v3_add(o2, v3_mul(d2, (det2 / denominator)))

        if v3_isclose(p1, p2, REL_TOL, abs_tol):
            # ray1 and ray2 have an intersection point
            return p1,
        else:
            # ray1 and ray2 do not have an intersection point,
            # p1 and p2 are the points of closest approach on each ray
            return p1, p2


def arc_angle_span_deg(double start, double end) -> float:
    """Returns the counter-clockwise angle span from `start` to `end` in degrees.

    Returns the angle span in the range of [0, 360]. 360 is a full circle.
    Full circle handling is a special case, because normalization of angles
    which describe a full circle would return 0 if treated as regular angles.
    For example, (0, 360) → 360, (0, -360) → 360, and (180, -180) → 360.
    Input angles with the same value always return 0 by definition: (0, 0) → 0,
    (-180, -180) → 0, and (360, 360) → 0.

    """
    # Input values are equal, returns 0 by definition:
    if isclose(start, end, REL_TOL, DEG_ABS_TOL):
        return 0.0

    # Normalized start- and end angles are equal, but input values are
    # different, returns 360 by definition:
    start %= 360.0
    if isclose(start, end % 360.0, REL_TOL, DEG_ABS_TOL):
        return 360.0

    # Special treatment for end angle == 360 deg:
    if not isclose(end, 360.0, REL_TOL, DEG_ABS_TOL):
        end %= 360.0

    if end < start:
        end += 360.0
    return end - start


def arc_angle_span_rad(double start, double end) -> float:
    """Returns the counter-clockwise angle span from `start` to `end` in radians.

    Returns the angle span in the range of [0, 2π]. 2π is a full circle.
    Full circle handling is a special case, because normalization of angles
    which describe a full circle would return 0 if treated as regular angles.
    For example, (0, 2π) → 2π, (0, -2π) → 2π, and (π, -π) → 2π.
    Input angles with the same value always return 0 by definition: (0, 0) → 0,
    (-π, -π) → 0, and (2π, 2π) → 0.

    """
    # Input values are equal, returns 0 by definition:
    if isclose(start, end, REL_TOL, RAD_ABS_TOL):
        return 0.0

    # Normalized start- and end angles are equal, but input values are
    # different, returns 360 by definition:
    start %= M_TAU
    if isclose(start, end % M_TAU, REL_TOL, RAD_ABS_TOL):
        return M_TAU

    # Special treatment for end angle == 2π:
    if not isclose(end, M_TAU, REL_TOL, RAD_ABS_TOL):
        end %= M_TAU

    if end < start:
        end += M_TAU
    return end - start


cdef list _as_vec2_polygon(object polygon):
    cdef list vertices = []
    cdef object item
    cdef Vec2 point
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
        for row in array:
            vertices.append(Vec2(float(row[0]), float(row[1])))
        return vertices
    for item in polygon:
        point = _as_vec2(item)
        if not v2_is_finite(point):
            raise ValueError("vertices must have finite coordinates")
        vertices.append(point)
    return vertices


cdef double _as_tolerance(object value, str name):
    cdef double result
    if isinstance(value, (str, bytes, bytearray)):
        raise TypeError(
            f"{name} must be real number, not {type(value).__name__}"
        )
    try:
        result = float(value)
    except TypeError:
        raise TypeError(
            f"{name} must be real number, not {type(value).__name__}"
        ) from None
    except OverflowError:
        raise ValueError(
            f"{name} must be real number, not infinite value"
        ) from None
    if not isfinite(result):
        if result != result:
            raise ValueError(f"{name} must be real number, not NaN")
        raise ValueError(f"{name} must be real number, not infinite value")
    if result < 0.0:
        raise ValueError(f"{name} must be non-negative")
    return result


def is_convex_polygon_2d(
    polygon, *, strict=False, epsilon=1e-6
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
    cdef double tolerance = _as_tolerance(epsilon, "epsilon")
    cdef bint _strict = bool(strict)
    cdef list vertices = _as_vec2_polygon(polygon)
    cdef list filtered = []
    cdef Py_ssize_t index, size
    cdef Vec2 vertex, previous, prev_v, curr_v, next_v
    cdef double coordinate_scale = 0.0
    cdef double ox, oy, dx, dy
    cdef double ax, ay, px, py, cx, cy, nx, ny
    cdef double e1x, e1y, e2x, e2y, lengths, normalized
    cdef int global_sign = 0, current_sign
    cdef bint relative_ok = True

    size = len(vertices)
    if size < 3:
        return False
    previous = <Vec2> vertices[size - 1]
    for index in range(size):
        vertex = <Vec2> vertices[index]
        if hypot(vertex.x - previous.x, vertex.y - previous.y) > TOLERANCE:
            filtered.append(vertex)
        previous = vertex
    size = len(filtered)
    if size < 3:
        return False

    # Translate to relative coordinates before scaling to preserve precision
    # for polygons far from the origin. Fall back to absolute pre-scaling only
    # when subtraction from the origin overflows:
    prev_v = <Vec2> filtered[0]
    ox = prev_v.x
    oy = prev_v.y
    for index in range(size):
        vertex = <Vec2> filtered[index]
        dx = vertex.x - ox
        dy = vertex.y - oy
        if not (isfinite(dx) and isfinite(dy)):
            relative_ok = False
            break
        dx = fabs(dx)
        dy = fabs(dy)
        if dx > coordinate_scale:
            coordinate_scale = dx
        if dy > coordinate_scale:
            coordinate_scale = dy
    if not relative_ok:
        ox = 0.0
        oy = 0.0
        coordinate_scale = 0.0
        for index in range(size):
            vertex = <Vec2> filtered[index]
            ax = fabs(vertex.x)
            ay = fabs(vertex.y)
            if ax > coordinate_scale:
                coordinate_scale = ax
            if ay > coordinate_scale:
                coordinate_scale = ay
    if coordinate_scale == 0.0:
        return False

    prev_v = <Vec2> filtered[size - 1]
    curr_v = <Vec2> filtered[0]
    px = (prev_v.x - ox) / coordinate_scale
    py = (prev_v.y - oy) / coordinate_scale
    cx = (curr_v.x - ox) / coordinate_scale
    cy = (curr_v.y - oy) / coordinate_scale
    for index in range(size):
        if index + 1 < size:
            next_v = <Vec2> filtered[index + 1]
        else:
            next_v = <Vec2> filtered[0]
        nx = (next_v.x - ox) / coordinate_scale
        ny = (next_v.y - oy) / coordinate_scale
        e1x = cx - px
        e1y = cy - py
        e2x = nx - cx
        e2y = ny - cy
        lengths = hypot(e1x, e1y) * hypot(e2x, e2y)
        if lengths > 0.0:
            normalized = (e1x * e2y - e1y * e2x) / lengths
        else:
            normalized = 0.0
        if fabs(normalized) >= tolerance:
            if normalized != 0.0:
                current_sign = 1 if normalized > 0.0 else -1
                if global_sign == 0:
                    global_sign = current_sign
                elif global_sign != current_sign:
                    return False
        elif _strict:
            return False
        px = cx
        py = cy
        cx = nx
        cy = ny
    return global_sign != 0


def is_point_in_polygon_2d(
    point, polygon: list[Vec2], abs_tol=TOLERANCE
) -> int:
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
    cdef list source, vertices
    cdef Py_ssize_t size, i
    cdef bint inside = 0
    cdef Vec2 point_v, first, last_v, prev, cur
    cdef double x, y, x1, y1, x2, y2, tolerance

    if not isinstance(polygon, list):
        raise TypeError("polygon must be a list of Vec2 compatible objects")
    source = <list> polygon
    tolerance = _as_tolerance(abs_tol, "abs_tol")
    point_v = _as_vec2(point)
    if not v2_is_finite(point_v):
        raise ValueError("point must have finite coordinates")
    vertices = []
    for i in range(len(source)):
        cur = _as_vec2(source[i])
        if not v2_is_finite(cur):
            raise ValueError("polygon must have finite coordinates")
        vertices.append(cur)
    size = len(vertices)
    if size < 3:  # fewer than 3 vertices
        return -1
    first = <Vec2> vertices[0]
    last_v = <Vec2> vertices[size - 1]
    if fabs(last_v.x - first.x) <= tolerance and \
            fabs(last_v.y - first.y) <= tolerance:  # open polygon is required
        size -= 1
    if size < 3:
        return -1

    x = point_v.x
    y = point_v.y
    prev = <Vec2> vertices[size - 1]
    x1 = prev.x
    y1 = prev.y
    for i in range(size):
        cur = <Vec2> vertices[i]
        x2 = cur.x
        y2 = cur.y

        # is the point on the polygon boundary line?
        if _is_on_segment(x, y, x1, y1, x2, y2, tolerance):
            return 0  # on boundary line
        if ((y1 <= y < y2) or (y2 <= y < y1)) and \
                _ray_crosses_point(x, y, x1, y1, x2, y2):
            inside = not inside
        x1 = x2
        y1 = y2
    if inside:
        return 1  # inside polygon
    else:
        return -1  # outside polygon

cdef double WGS84_SEMI_MAJOR_AXIS = 6378137
# The eccentricity is derived from the GeoData axes a=6378137 and
# b=6356752.3142. It differs slightly from the official WGS84 eccentricity and
# is kept for compatibility with existing transformations.
cdef double WGS84_ELLIPSOID_ECCENTRIC = 0.08181919092890624
cdef double RADIANS = M_PI / 180.0
cdef double DEGREES = 180.0 / M_PI


def gps_to_world_mercator(double longitude, double latitude) -> tuple[float, float]:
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
    cdef double e_sin_lat, c, y, x
    if not isfinite(longitude) or not isfinite(latitude):
        raise ValueError("longitude and latitude must be finite")
    if latitude <= -90.0 or latitude >= 90.0:
        raise ValueError("latitude must be in the range (-90, 90)")

    longitude = longitude * RADIANS  # east
    latitude = latitude * RADIANS  # north
    e_sin_lat = sin(latitude) * WGS84_ELLIPSOID_ECCENTRIC
    c = pow(
        (1.0 - e_sin_lat) / (1.0 + e_sin_lat), WGS84_ELLIPSOID_ECCENTRIC / 2.0
    )  # 7-7 p.44
    y = WGS84_SEMI_MAJOR_AXIS * log(tan(M_PI_4 + latitude / 2.0) * c)  # 7-7 p.44
    x = WGS84_SEMI_MAJOR_AXIS * longitude
    if not isfinite(x) or not isfinite(y):
        raise ValueError("longitude is out of range")
    return x, y


def world_mercator_to_gps(double x, double y, double tol = 1e-6) -> tuple[float, float]:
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
    cdef double eccentric_2, exponent, t, e_sin_lat, latitude, latitude_prev, longitude
    cdef int _iteration
    if not isfinite(x) or not isfinite(y):
        raise ValueError("x and y must be finite")
    if not isfinite(tol) or tol <= 0.0:
        raise ValueError("tol must be a positive finite number")

    eccentric_2 = WGS84_ELLIPSOID_ECCENTRIC / 2.0
    exponent = -y / WGS84_SEMI_MAJOR_AXIS
    if exponent > MAX_EXPONENT:
        raise ValueError("y is out of range")
    t = exp(exponent)  # 7-10 p.44
    latitude_prev = M_PI_2 - 2.0 * atan(t)  # 7-11 p.45
    latitude = latitude_prev
    for _iteration in range(MAX_ITERATIONS):
        e_sin_lat = sin(latitude_prev) * WGS84_ELLIPSOID_ECCENTRIC
        latitude = M_PI_2 - 2.0 * atan(
            t * pow(((1.0 - e_sin_lat) / (1.0 + e_sin_lat)), eccentric_2)
        )  # 7-9 p.44
        if fabs(latitude - latitude_prev) <= tol:
            break
        latitude_prev = latitude
    else:
        raise ValueError("latitude iteration did not converge")

    longitude = x / WGS84_SEMI_MAJOR_AXIS * DEGREES  # 7-12 p.45
    latitude *= DEGREES
    if not (-90.0 < latitude < 90.0):
        raise ValueError("y is out of range")
    return longitude, latitude
