# Copyright (c) 2018-2020 Manfred Moitzi
# License: MIT License
import math

import pytest

from ezdxf.math import PassTroughUCS, UCS, Vec3, X_AXIS, Y_AXIS, Z_AXIS, Matrix44


def test_u_vectors():
    ucs = PassTroughUCS()

    assert ucs.ux == X_AXIS
    assert ucs.uy == Y_AXIS
    assert ucs.uz == Z_AXIS


def test_to_wcs():
    ucs = PassTroughUCS()
    assert ucs.to_wcs((1, 2, 3)) == Vec3(1, 2, 3)
    assert ucs.to_wcs((3, 4, 5)) == Vec3(3, 4, 5)

    ucs2 = UCS()
    assert ucs.to_wcs((1, 2, 3)) == ucs2.to_wcs((1, 2, 3))
    assert ucs.to_wcs((3, 4, 5)) == ucs2.to_wcs((3, 4, 5))


def test_points_to_wcs():
    ucs = PassTroughUCS()
    assert list(ucs.points_to_wcs([(1, 2, 3), (3, 4, 5)])) == [
        Vec3(1, 2, 3),
        Vec3(3, 4, 5),
    ]

    ucs2 = UCS()
    assert list(ucs.points_to_wcs([(1, 2, 3), (3, 4, 5)])) == list(
        ucs2.points_to_wcs([(1, 2, 3), (3, 4, 5)])
    )


def test_to_ocs():
    ucs = PassTroughUCS()
    assert ucs.to_ocs((1, 2, 3)) == Vec3(1, 2, 3)
    assert ucs.to_ocs((3, 4, 5)) == Vec3(3, 4, 5)


def test_points_to_ocs():
    ucs = PassTroughUCS()
    assert list(ucs.points_to_ocs([(1, 2, 3), (3, 4, 5)])) == [
        Vec3(1, 2, 3),
        Vec3(3, 4, 5),
    ]


def test_from_wcs():
    ucs = PassTroughUCS()
    assert ucs.from_wcs((1, 2, 3)) == Vec3(1, 2, 3)
    assert ucs.from_wcs((3, 4, 5)) == Vec3(3, 4, 5)

    ucs2 = UCS()
    assert ucs.from_wcs((1, 2, 3)) == ucs2.from_wcs(Vec3(1, 2, 3))
    assert ucs.from_wcs((3, 4, 5)) == ucs2.from_wcs(Vec3(3, 4, 5))


def test_points_from_wcs():
    points = Vec3.list([(1, 2, 3), (3, 4, 5)])
    ucs = PassTroughUCS()
    assert list(ucs.points_from_wcs(points)) == points

    ucs2 = UCS()
    assert list(ucs.points_from_wcs(points)) == list(ucs2.points_from_wcs(points))


def test_pass_through_returns_same_objects():
    ucs = PassTroughUCS()
    point = Vec3(1, 2, 3)
    assert ucs.to_wcs(point) is point
    assert ucs.to_ocs(point) is point
    assert ucs.from_wcs(point) is point
    assert ucs.direction_to_wcs(point) is point
    assert ucs.direction_from_wcs(point) is point
    assert ucs.ucs_direction_to_ocs_direction(point) is point
    points = [point]
    assert list(ucs.points_to_wcs(points))[0] is point
    assert list(ucs.points_to_ocs(points))[0] is point
    assert list(ucs.points_from_wcs(points))[0] is point


def test_mutation_is_blocked():
    ucs = PassTroughUCS()
    with pytest.raises(NotImplementedError):
        ucs.shift((1, 0, 0))
    with pytest.raises(NotImplementedError):
        ucs.moveto((1, 0, 0))
    with pytest.raises(NotImplementedError):
        ucs.transform(Matrix44())
    with pytest.raises(NotImplementedError):
        ucs.transform(Matrix44.translate(math.nan, 0, 0))
    with pytest.raises(NotImplementedError):
        ucs.origin = (1, 0, 0)
    assert ucs.origin == (0, 0, 0)
    assert tuple(ucs.matrix) == tuple(Matrix44())


def test_rotation_returns_base_ucs():
    ucs = PassTroughUCS()
    rotated = ucs.rotate_local_z(math.pi / 2)
    assert type(rotated) is UCS
    assert not isinstance(rotated, PassTroughUCS)
    assert rotated.ux.isclose(Y_AXIS)
    assert rotated.uy.isclose(-X_AXIS)
    assert rotated.uz.isclose(Z_AXIS)
