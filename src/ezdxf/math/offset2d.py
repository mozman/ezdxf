# Copyright (c) 2019-2026, Manfred Moitzi
# License: MIT License
from __future__ import annotations
import math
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
    translated to a local origin before calculation. Very large coordinates
    are scaled to avoid overflow. A :class:`ValueError` is raised if a result
    vertex is not finite.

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
            has an invalid shape, fewer than 2 vertices are provided, no
            non-zero length segment remains, or a result vertex is not finite

    """
    _vertices = as_vec2_list(vertices, "vertices")
    _offset = as_float(offset, "offset")
    if len(_vertices) < 2:
        raise ValueError("2 or more vertices required.")

    local_vertices, origin, scale = _localize_vertices(_vertices)
    local_vertices = _prepare_vertices(local_vertices, closed)
    offset_scaled = _offset / scale
    if not math.isfinite(offset_scaled):
        raise ValueError("offset geometry produces a non-finite offset value")

    offset_segments = []
    for start, end in zip(local_vertices[:-1], local_vertices[1:]):
        segment = _offset_segment(start, end, offset_scaled)
        if segment is not None:
            offset_segments.append(segment)
    if not offset_segments:
        raise ValueError("2 or more distinct vertices required.")

    if closed:  # insert last segment also as first segment
        offset_segments.insert(0, offset_segments[-1])

    local_points = _intersection_points(offset_segments, closed)
    world_points = [_to_world(point, origin, scale) for point in local_points]
    for point in world_points:
        yield point


def _localize_vertices(vertices: list[Vec2]) -> tuple[list[Vec2], Vec2, float]:
    origin = vertices[0]
    local = [Vec2(v.x - origin.x, v.y - origin.y) for v in vertices]
    if _has_finite_local_geometry(local):
        return local, origin, 1.0

    scale = max(max(abs(v.x), abs(v.y)) for v in vertices)
    scaled_origin = Vec2(origin.x / scale, origin.y / scale)
    local = [
        Vec2(v.x / scale - scaled_origin.x, v.y / scale - scaled_origin.y)
        for v in vertices
    ]
    return local, scaled_origin, scale


def _has_finite_local_geometry(vertices: list[Vec2]) -> bool:
    max_abs = 0.0
    for vertex in vertices:
        if not (math.isfinite(vertex.x) and math.isfinite(vertex.y)):
            return False
        max_abs = max(max_abs, abs(vertex.x), abs(vertex.y))
    if max_abs > 0.0 and not math.isfinite(max_abs * 2.0):
        return False
    for start, end in zip(vertices[:-1], vertices[1:]):
        if not (
            math.isfinite(end.x - start.x) and math.isfinite(end.y - start.y)
        ):
            return False
    return True


def _prepare_vertices(vertices: list[Vec2], closed: bool) -> list[Vec2]:
    unique = [vertices[0]]
    for vertex in vertices[1:]:
        previous = unique[-1]
        if vertex.x != previous.x or vertex.y != previous.y:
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


def _offset_segment(
    start: Vec2, end: Vec2, offset: float
) -> tuple[Vec2, Vec2] | None:
    delta = end - start
    if delta.x == 0.0 and delta.y == 0.0:
        return None
    offset_vec = delta.orthogonal().normalize(offset)
    if not (math.isfinite(offset_vec.x) and math.isfinite(offset_vec.y)):
        raise ValueError("offset geometry produces a non-finite offset vector")
    offset_start = start + offset_vec
    offset_end = end + offset_vec
    if not (_is_finite(offset_start) and _is_finite(offset_end)):
        raise ValueError("offset geometry produces a non-finite segment")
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
                if end1.x != start2.x or end1.y != start2.y:
                    # It is a U-turn by 180 degrees and creates an additional
                    # vertex.
                    points.append(start2)
            else:
                if not _is_finite(point):
                    raise ValueError(
                        "offset geometry produces a non-finite intersection"
                    )
                points.append(point)

    # Last offset vertex is the end point of the last segment for open shapes:
    if not closed:
        points.append(offset_segments[-1][1])

    for point in points:
        if not _is_finite(point):
            raise ValueError("offset geometry produces a non-finite vertex")
    return points


def _is_finite(point: Vec2) -> bool:
    return math.isfinite(point.x) and math.isfinite(point.y)


def _to_world(point: Vec2, origin: Vec2, scale: float) -> Vec2:
    if scale == 1.0:
        result = Vec2(origin.x + point.x, origin.y + point.y)
    else:
        result = Vec2(
            (origin.x + point.x) * scale,
            (origin.y + point.y) * scale,
        )
    if not _is_finite(result):
        raise ValueError("offset geometry produces a non-finite vertex")
    return result
