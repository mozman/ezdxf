# Copyright (c) 2024, Manfred Moitzi
# License: MIT License
from __future__ import annotations
from typing import Iterable, Callable, Sequence
from typing_extensions import override
import abc
from bisect import bisect_right
from heapq import heappop, heappush
from itertools import pairwise
from math import isqrt

import numpy as np

from ezdxf import bbox
from ezdxf.entities import DXFEntity
from ezdxf.math import (
    BoundingBox,
    BoundingBox2d,
    UVec,
    Vec2,
    is_point_in_polygon_2d,
    rtree,
)
from ezdxf.math.clipping import CohenSutherlandLineClipping2d
from ezdxf.math.typesafe import as_float
from ezdxf.math.typesafe_vectors import as_vec2, as_vec2_list
from ezdxf.query import EntityQuery

__all__ = [
    "bbox_chained",
    "bbox_crosses_fence",
    "bbox_inside",
    "bbox_outside",
    "bbox_overlap",
    "Circle",
    "PlanarSearchIndex",
    "point_in_bbox",
    "Polygon",
    "Window",
]


class SelectionShape(abc.ABC):
    """AbstractBaseClass for selection shapes.

    It is guaranteed that all methods get an entity_bbox which has data!
    """

    @abc.abstractmethod
    def is_inside_bbox(self, entity_bbox: BoundingBox2d) -> bool: ...

    @abc.abstractmethod
    def is_outside_bbox(self, entity_bbox: BoundingBox2d) -> bool: ...

    @abc.abstractmethod
    def is_overlapping_bbox(self, entity_bbox: BoundingBox2d) -> bool: ...


class Window(SelectionShape):
    """This selection shape tests entities against a rectangular and axis-aligned 2D
    window.  All entities are projected on the xy-plane.

    Args:
        p1: first corner of the window
        p2: second corner of the window

    Raises:
        TypeError: if a corner is not a point compatible object
        ValueError: if a corner has non-finite coordinates or cannot be
            represented as a finite float

    """

    def __init__(self, p1: UVec, p2: UVec):
        p1 = as_vec2(p1, "p1")
        p2 = as_vec2(p2, "p2")
        self._bbox = BoundingBox2d((p1, p2))

    @override
    def is_inside_bbox(self, entity_bbox: BoundingBox2d) -> bool:
        return self._bbox.contains(entity_bbox)

    @override
    def is_outside_bbox(self, entity_bbox: BoundingBox2d) -> bool:
        return not self._bbox.has_overlap(entity_bbox)

    @override
    def is_overlapping_bbox(self, entity_bbox: BoundingBox2d) -> bool:
        return self._bbox.has_overlap(entity_bbox)


class Circle(SelectionShape):
    """This selection shape tests entities against a circle.  All entities are
    projected on the xy-plane.

    Args:
        center: center of the circle
        radius: radius of the circle

    Raises:
        TypeError: if `center` is not a point compatible object or `radius` is
            not a real number
        ValueError: if `center` has non-finite coordinates, `radius` is not
            finite or is negative, or a corner of the bounding box is not
            finite

    """

    def __init__(self, center: UVec, radius: float):
        center = as_vec2(center, "center")
        radius = as_float(radius, "radius")
        if radius < 0.0:
            raise ValueError("radius must not be negative")
        r_vec = Vec2(radius, radius)
        corners = (
            as_vec2(center - r_vec, "center - radius"),
            as_vec2(center + r_vec, "center + radius"),
        )
        self._center = center
        self._radius = radius
        self._bbox = BoundingBox2d(corners)

    def _is_vertex_inside(self, v: Vec2) -> bool:
        return self._center.distance(v) <= self._radius

    @override
    def is_inside_bbox(self, entity_bbox: BoundingBox2d) -> bool:
        return all(self._is_vertex_inside(v) for v in entity_bbox.rect_vertices())

    @override
    def is_outside_bbox(self, entity_bbox: BoundingBox2d) -> bool:
        return not self.is_overlapping_bbox(entity_bbox)

    @override
    def is_overlapping_bbox(self, entity_bbox: BoundingBox2d) -> bool:
        if not self._bbox.has_overlap(entity_bbox):
            return False
        center = self._center
        nearest = Vec2(
            max(entity_bbox.extmin.x, min(center.x, entity_bbox.extmax.x)),
            max(entity_bbox.extmin.y, min(center.y, entity_bbox.extmax.y)),
        )
        return self._is_vertex_inside(nearest)


class Polygon(SelectionShape):
    """This selection shape tests entities against an arbitrary closed polygon.
    All entities are projected on the xy-plane. Complex **concave** polygons may not
    work as expected.

    Args:
        vertices: vertices of the polygon

    Raises:
        TypeError: if a vertex is not a point compatible object
        ValueError: if fewer than three vertices are given or a coordinate is
            not finite

    """

    def __init__(self, vertices: Iterable[UVec]):
        v = as_vec2_list(vertices, "vertices")
        if len(v) < 3:
            raise ValueError("3 or more vertices required")
        if v[0].isclose(v[-1]):
            v.pop()  # open polygon
        if len(v) < 3:
            raise ValueError("3 or more vertices required")
        self._vertices: list[Vec2] = v
        self._bbox = BoundingBox2d(self._vertices)

    def _has_intersection(self, extmin: Vec2, extmax: Vec2) -> bool:
        cs = CohenSutherlandLineClipping2d(extmin, extmax)
        vertices = self._vertices
        for index, end in enumerate(vertices):
            if cs.clip_line(vertices[index - 1], end):
                return True
        return False

    @override
    def is_inside_bbox(self, entity_bbox: BoundingBox2d) -> bool:
        if not self._bbox.has_overlap(entity_bbox):
            return False
        if any(
            is_point_in_polygon_2d(v, self._vertices) < 0  # outside
            for v in entity_bbox.rect_vertices()
        ):
            return False

        # Additional test for concave polygons. This may not cover all concave polygons.
        # Is any point of the polygon (strict) inside the entity bbox?
        min_x, min_y = entity_bbox.extmin
        max_x, max_y = entity_bbox.extmax
        # strict inside test: points on the boundary line do not count as inside
        return not any(
            (min_x < v.x < max_x) and (min_y < v.y < max_y) for v in self._vertices
        )

    @override
    def is_outside_bbox(self, entity_bbox: BoundingBox2d) -> bool:
        return not self.is_overlapping_bbox(entity_bbox)

    @override
    def is_overlapping_bbox(self, entity_bbox: BoundingBox2d) -> bool:
        if not self._bbox.has_overlap(entity_bbox):
            return False
        if any(
            is_point_in_polygon_2d(v, self._vertices) >= 0  # inside or on boundary
            for v in entity_bbox.rect_vertices()
        ):
            return True
        # special case: all bbox corners are outside the polygon but bbox edges may
        # intersect the polygon
        return self._has_intersection(entity_bbox.extmin, entity_bbox.extmax)


def bbox_inside(
    shape: SelectionShape,
    entities: Iterable[DXFEntity],
    *,
    cache: bbox.Cache | None = None,
) -> EntityQuery:
    """Selects entities whose bounding box lies withing the selection shape.

    Args:
        shape: seclection shape
        entities: iterable of DXFEntities
        cache: optional :class:`ezdxf.bbox.Cache` instance

    """
    return select_by_bbox(entities, shape.is_inside_bbox, cache)


def bbox_outside(
    shape: SelectionShape,
    entities: Iterable[DXFEntity],
    *,
    cache: bbox.Cache | None = None,
) -> EntityQuery:
    """Selects entities whose bounding box is completely outside the selection shape.

    Args:
        shape: seclection shape
        entities: iterable of DXFEntities
        cache: optional :class:`ezdxf.bbox.Cache` instance

    """
    return select_by_bbox(entities, shape.is_outside_bbox, cache)


def bbox_overlap(
    shape: SelectionShape,
    entities: Iterable[DXFEntity],
    *,
    cache: bbox.Cache | None = None,
) -> EntityQuery:
    """Selects entities whose bounding box overlaps the selection shape.

    Args:
        shape: seclection shape
        entities: iterable of DXFEntities
        cache: optional :class:`ezdxf.bbox.Cache` instance

    """
    return select_by_bbox(entities, shape.is_overlapping_bbox, cache)


def select_by_bbox(
    entities: Iterable[DXFEntity],
    test_func: Callable[[BoundingBox2d], bool],
    cache: bbox.Cache | None = None,
) -> EntityQuery:
    """Calculates the bounding box for each entity and returns all entities for that the
    test function returns ``True``.

    Args:
        entities: iterable of DXFEntities
        func: test function which takes the bounding box of the entity as input and
            returns ``True`` if the entity is part of the selection.
        cache: optional :class:`ezdxf.bbox.Cache` instance

    """
    selection: list[DXFEntity] = []

    for entity in entities:
        extents = bbox.extents((entity,), fast=True, cache=cache)
        if not extents.has_data:
            continue
        if test_func(BoundingBox2d(extents)):
            selection.append(entity)
    return EntityQuery(selection)


# Keep short fences in one section. Section size counts segments.
_MIN_FENCE_SECTION_SIZE = 8
# Above this section count, check the bounding box of the whole fence first.
_FENCE_BBOX_THRESHOLD = 8


def bbox_crosses_fence(
    vertices: Iterable[UVec],
    entities: Iterable[DXFEntity],
    *,
    cache: bbox.Cache | None = None,
) -> EntityQuery:
    """Selects entities whose bounding box intersects an open polyline.

    All entities are projected on the xy-plane.

    A fence selects a point only if a fence vertex coincides with the point.

    Args:
        vertices: vertices of the selection polyline as an iterable of
            ``(x, y)`` compatible points or a 2D NumPy array with at least
            2 columns
        entities: iterable of DXFEntities
        cache: optional :class:`ezdxf.bbox.Cache` instance

    Raises:
        TypeError: if a vertex is not a point compatible object or a NumPy
            array does not contain real numbers
        ValueError: if fewer than two vertices are given, a coordinate is
            not finite, or a NumPy array has an invalid shape

    """

    def is_crossing(entity_bbox: BoundingBox2d) -> bool:
        if fence is not None and not fence.has_overlap(entity_bbox):
            return False
        extmin, extmax = entity_bbox.extmin, entity_bbox.extmax
        xmin, ymin = extmin
        xmax, ymax = extmax
        candidates = []
        for left, bottom, right, top, part in sections:
            if left > xmax or right < xmin or bottom > ymax or top < ymin:
                continue
            for v in part:
                if xmin <= v.x <= xmax and ymin <= v.y <= ymax:
                    return True
            candidates.append(part)

        # Point-like boxes can contain a fence vertex, but do not cross an edge.
        if not candidates or extmin.isclose(extmax):
            return False
        cs = CohenSutherlandLineClipping2d(extmin, extmax)
        for part in candidates:
            for start, end in pairwise(part):
                # Skip segments with both endpoints on the same side of the box.
                if (
                    (start.x < xmin and end.x < xmin)
                    or (start.x > xmax and end.x > xmax)
                    or (start.y < ymin and end.y < ymin)
                    or (start.y > ymax and end.y > ymax)
                ):
                    continue
                if cs.clip_line(start, end):
                    return True
        return False

    points = as_vec2_list(vertices, "vertices")
    segment_count = len(points) - 1
    if segment_count < 1:
        raise ValueError("2 or more vertices required")

    fence: BoundingBox2d | None = None
    # Balance the section count and the number of segments per section.
    size = max(_MIN_FENCE_SECTION_SIZE, isqrt(segment_count))
    sections: list[tuple[float, float, float, float, list[Vec2]]] = []
    corners: list[tuple[float, float]] = []
    for index in range(0, segment_count, size):
        # Adjacent sections share a vertex. Each segment occurs once.
        part = points[index : index + size + 1]
        xs = [v.x for v in part]
        ys = [v.y for v in part]
        left, bottom, right, top = min(xs), min(ys), max(xs), max(ys)
        corners.extend(((left, bottom), (right, top)))
        sections.append((left, bottom, right, top, part))
    if len(sections) > _FENCE_BBOX_THRESHOLD:
        fence = BoundingBox2d(corners)

    return select_by_bbox(entities, is_crossing, cache)


def point_in_bbox(
    location: UVec, entities: Iterable[DXFEntity], *, cache: bbox.Cache | None = None
) -> EntityQuery:
    """Selects entities where the selection point lies within the bounding box.
    All entities are projected on the xy-plane.

    Args:
        location: selection point
        entities: iterable of DXFEntities
        cache: optional :class:`ezdxf.bbox.Cache` instance

    Raises:
        TypeError: if `location` is not a point compatible object
        ValueError: if `location` has non-finite coordinates or cannot be
            represented as a finite float

    """

    def is_crossing(entity_bbox: BoundingBox2d) -> bool:
        return entity_bbox.inside(point)

    point = as_vec2(location, "location")
    return select_by_bbox(entities, is_crossing, cache)


# Array setup costs more than a few scans of a short chain or a small pool.
_MIN_CHAIN_LENGTH = 8
_MIN_CHAIN_CANDIDATES = 128


class _ChainedBoxes:
    """Track the active candidate boxes in input order."""

    def __init__(
        self, candidates: dict[DXFEntity, tuple[list[int], BoundingBox2d]]
    ) -> None:
        self.entities = list(candidates)
        self.bounds = np.empty((4, len(candidates)))
        self.active = np.empty(len(candidates), dtype=bool)
        for i, (_, box) in enumerate(candidates.values()):
            lo, hi = box.extmin, box.extmax
            self.bounds[:, i] = lo.x, lo.y, hi.x, hi.y
            self.active[i] = box.has_data

    def pop_overlapping(self, box: BoundingBox2d) -> list[DXFEntity]:
        """Mark the overlapping boxes as inactive.

        Returns:
            The matching entities in input order.
        """
        if not box.has_data:
            return []
        left, bottom, right, top = self.bounds
        lo, hi = box.extmin, box.extmax
        # Strict comparisons include boxes that touch.
        separated = (left > hi.x) | (right < lo.x) | (bottom > hi.y) | (top < lo.y)
        hits = np.flatnonzero(self.active & ~separated)
        self.active[hits] = False
        return [self.entities[i] for i in hits]


def bbox_chained(
    start: DXFEntity, entities: Iterable[DXFEntity], *, cache: bbox.Cache | None = None
) -> EntityQuery:
    """Selects elements that are directly or indirectly connected to each other by
    overlapping bounding boxes. The selection begins at the specified starting element.

    The implementation has a worst-case complexity of O(n²). All bounding boxes
    are projected onto the xy-plane. The starting entity is first in the result;
    subsequent entities retain the discovery order of repeated input-order scans.

    Args:
        start: first entity of selection
        entities: iterable of DXFEntities
        cache: optional :class:`ezdxf.bbox.Cache` instance

    """

    def get_bbox_2d(entity: DXFEntity) -> BoundingBox2d:
        return BoundingBox2d(bbox.extents((entity,), fast=True, cache=cache))

    if cache is None:
        cache = bbox.Cache()
    candidates: dict[DXFEntity, tuple[list[int], BoundingBox2d]] = {}
    for index, entity in enumerate(entities):
        if entity is start:
            continue
        if entity in candidates:
            candidates[entity][0].append(index)
        else:
            candidates[entity] = ([index], get_bbox_2d(entity))

    # Queue only newly connected boxes, so each selected/unselected pair is
    # tested once. The (scan, input position) priority preserves the previous
    # scan algorithm's discovery order, including repeated input entities.
    queue = [(0, -1, start, get_bbox_2d(start))]
    boxes: _ChainedBoxes | None = None
    selected = []
    while queue:
        scan, source_index, entity, source_box = heappop(queue)
        selected.append(entity)
        if len(selected) < _MIN_CHAIN_LENGTH or len(candidates) < _MIN_CHAIN_CANDIDATES:
            boxes = None
            matches = [
                candidate
                for candidate, (_, box) in candidates.items()
                if box.has_overlap(source_box)
            ]
        else:
            # Compact the arrays as the pool of candidates shrinks.
            if boxes is None or 2 * len(candidates) < len(boxes.entities):
                boxes = _ChainedBoxes(candidates)
            matches = boxes.pop_overlapping(source_box)
        for candidate in matches:
            indices, box = candidates.pop(candidate)
            next_index = bisect_right(indices, source_index)
            if next_index == len(indices):
                priority = (scan + 1, indices[0])
            else:
                priority = (scan, indices[next_index])
            heappush(queue, (*priority, candidate, box))

    return EntityQuery(selected)


class PlanarSearchIndex:
    """**Spatial Search Index for DXF Entities**

    This class implements a spatial search index for DXF entities based on their
    bounding boxes except for POINT and LINE.
    It operates strictly within the two-dimensional (2D) space of the xy-plane.
    The index is built once and cannot be extended afterward.

    The index can be used to pre-select DXF entities from a certain area to reduce the
    search space for other selection tools of this module.

    **Functionality**

    - The index relies on the bounding boxes of DXF entities, and only the corner
      vertices of these bounding boxes are indexed except for POINT and LINE.
    - It can only find DXF entities that have at least one bounding box vertex located
      within the search area. Entities whose bounding boxes overlap the search area but
      have no vertices inside it will not be found (e.g., a circle whose center point
      is inside the search area but none of its bounding box vertices will not be
      included).
    - The detection behavior can be customized by overriding the :meth:`detection_points`
      method.

    **Recommendations**

    Since this index is intended to be used in conjunction with other selection tools
    within this module, it's recommended to maintain a bounding box cache to avoid
    the computational cost of recalculating them frequently. This class creates a new
    bounding box cache if none is specified. This cache can be accessed through the
    public attribute :attr:`cache`.

    """

    def __init__(
        self,
        entities: Iterable[DXFEntity],
        cache: bbox.Cache | None = None,
        max_node_size=5,  # Change only if you know what you do!
    ):
        class RTreeVtx(Vec2):  # super() doesn't work, so no __init__()
            __slots__ = ("uid",)

        def detection_vertex(location: Vec2, uid: int) -> RTreeVtx:
            vertex = RTreeVtx(location)
            vertex.uid = uid
            return vertex

        self.cache = cache or bbox.Cache()
        self._entities: dict[int, DXFEntity] = {}
        detection_vertices: list[RTreeVtx] = []
        for entity in entities:
            detection_points = self.detection_points(entity)
            if not detection_points:
                continue

            uid = id(entity)
            self._entities[uid] = entity
            detection_vertices.extend(
                detection_vertex(pnt, uid) for pnt in detection_points
            )
        self._search_tree = rtree.RTree(
            detection_vertices, max_node_size=max(5, int(max_node_size))
        )

    def detection_points(self, entity: DXFEntity) -> Sequence[Vec2]:
        """Returns the detection points for a given DXF entity.

        The detection points must be 2D points projected onto the xy-plane (ignore z-axis).
        This implementation returns the corner vertices of the entity bounding box.

        Override this method to return more sophisticated detection points
        (e.g., the vertices of LWPOLYLINE and POLYLINE or equally spaced raster points
        for block references).
        """
        dxftype = entity.dxftype()
        if dxftype == "POINT":
            return (Vec2(entity.dxf.location),)
        if dxftype == "LINE":
            return (Vec2(entity.dxf.start), Vec2(entity.dxf.end))

        box2d = BoundingBox2d(bbox.extents((entity,), fast=True, cache=self.cache))
        if box2d.has_data:
            return box2d.rect_vertices()
        return tuple()

    def detection_point_in_circle(
        self, center: UVec, radius: float
    ) -> Sequence[DXFEntity]:
        """Returns all DXF entities that have at least one detection point located
        around `center` with a max. distance of `radius`.

        Args:
            center: center of the circle
            radius: radius of the circle

        Raises:
            TypeError: if `center` is not a point compatible object or `radius`
                is not a real number
            ValueError: if `center` has non-finite coordinates or `radius` is
                not finite or is negative

        """
        center = as_vec2(center, "center")
        radius = as_float(radius, "radius")
        if radius < 0.0:
            raise ValueError("radius must not be negative")
        detection_vertices = self._search_tree.points_in_sphere(center, radius)
        entities = self._entities
        return [entities[uid] for uid in set(v.uid for v in detection_vertices)]

    def detection_point_in_rect(self, p1: UVec, p2: UVec) -> Sequence[DXFEntity]:
        """Returns all DXF entities that have at least one detection point located
        inside or at the border of the rectangle defined by the two given corner points.

        Args:
            p1: first corner of the rectangle
            p2: second corner of the rectangle

        Raises:
            TypeError: if a corner is not a point compatible object
            ValueError: if a corner has non-finite coordinates or cannot be
                represented as a finite float

        """
        p1 = as_vec2(p1, "p1")
        p2 = as_vec2(p2, "p2")
        detection_vertices = self._search_tree.points_in_bbox(
            BoundingBox([p1, p2])
        )
        entities = self._entities
        return [entities[uid] for uid in set(v.uid for v in detection_vertices)]
