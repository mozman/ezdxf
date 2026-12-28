# Copyright (c) 2021-2026, Manfred Moitzi
# License: MIT License
from __future__ import annotations
from typing import (
    Any,
    Dict,
    Iterable,
    Iterator,
    Sequence,
    Tuple,
)
import abc
import bisect
import math
from typing_extensions import Protocol, TypeAlias

from ezdxf.math import (
    Vec2,
    Vec3,
    UVec,
    intersection_line_line_2d,
    intersection_line_line_3d,
    ABS_TOL,
    REL_TOL,
)
from ezdxf.math.typesafe import as_float, as_int, as_tolerance
from ezdxf.math.typesafe_vectors import as_vec2_list, as_vec3_list

__all__ = [
    "ConstructionPolyline",
    "ApproxParamT",
    "intersect_polylines_2d",
    "intersect_polylines_3d",
]

_BBox: TypeAlias = Tuple[float, float, float, float, float, float]
_BBoxCache: TypeAlias = Dict[Tuple[int, int, int], _BBox]


def _span_of_vertices(vertices: Sequence[Vec3]) -> float:
    if not vertices:
        return 0.0
    iterator = iter(vertices)
    first = next(iterator)
    xmin = xmax = first.x
    ymin = ymax = first.y
    zmin = zmax = first.z
    for vertex in iterator:
        if vertex.x < xmin:
            xmin = vertex.x
        elif vertex.x > xmax:
            xmax = vertex.x
        if vertex.y < ymin:
            ymin = vertex.y
        elif vertex.y > ymax:
            ymax = vertex.y
        if vertex.z < zmin:
            zmin = vertex.z
        elif vertex.z > zmax:
            zmax = vertex.z
    return math.hypot(xmax - xmin, ymax - ymin, zmax - zmin)


def _points_close(
    first: UVec,
    second: UVec,
    *,
    rel_tol: float,
    abs_tol: float,
    scale: float,
) -> bool:
    return Vec3(first).distance(second) <= abs_tol + rel_tol * scale


def _distances(vertices: Iterable[Vec3]) -> list[float]:
    # Distance from start vertex of the polyline to the vertex.
    current_station: float = 0.0
    compensation: float = 0.0
    distances: list[float] = []
    prev_vertex: Vec3 | None = None
    for vertex in vertices:
        if prev_vertex is None:
            distances.append(0.0)
        else:
            segment_length = (vertex - prev_vertex).magnitude
            y = segment_length - compensation
            t = current_station + y
            compensation = (t - current_station) - y
            current_station = t
            distances.append(current_station)
        prev_vertex = vertex
    return distances


class ConstructionPolyline(Sequence):
    """Construction tool for 3D polylines.

    The tool measures, interpolates and divides polylines and objects that
    can be approximated by vertices. The polyline is immutable and supports the
    :class:`Sequence` interface.

    The tolerance arguments use local geometry. Relative tolerance scales with
    the polyline span for closure checks and with the total length for station
    snapping.

    Args:
        vertices: iterable of polyline vertices
        close: ``True`` closes the polyline by adding the first vertex when the
            last vertex is not within tolerance
        rel_tol: relative tolerance for comparisons
        abs_tol: absolute tolerance for comparisons

    Raises:
        TypeError: if a vertex is not a point compatible object, or `rel_tol`
            or `abs_tol` is not a real number
        ValueError: if a vertex has non-finite coordinates, a tolerance is
            negative or non-finite, or the calculated polyline length is not
            finite

    Example to measure or divide a SPLINE entity::

        import ezdxf
        from ezdxf.math import ConstructionPolyline

        doc = ezdxf.readfile("your.dxf")
        msp = doc.modelspace()
        spline = msp.query("SPLINE").first
        if spline is not None:
            polyline = ConstructionPolyline(spline.flattening(0.01))
            print(f"Entity {spline} has an approximated length of {polyline.length}")
            # get dividing points with a distance of 1.0 drawing unit to each other
            points = list(polyline.divide_by_length(1.0))

    """

    def __init__(
        self,
        vertices: Iterable[UVec],
        close: bool = False,
        *,
        rel_tol: float = REL_TOL,
        abs_tol: float = ABS_TOL,
    ):
        self._rel_tol = as_tolerance(rel_tol, "rel_tol")
        self._abs_tol = as_tolerance(abs_tol, "abs_tol")
        v3list: list[Vec3] = as_vec3_list(vertices, "vertices")
        self._vertices: list[Vec3] = v3list
        self._span = _span_of_vertices(v3list)
        if close and len(v3list) > 2:
            if not _points_close(
                v3list[0],
                v3list[-1],
                rel_tol=self._rel_tol,
                abs_tol=self._abs_tol,
                scale=self._span,
            ):
                v3list.append(v3list[0])

        self._distances: list[float] = _distances(v3list)
        if self._distances and not math.isfinite(self._distances[-1]):
            raise ValueError("polyline length must be finite")

    def __len__(self) -> int:
        """len(self)"""
        return len(self._vertices)

    def __iter__(self) -> Iterator[Vec3]:
        """iter(self)"""
        return iter(self._vertices)

    def __getitem__(self, item):
        """Return a vertex or a polyline slice.

        Args:
            item: vertex index or slice

        Returns:
            :class:`Vec3` vertex for an integer index, or a new
            :class:`ConstructionPolyline` for a slice

        Raises:
            TypeError: if `item` is not an integer or slice
            IndexError: if the index is out of range

        """
        if isinstance(item, slice):
            return self.__class__(
                self._vertices[item], rel_tol=self._rel_tol, abs_tol=self._abs_tol
            )
        return self._vertices[as_int(item, "index")]

    @property
    def length(self) -> float:
        """Returns the overall length of the polyline."""
        if self._distances:
            return self._distances[-1]
        return 0.0

    @property
    def _abs_tolerance(self) -> float:
        return self._abs_tol

    @property
    def is_closed(self) -> bool:
        """Returns ``True`` if the polyline is closed.

        The first vertex and the last vertex are compared by their distance
        relative to the polyline span.
        """
        if len(self._vertices) > 2:
            return _points_close(
                self._vertices[0],
                self._vertices[-1],
                rel_tol=self._rel_tol,
                abs_tol=self._abs_tol,
                scale=self._span,
            )
        return False

    def data(self, index: int) -> tuple[float, float, Vec3]:
        """Returns the tuple (distance from start, distance from previous vertex,
        vertex). All distances are measured along the polyline.

        Args:
            index: vertex index, negative indices count from the end

        Returns:
            tuple of distance from start, distance from previous vertex and
            vertex

        Raises:
            TypeError: if `index` is not an integer
            ValueError: if the polyline is empty
            IndexError: if `index` is out of range

        """
        vertices = self._vertices
        if not vertices:
            raise ValueError("empty polyline")
        index = as_int(index, "index")
        if index < 0:
            index += len(vertices)
        if index < 0 or index >= len(vertices):
            raise IndexError("polyline data index out of range")
        distances = self._distances

        if index == 0:
            return 0.0, 0.0, vertices[0]
        prev_distance = distances[index - 1]
        current_distance = distances[index]
        vertex = vertices[index]
        return current_distance, current_distance - prev_distance, vertex

    def index_at(self, distance: float) -> int:
        """Returns the data index of the exact or next data entry for the given
        `distance`. Returns the index of the last entry if `distance` is
        greater than :attr:`length`.

        Args:
            distance: distance from the start of the polyline

        Returns:
            data index

        Raises:
            TypeError: if `distance` is not a real number
            ValueError: if `distance` is not finite

        """
        distance = as_float(distance, "distance")
        if distance <= 0.0:
            return 0
        if distance >= self.length:
            return max(0, len(self) - 1)
        return self._index_at(distance)

    def _index_at(self, distance: float) -> int:
        # fast method without any checks
        return bisect.bisect_left(self._distances, distance)

    def vertex_at(self, distance: float) -> Vec3:
        """Returns the interpolated vertex at the given `distance` from the
        start of the polyline.

        Args:
            distance: distance from the start of the polyline

        Returns:
            interpolated vertex as :class:`Vec3` object

        Raises:
            TypeError: if `distance` is not a real number
            ValueError: if `distance` is not finite, out of range, or the
                polyline has fewer than two vertices

        """
        distance = as_float(distance, "distance")
        if distance < 0.0 or distance > self.length:
            raise ValueError("distance out of range")
        if len(self._vertices) < 2:
            raise ValueError("not enough vertices for interpolation")
        return self._vertex_at(distance)

    def _vertex_at(self, distance: float) -> Vec3:
        # fast method without any checks
        vertices = self._vertices
        distances = self._distances
        index1 = self._index_at(distance)
        if index1 <= 0:
            return vertices[0]
        if index1 >= len(vertices):
            return vertices[-1]
        index0 = index1 - 1
        distance1 = distances[index1]
        distance0 = distances[index0]
        # bisect_left() returns the first entry greater than or equal to the
        # distance, so distance0 is smaller than distance1 for normalized
        # stations. Keep the guard for coincident stations.
        if distance0 == distance1:
            return vertices[index1]

        factor = (distance - distance0) / (distance1 - distance0)
        if factor <= 0.0:
            return vertices[index0]
        if factor >= 1.0:
            return vertices[index1]
        return vertices[index0].lerp(vertices[index1], factor=factor)

    def divide(self, count: int) -> Iterator[Vec3]:
        """Returns `count` interpolated vertices along the polyline.

        Argument `count` must be greater than or equal to 2 and the start
        vertex and end vertex are always included. The method validates `count`
        before it returns the iterator.

        Args:
            count: number of vertices to return

        Returns:
            iterator of interpolated vertices

        Raises:
            TypeError: if `count` is not an integer
            ValueError: if `count` is less than 2, or the polyline has fewer
                than two vertices

        """
        count = as_int(count, "count")
        if count < 2:
            raise ValueError(f"invalid count: {count}")
        if len(self._vertices) < 2:
            raise ValueError("not enough vertices for interpolation")
        return self._divide(count)

    def _divide(self, count: int) -> Iterator[Vec3]:
        length = self.length
        step = length / (count - 1)
        vertex_at = self._vertex_at
        for index in range(count - 1):
            yield vertex_at(step * index)
        yield self._vertices[-1]

    def divide_by_length(
        self, length: float, force_last: bool = False
    ) -> Iterator[Vec3]:
        """Returns vertices at intervals of `length` along the polyline.

        If a step falls within the relative tolerance `rel_tol` of the total
        length, it snaps to the end vertex even when `force_last` is ``False``.
        Set `force_last` to ``True`` to include the end vertex even if the last
        interval is shorter than `length`. The method validates its arguments
        before it returns the iterator.

        Args:
            length: distance between the returned vertices
            force_last: ``True`` appends the end vertex for a short final
                interval

        Returns:
            iterator of interpolated vertices

        Raises:
            TypeError: if `length` is not a real number
            ValueError: if `length` is not positive or finite, or the polyline
                has fewer than two vertices

        """
        length = as_float(length, "length")
        if length <= 0.0:
            raise ValueError(f"invalid length: {length}")
        if len(self._vertices) < 2:
            raise ValueError("not enough vertices for interpolation")
        return self._divide_by_length(length, force_last)

    def _divide_by_length(self, length: float, force_last: bool) -> Iterator[Vec3]:
        total_length: float = self.length
        vertex_at = self._vertex_at
        last_station = 0.0
        yield self._vertices[0]
        index = 1
        while True:
            distance = index * length
            if math.isclose(
                distance, total_length, rel_tol=self._rel_tol, abs_tol=self._abs_tol
            ):
                yield self._vertices[-1]
                return
            if not distance < total_length:
                break
            last_station = distance
            yield vertex_at(distance)
            index += 1

        # A loop can reach the same point at different stations.
        if force_last and not math.isclose(
            total_length - last_station, 0.0, abs_tol=self._abs_tol
        ):
            yield self._vertices[-1]


class SupportsPointMethod(Protocol):
    def point(self, t: float) -> UVec: ...


class ApproxParamT:
    """Approximation tool for parametrized curves.

    The tool approximates the parameter `t` for a given distance from the
    start of the curve and the distance for a given parameter `t` from the
    start of the curve.

    These approximations can be applied to all parametrized curves that provide
    a :meth:`point` method, like :class:`Bezier4P`, :class:`Bezier3P` and
    :class:`BSpline`.

    The approximation is based on equally spaced parameters from 0 to `max_t`
    for a given segment count. The :meth:`flattening` method cannot be used for
    the curve approximation because the flattening process does not log the
    required parameter `t`.

    Args:
        curve: curve object that provides a callable :meth:`point` method
        max_t: maximum parameter value, must be finite and greater than 0
        segments: count of approximation segments, must be an integer greater
            than or equal to 1

    Raises:
        TypeError: if `curve` has no callable point method, or `segments` is
            not an integer
        ValueError: if `max_t` is not finite or not greater than 0, or
            `segments` is less than 1

    """

    def __init__(
        self,
        curve: SupportsPointMethod,
        *,
        max_t: float = 1.0,
        segments: int = 100,
    ):
        max_t = as_float(max_t, "max_t")
        if max_t <= 0.0:
            raise ValueError("max_t must be greater than 0")
        segment_count = as_int(segments, "segments")
        if segment_count < 1:
            raise ValueError("segments must be >= 1")
        if not callable(getattr(curve, "point", None)):
            raise TypeError("curve must provide a callable point() method")

        self._max_t = max_t
        self._step = max_t / segment_count
        point = curve.point
        points = [point(self._step * index) for index in range(segment_count)]
        points.append(point(max_t))
        self._polyline = ConstructionPolyline(points)

    @property
    def max_t(self) -> float:
        return self._max_t

    @property
    def polyline(self) -> ConstructionPolyline:
        return self._polyline

    def param_t(self, distance: float) -> float:
        """Approximate parameter `t` for the given `distance` from the start of
        the curve.

        Args:
            distance: distance from the start of the curve

        Returns:
            approximate parameter `t`

        Raises:
            TypeError: if `distance` is not a real number
            ValueError: if `distance` is not finite

        """
        distance = as_float(distance, "distance")
        poly = self._polyline
        if distance <= 0.0:
            return 0.0
        if distance >= poly.length:
            return self._max_t

        t_step = self._step
        i = poly.index_at(distance)
        station, d0, _ = poly.data(i)
        t = t_step * i  # t for station
        if d0 > poly._abs_tolerance:
            t -= t_step * (station - distance) / d0
        return min(self._max_t, t)

    def distance(self, t: float) -> float:
        """Approximate the distance from the start of the curve to the point
        `t` on the curve.

        Args:
            t: curve parameter

        Returns:
            approximate distance from the start of the curve

        Raises:
            TypeError: if `t` is not a real number
            ValueError: if `t` is not finite

        """
        t = as_float(t, "t")
        if t <= 0.0:
            return 0.0
        poly = self._polyline
        if t >= self._max_t:
            return poly.length

        step = self._step
        index = min(int(t / step) + 1, len(poly) - 1)
        station, d0, _ = poly.data(index)
        result = station - d0 * (step * index - t) / step
        return min(poly.length, max(0.0, result))


def intersect_polylines_2d(
    p1: Sequence[Vec2],
    p2: Sequence[Vec2],
    *,
    rel_tol: float = REL_TOL,
    abs_tol: float = ABS_TOL,
) -> list[Vec2]:
    """Returns the intersection points for two polylines as list of :class:`Vec2`
    objects. The list is empty if no intersection points exist.

    The function does not return self intersection points of `p1` or `p2`.
    Duplicate intersection points are removed from the result list, but the
    list does not have a particular order. Call :code:`result.sort()` to
    introduce an order.

    The function validates both polylines before calculation. Relative
    tolerance scales with local geometry: `rel_tol` uses the longer segment of
    a segment pair for endpoint tests and duplicate removal. `abs_tol` is the
    absolute minimum tolerance for endpoint tests and bounding box overlap. It
    also classifies near-parallel line segments.

    Args:
        p1: first polyline as sequence of :class:`Vec2` objects
        p2: second polyline as sequence of :class:`Vec2` objects
        rel_tol: relative tolerance for comparisons
        abs_tol: absolute tolerance for comparisons

    Returns:
        list of intersection points as :class:`Vec2` objects

    Raises:
        TypeError: if a point is not a point compatible object, or a tolerance
            is not a real number
        ValueError: if a point has non-finite coordinates, or a tolerance is
            negative or non-finite

    """
    intersect = _PolylineIntersection2d(p1, p2, rel_tol=rel_tol, abs_tol=abs_tol)
    intersect.execute()
    return intersect.intersections


def intersect_polylines_3d(
    p1: Sequence[Vec3],
    p2: Sequence[Vec3],
    *,
    rel_tol: float = REL_TOL,
    abs_tol: float = ABS_TOL,
) -> list[Vec3]:
    """Returns the intersection points for two polylines as list of :class:`Vec3`
    objects. The list is empty if no intersection points exist.

    The function does not return self intersection points of `p1` or `p2`.
    Duplicate intersection points are removed from the result list, but the
    list does not have a particular order. Call :code:`result.sort()` to
    introduce an order. The function skips zero-length segments.

    The function validates both polylines before calculation. Relative
    tolerance scales with local geometry: `rel_tol` uses the longer segment of
    a segment pair for endpoint tests and duplicate removal. `abs_tol` is the
    absolute minimum tolerance for endpoint tests and bounding box overlap. It
    also classifies near-parallel and skew line segments.

    Args:
        p1: first polyline as sequence of :class:`Vec3` objects
        p2: second polyline as sequence of :class:`Vec3` objects
        rel_tol: relative tolerance for comparisons
        abs_tol: absolute tolerance for comparisons

    Returns:
        list of intersection points as :class:`Vec3` objects

    Raises:
        TypeError: if a point is not a point compatible object, or a tolerance
            is not a real number
        ValueError: if a point has non-finite coordinates, or a tolerance is
            negative or non-finite

    """
    intersect = _PolylineIntersection3d(p1, p2, rel_tol=rel_tol, abs_tol=abs_tol)
    intersect.execute()
    return intersect.intersections


def _point_segment_distance(point: Any, start: Any, end: Any) -> float:
    segment = end - start
    length_sq = segment.dot(segment)
    offset = point - start
    if length_sq == 0.0:
        return offset.magnitude
    factor = offset.dot(segment) / length_sq
    if factor <= 0.0:
        return offset.magnitude
    if factor >= 1.0:
        return point.distance(end)
    return (offset - segment * factor).magnitude


def _point_within_segment(point: Any, start: Any, end: Any, tolerance: float) -> bool:
    return _point_segment_distance(point, start, end) <= tolerance


def _merge_bbox(box1: _BBox, box2: _BBox) -> _BBox:
    return (
        min(box1[0], box2[0]),
        min(box1[1], box2[1]),
        min(box1[2], box2[2]),
        max(box1[3], box2[3]),
        max(box1[4], box2[4]),
        max(box1[5], box2[5]),
    )


def _bbox_diagonal(box: _BBox) -> float:
    return math.hypot(box[3] - box[0], box[4] - box[1], box[5] - box[2])


def _bboxes_overlap(box1: _BBox, box2: _BBox, tolerance: float) -> bool:
    return not (
        box1[3] + tolerance < box2[0]
        or box2[3] + tolerance < box1[0]
        or box1[4] + tolerance < box2[1]
        or box2[4] + tolerance < box1[1]
        or box1[5] + tolerance < box2[2]
        or box2[5] + tolerance < box1[2]
    )


def _max_segment_length(points: Sequence[Any]) -> float:
    if len(points) < 2:
        return 0.0
    iterator = iter(points)
    prev = next(iterator)
    max_length = 0.0
    for point in iterator:
        length = (point - prev).magnitude
        if length > max_length:
            max_length = length
        prev = point
    return max_length


def _cell_coords(point: Any, cell_size: float, dimension: int) -> Tuple[int, ...]:
    x = math.floor(point.x / cell_size)
    y = math.floor(point.y / cell_size)
    if dimension == 2:
        return (x, y)
    z = math.floor(point.z / cell_size)
    return (x, y, z)


def _neighbor_cells(cell: Tuple[int, ...], dimension: int) -> Iterator[Tuple[int, ...]]:
    if dimension == 2:
        x, y = cell
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                yield (x + dx, y + dy)
    else:
        x, y, z = cell
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                for dz in (-1, 0, 1):
                    yield (x + dx, y + dy, z + dz)


class _PolylineIntersection:
    p1: list[Any]
    p2: list[Any]
    rel_tol: float
    abs_tol: float
    intersections: list[Any]
    _DIMENSION: int = 3

    def __init__(self) -> None:
        # At each recursion level the bounding box for each half of the
        # polyline is created two times, so a cache is an advantage:
        self._bbox_cache: _BBoxCache = {}
        self._grid_cell_size: float = 0.0
        self._grid: Dict[Tuple[int, ...], list[Any]] = {}

    @abc.abstractmethod
    def _point_box(self, point: Any) -> _BBox: ...

    @abc.abstractmethod
    def line_intersection(self, s1: int, e1: int, s2: int, e2: int) -> None: ...

    def execute(self) -> None:
        l1: int = len(self.p1)
        l2: int = len(self.p2)
        if l1 < 2 or l2 < 2:  # polylines with only one vertex
            return
        max_length = max(_max_segment_length(self.p1), _max_segment_length(self.p2))
        self._grid_cell_size = self.abs_tol + self.rel_tol * max_length
        self.intersect(0, l1 - 1, 0, l2 - 1)

    def _bbox_range(self, which: int, start: int, end: int) -> _BBox:
        key = (which, start, end)
        box = self._bbox_cache.get(key)
        if box is not None:
            return box
        points = self.p1 if which == 1 else self.p2
        if end - start == 1:
            box = _merge_bbox(
                self._point_box(points[start]), self._point_box(points[end])
            )
        else:
            mid = (start + end) // 2
            box = _merge_bbox(
                self._bbox_range(which, start, mid),
                self._bbox_range(which, mid, end),
            )
        self._bbox_cache[key] = box
        return box

    def overlap(self, s1: int, e1: int, s2: int, e2: int) -> bool:
        # If one part of the polylines has fewer than 2 vertices no intersection
        # calculation is required:
        if e1 <= s1 or e2 <= s2:
            return False
        box1 = self._bbox_range(1, s1, e1)
        box2 = self._bbox_range(2, s2, e2)
        tolerance = self.abs_tol + self.rel_tol * max(
            _bbox_diagonal(box1), _bbox_diagonal(box2)
        )
        return _bboxes_overlap(box1, box2, tolerance)

    def intersect(self, s1: int, e1: int, s2: int, e2: int) -> None:
        if e1 <= s1 or e2 <= s2:
            return
        if e1 - s1 == 1 and e2 - s2 == 1:
            self.line_intersection(s1, e1, s2, e2)
            return
        mid1 = (s1 + e1) // 2
        mid2 = (s2 + e2) // 2
        if e1 - s1 == 1:
            if self.overlap(s1, e1, s2, mid2):
                self.intersect(s1, e1, s2, mid2)
            if self.overlap(s1, e1, mid2, e2):
                self.intersect(s1, e1, mid2, e2)
        elif e2 - s2 == 1:
            if self.overlap(s1, mid1, s2, e2):
                self.intersect(s1, mid1, s2, e2)
            if self.overlap(mid1, e1, s2, e2):
                self.intersect(mid1, e1, s2, e2)
        else:
            if self.overlap(s1, mid1, s2, mid2):
                self.intersect(s1, mid1, s2, mid2)
            if self.overlap(s1, mid1, mid2, e2):
                self.intersect(s1, mid1, mid2, e2)
            if self.overlap(mid1, e1, s2, mid2):
                self.intersect(mid1, e1, s2, mid2)
            if self.overlap(mid1, e1, mid2, e2):
                self.intersect(mid1, e1, mid2, e2)

    def _pair_tolerance(self, line1: Sequence[Any], line2: Sequence[Any]) -> float:
        length1 = (line1[1] - line1[0]).magnitude
        length2 = (line2[1] - line2[0]).magnitude
        return self.abs_tol + self.rel_tol * max(length1, length2)

    def _add_intersection(self, point: Any, tolerance: float) -> None:
        cell_size = self._grid_cell_size
        if cell_size <= 0.0:
            if any(point == other for other in self.intersections):
                return
            self.intersections.append(point)
            return
        cell = _cell_coords(point, cell_size, self._DIMENSION)
        grid = self._grid
        for neighbor in _neighbor_cells(cell, self._DIMENSION):
            for other in grid.get(neighbor, ()):
                if point.distance(other) <= tolerance:
                    return
        self.intersections.append(point)
        if cell in grid:
            grid[cell].append(point)
        else:
            grid[cell] = [point]


class _PolylineIntersection2d(_PolylineIntersection):
    _DIMENSION = 2

    def __init__(
        self,
        p1: Sequence[Vec2],
        p2: Sequence[Vec2],
        *,
        rel_tol: float = REL_TOL,
        abs_tol: float = ABS_TOL,
    ):
        super().__init__()
        self.rel_tol: float = as_tolerance(rel_tol, "rel_tol")
        self.abs_tol: float = as_tolerance(abs_tol, "abs_tol")
        self.p1 = as_vec2_list(p1, "p1")
        self.p2 = as_vec2_list(p2, "p2")
        self.intersections: list[Vec2] = []

    def _point_box(self, point: Vec2) -> _BBox:
        x = point.x
        y = point.y
        return (x, y, 0.0, x, y, 0.0)

    def line_intersection(self, s1: int, e1: int, s2: int, e2: int) -> None:
        line1 = self.p1[s1], self.p1[e1]
        line2 = self.p2[s2], self.p2[e2]
        if line1[0] == line1[1] or line2[0] == line2[1]:
            return
        origin = line1[0]
        local1 = line1[0] - origin, line1[1] - origin
        local2 = line2[0] - origin, line2[1] - origin
        p = intersection_line_line_2d(
            local1, local2, virtual=True, abs_tol=self.abs_tol
        )
        if p is None:
            return
        tolerance = self._pair_tolerance(line1, line2)
        if not _point_within_segment(p, local1[0], local1[1], tolerance):
            return
        if not _point_within_segment(p, local2[0], local2[1], tolerance):
            return
        self._add_intersection(p + origin, tolerance)


class _PolylineIntersection3d(_PolylineIntersection):
    _DIMENSION = 3

    def __init__(
        self,
        p1: Sequence[Vec3],
        p2: Sequence[Vec3],
        *,
        rel_tol: float = REL_TOL,
        abs_tol: float = ABS_TOL,
    ):
        super().__init__()
        self.rel_tol: float = as_tolerance(rel_tol, "rel_tol")
        self.abs_tol: float = as_tolerance(abs_tol, "abs_tol")
        self.p1 = as_vec3_list(p1, "p1")
        self.p2 = as_vec3_list(p2, "p2")
        self.intersections: list[Vec3] = []

    def _point_box(self, point: Vec3) -> _BBox:
        x = point.x
        y = point.y
        z = point.z
        return (x, y, z, x, y, z)

    def line_intersection(self, s1: int, e1: int, s2: int, e2: int) -> None:
        line1 = self.p1[s1], self.p1[e1]
        line2 = self.p2[s2], self.p2[e2]
        if line1[0] == line1[1] or line2[0] == line2[1]:
            return
        origin = line1[0]
        local1 = line1[0] - origin, line1[1] - origin
        local2 = line2[0] - origin, line2[1] - origin
        p = intersection_line_line_3d(
            local1, local2, virtual=True, abs_tol=self.abs_tol
        )
        if p is None:
            return
        tolerance = self._pair_tolerance(line1, line2)
        if not _point_within_segment(p, local1[0], local1[1], tolerance):
            return
        if not _point_within_segment(p, local2[0], local2[1], tolerance):
            return
        self._add_intersection(p + origin, tolerance)
