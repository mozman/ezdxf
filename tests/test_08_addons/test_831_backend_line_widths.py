#  Copyright (c) 2027, Manfred Moitzi
#  License: MIT License
import pytest

from ezdxf.addons.drawing import hpgl2, layout, svg
from ezdxf.addons.drawing.config import Configuration, LineweightPolicy

PAGE = layout.Page(200, 100)
SETTINGS = layout.Settings(max_stroke_width=0.01, fixed_stroke_width=0.5)


def svg_widths(config, *lineweights):
    # 1 viewBox unit = 0.0002 mm
    backend = svg.SVGRenderBackend(PAGE, SETTINGS)
    backend.configure(config)
    return [backend.resolve_stroke_width(w) * 0.0002 for w in lineweights]


def hpgl2_widths(config, *lineweights):
    backend = hpgl2._RenderBackend(PAGE, settings=SETTINGS)
    backend.configure(config)
    return [backend.resolve_pen_width(w) for w in lineweights]


def pymupdf_widths(config, *lineweights):
    pytest.importorskip("pymupdf")
    from ezdxf.addons.drawing import pymupdf

    # The output coordinate space of this backend is the page size in points.
    settings = layout.Settings(
        max_stroke_width=0.01, fixed_stroke_width=0.5, output_coordinate_space=800
    )
    backend = pymupdf.PyMuPdfRenderBackend(PAGE, settings)
    backend.configure(config)
    return [backend.resolve_stroke_width(w) / pymupdf.MM_TO_POINTS for w in lineweights]


all_backends = pytest.mark.parametrize(
    "widths", [svg_widths, hpgl2_widths, pymupdf_widths]
)


@all_backends
def test_lineweight_scaling_does_not_depend_on_the_drawing_order(widths):
    # The scaled width of the first line is the lineweight of the second line.
    config = Configuration(lineweight_scaling=0.5)
    assert widths(config, 1.0, 0.5) == pytest.approx([0.5, 0.25])
    assert widths(config, 0.5, 1.0) == pytest.approx([0.25, 0.5])


@all_backends
def test_zero_lineweight_scaling_uses_the_min_lineweight(widths):
    config = Configuration(lineweight_scaling=0, min_lineweight=6)  # 6/300 inch
    assert widths(config, 0.25, 1.0) == pytest.approx([0.508, 0.508], abs=0.01)


@pytest.mark.parametrize(
    "widths, expected",
    [(svg_widths, 1.0), (hpgl2_widths, 1.0), (pymupdf_widths, 4 * 25.4 / 72)],
)
def test_relative_fixed_policy_uses_the_fixed_stroke_width(widths, expected):
    config = Configuration(lineweight_policy=LineweightPolicy.RELATIVE_FIXED)
    assert widths(config, 0.25, 1.0) == pytest.approx([expected, expected])
