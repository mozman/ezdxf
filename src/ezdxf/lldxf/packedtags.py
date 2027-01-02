# Copyright (c) 2018-2027 Manfred Moitzi
# License: MIT License
from __future__ import annotations
from collections.abc import Mapping, Set
from copy import deepcopy
from typing import Any, Iterable, MutableSequence, Sequence, Iterator
from typing_extensions import Self, overload
from array import array
import numpy as np
import numpy.typing as npt

from ezdxf.lldxf.tagwriter import AbstractTagWriter
from ezdxf.math import Matrix44
from ezdxf.math.typesafe import as_float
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


_NON_REAL_TYPES = (
    bool,
    np.bool_,
    complex,
    np.complexfloating,
    str,
    bytes,
    bytearray,
)


def _empty_vertex_array(size: int) -> npt.NDArray[np.float64]:
    return np.empty((0, size), dtype=np.float64)


def _is_real_dtype(dtype: np.dtype) -> bool:
    return np.dtype(dtype).kind in "iuf"


def _non_real_error(value: Any) -> TypeError:
    return TypeError(
        f"vertex coordinate must be a real number, not {type(value).__name__}"
    )


def _non_real_data_error(value: Any) -> TypeError:
    return TypeError(
        f"vertex data must contain real numbers, not {type(value).__name__}"
    )


def _as_real_coordinate(value: Any) -> float:
    if isinstance(value, _NON_REAL_TYPES):
        raise _non_real_error(value)
    return as_float(value, "vertex coordinate")


def _row_components(row: Any, size: int) -> list[Any]:
    if isinstance(row, _NON_REAL_TYPES):
        raise _non_real_error(row)
    if isinstance(row, (Mapping, Set)):
        raise TypeError(
            f"vertex row must be an ordered sequence, not {type(row).__name__}"
        )
    if isinstance(row, np.ndarray):
        if not _is_real_dtype(row.dtype):
            raise TypeError("vertex data must contain real numbers")
        if row.ndim != 1:
            raise ValueError(
                f"invalid vertex data shape, expected (n, {size}), got {row.shape}"
            )
    try:
        components = list(row)
    except TypeError:
        row_type = type(row)
        if hasattr(row_type, "__float__") or hasattr(row_type, "__index__"):
            raise ValueError(
                f"invalid vertex data shape, expected (n, {size}), got 1D data"
            ) from None
        raise TypeError("vertex row must be a sequence of real numbers") from None
    if len(components) != size:
        raise ValueError(
            f"invalid vertex data shape, expected (n, {size}), "
            f"got row of length {len(components)}"
        )
    return components


def _is_fast_row_input(rows: list[Any], size: int) -> bool:
    # Plain Python float and int rows can be converted directly. The exact
    # type check rejects bool values because bool is a subclass of int.
    for row in rows:
        if type(row) not in (list, tuple) or len(row) != size:
            return False
        for value in row:
            if type(value) not in (float, int):
                return False
    return True


def _normalize_vertices(
    data: Iterable[Sequence[float]] | None, size: int
) -> npt.NDArray[np.float64]:
    if data is None:
        return _empty_vertex_array(size)
    if isinstance(data, np.ndarray):
        if not _is_real_dtype(data.dtype):
            raise TypeError("vertex data must contain real numbers")
        if data.ndim != 2 or data.shape[1] != size:
            raise ValueError(
                f"invalid vertex data shape, expected (n, {size}), got {data.shape}"
            )
        if data.size == 0:
            return _empty_vertex_array(size)
        values = np.array(data, dtype=np.float64, order="C", copy=True)
        if not np.isfinite(values).all():
            raise ValueError("vertex coordinates must be finite")
        return values
    if isinstance(data, _NON_REAL_TYPES):
        raise _non_real_data_error(data)
    if isinstance(data, (Mapping, Set)):
        raise TypeError("vertex data must be an ordered iterable of vertex rows")
    try:
        materialized = list(data)
    except TypeError:
        raise TypeError("vertex data must be an iterable of vertex rows") from None
    if not materialized:
        return _empty_vertex_array(size)
    if _is_fast_row_input(materialized, size):
        try:
            values = np.array(materialized, dtype=np.float64, order="C", copy=True)
        except OverflowError:
            pass
        else:
            if not np.isfinite(values).all():
                raise ValueError("vertex coordinates must be finite")
            return values
    values = np.empty((len(materialized), size), dtype=np.float64)
    for index, row in enumerate(materialized):
        components = _row_components(row, size)
        for column, value in enumerate(components):
            values[index, column] = _as_real_coordinate(value)
    if not np.isfinite(values).all():
        raise ValueError("vertex coordinates must be finite")
    return values


class VertexArray:
    """Store vertices in a 2D ``numpy.ndarray`` with shape
    ``(n, VERTEX_SIZE)``. The class variable ``VERTEX_SIZE`` defines the count
    of columns.

    Args:
        data: ordered iterable of vertex rows with exactly
            :attr:`VERTEX_SIZE` components, or ``None`` for an empty array.
            Rows must be ordered sequences. NumPy arrays must have a floating
            or integer dtype and shape ``(n, VERTEX_SIZE)``.

    Raises:
        TypeError: `data` is not an ordered iterable of vertex rows, or it
            contains non-real values
        ValueError: a vertex row has an invalid shape, or a coordinate is not
            finite

    Direct writes to :attr:`values` bypass validation.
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
            TypeError: `pos` is not an integer, or `point` contains non-real
                values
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
