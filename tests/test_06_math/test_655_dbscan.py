#  Copyright (c) 2022, Manfred Moitzi
#  License: MIT License

import pytest
from ezdxf.math import Vec3
from ezdxf.math.clustering import dbscan
from ezdxf.render import forms


def make_cluster(size, dx, dy, dz):
    return forms.cube().scale_uniform(size).translate(dx, dy, dz).vertices


def test_two_simple_cluster():
    c1 = make_cluster(1, 0, 0, 0)
    c2 = make_cluster(1.5, 5, 0, 0)
    points = list(c1)
    points.extend(c2)
    cluster = dbscan(points, radius=2)
    assert len(cluster) == 2
    cluster.sort()
    assert set(cluster[0]) == set(c1)
    assert set(cluster[1]) == set(c2)


def test_cluster_noise():
    cluster = dbscan(make_cluster(10, 0, 0, 0), radius=2)
    assert len(cluster) == 8  # all noise


def test_border_points_belong_to_the_cluster():
    # The end points have only 2 points in range, but they are in range of
    # the core points 1 and 2.
    points = [Vec3(x, 0, 0) for x in range(4)]
    cluster = dbscan(points, radius=1.1, min_points=3)
    assert len(cluster) == 1
    assert set(cluster[0]) == set(points)


def test_noise_next_to_a_cluster_with_border_points():
    points = [Vec3(x, 0, 0) for x in range(4)]
    noise = Vec3(10, 0, 0)
    cluster = dbscan(points + [noise], radius=1.1, min_points=3)
    assert len(cluster) == 2
    cluster.sort(key=len)
    assert cluster[0] == [noise]
    assert set(cluster[1]) == set(points)


if __name__ == "__main__":
    pytest.main([__file__])
