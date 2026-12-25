#  Copyright (c) 2022, Manfred Moitzi
#  License: MIT License
from typing import Iterable, Sequence, List
from decimal import Decimal
from fractions import Fraction
import random
import pytest
import math
from functools import partial
from ezdxf.math import Vec2, Vec3, BoundingBox2d, area, UVec
from ezdxf.render import forms
from ezdxf.math._mapbox_earcut import earcut as _py_earcut, linked_list
from ezdxf.math.triangulation import mapbox_earcut_2d, mapbox_earcut_3d

CYTHON = "Cython"
try:
    from ezdxf.acc.mapbox_earcut import earcut as _cy_earcut
except ImportError:
    CYTHON = "CPython"
    _cy_earcut = None

needs_cython = pytest.mark.skipif(
    CYTHON == "CPython", reason="Cython extension is not available"
)


def earcut_driver(
    exterior: Iterable[UVec],
    holes: Iterable[Iterable[UVec]] = None,
    func=_py_earcut,
) -> List[Sequence[Vec2]]:
    points: List[Vec2] = Vec2.list(exterior)
    if len(points) == 0:
        return []
    holes_: List[List[Vec2]] = []
    if holes:
        holes_ = [Vec2.list(hole) for hole in holes]
    return func(points, holes_)


py_earcut = partial(earcut_driver, func=_py_earcut)
functions = [py_earcut]
names = ["CPython"]

RAW_FUNCTIONS = [pytest.param(_py_earcut, id="CPython")]
if CYTHON != "CPython":
    cy_earcut = partial(earcut_driver, func=_cy_earcut)
    functions.append(cy_earcut)
    names.append(CYTHON)
    RAW_FUNCTIONS.append(pytest.param(_cy_earcut, id=CYTHON))


class _Point:
    __slots__ = ("x", "y")

    def __init__(self, x, y):
        self.x = x
        self.y = y


def _points(coords):
    return [_Point(x, y) for x, y in coords]


def _square(size=4.0, center=True):
    return [_Point(v.x, v.y) for v in forms.square(size, center=center)]


def _gear(reverse=False):
    points = [
        _Point(v.x, v.y)
        for v in forms.gear(
            32, top_width=1, bottom_width=3, height=2, outside_radius=10
        )
    ]
    return list(reversed(points)) if reverse else points


def _triangle_signature(triangles):
    return [[(point.x, point.y) for point in triangle] for triangle in triangles]


def _assert_exact_parity(exterior, holes=None):
    if _cy_earcut is None:
        pytest.skip("Cython extension is not available")
    holes = [] if holes is None else holes
    py_triangles = _py_earcut(exterior, holes)
    cy_triangles = _cy_earcut(exterior, holes)
    assert _triangle_signature(py_triangles) == _triangle_signature(cy_triangles)
    return py_triangles


def total_area(triangles: Iterable[Sequence[Vec2]]):
    area = 0.0
    sides = []
    for triangle in triangles:
        sides.clear()
        for i in range(3):
            pt = triangle[i]
            pt2 = triangle[(i + 1) % 3]
            sides.append(pt.distance(pt2))
        a, b, c = sides
        area += 0.25 * math.sqrt((a + b + c) * (-a + b + c) * (a - b + c) * (a + b - c))
    return area


@pytest.mark.parametrize("earcut", functions, ids=names)
def test_triangulate_ccw_square(earcut):
    square = forms.square(2)
    triangles = earcut(square)
    assert len(triangles) == 2
    assert total_area(triangles) == pytest.approx(4.0)


@pytest.mark.parametrize("earcut", functions, ids=names)
def test_triangulate_cw_square(earcut):
    square = list(reversed(forms.square(2)))
    triangles = earcut(square)
    assert len(triangles) == 2
    assert total_area(triangles) == pytest.approx(4.0)


@pytest.mark.parametrize("earcut", functions, ids=names)
def test_triangulate_concave_gear_shape(earcut):
    square = list(
        forms.gear(32, top_width=1, bottom_width=3, height=2, outside_radius=10)
    )
    triangles = earcut(square)
    assert len(triangles) == 126
    assert total_area(triangles) == pytest.approx(265.17899685816224)


@pytest.mark.parametrize("earcut", functions, ids=names)
def test_triangulate_square_with_square_hole(earcut):
    square = forms.square(4, center=True)
    hole = forms.square(2, center=True)
    triangles = earcut(square, holes=[hole])
    assert len(triangles) == 8
    assert total_area(triangles) == pytest.approx(16.0 - 4.0)


@pytest.mark.parametrize("earcut", functions, ids=names)
def test_triangulate_square_with_two_holes(earcut):
    square = list(forms.square(4, center=True))
    hole0 = list(forms.translate(forms.square(1, center=True), (-1, -1)))
    hole1 = list(forms.translate(forms.square(1, center=True), (1, 1)))
    holes = [hole0, hole1]
    triangles = earcut(square, holes=holes)
    assert len(triangles) == 14
    assert total_area(triangles) == pytest.approx(16.0 - 2.0)


@pytest.mark.parametrize("earcut", functions, ids=names)
def test_triangulate_square_with_steiner_point(earcut):
    square = forms.square(4, center=True)
    steiner_point = [(0, 0)]  # defined as a hole with a single point
    triangles = earcut(square, holes=[steiner_point])
    assert len(triangles) == 4
    assert total_area(triangles) == pytest.approx(16.0)


@pytest.mark.parametrize("earcut", functions, ids=names)
def test_empty_exterior(earcut):
    triangles = list(earcut([]))
    assert len(triangles) == 0


@pytest.mark.parametrize("earcut", functions, ids=names)
def test_empty_holes(earcut):
    square = forms.square(2)
    assert len(earcut(square, [[]])) == 2


def test_empty_hole_matches_no_hole():
    square = _square(2, center=False)
    assert _triangle_signature(_py_earcut(square, [[]])) == _triangle_signature(
        _py_earcut(square, [])
    )


@pytest.mark.parametrize("earcut", functions, ids=names)
def test_polygon_data0(polygon_data0, earcut):
    data = polygon_data0
    triangles = list(earcut(data.vertices))
    area0 = area(data.vertices)
    area1 = total_area(triangles)
    absolute_error = abs(area0 - area1)

    assert math.isclose(
        area0, area1
    ), "{}: area absolute error ({:.3f} - {:.3f} = {:.6f})".format(
        data.name,
        area0,
        area1,
        absolute_error,
    )
    bbox0 = BoundingBox2d(data.vertices)
    bbox1 = BoundingBox2d()
    for t in triangles:
        bbox1.extend(t)
    assert bbox0.extmin.isclose(bbox1.extmin)
    assert bbox0.extmax.isclose(bbox1.extmax)


@pytest.mark.parametrize("earcut", functions, ids=names)
def test_triangulate_cw_exterior_with_hole(earcut):
    exterior = list(reversed(forms.square(4, center=True)))
    hole = forms.square(2, center=True)
    triangles = earcut(exterior, holes=[hole])
    assert len(triangles) == 8
    assert total_area(triangles) == pytest.approx(12.0)


@pytest.mark.parametrize("earcut", functions, ids=names)
def test_triangulate_cw_gear_with_hole(earcut):
    gear = list(
        reversed(
            list(
                forms.gear(32, top_width=1, bottom_width=3, height=2, outside_radius=10)
            )
        )
    )
    hole = forms.square(2, center=True)
    triangles = earcut(gear, holes=[hole])
    assert len(triangles) == 132
    assert total_area(triangles) == pytest.approx(265.17899685816224 - 4.0)


def test_linked_list_indices_in_reversed_ring():
    points = _points([(0, 0), (1, 0), (1, 1), (0, 1)])
    ring = linked_list(points, 10, ccw=False)
    assert ring is not None
    indices = {}
    first = ring.next
    node = first
    while True:
        indices[node.i] = node.point
        node = node.next
        if node is first:
            break
    assert indices == {10 + i: point for i, point in enumerate(points)}


@pytest.mark.parametrize("earcut", functions, ids=names)
def test_reject_two_point_hole(earcut):
    with pytest.raises(ValueError, match="Steiner point"):
        earcut([(0, 0), (4, 0), (4, 4), (0, 4)], [[(1, 1), (2, 2)]])


@pytest.mark.parametrize("earcut", RAW_FUNCTIONS)
def test_reject_two_point_hole_raw(earcut):
    with pytest.raises(ValueError, match="Steiner point"):
        earcut(_square(), [[_Point(1, 1), _Point(2, 2)]])


@pytest.mark.parametrize("earcut", RAW_FUNCTIONS)
def test_requires_list_rings(earcut):
    exterior = _square()
    with pytest.raises(TypeError, match="exterior must be a list"):
        earcut(tuple(exterior), [])
    with pytest.raises(TypeError, match="holes must be a list"):
        earcut(exterior, None)
    with pytest.raises(TypeError, match="holes must be a list"):
        earcut(exterior, tuple())
    with pytest.raises(TypeError, match="each hole must be a list"):
        earcut(exterior, [tuple(_square(2))])
    with pytest.raises(TypeError, match="each hole must be a list"):
        earcut(exterior, [None])


@pytest.mark.parametrize("earcut", RAW_FUNCTIONS)
@pytest.mark.parametrize(
    "bad_value",
    [
        math.nan,
        math.inf,
        -math.inf,
        Decimal("NaN"),
        Decimal("Infinity"),
        Decimal("-Infinity"),
        10**400,
    ],
)
def test_reject_non_finite_coordinates(earcut, bad_value):
    exterior = _square()
    exterior[1].x = bad_value
    with pytest.raises(ValueError, match="must be real number"):
        earcut(exterior, [])

    hole = [_Point(1, 1), _Point(2, 1), _Point(2, 2), _Point(1, 2)]
    hole[1].y = bad_value
    with pytest.raises(ValueError, match="must be real number"):
        earcut(_square(), [hole])


@pytest.mark.parametrize("earcut", RAW_FUNCTIONS)
@pytest.mark.parametrize(
    "bad_value",
    [
        "1.0",
        b"1.0",
        bytearray(b"1.0"),
        1 + 2j,
        None,
        [1.0],
        {"x": 1.0},
        object(),
    ],
)
def test_reject_non_numeric_coordinates(earcut, bad_value):
    exterior = _square()
    exterior[1].x = bad_value
    with pytest.raises(TypeError, match="must be real number"):
        earcut(exterior, [])

    hole = [_Point(1, 1), _Point(2, 1), _Point(2, 2), _Point(1, 2)]
    hole[1].y = bad_value
    with pytest.raises(TypeError, match="must be real number"):
        earcut(_square(), [hole])


@needs_cython
def test_coordinate_validation_errors_match():
    for bad_value in ("1.0", math.nan, math.inf, 10**400, None, 1 + 2j):
        exterior = _square()
        exterior[1].x = bad_value
        errors = []
        for func in (_py_earcut, _cy_earcut):
            with pytest.raises((TypeError, ValueError)) as exc_info:
                func(exterior, [])
            errors.append((type(exc_info.value), str(exc_info.value)))
        assert errors[0] == errors[1]


class _IndexOnly:
    def __index__(self):
        return 2


class _CustomFloat:
    def __float__(self):
        return 2.0


@pytest.mark.parametrize("earcut", RAW_FUNCTIONS)
def test_accepts_real_numeric_coordinates_and_preserves_points(earcut):
    exterior = [
        _Point(Decimal("0"), Fraction(0, 1)),
        _Point(_IndexOnly(), 0),
        _Point(2.0, _CustomFloat()),
        _Point(0, 2),
    ]
    triangles = earcut(exterior, [])
    assert len(triangles) == 2
    input_ids = {id(point) for point in exterior}
    output_ids = {id(point) for triangle in triangles for point in triangle}
    assert output_ids == input_ids


@pytest.mark.parametrize("earcut", RAW_FUNCTIONS)
def test_reject_invalid_hole_coordinates_with_empty_exterior(earcut):
    hole = [_Point(1, 1), _Point(math.nan, 1), _Point(2, 2), _Point(1, 2)]
    with pytest.raises(ValueError, match="must be real number"):
        earcut([], [hole])


@pytest.mark.parametrize("earcut", RAW_FUNCTIONS)
def test_hashed_path_handles_hole_outside_exterior_bbox(earcut):
    exterior = [_Point(v.x, v.y) for v in forms.circle(100, radius=10)]
    hole = [_Point(v.x + 10.0, v.y) for v in forms.square(6.0, center=True)]
    triangles = earcut(exterior, [hole])
    assert len(triangles) > 0


PARITY_CORPUS = [
    pytest.param("ccw-square", _square(2, center=False), [], id="ccw-square"),
    pytest.param(
        "cw-square",
        list(reversed(_square(2, center=False))),
        [],
        id="cw-square",
    ),
    pytest.param(
        "ccw-square-with-hole",
        _square(),
        [_square(2)],
        id="ccw-square-with-hole",
    ),
    pytest.param(
        "cw-exterior-with-hole",
        list(reversed(_square())),
        [list(reversed(_square(2)))],
        id="cw-exterior-with-hole",
    ),
    pytest.param(
        "two-holes",
        _square(),
        [
            [
                _Point(x - 1.0, y - 1.0)
                for x, y in [(-0.5, -0.5), (0.5, -0.5), (0.5, 0.5), (-0.5, 0.5)]
            ],
            [
                _Point(x + 1.0, y + 1.0)
                for x, y in [(-0.5, -0.5), (0.5, -0.5), (0.5, 0.5), (-0.5, 0.5)]
            ],
        ],
        id="two-holes",
    ),
    pytest.param(
        "steiner-point",
        _square(),
        [[_Point(0, 0)]],
        id="steiner-point",
    ),
    pytest.param(
        "collinear-duplicate",
        _points([(0, 0), (1, 0), (2, 0), (2, 2), (0, 2), (0, 0)]),
        [],
        id="collinear-duplicate",
    ),
    pytest.param(
        "self-intersecting-bowtie",
        _points([(0, 0), (2, 2), (2, 0), (0, 2)]),
        [],
        id="self-intersecting-bowtie",
    ),
    pytest.param(
        "self-intersecting-star",
        _points(
            [
                (
                    math.cos(2 * math.pi * ((i * 2) % 11) / 11),
                    math.sin(2 * math.pi * ((i * 2) % 11) / 11),
                )
                for i in range(11)
            ]
        ),
        [],
        id="self-intersecting-star",
    ),
    pytest.param(
        "hashed-gear-with-hole",
        _gear(),
        [_square(2)],
        id="hashed-gear-with-hole",
    ),
    pytest.param(
        "hashed-cw-gear-with-hole",
        _gear(reverse=True),
        [_square(2)],
        id="hashed-cw-gear-with-hole",
    ),
    pytest.param(
        "hashed-hole-outside-bbox",
        [_Point(v.x, v.y) for v in forms.circle(100, radius=10)],
        [[_Point(v.x + 10.0, v.y) for v in forms.square(6.0, center=True)]],
        id="hashed-hole-outside-bbox",
    ),
    pytest.param(
        "empty-hole",
        _square(),
        [[]],
        id="empty-hole",
    ),
    pytest.param(
        "empty-exterior",
        [],
        [],
        id="empty-exterior",
    ),
]


@needs_cython
@pytest.mark.parametrize("name, exterior, holes", PARITY_CORPUS)
def test_exact_python_cython_parity(name, exterior, holes):
    _assert_exact_parity(exterior, holes)


@needs_cython
@pytest.mark.parametrize("seed", range(10))
def test_exact_python_cython_parity_seeded_random(seed):
    rng = random.Random(seed)
    count = rng.randint(5, 40)
    base_angle = rng.uniform(0.0, math.tau)
    exterior = []
    for i in range(count):
        angle = base_angle + math.tau * i / count + rng.uniform(-0.02, 0.02)
        radius = rng.uniform(5.0, 10.0)
        exterior.append(_Point(math.cos(angle) * radius, math.sin(angle) * radius))
    holes = []
    for _ in range(rng.randint(0, 2)):
        hole_count = rng.randint(3, 8)
        cx = rng.uniform(-0.3, 0.3)
        cy = rng.uniform(-0.3, 0.3)
        radius = rng.uniform(0.1, 0.4)
        holes.append(
            [
                _Point(
                    cx + radius * math.cos(2 * math.pi * j / hole_count),
                    cy + radius * math.sin(2 * math.pi * j / hole_count),
                )
                for j in range(hole_count)
            ]
        )
    _assert_exact_parity(exterior, holes)

    if seed % 2 == 0:
        self_intersecting = [
            _Point(rng.uniform(-10.0, 10.0), rng.uniform(-10.0, 10.0))
            for _ in range(30)
        ]
        _assert_exact_parity(self_intersecting, [])


def test_stress_iterative_split_has_no_recursion_error():
    rng = random.Random(1234)
    exterior = [
        _Point(rng.uniform(-10.0, 10.0), rng.uniform(-10.0, 10.0)) for _ in range(1000)
    ]
    triangles = _py_earcut(exterior, [])
    assert len(triangles) > 0
    if _cy_earcut is not None:
        _assert_exact_parity(exterior, [])


def test_mapbox_earcut_2d_validates_holes_with_empty_exterior():
    with pytest.raises(ValueError, match="Steiner point"):
        mapbox_earcut_2d([], [[Vec2(1, 1), Vec2(2, 2)]])


def test_mapbox_earcut_2d_accepts_valid_hole_with_empty_exterior():
    hole = [Vec2(1, 1), Vec2(2, 1), Vec2(1, 2)]
    assert mapbox_earcut_2d([], [hole]) == []


def test_mapbox_earcut_3d_triangle_with_hole():
    exterior = [Vec3(0, 0, 0), Vec3(1, 0, 0), Vec3(0, 1, 0)]
    hole = [Vec3(0.1, 0.1, 0), Vec3(0.2, 0.1, 0), Vec3(0.15, 0.2, 0)]
    triangles = list(mapbox_earcut_3d(exterior, [hole]))
    assert len(triangles) == 6
    assert total_area(triangles) == pytest.approx(0.5 - 0.005)


def test_mapbox_earcut_3d_triangle_with_empty_hole():
    exterior = [Vec3(0, 0, 0), Vec3(1, 0, 0), Vec3(0, 1, 0)]
    triangles = list(mapbox_earcut_3d(exterior, [[]]))
    assert len(triangles) == 1
    assert total_area(triangles) == pytest.approx(0.5)
    assert triangles == list(mapbox_earcut_3d(exterior))


def test_mapbox_earcut_3d_degenerate_triangle_with_empty_hole():
    exterior = [Vec3(0, 0, 0), Vec3(1, 0, 0), Vec3(2, 0, 0)]
    assert list(mapbox_earcut_3d(exterior, [[]])) == list(mapbox_earcut_3d(exterior))


def test_mapbox_earcut_3d_rejects_two_point_hole():
    exterior = [Vec3(0, 0, 0), Vec3(1, 0, 0), Vec3(0, 1, 0)]
    hole = [Vec3(0.1, 0.1, 0), Vec3(0.2, 0.1, 0)]
    with pytest.raises(ValueError, match="Steiner point"):
        list(mapbox_earcut_3d(exterior, [hole]))


def test_mapbox_earcut_3d_degenerate_exterior_rejects_two_point_hole():
    exterior = [Vec3(0, 0, 0), Vec3(1, 0, 0), Vec3(2, 0, 0)]
    hole = [Vec3(0.1, 0.1, 0), Vec3(0.2, 0.1, 0)]
    with pytest.raises(ValueError, match="Steiner point"):
        list(mapbox_earcut_3d(exterior, [hole]))


def test_mapbox_earcut_3d_degenerate_exterior_with_valid_hole():
    exterior = [Vec3(0, 0, 0), Vec3(1, 0, 0), Vec3(2, 0, 0)]
    hole = [Vec3(0.1, 0.1, 0), Vec3(0.2, 0.1, 0), Vec3(0.15, 0.2, 0)]
    with pytest.raises(ZeroDivisionError):
        list(mapbox_earcut_3d(exterior, [hole]))


@pytest.mark.parametrize(
    "exterior",
    [
        [],
        [Vec3(0, 0, 0), Vec3(1, 0, 0)],
    ],
)
def test_mapbox_earcut_3d_validates_holes_for_short_exterior(exterior):
    hole = [Vec3(0.1, 0.1, 0), Vec3(0.2, 0.1, 0)]
    with pytest.raises(ValueError, match="Steiner point"):
        list(mapbox_earcut_3d(exterior, [hole]))


@pytest.mark.parametrize(
    "bad_value",
    [
        math.nan,
        math.inf,
        -math.inf,
        10**400,
        Decimal("NaN"),
        Decimal("Infinity"),
        Decimal("-Infinity"),
    ],
)
def test_mapbox_earcut_wrappers_reject_non_finite_coordinates(bad_value):
    with pytest.raises(ValueError, match="must have finite coordinates"):
        mapbox_earcut_2d([(0, 0), (bad_value, 0), (0, 1)])
    with pytest.raises(ValueError, match="must have finite coordinates"):
        mapbox_earcut_2d([(0, 0), (1, 0), (0, 1)], [[(0, 0), (bad_value, 0), (0, 1)]])
    with pytest.raises(ValueError, match="must have finite coordinates"):
        list(mapbox_earcut_3d([(0, 0, 0), (bad_value, 0, 0), (0, 1, 0)]))
    with pytest.raises(ValueError, match="must have finite coordinates"):
        list(
            mapbox_earcut_3d(
                [(0, 0, 0), (1, 0, 0), (0, 1, 0)],
                [[(0, 0, 0), (bad_value, 0, 0), (0, 1, 0)]],
            )
        )


@pytest.mark.parametrize("bad_value", [math.nan, math.inf, -math.inf])
def test_mapbox_earcut_wrappers_reject_constructed_non_finite_vectors(bad_value):
    with pytest.raises(ValueError, match="must have finite coordinates"):
        mapbox_earcut_2d([Vec2(0, 0), Vec2(bad_value, 0), Vec2(0, 1)])
    with pytest.raises(ValueError, match="must have finite coordinates"):
        mapbox_earcut_2d(
            [Vec2(0, 0), Vec2(1, 0), Vec2(0, 1)],
            [[Vec2(0, 0), Vec2(bad_value, 0), Vec2(0, 1)]],
        )
    with pytest.raises(ValueError, match="must have finite coordinates"):
        list(mapbox_earcut_3d([Vec3(0, 0, 0), Vec3(bad_value, 0, 0), Vec3(0, 1, 0)]))
    with pytest.raises(ValueError, match="must have finite coordinates"):
        list(
            mapbox_earcut_3d(
                [Vec3(0, 0, 0), Vec3(1, 0, 0), Vec3(0, 1, 0)],
                [[Vec3(0, 0, 0), Vec3(bad_value, 0, 0), Vec3(0, 1, 0)]],
            )
        )


def test_module_all_exports_only_earcut():
    import ezdxf.math._mapbox_earcut as py_module

    assert py_module.__all__ == ["earcut"]
    if CYTHON != "CPython":
        import ezdxf.acc.mapbox_earcut as cy_module

        assert cy_module.__all__ == ["earcut"]


if __name__ == "__main__":
    pytest.main([__file__])
