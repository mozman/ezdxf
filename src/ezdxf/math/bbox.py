# Copyright (c) 2019-2026, Manfred Moitzi
# License: MIT License
from __future__ import annotations
from typing import Iterable, Optional, Iterator, Sequence, TypeVar, Generic
import abc
import math
import numpy as np

from ezdxf.math import Vec3, Vec2, UVec
from .typesafe import as_float
from .typesafe_vectors import (
    as_vec2,
    as_vec3,
    as_vec2_array,
    as_vec3_array,
    as_vec2_list,
    as_vec3_list,
)

T = TypeVar("T", Vec2, Vec3)

__all__ = ["BoundingBox2d", "BoundingBox", "AbstractBoundingBox"]


class AbstractBoundingBox(Generic[T], abc.ABC):
    extmin: T
    extmax: T

    @abc.abstractmethod
    def __init__(self, vertices: Optional[Iterable[UVec]] = None): ...

    def copy(self):
        box = self.__class__()
        box.extmin = self.extmin
        box.extmax = self.extmax
        return box

    def __str__(self) -> str:
        return f"[{self.extmin}, {self.extmax}]"

    def __repr__(self) -> str:
        name = self.__class__.__name__
        if self.has_data:
            return f"{name}({self.__str__()})"
        else:
            return f"{name}()"

    def __iter__(self) -> Iterator[T]:
        if self.has_data:
            yield self.extmin
            yield self.extmax

    @abc.abstractmethod
    def extend(self, vertices: Iterable[UVec]) -> None: ...

    @property
    @abc.abstractmethod
    def is_empty(self) -> bool: ...

    @abc.abstractmethod
    def inside(self, vertex: UVec) -> bool: ...

    @abc.abstractmethod
    def has_intersection(self, other: AbstractBoundingBox[T]) -> bool: ...

    @abc.abstractmethod
    def has_overlap(self, other: AbstractBoundingBox[T]) -> bool: ...

    @abc.abstractmethod
    def intersection(self, other: AbstractBoundingBox[T]) -> AbstractBoundingBox[T]: ...

    def contains(self, other: AbstractBoundingBox[T]) -> bool:
        """Return ``True`` if `other` is completely inside this bounding box.

        Args:
            other: bounding box to test

        Returns:
            ``True`` if `other` is completely inside this bounding box

        """
        if not self.has_data or not other.has_data:
            return False
        return self.inside(other.extmin) and self.inside(other.extmax)

    def any_inside(self, vertices: Iterable[UVec]) -> bool:
        """Return ``True`` if any vertex is inside this bounding box.

        Vertices at the box border are inside.

        Args:
            vertices: iterable of vertices

        Returns:
            ``True`` if any vertex is inside this bounding box

        """
        if self.has_data:
            return any(self.inside(v) for v in vertices)
        return False

    def all_inside(self, vertices: Iterable[UVec]) -> bool:
        """Return ``True`` if all vertices are inside this bounding box.

        Vertices at the box border are inside.

        Args:
            vertices: iterable of vertices

        Returns:
            ``True`` if all vertices are inside this bounding box

        """
        if self.has_data:
            # all() returns True for an empty set of vertices
            has_any = False
            for v in vertices:
                has_any = True
                if not self.inside(v):
                    return False
            return has_any
        return False

    @property
    def has_data(self) -> bool:
        """Return ``True`` if the bounding box has known limits."""
        return self.extmin.is_finite

    @property
    def size(self) -> T:
        """Return the size of the bounding box."""
        return self.extmax - self.extmin

    @property
    def center(self) -> T:
        """Return the center of the bounding box."""
        span = self.extmax - self.extmin
        if span.is_finite:
            return self.extmin + span * 0.5
        return self.extmin * 0.5 + self.extmax * 0.5

    def union(self, other: AbstractBoundingBox[T]) -> AbstractBoundingBox[T]:
        """Return a new bounding box as the union of this box and `other`.

        Args:
            other: bounding box to merge with this box

        Returns:
            new bounding box containing both boxes

        """
        vertices: list[T] = []
        if self.has_data:
            vertices.extend(self)
        if other.has_data:
            vertices.extend(other)
        return self.__class__(vertices)

    def rect_vertices(self) -> Sequence[Vec2]:
        """Return the corners of the bounding box in the xy-plane.

        Returns:
            the corners as :class:`Vec2` objects in counter-clockwise order

        Raises:
            ValueError: if the bounding box is empty

        """
        if self.has_data:
            x0, y0, *_ = self.extmin
            x1, y1, *_ = self.extmax
            return Vec2(x0, y0), Vec2(x1, y0), Vec2(x1, y1), Vec2(x0, y1)
        else:
            raise ValueError("empty bounding box")

    def grow(self, value: float) -> None:
        """Grow or shrink the bounding box by a uniform value.

        The value changes all existing axes by the same amount. A negative
        value shrinks the bounding box. The method rejects non-finite values
        and non-finite result extents.

        Args:
            value: distance to grow the bounding box, or a negative distance
                to shrink the bounding box

        Raises:
            TypeError: if `value` is not a real number
            ValueError: if `value` is not finite, a result extent is not
                finite, or shrinking reduces any dimension to zero or below

        """
        value = as_float(value, "value")
        if not self.has_data:
            return
        delta = Vec3(value, value, value)
        new_extmin = self.extmin - delta
        new_extmax = self.extmax + delta
        if not (new_extmin.is_finite and new_extmax.is_finite):
            raise ValueError("growing bounding box creates non-finite extents")
        if value < 0.0 and not all(
            minimum < maximum for minimum, maximum in zip(new_extmin, new_extmax)
        ):
            raise ValueError("shrinking one or more dimensions <= 0")
        self.extmin = new_extmin
        self.extmax = new_extmax


class BoundingBox(AbstractBoundingBox[Vec3]):
    """3D bounding box.

    Args:
        vertices: iterable of ``(x, y, z)`` compatible points or a NumPy array

    Raises:
        TypeError: if `vertices` contains an invalid point or a NumPy array
            does not contain real numbers

    """

    __slots__ = ("extmin", "extmax")

    def __init__(self, vertices: Optional[Iterable[UVec]] = None):
        self.extmin = Vec3(math.inf, math.inf, math.inf)
        self.extmax = self.extmin
        if vertices is not None:
            try:
                self.extmin, self.extmax = extents3d(vertices)
            except ValueError:
                # No or invalid data creates an empty BoundingBox
                pass

    @property
    def is_empty(self) -> bool:
        """Return ``True`` if the bounding box is empty.

        The bounding box is empty if it is undefined or has a size of zero
        along any axis.

        """
        if self.has_data:
            sx, sy, sz = self.size
            return sx == 0.0 or sy == 0.0 or sz == 0.0
        return True

    def extend(self, vertices: Iterable[UVec]) -> None:
        """Extend the bounding box by `vertices`.

        The method validates all vertices before it changes the bounding box.
        Invalid input leaves the bounding box unchanged.

        Args:
            vertices: iterable of vertices or a NumPy array

        Raises:
            TypeError: if a vertex is not a point compatible object or a
                NumPy array does not contain real numbers
            ValueError: if a coordinate is not finite or a NumPy array has an
                invalid shape

        """
        extents = _extents3d(vertices)
        if extents is None:
            return
        extmin, extmax = extents
        if self.has_data:
            extmin = Vec3(
                min(extmin.x, self.extmin.x),
                min(extmin.y, self.extmin.y),
                min(extmin.z, self.extmin.z),
            )
            extmax = Vec3(
                max(extmax.x, self.extmax.x),
                max(extmax.y, self.extmax.y),
                max(extmax.z, self.extmax.z),
            )
        self.extmin = extmin
        self.extmax = extmax

    def inside(self, vertex: UVec) -> bool:
        """Return ``True`` if `vertex` is inside this bounding box.

        Vertices at the box border are inside.

        Args:
            vertex: point to test

        Returns:
            ``True`` if `vertex` is inside this bounding box

        Raises:
            TypeError: if `vertex` is not a point compatible object
            ValueError: if `vertex` has non-finite coordinates

        """
        x, y, z = as_vec3(vertex, "vertex").xyz
        if not self.has_data:
            return False
        xmin, ymin, zmin = self.extmin.xyz
        xmax, ymax, zmax = self.extmax.xyz
        return (xmin <= x <= xmax) and (ymin <= y <= ymax) and (zmin <= z <= zmax)

    def has_intersection(self, other: AbstractBoundingBox[T]) -> bool:
        """Return ``True`` if this box intersects with `other`.

        Touching bounding boxes do not count as intersection. See also
        :meth:`has_overlap`::

            bbox1 = BoundingBox([(0, 0, 0), (1, 1, 1)])
            bbox2 = BoundingBox([(1, 1, 1), (2, 2, 2)])
            assert bbox1.has_intersection(bbox2) is False

        Args:
            other: bounding box to test

        Returns:
            ``True`` if both boxes intersect with a positive volume

        """
        # Source: https://gamemath.com/book/geomtests.html#intersection_two_aabbs
        # Check for a separating axis:
        if not self.has_data or not other.has_data:
            return False
        o_min = Vec3(other.extmin)  # could be a 2D bounding box
        o_max = Vec3(other.extmax)  # could be a 2D bounding box

        # Check for a separating axis:
        if self.extmin.x >= o_max.x:
            return False
        if self.extmax.x <= o_min.x:
            return False
        if self.extmin.y >= o_max.y:
            return False
        if self.extmax.y <= o_min.y:
            return False
        if self.extmin.z >= o_max.z:
            return False
        if self.extmax.z <= o_min.z:
            return False
        return True

    def has_overlap(self, other: AbstractBoundingBox[T]) -> bool:
        """Return ``True`` if this box intersects with `other`.

        In contrast to :meth:`has_intersection`, touching bounding boxes count
        as overlap::

            bbox1 = BoundingBox([(0, 0, 0), (1, 1, 1)])
            bbox2 = BoundingBox([(1, 1, 1), (2, 2, 2)])
            assert bbox1.has_overlap(bbox2) is True

        Args:
            other: bounding box to test

        Returns:
            ``True`` if both boxes touch or intersect

        """
        # Source: https://gamemath.com/book/geomtests.html#intersection_two_aabbs
        # Check for a separating axis:
        if not self.has_data or not other.has_data:
            return False
        o_min = Vec3(other.extmin)  # could be a 2D bounding box
        o_max = Vec3(other.extmax)  # could be a 2D bounding box
        # Check for a separating axis:
        if self.extmin.x > o_max.x:
            return False
        if self.extmax.x < o_min.x:
            return False
        if self.extmin.y > o_max.y:
            return False
        if self.extmax.y < o_min.y:
            return False
        if self.extmin.z > o_max.z:
            return False
        if self.extmax.z < o_min.z:
            return False
        return True

    def cube_vertices(self) -> Sequence[Vec3]:
        """Return the 3D corners of the bounding box.

        Returns:
            the corners as :class:`Vec3` objects

        Raises:
            ValueError: if the bounding box is empty

        """
        if self.has_data:
            x0, y0, z0 = self.extmin
            x1, y1, z1 = self.extmax
            return (
                Vec3(x0, y0, z0),
                Vec3(x1, y0, z0),
                Vec3(x1, y1, z0),
                Vec3(x0, y1, z0),
                Vec3(x0, y0, z1),
                Vec3(x1, y0, z1),
                Vec3(x1, y1, z1),
                Vec3(x0, y1, z1),
            )
        else:
            raise ValueError("empty bounding box")

    def intersection(self, other: AbstractBoundingBox[T]) -> BoundingBox:
        """Return the bounding box of the intersection volume.

        Args:
            other: bounding box to intersect with this box

        Returns:
            the intersection box, or an empty box if the intersection volume is
            zero

        """
        new_bbox = self.__class__()
        if not self.has_intersection(other):
            return new_bbox
        s_min_x, s_min_y, s_min_z = Vec3(self.extmin)
        o_min_x, o_min_y, o_min_z = Vec3(other.extmin)
        s_max_x, s_max_y, s_max_z = Vec3(self.extmax)
        o_max_x, o_max_y, o_max_z = Vec3(other.extmax)
        new_bbox.extend(
            [
                (
                    max(s_min_x, o_min_x),
                    max(s_min_y, o_min_y),
                    max(s_min_z, o_min_z),
                ),
                (
                    min(s_max_x, o_max_x),
                    min(s_max_y, o_max_y),
                    min(s_max_z, o_max_z),
                ),
            ]
        )
        return new_bbox


class BoundingBox2d(AbstractBoundingBox[Vec2]):
    """2D bounding box.

    Args:
        vertices: iterable of ``(x, y[, z])`` compatible points or a NumPy
            array

    Raises:
        TypeError: if `vertices` contains an invalid point or a NumPy array
            does not contain real numbers

    """

    __slots__ = ("extmin", "extmax")

    def __init__(self, vertices: Optional[Iterable[UVec]] = None):
        self.extmin = Vec2(math.inf, math.inf)
        self.extmax = self.extmin
        if vertices is not None:
            try:
                self.extmin, self.extmax = extents2d(vertices)
            except ValueError:
                # No or invalid data creates an empty BoundingBox
                pass

    @property
    def is_empty(self) -> bool:
        """Return ``True`` if the bounding box is empty.

        The bounding box is empty if it is undefined or has a size of zero
        along any axis.

        """
        if self.has_data:
            sx, sy = self.size
            return sx == 0.0 or sy == 0.0
        return True

    def extend(self, vertices: Iterable[UVec]) -> None:
        """Extend the bounding box by `vertices`.

        The method validates all vertices before it changes the bounding box.
        Invalid input leaves the bounding box unchanged.

        Args:
            vertices: iterable of vertices or a NumPy array

        Raises:
            TypeError: if a vertex is not a point compatible object or a
                NumPy array does not contain real numbers
            ValueError: if a coordinate is not finite or a NumPy array has an
                invalid shape

        """
        extents = _extents2d(vertices)
        if extents is None:
            return
        extmin, extmax = extents
        if self.has_data:
            extmin = Vec2(
                min(extmin.x, self.extmin.x),
                min(extmin.y, self.extmin.y),
            )
            extmax = Vec2(
                max(extmax.x, self.extmax.x),
                max(extmax.y, self.extmax.y),
            )
        self.extmin = extmin
        self.extmax = extmax

    def inside(self, vertex: UVec) -> bool:
        """Return ``True`` if `vertex` is inside this bounding box.

        Vertices at the box border are inside.

        Args:
            vertex: point to test

        Returns:
            ``True`` if `vertex` is inside this bounding box

        Raises:
            TypeError: if `vertex` is not a point compatible object
            ValueError: if `vertex` has non-finite coordinates

        """
        v = as_vec2(vertex, "vertex")
        if not self.has_data:
            return False
        min_ = self.extmin
        max_ = self.extmax
        return (min_.x <= v.x <= max_.x) and (min_.y <= v.y <= max_.y)

    def has_intersection(self, other: AbstractBoundingBox[T]) -> bool:
        """Return ``True`` if this box intersects with `other`.

        Touching bounding boxes do not count as intersection. See also
        :meth:`has_overlap`::

            bbox1 = BoundingBox2d([(0, 0), (1, 1)])
            bbox2 = BoundingBox2d([(1, 1), (2, 2)])
            assert bbox1.has_intersection(bbox2) is False

        Args:
            other: bounding box to test

        Returns:
            ``True`` if both boxes intersect with a positive area

        """
        # Source: https://gamemath.com/book/geomtests.html#intersection_two_aabbs
        if not self.has_data or not other.has_data:
            return False
        # Check for a separating axis:
        if self.extmin.x >= other.extmax.x:
            return False
        if self.extmax.x <= other.extmin.x:
            return False
        if self.extmin.y >= other.extmax.y:
            return False
        if self.extmax.y <= other.extmin.y:
            return False
        return True

    def intersection(self, other: AbstractBoundingBox[T]) -> BoundingBox2d:
        """Return the bounding box of the intersection area.

        Args:
            other: bounding box to intersect with this box

        Returns:
            the intersection box, or an empty box if the intersection area is
            zero

        """
        new_bbox = self.__class__()
        if not self.has_intersection(other):
            return new_bbox
        s_min_x, s_min_y = Vec2(self.extmin)
        o_min_x, o_min_y = Vec2(other.extmin)
        s_max_x, s_max_y = Vec2(self.extmax)
        o_max_x, o_max_y = Vec2(other.extmax)
        new_bbox.extend(
            [
                (max(s_min_x, o_min_x), max(s_min_y, o_min_y)),
                (min(s_max_x, o_max_x), min(s_max_y, o_max_y)),
            ]
        )
        return new_bbox

    def has_overlap(self, other: AbstractBoundingBox[T]) -> bool:
        """Return ``True`` if this box intersects with `other`.

        In contrast to :meth:`has_intersection`, touching bounding boxes count
        as overlap::

            bbox1 = BoundingBox2d([(0, 0), (1, 1)])
            bbox2 = BoundingBox2d([(1, 1), (2, 2)])
            assert bbox1.has_overlap(bbox2) is True

        Args:
            other: bounding box to test

        Returns:
            ``True`` if both boxes touch or intersect

        """
        # Source: https://gamemath.com/book/geomtests.html#intersection_two_aabbs
        if not self.has_data or not other.has_data:
            return False
        # Check for a separating axis:
        if self.extmin.x > other.extmax.x:
            return False
        if self.extmax.x < other.extmin.x:
            return False
        if self.extmin.y > other.extmax.y:
            return False
        if self.extmax.y < other.extmin.y:
            return False
        return True


def _extents3d(vertices: Iterable[UVec]) -> tuple[Vec3, Vec3] | None:
    if isinstance(vertices, np.ndarray):
        array = as_vec3_array(vertices)
        if len(array) == 0:
            return None
        return Vec3(array.min(axis=0)), Vec3(array.max(axis=0))
    points = as_vec3_list(vertices)
    if not points:
        return None
    xmin = ymin = zmin = math.inf
    xmax = ymax = zmax = -math.inf
    for point in points:
        xmin = min(xmin, point.x)
        ymin = min(ymin, point.y)
        zmin = min(zmin, point.z)
        xmax = max(xmax, point.x)
        ymax = max(ymax, point.y)
        zmax = max(zmax, point.z)
    return Vec3(xmin, ymin, zmin), Vec3(xmax, ymax, zmax)


def _extents2d(vertices: Iterable[UVec]) -> tuple[Vec2, Vec2] | None:
    if isinstance(vertices, np.ndarray):
        array = as_vec2_array(vertices)
        if len(array) == 0:
            return None
        return Vec2(array.min(axis=0)), Vec2(array.max(axis=0))
    points = as_vec2_list(vertices)
    if not points:
        return None
    xmin = ymin = math.inf
    xmax = ymax = -math.inf
    for point in points:
        xmin = min(xmin, point.x)
        ymin = min(ymin, point.y)
        xmax = max(xmax, point.x)
        ymax = max(ymax, point.y)
    return Vec2(xmin, ymin), Vec2(xmax, ymax)


def extents3d(vertices: Iterable[UVec]) -> tuple[Vec3, Vec3]:
    """Return the extents of the bounding box as an (extmin, extmax) tuple.

    Args:
        vertices: iterable of ``(x, y, z)`` compatible points or a 2D NumPy
            array with at least 2 columns

    Returns:
        the minimum and maximum corners of the bounding box

    Raises:
        TypeError: if a vertex is not a point compatible object or a NumPy
            array does not contain real numbers
        ValueError: if a coordinate is not finite, a NumPy array has an
            invalid shape, or no vertices are given

    """
    extents = _extents3d(vertices)
    if extents is None:
        raise ValueError("no vertices given")
    return extents


def extents2d(vertices: Iterable[UVec]) -> tuple[Vec2, Vec2]:
    """Return the extents of the bounding box as an (extmin, extmax) tuple.

    Args:
        vertices: iterable of ``(x, y)`` compatible points or a 2D NumPy
            array with at least 2 columns

    Returns:
        the minimum and maximum corners of the bounding box

    Raises:
        TypeError: if a vertex is not a point compatible object or a NumPy
            array does not contain real numbers
        ValueError: if a coordinate is not finite, a NumPy array has an
            invalid shape, or no vertices are given

    """
    extents = _extents2d(vertices)
    if extents is None:
        raise ValueError("no vertices given")
    return extents
