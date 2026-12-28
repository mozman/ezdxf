# Copyright (c) 2022-2026, Manfred Moitzi
# License: MIT License
# Immutable spatial search tree based on the SsTree implementation of the book
# "Advanced Algorithms and Data Structures"
# - SsTree JavaScript source code:
#   (c) 2019, Marcello La Rocca, released under the GNU Affero General Public License v3.0
#   https://github.com/mlarocca/AlgorithmsAndDataStructuresInAction/tree/master/JavaScript/src/ss_tree
# - Research paper of Antonin Guttman:
#   http://www-db.deis.unibo.it/courses/SI-LS/papers/Gut84.pdf
from __future__ import annotations
from operator import itemgetter
import statistics
from typing import Iterator, Callable, Sequence, Iterable, TypeVar, Generic, cast
import abc
import math

import numpy as np

from ezdxf.math import (
    ABS_TOL,
    REL_TOL,
    AbstractBoundingBox,
    BoundingBox,
    Vec2,
    Vec3,
    spherical_envelope,
)
from .typesafe import as_int, as_tolerance
from .typesafe_vectors import as_vec2, as_vec3, as_vec2_list, as_vec3_list

__all__ = ["RTree"]

INF = float("inf")

T = TypeVar("T", Vec2, Vec3)


class Node(abc.ABC, Generic[T]):
    __slots__ = ("bbox",)

    def __init__(self, bbox: BoundingBox):
        self.bbox: BoundingBox = bbox

    @abc.abstractmethod
    def __len__(self) -> int: ...

    @abc.abstractmethod
    def __iter__(self) -> Iterator[T]: ...

    @abc.abstractmethod
    def contains(self, point: T) -> bool: ...

    @abc.abstractmethod
    def _nearest_neighbor(
        self, target: T, nn: T | None = None, nn_dist: float = INF
    ) -> tuple[T, float]: ...

    @abc.abstractmethod
    def points_in_sphere(self, center: T, radius: float) -> Iterator[T]: ...

    @abc.abstractmethod
    def points_in_bbox(self, bbox: AbstractBoundingBox) -> Iterator[T]: ...

    def nearest_neighbor(self, target: T) -> tuple[T, float]:
        return self._nearest_neighbor(target)


class LeafNode(Node[T]):
    __slots__ = ("points", "bbox")

    def __init__(self, points: list[T]):
        self.points = tuple(points)
        super().__init__(BoundingBox(self.points))

    def __len__(self):
        return len(self.points)

    def __iter__(self) -> Iterator[T]:
        return iter(self.points)

    def contains(self, point: T) -> bool:
        return any(point.isclose(p) for p in self.points)

    def _nearest_neighbor(
        self, target: T, nn: T | None = None, nn_dist: float = INF
    ) -> tuple[T, float]:
        start = 0
        if nn is None:
            if not self.points:
                raise ValueError("leaf node has no points")
            nn = self.points[0]
            nn_dist = target.distance(nn)
            start = 1
        for index in range(start, len(self.points)):
            point = self.points[index]
            distance = target.distance(point)
            if distance < nn_dist:
                nn = point
                nn_dist = distance
        return nn, nn_dist

    def points_in_sphere(self, center: T, radius: float) -> Iterator[T]:
        return (p for p in self.points if center.distance(p) <= radius)

    def points_in_bbox(self, bbox: AbstractBoundingBox) -> Iterator[T]:
        return (p for p in self.points if _point_in_bbox(p, bbox))


class InnerNode(Node[T]):
    __slots__ = ("children", "bbox")

    def __init__(self, children: Sequence[Node[T]]):
        super().__init__(BoundingBox())
        self.children = tuple(children)
        if not self.children:
            return
        first_bbox = self.children[0].bbox
        min_x, min_y, min_z = first_bbox.extmin.xyz
        max_x, max_y, max_z = first_bbox.extmax.xyz
        for child in self.children[1:]:
            extmin = child.bbox.extmin
            extmax = child.bbox.extmax
            if extmin.x < min_x:
                min_x = extmin.x
            if extmin.y < min_y:
                min_y = extmin.y
            if extmin.z < min_z:
                min_z = extmin.z
            if extmax.x > max_x:
                max_x = extmax.x
            if extmax.y > max_y:
                max_y = extmax.y
            if extmax.z > max_z:
                max_z = extmax.z
        self.bbox.extmin = Vec3(min_x, min_y, min_z)
        self.bbox.extmax = Vec3(max_x, max_y, max_z)

    def __len__(self) -> int:
        return sum(len(c) for c in self.children)

    def __iter__(self) -> Iterator[T]:
        for child in self.children:
            yield from iter(child)

    def contains(self, point: T) -> bool:
        for child in self.children:
            if _point_may_be_close_in_bbox(point, child.bbox) and child.contains(point):
                return True
        return False

    def _nearest_neighbor(
        self, target: T, nn: T | None = None, nn_dist: float = INF
    ) -> tuple[T, float]:
        closest_child = find_closest_child(self.children, target)
        nn, nn_dist = closest_child._nearest_neighbor(target, nn, nn_dist)
        for child in self.children:
            if child is closest_child:
                continue
            if _bbox_expanded_contains(target, child.bbox, nn_dist):
                point, distance = child._nearest_neighbor(target, nn, nn_dist)
                if distance < nn_dist:
                    nn = point
                    nn_dist = distance
        return nn, nn_dist

    def points_in_sphere(self, center: T, radius: float) -> Iterator[T]:
        for child in self.children:
            if _sphere_may_intersect_bbox(center, radius, child.bbox):
                yield from child.points_in_sphere(center, radius)

    def points_in_bbox(self, bbox: AbstractBoundingBox) -> Iterator[T]:
        for child in self.children:
            if bbox.has_overlap(child.bbox):
                yield from child.points_in_bbox(bbox)


class RTree(Generic[T]):
    """Immutable spatial search tree loosely based on `R-trees`_.

    The tree is built at initialization and is immutable afterwards. Insertion
    and deletion are not supported because rebuilding the tree is expensive.

    The tree uses 3D bounding boxes internally. All points in a tree must be
    :class:`Vec2` objects or all points must be :class:`Vec3` objects. Mixing
    vector types in one tree is rejected. Trees also reject empty point
    collections.

    The tree stores the original point objects and preserves their type and
    identity. Queries return the original input objects.

    Query points are converted to the dimension of the tree. A 2D tree ignores
    the z-axis of query points. A 3D tree uses a z value of 0.0 for query
    points without a z-axis.

    A two-column NumPy array produces :class:`Vec2` points. Arrays with three
    or more columns produce :class:`Vec3` points and ignore extra columns.

    Args:
        points: iterable of :class:`Vec2` or :class:`Vec3` objects, or a 2D
            NumPy array of finite coordinates
        max_node_size: maximum number of points per leaf node, minimum value
            is 2

    Raises:
        TypeError: `max_node_size` is not an integer, a point is not a
            :class:`Vec2` or :class:`Vec3` object, a tree mixes vector types,
            or a NumPy array does not contain real numbers
        ValueError: `max_node_size` is less than 2, no points are given, a
            coordinate is not finite, or a NumPy array is not 2D, has fewer
            than 2 columns, or has non-finite values

    .. _R-trees: https://en.wikipedia.org/wiki/R-tree

    """

    __slots__ = ("_root", "_is_2d")

    def __init__(self, points: Iterable[T] | np.ndarray, max_node_size: int = 5):
        max_node_size = as_int(max_node_size, "max_node_size")
        if max_node_size < 2:
            raise ValueError("max node size must be > 1")
        _points, self._is_2d = _validate_points(points)
        if len(_points) == 0:
            raise ValueError("no points given")
        self._root = make_node(_points, max_node_size, box_split)

    def _validate_point(self, point: T, name: str) -> T:
        if self._is_2d:
            return cast(T, as_vec2(point, name))
        return cast(T, as_vec3(point, name))

    def __len__(self):
        """Return the count of points in the search tree."""
        return len(self._root)

    def __iter__(self) -> Iterator[T]:
        """Yield all points in the search tree."""
        yield from iter(self._root)

    def contains(self, point: T) -> bool:
        """Return ``True`` if `point` is close to a stored point.

        The comparison uses the :meth:`isclose` method of the vectors with
        default tolerances and not the identity operator ``is``.

        Args:
            point: query point as :class:`Vec2` or :class:`Vec3` compatible
                object

        Returns:
            ``True`` if a stored point is close to `point`

        Raises:
            TypeError: `point` is not a point compatible object
            ValueError: `point` has non-finite coordinates

        """
        return self._root.contains(self._validate_point(point, "point"))

    def nearest_neighbor(self, target: T) -> tuple[T, float]:
        """Return the closest stored point to `target` and the distance.

        Args:
            target: query point as :class:`Vec2` or :class:`Vec3` compatible
                object

        Returns:
            tuple of the closest stored point and the distance to `target`

        Raises:
            TypeError: `target` is not a point compatible object
            ValueError: `target` has non-finite coordinates

        """
        return self._root.nearest_neighbor(self._validate_point(target, "target"))

    def points_in_sphere(self, center: T, radius: float) -> Iterator[T]:
        """Yield all stored points within `radius` of `center`.

        The query includes points at the boundary. The method validates all
        arguments before it returns the iterator.

        Args:
            center: sphere center as :class:`Vec2` or :class:`Vec3` compatible
                object
            radius: non-negative finite sphere radius

        Returns:
            iterator over stored points within `radius` of `center`

        Raises:
            TypeError: `center` is not a point compatible object or `radius`
                is not a real number
            ValueError: `center` has non-finite coordinates or `radius` is
                negative, NaN or infinite

        """
        center = self._validate_point(center, "center")
        radius = as_tolerance(radius, "radius")
        return self._root.points_in_sphere(center, radius)

    def points_in_bbox(self, bbox: AbstractBoundingBox) -> Iterator[T]:
        """Yield all stored points inside `bbox`.

        The query includes points at the boundary. The method validates all
        arguments before it returns the iterator.

        Args:
            bbox: bounding box as :class:`BoundingBox` or
                :class:`BoundingBox2d` object

        Returns:
            iterator over stored points inside `bbox`

        Raises:
            TypeError: `bbox` is not a bounding box object

        """
        if not isinstance(bbox, AbstractBoundingBox):
            raise TypeError("bbox must be a bounding box object")
        return self._root.points_in_bbox(bbox)

    def avg_leaf_size(self, spread: float = 1.0) -> float:
        """Return the average size of leaf bounding boxes.

        The size of a leaf bounding box is the maximum size along all axes.
        The method excludes leaf sizes beyond mean + standard deviation *
        `spread`. The method returns 0.0 if the tree has fewer than two leaf
        nodes.

        Args:
            spread: non-negative finite standard deviation factor

        Returns:
            average leaf bounding box size

        Raises:
            TypeError: `spread` is not a real number
            ValueError: `spread` is negative, NaN or infinite

        """
        spread = as_tolerance(spread, "spread")
        sizes: list[float] = [
            max(leaf.bbox.size.xyz) for leaf in collect_leafs(self._root)
        ]
        return average_exclusive_outliers(sizes, spread)

    def avg_spherical_envelope_radius(self, spread: float = 1.0) -> float:
        """Return the average radius of leaf spherical envelopes.

        The method excludes envelope radii beyond mean + standard deviation *
        `spread`. The method returns 0.0 if the tree has fewer than two leaf
        nodes.

        Args:
            spread: non-negative finite standard deviation factor

        Returns:
            average spherical envelope radius

        Raises:
            TypeError: `spread` is not a real number
            ValueError: `spread` is negative, NaN or infinite

        """
        spread = as_tolerance(spread, "spread")
        radii: list[float] = [
            spherical_envelope(leaf.points)[1] for leaf in collect_leafs(self._root)
        ]
        return average_exclusive_outliers(radii, spread)

    def avg_nn_distance(self, spread: float = 1.0) -> float:
        """Return the average nearest neighbor distance inside leaf nodes.

        The method computes the distance from each point in a leaf node to its
        nearest other point in the same leaf node. The method excludes
        distances beyond the overall mean + standard deviation * `spread`. The
        method returns 0.0 if fewer than two distances are available.

        This is a brute force calculation with O(n²) complexity for each leaf
        node, where n is the point count of the leaf node.

        Args:
            spread: non-negative finite standard deviation factor

        Returns:
            average nearest neighbor distance inside leaf nodes

        Raises:
            TypeError: `spread` is not a real number
            ValueError: `spread` is negative, NaN or infinite

        """
        spread = as_tolerance(spread, "spread")
        distances: list[float] = []
        for leaf in collect_leafs(self._root):
            distances.extend(nearest_neighbor_distances(leaf.points))
        return average_exclusive_outliers(distances, spread)


def _validate_points(
    points: Iterable[T] | np.ndarray,
) -> tuple[list[T], bool]:
    if isinstance(points, np.ndarray):
        if points.ndim != 2:
            raise ValueError("points must be a 2D array")
        columns = points.shape[1]
        if columns < 2:
            raise ValueError("points must have at least 2 columns")
        if columns == 2:
            return cast(list[T], as_vec2_list(points, "points")), True
        return cast(list[T], as_vec3_list(points, "points")), False

    raw_points = list(points)
    if not raw_points:
        return raw_points, True

    first = raw_points[0]
    if isinstance(first, Vec2):
        point_type = Vec2
        is_2d = True
        validator = as_vec2
    elif isinstance(first, Vec3):
        point_type = Vec3
        is_2d = False
        validator = as_vec3
    else:
        raise TypeError("points must contain Vec2 or Vec3 objects")

    for index, point in enumerate(raw_points):
        if not isinstance(point, point_type):
            raise TypeError("points must contain only Vec2 or only Vec3 objects")
        validator(point, f"points[{index}]")
    return raw_points, is_2d


def _axis_isclose_in_range(value: float, minimum: float, maximum: float) -> bool:
    if minimum <= value <= maximum:
        return True
    max_abs = max(abs(value), abs(minimum), abs(maximum))
    tolerance = REL_TOL * max_abs
    if tolerance < ABS_TOL:
        tolerance = ABS_TOL
    return minimum - tolerance <= value <= maximum + tolerance


def _point_may_be_close_in_bbox(point: T, bbox: BoundingBox) -> bool:
    extmin = bbox.extmin
    extmax = bbox.extmax
    if not _axis_isclose_in_range(point.x, extmin.x, extmax.x):
        return False
    if not _axis_isclose_in_range(point.y, extmin.y, extmax.y):
        return False
    if isinstance(point, Vec3):
        return _axis_isclose_in_range(point.z, extmin.z, extmax.z)
    return True


def _bbox_expanded_contains(point: T, bbox: BoundingBox, distance: float) -> bool:
    extmin = bbox.extmin
    extmax = bbox.extmax
    if point.x < extmin.x - distance or point.x > extmax.x + distance:
        return False
    if point.y < extmin.y - distance or point.y > extmax.y + distance:
        return False
    if isinstance(point, Vec3):
        if point.z < extmin.z - distance or point.z > extmax.z + distance:
            return False
    return True


def _sphere_may_intersect_bbox(center: T, radius: float, bbox: BoundingBox) -> bool:
    extmin = bbox.extmin
    extmax = bbox.extmax
    if center.x < extmin.x - radius or center.x > extmax.x + radius:
        return False
    if center.y < extmin.y - radius or center.y > extmax.y + radius:
        return False
    if isinstance(center, Vec3):
        if center.z < extmin.z - radius or center.z > extmax.z + radius:
            return False
    return True


def _point_in_bbox(point: T, bbox: AbstractBoundingBox) -> bool:
    if not bbox.has_data:
        return False
    extmin = bbox.extmin
    extmax = bbox.extmax
    if point.x < extmin.x or point.x > extmax.x:
        return False
    if point.y < extmin.y or point.y > extmax.y:
        return False
    if isinstance(bbox, BoundingBox):
        z = point.z if isinstance(point, Vec3) else 0.0
        if z < extmin.z or z > extmax.z:
            return False
    return True


def make_node(
    points: list[T],
    max_size: int,
    split_strategy: Callable[[list[T], int], Sequence[Node]],
) -> Node[T]:
    if len(points) > max_size:
        return InnerNode(split_strategy(points, max_size))
    else:
        return LeafNode(points)


def box_split(points: list[T], max_size: int) -> Sequence[Node[T]]:
    n = len(points)
    size: tuple[float, float, float] = BoundingBox(points).size.xyz
    dim = size.index(max(size))
    points.sort(key=itemgetter(dim))
    k = (n + max_size - 1) // max_size
    return tuple(
        make_node(points[i : i + k], max_size, box_split) for i in range(0, n, k)
    )


def is_sphere_intersecting_bbox(
    centroid: Vec3, radius: float, center: Vec3, size: Vec3
) -> bool:
    """Legacy sphere-bounding-box test retained for import compatibility.

    (internal API) The RTree implementation uses the extent-based helper
    ``_sphere_may_intersect_bbox()`` instead.
    """
    distance = centroid - center
    intersection_distance = size * 0.5 + Vec3(radius, radius, radius)
    # non-intersection is more often likely:
    if abs(distance.x) > intersection_distance.x:
        return False
    if abs(distance.y) > intersection_distance.y:
        return False
    if abs(distance.z) > intersection_distance.z:
        return False
    return True


def find_closest_child(children: Sequence[Node[T]], point: T) -> Node[T]:
    assert len(children) > 0
    closest_child = children[0]
    closest_distance = _distance_to_bbox_center(point, closest_child.bbox)
    for child in children[1:]:
        distance = _distance_to_bbox_center(point, child.bbox)
        if distance < closest_distance:
            closest_child = child
            closest_distance = distance
    return closest_child


def _distance_to_bbox_center(point: T, bbox: BoundingBox) -> float:
    extmin = bbox.extmin
    extmax = bbox.extmax
    cx = extmin.x + (extmax.x - extmin.x) * 0.5
    cy = extmin.y + (extmax.y - extmin.y) * 0.5
    if isinstance(point, Vec3):
        cz = extmin.z + (extmax.z - extmin.z) * 0.5
        return math.hypot(point.x - cx, point.y - cy, point.z - cz)
    return math.hypot(point.x - cx, point.y - cy)


def grow_box(box: BoundingBox, dist: float) -> BoundingBox:
    """Legacy bounding-box growth helper retained for import compatibility.

    (internal API) The RTree implementation uses the extent-based helper
    ``_bbox_expanded_contains()`` instead.
    """
    bbox = box.copy()
    bbox.grow(dist)
    return bbox


def average_exclusive_outliers(values: list[float], spread: float) -> float:
    spread = as_tolerance(spread, "spread")
    if len(values) < 2:
        return 0.0
    stdev = statistics.stdev(values)
    mean = sum(values) / len(values)
    max_value = mean + stdev * spread
    values = [value for value in values if value <= max_value]
    if len(values):
        return sum(values) / len(values)
    return 0.0


def collect_leafs(node: Node[T]) -> Iterable[LeafNode[T]]:
    """Yield all leaf nodes below the given node."""
    if isinstance(node, LeafNode):
        yield node
    elif isinstance(node, InnerNode):
        for child in node.children:
            yield from collect_leafs(child)


def nearest_neighbor_distances(points: Sequence[T]) -> list[float]:
    """Return the nearest neighbor distances with O(n²) complexity."""
    count = len(points)
    distances: list[float] = []
    for index in range(count - 1):
        point = points[index]
        nearest = INF
        for next_index in range(index + 1, count):
            distance = point.distance(points[next_index])
            if distance < nearest:
                nearest = distance
        distances.append(nearest)
    return distances
