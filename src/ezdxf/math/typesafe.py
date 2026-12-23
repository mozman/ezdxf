# Copyright (c) 2026, Manfred Moitzi
# License: MIT License
import math

__all__ = ["as_float"]


def as_float(value) -> float:
    """Convert `value` to float and reject strings, bytes, NaN and infinite values."""

    value_type = type(value)
    if value_type is float:
        result = value
    else:
        if not (hasattr(value_type, "__float__") or hasattr(value_type, "__index__")):
            raise TypeError(f"must be real number, not {value_type.__name__}")
        result = float(value)
    if not math.isfinite(result):
        if math.isnan(result):
            raise ValueError("must be real number, not NaN")
        raise ValueError("must be real number, not infinite value")
    return result
