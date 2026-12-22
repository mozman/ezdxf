# Copyright (c) 2020-2026, Manfred Moitzi
# License: MIT License
from typing import Iterable, Iterator
import ezdxf
from ezdxf.math import UVec
from ._linetypes import _LineTypeRenderer, LineSegment

if ezdxf.options.use_c_ext:
    try:
        from ezdxf.acc.linetypes import _LineTypeRenderer  # type: ignore
    except ImportError:
        pass


class LineTypeRenderer(_LineTypeRenderer):
    """Renders connected line segments according to a line pattern."""

    def line_segments(self, vertices: Iterable[UVec]) -> Iterator[LineSegment]:
        """Yields the dashes and points along a polyline.

        The method renders each segment between two consecutive vertices and
        keeps the dash phase across segment boundaries.

        Args:
            vertices: iterable of polyline vertices.

        Yields:
            Line segments as ``(start, end)`` tuples of
            :class:`~ezdxf.math.Vec3`.

        Raises:
            TypeError: a vertex is not a valid point.
            ValueError: a vertex has non-finite coordinates, a segment length
                is not finite, or a segment exceeds the pattern piece limit.

        """
        last = None
        for vertex in vertices:
            if last is not None:
                yield from self.line_segment(last, vertex)
            last = vertex
