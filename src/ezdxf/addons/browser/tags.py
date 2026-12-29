# Copyright (c) 2021-2026, Manfred Moitzi
# License: MIT License
from typing import Iterable, Sequence

from ezdxf.lldxf.tags import Tags
from ezdxf.lldxf.types import (
    DXFTag,
    DXFVertex,
    POINT_CODES,
    TYPE_TABLE,
)


def tag_compiler(tags: Tags) -> Iterable[DXFTag]:
    """Special tag compiler for the DXF browser.

    This compiler should never fail and always return printable tags:

        - invalid point coordinates are returned as strings
        - invalid ints are returned as string
        - invalid floats are returned as string

    """

    def float_or_str(v: str) -> float | str:
        try:
            return float(v)
        except ValueError:
            return v

    count = len(tags)
    index = 0
    while index < count:
        code, value = tags[index]
        if code in POINT_CODES:
            try:
                y_code, y_value = tags[index + 1]
            except IndexError:  # x-coord as last tag
                yield DXFTag(code, float_or_str(value))
                return

            if y_code != code + 10:  # not an y-coord?
                yield DXFTag(code, float_or_str(value))  # x-coord as single tag
                index += 1
                continue

            try:
                z_code, z_value = tags[index + 2]
            except IndexError:  # no z-coord exist
                z_code = 0
                z_value = 0
            point: Sequence[float]
            if z_code == code + 20:  # is a z-coord?
                point = (value, y_value, z_value)
                index += 3
            else:  # a valid 2d point(x, y)
                point = (value, y_value)
                index += 2
            try:
                yield DXFVertex(code, point)
            except ValueError:
                for i, v in enumerate(point):
                    yield DXFTag(code + 10 * i, str(v))
        else:  # a single tag
            try:
                if code == 0:
                    value = value.strip()
                yield DXFTag(code, TYPE_TABLE.get(code, str)(value))
            except ValueError:
                yield DXFTag(code, str(value))  # just as string
            index += 1


def compile_tags(tags: Tags) -> Tags:
    return Tags(tag_compiler(tags))
