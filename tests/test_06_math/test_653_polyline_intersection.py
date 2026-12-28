#  Copyright (c) 2022, Manfred Moitzi
#  License: MIT License

import math

import pytest
from ezdxf.math import (
    intersect_polylines_2d,
    intersect_polylines_3d,
    Vec2,
    Vec3,
    ConstructionEllipse,
    BSpline,
)
from ezdxf.render import forms


class TestIntersectPolylines2d:
    def test_intersecting_single_segments(self):
        pline1 = Vec2.list([(0, 1), (2, 1)])
        pline2 = Vec2.list([(1, 0), (1, 2)])
        res = intersect_polylines_2d(pline1, pline2)
        assert len(res) == 1
        assert res[0].isclose(Vec2(1, 1))

    def test_none_intersecting_single_segments(self):
        pline1 = Vec2.list([(0, 0), (2, 0)])
        pline2 = Vec2.list([(0, 1), (2, 1)])
        res = intersect_polylines_2d(pline1, pline2)
        assert len(res) == 0

    def test_intersecting_cross(self):
        pline1 = Vec2.list([(0, 1), (1, 1), (2, 1)])
        pline2 = Vec2.list([(1, 0), (1, 1), (1, 2)])
        res = intersect_polylines_2d(pline1, pline2)
        assert len(res) == 1
        assert res[0].isclose(Vec2(1, 1))

    def test_intersecting_x_cross(self):
        pline1 = Vec2.list([(0, 0), (1, 1), (2, 2)])
        pline2 = Vec2.list([(2, 0), (1, 1), (0, 2)])
        res = intersect_polylines_2d(pline1, pline2)
        assert len(res) == 1
        assert res[0].isclose(Vec2(1, 1))

    def test_intersecting_zig_zag_lines(self):
        pline1 = Vec2.list([(0, 0), (2, 2), (4, 0), (6, 2), (8, 0)])
        pline2 = Vec2.list([(0, 2), (2, 0), (4, 2), (6, 0), (8, 2)])
        res = intersect_polylines_2d(pline1, pline2)
        assert len(res) == 4
        res.sort()  # do not rely on any order
        assert res[0].isclose(Vec2(1, 1))
        assert res[1].isclose(Vec2(3, 1))
        assert res[2].isclose(Vec2(5, 1))
        assert res[3].isclose(Vec2(7, 1))

    def test_zig_zag_lines_with_common_vertices(self):
        pline1 = Vec2.list([(0, 0), (2, 2), (4, 0), (6, 2), (8, 0)])
        pline2 = Vec2.list([(0, 4), (2, 2), (4, 4), (6, 2), (8, 4)])
        res = intersect_polylines_2d(pline1, pline2)
        assert len(res) == 2
        res.sort()  # do not rely on any order
        assert res[0].isclose(Vec2(2, 2))
        assert res[1].isclose(Vec2(6, 2))

    def test_complex_ellipse_with_spline_intersection(self):
        ellipse = ConstructionEllipse(center=(0, 0), major_axis=(3, 0), ratio=0.5)
        bspline = BSpline([(-4, -4), (-2, -1), (2, 1), (4, 4)])
        p1 = ellipse.flattening(distance=0.01)
        p2 = bspline.flattening(distance=0.01)
        res = intersect_polylines_2d(Vec2.list(p1), Vec2.list(p2))
        assert len(res) == 2

    def test_intersecting_squares(self):
        square1 = forms.close_polygon(forms.square(2.0))
        square2 = forms.translate(square1, (1, 1))
        res = intersect_polylines_2d(Vec2.list(square1), Vec2.list(square2))
        assert len(res) == 2
        res.sort()
        assert res[0].isclose(Vec2(1, 2))
        assert res[1].isclose(Vec2(2, 1))

    def test_squares_with_common_corner_vertex(self):
        square1 = forms.close_polygon(forms.square(2.0))
        square2 = forms.translate(square1, (2, 2))
        res = intersect_polylines_2d(Vec2.list(square1), Vec2.list(square2))
        assert len(res) == 1
        assert res[0].isclose(Vec2(2, 2))

    def test_coincident_common_segment(self):
        """The common segment does not create intersection points.
        Same as intersection of coincident lines!
        """
        pline1 = Vec2.list([(1, 1), (2, 1)])
        pline2 = Vec2.list([(1, 1), (2, 1)])
        res = intersect_polylines_2d(pline1, pline2)
        assert len(res) == 0

    def test_coincident_common_last_segment(self):
        """The common segment does not create intersection points, but the
        preceding segment does.
        """
        pline1 = Vec2.list([(0, 0), (1, 1), (2, 1)])
        pline2 = Vec2.list([(0, 2), (1, 1), (2, 1)])
        res = intersect_polylines_2d(pline1, pline2)
        assert len(res) == 1
        assert res[0].isclose(Vec2(1, 1))

    def test_coincident_common_intermediate_segment(self):
        """The common segment does not create intersection points, but the
        preceding and the following segment does.
        """
        pline1 = Vec2.list([(0, 0), (1, 1), (2, 1), (3, 0)])
        pline2 = Vec2.list([(0, 2), (1, 1), (2, 1), (3, 2)])
        res = intersect_polylines_2d(pline1, pline2)
        assert len(res) == 2
        res.sort()
        assert res[0].isclose(Vec2(1, 1))
        assert res[1].isclose(Vec2(2, 1))

    def test_zero_length_segment_does_not_fail(self):
        pline1 = Vec2.list([(0, 1), (1, 1), (1, 1), (2, 1)])
        pline2 = Vec2.list([(1, 0), (1, 2)])
        res = intersect_polylines_2d(pline1, pline2)
        assert len(res) == 1
        assert res[0].isclose(Vec2(1, 1))

    def test_deduplication_uses_local_geometry_at_large_coordinates(self):
        base = 1e7
        pline1 = Vec2.list([(base, base), (base + 2.0, base)])
        pline2 = Vec2.list(
            [
                (base + 0.5, base - 1.0),
                (base + 0.5, base + 1.0),
                (base + 0.502, base + 1.0),
                (base + 0.502, base - 1.0),
            ]
        )
        res = intersect_polylines_2d(pline1, pline2)
        assert len(res) == 2
        res.sort()
        assert res[0].isclose((base + 0.5, base))
        assert res[1].isclose((base + 0.502, base))

    def test_endpoint_tolerance_is_applied_consistently(self):
        pline1 = Vec2.list([(0, 0), (1, 0)])
        pline2 = Vec2.list([(1 + 5e-13, -1), (1 + 5e-13, 1)])
        res = intersect_polylines_2d(pline1, pline2, rel_tol=0.0, abs_tol=1e-12)
        assert len(res) == 1
        assert res[0].isclose((1, 0))
        assert intersect_polylines_2d(pline1, pline2, rel_tol=0.0, abs_tol=1e-14) == []

    def test_local_origin_intersection_at_large_coordinates(self):
        base = 1e7
        pline1 = Vec2.list([(base, base), (base + 0.1, base + 0.05)])
        pline2 = Vec2.list([(base + 0.02, base - 0.01), (base + 0.04, base + 0.03)])
        res = intersect_polylines_2d(pline1, pline2)
        assert len(res) == 1
        expected = (base + 1.0 / 30.0, base + 1.0 / 60.0)
        assert res[0].isclose(expected, rel_tol=0.0, abs_tol=1e-7)

    @pytest.mark.parametrize(
        "p1, p2, message",
        [
            (
                [(0, 0), (math.nan, 0)],
                [(0, 0), (1, 1)],
                "^p1 must have finite coordinates$",
            ),
            (
                [(0, 0), (1, 0)],
                [(0, 0), (math.inf, 1)],
                "^p2 must have finite coordinates$",
            ),
        ],
    )
    def test_rejects_non_finite_points(self, p1, p2, message):
        with pytest.raises(ValueError, match=message):
            intersect_polylines_2d(Vec2.list(p1), Vec2.list(p2))

    @pytest.mark.parametrize(
        "kwargs, message",
        [
            ({"rel_tol": -1.0}, "^rel_tol must be non-negative$"),
            ({"abs_tol": -1.0}, "^abs_tol must be non-negative$"),
            ({"rel_tol": math.nan}, "^rel_tol must be real number, not NaN$"),
            (
                {"abs_tol": math.inf},
                "^abs_tol must be real number, not infinite value$",
            ),
        ],
    )
    def test_rejects_invalid_tolerances(self, kwargs, message):
        with pytest.raises(ValueError, match=message):
            intersect_polylines_2d(
                Vec2.list([(0, 0), (1, 0)]),
                Vec2.list([(0, 0), (1, 1)]),
                **kwargs,
            )


class TestIntersectPolylines3d:
    """
    The 3D line intersection function is tested in test suite 614.

    The basic polyline intersection algorithm is tested in class TestIntersectPolylines2d.

    This class tests only if the function intersect_polylines_3d() is implemented.

    """

    def test_intersecting_single_segments(self):
        pline1 = Vec3.list([(0, 1), (2, 1)])
        pline2 = Vec3.list([(1, 0), (1, 2)])
        res = intersect_polylines_3d(pline1, pline2)
        assert len(res) == 1
        assert res[0].isclose(Vec3(1, 1))

    def test_intersecting_single_vertical_segment(self):
        pline1 = Vec3.list([(0, 0, 0), (2, 0, 0)])
        pline2 = Vec3.list([(1, 0, 0), (1, 0, 1)])
        res = intersect_polylines_3d(pline1, pline2)
        assert len(res) == 1
        assert res[0].isclose(Vec3(1, 0))

    def test_none_intersecting_single_segments(self):
        pline1 = Vec3.list([(0, 0), (2, 0)])
        pline2 = Vec3.list([(0, 1), (2, 1)])
        res = intersect_polylines_3d(pline1, pline2)
        assert len(res) == 0

    def test_zero_length_segment_does_not_fail(self):
        pline1 = Vec3.list([(0, 1, 0), (1, 1, 0), (1, 1, 0), (2, 1, 0)])
        pline2 = Vec3.list([(1, 0, 0), (1, 2, 0)])
        res = intersect_polylines_3d(pline1, pline2)
        assert len(res) == 1
        assert res[0].isclose((1, 1, 0))

    def test_deduplication_uses_local_geometry_at_large_coordinates(self):
        base = 1e7
        pline1 = Vec3.list([(base, base, 0), (base + 2.0, base, 0)])
        pline2 = Vec3.list(
            [
                (base + 0.5, base - 1.0, 0),
                (base + 0.5, base + 1.0, 0),
                (base + 0.502, base + 1.0, 0),
                (base + 0.502, base - 1.0, 0),
            ]
        )
        res = intersect_polylines_3d(pline1, pline2)
        assert len(res) == 2
        res.sort()
        assert res[0].isclose((base + 0.5, base, 0))
        assert res[1].isclose((base + 0.502, base, 0))

    def test_endpoint_tolerance_is_applied_consistently(self):
        pline1 = Vec3.list([(0, 0, 0), (1, 0, 0)])
        pline2 = Vec3.list([(1 + 5e-13, -1, 0), (1 + 5e-13, 1, 0)])
        res = intersect_polylines_3d(pline1, pline2, rel_tol=0.0, abs_tol=1e-12)
        assert len(res) == 1
        assert res[0].isclose((1, 0, 0))
        assert intersect_polylines_3d(pline1, pline2, rel_tol=0.0, abs_tol=1e-14) == []

    def test_local_origin_intersection_at_large_coordinates(self):
        base = 1e7
        pline1 = Vec3.list([(base, base, 0), (base + 0.1, base + 0.05, 0)])
        pline2 = Vec3.list(
            [(base + 0.02, base - 0.01, 0), (base + 0.04, base + 0.03, 0)]
        )
        res = intersect_polylines_3d(pline1, pline2)
        assert len(res) == 1
        expected = (base + 1.0 / 30.0, base + 1.0 / 60.0, 0.0)
        assert res[0].isclose(expected, rel_tol=0.0, abs_tol=1e-7)

    def test_local_origin_intersection_with_varying_z_at_large_coordinates(self):
        base = 1e7
        expected = Vec3(base + 1.0 / 30.0, base + 1.0 / 60.0, base + 0.007)
        pline1 = Vec3.list(
            [
                expected + (-0.03, -0.01, 0.004),
                expected + (0.03, 0.01, -0.004),
            ]
        )
        pline2 = Vec3.list(
            [
                expected + (-0.01, 0.02, 0.005),
                expected + (0.01, -0.02, -0.005),
            ]
        )
        res = intersect_polylines_3d(pline1, pline2)
        assert len(res) == 1
        assert res[0].isclose(expected, rel_tol=0.0, abs_tol=1e-7)

    def test_rejects_non_finite_points(self):
        with pytest.raises(ValueError, match="^p1 must have finite coordinates$"):
            intersect_polylines_3d(
                [(0, 0, math.nan), (1, 0, 0)],
                [(0, 0, 0), (1, 0, 0)],
            )
        with pytest.raises(ValueError, match="^p2 must have finite coordinates$"):
            intersect_polylines_3d(
                [(0, 0, 0), (1, 0, 0)],
                [(0, 0, 0), (1, 0, math.inf)],
            )

    def test_rejects_invalid_tolerances(self):
        with pytest.raises(ValueError, match="^rel_tol must be non-negative$"):
            intersect_polylines_3d(
                [(0, 0, 0), (1, 0, 0)],
                [(0, 0, 0), (1, 0, 0)],
                rel_tol=-1.0,
            )
        with pytest.raises(ValueError, match="^abs_tol must be non-negative$"):
            intersect_polylines_3d(
                [(0, 0, 0), (1, 0, 0)],
                [(0, 0, 0), (1, 0, 0)],
                abs_tol=-1.0,
            )


if __name__ == "__main__":
    pytest.main([__file__])
