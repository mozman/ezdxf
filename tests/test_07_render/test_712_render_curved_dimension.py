#  Copyright (c) 2021, Manfred Moitzi
#  License: MIT License
import math

import pytest
import ezdxf
from ezdxf.document import Drawing
from ezdxf.math import Vec2, arc_angle_span_deg
from ezdxf.render.dim_curved import (
    detect_closer_defpoint,
    format_angular_text,
    _CurvedDimensionLine,
)


@pytest.fixture(scope="module")
def doc():
    return ezdxf.new(setup=True)


class TestDetectCloserDefpoints:
    @pytest.mark.parametrize(
        "d, offset",  # d=direction
        [
            (Vec2(1, 0), Vec2(0, 0)),  # +x direction
            (Vec2(0, 1), Vec2(1, -1)),  # +y direction
            (Vec2(-1, 0), Vec2(-2, 3)),  # -x direction
            (Vec2(0, -1), Vec2(2, -4)),  # -y direction
            (Vec2(2, -1), Vec2(20, 45)),  # angled
        ],
        ids=["(+x)", "(+y)", "(-x)", "(-y)", "angled"],
    )
    @pytest.mark.parametrize(
        "base",
        [
            0,
            0.5,
            1.0,
            1.5,
            2.0,  # equal -> p1
            -0.5,  # every base left of p1 is closer to p1
            -1.0,
            -100.0,
        ],
    )
    def test_p1_is_closer_to_base(self, base, d, offset):
        # e.g. for base=(-1, 0), d=(1, 0):
        #              base      p1        p2
        # (-x) <---2---(1)---0---(1)---2---(3)---> (+x)
        # By equality p1 if preferred over p2!
        # Shift system by an arbitrary offset!
        p1 = d * 1 + offset
        p2 = d * 3 + offset
        base = d * base + offset
        assert detect_closer_defpoint(d, base, p1, p2) is p1

    @pytest.mark.parametrize(
        "d, offset",  # d=direction
        [
            (Vec2(1, 0), Vec2(0, -1)),  # +x direction
            (Vec2(0, 1), Vec2(2, -2)),  # +y direction
            (Vec2(-1, 0), Vec2(2, 5)),  # -x direction
            (Vec2(0, -1), Vec2(1, 0)),  # -y direction
            (Vec2(2, -1), Vec2(20, 45)),  # angled
        ],
        ids=["(+x)", "(+y)", "(-x)", "(-y)", "angled"],
    )
    @pytest.mark.parametrize(
        "base",
        [
            2.5,
            3.0,
            4.0,  # every base right of p2 is closer to p2
            100.0,
        ],
    )
    def test_p2_is_closer_to_base(self, base, d, offset):
        # e.g. for base=(4.0, 0), d=(1, 0):
        #                      p1        p2    base
        # (-x) <---2---1---0---(1)---2---(3)---(4)---> (+x)
        # By equality p1 if preferred over p2!
        # Shift system by an arbitrary offset!
        p1 = d * 1 + offset
        p2 = d * 3 + offset
        base = d * base + offset
        assert detect_closer_defpoint(d, base, p1, p2) is p2


@pytest.mark.parametrize(
    "s,e",
    [
        [60, 120],
        [300, 240],  # passes 0
        [240, 300],
        [300, 30],  # passes 0
    ],
)
def test_dimension_line_divided_by_measurement_text(doc: Drawing, s, e):
    """Vertical centered measurement text should hide the part of the
    dimension line beneath the text. This creates two arcs instead of one.
    """
    msp = doc.modelspace()
    dim = msp.add_angular_dim_cra(
        center=Vec2(),
        radius=5,
        start_angle=s,
        end_angle=e,
        distance=2,
        override={"dimtad": 0},  # vertical centered text
    )
    dim.render()
    arcs = dim.dimension.get_geometry_block().query("ARC")
    assert len(arcs) == 2
    assert sum(
        arc_angle_span_deg(arc.dxf.start_angle, arc.dxf.end_angle) for arc in arcs
    ) < arc_angle_span_deg(
        s, e
    ), "sum of visual arcs should be smaller than the full arc"


def measure_fixed_angle(msp, angle: float):
    x_dist = 15
    radius = 3
    distance = 1
    delta = angle / 2.0
    for dimtad, y_dist in [[0, 0], [1, 20], [4, 40]]:
        for count in range(8):
            center = Vec2(x_dist * count, y_dist)
            main_angle = 45.0 * count
            start_angle = main_angle - delta
            end_angle = main_angle + delta
            yield msp.add_angular_dim_cra(
                center,
                radius,
                start_angle,
                end_angle,
                distance,
                override={"dimtad": dimtad},
            )


def test_text_and_arrows_fit_between_extension_lines(doc: Drawing):
    """There is enough space between extension lines is to place text and
    arrows.
    """
    for dim in measure_fixed_angle(doc.modelspace(), angle=20):
        render_obj = dim.render()
        assert isinstance(render_obj, _CurvedDimensionLine)
        assert render_obj.arrows_outside is False
        assert render_obj.measurement.is_wide_text is False
        assert render_obj.measurement.text_is_outside is False


@pytest.mark.parametrize("angle", [3, 6])
def test_has_outside_text_and_arrows(doc: Drawing, angle):
    """The space between extension lines is too narrow to place text and arrows."""
    for dim in measure_fixed_angle(doc.modelspace(), angle=angle):
        render_obj = dim.render()
        assert isinstance(render_obj, _CurvedDimensionLine)
        assert render_obj.arrows_outside is True
        assert render_obj.measurement.text_is_outside is True
        assert render_obj.measurement.is_wide_text is True


def test_has_outside_text_and_arrows_but_not_a_wide_text(doc: Drawing):
    """The space between extension lines is too narrow to place text and arrows,
    but the text alone has enough space.
    """
    for dim in measure_fixed_angle(doc.modelspace(), angle=9):
        render_obj = dim.render()
        assert isinstance(render_obj, _CurvedDimensionLine)
        assert render_obj.arrows_outside is True
        assert render_obj.measurement.text_is_outside is True
        assert render_obj.measurement.is_wide_text is False


def test_fixed_length_extension_lines(doc: Drawing):
    msp = doc.modelspace()
    dim = msp.add_angular_dim_cra(
        center=(0, 0),
        radius=5,
        distance=2,
        start_angle=0,
        end_angle=90,
        override={
            "dimfxlon": 1,  # use fixed length extension lines
            "dimexe": 0.7,  # length "above" the dimension line
            "dimfxl": 0.5,  # length "below" the dimension line
        },
    ).render()
    # only the extension lines are LINE entities:
    for line in dim.dimension.get_geometry_block().query("LINE"):
        length = line.dxf.start.distance(line.dxf.end)
        assert length == pytest.approx(0.5 + 0.7)


def test_dms_text_of_whole_angle(doc: Drawing):
    dim = doc.modelspace().add_angular_dim_cra(
        center=(0, 0),
        radius=5,
        start_angle=20,
        end_angle=30,  # the measured angle is 9.999999999999995°
        distance=1,
        override={"dimaunit": 1, "dimadec": 0},
    )
    dim.render()
    mtext = dim.dimension.get_geometry_block().query("MTEXT").first
    assert mtext.plain_text() == "10°"


class TestFormatAngularTextDMS:
    @pytest.mark.parametrize(
        "degrees, dimdec, expected",
        [
            (30 + 35 / 60 + 25.15 / 3600, 7, "30°35'25.15\""),
            (30 + 35 / 60 + 25.15 / 3600, 4, "30°35'25\""),
            (30 + 35 / 60 + 25.15 / 3600, 2, "30°35'"),
            (1 + 59 / 60 + 59.6 / 3600, 3, "2°0'0\""),
            (1 + 30 / 60 + 59.99 / 3600, 3, "1°31'0\""),
            (89.99999, 6, "90°0'0.0\""),
            (-1.5, 3, "-1°30'0\""),
            (-0.1, 3, "-0°6'0\""),
            (-0.00001, 3, "0°0'0\""),  # negative value rounds to zero
            (-0.00001, 2, "0°0'"),  # negative zero without seconds
            (-0.00001, 0, "0°"),  # negative zero degrees only
        ],
    )
    def test_dms_format(self, degrees, dimdec, expected):
        # angle_units=1 is degrees/minutes/seconds, dimdec is DIMADEC
        result = format_angular_text(math.radians(degrees), 1, None, dimdec, 0, ".")
        assert result == expected

    def test_whole_minutes_without_seconds(self):
        for minutes in range(360 * 60):
            d, m = divmod(minutes, 60)
            angle = math.radians(minutes / 60)
            assert format_angular_text(angle, 1, None, 2, 0, ".") == f"{d}°{m}'"
            assert format_angular_text(angle, 1, None, 0, 0, ".") == f"{d}°"

    @pytest.mark.parametrize(
        "degrees, dimdec, expected",
        [
            (-1.5, 2, "-1°30'"),
            (30.999, 0, "30°"),  # truncates, does not round up
            (30 + 35.99 / 60, 2, "30°35'"),
        ],
    )
    def test_dms_format_without_seconds(self, degrees, dimdec, expected):
        angle = math.radians(degrees)
        assert format_angular_text(angle, 1, None, dimdec, 0, ".") == expected

    @pytest.mark.parametrize(
        "seconds, dimzin, dimdsep, expected",
        [
            (25.10, 8, ".", "30°35'25.1\""),  # suppress trailing zeros
            (25.15, 0, ",", "30°35'25,15\""),  # comma decimal separator
        ],
    )
    def test_dms_format_options(self, seconds, dimzin, dimdsep, expected):
        degrees = 30 + 35 / 60 + seconds / 3600
        result = format_angular_text(math.radians(degrees), 1, None, 7, dimzin, dimdsep)
        assert result == expected


if __name__ == "__main__":
    pytest.main([__file__])
