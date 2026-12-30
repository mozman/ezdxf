#  Copyright (c) 2021-2026, Manfred Moitzi
#  License: MIT License

import math
import warnings

import numpy as np
import pytest
from ezdxf.math.bspline import bspline_basis_vector, open_uniform_knot_vector
from ezdxf.math._bspline import Basis as PyBasis, Evaluator as PyEvaluator
from ezdxf.math._vector import Vec3 as PyVec3
from ezdxf.acc import USE_C_EXT

# Each entry: Basis class, Evaluator class, Vec3 class
IMPLEMENTATIONS = [
    pytest.param((PyBasis, PyEvaluator, PyVec3), id="python"),
]
if USE_C_EXT:
    from ezdxf.acc.bspline import Basis as CyBasis, Evaluator as CyEvaluator
    from ezdxf.acc.vector import Vec3 as CyVec3

    IMPLEMENTATIONS.append(pytest.param((CyBasis, CyEvaluator, CyVec3), id="cython"))

COUNT = 10
DEGREE = 3
ORDER = DEGREE + 1
WEIGHTS = [1.0, 0.7, 0.6, 0.5, 0.5, 0.5, 0.5, 0.6, 0.7, 1.0]
POINT_COORDS = [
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


@pytest.fixture(params=IMPLEMENTATIONS)
def impl(request):
    return request.param


def make_knots(count=COUNT, degree=DEGREE):
    return tuple(open_uniform_knot_vector(count, order=degree + 1))


def make_basis(impl, count=COUNT, degree=DEGREE, rational=False):
    basis_cls, _, _ = impl
    knots = make_knots(count, degree)
    weights = WEIGHTS if rational else None
    return basis_cls(knots=knots, order=degree + 1, count=count, weights=weights)


def make_points(vec_cls):
    return vec_cls.list(POINT_COORDS)


def assert_close_values(a, b, abs_tol=1e-12):
    assert len(a) == len(b)
    for value1, value2 in zip(a, b):
        assert math.isclose(value1, value2, rel_tol=1e-9, abs_tol=abs_tol)


def assert_close_rows(rows1, rows2, abs_tol=1e-12):
    assert len(rows1) == len(rows2)
    for row1, row2 in zip(rows1, rows2):
        assert_close_values(row1, row2, abs_tol)


def assert_close_points(points1, points2, abs_tol=1e-12):
    assert len(points1) == len(points2)
    for point1, point2 in zip(points1, points2):
        assert point1.isclose(point2, abs_tol=abs_tol)


def test_property_exists(impl):
    basis_cls, _, _ = impl
    knots = make_knots()
    basis = basis_cls(knots=knots, order=ORDER, count=COUNT)
    assert basis.degree == DEGREE
    assert basis.order == ORDER
    assert basis.count == COUNT
    assert basis.max_t == max(knots)
    assert basis.knots == knots
    assert basis.weights == tuple()
    assert basis.is_rational is False


@pytest.mark.parametrize("order", [2, 12])
def test_order_bounds_accepted(impl, order):
    basis_cls, _, _ = impl
    count = max(order, 4)
    knots = tuple(open_uniform_knot_vector(count, order=order))
    basis = basis_cls(knots=knots, order=order, count=count)
    assert basis.order == order
    assert basis.degree == order - 1


@pytest.mark.parametrize("order", [-1, 0, 1, 13, 100])
def test_rejects_invalid_order(impl, order):
    basis_cls, _, _ = impl
    with pytest.raises(ValueError, match="order"):
        basis_cls(knots=(), order=order, count=4)


@pytest.mark.parametrize("count", [-1, 0, 1])
def test_rejects_invalid_count(impl, count):
    basis_cls, _, _ = impl
    with pytest.raises(ValueError, match="count"):
        basis_cls(knots=(), order=ORDER, count=count)


@pytest.mark.parametrize(
    ("order", "count"),
    [(1, 1.5), (1, "x"), (13, 1.5)],
)
def test_invalid_argument_type_precedence(impl, order, count):
    basis_cls, _, _ = impl
    with pytest.raises(TypeError):
        basis_cls(knots=make_knots(), order=order, count=count)


def test_rejects_invalid_knot_count(impl):
    basis_cls, _, _ = impl
    knots = make_knots()
    with pytest.raises(ValueError, match="knot count"):
        basis_cls(knots=knots[:-1], order=ORDER, count=COUNT)
    with pytest.raises(ValueError, match="knot count"):
        basis_cls(knots=knots + (8.0,), order=ORDER, count=COUNT)


def test_rejects_invalid_weight_count(impl):
    basis_cls, _, _ = impl
    knots = make_knots()
    with pytest.raises(ValueError, match="weight count"):
        basis_cls(knots=knots, order=ORDER, count=COUNT, weights=WEIGHTS[:-1])
    with pytest.raises(ValueError, match="weight count"):
        basis_cls(knots=knots, order=ORDER, count=COUNT, weights=WEIGHTS + [1.0])


def test_scalar_type_conversion(impl):
    basis_cls, _, _ = impl
    knots = make_knots()
    for bad in ("4", b"4", bytearray(b"4"), None, 4.0, 4.5):
        with pytest.raises(TypeError):
            basis_cls(knots=knots, order=bad, count=COUNT)
        with pytest.raises(TypeError):
            basis_cls(knots=knots, order=ORDER, count=bad)


def test_rejects_fractional_spans_and_derivative_orders(impl):
    basis = make_basis(impl)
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


def test_basis_rejects_huge_integers(impl):
    basis_cls, _, _ = impl
    knots = make_knots()
    huge = 10**20
    with pytest.raises(ValueError, match="order"):
        basis_cls(knots=knots, order=huge, count=COUNT)
    with pytest.raises(ValueError, match="knot count"):
        basis_cls(knots=knots, order=ORDER, count=huge)
    basis = make_basis(impl)
    u = 1.5
    with pytest.raises(ValueError, match="span"):
        basis.basis_funcs(huge, u)
    with pytest.raises(ValueError, match="span"):
        basis.span_weighting([0.0] * ORDER, huge)
    with pytest.raises(ValueError, match="span"):
        basis.basis_funcs_derivatives(huge, u, 1)


def test_float_conversion(impl):
    basis_cls, _, _ = impl
    knots = (0, 0, 0, 0, 1, 1, 1, 1)
    weights = (1, 2, 3, 4)
    basis = basis_cls(knots=knots, order=4, count=4, weights=weights)
    assert basis.knots == (0.0, 0.0, 0.0, 0.0, 1.0, 1.0, 1.0, 1.0)
    assert all(type(value) is float for value in basis.knots)
    assert basis.weights == (1.0, 2.0, 3.0, 4.0)
    assert all(type(value) is float for value in basis.weights)
    for bad in ("0", b"0", None):
        with pytest.raises(TypeError):
            basis_cls(knots=(bad, 0, 0, 0, 1, 1, 1, 1), order=4, count=4)
        with pytest.raises(TypeError):
            basis_cls(knots=knots, order=4, count=4, weights=(bad, 2, 3, 4))
    with pytest.raises(TypeError):
        basis_cls(knots="00001111", order=4, count=4)
    with pytest.raises(TypeError):
        basis_cls(knots=knots, order=4, count=4, weights="1234")


def test_bspline_basis_vector(impl):
    basis_cls, _, _ = impl
    knots = make_knots()
    max_t = max(knots)
    basis = basis_cls(knots=knots, order=ORDER, count=COUNT)
    for u in (0, 2, 2.5, 3.5, 4, max_t):
        basis1 = bspline_basis_vector(u, count=COUNT, degree=DEGREE, knots=knots)
        basis2 = basis.basis_vector(u)
        assert len(basis1) == len(basis2) == COUNT
        assert_close_values(basis1, basis2)


def test_find_span(impl):
    basis_cls, _, _ = impl
    basis = make_basis(impl)
    for u in [0, 2, 2.5, 3.5, 4]:
        result = basis.find_span(u)
        span = math.floor(u) + DEGREE
        assert result == span
    assert basis.find_span(basis.max_t) == COUNT - 1


def test_find_span_clamps_out_of_domain(impl):
    basis_cls, _, _ = impl
    # clamped spline, binary search branch
    clamped = basis_cls((0, 0, 0, 0, 1, 2, 3, 3, 3, 3), 4, 6)
    assert clamped.find_span(-1e-16) == 3
    assert clamped.find_span(-10.0) == 3
    assert clamped.find_span(3.0) == 5
    assert clamped.find_span(10.0) == 5
    # non-clamped spline, linear search branch
    uniform = basis_cls(tuple(range(10)), 4, 6)
    assert uniform.find_span(0.0) == 3
    assert uniform.find_span(-1.0) == 3
    assert uniform.find_span(5.5) == 5
    assert uniform.find_span(6.0) == 5
    assert uniform.find_span(10.0) == 5


def test_basis_vector_length_at_lower_boundary(impl):
    basis_cls, _, _ = impl
    basis = basis_cls(tuple(range(COUNT + ORDER)), ORDER, COUNT)
    assert basis.find_span(0.0) == DEGREE
    assert len(basis.basis_vector(0.0)) == COUNT


def test_basis_funcs_rejects_invalid_span(impl):
    basis = make_basis(impl)
    for span in (-1, DEGREE - 1, COUNT, COUNT + 100):
        with pytest.raises(ValueError, match="span"):
            basis.basis_funcs(span, 1.0)
        with pytest.raises(ValueError, match="span"):
            basis.basis_funcs_derivatives(span, 1.0, 1)
        with pytest.raises(ValueError, match="span"):
            basis.span_weighting([0.0] * ORDER, span)


def test_basis_funcs_derivatives_n_validation(impl):
    basis = make_basis(impl)
    u = 1.5
    span = basis.find_span(u)
    with pytest.raises(ValueError, match="n"):
        basis.basis_funcs_derivatives(span, u, -1)
    expected = basis.basis_funcs_derivatives(span, u, DEGREE)
    for n in (DEGREE + 5, 10**20):
        rows = basis.basis_funcs_derivatives(span, u, n)
        assert len(rows) == DEGREE + 1
        assert_close_rows(rows, expected)
    assert_close_values(
        basis.basis_funcs_derivatives(span, u, 0)[0],
        basis.basis_funcs(span, u),
    )


def test_max_order_evaluation(impl):
    basis_cls, evaluator_cls, vec_cls = impl
    order = 12
    count = 12
    knots = tuple(open_uniform_knot_vector(count, order=order))
    basis = basis_cls(knots=knots, order=order, count=count)
    points = vec_cls.list((float(i), float(i % 5), 0.0) for i in range(count))
    evaluator = evaluator_cls(basis, points)
    point = evaluator.point(0.5)
    assert math.isfinite(point.x)
    assert math.isfinite(point.y)
    derivatives = evaluator.derivative(0.5, order - 1)
    assert len(derivatives) == order
    assert point.isclose(derivatives[0])


@pytest.mark.parametrize("rational", [False, True])
def test_evaluator_validation(impl, rational):
    basis_cls, evaluator_cls, vec_cls = impl
    basis = make_basis(impl, rational=rational)
    points = make_points(vec_cls)
    for invalid_points in (points[:-1], points + [vec_cls(1, 2, 3)]):
        with pytest.raises(ValueError, match="control point count"):
            evaluator_cls(basis, invalid_points)
    with pytest.raises(TypeError):
        evaluator_cls(basis, [1] * COUNT)


def test_evaluator_accepts_vector_tuple(impl):
    basis_cls, evaluator_cls, vec_cls = impl
    basis = make_basis(impl)
    points = make_points(vec_cls)
    expected = evaluator_cls(basis, points).point(1.5)
    evaluator = evaluator_cls(basis, tuple(points))
    assert evaluator.point(1.5).isclose(expected)


def test_evaluator_rejects_fractional_derivative_orders(impl):
    _, evaluator_cls, vec_cls = impl
    basis = make_basis(impl)
    evaluator = evaluator_cls(basis, make_points(vec_cls))
    for bad in (1.0, 1.5, "1", None):
        with pytest.raises(TypeError):
            evaluator.derivative(1.5, bad)
        with pytest.raises(TypeError):
            list(evaluator.derivatives([1.5], bad))


def test_evaluator_clamps_huge_derivative_orders(impl):
    basis_cls, evaluator_cls, vec_cls = impl
    basis = make_basis(impl)
    evaluator = evaluator_cls(basis, make_points(vec_cls))
    u = 1.5
    expected = evaluator.derivative(u, DEGREE)
    clamped = evaluator.derivative(u, 10**20)
    assert len(clamped) == DEGREE + 1
    assert_close_points(clamped, expected)
    result = next(evaluator.derivatives([u], 10**20))
    assert_close_points(result, expected)


def test_evaluator_copies_control_points(impl):
    basis_cls, evaluator_cls, vec_cls = impl
    basis = make_basis(impl)
    points = make_points(vec_cls)
    evaluator = evaluator_cls(basis, points)
    u = 1.5
    before = evaluator.point(u)
    points[0] = vec_cls(100.0, 100.0, 100.0)
    after = evaluator.point(u)
    assert after.isclose(before)


def test_evaluator_lower_domain_boundary(impl):
    basis_cls, evaluator_cls, vec_cls = impl
    # clamped spline: a parameter slightly below the domain is accepted
    knots = make_knots()
    basis = basis_cls(knots=knots, order=ORDER, count=COUNT)
    points = make_points(vec_cls)
    evaluator = evaluator_cls(basis, points)
    point0 = evaluator.point(0.0)
    assert point0.isclose(points[0])
    assert evaluator.point(-1e-16).isclose(point0, abs_tol=1e-9)
    assert evaluator.point(basis.max_t).isclose(points[-1])

    # non-clamped spline: no negative control point index wrap-around
    uniform = basis_cls(tuple(range(COUNT + ORDER)), ORDER, COUNT)
    evaluator = evaluator_cls(uniform, points)
    span = uniform.find_span(0.0)
    basis_values = uniform.basis_funcs(span, 0.0)
    expected = vec_cls.sum(
        basis_values[i] * points[span - DEGREE + i] for i in range(ORDER)
    )
    assert evaluator.point(0.0).isclose(expected)


@pytest.mark.parametrize("rational", [False, True])
def test_evaluator_far_origin_precision(impl, rational):
    basis_cls, evaluator_cls, vec_cls = impl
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
    basis = basis_cls(knots, 4, 6, weights)
    reference = evaluator_cls(basis, vec_cls.list(local_coords))
    offset = 2.0**50
    shifted_points = vec_cls.list(
        (x + offset, y + offset, z + offset) for x, y, z in local_coords
    )
    evaluator = evaluator_cls(basis, shifted_points)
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
    assert evaluator.derivative(0.0, 2)[0] == shifted_points[0]
    assert evaluator.derivative(basis.max_t, 2)[0] == shifted_points[-1]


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
def test_evaluator_exact_endpoint_values(impl, rational, coords):
    basis_cls, evaluator_cls, vec_cls = impl
    knots = (0, 0, 0, 0, 1, 2, 3, 3, 3, 3)
    weights = WEIGHTS[:6] if rational else None
    basis = basis_cls(knots, 4, 6, weights)
    points = vec_cls.list(coords)
    evaluator = evaluator_cls(basis, points)
    for u, expected in ((0.0, points[0]), (basis.max_t, points[-1])):
        assert evaluator.point(u) == expected
        assert evaluator.derivative(u, 2)[0] == expected


def test_evaluator_large_parameter_domain_end(impl):
    basis_cls, evaluator_cls, vec_cls = impl
    scale = 1e9
    normalized_knots = (0, 0, 0, 0, 1, 2, 3, 3, 3, 3)
    knots = tuple(value * scale for value in normalized_knots)
    points = make_points(vec_cls)[:6]
    basis = basis_cls(knots, 4, 6)
    reference_basis = basis_cls(normalized_knots, 4, 6)
    evaluator = evaluator_cls(basis, points)
    reference = evaluator_cls(reference_basis, points)
    u = basis.max_t - 0.5
    reference_u = u / scale
    assert evaluator.point(u).isclose(reference.point(reference_u))
    expected = reference.derivative(reference_u, 2)
    result = evaluator.derivative(u, 2)
    assert result[0].isclose(expected[0])
    for k in (1, 2):
        assert result[k].isclose(expected[k] * (1.0 / scale**k))
    assert reference.point(reference_basis.max_t + 1e-16).isclose(points[-1])


@pytest.mark.parametrize(
    "knots",
    [
        (0, 0, 0, 0, 1, 1, 1, 2, 2, 2),
        (10, 10, 10, 10, 11, 11, 11, 12, 12, 12),
    ],
)
def test_rejects_zero_length_last_active_span(impl, knots):
    basis_cls, _, _ = impl
    with pytest.raises(ValueError, match="positive length"):
        basis_cls(knots, 4, 6)


@pytest.mark.parametrize("rational", [False, True])
def test_evaluator_derivative_validation(impl, rational):
    basis_cls, evaluator_cls, vec_cls = impl
    basis = make_basis(impl, rational=rational)
    points = make_points(vec_cls)
    evaluator = evaluator_cls(basis, points)
    u = 1.5
    with pytest.raises(ValueError, match="n"):
        evaluator.derivative(u, -1)
    with pytest.raises(ValueError, match="n"):
        list(evaluator.derivatives([u], -1))
    with pytest.raises(ValueError, match="n"):
        list(evaluator.derivatives([], -1))

    expected = evaluator.derivative(u, DEGREE)
    for n in (DEGREE + 5, 10**20):
        clamped = evaluator.derivative(u, n)
        assert len(clamped) == DEGREE + 1
        assert_close_points(clamped, expected)
        assert_close_points(next(evaluator.derivatives([u], n)), clamped)
    zero_order = evaluator.derivative(u, 0)
    assert len(zero_order) == 1
    assert zero_order[0].isclose(evaluator.point(u))


def test_bspline_basis_vector_derivative_against_finite_difference(impl):
    basis_cls, _, _ = impl
    basis = make_basis(impl)
    u = 1.5
    span = basis.find_span(u)
    delta = 1e-7
    rows = basis.basis_funcs_derivatives(span, u, 2)
    values = basis.basis_funcs(span, u)
    assert_close_values(rows[0], values)
    # first derivative of the non-zero basis functions matches central difference
    span1 = basis.find_span(u - delta)
    span2 = basis.find_span(u + delta)
    v1 = basis.basis_funcs(span1, u - delta)
    v2 = basis.basis_funcs(span2, u + delta)
    indices = [span - DEGREE + i for i in range(ORDER)]
    for i, index in enumerate(indices):
        if span1 - DEGREE <= index <= span1:
            left = v1[index - (span1 - DEGREE)]
        else:
            left = 0.0
        if span2 - DEGREE <= index <= span2:
            right = v2[index - (span2 - DEGREE)]
        else:
            right = 0.0
        assert math.isclose((right - left) / (2 * delta), rows[1][i], abs_tol=1e-5)


@pytest.mark.skipif(not USE_C_EXT, reason="Cython extension is not available")
def test_python_cython_parity():
    py_knots = (0.0, 0.0, 0.0, 0.0, 1.0, 2.0, 3.0, 3.0, 3.0, 3.0)
    py_points = PyVec3.list(POINT_COORDS[:6])
    cy_points = CyVec3.list(POINT_COORDS[:6])
    py_basis = PyBasis(py_knots, 4, 6)
    cy_basis = CyBasis(py_knots, 4, 6)
    py_eval = PyEvaluator(py_basis, py_points)
    cy_eval = CyEvaluator(cy_basis, cy_points)
    t_vector = [0.0, 0.5, 1.25, 2.0, 2.5, 3.0]
    for u in t_vector:
        assert py_basis.find_span(u) == cy_basis.find_span(u)
        assert_close_values(py_basis.basis_vector(u), cy_basis.basis_vector(u))
        assert_close_rows(
            py_basis.basis_funcs_derivatives(py_basis.find_span(u), u, 2),
            cy_basis.basis_funcs_derivatives(cy_basis.find_span(u), u, 2),
        )
        assert py_eval.point(u).isclose(cy_eval.point(u))
        assert_close_points(py_eval.derivative(u, 2), cy_eval.derivative(u, 2))
    # rational parity
    weights = WEIGHTS[:6]
    py_wbasis = PyBasis(py_knots, 4, 6, weights)
    cy_wbasis = CyBasis(py_knots, 4, 6, weights)
    py_weval = PyEvaluator(py_wbasis, py_points)
    cy_weval = CyEvaluator(cy_wbasis, cy_points)
    for u in t_vector:
        assert_close_values(py_wbasis.basis_vector(u), cy_wbasis.basis_vector(u))
        assert py_weval.point(u).isclose(cy_weval.point(u))
        assert_close_points(py_weval.derivative(u, 2), cy_weval.derivative(u, 2))


@pytest.mark.skipif(not USE_C_EXT, reason="Cython extension is not available")
def test_evaluator_converts_foreign_vector_family():
    knots = make_knots()
    py_basis = PyBasis(knots, ORDER, COUNT)
    cy_basis = CyBasis(knots, ORDER, COUNT)
    py_eval = PyEvaluator(py_basis, make_points(CyVec3))
    cy_eval = CyEvaluator(cy_basis, make_points(PyVec3))
    py_point = py_eval.point(1.5)
    cy_point = cy_eval.point(1.5)
    assert type(py_point) is PyVec3
    assert type(cy_point) is CyVec3
    assert py_point.isclose(cy_point)


@pytest.mark.parametrize(
    "knots",
    [
        (0, 0, 0, 0, math.nan, 2, 3, 4, 5, 6, 7, 7, 7, 7),
        (0, 0, 0, 0, math.inf, 2, 3, 4, 5, 6, 7, 7, 7, 7),
        (0, 0, 0, 0, 2, 1, 3, 4, 5, 6, 7, 7, 7, 7),
        (0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0),
    ],
)
def test_rejects_invalid_knots(impl, knots):
    basis_cls, _, _ = impl
    with pytest.raises(ValueError):
        basis_cls(knots=knots, order=ORDER, count=COUNT)


def test_rejects_excessive_knot_multiplicity(impl):
    basis_cls, _, _ = impl
    knots = (0, 0, 0, 0, 0, 1, 2, 3, 4, 5, 6, 7, 7, 7)
    with pytest.raises(ValueError, match="multiplicity"):
        basis_cls(knots=knots, order=ORDER, count=COUNT)


@pytest.mark.parametrize(
    "bad_weight",
    [math.nan, math.inf, -math.inf],
)
def test_rejects_non_finite_weights(impl, bad_weight):
    basis_cls, _, _ = impl
    weights = list(WEIGHTS)
    weights[3] = bad_weight
    with pytest.raises(ValueError):
        basis_cls(knots=make_knots(), order=ORDER, count=COUNT, weights=weights)


@pytest.mark.parametrize("u", [math.nan, math.inf, -math.inf])
def test_basis_methods_reject_non_finite_parameters(impl, u):
    basis = make_basis(impl)
    span = basis.find_span(1.5)
    with pytest.raises(ValueError):
        basis.find_span(u)
    with pytest.raises(ValueError):
        basis.basis_vector(u)
    with pytest.raises(ValueError):
        basis.basis_funcs(span, u)
    with pytest.raises(ValueError):
        basis.basis_funcs_derivatives(span, u, 1)


def test_rational_weighting_rejects_zero_sum(impl):
    basis_cls, evaluator_cls, vec_cls = impl
    knots = make_knots()
    points = make_points(vec_cls)
    weights = [0.0] * COUNT
    basis = basis_cls(knots=knots, order=ORDER, count=COUNT, weights=weights)
    span = basis.find_span(1.5)
    with pytest.raises(ValueError, match="zero"):
        basis.basis_vector(1.5)
    with pytest.raises(ValueError, match="zero"):
        basis.basis_funcs(span, 1.5)
    with pytest.raises(ValueError, match="zero"):
        basis.span_weighting([1.0] * ORDER, span)
    evaluator = evaluator_cls(basis, points)
    with pytest.raises(ValueError, match="zero"):
        evaluator.point(1.5)
    with pytest.raises(ValueError, match="zero"):
        evaluator.derivative(1.5, 1)


def test_evaluator_rejects_non_finite_control_points(impl):
    basis_cls, evaluator_cls, vec_cls = impl
    basis = make_basis(impl)
    for bad in (math.nan, math.inf, -math.inf):
        points = make_points(vec_cls)
        points[2] = vec_cls(bad, 0.0, 0.0)
        with pytest.raises(ValueError, match="finite"):
            evaluator_cls(basis, points)


def test_evaluator_rejects_wrong_basis_type(impl):
    _, evaluator_cls, vec_cls = impl
    with pytest.raises(TypeError, match="basis must be a Basis object"):
        evaluator_cls(object(), make_points(vec_cls))


@pytest.mark.parametrize("u", [math.nan, math.inf, -math.inf])
def test_evaluator_rejects_non_finite_parameters(impl, u):
    basis_cls, evaluator_cls, vec_cls = impl
    evaluator = evaluator_cls(make_basis(impl), make_points(vec_cls))
    with pytest.raises(ValueError):
        evaluator.point(u)
    with pytest.raises(ValueError):
        evaluator.derivative(u, 1)


def test_evaluator_points_validate_before_yield(impl):
    basis_cls, evaluator_cls, vec_cls = impl
    evaluator = evaluator_cls(make_basis(impl), make_points(vec_cls))
    with pytest.raises(ValueError):
        evaluator.points([1.5, math.nan])
    with pytest.raises(TypeError):
        evaluator.points([1.5, "2.0"])
    with pytest.raises(ValueError):
        evaluator.derivatives([1.5, math.inf])
    with pytest.raises(ValueError, match="n"):
        evaluator.derivatives([1.5], -1)

    def failing_parameters():
        yield 1.5
        raise RuntimeError("broken parameter generator")

    with pytest.raises(RuntimeError, match="broken parameter generator"):
        evaluator.points(failing_parameters())


def test_evaluator_accepts_and_validates_parameter_ndarrays(impl):
    basis_cls, evaluator_cls, vec_cls = impl
    evaluator = evaluator_cls(make_basis(impl), make_points(vec_cls))
    params = np.array([1.5, 2.5, 3.5])
    expected = [evaluator.point(float(u)) for u in params]
    assert all(
        point.isclose(expected_point)
        for point, expected_point in zip(evaluator.points(params), expected)
    )
    with pytest.raises(TypeError):
        evaluator.points(np.array(["1.5"], dtype=str))
    with pytest.raises(TypeError):
        evaluator.points(np.array([1.5 + 0.5j]))
    with pytest.raises(ValueError):
        evaluator.points(np.array([[1.5]]))
    with pytest.raises(ValueError):
        evaluator.points(np.array([1.5, math.nan]))
    with pytest.raises(ValueError):
        evaluator.derivatives(np.array([1.5, math.inf]))


@pytest.mark.skipif(not USE_C_EXT, reason="Cython extension is not available")
def test_python_cython_validation_parity():
    def capture(func):
        try:
            func()
        except Exception as exc:
            return type(exc), str(exc)
        return None

    def py_eval():
        return PyEvaluator(
            make_basis((PyBasis, PyEvaluator, PyVec3)), make_points(PyVec3)
        )

    def cy_eval():
        return CyEvaluator(
            make_basis((CyBasis, CyEvaluator, CyVec3)), make_points(CyVec3)
        )

    def py_wbasis(weights):
        return PyBasis(make_knots(), ORDER, COUNT, weights)

    def cy_wbasis(weights):
        return CyBasis(make_knots(), ORDER, COUNT, weights)

    bad_knots = (0, 0, 0, 0, math.nan, 2, 3, 4, 5, 6, 7, 7, 7, 7)
    bad_weights = [1.0] * COUNT
    bad_weights[2] = math.nan
    cases = [
        (
            lambda: PyBasis(bad_knots, ORDER, COUNT),
            lambda: CyBasis(bad_knots, ORDER, COUNT),
        ),
        (
            lambda: PyBasis((0, 0, 0, 0, 2, 1, 3, 4, 5, 6, 7, 7, 7, 7), ORDER, COUNT),
            lambda: CyBasis((0, 0, 0, 0, 2, 1, 3, 4, 5, 6, 7, 7, 7, 7), ORDER, COUNT),
        ),
        (
            lambda: PyBasis((0,) * 14, ORDER, COUNT),
            lambda: CyBasis((0,) * 14, ORDER, COUNT),
        ),
        (
            lambda: PyBasis((0, 0, 0, 0, 1, 1, 1, 2, 2, 2), 4, 6),
            lambda: CyBasis((0, 0, 0, 0, 1, 1, 1, 2, 2, 2), 4, 6),
        ),
        (lambda: py_wbasis(bad_weights), lambda: cy_wbasis(bad_weights)),
        (
            lambda: py_wbasis([0.0] * COUNT).basis_vector(1.5),
            lambda: cy_wbasis([0.0] * COUNT).basis_vector(1.5),
        ),
        (lambda: py_eval().point(math.nan), lambda: cy_eval().point(math.nan)),
        (lambda: py_eval().derivative(1.5, 1), lambda: cy_eval().derivative(1.5, 1)),
        (
            lambda: py_eval().derivative(math.nan, 1),
            lambda: cy_eval().derivative(math.nan, 1),
        ),
        (
            lambda: PyEvaluator(
                PyBasis(make_knots(), ORDER, COUNT), [PyVec3(math.nan, 0, 0)] * COUNT
            ),
            lambda: CyEvaluator(
                CyBasis(make_knots(), ORDER, COUNT), [CyVec3(math.nan, 0, 0)] * COUNT
            ),
        ),
        (
            lambda: PyEvaluator(object(), make_points(PyVec3)),
            lambda: CyEvaluator(object(), make_points(CyVec3)),
        ),
        (
            lambda: py_eval().points([1.5, math.nan]),
            lambda: cy_eval().points([1.5, math.nan]),
        ),
        (
            lambda: py_eval().derivatives([1.5, math.inf]),
            lambda: cy_eval().derivatives([1.5, math.inf]),
        ),
        (lambda: py_eval().derivative(1.5, 1), lambda: cy_eval().derivative(1.5, 1)),
        (
            lambda: PyBasis(make_knots(), ORDER, COUNT).basis_funcs(99, math.nan),
            lambda: CyBasis(make_knots(), ORDER, COUNT).basis_funcs(99, math.nan),
        ),
        (
            lambda: PyBasis(make_knots(), ORDER, COUNT).basis_funcs_derivatives(
                99, math.nan, 1
            ),
            lambda: CyBasis(make_knots(), ORDER, COUNT).basis_funcs_derivatives(
                99, math.nan, 1
            ),
        ),
    ]
    for py_case, cy_case in cases:
        assert capture(py_case) == capture(cy_case)

    py_zero_basis = py_wbasis([0.0] * COUNT)
    cy_zero_basis = cy_wbasis([0.0] * COUNT)
    py_zero_eval = PyEvaluator(py_zero_basis, make_points(PyVec3))
    cy_zero_eval = CyEvaluator(cy_zero_basis, make_points(CyVec3))
    for py_case, cy_case in [
        (
            lambda: py_zero_basis.basis_funcs(3, 1.5),
            lambda: cy_zero_basis.basis_funcs(3, 1.5),
        ),
        (
            lambda: py_zero_eval.derivative(1.5, 1),
            lambda: cy_zero_eval.derivative(1.5, 1),
        ),
    ]:
        assert capture(py_case) == capture(cy_case)


if __name__ == "__main__":
    pytest.main([__file__])
