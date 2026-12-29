# Copyright (c) 2024, Manfred Moitzi
# License: MIT License
from typing import Any
import pytest

from ezdxf.math import Vec2
from ezdxf.addons.drawing.backend import BackendProperties, BkPoints2d, BkPath2d
from ezdxf.addons.drawing import json
from ezdxf import path


def test_properties():
    backend = json.GeoJSONBackend()
    properties = BackendProperties(color="#ff0000", lineweight=0.25, layer="One")
    backend.draw_point(Vec2(13, 17), properties)
    result = backend.get_json_data()
    assert result["type"] == "FeatureCollection"
    point = result["features"][0]
    assert point["type"] == "Feature"
    assert point["properties"]["color"] == "#ff0000"
    assert point["properties"]["stroke-width"] == 0.25
    assert point["properties"]["layer"] == "One"
    assert point["geometry"] == {"type": "Point", "coordinates": [13, 17]}


def no_properties(color: str, stroke_width: float, layer: str) -> dict[str, Any]:
    return {}


class TestGeoJSONBackendNoProperties:
    @pytest.fixture
    def backend(self):
        return json.GeoJSONBackend(properties_maker=no_properties)

    @pytest.fixture
    def properties(self):
        return BackendProperties(color="#ff0000", lineweight=0.25, layer="One")

    def test_draw_point(
        self, backend: json.GeoJSONBackend, properties: BackendProperties
    ):
        backend.draw_point(Vec2(13, 17), properties)
        result = backend.get_json_data()
        assert result["type"] == "GeometryCollection"
        point = result["geometries"][0]
        assert point["type"] == "Point"
        assert point["coordinates"] == [13, 17]

    def test_draw_solid_lines(
        self, backend: json.GeoJSONBackend, properties: BackendProperties
    ):
        backend.draw_solid_lines(
            [
                (Vec2(0, 0), Vec2(1, 0)),
                (Vec2(2, 0), Vec2(3, 0)),
                (Vec2(4, 0), Vec2(5, 0)),
            ],
            properties,
        )
        result = backend.get_json_data()
        lines = result["geometries"][0]
        assert lines["type"] == "MultiLineString"
        assert lines["coordinates"] == [
            ((0, 0), (1, 0)),
            ((2, 0), (3, 0)),
            ((4, 0), (5, 0)),
        ]

    def test_draw_path(
        self, backend: json.GeoJSONBackend, properties: BackendProperties
    ):
        p = path.Path((2, 2))
        p.line_to((4, 2))
        p.curve3_to((8, 2), (6, 3))
        p.curve4_to((11, 2), (9, 3), (10, 3))

        backend.draw_path(BkPath2d(p), properties)
        result = backend.get_json_data()
        json_path = result["geometries"][0]
        assert json_path["type"] == "LineString"
        coordinates = json_path["coordinates"]

        assert coordinates[0] == (2, 2)
        assert coordinates[-1] == (11, 2)

    @pytest.mark.parametrize("multi_path", [False, True])
    def test_draw_filled_paths_with_two_holes(self, backend, properties, multi_path):
        exterior = [(0, 0), (12, 0), (12, 8), (0, 8), (0, 0)]
        left = [(1, 1), (5, 1), (5, 7), (1, 7), (1, 1)]
        right = [(7, 2), (11, 2), (11, 6), (7, 6), (7, 2)]
        paths = [path.from_vertices(ring) for ring in (exterior, left, right)]
        if multi_path:
            paths = [path.to_multi_path(paths)]

        backend.draw_filled_paths(map(BkPath2d, paths), properties)
        geometry = backend.get_json_data()["geometries"][0]
        assert geometry["type"] == "MultiPolygon"
        (polygon,) = geometry["coordinates"]
        assert polygon[0] == exterior
        assert sorted(polygon[1:]) == [left[::-1], right[::-1]]

    def test_separate_exterior_in_a_notch(self, backend, properties):
        outline = [(0, 0), (12, 0), (12, 4), (4, 4), (4, 10), (0, 10), (0, 0)]
        other = [(6, 6), (10, 6), (10, 9), (6, 9), (6, 6)]
        paths = [BkPath2d(path.from_vertices(r)) for r in (other, outline)]
        backend.draw_filled_paths(paths, properties)
        geometry = backend.get_json_data()["geometries"][0]
        assert geometry["coordinates"] == [[outline], [other]]

    def test_concave_hole_with_center_outside_the_exterior(self, backend, properties):
        outline = [(0, 0), (12, 0), (12, 4), (4, 4), (4, 10), (0, 10), (0, 0)]
        hole = [(1, 1), (11, 1), (11, 3), (3, 3), (3, 9), (1, 9), (1, 1)]
        paths = [BkPath2d(path.from_vertices(r)) for r in (outline, hole)]
        backend.draw_filled_paths(paths, properties)
        geometry = backend.get_json_data()["geometries"][0]
        assert geometry["coordinates"] == [[outline, hole[::-1]]]

    def test_island_in_a_hole_is_a_separate_polygon(self, backend, properties):
        def ring(a, b):
            return [(a, a), (b, a), (b, b), (a, b), (a, a)]

        rings = [ring(0, 10), ring(1, 9), ring(2, 8), ring(3, 7)]
        paths = [BkPath2d(path.from_vertices(r)) for r in rings]
        backend.draw_filled_paths(paths, properties)
        geometry = backend.get_json_data()["geometries"][0]
        assert geometry["coordinates"] == [
            [rings[0], rings[1][::-1]],
            [rings[2], rings[3][::-1]],
        ]

    def test_draw_filled_polygon(
        self, backend: json.GeoJSONBackend, properties: BackendProperties
    ):
        polygon = BkPoints2d(Vec2.list([(0, 0), (2, 0), (1, 1)]))
        backend.draw_filled_polygon(polygon, properties)
        result = backend.get_json_data()
        json_polygon = result["geometries"][0]
        assert json_polygon["type"] == "Polygon"
        assert json_polygon["coordinates"] == [[(0, 0), (2, 0), (1, 1), (0, 0)]]


if __name__ == "__main__":
    pytest.main([__file__])
