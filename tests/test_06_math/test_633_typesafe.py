# Copyright (c) 2026, Manfred Moitzi
# License: MIT License
from __future__ import annotations
import math
from decimal import Decimal
from fractions import Fraction

import pytest

from ezdxf.math.typesafe import (
    as_int,
    as_float,
    as_float_list,
    as_float_tuple,
    as_tolerance,
)


class IndexOnly:
    def __index__(self) -> int:
        return 7


class FloatSubclass(float):
    pass


class CustomFloat:
    def __init__(self, value: float):
        self.value = value

    def __float__(self) -> float:
        return self.value


class BadFloat:
    def __float__(self) -> str:
        return "1.0"


class BadIndex:
    def __index__(self) -> str:
        return "7"


class TestAsInt:
    @pytest.mark.parametrize(
        "value, expected",
        [
            (0, 0),
            (42, 42),
            (-3, -3),
            (True, 1),
            (False, 0),
            (IndexOnly(), 7),
        ],
    )
    def test_accepts_integer_compatible_values(self, value, expected):
        result = as_int(value)
        assert type(result) is int
        assert result == expected

    @pytest.mark.parametrize(
        "value, type_name",
        [
            (1.0, "float"),
            (1.5, "float"),
            ("1", "str"),
            (None, "NoneType"),
            ([1], "list"),
            (object(), "object"),
        ],
    )
    def test_rejects_non_integer_types(self, value, type_name):
        with pytest.raises(TypeError, match="must be an integer"):
            as_int(value)

    def test_rejects_invalid_index_protocol_result(self):
        with pytest.raises(TypeError):
            as_int(BadIndex())

    @pytest.mark.parametrize("value", ["1", None, 1.5])
    def test_uses_argument_name(self, value):
        with pytest.raises(TypeError, match="^count must be an integer$"):
            as_int(value, "count")

    def test_none_name_uses_unnamed_error_message(self):
        with pytest.raises(TypeError, match="^must be an integer$"):
            as_int("1", None)


class TestAsFloat:
    def test_accepts_float(self):
        result = as_float(1.5)
        assert type(result) is float
        assert result == 1.5

    @pytest.mark.parametrize(
        "value, expected",
        [
            (0, 0.0),
            (42, 42.0),
            (-3, -3.0),
            (True, 1.0),
            (False, 0.0),
            (Decimal("1.25"), 1.25),
            (Fraction(1, 2), 0.5),
            (IndexOnly(), 7.0),
            (CustomFloat(2.5), 2.5),
        ],
    )
    def test_accepts_real_numbers(self, value, expected):
        result = as_float(value)
        assert type(result) is float
        assert result == expected

    def test_accepts_float_subclass(self):
        result = as_float(FloatSubclass(1.25))
        assert type(result) is float
        assert result == 1.25

    @pytest.mark.parametrize(
        "value, type_name",
        [
            ("1.5", "str"),
            ("", "str"),
            (b"1.5", "bytes"),
            (bytearray(b"1.5"), "bytearray"),
            (None, "NoneType"),
            (1 + 2j, "complex"),
            ([1.0], "list"),
            ((1.0,), "tuple"),
            ({"value": 1.0}, "dict"),
            (object(), "object"),
        ],
    )
    def test_rejects_non_numeric_types(self, value, type_name):
        with pytest.raises(TypeError, match=f"must be real number, not {type_name}"):
            as_float(value)

    @pytest.mark.parametrize(
        "value",
        [
            math.nan,
            CustomFloat(math.nan),
            Decimal("NaN"),
            Decimal("-NaN"),
        ],
    )
    def test_rejects_nan(self, value):
        with pytest.raises(ValueError, match="must be real number, not NaN"):
            as_float(value)

    def test_rejects_signaling_nan(self):
        with pytest.raises(ValueError):
            as_float(Decimal("sNaN"))

    @pytest.mark.parametrize(
        "value",
        [
            math.inf,
            -math.inf,
            CustomFloat(math.inf),
            CustomFloat(-math.inf),
            Decimal("Infinity"),
            Decimal("-Infinity"),
        ],
    )
    def test_rejects_infinite_values(self, value):
        with pytest.raises(ValueError, match="must be real number, not infinite value"):
            as_float(value)

    @pytest.mark.parametrize("value", [10**400, -(10**400), Fraction(10**400)])
    def test_rejects_overflowing_values(self, value):
        with pytest.raises(ValueError, match="must be real number, not infinite value"):
            as_float(value)

    def test_rejects_invalid_float_protocol_result(self):
        with pytest.raises(TypeError):
            as_float(BadFloat())

    @pytest.mark.parametrize(
        "value, message",
        [
            ("1.5", "value must be real number, not str"),
            (None, "value must be real number, not NoneType"),
            (math.nan, "value must be real number, not NaN"),
            (math.inf, "value must be real number, not infinite value"),
            (10**400, "value must be real number, not infinite value"),
        ],
    )
    def test_named_error_messages(self, value, message):
        with pytest.raises((TypeError, ValueError), match=message):
            as_float(value, "value")

    def test_none_name_uses_unnamed_error_messages(self):
        with pytest.raises(TypeError, match="^must be real number, not str$"):
            as_float("1.5", None)
        with pytest.raises(ValueError, match="^must be real number, not NaN$"):
            as_float(math.nan, None)


class TestAsTolerance:
    @pytest.mark.parametrize(
        "value, expected", [(0, 0.0), (0.0, 0.0), (1, 1.0), (1.5, 1.5), (10, 10.0)]
    )
    def test_accepts_non_negative_values(self, value, expected):
        result = as_tolerance(value)
        assert type(result) is float
        assert result == expected

    @pytest.mark.parametrize("value", [-1, -0.1, -math.inf])
    def test_rejects_negative_values(self, value):
        with pytest.raises(ValueError):
            as_tolerance(value)

    @pytest.mark.parametrize("value", [math.nan, math.inf, "1.0", None])
    def test_rejects_invalid_values(self, value):
        error_type = (
            TypeError if isinstance(value, str) or value is None else ValueError
        )
        with pytest.raises(error_type):
            as_tolerance(value)

    def test_uses_default_argument_name(self):
        with pytest.raises(ValueError, match="^abs_tol must be non-negative$"):
            as_tolerance(-1.0)
        with pytest.raises(ValueError, match="^abs_tol must be real number, not NaN$"):
            as_tolerance(math.nan)
        with pytest.raises(TypeError, match="^abs_tol must be real number, not str$"):
            as_tolerance("1.0")

    def test_uses_custom_argument_name(self):
        with pytest.raises(ValueError, match="^epsilon must be non-negative$"):
            as_tolerance(-1.0, "epsilon")
        with pytest.raises(
            ValueError, match="^epsilon must be real number, not infinite value$"
        ):
            as_tolerance(math.inf, "epsilon")
        with pytest.raises(
            TypeError, match="^epsilon must be real number, not NoneType$"
        ):
            as_tolerance(None, "epsilon")


SEQUENCE_CONVERTERS = [
    pytest.param((as_float_list, list), id="list"),
    pytest.param((as_float_tuple, tuple), id="tuple"),
]


@pytest.fixture(params=SEQUENCE_CONVERTERS)
def sequence_converter(request):
    return request.param


class TestSequenceConverters:
    def test_converts_iterable(self, sequence_converter):
        convert, expected_type = sequence_converter
        result = convert([1, 2.5, 3])
        assert type(result) is expected_type
        assert result == expected_type([1.0, 2.5, 3.0])
        assert all(type(value) is float for value in result)

    def test_accepts_any_iterable(self, sequence_converter):
        convert, expected_type = sequence_converter
        expected = expected_type([1.0, 2.0])
        assert convert((1, 2)) == expected
        assert convert(range(1, 3)) == expected
        assert convert(iter([1, 2])) == expected
        assert convert(value for value in (1, 2)) == expected

    def test_converts_empty_iterable(self, sequence_converter):
        convert, expected_type = sequence_converter
        assert convert([]) == expected_type()
        assert convert(iter(())) == expected_type()

    def test_rejects_string(self, sequence_converter):
        convert, _ = sequence_converter
        with pytest.raises(TypeError):
            convert("12")

    @pytest.mark.parametrize("value", ["1.5", b"1.5", None, 1 + 2j])
    def test_rejects_invalid_items(self, sequence_converter, value):
        convert, _ = sequence_converter
        with pytest.raises(TypeError):
            convert([1.0, value])

    @pytest.mark.parametrize("value", [math.nan, math.inf, -math.inf])
    def test_rejects_non_finite_items(self, sequence_converter, value):
        convert, _ = sequence_converter
        with pytest.raises(ValueError):
            convert([1.0, value])

    def test_rejects_non_iterable(self, sequence_converter):
        convert, _ = sequence_converter
        with pytest.raises(TypeError):
            convert(1.0)
