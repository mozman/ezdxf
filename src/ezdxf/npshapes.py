#  Copyright (c) 2023-2026, Manfred Moitzi
#  License: MIT License
from __future__ import annotations
from typing import Iterable, Optional, Iterator, Sequence
from typing_extensions import Self, TypeAlias
import abc

import numpy as np
import numpy.typing as npt

from ezdxf.math import (
    Matrix44,
    UVec,
    Vec2,
    Vec3,
    has_clockwise_orientation,
    Bezier3P,
    Bezier4P,
    BoundingBox2d,
    BoundingBox,
)
from ezdxf.math.typesafe import as_float, as_int
from ezdxf.math.typesafe_vectors import (
    as_vec2,
    as_vec2_array,
    as_vec2_list,
    as_vec3_array,
    as_vec3_list,
)
from ezdxf.path import (
    Path,
    Command,
    PathElement,
    LineTo,
    MoveTo,
    Curve3To,
    Curve4To,
    nesting,
)

try:
    from ezdxf.acc import np_support
except ImportError:
    np_support = None

__all__ = [
    "NumpyPath2d",
    "NumpyPoints2d",
    "NumpyPoints3d",
    "NumpyShapesException",
    "EmptyShapeError",
    "to_qpainter_path",
    "to_matplotlib_path",
    "single_paths",
    "orient_paths",
]

# comparing Command.<attrib> to ints is very slow
CMD_MOVE_TO = int(Command.MOVE_TO)
CMD_LINE_TO = int(Command.LINE_TO)
CMD_CURVE3_TO = int(Command.CURVE3_TO)
CMD_CURVE4_TO = int(Command.CURVE4_TO)


class NumpyShapesException(Exception):
    pass


class EmptyShapeError(NumpyShapesException):
    pass


CommandNumpyType: TypeAlias = np.int8
VertexNumpyType: TypeAlias = np.float64


class NumpyShape2d(abc.ABC):
    """Base class for compact 2D paths and polylines stored in NumPy arrays.

    The class provides vertex access, transformation and bounding box
    calculation for many 2D paths and polylines.
    """

    _vertices: npt.NDArray[VertexNumpyType]

    def extents(self) -> tuple[Vec2, Vec2]:
        """Return the extents of the bounding box as a tuple (extmin, extmax).

        Raises:
            EmptyShapeError: if the shape has no vertices

        """
        v = self._vertices
        if len(v) > 0:
            return Vec2(v.min(0)), Vec2(v.max(0))
        raise EmptyShapeError("empty shape has no extends")

    @abc.abstractmethod
    def clone(self) -> Self: ...

    def np_vertices(self) -> npt.NDArray[VertexNumpyType]:
        """Return the internal vertex array."""
        return self._vertices

    def transform_inplace(self, m: Matrix44) -> None:
        """Transform the shape vertices in place.

        Args:
            m: :class:`Matrix44` transformation matrix

        """
        v = self._vertices
        if len(v) == 0:
            return
        m.transform_array_inplace(v, 2)

    def vertices(self) -> list[Vec2]:
        """Return the shape vertices as a list of :class:`Vec2` objects.

        The result is a list of :class:`Vec2` objects, for example
        ``[Vec2(1, 2), Vec2(3, 4), ...]``.

        """
        return [Vec2(v) for v in self._vertices]

    def to_tuples(self) -> list[tuple[float, float]]:
        """Return the shape vertices as a list of 2-tuples.

        The result is a list of 2-tuples, for example
        ``[(1, 2), (3, 4), ...]``.

        """
        return [(float(v[0]), float(v[1])) for v in self._vertices]

    def to_list(self) -> list[list[float]]:
        """Return the shape vertices as a list of lists.

        The result is a list of lists, for example
        ``[[1, 2], [3, 4], ...]``.

        """
        return self._vertices.tolist()  # type: ignore

    def bbox(self) -> BoundingBox2d:
        """Return the bounding box of all vertices.

        Raises:
            EmptyShapeError: if the shape has no vertices

        """
        return BoundingBox2d(self.extents())


class NumpyPoints2d(NumpyShape2d):
    """Represent an array of 2D points stored in a NumPy array.

    Empty point sets use a ``float64`` array with shape ``(0, 2)``.

    Args:
        points: iterable of :class:`Vec2` or :class:`Vec3` compatible
            objects, a 2D NumPy array with at least 2 columns, or ``None`` for
            an empty point set

    Raises:
        TypeError: if a point is not a point compatible object, or a NumPy
            array does not contain real numbers
        ValueError: if coordinates are non-finite, or a NumPy array is not a
            2D array with at least 2 columns

    """

    _storage: npt.NDArray[VertexNumpyType]

    def __init__(self, points: Optional[Iterable[Vec2 | Vec3]]) -> None:
        if points is None:
            self._storage = np.empty((0, 2), dtype=VertexNumpyType)
            self._vertices = self._storage
            return
        if isinstance(points, np.ndarray):
            array = as_vec2_array(points, "points")
            self._storage = np.array(array, dtype=VertexNumpyType, order="C", copy=True)
            self._vertices = self._storage
            return
        vertices: list[tuple[float, float]] = []
        for point in points:
            if not isinstance(point, (Vec2, Vec3)):
                point = as_vec2(point, "points")
            vertices.append((point.x, point.y))
        if vertices:
            array = np.array(vertices, dtype=VertexNumpyType)
            if not np.isfinite(array).all():
                raise ValueError("points must have finite coordinates")
            self._storage = array
            self._vertices = array
        else:
            self._storage = np.empty((0, 2), dtype=VertexNumpyType)
            self._vertices = self._storage

    @classmethod
    def _from_array(cls, vertices: npt.NDArray[VertexNumpyType]) -> Self:
        points = cls(None)
        points._storage = vertices
        points._vertices = vertices
        return points

    def _reserve(self, required_size: int) -> npt.NDArray[VertexNumpyType]:
        capacity = len(self._storage)
        if required_size <= capacity:
            return self._storage
        new_capacity = max(required_size, capacity * 2, 4)
        storage = np.empty((new_capacity, 2), dtype=VertexNumpyType)
        active_size = len(self._vertices)
        storage[:active_size] = self._vertices
        self._storage = storage
        self._vertices = storage[:active_size]
        return storage

    def _append_validated(
        self, values: npt.NDArray[np.float64] | list[tuple[float, float]]
    ) -> None:
        count = len(values)
        if count == 0:
            return
        start = len(self._vertices)
        end = start + count
        storage = self._reserve(end)
        storage[start:end] = values
        self._vertices = storage[:end]

    def clone(self) -> Self:
        """Return a copy of the point set."""
        clone = self.__class__(None)
        clone._vertices = self._vertices.copy()
        clone._storage = clone._vertices
        return clone

    __copy__ = clone

    def __len__(self) -> int:
        """Return the number of points."""
        return len(self._vertices)


class NumpyPath2d(NumpyShape2d):
    """Represent a 2D path with control vertices and commands stored in NumPy
    arrays.

    This class cannot build paths from scratch. It is not a drop-in replacement
    for the :class:`ezdxf.path.Path` class. Operations like transformation and
    reversal work in place to use the NumPy capabilities. This behavior differs
    from the :class:`ezdxf.path.Path` class.

    Construct new paths with the :class:`Path` class and convert them to
    :class:`NumpyPath2d` objects::

        path = Path((0, 0))
        path.line_to((50, 70))
        ...
        path2d = NumpyPath2d(path)

    Args:
        path: :class:`Path` object or ``None`` for an empty path

    Raises:
        ValueError: if a control vertex has non-finite coordinates

    """

    _commands: npt.NDArray[CommandNumpyType]

    def __init__(self, path: Optional[Path]) -> None:
        if path is None:
            self._vertices = np.empty((0, 2), dtype=VertexNumpyType)
            self._commands = np.empty((0,), dtype=CommandNumpyType)
            return
        # (v.x, v.y) is 4x faster than Vec2(v), see profiling/numpy_array_setup.py
        vertices = [(v.x, v.y) for v in path.control_vertices()]
        if len(vertices) == 0:
            try:  # control_vertices() does not return the start point of empty paths
                vertices = [Vec2(path.start)]
            except IndexError:
                vertices = []
        if vertices:
            self._vertices = np.array(vertices, dtype=VertexNumpyType)
            if not np.isfinite(self._vertices).all():
                raise ValueError("vertices must have finite coordinates")
        else:
            self._vertices = np.empty((0, 2), dtype=VertexNumpyType)
        self._commands = np.array(path.command_codes(), dtype=CommandNumpyType)

    def __len__(self) -> int:
        """Return the number of path commands."""
        return len(self._commands)

    @property
    def start(self) -> Vec2:
        """Return the start point as :class:`~ezdxf.math.Vec2` object.

        Raises:
            IndexError: if the path has no vertices

        """
        return Vec2(self._vertices[0])

    @property
    def end(self) -> Vec2:
        """Return the end point as :class:`~ezdxf.math.Vec2` object.

        Raises:
            IndexError: if the path has no vertices

        """
        return Vec2(self._vertices[-1])

    def control_vertices(self) -> list[Vec2]:
        """Return the control vertices as a list of :class:`Vec2` objects."""
        return [Vec2(v) for v in self._vertices]

    def clone(self) -> Self:
        """Return a copy of the path."""
        clone = self.__class__(None)
        clone._commands = self._commands.copy()
        clone._vertices = self._vertices.copy()
        return clone

    __copy__ = clone

    def command_codes(self) -> list[int]:
        """Return the command codes as a list of integers (internal API)."""
        return list(self._commands)

    def commands(self) -> Iterator[PathElement]:
        """Yield the path elements as :class:`PathElement` objects."""
        vertices = self.vertices()
        index = 1
        for cmd in self._commands:
            if cmd == CMD_LINE_TO:
                yield LineTo(vertices[index])
                index += 1
            elif cmd == CMD_CURVE3_TO:
                yield Curve3To(vertices[index + 1], vertices[index])
                index += 2
            elif cmd == CMD_CURVE4_TO:
                yield Curve4To(
                    vertices[index + 2], vertices[index], vertices[index + 1]
                )
                index += 3
            elif cmd == CMD_MOVE_TO:
                yield MoveTo(vertices[index])
                index += 1

    def to_path(self) -> Path:
        """Return a new :class:`ezdxf.path.Path` instance."""
        vertices = [Vec3(v) for v in self._vertices]
        commands = [Command(c) for c in self._commands]
        return Path.from_vertices_and_commands(vertices, commands)

    @classmethod
    def from_vertices(
        cls, vertices: Iterable[Vec2 | Vec3], close: bool = False
    ) -> Self:
        """Return a new path from `vertices` connected by line segments.

        Args:
            vertices: iterable of :class:`Vec2` or :class:`Vec3` compatible
                objects
            close: ``True`` to add a closing line segment when the start and
                end points are not equal

        Returns:
            new :class:`NumpyPath2d` object

        Raises:
            TypeError: if a vertex is not a point compatible object, or a
                NumPy array does not contain real numbers
            ValueError: if a vertex has non-finite coordinates or cannot be
                represented as a finite float, or a NumPy array is not a 2D
                array with at least 2 columns

        """
        new_path = cls(None)
        points = as_vec2_list(vertices, "vertices")
        if len(points) == 0:
            return new_path
        if close and not points[0].isclose(points[-1]):
            points.append(points[0])
        # (v.x, v.y) is 4x faster than Vec2(v), see profiling/numpy_array_setup.py
        rows = [(v.x, v.y) for v in points]
        new_path._vertices = np.array(rows, dtype=VertexNumpyType)
        new_path._commands = np.full(
            len(rows) - 1, fill_value=CMD_LINE_TO, dtype=CommandNumpyType
        )
        return new_path

    @property
    def has_sub_paths(self) -> bool:
        """Return ``True`` if the path is a :term:`Multi-Path` object that
        contains multiple sub-paths.
        """
        return CMD_MOVE_TO in self._commands

    @property
    def is_closed(self) -> bool:
        """Return ``True`` if the start point is close to the end point."""
        if len(self._vertices) > 1:
            return self.start.isclose(self.end)
        return False

    @property
    def has_lines(self) -> bool:
        """Return ``True`` if the path has any line segments."""
        return CMD_LINE_TO in self._commands

    @property
    def has_curves(self) -> bool:
        """Return ``True`` if the path has any curve segments."""
        return CMD_CURVE3_TO in self._commands or CMD_CURVE4_TO in self._commands

    def sub_paths(self) -> list[Self]:
        """Return all sub-paths as a list of :term:`Single-Path` objects.

        It is safe to call :meth:`sub_paths` on any path type:
        :term:`Single-Path`, :term:`Multi-Path` and :term:`Empty-Path`.

        """

        def append_sub_path() -> None:
            s: Self = self.__class__(None)
            s._vertices = vertices[vtx_start_index : vtx_index + 1].copy()
            s._commands = commands[cmd_start_index:cmd_index].copy()
            sub_paths.append(s)

        commands = self._commands
        if len(commands) == 0:
            return []
        if CMD_MOVE_TO not in commands:
            return [self]

        sub_paths: list[Self] = []
        vertices = self._vertices
        vtx_start_index = 0
        vtx_index = 0
        cmd_start_index = 0
        cmd_index = 0
        for cmd in commands:
            if cmd == CMD_LINE_TO:
                vtx_index += 1
            elif cmd == CMD_CURVE3_TO:
                vtx_index += 2
            elif cmd == CMD_CURVE4_TO:
                vtx_index += 3
            elif cmd == CMD_MOVE_TO:
                append_sub_path()
                # MOVE_TO target vertex is the start vertex of the following path.
                vtx_index += 1
                vtx_start_index = vtx_index
                cmd_start_index = cmd_index + 1
            cmd_index += 1

        if commands[-1] != CMD_MOVE_TO:
            append_sub_path()
        return sub_paths

    def has_clockwise_orientation(self) -> bool:
        """Return ``True`` if the 2D path has clockwise orientation.

        Raises:
            TypeError: can't detect orientation of a :term:`Multi-Path` object
            ValueError: if the path has fewer than 3 vertices

        """
        if self.has_sub_paths:
            raise TypeError("can't detect orientation of a multi-path object")
        if np_support is None:
            return has_clockwise_orientation(self.vertices())
        else:
            return np_support.has_clockwise_orientation(self._vertices)

    def reverse(self) -> Self:
        """Reverse the path orientation in place.

        Returns:
            the path itself

        """
        commands = self._commands
        if not len(self._commands):
            return self
        if commands[-1] == CMD_MOVE_TO:
            # The last move_to will become the first move_to.
            # A move_to as first command just moves the start point and can be
            # removed!
            # There are never two consecutive MOVE_TO commands in a Path!
            self._commands = np.flip(commands[:-1]).copy()
            self._vertices = np.flip(self._vertices[:-1, ...], axis=0).copy()
        else:
            self._commands = np.flip(commands).copy()
            self._vertices = np.flip(self._vertices, axis=0).copy()
        return self

    def clockwise(self) -> Self:
        """Apply clockwise orientation in place.

        Returns:
            the path itself

        Raises:
            TypeError: can't detect orientation of a :term:`Multi-Path` object
            ValueError: if the path has fewer than 3 vertices

        """
        if not self.has_clockwise_orientation():
            self.reverse()
        return self

    def counter_clockwise(self) -> Self:
        """Apply counter-clockwise orientation in place.

        Returns:
            the path itself

        Raises:
            TypeError: can't detect orientation of a :term:`Multi-Path` object
            ValueError: if the path has fewer than 3 vertices

        """

        if self.has_clockwise_orientation():
            self.reverse()
        return self

    def flattening(self, distance: float, segments: int = 4) -> Iterator[Vec2]:
        """Flatten the path to vertices as :class:`Vec2` objects.

        The method validates all arguments before it yields the first vertex.

        Args:
            distance: maximum distance from the curve midpoint to the chord
                midpoint, must be a positive finite number
            segments: minimum segment count per Bézier curve, must be an
                integer greater than or equal to 1

        Yields:
            :class:`Vec2` vertices along the flattened path

        Raises:
            TypeError: if `distance` is not a real number or `segments` is not
                an integer
            ValueError: if `distance` is not positive and finite, `segments`
                is less than 1, or a command is invalid

        """
        distance = as_float(distance, "distance")
        if distance <= 0.0:
            raise ValueError("distance must be a positive finite number")
        segments = as_int(segments, "segments")
        if segments < 1:
            raise ValueError("segments must be >= 1")
        if not len(self._commands):
            return

        vertices = self.vertices()
        start = vertices[0]
        yield start
        index = 1
        for cmd in self._commands:
            if cmd == CMD_LINE_TO or cmd == CMD_MOVE_TO:
                end_location = vertices[index]
                index += 1
                yield end_location
            elif cmd == CMD_CURVE3_TO:
                ctrl, end_location = vertices[index : index + 2]
                index += 2
                pts = Vec2.generate(
                    Bezier3P((start, ctrl, end_location)).flattening(distance, segments)
                )
                next(pts)  # skip first vertex
                yield from pts
            elif cmd == CMD_CURVE4_TO:
                ctrl1, ctrl2, end_location = vertices[index : index + 3]
                index += 3
                pts = Vec2.generate(
                    Bezier4P((start, ctrl1, ctrl2, end_location)).flattening(
                        distance, segments
                    )
                )
                next(pts)  # skip first vertex
                yield from pts
            else:
                raise ValueError(f"Invalid command: {cmd}")
            start = end_location

    # Appending single commands (line_to, move_to, curve3_to, curve4_to) is not
    # efficient, because numpy arrays do not grow dynamically, they are reallocated for
    # every single command!
    # Construct paths as ezdxf.path.Path and convert them to NumpyPath2d.
    # Concatenation of NumpyPath2d objects is faster than extending Path objects

    def extend(self, paths: Sequence[NumpyPath2d]) -> None:
        """Extend the path by appending `paths`.

        The method connects sequential paths with a ``MOVE_TO`` command when the
        end point and start point are not coincident (multi-path). Empty paths
        without commands are ignored.

        Args:
            paths: sequence of :class:`NumpyPath2d` objects to append

        """
        non_empty_paths = [path for path in paths if len(path._commands) > 0]
        if not non_empty_paths:
            return
        if not len(self._commands):
            first = non_empty_paths[0]
            paths = non_empty_paths[1:]
        else:
            first = self
            paths = non_empty_paths

        vertices: list[np.ndarray] = [first._vertices]
        commands: list[np.ndarray] = [first._commands]
        end: Vec2 = first.end

        for next_path in paths:
            if not end.isclose(next_path.start):
                commands.append(np.array((CMD_MOVE_TO,), dtype=CommandNumpyType))
                vertices.append(next_path._vertices)
            else:
                vertices.append(next_path._vertices[1:])
            end = next_path.end
            commands.append(next_path._commands)
        self._vertices = np.concatenate(vertices, axis=0)
        self._commands = np.concatenate(commands)

    @staticmethod
    def concatenate(paths: Sequence[NumpyPath2d]) -> NumpyPath2d:
        """Return a new path of concatenated paths.

        The function connects sequential paths with a ``MOVE_TO`` command when
        the end point and start point are not coincident (multi-path).

        Args:
            paths: sequence of :class:`NumpyPath2d` objects to concatenate

        Returns:
            new :class:`NumpyPath2d` object

        """

        if not paths:
            return NumpyPath2d(None)
        first = paths[0].clone()
        first.extend(paths[1:])
        return first


def _validated_paths(paths: Iterable[NumpyPath2d]) -> list[NumpyPath2d]:
    result: list[NumpyPath2d] = []
    for path in paths:
        if not isinstance(path, NumpyPath2d):
            raise TypeError(
                f"paths must contain NumpyPath2d objects, got {type(path).__name__}"
            )
        if len(path._commands) > 0:
            result.append(path)
    if not result:
        raise ValueError("one or more paths required")
    return result


def to_qpainter_path(paths: Iterable[NumpyPath2d]):
    """Convert `paths` into a single :class:`QPainterPath`.

    The function skips empty paths without commands.

    Args:
        paths: iterable of :class:`NumpyPath2d` objects

    Returns:
        a :class:`QPainterPath` object

    Raises:
        TypeError: if an item is not a :class:`NumpyPath2d` object
        ValueError: if no path with commands is available

    """
    from ezdxf.addons.xqt import QPainterPath, QPointF

    _paths = _validated_paths(paths)
    qpath = QPainterPath()
    for path in _paths:
        points = [QPointF(v.x, v.y) for v in path.vertices()]
        qpath.moveTo(points[0])
        index = 1
        for cmd in path.command_codes():
            # using Command.<attr> slows down this function by a factor of 4!!!
            if cmd == CMD_LINE_TO:
                qpath.lineTo(points[index])
                index += 1
            elif cmd == CMD_CURVE3_TO:
                qpath.quadTo(points[index], points[index + 1])
                index += 2
            elif cmd == CMD_CURVE4_TO:
                qpath.cubicTo(points[index], points[index + 1], points[index + 2])
                index += 3
            elif cmd == CMD_MOVE_TO:
                qpath.moveTo(points[index])
                index += 1
    return qpath


MPL_MOVETO = 1
MPL_LINETO = 2
MPL_CURVE3 = 3
MPL_CURVE4 = 4

MPL_CODES = [
    (0,),  # dummy
    (MPL_LINETO,),
    (MPL_CURVE3, MPL_CURVE3),
    (MPL_CURVE4, MPL_CURVE4, MPL_CURVE4),
    (MPL_MOVETO,),
]


def to_matplotlib_path(paths: Iterable[NumpyPath2d], *, detect_holes=False):
    """Convert `paths` into a single :class:`matplotlib.path.Path`.

    The function skips empty paths without commands. Matplotlib requires
    counter-clockwise oriented outside paths and clockwise oriented holes.
    Set `detect_holes` to ``True`` if this path orientation is not satisfied.

    Args:
        paths: iterable of :class:`NumpyPath2d` objects
        detect_holes: ``True`` to orient outside paths counter-clockwise and
            holes clockwise

    Returns:
        a :class:`matplotlib.path.Path` object

    Raises:
        TypeError: if an item is not a :class:`NumpyPath2d` object
        ValueError: if no path with commands is available, or matplotlib
            rejects the path data

    """
    from matplotlib.path import Path

    _paths = _validated_paths(paths)
    if detect_holes:
        # path orientation for holes is important, see #939
        _paths = orient_paths(_paths)

    vertices: list[np.ndarray] = []
    codes: list[int] = []
    for path in _paths:
        vertices.append(path.np_vertices())
        codes.append(MPL_MOVETO)
        for cmd in path.command_codes():
            codes.extend(MPL_CODES[cmd])
    points = np.concatenate(vertices)
    try:
        return Path(points, codes)
    except Exception as e:
        raise ValueError(f"matplotlib.path.Path creation failed: {e}") from None


def single_paths(paths: Iterable[NumpyPath2d]) -> list[NumpyPath2d]:
    """Return all sub-paths of `paths` as a flat list.

    Empty paths without commands are ignored.

    Args:
        paths: iterable of :class:`NumpyPath2d` objects

    Returns:
        list of :term:`Single-Path` objects

    """
    single_paths_: list[NumpyPath2d] = []
    for p in paths:
        sub_paths = p.sub_paths()
        if sub_paths:
            single_paths_.extend(sub_paths)
    return single_paths_


def orient_paths(paths: list[NumpyPath2d]) -> list[NumpyPath2d]:
    """Return a new list of paths with counter-clockwise outer paths and
    clockwise holes.

    The function does not modify the input paths.

    Args:
        paths: list of :class:`NumpyPath2d` objects

    Returns:
        new list of oriented :class:`NumpyPath2d` objects

    """
    sub_paths: list[NumpyPath2d] = single_paths(paths)
    if len(sub_paths) < 2:
        return [path.clone() for path in paths]

    # Sub-paths copied from multi-path objects already own their data. Clone
    # only paths that are still the original single-path input objects.
    input_ids = {id(path) for path in paths}
    sub_paths = [path.clone() if id(path) in input_ids else path for path in sub_paths]
    polygons = nesting.make_polygon_structure(sub_paths)
    outer_paths: list[NumpyPath2d]
    holes: list[NumpyPath2d]
    outer_paths, holes = nesting.winding_deconstruction(polygons)

    path: NumpyPath2d
    for path in outer_paths:
        path.counter_clockwise()
    for path in holes:
        path.clockwise()
    return outer_paths + holes


class NumpyShape3d(abc.ABC):
    """Base class for compact 3D paths and polylines stored in NumPy arrays.

    The class provides vertex access, transformation and bounding box
    calculation for many 3D paths and polylines.
    """

    _vertices: npt.NDArray[VertexNumpyType]

    def extents(self) -> tuple[Vec3, Vec3]:
        """Return the extents of the bounding box as a tuple (extmin, extmax).

        Raises:
            EmptyShapeError: if the shape has no vertices

        """
        v = self._vertices
        if len(v) > 0:
            return Vec3(v.min(0)), Vec3(v.max(0))
        raise EmptyShapeError("empty shape has no extends")

    @abc.abstractmethod
    def clone(self) -> Self: ...

    def np_vertices(self) -> npt.NDArray[VertexNumpyType]:
        """Return the internal vertex array."""
        return self._vertices

    def transform_inplace(self, m: Matrix44) -> None:
        """Transform the shape vertices in place.

        Args:
            m: :class:`Matrix44` transformation matrix

        """
        v = self._vertices
        if len(v) == 0:
            return
        m.transform_array_inplace(v, 3)

    def vertices(self) -> list[Vec3]:
        """Return the shape vertices as a list of :class:`Vec3` objects."""
        return [Vec3(v) for v in self._vertices]

    def bbox(self) -> BoundingBox:
        """Return the bounding box of all vertices.

        Raises:
            EmptyShapeError: if the shape has no vertices

        """
        return BoundingBox(self.extents())


class NumpyPoints3d(NumpyShape3d):
    """Represent an array of 3D points stored in a NumPy array.

    Empty point sets use a ``float64`` array with shape ``(0, 3)``.

    Args:
        points: iterable of :class:`Vec2` or :class:`Vec3` compatible
            objects, a 2D NumPy array with at least 2 columns, or ``None`` for
            an empty point set

    Raises:
        TypeError: if a point is not a point compatible object, or a NumPy
            array does not contain real numbers
        ValueError: if coordinates are non-finite, or a NumPy array is not a
            2D array with at least 2 columns

    """

    def __init__(self, points: Optional[Iterable[UVec]]) -> None:
        if points is None:
            self._vertices = np.empty((0, 3), dtype=VertexNumpyType)
            return
        if isinstance(points, np.ndarray):
            array = as_vec3_array(points, "points")
            self._vertices = np.array(
                array, dtype=VertexNumpyType, order="C", copy=True
            )
            return
        points_list = as_vec3_list(points, "points")
        if points_list:
            self._vertices = np.array(
                [(point.x, point.y, point.z) for point in points_list],
                dtype=VertexNumpyType,
            )
        else:
            self._vertices = np.empty((0, 3), dtype=VertexNumpyType)

    def clone(self) -> Self:
        """Return a copy of the point set."""
        clone = self.__class__(None)
        clone._vertices = self._vertices.copy()
        return clone

    __copy__ = clone

    def __len__(self) -> int:
        """Return the number of points."""
        return len(self._vertices)
