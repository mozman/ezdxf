# Copyright (c) 2020-2026, Manfred Moitzi
# License: MIT License
from __future__ import annotations
from typing import Sequence, Iterable, Optional, Iterator
from enum import IntEnum
import math
import numpy as np

from ezdxf.math import (
    Vec3,
    Vec2,
    Matrix44,
    X_AXIS,
    Y_AXIS,
    Z_AXIS,
    UVec,
)
from .typesafe import as_float, as_tolerance
from .typesafe_vectors import as_vec3, as_vec3_array, as_vec3_list


__all__ = [
    "is_planar_face",
    "subdivide_face",
    "subdivide_ngons",
    "Plane",
    "PlaneLocationState",
    "normal_vector_3p",
    "safe_normal_vector",
    "distance_point_line_3d",
    "intersection_line_line_3d",
    "intersection_ray_polygon_3d",
    "intersection_line_polygon_3d",
    "basic_transformation",
    "best_fit_normal",
    "BarycentricCoordinates",
    "linear_vertex_spacing",
    "has_matrix_3d_stretching",
    "spherical_envelope",
    "inscribe_circle_tangent_length",
    "bending_angle",
    "split_polygon_by_plane",
    "is_face_normal_pointing_outwards",
    "is_vertex_order_ccw_3d",
]
PI2 = math.pi / 2.0
_DEGENERATE_TRIANGLE_TOLERANCE = 1e-12
_COLLINEAR_DIRECTION_TOLERANCE = 1e-12
_NORMAL_DIRECTION_TOLERANCE = 1e-9
# Use NumPy algorithms only for arrays with at least this many rows.
_ARRAY_THRESHOLD = 64


def _array_to_vec3_list(array: np.ndarray) -> list[Vec3]:
    return [Vec3(float(x), float(y), float(z)) for x, y, z in array]


def _is_convex_face(vertices: Sequence[Vec3]) -> bool:
    from ezdxf.math import OCS
    from .construct2d import is_convex_polygon_2d

    try:
        normal = safe_normal_vector(vertices)
    except ZeroDivisionError:
        raise ValueError("cannot subdivide a degenerate face") from None
    ocs = OCS(normal)
    projected = [Vec2(point) for point in ocs.points_from_wcs(vertices)]
    return is_convex_polygon_2d(projected)


def is_planar_face(face: Sequence[UVec], abs_tol=1e-9) -> bool:
    """Return ``True`` if the sequence of vertices is a planar face.

    Args:
        face: sequence of vertices as :class:`Vec3` compatible objects
        abs_tol: absolute tolerance for normal vector comparisons

    Returns:
        ``True`` if the vertices are planar, otherwise ``False``

    Raises:
        TypeError: a vertex is not a point compatible object, or `abs_tol` is
            not a real number
        ValueError: a vertex has non-finite coordinates, or `abs_tol` is
            negative or non-finite

    """
    tolerance = as_tolerance(abs_tol)
    vertices = [as_vec3(vertex, "vertex") for vertex in face]
    if len(vertices) < 3:
        return False
    if len(vertices) == 3:
        return True
    first_normal = None
    for index in range(len(vertices) - 2):
        a, b, c = vertices[index : index + 3]
        try:
            normal = (b - a).cross(c - b).normalize()
        except ZeroDivisionError:  # colinear edge
            continue
        if first_normal is None:
            first_normal = normal
        elif not first_normal.isclose(normal, rel_tol=0.0, abs_tol=tolerance):
            return False
    return first_normal is not None


def _open_face(vertices: Sequence[Vec3]) -> Sequence[Vec3]:
    # The closing vertex of a closed face is not a corner of the face.
    # Keep a degenerate 3-item face (a, b, a) unchanged.
    if len(vertices) > 3 and vertices[0] == vertices[-1]:
        return vertices[:-1]
    return vertices


def subdivide_face(
    face: Sequence[UVec], quads: bool = True
) -> Iterator[Sequence[Vec3]]:
    """Subdivide a face by subdividing edges and adding a center vertex.

    A closed face, with the first vertex equal to the last vertex, gives the
    same result as the open face.

    Args:
        face: sequence of vertices as :class:`Vec3` compatible objects
        quads: create quad faces if ``True``, otherwise create triangles

    Yields:
        Subdivided faces as tuples of :class:`Vec3` objects

    Raises:
        TypeError: a vertex is not a point compatible object
        ValueError: fewer than 3 vertices are provided or a vertex has
            non-finite coordinates

    """
    vertices = _open_face([as_vec3(vertex, "vertex") for vertex in face])
    len_face: int = len(vertices)
    if len_face < 3:
        raise ValueError("3 or more vertices required.")

    mid_pos = Vec3.sum(vertices) / len_face
    subdiv_location: list[Vec3] = [
        vertices[i].lerp(vertices[(i + 1) % len_face]) for i in range(len_face)
    ]

    for index, vertex in enumerate(vertices):
        if quads:
            yield vertex, subdiv_location[index], mid_pos, subdiv_location[index - 1]
        else:
            yield subdiv_location[index - 1], vertex, mid_pos
            yield vertex, subdiv_location[index], mid_pos


def subdivide_ngons(
    faces: Iterable[Sequence[UVec]],
    max_vertex_count=4,
) -> Iterator[Sequence[Vec3]]:
    """Subdivide ngons into triangles.

    Convex ngons are subdivided by adding a center vertex. Concave ngons are
    triangulated by the earcut algorithm without adding a center vertex.

    A closed face, with the first vertex equal to the last vertex, gives the
    same result as the open face.

    Args:
        faces: iterable of faces as sequences of :class:`Vec3` compatible
            objects
        max_vertex_count: subdivide only ngons with more vertices, must be
            greater than or equal to 3

    Yields:
        Faces as tuples of :class:`Vec3` objects

    Raises:
        TypeError: a vertex is not a point compatible object, or
            `max_vertex_count` cannot be compared to an integer
        ValueError: a vertex has non-finite coordinates,
            `max_vertex_count` is less than 3, or a face with more than
            `max_vertex_count` vertices is degenerate

    """
    if max_vertex_count < 3:
        raise ValueError("max_vertex_count must be >= 3")
    for face in faces:
        vertices = _open_face(tuple(as_vec3(vertex, "vertex") for vertex in face))
        if len(vertices) <= max_vertex_count:
            yield vertices
        elif _is_convex_face(vertices):
            mid_pos = Vec3.sum(vertices) / len(vertices)
            for index, vertex in enumerate(vertices):
                yield vertices[index - 1], vertex, mid_pos
        else:
            from ezdxf.math.triangulation import mapbox_earcut_3d

            yield from mapbox_earcut_3d(vertices)


def normal_vector_3p(a: UVec, b: UVec, c: UVec) -> Vec3:
    """Return the normal vector for 3 points.

    The normal vector is the normalized cross product :code:`(b - a) x (c - a)`.

    Args:
        a: first point as :class:`Vec3` compatible object
        b: second point as :class:`Vec3` compatible object
        c: third point as :class:`Vec3` compatible object

    Returns:
        Unit normal vector as :class:`Vec3` object

    Raises:
        TypeError: an input is not a point compatible object
        ValueError: an input has non-finite coordinates
        ZeroDivisionError: the points are collinear or coincident

    """
    a = as_vec3(a, "a")
    b = as_vec3(b, "b")
    c = as_vec3(c, "c")
    return (b - a).cross(c - a).normalize()


def safe_normal_vector(vertices: Sequence[UVec]) -> Vec3:
    """Return the normal vector for a face or polygon defined by 3 or more
    vertices.

    The function uses the first three vertices as a fast path. It uses
    :func:`best_fit_normal` if the first three vertices are collinear or
    coincident.

    Args:
        vertices: sequence of 3 or more vertices as :class:`Vec3` compatible
            objects

    Returns:
        Unit normal vector as :class:`Vec3` object

    Raises:
        TypeError: a vertex is not a point compatible object
        ValueError: fewer than 3 vertices are provided or a vertex has
            non-finite coordinates
        ZeroDivisionError: no valid normal vector can be calculated

    """
    _vertices = [as_vec3(vertex, "vertex") for vertex in vertices]
    if len(_vertices) < 3:
        raise ValueError("3 or more vertices required")
    a, b, c, *_ = _vertices
    try:  # fast path
        return (b - a).cross(c - a).normalize()
    except ZeroDivisionError:  # safe path, can still raise ZeroDivisionError
        return best_fit_normal(_vertices)


def _accumulate_best_fit_normal(
    relative: list[tuple[float, float, float]],
) -> Vec3:
    coordinate_scale = max(
        max(abs(rel[0]), abs(rel[1]), abs(rel[2])) for rel in relative
    )
    prev_x = 0.0
    prev_y = 0.0
    prev_z = 0.0
    nx = 0.0
    ny = 0.0
    nz = 0.0
    for rx, ry, rz in relative[1:]:
        if coordinate_scale > 0.0:
            x = rx / coordinate_scale
            y = ry / coordinate_scale
            z = rz / coordinate_scale
        else:
            x = 0.0
            y = 0.0
            z = 0.0
        nx += (prev_z + z) * (prev_y - y)
        ny += (prev_x + x) * (prev_z - z)
        nz += (prev_y + y) * (prev_x - x)
        prev_x = x
        prev_y = y
        prev_z = z
    if not (math.isfinite(nx) and math.isfinite(ny) and math.isfinite(nz)):
        raise ValueError("vertices produce a non-finite normal vector")
    return Vec3(nx, ny, nz).normalize()


def _best_fit_normal_scaled_vec3(vertices: list[Vec3]) -> Vec3:
    coordinate_scale = max(
        max(abs(point.x), abs(point.y), abs(point.z)) for point in vertices
    )
    if coordinate_scale == 0.0:
        relative = [(0.0, 0.0, 0.0)] * len(vertices)
    else:
        origin = vertices[0]
        ox = origin.x / coordinate_scale
        oy = origin.y / coordinate_scale
        oz = origin.z / coordinate_scale
        relative = [
            (
                point.x / coordinate_scale - ox,
                point.y / coordinate_scale - oy,
                point.z / coordinate_scale - oz,
            )
            for point in vertices
        ]
    return _accumulate_best_fit_normal(relative)


def _best_fit_normal_vec3(vertices: list[Vec3]) -> Vec3:
    origin = vertices[0]
    if origin != vertices[-1]:
        vertices.append(origin)  # close polygon
    relative: list[tuple[float, float, float]] = []
    for point in vertices:
        x = point.x - origin.x
        y = point.y - origin.y
        z = point.z - origin.z
        if not (math.isfinite(x) and math.isfinite(y) and math.isfinite(z)):
            return _best_fit_normal_scaled_vec3(vertices)
        relative.append((x, y, z))
    return _accumulate_best_fit_normal(relative)


def _best_fit_normal_array(points: np.ndarray) -> Vec3:
    if not np.array_equal(points[0], points[-1]):
        points = np.vstack((points, points[:1]))  # close polygon
    max_abs = float(np.max(np.abs(points)))
    if max_abs > 0.0 and not math.isfinite(max_abs * 2.0):
        scaled = points / max_abs
        relative = scaled - scaled[0]
    else:
        relative = points - points[0]
    coordinate_scale = float(np.max(np.abs(relative)))
    if coordinate_scale > 0.0:
        relative = relative / coordinate_scale
    prev = relative[:-1]
    curr = relative[1:]
    nx = float(np.sum((prev[:, 2] + curr[:, 2]) * (prev[:, 1] - curr[:, 1])))
    ny = float(np.sum((prev[:, 0] + curr[:, 0]) * (prev[:, 2] - curr[:, 2])))
    nz = float(np.sum((prev[:, 1] + curr[:, 1]) * (prev[:, 0] - curr[:, 0])))
    if not (math.isfinite(nx) and math.isfinite(ny) and math.isfinite(nz)):
        raise ValueError("vertices produce a non-finite normal vector")
    return Vec3(nx, ny, nz).normalize()


def best_fit_normal(vertices: Iterable[UVec]) -> Vec3:
    """Return the "best fit" normal vector for a plane defined by three or more
    vertices.

    The function tolerates imperfect plane vertices. It is a safe function to
    detect the extrusion vector of flat arbitrary polygons.

    Args:
        vertices: iterable of vertices as :class:`Vec3` compatible objects

    Returns:
        Unit normal vector as :class:`Vec3` object

    Raises:
        TypeError: a vertex is not a point compatible object, or a NumPy array
            does not contain real numbers
        ValueError: fewer than 3 vertices are provided, a vertex has
            non-finite coordinates, or the vertices produce a non-finite
            normal vector
        ZeroDivisionError: the vertices are collinear or coincident

    """
    # Source: https://gamemath.com/book/geomprims.html#plane_best_fit (9.5.3)
    if isinstance(vertices, np.ndarray):
        points_array = as_vec3_array(vertices)
        if len(points_array) < 3:
            raise ValueError("3 or more vertices required")
        if len(points_array) >= _ARRAY_THRESHOLD:
            return _best_fit_normal_array(points_array)
        points = _array_to_vec3_list(points_array)
    else:
        points = as_vec3_list(vertices)
        if len(points) < 3:
            raise ValueError("3 or more vertices required")
    return _best_fit_normal_vec3(points)


def distance_point_line_3d(point: UVec, start: UVec, end: UVec) -> float:
    """Return the normal distance from `point` to a 3D line.

    Args:
        point: point to test as :class:`Vec3` compatible object
        start: start point of the 3D line as :class:`Vec3` compatible object
        end: end point of the 3D line as :class:`Vec3` compatible object

    Returns:
        Normal distance from `point` to the line as float

    Raises:
        TypeError: an input is not a point compatible object
        ValueError: an input has non-finite coordinates
        ZeroDivisionError: the line has zero length

    """
    point = as_vec3(point, "point")
    start = as_vec3(start, "start")
    end = as_vec3(end, "end")
    line = end - start
    length = line.magnitude
    if length == 0.0:
        raise ZeroDivisionError("Not a line.")
    return (point - start).cross(line).magnitude / length


def intersection_line_line_3d(
    line1: Sequence[UVec],
    line2: Sequence[UVec],
    virtual: bool = True,
    abs_tol: float = 1e-10,
) -> Optional[Vec3]:
    """Return the intersection point of two 3D lines.

    Args:
        line1: first line as tuple of two points as :class:`Vec3` objects
        line2: second line as tuple of two points as :class:`Vec3` objects
        virtual: ``True`` returns any intersection point, ``False`` returns
            only real intersection points
        abs_tol: absolute tolerance for comparisons

    Returns:
        Intersection point as :class:`Vec3` object or ``None`` if the lines do
        not intersect

    Raises:
        TypeError: an input is not point compatible, or `abs_tol` is not a
            real number
        ValueError: an input has non-finite coordinates, a line has not
            exactly two points, or `abs_tol` is negative or non-finite
        ZeroDivisionError: a line has zero length

    """
    from ezdxf.math import intersection_ray_ray_3d, BoundingBox

    tolerance = as_tolerance(abs_tol)
    line1 = tuple(line1)
    line2 = tuple(line2)
    if len(line1) != 2:
        raise ValueError("line1 must have exactly 2 points")
    if len(line2) != 2:
        raise ValueError("line2 must have exactly 2 points")
    line1 = tuple(as_vec3(point, "point") for point in line1)
    line2 = tuple(as_vec3(point, "point") for point in line2)
    res = intersection_ray_ray_3d(line1, line2, tolerance)
    if len(res) != 1:
        return None

    point = res[0]
    if virtual:
        return point
    if BoundingBox(line1).inside(point) and BoundingBox(line2).inside(point):
        return point
    return None


def basic_transformation(
    move: UVec = (0, 0, 0),
    scale: UVec = (1, 1, 1),
    z_rotation: float = 0,
) -> Matrix44:
    """Return a combined transformation matrix for translation, scaling and
    rotation about the z-axis.

    The multiplication order is scaling, rotation, then translation.

    Args:
        move: translation vector as :class:`Vec3` compatible object
        scale: x-, y- and z-axis scaling as :class:`Vec3` compatible object,
            for example ``(2, 2, 1)``
        z_rotation: rotation angle about the z-axis in radians

    Returns:
        Combined :class:`Matrix44` transformation matrix

    Raises:
        TypeError: `move` or `scale` is not a point compatible object, or
            `z_rotation` is not a real number
        ValueError: an input has non-finite coordinates, or `z_rotation` is
            non-finite

    """
    move_vec = as_vec3(move, "move")
    sx, sy, sz = as_vec3(scale, "scale")
    rotation = as_float(z_rotation, "z_rotation")
    m = Matrix44.scale(sx, sy, sz)
    if rotation != 0.0:
        m *= Matrix44.z_rotate(rotation)
    if not move_vec.is_null:
        m *= Matrix44.translate(move_vec.x, move_vec.y, move_vec.z)
    return m


PLANE_EPSILON = 1e-9


class PlaneLocationState(IntEnum):
    COPLANAR = 0  # all the vertices are within the plane
    FRONT = 1  # all the vertices are in front of the plane
    BACK = 2  # all the vertices are at the back of the plane
    SPANNING = 3  # some vertices are in front, some in the back


class Plane:
    """Construction tool for 3D planes.

    The plane is defined by a unit normal vector and the perpendicular
    distance from the origin. The constructor normalizes non-null normal
    vectors.

    Args:
        normal: normal vector as :class:`Vec3` compatible object, must not be
            null
        distance: perpendicular distance of the plane from the origin

    Raises:
        TypeError: `normal` is not a point compatible object, or `distance` is
            not a real number
        ValueError: `normal` is null or has non-finite coordinates, or
            `distance` is non-finite

    """

    __slots__ = ("_normal", "_distance_from_origin")

    def __init__(self, normal: UVec, distance: float):
        n = as_vec3(normal, "normal")
        if n.magnitude == 0.0:
            raise ValueError("invalid plane normal")
        unit_normal = n.normalize()
        if not unit_normal.is_finite:
            raise ValueError("invalid plane normal")
        self._normal = unit_normal
        # the (perpendicular) distance of the plane from (0, 0, 0)
        self._distance_from_origin = as_float(distance, "distance")

    @property
    def normal(self) -> Vec3:
        """Unit normal vector of the plane."""
        return self._normal

    @property
    def distance_from_origin(self) -> float:
        """The perpendicular distance of the plane from the origin (0, 0, 0)."""
        return self._distance_from_origin

    @property
    def vector(self) -> Vec3:
        """Return the point on the plane closest to the origin."""
        return self._normal * self._distance_from_origin

    @classmethod
    def from_3p(cls, a: UVec, b: UVec, c: UVec) -> "Plane":
        """Return a new plane from 3 points in space.

        Args:
            a: first point as :class:`Vec3` compatible object
            b: second point as :class:`Vec3` compatible object
            c: third point as :class:`Vec3` compatible object

        Returns:
            New :class:`Plane` object

        Raises:
            TypeError: a point is not a point compatible object
            ValueError: a point has non-finite coordinates, or the points are
                collinear or coincident

        """
        a = as_vec3(a, "a")
        b = as_vec3(b, "b")
        c = as_vec3(c, "c")
        cross = (b - a).cross(c - a)
        if cross.magnitude == 0.0:
            raise ValueError("undefined plane: colinear vertices")
        if not cross.is_finite:
            raise ValueError("undefined plane: non-finite normal vector")
        n = cross.normalize()
        return cls(n, n.dot(a))

    @classmethod
    def from_vector(cls, vector: UVec) -> "Plane":
        """Return a new plane from the given location vector.

        Args:
            vector: location vector as :class:`Vec3` compatible object

        Returns:
            New :class:`Plane` object

        Raises:
            TypeError: `vector` is not a point compatible object
            ValueError: `vector` has non-finite coordinates, or is a null
                vector

        """
        v = as_vec3(vector, "vector")
        length = v.magnitude
        if length == 0.0:
            raise ValueError("invalid NULL vector")
        return cls(v.normalize(), length)

    def __copy__(self) -> "Plane":
        """Return a copy of the plane."""
        return self.__class__(self._normal, self._distance_from_origin)

    copy = __copy__

    def __repr__(self):
        return f"Plane({repr(self._normal)}, {self._distance_from_origin})"

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, Plane):
            return NotImplemented
        return self.vector == other.vector

    def signed_distance_to(self, v: UVec) -> float:
        """Return the signed distance of vertex `v` to the plane.

        A positive distance places `v` in front of the plane in the direction
        of the normal vector. A negative distance places `v` behind the plane
        in the opposite direction.

        Args:
            v: vertex as :class:`Vec3` compatible object

        Returns:
            Signed distance from `v` to the plane as float

        Raises:
            TypeError: `v` is not a point compatible object
            ValueError: `v` has non-finite coordinates

        """
        vertex = as_vec3(v, "vertex")
        return self._normal.dot(vertex) - self._distance_from_origin

    def distance_to(self, v: UVec) -> float:
        """Return the absolute distance of vertex `v` to the plane.

        Args:
            v: vertex as :class:`Vec3` compatible object

        Returns:
            Absolute distance from `v` to the plane as float

        Raises:
            TypeError: `v` is not a point compatible object
            ValueError: `v` has non-finite coordinates

        """
        return math.fabs(self.signed_distance_to(v))

    def is_coplanar_vertex(self, v: UVec, abs_tol=1e-9) -> bool:
        """Return ``True`` if vertex `v` is coplanar with the plane.

        Args:
            v: vertex as :class:`Vec3` compatible object
            abs_tol: absolute tolerance for the distance to the plane

        Returns:
            ``True`` if the distance from `v` to the plane is less than
            `abs_tol`, otherwise ``False``

        Raises:
            TypeError: `v` is not a point compatible object, or `abs_tol` is
                not a real number
            ValueError: `v` has non-finite coordinates, or `abs_tol` is
                negative or non-finite

        """
        tolerance = as_tolerance(abs_tol)
        return self.distance_to(v) < tolerance

    def is_coplanar_plane(self, p: "Plane", abs_tol=1e-9) -> bool:
        """Return ``True`` if plane `p` is coplanar with the plane.

        Coplanar planes have parallel normal vectors and equal signed
        distances from the origin. Parallel planes with different distances
        from the origin are not coplanar.

        Args:
            p: plane to test
            abs_tol: absolute tolerance for normal and distance comparisons

        Returns:
            ``True`` if plane `p` is coplanar with the plane, otherwise
            ``False``

        Raises:
            TypeError: `p` is not a :class:`Plane` object, or `abs_tol` is not
                a real number
            ValueError: `abs_tol` is negative or non-finite

        """
        if not isinstance(p, Plane):
            raise TypeError("p must be a Plane object")
        tolerance = as_tolerance(abs_tol)
        same_direction = self._normal.isclose(p._normal, rel_tol=0.0, abs_tol=tolerance)
        if same_direction:
            return math.isclose(
                self._distance_from_origin,
                p._distance_from_origin,
                rel_tol=0.0,
                abs_tol=tolerance,
            )
        opposite_direction = self._normal.isclose(
            -p._normal, rel_tol=0.0, abs_tol=tolerance
        )
        if opposite_direction:
            return math.isclose(
                self._distance_from_origin,
                -p._distance_from_origin,
                rel_tol=0.0,
                abs_tol=tolerance,
            )
        return False

    def intersect_line(
        self, start: UVec, end: UVec, *, coplanar=True, abs_tol=PLANE_EPSILON
    ) -> Optional[Vec3]:
        """Return the intersection point of the 3D line from `start` to `end`
        and the plane.

        Args:
            start: start point of the line as :class:`Vec3` compatible object
            end: end point of the line as :class:`Vec3` compatible object
            coplanar: accept coplanar start or end points as intersection
                points if ``True``
            abs_tol: absolute tolerance for the plane location test

        Returns:
            Intersection point as :class:`Vec3` object or ``None`` if the line
            does not intersect the plane

        Raises:
            TypeError: a point is not a point compatible object, or `abs_tol`
                is not a real number
            ValueError: a point has non-finite coordinates, or `abs_tol` is
                negative or non-finite

        """
        start = as_vec3(start, "start")
        end = as_vec3(end, "end")
        tolerance = as_tolerance(abs_tol)
        state0 = self.vertex_location_state(start, tolerance)
        state1 = self.vertex_location_state(end, tolerance)
        if state0 is state1:
            return None
        if not coplanar and (
            state0 is PlaneLocationState.COPLANAR
            or state1 is PlaneLocationState.COPLANAR
        ):
            return None
        n = self._normal
        denominator = n.dot(end - start)
        if denominator == 0.0:
            return None
        weight = (self._distance_from_origin - n.dot(start)) / denominator
        return start.lerp(end, weight)

    def intersect_ray(self, origin: UVec, direction: UVec) -> Optional[Vec3]:
        """Return the intersection point of the infinite 3D ray defined by
        `origin` and `direction` and the plane.

        A coplanar ray does not intersect the plane.

        Args:
            origin: origin point of the ray as :class:`Vec3` compatible object
            direction: direction vector of the ray as :class:`Vec3` compatible
                object

        Returns:
            Intersection point as :class:`Vec3` object or ``None`` if the ray
            does not intersect the plane

        Raises:
            TypeError: an input is not a point compatible object
            ValueError: an input has non-finite coordinates

        """
        origin = as_vec3(origin, "origin")
        direction = as_vec3(direction, "direction")
        n = self._normal
        denominator = n.dot(direction)
        if denominator == 0.0:
            return None
        weight = (self._distance_from_origin - n.dot(origin)) / denominator
        return origin + (direction * weight)

    def vertex_location_state(
        self, vertex: UVec, abs_tol=PLANE_EPSILON
    ) -> PlaneLocationState:
        """Return the location state of `vertex` relative to the plane.

        Args:
            vertex: vertex as :class:`Vec3` compatible object
            abs_tol: absolute tolerance for the plane location test

        Returns:
            :class:`PlaneLocationState` value of the vertex

        Raises:
            TypeError: `vertex` is not a point compatible object, or `abs_tol`
                is not a real number
            ValueError: `vertex` has non-finite coordinates, or `abs_tol` is
                negative or non-finite

        """
        vertex = as_vec3(vertex, "vertex")
        tolerance = as_tolerance(abs_tol)
        distance = self._normal.dot(vertex) - self._distance_from_origin
        if distance < -tolerance:
            return PlaneLocationState.BACK
        elif distance > tolerance:
            return PlaneLocationState.FRONT
        else:
            return PlaneLocationState.COPLANAR


def split_polygon_by_plane(
    polygon: Iterable[UVec],
    plane: Plane,
    *,
    coplanar=True,
    abs_tol=PLANE_EPSILON,
) -> tuple[Sequence[Vec3], Sequence[Vec3]]:
    """Split a convex polygon by the given plane.

    Args:
        polygon: iterable of 3 or more vertices as :class:`Vec3` compatible
            objects
        plane: :class:`Plane` object
        coplanar: include coplanar polygons if ``True``
        abs_tol: absolute tolerance for the plane location test

    Returns:
        Tuple of front and back vertices as ``(front, back)`` sequences of
        :class:`Vec3` objects

    Raises:
        TypeError: `plane` is not a :class:`Plane` object, a vertex is not a
            point compatible object, or `abs_tol` is not a real number
        ValueError: fewer than 3 vertices are provided, a vertex has non-finite
            coordinates, or `abs_tol` is negative or non-finite

    """
    if not isinstance(plane, Plane):
        raise TypeError("plane must be a Plane object")
    tolerance = as_tolerance(abs_tol)
    vertices = [as_vec3(vertex, "vertex") for vertex in polygon]
    if len(vertices) < 3:
        raise ValueError("3 or more vertices required")
    polygon_type = PlaneLocationState.COPLANAR
    vertex_types: list[PlaneLocationState] = []
    front_vertices: list[Vec3] = []
    back_vertices: list[Vec3] = []
    w = plane.distance_from_origin
    normal = plane.normal

    # Classify each point as well as the entire polygon into one of four classes:
    # COPLANAR, FRONT, BACK, SPANNING = FRONT + BACK
    for vertex in vertices:
        vertex_type = plane.vertex_location_state(vertex, tolerance)
        polygon_type |= vertex_type  # type: ignore
        vertex_types.append(vertex_type)

    # Put the polygon in the correct list, splitting it when necessary.
    if polygon_type == PlaneLocationState.COPLANAR:
        if coplanar:
            polygon_normal = best_fit_normal(vertices)
            if normal.dot(polygon_normal) > 0:
                front_vertices = vertices
            else:
                back_vertices = vertices
    elif polygon_type == PlaneLocationState.FRONT:
        front_vertices = vertices
    elif polygon_type == PlaneLocationState.BACK:
        back_vertices = vertices
    elif polygon_type == PlaneLocationState.SPANNING:
        len_vertices = len(vertices)
        for index in range(len_vertices):
            next_index = (index + 1) % len_vertices
            vertex_type = vertex_types[index]
            next_vertex_type = vertex_types[next_index]
            vertex = vertices[index]
            next_vertex = vertices[next_index]
            if vertex_type != PlaneLocationState.BACK:  # FRONT or COPLANAR
                front_vertices.append(vertex)
            if vertex_type != PlaneLocationState.FRONT:  # BACK or COPLANAR
                back_vertices.append(vertex)
            if (vertex_type | next_vertex_type) == PlaneLocationState.SPANNING:
                interpolation_weight = (w - normal.dot(vertex)) / normal.dot(
                    next_vertex - vertex
                )
                plane_intersection_point = vertex.lerp(
                    next_vertex, interpolation_weight
                )
                front_vertices.append(plane_intersection_point)
                back_vertices.append(plane_intersection_point)
        if len(front_vertices) < 3:
            front_vertices = []
        if len(back_vertices) < 3:
            back_vertices = []
    return tuple(front_vertices), tuple(back_vertices)


def _polygon_plane(
    polygon: Iterable[UVec],
) -> Optional[tuple[list[Vec3], Vec3, Plane]]:
    vertices = [as_vec3(vertex, "vertex") for vertex in polygon]
    if len(vertices) < 3:
        raise ValueError("3 or more vertices required")
    try:
        normal = safe_normal_vector(vertices)
    except ZeroDivisionError:
        return None
    return vertices, normal, Plane(normal, normal.dot(vertices[0]))


def intersection_line_polygon_3d(
    start: UVec,
    end: UVec,
    polygon: Iterable[UVec],
    *,
    coplanar=True,
    boundary=True,
    abs_tol=PLANE_EPSILON,
) -> Optional[Vec3]:
    """Return the intersection point of the 3D line from `start` to `end` and
    the given polygon.

    Args:
        start: start point of the 3D line as :class:`Vec3` compatible object
        end: end point of the 3D line as :class:`Vec3` compatible object
        polygon: 3D polygon as iterable of :class:`Vec3` compatible objects
        coplanar: accept a coplanar start or end point as intersection point
            if ``True``
        boundary: accept an intersection point on the polygon boundary line if
            ``True``
        abs_tol: absolute tolerance for comparisons

    Returns:
        Intersection point as :class:`Vec3` object or ``None`` if there is no
        intersection

    Raises:
        TypeError: an input is not point compatible, or `abs_tol` is not a
            real number
        ValueError: an input has non-finite coordinates, fewer than 3 polygon
            vertices are provided, or `abs_tol` is negative or non-finite

    """
    start = as_vec3(start, "start")
    end = as_vec3(end, "end")
    tolerance = as_tolerance(abs_tol)
    prepared = _polygon_plane(polygon)
    if prepared is None:
        return None
    vertices, normal, plane = prepared
    ip = plane.intersect_line(start, end, coplanar=coplanar, abs_tol=tolerance)
    if ip is None:
        return None
    return _is_intersection_point_inside_3d_polygon(
        ip, vertices, normal, boundary, tolerance
    )


def intersection_ray_polygon_3d(
    origin: UVec,
    direction: UVec,
    polygon: Iterable[UVec],
    *,
    boundary=True,
    abs_tol=PLANE_EPSILON,
) -> Optional[Vec3]:
    """Return the intersection point of the infinite 3D ray defined by `origin`
    and `direction` and the given polygon.

    Args:
        origin: origin point of the 3D ray as :class:`Vec3` compatible object
        direction: direction vector of the 3D ray as :class:`Vec3` compatible
            object
        polygon: 3D polygon as iterable of :class:`Vec3` compatible objects
        boundary: accept an intersection point on the polygon boundary line if
            ``True``
        abs_tol: absolute tolerance for comparisons

    Returns:
        Intersection point as :class:`Vec3` object or ``None`` if there is no
        intersection

    Raises:
        TypeError: an input is not point compatible, or `abs_tol` is not a
            real number
        ValueError: an input has non-finite coordinates, fewer than 3 polygon
            vertices are provided, or `abs_tol` is negative or non-finite

    """
    origin = as_vec3(origin, "origin")
    direction = as_vec3(direction, "direction")
    tolerance = as_tolerance(abs_tol)
    prepared = _polygon_plane(polygon)
    if prepared is None:
        return None
    vertices, normal, plane = prepared
    ip = plane.intersect_ray(origin, direction)
    if ip is None:
        return None
    return _is_intersection_point_inside_3d_polygon(
        ip, vertices, normal, boundary, tolerance
    )


def _is_intersection_point_inside_3d_polygon(
    ip: Vec3, vertices: list[Vec3], normal: Vec3, boundary: bool, abs_tol: float
):
    from ezdxf.math import is_point_in_polygon_2d, OCS

    ocs = OCS(normal)
    ocs_vertices = Vec2.list(ocs.points_from_wcs(vertices))
    state = is_point_in_polygon_2d(
        Vec2(ocs.from_wcs(ip)), ocs_vertices, abs_tol=abs_tol
    )
    if state > 0 or (boundary and state == 0):
        return ip
    return None


class BarycentricCoordinates:
    """Barycentric coordinate calculation.

    The arguments `a`, `b` and `c` are the cartesian coordinates of an arbitrary
    triangle in 3D space. The barycentric coordinates (b1, b2, b3) define the
    linear combination of `a`, `b` and `c` to represent the point `p`::

        p = a * b1 + b * b2 + c * b3

    This implementation returns the barycentric coordinates of the normal
    projection of `p` onto the plane defined by (a, b, c).

    These barycentric coordinates have some useful properties:

    - if all barycentric coordinates (b1, b2, b3) are in the range [0, 1], then
      the point `p` is inside the triangle (a, b, c)
    - if one of the coordinates is negative, the point `p` is outside the
      triangle
    - the sum of b1, b2 and b3 is always 1
    - the center of "mass" has the barycentric coordinates (1/3, 1/3, 1/3) =
      (a + b + c)/3

    Args:
        a: first triangle vertex as :class:`Vec3` compatible object
        b: second triangle vertex as :class:`Vec3` compatible object
        c: third triangle vertex as :class:`Vec3` compatible object

    Raises:
        TypeError: a vertex is not a point compatible object
        ValueError: a vertex has non-finite coordinates, or the triangle is
            degenerate

    """

    # Source: https://gamemath.com/book/geomprims.html#triangle_barycentric_space

    def __init__(self, a: UVec, b: UVec, c: UVec):
        self.a = as_vec3(a, "a")
        self.b = as_vec3(b, "b")
        self.c = as_vec3(c, "c")
        self._e1 = self.c - self.b
        self._e2 = self.a - self.c
        self._e3 = self.b - self.a
        e1xe2 = self._e1.cross(self._e2)
        magnitude = e1xe2.magnitude
        scale = self._e1.magnitude * self._e2.magnitude
        if (
            not math.isfinite(magnitude)
            or magnitude <= _DEGENERATE_TRIANGLE_TOLERANCE * scale
        ):
            raise ValueError("invalid triangle")
        self._n = e1xe2.normalize()
        self._denom = e1xe2.dot(self._n)

    def from_cartesian(self, p: UVec) -> Vec3:
        """Return the barycentric coordinates of the cartesian point `p`.

        Args:
            p: point as :class:`Vec3` compatible object

        Returns:
            Barycentric coordinates as :class:`Vec3` object

        Raises:
            TypeError: `p` is not a point compatible object
            ValueError: `p` has non-finite coordinates

        """
        p = as_vec3(p, "p")
        n = self._n
        denom = self._denom
        d1 = p - self.a
        d2 = p - self.b
        d3 = p - self.c
        b1 = self._e1.cross(d3).dot(n) / denom
        b2 = self._e2.cross(d1).dot(n) / denom
        b3 = self._e3.cross(d2).dot(n) / denom
        return Vec3(b1, b2, b3)

    def to_cartesian(self, b: UVec) -> Vec3:
        """Return the cartesian point of the barycentric coordinates `b`.

        Args:
            b: barycentric coordinates as :class:`Vec3` compatible object

        Returns:
            Cartesian point as :class:`Vec3` object

        Raises:
            TypeError: `b` is not a point compatible object
            ValueError: `b` has non-finite coordinates

        """
        b1, b2, b3 = as_vec3(b, "b").xyz
        return self.a * b1 + self.b * b2 + self.c * b3


def linear_vertex_spacing(start: UVec, end: UVec, count: int) -> list[Vec3]:
    """Return `count` evenly spaced vertices from `start` to `end`.

    Args:
        start: start point as :class:`Vec3` compatible object
        end: end point as :class:`Vec3` compatible object
        count: number of vertices

    Returns:
        List of `count` :class:`Vec3` objects. Counts less than or equal to 2
        return the start and end point. If start equals end, the function
        returns `count` copies of the start point.

    Raises:
        TypeError: `start` or `end` is not a point compatible object
        ValueError: `start` or `end` has non-finite coordinates

    """
    start = as_vec3(start, "start")
    end = as_vec3(end, "end")
    if count <= 2:
        return [start, end]
    distance = end - start
    if distance.is_null:
        return [start] * count
    return (
        [start]
        + [start.lerp(end, index / (count - 1)) for index in range(1, count - 1)]
        + [end]
    )


def has_matrix_3d_stretching(m: Matrix44) -> bool:
    """Return ``True`` if matrix `m` performs a non-uniform xyz-scaling.

    Uniform scaling is not stretching in this context. The function does not
    check if the target coordinate system is a Cartesian coordinate system.
    Use the :attr:`~ezdxf.math.Matrix44.is_cartesian` property of
    :class:`~ezdxf.math.Matrix44` for that check.

    Args:
        m: transformation matrix

    Returns:
        ``True`` if the matrix stretches along at least one axis, otherwise
        ``False``

    Raises:
        ValueError: the transformed axis directions are not finite

    """
    directions = (
        m.transform_direction(X_AXIS),
        m.transform_direction(Y_AXIS),
        m.transform_direction(Z_AXIS),
    )
    if not all(direction.is_finite for direction in directions):
        raise ValueError("matrix transformation produces non-finite directions")
    ux, uy, uz = directions
    ux_mag_sqr = ux.magnitude_square
    uy_mag_sqr = uy.magnitude_square
    uz_mag_sqr = uz.magnitude_square

    def is_different(a: float, b: float) -> bool:
        return not math.isclose(a, b, rel_tol=1e-9, abs_tol=0.0)

    return (
        is_different(ux_mag_sqr, uy_mag_sqr)
        or is_different(ux_mag_sqr, uz_mag_sqr)
        or is_different(uy_mag_sqr, uz_mag_sqr)
    )


def _spherical_envelope_vec3(vertices: list[Vec3]) -> tuple[Vec3, float]:
    count = float(len(vertices))
    sx = 0.0
    sy = 0.0
    sz = 0.0
    for point in vertices:
        sx += point.x
        sy += point.y
        sz += point.z
    cx = sx / count
    cy = sy / count
    cz = sz / count
    if not (math.isfinite(cx) and math.isfinite(cy) and math.isfinite(cz)):
        coordinate_scale = max(
            max(abs(point.x), abs(point.y), abs(point.z)) for point in vertices
        )
        if coordinate_scale == 0.0:
            cx = 0.0
            cy = 0.0
            cz = 0.0
        else:
            sx = 0.0
            sy = 0.0
            sz = 0.0
            for point in vertices:
                sx += point.x / coordinate_scale
                sy += point.y / coordinate_scale
                sz += point.z / coordinate_scale
            cx = coordinate_scale * (sx / count)
            cy = coordinate_scale * (sy / count)
            cz = coordinate_scale * (sz / count)
    if not (math.isfinite(cx) and math.isfinite(cy) and math.isfinite(cz)):
        raise ValueError("points produce a non-finite centroid")

    coordinate_scale = max(
        max(abs(point.x), abs(point.y), abs(point.z)) for point in vertices
    )
    coordinate_scale = max(coordinate_scale, abs(cx), abs(cy), abs(cz))
    if coordinate_scale == 0.0:
        return Vec3(cx, cy, cz), 0.0
    scaled_cx = cx / coordinate_scale
    scaled_cy = cy / coordinate_scale
    scaled_cz = cz / coordinate_scale
    max_sq = 0.0
    for point in vertices:
        dx = point.x / coordinate_scale - scaled_cx
        dy = point.y / coordinate_scale - scaled_cy
        dz = point.z / coordinate_scale - scaled_cz
        dist_sq = dx * dx + dy * dy + dz * dz
        if dist_sq > max_sq:
            max_sq = dist_sq
    radius = coordinate_scale * math.sqrt(max_sq)
    if not math.isfinite(radius):
        raise ValueError("points produce a non-finite radius")
    return Vec3(cx, cy, cz), radius


def _spherical_envelope_array(vertices: np.ndarray) -> tuple[Vec3, float]:
    with np.errstate(over="ignore", invalid="ignore"):
        centroid_array = np.mean(vertices, axis=0)
    if not np.isfinite(centroid_array).all():
        coordinate_scale = float(np.max(np.abs(vertices)))
        if coordinate_scale == 0.0:
            centroid_array = np.zeros(3, dtype=np.float64)
        else:
            with np.errstate(over="ignore", invalid="ignore"):
                centroid_array = coordinate_scale * np.mean(
                    vertices / coordinate_scale, axis=0
                )
    if not np.isfinite(centroid_array).all():
        raise ValueError("points produce a non-finite centroid")
    cx = float(centroid_array[0])
    cy = float(centroid_array[1])
    cz = float(centroid_array[2])
    coordinate_scale = max(float(np.max(np.abs(vertices))), abs(cx), abs(cy), abs(cz))
    if coordinate_scale == 0.0:
        return Vec3(cx, cy, cz), 0.0
    scaled = vertices / coordinate_scale
    delta = scaled - np.array(
        (cx / coordinate_scale, cy / coordinate_scale, cz / coordinate_scale),
        dtype=np.float64,
    )
    max_sq = float(np.max(np.sum(delta * delta, axis=1)))
    radius = coordinate_scale * math.sqrt(max_sq)
    if not math.isfinite(radius):
        raise ValueError("points produce a non-finite radius")
    return Vec3(cx, cy, cz), radius


def spherical_envelope(points: Sequence[UVec]) -> tuple[Vec3, float]:
    """Calculate the spherical envelope for the given points.

    Args:
        points: sequence of one or more points as :class:`Vec3` compatible
            objects

    Returns:
        Tuple of the centroid (a.k.a. geometric center) as :class:`Vec3` object
        and the radius of the enclosing sphere as float

    Raises:
        TypeError: a point is not a point compatible object, or a NumPy array
            does not contain real numbers
        ValueError: no points are provided, a point has non-finite
            coordinates, a NumPy array has an invalid shape, or the result is
            not finite

    .. note::

        The result does not represent the minimal bounding sphere!

    """
    if isinstance(points, np.ndarray):
        array = as_vec3_array(points, "points")
        if len(array) == 0:
            raise ValueError("at least one point required")
        if len(array) >= _ARRAY_THRESHOLD:
            return _spherical_envelope_array(array)
        vertices = _array_to_vec3_list(array)
    else:
        vertices = as_vec3_list(points, "points")
        if len(vertices) == 0:
            raise ValueError("at least one point required")
    return _spherical_envelope_vec3(vertices)


def inscribe_circle_tangent_length(dir1: UVec, dir2: UVec, radius: float) -> float:
    """Return the tangent length of an inscribed circle of the given `radius`.

    The directions `dir1` and `dir2` define two intersection tangents. The
    tangent length is the distance from the intersection point of the tangents
    to the touching point on the inscribed circle.

    Args:
        dir1: first direction as :class:`Vec3` compatible object
        dir2: second direction as :class:`Vec3` compatible object
        radius: radius of the inscribed circle

    Returns:
        Tangent length as non-negative float

    Raises:
        TypeError: a direction is not a point compatible object, or `radius` is
            not a real number
        ValueError: a direction or `radius` is non-finite
        ZeroDivisionError: a direction vector is null

    """
    d1 = as_vec3(dir1, "dir1")
    d2 = as_vec3(dir2, "dir2")
    r = as_float(radius, "radius")
    alpha = d1.angle_between(d2)
    beta = PI2 - (alpha / 2.0)
    if math.isclose(abs(beta), PI2):
        return 0.0
    return abs(math.tan(beta) * r)


def bending_angle(dir1: UVec, dir2: UVec, normal: UVec = Z_AXIS) -> float:
    """Return the bending angle from `dir1` to `dir2` in radians.

    The normal vector detects the bending orientation. An angle greater than 0
    bends to the left and an angle less than 0 bends to the right. The function
    normalizes the direction and normal vectors.

    Args:
        dir1: first direction as :class:`Vec3` compatible object
        dir2: second direction as :class:`Vec3` compatible object
        normal: bending normal as :class:`Vec3` compatible object

    Returns:
        Bending angle in radians as float

    Raises:
        TypeError: an input is not a point compatible object
        ValueError: an input has non-finite coordinates, a direction or the
            normal is null, or the normal is not parallel to the cross product
            of the directions

    """
    d1 = as_vec3(dir1, "dir1")
    d2 = as_vec3(dir2, "dir2")
    n = as_vec3(normal, "normal")
    if d1.magnitude == 0.0 or d2.magnitude == 0.0:
        raise ValueError("invalid direction vector")
    if n.magnitude == 0.0:
        raise ValueError("invalid normal vector")
    angle = d1.angle_between(d2)
    cross = d1.normalize().cross(d2.normalize())
    cross_magnitude = cross.magnitude
    if cross_magnitude <= _COLLINEAR_DIRECTION_TOLERANCE:
        return angle
    cross_unit = cross / cross_magnitude
    normal_unit = n.normalize()
    if cross_unit.isclose(
        normal_unit, rel_tol=0.0, abs_tol=_NORMAL_DIRECTION_TOLERANCE
    ):
        return angle
    if cross_unit.isclose(
        -normal_unit, rel_tol=0.0, abs_tol=_NORMAL_DIRECTION_TOLERANCE
    ):
        return -angle
    raise ValueError("invalid normal vector")


def any_vertex_inside_face(vertices: Sequence[Vec3]) -> Vec3:
    """Return a vertex inside the given face."""
    # Triangulation is for concave shapes important!
    from ezdxf.math.triangulation import mapbox_earcut_3d

    it = mapbox_earcut_3d(vertices)
    return Vec3.sum(next(it)) / 3.0


def front_faces_intersect_face_normal(
    faces: Sequence[Sequence[UVec]],
    face: Sequence[UVec],
    *,
    abs_tol=PLANE_EPSILON,
) -> int:
    """Return the count of intersections of the normal vector of `face` with
    `faces` in front of `face`.

    A counter-clockwise vertex order is assumed.

    Args:
        faces: sequence of faces as sequences of :class:`Vec3` compatible
            objects; faces with fewer than 3 vertices are ignored
        face: reference face as sequence of :class:`Vec3` compatible objects
        abs_tol: absolute tolerance for distance and intersection comparisons

    Returns:
        Count of unique intersection points as int

    Raises:
        TypeError: an input is not point compatible, or `abs_tol` is not a
            real number
        ValueError: an input has non-finite coordinates, fewer than 3 vertices
            are provided for the reference `face`, or `abs_tol` is negative or
            non-finite

    """
    tolerance = as_tolerance(abs_tol)
    face_vertices = [as_vec3(vertex, "vertex") for vertex in face]

    def is_face_in_front_of_detector(vertices: Sequence[Vec3]) -> bool:
        if len(vertices) < 3:
            return False
        return any(
            detector_plane.signed_distance_to(vertex) > tolerance for vertex in vertices
        )

    # face-normal for counter-clockwise vertex order
    face_normal = safe_normal_vector(face_vertices)
    origin = any_vertex_inside_face(face_vertices)
    detector_plane = Plane(face_normal, face_normal.dot(origin))

    # collect all faces with at least one vertex in front of the detection plane
    front_faces = (f for f in faces if is_face_in_front_of_detector(f))

    # The detector face is excluded by the
    # is_face_in_front_of_detector() function!

    intersection_points: list[Vec3] = []
    for other_face in front_faces:
        ip = intersection_ray_polygon_3d(
            origin, face_normal, other_face, boundary=True, abs_tol=tolerance
        )
        if ip is None:
            continue
        if detector_plane.signed_distance_to(ip) > tolerance:
            # Only count unique intersection points, the ip can lie on an
            # edge (2 ips) or even a corner vertex (3 or more ips).
            if not any(
                ip.isclose(point, rel_tol=0.0, abs_tol=tolerance)
                for point in intersection_points
            ):
                intersection_points.append(ip)
    return len(intersection_points)


def is_face_normal_pointing_outwards(
    faces: Sequence[Sequence[UVec]],
    face: Sequence[UVec],
    *,
    abs_tol=PLANE_EPSILON,
) -> bool:
    """Return ``True`` if the face normal of `face` of a closed surface points
    outwards.

    A counter-clockwise vertex order is assumed. For faces with clockwise
    vertex order the result is inverted and ``False`` means pointing outwards.
    The function does not check if `faces` form a closed surface.

    Args:
        faces: sequence of faces as sequences of :class:`Vec3` compatible
            objects; faces with fewer than 3 vertices are ignored
        face: reference face as sequence of :class:`Vec3` compatible objects
        abs_tol: absolute tolerance for distance and intersection comparisons

    Returns:
        ``True`` if the face normal points outwards, otherwise ``False``

    Raises:
        TypeError: an input is not point compatible, or `abs_tol` is not a
            real number
        ValueError: an input has non-finite coordinates, fewer than 3 vertices
            are provided for the reference `face`, or `abs_tol` is negative or
            non-finite

    """
    tolerance = as_tolerance(abs_tol)
    return front_faces_intersect_face_normal(faces, face, abs_tol=tolerance) % 2 == 0


def _signed_area_vec3_scaled(points: list[Vec3], i0: int, i1: int) -> float:
    coordinate_scale = max(max(abs(point[i0]), abs(point[i1])) for point in points)
    if coordinate_scale == 0.0:
        return 0.0
    ox = points[0][i0] / coordinate_scale
    oy = points[0][i1] / coordinate_scale
    x1 = 0.0
    y1 = 0.0
    area2 = 0.0
    for index in range(1, len(points)):
        point = points[index]
        x2 = point[i0] / coordinate_scale - ox
        y2 = point[i1] / coordinate_scale - oy
        area2 += x1 * y2 - y1 * x2
        x1 = x2
        y1 = y2
    return area2


def _signed_area_vec3(points: list[Vec3], i0: int, i1: int) -> float:
    origin = points[0]
    ox = origin[i0]
    oy = origin[i1]
    coordinate_scale = 0.0
    for point in points:
        dx = point[i0] - ox
        dy = point[i1] - oy
        if not (math.isfinite(dx) and math.isfinite(dy)):
            return _signed_area_vec3_scaled(points, i0, i1)
        adx = abs(dx)
        ady = abs(dy)
        if adx > coordinate_scale:
            coordinate_scale = adx
        if ady > coordinate_scale:
            coordinate_scale = ady
    if coordinate_scale == 0.0:
        return 0.0
    x1 = 0.0
    y1 = 0.0
    area2 = 0.0
    for index in range(1, len(points)):
        point = points[index]
        x2 = (point[i0] - ox) / coordinate_scale
        y2 = (point[i1] - oy) / coordinate_scale
        area2 += x1 * y2 - y1 * x2
        x1 = x2
        y1 = y2
    return area2


def _signed_area_array(polygon: np.ndarray, i0: int, i1: int) -> float:
    origin = polygon[0]
    max_abs = max(
        float(np.max(np.abs(polygon[:, i0]))),
        float(np.max(np.abs(polygon[:, i1]))),
    )
    if max_abs > 0.0 and not math.isfinite(max_abs * 2.0):
        scaled_x = polygon[:, i0] / max_abs
        scaled_y = polygon[:, i1] / max_abs
        x = scaled_x - scaled_x[0]
        y = scaled_y - scaled_y[0]
    else:
        x = polygon[:, i0] - origin[i0]
        y = polygon[:, i1] - origin[i1]
    coordinate_scale = max(float(np.max(np.abs(x))), float(np.max(np.abs(y))))
    if coordinate_scale == 0.0:
        return 0.0
    x = x / coordinate_scale
    y = y / coordinate_scale
    return float(np.dot(x[:-1], y[1:]) - np.dot(y[:-1], x[1:]))


def is_vertex_order_ccw_3d(vertices: Iterable[UVec], normal: UVec) -> bool:
    """Return ``True`` if the given 3D vertices have a counter-clockwise order
    around the given normal vector.

    The function works for convex and concave shapes. It does not check if all
    vertices are located in a flat plane or if the normal vector is
    perpendicular to the shape. The result can be incorrect in these cases.

    Args:
        vertices: corner vertices of a flat shape as :class:`Vec3` compatible
            objects
        normal: normal vector of the shape as :class:`Vec3` compatible object

    Returns:
        ``True`` if the vertex order is counter-clockwise around `normal`,
        otherwise ``False``

    Raises:
        TypeError: an input is not point compatible
        ValueError: an input has non-finite coordinates, fewer than 3 vertices
            are provided, or `normal` is a null vector

    """
    polygon_array: np.ndarray | None = None
    if isinstance(vertices, np.ndarray):
        polygon_array = as_vec3_array(vertices)
        if len(polygon_array) < 3:
            raise ValueError("3 or more vertices required")
        normal = as_vec3(normal, "normal")
        if normal.magnitude == 0.0:
            raise ValueError("invalid normal vector")
        if len(polygon_array) < _ARRAY_THRESHOLD:
            points = _array_to_vec3_list(polygon_array)
            polygon_array = None
        else:
            points = []
    else:
        points = as_vec3_list(vertices)
        if len(points) < 3:
            raise ValueError("3 or more vertices required")
        normal = as_vec3(normal, "normal")
        if normal.magnitude == 0.0:
            raise ValueError("invalid normal vector")

    # The polygon is maybe concave, direct cross-product checks between
    # adjacent edges are unreliable. Instead, use a projected signed area method.
    # Find dominant axis:
    abs_axis = abs(normal.x), abs(normal.y), abs(normal.z)
    dom = abs_axis.index(max(abs_axis))
    if dom == 0:  # dominant X, use YZ plane
        i0, i1 = 1, 2
    elif dom == 1:  # dominant Y, use ZX plane
        i0, i1 = 2, 0
    else:  # dominant Z, use XY plane
        i0, i1 = 0, 1

    if polygon_array is not None:
        signed_area = _signed_area_array(polygon_array, i0, i1)
    else:
        signed_area = _signed_area_vec3(points, i0, i1)
    ccw = signed_area > 0.0
    dom_axis = normal[dom]
    return dom_axis > 0.0 if ccw else dom_axis < 0.0
