# Copyright (c) 2026, Manfred Moitzi
# License: MIT License

import pytest

pytest.importorskip("matplotlib")

from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure

import ezdxf
from ezdxf.addons.drawing import Frontend, RenderContext
from ezdxf.addons.drawing.config import Configuration
from ezdxf.addons.drawing.matplotlib import MatplotlibBackend, POINTS
from ezdxf.addons.drawing.properties import (
    BackendProperties,
    LayoutProperties,
    Properties,
)
from ezdxf.entities import DXFGraphic, factory
from ezdxf.layouts import Modelspace
from ezdxf.math import Vec2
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


@pytest.mark.parametrize("lineweight_mm", [0.18, 0.25, 0.35, 0.5])
def test_lineweight_is_converted_from_mm_to_points(
    backend: MatplotlibBackend, lineweight_mm: float
):
    backend.configure(Configuration(min_lineweight=0.0))
    actual = backend.get_lineweight(BackendProperties(lineweight=lineweight_mm))
    assert actual == pytest.approx(lineweight_mm * POINTS)


def test_min_lineweight_is_converted_from_config_units_to_points(
    backend: MatplotlibBackend,
):
    backend.configure(Configuration(min_lineweight=1.0))  # 1/300 inch = 0.24 pt
    actual = backend.get_lineweight(BackendProperties(lineweight=0.01))
    assert actual == pytest.approx(72.0 / 300.0)


def test_default_min_lineweight_is_one_pixel_in_points(
    backend: MatplotlibBackend,
):
    backend.configure(Configuration())
    actual = backend.get_lineweight(BackendProperties(lineweight=0.01))
    assert actual == pytest.approx(72.0 / 100.0)


def test_draw_line_uses_lineweight_in_points(backend: MatplotlibBackend):
    backend.configure(Configuration(min_lineweight=0.0))
    properties = BackendProperties(color="#000000", lineweight=0.5)
    backend.draw_line(Vec2(0, 0), Vec2(1, 0), properties)
    assert backend.ax.lines[-1].get_linewidth() == pytest.approx(0.5 * POINTS)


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
