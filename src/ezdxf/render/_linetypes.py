# Copyright (c) 2020-2026, Manfred Moitzi
# License: MIT License
from __future__ import annotations
from functools import lru_cache
from typing import Any, Iterable, Tuple
from typing_extensions import TypeAlias
import math
from ezdxf.math import Vec3, UVec, ABS_TOL

LineSegment: TypeAlias = Tuple[Vec3, Vec3]

__all__ = ["_LineTypeRenderer", "LineSegment"]

MAX_DASH_PIECES = 100_000


def _as_float(value: Any) -> float:
    """Converts `value` to a float like the Cython double conversion.

    Rejects strings and buffer objects which Python's ``float()`` function
    parses.
    """
    if type(value) is float:
        return value
    value_type = type(value)
    if not (hasattr(value_type, "__float__") or hasattr(value_type, "__index__")):
        raise TypeError(f"must be real number, not {value_type.__name__}")
    return float(value)


def _normalize_values(pattern: tuple[Any, ...]) -> tuple[float, ...]:
    """Validates and normalizes a line pattern without caching."""
    normalized: list[float] = []
    for value in pattern:
        dash = _as_float(value)
        if not math.isfinite(dash):
            raise ValueError("dash lengths must be finite")
        if dash < 0.0:
            raise ValueError("dash lengths must be non-negative")
        if dash < ABS_TOL:
            dash = 0.0
        normalized.append(dash)

    if len(normalized) > 1:
        if len(normalized) % 2:
            normalized.append(0.0)
        if not any(normalized):
            raise ValueError("line pattern must contain a non-zero dash length")
    return tuple(normalized)


@lru_cache(maxsize=256)
def _normalize_pattern(pattern: tuple[Any, ...]) -> tuple[float, ...]:
    return _normalize_values(pattern)


def _normalize_dashes(dashes: Iterable[float]) -> tuple[float, ...]:
    """Validates and normalizes a dash pattern for the line type renderer.

    Args:
        dashes: iterable of real numbers, dash-gap-dash-gap-...

    Returns:
        Immutable tuple of validated floats.

    Raises:
        TypeError: `dashes` is not an iterable of real numbers or is a string,
            bytes object, or buffer.
        ValueError: a dash length is negative or not finite, or a non-solid
            pattern contains only zero lengths.

    """
    if isinstance(dashes, (str, bytes, bytearray, memoryview)):
        raise TypeError("invalid float sequence")
    pattern = dashes if isinstance(dashes, tuple) else tuple(dashes)
    if all(type(value) in (int, float) for value in pattern):
        return _normalize_pattern(pattern)
    return _normalize_values(pattern)


def _validate_finite(vector: Vec3) -> None:
    if not (
        math.isfinite(vector.x) and math.isfinite(vector.y) and math.isfinite(vector.z)
    ):
        raise ValueError("coordinates must be finite")


def _validate_piece_count(
    segment_length: float, cycle_length: float, dash_count: int
) -> None:
    if not math.isfinite(cycle_length):
        estimated_pieces = 2.0 * dash_count
    elif cycle_length <= 0.0:
        raise ValueError("line pattern must contain a non-zero dash length")
    else:
        estimated_pieces = (segment_length / cycle_length + 2.0) * dash_count
    if estimated_pieces > MAX_DASH_PIECES:
        raise ValueError("line segment exceeds the pattern piece limit")


class _LineTypeRenderer:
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

    def __init__(self, dashes: Iterable[float]):
        pattern = _normalize_dashes(dashes)
        self._dashes = pattern
        self._dash_count: int = len(pattern)
        self._cycle_length: float = 0.0
        for dash in pattern:
            self._cycle_length += dash
        self._is_solid: bool = True
        self._current_dash: int = 0
        self._current_dash_length: float = 0.0
        self._is_dash: bool = False
        if self._dash_count > 1:
            self._is_solid = False
            self._current_dash_length = self._dashes[0]
            self._is_dash = True

    @property
    def is_solid(self) -> bool:
        return self._is_solid

    def line_segment(self, start: UVec, end: UVec) -> Iterable[LineSegment]:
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
        _start = Vec3(start)
        _end = Vec3(end)
        _validate_finite(_start)
        _validate_finite(_end)
        if self.is_solid or _start.isclose(_end):
            yield _start, _end
            return

        segment_vec = _end - _start
        segment_length = segment_vec.magnitude
        if not math.isfinite(segment_length):
            raise ValueError("segment length must be finite")
        if segment_length == 0.0:
            yield _start, _end
            return
        _validate_piece_count(segment_length, self._cycle_length, self._dash_count)
        segment_dir = segment_vec * (1.0 / segment_length)  # normalize

        for is_dash, dash_length in self._render_dashes(segment_length):
            _end = _start + segment_dir * dash_length
            if is_dash:
                yield _start, _end
            _start = _end

    def _render_dashes(self, length: float) -> Iterable[tuple[bool, float]]:
        if not math.isfinite(length) or length < 0.0:
            raise ValueError("length must be a finite non-negative number")
        remaining = length
        while remaining > 0.0:
            dash_length = self._current_dash_length
            if remaining <= dash_length:
                self._current_dash_length -= remaining
                is_dash = self._is_dash
                if self._current_dash_length < ABS_TOL:
                    self._cycle_dashes()
                piece = remaining
                remaining = 0.0
                yield is_dash, piece
            else:
                self._current_dash_length = 0.0
                is_dash = self._is_dash
                self._cycle_dashes()
                piece = dash_length
                remaining -= dash_length
                yield is_dash, piece

    def _cycle_dashes(self):
        if self._dash_count == 0:
            raise RuntimeError("cannot cycle an empty line pattern")
        self._current_dash += 1
        if self._current_dash >= self._dash_count:
            self._current_dash = 0
        self._current_dash_length = self._dashes[self._current_dash]
        self._is_dash = not self._is_dash
