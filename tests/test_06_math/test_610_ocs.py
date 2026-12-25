# Copyright (c) 2018 Manfred Moitzi
# License: MIT License
"""
CIRCLE    Layer: "LAYER-5"
Color: 5 (blue)    Linetype: "BYLAYER"
center point, (-9.56460754, 8.44764172, 9.97894327)

CIRCLE    Layer: "LAYER-4"
Color: 4 (cyan)    Linetype: "BYLAYER"
center point, (-1.60085321, 9.29648008, 1.85322122)

CIRCLE    Layer: "LAYER-3"
Color: 3 (green)    Linetype: "BYLAYER"
center point, (-3.56027455, 9.08762984, 3.85249348)

CIRCLE    Layer: "LAYER-2"
Color: 2 (yellow)    Linetype: "BYLAYER"
center point, (-5.53851623, 8.87677359, 5.87096886)

Extrusion direction relative to UCS: X=0.70819791  Y=0.07548520  Z=0.70196702

"""
import math

import numpy as np
import pytest

from ezdxf.math import OCS, Matrix44, Vec3, X_AXIS, Y_AXIS, Z_AXIS

EXTRUSION = (0.7081979129501316, 0.0754851955385861, 0.7019670229772758)


class Layout:
    def __init__(self):
        self.lines = []

    def add_line(self, start, end, dxfattribs):
        self.lines.append((start, end, dxfattribs))


def is_close_points(p1, p2, places=6):
    for v1, v2 in zip(p1, p2):
        if not round(v1, places) == round(v2, places):
            return False
    return True


def test_wcs_to_ocs():
    ocs = OCS(EXTRUSION)
    assert is_close_points(
        ocs.from_wcs((-9.56460754, 8.44764172, 9.97894327)),
        (9.41378764657076, 13.15481838975576, 0.8689258932616031),
        places=6,
    )
    assert is_close_points(
        ocs.from_wcs((-1.60085321, 9.29648008, 1.85322122)),
        (9.41378764657076, 1.745643639268379, 0.8689258932616031),
        places=6,
    )
    assert is_close_points(
        ocs.from_wcs((-3.56027455, 9.08762984, 3.85249348)),
        (9.41378764657076, 4.552784531093068, 0.8689258932616031),
        places=6,
    )
    assert is_close_points(
        ocs.from_wcs((-5.53851623, 8.87677359, 5.87096886)),
        (9.41378764657076, 7.386888158025531, 0.8689258932616031),
        places=6,
    )


def test_ocs_to_wcs():
    ocs = OCS(EXTRUSION)
    wcs = ocs.to_wcs((9.41378764657076, 13.15481838975576, 0.8689258932616031))
    assert is_close_points(
        wcs,
        (-9.56460754, 8.44764172, 9.97894327),
        places=6,
    )
    assert is_close_points(
        ocs.to_wcs((9.41378764657076, 1.745643639268379, 0.8689258932616031)),
        (-1.60085321, 9.29648008, 1.85322122),
        places=6,
    )
    assert is_close_points(
        ocs.to_wcs((9.41378764657076, 4.552784531093068, 0.8689258932616031)),
        (-3.56027455, 9.08762984, 3.85249348),
        places=6,
    )
    assert is_close_points(
        ocs.to_wcs((9.41378764657076, 7.386888158025531, 0.8689258932616031)),
        (-5.53851623, 8.87677359, 5.87096886),
        places=6,
    )


def test_matrix44_to_ocs():
    ocs = OCS(EXTRUSION)
    matrix = Matrix44.ucs(ocs.ux, ocs.uy, ocs.uz)
    assert is_close_points(
        matrix.ocs_from_wcs(Vec3(-9.56460754, 8.44764172, 9.97894327)),
        (9.41378764657076, 13.15481838975576, 0.8689258932616031),
        places=6,
    )


def test_matrix44_to_wcs():
    ocs = OCS(EXTRUSION)
    matrix = Matrix44.ucs(ocs.ux, ocs.uy, ocs.uz)
    assert is_close_points(
        matrix.ocs_to_wcs(
            Vec3(9.41378764657076, 13.15481838975576, 0.8689258932616031)
        ),
        (-9.56460754, 8.44764172, 9.97894327),
        places=6,
    )


def test_wcs_aligned_ocs_has_identity_matrix():
    ocs = OCS()
    assert ocs.transform is False
    assert tuple(ocs.matrix) == tuple(Matrix44())
    assert ocs.ux == X_AXIS
    assert ocs.uy == Y_AXIS
    assert ocs.uz == Z_AXIS


@pytest.mark.parametrize(
    "extrusion",
    [
        (0, 0, 0),
        (math.nan, 0, 0),
        (0, math.inf, 0),
        (0, 0, -math.inf),
    ],
)
def test_rejects_invalid_extrusion(extrusion):
    with pytest.raises(ValueError):
        OCS(extrusion)


def test_rejects_invalid_extrusion_type():
    with pytest.raises(TypeError):
        OCS("not a vector")


def test_rejects_non_finite_points():
    ocs = OCS(EXTRUSION)
    with pytest.raises(ValueError):
        ocs.from_wcs((math.nan, 0, 0))
    with pytest.raises(ValueError):
        ocs.to_wcs((0, math.inf, 0))
    with pytest.raises(ValueError):
        list(ocs.points_from_wcs([(0, 0, 0), (math.nan, 0, 0)]))
    with pytest.raises(ValueError):
        list(ocs.points_to_wcs([(0, 0, 0), (0, 0, -math.inf)]))


def test_batch_point_transformations():
    ocs = OCS(EXTRUSION)
    points = [
        (-9.56460754, 8.44764172, 9.97894327),
        (-1.60085321, 9.29648008, 1.85322122),
        (-3.56027455, 9.08762984, 3.85249348),
    ]
    ocs_points = list(ocs.points_from_wcs(points))
    expected = [ocs.from_wcs(point) for point in points]
    assert all(a.isclose(b) for a, b in zip(ocs_points, expected))

    wcs_points = list(ocs.points_to_wcs(ocs_points))
    assert all(a.isclose(b, abs_tol=1e-9) for a, b in zip(wcs_points, points))


def test_batch_point_transformations_accept_numpy_arrays():
    ocs = OCS(EXTRUSION)
    data = np.array(
        [
            [-9.56460754, 8.44764172, 9.97894327, 99.0],
            [-1.60085321, 9.29648008, 1.85322122, 98.0],
        ],
        dtype=np.float64,
    )
    expected = [ocs.from_wcs(row[:3]) for row in data]
    result = list(ocs.points_from_wcs(data))
    assert all(a.isclose(b) for a, b in zip(result, expected))

    two_columns = np.array([[1.0, 2.0], [3.0, 4.0]], dtype=np.float64)
    result = list(ocs.points_to_wcs(two_columns))
    expected = [ocs.to_wcs((1, 2, 0)), ocs.to_wcs((3, 4, 0))]
    assert all(a.isclose(b) for a, b in zip(result, expected))


def test_batch_point_transformations_do_not_mutate_input():
    ocs = OCS(EXTRUSION)
    data = np.array([(1.0, 2.0, 3.0, 99.0), (4.0, 5.0, 6.0, 98.0)], dtype=np.float64)
    view = data[:, :3]
    assert not view.flags.c_contiguous
    expected = view.copy()
    result = list(ocs.points_from_wcs(view))
    assert len(result) == 2
    assert np.array_equal(view, expected)


def test_batch_point_transformations_ndarray_matches_list_input():
    ocs = OCS(EXTRUSION)
    points = [
        (-9.56460754, 8.44764172, 9.97894327),
        (-1.60085321, 9.29648008, 1.85322122),
        (-3.56027455, 9.08762984, 3.85249348),
    ]
    array = np.array(points, dtype=np.float64)
    for method_name in ("points_from_wcs", "points_to_wcs"):
        method = getattr(ocs, method_name)
        expected = list(method(points))
        result = list(method(array))
        assert all(a.isclose(b) for a, b in zip(result, expected))


@pytest.mark.parametrize("method_name", ["points_from_wcs", "points_to_wcs"])
def test_batch_point_transformations_validate_before_yield(method_name):
    ocs = OCS(EXTRUSION)
    method = getattr(ocs, method_name)
    with pytest.raises(ValueError):
        next(method([(0, 0, 0), (math.nan, 0, 0)]))
    bad_array = np.array([(0.0, 0.0, 0.0), (math.inf, 0.0, 0.0)])
    with pytest.raises(ValueError):
        next(method(bad_array))


def test_arbitrary_axis_algorithm_threshold():
    below = Vec3(1.0 / 64.0 - 1e-4, 0, 1).normalize()
    above = Vec3(1.0 / 64.0 + 1e-4, 0, 1).normalize()
    assert abs(below.x) < 1.0 / 64.0
    assert abs(above.x) > 1.0 / 64.0

    expected_below = Y_AXIS.cross(below).normalize()
    expected_above = Z_AXIS.cross(above).normalize()
    assert OCS(below).ux.isclose(expected_below)
    assert OCS(above).ux.isclose(expected_above)
    assert not OCS(below).ux.isclose(expected_above)
    assert not OCS(above).ux.isclose(expected_below)


def test_extrusion_tolerance_uses_explicit_module_constants():
    near_wcs = OCS((1e-13, 0, 1))
    assert near_wcs.transform is False
    assert tuple(near_wcs.matrix) == tuple(Matrix44())

    near_wcs_outside = OCS((1e-11, 0, 1))
    assert near_wcs_outside.transform is True
    assert tuple(near_wcs_outside.matrix) != tuple(Matrix44())


@pytest.mark.parametrize("scale", [1e-320, 1e-308, 1e308])
@pytest.mark.parametrize("direction", [X_AXIS, Y_AXIS, Z_AXIS, -Z_AXIS, Vec3(1, 1, 0)])
def test_extreme_extrusion_magnitudes(scale, direction):
    reference = OCS(direction)
    ocs = OCS(direction * scale)
    assert all(math.isfinite(value) for value in ocs.matrix)
    assert ocs.ux.isclose(reference.ux)
    assert ocs.uy.isclose(reference.uy)
    assert ocs.uz.isclose(reference.uz)


def test_render_axis():
    layout = Layout()
    ocs = OCS(EXTRUSION)
    ocs.render_axis(layout, length=2)
    assert len(layout.lines) == 3
    assert [line[2]["color"] for line in layout.lines] == [1, 3, 5]


def test_render_axis_validates_length_and_colors():
    layout = Layout()
    ocs = OCS()
    with pytest.raises(ValueError):
        ocs.render_axis(layout, length=math.nan)
    with pytest.raises(ValueError):
        ocs.render_axis(layout, colors=(1, 3))
