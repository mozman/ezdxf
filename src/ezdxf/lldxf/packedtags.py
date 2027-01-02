# Copyright (c) 2018-2027 Manfred Moitzi
# License: MIT License
from __future__ import annotations
from copy import deepcopy
from typing import Iterable, MutableSequence, Sequence, Iterator
from typing_extensions import Self, overload
from array import array
import numpy as np
import numpy.typing as npt

from ezdxf.lldxf.tagwriter import AbstractTagWriter
from ezdxf.math import Matrix44
from ezdxf.tools.indexing import Index


class TagList:
    """Store data in a Python ``list``."""

    __slots__ = ("values",)

    def __init__(self, data: Iterable | None = None):
        self.values: MutableSequence = [] if data is None else list(data)

    def clone(self) -> Self:
        """Return a deep copy."""
        return self.__class__(data=deepcopy(self.values))


class TagArray(TagList):
    """Store data in an :class:`array.array`. The class variable ``DTYPE``
    defines the array type.
    """

    __slots__ = ()
    # Defines the data type of array.array()
    DTYPE = "i"

    def __init__(self, data: Iterable | None = None):
        self.values: array = array(self.DTYPE, [] if data is None else data)


def _empty_vertex_array(size: int) -> npt.NDArray[np.float64]:
    return np.empty((0, size), dtype=np.float64)


def _normalize_vertices(
    data: Iterable[Sequence[float]] | None, size: int
) -> npt.NDArray[np.float64]:
    if data is None:
        return _empty_vertex_array(size)
    if isinstance(data, np.ndarray):
        if data.size == 0:
            if data.ndim > 2 or (data.ndim == 2 and data.shape[1] != size):
                raise ValueError(
                    f"invalid vertex data shape, expected (n, {size}), got {data.shape}"
                )
            return _empty_vertex_array(size)
        source: npt.NDArray | list[Sequence[float]] = data
    else:
        materialized = list(data)
        if not materialized:
            return _empty_vertex_array(size)
        source = materialized
    try:
        values = np.array(source, dtype=np.float64, order="C", copy=True)
    except (TypeError, ValueError) as error:
        raise ValueError(f"invalid vertex data: {error}") from error
    if values.ndim != 2 or values.shape[1] != size:
        raise ValueError(
            f"invalid vertex data shape, expected (n, {size}), got {values.shape}"
        )
    if not np.isfinite(values).all():
        raise ValueError("vertex coordinates must be finite")
    return values


class VertexArray:
    """Store vertices in a 2D ``numpy.ndarray`` with shape
    ``(n, VERTEX_SIZE)``. The class variable ``VERTEX_SIZE`` defines the count
    of columns.
    """

    VERTEX_SIZE = 3
    __slots__ = ("values",)

    def __init__(self, data: Iterable[Sequence[float]] | None = None):
        self.values: npt.NDArray[np.float64] = _normalize_vertices(
            data, self.VERTEX_SIZE
        )

    def __len__(self) -> int:
        """Return the count of vertices."""
        return len(self.values)

    @overload
    def __getitem__(self, index: int) -> tuple[float, ...]: ...

    @overload
    def __getitem__(self, index: slice) -> list[tuple[float, ...]]: ...

    def __getitem__(
        self, index: int | slice
    ) -> tuple[float, ...] | list[tuple[float, ...]]:
        """Return the vertex at `index` or a list of vertices for a slice.

        Returned vertices are tuples and do not expose the internal storage.
        """
        if isinstance(index, slice):
            return [
                tuple(float(value) for value in self.values[i])
                for i in self._slicing(index)
            ]
        return tuple(float(value) for value in self.values[self._index(index)])

    def __setitem__(self, index: int, point: Sequence[float]) -> None:
        """Set the vertex at `index` to `point`. Slicing is not supported."""
        if isinstance(index, slice):
            raise TypeError("slicing not supported")
        self._set_point(self._index(index), point)

    def __delitem__(self, index: int | slice) -> None:
        """Delete the vertex at `index` or the vertices selected by a slice."""
        if isinstance(index, slice):
            self._del_points(self._slicing(index))
        else:
            self._del_points((self._index(index),))

    def __iter__(self) -> Iterator[tuple[float, ...]]:
        """Return an iterator over vertices as tuples."""
        for vertex in self.values:
            yield tuple(float(value) for value in vertex)

    def insert(self, pos: int, point: Sequence[float]) -> None:
        """Insert `point` before the vertex at `pos`.

        The `pos` argument follows the Python ``list.insert()`` rules.

        Args:
            pos: insert position
            point: vertex as a sequence of :attr:`VERTEX_SIZE` components

        Raises:
            TypeError: `pos` is not an integer
            ValueError: `point` has an invalid shape or non-finite values
        """
        pos = Index(len(self)).index(pos)
        inserted = _normalize_vertices((point,), self.VERTEX_SIZE)
        values = self.values
        if len(values) == 0:
            self.values = inserted
            return
        if pos < 0:
            pos = 0
        elif pos > len(values):
            pos = len(values)
        self.values = np.concatenate((values[:pos], inserted, values[pos:]))

    def _index(self, item) -> int:
        return Index(self).index(item, error=IndexError)

    def _slicing(self, index: slice) -> Iterable[int]:
        return Index(self).slicing(index)

    def _set_point(self, index: int, point: Sequence[float]) -> None:
        values = _normalize_vertices((point,), self.VERTEX_SIZE)
        self.values[index] = values[0]

    def _del_points(self, indices: Iterable[int]) -> None:
        delete_indices = list(indices)
        if not delete_indices:
            return
        self.values = np.delete(self.values, delete_indices, axis=0)

    def export_dxf(self, tagwriter: AbstractTagWriter, code: int = 10) -> None:
        """Write the vertices as DXF tags.

        Supported vertex sizes are 2 and 3.

        Args:
            tagwriter: target DXF tag writer
            code: group code for the x-axis of the first vertex

        Raises:
            ValueError: :attr:`VERTEX_SIZE` is not 2 or 3
        """
        if self.VERTEX_SIZE not in (2, 3):
            raise ValueError(
                f"export requires VERTEX_SIZE 2 or 3, got {self.VERTEX_SIZE}"
            )
        for vertex in self.values:
            tagwriter.write_tag2(code, float(vertex[0]))
            tagwriter.write_tag2(code + 10, float(vertex[1]))
            if self.VERTEX_SIZE > 2:
                tagwriter.write_tag2(code + 20, float(vertex[2]))

    def append(self, point: Sequence[float]) -> None:
        """Append `point`."""
        self.extend((point,))

    def extend(self, points: Iterable[Sequence[float]]) -> None:
        """Append `points` to the vertex array."""
        values = _normalize_vertices(points, self.VERTEX_SIZE)
        if len(values) == 0:
            return
        if len(self.values) == 0:
            self.values = values
        else:
            self.values = np.concatenate((self.values, values))

    def clear(self) -> None:
        """Delete all vertices."""
        self.values = _empty_vertex_array(self.VERTEX_SIZE)

    def transform(self, m: Matrix44) -> None:
        """Transform vertices in place by transformation matrix `m`.

        Raises:
            ValueError: :attr:`VERTEX_SIZE` is not 2 or 3
        """
        if self.VERTEX_SIZE not in (2, 3):
            raise ValueError(
                f"transform requires VERTEX_SIZE 2 or 3, got {self.VERTEX_SIZE}"
            )
        m.transform_array_inplace(self.values, self.VERTEX_SIZE)
