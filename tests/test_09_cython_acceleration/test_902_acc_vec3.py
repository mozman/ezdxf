#  Copyright (c) 2020-2026, Manfred Moitzi
#  License: MIT License
# Test only basic features of Cython implementation,
# Full testing and compatibility check with Python implementation
# is located in test suite 602.

import pytest
import math
import pickle

cyvec = pytest.importorskip("ezdxf.acc.vector")
Vec3 = cyvec.Vec3


def test_default_constructor():
    v = Vec3()
    assert v.x == 0
    assert v.y == 0
    assert v.z == 0


def test_is_immutable():
    v = Vec3()
    with pytest.raises(AttributeError):
        v.x = 1
    with pytest.raises(AttributeError):
        v.y = 1
    with pytest.raises(AttributeError):
        v.z = 1


def test_init_x_y():
    v = Vec3(1, 2, 3)
    assert v.x == 1
    assert v.y == 2
    assert v.z == 3


def test_init_2_tuple():
    v = Vec3((1, 2))
    assert v.x == 1
    assert v.y == 2
    assert v.z == 0


def test_init_vec2():
    v = Vec3(cyvec.Vec2(1, 2))
    assert v.x == 1
    assert v.y == 2
    assert v.z == 0


def test_init_3_tuple():
    v = Vec3((1, 2, 3))
    assert v.x == 1
    assert v.y == 2
    assert v.z == 3


def test_init_vec3():
    v = Vec3(Vec3(1, 2, 3))
    assert v.x == 1
    assert v.y == 2
    assert v.z == 3


def test_init_type_error():
    with pytest.raises(TypeError):
        Vec3(1)
    with pytest.raises(TypeError):
        Vec3((1,))
    with pytest.raises(TypeError):
        Vec3(())
    with pytest.raises(TypeError):
        Vec3(1, 2, 3, 4)
    with pytest.raises(TypeError):
        Vec3((1, 2, 3, 4))
    with pytest.raises(TypeError):
        Vec3("xyz")
    with pytest.raises(TypeError):
        Vec3("xyz", "abc")
    with pytest.raises(TypeError):
        Vec3(x=1, y=2, z=3)


def test_is_null():
    assert Vec3().is_null is True


def test_is_finite():
    assert Vec3(0, 0, 0).is_finite is True
    assert Vec3(1.5, -2.5, 3.5).is_finite is True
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
        assert Vec3(*coordinates).is_finite is False


def test_non_finite_vec3_construction():
    v = Vec3(math.nan, math.inf, -math.inf)
    assert math.isnan(v.x)
    assert v.y == math.inf
    assert v.z == -math.inf


def test_is_finite_is_read_only():
    v = Vec3(1, 2, 3)
    with pytest.raises(AttributeError):
        v.is_finite = False


def test_bool():
    assert bool(Vec3(1, 0)) is True


def test_compare():
    assert Vec3(1, 2, 3) == Vec3(1, 2, 3)
    assert Vec3(1, 2, 3) == (1, 2, 3)
    assert (1, 2, 3) == Vec3(1, 2, 3)
    assert (1, 2) == Vec3(1, 2)
    assert Vec3(1, 2, 3) != (1, 2.0000000000001, 3)
    assert Vec3(1, 2) != (2, 1)
    assert Vec3(1, 2, 3) != None
    assert not Vec3(1, 2, 3) == None
    assert Vec3(1, 2, 3) != 42
    assert Vec3(1, 2, 3) != Vec3(
        1,
        2.0000000000001,
        3,
    ), "__eq__() should use the full floating point precision"
    assert Vec3(1, 2) != Vec3(2, 1)


def test_is_not_sequence():
    from collections.abc import Sequence

    assert not isinstance(Vec3(1, 2, 3), Sequence)


def test_compare_with_unconvertible_components_returns_false():
    class BadFloat:
        def __float__(self):
            raise ValueError("invalid float conversion")

    v = Vec3(1, 2, 3)
    assert (v == (10**400, 2, 3)) is False
    assert (v == (BadFloat(), 2, 3)) is False


def test_lower_than():
    assert Vec3(1, 2) < Vec3(2, 2)
    assert Vec3(2, 2) > Vec3(1, 2)
    with pytest.raises(TypeError):
        _ = Vec3(1, 2) < (2, 2)


def test_does_not_support_slicing():
    with pytest.raises(TypeError):
        _ = Vec3(2, 1)[:]


def test_does_not_accept_float_indices():
    with pytest.raises(TypeError):
        _ = Vec3(1, 2, 3)[2.9]


def test_isclose_non_finite_values():
    inf = float("inf")
    nan = float("nan")
    assert Vec3(inf, 0, 0).isclose((inf, 0, 0)) is True
    assert Vec3(inf, 0, 0).isclose((-inf, 0, 0)) is False
    assert Vec3(nan, 0, 0).isclose((nan, 0, 0)) is False


def test_isclose_negative_tolerance():
    with pytest.raises(ValueError):
        Vec3(1, 0, 0).isclose((2, 0, 0), rel_tol=-1)
    with pytest.raises(ValueError):
        Vec3(1, 0, 0).isclose((2, 0, 0), abs_tol=-1)


def test_exact_division():
    assert Vec3(7, 3, 1) / 5 == Vec3(7 / 5, 3 / 5, 1 / 5)


def test_decompose():
    assert Vec3.decompose((1, 2)) == (1.0, 2.0, 0.0)
    assert Vec3.decompose(1, 2, 3) == (1.0, 2.0, 3.0)


def test_picklable():
    v = Vec3(1, 2.5, 3.0)
    for protocol in range(pickle.HIGHEST_PROTOCOL + 1):
        pickled_v = pickle.loads(pickle.dumps(v, protocol=protocol))
        assert v == pickled_v
        assert type(v) is type(pickled_v)


if __name__ == "__main__":
    pytest.main([__file__])
