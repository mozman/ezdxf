# Copyright (c) 2026, Manfred Moitzi
# License: MIT License

import pytest

pytest.importorskip("matplotlib")

from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure

import ezdxf
from ezdxf.addons import xplayer
from ezdxf.addons.drawing import Frontend, RenderContext, hpgl2 as drawing_hpgl2, layout
from ezdxf.addons.drawing.matplotlib import MatplotlibBackend, TEXT_ENTITY_TYPES
from ezdxf.addons.drawing.properties import (
    BackendProperties,
    LayoutProperties,
    Properties,
)
from ezdxf.addons.drawing.recorder import Recorder
from ezdxf.addons.hpgl2.api import MergeControl, record_plotter_output
from ezdxf.entities import DXFGraphic, factory
from ezdxf.fonts import fonts
from ezdxf.layouts import Modelspace
from ezdxf.math import BoundingBox2d, Vec2
from ezdxf.npshapes import NumpyPath2d

OUTER = [(3, 3), (9, 3), (9, 9), (3, 9)]
INNER = [(5, 5), (7, 5), (7, 7), (5, 7)]


@pytest.fixture
def backend() -> MatplotlibBackend:
    figure = Figure(figsize=(3, 3), dpi=100, facecolor="white")
    FigureCanvasAgg(figure)
    ax = figure.add_axes((0, 0, 1, 1))
    backend = MatplotlibBackend(ax, adjust_figure=False)
    backend.set_background("#ffffff")
    ax.set(xlim=(0, 10), ylim=(0, 10))
    return backend


@pytest.fixture
def msp() -> Modelspace:
    doc = ezdxf.new()
    doc.styles.add("TEST", font="LiberationMono-Bold.ttf")
    return doc.modelspace()


def draw_layout(msp: Modelspace, backend: MatplotlibBackend) -> None:
    properties = LayoutProperties.from_layout(msp)
    properties.set_colors("#ffffff")
    Frontend(RenderContext(msp.doc), backend).draw_layout(
        msp, finalize=False, layout_properties=properties
    )


def record_and_replay_layout(msp: Modelspace, backend: MatplotlibBackend) -> None:
    properties = LayoutProperties.from_layout(msp)
    properties.set_colors("#ffffff")
    recorder = Recorder()
    Frontend(RenderContext(msp.doc), recorder).draw_layout(
        msp, finalize=True, layout_properties=properties
    )
    recorder.player().copy().replay(backend)
    backend.ax.set(xlim=(0, 10), ylim=(0, 10))


def assert_pixels(
    backend: MatplotlibBackend,
    *,
    filled: list[tuple[float, float]],
    empty: list[tuple[float, float]],
) -> None:
    canvas = backend.ax.figure.canvas
    assert isinstance(canvas, FigureCanvasAgg)
    canvas.draw()
    pixels = canvas.buffer_rgba()
    height = pixels.shape[0]
    for points, expected in ((filled, 0), (empty, 255)):
        for point in points:
            x, y = backend.ax.transData.transform(point)
            assert pixels[height - 1 - int(y), int(x), 0] == expected, point


def add_nested_hatch(msp: Modelspace) -> None:
    hatch = msp.add_hatch(color=7)
    hatch.paths.add_polyline_path(OUTER, is_closed=True)
    hatch.paths.add_polyline_path(INNER, is_closed=True)


@pytest.mark.parametrize("dxftype", ["TEXT", "MTEXT", "ATTRIB", "ATTDEF"])
def test_filled_text_preserves_glyph_winding(backend: MatplotlibBackend, dxftype: str):
    # The second contour overlaps the first and extends beyond its right edge.
    overlap = [(6, 5), (10, 5), (10, 7), (6, 7)]
    paths = [
        NumpyPath2d.from_vertices(Vec2.list(p), close=True) for p in (OUTER, overlap)
    ]
    entity = factory.new(dxftype)
    assert isinstance(entity, DXFGraphic)
    backend.enter_entity(entity, Properties())
    backend.draw_filled_paths(paths, BackendProperties())
    backend.exit_entity(entity)
    assert_pixels(backend, filled=[(4, 4), (8, 6), (9.5, 6)], empty=[(2, 2)])


def test_slash_o_preserves_both_counters(msp: Modelspace, backend: MatplotlibBackend):
    msp.add_text("Ø", dxfattribs={"style": "TEST", "height": 8, "insert": (1, 1)})
    draw_layout(msp, backend)
    assert_pixels(backend, filled=[(4.5, 4.5)], empty=[(4.5, 7), (5.5, 3.5)])


def test_nested_hatch_preserves_hole(msp: Modelspace, backend: MatplotlibBackend):
    add_nested_hatch(msp)
    draw_layout(msp, backend)
    assert_pixels(backend, filled=[(4, 4)], empty=[(6, 6)])


def test_filled_paths_without_entity_context(backend: MatplotlibBackend):
    paths = [
        NumpyPath2d.from_vertices(Vec2.list(p), close=True) for p in (OUTER, INNER)
    ]
    backend.draw_filled_paths(paths, BackendProperties())
    assert_pixels(backend, filled=[(4, 4)], empty=[(6, 6)])


def test_text_does_not_affect_following_hatch(
    msp: Modelspace, backend: MatplotlibBackend
):
    msp.add_text("A", dxfattribs={"style": "TEST", "height": 2})
    add_nested_hatch(msp)
    draw_layout(msp, backend)
    assert len(backend.ax.patches) == 2
    assert_pixels(backend, filled=[(4, 4)], empty=[(6, 6)])


def test_text_entity_types_constant():
    assert TEXT_ENTITY_TYPES == frozenset({"TEXT", "MTEXT", "ATTRIB", "ATTDEF"})


@pytest.mark.parametrize("dxftype", ["TEXT", "MTEXT", "ATTRIB", "ATTDEF"])
def test_recorder_replay_preserves_glyph_winding(
    backend: MatplotlibBackend, dxftype: str
):
    overlap = [(6, 5), (10, 5), (10, 7), (6, 7)]
    paths = [
        NumpyPath2d.from_vertices(Vec2.list(p), close=True) for p in (OUTER, overlap)
    ]
    entity = factory.new(dxftype)
    assert isinstance(entity, DXFGraphic)
    recorder = Recorder()
    recorder.set_background("#ffffff")
    recorder.enter_entity(entity, Properties())
    recorder.draw_filled_paths(paths, BackendProperties())
    recorder.exit_entity(entity)

    recorder.player().copy().replay(backend)
    backend.ax.set(xlim=(0, 10), ylim=(0, 10))
    assert_pixels(backend, filled=[(4, 4), (8, 6), (9.5, 6)], empty=[(2, 2)])


def test_recorder_replay_slash_o_preserves_both_counters(
    msp: Modelspace, backend: MatplotlibBackend
):
    msp.add_text("Ø", dxfattribs={"style": "TEST", "height": 8, "insert": (1, 1)})
    record_and_replay_layout(msp, backend)
    assert_pixels(backend, filled=[(4.5, 4.5)], empty=[(4.5, 7), (5.5, 3.5)])


def test_recorder_replay_text_does_not_affect_following_hatch(
    msp: Modelspace, backend: MatplotlibBackend
):
    msp.add_text("A", dxfattribs={"style": "TEST", "height": 2})
    add_nested_hatch(msp)
    record_and_replay_layout(msp, backend)
    assert len(backend.ax.patches) == 2
    assert_pixels(backend, filled=[(4, 4)], empty=[(6, 6)])


def test_missing_image_filename_preserves_glyph_winding(
    msp: Modelspace, backend: MatplotlibBackend
):
    assert msp.doc is not None
    image_def = msp.doc.add_image_def(filename="Ø", size_in_pixel=(10, 10))
    msp.add_image(image_def, insert=(0, 0), size_in_units=(10, 10))

    properties = LayoutProperties.from_layout(msp)
    properties.set_colors("#ffffff")
    frontend = Frontend(RenderContext(msp.doc), backend)
    font_face = fonts.FontFace(filename="LiberationMono-Bold.ttf")
    frontend.push_property_override_function(
        lambda entity, props: setattr(props, "font", font_face)
    )
    frontend.draw_layout(msp, finalize=False, layout_properties=properties)
    assert_pixels(backend, filled=[(5.0, 5.0)], empty=[(4.5, 6.8), (5.6, 3.4)])


def test_xplayer_hpgl2_roundtrip_slash_o_preserves_both_counters(
    msp: Modelspace, backend: MatplotlibBackend
):
    msp.add_text("Ø", dxfattribs={"style": "TEST", "height": 8, "insert": (1, 1)})
    properties = LayoutProperties.from_layout(msp)
    properties.set_colors("#ffffff")
    plotter = drawing_hpgl2.PlotterBackend()
    Frontend(RenderContext(msp.doc), plotter).draw_layout(
        msp, finalize=True, layout_properties=properties
    )
    data = plotter.get_bytes(
        layout.Page(10, 10),
        render_box=BoundingBox2d([(0, 0), (10, 10)]),
    )
    hpgl2_player = record_plotter_output(data, MergeControl.NONE)
    xplayer.hpgl2_to_drawing(hpgl2_player, backend, bg_color="#ffffff")
    backend.ax.set(xlim=(0, 400), ylim=(0, 400))
    assert_pixels(
        backend,
        filled=[(4.5 * 40, 4.5 * 40)],
        empty=[(4.5 * 40, 7.0 * 40), (5.5 * 40, 3.5 * 40)],
    )


def test_xplayer_hpgl2_roundtrip_nested_hatch_preserves_hole(
    msp: Modelspace, backend: MatplotlibBackend
):
    add_nested_hatch(msp)
    properties = LayoutProperties.from_layout(msp)
    properties.set_colors("#ffffff")
    plotter = drawing_hpgl2.PlotterBackend()
    Frontend(RenderContext(msp.doc), plotter).draw_layout(
        msp, finalize=True, layout_properties=properties
    )
    data = plotter.get_bytes(
        layout.Page(10, 10),
        render_box=BoundingBox2d([(0, 0), (10, 10)]),
    )
    hpgl2_player = record_plotter_output(data, MergeControl.NONE)
    xplayer.hpgl2_to_drawing(hpgl2_player, backend, bg_color="#ffffff")
    backend.ax.set(xlim=(0, 400), ylim=(0, 400))
    assert_pixels(
        backend,
        filled=[(4.0 * 40, 4.0 * 40)],
        empty=[(6.0 * 40, 6.0 * 40)],
    )


def test_draw_entity_exception_does_not_leak_text_context(
    msp: Modelspace, backend: MatplotlibBackend, monkeypatch: pytest.MonkeyPatch
):
    text = msp.add_text("A", dxfattribs={"style": "TEST", "height": 2})
    ctx = RenderContext(msp.doc)
    frontend = Frontend(ctx, backend)

    def boom(*args, **kwargs):
        raise RuntimeError("draw failed")

    monkeypatch.setattr(frontend, "draw_text_entity_2d", boom)
    with pytest.raises(RuntimeError, match="draw failed"):
        frontend.draw_entity(text, ctx.resolve_all(text))

    assert backend.current_entity is None
    paths = [
        NumpyPath2d.from_vertices(Vec2.list(p), close=True) for p in (OUTER, INNER)
    ]
    backend.draw_filled_paths(paths, BackendProperties())
    assert_pixels(backend, filled=[(4, 4)], empty=[(6, 6)])
