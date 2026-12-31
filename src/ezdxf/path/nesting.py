# Copyright (c) 2020-2026, Manfred Moitzi
# License: MIT License
"""Nested polygon detection for multiple paths.

Terminology
-----------

exterior
    A path that creates a filled area and has counter-clockwise (ccw) winding.
hole
    A path that creates an unfilled area and has clockwise (cw) winding.
polygon
    A nested list of paths:
    - polygon without a hole: [path]
    - polygon with one hole: [path, [path]]
    - polygon with two separated holes: [path, [path], [path]]
    - polygon with two nested holes: [path, [path, [path]]]

A polygon starts with the exterior path and continues with zero or more nested
hole polygons. A hole is also a polygon. Some render backends require a
distinct winding order for nested paths like ccw-cw-ccw-cw.

[Exterior-ccw,
    [Hole-Exterior-cw,
        [Sub-Hole-ccw],
        [Sub-Hole-ccw],
    ],
    [Hole-Exterior-cw],
    [Hole-Exterior-cw],
]

Bounding Box Proxy
------------------

The module uses 2D bounding boxes as fast proxy objects for the paths. This
method is fast but not exact. It handles most real-world cases where HATCH
boundary paths do not overlap. Overlapping paths cannot be resolved.

The input paths must implement the SupportsBoundingBox protocol. The bbox()
method must return an object with a has_data attribute and extmin and extmax
extents. Empty bounding boxes are ignored.

Containment Tolerance
---------------------

Bounding-box containment is approximate near boundaries. The containment test
compares the bounding boxes on each axis. The tolerance is 1e-13 times the
candidate span plus 4 ULPs of the largest coordinate of the compared axis. The
relative term uses the candidate span, not the exterior span, so a large
exterior box does not hide a small candidate protrusion. Touching or nearly
touching boxes can be grouped because of this tolerance. The module assumes
normal finite CAD coordinate ranges.

Sort by Area
------------

A path cannot contain another path with a larger area. The module sorts the
paths by their bounding box area. Zero-area boxes use their total bounding box
span as a tie-breaker so that a containing box is processed before its
contents. Positive-area boxes with equal area keep their stable input order.
"""
from __future__ import annotations
import math
from typing import (
    Any,
    Iterable,
    Iterator,
    NamedTuple,
    TypeVar,
    Union,
)
from typing_extensions import TypeAlias
from ezdxf.math.typesafe import as_float
from ezdxf.protocols import SupportsBoundingBox


__all__ = [
    "make_polygon_structure",
    "winding_deconstruction",
    "group_paths",
    "flatten_polygons",
]


T = TypeVar("T", bound=SupportsBoundingBox)

Polygon: TypeAlias = list[Union[T, "Polygon"]]
# Relative containment tolerance applied to the candidate span only, plus a
# coordinate resolution floor of a few ULPs. Using the exterior span would let
# a large exterior box absorb small candidate protrusions.
_CONTAINMENT_REL_TOL = 1e-13
_CONTAINMENT_ULP_FACTOR = 4.0
# Nesting levels with more polygons use a spatial index.
_MAX_LINEAR_SEARCH = 16


class _Box(NamedTuple):
    path: Any
    min_x: float
    min_y: float
    max_x: float
    max_y: float
    area: float


def _is_polygon_container(value: Any) -> bool:
    # Path objects can implement the Sequence protocol. Only list and tuple
    # values are polygon containers produced by this module.
    return isinstance(value, (list, tuple))


def _bbox_xy(value: Any, name: str) -> tuple[float, float]:
    try:
        x = value.x
        y = value.y
    except AttributeError:
        raise TypeError(f"{name} must provide x and y coordinates") from None
    return as_float(x, f"{name}.x"), as_float(y, f"{name}.y")


def _make_box(path: T) -> _Box | None:
    bbox_method = getattr(path, "bbox", None)
    if not callable(bbox_method):
        raise TypeError(
            f"path object of type {type(path).__name__} must provide a callable "
            "bbox() method"
        )
    bbox = bbox_method()
    if bbox is None:
        raise TypeError("bbox() must return a bounding box object, not None")
    try:
        has_data = bbox.has_data
    except AttributeError:
        raise TypeError(
            "bbox() must return an object with has_data, extmin and extmax "
            "attributes"
        ) from None
    if not has_data:
        return None
    try:
        extmin = bbox.extmin
        extmax = bbox.extmax
    except AttributeError:
        raise TypeError(
            "bbox() must return an object with extmin and extmax attributes"
        ) from None
    min_x, min_y = _bbox_xy(extmin, "bbox.extmin")
    max_x, max_y = _bbox_xy(extmax, "bbox.extmax")
    if min_x > max_x or min_y > max_y:
        raise ValueError("bbox extmin must not be greater than extmax")
    span_x = max_x - min_x
    span_y = max_y - min_y
    if not math.isfinite(span_x) or not math.isfinite(span_y):
        raise ValueError("bbox spans must be finite")
    area = span_x * span_y
    if not math.isfinite(area):
        raise ValueError("bbox area must be finite")
    if area == 0.0 and span_x > 0.0 and span_y > 0.0:
        raise ValueError("bbox area must not underflow to zero")
    return _Box(path, min_x, min_y, max_x, max_y, area)


def _axis_tolerance(
    exterior_min: float,
    exterior_max: float,
    candidate_min: float,
    candidate_max: float,
) -> float:
    # The relative term uses the candidate span only. The exterior span would
    # let a large exterior box absorb small candidate protrusions.
    candidate_span = candidate_max - candidate_min
    magnitude = max(
        abs(exterior_min),
        abs(exterior_max),
        abs(candidate_min),
        abs(candidate_max),
    )
    ulp_tolerance = _CONTAINMENT_ULP_FACTOR * math.ulp(magnitude)
    return _CONTAINMENT_REL_TOL * candidate_span + ulp_tolerance


def _contains(exterior: _Box, candidate: _Box) -> bool:
    tol_x = _axis_tolerance(
        exterior.min_x, exterior.max_x, candidate.min_x, candidate.max_x
    )
    tol_y = _axis_tolerance(
        exterior.min_y, exterior.max_y, candidate.min_y, candidate.max_y
    )
    # Compare local extents to avoid rounding the center point at large
    # coordinate offsets.
    return (
        candidate.min_x - exterior.min_x >= -tol_x
        and exterior.max_x - candidate.max_x >= -tol_x
        and candidate.min_y - exterior.min_y >= -tol_y
        and exterior.max_y - candidate.max_y >= -tol_y
    )


def _sort_key(box: _Box) -> tuple[float, float]:
    # Break area ties only for zero-area boxes so that a containing box is
    # always processed before its contents. Positive-area equal-area boxes
    # keep their stable input order, and stable sorting keeps the original
    # order for identical boxes.
    if box.area == 0.0:
        total_span = (box.max_x - box.min_x) + (box.max_y - box.min_y)
        return box.area, total_span
    return box.area, 0.0


class _Node:
    """A polygon and the holes which are directly inside of its exterior path."""

    __slots__ = ("box", "polygon", "holes")

    def __init__(self, box: _Box, polygon: list[Any]) -> None:
        self.box = box
        self.polygon = polygon
        self.holes: _Level | None = None


class _Level:
    """Polygons of the same nesting level, in insertion order.

    A small level is a plain list. A larger level also stores its polygons in
    hash grids to avoid the comparison of all box pairs. The cell size of a grid
    is a power of two and is not smaller than the box size, therefore a box
    covers at most two cells per axis. Each combination of cell sizes has its
    own grid.
    """

    __slots__ = ("polygons", "nodes", "grids", "min_exp")

    def __init__(self, polygons: list[Any], min_exp: int) -> None:
        self.polygons = polygons
        self.nodes: list[_Node] = []
        self.grids: dict[tuple[int, int], dict[tuple[int, int], list[int]]] = {}
        self.min_exp = min_exp

    def add(self, box: _Box) -> None:
        polygon: list[Any] = [box.path]
        self.polygons.append(polygon)
        self.nodes.append(_Node(box, polygon))
        count = len(self.nodes)
        if count == _MAX_LINEAR_SEARCH + 1:
            for index in range(count):
                self._add_to_grid(index)
        elif count > _MAX_LINEAR_SEARCH:
            self._add_to_grid(count - 1)

    def _add_to_grid(self, index: int) -> None:
        box = self.nodes[index].box
        exp_x, first_x, last_x = _cell_range(box.min_x, box.max_x, self.min_exp)
        exp_y, first_y, last_y = _cell_range(box.min_y, box.max_y, self.min_exp)
        grid = self.grids.setdefault((exp_x, exp_y), {})
        for x in range(first_x, last_x + 1):
            for y in range(first_y, last_y + 1):
                grid.setdefault((x, y), []).append(index)

    def find(self, candidate: _Box) -> _Node | None:
        """Return the first polygon which contains the `candidate`."""
        nodes = self.nodes
        if not self.grids:
            for node in nodes:
                if _contains(node.box, candidate):
                    return node
            return None

        first = len(nodes)
        for (exp_x, exp_y), grid in self.grids.items():
            # All boxes which contain the candidate also cover the cell of its
            # lower left corner.
            cell = (_cell(candidate.min_x, exp_x), _cell(candidate.min_y, exp_y))
            for index in grid.get(cell, ()):
                if index >= first:
                    break
                if _contains(nodes[index].box, candidate):
                    first = index
                    break
        return nodes[first] if first < len(nodes) else None


def _cell(value: float, exp: int) -> int:
    return math.floor(math.ldexp(value, -exp))


def _cell_range(start: float, end: float, min_exp: int) -> tuple[int, int, int]:
    # Expand the range by twice the containment tolerance, because the tolerance
    # also depends on the unknown candidate.
    margin = 2.0 * _axis_tolerance(start, end, start, end)
    start -= margin
    end += margin
    exp = max(math.frexp(end - start)[1], min_exp)
    return exp, _cell(start, exp), _cell(end, exp)


def _build_polygon_structure(boxes: list[_Box]) -> list[Polygon]:
    result: list[Polygon] = []
    if not boxes:
        return result
    # Limit the smallest cell size to the coordinate resolution. This also keeps
    # the cell indices finite.
    magnitude = max(max(map(abs, box[1:5])) for box in boxes)
    min_exp = math.frexp(magnitude)[1] - 52
    root = _Level(result, min_exp)
    # The boxes are sorted by area in ascending order. A containing box is
    # always processed before its contents.
    for box in reversed(boxes):
        level = root
        node = level.find(box)
        while node is not None:
            if node.holes is None:
                node.holes = _Level(node.polygon, min_exp)
            level = node.holes
            node = level.find(box)
        level.add(box)
    return result


def make_polygon_structure(paths: Iterable[T]) -> list[Polygon]:
    """Return a nested polygon structure from the iterable `paths`.

    The function uses 2D bounding boxes to detect containment. A candidate
    path is inside an exterior path when the full candidate bounding box is
    inside the exterior bounding box within the containment tolerance described
    in the module documentation. Touching or nearly touching boxes can be
    grouped by this tolerance. Empty bounding boxes are ignored. The function
    assumes normal finite CAD coordinate ranges and does not resolve
    overlapping paths.

    Args:
        paths: iterable of path objects that implement the
            :class:`~ezdxf.protocols.SupportsBoundingBox` protocol

    Returns:
        list of nested polygons. Each polygon is a list that starts with the
        exterior path and continues with nested hole polygons.

    Raises:
        TypeError: if a path does not provide a callable ``bbox()`` method,
            or ``bbox()`` returns ``None`` or an invalid bounding box object
        ValueError: if a bounding box has non-finite or inverted extents, or
            if the extents cannot produce a finite bounding box area

    """
    boxed_paths: list[_Box] = []
    for path in paths:
        box = _make_box(path)
        if box is not None:
            boxed_paths.append(box)
    boxed_paths.sort(key=_sort_key)
    return _build_polygon_structure(boxed_paths)


def winding_deconstruction(
    polygons: list[Polygon],
) -> tuple[list[T], list[T]]:
    """Flatten a nested polygon structure into counter-clockwise and
    clockwise path lists.

    The first list contains paths that must have counter-clockwise orientation
    and the second list contains paths that must have clockwise orientation.
    The function does not convert the orientation of the paths.

    Args:
        polygons: nested polygon structure

    Returns:
        tuple of two lists: counter-clockwise paths and clockwise paths

    """
    cw_paths: list[T] = []
    ccw_paths: list[T] = []
    stack: list[tuple[Iterator[Any], int]] = [(iter(polygons), 0)]
    while stack:
        iterator, level = stack[-1]
        try:
            item = next(iterator)
        except StopIteration:
            stack.pop()
            continue
        if _is_polygon_container(item):
            stack.append((iter(item), level + 1))
        else:
            # level 0 is the list of polygons
            # level 1 = ccw, 2 = cw, 3 = ccw, 4 = cw, ...
            (ccw_paths if level % 2 else cw_paths).append(item)
    return ccw_paths, cw_paths


def flatten_polygons(polygons: Polygon) -> Iterator[T]:
    """Yield all paths of a nested polygon structure in depth-first order.

    Args:
        polygons: nested polygon structure

    Yields:
        paths in depth-first order

    """
    stack: list[Iterator[Any]] = [iter(polygons)]
    while stack:
        try:
            item = next(stack[-1])
        except StopIteration:
            stack.pop()
            continue
        if _is_polygon_container(item):
            stack.append(iter(item))
        else:
            yield item


def group_paths(paths: Iterable[T]) -> list[list[T]]:
    """Group separated paths and their holes into flat lists.

    Args:
        paths: iterable of path objects that implement the
            :class:`~ezdxf.protocols.SupportsBoundingBox` protocol

    Returns:
        list of flat path lists

    Raises:
        TypeError: if a path provides an invalid bounding box object
        ValueError: if a bounding box has invalid extents

    """
    polygons = make_polygon_structure(paths)
    return [list(flatten_polygons(polygon)) for polygon in polygons]
