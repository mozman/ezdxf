# Copyright (c) 2020, Manfred Moitzi
# License: MIT License
import math

import pytest
from ezdxf.math import rytz_axis_construction, Vec3


def test_exception():
    with pytest.raises(ArithmeticError):
        # null vector
        rytz_axis_construction(Vec3(0, 0, 0), Vec3(0, 3, 0))
    with pytest.raises(ArithmeticError):
        # collinear axes
        rytz_axis_construction(Vec3(5, 0, 0), Vec3(4, 0, 0))
    with pytest.raises(ArithmeticError):
        # collinear 3D axes
        rytz_axis_construction(Vec3(5, 0, 1), Vec3(10, 0, 2))


def test_orthogonal_axes():
    major, minor, ratio = rytz_axis_construction(Vec3(5, 0, 0), Vec3(0, 3, 0))
    assert major.isclose(Vec3(5, 0, 0))
    assert minor.isclose(Vec3(0, 3, 0))
    assert math.isclose(ratio, 0.6)
    assert major.cross(minor).isclose(Vec3(0, 0, 15))

    # The longer axis becomes the major axis and the orientation relative to
    # d1 x d2 is preserved:
    major, minor, ratio = rytz_axis_construction(Vec3(0, 3, 0), Vec3(5, 0, 0))
    assert major.isclose(Vec3(5, 0, 0))
    assert minor.isclose(Vec3(0, -3, 0))
    assert math.isclose(ratio, 0.6)
    assert major.cross(minor).isclose(Vec3(0, 0, -15))


def test_orthogonal_3d_axes():
    major, minor, ratio = rytz_axis_construction(Vec3(0, 0, 4), Vec3(0, 2, 0))
    assert major.isclose(Vec3(0, 0, 4))
    assert minor.isclose(Vec3(0, 2, 0))
    assert math.isclose(ratio, 0.5)
    assert major.cross(minor).isclose(Vec3(-8, 0, 0))


def test_near_orthogonal_axes_are_orthogonal():
    major, minor, ratio = rytz_axis_construction(Vec3(5, 0, 0), Vec3(3e-10, 3, 0))
    assert math.isclose(major.dot(minor), 0.0, abs_tol=1e-15)
    assert major.isclose(Vec3(5, 0, 0))
    assert minor.isclose(Vec3(0, 3, 0))
    assert math.isclose(ratio, 0.6)


def test_scale_invariant():
    for scale in (1e-9, 1e9):
        major, minor, ratio = rytz_axis_construction(
            Vec3(5 * scale, 0, 0), Vec3(0, 3 * scale, 0)
        )
        assert math.isclose(ratio, 0.6)
        assert math.isclose(major.magnitude, 5 * scale)
        assert math.isclose(minor.magnitude, 3 * scale)


def test_simple_case():
    a, b, ratio = rytz_axis_construction(Vec3(3, 0, 0), Vec3(-2, 2, 0))
    assert ratio < 1
    assert math.isclose(a.dot(b), 0.0, abs_tol=1e-12)
    assert a.cross(b).isclose(Vec3(0, 0, 6))


if __name__ == "__main__":
    pytest.main([__file__])
