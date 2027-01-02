# Copyright (c) 2018-2027 Manfred Moitzi
# License: MIT License

from operator import index as to_index
from typing import Iterable


class Index:
    def __init__(self, item):
        try:
            self.length = len(item)
        except TypeError:
            self.length = to_index(item)

    def index(self, item: int, error=None) -> int:
        value = to_index(item)
        if value < 0:
            result = self.length + value
        else:
            result = value
        if error and not (0 <= result < self.length):
            raise error("index out of range")
        return result

    def slicing(self, *args) -> Iterable[int]:
        if isinstance(args[0], slice):
            s = args[0]
        else:
            s = slice(*args)
        return range(*s.indices(self.length))
