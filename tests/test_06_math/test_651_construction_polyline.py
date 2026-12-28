#  Copyright (c) 2021, Manfred Moitzi
#  License: MIT License
from typing import List
import math
import numpy as np
import pytest
from ezdxf.math import ConstructionPolyline, Vec3


@pytest.fixture(scope="module")
def poly1() -> ConstructionPolyline:
    return ConstructionPolyline([(0, 0), (1, 0), (1, 1), (0, 1)])


@pytest.fixture(scope="module")
def poly2() -> ConstructionPolyline:
    return ConstructionPolyline([(0, 0), (1, 0), (1, 1), (0, 1)], close=True)


class TestSequenceInterface:
    def test_empty_polyline(self):
        cp = ConstructionPolyline([])
        assert len(cp) == 0

    def test_len_open_polyline(self, poly1):
        assert len(poly1) == 4

    def test_len_closed_polyline(self, poly2):
        assert len(poly2) == 5

    def test_get_single_vertex(self, poly1):
        assert poly1[1] == (1, 0)

    def test_get_last_vertex(self, poly1):
        assert poly1[-1] == (0, 1)

    def test_get_vertex_slice(self, poly1):
        assert list(poly1[1:3]) == [(1, 0), (1, 1)]

    def test_get_vertex_with_numpy_integer(self, poly1):
        assert poly1[np.int64(1)] == (1, 0)
        assert poly1[np.int32(-1)] == (0, 1)

    @pytest.mark.parametrize("index", [1.0, "1", None])
    def test_rejects_invalid_index_type(self, poly1, index):
        with pytest.raises(TypeError):
            poly1[index]

    def test_vertex_slice_has_same_type(self, poly1):
        assert isinstance(poly1[1:3], ConstructionPolyline)

    def test_is_immutable(self, poly1):
        with pytest.raises(TypeError):
            poly1[1] = (1, 0)
        with pytest.raises(TypeError):
            del poly1[1]


class TestExtendedData:
    """The data() method returns the distance from the start vertex along the
    polyline, the distance from the previous vertex and the vertex itself for
    a give index.

    """

    def test_empty_polyline_raises_Value_error(self):
        with pytest.raises(ValueError):
            ConstructionPolyline([]).data(0)

    def test_data_0(self, poly1):
        assert poly1.data(0) == (0, 0, (0, 0))

    def test_data_1(self, poly1):
        assert poly1.data(1) == (1, 1, (1, 0))

    def test_data_2(self, poly1):
        assert poly1.data(2) == (2, 1, (1, 1))

    def test_data_3(self, poly1):
        assert poly1.data(3) == (3, 1, (0, 1))

    def test_data_for_negative_index(self, poly1):
        assert poly1.data(-1) == (3, 1, (0, 1))
        assert poly1.data(-2) == (2, 1, (1, 1))
        assert poly1.data(-4) == (0, 0, (0, 0))
        assert poly1.data(np.int64(-1)) == (3, 1, (0, 1))

    @pytest.mark.parametrize("index", [-5, 4])
    def test_data_raises_index_error_for_out_of_range_index(self, poly1, index):
        with pytest.raises(IndexError):
            poly1.data(index)

    @pytest.mark.parametrize("index", [1.0, "1", None])
    def test_data_raises_type_error_for_invalid_index(self, poly1, index):
        with pytest.raises(TypeError):
            poly1.data(index)

    def test_vertices_at_the_same_location(self):
        cp = ConstructionPolyline([(0, 0), (0, 0), (0, 0)])
        assert cp.data(0) == (0, 0, (0, 0))
        assert cp.data(1) == (0, 0, (0, 0))
        assert cp.data(2) == (0, 0, (0, 0))

    def test_raises_index_error(self, poly1):
        with pytest.raises(IndexError):
            poly1.data(4)


class TestLength:
    def test_empty_polyline(self):
        assert ConstructionPolyline([]).length == 0.0

    def test_open_polyline(self, poly1):
        assert poly1.length == 3.0

    def test_closed_polyline(self, poly2):
        assert poly2.length == 4.0

    def test_vertices_at_the_same_location(self):
        cp = ConstructionPolyline([(0, 0), (0, 0), (0, 0)])
        assert cp.length == 0.0


class TestIsClosed:
    def test_empty_polyline_is_not_closed(self):
        assert ConstructionPolyline([]).is_closed is False

    def test_polyline_with_too_few_vertices_is_not_closed(self):
        assert ConstructionPolyline([(0, 0)]).is_closed is False
        assert ConstructionPolyline([(0, 0), (0, 0)]).is_closed is False

    def test_poly1_is_not_closed(self, poly1):
        assert poly1.is_closed is False

    def test_poly2_is_closed(self, poly2):
        assert poly2.is_closed is True

    def test_closure_uses_local_geometry_at_large_coordinates(self):
        base = 1e7
        vertices = [
            (base, base),
            (base + 1.0, base),
            (base + 1.0, base + 1.0),
            (base, base + 0.001),
        ]
        assert ConstructionPolyline(vertices).is_closed is False
        closed = ConstructionPolyline(vertices, close=True)
        assert len(closed) == 5
        assert closed[-1] == closed[0]

    def test_closure_uses_relative_tolerance_of_local_geometry(self):
        vertices = [(0, 1), (1, 1), (1, 0), (0, 1 + 1e-9)]
        assert ConstructionPolyline(vertices).is_closed is True


class TestIndexAt:
    @pytest.mark.parametrize("d", [-1, 0, 1])
    def test_empty_polyline(self, d):
        assert ConstructionPolyline([]).index_at(d) == 0

    @pytest.mark.parametrize("d", [-1, 0, 1])
    def test_polyline_with_one_vertex(self, d):
        assert ConstructionPolyline([(1, 1)]).index_at(d) == 0

    def test_short_polyline(self):
        poly = ConstructionPolyline([(0, 0), (1, 0)])
        assert poly.index_at(0.0) == 0
        assert poly.index_at(0.5) == 1
        assert poly.index_at(1) == 1

    def test_long_polyline(self):
        poly = ConstructionPolyline([(0, 0), (1, 0), (2, 0), (3, 0)])
        assert poly.index_at(0.0) == 0
        assert poly.index_at(0.999) == 1
        assert poly.index_at(1.0) == 1
        assert poly.index_at(1.001) == 2
        assert poly.index_at(1.999) == 2
        assert poly.index_at(2.0) == 2
        assert poly.index_at(2.001) == 3
        assert poly.index_at(2.999) == 3
        assert poly.index_at(3.0) == 3
        assert poly.index_at(3.001) == 3


class TestValidation:
    @pytest.mark.parametrize(
        "vertex",
        [
            (math.nan, 0),
            (0, math.inf),
            (0, 0, -math.inf),
        ],
    )
    def test_rejects_non_finite_vertices(self, vertex):
        with pytest.raises(ValueError, match="^vertices must have finite coordinates$"):
            ConstructionPolyline([(0, 0), vertex])

    @pytest.mark.parametrize(
        "kwargs, name",
        [
            ({"rel_tol": -1e-9}, "rel_tol"),
            ({"abs_tol": -1e-12}, "abs_tol"),
            ({"rel_tol": math.nan}, "rel_tol"),
            ({"abs_tol": math.inf}, "abs_tol"),
        ],
    )
    def test_rejects_invalid_tolerances(self, kwargs, name):
        with pytest.raises(ValueError, match=f"^{name} "):
            ConstructionPolyline([(0, 0), (1, 0)], **kwargs)

    @pytest.mark.parametrize("distance", [math.nan, math.inf, -math.inf, "1.0"])
    def test_rejects_invalid_distance_arguments(self, poly1, distance):
        with pytest.raises((TypeError, ValueError)):
            poly1.index_at(distance)
        with pytest.raises((TypeError, ValueError)):
            poly1.vertex_at(distance)


class TestVertexAt:
    def test_empty_polyline_raises_error(self):
        with pytest.raises(ValueError):
            ConstructionPolyline([]).vertex_at(0.0)

    def test_too_few_vertices_raises_error(self):
        with pytest.raises(ValueError):
            ConstructionPolyline([(0, 0)]).vertex_at(0.0)

    def test_out_of_range_raises_error(self, poly1):
        with pytest.raises(ValueError):
            poly1.vertex_at(-1)
        with pytest.raises(ValueError):
            poly1.vertex_at(poly1.length + 0.01)

    def test_interpolation_at_vertex_location(self, poly1):
        assert poly1.vertex_at(0.0) == (0, 0)
        assert poly1.vertex_at(1.0) == (1, 0)
        assert poly1.vertex_at(2.0) == (1, 1)
        assert poly1.vertex_at(3.0) == (0, 1)

    def test_interpolate_last_vertex_of_closed_polyline(self, poly2):
        assert poly2.vertex_at(0.0) == (0, 0)
        assert poly2.vertex_at(poly2.length) == (0, 0)

    def test_interpolate_at_first_edge(self, poly1):
        """Interpolate edge  (0, 0) -> (1, 0)"""
        assert poly1.vertex_at(0.1).isclose((0.1, 0))
        assert poly1.vertex_at(0.5).isclose((0.5, 0))
        assert poly1.vertex_at(0.9).isclose((0.9, 0))

    def test_interpolate_at_second_edge(self, poly1):
        """Interpolate edge  (1, 0) -> (1, 1)"""
        assert poly1.vertex_at(1.1).isclose((1.0, 0.1))
        assert poly1.vertex_at(1.5).isclose((1.0, 0.5))
        assert poly1.vertex_at(1.9).isclose((1.0, 0.9))

    def test_interpolation_for_coincident_vertices_in_front(self):
        cp = ConstructionPolyline([(0, 0), (0, 0), (0, 0), (1, 0)])
        assert cp.vertex_at(0.0).isclose((0.0, 0.0))
        assert cp.vertex_at(0.1).isclose((0.1, 0.0))
        assert cp.vertex_at(0.5).isclose((0.5, 0.0))
        assert cp.vertex_at(0.9).isclose((0.9, 0.0))
        assert cp.vertex_at(1.0).isclose((1.0, 0.0))

    def test_interpolation_for_coincident_vertices_after(self):
        cp = ConstructionPolyline([(0, 0), (1, 0), (1, 0), (1, 0)])
        assert cp.vertex_at(0.0).isclose((0.0, 0.0))
        assert cp.vertex_at(0.1).isclose((0.1, 0.0))
        assert cp.vertex_at(0.5).isclose((0.5, 0.0))
        assert cp.vertex_at(0.9).isclose((0.9, 0.0))
        assert cp.vertex_at(1.0).isclose((1.0, 0.0))

    def test_interpolation_for_coincident_vertices_between(self):
        cp = ConstructionPolyline([(0, 0), (0.5, 0), (0.5, 0), (0.5, 0), (1, 0)])
        assert cp.vertex_at(0.0).isclose((0.0, 0.0))
        assert cp.vertex_at(0.1).isclose((0.1, 0.0))
        assert cp.vertex_at(0.5).isclose((0.5, 0.0))
        assert cp.vertex_at(0.9).isclose((0.9, 0.0))
        assert cp.vertex_at(1.0).isclose((1.0, 0.0))


class TestDivide:
    @pytest.mark.parametrize("count", [-1, 0, 1])
    def test_raises_error_invalid_count(self, count, poly1):
        with pytest.raises(ValueError):
            list(poly1.divide(count))

    @pytest.mark.parametrize("count", [-1, 0, 1])
    def test_validates_count_before_returning_iterator(self, count, poly1):
        with pytest.raises(ValueError):
            poly1.divide(count)

    @pytest.mark.parametrize("count", [1.0, "3", None])
    def test_rejects_invalid_count_type(self, count, poly1):
        with pytest.raises(TypeError):
            poly1.divide(count)

    @pytest.mark.parametrize("vertices", [[], [(0, 0)]])
    def test_validates_vertex_count_before_returning_iterator(self, vertices):
        polyline = ConstructionPolyline(vertices)
        with pytest.raises(ValueError, match="not enough vertices"):
            polyline.divide(2)

    def test_accepts_numpy_integer_count(self, poly1):
        vertices = list(poly1.divide(np.int64(3)))
        assert len(vertices) == 3
        assert vertices[-1] == poly1[-1]

    def test_large_count_is_lazy(self, poly1):
        iterator = poly1.divide(10**9)
        assert next(iterator).isclose(poly1[0])
        iterator.close()

    def test_divide_by_3(self, poly1):
        vertices: List[Vec3] = list(poly1.divide(3))
        assert vertices[0].isclose(poly1[0])
        assert vertices[1].isclose((1, 0.5))
        assert vertices[2].isclose(poly1[-1])

    @pytest.mark.parametrize(
        "points, steps",
        [
            ([(0, 0), (0.3, 0)], 3),
            ([(0, 0), (0.20000000000000004, 0)], 2),
            ([(0, 0), (0.1, 0), (0.1, 0.2)], 3),
            ([(0, 0), (0.1, 0), (0.1, 0.1), (0, 0.1), (0, 0)], 4),
        ],
    )
    @pytest.mark.parametrize("force_last", [False, True])
    def test_divide_by_decimal_length_includes_end_once(
        self, points, steps, force_last
    ):
        polyline = ConstructionPolyline(points)
        vertices = list(polyline.divide_by_length(0.1, force_last=force_last))
        assert len(vertices) == steps + 1
        assert vertices[0].isclose(polyline[0])
        assert vertices[-1].isclose(polyline[-1])
        # The start and end coincide on a closed polyline.
        assert sum(v.isclose(polyline[-1]) for v in vertices[1:]) == 1
        for index in range(1, steps):
            assert vertices[index].isclose(polyline.vertex_at(index * 0.1))

    @pytest.mark.parametrize("rel_tol, count", [(1e-9, 4), (1e-12, 3)])
    def test_divide_by_length_respects_relative_tolerance(self, rel_tol, count):
        polyline = ConstructionPolyline([(0, 0), (0.29999999999, 0)], rel_tol=rel_tol)
        assert len(list(polyline.divide_by_length(0.1))) == count

    @pytest.mark.parametrize("length", [-1.0, 0.0, math.inf, math.nan])
    def test_divide_by_length_validates_before_returning_iterator(self, length, poly1):
        with pytest.raises(ValueError):
            poly1.divide_by_length(length)

    def test_divide_by_length_validates_vertex_count_eagerly(self):
        polyline = ConstructionPolyline([(0, 0)])
        with pytest.raises(ValueError, match="not enough vertices"):
            polyline.divide_by_length(1.0)

    @pytest.mark.parametrize("length", ["1.0", None])
    def test_divide_by_length_rejects_invalid_length_type(self, length, poly1):
        with pytest.raises(TypeError):
            poly1.divide_by_length(length)

    @pytest.mark.parametrize("force_last", [False, True])
    def test_divide_by_length_coincident_vertices(self, force_last):
        polyline = ConstructionPolyline([(1, 2), (1, 2)])
        vertices = list(polyline.divide_by_length(0.1, force_last=force_last))
        assert len(vertices) == 1
        assert vertices[0].isclose(polyline[0])

    def test_divide_by_length(self, poly1):
        vertices: List[Vec3] = list(poly1.divide_by_length(0.7))
        assert len(vertices) == 5
        assert vertices[-1].isclose(poly1.vertex_at(2.8))

    def test_force_last_includes_end_of_loop_shorter_than_step(self, poly2):
        assert list(poly2.divide_by_length(5.0)) == [poly2[0]]
        assert list(poly2.divide_by_length(5.0, force_last=True)) == [
            poly2[0],
            poly2[-1],
        ]

    def test_force_last_after_retracing_a_segment(self):
        polyline = ConstructionPolyline([(0, 0), (4, 0), (3, 0)])
        vertices = list(polyline.divide_by_length(3.0, force_last=True))
        assert vertices == [polyline[0], polyline[-1], polyline[-1]]

    def test_force_last_keeps_short_final_interval_at_large_coordinates(self):
        polyline = ConstructionPolyline([(0, 6000000), (0, 6000001.001)])
        vertices = list(polyline.divide_by_length(1.0, force_last=True))
        assert len(vertices) == 3
        assert vertices[-1] == polyline[-1]

    def test_divide_by_length_force_last_vertex(self, poly1):
        vertices: List[Vec3] = list(poly1.divide_by_length(0.7, force_last=True))
        assert len(vertices) == 6
        assert vertices[-1].isclose(poly1[-1])


class TestApproximationAccuracy:
    def test_unit_circle(self):
        from ezdxf.entities import Circle

        # create unit circle
        circle: Circle = Circle.new(dxfattribs={"center": (0, 0), "radius": 1.0})
        cp = ConstructionPolyline(circle.flattening(0.01))
        assert cp.is_closed is True
        assert len(cp) > 20
        assert abs(cp.length - math.tau) < 0.02

    def test_unit_circle_by_path(self):
        from ezdxf import path

        p = path.unit_circle()
        cp = ConstructionPolyline(p.flattening(0.01, segments=16))
        assert cp.is_closed is True
        assert len(cp) > 60
        assert abs(cp.length - math.tau) < 0.002


if __name__ == "__main__":
    pytest.main([__file__])
