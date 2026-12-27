#  Copyright (c) 2023, Manfred Moitzi
#  License: MIT License

import pytest

import ezdxf
from ezdxf.math import Vec2
from ezdxf.path import Path
from ezdxf.npshapes import NumpyPath2d, NumpyPoints2d
from ezdxf.addons.drawing import Frontend, RenderContext, hpgl2, layout
from ezdxf.addons.drawing.properties import BackendProperties
from ezdxf.addons.hpgl2.api import MergeControl, record_plotter_output
from ezdxf.addons.hpgl2.backend import RecordType
from ezdxf.addons.hpgl2.properties import FillMethod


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

    def test_text_uses_nonzero_winding_and_hatch_uses_even_odd(self, properties):
        doc = ezdxf.new()
        doc.styles.add("TEST", font="LiberationMono-Bold.ttf")
        msp = doc.modelspace()
        msp.add_text("Ø", dxfattribs={"style": "TEST", "height": 5, "insert": (1, 1)})
        hatch = msp.add_hatch(color=1)
        hatch.paths.add_polyline_path(
            [(20, 0), (30, 0), (30, 10), (20, 10)], is_closed=True
        )

        backend = hpgl2.PlotterBackend()
        Frontend(RenderContext(doc), backend).draw_layout(msp)
        backend.draw_filled_polygon(
            NumpyPoints2d(Vec2.list([(40, 0), (50, 0), (50, 10)])), properties
        )
        result = backend.get_bytes(layout.Page(100, 100))

        assert b"PM2;FP1;" in result
        assert b"PM2;FP;" in result

        player = record_plotter_output(result, MergeControl.NONE)
        fill_methods = [
            rec_props.fill_method
            for rec_type, rec_props, _ in player.recordings()
            if rec_type == RecordType.FILLED_PATHS
        ]
        assert fill_methods == [
            FillMethod.NON_ZERO_WINDING,
            FillMethod.EVEN_ODD,
            FillMethod.EVEN_ODD,
        ]


if __name__ == "__main__":
    pytest.main([__file__])
