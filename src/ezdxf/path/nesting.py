# Copyright (c) 2020-2023, Manfred Moitzi
# License: MIT License
"""
This module provides "nested Polygon" detection for multiple paths.

Terminology
-----------

exterior
    creates a filled area, has counter-clockwise (ccw) winding
    exterior := Path

hole
    creates an unfilled area, has clockwise winding (cw),
    hole := Polygon

polygon
    list of nested paths:
    polygon without a hole: [path]
    polygon with 1 hole: [path, [path]]
    polygon with 2 separated holes: [path, [path], [path]]
    polygon with 2 nested holes: [path, [path, [path]]]

    polygon := [exterior, *hole]

The result is a list of polygons:

1 polygon returns: [[ext-path]]
2 separated polygons returns: [[ext-path], [ext-path, [hole-path]]]

A hole is just another polygon, some render backends may require a distinct winding
order for nested paths like: ccw-cw-ccw-cw...

[Exterior-ccw,
    [Hole-Exterior-cw,
        [Sub-Hole-ccw],
        [Sub-Hole-ccw],
    ],
    [Hole-Exterior-cw],
    [Hole-Exterior-cw],
]

The implementation has to do some expensive tests, like check if a path is
inside of another path or if paths do overlap. A goal is to reduce this costs
by using proxy objects:

Bounding Box Proxy
------------------

This implementation uses the bounding box of the path as proxy object, this is very fast
but not accurate, but can handle most of the real world scenarios, in the assumption
that most HATCHES are created from non-overlapping boundary paths.
Overlapping paths are detected, but not resolved.

The bounding box check is a prefilter. A path that passes this check is inside
the exterior path if all vertices of the flattened path are inside or on the
boundary of the flattened exterior path, and outside if no vertex is inside.
A path that is partially inside of a hole is a sub-polygon of the hole.
A path that is partially inside of a filled area is a hole, if no vertex outside
of the exterior path is farther than 5% of the path size away from the exterior
path, e.g. a HATCH island that crosses the boundary path by a small amount.
Otherwise, the path is an overlapping filled area, e.g. the crossbar of glyph "A"
in fonts with overlapping contours.
The exact check requires a flattening() method for both paths, otherwise only the
bounding box check is used.

The input paths have to implement the SupportsBoundingBox protocol, which requires
only a method bbox() that returns a BoundingBox2d instance for the path.

Sort by Area
------------

It is not possible for a path to contain another path with a larger area.

"""
from __future__ import annotations
from typing import (
    Tuple,
    Optional,
    List,
    Iterable,
    Sequence,
    Iterator,
    TypeVar,
)
from typing_extensions import TypeAlias
from collections import namedtuple
import math
from ezdxf.math import Vec2, is_point_in_polygon_2d
from ezdxf.protocols import SupportsBoundingBox


__all__ = [
    "make_polygon_structure",
    "winding_deconstruction",
    "group_paths",
    "flatten_polygons",
]


T = TypeVar("T", bound=SupportsBoundingBox)

Polygon: TypeAlias = Tuple[T, Optional[List["Polygon"]]]
BoxStruct = namedtuple("BoxStruct", "bbox, path")

# The flattening distance is relative to the size of the path bounding box:
FLATTENING_FACTOR = 1e-3
# The max. distance of a partially inside path to the exterior path, relative to the
# size of the path bounding box, to be a hole of a filled area:
OVERLAP_FACTOR = 0.05


def distance_point_polygon_2d(point: Vec2, polygon: list[Vec2]) -> float:
    """Returns the distance of `point` to the closed `polygon` boundary."""
    distance = math.inf
    for start, end in zip(polygon, polygon[1:] + polygon[:1]):
        direction = end - start
        length2 = direction.dot(direction)
        t = 0.0
        if length2 > 0.0:
            t = max(0.0, min(1.0, (point - start).dot(direction) / length2))
        distance = min(distance, point.distance(start + direction * t))
    return distance


def make_polygon_structure(paths: Iterable[T]) -> list[Polygon]:
    """Returns a recursive polygon structure from iterable `paths`, uses 2D
    bounding boxes as fast detection objects.

    """

    # Implements fast bounding box construction and fast inside check.
    def area(item: BoxStruct) -> float:
        size = item.bbox.size
        return size.x * size.y

    vertices_cache: dict[int, tuple[list[Vec2], float]] = {}

    def flattened(item: BoxStruct) -> tuple[list[Vec2], float]:
        key = id(item.path)
        if key not in vertices_cache:
            size = item.bbox.size
            distance = max(size.x, size.y, 1e-6) * FLATTENING_FACTOR
            vertices = [Vec2(v) for v in item.path.flattening(distance)]
            # Add points to long straight segments to detect overlapping paths:
            max_length = max(size.x, size.y, 1e-6) / 16
            points: list[Vec2] = vertices[:1]
            for start, end in zip(vertices, vertices[1:]):
                count = int(start.distance(end) / max_length)
                points.extend(
                    start.lerp(end, i / (count + 1)) for i in range(1, count + 1)
                )
                points.append(end)
            vertices_cache[key] = points, distance
        return vertices_cache[key]

    def is_inside(
        exterior: BoxStruct, candidate: BoxStruct, exterior_is_hole: bool
    ) -> bool:
        # Fast inside check:
        if not exterior.bbox.inside(candidate.bbox.center):
            return False
        if not (
            hasattr(exterior.path, "flattening")
            and hasattr(candidate.path, "flattening")
        ):
            return True
        # Exact inside check: the center of the candidate bounding box can be inside
        # the exterior bounding box for adjacent paths, e.g. the two parts of the
        # hole in glyph "Ø", or for overlapping paths, e.g. overlapping glyph contours.
        polygon, distance = flattened(exterior)
        if len(polygon) < 3:
            return True
        vertices, _ = flattened(candidate)
        results = [
            is_point_in_polygon_2d(v, polygon, abs_tol=distance) for v in vertices
        ]
        if all(r >= 0 for r in results):
            return True
        if not any(r > 0 for r in results):
            return False
        # The candidate is partially inside of the exterior path:
        if exterior_is_hole:
            # e.g. the stroke of glyph "Ø" overlaps the hole, the stroke is a
            # sub-polygon of the hole
            return True
        # A candidate that protrudes far out of a filled area is an overlapping
        # filled area, e.g. the crossbar of glyph "A" in fonts with overlapping
        # contours. A candidate that protrudes only a little is a hole, e.g. a
        # HATCH island that crosses the boundary path by a small amount.
        size = candidate.bbox.size
        max_distance = max(size.x, size.y) * OVERLAP_FACTOR
        return all(
            distance_point_polygon_2d(v, polygon) <= max_distance
            for v, r in zip(vertices, results)
            if r < 0
        )

    def separate(
        exterior: BoxStruct, candidates: list[BoxStruct], exterior_is_hole: bool
    ) -> tuple[list[BoxStruct], list[BoxStruct]]:
        holes: list[BoxStruct] = []
        outside: list[BoxStruct] = []
        for candidate in candidates:
            (
                holes if is_inside(exterior, candidate, exterior_is_hole) else outside
            ).append(candidate)
        return holes, outside

    def polygon_structure(outside: list[BoxStruct], level: int = 0) -> list[list]:
        polygons = []
        while outside:
            exterior = outside.pop()  # path with the largest area
            # Get holes inside of exterior and returns the remaining paths
            # outside of exterior:
            holes, outside = separate(exterior, outside, level % 2 == 1)
            if holes:
                # build nested hole structure:
                # the largest hole could contain the smaller holes,
                # and so on ...
                holes = polygon_structure(holes, level + 1)  # type: ignore
            polygons.append([exterior, *holes])
        return polygons

    def as_nested_paths(polygons) -> list:
        return [
            polygon.path if isinstance(polygon, BoxStruct) else as_nested_paths(polygon)
            for polygon in polygons
        ]

    boxed_paths = []
    for path in paths:
        bbox = path.bbox()
        if bbox.has_data:
            boxed_paths.append(BoxStruct(bbox, path))
    boxed_paths.sort(key=area)
    return as_nested_paths(polygon_structure(boxed_paths))


def winding_deconstruction(
    polygons: list[Polygon],
) -> tuple[list[T], list[T]]:
    """Flatten the nested polygon structure in a tuple of two lists,
    the first list contains the paths which should be counter-clockwise oriented
    and the second list contains the paths which should be clockwise oriented.

    The paths are not converted to this orientation.

    """

    def deconstruct(polygons_, level):
        for polygon in polygons_:
            if isinstance(polygon, Sequence):
                deconstruct(polygon, level + 1)
            else:
                # level 0 is the list of polygons
                # level 1 = ccw, 2 = cw, 3 = ccw, 4 = cw, ...
                (ccw_paths if (level % 2) else cw_paths).append(polygon)

    cw_paths: list[T] = []
    ccw_paths: list[T] = []
    deconstruct(polygons, 0)
    return ccw_paths, cw_paths


def flatten_polygons(polygons: Polygon) -> Iterator[T]:
    """Yield a flat representation of the given nested polygons."""
    for polygon in polygons:
        if isinstance(polygon, Sequence):
            yield from flatten_polygons(polygon)  # type: ignore
        else:
            yield polygon  # type: ignore  # T


def group_paths(paths: Iterable[T]) -> list[list[T]]:
    """Group separated paths and their inner holes as flat lists."""
    polygons = make_polygon_structure(paths)
    return [list(flatten_polygons(polygon)) for polygon in polygons]
