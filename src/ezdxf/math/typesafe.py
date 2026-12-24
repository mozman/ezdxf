# Copyright (c) 2026, Manfred Moitzi
# License: MIT License
"""Type-safe conversion helpers for real numbers.

The functions convert real numbers to finite ``float`` values and reject NaN
and infinite values.
"""
from __future__ import annotations
from typing import Iterable, Any

import math

__all__ = [
    "as_float",
    "as_float_list",
    "as_float_tuple",
    "as_tolerance",
]


def as_float(value: Any, name: str | None = None) -> float:
    """Returns `value` as a finite ``float`` value.

    The function rejects ``str``, ``bytes`` and ``bytearray`` values. It
    accepts objects that implement ``__float__()`` or ``__index__()``.

    Args:
        value: real number or object that implements ``__float__()`` or
            ``__index__()``
        name: optional argument name for error messages

    Returns:
        `value` as a finite ``float`` value

    Raises:
        TypeError: if `value` is not a real number
        ValueError: if `value` is NaN, infinite or too large to represent as a
            finite ``float`` value

    """

    prefix = "" if name is None else f"{name} "
    value_type = type(value)
    if value_type is float:
        result = value
    else:
        if not (hasattr(value_type, "__float__") or hasattr(value_type, "__index__")):
            raise TypeError(f"{prefix}must be real number, not {value_type.__name__}")
        try:
            result = float(value)
        except OverflowError:
            raise ValueError(
                f"{prefix}must be real number, not infinite value"
            ) from None
    if not math.isfinite(result):
        if math.isnan(result):
            raise ValueError(f"{prefix}must be real number, not NaN")
        raise ValueError(f"{prefix}must be real number, not infinite value")
    return result


def as_float_list(values: Iterable[Any]) -> list[float]:
    """Returns an iterable of real numbers as a list of finite floats.

    Args:
        values: iterable of real numbers

    Returns:
        list of finite ``float`` values

    Raises:
        TypeError: if an item is not a real number
        ValueError: if an item is NaN or infinite

    """
    return [as_float(value) for value in values]


def as_float_tuple(values: Iterable[Any]) -> tuple[float, ...]:
    """Returns an iterable of real numbers as a tuple of finite floats.

    Args:
        values: iterable of real numbers

    Returns:
        tuple of finite ``float`` values

    Raises:
        TypeError: if an item is not a real number
        ValueError: if an item is NaN or infinite

    """
    return tuple(as_float(value) for value in values)


def as_tolerance(value: Any, name: str = "abs_tol") -> float:
    """Returns `value` as a finite, non-negative tolerance value.

    Args:
        value: tolerance as real number
        name: argument name for error messages

    Returns:
        `value` as a finite, non-negative ``float`` value

    Raises:
        TypeError: if `value` is not a real number
        ValueError: if `value` is NaN, infinite or negative

    """
    tolerance = as_float(value, name)
    if tolerance < 0.0:
        raise ValueError(f"{name} must be non-negative")
    return tolerance
