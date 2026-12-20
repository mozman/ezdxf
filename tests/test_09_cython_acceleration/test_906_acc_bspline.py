#  Copyright (c) 2021-2026, Manfred Moitzi
#  License: MIT License
# Test only basic features of the Cython implementation.
# Full compatibility checks with the Python implementation are located in
# test suite 627.

import math

import pytest

pytest.importorskip("ezdxf.acc.bspline")

from ezdxf.acc.bspline import Basis, Evaluator
from ezdxf.acc.vector import Vec3

COUNT = 10
ORDER = 4
KNOTS = tuple(range(COUNT + ORDER))
WEIGHTS = [1.0, 0.7, 0.6, 0.5, 0.5, 0.5, 0.5, 0.6, 0.7, 1.0]
POINTS = Vec3.list(
    [
        (0.181, 0.753, 0.15),
        (0.527, 0.944, 0.176),
        (1.326, 1.015, 0.184),
        (1.086, 0.607, 0.185),
        (1.286, 1.468, 0.255),
        (1.451, 0.596, 0.175),
        (1.282, 0.703, 0.17),
        (0.79, 0.77, 0.169),
        (1.622, 0.831, 0.172),
        (1.099, 0.922, 0.163),
    ]
)

# The valid parameter domain is [KNOTS[degree], KNOTS[count]].
LOWER_BOUND = KNOTS[ORDER - 1]
UPPER_BOUND = KNOTS[COUNT]
T_VECTOR = [LOWER_BOUND + (UPPER_BOUND - LOWER_BOUND) * i / 19.0 for i in range(20)]


@pytest.fixture
def basis():
    return Basis(KNOTS, ORDER, COUNT)


@pytest.fixture
def wbasis():
    return Basis(KNOTS, ORDER, COUNT, WEIGHTS)


@pytest.fixture
def evaluator(basis):
    return Evaluator(basis, POINTS)


@pytest.fixture
def wevaluator(wbasis):
    return Evaluator(wbasis, POINTS)


def test_find_span_valid_domain(basis):
    for u in T_VECTOR:
        span = basis.find_span(u)
        assert ORDER - 1 <= span <= COUNT - 1
        assert span == min(math.floor(u), COUNT - 1)


def test_find_span_clamps_out_of_domain(basis):
    assert basis.find_span(LOWER_BOUND - 1e-16) == ORDER - 1
    assert basis.find_span(LOWER_BOUND - 10.0) == ORDER - 1
    assert basis.find_span(UPPER_BOUND) == COUNT - 1
    assert basis.find_span(UPPER_BOUND + 10.0) == COUNT - 1


def test_basis_functions_sum_to_one(basis):
    for u in T_VECTOR:
        span = basis.find_span(u)
        values = basis.basis_funcs(span, u)
        assert len(values) == ORDER
        assert math.isclose(sum(values), 1.0, abs_tol=1e-12)


def test_basis_vector_length(basis):
    for u in T_VECTOR:
        vector = basis.basis_vector(u)
        assert len(vector) == COUNT
        assert math.isclose(sum(vector), 1.0, abs_tol=1e-12)


def test_weighted_basis_vector(wbasis):
    for u in T_VECTOR:
        vector = wbasis.basis_vector(u)
        assert len(vector) == COUNT
        assert math.isclose(sum(vector), 1.0, abs_tol=1e-12)


def test_basis_funcs_derivatives(basis):
    for u in T_VECTOR:
        span = basis.find_span(u)
        rows = basis.basis_funcs_derivatives(span, u, 2)
        assert len(rows) == 3
        for row in rows:
            assert len(row) == ORDER


def test_point_evaluator(evaluator):
    for u in T_VECTOR:
        point = evaluator.point(u)
        assert type(point) is Vec3
        assert math.isfinite(point.x)
        assert math.isfinite(point.y)
        assert math.isfinite(point.z)
    assert evaluator.point(LOWER_BOUND - 1e-16).isclose(
        evaluator.point(LOWER_BOUND), abs_tol=1e-9
    )


def test_derivative_evaluator(evaluator):
    for u in T_VECTOR:
        derivatives = evaluator.derivative(u, 2)
        assert len(derivatives) == 3
        assert derivatives[0].isclose(evaluator.point(u))
        assert len(evaluator.derivative(u, ORDER + 5)) == ORDER
    with pytest.raises(ValueError):
        evaluator.derivative(1.5, -1)


def test_weighted_point_evaluator(wevaluator):
    for u in T_VECTOR:
        derivatives = wevaluator.derivative(u, 2)
        assert len(derivatives) == 3
        assert derivatives[0].isclose(wevaluator.point(u))


def test_cython_validation():
    knots = tuple(range(COUNT + ORDER))
    with pytest.raises(ValueError):
        Basis(knots, ORDER, COUNT, WEIGHTS[:-1])
    with pytest.raises(ValueError):
        Basis(knots, ORDER, COUNT + 1)
    with pytest.raises(ValueError):
        Basis(knots, 13, COUNT)
    basis = Basis(knots, ORDER, COUNT)
    with pytest.raises(ValueError):
        Evaluator(basis, POINTS[:-1])
    with pytest.raises(ValueError):
        basis.basis_funcs(COUNT, 1.0)
    with pytest.raises(ValueError):
        basis.basis_funcs(ORDER - 2, 1.0)
    with pytest.raises(ValueError):
        basis.basis_funcs_derivatives(ORDER - 2, 1.0, 1)
    with pytest.raises(ValueError):
        basis.basis_funcs_derivatives(basis.find_span(1.5), 1.5, -1)


def test_max_order_12():
    order = 12
    count = 12
    knots = tuple(range(count + order))
    basis = Basis(knots, order, count)
    points = Vec3.list((float(i), float(i % 3), 0.0) for i in range(count))
    evaluator = Evaluator(basis, points)
    assert evaluator.point(1.5).isclose(evaluator.derivative(1.5, 0)[0])


if __name__ == "__main__":
    pytest.main([__file__])
