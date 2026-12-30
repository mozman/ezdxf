# Copyright (c) 2020-2026, Manfred Moitzi
# License: MIT License
from __future__ import annotations
import math
from typing import (
    Optional,
    Iterator,
    Iterable,
    Any,
    Callable,
)
from typing_extensions import Self
from ezdxf.math import (
    Vec3,
    NULLVEC,
    OCS,
    Bezier3P,
    Bezier4P,
    Matrix44,
    has_clockwise_orientation,
    UVec,
    BoundingBox,
    ABS_TOL,
)
from ezdxf.math.bspline import _MAX_SEGMENTS, _validate_bounded_count
from ezdxf.math.typesafe import as_float
from ezdxf.math.typesafe_vectors import as_vec3

from .commands import (
    Command,
    LineTo,
    MoveTo,
    Curve3To,
    Curve4To,
    PathElement,
)

__all__ = ["Path"]

MAX_DISTANCE = 0.01
MIN_SEGMENTS = 4
MAX_SEGMENTS = _MAX_SEGMENTS
G1_TOL = 1e-4
_ENDPOINT_ULP_FACTOR = 8
_slots = ("_vertices", "_start_index", "_commands", "_has_sub_paths", "_user_data")


def _endpoint_tolerance(a: Vec3, b: Vec3) -> float:
    magnitude = max(
        abs(a.x),
        abs(a.y),
        abs(a.z),
        abs(b.x),
        abs(b.y),
        abs(b.z),
    )
    return max(ABS_TOL, _ENDPOINT_ULP_FACTOR * math.ulp(magnitude))


def _points_coincident(a: Vec3, b: Vec3) -> bool:
    return a.distance(b) <= _endpoint_tolerance(a, b)


def _validate_segments(segments: Any) -> int:
    return _validate_bounded_count(segments, "segments")


def _validate_level(level: Any) -> int:
    return _validate_bounded_count(level, "level")


def _validate_distance(distance: Any) -> float:
    value = as_float(distance, "distance")
    if value <= 0.0:
        raise ValueError("distance must be a positive finite number")
    return value


class Path:
    """Sequence of line segments and Bézier curves.

    The path validates scalar and point arguments before it changes its state.
    The start and end points must have finite coordinates. The class assumes
    normal finite CAD coordinate ranges.

    Args:
        start: start point as :class:`Vec3` compatible object

    Raises:
        TypeError: if `start` is not a point compatible object
        ValueError: if `start` has non-finite coordinates

    """

    __slots__ = _slots

    def __init__(self, start: UVec = NULLVEC):
        # stores all command vertices in a contiguous list:
        self._vertices: list[Vec3] = [as_vec3(start, "start")]
        # start index of each command
        self._start_index: list[int] = []
        self._commands: list[Command] = []
        self._has_sub_paths = False
        self._user_data: Any = None  # should be immutable data!

    @classmethod
    def from_vertices_and_commands(
        cls, vertices: list[Vec3], command_codes: list[Command], user_data: Any = None
    ) -> Self:
        """Create a path from a list of vertices and a list of commands.
        (internal API)

        This method is a fast path for :meth:`ezdxf.npshapes.NumpyPath2d.to_path`
        and performs no validation. The method takes ownership of both input
        lists. Validation is intentionally omitted for performance, and must
        not be added to this hot path.

        Preconditions:

        - all command codes are valid :class:`Command` values
        - the vertex count is ``1 + sum(CMD_SIZE[code] for code in command_codes)``
        - the first command is not ``Command.MOVE_TO``
        - all vertices are finite :class:`Vec3` objects

        Args:
            vertices: list of control vertices
            command_codes: list of command codes
            user_data: optional user data

        """
        # Used for fast conversion from NumpyPath2d to Path.
        # This is "hacky" but also 8x faster than the correct way using only public
        # methods and properties.
        # Validation is intentionally omitted for performance. Callers must
        # satisfy the documented preconditions. Do not add validation to this
        # hot path.
        new_path = cls()
        new_path._user_data = user_data
        if len(vertices) == 0:
            return new_path
        new_path._vertices = vertices
        new_path._commands = command_codes
        new_path._start_index = make_vertex_index(command_codes)
        new_path._has_sub_paths = any(cmd == Command.MOVE_TO for cmd in command_codes)
        return new_path

    def transform(self, m: Matrix44) -> Self:
        """Return a new transformed path.

        The method assumes normal finite CAD coordinate ranges. Out-of-range
        transformations follow the normal ``float64`` limits.

        Args:
            m: transformation matrix of type :class:`~ezdxf.math.Matrix44`

        Returns:
            new :class:`Path` object

        Raises:
            TypeError: if `m` is not a :class:`~ezdxf.math.Matrix44` object
            ValueError: if a matrix entry is NaN or infinite

        """
        if not isinstance(m, Matrix44):
            raise TypeError("m must be a Matrix44 object")
        if not m.is_finite:
            raise ValueError("m must have finite entries")
        new_path = self.__class__()
        self._copy_properties(new_path)
        new_path._vertices = list(m.transform_vertices(self._vertices))
        return new_path

    def bbox(self) -> BoundingBox:
        """Return the bounding box of all control vertices.

        Returns:
            :class:`~ezdxf.math.BoundingBox` instance

        """
        return BoundingBox(self.control_vertices())

    def __len__(self) -> int:
        """Returns count of path elements."""
        return len(self._commands)

    def __getitem__(self, item) -> PathElement:
        """Returns the path element at given index, slicing is not supported."""
        if isinstance(item, slice):
            raise TypeError("slicing not supported")
        cmd = self._commands[item]
        index = self._start_index[item]
        vertices = self._vertices
        if cmd == Command.MOVE_TO:
            return MoveTo(vertices[index])
        if cmd == Command.LINE_TO:
            return LineTo(vertices[index])
        if cmd == Command.CURVE3_TO:  # end, ctrl
            return Curve3To(vertices[index + 1], vertices[index])
        if cmd == Command.CURVE4_TO:
            return Curve4To(  # end, ctrl1, ctrl2
                vertices[index + 2],
                vertices[index],
                vertices[index + 1],
            )
        raise ValueError(f"Invalid command: {cmd}")

    def __iter__(self) -> Iterator[PathElement]:
        return (self[i] for i in range(len(self._commands)))

    def commands(self) -> list[PathElement]:
        """Returns all path elements as list."""
        return list(self.__iter__())

    def __copy__(self) -> Self:
        """Return a new copy of :class:`Path` with shared immutable data."""
        copy = self.__class__()
        # vertices itself are immutable - no copying required
        copy._vertices = self._vertices.copy()
        self._copy_properties(copy)
        return copy

    def _copy_properties(self, clone: Path) -> None:
        clone._commands = self._commands.copy()
        clone._start_index = self._start_index.copy()
        clone._has_sub_paths = self._has_sub_paths
        # copy by reference: user data should be immutable data!
        clone._user_data = self._user_data

    def _append_validated_path(self, path: Path) -> None:
        """Append the commands of `path` without validation. (internal API)"""
        offset = len(self._vertices) - 1
        self._vertices.extend(path._vertices[1:])
        self._commands.extend(path._commands)
        self._start_index.extend(index + offset for index in path._start_index)
        if path._has_sub_paths:
            self._has_sub_paths = True

    def _append_validated_command(
        self, code: Command, vertices: list[Vec3], index: int
    ) -> None:
        """Append one validated command without validation. (internal API)"""
        self._commands.append(code)
        self._start_index.append(len(self._vertices))
        if code == Command.LINE_TO:
            self._vertices.append(vertices[index])
        elif code == Command.CURVE3_TO:
            self._vertices.extend((vertices[index], vertices[index + 1]))
        elif code == Command.CURVE4_TO:
            self._vertices.extend(
                (vertices[index], vertices[index + 1], vertices[index + 2])
            )
        else:
            raise ValueError(f"Invalid command: {code}")

    def _new_sub_path(self, start: Vec3) -> Self:
        path = self.__class__(start=start)
        path._user_data = self._user_data
        return path

    clone = __copy__

    @property
    def user_data(self) -> Any:
        """Attach arbitrary user data to a :class:`Path` object.
        The user data is copied by reference, no deep copy is applied
        therefore a mutable state is shared between copies.
        """
        return self._user_data

    @user_data.setter
    def user_data(self, data: Any):
        self._user_data = data

    @property
    def start(self) -> Vec3:
        """:class:`Path` start point, resetting the start point of an empty
        path is possible.
        """
        return self._vertices[0]

    @start.setter
    def start(self, location: UVec) -> None:
        """Set the start point of an empty path.

        Args:
            location: start point as :class:`Vec3` compatible object

        Raises:
            TypeError: if `location` is not a point compatible object
            ValueError: if the path is not empty, or `location` has non-finite
                coordinates

        """
        if self._commands:
            raise ValueError("Requires an empty path.")
        self._vertices[0] = as_vec3(location, "location")

    @property
    def end(self) -> Vec3:
        """:class:`Path` end point."""
        return self._vertices[-1]

    def control_vertices(self) -> list[Vec3]:
        """Return all path control vertices in consecutive order.

        Returns:
            list of :class:`Vec3` control vertices, or an empty list for an
            empty path

        """
        if self._commands:
            return list(self._vertices)
        return []

    def command_codes(self) -> list[int]:
        """Return the command codes as a list. (internal API)"""
        return list(self._commands)

    @property
    def is_closed(self) -> bool:
        """Return ``True`` if the start point is close to the end point.

        The method uses a fixed absolute tolerance with a floating-point
        resolution floor. The tolerance does not scale with the distance from
        the world origin.

        """
        vertices = self._vertices
        if len(vertices) > 1:
            return _points_coincident(vertices[0], vertices[-1])
        return False

    @property
    def has_lines(self) -> bool:
        """Returns ``True`` if the path has any line segments."""
        return Command.LINE_TO in self._commands

    @property
    def has_curves(self) -> bool:
        """Returns ``True`` if the path has any curve segments."""
        return (
            Command.CURVE4_TO in self._commands or Command.CURVE3_TO in self._commands
        )

    @property
    def has_sub_paths(self) -> bool:
        """Returns ``True`` if the path is a :term:`Multi-Path` object that
        contains multiple sub-paths.

        """
        return self._has_sub_paths

    def has_clockwise_orientation(self) -> bool:
        """Return ``True`` if the 2D path has clockwise orientation.

        The method ignores the z-axis of all control vertices.

        Returns:
            ``True`` if the path has clockwise orientation, otherwise ``False``

        Raises:
            TypeError: if the path is a :term:`Multi-Path` object
            ValueError: if the path has fewer than 3 control vertices

        """
        if self.has_sub_paths:
            raise TypeError("can't detect orientation of a multi-path object")
        return has_clockwise_orientation(self._vertices)

    def append_path_element(self, cmd: PathElement) -> None:
        """Append a single path element.

        Args:
            cmd: path element to append

        Raises:
            TypeError: if a coordinate is not a point compatible object
            ValueError: if the command type is invalid or a coordinate is
                non-finite

        """
        t = cmd.type
        if t == Command.LINE_TO:
            self.line_to(cmd.end)
        elif t == Command.MOVE_TO:
            self.move_to(cmd.end)
        elif t == Command.CURVE3_TO:
            self.curve3_to(cmd.end, cmd.ctrl)  # type: ignore
        elif t == Command.CURVE4_TO:
            self.curve4_to(cmd.end, cmd.ctrl1, cmd.ctrl2)  # type: ignore
        else:
            raise ValueError(f"Invalid command: {t}")

    def line_to(self, location: UVec) -> None:
        """Add a line from the current path end point to `location`.

        Args:
            location: end point of the line segment as :class:`Vec3` compatible
                object

        Raises:
            TypeError: if `location` is not a point compatible object
            ValueError: if `location` has non-finite coordinates

        """
        location = as_vec3(location, "location")
        self._commands.append(Command.LINE_TO)
        self._start_index.append(len(self._vertices))
        self._vertices.append(location)

    def move_to(self, location: UVec) -> None:
        """Start a new sub-path at `location`.

        The method creates a gap between the current end point and the start
        point of the new sub-path and converts the instance into a
        :term:`Multi-Path` object. If this is the first command, the start
        point of the path is reset to `location`.

        Args:
            location: start point of the new sub-path as :class:`Vec3`
                compatible object

        Raises:
            TypeError: if `location` is not a point compatible object
            ValueError: if `location` has non-finite coordinates

        """
        location = as_vec3(location, "location")
        commands = self._commands
        if not commands:
            self._vertices[0] = location
            return
        self._has_sub_paths = True
        if commands[-1] == Command.MOVE_TO:
            # replace last move to command
            commands.pop()
            self._vertices.pop()
            self._start_index.pop()
        commands.append(Command.MOVE_TO)
        self._start_index.append(len(self._vertices))
        self._vertices.append(location)

    def curve3_to(self, location: UVec, ctrl: UVec) -> None:
        """Add a quadratic Bézier curve from the current path end point to
        `location`.

        Args:
            location: end point of the curve as :class:`Vec3` compatible object
            ctrl: control point of the curve as :class:`Vec3` compatible object

        Raises:
            TypeError: if a coordinate is not a point compatible object
            ValueError: if a coordinate has non-finite coordinates

        """
        location = as_vec3(location, "location")
        ctrl = as_vec3(ctrl, "ctrl")
        self._commands.append(Command.CURVE3_TO)
        self._start_index.append(len(self._vertices))
        self._vertices.extend((ctrl, location))

    def curve4_to(self, location: UVec, ctrl1: UVec, ctrl2: UVec) -> None:
        """Add a cubic Bézier curve from the current path end point to
        `location`.

        Args:
            location: end point of the curve as :class:`Vec3` compatible object
            ctrl1: first control point as :class:`Vec3` compatible object
            ctrl2: second control point as :class:`Vec3` compatible object

        Raises:
            TypeError: if a coordinate is not a point compatible object
            ValueError: if a coordinate has non-finite coordinates

        """
        location = as_vec3(location, "location")
        ctrl1 = as_vec3(ctrl1, "ctrl1")
        ctrl2 = as_vec3(ctrl2, "ctrl2")
        self._commands.append(Command.CURVE4_TO)
        self._start_index.append(len(self._vertices))
        self._vertices.extend((ctrl1, ctrl2, location))

    def close(self) -> None:
        """Close the path with a line segment from the end point to the start
        point.

        The method does nothing if the path is empty or already closed.
        """
        if not self._commands:
            return
        if not self.is_closed:
            self.line_to(self.start)

    def close_sub_path(self) -> None:
        """Close the last sub-path with a line segment from the end point to
        the sub-path start point.

        The method behaves like :meth:`close` for :term:`Single-Path` objects.
        """
        if self.has_sub_paths:
            start_point = self._start_of_last_sub_path()
            if start_point is None:
                raise ValueError("internal error: required MOVE_TO command not found")
            if not _points_coincident(self.end, start_point):
                self.line_to(start_point)
        else:
            self.close()

    def _start_of_last_sub_path(self) -> Optional[Vec3]:
        move_to = Command.MOVE_TO
        commands = self._commands
        index = len(commands) - 1
        # The first command at index 0 is never MOVE_TO!
        while index > 0:
            if commands[index] == move_to:
                return self._vertices[self._start_index[index]]
            index -= 1
        return None

    def reversed(self) -> Self:
        """Return a new :class:`Path` with reversed commands and control
        vertices.

        """
        path = self.clone()
        if not path._commands:
            return path
        if path._commands[-1] == Command.MOVE_TO:
            # The last move_to will become the first move_to.
            # A move_to as first command just moves the start point and can be
            # removed!
            # There are never two consecutive MOVE_TO commands in a Path!
            path._commands.pop()
            path._vertices.pop()
            path._start_index.pop()
            path._has_sub_paths = any(  # is still a multi-path?
                cmd == Command.MOVE_TO for cmd in path._commands
            )
        path._commands.reverse()
        path._vertices.reverse()
        path._start_index = make_vertex_index(path._commands)
        return path

    def clockwise(self) -> Self:
        """Return a new :class:`Path` in clockwise orientation.

        Raises:
            TypeError: if the path is a :term:`Multi-Path` object
            ValueError: if the path has fewer than 3 control vertices

        """
        if self.has_clockwise_orientation():
            return self.clone()
        else:
            return self.reversed()

    def counter_clockwise(self) -> Self:
        """Return a new :class:`Path` in counter-clockwise orientation.

        Raises:
            TypeError: if the path is a :term:`Multi-Path` object
            ValueError: if the path has fewer than 3 control vertices

        """

        if self.has_clockwise_orientation():
            return self.reversed()
        else:
            return self.clone()

    def approximate(self, segments: int = 20) -> Iterator[Vec3]:
        """Approximate the path by vertices.

        The `segments` argument is the count of approximation segments for each
        Bézier curve. The method yields no vertices for an empty path, which
        has only a start point. Multi-path approximation is possible, but gaps
        are indistinguishable from line segments. The total vertex count is
        the curve count multiplied by `segments`. The caller must limit this
        value for untrusted input. The method validates `segments` before it
        returns the iterator.

        Args:
            segments: count of approximation segments per Bézier curve in the
                range [1, 1000000]

        Yields:
            :class:`Vec3` vertices along the path

        Raises:
            TypeError: if `segments` is not an integer
            ValueError: if `segments` is outside the range [1, 1000000]

        """
        segments = _validate_segments(segments)

        def curve3(p0: Vec3, p1: Vec3, p2: Vec3) -> Iterator[Vec3]:
            return iter(Bezier3P((p0, p1, p2)).approximate(segments))

        def curve4(p0: Vec3, p1: Vec3, p2: Vec3, p3: Vec3) -> Iterator[Vec3]:
            return iter(Bezier4P((p0, p1, p2, p3)).approximate(segments))

        return self._approximate(curve3, curve4)

    def flattening(self, distance: float, segments: int = 4) -> Iterator[Vec3]:
        """Approximate the path by vertices with adaptive recursive flattening.

        The method approximates each Bézier curve adaptively. It starts with
        `segments` segments per curve and subdivides a segment when the distance
        from the curve midpoint to the chord midpoint is larger than `distance`.
        The method yields no vertices for an empty path, which has only a start
        point. Multi-path flattening is possible, but gaps are indistinguishable
        from line segments. A small `distance` can generate a very large output
        for untrusted input. The caller must limit `distance`, `segments` and
        the total path size. The method validates all arguments before it
        returns the iterator.

        Args:
            distance: maximum distance from the curve midpoint to the chord
                midpoint, must be a positive finite number
            segments: minimum count of approximation segments per Bézier curve
                in the range [1, 1000000]

        Yields:
            :class:`Vec3` vertices along the flattened path

        Raises:
            TypeError: if `distance` is not a real number or `segments` is not
                an integer
            ValueError: if `distance` is not positive and finite, `segments`
                is outside the range [1, 1000000], or a command is invalid

        """
        distance = _validate_distance(distance)
        segments = _validate_segments(segments)

        def curve3(p0: Vec3, p1: Vec3, p2: Vec3) -> Iterator[Vec3]:
            return iter(Bezier3P((p0, p1, p2)).flattening(distance, segments))

        def curve4(p0: Vec3, p1: Vec3, p2: Vec3, p3: Vec3) -> Iterator[Vec3]:
            return iter(Bezier4P((p0, p1, p2, p3)).flattening(distance, segments))

        return self._approximate(curve3, curve4)

    def _approximate(self, curve3: Callable, curve4: Callable) -> Iterator[Vec3]:
        if not self._commands:
            return

        start = self._vertices[0]
        yield start

        vertices = self._vertices
        for si, cmd in zip(self._start_index, self._commands):
            if cmd == Command.LINE_TO or cmd == Command.MOVE_TO:
                end_location = vertices[si]
                yield end_location
            elif cmd == Command.CURVE3_TO:
                ctrl = vertices[si]
                end_location = vertices[si + 1]
                pts = curve3(NULLVEC, ctrl - start, end_location - start)
                yield from self._offset_curve_points(pts, start, end_location)
            elif cmd == Command.CURVE4_TO:
                ctrl1 = vertices[si]
                ctrl2 = vertices[si + 1]
                end_location = vertices[si + 2]
                pts = curve4(
                    NULLVEC,
                    ctrl1 - start,
                    ctrl2 - start,
                    end_location - start,
                )
                yield from self._offset_curve_points(pts, start, end_location)
            else:
                raise ValueError(f"Invalid command: {cmd}")
            start = end_location

    @staticmethod
    def _offset_curve_points(
        points: Iterator[Vec3], offset: Vec3, end_location: Vec3
    ) -> Iterator[Vec3]:
        next(points, None)  # skip the local start point
        previous: Optional[Vec3] = None
        for point in points:
            if previous is not None:
                yield previous + offset
            previous = point
        if previous is not None:
            yield end_location

    def to_wcs(self, ocs: OCS, elevation: float) -> None:
        """Transform the path from the given `ocs` to WCS coordinates in place.

        Args:
            ocs: origin coordinate system of the path
            elevation: elevation of the path in the `ocs`, must be a finite real
                number

        Raises:
            TypeError: if `elevation` is not a real number
            ValueError: if `elevation` is NaN or infinite

        """
        elevation = as_float(elevation, "elevation")
        self._vertices = list(
            ocs.to_wcs(v.replace(z=elevation)) for v in self._vertices
        )

    def sub_paths(self) -> Iterator[Self]:
        """Yield all sub-paths as :term:`Single-Path` objects.

        It is safe to call this method on any path type: :term:`Single-Path`,
        :term:`Multi-Path` and :term:`Empty-Path`.

        Yields:
            sub-paths as :class:`Path` objects

        """
        path = self._new_sub_path(self.start)
        move_to = Command.MOVE_TO
        vertices = self._vertices
        for code, index in zip(self._commands, self._start_index):
            if code == move_to:
                yield path
                path = self._new_sub_path(vertices[index])
            else:
                path._append_validated_command(code, vertices, index)
        yield path

    def extend_multi_path(self, path: Path) -> None:
        """Extend the path by another path.

        The source path becomes a :term:`Multi-Path` object, even if the
        previous end point matches the start point of the appended path. The
        method ignores paths without any commands (empty paths).
        Self-concatenation is not supported.

        Args:
            path: path to append

        Raises:
            ValueError: if `path` is this path

        """
        if path is self:
            raise ValueError("cannot append a path to itself")
        if len(path):
            self.move_to(path.start)
            self._append_validated_path(path)

    def append_path(self, path: Path) -> None:
        """Append another path to this path.

        The method adds a line segment from the end point to the start point of
        `path` when the points are not coincident within the fixed absolute
        tolerance with a floating-point resolution floor. The method ignores
        empty paths. Self-concatenation is not supported.

        Args:
            path: path to append

        Raises:
            ValueError: if `path` is this path

        """
        if path is self:
            raise ValueError("cannot append a path to itself")
        if len(path) == 0:
            return  # do not append an empty path
        if self._commands:
            if not _points_coincident(self.end, path.start):
                self.line_to(path.start)
        else:
            self.start = path.start
        self._append_validated_path(path)


CMD_SIZE = {
    Command.MOVE_TO: 1,
    Command.LINE_TO: 1,
    Command.CURVE3_TO: 2,
    Command.CURVE4_TO: 3,
}


def make_vertex_index(command_codes: Iterable[Command]) -> list[int]:
    cmd_size = CMD_SIZE
    start: int = 1
    start_index: list[int] = []
    for code in command_codes:
        start_index.append(start)
        start += cmd_size[code]
    return start_index
