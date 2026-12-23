# Copyright (c) 2022-2024, Manfred Moitzi
# License: MIT License
from __future__ import annotations
from typing import Iterable, Iterator, Sequence
import ezdxf
from ezdxf.math import Vec2, UVec, Vec3, safe_normal_vector, OCS

from ._mapbox_earcut import earcut
from .typesafe import as_float

if ezdxf.options.use_c_ext:
    try:
        from ezdxf.acc.mapbox_earcut import earcut  # type: ignore
    except ImportError:
        pass

__all__ = [
    "mapbox_earcut_2d",
    "mapbox_earcut_3d",
]


def _as_vec2_list(items: Iterable[UVec]) -> list[Vec2]:
    try:
        return Vec2.list(items)
    except OverflowError:
        raise ValueError("must be real number, not infinite value") from None


def _as_vec3_list(items: Iterable[UVec]) -> list[Vec3]:
    try:
        points = Vec3.list(items)
    except OverflowError:
        raise ValueError("must be real number, not infinite value") from None
    for point in points:
        as_float(point.x)
        as_float(point.y)
        as_float(point.z)
    return points


def _validate_holes(holes: Iterable[Sequence[object]]) -> None:
    for hole in holes:
        if len(hole) == 2:
            raise ValueError(
                "a hole must have at least 3 points, or 1 point for a Steiner point"
            )


def mapbox_earcut_2d(
    exterior: Iterable[UVec], holes: Iterable[Iterable[UVec]] | None = None
) -> list[tuple[Vec2, Vec2, Vec2]]:
    """Triangulates a 2D polygon with holes using the Mapbox Earcut algorithm.

    The algorithm uses a modified ear slicing algorithm with z-order curve
    hashing. It handles holes, twisted polygons, degeneracies and
    self-intersections. The result is not guaranteed to be a correct
    triangulation, but the algorithm attempts to produce acceptable results
    for practical data.

    Source: https://github.com/mapbox/earcut

    Args:
        exterior: exterior ring as an iterable of :class:`Vec2` objects.
        holes: optional iterable of holes. Each hole is an iterable of
            :class:`Vec2` objects. An empty hole is ignored. A hole with one
            point is a `Steiner point`_. A hole with two points is invalid.

    Returns:
        List of triangles. Each triangle is a tuple of three :class:`Vec2`
        objects.

    Raises:
        TypeError: `exterior` or `holes` is not an iterable of valid points.
        ValueError: a coordinate is NaN, infinite, or cannot be represented
            as a finite float, or a hole has two points.

    .. _Steiner point: https://en.wikipedia.org/wiki/Steiner_point_(computational_geometry)

    """
    points = _as_vec2_list(exterior)
    holes_: list[list[Vec2]] = []
    if holes:
        holes_ = [_as_vec2_list(hole) for hole in holes]
    _validate_holes(holes_)
    return earcut(points, holes_)


def mapbox_earcut_3d(
    exterior: Iterable[UVec], holes: Iterable[Iterable[UVec]] | None = None
) -> Iterator[tuple[Vec3, Vec3, Vec3]]:
    """Triangulates a flat 3D polygon with holes using the Mapbox Earcut
    algorithm.

    The function projects the polygon into its OCS and yields triangles in WCS
    coordinates. The algorithm uses a modified ear slicing algorithm with
    z-order curve hashing. It handles holes, twisted polygons, degeneracies and
    self-intersections. The result is not guaranteed to be a correct
    triangulation, but the algorithm attempts to produce acceptable results
    for practical data.

    Source: https://github.com/mapbox/earcut

    Args:
        exterior: exterior ring as an iterable of :class:`Vec3` objects.
        holes: optional iterable of holes. Each hole is an iterable of
            :class:`Vec3` objects. An empty hole is ignored. A hole with one
            point is a `Steiner point`_. A hole with two points is invalid.

    Yields:
        Tuples of three :class:`Vec3` objects.

    Raises:
        TypeError: `exterior` or `holes` is not an iterable of valid points.
        ValueError: a coordinate is NaN, infinite, or cannot be represented
            as a finite float, or a hole has two points.
        ZeroDivisionError: normal vector calculation failed.

    .. _Steiner point: https://en.wikipedia.org/wiki/Steiner_point_(computational_geometry)

    """
    polygon = _as_vec3_list(exterior)
    if polygon and polygon[0].isclose(polygon[-1]):
        polygon.pop()
    holes_3d: list[list[Vec3]] = []
    if holes:
        holes_3d = [_as_vec3_list(hole) for hole in holes]
    holes_3d = [hole for hole in holes_3d if hole]
    _validate_holes(holes_3d)
    count = len(polygon)
    if count < 3:
        return
    if count == 3 and not holes_3d:
        yield polygon[0], polygon[1], polygon[2]
        return

    ocs = OCS(safe_normal_vector(polygon))
    elevation = ocs.from_wcs(polygon[0]).z
    exterior_ocs = list(ocs.points_from_wcs(polygon))
    holes_ocs = [list(ocs.points_from_wcs(hole)) for hole in holes_3d]

    # Vec3 supports the _Point protocol in _mapbox_earcut.py
    # required attributes: x, y
    for triangle in earcut(exterior_ocs, holes_ocs):
        yield tuple(ocs.points_to_wcs(Vec3(v.x, v.y, elevation) for v in triangle))
