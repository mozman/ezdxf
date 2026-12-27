#  Copyright (c) 2021-2024, Manfred Moitzi
#  License: MIT License
"""2D clipping algorithms for lines, polylines, and polygons.

All tolerances are absolute distances. The clipping objects validate points
and reject non-finite coordinates. The default `TOLERANCE` is a numerical
tolerance and does not offset clipping boundaries. A non-default `abs_tol`
expands the clipping boundary.
"""
from __future__ import annotations
from typing import Iterable, Sequence, Optional, Iterator, Callable
from typing_extensions import Protocol
import math
import enum
import sys

from ezdxf.math import (
    Vec2,
    UVec,
    is_point_in_polygon_2d,
    TOLERANCE,
    BoundingBox2d,
)
from ezdxf.tools import take2, pairwise
from .typesafe import as_float, as_tolerance
from .typesafe_vectors import as_vec2, as_vec2_list


__all__ = [
    "greiner_hormann_union",
    "greiner_hormann_difference",
    "greiner_hormann_intersection",
    "Clipping",
    "ConvexClippingPolygon2d",
    "ConcaveClippingPolygon2d",
    "ClippingRect2d",
    "InvertedClippingPolygon2d",
    "CohenSutherlandLineClipping2d",
]

_MACHINE_EPSILON = 2.220446049250313e-16
_PARALLEL_REL_TOL = TOLERANCE
_MAX_FLOAT = sys.float_info.max


def _isclose(a: Vec2, b: Vec2, abs_tol: float) -> bool:
    return a.isclose(b, rel_tol=0.0, abs_tol=abs_tol)


def _scalar_isclose(a: float, b: float, abs_tol: float) -> bool:
    return a == b or abs(a - b) <= abs_tol


def _power_of_two_scale(max_abs: float) -> float:
    if max_abs == 0.0:
        return 1.0
    exponent = math.frexp(max_abs)[1]
    return math.ldexp(1.0, min(exponent - 1, 1023))


def _ldexp_or_clamp(value: float, exponent: int) -> float:
    if value == 0.0:
        return 0.0
    try:
        result = math.ldexp(value, exponent)
    except OverflowError:
        return math.copysign(_MAX_FLOAT, value)
    if math.isfinite(result):
        return result
    return math.copysign(_MAX_FLOAT, result if result != 0.0 else value)


def _scale_tolerance(tolerance: float, exponent: int) -> float:
    if tolerance == 0.0:
        return 0.0
    try:
        result = math.ldexp(tolerance, exponent)
    except OverflowError:
        return math.inf
    if math.isfinite(result):
        return result
    return math.inf


class _LocalSpace:
    """Affine local-origin mapping with power-of-two scaling."""

    __slots__ = ("ox", "oy", "exponent", "exponent_y", "is_anisotropic")

    def __init__(
        self, ox: float, oy: float, exponent: int, exponent_y: Optional[int] = None
    ):
        self.ox = ox
        self.oy = oy
        self.exponent = exponent
        self.exponent_y = exponent if exponent_y is None else exponent_y
        self.is_anisotropic = self.exponent != self.exponent_y

    @classmethod
    def from_points(cls, points: Sequence[Vec2]) -> _LocalSpace:
        first = points[0]
        min_x = max_x = first.x
        min_y = max_y = first.y
        for point in points[1:]:
            if point.x < min_x:
                min_x = point.x
            elif point.x > max_x:
                max_x = point.x
            if point.y < min_y:
                min_y = point.y
            elif point.y > max_y:
                max_y = point.y
        ox = 0.0 if min_x <= 0.0 <= max_x else first.x
        oy = 0.0 if min_y <= 0.0 <= max_y else first.y
        max_dx = 0.0
        max_dy = 0.0
        relative_ok = True
        for point in points:
            dx = point.x - ox
            dy = point.y - oy
            if not (math.isfinite(dx) and math.isfinite(dy)):
                relative_ok = False
                break
            # Fall back to absolute pre-scaling when a point is much smaller
            # than the origin, because subtracting the origin loses its offset.
            if (ox != 0.0 and abs(point.x) < abs(ox) * 1e-4) or (
                oy != 0.0 and abs(point.y) < abs(oy) * 1e-4
            ):
                relative_ok = False
                break
            max_dx = max(max_dx, abs(dx))
            max_dy = max(max_dy, abs(dy))
        if not relative_ok:
            ox = 0.0
            oy = 0.0
            max_dx = 0.0
            max_dy = 0.0
            for point in points:
                max_dx = max(max_dx, abs(point.x))
                max_dy = max(max_dy, abs(point.y))
        max_delta = max(max_dx, max_dy)
        if max_delta == 0.0:
            return cls(ox, oy, 0, 0)
        exponent = math.frexp(max_delta)[1]
        local_dx = _ldexp_or_clamp(max_dx, -exponent) if max_dx else 0.0
        local_dy = _ldexp_or_clamp(max_dy, -exponent) if max_dy else 0.0
        if max_dx > 0.0 and max_dy > 0.0 and min(local_dx, local_dy) < 1e-250:
            return cls(
                ox,
                oy,
                math.frexp(max_dx)[1],
                math.frexp(max_dy)[1],
            )
        return cls(ox, oy, exponent, exponent)

    def to_local(self, point: Vec2) -> Vec2:
        return Vec2(
            self._scaled_difference(point.x, self.ox, self.exponent),
            self._scaled_difference(point.y, self.oy, self.exponent_y),
        )

    def _scaled_difference(self, value: float, origin: float, exponent: int) -> float:
        diff = value - origin
        if math.isfinite(diff):
            return _ldexp_or_clamp(diff, -exponent)
        sign = 1.0 if value > origin else -1.0
        return math.copysign(_MAX_FLOAT, sign)

    def scale_tolerance(self, tolerance: float) -> float:
        if tolerance == 0.0:
            return 0.0
        tolerance_x = _scale_tolerance(tolerance, -self.exponent)
        if not self.is_anisotropic:
            return tolerance_x
        tolerance_y = _scale_tolerance(tolerance, -self.exponent_y)
        return min(tolerance_x, tolerance_y)

    def to_world(self, point: Vec2) -> Vec2:
        try:
            x = math.ldexp(point.x, self.exponent) + self.ox
            y = math.ldexp(point.y, self.exponent_y) + self.oy
        except OverflowError:
            raise ValueError("clipping result is not finite") from None
        result = Vec2(x, y)
        if not result.is_finite:
            raise ValueError("clipping result is not finite")
        return result


def _dedupe_consecutive(points: list[Vec2], abs_tol: float) -> list[Vec2]:
    if not points:
        return []
    result = [points[0]]
    for point in points[1:]:
        if not _isclose(result[-1], point, abs_tol):
            result.append(point)
    if len(result) > 1 and _isclose(result[0], result[-1], abs_tol):
        result.pop()
    return result


def _normalized_area2(points: list[Vec2]) -> float:
    """Return the signed area in an anisotropically normalized frame."""
    if len(points) < 3:
        return 0.0
    first = points[0]
    ox = first.x
    oy = first.y
    relative_ok = True
    relative: list[tuple[float, float]] = []
    for point in points:
        dx = point.x - ox
        dy = point.y - oy
        if not (math.isfinite(dx) and math.isfinite(dy)):
            relative_ok = False
            break
        if (ox != 0.0 and abs(point.x) < abs(ox) * 1e-4) or (
            oy != 0.0 and abs(point.y) < abs(oy) * 1e-4
        ):
            relative_ok = False
            break
        relative.append((dx, dy))
    if not relative_ok:
        relative = [(point.x, point.y) for point in points]
    max_x = max(abs(x) for x, _ in relative)
    max_y = max(abs(y) for _, y in relative)
    if max_x == 0.0 or max_y == 0.0:
        return 0.0
    exponent_x = math.frexp(max_x)[1]
    exponent_y = math.frexp(max_y)[1]
    scaled = [
        (math.ldexp(x, -exponent_x), math.ldexp(y, -exponent_y)) for x, y in relative
    ]
    area2 = 0.0
    previous_x, previous_y = scaled[-1]
    for current_x, current_y in scaled:
        area2 += previous_x * current_y - previous_y * current_x
        previous_x, previous_y = current_x, current_y
    return area2


def _zero_area(points: list[Vec2]) -> bool:
    if len(points) < 3:
        return True
    area2 = _normalized_area2(points)
    return abs(area2) <= 8.0 * _MACHINE_EPSILON * len(points)


def _scaled_span(low: float, high: float) -> tuple[float, int]:
    """Return a normalized positive span as ``(mantissa, exponent)``."""
    delta = high - low
    if math.isfinite(delta):
        if delta == 0.0:
            return 0.0, 0
        return math.frexp(delta)
    max_abs = max(abs(low), abs(high))
    if max_abs == 0.0:
        return 0.0, 0
    exponent = math.frexp(max_abs)[1]
    scaled_low = math.ldexp(low, -exponent)
    scaled_high = math.ldexp(high, -exponent)
    mantissa, shift = math.frexp(scaled_high - scaled_low)
    return mantissa, exponent + shift


def _dedupe_tolerance(points: list[Vec2]) -> float:
    if not points:
        return _PARALLEL_REL_TOL
    min_x = max_x = points[0].x
    min_y = max_y = points[0].y
    for point in points[1:]:
        if point.x < min_x:
            min_x = point.x
        elif point.x > max_x:
            max_x = point.x
        if point.y < min_y:
            min_y = point.y
        elif point.y > max_y:
            max_y = point.y
    spans = []
    for low, high in ((min_x, max_x), (min_y, max_y)):
        mantissa, exponent = _scaled_span(low, high)
        if mantissa > 0.0:
            spans.append((exponent, mantissa))
    if not spans:
        return _PARALLEL_REL_TOL
    exponent, mantissa = min(spans)
    try:
        tolerance = math.ldexp(_PARALLEL_REL_TOL * mantissa, exponent)
    except OverflowError:
        return _MAX_FLOAT
    return tolerance if math.isfinite(tolerance) else _MAX_FLOAT


def _finite_fsum(a: float, b: float) -> float:
    try:
        value = math.fsum((a, b))
    except OverflowError:
        value = math.inf if (a > 0.0 or b > 0.0) else -math.inf
    if not math.isfinite(value):
        return math.copysign(_MAX_FLOAT, value)
    return value


def _double_parts(value: float) -> tuple[int, int]:
    """Return exact integer significand and binary exponent of a float."""
    if value == 0.0:
        return 0, 0
    mantissa, exponent = math.frexp(value)
    significand = int(math.ldexp(mantissa, 53))
    return significand, exponent - 53


def _exact_line_constant(start: Vec2, end: Vec2, anchor: Vec2) -> float:
    """Return the unit-normal line offset relative to the local origin."""
    sx_i, sx_e = _double_parts(start.x)
    sy_i, sy_e = _double_parts(start.y)
    ex_i, ex_e = _double_parts(end.x)
    ey_i, ey_e = _double_parts(end.y)
    ax_i, ax_e = _double_parts(anchor.x)
    ay_i, ay_e = _double_parts(anchor.y)
    terms = (
        (ex_i * ay_i, ex_e + ay_e),
        (-sx_i * ay_i, sx_e + ay_e),
        (sy_i * ax_i, sy_e + ax_e),
        (-ey_i * ax_i, ey_e + ax_e),
    )
    nonzero = [(value, exponent) for value, exponent in terms if value != 0]
    if not nonzero:
        return 0.0
    min_exponent = min(exponent for _, exponent in nonzero)
    determinant_int = 0
    for value, exponent in nonzero:
        determinant_int += value << (exponent - min_exponent)
    if determinant_int == 0:
        return 0.0
    sign = -1.0 if determinant_int < 0 else 1.0
    magnitude = abs(determinant_int)
    bit_length = magnitude.bit_length()
    shift = max(bit_length - 64, 0)
    determinant = sign * float(magnitude >> shift)
    determinant_exponent = min_exponent + shift
    dx, dy, length_exponent = _scaled_delta(start, end)
    length = math.hypot(dx, dy)
    if length == 0.0 or not math.isfinite(length):
        return 0.0
    return _ldexp_or_clamp(determinant / length, determinant_exponent - length_exponent)


class _LocalLine:
    """Normalized line equation ``n . p = c`` in local coordinates."""

    __slots__ = ("ux", "uy", "nx", "ny", "c")

    def __init__(self, ux: float, uy: float, c: float):
        self.ux = ux
        self.uy = uy
        self.nx = -uy
        self.ny = ux
        self.c = c

    @classmethod
    def from_points(cls, start: Vec2, end: Vec2) -> Optional[_LocalLine]:
        dx, dy, _ = _scaled_delta(start, end)
        length = math.hypot(dx, dy)
        if length == 0.0 or not math.isfinite(length):
            return None
        ux = dx / length
        uy = dy / length
        nx = -uy
        ny = ux
        start_norm = max(abs(start.x), abs(start.y))
        end_norm = max(abs(end.x), abs(end.y))
        anchor = start if start_norm <= end_norm else end
        c = _exact_line_constant(start, end, anchor)
        return cls(ux, uy, c)

    def parameter(self, point: Vec2) -> float:
        return _finite_fsum(self.ux * point.x, self.uy * point.y)

    def point(self, parameter: float) -> Vec2:
        return Vec2(
            _finite_fsum(self.nx * self.c, self.ux * parameter),
            _finite_fsum(self.ny * self.c, self.uy * parameter),
        )

    def signed_distance(self, point: Vec2) -> float:
        projection = _finite_fsum(self.nx * point.x, self.ny * point.y)
        return _finite_fsum(projection, -self.c)


def _local_topology_tolerance(points: list[Vec2]) -> float:
    if not points:
        return _PARALLEL_REL_TOL
    min_x = max_x = points[0].x
    min_y = max_y = points[0].y
    for point in points[1:]:
        if point.x < min_x:
            min_x = point.x
        elif point.x > max_x:
            max_x = point.x
        if point.y < min_y:
            min_y = point.y
        elif point.y > max_y:
            max_y = point.y
    span = max(max_x - min_x, max_y - min_y)
    return _PARALLEL_REL_TOL * span if span > 0.0 else _PARALLEL_REL_TOL


def _topology_tolerance(space: _LocalSpace, abs_tol: float) -> float:
    try:
        relative = math.ldexp(_PARALLEL_REL_TOL, max(space.exponent, space.exponent_y))
    except OverflowError:
        relative = math.inf
    return min(abs_tol, relative)


def _normalize_clipping_polygon(
    vertices: Iterable[Vec2],
    abs_tol: float,
    name: str = "clipping polygon",
    ccw: Optional[bool] = None,
) -> tuple[list[Vec2], _LocalSpace, list[Vec2]]:
    validated = as_vec2_list(vertices, "vertices")
    clip = _dedupe_consecutive(validated, _dedupe_tolerance(validated))
    if len(clip) < 3:
        raise ValueError(f"at least 3 distinct vertices as {name} required")
    area2 = _normalized_area2(clip)
    if abs(area2) <= 8.0 * _MACHINE_EPSILON * len(clip):
        raise ValueError(f"{name} must have non-zero area")
    if ccw is True and area2 < 0.0:
        clip.reverse()
        area2 = -area2
    space = _LocalSpace.from_points(clip)
    local = [space.to_local(vertex) for vertex in clip]
    return clip, space, local


def _lerp_scalar(a: float, b: float, t: float) -> float:
    if t <= 0.0:
        return a
    if t >= 1.0:
        return b
    if not (math.isfinite(a) and math.isfinite(b) and math.isfinite(t)):
        raise ValueError("interpolation inputs must be finite")
    delta = b - a
    if math.isfinite(delta):
        result = a + delta * t
        if math.isfinite(result):
            return result
    scale = _power_of_two_scale(max(abs(a), abs(b)))
    scaled_a = a / scale
    scaled_b = b / scale
    result = (scaled_a + (scaled_b - scaled_a) * t) * scale
    if not math.isfinite(result):
        raise ValueError("interpolation result is not finite")
    return result


def _lerp_scalar_clamped(a: float, b: float, t: float) -> float:
    if not math.isfinite(t):
        raise ValueError("interpolation parameter is not finite")
    t = min(max(t, 0.0), 1.0)
    result = _lerp_scalar(a, b, t)
    lower, upper = (a, b) if a <= b else (b, a)
    return min(max(result, lower), upper)


def _lerp_point(p0: Vec2, p1: Vec2, t: float) -> Vec2:
    if not math.isfinite(t):
        raise ValueError("interpolation parameter is not finite")
    if t <= 0.0:
        return p0
    if t >= 1.0:
        return p1
    if t <= 0.5:
        result = Vec2(
            _lerp_scalar_clamped(p0.x, p1.x, t),
            _lerp_scalar_clamped(p0.y, p1.y, t),
        )
    else:
        weight = 1.0 - t
        result = Vec2(
            _lerp_scalar_clamped(p1.x, p0.x, weight),
            _lerp_scalar_clamped(p1.y, p0.y, weight),
        )
    if not result.is_finite:
        raise ValueError("interpolation result is not finite")
    return result


def _intersection_from_distances(
    p0: Vec2, p1: Vec2, d0: float, d1: float
) -> Optional[Vec2]:
    if abs(d0) <= abs(d1):
        denominator = d0 - d1
        if denominator == 0.0:
            return None
        return _lerp_point(p0, p1, d0 / denominator)
    denominator = d1 - d0
    if denominator == 0.0:
        return None
    return _lerp_point(p1, p0, d1 / denominator)


def _scaled_delta(start: Vec2, end: Vec2) -> tuple[float, float, int]:
    dx = end.x - start.x
    dy = end.y - start.y
    if math.isfinite(dx) and math.isfinite(dy):
        max_delta = max(abs(dx), abs(dy))
        if max_delta == 0.0:
            return 0.0, 0.0, 0
        exponent = math.frexp(max_delta)[1]
        return (
            math.ldexp(dx, -exponent),
            math.ldexp(dy, -exponent),
            exponent,
        )
    max_abs = max(abs(start.x), abs(start.y), abs(end.x), abs(end.y))
    exponent = math.frexp(max_abs)[1]
    sx = math.ldexp(start.x, -exponent)
    sy = math.ldexp(start.y, -exponent)
    ex = math.ldexp(end.x, -exponent)
    ey = math.ldexp(end.y, -exponent)
    return ex - sx, ey - sy, exponent


class _LineFrame:
    """Line equation evaluator in a frame anchored to reference points."""

    __slots__ = ("space", "line", "s_start", "s_end")

    def __init__(self, start: Vec2, end: Vec2, extra_points: Sequence[Vec2] = ()):
        if extra_points:
            self.space = _LocalSpace.from_points(extra_points)
        else:
            self.space = _LocalSpace.from_points((start, end))
        local_start = self.space.to_local(start)
        local_end = self.space.to_local(end)
        self.line = _LocalLine.from_points(local_start, local_end)
        if self.line is None:
            self.s_start = 0.0
            self.s_end = 0.0
        else:
            self.s_start = self.line.parameter(local_start)
            self.s_end = self.line.parameter(local_end)

    def signed_distance_local(self, local_point: Vec2) -> float:
        if self.line is None:
            raise ZeroDivisionError("Line has zero length.")
        return self.line.signed_distance(local_point)

    def relation_local(self, local_point: Vec2, local_tolerance: float) -> int:
        value = self.signed_distance_local(local_point)
        if abs(value) <= local_tolerance:
            return 0
        if value < 0.0:
            return +1
        return -1


def _point_line_relation_from_local(
    frame: _LineFrame, local_point: Vec2, local_tolerance: float
) -> int:
    return frame.relation_local(local_point, local_tolerance)


def _point_line_relation_from_frame_local(
    frame: _LineFrame, point: Vec2, local_tolerance: float
) -> int:
    return _point_line_relation_from_local(
        frame, frame.space.to_local(point), local_tolerance
    )


def _point_line_relation_from_frame(
    frame: _LineFrame, point: Vec2, abs_tol: float
) -> int:
    return _point_line_relation_from_frame_local(
        frame, point, frame.space.scale_tolerance(abs_tol)
    )


def _point_line_relation_validated(
    point: Vec2, start: Vec2, end: Vec2, abs_tol: float
) -> int:
    frame = _LineFrame(start, end, (point,))
    return _point_line_relation_from_frame(frame, point, abs_tol)


def _has_collinear_edge_validated(
    polygon: list[Vec2], start: Vec2, end: Vec2, abs_tol: float
) -> bool:
    if len(polygon) == 0:
        return False
    frame = _LineFrame(start, end, polygon)
    a = polygon[-1]
    rel_a = _point_line_relation_from_frame(frame, a, abs_tol)
    for b in polygon:
        rel_b = _point_line_relation_from_frame(frame, b, abs_tol)
        if rel_a == 0 and rel_b == 0:
            return True
        a = b
        rel_a = rel_b
    return False


def _edge_distances(
    edge: tuple[float, float, float, float],
    p0: Vec2,
    p1: Vec2,
    tolerance: float,
) -> tuple[float, float, float]:
    ax, ay, ux, uy = edge
    rx0 = p0.x - ax
    ry0 = p0.y - ay
    rx1 = p1.x - ax
    ry1 = p1.y - ay
    max_abs = max(abs(rx0), abs(ry0), abs(rx1), abs(ry1))
    if max_abs == 0.0:
        return 0.0, 0.0, tolerance
    shift = 0 if 1e-100 <= max_abs <= 1e100 else math.frexp(max_abs)[1]
    if shift:
        rx0 = _ldexp_or_clamp(rx0, -shift)
        ry0 = _ldexp_or_clamp(ry0, -shift)
        rx1 = _ldexp_or_clamp(rx1, -shift)
        ry1 = _ldexp_or_clamp(ry1, -shift)
        tolerance = _scale_tolerance(tolerance, -shift)
    d0 = ux * ry0 - uy * rx0
    d1 = ux * ry1 - uy * rx1
    return d0, d1, tolerance


def _inside_half_plane(distance: float, tolerance: float) -> bool:
    return distance >= -tolerance


def _bbox_contains_point(bbox: BoundingBox2d, point: Vec2, abs_tol: float) -> bool:
    if not bbox.has_data:
        return False
    extmin = bbox.extmin
    extmax = bbox.extmax
    return (
        point.x >= extmin.x - abs_tol
        and point.x <= extmax.x + abs_tol
        and point.y >= extmin.y - abs_tol
        and point.y <= extmax.y + abs_tol
    )


def _bbox_overlaps(first: BoundingBox2d, second: BoundingBox2d, abs_tol: float) -> bool:
    if not first.has_data or not second.has_data:
        return False
    min0 = first.extmin
    max0 = first.extmax
    min1 = second.extmin
    max1 = second.extmax
    return (
        min0.x <= max1.x + abs_tol
        and max0.x + abs_tol >= min1.x
        and min0.y <= max1.y + abs_tol
        and max0.y + abs_tol >= min1.y
    )


class Clipping(Protocol):
    """Protocol for 2D clipping objects."""

    def clip_polygon(self, polygon: Sequence[Vec2]) -> Sequence[Sequence[Vec2]]:
        """Return the parts of the clipped polygon.

        Args:
            polygon: closed polygon as a sequence of :class:`Vec2` compatible
                objects

        Returns:
            sequence of clipped polygons

        Raises:
            TypeError: a vertex is not a point compatible object
            ValueError: a coordinate is not finite

        """

    def clip_polyline(self, polyline: Sequence[Vec2]) -> Sequence[Sequence[Vec2]]:
        """Return the parts of the clipped polyline.

        Args:
            polyline: polyline as a sequence of :class:`Vec2` compatible
                objects

        Returns:
            sequence of clipped polylines

        Raises:
            TypeError: a vertex is not a point compatible object
            ValueError: a coordinate is not finite

        """

    def clip_line(self, start: Vec2, end: Vec2) -> Sequence[tuple[Vec2, Vec2]]:
        """Return the parts of the clipped line.

        Args:
            start: start point of the line
            end: end point of the line

        Returns:
            sequence of clipped line segments

        Raises:
            TypeError: a point is not a point compatible object
            ValueError: a coordinate is not finite

        """

    def is_inside(self, point: Vec2) -> bool:
        """Return ``True`` if `point` is inside the clipping path.

        Args:
            point: point to test

        Returns:
            ``True`` if `point` is inside the clipping path

        Raises:
            TypeError: `point` is not a point compatible object
            ValueError: a coordinate is not finite

        """


def _clip_polyline(
    polyline: Sequence[Vec2],
    line_clipper: Callable[[Vec2, Vec2], Sequence[tuple[Vec2, Vec2]]],
    abs_tol: float,
) -> Sequence[Sequence[Vec2]]:
    """Return the parts of the clipped polyline."""
    points = as_vec2_list(polyline, "polyline")
    if len(points) < 2:
        return []
    merge_tolerance = min(abs_tol, _local_topology_tolerance(points))
    result: list[Vec2] = []
    parts: list[list[Vec2]] = []
    next_start = points[0]
    for end in points[1:]:
        start = next_start
        next_start = end
        for clipped_line in line_clipper(start, end):
            if len(clipped_line) != 2:
                continue
            if result:
                clip_start, clip_end = clipped_line
                if _isclose(result[-1], clip_start, merge_tolerance):
                    result.append(clip_end)
                    continue
                parts.append(result)
            result = list(clipped_line)
    if result:
        parts.append(result)
    return parts


class ConvexClippingPolygon2d:
    """Clip geometry at an arbitrary convex 2D polygon.

    The clipping boundary counts as inside for all clipping operations. The
    default `abs_tol` is a numerical tolerance and does not offset the clipping
    boundary. A non-default `abs_tol` expands every clipping edge outward by
    that absolute distance.

    Args:
        vertices: vertices of the convex clipping polygon as an iterable of
            :class:`Vec2` compatible objects or a 2D NumPy array
        ccw_check: reverse clockwise oriented vertices if ``True``
        abs_tol: non-negative absolute tolerance for duplicate detection and
            boundary tests

    Raises:
        TypeError: a vertex is not a point compatible object
        ValueError: fewer than three distinct vertices are given, a coordinate
            is not finite, the polygon has zero area, `abs_tol` is not finite
            or negative, or tolerance expansion is not representable for the
            polygon aspect ratio

    """

    def __init__(self, vertices: Iterable[Vec2], ccw_check=True, abs_tol=TOLERANCE):
        self.abs_tol = as_tolerance(abs_tol)
        clip, space, local = _normalize_clipping_polygon(
            vertices, self.abs_tol, ccw=bool(ccw_check)
        )
        self._boundary_tolerance = 0.0 if self.abs_tol == TOLERANCE else self.abs_tol
        if space.is_anisotropic and self._boundary_tolerance > 0.0:
            raise ValueError(
                "clipping polygon aspect ratio is too extreme for tolerance expansion"
            )
        self._clipping_polygon: list[Vec2] = clip
        self._space = space
        self._local_boundary_tolerance = (
            0.0
            if space.is_anisotropic
            else space.scale_tolerance(self._boundary_tolerance)
        )
        self._local_tolerance = (
            0.0 if space.is_anisotropic else space.scale_tolerance(self.abs_tol)
        )
        self._local_polygon = local
        self._edges = self._build_edges(local)

    @staticmethod
    def _build_edges(
        local_polygon: list[Vec2],
    ) -> list[tuple[float, float, float, float]]:
        edges: list[tuple[float, float, float, float]] = []
        size = len(local_polygon)
        for index in range(size):
            start = local_polygon[index - 1]
            end = local_polygon[index]
            dx = end.x - start.x
            dy = end.y - start.y
            length = math.hypot(dx, dy)
            if length == 0.0:
                continue
            edges.append((start.x, start.y, dx / length, dy / length))
        return edges

    def clip_polyline(self, polyline: Sequence[Vec2]) -> Sequence[Sequence[Vec2]]:
        """Return the parts of the clipped polyline.

        Args:
            polyline: polyline as a sequence of :class:`Vec2` compatible
                objects or a 2D NumPy array

        Returns:
            sequence of clipped polylines

        Raises:
            TypeError: a vertex is not a point compatible object
            ValueError: a coordinate is not finite

        """
        return _clip_polyline(polyline, self.clip_line, abs_tol=self.abs_tol)

    def clip_line(self, start: Vec2, end: Vec2) -> Sequence[tuple[Vec2, Vec2]]:
        """Return the parts of the clipped line.

        The clipping boundary counts as inside.

        Args:
            start: start point of the line
            end: end point of the line

        Returns:
            sequence with one clipped line segment or an empty tuple

        Raises:
            TypeError: a point is not a point compatible object
            ValueError: a coordinate is not finite, or an intersection point is
                not finite

        """
        p0 = as_vec2(start, "start")
        p1 = as_vec2(end, "end")
        local_start = self._space.to_local(p0)
        local_end = self._space.to_local(p1)
        return self._clip_line_local(p0, p1, local_start, local_end)

    def _clip_line_local(
        self, p0: Vec2, p1: Vec2, local_start: Vec2, local_end: Vec2
    ) -> Sequence[tuple[Vec2, Vec2]]:
        """Clip a line against half-planes in a local frame."""
        line = _LocalLine.from_points(local_start, local_end)
        if line is None:
            if self.is_inside(p0):
                return ((p0, p1),)
            return tuple()
        s_start = line.parameter(local_start)
        s_end = line.parameter(local_end)
        forward = s_start <= s_end
        low = s_start if forward else s_end
        high = s_end if forward else s_start
        tolerance = self._local_boundary_tolerance
        for edge in self._edges:
            ax, ay, edge_ux, edge_uy = edge
            nx = -edge_uy
            ny = edge_ux
            beta = _finite_fsum(nx * line.ux, ny * line.uy)
            base_x = _finite_fsum(line.nx * line.c, -ax)
            base_y = _finite_fsum(line.ny * line.c, -ay)
            alpha = _finite_fsum(nx * base_x, ny * base_y)
            if abs(beta) <= _PARALLEL_REL_TOL:
                if alpha < -tolerance:
                    return tuple()
                continue
            constraint = (-tolerance - alpha) / beta
            if math.isnan(constraint):
                return tuple()
            if beta > 0.0:
                low = max(low, constraint)
            else:
                high = min(high, constraint)
            if low > high:
                return tuple()

        def point_at(parameter: float) -> Vec2:
            if parameter == s_start:
                return p0
            if parameter == s_end:
                return p1
            return self._space.to_world(line.point(parameter))

        start_point = point_at(low)
        end_point = point_at(high)
        if forward:
            return ((start_point, end_point),)
        return ((end_point, start_point),)

    def clip_polygon(self, polygon: Sequence[Vec2]) -> Sequence[Sequence[Vec2]]:
        """Return the parts of the clipped polygon.

        A polygon is a closed polyline and the result is a tuple containing the
        clipped polygon.

        Args:
            polygon: closed polygon as a sequence of :class:`Vec2` compatible
                objects or a 2D NumPy array

        Returns:
            tuple containing the clipped polygon vertex list

        Raises:
            TypeError: a vertex is not a point compatible object
            ValueError: a coordinate is not finite, or an intersection point is
                not finite

        """
        clipped = as_vec2_list(polygon, "polygon")
        edges = self._edges
        local_space = self._space
        tolerance = self._local_boundary_tolerance
        topology_tolerance = _topology_tolerance(local_space, self.abs_tol)
        for edge in edges:
            if not clipped:
                break
            vertices = clipped.copy()
            if len(vertices) > 1 and _isclose(
                vertices[0], vertices[-1], topology_tolerance
            ):
                vertices.pop()
            if not vertices:
                clipped = []
                break
            clipped = []
            local_vertices = [local_space.to_local(v) for v in vertices]
            edge_start = vertices[-1]
            local_start = local_vertices[-1]
            for edge_end, local_end in zip(vertices, local_vertices):
                d0, d1, scaled_tolerance = _edge_distances(
                    edge, local_start, local_end, tolerance
                )
                e0 = d0 + scaled_tolerance
                e1 = d1 + scaled_tolerance
                inside0 = e0 >= 0.0
                inside1 = e1 >= 0.0
                if inside1:
                    if not inside0:
                        intersection = _intersection_from_distances(
                            edge_start, edge_end, e0, e1
                        )
                        if intersection is not None:
                            clipped.append(intersection)
                    clipped.append(edge_end)
                elif inside0:
                    intersection = _intersection_from_distances(
                        edge_start, edge_end, e0, e1
                    )
                    if intersection is not None:
                        clipped.append(intersection)
                edge_start = edge_end
                local_start = local_end
        if clipped:
            clipped = _dedupe_consecutive(clipped, topology_tolerance)
        if len(clipped) < 3 or _zero_area(clipped):
            return ([],)
        return (clipped,)

    def is_inside(self, point: Vec2) -> bool:
        """Return ``True`` if `point` is inside the clipping polygon.

        The clipping boundary counts as inside.

        Args:
            point: point to test

        Returns:
            ``True`` if `point` is inside the clipping polygon

        Raises:
            TypeError: `point` is not a point compatible object
            ValueError: a coordinate is not finite

        """
        p = as_vec2(point, "point")
        local_point = self._space.to_local(p)
        tolerance = self._local_tolerance
        for edge in self._edges:
            distance, _, scaled_tolerance = _edge_distances(
                edge, local_point, local_point, tolerance
            )
            if not _inside_half_plane(distance, scaled_tolerance):
                return False
        return True


class ClippingRect2d:
    """Clip geometry at an axis-aligned rectangle.

    All rectangle sides are parallel to the x-axis and the y-axis. The clipping
    boundary counts as inside for all clipping operations. The default
    `abs_tol` is a numerical tolerance and does not offset the clipping
    boundary. A non-default `abs_tol` expands the clipping rectangle outward by
    that absolute distance.

    Args:
        bottom_left: bottom-left or top-right corner of the clipping rectangle
        top_right: top-right or bottom-left corner of the clipping rectangle
        abs_tol: non-negative absolute tolerance for duplicate detection and
            boundary tests

    Raises:
        TypeError: a corner is not a point compatible object
        ValueError: a corner coordinate is not finite, or `abs_tol` is not
            finite or negative

    """

    def __init__(self, bottom_left: Vec2, top_right: Vec2, abs_tol=TOLERANCE):
        self.abs_tol = as_tolerance(abs_tol)
        self._boundary_tolerance = 0.0 if self.abs_tol == TOLERANCE else self.abs_tol
        corner0 = as_vec2(bottom_left, "bottom_left")
        corner1 = as_vec2(top_right, "top_right")
        self._bbox = BoundingBox2d((corner0, corner1))
        bottom_left_vec = self._bbox.extmin
        top_right_vec = self._bbox.extmax
        self._clipping_polygon: Optional[ConvexClippingPolygon2d] = None
        if (
            bottom_left_vec.x != top_right_vec.x
            and bottom_left_vec.y != top_right_vec.y
        ):
            self._clipping_polygon = ConvexClippingPolygon2d(
                [
                    bottom_left_vec,
                    Vec2(top_right_vec.x, bottom_left_vec.y),
                    top_right_vec,
                    Vec2(bottom_left_vec.x, top_right_vec.y),
                ],
                ccw_check=False,
                abs_tol=self.abs_tol,
            )
        elif self._boundary_tolerance > 0.0:
            extmin = Vec2(
                bottom_left_vec.x - self._boundary_tolerance,
                bottom_left_vec.y - self._boundary_tolerance,
            )
            extmax = Vec2(
                top_right_vec.x + self._boundary_tolerance,
                top_right_vec.y + self._boundary_tolerance,
            )
            self._clipping_polygon = ConvexClippingPolygon2d(
                [
                    extmin,
                    Vec2(extmax.x, extmin.y),
                    extmax,
                    Vec2(extmin.x, extmax.y),
                ],
                ccw_check=False,
                abs_tol=0.0,
            )
        self._line_clipper = CohenSutherlandLineClipping2d(
            self._bbox.extmin, self._bbox.extmax
        )
        self._line_clipper._abs_tol = self._boundary_tolerance

    def clip_polygon(self, polygon: Sequence[Vec2]) -> Sequence[Sequence[Vec2]]:
        """Return the parts of the clipped polygon.

        A polygon is a closed polyline.

        Args:
            polygon: closed polygon as a sequence of :class:`Vec2` compatible
                objects or a 2D NumPy array

        Returns:
            tuple containing the clipped polygon vertex list

        Raises:
            TypeError: a vertex is not a point compatible object
            ValueError: a coordinate is not finite, or an intersection point is
                not finite

        """
        if self._clipping_polygon is None:
            as_vec2_list(polygon, "polygon")
            return ([],)
        return self._clipping_polygon.clip_polygon(polygon)

    def clip_polyline(self, polyline: Sequence[Vec2]) -> Sequence[Sequence[Vec2]]:
        """Return the parts of the clipped polyline.

        Args:
            polyline: polyline as a sequence of :class:`Vec2` compatible
                objects or a 2D NumPy array

        Returns:
            sequence of clipped polylines

        Raises:
            TypeError: a vertex is not a point compatible object
            ValueError: a coordinate is not finite

        """
        return _clip_polyline(polyline, self.clip_line, self.abs_tol)

    def clip_line(self, start: Vec2, end: Vec2) -> Sequence[tuple[Vec2, Vec2]]:
        """Return the parts of the clipped line.

        Args:
            start: start point of the line
            end: end point of the line

        Returns:
            sequence with one clipped line segment or an empty tuple

        Raises:
            TypeError: a point is not a point compatible object
            ValueError: a coordinate is not finite

        """
        if self._boundary_tolerance > 0.0 and self._clipping_polygon is not None:
            return self._clipping_polygon.clip_line(start, end)
        result = self._line_clipper.clip_line(start, end)
        if len(result) == 2:
            return (result,)  # type: ignore
        return tuple()

    def is_inside(self, point: Vec2) -> bool:
        """Return ``True`` if `point` is inside the clipping rectangle.

        The clipping boundary counts as inside.

        Args:
            point: point to test

        Returns:
            ``True`` if `point` is inside the clipping rectangle

        Raises:
            TypeError: `point` is not a point compatible object
            ValueError: a coordinate is not finite

        """
        p = as_vec2(point, "point")
        return _bbox_contains_point(self._bbox, p, self.abs_tol)

    def has_intersection(self, other: BoundingBox2d) -> bool:
        """Return ``True`` if `other` intersects the clipping rectangle.

        Args:
            other: bounding box to test

        Returns:
            ``True`` if `other` intersects the clipping rectangle

        Raises:
            TypeError: `other` is not a :class:`BoundingBox2d` object

        """
        if not isinstance(other, BoundingBox2d):
            raise TypeError("other must be a BoundingBox2d object")
        if self._boundary_tolerance == 0.0:
            return self._bbox.has_intersection(other)
        extmin = self._bbox.extmin
        extmax = self._bbox.extmax
        tolerance = self._boundary_tolerance
        expanded = BoundingBox2d(
            (
                Vec2(extmin.x - tolerance, extmin.y - tolerance),
                Vec2(extmax.x + tolerance, extmax.y + tolerance),
            )
        )
        return expanded.has_intersection(other)


class ConcaveClippingPolygon2d:
    """Clip geometry at an arbitrary concave 2D polygon.

    The clipping boundary counts as inside for all clipping operations. The
    default `abs_tol` is a numerical tolerance and does not offset the clipping
    boundary. A non-default `abs_tol` expands the boundary by the Euclidean
    distance `abs_tol` for point and line clipping.

    Args:
        vertices: vertices of the concave clipping polygon as an iterable of
            :class:`Vec2` compatible objects or a 2D NumPy array
        abs_tol: non-negative absolute tolerance for duplicate detection and
            boundary tests

    Raises:
        TypeError: a vertex is not a point compatible object
        ValueError: fewer than three distinct vertices are given, a coordinate
            is not finite, the polygon has zero area, `abs_tol` is not finite
            or negative, or tolerance expansion is not representable for the
            polygon aspect ratio

    """

    def __init__(self, vertices: Iterable[Vec2], abs_tol=TOLERANCE):
        self.abs_tol = as_tolerance(abs_tol)
        clip, space, local = _normalize_clipping_polygon(vertices, self.abs_tol)
        self._boundary_tolerance = 0.0 if self.abs_tol == TOLERANCE else self.abs_tol
        if space.is_anisotropic and self._boundary_tolerance > 0.0:
            raise ValueError(
                "clipping polygon aspect ratio is too extreme for tolerance expansion"
            )
        self._clipping_polygon: list[Vec2] = clip
        self._space = space
        self._local_tolerance = (
            0.0 if space.is_anisotropic else space.scale_tolerance(self.abs_tol)
        )
        self._local_polygon = local
        self._local_topology_tolerance = _local_topology_tolerance(local)
        self._bbox = BoundingBox2d(clip)

    def _is_inside_local(self, local_point: Vec2) -> bool:
        return (
            is_point_in_polygon_2d(
                local_point,
                self._local_polygon,
                abs_tol=self._local_tolerance,
            )
            >= 0
        )

    def is_inside(self, point: Vec2) -> bool:
        """Return ``True`` if `point` is inside the clipping polygon.

        The clipping boundary counts as inside.

        Args:
            point: point to test

        Returns:
            ``True`` if `point` is inside the clipping polygon

        Raises:
            TypeError: `point` is not a point compatible object
            ValueError: a coordinate is not finite

        """
        p = as_vec2(point, "point")
        if not _bbox_contains_point(self._bbox, p, self.abs_tol):
            return False
        return self._is_inside_local(self._space.to_local(p))

    def _tolerant_line_segments(
        self, p0: Vec2, p1: Vec2, local_start: Vec2, local_end: Vec2
    ) -> list[tuple[Vec2, Vec2]]:
        """Return clipped segments for a Euclidean tolerance."""
        line = _LocalLine.from_points(local_start, local_end)
        if line is None:
            if self._is_inside_local(local_start):
                return [(p0, p1)]
            return []
        s_start = line.parameter(local_start)
        s_end = line.parameter(local_end)
        if not s_start < s_end:
            if self._is_inside_local(local_start):
                return [(p0, p1)]
            return []
        tolerance = self._local_tolerance
        candidates = [s_start, s_end]
        polygon = self._local_polygon
        size = len(polygon)

        def add_candidate(value: float) -> None:
            if s_start < value < s_end and math.isfinite(value):
                candidates.append(value)

        for vertex in polygon:
            add_candidate(line.parameter(vertex))
            distance = line.signed_distance(vertex)
            if abs(distance) <= tolerance:
                offset_sq = tolerance * tolerance - distance * distance
                offset = math.sqrt(max(offset_sq, 0.0))
                center = line.parameter(vertex)
                add_candidate(center - offset)
                add_candidate(center + offset)
        for index in range(size):
            start = polygon[index]
            end = polygon[(index + 1) % size]
            edge_dx = end.x - start.x
            edge_dy = end.y - start.y
            edge_length = math.hypot(edge_dx, edge_dy)
            if edge_length == 0.0:
                continue
            edge_ux = edge_dx / edge_length
            edge_uy = edge_dy / edge_length
            edge_nx = -edge_uy
            edge_ny = edge_ux
            denominator = _finite_fsum(line.nx * edge_ux, line.ny * edge_uy)
            if abs(denominator) <= _PARALLEL_REL_TOL:
                continue
            for sign in (-1.0, 1.0):
                offset = tolerance * sign
                offset_x = start.x + edge_nx * offset
                offset_y = start.y + edge_ny * offset
                numerator = _finite_fsum(line.nx * offset_x, line.ny * offset_y)
                along = (line.c - numerator) / denominator
                if not (-tolerance <= along <= edge_length + tolerance):
                    continue
                point_x = offset_x + edge_ux * along
                point_y = offset_y + edge_uy * along
                if not (math.isfinite(point_x) and math.isfinite(point_y)):
                    continue
                add_candidate(line.parameter(Vec2(point_x, point_y)))
        candidates.sort()
        intervals: list[tuple[float, float]] = []
        interval_start: Optional[float] = None
        interval_end = 0.0
        for index in range(len(candidates) - 1):
            low = candidates[index]
            high = candidates[index + 1]
            if high <= low:
                continue
            midpoint_s = low * 0.5 + high * 0.5
            midpoint = line.point(midpoint_s)
            if midpoint.is_finite and self._is_inside_local(midpoint):
                if interval_start is None:
                    interval_start = low
                interval_end = high
            elif interval_start is not None:
                intervals.append((interval_start, interval_end))
                interval_start = None
        if interval_start is not None:
            intervals.append((interval_start, interval_end))
        segments: list[tuple[Vec2, Vec2]] = []
        for start_s, end_s in intervals:
            start_point = (
                p0 if start_s == s_start else self._space.to_world(line.point(start_s))
            )
            end_point = (
                p1 if end_s == s_end else self._space.to_world(line.point(end_s))
            )
            segments.append((start_point, end_point))
        return segments

    def clip_line(self, start: Vec2, end: Vec2) -> Sequence[tuple[Vec2, Vec2]]:
        """Return the parts of the clipped line.

        Args:
            start: start point of the line
            end: end point of the line

        Returns:
            sequence with the clipped line segments

        Raises:
            TypeError: a point is not a point compatible object
            ValueError: a coordinate is not finite, or a result is not finite

        """
        p0 = as_vec2(start, "start")
        p1 = as_vec2(end, "end")
        line_box = BoundingBox2d((p0, p1))
        if not _bbox_overlaps(self._bbox, line_box, self.abs_tol):
            return tuple()
        if p0 == p1:
            if self.is_inside(p0):
                return ((p0, p1),)
            return tuple()
        local_start = self._space.to_local(p0)
        local_end = self._space.to_local(p1)
        if local_start == local_end:
            if self._is_inside_local(local_start):
                return ((p0, p1),)
            return tuple()
        if self._boundary_tolerance > 0.0:
            return self._tolerant_line_segments(p0, p1, local_start, local_end)
        intersections_local = _polygon_line_intersections_validated(
            self._local_polygon,
            (local_start, local_end),
            self._local_tolerance,
        )
        start_is_inside = self._is_inside_local(local_start)
        if len(intersections_local) == 0:
            if start_is_inside:
                return ((p0, p1),)
            return tuple()
        end_is_inside = self._is_inside_local(local_end)
        topology_tolerance = self._local_topology_tolerance
        if end_is_inside and not _isclose(
            intersections_local[-1], local_end, topology_tolerance
        ):
            intersections_local.append(local_end)
        if start_is_inside and not _isclose(
            intersections_local[0], local_start, topology_tolerance
        ):
            intersections_local.insert(0, local_start)
        if len(intersections_local) > 1 and _isclose(
            intersections_local[0], intersections_local[1], topology_tolerance
        ):
            intersections_local.pop(0)
        if len(intersections_local) > 1 and _isclose(
            intersections_local[-1], intersections_local[-2], topology_tolerance
        ):
            intersections_local.pop()
        if _has_collinear_edge_validated(
            self._local_polygon,
            local_start,
            local_end,
            topology_tolerance,
        ):
            segments: list[tuple[Vec2, Vec2]] = []
            for a, b in pairwise(intersections_local):
                if _isclose(a, b, topology_tolerance):
                    continue
                midpoint = _lerp_point(a, b, 0.5)
                if self._is_inside_local(midpoint):
                    segments.append((self._space.to_world(a), self._space.to_world(b)))
            return segments
        segments = []
        for a, b in take2(intersections_local):
            if _isclose(a, b, topology_tolerance):
                continue
            segments.append((self._space.to_world(a), self._space.to_world(b)))
        return segments

    def clip_polyline(self, polyline: Sequence[Vec2]) -> Sequence[Sequence[Vec2]]:
        """Return the parts of the clipped polyline.

        Args:
            polyline: polyline as a sequence of :class:`Vec2` compatible
                objects or a 2D NumPy array

        Returns:
            sequence of clipped polylines

        Raises:
            TypeError: a vertex is not a point compatible object
            ValueError: a coordinate is not finite

        """
        return _clip_polyline(polyline, self.clip_line, self.abs_tol)

    def clip_polygon(self, polygon: Sequence[Vec2]) -> Sequence[Sequence[Vec2]]:
        """Return the parts of the clipped polygon.

        A polygon is a closed polyline.

        Args:
            polygon: closed polygon as a sequence of :class:`Vec2` compatible
                objects or a 2D NumPy array

        Returns:
            sequence of clipped polygons

        Raises:
            TypeError: a vertex is not a point compatible object
            ValueError: a coordinate is not finite

        """
        vertices = as_vec2_list(polygon, "polygon")
        abs_tol = self.abs_tol
        closing_tolerance = _dedupe_tolerance(vertices)
        if len(vertices) > 1 and _isclose(vertices[0], vertices[-1], closing_tolerance):
            vertices.pop()
        if len(vertices) < 3:
            return tuple()
        if _zero_area(vertices):
            return tuple()
        polygon_box = BoundingBox2d(vertices)
        if not _bbox_overlaps(self._bbox, polygon_box, self.abs_tol):
            return tuple()
        result = _gh_intersection(self._clipping_polygon, vertices)
        if len(result) == 0:
            is_outside = any(not self.is_inside(v) for v in vertices)
            if is_outside:
                return tuple()
            return (vertices,)
        return result


def _gh_intersection(clipper: list[Vec2], subject: list[Vec2]) -> list[list[Vec2]]:
    gh_clipper = GHPolygon._from_vec2_unchecked(clipper)
    gh_subject = GHPolygon._from_vec2_unchecked(subject)
    return gh_clipper.intersection(gh_subject)


def clip_arbitrary_polygons(
    clipper: Sequence[Vec2], subject: Sequence[Vec2]
) -> Sequence[Sequence[Vec2]]:
    """Return the parts of the clipped `subject` polygon.

    Both polygons can be concave. The function uses the Greiner-Hormann
    algorithm and requires intersecting polygons without collinear shared
    edges.

    Args:
        clipper: closed clipping polygon as a sequence of :class:`Vec2`
            compatible objects
        subject: closed subject polygon as a sequence of :class:`Vec2`
            compatible objects

    Returns:
        sequence of clipped polygons

    Raises:
        TypeError: a vertex is not a point compatible object
        ValueError: a coordinate is not finite, fewer than three vertices are
            given, or a polygon has zero area

    """
    gh_clipper = GHPolygon.from_vec2(as_vec2_list(clipper, "clipper"))
    gh_subject = GHPolygon.from_vec2(as_vec2_list(subject, "subject"))
    return gh_clipper.intersection(gh_subject)


def has_collinear_edge(
    polygon: Sequence[Vec2],
    start: Vec2,
    end: Vec2,
    abs_tol: float = TOLERANCE,
) -> bool:
    """Return ``True`` if `polygon` has any edge collinear to `start` to `end`.

    Args:
        polygon: closed polygon as a sequence of :class:`Vec2` compatible
            objects
        start: start point of the line
        end: end point of the line
        abs_tol: non-negative absolute distance tolerance for the on-line test

    Returns:
        ``True`` if an edge is collinear to the line

    Raises:
        TypeError: an input is not a point compatible object
        ValueError: a coordinate is not finite, or `abs_tol` is not finite or
            negative
        ZeroDivisionError: the line has zero length

    """
    vertices = as_vec2_list(polygon, "polygon")
    p0 = as_vec2(start, "start")
    p1 = as_vec2(end, "end")
    tolerance = as_tolerance(abs_tol)
    return _has_collinear_edge_validated(vertices, p0, p1, tolerance)


def _polygon_line_intersections_validated(
    polygon: list[Vec2], line: tuple[Vec2, Vec2], abs_tol: float
) -> list[Vec2]:
    intersections: list[tuple[float, Vec2]] = []
    start, end = line
    if start == end:
        return []
    size = len(polygon)
    if size < 3:
        return []
    frame = _LineFrame(start, end, polygon)
    if frame.line is None:
        return []
    local_polygon = [frame.space.to_local(point) for point in polygon]
    min_x = max_x = local_polygon[0].x
    min_y = max_y = local_polygon[0].y
    for local_point in local_polygon[1:]:
        if local_point.x < min_x:
            min_x = local_point.x
        elif local_point.x > max_x:
            max_x = local_point.x
        if local_point.y < min_y:
            min_y = local_point.y
        elif local_point.y > max_y:
            max_y = local_point.y
    span = max(max_x - min_x, max_y - min_y)
    topology_tolerance = _PARALLEL_REL_TOL * span if span > 0.0 else _PARALLEL_REL_TOL
    s_min = min(frame.s_start, frame.s_end)
    s_max = max(frame.s_start, frame.s_end)
    local_line = frame.line
    for index in range(size):
        local_a = local_polygon[index - 1]
        local_b = local_polygon[index]
        va = frame.signed_distance_local(local_a)
        vb = frame.signed_distance_local(local_b)
        edge_dx = local_b.x - local_a.x
        edge_dy = local_b.y - local_a.y
        edge_length = math.hypot(edge_dx, edge_dy)
        if edge_length == 0.0:
            continue
        if abs(vb - va) <= _PARALLEL_REL_TOL * edge_length:
            continue
        denominator = va - vb
        if denominator == 0.0:
            continue
        us = va / denominator
        if not 0.0 <= us <= 1.0:
            continue
        edge_nx = -edge_dy / edge_length
        edge_ny = edge_dx / edge_length
        edge_constant = _finite_fsum(edge_nx * local_a.x, edge_ny * local_a.y)
        determinant = local_line.nx * edge_ny - local_line.ny * edge_nx
        if determinant == 0.0:
            continue
        ip_local = Vec2(
            (local_line.c * edge_ny - local_line.ny * edge_constant) / determinant,
            (local_line.nx * edge_constant - local_line.c * edge_nx) / determinant,
        )
        line_parameter = local_line.parameter(ip_local)
        if not s_min <= line_parameter <= s_max:
            continue
        ip = frame.space.to_world(ip_local)
        if us <= _PARALLEL_REL_TOL:
            a_prev_local = local_polygon[index - 2]
            rel_prev = frame.relation_local(a_prev_local, topology_tolerance)
            rel_next = frame.relation_local(local_b, topology_tolerance)
            if rel_prev == rel_next:
                continue
        elif us >= 1.0 - _PARALLEL_REL_TOL:
            b_next_local = local_polygon[(index + 1) % size]
            rel_prev = frame.relation_local(local_a, topology_tolerance)
            rel_next = frame.relation_local(b_next_local, topology_tolerance)
            if rel_prev == rel_next:
                continue
        intersections.append((line_parameter, ip))
    intersections.sort(key=lambda item: item[0])
    return [item[1] for item in intersections]


def polygon_line_intersections_2d(
    polygon: Sequence[Vec2],
    line: tuple[Vec2, Vec2],
    abs_tol: float = TOLERANCE,
) -> list[Vec2]:
    """Return all intersections of `polygon` with `line`.

    The intersection points are ordered from start to end of the line. Start
    and end points are not included if they are not explicit intersection
    points. The function returns duplicate intersection points when the line
    intersects at the connection point of two polygon edges.

    Args:
        polygon: closed polygon as a sequence of :class:`Vec2` compatible
            objects
        line: start and end point of the line
        abs_tol: non-negative absolute tolerance for endpoint and relation tests

    Returns:
        list of intersection points as :class:`Vec2` objects

    Raises:
        TypeError: an input is not a point compatible object
        ValueError: a coordinate is not finite, or `abs_tol` is not finite or
            negative

    """
    vertices = as_vec2_list(polygon, "polygon")
    try:
        start, end = line
    except (TypeError, ValueError):
        raise ValueError("line must contain two points") from None
    p0 = as_vec2(start, "start")
    p1 = as_vec2(end, "end")
    tolerance = as_tolerance(abs_tol)
    return _polygon_line_intersections_validated(vertices, (p0, p1), tolerance)


def _validate_outer_bounds(outer_bounds: BoundingBox2d) -> tuple[Vec2, Vec2]:
    if not isinstance(outer_bounds, BoundingBox2d):
        raise TypeError("outer_bounds must be a BoundingBox2d object")
    if not outer_bounds.has_data:
        raise ValueError("outer_bounds must not be empty")
    extmin = outer_bounds.extmin
    extmax = outer_bounds.extmax
    if not (extmin.is_finite and extmax.is_finite):
        raise ValueError("outer_bounds must have finite coordinates")
    if extmin.x == extmax.x or extmin.y == extmax.y:
        raise ValueError("outer_bounds must have non-zero width and height")
    return extmin, extmax


def _validate_inner_bounds(
    inner: list[Vec2], extmin: Vec2, extmax: Vec2, abs_tol: float
) -> None:
    for vertex in inner:
        if (
            (vertex.x < extmin.x and not _scalar_isclose(vertex.x, extmin.x, abs_tol))
            or (
                vertex.x > extmax.x and not _scalar_isclose(vertex.x, extmax.x, abs_tol)
            )
            or (
                vertex.y < extmin.y and not _scalar_isclose(vertex.y, extmin.y, abs_tol)
            )
            or (
                vertex.y > extmax.y and not _scalar_isclose(vertex.y, extmax.y, abs_tol)
            )
        ):
            raise ValueError("inner_polygon must be inside outer_bounds")


class InvertedClippingPolygon2d(ConcaveClippingPolygon2d):
    """Clip geometry at an inverted clipping path.

    Everything between the inner polygon and the outer extents counts as
    inside. The inner clipping path is an arbitrary 2D polygon. The inner
    polygon must be completely inside `outer_bounds`. The default `abs_tol` is
    a numerical tolerance and does not offset the clipping boundary. A
    non-default `abs_tol` expands the boundary by the Euclidean distance
    `abs_tol` for point and line clipping.

    Args:
        inner_polygon: vertices of the inner polygon as an iterable of
            :class:`Vec2` compatible objects or a 2D NumPy array
        outer_bounds: outer bounds as :class:`BoundingBox2d` object
        abs_tol: non-negative absolute tolerance for duplicate detection,
            boundary tests and containment tests

    Raises:
        TypeError: a vertex or `outer_bounds` has an invalid type
        ValueError: fewer than three distinct inner vertices are given, a
            coordinate is not finite, the inner polygon has zero area, the
            bounds are empty or degenerate, the inner polygon is not inside
            `outer_bounds`, `abs_tol` is not finite or negative, or tolerance
            expansion is not representable for the polygon aspect ratio

    """

    def __init__(
        self,
        inner_polygon: Iterable[Vec2],
        outer_bounds: BoundingBox2d,
        abs_tol=TOLERANCE,
    ):
        self.abs_tol = as_tolerance(abs_tol)
        clip = as_vec2_list(inner_polygon, "inner_polygon")
        self._clipping_polygon = make_inverted_clipping_polygon(
            clip, outer_bounds, self.abs_tol
        )
        self._bbox = outer_bounds
        open_clip = self._clipping_polygon[:-1]
        self._space = _LocalSpace.from_points(self._clipping_polygon)
        local = [self._space.to_local(v) for v in open_clip]
        self._boundary_tolerance = 0.0 if self.abs_tol == TOLERANCE else self.abs_tol
        if self._space.is_anisotropic and self._boundary_tolerance > 0.0:
            raise ValueError(
                "clipping polygon aspect ratio is too extreme for tolerance expansion"
            )
        self._local_tolerance = (
            0.0
            if self._space.is_anisotropic
            else self._space.scale_tolerance(self.abs_tol)
        )
        self._local_polygon = local
        self._local_topology_tolerance = _local_topology_tolerance(local)


def make_inverted_clipping_polygon(
    inner_polygon: Iterable[Vec2],
    outer_bounds: BoundingBox2d,
    abs_tol=TOLERANCE,
) -> list[Vec2]:
    """Create a closed inverted clipping polygon.

    The function connects the inner polygon with the surrounding rectangle at
    their closest vertices.

    Args:
        inner_polygon: vertices of the inner polygon as an iterable of
            :class:`Vec2` compatible objects
        outer_bounds: outer bounds as :class:`BoundingBox2d` object
        abs_tol: non-negative absolute tolerance for duplicate detection and
            containment tests

    Returns:
        closed clipping polygon as a list of :class:`Vec2` objects

    Raises:
        TypeError: a vertex or `outer_bounds` has an invalid type
        ValueError: fewer than three distinct inner vertices are given, a
            coordinate is not finite, the inner polygon has zero area, the
            bounds are empty or degenerate, the inner polygon is not inside
            `outer_bounds`, or `abs_tol` is not finite or negative

    """
    tolerance = as_tolerance(abs_tol)
    vertices = as_vec2_list(inner_polygon, "inner_polygon")
    extmin, extmax = _validate_outer_bounds(outer_bounds)
    inner = _dedupe_consecutive(vertices, _dedupe_tolerance(vertices))
    if len(inner) < 3:
        raise ValueError("at least 3 distinct vertices as inner polygon required")
    if _zero_area(inner):
        raise ValueError("inner polygon must have non-zero area")
    _validate_inner_bounds(inner, extmin, extmax, tolerance)
    outer_rect = list(outer_bounds.rect_vertices())  # counter-clockwise
    outer_rect.reverse()  # clockwise
    ci, co = find_closest_vertices(inner, outer_rect)
    result = inner[ci:]
    result.extend(inner[: ci + 1])
    result.extend(outer_rect[co:])
    result.extend(outer_rect[: co + 1])
    result.append(result[0])
    return result


def find_closest_vertices(
    vertices0: Sequence[Vec2], vertices1: Sequence[Vec2]
) -> tuple[int, int]:
    """Return the indices of the closest vertices of both vertex sequences.

    Args:
        vertices0: first vertex sequence as an iterable of :class:`Vec2`
            compatible objects
        vertices1: second vertex sequence as an iterable of :class:`Vec2`
            compatible objects

    Returns:
        tuple of the indices of the closest vertices

    Raises:
        TypeError: a vertex is not a point compatible object
        ValueError: a coordinate is not finite, or an input is empty

    """
    points0 = as_vec2_list(vertices0, "vertices0")
    points1 = as_vec2_list(vertices1, "vertices1")
    if not points0 or not points1:
        raise ValueError("vertex sequences must not be empty")
    result = (0, 0)
    has_result = False
    min_exponent = 0
    min_mantissa = 0.0
    for i0, v0 in enumerate(points0):
        for i1, v1 in enumerate(points1):
            dx, dy, exponent = _scaled_delta(v0, v1)
            magnitude = math.hypot(dx, dy)
            if magnitude == 0.0:
                return i0, i1
            mantissa, magnitude_exponent = math.frexp(magnitude)
            total_exponent = exponent + magnitude_exponent
            if (
                not has_result
                or total_exponent < min_exponent
                or (total_exponent == min_exponent and mantissa < min_mantissa)
            ):
                has_result = True
                min_exponent = total_exponent
                min_mantissa = mantissa
                result = i0, i1
    return result


# Based on the paper "Efficient Clipping of Arbitrary Polygons" by
# Günther Greiner and Kai Hormann,
# ACM Transactions on Graphics 1998;17(2):71-83
# Available at: http://www.inf.usi.ch/hormann/papers/Greiner.1998.ECO.pdf


class _Node:
    def __init__(
        self,
        vtx: Vec2,
        alpha: float = 0.0,
        intersect=False,
        entry=True,
        checked=False,
    ):
        self.vtx = vtx

        # Reference to the next vertex of the polygon
        self.next: _Node = None  # type: ignore

        # Reference to the previous vertex of the polygon
        self.prev: _Node = None  # type: ignore

        # Reference to the corresponding intersection vertex in the other polygon
        self.neighbor: _Node = None  # type: ignore

        # True if intersection is an entry point, False if exit
        self.entry: bool = entry

        # Intersection point's relative distance from previous vertex
        self.alpha: float = alpha

        # True if vertex is an intersection
        self.intersect: bool = intersect

        # True if the vertex has been checked (last phase)
        self.checked: bool = checked

    def set_checked(self):
        self.checked = True
        if self.neighbor and not self.neighbor.checked:
            self.neighbor.set_checked()


class IntersectionError(Exception):
    pass


class GHPolygon:
    """Polygon representation for the Greiner-Hormann algorithm (internal API)."""

    def __init__(self):
        self.first: Optional[_Node] = None

    def add(self, node: _Node):
        """Add a polygon vertex node."""
        if self.first is None:
            self.first = node
            self.first.next = node
            self.first.prev = node
        else:  # insert as last node
            first = self.first
            last = first.prev
            first.prev = node
            node.next = first
            node.prev = last
            last.next = node

    @staticmethod
    def build(vertices: Iterable[UVec]) -> GHPolygon:
        """Build a new validated GHPolygon from an iterable of vertices."""
        return GHPolygon.from_vec2(as_vec2_list(vertices, "vertices"))

    @staticmethod
    def from_vec2(vertices: Iterable[Vec2]) -> GHPolygon:
        """Build a new validated GHPolygon from an iterable of vertices."""
        points = as_vec2_list(vertices, "vertices")
        if len(points) < 3:
            raise ValueError("at least 3 vertices required")
        if _zero_area(points):
            raise ValueError("polygon must have non-zero area")
        return GHPolygon._from_vec2_unchecked(points)

    @staticmethod
    def _from_vec2_unchecked(vertices: Sequence[Vec2]) -> GHPolygon:
        polygon = GHPolygon()
        for v in vertices:
            polygon.add(_Node(v))
        return polygon

    @staticmethod
    def insert(vertex: _Node, start: _Node, end: _Node):
        """Insert and sort an intersection node.

        This function inserts an intersection node between two other
        start- and end node of an edge. The start and end node cannot be
        an intersection node (that is, they must be actual vertex nodes of
        the original polygon). If there are multiple intersection nodes
        between the start- and end node, then the new node is inserted
        based on its alpha value.
        """
        curr = start
        while curr != end and curr.alpha < vertex.alpha:
            curr = curr.next

        vertex.next = curr
        prev = curr.prev
        vertex.prev = prev
        prev.next = vertex
        curr.prev = vertex

    def __iter__(self) -> Iterator[_Node]:
        if self.first is None:
            raise ValueError("polygon has no vertices")
        s = self.first
        while True:
            yield s
            s = s.next
            if s is self.first:
                return

    @property
    def first_intersect(self) -> Optional[_Node]:
        for v in self:
            if v.intersect and not v.checked:
                return v
        return None

    @property
    def points(self) -> list[Vec2]:
        if self.first is None:
            return []
        points = [v.vtx for v in self]
        if points[0] != points[-1]:
            points.append(points[0])
        return points

    def unprocessed(self):
        for v in self:
            if v.intersect and not v.checked:
                return True
        return False

    def union(self, clip: GHPolygon) -> list[list[Vec2]]:
        return self.clip(clip, False, False)

    def intersection(self, clip: GHPolygon) -> list[list[Vec2]]:
        return self.clip(clip, True, True)

    def difference(self, clip: GHPolygon) -> list[list[Vec2]]:
        return self.clip(clip, False, True)

    # pylint: disable=too-many-branches
    def clip(self, clip: GHPolygon, s_entry, c_entry) -> list[list[Vec2]]:
        """Clip this polygon using another one as a clipper.

        This is where the algorithm is executed. It allows you to make
        a UNION, INTERSECT or DIFFERENCE operation between two polygons.

        Given two polygons A, B the following operations can be performed:

        A|B ... A OR B  (Union of A and B)
        A&B ... A AND B (Intersection of A and B)
        A\\B ... A - B
        B\\A ... B - A

        The entry records store the direction the algorithm must take when
        it arrives at that entry point in an intersection. Depending on the
        operation requested, the direction is set as follows for entry points
        (f=forward, b=backward; exit points are always set to the opposite):

              Entry
              A   B
              -----
        A|B   b   b
        A&B   f   f
        A\\B  b   f
        B\\A  f   b

        f = True, b = False when stored in the entry record
        """
        if self.first is None or clip.first is None:
            raise ValueError("polygons must not be empty")
        # Phase 1: Find intersections
        for subject_vertex in self:
            if not subject_vertex.intersect:
                for clipper_vertex in clip:
                    if not clipper_vertex.intersect:
                        ip, us, uc = _line_intersection_validated(
                            subject_vertex.vtx,
                            next_vertex_node(subject_vertex.next).vtx,
                            clipper_vertex.vtx,
                            next_vertex_node(clipper_vertex.next).vtx,
                            TOLERANCE,
                            relative_tol=True,
                        )
                        if ip is None:
                            continue
                        subject_node = _Node(ip, us, intersect=True, entry=False)
                        clipper_node = _Node(ip, uc, intersect=True, entry=False)
                        subject_node.neighbor = clipper_node
                        clipper_node.neighbor = subject_node

                        self.insert(
                            subject_node,
                            subject_vertex,
                            next_vertex_node(subject_vertex.next),
                        )
                        clip.insert(
                            clipper_node,
                            clipper_vertex,
                            next_vertex_node(clipper_vertex.next),
                        )

        # Phase 2: Identify entry/exit points
        s_entry ^= is_inside_polygon(self.first.vtx, clip)
        for subject_vertex in self:
            if subject_vertex.intersect:
                subject_vertex.entry = s_entry
                s_entry = not s_entry

        c_entry ^= is_inside_polygon(clip.first.vtx, self)
        for clipper_vertex in clip:
            if clipper_vertex.intersect:
                clipper_vertex.entry = c_entry
                c_entry = not c_entry

        # Phase 3: Construct clipped polygons
        node_count = sum(1 for _ in self) + sum(1 for _ in clip)
        max_steps = max(16, 4 * node_count)
        clipped_polygons: list[list[Vec2]] = []
        steps = 0
        while self.unprocessed():
            current: _Node = self.first_intersect  # type: ignore
            if current is None:
                break
            clipped: list[Vec2] = [current.vtx]
            inner_steps = 0
            while True:
                steps += 1
                inner_steps += 1
                if steps > max_steps or inner_steps > max_steps:
                    raise IntersectionError("polygon clipping loop did not terminate")
                current.set_checked()
                if current.entry:
                    while True:
                        current = current.next
                        clipped.append(current.vtx)
                        if current.intersect:
                            break
                else:
                    while True:
                        current = current.prev
                        clipped.append(current.vtx)
                        if current.intersect:
                            break

                if current.neighbor is None:
                    raise IntersectionError("intersection point has no neighbor")
                current = current.neighbor
                if current.checked:
                    break
            clipped_polygons.append(clipped)
        return clipped_polygons


def next_vertex_node(v: _Node) -> _Node:
    """Return the next non-intersecting vertex after the one specified."""
    c = v
    steps = 0
    while c.intersect:
        c = c.next
        steps += 1
        if steps > 1000000:
            raise IntersectionError("polygon clipping loop did not terminate")
    return c


def is_inside_polygon(vertex: Vec2, polygon: GHPolygon) -> bool:
    """Return ``True`` if `vertex` is inside `polygon`.

    Points on the polygon boundary count as inside.
    """
    points = polygon.points
    if len(points) < 3:
        return False
    min_x = max_x = points[0].x
    min_y = max_y = points[0].y
    for point in points[1:]:
        if point.x < min_x:
            min_x = point.x
        elif point.x > max_x:
            max_x = point.x
        if point.y < min_y:
            min_y = point.y
        elif point.y > max_y:
            max_y = point.y
    span = max(max_x - min_x, max_y - min_y)
    tolerance = TOLERANCE * span if math.isfinite(span) else TOLERANCE
    return is_point_in_polygon_2d(vertex, points, abs_tol=tolerance) >= 0


_ERROR = None, 0.0, 0.0


def _line_intersection_validated(
    s1: Vec2,
    s2: Vec2,
    c1: Vec2,
    c2: Vec2,
    tol: float,
    relative_tol: bool = False,
) -> tuple[Optional[Vec2], float, float]:
    space = _LocalSpace.from_points((s1, s2, c1, c2))
    ls1 = space.to_local(s1)
    ls2 = space.to_local(s2)
    lc1 = space.to_local(c1)
    lc2 = space.to_local(c2)
    dx1 = ls2.x - ls1.x
    dy1 = ls2.y - ls1.y
    dx2 = lc2.x - lc1.x
    dy2 = lc2.y - lc1.y
    length1 = math.hypot(dx1, dy1)
    length2 = math.hypot(dx2, dy2)
    if length1 == 0.0 or length2 == 0.0:
        return _ERROR
    den = dy2 * dx1 - dx2 * dy1
    if abs(den) <= _PARALLEL_REL_TOL * length1 * length2:
        return _ERROR
    us = (dx2 * (ls1.y - lc1.y) - dy2 * (ls1.x - lc1.x)) / den
    uc = (dx1 * (ls1.y - lc1.y) - dy1 * (ls1.x - lc1.x)) / den
    if relative_tol:
        margin1 = tol
        margin2 = tol
    else:
        tolerance = space.scale_tolerance(tol)
        margin1 = tolerance / length1
        margin2 = tolerance / length2
    if not (margin1 < us < 1.0 - margin1):
        return _ERROR
    if not (margin2 < uc < 1.0 - margin2):
        return _ERROR
    try:
        point = _lerp_point(s1, s2, us)
    except ValueError:
        return _ERROR
    if not point.is_finite:
        return _ERROR
    return point, us, uc


def line_intersection(
    s1: Vec2, s2: Vec2, c1: Vec2, c2: Vec2, tol: float = TOLERANCE
) -> tuple[Optional[Vec2], float, float]:
    """Return the intersection point of two lines with excluded endpoints.

    The function uses a dimensionless relative parallel test. The `tol`
    argument is an absolute distance tolerance that defines the excluded
    margin at both line endpoints. For example, an endpoint margin of `tol` is
    converted to the parameter fraction ``tol / length`` for each line.

    Args:
        s1: start point of the first line
        s2: end point of the first line
        c1: start point of the second line
        c2: end point of the second line
        tol: non-negative absolute endpoint margin distance

    Returns:
        tuple of the intersection point as :class:`Vec2` or ``None``, the
        parameter on the first line and the parameter on the second line

    Raises:
        TypeError: a point is not a point compatible object
        ValueError: a coordinate is not finite, or `tol` is not finite or
            negative

    """
    p_s1 = as_vec2(s1, "s1")
    p_s2 = as_vec2(s2, "s2")
    p_c1 = as_vec2(c1, "c1")
    p_c2 = as_vec2(c2, "c2")
    tolerance = as_tolerance(tol, "tol")
    return _line_intersection_validated(p_s1, p_s2, p_c1, p_c2, tolerance)


class BooleanOperation(enum.Enum):
    UNION = "union"
    DIFFERENCE = "difference"
    INTERSECTION = "intersection"


def greiner_hormann_intersection(
    p1: Iterable[UVec], p2: Iterable[UVec]
) -> list[list[Vec2]]:
    """Return the intersection of polygon `p1` and polygon `p2`.

    The algorithm works only for polygons with real intersection points. Line
    endpoints on face edges do not count as intersection points.

    Args:
        p1: first polygon as an iterable of :class:`Vec2` compatible objects
        p2: second polygon as an iterable of :class:`Vec2` compatible objects

    Returns:
        list of closed intersection polygons

    Raises:
        TypeError: a vertex is not a point compatible object
        ValueError: a coordinate is not finite, fewer than three vertices are
            given, or a polygon has zero area

    """
    return greiner_hormann(p1, p2, BooleanOperation.INTERSECTION)


def greiner_hormann_difference(
    p1: Iterable[UVec], p2: Iterable[UVec]
) -> list[list[Vec2]]:
    """Return the difference of polygon `p1` minus polygon `p2`.

    The algorithm works only for polygons with real intersection points. Line
    endpoints on face edges do not count as intersection points.

    Args:
        p1: first polygon as an iterable of :class:`Vec2` compatible objects
        p2: second polygon as an iterable of :class:`Vec2` compatible objects

    Returns:
        list of closed difference polygons

    Raises:
        TypeError: a vertex is not a point compatible object
        ValueError: a coordinate is not finite, fewer than three vertices are
            given, or a polygon has zero area

    """
    return greiner_hormann(p1, p2, BooleanOperation.DIFFERENCE)


def greiner_hormann_union(p1: Iterable[UVec], p2: Iterable[UVec]) -> list[list[Vec2]]:
    """Return the union of polygon `p1` and polygon `p2`.

    The algorithm works only for polygons with real intersection points. Line
    endpoints on face edges do not count as intersection points.

    Args:
        p1: first polygon as an iterable of :class:`Vec2` compatible objects
        p2: second polygon as an iterable of :class:`Vec2` compatible objects

    Returns:
        list of closed union polygons

    Raises:
        TypeError: a vertex is not a point compatible object
        ValueError: a coordinate is not finite, fewer than three vertices are
            given, or a polygon has zero area

    """
    return greiner_hormann(p1, p2, BooleanOperation.UNION)


def greiner_hormann(
    p1: Iterable[UVec], p2: Iterable[UVec], op: BooleanOperation
) -> list[list[Vec2]]:
    """Clip two polygons with a Greiner-Hormann boolean operation.

    The supported operations are union, intersection and difference. The
    algorithm works only for polygons with real intersection points. Line
    endpoints on face edges do not count as intersection points.

    Args:
        p1: first polygon as an iterable of :class:`Vec2` compatible objects
        p2: second polygon as an iterable of :class:`Vec2` compatible objects
        op: boolean operation as :class:`BooleanOperation` object

    Returns:
        list of closed result polygons

    Raises:
        TypeError: a vertex is not a point compatible object
        ValueError: a coordinate is not finite, fewer than three vertices are
            given, a polygon has zero area, or `op` is not supported

    """
    if not isinstance(op, BooleanOperation):
        raise ValueError(f"unknown or unsupported boolean operation: {op}")
    polygon1 = GHPolygon.build(p1)
    polygon2 = GHPolygon.build(p2)

    if op == BooleanOperation.UNION:
        return polygon1.union(polygon2)
    if op == BooleanOperation.DIFFERENCE:
        return polygon1.difference(polygon2)
    return polygon1.intersection(polygon2)


LEFT = 0x1
RIGHT = 0x2
BOTTOM = 0x4
TOP = 0x8


def _clamp_coordinate(value: float, a: float, b: float) -> float:
    lower, upper = (a, b) if a <= b else (b, a)
    return min(max(value, lower), upper)


def _clip_intersection_coordinate(
    start: float, end: float, boundary: float, other_start: float, other_end: float
) -> Optional[float]:
    """Compute the other coordinate where the line crosses `boundary`."""
    if abs(boundary - start) <= abs(boundary - end):
        base_t, other_t = start, end
        base_v, other_v = other_start, other_end
    else:
        base_t, other_t = end, start
        base_v, other_v = other_end, other_start
    dt = other_t - base_t
    dv = other_v - base_v
    db = boundary - base_t
    if math.isfinite(dt) and math.isfinite(dv) and math.isfinite(db):
        if dt == 0.0:
            return None
        if db == 0.0:
            return _clamp_coordinate(base_v, other_start, other_end)
        factor = dv / dt
        if math.isfinite(factor):
            offset = factor * db
            if math.isfinite(offset):
                result = base_v + offset
                if math.isfinite(result):
                    return _clamp_coordinate(result, other_start, other_end)
        weight = db / dt
        if math.isfinite(weight):
            weight = min(max(weight, 0.0), 1.0)
            result = _lerp_scalar(base_v, other_v, weight)
            if math.isfinite(result):
                return _clamp_coordinate(result, other_start, other_end)
    # The local subtraction overflowed. Pre-scale absolute coordinates and use
    # the line equation to keep small boundary offsets relative to large
    # coordinates.
    scale = _power_of_two_scale(
        max(
            abs(start),
            abs(end),
            abs(boundary),
            abs(other_start),
            abs(other_end),
        )
    )
    t0 = start / scale
    t1 = end / scale
    v0 = other_start / scale
    v1 = other_end / scale
    b = boundary / scale
    dt_s = t1 - t0
    if dt_s == 0.0:
        return None
    dv_s = v1 - v0
    offset = v0 * t1 - v1 * t0
    value_s = (dv_s * b + offset) / dt_s
    result = value_s * scale
    if not math.isfinite(result):
        return None
    return _clamp_coordinate(result, other_start, other_end)


class CohenSutherlandLineClipping2d:
    """Clip lines at an axis-aligned rectangle.

    The implementation uses the Cohen-Sutherland line clipping algorithm. The
    clipping boundary counts as inside. Zero-width and zero-height rectangles
    are valid and clip to a line segment.

    Args:
        w_min: bottom-left corner of the clipping rectangle
        w_max: top-right corner of the clipping rectangle

    Raises:
        TypeError: a corner is not a point compatible object
        ValueError: a corner coordinate is not finite, or `w_min` is greater
            than `w_max` in any axis

    """

    __slots__ = ("x_min", "x_max", "y_min", "y_max", "_abs_tol")

    def __init__(self, w_min: Vec2, w_max: Vec2) -> None:
        lower = as_vec2(w_min, "w_min")
        upper = as_vec2(w_max, "w_max")
        if lower.x > upper.x or lower.y > upper.y:
            raise ValueError("w_min must not be greater than w_max")
        self.x_min, self.y_min = lower
        self.x_max, self.y_max = upper
        self._abs_tol = 0.0

    def encode(self, x: float, y: float) -> int:
        """Return the outcode of the point (`x`, `y`).

        Args:
            x: x-coordinate of the point
            y: y-coordinate of the point

        Returns:
            integer outcode

        Raises:
            TypeError: a coordinate is not a real number
            ValueError: a coordinate is not finite

        """
        px = as_float(x, "x")
        py = as_float(y, "y")
        return self._encode(px, py, 0.0)

    def _encode(self, x: float, y: float, tolerance: float) -> int:
        code: int = 0
        if x < self.x_min - tolerance:
            code |= LEFT
        elif x > self.x_max + tolerance:
            code |= RIGHT
        if y < self.y_min - tolerance:
            code |= BOTTOM
        elif y > self.y_max + tolerance:
            code |= TOP
        return code

    def _code(self, x: float, y: float, tolerance: float) -> int:
        if tolerance == 0.0:
            return self.encode(x, y)
        return self._encode(x, y, tolerance)

    def clip_line(self, p0: Vec2, p1: Vec2) -> Sequence[Vec2]:
        """Return the clipped line part as a tuple of two points or an empty tuple.

        Args:
            p0: start point of the line to clip
            p1: end point of the line to clip

        Returns:
            tuple of two :class:`Vec2` points or an empty tuple

        Raises:
            TypeError: a point is not a point compatible object
            ValueError: a coordinate is not finite

        """
        start = as_vec2(p0, "p0")
        end = as_vec2(p1, "p1")
        x0, y0 = start
        x1, y1 = end
        tolerance = self._abs_tol
        code0 = self._code(x0, y0, tolerance)
        code1 = self._code(x1, y1, tolerance)
        while True:
            if not code0 | code1:  # ACCEPT
                return Vec2(x0, y0), Vec2(x1, y1)
            if code0 & code1:  # REJECT
                return tuple()

            # Pick an endpoint outside the clipping rectangle.
            code = code1 if code1 > code0 else code0

            if code & (TOP | BOTTOM):
                y = self.y_max + tolerance if code & TOP else self.y_min - tolerance
                x = _clip_intersection_coordinate(y0, y1, y, x0, x1)
                if x is None:
                    return tuple()
            else:
                x = self.x_max + tolerance if code & RIGHT else self.x_min - tolerance
                y = _clip_intersection_coordinate(x0, x1, x, y0, y1)
                if y is None:
                    return tuple()
            if not (math.isfinite(x) and math.isfinite(y)):
                raise ValueError("clipped line coordinate is not finite")

            if code == code0:
                x0 = x
                y0 = y
                code0 = self._code(x0, y0, tolerance)
            else:
                x1 = x
                y1 = y
                code1 = self._code(x1, y1, tolerance)
