#  Copyright (c) 2023, Manfred Moitzi
#  License: MIT License

import pytest

from ezdxf.math import Vec2
from ezdxf.path import Path, from_vertices
from ezdxf.npshapes import NumpyPath2d
from ezdxf.addons.drawing import hpgl2, layout
from ezdxf.addons.drawing.properties import BackendProperties
from ezdxf.addons.hpgl2 import api


def test_empty_page():
    backend = hpgl2.PlotterBackend()
    backend.draw_point(Vec2(0, 0), BackendProperties())
    assert backend.get_bytes(layout.Page(0, 0)) == b""


class TestPlotterBackend:
    @pytest.fixture
    def properties(self):
        return BackendProperties(color="#ff0000", lineweight=0.25)

    @pytest.fixture
    def result1(self, properties):
        backend = hpgl2.PlotterBackend()
        backend.draw_line(Vec2(0, 0), Vec2(100, 100), properties)
        return backend.compatible(layout.Page(0, 0))

    def test_enter_hpgl2_mode_prefix(self, result1):
        assert result1.startswith(b"%0B;")

    def test_init_commands_exist(self, result1):
        assert b"IN;" in result1
        assert b"BP;" in result1
        assert b"PS4000,4000;" in result1  # 40 plu = 1mm

    def test_pen_color_setup_exist(self, result1):
        assert b"PC1,255,0,0;" in result1

    def test_set_pen_command_exist(self, result1):
        assert b"SP1;" in result1

    def test_pen_width_command_exist(self, result1):
        assert b"PW0.25;" in result1

    def test_lines_are_7_bit_int_base_32_polyline_encoded(self, result1):
        assert b"PE7<=__?Yf?Yf;" in result1

    def test_curves_are_ascii_encoded_relative_bezier_curves(self, properties):
        path = Path((0, 0))
        path.curve4_to((100, 100), (25, 0), (75, 100))
        backend = hpgl2.PlotterBackend()
        backend.draw_path(NumpyPath2d(path), properties)
        result = backend.high_quality(layout.Page(0, 0))
        assert b"PU;PA0,0;PD;BR1000,0,3000,4000,4000,4000;PU;" in result

    def test_curve_coordinates_do_not_use_the_exponential_notation(self, properties):
        # paper roll: 30m = 1200000 plu
        path = Path((30000, 0))
        path.curve4_to((29999.75, 100), (30000, 25), (29999.75, 75))
        backend = hpgl2.PlotterBackend()
        backend.draw_line(Vec2(0, 0), Vec2(30000, 0), properties)
        backend.draw_path(NumpyPath2d(path), properties)
        result = backend.high_quality(layout.Page(0, 0))
        assert b"PU;PA1200000,0;PD;BR0,1000,-10,3000,-10,4000;PU;" in result


@pytest.mark.parametrize(
    "quality", ["compatible", "low_quality", "normal_quality", "high_quality"]
)
class TestRoundingErrorsDoNotAddUp:
    """The distance between the vertices is smaller than the resolution of the output."""

    COUNT = 20_000

    def plot(self, path: Path, quality: str):
        backend = hpgl2.PlotterBackend()
        backend.draw_path(NumpyPath2d(path), BackendProperties())
        data = getattr(backend, quality)(layout.Page(0, 0))
        # recorded content in plot units: 40 plu = 1mm
        return api.record_plotter_output(data, api.MergeControl.NONE).bbox()

    def test_polyline(self, quality):
        # 0.01mm = 0.4 plu
        vertices = [(i * 0.01, i * 0.005) for i in range(self.COUNT + 1)]
        bbox = self.plot(from_vertices(vertices), quality)
        assert bbox.size.x == pytest.approx(8000)
        assert bbox.size.y == pytest.approx(4000)

    def test_path_with_curves(self, quality):
        path = Path((0, 0))
        for i in range(self.COUNT // 10):
            x = i * 0.01
            path.curve4_to((x + 0.01, 0), (x + 0.003, 0), (x + 0.007, 0))
        path.line_to((20, 10))
        bbox = self.plot(path, quality)
        assert bbox.size.x == pytest.approx(800)
        assert bbox.size.y == pytest.approx(400)


if __name__ == "__main__":
    pytest.main([__file__])
