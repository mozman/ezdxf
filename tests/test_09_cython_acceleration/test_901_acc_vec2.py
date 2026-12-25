#  Copyright (c) 2020-2026, Manfred Moitzi
#  License: MIT License
# Test only basic features of Cython implementation,
# Full testing and compatibility check with Python implementation
# is located in test suite 603.

import inspect
import math
import pickle

import pytest

cyvec = pytest.importorskip("ezdxf.acc.vector")
Vec2 = cyvec.Vec2


def test_default_constructor():
    v = Vec2()
    assert v.x == 0
    assert v.y == 0


def test_is_immutable():
    v = Vec2()
    with pytest.raises(AttributeError):
        v.x = 1
    with pytest.raises(AttributeError):
        v.y = 1


def test_init_x_y():
    v = Vec2(1, 2)
    assert v.x == 1
    assert v.y == 2


def test_init_2_tuple():
    v = Vec2((1, 2))
    assert v.x == 1
    assert v.y == 2


def test_init_vec2():
    v = Vec2(Vec2(1, 2))
    assert v.x == 1
    assert v.y == 2


def test_init_3_tuple():
    v = Vec2((1, 2, 3))
    assert v.x == 1
    assert v.y == 2


def test_init_vec3():
    v = Vec2(cyvec.Vec3(1, 2, 3))
    assert v.x == 1
    assert v.y == 2


def test_init_type_error():
    with pytest.raises(TypeError):
        Vec2(1)
    with pytest.raises(TypeError):
        Vec2((1,))
    with pytest.raises(TypeError):
        Vec2(())
    with pytest.raises(TypeError):
        Vec2(1, 2, 3, 4)
    with pytest.raises(TypeError):
        Vec2((1, 2, 3, 4))
    with pytest.raises(TypeError):
        Vec2("xyz")
    with pytest.raises(TypeError):
        Vec2("xyz", "abc")
    with pytest.raises(TypeError):
        Vec2(v=(1, 2))
    with pytest.raises(TypeError):
        Vec2(1, y=2)


def test_compare():
    assert Vec2(1, 2) == Vec2(1, 2)
    assert Vec2(1, 2) == (1, 2)
    assert (1, 2) == Vec2(1, 2)
    assert Vec2(1, 2) != (1, 2.0000000000001)
    assert Vec2(1, 2) != (2, 1)
    assert Vec2(1, 2) != None
    assert not Vec2(1, 2) == None
    assert Vec2(1, 2) != 42
    assert Vec2(1, 2) != Vec2(
        1,
        2.0000000000001,
    ), "__eq__() should use the full floating point precision"
    assert Vec2(1, 2) != Vec2(2, 1)


def test_is_not_sequence():
    from collections.abc import Sequence

    assert not isinstance(Vec2(1, 2), Sequence)


def test_compare_with_unconvertible_components_returns_false():
    class BadFloat:
        def __float__(self):
            raise ValueError("invalid float conversion")

    v = Vec2(1, 2)
    assert (v == (10**400, 2)) is False
    assert (v == (BadFloat(), 2)) is False


def test_lower_than():
    assert Vec2(1, 2) < Vec2(2, 2)
    assert Vec2(2, 2) > Vec2(1, 2)
    with pytest.raises(TypeError):
        _ = Vec2(1, 2) < (2, 2)


def test_is_null():
    assert Vec2().is_null is True


def test_is_finite():
    assert Vec2(0, 0).is_finite is True
    assert Vec2(1.5, -2.5).is_finite is True
    for coordinates in (
        (math.nan, 2.0),
        (1.0, math.nan),
        (math.inf, 2.0),
        (1.0, math.inf),
        (-math.inf, 2.0),
        (1.0, -math.inf),
    ):
        assert Vec2(*coordinates).is_finite is False


def test_non_finite_vec2_construction():
    v = Vec2(math.nan, -math.inf)
    assert math.isnan(v.x)
    assert v.y == -math.inf


def test_is_finite_is_read_only():
    v = Vec2(1, 2)
    with pytest.raises(AttributeError):
        v.is_finite = False


def test_bool():
    assert bool(Vec2()) is False


def test_does_not_support_slicing():
    with pytest.raises(TypeError):
        _ = Vec2(2, 1)[:]


def test_does_not_accept_float_indices():
    with pytest.raises(TypeError):
        _ = Vec2(1, 5)[1.5]


def test_isclose_non_finite_values():
    inf = float("inf")
    nan = float("nan")
    assert Vec2(inf, 0).isclose((inf, 0)) is True
    assert Vec2(inf, 0).isclose((-inf, 0)) is False
    assert Vec2(nan, 0).isclose((nan, 0)) is False


def test_isclose_defaults_match_python_constants():
    from ezdxf.math import ABS_TOL, REL_TOL

    for cls in (cyvec.Vec2, cyvec.Vec3):
        signature = inspect.signature(cls.isclose)
        assert signature.parameters["rel_tol"].default == REL_TOL
        assert signature.parameters["abs_tol"].default == ABS_TOL


def test_isclose_negative_tolerance():
    with pytest.raises(ValueError):
        Vec2(1, 0).isclose((2, 0), rel_tol=-1)
    with pytest.raises(ValueError):
        Vec2(1, 0).isclose((2, 0), abs_tol=-1)


def test_exact_division():
    assert Vec2(7, 3) / 5 == Vec2(7 / 5, 3 / 5)


def test_picklable():
    v = Vec2(1, 2.5)
    for protocol in range(pickle.HIGHEST_PROTOCOL + 1):
        pickled_v = pickle.loads(pickle.dumps(v, protocol=protocol))
        assert v == pickled_v
        assert type(v) is type(pickled_v)


@pytest.mark.parametrize(
    "angle", [90, -90, 600, -600, 0.0, 360.0, -360.0, 720.0, -720.0]
)
def test_normalize_deg_angle(angle):
    assert cyvec._normalize_deg_angle(angle) == angle % 360.0


@pytest.mark.parametrize(
    "angle",
    [
        3.0,
        -3.0,
        10.0,
        -10.0,
        0.0,
        math.tau,
        -math.tau,
        2 * math.tau,
        -2 * math.tau,
    ],
)
def test_normalize_rad_angle(angle):
    assert cyvec._normalize_rad_angle(angle) == angle % math.tau


if __name__ == "__main__":
    pytest.main([__file__])
