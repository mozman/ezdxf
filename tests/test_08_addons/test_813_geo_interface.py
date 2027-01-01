#  Copyright (c) 2020-2026, Manfred Moitzi
#  License: MIT License
from typing import cast
import pytest
import copy
import json
import math
import ezdxf
from ezdxf.math import Vec3, Matrix44
from ezdxf.entities import (
    factory,
    Hatch,
    MPolygon,
    LWPolyline,
    BoundaryPathType,
)
from ezdxf.entities.polygon import DXFPolygon
from ezdxf.addons import geo
from ezdxf.lldxf import const
from ezdxf.render.forms import square, translate

EXTERIOR = [(0, 0), (10, 0), (10, 10), (0, 10), (0, 0)]
EXTERIOR_Z = [(0, 0, 1), (10, 0, 1), (10, 10, 1), (0, 10, 1), (0, 0, 1)]
HOLE1 = [(1, 1), (1, 2), (2, 2), (2, 1), (1, 1)]
HOLE2 = [(3, 3), (3, 4), (4, 4), (4, 3), (3, 3)]

POINT = {"type": "Point", "coordinates": (0, 0)}
POINT_Z = {"type": "Point", "coordinates": (0, 0, 1)}
LINE_STRING = {"type": "LineString", "coordinates": EXTERIOR}
LINE_STRING_Z = {"type": "LineString", "coordinates": EXTERIOR_Z}
POLYGON_0 = {"type": "Polygon", "coordinates": [EXTERIOR]}
POLYGON_0_Z = {"type": "Polygon", "coordinates": [EXTERIOR_Z]}
POLYGON_1 = {"type": "Polygon", "coordinates": [EXTERIOR, HOLE1]}
POLYGON_2 = {"type": "Polygon", "coordinates": [EXTERIOR, HOLE1, HOLE2]}
MULTI_POINT = {
    "type": "MultiPoint",
    "coordinates": EXTERIOR,
}
MULTI_POINT_Z = {
    "type": "MultiPoint",
    "coordinates": EXTERIOR_Z,
}
MULTI_LINE_STRING = {
    "type": "MultiLineString",
    "coordinates": [EXTERIOR, HOLE1, HOLE2],
}
MULTI_LINE_STRING_Z = {
    "type": "MultiLineString",
    "coordinates": [EXTERIOR_Z],
}
MULTI_POLYGON = {
    "type": "MultiPolygon",
    "coordinates": [
        [EXTERIOR],
        [EXTERIOR, HOLE1],
        [EXTERIOR, HOLE1, HOLE2],
    ],
}
MULTI_POLYGON_Z = {
    "type": "MultiPolygon",
    "coordinates": [[EXTERIOR_Z]],
}

GEOMETRY_COLLECTION = {
    "type": "GeometryCollection",
    "geometries": [
        POINT,
        LINE_STRING,
        POLYGON_0,
    ],
}
FEATURE_1 = {
    "type": "Feature",
    "prop0": "property",
    "geometry": LINE_STRING,
}
FEATURE_2 = {
    "type": "Feature",
    "prop0": "property",
    "geometry": LINE_STRING,
}

FEATURE_COLLECTION = {
    "type": "FeatureCollection",
    "features": [FEATURE_1, FEATURE_2],
}

FEATURE_PROPERTIES = {
    "type": "Feature",
    "properties": {"layer": "GeoJSON"},
    "geometry": LINE_STRING,
}

FEATURE_PROPERTIES_GC = {
    "type": "Feature",
    "properties": {"layer": "GeoJSON"},
    "geometry": GEOMETRY_COLLECTION,
}


@pytest.mark.parametrize(
    "points",
    [
        [],
        [(0, 0)],
        [(0, 0), (1, 0)],
    ],
)
def test_polygon_mapping_vertex_count_error(points):
    with pytest.raises(ValueError):
        geo.polygon_mapping(Vec3.list(points), [])


def test_polygon_mapping_does_not_mutate_input_points():
    # Clockwise exterior and counter-clockwise hole: both rings have to be
    # reversed and closed by polygon_mapping().
    exterior = Vec3.list([(0, 0), (0, 10), (10, 10), (10, 0)])
    hole = Vec3.list([(2, 2), (4, 2), (4, 4), (2, 4)])
    exterior_copy = list(exterior)
    hole_copy = list(hole)
    geo.polygon_mapping(exterior, [hole])
    assert exterior == exterior_copy
    assert hole == hole_copy


def test_map_dxf_point():
    point = factory.new("POINT", dxfattribs={"location": (0, 0)})
    assert geo.mapping(point) == {"type": "Point", "coordinates": (0, 0)}


def test_map_dxf_line():
    point = factory.new("LINE", dxfattribs={"start": (0, 0), "end": (1, 0)})
    assert geo.mapping(point) == {
        "type": "LineString",
        "coordinates": [(0, 0), (1, 0)],
    }


def test_map_polyline():
    pline = cast("Polyline", factory.new("POLYLINE"))
    pline.append_vertices([(0, 0), (1, 0), (1, 1)])
    pline.close()
    assert geo.mapping(pline) == {
        "type": "Polygon",
        "coordinates": ([(0, 0), (1, 0), (1, 1), (0, 0)], []),
    }
    assert geo.mapping(pline, force_line_string=True) == {
        "type": "LineString",
        "coordinates": [(0, 0), (1, 0), (1, 1), (0, 0)],
    }


@pytest.mark.parametrize("dxftype", ["HATCH", "MPOLYGON"])
def test_map_dxf_polygon(dxftype: str):
    hatch = cast(
        Hatch,
        factory.new(
            dxftype,
            dxfattribs={
                "hatch_style": 0,
            },
        ),
    )
    hatch.paths.add_polyline_path(EXTERIOR, flags=1)  # EXTERNAL
    hatch.paths.add_polyline_path(HOLE1, flags=0)  # DEFAULT
    hatch.paths.add_polyline_path(HOLE2, flags=0)  # DEFAULT
    m = geo.mapping(hatch)
    assert m["type"] == "Polygon"
    exterior, holes = m["coordinates"]
    assert len(exterior) == 5  # vertices
    assert len(holes) == 2
    assert len(holes[0]) == 5  # vertices
    assert len(holes[1]) == 5  # vertices


@pytest.mark.parametrize(
    "with_hole, force_line_string, geo_type",
    [
        (False, False, "Polygon"),
        (True, False, "Polygon"),
        (True, True, "MultiLineString"),
    ],
)
def test_map_mpolygon_with_offset(with_hole, force_line_string, geo_type):
    msp = ezdxf.new().modelspace()
    polygon = msp.add_mpolygon(
        dxfattribs={
            "offset_vector": (10, 20),
            "extrusion": (0, 0, -1),
            "elevation": (0, 0, 3),
        }
    )
    polygon.paths.add_polyline_path(EXTERIOR, flags=1)
    rings = [EXTERIOR]
    if with_hole:
        polygon.paths.add_polyline_path(HOLE1, flags=0)
        rings.append(HOLE1)

    mapping = geo.proxy(polygon, force_line_string=force_line_string).__geo_interface__
    assert mapping["type"] == geo_type
    assert [sorted(ring) for ring in mapping["coordinates"]] == [
        sorted((-x - 10, y + 20, -3) for x, y in ring) for ring in rings
    ]


def test_map_circle():
    circle = factory.new("CIRCLE")
    m = geo.mapping(circle)
    assert m["type"] == "Polygon"
    assert len(m["coordinates"][0]) == 8
    m = geo.mapping(circle, force_line_string=True)
    assert m["type"] == "LineString"


def test_map_arc():
    arc = factory.new(
        "ARC",
        dxfattribs={
            "start_angle": 0,
            "end_angle": 90,
        },
    )
    m = geo.mapping(arc)
    assert m["type"] == "LineString"
    assert len(m["coordinates"][0]) > 1


def test_arc_geo_proxy_wcs_to_crs():
    arc = factory.new(
        "ARC",
        dxfattribs={
            "start_angle": 0,
            "end_angle": 90,
        },
    )
    geo_proxy = geo.proxy(arc)
    geo_proxy.wcs_to_crs(Matrix44())
    assert len(geo_proxy.__geo_interface__["coordinates"][0]) > 1


@pytest.mark.parametrize(
    "entity",
    [
        {"type": "Point", "coordinates": (0, 0)},
        {"type": "LineString", "coordinates": [(0, 0), (1, 0)]},
        {"type": "MultiPoint", "coordinates": [(0, 0), (1, 0)]},
        {
            "type": "MultiLineString",
            "coordinates": [[(0, 0), (1, 0)], [(0, 0), (1, 0)]],
        },
        {
            "type": "Feature",
            "geometry": {"type": "Point", "coordinates": (0, 0)},
        },
        {
            "type": "GeometryCollection",
            "geometries": [{"type": "Point", "coordinates": (0, 0)}],
        },
        {
            "type": "FeatureCollection",
            "features": [
                {
                    "type": "Feature",
                    "geometry": {"type": "Point", "coordinates": (0, 0)},
                }
            ],
        },
    ],
)
def test_parse_types(entity):
    # Parser does basic structure validation and converts all coordinates into
    # Vec3 objects.
    assert geo.parse(entity) == entity


def test_parsing_type_error():
    with pytest.raises(TypeError):
        geo.parse({"type": "XXX"})


@pytest.mark.parametrize(
    "entity",
    [
        {"type": "Point"},  # no coordinates key
        {"type": "Point", "coordinates": None},  # no coordinates
        {"type": "Feature"},  # no geometry key
        {"type": "GeometryCollection"},  # no geometries key
        {"type": "FeatureCollection"},  # no features key
    ],
)
def test_parsing_value_error(entity):
    with pytest.raises(ValueError):
        geo.parse(entity)


def test_parse_polygon_without_holes():
    polygon = geo.parse(POLYGON_0)
    assert polygon["coordinates"] == (EXTERIOR, [])


def test_parse_polygon_1_hole():
    polygon = geo.parse(POLYGON_1)
    assert polygon["coordinates"] == (EXTERIOR, [HOLE1])


def test_parse_polygon_2_holes():
    polygon = geo.parse(POLYGON_2)
    assert polygon["coordinates"] == (EXTERIOR, [HOLE1, HOLE2])


def test_parse_geometry_collection():
    geometry_collection = geo.parse(GEOMETRY_COLLECTION)
    assert len(geometry_collection["geometries"]) == 3


def test_parse_feature():
    feature = geo.parse(FEATURE_1)
    assert feature["geometry"] == LINE_STRING


def test_feature_with_geometry_collection():
    feature = geo.parse(FEATURE_PROPERTIES_GC)
    geometry_collection = feature["geometry"]
    assert geometry_collection["type"] == "GeometryCollection"
    geometries = geometry_collection["geometries"]
    assert isinstance(geometries, list)


def test_parse_feature_collection():
    feature_collection = geo.parse(FEATURE_COLLECTION)
    assert len(feature_collection["features"]) == 2


def test_iter_feature_with_geometry_collection():
    gp = geo.GeoProxy(FEATURE_PROPERTIES_GC)
    entities = list(gp)
    assert len(entities) == 3


@pytest.mark.parametrize(
    "entity",
    [
        POINT,
        POINT_Z,
        LINE_STRING,
        LINE_STRING_Z,
        POLYGON_0,
        POLYGON_0_Z,
        POLYGON_1,
        POLYGON_2,
        GEOMETRY_COLLECTION,
        FEATURE_1,
        FEATURE_COLLECTION,
        MULTI_POINT,
        MULTI_POINT_Z,
        MULTI_LINE_STRING,
        MULTI_LINE_STRING_Z,
        MULTI_POLYGON,
        MULTI_POLYGON_Z,
    ],
)
def test_geo_interface_builder(entity):
    assert geo.GeoProxy.parse(entity).__geo_interface__ == entity


@pytest.mark.parametrize(
    "entity, expected_coords",
    [
        (
            {"type": "MultiPoint", "coordinates": [(0, 0), (0, 1, 1)]},
            [(0, 0, 0), (0, 1, 1)],
        ),
        (
            {"type": "LineString", "coordinates": [(0, 0), (0, 1, 1)]},
            [(0, 0, 0), (0, 1, 1)],
        ),
        (
            {"type": "MultiLineString", "coordinates": [[(0, 0), (0, 1, 1)]]},
            [[(0, 0, 0), (0, 1, 1)]],
        ),
        (
            {"type": "Polygon", "coordinates": [[(0, 0), (0, 1, 1)]]},
            [[(0, 0, 0), (0, 1, 1)]],
        ),
        (
            {"type": "MultiPolygon", "coordinates": [[[(0, 0), (0, 1, 1)]]]},
            [[[(0, 0, 0), (0, 1, 1)]]],
        ),
    ],
)
def test_geo_interface_builder_given_heterogeneous_z_returns_3d_geometry(
    entity, expected_coords
) -> None:
    """This test verifies that if a geometry contains at least one non-zero Z component,
    it is processed as a 3D geometry. The Z components that were not specified are
    set to 0.
    """
    assert (
        geo.GeoProxy.parse(entity).__geo_interface__["coordinates"] == expected_coords
    )


def test_point_to_dxf_entity():
    point = list(geo.dxf_entities(POINT))[0]
    assert point.dxftype() == "POINT"
    assert point.dxf.location == (0, 0)


def test_line_string_to_dxf_entity():
    res = cast(LWPolyline, list(geo.dxf_entities(LINE_STRING))[0])
    assert res.dxftype() == "LWPOLYLINE"
    assert list(res.vertices()) == Vec3.list(EXTERIOR)


@pytest.mark.parametrize("dxftype, polygon", [("HATCH", 1), ("MPOLYGON", 4)])
def test_polygon_without_holes_to_dxf_polygon(dxftype, polygon):
    entity = cast(DXFPolygon, list(geo.dxf_entities(POLYGON_0, polygon=polygon))[0])
    assert entity.dxftype() == dxftype
    assert len(entity.paths) == 1
    p = entity.paths[0]
    assert p.type == BoundaryPathType.POLYLINE
    assert p.vertices == Vec3.list(EXTERIOR)


@pytest.mark.parametrize("dxftype, polygon", [("HATCH", 1), ("MPOLYGON", 4)])
def test_polygon_with_holes_to_dxf_polygon(dxftype, polygon):
    entity = cast(DXFPolygon, list(geo.dxf_entities(POLYGON_2, polygon=polygon))[0])
    assert entity.dxftype() == dxftype
    assert len(entity.paths) == 3
    p = entity.paths[1]
    assert p.type == BoundaryPathType.POLYLINE
    assert p.vertices == Vec3.list(HOLE1)
    p = entity.paths[2]
    assert p.type == BoundaryPathType.POLYLINE
    assert p.vertices == Vec3.list(HOLE2)


@pytest.mark.parametrize(
    "polygon", [geo.PolygonConversion.HATCH, geo.PolygonConversion.MPOLYGON]
)
def test_polygon_heights_are_not_bulges(polygon):
    hole = [(x, y, 1) for x, y in HOLE1]
    mapping = {"type": "Polygon", "coordinates": [EXTERIOR_Z, hole]}
    (entity,) = geo.dxf_entities(mapping, polygon=polygon)

    assert entity.paths[0].vertices == [(x, y, 0) for x, y in EXTERIOR]
    assert entity.paths[1].vertices == [(x, y, 0) for x, y in HOLE1]


def test_mpolygon_supports_fill_and_border_color():
    attribs = {"color": 2, "fill_color": 3}
    mpolygon = cast(
        MPolygon,
        list(geo.dxf_entities(POLYGON_2, polygon=4, dxfattribs=attribs))[0],
    )
    assert mpolygon.dxftype() == "MPOLYGON"
    assert mpolygon.dxf.color == 2
    assert mpolygon.dxf.fill_color == 3


def test_geometry_collection_to_dxf_entities():
    collection = list(geo.dxf_entities(GEOMETRY_COLLECTION))
    assert len(collection) == 3


def test_feature_to_dxf_entities():
    entities = list(geo.dxf_entities(FEATURE_1))
    assert entities[0].dxftype() == "LWPOLYLINE"


def test_feature_collection_to_dxf_entities():
    collection = list(geo.dxf_entities(FEATURE_COLLECTION))
    assert len(collection) == 2
    assert collection[0].dxftype() == "LWPOLYLINE"


def test_dxf_entities_post_process_properties():
    entities = list(
        geo.dxf_entities(FEATURE_PROPERTIES, post_process=geo.assign_layers)
    )
    polyline = entities[0]
    assert polyline.dxf.layer == "GeoJSON"


def test_dxf_entities_from_geometry_collection_post_process_properties():
    entities = list(
        geo.dxf_entities(FEATURE_PROPERTIES_GC, post_process=geo.assign_layers)
    )
    assert len(entities) == 3
    for e in entities:
        assert e.dxf.layer == "GeoJSON"


@pytest.mark.parametrize(
    "deg, coords",
    [
        [(15, 47), (1669792.36, 5910809.62)],
        [(-15, 47), (-1669792.36, 5910809.62)],
        [(15, -47), (1669792.36, -5910809.62)],
        [(-15, -47), (-1669792.36, -5910809.62)],
        [(0, 0), (0, 0)],
    ],
)
def test_common_WGS84_projection(deg, coords):
    projected = geo.wgs84_4326_to_3395(Vec3(deg))
    assert projected.round(2).isclose(coords)
    # inverse projection
    assert geo.wgs84_3395_to_4326(projected).isclose(deg)


def validate(p: geo.GeoProxy):
    return p.geotype == "Point"


@pytest.mark.parametrize(
    "entity,type_",
    [
        [POINT, "Point"],
        [LINE_STRING, None],
        [POLYGON_0, None],
        [MULTI_POINT, "MultiPoint"],
        [MULTI_LINE_STRING, None],
        [MULTI_POLYGON, None],
        [FEATURE_1, None],
    ],
)
def test_filter_function_single_entity(entity, type_):
    p = geo.GeoProxy(copy.deepcopy(entity))
    p.filter(validate)
    assert p.geotype == type_


def test_filter_function_geometrie_collection():
    p = geo.GeoProxy(copy.deepcopy(GEOMETRY_COLLECTION))
    p.filter(validate)
    assert p.geotype == "GeometryCollection"
    assert p.root["geometries"] == [POINT]

    gc2 = copy.deepcopy(GEOMETRY_COLLECTION)
    gc2["geometries"] = [LINE_STRING, POLYGON_0]
    p = geo.GeoProxy(gc2)
    p.filter(validate)
    assert p.geotype is None


def test_filter_function_feature_collection():
    fc1 = copy.deepcopy(FEATURE_COLLECTION)
    point_feature = copy.deepcopy(FEATURE_1)
    point_feature["geometry"] = POINT
    fc1["features"].append(point_feature)
    p = geo.GeoProxy(fc1)
    p.filter(validate)
    assert p.geotype == "FeatureCollection"
    assert p.root["features"] == [point_feature]

    p = geo.GeoProxy(copy.deepcopy(FEATURE_COLLECTION))
    p.filter(validate)
    assert p.geotype is None


class TestFeatureWithoutGeometry:
    """The geometry of an unlocated feature is null, see RFC 7946, section 3.2."""

    FEATURE = {"type": "Feature", "properties": {"name": "unlocated"}, "geometry": None}
    POINT_FEATURE = {"type": "Feature", "properties": {}, "geometry": POINT}

    @pytest.fixture
    def proxy(self) -> geo.GeoProxy:
        return geo.GeoProxy.parse(
            {
                "type": "FeatureCollection",
                "features": [self.FEATURE, self.POINT_FEATURE],
            }
        )

    def test_export_keeps_the_feature(self, proxy):
        features = proxy.__geo_interface__["features"]
        assert features[0] == self.FEATURE
        assert features[1]["geometry"]["type"] == "Point"

    def test_export_single_feature(self):
        proxy = geo.GeoProxy.parse(self.FEATURE)
        assert proxy.__geo_interface__ == self.FEATURE

    def test_iter_skips_the_feature(self, proxy):
        assert [geometry["type"] for geometry in proxy] == ["Point"]

    def test_to_dxf_entities_skips_the_feature(self, proxy):
        assert [e.dxftype() for e in proxy.to_dxf_entities()] == ["POINT"]

    def test_apply_transforms_the_other_features(self, proxy):
        proxy.apply(lambda v: v + Vec3(1, 2))
        location = next(iter(proxy))["coordinates"]
        assert location.isclose(Vec3(POINT["coordinates"]) + Vec3(1, 2))

    def test_filter_removes_the_feature(self, proxy):
        proxy.filter(lambda p: True)
        features = proxy.root["features"]
        assert len(features) == 1
        assert features[0]["geometry"]["type"] == "Point"


@pytest.mark.parametrize("places", [2, 9])
def test_places_are_used_for_all_types(places):
    point = {"type": "Point", "coordinates": Vec3(9.123456789012, 47.123456789012)}
    expected = (round(9.123456789012, places), round(47.123456789012, places))
    feature = {"type": "Feature", "properties": {}, "geometry": point}
    features = {"type": "FeatureCollection", "features": [feature]}
    geometries = {"type": "GeometryCollection", "geometries": [point]}

    def export(mapping):
        return geo.GeoProxy(mapping, places=places).__geo_interface__

    assert export(point)["coordinates"] == expected
    assert export(feature)["geometry"]["coordinates"] == expected
    assert export(features)["features"][0]["geometry"]["coordinates"] == expected
    assert export(geometries)["geometries"][0]["coordinates"] == expected


def test_polygon_from_hatch_hole_in_hole():
    hatch = factory.new("HATCH")
    paths = hatch.paths
    paths.add_polyline_path(square(10), flags=1)
    paths.add_polyline_path(translate(square(8), (1, 1)), flags=0)
    paths.add_polyline_path(translate(square(6), (2, 2)), flags=0)
    mapping = geo.proxy(hatch).__geo_interface__
    assert mapping["type"] == "Polygon"
    assert len(mapping["coordinates"]) == 2, "inner hole should be removed"

    mapping = geo.proxy(hatch, force_line_string=True).__geo_interface__
    assert mapping["type"] == "MultiLineString"
    assert len(mapping["coordinates"]) == 3, "inner hole should not be removed"


def test_three_polygons_from_one_hatch():
    hatch = factory.new("HATCH")
    paths = hatch.paths
    paths.add_polyline_path(square(1), flags=1)
    paths.add_polyline_path(translate(square(1), (3, 1)), flags=1)
    paths.add_polyline_path(translate(square(1), (6, 2)), flags=1)
    mapping = geo.proxy(hatch).__geo_interface__
    assert mapping["type"] == "MultiPolygon"
    assert len(mapping["coordinates"]) == 3


def other_exterior():
    return [(x + 12, y) for x, y in EXTERIOR]


def hatch_with_two_exterior_paths() -> Hatch:
    hatch = Hatch()
    hatch.dxf.hatch_style = const.HATCH_STYLE_IGNORE
    hatch.paths.add_polyline_path(EXTERIOR, flags=const.BOUNDARY_PATH_EXTERNAL)
    hatch.paths.add_polyline_path(HOLE1, flags=const.BOUNDARY_PATH_OUTERMOST)
    hatch.paths.add_polyline_path(other_exterior(), flags=const.BOUNDARY_PATH_EXTERNAL)
    hatch.paths.add_polyline_path(HOLE2, flags=const.BOUNDARY_PATH_DEFAULT)
    return hatch


def test_hatch_style_ignore_keeps_separate_external_paths_as_MultiLineString():
    hatch = hatch_with_two_exterior_paths()
    mapping = geo.proxy(hatch, force_line_string=True).__geo_interface__

    assert mapping["type"] == "MultiLineString"
    assert sorted(mapping["coordinates"]) == [EXTERIOR, other_exterior()]


def test_hatch_style_ignore_keeps_separate_external_paths_as_MultiPolygon():
    hatch = hatch_with_two_exterior_paths()
    mapping = geo.proxy(hatch, force_line_string=False).__geo_interface__

    assert mapping["type"] == "MultiPolygon"
    assert sorted(mapping["coordinates"]) == [[EXTERIOR], [other_exterior()]]


def test_hatch_style_ignore_keeps_nested_external_path_as_hole():
    hatch = factory.new("HATCH", dxfattribs={"hatch_style": const.HATCH_STYLE_IGNORE})
    hatch.paths.add_polyline_path(HOLE1, flags=const.BOUNDARY_PATH_EXTERNAL)
    hatch.paths.add_polyline_path(EXTERIOR, flags=const.BOUNDARY_PATH_EXTERNAL)

    mapping = geo.proxy(hatch).__geo_interface__
    assert mapping["type"] == "Polygon"
    assert mapping["coordinates"] == [EXTERIOR, HOLE1]


@pytest.mark.parametrize(
    "force_line_string, geo_type", [(False, "MultiPolygon"), (True, "MultiLineString")]
)
def test_serialize_iterable_of_multipart_hatches(force_line_string, geo_type):
    hatch = hatch_with_two_exterior_paths()
    hatch.dxf.hatch_style = const.HATCH_STYLE_NESTED
    hatches = [hatch, hatch.copy().translate(30, 0, 0)]
    mapping = geo.proxy(
        iter(hatches), force_line_string=force_line_string
    ).__geo_interface__
    assert json.loads(json.dumps(mapping))["type"] == geo_type
    assert mapping["coordinates"] == [
        part
        for entity in hatches
        for part in geo.proxy(
            entity, force_line_string=force_line_string
        ).__geo_interface__["coordinates"]
    ]


@pytest.mark.parametrize(
    "radius",
    [
        pytest.param(0.04999999, id="less-than-half-of-flattening-distance"),
        pytest.param(0.05, id="half-of-flattening-distance"),
        pytest.param(0.05000001, id="more-than-half-of-flattening-distance"),
    ],
)
def test_from_dxf_entities_given_arc_returns_linestring(radius: float) -> None:
    drawing = ezdxf.new()
    msp = drawing.modelspace()
    arc = msp.add_arc(
        center=(0, 0, 0),
        radius=radius,
        start_angle=0,
        end_angle=90,
    )
    proxy = geo.GeoProxy.from_dxf_entities(arc, distance=geo.MAX_FLATTENING_DISTANCE)
    assert proxy.__geo_interface__["type"] == "LineString"


@pytest.mark.parametrize(
    "dms, dd",
    [
        ((33, 51, 36), 33.86),
        ((-33, 51, 36), -33.86),
        ((-33, -51, -36), -33.86),
        ((0, -30, 0), -0.5),
        ((-0.0, 30, 0), -0.5),
        ((33, -51, 36), -33.86),
        ((33, "51", "36"), 33.86),
        ((33, "-51", "-36"), -33.86),
    ],
)
def test_dms2dd_negative_degrees(dms, dd):
    assert geo.dms2dd(*dms) == pytest.approx(dd)


@pytest.mark.parametrize("dd, degrees", [(33.86, 33), (-33.86, -33), (-0.86, -0.0)])
def test_dd2dms_negative_degrees(dd, degrees):
    d, m, s = geo.dd2dms(dd)
    assert (d, m, s) == pytest.approx((degrees, 51, 36))
    assert math.copysign(1, d) == math.copysign(1, degrees)
    assert geo.dms2dd(d, m, s) == pytest.approx(dd)


if __name__ == "__main__":
    pytest.main([__file__])
