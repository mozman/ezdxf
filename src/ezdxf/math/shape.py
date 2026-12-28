# Copyright (c) 2019-2026 Manfred Moitzi
# License: MIT License
from __future__ import annotations
from typing import Iterable, Optional, TYPE_CHECKING, overload
import math

import numpy as np
import numpy.typing as npt

from ezdxf.math import Vec2, UVec, Matrix44
from .typesafe import as_float, as_int
from .typesafe_vectors import as_vec2, as_vec2_array, as_vec2_list


__all__ = ["Shape2d"]

if TYPE_CHECKING:
    from ezdxf.math import BoundingBox2d


def _validated_vertices(
    vertices: Optional[Iterable[UVec]],
) -> npt.NDArray[np.float64]:
    if vertices is None:
        return np.empty((0, 2), dtype=np.float64)
    if isinstance(vertices, np.ndarray):
        array = as_vec2_array(vertices, "vertices")
        return np.array(array, dtype=np.float64, copy=True, order="C")
    points = as_vec2_list(vertices, "vertices")
    if not points:
        return np.empty((0, 2), dtype=np.float64)
    return np.array([(point.x, point.y) for point in points], dtype=np.float64)


class Shape2d:
    """Construction tools for 2D shapes.

    The shape stores a sequence of 2D vertices in a ``float64`` NumPy array
    with shape ``(n, 2)``. The class validates finite vertex coordinates at
    construction and extension.

    Args:
        vertices: iterable of :class:`Vec2` compatible objects or a 2D NumPy
            array with at least 2 columns

    Raises:
        TypeError: if a vertex is not a point compatible object, or a NumPy
            array does not contain real numbers
        ValueError: if a vertex has non-finite coordinates or cannot be
            represented as a finite float, or a NumPy array is not a 2D array
            with at least 2 columns

    """

    def __init__(self, vertices: Optional[Iterable[UVec]] = None):
        from ezdxf.npshapes import NumpyPoints2d

        self.np_vertices = NumpyPoints2d._from_array(_validated_vertices(vertices))

    @property
    def vertices(self) -> list[Vec2]:
        """Return the shape vertices as a list of :class:`Vec2` objects."""
        return self.np_vertices.vertices()

    @property
    def bounding_box(self) -> BoundingBox2d:
        """Return the bounding box of the shape.

        Raises:
            EmptyShapeError: if the shape has no vertices

        """
        return self.np_vertices.bbox()

    def copy(self) -> Shape2d:
        """Return a copy of the shape."""
        clone = self.__class__()
        clone.np_vertices = self.np_vertices.clone()
        return clone

    __copy__ = copy

    def translate(self, vector: UVec) -> None:
        """Translate the shape by `vector`.

        Args:
            vector: translation vector as :class:`Vec2` compatible object

        Raises:
            TypeError: if `vector` is not a point compatible object
            ValueError: if `vector` has non-finite coordinates or cannot be
                represented as a finite float

        """
        offset = as_vec2(vector, "vector")
        self.np_vertices.transform_inplace(Matrix44.translate(offset.x, offset.y, 0))

    def scale(self, sx: float = 1.0, sy: float = 1.0) -> None:
        """Scale the shape by `sx` on the x-axis and `sy` on the y-axis.

        Args:
            sx: scale factor on the x-axis
            sy: scale factor on the y-axis

        Raises:
            TypeError: if `sx` or `sy` is not a real number
            ValueError: if `sx` or `sy` is not finite or out of range

        """
        _sx = as_float(sx, "sx")
        _sy = as_float(sy, "sy")
        self.np_vertices.transform_inplace(Matrix44.scale(_sx, _sy, 1))

    def scale_uniform(self, scale: float) -> None:
        """Scale the shape uniformly by `scale` on the x- and y-axes.

        Args:
            scale: uniform scale factor

        Raises:
            TypeError: if `scale` is not a real number
            ValueError: if `scale` is not finite or out of range

        """
        _scale = as_float(scale, "scale")
        self.np_vertices.transform_inplace(Matrix44.scale(_scale, _scale, 1))

    def rotate(self, angle: float, center: Optional[UVec] = None) -> None:
        """Rotate the shape around `center` by `angle` in degrees.

        Args:
            angle: rotation angle in degrees
            center: optional rotation center as :class:`Vec2` compatible
                object; the default is the origin

        Raises:
            TypeError: if `angle` is not a real number, or `center` is not a
                point compatible object
            ValueError: if `angle` is not finite or out of range, or `center`
                has non-finite coordinates or cannot be represented as a
                finite float

        """
        _angle = math.radians(as_float(angle, "angle"))
        _center = None if center is None else as_vec2(center, "center")
        self._rotate_rad(_angle, _center)

    def rotate_rad(self, angle: float, center: Optional[UVec] = None) -> None:
        """Rotate the shape around `center` by `angle` in radians.

        Rotation around a center uses a local origin to preserve precision at
        large coordinates.

        Args:
            angle: rotation angle in radians
            center: optional rotation center as :class:`Vec2` compatible
                object; the default is the origin

        Raises:
            TypeError: if `angle` is not a real number, or `center` is not a
                point compatible object
            ValueError: if `angle` is not finite or out of range, or `center`
                has non-finite coordinates or cannot be represented as a
                finite float

        """
        _angle = as_float(angle, "angle")
        _center = None if center is None else as_vec2(center, "center")
        self._rotate_rad(_angle, _center)

    def _rotate_rad(self, angle: float, center: Vec2 | None) -> None:
        rotation = Matrix44.z_rotate(angle)
        if center is None:
            self.np_vertices.transform_inplace(rotation)
            return
        self.np_vertices.transform_inplace(Matrix44.translate(-center.x, -center.y, 0))
        self.np_vertices.transform_inplace(rotation)
        self.np_vertices.transform_inplace(Matrix44.translate(center.x, center.y, 0))

    def offset(self, offset: float, closed: bool = False) -> Shape2d:
        """Return a new offset shape.

        The function calculates the offset vertices with
        :func:`ezdxf.math.offset_vertices_2d`. Exact duplicate consecutive
        vertices are skipped. Adjacent collinear segments in opposite
        directions, a 180 degree turn, or a U-turn can produce unexpected
        results.

        Args:
            offset: line offset perpendicular to the direction of the shape
                segments defined by the vertex order. A value > ``0`` is left
                of the line segment, a value < ``0`` is right of the line
                segment.
            closed: ``True`` to handle the shape as a closed polygon

        Returns:
            a new :class:`Shape2d` object with the offset vertices

        Raises:
            TypeError: if `offset` is not a real number, or an input is not a
                point compatible object
            ValueError: if `offset` is not finite, fewer than 2 distinct
                vertices remain, no non-zero length segment remains, or a
                result vertex is not finite

        """
        from ezdxf.math.offset2d import offset_vertices_2d

        return self.__class__(
            offset_vertices_2d(
                self.np_vertices.vertices(), offset=offset, closed=closed
            )
        )

    def convex_hull(self) -> Shape2d:
        """Return the convex hull as a new shape.

        The method calculates the convex hull with
        :func:`ezdxf.math.convex_hull_2d`. Three or more collinear vertices
        return a degenerate closed hull, and the first and last vertex of the
        result are equal.

        Returns:
            a new :class:`Shape2d` object with the convex hull vertices

        Raises:
            TypeError: if a vertex is not a point compatible object
            ValueError: if a vertex has non-finite coordinates or fewer than
                3 unique 2D vertices are available

        """
        from ezdxf.math.construct2d import convex_hull_2d

        return self.__class__(convex_hull_2d(self.np_vertices.vertices()))

    # Sequence interface
    def __len__(self) -> int:
        """Return the number of vertices."""
        return len(self.np_vertices)

    @overload
    def __getitem__(self, item: int) -> Vec2: ...
    @overload
    def __getitem__(self, item: slice) -> list[Vec2]: ...
    def __getitem__(self, item: int | slice) -> Vec2 | list[Vec2]:
        """Return a vertex by index or a list of vertices by slice.

        Args:
            item: vertex index or slice

        Returns:
            a :class:`Vec2` object for an integer index, or a list of
            :class:`Vec2` objects for a slice

        Raises:
            TypeError: if `item` is not an integer or slice

        """
        np_vertices = self.np_vertices.np_vertices()
        if isinstance(item, slice):
            return Vec2.list(np_vertices[item])
        return Vec2(np_vertices[as_int(item, "item")])

    def append(self, vertex: UVec) -> None:
        """Append a single vertex.

        Args:
            vertex: vertex as :class:`Vec2` compatible object

        Raises:
            TypeError: if `vertex` is not a point compatible object
            ValueError: if `vertex` has non-finite coordinates or cannot be
                represented as a finite float

        """
        self.extend((vertex,))

    def extend(self, vertices: Iterable[UVec]) -> None:
        """Append multiple vertices.

        The method validates all vertices before it modifies the shape. A
        NumPy array can have extra columns; the method ignores columns after
        the second column.

        Args:
            vertices: iterable of vertices as :class:`Vec2` compatible objects
                or a 2D NumPy array with at least 2 columns

        Raises:
            TypeError: if a vertex is not a point compatible object, or a
                NumPy array does not contain real numbers
            ValueError: if a vertex has non-finite coordinates or cannot be
                represented as a finite float, or a NumPy array is not a 2D
                array with at least 2 columns

        """
        from ezdxf.npshapes import NumpyPoints2d

        if isinstance(vertices, np.ndarray):
            append_vertices = as_vec2_array(vertices, "vertices")
            if len(append_vertices) == 0:
                return
            array = np.concatenate(
                (self.np_vertices.np_vertices(), append_vertices), axis=0
            )
        else:
            points = as_vec2_list(vertices, "vertices")
            if not points:
                return
            current = self.np_vertices.np_vertices()
            array = np.empty((len(current) + len(points), 2), dtype=np.float64)
            array[: len(current)] = current
            array[len(current) :] = [(point.x, point.y) for point in points]
        self.np_vertices = NumpyPoints2d._from_array(array)
