# Copyright (c) 2021-2026, Manfred Moitzi
# License: MIT License
from __future__ import annotations
import math
from typing import Any
from ezdxf.math import (
    cubic_bezier_arc_parameters,
    Matrix44,
    UVec,
    basic_transformation,
    Vec3,
)
from ezdxf.math.bspline import _validate_bounded_count
from ezdxf.math.typesafe import as_float, as_int
from ezdxf.render import forms
from .path import Path, _validate_segments
from . import converter

__all__ = [
    "unit_circle",
    "elliptic_transformation",
    "rect",
    "ngon",
    "wedge",
    "star",
    "gear",
    "helix",
]


def _validate_min_float(value: Any, name: str, minimum: float) -> float:
    result = as_float(value, name)
    if result < minimum:
        raise ValueError(f"invalid {name}: {result}")
    return result


def _validate_positive_float(value: Any, name: str) -> float:
    result = as_float(value, name)
    if result <= 0.0:
        raise ValueError(f"{name} must be a positive finite number")
    return result


def _validate_count(value: Any, name: str = "count", minimum: int = 3) -> int:
    count = as_int(value, name)
    return _validate_bounded_count(count, name, minimum=minimum)


def _validate_transform(transform: Matrix44 | None) -> Matrix44 | None:
    if transform is None:
        return None
    if not isinstance(transform, Matrix44):
        raise TypeError("transform must be a Matrix44 object")
    if not transform.is_finite:
        raise ValueError("transform must have finite entries")
    return transform


def unit_circle(
    start_angle: float = 0,
    end_angle: float = math.tau,
    segments: int = 1,
    transform: Matrix44 | None = None,
) -> Path:
    """Return a unit circle as a :class:`Path` object.

    The circle has its center at (0, 0, 0) and a radius of 1 drawing unit. It
    spans from `start_angle` to `end_angle` in counter-clockwise orientation.

    Args:
        start_angle: start angle in radians
        end_angle: end angle in radians, must be greater than `start_angle`
        segments: minimum count of cubic Bézier-curve segments in the range
            [1, 1000000], the arc uses at least one segment for each quarter
            (π/2)
        transform: transformation matrix applied to the unit circle

    Returns:
        :class:`Path` object

    Raises:
        TypeError: if a scalar argument has an invalid type, or `transform`
            is not a :class:`~ezdxf.math.Matrix44` object
        ValueError: if an angle is not finite, `end_angle` is not greater than
            `start_angle`, `segments` is outside the range [1, 1000000], or
            `transform` has non-finite entries

    """
    start_angle = as_float(start_angle, "start_angle")
    end_angle = as_float(end_angle, "end_angle")
    segments = _validate_segments(segments)
    transform = _validate_transform(transform)
    path = Path()
    start_flag = True
    for start, ctrl1, ctrl2, end in cubic_bezier_arc_parameters(
        start_angle, end_angle, segments
    ):
        if start_flag:
            path.start = start
            start_flag = False
        path.curve4_to(end, ctrl1, ctrl2)
    if transform is None:
        return path
    else:
        return path.transform(transform)


def wedge(
    start_angle: float,
    end_angle: float,
    segments: int = 1,
    transform: Matrix44 | None = None,
) -> Path:
    """Return a wedge as a :class:`Path` object.

    The wedge has its center at (0, 0, 0) and a radius of 1 drawing unit. It
    spans from `start_angle` to `end_angle` in counter-clockwise orientation.

    Args:
        start_angle: start angle in radians
        end_angle: end angle in radians, must be greater than `start_angle`
        segments: minimum count of cubic Bézier-curve segments in the range
            [1, 1000000], the arc uses at least one segment for each quarter
            (π/2)
        transform: transformation matrix applied to the wedge

    Returns:
        :class:`Path` object

    Raises:
        TypeError: if a scalar argument has an invalid type, or `transform`
            is not a :class:`~ezdxf.math.Matrix44` object
        ValueError: if an angle is not finite, `end_angle` is not greater than
            `start_angle`, `segments` is outside the range [1, 1000000], or
            `transform` has non-finite entries

    """
    start_angle = as_float(start_angle, "start_angle")
    end_angle = as_float(end_angle, "end_angle")
    segments = _validate_segments(segments)
    transform = _validate_transform(transform)
    path = Path()
    start_flag = True
    for start, ctrl1, ctrl2, end in cubic_bezier_arc_parameters(
        start_angle, end_angle, segments
    ):
        if start_flag:
            path.line_to(start)
            start_flag = False
        path.curve4_to(end, ctrl1, ctrl2)
    path.line_to((0, 0, 0))
    if transform is None:
        return path
    else:
        return path.transform(transform)


def elliptic_transformation(
    center: UVec = (0, 0, 0),
    radius: float = 1,
    ratio: float = 1,
    rotation: float = 0,
) -> Matrix44:
    """Return the transformation matrix that transforms a unit circle into a
    circular or elliptic arc.

    Example to create an ellipse with a major axis length of 3, a minor axis
    length of 1.5 and a rotation of 90°::

        m = elliptic_transformation(radius=3, ratio=0.5, rotation=math.pi / 2)
        ellipse = shapes.unit_circle(transform=m)

    Args:
        center: curve center in WCS
        radius: radius of the major axis in drawing units, must be at least
            1e-6
        ratio: ratio of the minor axis to the major axis, must be at least
            1e-6
        rotation: rotation angle about the z-axis in radians

    Returns:
        :class:`~ezdxf.math.Matrix44` transformation matrix

    Raises:
        TypeError: if a scalar argument is not a real number, or `center` is
            not a point compatible object
        ValueError: if `center` has non-finite coordinates, `rotation` is not
            finite, or `radius` or `ratio` is not finite or less than 1e-6

    """
    radius = _validate_min_float(radius, "radius", 1e-6)
    ratio = _validate_min_float(ratio, "ratio", 1e-6)
    scale_x = radius
    scale_y = radius * ratio
    return basic_transformation(center, (scale_x, scale_y, 1), rotation)


def rect(
    width: float = 1, height: float = 1, transform: Matrix44 | None = None
) -> Path:
    """Return a closed rectangle as a :class:`Path` object.

    The rectangle has its center at (0, 0, 0) and the given `width` and
    `height` in drawing units.

    Args:
        width: width of the rectangle in drawing units, must be at least 1e-9
        height: height of the rectangle in drawing units, must be at least
            1e-9
        transform: transformation matrix applied to the rectangle

    Returns:
        :class:`Path` object

    Raises:
        TypeError: if a dimension is not a real number, or `transform` is not
            a :class:`~ezdxf.math.Matrix44` object
        ValueError: if a dimension is not finite or less than 1e-9, or
            `transform` has non-finite entries

    """
    width = _validate_min_float(width, "width", 1e-9)
    height = _validate_min_float(height, "height", 1e-9)
    transform = _validate_transform(transform)

    w2 = width / 2.0
    h2 = height / 2.0
    path = converter.from_vertices(
        [(w2, h2), (-w2, h2), (-w2, -h2), (w2, -h2)], close=True
    )
    if transform is None:
        return path
    else:
        return path.transform(transform)


def ngon(
    count: int,
    length: float | None = None,
    radius: float = 1.0,
    transform: Matrix44 | None = None,
) -> Path:
    """Return a `regular polygon <https://en.wikipedia.org/wiki/Regular_polygon>`_
    as a :class:`Path` object.

    The polygon has its center at (0, 0, 0). The size is set by the edge
    `length` or the circum `radius` argument. If both arguments are given,
    `length` has higher priority. The default size is a `radius` of 1. The
    first vertex is on the x-axis. The base geometry is created by
    :func:`ezdxf.render.forms.ngon`.

    Args:
        count: count of polygon corners in the range [3, 1000000]
        length: length of a polygon side as a positive finite number
        radius: circum radius as a positive finite number, used when `length`
            is ``None``, default is 1
        transform: transformation matrix applied to the ngon

    Returns:
        :class:`Path` object

    Raises:
        TypeError: if `count` is not an integer, `length` is not a real
            number, `radius` is not a real number when `length` is ``None``,
            or `transform` is not a :class:`~ezdxf.math.Matrix44` object
        ValueError: if `count` is outside the range [3, 1000000], `length` is
            not positive and finite, `radius` is not positive and finite when
            `length` is ``None``, or `transform` has non-finite entries

    """
    count = _validate_count(count, "count", minimum=3)
    if length is not None:
        length = _validate_positive_float(length, "length")
    else:
        radius = _validate_positive_float(radius, "radius")
    transform = _validate_transform(transform)
    vertices = forms.ngon(count, length=length, radius=radius)
    if transform is not None:
        vertices = transform.transform_vertices(vertices)
    return converter.from_vertices(vertices, close=True)


def star(count: int, r1: float, r2: float, transform: Matrix44 | None = None) -> Path:
    """Return a `star shape <https://en.wikipedia.org/wiki/Star_polygon>`_ as
    a :class:`Path` object.

    The star has its center at (0, 0, 0). Argument `count` defines the count
    of star spikes. `r1` defines the radius of the outer vertices and `r2`
    defines the radius of the inner vertices. `r1` does not have to be greater
    than `r2`. The first vertex is on the x-axis. The base geometry is created
    by :func:`ezdxf.render.forms.star`.

    Args:
        count: spike count in the range [3, 1000000]
        r1: radius 1 as a positive finite number
        r2: radius 2 as a positive finite number
        transform: transformation matrix applied to the star

    Returns:
        :class:`Path` object

    Raises:
        TypeError: if `count` is not an integer, a scalar argument is not a
            real number, or `transform` is not a
            :class:`~ezdxf.math.Matrix44` object
        ValueError: if `count` is outside the range [3, 1000000], `r1` or `r2`
            is not positive and finite, or `transform` has non-finite entries

    """
    count = _validate_count(count, "count", minimum=3)
    r1 = _validate_positive_float(r1, "r1")
    r2 = _validate_positive_float(r2, "r2")
    transform = _validate_transform(transform)
    vertices = forms.star(count, r1=r1, r2=r2)
    if transform is not None:
        vertices = transform.transform_vertices(vertices)
    return converter.from_vertices(vertices, close=True)


def gear(
    count: int,
    top_width: float,
    bottom_width: float,
    height: float,
    outside_radius: float,
    transform: Matrix44 | None = None,
) -> Path:
    """Return a `gear <https://en.wikipedia.org/wiki/Gear>`_ (cogwheel) shape
    as a :class:`Path` object.

    The gear has its center at (0, 0, 0). The base geometry is created by
    :func:`ezdxf.render.forms.gear`.

    .. warning::

        This function does not create correct gears for mechanical engineering!

    Args:
        count: teeth count in the range [3, 1000000]
        top_width: teeth width at the outside radius as a positive finite
            number
        bottom_width: teeth width at the base radius as a positive finite
            number
        height: teeth height as a positive finite number, the base radius is
            `outside_radius - height`
        outside_radius: outside radius as a positive finite number
        transform: transformation matrix applied to the gear shape

    Returns:
        :class:`Path` object

    Raises:
        TypeError: if `count` is not an integer, a scalar argument is not a
            real number, or `transform` is not a
            :class:`~ezdxf.math.Matrix44` object
        ValueError: if `count` is outside the range [3, 1000000], a dimension
            is not positive and finite, `height` is not smaller than
            `outside_radius`, a width exceeds the related diameter, or
            `transform` has non-finite entries

    """
    count = _validate_count(count, "count", minimum=3)
    top_width = _validate_positive_float(top_width, "top_width")
    bottom_width = _validate_positive_float(bottom_width, "bottom_width")
    height = _validate_positive_float(height, "height")
    outside_radius = _validate_positive_float(outside_radius, "outside_radius")
    if height >= outside_radius:
        raise ValueError("height must be smaller than outside_radius")
    base_radius = outside_radius - height
    if top_width > 2.0 * outside_radius:
        raise ValueError("top_width must be <= 2 * outside_radius")
    if bottom_width > 2.0 * base_radius:
        raise ValueError("bottom_width must be <= 2 * base_radius")
    transform = _validate_transform(transform)
    vertices = forms.gear(count, top_width, bottom_width, height, outside_radius)
    if transform is not None:
        vertices = transform.transform_vertices(vertices)
    return converter.from_vertices(vertices, close=True)


def helix(
    radius: float,
    pitch: float,
    turns: float,
    ccw=True,
    segments: int = 4,
) -> Path:
    """Return a `helix <https://en.wikipedia.org/wiki/Helix>`_ as a
    :class:`Path` object.

    The center of the helix is always (0, 0, 0). A positive `pitch` value
    creates a helix along the +z-axis and a negative value creates a helix
    along the -z-axis. A `turns` value of 0 returns an empty path with only
    the start point.

    Args:
        radius: helix radius as a positive finite number
        pitch: height of one complete helix turn as a finite number
        turns: count of turns as a non-negative finite number
        ccw: creates a counter-clockwise turning (right-handed) helix if
            ``True``
        segments: cubic Bézier segments per turn as an integer in the range
            [1, 1000000], values below 4 are clamped to 4

    Returns:
        :class:`Path` object

    Raises:
        TypeError: if a scalar argument has an invalid type
        ValueError: if `radius` is not positive and finite, `pitch` or `turns`
            is not finite, `turns` is negative, `segments` is outside the
            range [1, 1000000], or the total curve count exceeds 1000000

    """
    radius = _validate_positive_float(radius, "radius")
    pitch = as_float(pitch, "pitch")
    turns = as_float(turns, "turns")
    if turns < 0.0:
        raise ValueError("turns must be non-negative")
    segments = max(_validate_segments(segments), 4)
    full_turns = int(math.floor(turns))
    _validate_bounded_count(full_turns * segments, "curve count", minimum=0)
    remainder = turns - full_turns
    partial_segments = 0
    if remainder > 1e-6:
        partial_segments = math.ceil(remainder * segments)
        _validate_bounded_count(
            full_turns * segments + partial_segments,
            "curve count",
            minimum=0,
        )

    # Source of algorithm: https://www.arc.id.au/HelixDrawing.html
    def bezier_ctrl_points(b, angle, segments):
        zz = 0.0
        z_step = angle / segments * p
        z_step_2 = z_step * 0.5
        for _, v1, v2, v3 in cubic_bezier_arc_parameters(0, angle, segments):
            yield (
                Vec3(v1.x * rx, v1.y * ry, zz + z_step_2 - b),
                Vec3(v2.x * rx, v2.y * ry, zz + z_step_2 + b),
                Vec3(v3.x * rx, v3.y * ry, zz + z_step),
            )
            zz += z_step

    def param_b(alpha: float) -> float:
        cos_a = math.cos(alpha)
        b_1 = (1.0 - cos_a) * (3.0 - cos_a) * alpha * p
        b_2 = math.sin(alpha) * (4.0 - cos_a) * math.tan(alpha)
        return b_1 / b_2

    rx = radius
    ry = radius
    if not ccw:
        ry = -ry
    path = Path(start=(radius, 0, 0))

    p = pitch / math.tau
    b = param_b(math.pi / segments)
    if full_turns > 0:
        curve_params = list(bezier_ctrl_points(b, math.tau, segments))
        for _ in range(full_turns):
            z = Vec3(0, 0, path.end.z)
            for v1, v2, v3 in curve_params:
                path.curve4_to(z + v3, z + v1, z + v2)

    if remainder > 1e-6:
        b = param_b(remainder * math.pi / partial_segments)
        z = Vec3(0, 0, path.end.z)
        for v1, v2, v3 in bezier_ctrl_points(
            b, math.tau * remainder, partial_segments
        ):
            path.curve4_to(z + v3, z + v1, z + v2)

    return path
