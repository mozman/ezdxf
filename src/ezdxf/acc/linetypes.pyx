# cython: language_level=3
# Copyright (c) 2022-2026, Manfred Moitzi
# License: MIT License
from typing import Iterable, Iterator, TYPE_CHECKING
from cpython.mem cimport PyMem_Malloc, PyMem_Free
from libc.math cimport isfinite
from libc.stdint cimport SIZE_MAX
from .vector cimport Vec3, v3_isclose, v3_sub, v3_add, v3_mul, v3_magnitude
from ezdxf.render._linetypes import _normalize_dashes

if TYPE_CHECKING:
    from ezdxf.math import UVec

__all__ = ["_LineTypeRenderer"]
LineSegment = tuple[Vec3, Vec3]

cdef extern from "constants.h":
    const double ABS_TOL
    const double REL_TOL


cdef enum:
    MAX_DASH_PIECES = 100000


cdef inline void _validate_finite(Vec3 vector) except *:
    if not isfinite(vector.x) or not isfinite(vector.y) or not isfinite(vector.z):
        raise ValueError("coordinates must be finite")


cdef class _LineTypeRenderer:
    """Renders a line segment as multiple short segments according to a line
    pattern.

    The simplified line pattern is a sequence of dash lengths in drawing
    units. Positive values are dashes, ``0.0`` values are points, and the
    elements alternate between dashes and gaps. The renderer normalizes the
    pattern at construction:

    - Values must be finite and non-negative real numbers.
    - Values smaller than `ABS_TOL` are set to ``0.0``.
    - An odd pattern with more than one element gets a trailing ``0.0`` gap.
    - A pattern with more than one element must contain a non-zero length.
    - An empty or single-element pattern renders a solid line.

    The renderer rejects a line segment when the estimated number of pattern
    pieces exceeds 100,000. This limit prevents excessive work and memory use
    for extreme finite segment lengths.

    Args:
        dashes: iterable of real numbers, dash-gap-dash-gap-...

    Raises:
        TypeError: `dashes` is not an iterable of real numbers or is a string,
            bytes object, or buffer.
        ValueError: a dash length is negative or not finite, or a non-solid
            pattern contains only zero lengths.

    Attributes:
        is_solid: ``True`` for an empty or single-element pattern. The
            attribute is read-only.

    """

    cdef double *_buffer
    cdef readonly tuple _dashes
    cdef readonly double _cycle_length
    cdef readonly Py_ssize_t _dash_count
    cdef readonly bint is_solid
    cdef readonly bint _is_dash
    cdef readonly Py_ssize_t _current_dash
    cdef readonly double _current_dash_length

    def __cinit__(self, *args, **kwargs):
        self._buffer = NULL
        self._dashes = ()
        self._cycle_length = 0.0
        self._dash_count = 0
        self.is_solid = True
        self._is_dash = False
        self._current_dash = 0
        self._current_dash_length = 0.0

    def __init__(self, dashes: Iterable[float]):
        cdef tuple pattern = _normalize_dashes(dashes)
        cdef Py_ssize_t count = len(pattern)
        cdef Py_ssize_t i
        cdef double *buffer = NULL
        cdef double cycle_length = 0.0
        cdef size_t size

        if count > 0:
            if <size_t> count > SIZE_MAX // sizeof(double):
                raise MemoryError("line pattern is too large")
            size = <size_t> count * sizeof(double)
            buffer = <double *> PyMem_Malloc(size)
            if buffer == NULL:
                raise MemoryError("memory allocation failed")
            for i in range(count):
                buffer[i] = <double> pattern[i]
                cycle_length += buffer[i]

        if self._buffer != NULL:
            PyMem_Free(self._buffer)
        self._buffer = buffer
        self._dashes = pattern
        self._cycle_length = cycle_length
        self._dash_count = count
        self.is_solid = True
        self._is_dash = False
        self._current_dash = 0
        self._current_dash_length = 0.0
        if count > 1:
            self.is_solid = False
            self._current_dash_length = self._buffer[0]
            self._is_dash = True

    def __dealloc__(self):
        if self._buffer != NULL:
            PyMem_Free(self._buffer)
            self._buffer = NULL

    def line_segment(self, start: UVec, end: UVec) -> Iterator[LineSegment]:
        """Yields the line from `start` to `end` according to the stored line
        pattern.

        The method yields dashes and points, but not gaps. A dash of length
        zero is yielded as a point. The renderer state advances lazily while
        the caller iterates over the result.

        Args:
            start: start point of the line.
            end: end point of the line.

        Yields:
            Line segments as ``(start, end)`` tuples of
            :class:`~ezdxf.math.Vec3`.

        Raises:
            TypeError: `start` or `end` is not a valid point.
            ValueError: `start` or `end` has non-finite coordinates, the
                segment length is not finite, or the segment exceeds the
                pattern piece limit.

        """
        cdef Vec3 v3_start = Vec3(start)
        cdef Vec3 v3_end = Vec3(end)
        cdef Vec3 segment_vec, segment_dir, piece_end
        cdef double segment_length, remaining, dash_length, piece_length
        cdef double estimated_pieces
        cdef bint is_dash

        _validate_finite(v3_start)
        _validate_finite(v3_end)
        if self.is_solid or v3_isclose(v3_start, v3_end, REL_TOL, ABS_TOL):
            yield v3_start, v3_end
            return

        segment_vec = v3_sub(v3_end, v3_start)
        segment_length = v3_magnitude(segment_vec)
        if not isfinite(segment_length):
            raise ValueError("segment length must be finite")
        if segment_length == 0.0:
            yield v3_start, v3_end
            return
        if not isfinite(self._cycle_length):
            estimated_pieces = 2.0 * self._dash_count
        elif self._cycle_length <= 0.0:
            raise ValueError("line pattern must contain a non-zero dash length")
        else:
            estimated_pieces = (
                segment_length / self._cycle_length + 2.0
            ) * self._dash_count
        if estimated_pieces > MAX_DASH_PIECES:
            raise ValueError("line segment exceeds the pattern piece limit")
        segment_dir = v3_mul(segment_vec, 1.0 / segment_length)  # normalize

        remaining = segment_length
        while remaining > 0.0:
            dash_length = self._current_dash_length
            if remaining <= dash_length:
                self._current_dash_length -= remaining
                is_dash = self._is_dash
                if self._current_dash_length < ABS_TOL:
                    self._cycle_dashes()
                piece_length = remaining
                remaining = 0.0
            else:
                self._current_dash_length = 0.0
                is_dash = self._is_dash
                self._cycle_dashes()
                piece_length = dash_length
                remaining -= dash_length
            piece_end = v3_add(v3_start, v3_mul(segment_dir, piece_length))
            if is_dash:
                yield v3_start, piece_end
            v3_start = piece_end

    cdef void _cycle_dashes(self) except *:
        if self._dash_count == 0:
            raise RuntimeError("cannot cycle an empty line pattern")
        self._current_dash += 1
        if self._current_dash >= self._dash_count:
            self._current_dash = 0
        self._current_dash_length = self._buffer[self._current_dash]
        self._is_dash = not self._is_dash
