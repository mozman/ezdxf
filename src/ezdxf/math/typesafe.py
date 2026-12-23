# Copyright (c) 2026, Manfred Moitzi
# License: MIT License
import math

__all__ = ["as_float"]


def as_float(value) -> float:
    """Convert `value` to float and reject strings, bytes, NaN and infinite values."""

    if isinstance(value, (str, bytes, bytearray)):
        raise TypeError(f"must be real number, not {type(value).__name__}")
    if math.isnan(value):
        raise ValueError(f"must be real number, not NaN")
    if math.isinf(value):
        raise ValueError(f"must be real number, not infinite value")
    return float(value)
