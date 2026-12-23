# Copyright (c) 2026, Manfred Moitzi
# License: MIT License
import math

__all__ = ["as_float", "as_float_fast"]


def as_float(value) -> float:
    """Convert `value` to float and reject strings, bytes, NaN and infinite values."""

    if isinstance(value, (str, bytes, bytearray)):
        raise TypeError(f"must be real number, not {type(value).__name__}")
    value = float(value)
    if math.isnan(value):
        raise ValueError(f"must be real number, not NaN")
    if math.isinf(value):
        raise ValueError(f"must be real number, not infinite value")
    return value


def as_float_fast(value) -> float:
    """Converts `value` to a float like the Cython double conversion.

    Rejects strings and buffer objects which Python's ``float()`` function
    parses. Does not reject NaN and infinite values.
    """
    if type(value) is float:
        return value
    if isinstance(value, float):
        return float.__float__(value)
    value_type = type(value)
    if not (hasattr(value_type, "__float__") or hasattr(value_type, "__index__")):
        raise TypeError(f"must be real number, not {value_type.__name__}")
    return float(value)
