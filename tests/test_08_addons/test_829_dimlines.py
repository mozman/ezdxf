#  Copyright (c) 2026, Manfred Moitzi
#  License: MIT License
import pytest

from ezdxf.addons.dimlines import LinearDimension


@pytest.fixture
def dimline():
    return LinearDimension((0, 0), (1, 0), dimstyle="Default")


@pytest.mark.parametrize(
    "value,roundval,expected",
    [
        (1.0, 0, "1"),
        (1.0, 2, "1"),  # "1.00" -> "1"
        (1.25, 2, "1.25"),
        (1.2, 2, "1.2"),  # "1.20" -> "1.2"
        (1.005, 3, "1.005"),
        (10.0, 1, "10"),  # "10.0" -> "10"
        (1000.0, 1, "1000"),  # the zeros before the point are kept
        (0.5, 3, "0.5"),  # "0.500" -> "0.5"
    ],
)
def test_format_dimtext_strips_trailing_zeros(dimline, value, roundval, expected):
    dimline.roundval = roundval
    assert dimline.format_dimtext(value) == expected


def test_format_dimtext_keeps_prefix_and_suffix():
    dimline = LinearDimension((0, 0), (1, 0), dimstyle="angle.deg")
    dimline.roundval = 2
    assert dimline.format_dimtext(1.0) == "1°"
