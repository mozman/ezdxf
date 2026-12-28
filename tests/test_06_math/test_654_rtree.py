#  Copyright (c) 2022, Manfred Moitzi
#  License: MIT License

import math

import numpy as np
import pytest

from ezdxf.math import (
    BoundingBox,
    BoundingBox2d,
    Vec2,
    Vec3,
    spherical_envelope,
)
from ezdxf.math import rtree
from ezdxf.math.rtree import RTree


def test_can_not_build_empty_tree():
    with pytest.raises(ValueError):
        RTree([])


class TestFirstLevel:
    def test_from_one_point(self):
        tree = RTree([Vec3(1, 2, 3)])
        assert len(tree) == 1

    def test_contains_point(self):
        point = Vec3(1, 2, 3)
        tree = RTree([point])
        assert tree.contains(point)

    def test_iter_tree(self):
        point = Vec3(1, 2, 3)
        tree = RTree([point])
        assert list(tree) == [point]

    def test_from_two_points(self):
        tree = RTree([Vec3(1, 2, 3), Vec3(3, 2, 1)])
        assert len(tree) == 2

    def test_store_duplicate_points(self):
        p = Vec3(1, 2, 3)
        tree = RTree([p, p])
        assert len(tree) == 2


class TestBiggerTree:
    @pytest.fixture(scope="class")
    @classmethod
    def tree(cls):
        return RTree([Vec3(x, 0, 0) for x in range(100)], max_node_size=5)

    def test_setup_is_correct(self, tree):
        assert len(tree) == 100

    @pytest.mark.parametrize("point", [Vec3(0, 0, 0), Vec3(1, 0, 0), Vec3(99, 0, 0)])
    def test_known_point_is_present(self, tree, point):
        assert tree.contains(point) is True

    def test_contains_all_random_points(self):
        points = [Vec3.random(50) for _ in range(100)]
        tree = RTree(points, 5)
        for point in points:
            assert tree.contains(point) is True

    @pytest.mark.parametrize(
        "n, point",
        [
            (Vec3(0.1, 0, 0), Vec3(0, 0, 0)),
            (Vec3(1, 0.1, 0), Vec3(1, 0, 0)),
            (Vec3(99, 0, 0.1), Vec3(99, 0, 0)),
        ],
    )
    def test_nearest_neighbor(self, tree, n, point):
        result, distance = tree.nearest_neighbor(n)
        assert result.isclose(point)
        assert distance == pytest.approx(0.1)

    def test_find_points_in_sphere(self, tree):
        points = list(tree.points_in_sphere(Vec3(50, 0, 0), radius=5))
        assert len(points) == 11
        expected_x_coords = set(range(45, 56))
        x_coords = set(int(p.x) for p in points)
        assert x_coords == expected_x_coords

    def test_find_points_in_bbox(self, tree):
        bbox = BoundingBox([(45, 0, 0), (55, 0, 0)])
        points = list(tree.points_in_bbox(bbox))
        assert len(points) == 11
        expected_x_coords = set(range(45, 56))
        x_coords = set(int(p.x) for p in points)
        assert x_coords == expected_x_coords

    def test_iter_tree(self, tree):
        points = list(tree)
        assert len(points) == 100
        assert len(points) == len(tree)

    def test_avg_spherical_envelope_radius(self, tree):
        assert tree.avg_spherical_envelope_radius() == pytest.approx(1.5)

    def test_avg_leaf_size(self, tree):
        assert tree.avg_leaf_size() == pytest.approx(3.0)

    def test_avg_nn_distance(self, tree):
        assert tree.avg_nn_distance() == pytest.approx(1.0)


def test_Vec2_compatibility():
    tree = RTree([Vec2(x, 0) for x in range(100)], max_node_size=5)
    bbox = BoundingBox([(45, 0, 0), (55, 0, 0)])
    points = list(tree.points_in_bbox(bbox))
    assert len(points) == 11
    expected_x_coords = set(range(45, 56))
    x_coords = set(int(p.x) for p in points)
    assert x_coords == expected_x_coords
    assert any(isinstance(p, Vec2) for p in points)


@pytest.mark.parametrize("strategy", [rtree.box_split])
def test_split_strategies(strategy):
    points = [Vec3.random(100) for _ in range(100)]
    nodes = strategy(points, 5)
    assert len(nodes) == 5
    for node in nodes:
        assert len(node) == 20
        assert isinstance(node, rtree.InnerNode) is True
        assert len(node.children) == 5


def test_collect_leafs():
    tree = RTree([Vec3.random(100) for _ in range(100)])
    assert sum(len(leaf) for leaf in rtree.collect_leafs(tree._root)) == 100


def test_average_leaf_size_of_random_points():
    tree = RTree([Vec3.random(100) for _ in range(100)])
    size = tree.avg_leaf_size()
    assert size > 10.0


def test_avg_spherical_envelope_radius_of_random_points():
    tree = RTree([Vec3.random(100) for _ in range(100)])
    radius = tree.avg_spherical_envelope_radius()
    assert radius > 10.0


def test_avg_nn_distance_of_random_points():
    tree = RTree([Vec3.random(100) for _ in range(100)])
    nn_dist = tree.avg_nn_distance()
    assert nn_dist > 10.0


def test_avg_methods_return_0_for_too_small_trees():
    tree = RTree([Vec3()])
    assert tree.avg_leaf_size() == 0.0
    assert tree.avg_spherical_envelope_radius() == 0.0
    assert tree.avg_nn_distance() == 0.0


def test_spherical_envelope():
    from ezdxf.render.forms import cube

    center, radius = spherical_envelope(cube(center=True).vertices)
    assert center.isclose((0, 0, 0))
    assert radius == pytest.approx(0.8660254037844386)


class TestValidation:
    def test_max_node_size_validation(self):
        with pytest.raises(TypeError):
            RTree([Vec3()], max_node_size=2.5)
        with pytest.raises(TypeError):
            RTree([Vec3()], max_node_size="5")
        with pytest.raises(ValueError):
            RTree([Vec3()], max_node_size=1)
        with pytest.raises(ValueError):
            RTree([Vec3()], max_node_size=-2)

    def test_rejects_non_finite_coordinates(self):
        for value in (math.nan, math.inf, -math.inf):
            with pytest.raises(ValueError):
                RTree([Vec2(0, 0), Vec2(value, 1)])
            with pytest.raises(ValueError):
                RTree([Vec3(0, 0, 0), Vec3(1, value, 2)])

    def test_rejects_mixed_vector_types(self):
        with pytest.raises(TypeError):
            RTree([Vec2(0, 0), Vec3(1, 0, 0)])
        with pytest.raises(TypeError):
            RTree([Vec3(1, 0, 0), Vec2(0, 0)])

    def test_rejects_non_vector_points(self):
        with pytest.raises(TypeError):
            RTree([(0, 0), (1, 1)])  # type: ignore[list-item]
        with pytest.raises(TypeError):
            RTree([Vec3(0, 0, 0), "invalid"])  # type: ignore[list-item]
        with pytest.raises(TypeError):
            RTree([np.array([1.0, 2.0]), np.array([3.0, 4.0])])

    def test_accepts_numpy_arrays(self):
        tree2d = RTree(np.array([[0.0, 0.0], [1.0, 2.0], [3.0, 4.0]]))
        points2d = list(tree2d)
        assert len(points2d) == 3
        assert all(isinstance(point, Vec2) for point in points2d)
        assert tree2d.contains(Vec2(1, 2))

        tree3d = RTree(np.array([[0.0, 0.0, 0.0], [1.0, 2.0, 3.0]]))
        points3d = list(tree3d)
        assert len(points3d) == 2
        assert all(isinstance(point, Vec3) for point in points3d)
        assert tree3d.contains(Vec3(1, 2, 3))

        tree4col = RTree(np.array([[0.0, 0.0, 1.0, 99.0], [1.0, 2.0, 3.0, -5.0]]))
        points4col = list(tree4col)
        assert all(isinstance(point, Vec3) for point in points4col)
        assert points4col[0].isclose(Vec3(0, 0, 1))
        assert points4col[1].isclose(Vec3(1, 2, 3))

    def test_rejects_invalid_numpy_arrays(self):
        with pytest.raises(TypeError):
            RTree(np.array([["a", "b"]]))
        with pytest.raises(ValueError):
            RTree(np.array([1.0, 2.0]))
        with pytest.raises(ValueError):
            RTree(np.array(["a", "b"]))
        with pytest.raises(ValueError):
            RTree(np.array([[1.0], [2.0]]))
        with pytest.raises(ValueError):
            RTree(np.empty((2, 0)))
        with pytest.raises(ValueError):
            RTree(np.empty((0, 2)))
        with pytest.raises(ValueError):
            RTree(np.empty((0, 3)))
        with pytest.raises(ValueError):
            RTree(np.array([[0.0, 0.0], [math.nan, 1.0]]))

    def test_query_point_validation(self):
        tree = RTree([Vec3(0, 0, 0), Vec3(1, 2, 3)])
        with pytest.raises(TypeError):
            tree.contains("invalid")
        with pytest.raises(ValueError):
            tree.contains(Vec3(math.nan, 0, 0))
        with pytest.raises(TypeError):
            tree.nearest_neighbor("invalid")
        with pytest.raises(ValueError):
            tree.nearest_neighbor(Vec3(0, math.inf, 0))

    def test_query_point_coercion(self):
        tree2d = RTree([Vec2(1, 2)])
        assert tree2d.contains((1, 2)) is True  # type: ignore[arg-type]
        tree3d = RTree([Vec3(1, 2, 3)])
        assert tree3d.contains((1, 2, 3)) is True  # type: ignore[arg-type]

        # A 2D tree ignores the query z-axis.
        assert tree2d.contains(Vec3(1, 2, 99)) is True  # type: ignore[arg-type]
        nearest, distance = tree2d.nearest_neighbor(  # type: ignore[arg-type]
            Vec3(1, 2, 99)
        )
        assert nearest.isclose(Vec2(1, 2))
        assert distance == pytest.approx(0.0)
        found = list(tree2d.points_in_sphere(Vec3(1, 2, 99), 0.0))  # type: ignore[arg-type]
        assert len(found) == 1

        # A 3D tree pads a missing query z-axis with 0.0.
        tree3d_zero = RTree([Vec3(1, 2, 0), Vec3(1, 2, 3)])
        assert tree3d_zero.contains(Vec2(1, 2)) is True  # type: ignore[arg-type]
        assert tree3d.contains(Vec2(1, 2)) is False  # type: ignore[arg-type]
        nearest, distance = tree3d.nearest_neighbor(  # type: ignore[arg-type]
            Vec2(1, 2)
        )
        assert nearest.isclose(Vec3(1, 2, 3))
        assert distance == pytest.approx(3.0)
        found = list(tree3d_zero.points_in_sphere(Vec2(1, 2), 0.0))  # type: ignore[arg-type]
        assert len(found) == 1
        assert found[0].isclose(Vec3(1, 2, 0))

    def test_generator_input_validation(self):
        tree = RTree(Vec3(x, 0, 0) for x in range(10))
        assert len(tree) == 10
        with pytest.raises(ValueError):
            RTree(Vec3(x, 0, 0) for x in (0.0, math.nan))

    def test_sphere_validation_is_eager(self):
        tree = RTree([Vec3(0, 0, 0)])
        with pytest.raises(TypeError):
            tree.points_in_sphere(Vec3(), "1.0")  # type: ignore[arg-type]
        with pytest.raises(ValueError):
            tree.points_in_sphere(Vec3(math.nan, 0, 0), 1.0)
        for radius in (-1.0, math.nan, math.inf, -math.inf):
            with pytest.raises(ValueError):
                tree.points_in_sphere(Vec3(), radius)

    def test_bbox_validation_is_eager(self):
        tree = RTree([Vec3(0, 0, 0)])
        with pytest.raises(TypeError):
            tree.points_in_bbox("invalid")  # type: ignore[arg-type]
        with pytest.raises(TypeError):
            tree.points_in_bbox(object())  # type: ignore[arg-type]

    def test_spread_validation(self):
        tree = RTree([Vec3()])
        for method in (
            tree.avg_leaf_size,
            tree.avg_spherical_envelope_radius,
            tree.avg_nn_distance,
        ):
            with pytest.raises(TypeError):
                method("1.0")  # type: ignore[arg-type]
            for spread in (-1.0, math.nan, math.inf, -math.inf):
                with pytest.raises(ValueError):
                    method(spread)


class TestPointIdentity:
    def test_preserves_vec2_subclass_identity(self):
        class TaggedVec2(Vec2):
            __slots__ = ("uid",)

        p0 = TaggedVec2(0, 0)
        p0.uid = 10
        p1 = TaggedVec2(5, 0)
        p1.uid = 20
        tree = RTree([p0, p1])
        assert list(tree)[0] is p0
        assert list(tree)[1] is p1
        found = list(tree.points_in_sphere(Vec2(0, 0), 0.1))
        assert len(found) == 1
        assert found[0] is p0
        assert found[0].uid == 10

    def test_preserves_vec3_subclass_identity(self):
        class TaggedVec3(Vec3):
            __slots__ = ("edge",)

        p0 = TaggedVec3(0, 0, 0)
        p0.edge = "a"
        p1 = TaggedVec3(5, 0, 0)
        p1.edge = "b"
        tree = RTree([p0, p1])
        nearest, distance = tree.nearest_neighbor(Vec3(4, 0, 0))
        assert nearest is p1
        assert nearest.edge == "b"
        assert distance == pytest.approx(1.0)
        bbox = BoundingBox([(-0.1, -1, -1), (0.1, 1, 1)])
        found = list(tree.points_in_bbox(bbox))
        assert len(found) == 1
        assert found[0] is p0


def test_far_from_origin_sphere_query():
    base = 1e12
    ulp = math.ulp(base)
    pts = [Vec3(base, 0, 0), Vec3(base + ulp, 0, 0), Vec3(base + 2 * ulp, 0, 0)]
    tree = RTree(pts, max_node_size=2)
    found = list(tree.points_in_sphere(Vec3(base + ulp, 0, 0), 0.0))
    assert len(found) == 1
    assert found[0] is pts[1]


def test_far_from_origin_contains_tolerance():
    tree = RTree([Vec3(x, 0, 0) for x in range(101)], max_node_size=5)
    assert tree.contains(Vec3(100 + 1e-13, 0, 0)) is True
    tree = RTree([Vec3(0, 0, 0), Vec3(100, 0, 0)])
    assert tree.contains(Vec3(1e-13, 0, 0)) is True


def test_far_from_origin_spherical_envelope():
    base = 1e12
    ulp = math.ulp(base)
    p0 = Vec3(base, 0, 0)
    p1 = Vec3(base + ulp, ulp, 0)
    expected_radius = ulp * math.sqrt(2.0) * 0.5

    centroid, radius = spherical_envelope([p0, p1])
    assert centroid.isclose(Vec3(base + ulp * 0.5, ulp * 0.5, 0))
    assert radius == pytest.approx(expected_radius)

    array = np.array([(p0.x, p0.y, p0.z), (p1.x, p1.y, p1.z)] * 40)
    centroid, radius = spherical_envelope(array)
    assert centroid.isclose(Vec3(base + ulp * 0.5, ulp * 0.5, 0))
    assert radius == pytest.approx(expected_radius)

    pts = [p0, p1, Vec3(base + 2 * ulp, 0, 0), Vec3(base + 3 * ulp, ulp, 0)]
    tree = RTree(pts, max_node_size=2)
    assert tree.avg_spherical_envelope_radius() == pytest.approx(expected_radius)


def test_points_in_bbox_with_2d_bbox():
    tree = RTree([Vec2(x, 0) for x in range(10)], max_node_size=3)
    bbox = BoundingBox2d([(2, -1), (4, 1)])
    points = list(tree.points_in_bbox(bbox))
    assert [int(p.x) for p in points] == [2, 3, 4]


def test_points_in_bbox_with_2d_bbox_in_3d_tree():
    tree = RTree([Vec3(0, 0, 10), Vec3(1, 1, 20), Vec3(5, 5, 30)], max_node_size=2)
    bbox = BoundingBox2d([(-1, -1), (2, 2)])
    points = list(tree.points_in_bbox(bbox))
    assert len(points) == 2
    assert {int(point.z) for point in points} == {10, 20}


def test_nearest_neighbor_with_duplicates_and_ties():
    point = Vec3(1, 2, 3)
    tree = RTree([point, point])
    nearest, distance = tree.nearest_neighbor(Vec3(0, 0, 0))
    assert nearest is point
    assert distance == pytest.approx(math.sqrt(14.0))

    p0 = Vec3(-1, 0, 0)
    p1 = Vec3(1, 0, 0)
    tree = RTree([p0, p1], max_node_size=2)
    nearest, distance = tree.nearest_neighbor(Vec3(0, 0, 0))
    assert nearest is p0 or nearest is p1
    assert distance == pytest.approx(1.0)


def test_nearest_neighbor_distances():
    points = [Vec3(0, 0, 0), Vec3(1, 0, 0), Vec3(4, 0, 0)]
    assert rtree.nearest_neighbor_distances(points) == pytest.approx([1.0, 3.0])


if __name__ == "__main__":
    pytest.main([__file__])
