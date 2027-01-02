# Copyright (c) 2020-2024, Manfred Moitzi
# License: MIT License

import math
import sys

import pytest
import ezdxf
from ezdxf.enums import TextEntityAlignment
from ezdxf.lldxf import const
from ezdxf.math import BoundingBox, Matrix44, Vec2, Vec3
from ezdxf.addons.drawing import RenderContext, Frontend
from ezdxf.addons.drawing.config import Configuration
from ezdxf.addons.drawing.frontend import UniversalFrontend, max_hatch_intersections
from ezdxf.addons.drawing.properties import BackendProperties, Properties

from ezdxf.addons.drawing.backend import Backend, BkPath2d
from ezdxf.addons.drawing.debug_backend import BasicBackend, PathBackend
from ezdxf.addons.drawing.pipeline import RenderPipeline2d
from ezdxf.entities import DXFGraphic
from ezdxf.layouts import Modelspace
from ezdxf.render import hatching
from ezdxf.render.forms import cube
from ezdxf import xclip


class ClippingTrackingPipeline(RenderPipeline2d):
    """Subclass of RenderPipeline2d that tracks push/pop clipping calls."""

    def __init__(self, backend):
        super().__init__(backend)
        self.push_count = 0
        self.pop_count = 0

    def push_clipping_shape(self, shape, transform):
        self.push_count += 1
        super().push_clipping_shape(shape, transform)

    def pop_clipping_shape(self):
        self.pop_count += 1
        super().pop_clipping_shape()


class ClippingTestFrontend(Frontend):
    """Frontend using ClippingTrackingPipeline for testing push/pop balance."""

    def __init__(self, ctx, backend):
        pipeline = ClippingTrackingPipeline(backend)
        # Call UniversalFrontend.__init__ directly to bypass Frontend.__init__
        # which would create a plain RenderPipeline2d, overwriting our tracking one.
        UniversalFrontend.__init__(self, ctx, pipeline)
        self.out = backend

    @property
    def stack_depth(self) -> int:
        return self.pipeline.clipping_portal.stack_depth


class MyTestFrontend(Frontend):
    def __init__(self, ctx, backend):
        super().__init__(ctx, backend)
        self.out = backend


@pytest.fixture
def doc():
    d = ezdxf.new()
    d.layers.new("Test1")
    d.styles.add("DEJAVU", font="DejaVuSans.ttf")
    return d


@pytest.fixture
def msp(doc):
    return doc.modelspace()


@pytest.fixture
def ctx(doc):
    return RenderContext(doc)


@pytest.fixture
def basic(doc, ctx):
    return MyTestFrontend(ctx, BasicBackend())


@pytest.fixture
def path_backend(doc, ctx):
    return MyTestFrontend(ctx, PathBackend())


def unique_types(result):
    return {e[0] for e in result}


def get_result(frontend):
    return frontend.out.collector


def test_basic_frontend_init(basic):
    assert isinstance(basic.out, BasicBackend)


def test_backend_default_draw_path():
    backend = BasicBackend()
    path = BkPath2d.from_vertices(Vec2.list([(0, 0), (1, 0), (2, 0)]))
    backend.draw_path(path, BackendProperties())
    result = backend.collector
    assert len(result) == 2
    assert result[0][0] == "line"


def test_draw_layout(msp, basic):
    msp.add_point((0, 0))
    msp.add_point((0, 0))
    basic.draw_layout(msp)
    result = get_result(basic)
    assert len(result) == 3
    assert result[0][0] == "bgcolor"
    assert result[1][0] == "point"
    assert result[2][0] == "point"


def test_draw_entities(msp, basic):
    msp.add_point((0, 0))
    msp.add_point((0, 0))

    basic.draw_entities(msp)
    result = get_result(basic)
    assert len(result) == 2
    assert result[0][0] == "point"
    assert result[1][0] == "point"


def test_filter_draw_entities(msp, basic):
    def filter_layer_l1(e: DXFGraphic) -> bool:
        return e.dxf.layer == "L1"

    msp.add_point((0, 0), dxfattribs={"layer": "L1"})
    msp.add_point((0, 0), dxfattribs={"layer": "L2"})

    basic.draw_entities(msp, filter_func=filter_layer_l1)
    result = get_result(basic)
    assert len(result) == 1
    assert result[0][2].layer == "L1"


def test_point_and_layers(msp, basic):
    msp.add_point((0, 0), dxfattribs={"layer": "Test1"})
    # a non-existing layer shouldn't be a problem
    msp.add_point((0, 0), dxfattribs={"layer": "fail"})
    basic.draw_entities(msp)
    result = get_result(basic)
    assert len(result) == 2
    assert result[0][0] == "point"
    assert result[0][-1].layer == "Test1"
    assert result[1][0] == "point"
    assert result[1][-1].layer == "fail"


def test_line(msp, basic):
    msp.add_line((0, 0), (1, 0))
    basic.draw_entities(msp)
    result = get_result(basic)
    assert len(result) == 1
    assert result[0][0] == "line"


def test_lwpolyline_basic(msp, basic):
    msp.add_lwpolyline([(0, 0), (1, 0), (2, 0)])
    basic.draw_entities(msp)
    result = get_result(basic)
    assert len(result) == 2
    assert unique_types(result) == {"line"}


def test_lwpolyline_path(msp, path_backend):
    msp.add_lwpolyline([(0, 0), (1, 0), (2, 0)])
    path_backend.draw_entities(msp)
    result = get_result(path_backend)
    assert len(result) == 1
    assert unique_types(result) == {"path"}


def test_banded_lwpolyline(msp, basic):
    msp.add_lwpolyline([(0, 0), (1, 0), (2, 0)], dxfattribs={"const_width": 0.1})
    basic.draw_entities(msp)
    result = get_result(basic)
    assert len(result) == 1
    assert unique_types(result) == {"filled_polygon"}


def test_polyline_2d(msp, basic):
    msp.add_polyline2d([(0, 0), (1, 0), (2, 0)])
    basic.draw_entities(msp)
    result = get_result(basic)
    assert len(result) == 2
    assert result[0][0] == "line"
    assert result[1][0] == "line"


def test_banded_polyline_2d(msp, basic):
    msp.add_polyline2d(
        [(0, 0, 0.1, 0.2), (1, 0, 0.2, 0.1), (2, 0, 0.1, 0.5)], format="xyse"
    )
    basic.draw_entities(msp)
    result = get_result(basic)
    assert len(result) == 1
    assert result[0][0] == "filled_polygon"


def draw_arrow(frontend, arrow):
    frontend.draw_entity(arrow, Properties())
    return get_result(frontend)


ARROW = [(0, 0, 0, 0), (10, 0, 1, 0), (13, 0, 0, 0)]


def test_segments_without_width_are_lines(msp, path_backend):
    """The shaft of an arrow was not visible, #1352."""
    arrow = msp.add_lwpolyline(ARROW)
    shaft, head = draw_arrow(path_backend, arrow)
    assert shaft[0] == "path"
    assert shaft[1].start.isclose((0, 0))
    assert shaft[1].end.isclose((10, 0))
    assert head[0] == "filled_polygon"


def test_2d_polyline_segments_without_width_are_lines_in_wcs(msp, path_backend):
    arrow = msp.add_polyline2d(
        ARROW, format="xyse", dxfattribs={"extrusion": (0, 0, -1)}
    )
    shaft, head = draw_arrow(path_backend, arrow)
    assert shaft[0] == "path"
    assert shaft[1].start.isclose((0, 0))
    assert shaft[1].end.isclose((-10, 0))
    assert head[0] == "filled_polygon"


def test_segments_without_width_keep_the_elevation(msp, path_backend):
    # the elevation is the x-coordinate in WCS
    arrow = msp.add_lwpolyline(
        ARROW, dxfattribs={"extrusion": (1, 0, 0), "elevation": 7}
    )
    shaft, _ = draw_arrow(path_backend, arrow)
    assert shaft[1].start.isclose((7, 0, 0))


def test_polyline_3d_basic(msp, basic):
    msp.add_polyline3d([(0, 0, 0), (1, 0, 1), (2, 0, 5)])
    basic.draw_entities(msp)
    result = get_result(basic)
    assert len(result) == 2
    assert unique_types(result) == {"line"}


def test_polyline_3d_path(msp, path_backend):
    msp.add_polyline3d([(0, 0, 0), (1, 0, 1), (2, 0, 5)])
    path_backend.draw_entities(msp)
    result = get_result(path_backend)
    assert len(result) == 1
    assert unique_types(result) == {"path"}


def test_2d_arc_basic(msp, basic):
    msp.add_circle((0, 0), radius=2)
    msp.add_arc(
        (0, 0),
        radius=2,
        start_angle=30,
        end_angle=60,
        dxfattribs={"layer": "Test1"},
    )
    msp.add_ellipse(
        (0, 0),
        major_axis=(1, 0, 0),
        ratio=0.5,
        start_param=1,
        end_param=2,
        dxfattribs={"layer": "Test1"},
    )
    basic.draw_entities(msp)
    result = get_result(basic)
    assert len(result) > 3
    assert unique_types(result) == {"line"}


def test_3d_circle_basic(msp, basic):
    msp.add_circle((0, 0), radius=2, dxfattribs={"extrusion": (0, 1, 1)})
    basic.draw_entities(msp)
    result = get_result(basic)
    assert len(result) > 30
    assert unique_types(result) == {"line"}


def test_3d_circle_path(msp, path_backend):
    msp.add_circle((0, 0), radius=2, dxfattribs={"extrusion": (0, 1, 1)})
    path_backend.draw_entities(msp)
    result = get_result(path_backend)
    assert len(result) == 1
    assert unique_types(result) == {"path"}


def test_3d_arc_basic(msp, basic):
    msp.add_arc(
        (0, 0),
        radius=2,
        start_angle=30,
        end_angle=60,
        dxfattribs={"extrusion": (0, 1, 1)},
    )
    basic.draw_entities(msp)
    result = get_result(basic)
    assert len(result) >= 4
    assert unique_types(result) == {"line"}


def test_3d_arc_path(msp, path_backend):
    msp.add_arc(
        (0, 0),
        radius=2,
        start_angle=30,
        end_angle=60,
        dxfattribs={"extrusion": (0, 1, 1)},
    )
    path_backend.draw_entities(msp)
    result = get_result(path_backend)
    assert len(result) == 1
    assert unique_types(result) == {"path"}


def test_3d_ellipse_basic(msp, basic):
    msp.add_ellipse(
        (0, 0),
        major_axis=(1, 0, 0),
        ratio=0.5,
        start_param=1,
        end_param=2,
        dxfattribs={"extrusion": (0, 1, 1)},
    )
    basic.draw_entities(msp)
    result = get_result(basic)
    assert len(result) >= 4
    assert unique_types(result) == {"line"}


def test_3d_ellipse_path(msp, path_backend):
    msp.add_ellipse(
        (0, 0),
        major_axis=(1, 0, 0),
        ratio=0.5,
        start_param=1,
        end_param=2,
        dxfattribs={"extrusion": (0, 1, 1)},
    )
    path_backend.draw_entities(msp)
    result = get_result(path_backend)
    assert len(result) == 1
    assert unique_types(result) == {"path"}


def test_2d_text(msp, basic):
    # since v1.0.4 the frontend does the text rendering and passes only filled
    # polygons to the backend
    msp.add_text(
        "test\ntest", dxfattribs={"style": "DEJAVU"}
    )  # \n shouldn't be  problem. Will be ignored
    basic.draw_entities(msp)
    result = get_result(basic)
    assert len(result) == 8
    assert result[0][0] == "filled_polygon"


def test_ignore_3d_text(msp, basic):
    msp.add_text("test", dxfattribs={"extrusion": (0, 1, 1)})
    basic.draw_entities(msp)
    result = get_result(basic)
    assert len(result) == 0


def test_mtext(msp, basic):
    # since v1.0.4 the frontend does the text rendering and passes only filled
    # polygons to the backend
    msp.add_mtext("line1\nline2", dxfattribs={"style": "DEJAVU"})
    basic.draw_entities(msp)
    result = get_result(basic)
    assert (
        len(result) == 10
    )  # each character is now one multi-path: changed in v1.1.0b4
    assert result[0][0] == "filled_polygon"


@pytest.mark.parametrize(
    "dxfattribs",
    [{}, {"width": 0}, {"width": -1}],
    ids=["default", "width 0", "width -1"],
)
def test_mtext_without_a_width_is_not_wrapped(msp, ctx, dxfattribs):
    def size(text, **dxfattribs):
        from ezdxf.addons.drawing import recorder

        mtext = msp.add_mtext(text, dxfattribs={"style": "DEJAVU", **dxfattribs})
        backend = recorder.Recorder()
        Frontend(ctx, backend).draw_entity(mtext, ctx.resolve_all(mtext))
        return backend.player().bbox().size

    word = size("WORD")
    line = size("WORD WORD WORD", **dxfattribs)
    assert line.x > word.x * 3
    assert line.y == pytest.approx(word.y)


@pytest.mark.parametrize("extrusion", [(0, 0, 1), (0, 0, -1)])
def test_mtext_rotation_and_text_direction_are_equivalent(msp, ctx, extrusion):
    def bbox():
        from ezdxf.addons.drawing import recorder

        backend = recorder.Recorder()
        Frontend(ctx, backend).draw_entity(mtext, ctx.resolve_all(mtext))
        return backend.player().bbox()

    mtext = msp.add_mtext(
        "HHH",
        dxfattribs={"style": "DEJAVU", "rotation": 30, "extrusion": extrusion},
    )
    expected = bbox()
    mtext.convert_rotation_to_text_direction()
    result = bbox()
    assert result.extmin.isclose(expected.extmin)
    assert result.extmax.isclose(expected.extmax)


def test_hatch(msp, path_backend):
    hatch = msp.add_hatch()
    hatch.paths.add_polyline_path([(0, 0), (1, 0), (1, 1), (0, 1)])
    path_backend.draw_entities(msp)
    result = get_result(path_backend)
    assert len(result) == 1
    assert result[0][0] == "filled_path"


def test_dense_hatch_pattern_solid_fallback_in_wcs(msp, path_backend):
    # extrusion (0, 0, -1): OCS x-axis is the inverted WCS x-axis
    hatch = msp.add_hatch(dxfattribs={"extrusion": (0, 0, -1)})
    hatch.paths.add_polyline_path([(-100, 0), (-90, 0), (-90, 10), (-100, 10)])
    # pattern lines are too narrow and raise a DenseHatchingLinesError
    hatch.set_pattern_fill("ANSI31", scale=1e-5)
    path_backend.draw_entities(msp)
    result = get_result(path_backend)
    assert result[0][0] == "filled_path"
    x_coords = [v.x for path in result[0][1] for v in path.control_vertices()]
    # solid fallback filling has to be rendered in WCS: x = 90 .. 100
    assert min(x_coords) == pytest.approx(90)
    assert max(x_coords) == pytest.approx(100)


def add_dashed_hatch(msp, heights=(0.25,)):
    hatch = msp.add_hatch()
    hatch.paths.add_polyline_path([(0, 0), (6, 0), (6, 1), (0, 1)])
    # Each baseline produces three dashes inside the rectangle.
    hatch.set_pattern_fill(
        "DASHED", definition=[(0, (0.5, y), (0, 1), [1, -1]) for y in heights]
    )


def draw_hatches(msp, ctx, limit):
    backend = PathBackend()
    config = Configuration(max_hatch_segments=limit)
    Frontend(ctx, backend, config=config).draw_entities(msp)
    return [e[0] for e in backend.collector]


@pytest.mark.parametrize("limit", [4, 3, None], ids=["below", "exact", "disabled"])
def test_hatch_segment_limit_preserves_pattern(msp, ctx, limit):
    add_dashed_hatch(msp)
    assert draw_hatches(msp, ctx, limit) == ["line"] * 3


@pytest.mark.parametrize(
    "heights, limit",
    [((0.25,), 2), ((0.25, 0.75), 3)],
    ids=["single", "across_baselines"],
)
def test_hatch_segment_limit_falls_back_to_solid(msp, ctx, heights, limit):
    add_dashed_hatch(msp, heights)
    assert draw_hatches(msp, ctx, limit) == ["filled_path"]


def test_hatch_segment_limit_applies_per_entity(msp, ctx):
    add_dashed_hatch(msp)
    add_dashed_hatch(msp)
    assert draw_hatches(msp, ctx, limit=3) == ["line"] * 6


def test_hatch_segment_limit_stops_intersection_collection(msp, ctx, monkeypatch):
    limit = 3
    max_intersections = max_hatch_intersections(limit)
    hatch = msp.add_hatch()
    hatch.paths.add_polyline_path([(0, 0), (1, 0), (1, 100), (0, 100)])
    hatch.set_pattern_fill("LINES", definition=[(0, (0, 0.5), (0, 1), [])])
    intersect = hatching.intersect_path

    def guarded_intersections(baseline, path):
        for index, item in enumerate(intersect(baseline, path)):
            assert index <= max_intersections, "collected too many intersections"
            yield item

    monkeypatch.setattr(hatching, "intersect_path", guarded_intersections)
    assert draw_hatches(msp, ctx, limit=limit) == ["filled_path"]


def test_hatch_intersection_limit_counts_baselines_without_dashes(msp, ctx):
    hatch = msp.add_hatch()
    hatch.paths.add_polyline_path([(0, 0), (6, 0), (6, 1), (0, 1)])
    hatch.set_pattern_fill(
        "GAP",
        definition=[
            (0, (-1, 0.25), (0, 1), [-10, 1]),
            (0, (0, 0.75), (0, 1), []),
        ],
    )
    assert draw_hatches(msp, ctx, limit=2) == ["line"]
    assert draw_hatches(msp, ctx, limit=1) == ["filled_path"]


@pytest.mark.parametrize("limit", [None, 1, 100_000])
def test_valid_max_hatch_segments_configuration(limit):
    config = Configuration(max_hatch_segments=limit)
    assert config.max_hatch_segments == limit


@pytest.mark.parametrize(
    "limit",
    [0, -1, -100, False, True, 0.5, 1.5, float("nan"), float("inf")],
)
def test_invalid_max_hatch_segments_configuration(limit):
    with pytest.raises(ValueError, match="max_hatch_segments"):
        Configuration(max_hatch_segments=limit)
    with pytest.raises(ValueError, match="max_hatch_segments"):
        Configuration().with_changes(max_hatch_segments=limit)


def test_max_hatch_intersections():
    assert max_hatch_intersections(None) == sys.maxsize
    assert max_hatch_intersections(3) == 6


@pytest.mark.parametrize("limit", [None, 3])
def test_frontend_maps_max_hatch_segments_to_max_intersections(
    msp, ctx, monkeypatch, limit
):
    add_dashed_hatch(msp)
    orig_hatch_pattern_lines = hatching.hatch_pattern_lines
    seen: list[int] = []

    def recording_hatch_pattern_lines(
        baselines, paths, terminate=None, *, max_intersections=sys.maxsize
    ):
        seen.append(max_intersections)
        return orig_hatch_pattern_lines(
            baselines, paths, terminate, max_intersections=max_intersections
        )

    monkeypatch.setattr(hatching, "hatch_pattern_lines", recording_hatch_pattern_lines)
    assert draw_hatches(msp, ctx, limit=limit) == ["line"] * 3
    assert seen == [max_hatch_intersections(limit)]


@pytest.mark.parametrize(
    "extrusion, x_min, x_max",
    [((0, 0, 1), 10, 16), ((0, 0, -1), -16, -10)],
    ids=["wcs", "inverted_ocs"],
)
def test_mpolygon_dense_hatch_falls_back_to_solid_loops(
    msp, ctx, extrusion, x_min, x_max
):
    polygon = msp.add_mpolygon(
        dxfattribs={"offset_vector": (10, 20), "extrusion": extrusion}
    )
    polygon.paths.add_polyline_path([(0, 0), (6, 0), (6, 1), (0, 1)], flags=1)
    polygon.set_pattern_fill("DASHED", definition=[(0, (0.5, 0.25), (0, 1), [1, -1])])

    assert draw_hatches(msp, ctx, limit=3) == ["line", "line", "line", "path"]

    backend = PathBackend()
    Frontend(ctx, backend, config=Configuration(max_hatch_segments=2)).draw_entities(
        msp
    )
    result = backend.collector
    assert [e[0] for e in result] == ["filled_path", "path"]
    (filled_loop,) = result[0][1]
    outline = result[1][1]
    vertices = list(filled_loop.control_vertices())
    assert vertices == list(outline.control_vertices())
    assert min(v.x for v in vertices) == pytest.approx(x_min)
    assert max(v.x for v in vertices) == pytest.approx(x_max)
    assert min(v.y for v in vertices) == pytest.approx(20)
    assert max(v.y for v in vertices) == pytest.approx(21)


def test_basic_spline(msp, basic):
    msp.add_spline(fit_points=[(0, 0), (3, 2), (4, 5), (6, 4), (12, 0)])
    basic.draw_entities(msp)
    result = get_result(basic)
    assert len(result) > 1
    entities = {e[0] for e in result}
    assert entities == {"line"}


def test_helix_is_drawn_as_curve(msp, ctx):
    msp.add_helix(radius=2, pitch=1, turns=3)
    backend = PathBackend()
    Frontend(ctx, backend).draw_entities(msp)

    assert [e[0] for e in backend.collector] == ["path"]
    path = backend.collector[0][1]
    vertices = list(path.flattening(0.01))
    assert min(v.x for v in vertices) == pytest.approx(-2, abs=0.01)
    assert max(v.x for v in vertices) == pytest.approx(2, abs=0.01)
    assert min(v.y for v in vertices) == pytest.approx(-2, abs=0.01)
    assert max(v.y for v in vertices) == pytest.approx(2, abs=0.01)


def test_mesh(msp, basic):
    # draw mesh as wire frame
    c = cube()
    c.render_mesh(msp)
    basic.draw_entities(msp)
    result = get_result(basic)
    assert len(result) == 24
    assert unique_types(result) == {"line"}


def test_polyface(msp, basic):
    # draw mesh as wire frame
    c = cube()
    c.render_polyface(msp)
    basic.draw_entities(msp)
    result = get_result(basic)
    assert len(result) == 24
    entities = {e[0] for e in result}
    assert entities == {"line"}


class FrontendWithOverride(MyTestFrontend):
    def __init__(self, ctx: RenderContext, out: Backend):
        super().__init__(ctx, out)
        self.override_enabled = True

    def override_properties(self, entity: DXFGraphic, properties: Properties) -> None:
        if not self.override_enabled:
            return
        if properties.layer == "T1":
            properties.layer = "Tx"
        properties.color = "#000000"
        if entity.dxf.text == "T2":
            properties.is_visible = False


def make_override_content(msp: Modelspace):
    msp.delete_all_entities()
    msp.add_text("T0", dxfattribs={"layer": "T0", "color": 7, "style": "DEJAVU"})
    msp.add_text("T1", dxfattribs={"layer": "T1", "color": 6, "style": "DEJAVU"})
    msp.add_text("T2", dxfattribs={"layer": "T2", "color": 5, "style": "DEJAVU"})


def use_override_method(msp: Modelspace, ctx: RenderContext) -> list:
    backend = BasicBackend()
    frontend = FrontendWithOverride(ctx, backend)
    make_override_content(msp)
    frontend.draw_entities(msp)
    frontend.override_enabled = False
    frontend.draw_entities(msp)
    return backend.collector


def override_property_function(entity: DXFGraphic, properties: Properties) -> None:
    if properties.layer == "T1":
        properties.layer = "Tx"
    properties.color = "#000000"
    if entity.dxf.text == "T2":
        properties.is_visible = False


def use_override_function(msp: Modelspace, ctx: RenderContext) -> list:
    backend = BasicBackend()
    frontend = Frontend(ctx, backend)
    make_override_content(msp)

    frontend.push_property_override_function(override_property_function)
    frontend.draw_entities(msp)
    frontend.pop_property_override_function()
    frontend.draw_entities(msp)
    return backend.collector


@pytest.mark.parametrize("override", [use_override_method, use_override_function])
def test_property_override_method(msp: Modelspace, ctx: RenderContext, override):
    collector = override(msp, ctx)

    # since v1.0.4 the frontend does the text rendering and passes only filled
    # polygons to the backend
    assert len(collector) == 10

    # can modify color property
    result = collector[0]
    assert result[0] == "filled_polygon"
    assert result[2].color == "#000000"

    # can modify layer property
    result = collector[2]
    assert result[0] == "filled_polygon"
    assert result[2].layer == "Tx"

    # with override disabled

    result = collector[4]
    assert result[0] == "filled_polygon"
    assert result[2].color == "#ffffff"

    result = collector[6]
    assert result[0] == "filled_polygon"
    assert result[2].layer == "T1"

    result = collector[8]
    assert result[0] == "filled_polygon"
    assert result[2].layer == "T2"


# =============================================================================
# INSERT clipping stack balance tests
# =============================================================================


def _make_block_with_line(doc, name: str, line_end: tuple) -> str:
    """Create a named block containing a single line."""
    blk = doc.blocks.new(name)
    blk.add_line((0, 0), line_end)
    return name


def test_insert_clipping_push_pop_balanced_when_frame_policy_true(doc, ctx):
    """push/pop must be balanced even when get_xclip_frame_policy() returns True."""
    blk_name = _make_block_with_line(doc, "CLIP_BLK", (10, 10))
    msp = doc.modelspace()
    insert = msp.add_blockref(blk_name, (0, 0))
    xclip.XClip(insert).set_block_clipping_path([(-1, -1), (2, 2)])

    # Ensure frame policy is True (XCLIPFRAME = 1 or 2 means frame shown)
    doc.header["$XCLIPFRAME"] = 2

    frontend = ClippingTestFrontend(ctx, BasicBackend())
    frontend.draw_entities(msp)

    assert frontend.pipeline.push_count == 1
    assert frontend.pipeline.pop_count == 1
    assert frontend.stack_depth == 0, (
        f"stack leak: depth={frontend.stack_depth}, "
        f"push={frontend.pipeline.push_count}, pop={frontend.pipeline.pop_count}"
    )


def test_insert_clipping_push_pop_balanced_when_frame_policy_false(doc, ctx):
    """push/pop must be balanced when get_xclip_frame_policy() returns False.

    This is the critical regression test: with $XCLIPFRAME = 0, draw_path() for
    the frame is skipped but pop_clipping_shape() must still be called.
    """
    blk_name = _make_block_with_line(doc, "CLIP_BLK2", (10, 10))
    msp = doc.modelspace()
    insert = msp.add_blockref(blk_name, (0, 0))
    xclip.XClip(insert).set_block_clipping_path([(-1, -1), (2, 2)])

    # XCLIPFRAME = 0 means the clipping boundary frame is hidden
    doc.header["$XCLIPFRAME"] = 0

    frontend = ClippingTestFrontend(ctx, BasicBackend())
    frontend.draw_entities(msp)

    assert frontend.pipeline.push_count == 1
    assert frontend.pipeline.pop_count == 1
    assert frontend.stack_depth == 0, (
        f"stack leak: depth={frontend.stack_depth}, "
        f"push={frontend.pipeline.push_count}, pop={frontend.pipeline.pop_count}"
    )


def test_insert_no_clipping_nothing_pushed(doc, ctx):
    """INSERT without XCLIP must not push or pop anything."""
    blk_name = _make_block_with_line(doc, "NO_CLIP_BLK", (10, 10))
    msp = doc.modelspace()
    msp.add_blockref(blk_name, (0, 0))

    frontend = ClippingTestFrontend(ctx, BasicBackend())
    frontend.draw_entities(msp)

    assert frontend.pipeline.push_count == 0
    assert frontend.pipeline.pop_count == 0
    assert frontend.stack_depth == 0


def test_insert_nested_clipping_stacks_balanced(doc, ctx):
    """Nested INSERTs with clipping must keep the stack balanced."""
    inner_blk = _make_block_with_line(doc, "INNER_BLK", (5, 5))
    doc.blocks.new("OUTER_BLK").add_blockref(inner_blk, (0, 0))

    msp = doc.modelspace()
    outer_insert = msp.add_blockref("OUTER_BLK", (0, 0))

    xclip.XClip(outer_insert).set_block_clipping_path([(-2, -2), (20, 20)])

    # The inner INSERT is inside the OUTER_BLK block definition, so we need
    # to add clipping to all nested INSERTs in that block
    for e in doc.blocks["OUTER_BLK"]:
        if e.dxftype() == "INSERT" and e.dxf.name == inner_blk:
            xclip.XClip(e).set_block_clipping_path([(-1, -1), (6, 6)])

    doc.header["$XCLIPFRAME"] = 0

    frontend = ClippingTestFrontend(ctx, BasicBackend())
    frontend.draw_entities(msp)

    assert frontend.pipeline.push_count == 2
    assert frontend.pipeline.pop_count == 2
    assert frontend.stack_depth == 0, f"stack leak: depth={frontend.stack_depth}"


class TestObliqueAngleOfTextEntities:
    @staticmethod
    def bbox(add_text):
        from ezdxf.addons.drawing import recorder

        doc = ezdxf.new()
        # Use a TrueType font because the glyph paths of SHX fonts include a
        # trailing move-to vertex at the advance width. This vertex is at the
        # baseline and corrupts the bounding box assertions for slanted text.
        doc.styles.add("DEJAVU", font="DejaVuSans.ttf")
        msp = doc.modelspace()
        add_text(doc, msp)
        backend = recorder.Recorder()
        Frontend(RenderContext(doc), backend).draw_layout(msp)
        return backend.player().bbox()

    def text_bbox(self, oblique: float, align=TextEntityAlignment.LEFT, **attribs):
        def add_text(doc, msp):
            text = msp.add_text(
                "HHH",
                height=2.0,
                dxfattribs={"style": "DEJAVU", "oblique": oblique, **attribs},
            )
            text.set_placement((0, 0), (12, 0), align=align)

        return self.bbox(add_text)

    @pytest.mark.parametrize("oblique", [45.0, 30.0])
    def test_top_moves_to_the_right(self, oblique):
        upright, slanted = self.text_bbox(0.0), self.text_bbox(oblique)
        shift = 2.0 * math.tan(math.radians(oblique))  # cap height is 2.0
        assert slanted.extmax.x - upright.extmax.x == pytest.approx(shift, abs=0.05)
        assert slanted.extmin.x == pytest.approx(upright.extmin.x, abs=0.05)

    def test_negative_angle_moves_the_top_to_the_left(self):
        upright, slanted = self.text_bbox(0.0), self.text_bbox(-30.0)
        shift = 2.0 * math.tan(math.radians(30.0))
        assert upright.extmin.x - slanted.extmin.x == pytest.approx(shift, abs=0.05)
        assert slanted.extmax.x == pytest.approx(upright.extmax.x, abs=0.05)

    @pytest.mark.parametrize(
        "align", [TextEntityAlignment.FIT, TextEntityAlignment.ALIGNED]
    )
    def test_stretched_text_keeps_the_angle(self, align):
        upright, slanted = self.text_bbox(0.0, align), self.text_bbox(30.0, align)
        assert upright.size.x > self.text_bbox(0.0).size.x  # text is stretched
        shift = upright.size.y * math.tan(math.radians(30.0))
        assert slanted.extmax.x - upright.extmax.x == pytest.approx(shift, abs=0.05)
        assert slanted.extmin.x == pytest.approx(upright.extmin.x, abs=0.05)

    @pytest.mark.parametrize(
        "align",
        [
            TextEntityAlignment.BOTTOM_LEFT,
            TextEntityAlignment.MIDDLE_LEFT,
            TextEntityAlignment.MIDDLE,
            TextEntityAlignment.TOP_LEFT,
        ],
    )
    def test_text_is_slanted_at_the_baseline(self, align):
        # CAD applications store the start point of the baseline for all alignments,
        # see examples_dxf/text_oblique_rotate.dxf
        upright, slanted = self.text_bbox(0.0, align), self.text_bbox(30.0, align)
        shift = 2.0 * math.tan(math.radians(30.0))
        assert slanted.extmin.x == pytest.approx(upright.extmin.x, abs=0.05)
        assert slanted.extmax.x - upright.extmax.x == pytest.approx(shift, abs=0.05)

    def test_slant_runs_before_the_rotation(self):
        align = TextEntityAlignment.TOP_CENTER
        upright = self.text_bbox(0.0, align)
        result = self.text_bbox(-30.0, align, rotation=20.0)

        # the letter H reaches all corners of the bounding box
        x0, x1 = upright.extmin.x, upright.extmax.x
        corners = [Vec3(x0, 0), Vec3(x1, 0), Vec3(x1, 2), Vec3(x0, 2)]
        m = (
            Matrix44.shear_xy(angle_x=math.radians(-30.0))
            @ Matrix44.translate(0, -2, 0)  # the alignment point is the origin
            @ Matrix44.z_rotate(math.radians(20.0))
        )
        expected = BoundingBox(m.transform_vertices(corners))
        assert result.extmin.isclose(expected.extmin, abs_tol=0.05)
        assert result.extmax.isclose(expected.extmax, abs_tol=0.05)

    def test_mirror_x_moves_the_top_to_the_left(self):
        flag = {"text_generation_flag": const.MIRROR_X}
        upright, slanted = self.text_bbox(0.0, **flag), self.text_bbox(30.0, **flag)
        shift = 2.0 * math.tan(math.radians(30.0))
        assert upright.extmin.x - slanted.extmin.x == pytest.approx(shift, abs=0.05)
        assert slanted.extmax.x == pytest.approx(upright.extmax.x, abs=0.05)

    def test_attrib_in_insert(self):
        def attrib_bbox(oblique: float):
            def add_text(doc, msp):
                doc.blocks.new("TEST")
                msp.add_blockref("TEST", (0, 0)).add_attrib(
                    "TAG",
                    "HHH",
                    (0, 0),
                    dxfattribs={
                        "height": 2.0,
                        "style": "DEJAVU",
                        "oblique": oblique,
                    },
                )

            return self.bbox(add_text)

        upright, slanted = attrib_bbox(0.0), attrib_bbox(30.0)
        shift = 2.0 * math.tan(math.radians(30.0))
        assert slanted.extmax.x - upright.extmax.x == pytest.approx(shift, abs=0.05)


if __name__ == "__main__":
    pytest.main([__file__])
