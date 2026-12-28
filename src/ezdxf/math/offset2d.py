# Copyright (c) 2019-2026, Manfred Moitzi
# License: MIT License
from __future__ import annotations
from typing import Iterable
from ezdxf.math import Vec2, UVec
from ezdxf.math.line import ConstructionRay, ParallelRaysError
from .typesafe import as_float
from .typesafe_vectors import as_vec2_list


__all__ = ["offset_vertices_2d"]


def offset_vertices_2d(
    vertices: Iterable[UVec], offset: float, closed: bool = False
) -> Iterable[Vec2]:
    """Yield vertices of the offset line to the shape defined by `vertices`.

    The source shape consists of straight segments in the xy-plane. The
    function ignores the z-axis of the input vertices. Set `closed` to
    ``True`` to handle the shape as a closed polygon. The function adds an
    implicit closing segment from the last vertex to the first vertex and
    yields the intersections of the first and last offset segments. Equal
    first and last vertices are allowed for closed shapes, and the duplicate
    closing vertex is skipped. For open shapes, the vertex order defines an
    open line without a closing segment. Equal first and last vertices do not
    close an open shape automatically.

    The function skips exact duplicate consecutive vertices. Coordinates are
    translated to a local origin before calculation.

    .. warning::

        Adjacent collinear segments in opposite directions, a turn by 180
        degrees or U-turn, can produce unexpected results.

    Args:
        vertices: source shape defined by vertices as :class:`Vec2` or
            :class:`Vec3` compatible objects, or a 2D NumPy array with at
            least 2 columns
        offset: line offset perpendicular to the direction of the shape
            segments defined by the vertex order. A value > ``0`` is left of
            the line segment, a value < ``0`` is right of the line segment.
        closed: ``True`` to handle the shape as a closed polygon

    Yields:
        offset vertices as :class:`Vec2` objects

    Raises:
        TypeError: if `vertices` contains an invalid point, a NumPy array
            does not contain real numbers, or `offset` is not a real number
        ValueError: if coordinates or `offset` are not finite, a NumPy array
            has an invalid shape, fewer than 2 vertices are provided, or
            fewer than 2 distinct vertices remain

    """
    _vertices = as_vec2_list(vertices, "vertices")
    _offset = as_float(offset, "offset")
    if len(_vertices) < 2:
        raise ValueError("2 or more vertices required.")

    local_vertices, origin = _localize_vertices(_vertices)
    local_vertices = _prepare_vertices(local_vertices, closed)

    offset_segments = []
    for start, end in zip(local_vertices[:-1], local_vertices[1:]):
        segment = _offset_segment(start, end, _offset)
        if segment is not None:
            offset_segments.append(segment)
    if not offset_segments:
        raise ValueError("2 or more distinct vertices required.")

    if closed:  # insert last segment also as first segment
        offset_segments.insert(0, offset_segments[-1])

    local_points = _intersection_points(offset_segments, closed)
    for point in local_points:
        yield origin + point


def _localize_vertices(vertices: list[Vec2]) -> tuple[list[Vec2], Vec2]:
    origin = vertices[0]
    return [v - origin for v in vertices], origin


def _prepare_vertices(vertices: list[Vec2], closed: bool) -> list[Vec2]:
    unique = [vertices[0]]
    for vertex in vertices[1:]:
        previous = unique[-1]
        if vertex != previous:
            unique.append(vertex)

    if closed:
        if len(unique) > 1 and unique[0] == unique[-1]:
            unique.pop()
        if len(unique) < 2:
            raise ValueError("2 or more distinct vertices required.")
        unique.append(unique[0])
    elif len(unique) < 2:
        raise ValueError("2 or more distinct vertices required.")
    return unique


def _offset_segment(start: Vec2, end: Vec2, offset: float) -> tuple[Vec2, Vec2] | None:
    delta = end - start
    if delta.x == 0.0 and delta.y == 0.0:
        return None
    offset_vec = delta.orthogonal().normalize(offset)
    offset_start = start + offset_vec
    offset_end = end + offset_vec
    if offset_start == offset_end:
        raise ValueError("offset geometry produces a zero-length segment")
    return offset_start, offset_end


def _intersection_points(
    offset_segments: list[tuple[Vec2, Vec2]], closed: bool
) -> list[Vec2]:
    points: list[Vec2] = []
    # First offset vertex is the start point of the first segment for open
    # shapes:
    if not closed:
        points.append(offset_segments[0][0])

    if len(offset_segments) > 1:
        for (start1, end1), (start2, end2) in zip(
            offset_segments[:-1], offset_segments[1:]
        ):
            try:  # the usual case
                point = ConstructionRay(start1, end1).intersect(
                    ConstructionRay(start2, end2)
                )
            except ParallelRaysError:  # collinear segments
                points.append(end1)
                if end1 != start2:
                    # It is a U-turn by 180 degrees and creates an additional
                    # vertex.
                    points.append(start2)
            else:
                points.append(point)

    # Last offset vertex is the end point of the last segment for open shapes:
    if not closed:
        points.append(offset_segments[-1][1])

    return points
