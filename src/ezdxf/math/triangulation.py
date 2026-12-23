# Copyright (c) 2022-2024, Manfred Moitzi
# License: MIT License
from __future__ import annotations
from typing import Iterable, Iterator
import ezdxf
from ezdxf.math import Vec2, UVec, Vec3, safe_normal_vector, OCS

from ._mapbox_earcut import earcut

if ezdxf.options.use_c_ext:
    try:
        from ezdxf.acc.mapbox_earcut import earcut  # type: ignore
    except ImportError:
        pass

__all__ = [
    "mapbox_earcut_2d",
    "mapbox_earcut_3d",
]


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
        ValueError: a coordinate is NaN or infinite, or a hole has two points.

    .. _Steiner point: https://en.wikipedia.org/wiki/Steiner_point_(computational_geometry)

    """
    points = Vec2.list(exterior)
    if len(points) == 0:
        return []
    holes_: list[list[Vec2]] = []
    if holes:
        holes_ = [Vec2.list(hole) for hole in holes]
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
        ValueError: a coordinate is NaN or infinite, or a hole has two points.
        ZeroDivisionError: normal vector calculation failed.

    .. _Steiner point: https://en.wikipedia.org/wiki/Steiner_point_(computational_geometry)

    """
    polygon = Vec3.list(exterior)
    if len(polygon) == 0:
        return

    if polygon[0].isclose(polygon[-1]):
        polygon.pop()
    count = len(polygon)
    if count < 3:
        return
    if count == 3:
        yield polygon[0], polygon[1], polygon[2]
        return

    ocs = OCS(safe_normal_vector(polygon))
    elevation = ocs.from_wcs(polygon[0]).z
    exterior_ocs = list(ocs.points_from_wcs(polygon))
    holes_ocs: list[list[Vec3]] = []
    if holes:
        holes_ocs = [list(ocs.points_from_wcs(hole)) for hole in holes]

    # Vec3 supports the _Point protocol in _mapbox_earcut.py
    # required attributes: x, y
    for triangle in earcut(exterior_ocs, holes_ocs):
        yield tuple(ocs.points_to_wcs(Vec3(v.x, v.y, elevation) for v in triangle))
