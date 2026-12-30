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


def test_cython_rejects_fractional_integers():
    knots = tuple(range(COUNT + ORDER))
    for bad in (4.0, 4.5, "4", None):
        with pytest.raises(TypeError):
            Basis(knots, bad, COUNT)
        with pytest.raises(TypeError):
            Basis(knots, ORDER, bad)
    basis = Basis(knots, ORDER, COUNT)
    evaluator = Evaluator(basis, POINTS)
    u = 1.5
    span = basis.find_span(u)
    with pytest.raises(TypeError):
        basis.basis_funcs(span + 0.5, u)
    with pytest.raises(TypeError):
        basis.span_weighting([0.0] * ORDER, span + 0.5)
    with pytest.raises(TypeError):
        basis.basis_funcs_derivatives(span + 0.5, u, 1)
    with pytest.raises(TypeError):
        basis.basis_funcs_derivatives(span, u, 1.5)
    with pytest.raises(TypeError):
        evaluator.derivative(u, 1.5)
    with pytest.raises(TypeError):
        list(evaluator.derivatives([u], 1.5))


def test_cython_huge_integers():
    knots = tuple(range(COUNT + ORDER))
    huge = 10**20
    with pytest.raises(ValueError, match="order"):
        Basis(knots, huge, COUNT)
    with pytest.raises(ValueError, match="knot count"):
        Basis(knots, ORDER, huge)
    basis = Basis(knots, ORDER, COUNT)
    u = 1.5
    span = basis.find_span(u)
    with pytest.raises(ValueError, match="span"):
        basis.basis_funcs(huge, u)
    with pytest.raises(ValueError, match="span"):
        basis.span_weighting([0.0] * ORDER, huge)
    with pytest.raises(ValueError, match="span"):
        basis.basis_funcs_derivatives(huge, u, 1)
    expected_rows = basis.basis_funcs_derivatives(span, u, ORDER - 1)
    rows = basis.basis_funcs_derivatives(span, u, huge)
    assert len(rows) == ORDER
    assert rows == expected_rows
    evaluator = Evaluator(basis, POINTS)
    expected = evaluator.derivative(u, ORDER - 1)
    clamped = evaluator.derivative(u, huge)
    assert len(clamped) == ORDER
    assert all(p.isclose(q) for p, q in zip(clamped, expected))
    result = next(evaluator.derivatives([u], huge))
    assert all(p.isclose(q) for p, q in zip(result, expected))


def test_max_order_12():
    order = 12
    count = 12
    knots = tuple(range(count + order))
    basis = Basis(knots, order, count)
    points = Vec3.list((float(i), float(i % 3), 0.0) for i in range(count))
    evaluator = Evaluator(basis, points)
    assert evaluator.point(1.5).isclose(evaluator.derivative(1.5, 0)[0])


def test_cython_rejects_non_finite_and_degenerate_knots():
    knots = tuple(range(COUNT + ORDER))
    for bad_knots in (
        (0, 0, 0, 0, math.nan, 2, 3, 4, 5, 6, 7, 7, 7, 7),
        (0, 0, 0, 0, 2, 1, 3, 4, 5, 6, 7, 7, 7, 7),
        (0,) * (COUNT + ORDER),
        (0, 0, 0, 0, 0, 1, 2, 3, 4, 5, 6, 7, 7, 7),
    ):
        with pytest.raises(ValueError):
            Basis(bad_knots, ORDER, COUNT)
    with pytest.raises(ValueError):
        Basis(
            knots, ORDER, COUNT, [1.0, math.nan, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0]
        )


def test_cython_rejects_non_finite_parameters_and_control_points():
    basis = Basis(KNOTS, ORDER, COUNT)
    evaluator = Evaluator(basis, POINTS)
    span = basis.find_span(1.5)
    for u in (math.nan, math.inf):
        with pytest.raises(ValueError):
            basis.find_span(u)
        with pytest.raises(ValueError):
            basis.basis_vector(u)
        with pytest.raises(ValueError):
            basis.basis_funcs(span, u)
        with pytest.raises(ValueError):
            basis.basis_funcs_derivatives(span, u, 1)
        with pytest.raises(ValueError):
            evaluator.point(u)
        with pytest.raises(ValueError):
            evaluator.derivative(u, 1)
    bad_points = list(POINTS)
    bad_points[1] = Vec3(math.nan, 0, 0)
    with pytest.raises(ValueError, match="finite"):
        Evaluator(basis, bad_points)
    with pytest.raises(TypeError, match="basis must be a Basis object"):
        Evaluator(object(), POINTS)


def test_cython_rejects_zero_weight_sum():
    weights = [0.0] * COUNT
    basis = Basis(KNOTS, ORDER, COUNT, weights)
    evaluator = Evaluator(basis, POINTS)
    with pytest.raises(ValueError, match="zero"):
        basis.basis_vector(1.5)
    with pytest.raises(ValueError, match="zero"):
        evaluator.point(1.5)
    with pytest.raises(ValueError, match="zero"):
        evaluator.derivative(1.5, 1)


def test_cython_generator_validates_before_yield():
    basis = Basis(KNOTS, ORDER, COUNT)
    evaluator = Evaluator(basis, POINTS)
    with pytest.raises(ValueError):
        evaluator.points([1.5, math.nan])
    with pytest.raises(ValueError):
        evaluator.derivatives([1.5, math.inf])

    def failing_parameters():
        yield 1.5
        raise RuntimeError("broken parameter generator")

    with pytest.raises(RuntimeError, match="broken parameter generator"):
        evaluator.points(failing_parameters())


@pytest.mark.parametrize("rational", [False, True])
def test_cython_evaluator_far_origin_precision(rational):
    knots = (0, 0, 0, 0, 1, 2, 3, 3, 3, 3)
    local_coords = [
        (0.0, 0.0, 0.0),
        (1.0, 2.0, 0.0),
        (2.0, -1.0, 1.0),
        (3.0, 0.0, 2.0),
        (4.0, 3.0, 0.0),
        (5.0, -2.0, 1.0),
    ]
    weights = WEIGHTS[:6] if rational else None
    basis = Basis(knots, 4, 6, weights)
    reference = Evaluator(basis, Vec3.list(local_coords))
    offset = 2.0**50
    shifted_points = Vec3.list(
        (x + offset, y + offset, z + offset) for x, y, z in local_coords
    )
    evaluator = Evaluator(basis, shifted_points)
    for u in (0.0, 0.5, 1.25, 2.0, 3.0):
        point = reference.point(u)
        shifted = evaluator.point(u)
        assert (shifted.x, shifted.y, shifted.z) == (
            offset + point.x,
            offset + point.y,
            offset + point.z,
        )
        expected = reference.derivative(u, 2)
        result = evaluator.derivative(u, 2)
        for k in (1, 2):
            assert result[k].isclose(expected[k], abs_tol=1e-12)
    assert evaluator.point(0.0) == shifted_points[0]
    assert evaluator.point(basis.max_t) == shifted_points[-1]


@pytest.mark.parametrize("rational", [False, True])
@pytest.mark.parametrize(
    "coords",
    [
        [
            (0.0, 0.0, 0.0),
            (0.0, 0.0, 0.0),
            (1.0, 0.0, 0.0),
            (0.0, 0.0, 0.0),
            (0.0, 0.0, 0.0),
            (0.1, 0.0, 0.0),
        ],
        [
            (1e-7, -3.5e5, 0.333333333333),
            (1e6, 1.0, -2.0),
            (-1e3, 1e-4, 5.5),
            (0.0, 0.0, 0.0),
            (3e5, -7.25, 1e-9),
            (0.1, -0.2, 0.3),
        ],
    ],
)
def test_cython_evaluator_exact_endpoint_values(rational, coords):
    knots = (0, 0, 0, 0, 1, 2, 3, 3, 3, 3)
    weights = WEIGHTS[:6] if rational else None
    basis = Basis(knots, 4, 6, weights)
    points = Vec3.list(coords)
    evaluator = Evaluator(basis, points)
    for u, expected in ((0.0, points[0]), (basis.max_t, points[-1])):
        assert evaluator.point(u) == expected
        assert evaluator.derivative(u, 2)[0] == expected


def test_cython_evaluator_large_parameter_domain_end():
    scale = 1e9
    normalized_knots = (0, 0, 0, 0, 1, 2, 3, 3, 3, 3)
    knots = tuple(value * scale for value in normalized_knots)
    points = POINTS[:6]
    basis = Basis(knots, 4, 6)
    reference_basis = Basis(normalized_knots, 4, 6)
    evaluator = Evaluator(basis, points)
    reference = Evaluator(reference_basis, points)
    u = basis.max_t - 0.5
    reference_u = u / scale
    assert evaluator.point(u).isclose(reference.point(reference_u))
    expected = reference.derivative(reference_u, 2)
    result = evaluator.derivative(u, 2)
    assert result[0].isclose(expected[0])
    for k in (1, 2):
        assert result[k].isclose(expected[k] * (1.0 / scale**k))
    assert reference.point(reference_basis.max_t + 1e-16).isclose(points[-1])


def test_cython_rejects_zero_length_last_active_span():
    with pytest.raises(ValueError, match="positive length"):
        Basis((0, 0, 0, 0, 1, 1, 1, 2, 2, 2), 4, 6)


if __name__ == "__main__":
    pytest.main([__file__])
