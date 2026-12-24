#  Copyright (c) 2021, Manfred Moitzi
#  License: MIT License

import pytest
from ezdxf import colors

# DXF transparency value 0x020000TT
# 0x00 = fully transparent
# 0xff = opaque


@pytest.mark.parametrize(
    "t_int, t_float",
    [
        (0x02000000, 1.0),
        (0x0200007F, 0.5),
        (0x020000FF, 0.0),
        (0, 1.0),
        (127, 0.5),
        (255, 0.0),
    ],
)
def test_transparency_to_float(t_int, t_float):
    assert round(colors.transparency2float(t_int), 2) == t_float


@pytest.mark.parametrize(
    "t_int, t_float",
    [
        (0x02000000, 1.0),
        (0x0200007F, 0.5),
        (0x020000FF, 0.0),
    ],
)
def test_float_to_transparency(t_int, t_float):
    assert colors.float2transparency(t_float) == t_int


@pytest.mark.parametrize("alpha", range(256))
def test_transparency_round_trip(alpha):
    t_int = 0x02000000 | alpha
    assert colors.float2transparency(colors.transparency2float(t_int)) == t_int


@pytest.mark.parametrize("percent", range(101))
def test_float_to_transparency_truncates_the_exact_value(percent):
    assert colors.float2transparency(percent / 100) == 0x02000000 | int(
        (100 - percent) * 255 // 100
    )


def test_transparency_constants():
    assert colors.float2transparency(0.1) == colors.TRANSPARENCY_10
    assert colors.float2transparency(0.3) == colors.TRANSPARENCY_30
    assert colors.float2transparency(0.5) == colors.TRANSPARENCY_50
    assert colors.float2transparency(0.7) == colors.TRANSPARENCY_70
    assert colors.float2transparency(0.8) == colors.TRANSPARENCY_80
    assert colors.float2transparency(0.9) == colors.TRANSPARENCY_90


if __name__ == "__main__":
    pytest.main([__file__])
