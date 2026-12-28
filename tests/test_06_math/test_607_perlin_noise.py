# Copyright (c) 2018 Manfred Moitzi
# License: MIT License
from __future__ import annotations
import math
import random

import pytest

from ezdxf.math import perlin
from ezdxf.math.perlin import (
    BaseNoise,
    SimplexNoise,
    TileableNoise,
    grad3,
    lerp,
    snoise2,
    snoise3,
    tnoise3,
)


def test_simplex_2d_range():
    for i in range(-100, 100, 10):
        x = i * 0.49
        y = -i * 0.67
        n = snoise2(x, y)
        assert -1.0 <= n <= 1.0, (x, y, n)
        assert type(n) is float


def test_simplex_2d_octaves_range():
    for i in range(-100, 100, 10):
        x = -i * 0.49
        y = i * 0.67
        total = 0.0
        amplitude = 1.0
        frequency = 1.0
        for _ in range(10):
            n = snoise2(x * frequency, y * frequency)
            assert -1.0 <= n <= 1.0, (x, y, n)
            total += n * amplitude
            amplitude *= 0.5
            frequency *= 2.0
        assert math.isfinite(total)


def test_simplex_3d_range():
    for i in range(-100, 100, 10):
        x = i * 0.31
        y = -i * 0.7
        z = i * 0.19
        n = snoise3(x, y, z)
        assert -1.0 <= n <= 1.0, (x, y, z, n)
        assert type(n) is float


def test_simplex_3d_octaves_range():
    for i in range(-100, 100, 10):
        x = -i * 0.12
        y = i * 0.55
        z = i * 0.34
        total = 0.0
        amplitude = 1.0
        frequency = 1.0
        for o in range(10):
            n = snoise3(x * frequency, y * frequency, z * frequency)
            assert -1.0 <= n <= 1.0, (x, y, z, o + 1, n)
            total += n * amplitude
            amplitude *= 0.5
            frequency *= 2.0
        assert math.isfinite(total)


@pytest.mark.parametrize(
    "x, y, expected",
    [
        (0.5, 0.25, -0.6471486502994073),
        (-1.25, 3.75, 0.49009496295863536),
        (12.34, -56.78, 0.06586518489189512),
    ],
)
def test_simplex_2d_golden_values(x, y, expected):
    assert snoise2(x, y) == pytest.approx(expected, abs=1e-12)


@pytest.mark.parametrize(
    "x, y, z, expected",
    [
        (0.5, 0.25, 0.125, 0.34345447724110784),
        (-1.25, 3.75, -2.5, 0.27150208333333337),
        (12.34, -56.78, 9.01, 0.479765626592227),
    ],
)
def test_simplex_3d_golden_values(x, y, z, expected):
    assert snoise3(x, y, z) == pytest.approx(expected, abs=1e-12)


@pytest.mark.parametrize(
    "x, y, z, repeat, base, expected",
    [
        (0.5, 0.25, 0.125, 4, 0, -0.08358576893806458),
        (0.5, 0.25, 0.125, 4, 3, -0.22635089606046677),
        (-0.5, 0.25, 0.125, 4, 0, -0.3574102073907852),
        (-2.25, 7.1, -0.1, 8, 2, 0.22146427810875025),
        (10.25, 20.75, -30.125, 16, 5, None),
    ],
)
def test_tileable_3d_golden_values(x, y, z, repeat, base, expected):
    result = tnoise3(x, y, z, repeat, base)
    if expected is not None:
        assert result == pytest.approx(expected, abs=1e-12)
    else:
        assert -1.0 <= result <= 1.0


def test_simplex_2d_known_extrema():
    value = snoise2(2.122, 1.127)
    assert value == pytest.approx(-0.9361509443187559, abs=1e-12)
    assert abs(value) > 0.93
    for dx in (-0.01, 0.0, 0.01):
        for dy in (-0.01, 0.0, 0.01):
            n = snoise2(2.122 + dx, 1.127 + dy)
            assert -1.0 <= n <= 1.0


def test_simplex_3d_known_extrema():
    value = snoise3(0.708, 0.718, 0.592)
    assert value == pytest.approx(-0.9739587951840069, abs=1e-12)
    assert abs(value) > 0.97
    for dx in (-0.01, 0.0, 0.01):
        for dy in (-0.01, 0.0, 0.01):
            for dz in (-0.01, 0.0, 0.01):
                n = snoise3(0.708 + dx, 0.718 + dy, 0.592 + dz)
                assert -1.0 <= n <= 1.0


def test_simplex_noise_is_continuous():
    delta = 1e-6
    for i in range(100):
        x = i * 0.37 - 5.0
        y = i * 0.23 - 3.0
        z = i * 0.19 - 2.0
        assert abs(snoise2(x, y) - snoise2(x + delta, y + delta)) < 1e-4
        assert abs(snoise3(x, y, z) - snoise3(x + delta, y + delta, z + delta)) < 1e-4


@pytest.mark.parametrize(
    "x, y, z, repeat, base",
    [
        (-0.5, 0.25, 0.125, 4, 0),
        (3.5, -2.25, 7.75, 8, 2),
        (-2.25, 7.1, -0.1, 8, 2),
        (0.0, 1.0, -1.0, 16, 5),
        (-4.0, 8.0, -16.0, 4, 0),
    ],
)
def test_tileable_noise_tiles_positive_and_negative_coordinates(x, y, z, repeat, base):
    expected = tnoise3(x, y, z, repeat, base)
    assert -1.0 <= expected <= 1.0
    for shift in (-2, -1, 1, 2):
        offset = shift * repeat
        assert tnoise3(x + offset, y, z, repeat, base) == pytest.approx(
            expected, abs=1e-12
        )
        assert tnoise3(x, y + offset, z, repeat, base) == pytest.approx(
            expected, abs=1e-12
        )
        assert tnoise3(x, y, z + offset, repeat, base) == pytest.approx(
            expected, abs=1e-12
        )


def test_tileable_noise_is_periodic_across_zero():
    repeat = 4
    for x in (0.0, -0.25, -0.5, -1.0, -2.25, -3.999):
        negative = tnoise3(x, 0.3, -0.7, repeat)
        positive = tnoise3(x + repeat, 0.3, -0.7, repeat)
        assert negative == pytest.approx(positive, abs=1e-12)


def test_tileable_noise_is_continuous_at_period_boundary():
    repeat = 4
    left = tnoise3(-1e-9, 0.3, -0.7, repeat)
    right = tnoise3(repeat - 1e-9, 0.3, -0.7, repeat)
    assert left == pytest.approx(right, abs=1e-6)


def test_tileable_noise_custom_period():
    noise = TileableNoise(permutation_table=tuple(range(8)))
    value = noise.noise3(0.5, 0.25, 0.125, repeat=4, base=4)
    assert -1.0 <= value <= 1.0
    with pytest.raises(ValueError):
        noise.noise3(0.5, 0.25, 0.125, repeat=9)
    with pytest.raises(ValueError):
        noise.noise3(0.5, 0.25, 0.125, repeat=4, base=5)


def test_default_base_noise():
    noise = BaseNoise()
    assert noise.period == 256
    assert len(noise.permutation) == 512
    assert noise.permutation == noise.permutation[:256] * 2


def test_default_permutation_compatibility_quirk():
    assert len(perlin._permutation) == 256
    assert perlin._permutation.count(9) == 2
    assert 19 not in perlin._permutation


def test_permutation_table_from_generator():
    noise = BaseNoise(permutation_table=(i for i in range(16)))
    assert noise.period == 16
    assert noise.permutation == tuple(range(16)) * 2


@pytest.mark.parametrize("noise_class", [BaseNoise, SimplexNoise, TileableNoise])
@pytest.mark.parametrize(
    "kwargs, error",
    [
        ({"period": 0}, ValueError),
        ({"period": -4}, ValueError),
        ({"period": 1.5}, TypeError),
        ({"period": "16"}, TypeError),
        ({"permutation_table": []}, ValueError),
        ({"permutation_table": [0, -1]}, ValueError),
        ({"permutation_table": [0, 1, 3]}, ValueError),
        ({"permutation_table": [0, 1.0]}, TypeError),
        ({"permutation_table": [0, "1"]}, TypeError),
        ({"period": 4, "permutation_table": [0, 1, 2, 3]}, ValueError),
    ],
)
def test_invalid_period_and_permutation_table(noise_class, kwargs, error):
    with pytest.raises(error):
        noise_class(**kwargs)


def test_valid_custom_period():
    noise = SimplexNoise(period=1)
    assert noise.period == 1
    assert noise.permutation == (0, 0)
    noise = BaseNoise(period=16)
    assert noise.period == 16
    assert sorted(noise.permutation[:16]) == list(range(16))
    assert noise.permutation == noise.permutation[:16] * 2


def test_randomize_validation_keeps_state():
    noise = SimplexNoise(permutation_table=tuple(range(8)))
    expected = noise.permutation
    with pytest.raises(ValueError):
        noise.randomize(0)
    assert noise.permutation == expected
    with pytest.raises(ValueError):
        noise.randomize(-4)
    assert noise.permutation == expected
    with pytest.raises(TypeError):
        noise.randomize(8.0)
    assert noise.permutation == expected


def test_randomize_determinism_under_random_seed():
    random.seed(42)
    noise1 = SimplexNoise(period=16)
    random.seed(42)
    noise2 = SimplexNoise(period=16)
    assert noise1.permutation == noise2.permutation
    assert sorted(noise1.permutation[:16]) == list(range(16))

    random.seed(1234)
    noise1.randomize()
    random.seed(1234)
    noise2.randomize()
    assert noise1.period == 16
    assert noise1.permutation == noise2.permutation


def test_randomize_updates_period():
    noise = BaseNoise(permutation_table=tuple(range(4)))
    random.seed(7)
    noise.randomize(12)
    assert noise.period == 12
    assert sorted(noise.permutation[:12]) == list(range(12))
    assert noise.permutation == noise.permutation[:12] * 2


@pytest.mark.parametrize(
    "func, args",
    [
        (snoise2, (math.nan, 0.0)),
        (snoise2, (0.0, math.inf)),
        (snoise2, (-math.inf, 0.0)),
        (snoise2, (1e200, 0.5)),
        (snoise2, (0.5, -1e200)),
        (snoise3, (math.nan, 0.0, 0.0)),
        (snoise3, (0.0, math.inf, 0.0)),
        (snoise3, (0.0, 0.0, -math.inf)),
        (snoise3, (1e308, 0.0, 0.0)),
        (tnoise3, (math.nan, 0.0, 0.0, 4)),
        (tnoise3, (0.0, math.inf, 0.0, 4)),
        (tnoise3, (0.0, 0.0, -math.inf, 4)),
        (tnoise3, (1e308, 0.0, 0.0, 4)),
    ],
)
def test_noise_rejects_invalid_coordinates(func, args):
    with pytest.raises(ValueError):
        func(*args)


@pytest.mark.parametrize(
    "func, args",
    [
        (snoise2, ("0.5", 0.0)),
        (snoise2, (None, 0.0)),
        (snoise3, (0.0, "1.0", 0.0)),
        (tnoise3, (0.0, 0.0, "1.0", 4)),
    ],
)
def test_noise_rejects_non_numeric_coordinates(func, args):
    with pytest.raises(TypeError):
        func(*args)


@pytest.mark.parametrize(
    "kwargs, error",
    [
        ({"repeat": 0}, ValueError),
        ({"repeat": -4}, ValueError),
        ({"repeat": 257}, ValueError),
        ({"repeat": 4.0}, TypeError),
        ({"repeat": "4"}, TypeError),
        ({"repeat": 4, "base": -10}, ValueError),
        ({"repeat": 4, "base": 253}, ValueError),
        ({"repeat": 4, "base": 300}, ValueError),
        ({"repeat": 4, "base": 1.0}, TypeError),
    ],
)
def test_tileable_noise_validates_repeat_and_base(kwargs, error):
    with pytest.raises(error):
        tnoise3(0.5, 0.25, 0.125, **kwargs)


def test_tileable_noise_accepts_maximum_base_and_repeat():
    value = tnoise3(0.5, 0.25, 0.125, repeat=4, base=252)
    assert -1.0 <= value <= 1.0


@pytest.mark.parametrize(
    "x, y, z",
    [
        (1e150, 1e150, 1e150),
        (-1e150, 1e150, -1e150),
        (1e150, -1e150, -1e150),
        (-1e150, -1e150, 1e150),
    ],
)
def test_noise_accepts_documented_coordinate_limit(x, y, z):
    for value in (
        snoise2(x, y),
        snoise3(x, y, z),
        tnoise3(x, y, z, 4),
    ):
        assert math.isfinite(value)
        assert -1.0 <= value <= 1.0


@pytest.mark.parametrize(
    "x, y, z",
    [
        (1e9, -2e9, 3e9),
        (-1e12, 2e12, -3e12),
        (2**52, -(2**52), 2**52),
    ],
)
def test_noise_far_from_origin_stays_in_range(x, y, z):
    for value in (
        snoise2(x, y),
        snoise3(x, y, z),
        tnoise3(x, y, z, 4),
    ):
        assert math.isfinite(value)
        assert -1.0 <= value <= 1.0


def test_lerp():
    assert lerp(0.0, 2.0, 6.0) == 2.0
    assert lerp(0.5, 2.0, 6.0) == 4.0
    assert lerp(1.0, 2.0, 6.0) == 6.0


def test_grad3():
    assert grad3(0, 1.0, 2.0, 3.0) == 3.0
    assert grad3(1, 1.0, 2.0, 3.0) == 1.0
    assert grad3(16, 1.0, 2.0, 3.0) == 3.0


def test_module_exports():
    assert perlin.__all__ == [
        "BaseNoise",
        "SimplexNoise",
        "TileableNoise",
        "grad3",
        "lerp",
        "snoise2",
        "snoise3",
        "tnoise3",
    ]
    assert not hasattr(perlin, "__version__")
    for name in ("floor", "sqrt", "randint", "fmod"):
        assert name not in perlin.__all__
