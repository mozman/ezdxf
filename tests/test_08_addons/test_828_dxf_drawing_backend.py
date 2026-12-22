#  Copyright (c) 2026, Manfred Moitzi
#  License: MIT License
import pytest

import ezdxf
from ezdxf.addons.drawing import Frontend, RenderContext
from ezdxf.addons.drawing.dxf import DXFBackend


def export(doc):
    export_doc = ezdxf.new()
    backend = DXFBackend(export_doc.modelspace())
    Frontend(RenderContext(doc), backend).draw_layout(doc.modelspace())
    return export_doc.modelspace()


def test_export_circle_as_splines():
    doc = ezdxf.new()
    doc.modelspace().add_circle((3, 2), radius=5)

    splines = export(doc).query("SPLINE")
    assert len(splines) > 0
    for spline in splines:
        for point in spline.flattening(0.01):
            assert point.distance((3, 2)) == pytest.approx(5, abs=1e-2)


def test_export_lines_and_curves_of_a_path():
    doc = ezdxf.new()
    doc.modelspace().add_lwpolyline([(0, 0, 0), (5, 0, 1), (5, 5, 0)], format="xyb")

    msp = export(doc)
    assert set(e.dxftype() for e in msp) == {"POLYLINE", "SPLINE"}
    polyline = msp.query("POLYLINE").first
    assert [v.dxf.location for v in polyline.vertices] == [(0, 0), (5, 0)]


if __name__ == "__main__":
    pytest.main([__file__])
