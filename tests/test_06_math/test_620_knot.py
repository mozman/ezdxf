# Copyright (c) 2018-2026 Manfred Moitzi
# License: MIT License
import math

import pytest

from ezdxf.math.bspline import (
    _is_equal_knot,
    _knot_tolerance,
    normalize_knots,
    open_uniform_knot_vector,
    required_control_points,
    required_fit_points,
    required_knot_values,
    uniform_knot_vector,
)

open_uniform_order2 = [0.0, 0.0, 1.0, 2.0, 3.0, 4.0, 4.0]
open_uniform_order3 = [0.0, 0.0, 0.0, 1.0, 2.0, 3.0, 4.0, 5.0, 5.0, 5.0]
open_uniform_order4 = [
    0.0,
    0.0,
    0.0,
    0.0,
    1.0,
    2.0,
    3.0,
    4.0,
    5.0,
    6.0,
    6.0,
    6.0,
    6.0,
]


def _normalize(values, max_value):
    return [v / max_value for v in values]


def test_open_uniform_knot_order_2():
    result = open_uniform_knot_vector(5, 2, normalize=False)
    assert len(result) == required_knot_values(5, 2)
    assert result == open_uniform_order2
    assert open_uniform_knot_vector(5, 2, normalize=True) == _normalize(
        open_uniform_order2, 4.0
    )


def test_open_uniform_knot_order_3():
    result = open_uniform_knot_vector(7, 3, normalize=False)
    assert len(result) == required_knot_values(7, 3)
    assert result == open_uniform_order3
    assert open_uniform_knot_vector(7, 3, normalize=True) == _normalize(
        open_uniform_order3, 5.0
    )


def test_open_uniform_knot_order_4():
    result = open_uniform_knot_vector(9, 4, normalize=False)
    assert len(result) == required_knot_values(9, 4)
    assert result == open_uniform_order4
    assert open_uniform_knot_vector(9, 4, normalize=True) == _normalize(
        open_uniform_order4, 6.0
    )


uniform_order2 = [0.0, 1.0, 2.0, 3.0, 4.0, 5.0, 6.0]
uniform_order3 = [0.0, 1.0, 2.0, 3.0, 4.0, 5.0, 6.0, 7.0, 8.0, 9.0]
uniform_order4 = [
    0.0,
    1.0,
    2.0,
    3.0,
    4.0,
    5.0,
    6.0,
    7.0,
    8.0,
    9.0,
    10.0,
    11.0,
    12.0,
]


def test_uniform_knot_order_2():
    result = uniform_knot_vector(5, 2, normalize=False)
    assert len(result) == required_knot_values(5, 2)
    assert result == uniform_order2
    assert uniform_knot_vector(5, 2, normalize=True) == _normalize(uniform_order2, 6.0)


def test_uniform_knot_order_3():
    result = uniform_knot_vector(7, 3, normalize=False)
    assert len(result) == required_knot_values(7, 3)
    assert result == uniform_order3
    assert uniform_knot_vector(7, 3, normalize=True) == _normalize(uniform_order3, 9.0)


def test_uniform_knot_order_4():
    result = uniform_knot_vector(9, 4, normalize=False)
    assert len(result) == required_knot_values(9, 4)
    assert result == uniform_order4
    assert uniform_knot_vector(9, 4, normalize=True) == _normalize(uniform_order4, 12.0)


@pytest.mark.parametrize(
    "knots",
    [
        [],
        [0.0],
        [0.0, math.nan],
        [0.0, math.inf],
        [2.0, 1.0],
        [1.0, 1.0],
    ],
)
def test_normalize_knots_rejects_invalid_knots(knots):
    with pytest.raises(ValueError):
        normalize_knots(knots)


def test_normalize_knots_rejects_strings():
    with pytest.raises(TypeError):
        normalize_knots("0123")


@pytest.mark.parametrize("bad", [2.0, 2.5, "3", None])
def test_knot_vector_count_and_order_reject_wrong_types(bad):
    with pytest.raises(TypeError):
        uniform_knot_vector(bad, 3)
    with pytest.raises(TypeError):
        uniform_knot_vector(5, bad)
    with pytest.raises(TypeError):
        open_uniform_knot_vector(bad, 3)
    with pytest.raises(TypeError):
        open_uniform_knot_vector(5, bad)
    with pytest.raises(TypeError):
        required_knot_values(bad, 3)
    with pytest.raises(TypeError):
        required_knot_values(5, bad)
    with pytest.raises(TypeError):
        required_fit_points(bad)
    with pytest.raises(TypeError):
        required_control_points(bad)


@pytest.mark.parametrize("order", [-1, 0, 1, 13, 100])
def test_knot_vectors_reject_invalid_order(order):
    with pytest.raises(ValueError):
        uniform_knot_vector(5, order)
    with pytest.raises(ValueError):
        open_uniform_knot_vector(5, order)


@pytest.mark.parametrize("count", [-1, 0])
def test_knot_vectors_reject_non_positive_count(count):
    with pytest.raises(ValueError):
        uniform_knot_vector(count, 3)
    with pytest.raises(ValueError):
        open_uniform_knot_vector(count, 3)


def test_open_uniform_knot_vector_rejects_count_less_than_order():
    with pytest.raises(ValueError):
        open_uniform_knot_vector(2, 4)


def test_required_knot_values_rejects_invalid_combination():
    with pytest.raises(ValueError):
        required_knot_values(4, 5)
    with pytest.raises(ValueError):
        required_knot_values(1, 2)


def test_knot_tolerance_handles_extreme_finite_knots():
    tolerance = _knot_tolerance([-1e308, 0.0, 1e308])
    assert math.isfinite(tolerance)
    assert tolerance > 0.0
    assert _is_equal_knot(-1e308, 1e308, tolerance) is False
    assert _is_equal_knot(1e308, 1e308, tolerance) is True
