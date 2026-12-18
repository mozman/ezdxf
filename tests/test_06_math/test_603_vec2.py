# Copyright (c) 2019-2026, Manfred Moitzi
# License: MIT License
from decimal import Decimal
from fractions import Fraction
import copy
import math
import pickle

import pytest

# Import from 'ezdxf.math._vector' to test Python implementation
from ezdxf.math._vector import Vec2, Vec3
from ezdxf.acc import USE_C_EXT

all_vec_classes = [Vec2, Vec3]
vec2_only = [Vec2]
vec3_only = [Vec3]

if USE_C_EXT:
    from ezdxf.acc.vector import Vec2 as CVec2
    from ezdxf.acc.vector import Vec3 as CVec3

    all_vec_classes.extend([CVec2, CVec3])
    vec2_only.append(CVec2)
    vec3_only.append(CVec3)


# Vec2 is a sub set of Vec3, Vec3 can do everything Vec2 can do, but not every
# operation has the same result for 2D and 3D.
@pytest.fixture(params=all_vec_classes)
def vcls(request):
    return request.param


@pytest.fixture(params=vec2_only)
def vec2(request):
    return request.param


@pytest.fixture(params=vec3_only)
def vec3(request):
    return request.param


def _scaled_hypot2(x, y):
    m = max(abs(x), abs(y))
    if m == 0.0:
        return 0.0
    x /= m
    y /= m
    return m * math.sqrt(x * x + y * y)


def test_init_tuple(vcls):
    v = vcls((2, 3))
    assert v.x == 2
    assert v.y == 3
    v = vcls((2, 3, 4))
    assert v.x == 2
    assert v.y == 3
    if len(v) == 3:
        assert v.z == 4


def test_empty_init(vcls):
    v = vcls()
    assert v.x == 0.0
    assert v.y == 0.0


def test_init_vec2(vcls):
    v = Vec2(vcls(2, 3))
    assert v.x == 2
    assert v.y == 3


def test_compatible_to_vector(vec2):
    v3cls = CVec3 if USE_C_EXT and vec2 is CVec2 else Vec3
    v = v3cls(Vec2(1, 2))
    assert v.xyz == (1, 2, 0)
    v = vec2(v3cls(1, 2, 3))
    assert v.x == 1
    assert v.y == 2


def test_vec2_constructor_contract(vec2):
    assert tuple(vec2()) == (0.0, 0.0)
    assert tuple(vec2((1, 2))) == (1.0, 2.0)
    assert tuple(vec2((1, 2, 3))) == (1.0, 2.0)
    assert tuple(vec2(1, 2)) == (1.0, 2.0)
    assert tuple(vec2(1, 2, 3)) == (1.0, 2.0)
    assert tuple(vec2(1, 2, "ignored")) == (1.0, 2.0)
    assert tuple(vec2((1, 2, "ignored"))) == (1.0, 2.0)
    assert tuple(vec2(Decimal("1"), Fraction(3, 2))) == (1.0, 1.5)
    assert tuple(vec2(True, False)) == (1.0, 0.0)
    with pytest.raises(TypeError):
        vec2(1)
    with pytest.raises(TypeError):
        vec2((1,))
    with pytest.raises(TypeError):
        vec2(())
    with pytest.raises(TypeError):
        vec2(1, 2, 3, 4)
    with pytest.raises(TypeError):
        vec2((1, 2, 3, 4))
    with pytest.raises(TypeError):
        vec2(vec2(1, 2), 99)
    with pytest.raises(TypeError):
        vec2(v=(1, 2))
    with pytest.raises(TypeError):
        vec2(1, y=2)
    with pytest.raises(TypeError):
        vec2(1, "2")
    with pytest.raises(TypeError):
        vec2(1, b"2")
    with pytest.raises(TypeError):
        vec2("xyz")
    with pytest.raises(TypeError):
        vec2(b"12")

    class Point:
        x = 1
        y = 2

    with pytest.raises(TypeError):
        vec2(Point())


def test_vec2_immutable(vec2):
    v = vec2(1, 2)
    with pytest.raises(AttributeError):
        v.x = 99
    with pytest.raises(AttributeError):
        v.y = 99


def test_vec3(vcls):
    v = vcls(1, 2)
    if vcls in vec2_only:
        assert len(v) == 2
        v3 = v.vec3
        assert len(v3) == 3
        assert v3.xyz == (1, 2, 0)
    else:
        assert len(v) == 3


def test_round(vcls):
    v = vcls(1.123, 2.123)
    v2 = v.round(1)
    assert v2 == vcls(1.1, 2.1)


def test_from_angle(vcls):
    angle = math.radians(50)
    length = 3.0
    assert vcls.from_angle(angle, length) == vcls(
        (math.cos(angle) * length, math.sin(angle) * length)
    )
    assert vcls.from_deg_angle(50, length).isclose(vcls.from_angle(angle, length))


def test_vec2_as_tuple(vec2):
    v = vec2(1, 2)
    assert v[0] == 1
    assert v[1] == 2

    with pytest.raises(IndexError):
        _ = v[2]
    # negative indices not supported
    with pytest.raises(IndexError):
        _ = v[-1]
    with pytest.raises(TypeError):
        _ = v[1.0]
    with pytest.raises(TypeError):
        _ = v[:]


def test_iter(vcls):
    assert sum(vcls(1, 2)) == 3


def test_deep_copy(vec2):
    v = vec2(1, 2)
    l1 = [v, v, v]
    l2 = copy.copy(l1)
    assert l2[0] is l2[1]
    assert l2[1] is l2[2]
    assert l2[0] is v
    assert v.copy() is v
    assert copy.copy(v) is v
    assert copy.deepcopy(v) is v

    # Vec2 and Vec3 are immutable and do not create copies of themselves!
    l3 = copy.deepcopy(l1)
    assert l3[0] is l3[1]
    assert l3[1] is l3[2]
    assert l3[0] is v


def test_vec2_equality_and_hash(vec2):
    v = vec2(1, 2)
    v3cls = CVec3 if USE_C_EXT and vec2 is CVec2 else Vec3
    other = v3cls(1, 2, 0)
    assert v == vec2(1, 2)
    assert v == (1, 2)
    assert (1, 2) == v
    assert v == (1, 2, 3)
    assert v == [1, 2]
    assert v != (1, 3)
    assert v != None
    assert not v == None
    assert v != 42
    assert not v == 42
    assert v == other
    assert other == v
    assert hash(v) == hash(vec2(1, 2))
    assert len({v, vec2(1, 2)}) == 1
    d = {v: "value"}
    assert d[vec2(1, 2)] == "value"
    with pytest.raises(TypeError):
        _ = v < (2, 2)


def test_vec2_compare_with_mappings_returns_false(vec2):
    v = vec2(1, 2)
    for mapping in (
        {"a": 1, "b": 2},
        {0: 1, 1: 2},
        {0: 1, 1: 2, 2: 3},
    ):
        assert (v == mapping) is False
        assert (mapping == v) is False


class _BadFloat:
    def __float__(self):
        raise ValueError("invalid float conversion")


@pytest.mark.parametrize(
    "other",
    [
        (10**400, 2),
        (1, 10**400),
        (_BadFloat(), 2),
        (1, _BadFloat()),
    ],
)
def test_equality_with_unconvertible_components_returns_false(vcls, other):
    v = vcls(1, 2)
    assert (v == other) is False
    assert (other == v) is False


def test_vectors_are_not_virtual_sequence_subclasses(vcls):
    from collections.abc import Sequence

    assert not issubclass(vcls, Sequence)
    assert not isinstance(vcls(1, 2), Sequence)


def test_geo_helper_rejects_vectors_as_coordinate_sequence(vcls):
    from ezdxf.addons.geo import _is_coordinate_sequence

    with pytest.raises(ValueError):
        _is_coordinate_sequence(vcls(1, 2))


@pytest.mark.parametrize("z, equal", [(0.0, True), (5.0, False)])
def test_vec2_vec3_equality_is_symmetric(vec2, z, equal):
    v2 = vec2(1, 2)
    v3cls = CVec3 if USE_C_EXT and vec2 is CVec2 else Vec3
    v3 = v3cls(1, 2, z)
    assert (v2 == v3) is equal
    assert (v3 == v2) is equal


@pytest.mark.skipif(not USE_C_EXT, reason="Cython extension not available")
def test_mixed_implementation_equality():
    assert Vec2(1, 2) == CVec2(1, 2)
    assert CVec2(1, 2) == Vec2(1, 2)
    assert Vec3(1, 2, 3) == CVec3(1, 2, 3)
    assert CVec3(1, 2, 3) == Vec3(1, 2, 3)
    assert Vec2(1, 2) == CVec3(1, 2, 0)
    assert CVec3(1, 2, 0) == Vec2(1, 2)
    assert Vec2(1, 2) != CVec3(1, 2, 5)
    assert CVec3(1, 2, 5) != Vec2(1, 2)
    assert CVec2(1, 2) == Vec3(1, 2, 0)
    assert Vec3(1, 2, 0) == CVec2(1, 2)
    assert CVec2(1, 2) != Vec3(1, 2, 5)
    assert Vec3(1, 2, 5) != CVec2(1, 2)


@pytest.mark.skipif(not USE_C_EXT, reason="Cython extension not available")
def test_failed_cross_implementation_lookup_is_not_cached():
    import subprocess
    import sys

    script = """
import sys

from ezdxf.acc.vector import Vec2 as CVec2
from ezdxf.acc.vector import Vec3 as CVec3
from ezdxf.math._vector import Vec2 as PyVec2
from ezdxf.math._vector import Vec3 as PyVec3


class Blocker:
    def __init__(self, blocked_name):
        self.blocked_name = blocked_name

    def find_spec(self, fullname, path=None, target=None):
        if fullname == self.blocked_name:
            raise ImportError(f"blocked {fullname} for test")
        return None


def check_retry(blocked_name, left, right):
    saved = sys.modules.pop(blocked_name)
    blocker = Blocker(blocked_name)
    sys.meta_path.insert(0, blocker)
    try:
        assert left.__eq__(right) is NotImplemented
    finally:
        sys.meta_path.remove(blocker)
        sys.modules[blocked_name] = saved
    assert left.__eq__(right) is True


check_retry("ezdxf.math._vector", CVec2(1, 2), PyVec3(1, 2, 0))
check_retry("ezdxf.acc.vector", PyVec2(1, 2), CVec3(1, 2, 0))
"""
    result = subprocess.run(
        [sys.executable, "-c", script],
        capture_output=True,
        check=False,
        text=True,
    )
    assert result.returncode == 0, result.stderr


def test_get_angle(vcls):
    v = vcls(3, 3)
    assert math.isclose(v.angle_deg, 45)
    assert math.isclose(v.angle, math.radians(45))


def test_compare_vectors(vcls):
    v1 = vcls(1, 2)
    assert v1 == v1

    v2 = vcls(2, 3)
    assert v2 > v1
    assert v1 < v2


def test_is_close(vcls):
    v1 = vcls(421846.9857097387, -36908.41493252139)
    v2 = vcls(421846.9857097387, -36908.41493252141)
    assert v1.isclose(v2) is True


def test_isclose_negative_tolerance(vcls):
    with pytest.raises(ValueError):
        vcls(1, 0).isclose((2, 0), rel_tol=-1)
    with pytest.raises(ValueError):
        vcls(1, 0).isclose((2, 0), abs_tol=-1)


def test_isclose_non_finite_values(vcls):
    inf = float("inf")
    nan = float("nan")
    assert vcls(inf, 0).isclose((inf, 0)) is True
    assert vcls(inf, 0).isclose((-inf, 0)) is False
    assert vcls(nan, 0).isclose((nan, 0)) is False


def test_is_null(vcls):
    v = vcls(0, 0)
    assert v.is_null is True

    v1 = vcls(23.56678, 56678.56778) * (1.0 / 14.5667)
    v2 = vcls(23.56678, 56678.56778) / 14.5667
    assert (v2 - v1).is_null


def test_is_not_null_default_abs_tol(vcls):
    assert vcls(1e-11, 0).is_null is False


def test_is_null_default_abs_tol(vcls):
    assert vcls(1e-12, 0).is_null is True


def test_bool(vcls):
    v = vcls((0, 0))
    assert bool(v) is False

    v1 = vcls(23.56678, 56678.56778) * (1.0 / 14.5667)
    v2 = vcls(23.56678, 56678.56778) / 14.5667
    result = v2 - v1
    assert bool(result) is False
    # current rel_tol=1e-9
    assert not vcls(1e-8, 0).is_null


def test_bool_uses_the_is_null_tolerance(vcls):
    assert bool(vcls(1e-12, 0)) is False
    assert bool(vcls(1e-11, 0)) is True


def test_magnitude(vcls):
    v = vcls(3, 4)
    assert math.isclose(abs(v), 5)
    assert math.isclose(v.magnitude, 5)


def test_magnitude_exact_formula(vec2):
    for x, y in [
        (3.0, 4.0),
        (-886897.2645463826, -830256.0096821567),
        (0.1, 0.2),
    ]:
        v = vec2(x, y)
        assert v.magnitude == _scaled_hypot2(x, y)


def test_magnitude_extreme_scale(vec2):
    assert math.isclose(
        vec2(1e200, 1e200).magnitude,
        math.sqrt(2) * 1e200,
        rel_tol=1e-9,
    )
    assert math.isclose(
        vec2(1e-300, 1e-300).magnitude,
        math.sqrt(2) * 1e-300,
        rel_tol=1e-9,
        abs_tol=0.0,
    )


def test_normalize_extreme_scale(vec2):
    expected = vec2(1, 1).normalize()
    assert vec2(1e200, 1e200).normalize().isclose(expected)
    assert vec2(1e-300, 1e-300).normalize().isclose(expected)
    huge = vec2(1.5e308, 1.5e308)
    assert math.isinf(huge.magnitude)
    v = huge.normalize()
    assert v.isclose(expected)
    assert not v.is_null


def test_rotate_extreme_scale(vec2):
    v = vec2(1e200, 1e200).rotate(0.5)
    assert math.isclose(v.magnitude, math.sqrt(2) * 1e200, rel_tol=1e-9)
    tiny = vec2(1e-300, 0).rotate(0.5)
    assert tiny.x != 0.0
    assert math.isclose(tiny.x, math.cos(0.5) * 1e-300, rel_tol=1e-9, abs_tol=0.0)


def test_normalize(vcls):
    v = vcls(2, 0)
    assert v.normalize() == vcls(1, 0)


def test_normalize_to_length(vcls):
    v = vcls(2, 0)
    assert v.normalize(4) == vcls(4, 0)


def test_orthogonal_ccw(vcls):
    v = vcls(3, 4)
    assert v.orthogonal() == vcls(-4, 3)


def test_orthogonal_cw(vcls):
    v = vcls(3, 4)
    assert v.orthogonal(False) == vcls(4, -3)


def test_negative(vcls):
    v = vcls(2, 3)
    assert -v == vcls(-2, -3)


def test_add_vector(vcls):
    assert vcls(2, 3) + vcls(7, 7) == vcls(9, 10)


def test_add_vec3(vec2):
    assert vec2(2, 3) + Vec3(7, 7) == vec2(9, 10)


def test_iadd_vector(vec2):
    v = vec2(2, 3)
    v += vec2(7, 7)
    assert v == vec2(9, 10)


def test_inplace_operations_do_not_mutate_vec2_inplace(vec2):
    v = vec2(2, 3)
    v_check = v
    v += vec2(7, 7)
    assert v_check is not v, "__iadd__ should not operate inplace"

    v_check = v
    v -= vec2(7, 7)
    assert v_check is not v, "__isub__ should not operate inplace"

    v_check = v
    v *= 1
    assert v_check is not v, "__imul__ should not operate inplace"

    v_check = v
    v /= 1
    assert v_check is not v, "__itruediv__ should not operate inplace"


def test_add_scalar_type_erorr(vcls):
    with pytest.raises(TypeError):
        vcls(1, 1) + 1


def test_iadd_scalar_type_error(vcls):
    v = vcls(2, 3)
    with pytest.raises(TypeError):
        v += 1


def test_radd_scalar_type_error(vcls):
    with pytest.raises(TypeError):
        1 + vcls(1, 1)


def test_radd_tuple_type_error(vec2):
    with pytest.raises(TypeError):
        (1, 1) + vec2(1, 1)


def test_sub_vector(vcls):
    assert vcls(2, 3) - vcls(7, 7) == vcls(-5, -4)


def test_isub_vector(vec2):
    v = vec2(2, 3)
    v -= vec2(7, 7)
    assert v == vec2(-5, -4)


def test_sub_vec3(vec2):
    assert vec2(2, 3) - Vec3(7, 7) == vec2(-5, -4)


def test_sub_scalar_type_error(vcls):
    with pytest.raises(TypeError):
        vcls(1, 1) - 1


def test_isub_scalar_type_erorr(vcls):
    v = vcls(2, 3)
    with pytest.raises(TypeError):
        v -= 1


def test_rsub_tuple(vec2):
    with pytest.raises(TypeError):
        (2, 3) - vec2(7, 7)


def test_rsub_scalar_type_error(vcls):
    with pytest.raises(TypeError):
        1 - vcls(1, 1)


def test_mul_scalar(vcls):
    v = vcls(2, 3)
    assert v * 2 == vcls(4, 6)


def test_mul_vector_type_error(vcls):
    with pytest.raises(TypeError):
        vcls(2, 3) * vcls(2, 3)


def test_imul_scalar(vcls):
    v = vcls(2, 3)
    v *= 2
    assert v == vcls(4, 6)


def test_rmul_scalar(vcls):
    assert 2 * vcls(2, 3) == vcls(4, 6)


def test_mul_tuple_type_error(vcls):
    with pytest.raises(TypeError):
        vcls(2, 3) * (2, 2)


def test_rmul_tuple_type_error(vcls):
    with pytest.raises(TypeError):
        (2, 2) * vcls(2, 3)


def test_imul_tuple_type_error(vcls):
    v = vcls(2, 3)
    with pytest.raises(TypeError):
        v *= (2, 2)


def test_div_scalar(vcls):
    v = vcls(2, 3)
    assert v / 2 == vcls(1, 1.5)
    with pytest.raises(ZeroDivisionError):
        _ = v / 0


def test_exact_division(vec2):
    assert vec2(7, 3) / 5 == vec2(7 / 5, 3 / 5)


def test_idiv_scalar(vcls):
    v = vcls(2, 3)
    v /= 2
    assert v == vcls(1, 1.5)


def test_vec2_scalar_coercion_accepted(vec2):
    v = vec2(1, 2)
    for scalar in [2, 2.0, Decimal("2"), Fraction(2, 1), True]:
        f = float(scalar)
        assert tuple(v * scalar) == (f, 2 * f)
        assert tuple(scalar * v) == (f, 2 * f)
        assert tuple(v / scalar) == (1 / f, 2 / f)
        assert tuple(v.lerp(vec2(2, 3), scalar)) == (1 + f, 2 + f)
        assert vec2.from_angle(scalar, scalar).isclose(vec2.from_angle(f, f))
        assert vec2.from_deg_angle(scalar, scalar).isclose(vec2.from_deg_angle(f, f))
        assert v.rotate(scalar).isclose(v.rotate(f))
        assert v.rotate_deg(scalar).isclose(v.rotate_deg(f))
        assert v.normalize(scalar).isclose(vec2(1, 2).normalize(f))


def test_vec2_scalar_coercion_rejected(vec2):
    v = vec2(1, 2)
    for scalar in ["2", b"2", bytearray(b"2"), (2,), None, v]:
        with pytest.raises(TypeError):
            _ = v * scalar
        with pytest.raises(TypeError):
            _ = scalar * v
        with pytest.raises(TypeError):
            _ = v / scalar
        with pytest.raises(TypeError):
            _ = v.lerp(vec2(2, 3), scalar)
        with pytest.raises(TypeError):
            _ = v.normalize(scalar)
        with pytest.raises(TypeError):
            _ = vec2.from_angle(scalar)
        with pytest.raises(TypeError):
            _ = vec2.from_deg_angle(scalar)
        with pytest.raises(TypeError):
            _ = v.rotate(scalar)
        with pytest.raises(TypeError):
            _ = v.rotate_deg(scalar)


def test_vec2_operand_matrix(vec2):
    v = vec2(1, 2)
    assert v + (3, 4) == vec2(4, 6)
    assert v + [3, 4] == vec2(4, 6)
    assert v + Vec3(3, 4, 5) == vec2(4, 6)
    assert v - (1, 1) == vec2(0, 1)
    assert v - [1, 1] == vec2(0, 1)
    assert v - Vec3(1, 1, 5) == vec2(0, 1)
    assert v.dot((3, 4)) == 11.0
    assert v.dot([3, 4]) == 11.0
    assert v.dot(Vec3(3, 4, 5)) == 11.0
    assert v.det((3, 4)) == -2.0
    assert v.distance((3, 4)) == math.sqrt(8)
    assert v.lerp((3, 4)) == vec2(2, 3)
    assert v.project((3, 4)).isclose(vec2(2.2, 4.4))
    assert math.isclose(v.angle_between((1, 0)), math.acos(1 / math.sqrt(5)))


def test_vec2_sum_accepts_sequences(vec2):
    assert vec2.sum([]).is_null is True
    assert vec2.sum([vec2(1, 1)]) == vec2(1, 1)
    assert vec2.sum([(1, 1), (2, 2)]) == vec2(3, 3)
    assert vec2.sum([Vec3(1, 2, 3)]) == vec2(1, 2)


def test_vec3_sum_with_vec2(vec3):
    assert vec3.sum([Vec2(1, 2)]) == vec3(1, 2, 0)


def test_dot_product(vcls):
    v1 = vcls(2, 7)
    v2 = vcls(3, 9)
    assert math.isclose(v1.dot(v2), 69)


def test_angle_deg(vcls):
    assert math.isclose(vcls((0, 1)).angle_deg, 90)
    assert math.isclose(vcls((0, -1)).angle_deg, -90)
    assert math.isclose(vcls((1, 1)).angle_deg, 45)
    assert math.isclose(vcls((-1, 1)).angle_deg, 135)


def test_angle_between(vcls):
    v1 = vcls(0, 1)
    v2 = vcls(1, 1)
    angle = v1.angle_between(v2)
    assert math.isclose(angle, math.pi / 4)
    # reverse order, same result
    angle = v2.angle_between(v1)
    assert math.isclose(angle, math.pi / 4)


@pytest.mark.parametrize(
    "v1, v2",
    [
        [(1, 0), (0, 0)],
        [(0, 0), (1, 0)],
        [(0, 0), (0, 0)],
    ],
)
def test_angle_between_null_vector(vcls, v1, v2):
    with pytest.raises(ZeroDivisionError):
        vcls(v1).angle_between(vcls(v2))


@pytest.mark.parametrize("value", [float("nan"), float("inf"), float("-inf")])
def test_angle_between_non_finite_values(vcls, value):
    assert math.isnan(vcls(value, 0).angle_between(vcls(1, 0)))
    assert math.isnan(vcls(1, 0).angle_between(vcls(value, 0)))


def test_angle_between_outside_domain(vec3):
    v1 = vec3(721.046967113573, 721.0469671135688, 0.0)
    v2 = vec3(-721.0469671135725, -721.0469671135688, 0.0)
    angle = v1.angle_between(v2)
    assert math.isclose(angle, math.pi)
    # reverse order, same result
    angle = v2.angle_between(v1)
    assert math.isclose(angle, math.pi)


def test_rotate(vcls):
    assert vcls(2, 2).rotate_deg(90).isclose(vcls(-2, 2))


def test_lerp(vcls):
    v1 = vcls(1, 1)
    v2 = vcls(4, 4)
    assert v1.lerp(v2, 0.5) == vcls(2.5, 2.5)
    assert v1.lerp(v2, 0) == vcls(1, 1)
    assert v1.lerp(v2, 1) == vcls(4, 4)


def test_project(vcls):
    v = vcls(10, 0)
    assert v.project(vcls(5, 0)) == vcls(5, 0)
    assert v.project(vcls(5, 5)) == vcls(5, 0)
    assert v.project(vcls(5, 5)) == vcls(5, 0)

    v = vcls(10, 10)
    assert v.project(vcls(10, 0)).isclose(vcls(5, 5))


def test_det(vec2):
    assert vec2(1, 0).det(vec2(0, 1)) == 1
    assert vec2(0, 1).det(vec2(1, 0)) == -1


def test_sum(vcls):
    assert vcls.sum([]).is_null is True
    assert vcls.sum([vcls(1, 1)]) == vcls(1, 1)
    assert vcls.sum([vcls(1, 1), vcls(2, 2)]) == vcls(3, 3)
    assert vcls.sum([(1, 1), (2, 2)]) == vcls(3, 3)


def test_picklable(vec2):
    for v in [vec2((1, 2.5)), vec2(1, 2.5)]:
        for protocol in range(pickle.HIGHEST_PROTOCOL + 1):
            pickled_v = pickle.loads(pickle.dumps(v, protocol=protocol))
            assert v == pickled_v
            assert type(v) is type(pickled_v)


def test_vec2_subclass_operations_return_base_class(vec2):
    class MyVec(vec2):
        pass

    v = MyVec(1, 2)
    assert isinstance(v, MyVec)
    assert type(v + vec2(1, 1)) is vec2
    assert type(v - vec2(1, 1)) is vec2
    assert type(v * 2) is vec2
    assert type(v / 2) is vec2
    assert type(-v) is vec2
    assert type(v.normalize()) is vec2
    assert type(v.orthogonal()) is vec2
    assert type(v.round()) is vec2
    assert type(v.rotate(0.5)) is vec2
    assert type(vec2.from_angle(0)) is vec2
    assert type(vec2.list([(1, 2)])[0]) is vec2
    assert type(pickle.loads(pickle.dumps(v))) is vec2
