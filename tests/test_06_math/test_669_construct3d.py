# Copyright (c) 2026, Manfred Moitzi
# License: MIT License
from __future__ import annotations
import math
import warnings

import numpy as np
import pytest

from ezdxf.math.construct3d import front_faces_intersect_face_normal
from ezdxf.math import (
    BarycentricCoordinates,
    Matrix44,
    Vec3,
    X_AXIS,
    Y_AXIS,
    Z_AXIS,
    basic_transformation,
    bending_angle,
    best_fit_normal,
    distance_point_line_3d,
    has_matrix_3d_stretching,
    inscribe_circle_tangent_length,
    intersection_line_line_3d,
    intersection_line_polygon_3d,
    intersection_ray_polygon_3d,
    is_face_normal_pointing_outwards,
    is_planar_face,
    is_vertex_order_ccw_3d,
    linear_vertex_spacing,
    normal_vector_3p,
    safe_normal_vector,
    spherical_envelope,
    subdivide_face,
    subdivide_ngons,
)


class TestIsVertexOrderCCW3d:
    def test_dominant_y_normal(self):
        vertices = Vec3.list([(0, 0, 0), (0, 0, 1), (1, 0, 0)])
        assert is_vertex_order_ccw_3d(vertices, Vec3(0, 1, 0)) is True
        assert is_vertex_order_ccw_3d(vertices, Vec3(0, -1, 0)) is False

    def test_dominant_y_normal_reversed(self):
        vertices = Vec3.list([(0, 0, 0), (1, 0, 0), (0, 0, 1)])
        assert is_vertex_order_ccw_3d(vertices, Vec3(0, 1, 0)) is False
        assert is_vertex_order_ccw_3d(vertices, Vec3(0, -1, 0)) is True

    def test_rejects_null_normal(self):
        vertices = Vec3.list([(0, 0, 0), (1, 0, 0), (0, 1, 0)])
        with pytest.raises(ValueError, match="invalid normal vector"):
            is_vertex_order_ccw_3d(vertices, Vec3(0, 0, 0))

    @pytest.mark.parametrize(
        "normal", [(math.nan, 0, 0), (0, math.inf, 0), (0, 0, -math.inf)]
    )
    def test_rejects_non_finite_normal(self, normal):
        vertices = Vec3.list([(0, 0, 0), (1, 0, 0), (0, 1, 0)])
        with pytest.raises(ValueError):
            is_vertex_order_ccw_3d(vertices, normal)

    def test_rejects_non_finite_vertex(self):
        vertices = [(0, 0, 0), (1, 0, 0), (math.nan, 1, 0)]
        with pytest.raises(ValueError):
            is_vertex_order_ccw_3d(vertices, Z_AXIS)

    def test_rejects_too_few_vertices(self):
        with pytest.raises(ValueError, match="3 or more vertices required"):
            is_vertex_order_ccw_3d(Vec3.list([(0, 0), (1, 0)]), Z_AXIS)

    def test_accepts_numpy_array(self):
        vertices = np.array([(0, 0, 0), (1, 0, 0), (1, 1, 0), (0, 1, 0)])
        assert is_vertex_order_ccw_3d(vertices, Z_AXIS) is True


class TestBarycentricCoordinates:
    def test_rejects_degenerate_triangle_with_value_error(self):
        with pytest.raises(ValueError, match="invalid triangle"):
            BarycentricCoordinates((0, 0, 0), (1, 0, 0), (2, 0, 0))

    def test_rejects_coincident_vertices(self):
        with pytest.raises(ValueError, match="invalid triangle"):
            BarycentricCoordinates((0, 0, 0), (0, 0, 0), (0, 1, 0))

    def test_rejects_nearly_collinear_triangle(self):
        with pytest.raises(ValueError, match="invalid triangle"):
            BarycentricCoordinates((0, 0, 0), (1, 0, 0), (0.5, 1e-15, 0))

    def test_accepts_small_valid_triangle(self):
        bc = BarycentricCoordinates((0, 0, 0), (1e-6, 0, 0), (0, 1e-6, 0))
        assert bc.from_cartesian((0, 0, 0)).isclose((1, 0, 0))
        assert bc.from_cartesian((1e-6, 0, 0)).isclose((0, 1, 0))
        assert bc.from_cartesian((0, 1e-6, 0)).isclose((0, 0, 1))
        p = Vec3(0.25e-6, 0.25e-6, 0)
        assert bc.from_cartesian(p).isclose((0.5, 0.25, 0.25))

    @pytest.mark.parametrize(
        "points",
        [
            ((math.nan, 0, 0), (1, 0, 0), (0, 1, 0)),
            ((0, 0, 0), (math.inf, 0, 0), (0, 1, 0)),
            ((0, 0, 0), (1, 0, 0), (0, math.nan, 0)),
        ],
    )
    def test_rejects_non_finite_vertices(self, points):
        with pytest.raises(ValueError):
            BarycentricCoordinates(*points)

    def test_methods_validate_points(self):
        bc = BarycentricCoordinates((0, 0, 0), (5, 0, 0), (5, 4, 0))
        with pytest.raises(ValueError):
            bc.from_cartesian((math.nan, 0, 0))
        with pytest.raises(ValueError):
            bc.to_cartesian((0, math.inf, 0))


class TestBendingAngle:
    def test_non_unit_directions_and_normal(self):
        pi2 = math.pi / 2.0
        assert bending_angle(
            Vec3(2, 0, 0), Vec3(0, 3, 0), normal=Vec3(0, 0, 5)
        ) == pytest.approx(pi2)
        assert bending_angle(
            Vec3(2, 0, 0), Vec3(0, 3, 0), normal=Vec3(0, 0, -5)
        ) == pytest.approx(-pi2)

    def test_near_collinear_directions_return_angle(self):
        angle = bending_angle(Vec3(1, 0, 0), Vec3(1, 1e-15, 0), normal=Z_AXIS)
        assert 0.0 <= angle < 1e-6
        angle = bending_angle(Vec3(1, 0, 0), Vec3(-1, 1e-15, 0), normal=Z_AXIS)
        assert math.pi - angle < 1e-6

    def test_exact_collinear_directions_return_angle(self):
        assert bending_angle(X_AXIS, X_AXIS, normal=Z_AXIS) == pytest.approx(0.0)
        assert bending_angle(X_AXIS, -X_AXIS, normal=Z_AXIS) == pytest.approx(math.pi)

    def test_rejects_non_perpendicular_normal(self):
        with pytest.raises(ValueError, match="invalid normal vector"):
            bending_angle(X_AXIS, Y_AXIS, normal=X_AXIS)

    @pytest.mark.parametrize("value", [Vec3(), (math.nan, 0, 0), (0, math.inf, 0)])
    def test_rejects_invalid_directions(self, value):
        with pytest.raises(ValueError):
            bending_angle(value, Y_AXIS, normal=Z_AXIS)
        with pytest.raises(ValueError):
            bending_angle(X_AXIS, value, normal=Z_AXIS)

    @pytest.mark.parametrize("normal", [Vec3(), (math.nan, 0, 0), (0, math.inf, 0)])
    def test_rejects_invalid_normal(self, normal):
        with pytest.raises(ValueError):
            bending_angle(X_AXIS, Y_AXIS, normal=normal)


class TestBestFitNormal:
    def test_far_from_origin(self):
        vertices = Vec3.list(
            [
                (1e9, 1e9, 1e9),
                (1e9 + 2, 1e9, 1e9),
                (1e9 + 2, 1e9 + 2, 1e9),
                (1e9, 1e9 + 2, 1e9),
            ]
        )
        assert best_fit_normal(vertices).isclose((0, 0, 1), abs_tol=1e-9)

    def test_gap_at_large_coordinates_is_not_closed_by_relative_tolerance(self):
        base = Vec3(1e9, 1e9, 1e9)
        vertices = [
            base,
            base + Vec3(0, 1, 0),
            base + Vec3(1, 1, 1),
            base + Vec3(0.1, 0.05, 0.1),
        ]
        expected = Vec3(1, 0, -1).normalize()
        assert best_fit_normal(vertices).isclose(expected, abs_tol=1e-9)

    def test_rejects_too_few_vertices(self):
        with pytest.raises(ValueError, match="3 or more vertices required"):
            best_fit_normal([(0, 0, 0), (1, 0, 0)])

    def test_rejects_non_finite_vertex(self):
        with pytest.raises(ValueError):
            best_fit_normal([(0, 0, 0), (1, 0, 0), (math.nan, 1, 0)])

    def test_accepts_validated_numpy_array(self):
        vertices = np.array(
            [(0, 0, 0), (1, 0, 0), (1, 1, 0), (0, 1, 0)], dtype=np.float64
        )
        assert best_fit_normal(vertices).isclose(Z_AXIS)

    def test_very_large_coordinates_do_not_overflow_or_warn(self):
        size = 1e300
        vertices = [
            (-size, -size, -size),
            (size, -size, -size),
            (size, size, -size),
            (-size, size, -size),
        ]
        with warnings.catch_warnings():
            warnings.simplefilter("error", RuntimeWarning)
            assert best_fit_normal(vertices).isclose(Z_AXIS)
            array = np.array(vertices * 20, dtype=np.float64)
            assert best_fit_normal(array).isclose(Z_AXIS)

    @pytest.mark.parametrize(
        "vertices",
        [
            np.array([0.0, 1.0, 2.0]),
            np.array([(0.0, 0.0, 0.0), (1.0, 0.0, 0.0), (math.nan, 1.0, 0.0)]),
        ],
    )
    def test_numpy_array_validation(self, vertices):
        with pytest.raises(ValueError):
            best_fit_normal(vertices)

    def test_numpy_two_column_array_uses_zero_z(self):
        vertices = np.array([(0.0, 0.0), (1.0, 0.0), (0.0, 1.0)])
        assert best_fit_normal(vertices).isclose(Z_AXIS)

    def test_rejects_invalid_numpy_dtype(self):
        vertices = np.array([("0", "0"), ("1", "0"), ("0", "1")], dtype=object)
        with pytest.raises(TypeError):
            best_fit_normal(vertices)

    def test_rejects_collinear_vertices(self):
        with pytest.raises(ZeroDivisionError):
            best_fit_normal([(0, 0, 0), (1, 0, 0), (2, 0, 0)])


class TestDistancePointLine3d:
    def test_short_line_far_from_origin(self):
        start = Vec3(1e6, 1e6, 1e6)
        end = Vec3(1e6 + 1e-5, 1e6, 1e6)
        point = Vec3(1e6, 1e6 + 2e-5, 1e6)
        assert distance_point_line_3d(point, start, end) == pytest.approx(
            2e-5, rel=1e-3
        )

    def test_line_far_from_origin(self):
        start = Vec3(1e9, 1e9, 1e9)
        end = Vec3(1e9 + 1.0, 1e9, 1e9)
        point = Vec3(1e9 + 0.5, 1e9 + 1e-4, 1e9)
        assert distance_point_line_3d(point, start, end) == pytest.approx(
            1e-4, rel=1e-3
        )

    def test_rejects_non_finite_inputs(self):
        with pytest.raises(ValueError):
            distance_point_line_3d((math.nan, 0, 0), (0, 0, 0), (1, 0, 0))
        with pytest.raises(ValueError):
            distance_point_line_3d((0, 0, 0), (math.inf, 0, 0), (1, 0, 0))
        with pytest.raises(ValueError):
            distance_point_line_3d((0, 0, 0), (0, 0, 0), (1, math.nan, 0))


def _triangle_area(triangle) -> float:
    a, b, c = triangle
    return (b - a).cross(c - a).magnitude / 2.0


class TestSubdivide:
    def test_subdivide_concave_ngon(self):
        shape = Vec3.list([(0, 0), (2, 0), (2, 1), (1, 1), (1, 2), (0, 2)])
        result = list(subdivide_ngons([shape]))
        assert len(result) == 4
        assert sum(_triangle_area(tri) for tri in result) == pytest.approx(3.0)
        assert all(_triangle_area(tri) > 0.0 for tri in result)

    def test_subdivide_convex_ngon_uses_center_vertex(self):
        shape = Vec3.list([(0, 0), (2, 0), (2, 2), (1, 3), (0, 2)])
        center = Vec3.sum(shape) / len(shape)
        result = list(subdivide_ngons([shape]))
        assert len(result) == 5
        assert all(any(vertex == center for vertex in tri) for tri in result)
        assert sum(_triangle_area(tri) for tri in result) == pytest.approx(5.0)
        assert all(_triangle_area(tri) > 0.0 for tri in result)

    def test_subdivide_degenerate_ngon_raises_value_error(self):
        shape = [(0, 0, 0), (1, 0, 0), (2, 0, 0), (3, 0, 0), (4, 0, 0)]
        with pytest.raises(ValueError, match="degenerate face"):
            list(subdivide_ngons([shape]))

    def test_subdivide_ngons_rejects_invalid_max_vertex_count(self):
        shape = Vec3.list([(0, 0), (2, 0), (2, 2), (0, 2)])
        for max_vertex_count in (0, 2, -1):
            with pytest.raises(ValueError):
                list(subdivide_ngons([shape], max_vertex_count))

    def test_subdivide_ngons_rejects_non_finite_vertex(self):
        shape = Vec3.list([(0, 0), (2, 0), (math.nan, 2), (0, 2)])
        with pytest.raises(ValueError):
            list(subdivide_ngons([shape], max_vertex_count=3))

    def test_subdivide_face_rejects_non_finite_vertex(self):
        face = Vec3.list([(0, 0), (2, 0), (math.inf, 2), (0, 2)])
        with pytest.raises(ValueError):
            list(subdivide_face(face))


class TestLinearVertexSpacing:
    def test_uses_lerp_without_accumulated_drift(self):
        vertices = linear_vertex_spacing((0, 0, 0), (1, 0, 0), 11)
        assert vertices[3].x == 0.3
        assert vertices[0] == Vec3(0, 0, 0)
        assert vertices[-1] == Vec3(1, 0, 0)

    def test_preserves_short_input_behavior(self):
        assert linear_vertex_spacing(Vec3(), Vec3(1, 0), 1) == [
            Vec3(0, 0, 0),
            Vec3(1, 0, 0),
        ]
        assert linear_vertex_spacing(Vec3(), Vec3(1, 0), 2) == [
            Vec3(0, 0, 0),
            Vec3(1, 0, 0),
        ]

    def test_rejects_non_finite_points(self):
        with pytest.raises(ValueError):
            linear_vertex_spacing((math.nan, 0, 0), (1, 0, 0), 3)
        with pytest.raises(ValueError):
            linear_vertex_spacing((0, 0, 0), (math.inf, 0, 0), 3)


class TestSphericalEnvelope:
    def test_rejects_empty_input(self):
        with pytest.raises(ValueError, match="at least one point required"):
            spherical_envelope([])

    def test_rejects_non_finite_point(self):
        with pytest.raises(ValueError):
            spherical_envelope([(0, 0, 0), (math.nan, 0, 0)])

    def test_single_point(self):
        center, radius = spherical_envelope([(1, 2, 3)])
        assert center == Vec3(1, 2, 3)
        assert radius == 0.0

    def test_accepts_numpy_array(self):
        points = np.array([(1, 0, 0), (-1, 0, 0)], dtype=np.float64)
        center, radius = spherical_envelope(points)
        assert center.isclose((0, 0, 0))
        assert radius == pytest.approx(1.0)

    def test_large_coordinates_do_not_overflow(self):
        center, radius = spherical_envelope([(0, 0, 0), (1e200, 0, 0)])
        assert center.isclose((5e199, 0, 0))
        assert radius == pytest.approx(5e199, rel=1e-12)

    def test_huge_coordinates_do_not_overflow_centroid(self):
        center, radius = spherical_envelope([(1e308, 0, 0)] * 3)
        assert center.isclose((1e308, 0, 0))
        assert radius == 0.0

    def test_large_ndarray_does_not_overflow_or_warn(self):
        points = np.full((64, 3), 1e308, dtype=np.float64)
        with warnings.catch_warnings():
            warnings.simplefilter("error", RuntimeWarning)
            center, radius = spherical_envelope(points)
        assert center.isclose((1e308, 1e308, 1e308))
        assert radius == 0.0


class TestInscribeCircleTangentLength:
    @pytest.mark.parametrize("radius", [math.nan, math.inf, -math.inf])
    def test_rejects_non_finite_radius(self, radius):
        with pytest.raises(ValueError):
            inscribe_circle_tangent_length(X_AXIS, Y_AXIS, radius)

    @pytest.mark.parametrize(
        "direction", [(math.nan, 0, 0), (math.inf, 0, 0), (0, -math.inf, 0)]
    )
    def test_rejects_non_finite_directions(self, direction):
        with pytest.raises(ValueError):
            inscribe_circle_tangent_length(direction, Y_AXIS, 1.0)
        with pytest.raises(ValueError):
            inscribe_circle_tangent_length(X_AXIS, direction, 1.0)

    def test_rejects_null_direction(self):
        with pytest.raises(ZeroDivisionError):
            inscribe_circle_tangent_length(Vec3(), Y_AXIS, 1.0)

    def test_rejects_invalid_types(self):
        with pytest.raises(TypeError):
            inscribe_circle_tangent_length(X_AXIS, Y_AXIS, "1.0")


class TestBasicTransformationValidation:
    def test_rejects_non_finite_inputs(self):
        with pytest.raises(ValueError):
            basic_transformation(move=(math.nan, 0, 0))
        with pytest.raises(ValueError):
            basic_transformation(scale=(1, math.inf, 1))
        with pytest.raises(ValueError):
            basic_transformation(z_rotation=math.nan)

    def test_rejects_invalid_types(self):
        with pytest.raises(TypeError):
            basic_transformation(move="invalid")
        with pytest.raises(TypeError):
            basic_transformation(z_rotation="0")


class TestHasMatrix3dStretchingValidation:
    def test_rejects_non_finite_directions(self):
        m = Matrix44()
        m[0, 0] = math.inf
        with pytest.raises(ValueError, match="non-finite directions"):
            has_matrix_3d_stretching(m)

    @pytest.mark.parametrize("scale", [(1, 1, 1), (2, 2, 2)])
    def test_uniform_scaling_is_not_stretching(self, scale):
        assert has_matrix_3d_stretching(Matrix44.scale(*scale)) is False

    @pytest.mark.parametrize("scale", [(2, 1, 1), (1, 2, 1), (1, 1, 2)])
    def test_non_uniform_scaling_is_stretching(self, scale):
        assert has_matrix_3d_stretching(Matrix44.scale(*scale)) is True

    def test_tolerance(self):
        assert has_matrix_3d_stretching(Matrix44.scale(1.0, 1.0 + 1e-10, 1.0)) is False
        assert has_matrix_3d_stretching(Matrix44.scale(1.0, 1.0 + 1e-8, 1.0)) is True


class TestPlanarAndNormalValidation:
    def test_is_planar_face_validates_tolerance(self):
        face = [(0, 0, 0), (1, 0, 0), (1, 1, 0), (0, 1, 0)]
        with pytest.raises(ValueError):
            is_planar_face(face, abs_tol=-1.0)
        with pytest.raises(ValueError):
            is_planar_face(face, abs_tol=math.nan)
        with pytest.raises(ValueError):
            is_planar_face(face, abs_tol=math.inf)
        with pytest.raises(TypeError):
            is_planar_face(face, abs_tol="1e-9")

    def test_is_planar_face_rejects_non_finite_vertex(self):
        face = [(0, 0, 0), (1, 0, 0), (math.nan, 1, 0)]
        with pytest.raises(ValueError):
            is_planar_face(face)

    def test_normal_vector_3p_rejects_non_finite_points(self):
        with pytest.raises(ValueError):
            normal_vector_3p((0, 0, 0), (math.nan, 0, 0), (0, 1, 0))
        with pytest.raises(ValueError):
            normal_vector_3p((0, 0, 0), (1, 0, 0), (0, math.inf, 0))

    def test_normal_vector_3p_keeps_degenerate_exception(self):
        with pytest.raises(ZeroDivisionError):
            normal_vector_3p((0, 0, 0), (1, 0, 0), (2, 0, 0))

    def test_safe_normal_vector_validation(self):
        with pytest.raises(ValueError, match="3 or more vertices required"):
            safe_normal_vector([(0, 0, 0), (1, 0, 0)])
        with pytest.raises(ValueError):
            safe_normal_vector([(0, 0, 0), (1, 0, 0), (math.nan, 1, 0)])


class TestPolygonIntersectionValidation:
    polygon = Vec3.list([(-1, -1, 1), (1, -1, 1), (1, 1, 1), (-1, 1, 1)])

    def test_intersection_line_line_validates_inputs(self):
        line1 = ((0, 0, 0), (2, 0, 0))
        line2 = ((1, -1, 0), (1, 1, 0))
        with pytest.raises(ValueError):
            intersection_line_line_3d(line1, line2, abs_tol=-1.0)
        with pytest.raises(ValueError):
            intersection_line_line_3d(line1, line2, abs_tol=math.inf)
        with pytest.raises(ValueError):
            intersection_line_line_3d(((math.nan, 0, 0), (2, 0, 0)), line2)
        with pytest.raises(ValueError):
            intersection_line_line_3d(line1, ((1, math.inf, 0), (1, 1, 0)))
        with pytest.raises(ValueError, match="exactly 2 points"):
            intersection_line_line_3d([(0, 0, 0)], line2)
        with pytest.raises(ValueError, match="exactly 2 points"):
            intersection_line_line_3d(line1, [(1, -1, 0), (1, 1, 0), (1, 2, 0)])

    def test_intersection_line_validates_inputs(self):
        with pytest.raises(ValueError):
            intersection_line_polygon_3d((math.nan, 0, 0), (0, 0, 5), self.polygon)
        with pytest.raises(ValueError):
            intersection_line_polygon_3d((0, 0, 0), (0, math.inf, 5), self.polygon)
        with pytest.raises(ValueError):
            intersection_line_polygon_3d(
                (0, 0, 0), (0, 0, 5), self.polygon, abs_tol=-1.0
            )
        with pytest.raises(ValueError):
            intersection_line_polygon_3d(
                (0, 0, 0), (0, 0, 5), self.polygon, abs_tol=math.inf
            )

    def test_intersection_ray_validates_inputs(self):
        with pytest.raises(ValueError):
            intersection_ray_polygon_3d((math.nan, 0, 0), Z_AXIS, self.polygon)
        with pytest.raises(ValueError):
            intersection_ray_polygon_3d((0, 0, 0), (0, math.inf, 0), self.polygon)
        with pytest.raises(ValueError):
            intersection_ray_polygon_3d((0, 0, 0), Z_AXIS, self.polygon, abs_tol=-1.0)
        with pytest.raises(ValueError):
            intersection_ray_polygon_3d(
                (0, 0, 0), Z_AXIS, self.polygon, abs_tol=math.inf
            )

    def test_rejects_short_polygon(self):
        with pytest.raises(ValueError, match="3 or more vertices required"):
            intersection_line_polygon_3d((0, 0, 0), (0, 0, 5), [(0, 0, 1), (1, 0, 1)])
        with pytest.raises(ValueError, match="3 or more vertices required"):
            intersection_ray_polygon_3d((0, 0, 0), Z_AXIS, [(0, 0, 1), (1, 0, 1)])


class TestFrontFacesValidation:
    def test_deduplicates_shared_edge_intersection(self):
        detector = Vec3.list([(-1, -1, 0), (1, -1, 0), (1, 1, 0), (-1, 1, 0)])
        left = Vec3.list([(-1, -1, 1), (0, -1, 1), (0, 1, 1), (-1, 1, 1)])
        right = Vec3.list([(0, -1, 1), (1, -1, 1), (1, 1, 1), (0, 1, 1)])
        assert front_faces_intersect_face_normal([left, right], detector) == 1

    def test_deduplicates_intersections_with_tolerance(self):
        detector = Vec3.list([(-1, -1, 0), (1, -1, 0), (1, 1, 0), (-1, 1, 0)])
        face1 = Vec3.list([(-1, -1, 1), (1, -1, 1), (1, 1, 1), (-1, 1, 1)])
        z = 1.0 + 1e-7
        face2 = Vec3.list([(-1, -1, z), (1, -1, z), (1, 1, z), (-1, 1, z)])
        assert front_faces_intersect_face_normal([face1, face2], detector) == 2
        assert (
            front_faces_intersect_face_normal([face1, face2], detector, abs_tol=1e-6)
            == 1
        )

    def test_ignores_short_faces(self):
        detector = Vec3.list([(-1, -1, 0), (1, -1, 0), (1, 1, 0), (-1, 1, 0)])
        face = Vec3.list([(-1, -1, 1), (1, -1, 1), (1, 1, 1), (-1, 1, 1)])
        short_face = [(-1, -1, 1), (1, -1, 1)]
        assert front_faces_intersect_face_normal([short_face, face], detector) == 1

    def test_validates_tolerance(self):
        face = [(0, 0, 0), (1, 0, 0), (1, 1, 0), (0, 1, 0)]
        with pytest.raises(ValueError):
            front_faces_intersect_face_normal([face], face, abs_tol=-1.0)
        with pytest.raises(ValueError):
            front_faces_intersect_face_normal([face], face, abs_tol=math.nan)
        with pytest.raises(ValueError):
            front_faces_intersect_face_normal([face], face, abs_tol=math.inf)
        with pytest.raises(ValueError):
            is_face_normal_pointing_outwards([face], face, abs_tol=-1.0)
        with pytest.raises(ValueError):
            is_face_normal_pointing_outwards([face], face, abs_tol=math.inf)

    def test_validates_face_vertices(self):
        face = [(0, 0, 0), (1, 0, 0), (math.nan, 1, 0), (0, 1, 0)]
        with pytest.raises(ValueError):
            front_faces_intersect_face_normal([face], face)


if __name__ == "__main__":
    pytest.main([__file__])
