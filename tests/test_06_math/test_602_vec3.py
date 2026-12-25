# Copyright (c) 2020-2026, Manfred Moitzi
# License: MIT License
from decimal import Decimal
from fractions import Fraction
import copy
import math
import pickle

import pytest

# Import from 'ezdxf.math._vector' to test Python implementation
from ezdxf.math._vector import Vec3
from ezdxf.acc import USE_C_EXT

vec3_classes = [Vec3]

if USE_C_EXT:
    from ezdxf.acc.vector import Vec3 as CVec3

    vec3_classes.append(CVec3)


@pytest.fixture(params=vec3_classes)
def vec3(request):
    return request.param


def _scaled_hypot2(x, y):
    m = max(abs(x), abs(y))
    if m == 0.0:
        return 0.0
    x /= m
    y /= m
    return m * math.sqrt(x * x + y * y)


def _scaled_hypot3(x, y, z):
    m = max(abs(x), abs(y), abs(z))
    if m == 0.0:
        return 0.0
    x /= m
    y /= m
    z /= m
    return m * math.sqrt(x * x + y * y + z * z)


def test_default_constructor(vec3):
    assert vec3().xyz == (0, 0, 0)


def test_init_one_param(vec3):
    assert vec3((2, 3)).xyz == (2, 3, 0)
    assert vec3((2, 3, 4)).xyz == (2, 3, 4)


def test_invalid_one_param_init(vec3):
    with pytest.raises(TypeError):
        vec3(0)
    with pytest.raises(TypeError):
        vec3((0,))
    with pytest.raises(TypeError):
        vec3(())


def test_invalid_param_count(vec3):
    with pytest.raises(TypeError):
        vec3(1, 2, 3, 4)
    with pytest.raises(TypeError):
        vec3((1, 2, 3, 4))
    with pytest.raises(TypeError):
        vec3((1, 2, 3, 4, 5))


def test_keyword_arguments_are_not_supported(vec3):
    with pytest.raises(TypeError):
        vec3(x=1, y=2, z=3)
    with pytest.raises(TypeError):
        vec3(v=(1, 2, 3))


def test_objects_without_sequence_protocol_are_not_supported(vec3):
    class Point:
        x = 1
        y = 2
        z = 3

    with pytest.raises(TypeError):
        vec3(Point())


def test_invalid_numeric_input(vec3):
    for args in [
        ("xyz",),
        ("ab",),
        ("a",),
        ((1, 2, "3"),),
        (1, "2"),
        (1, 2, b"3"),
        (1, 2, bytearray(b"3")),
        (b"12",),
    ]:
        with pytest.raises(TypeError):
            vec3(*args)


def test_real_number_conversion(vec3):
    v = vec3(Decimal("1"), Fraction(3, 2), True)
    assert v.xyz == (1.0, 1.5, 1.0)


def test_init_two_params(vec3):
    assert vec3(1, 2).xyz == (1, 2, 0)


def test_init_three_params(vec3):
    assert vec3(1, 2, 3).xyz == (1, 2, 3)


def test_immutable_attributes(vec3):
    v = vec3()
    with pytest.raises(AttributeError):
        v.x = 1.0
    with pytest.raises(AttributeError):
        v.y = 1.0
    with pytest.raises(AttributeError):
        v.z = 1.0


def test_decompose(vec3):
    assert vec3.decompose() == (0.0, 0.0, 0.0)
    assert vec3.decompose((1, 2)) == (1.0, 2.0, 0.0)
    assert vec3.decompose((1, 2, 3)) == (1.0, 2.0, 3.0)
    assert vec3.decompose(vec3(1, 2, 3)) == (1.0, 2.0, 3.0)
    assert vec3.decompose(1, 2) == (1.0, 2.0, 0.0)
    assert vec3.decompose(1, 2, 3) == (1.0, 2.0, 3.0)
    with pytest.raises(TypeError):
        vec3.decompose((1,))
    with pytest.raises(TypeError):
        vec3.decompose((1, 2, 3, 4))
    with pytest.raises(TypeError):
        vec3.decompose({1, 2})
    with pytest.raises(TypeError):
        vec3.decompose("xyz")


def test_from_angle(vec3):
    angle = math.radians(50)
    length = 3.0
    assert vec3.from_angle(angle, length) == vec3(
        (math.cos(angle) * length, math.sin(angle) * length)
    )

    length, angle = 7, 45
    v = vec3.from_deg_angle(angle, length)
    x = math.cos(math.radians(angle)) * length
    y = math.sin(math.radians(angle)) * length
    assert v.isclose((x, y))


def test_static_factory_methods(vec3):
    assert vec3.list([(1, 2), (3, 4, 5)]) == [vec3(1, 2), vec3(3, 4, 5)]
    assert vec3.tuple([(1, 2), (3, 4, 5)]) == (vec3(1, 2), vec3(3, 4, 5))
    assert list(vec3.generate([(1, 2), (3, 4, 5)])) == [
        vec3(1, 2),
        vec3(3, 4, 5),
    ]


def test_usage_as_tuple(vec3):
    v = vec3(1, 2, 3)
    assert tuple(v) == (1, 2, 3)
    assert isinstance(v.xyz, tuple)
    assert v.xyz == (1, 2, 3)


def test_get_item_positive_index(vec3):
    v = vec3(1, 2, 3)
    assert v[0] == 1
    assert v[1] == 2
    assert v[2] == 3
    with pytest.raises(IndexError):
        _ = v[3]


@pytest.mark.parametrize("index", [-1, -2, -3])
def test_get_item_negative_index(index, vec3):
    with pytest.raises(IndexError):
        _ = vec3()[index]  # negative indices not supported


def test_get_item_does_not_support_slicing(vec3):
    with pytest.raises(TypeError):
        _ = vec3()[:2]  # slicing is not supported


def test_get_item_does_not_accept_float_indices(vec3):
    with pytest.raises(TypeError):
        _ = vec3(1, 2, 3)[1.5]


def test_vec2(vec3):
    v2 = vec3(1, 2, 3).vec2
    assert len(v2) == 2
    assert tuple(v2) == (1, 2)


def test_round(vec3):
    v = vec3(1.123, 2.123, 3.123)
    v2 = v.round(1)
    assert v2.xyz == (1.1, 2.1, 3.1)


def test_iter(vec3):
    assert sum(vec3(1, 2, 3)) == 6


def test_deep_copy(vec3):
    v = vec3(1, 2, 3)
    l1 = [v, v, v]

    l2 = copy.copy(l1)
    assert l2[0] is l1[0], "Vec3 is immutable"

    l3 = copy.deepcopy(l1)
    assert l3[0] is l1[0], "Vec3 is immutable"
    assert v.copy() is v
    assert copy.copy(v) is v


def test_get_angle(vec3):
    v = vec3(3, 3)
    assert math.isclose(v.angle_deg, 45)
    assert math.isclose(v.angle, math.radians(45))


def test_spatial_angle(vec3):
    v = vec3(3, 3, 0)
    assert math.isclose(v.spatial_angle_deg, 45)
    assert math.isclose(v.spatial_angle, math.radians(45))
    assert math.isclose(vec3(1, 0, 0).spatial_angle, 0.0)
    assert math.isclose(vec3(-1, 0, 0).spatial_angle, math.pi)
    assert math.isclose(vec3(0, 1, 0).spatial_angle, math.pi / 2)


@pytest.mark.parametrize("value", [float("nan"), float("inf"), float("-inf")])
def test_spatial_angle_non_finite_values(vec3, value):
    assert math.isnan(vec3(value, 0, 0).spatial_angle)


def test_compare_vectors(vec3):
    v1 = vec3(1, 2, 3)
    assert v1 == vec3(1, 2, 3)

    v2 = vec3(2, 3, 4)
    assert v2 > v1
    assert v1 < v2


def test_compare_vectors_with_equal_x_and_y(vec3):
    v1 = vec3(1, 2, 3)
    v2 = vec3(1, 2, 4)
    assert v1 < v2
    assert not v2 < v1
    assert sorted([v2, v1]) == [v1, v2]


def test_compare_with_compatible_types(vec3):
    v = vec3(1, 2, 3)
    assert v == (1, 2, 3)
    assert (1, 2, 3) == v
    assert v == [1, 2, 3]
    assert v != (1, 2, 4)
    assert v != None
    assert not v == None
    assert v != 42
    assert not v == 42
    assert v != object()
    with pytest.raises(TypeError):
        _ = v < (2, 2, 2)


def test_compare_with_mappings_returns_false(vec3):
    v = vec3(1, 2, 3)
    for mapping in (
        {"a": 1, "b": 2, "c": 3},
        {0: 1, 1: 2, 2: 3},
        {0: 1, 1: 2, 2: 3, 3: 4},
    ):
        assert (v == mapping) is False
        assert (mapping == v) is False


class _BadFloat:
    def __float__(self):
        raise ValueError("invalid float conversion")


@pytest.mark.parametrize(
    "other",
    [
        (10**400, 2, 3),
        (1, 2, 10**400),
        (_BadFloat(), 2, 3),
        (1, 2, _BadFloat()),
    ],
)
def test_equality_with_unconvertible_components_returns_false(vec3, other):
    v = vec3(1, 2, 3)
    assert (v == other) is False
    assert (other == v) is False


def test_equality_and_hash(vec3):
    v = vec3(1, 2, 3)
    assert v == vec3(1, 2, 3)
    assert hash(v) == hash(vec3(1, 2, 3))
    assert vec3(1, 2, 0) == vec3(1, 2)
    assert hash(vec3(1, 2, 0)) == hash(vec3(1, 2))
    assert len({vec3(1, 2, 0), vec3(1, 2)}) == 1
    d = {vec3(1, 2, 0): "value"}
    assert d[vec3(1, 2)] == "value"
    assert v not in [vec3(1, 2, 4)]
    assert v in [vec3(1, 2, 3)]


def test_xy(vec3):
    assert vec3(1, 2, 3).xy == vec3(1, 2)


def test_is_null(vec3):
    v = vec3()
    assert v.is_null

    v1 = vec3(23.56678, 56678.56778, 2.56677) * (1.0 / 14.5667)
    v2 = vec3(23.56678, 56678.56778, 2.56677) / 14.5667
    assert (v2 - v1).is_null

    assert vec3(0, 0, 0).is_null


def test_is_not_null_default_abs_tol(vec3):
    assert vec3(1e-11, 0, 0).is_null is False


def test_is_finite(vec3):
    assert vec3(0, 0, 0).is_finite is True
    assert vec3(1.5, -2.5, 3.5).is_finite is True
    for coordinates in (
        (math.nan, 2.0, 3.0),
        (1.0, math.nan, 3.0),
        (1.0, 2.0, math.nan),
        (math.inf, 2.0, 3.0),
        (1.0, math.inf, 3.0),
        (1.0, 2.0, math.inf),
        (-math.inf, 2.0, 3.0),
        (1.0, -math.inf, 3.0),
        (1.0, 2.0, -math.inf),
    ):
        assert vec3(*coordinates).is_finite is False


def test_non_finite_vec3_construction(vec3):
    v = vec3(math.nan, math.inf, -math.inf)
    assert math.isnan(v.x)
    assert v.y == math.inf
    assert v.z == -math.inf


def test_is_finite_is_read_only(vec3):
    v = vec3(1, 2, 3)
    with pytest.raises(AttributeError):
        v.is_finite = False


def test_is_null_default_abs_tol(vec3):
    assert vec3(1e-12, 0, 0).is_null is True


def test_bool(vec3):
    v = vec3()
    assert bool(v) is False

    v1 = vec3(23.56678, 56678.56778, 2.56677) * (1.0 / 14.5667)
    v2 = vec3(23.56678, 56678.56778, 2.56677) / 14.5667
    result = v2 - v1
    assert bool(result) is False
    # current rel_tol=1e-9
    assert not vec3(1e-8, 0, 0).is_null


def test_magnitude(vec3):
    v = vec3(3, 4, 5)
    assert math.isclose(abs(v), 7.0710678118654755)
    assert math.isclose(v.magnitude, 7.0710678118654755)
    assert vec3().magnitude == 0


def test_magnitude_exact_formula(vec3):
    for x, y, z in [
        (3.0, 4.0, 5.0),
        (-886897.2645463826, -830256.0096821567, 12345.6789),
        (0.1, 0.2, 0.3),
    ]:
        v = vec3(x, y, z)
        assert v.magnitude == _scaled_hypot3(x, y, z)
        assert v.magnitude_xy == _scaled_hypot2(x, y)


def test_magnitude_extreme_scale(vec3):
    assert vec3(1e200, 0, 0).magnitude == 1e200
    assert math.isclose(
        vec3(1e200, 1e200, 1e200).magnitude,
        math.sqrt(3) * 1e200,
        rel_tol=1e-9,
    )
    assert math.isclose(
        vec3(1e-300, 1e-300, 1e-300).magnitude,
        math.sqrt(3) * 1e-300,
        rel_tol=1e-9,
        abs_tol=0.0,
    )
    assert math.isclose(
        vec3(1e200, 1e200, 0).magnitude_xy,
        math.sqrt(2) * 1e200,
        rel_tol=1e-9,
    )


def test_normalize_extreme_scale(vec3):
    expected = vec3(1, 1, 1).normalize()
    assert vec3(1e200, 1e200, 1e200).normalize().isclose(expected)
    assert vec3(1e-300, 1e-300, 1e-300).normalize().isclose(expected)
    huge = vec3(1.5e308, 1.5e308, 1.5e308)
    assert math.isinf(huge.magnitude)
    v = huge.normalize()
    assert v.isclose(expected)
    assert not v.is_null


def test_normalize_subnormal_scale(vec3):
    for value, expected in (
        (vec3(1e-320, 0, 0), vec3(1, 0, 0)),
        (vec3(1e-320, 1e-320, 0), vec3(1, 1, 0).normalize()),
        (vec3(1e-320, 1e-320, 1e-320), vec3(1, 1, 1).normalize()),
    ):
        unit = value.normalize()
        assert all(math.isfinite(c) for c in (unit.x, unit.y, unit.z))
        assert unit.isclose(expected)
        assert not unit.is_null


def test_normalize_tiny_length(vec3):
    unit = vec3(1e200, 0, 0).normalize(1e-200)
    assert math.isclose(unit.x, 1e-200, rel_tol=1e-9, abs_tol=0.0)
    assert unit.y == 0.0
    assert unit.z == 0.0

    expected = vec3(1, 1, 0).normalize(1e-320)
    diagonal = vec3(1e308, 1e308, 0).normalize(1e-320)
    assert diagonal.isclose(expected, rel_tol=1e-9, abs_tol=0.0)
    huge = vec3(1.5e308, 1.5e308, 0).normalize(1e-320)
    assert huge.isclose(expected, rel_tol=1e-9, abs_tol=0.0)


def test_normalize_zero_length(vec3):
    assert vec3(1, 2, 3).normalize(0) == vec3(0, 0, 0)
    assert vec3(1.5e308, 1.5e308, 0).normalize(0) == vec3(0, 0, 0)


def test_rotate_extreme_scale(vec3):
    v = vec3(1e-300, 0, 0).rotate(0.5)
    assert v.x != 0.0
    assert math.isclose(v.x, math.cos(0.5) * 1e-300, rel_tol=1e-9, abs_tol=0.0)
    assert math.isclose(v.y, math.sin(0.5) * 1e-300, rel_tol=1e-9, abs_tol=0.0)
    rotated = vec3(1e200, 1e200, 0).rotate(0.5)
    assert math.isclose(rotated.magnitude, math.sqrt(2) * 1e200, rel_tol=1e-9)


def test_magnitude_square(vec3):
    v = vec3(3, 4, 5)
    assert math.isclose(v.magnitude_square, 50)
    assert vec3().magnitude_square == 0


def test_normalize(vec3):
    v = vec3(2, 0, 0)
    assert v.normalize() == vec3(1, 0, 0)


def test_normalize_to_length(vec3):
    v = vec3(2, 0, 0)
    assert v.normalize(4) == vec3(4, 0, 0)


def test_normalize_error(vec3):
    with pytest.raises(ZeroDivisionError):
        vec3().normalize()


def test_orthogonal_ccw(vec3):
    v = vec3(3, 4)
    assert v.orthogonal() == vec3(-4, 3)


def test_orthogonal_cw(vec3):
    v = vec3(3, 4)
    assert v.orthogonal(False) == vec3(4, -3)


def test_negative(vec3):
    v = vec3(2, 3, 4)
    assert -v == vec3(-2, -3, -4)
    assert (-vec3()).is_null is True
    assert v.reversed() == vec3(-2, -3, -4)


def test_add_vector(vec3):
    assert vec3(2, 3, 4) + (7, 7, 7) == vec3(9, 10, 11)


def test_iadd_vector(vec3):
    v = vec3(2, 3, 4)
    v += (7, 7, 7)
    assert v == vec3(9, 10, 11)


def test_radd_vector(vec3):
    assert (7, 7, 7) + vec3(2, 3, 4) == vec3(9, 10, 11)


def test_add_scalar_type_error(vec3):
    with pytest.raises(TypeError):
        vec3(2, 3, 4) + 3


def test_radd_scalar_type_error(vec3):
    with pytest.raises(TypeError):
        3 + vec3(2, 3, 4)


def test_iadd_scalar_type_error(vec3):
    v = vec3(2, 3, 4)
    with pytest.raises(TypeError):
        v += 3


def test_sub_vector(vec3):
    assert vec3(2, 3, 4) - (7, 7, 7) == vec3(-5, -4, -3)


def test_isub_vector(vec3):
    v = vec3(2, 3, 4)
    v -= (7, 7, 7)
    assert v == vec3(-5, -4, -3)


def test_rsub_vector(vec3):
    assert (7, 7, 7) - vec3(2, 3, 4) == vec3(5, 4, 3)


def test_sub_scalar_type_error(vec3):
    with pytest.raises(TypeError):
        vec3(2, 3, 4) - 3


def test_rsub_scalar_vector_type_error(vec3):
    with pytest.raises(TypeError):
        7 - vec3(2, 3, 4)


def test_isub_scalar_type_error(vec3):
    v = vec3(2, 3, 4)
    with pytest.raises(TypeError):
        v -= 3


def test_mul_scalar(vec3):
    assert vec3(2, 3, 4) * 2 == vec3(4, 6, 8)


def test_mul_tuple_type_error(vec3):
    with pytest.raises(TypeError):
        vec3(1, 0) * (1, 9)


def test_mul_vector_type_error(vec3):
    with pytest.raises(TypeError):
        vec3(1, 0, 0) * vec3(1, 9, 0)


def test_imul_scalar(vec3):
    v = vec3(2, 3, 4)
    v *= 2
    assert v == vec3(4, 6, 8)


def test_imul_tuple_type_error(vec3):
    v = vec3(2, 3, 4)
    with pytest.raises(TypeError):
        v *= (1, 0)


def test_rmul_scalar(vec3):
    assert 2 * vec3(2, 3, 4) == vec3(4, 6, 8)


def test_rmul_tuple_type_error(vec3):
    with pytest.raises(TypeError):
        (1, 9) * vec3(1, 0)


def test_div_scalar(vec3):
    assert vec3(2, 3, 4) / 2 == vec3(1, 1.5, 2)
    with pytest.raises(ZeroDivisionError):
        vec3(1, 0) / 0


def test_exact_division(vec3):
    assert vec3(7, 3, 1) / 5 == vec3(7 / 5, 3 / 5, 1 / 5)


def test_idiv_scalar(vec3):
    v = vec3(2, 3, 4)
    v /= 2
    assert v == vec3(1, 1.5, 2)


def test_div_tuple_type_error(vec3):
    with pytest.raises(TypeError):
        vec3(1, 0) / (1, 0)


def test_rdiv_scalar_type_error(vec3):
    with pytest.raises(TypeError):
        1 / vec3(1, 0)


def test_rdiv_tuple_type_error(vec3):
    with pytest.raises(TypeError):
        (1, 0) / vec3(1, 0)


def test_scalar_coercion_accepted(vec3):
    v = vec3(1, 2, 3)
    for scalar in [2, 2.0, Decimal("2"), Fraction(2, 1), True]:
        f = float(scalar)
        assert (v * scalar).xyz == (f, 2 * f, 3 * f)
        assert (scalar * v).xyz == (f, 2 * f, 3 * f)
        assert (v / scalar).xyz == (1 / f, 2 / f, 3 / f)
        assert v.lerp(vec3(2, 3, 4), scalar).xyz == (
            1 + f,
            2 + f,
            3 + f,
        )
        assert vec3.from_angle(scalar, scalar).isclose(vec3.from_angle(f, f))
        assert vec3.from_deg_angle(scalar, scalar).isclose(vec3.from_deg_angle(f, f))
        assert v.rotate(scalar).isclose(v.rotate(f))
        assert v.rotate_deg(scalar).isclose(v.rotate_deg(f))
        assert v.normalize(scalar).isclose(vec3(1, 2, 3).normalize(f))


def test_scalar_coercion_rejected(vec3):
    v = vec3(1, 2, 3)
    for scalar in ["2", b"2", bytearray(b"2"), (2,), None, v]:
        with pytest.raises(TypeError):
            _ = v * scalar
        with pytest.raises(TypeError):
            _ = scalar * v
        with pytest.raises(TypeError):
            _ = v / scalar
        with pytest.raises(TypeError):
            _ = v.lerp(vec3(2, 3, 4), scalar)
        with pytest.raises(TypeError):
            _ = v.normalize(scalar)
        with pytest.raises(TypeError):
            _ = vec3.from_angle(scalar)
        with pytest.raises(TypeError):
            _ = vec3.from_deg_angle(scalar)
        with pytest.raises(TypeError):
            _ = vec3.random(scalar)
        with pytest.raises(TypeError):
            _ = v.rotate(scalar)
        with pytest.raises(TypeError):
            _ = v.rotate_deg(scalar)
        if scalar is not None:
            with pytest.raises(TypeError):
                _ = v.replace(x=scalar)


def test_inplace_operations_do_not_mutate_vec3_inplace():
    v = Vec3(2, 3)
    v_check = v
    v += Vec3(7, 7)
    assert v_check is not v, "__iadd__ should not operate inplace"

    v_check = v
    v -= Vec3(7, 7)
    assert v_check is not v, "__isub__ should not operate inplace"

    v_check = v
    v *= 1
    assert v_check is not v, "__imul__ should not operate inplace"

    v_check = v
    v /= 1
    assert v_check is not v, "__itruediv__ should not operate inplace"


def test_dot_product(vec3):
    v1 = vec3(2, 7, 1)
    v2 = vec3(3, 9, 8)
    assert math.isclose(v1.dot(v2), 77)


def test_angle_deg(vec3):
    assert math.isclose(vec3(0, 1).angle_deg, 90)
    assert math.isclose(vec3(0, -1).angle_deg, -90)
    assert math.isclose(vec3(1, 1).angle_deg, 45)
    assert math.isclose(vec3(-1, 1).angle_deg, 135)


def test_angle_between(vec3):
    v1 = vec3(0, 1)
    v2 = vec3(1, 1)
    angle = v1.angle_between(v2)
    assert math.isclose(angle, math.pi / 4)
    # reverse order, same result
    angle = v2.angle_between(v1)
    assert math.isclose(angle, math.pi / 4)
    angle = v1.angle_between(vec3(0, -1))
    assert math.isclose(angle, math.pi)


@pytest.mark.parametrize(
    "v1, v2",
    [
        [(1, 0), (0, 0)],
        [(0, 0), (1, 0)],
        [(0, 0), (0, 0)],
    ],
)
def test_angle_between_null_vector(vec3, v1, v2):
    with pytest.raises(ZeroDivisionError):
        vec3(v1).angle_between(vec3(v2))


def test_angle_about(vec3):
    extrusion = vec3(0, 0, 1)
    a = vec3(1, 0, 0)
    b = vec3(1, 1, 0)
    assert math.isclose(a.angle_between(b), math.pi / 4)
    assert math.isclose(extrusion.angle_about(a, b), math.pi / 4)

    extrusion = vec3(0, 0, -1)
    assert math.isclose(a.angle_between(b), math.pi / 4)
    assert math.isclose(extrusion.angle_about(a, b), -math.pi / 4 % math.tau)

    extrusion = vec3(0, 0, 1)
    a = vec3(1, 1, 0)
    b = vec3(1, 1, 0)
    assert math.isclose(a.angle_between(b), 0, abs_tol=1e-5)
    assert math.isclose(extrusion.angle_about(a, b), 0)

    extrusion = vec3(0, 1, 0)
    a = vec3(1, 1, 0)
    b = vec3(0, 1, -1)
    assert math.isclose(a.angle_between(b), math.pi / 3, abs_tol=1e-5)
    c = a.cross(b)
    assert math.isclose(a.angle_between(b), c.angle_about(a, b))
    assert math.isclose(extrusion.angle_about(a, b), math.pi / 2)


def test_angle_about_parallel_base_raises(vec3):
    with pytest.raises(ZeroDivisionError):
        vec3(0, 0, 1).angle_about((0, 0, 1), (1, 0, 0))


def test_cross_product(vec3):
    v1 = vec3(2, 7, 9)
    v2 = vec3(3, 9, 1)
    assert v1.cross(v2) == vec3(-74, 25, -3)


def test_rot_z(vec3):
    assert vec3(2, 2, 7).rotate_deg(90).isclose(vec3(-2, 2, 7))


def test_lerp(vec3):
    v1 = vec3(1, 1, 1)
    v2 = vec3(4, 4, 4)
    assert v1.lerp(v2, 0.5) == vec3(2.5, 2.5, 2.5)
    assert v1.lerp(v2, 0) == vec3(1, 1, 1)
    assert v1.lerp(v2, 1) == vec3(4, 4, 4)


def test_replace(vec3):
    v = vec3(1, 2, 3)
    assert v.replace(x=7.0) == vec3(7, 2, 3)
    assert v.replace(y=7.0) == vec3(1, 7, 3)
    assert v.replace(z=7.0) == vec3(1, 2, 7)
    assert v.replace(x=7.0, z=7.0) == vec3(7, 2, 7)
    assert v.replace(x=7, y=8, z=9) == vec3(7, 8, 9)


def test_project(vec3):
    v = vec3(10, 0, 0)
    assert v.project((5, 0, 0)) == vec3(5, 0, 0)
    assert v.project((5, 5, 0)) == vec3(5, 0, 0)
    assert v.project((5, 5, 5)) == vec3(5, 0, 0)

    v = vec3(10, 10, 0)
    assert v.project((10, 0, 0)).isclose((5, 5, 0))


def test_vec3_sum(vec3):
    assert vec3.sum([]).is_null is True
    assert vec3.sum([vec3(1, 1, 1)]) == vec3(1, 1, 1)
    assert vec3.sum([vec3(1, 1, 1), (2, 2, 2)]) == vec3(3, 3, 3)


def test_picklable(vec3):
    for v in [vec3(), vec3((1, 2.5, 3)), vec3(1, 2.5, 3)]:
        for protocol in range(pickle.HIGHEST_PROTOCOL + 1):
            pickled_v = pickle.loads(pickle.dumps(v, protocol=protocol))
            assert v == pickled_v
            assert type(v) is type(pickled_v)


def test_subclass_operations_return_base_class(vec3):
    class MyVec(vec3):
        pass

    v = MyVec(1, 2, 3)
    assert isinstance(v, MyVec)
    assert type(v + vec3(1, 1, 1)) is vec3
    assert type(v - vec3(1, 1, 1)) is vec3
    assert type(-v) is vec3
    assert type(v.normalize()) is vec3
    assert type(v.xy) is vec3
    assert type(v.orthogonal()) is vec3
    assert type(v.round()) is vec3
    assert type(v.replace(x=1)) is vec3
    assert type(v.rotate(0.5)) is vec3
    assert type(vec3.from_angle(0)) is vec3
    assert type(vec3.list([(1, 2, 3)])[0]) is vec3
    assert type(pickle.loads(pickle.dumps(v))) is vec3


def test_is_equal(vec3):
    v1 = 1.23456789
    assert vec3(v1, v1, v1) == vec3(v1, v1, v1)
    assert vec3(v1, v1, 0) == vec3(v1, v1)
    assert vec3(v1, v1, v1).xyz == (v1, v1, v1)


def test_is_not_equal(vec3):
    v1 = 1.23456789
    v2 = 1.234567891
    assert vec3(v1, v1, v1) != vec3(v2, v2, v2)
    assert vec3(v1, v1, 0) != vec3(v2, v2)
    assert vec3(v1, v1, 1) != vec3(v1, v1)


@pytest.mark.parametrize(
    "a,b,rel_tol",
    [
        # maximum relative tolerance to be close
        (1.000001, 1.0000019, 1e-6),
        (10.000001, 10.0000019, 1e-7),
        (100.000001, 100.0000019, 1e-8),
        (1000.000001, 1000.0000019, 1e-9),
        (10000.000001, 10000.0000019, 1e-10),
        (100000.000001, 100000.0000019, 1e-11),
        (1000000.000001, 1000000.0000019, 1e-12),
    ],
)
def test_is_close_relative_tolerance(vec3, a, b, rel_tol):
    va = vec3(a, a, a)
    vb = vec3(b, b, b)
    assert va.isclose(vb, rel_tol=rel_tol)


@pytest.mark.parametrize(
    "a,b,rel_tol",
    [
        (1.000001, 1.0000019, 1e-7),
        (10.000001, 10.0000019, 1e-8),
        (100.000001, 100.0000019, 1e-9),
        (1000.000001, 1000.0000019, 1e-10),
        (10000.000001, 10000.0000019, 1e-11),
        (100000.000001, 100000.0000019, 1e-12),
        (1000000.000001, 1000000.0000019, 1e-13),
    ],
)
def test_is_not_close_relative_tolerance(vec3, a, b, rel_tol):
    va = vec3(a, a, a)
    vb = vec3(b, b, b)
    assert not va.isclose(vb, rel_tol=rel_tol)


@pytest.mark.parametrize(
    "a,b",
    [
        # default relative tolerance is 1e-9
        (10.00000001, 10.000000019),  # 1e-8
        (100.0000001, 100.00000019),  # 1e-7
        (1000.000001, 1000.0000019),  # 1e-6
        (10000.00001, 10000.000019),  # 1e-5
        (100000.0001, 100000.00019),  # 1e-4
    ],
)
def test_is_close_for_fixed_relative_tolerance(vec3, a, b):
    va = vec3(a, a, a)
    vb = vec3(b, b, b)
    assert va.isclose(vb, rel_tol=1e-9)


VALUES = [
    (10.000001, 10.0000019),
    (100.000001, 100.0000019),
    (1000.000001, 1000.0000019),
    (10000.000001, 10000.0000019),
    (100000.000001, 100000.0000019),
    (1000000.000001, 1000000.0000019),
]


@pytest.mark.parametrize("a,b", VALUES)
def test_is_close_absolute_tolerance(vec3, a, b):
    va = vec3(a, a, a)
    vb = vec3(b, b, b)
    assert va.isclose(vb, rel_tol=0, abs_tol=1e-6)


@pytest.mark.parametrize("a,b", VALUES)
def test_is_not_close_absolute_tolerance(vec3, a, b):
    va = vec3(a, a, a)
    vb = vec3(b, b, b)
    assert not va.isclose(vb, rel_tol=0, abs_tol=1e-7)


def test_isclose_negative_tolerance(vec3):
    with pytest.raises(ValueError):
        vec3(1, 0, 0).isclose((2, 0, 0), rel_tol=-1)
    with pytest.raises(ValueError):
        vec3(1, 0, 0).isclose((2, 0, 0), abs_tol=-1)
    with pytest.raises(ValueError):
        vec3(1, 0, 0).isclose((1, 0, 0), rel_tol=-1)


def test_isclose_non_finite_values(vec3):
    inf = float("inf")
    nan = float("nan")
    assert vec3(inf, 0, 0).isclose((inf, 0, 0)) is True
    assert vec3(inf, 0, 0).isclose((-inf, 0, 0)) is False
    assert vec3(nan, 0, 0).isclose((nan, 0, 0)) is False


def test_loosing_floating_point_precision_for_big_values():
    # This values can be represented by a double without loss of precision
    assert not math.isclose(
        1_000_000_000.000001, 1_000_000_000.0000019, rel_tol=0, abs_tol=1e-7
    )

    # multiply by 10 and loose precision in the fractional part,
    # now the values are close enough to be equal:
    assert math.isclose(
        10_000_000_000.000001, 10_000_000_000.0000019, rel_tol=0, abs_tol=1e-7
    )
