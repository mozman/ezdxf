#  Copyright (c) 2020-2026, Manfred Moitzi
#  License: MIT License

import math

import pytest
from ezdxf.render import _linetypes
from ezdxf.render.linetypes import LineTypeRenderer
from ezdxf.render._linetypes import (
    _LineTypeRenderer,
    _normalize_dashes,
    _normalize_pattern,
)
from ezdxf.acc import USE_C_EXT

renderer_classes = [_LineTypeRenderer]

if USE_C_EXT:
    from ezdxf.acc.linetypes import _LineTypeRenderer as CLineTypeRenderer

    renderer_classes.append(CLineTypeRenderer)


class _InvalidDash:
    def __hash__(self):
        return hash(1.0)

    def __eq__(self, other):
        return other == 1.0

    def __float__(self):
        raise TypeError("cannot convert to float")


class _TupleSubclass(tuple):
    def __new__(cls, values, iter_values):
        instance = super().__new__(cls, values)
        instance._iter_values = tuple(iter_values)
        return instance

    def __iter__(self):
        return iter(self._iter_values)


class _HashGuardTuple(_TupleSubclass):
    def __hash__(self):
        raise AssertionError("tuple subclass must not be used as cache key")


@pytest.fixture(params=renderer_classes)
def ltr_class(request):
    return request.param


def test_line_type_solid(ltr_class):
    ltr = ltr_class(dashes=tuple())
    assert ltr.is_solid is True
    assert list(ltr.line_segment((0, 0), (5, 0))) == [((0, 0), (5, 0))]


def test_single_element_pattern_is_solid(ltr_class):
    ltr = ltr_class(dashes=(1.0,))
    assert ltr.is_solid is True
    assert list(ltr.line_segment((0, 0), (5, 0))) == [((0, 0), (5, 0))]


def test_is_solid_is_read_only(ltr_class):
    ltr = ltr_class(dashes=(1.0, 1.0))
    with pytest.raises(AttributeError):
        ltr.is_solid = True


def test_line_start_is_end(ltr_class):
    ltr = ltr_class(dashes=tuple())
    assert list(ltr.line_segment((0, 0), (0, 0))) == [((0, 0), (0, 0))]


def test_dashed_line_start_is_end(ltr_class):
    ltr = ltr_class(dashes=(1.0, 1.0))
    assert list(ltr.line_segment((1, 1), (1, 1))) == [((1, 1), (1, 1))]


def test_dashed_line_close_points(ltr_class):
    ltr = ltr_class(dashes=(1.0, 1.0))
    result = list(ltr.line_segment((0, 0), (1e-13, 0)))
    assert result == [((0, 0), (1e-13, 0))]


def test_dashed_line_2(ltr_class):
    ltr = ltr_class(dashes=(1, 1))
    result = list(ltr.line_segment((0, 0), (2, 0)))
    assert len(result) == 1
    assert result[0] == ((0, 0), (1, 0))


def test_dashed_line_4(ltr_class):
    ltr = ltr_class(dashes=(1, 1))
    result = list(ltr.line_segment((0, 0), (4, 0)))
    assert len(result) == 2
    assert result[0] == ((0, 0), (1, 0))
    # 1,0 -> 2,0 is a gap
    assert result[1] == ((2, 0), (3, 0))


def test_dash_dot_2x_render_issue(ltr_class):
    # DASHDOTX2 (0, 0) -> (20, 0)
    ltr = ltr_class(dashes=(2.0, 0.2, 0.1, 0.2))
    result = list(ltr.line_segment((0, 0), (20, 0)))
    last_segment = result[-1]
    # Last segment is very, very short:
    assert last_segment[0].isclose(last_segment[1])


def test_dash_of_length_zero_is_a_point(ltr_class):
    # DOT: point, gap, point, gap, ...
    ltr = ltr_class(dashes=(0.0, 1.0))
    result = list(ltr.line_segment((0, 0), (3, 0)))
    assert result == [((0, 0), (0, 0)), ((1, 0), (1, 0)), ((2, 0), (2, 0))]


def test_dash_dot_pattern_keeps_the_points(ltr_class):
    ltr = ltr_class(dashes=(2.0, 1.0, 0.0, 1.0))
    result = list(ltr.line_segment((0, 0), (10, 0)))
    assert result == [
        ((0, 0), (2, 0)),
        ((3, 0), (3, 0)),
        ((4, 0), (6, 0)),
        ((7, 0), (7, 0)),
        ((8, 0), (10, 0)),
    ]


def test_dashed_line_with_both_renderers(ltr_class):
    ltr = ltr_class(dashes=(1.0, 1.0))
    result = list(ltr.line_segment((0, 0), (4, 0)))
    assert result == [((0, 0), (1, 0)), ((2, 0), (3, 0))]


def test_odd_pattern_gets_trailing_gap(ltr_class):
    ltr = ltr_class(dashes=(1.0, 1.0, 1.0))
    assert ltr._dashes == (1.0, 1.0, 1.0, 0.0)
    result = list(ltr.line_segment((0, 0), (4, 0)))
    assert result == [
        ((0, 0), (1, 0)),
        ((2, 0), (3, 0)),
        ((3, 0), (4, 0)),
    ]


def test_tiny_dash_lengths_become_points(ltr_class):
    ltr = ltr_class(dashes=(1e-13, 1.0))
    result = list(ltr.line_segment((0, 0), (3, 0)))
    assert result == [((0, 0), (0, 0)), ((1, 0), (1, 0)), ((2, 0), (2, 0))]


@pytest.mark.parametrize(
    "pattern",
    [
        (-1.0, 1.0),
        (1.0, -0.1),
        (-1e-13, 1.0),
        (math.nan, 1.0),
        (math.inf, 1.0),
        (1.0, -math.inf),
    ],
)
def test_rejects_invalid_dash_values(ltr_class, pattern):
    with pytest.raises(ValueError):
        ltr_class(pattern)


@pytest.mark.parametrize(
    "pattern",
    [
        (0.0, 0.0),
        (0.0, 1e-13),
        (1e-13, 1e-13),
        (1e-13, 1e-13, 1e-13),
    ],
)
def test_rejects_all_zero_patterns(ltr_class, pattern):
    with pytest.raises(ValueError):
        ltr_class(pattern)


@pytest.mark.parametrize(
    "pattern",
    [
        "11",
        b"11",
        bytearray(b"11"),
        memoryview(b"11"),
        ("1", 1.0),
        (1.0, None),
        (1.0, object()),
    ],
)
def test_rejects_non_numeric_patterns(ltr_class, pattern):
    with pytest.raises(TypeError):
        ltr_class(pattern)


def test_cold_cache_rejects_complex_dash(ltr_class):
    _normalize_pattern.cache_clear()
    with pytest.raises(TypeError):
        ltr_class((complex(2.0, 0.0), 1.0))


def test_warm_cache_rejects_complex_dash(ltr_class):
    _normalize_pattern.cache_clear()
    ltr_class((1.0, 1.0))
    with pytest.raises(TypeError):
        ltr_class((1 + 0j, 1.0))


@pytest.mark.parametrize("warm_cache", [False, True])
def test_cache_does_not_skip_custom_dash_validation(ltr_class, warm_cache):
    _normalize_pattern.cache_clear()
    if warm_cache:
        ltr_class((1.0, 1.0))
    with pytest.raises(TypeError):
        ltr_class((_InvalidDash(), 1.0))


def test_cold_cache_rejects_tuple_subclass_with_non_finite_values():
    _normalize_pattern.cache_clear()
    sneaky = _TupleSubclass((1.0, 1.0), (math.nan, 1.0))
    with pytest.raises(ValueError):
        _normalize_dashes(sneaky)


def test_warm_cache_rejects_tuple_subclass_with_non_finite_values():
    _normalize_pattern.cache_clear()
    assert _normalize_dashes((1.0, 1.0)) == (1.0, 1.0)
    sneaky = _TupleSubclass((1.0, 1.0), (math.nan, 1.0))
    with pytest.raises(ValueError):
        _normalize_dashes(sneaky)


def test_warm_cache_rejects_tuple_subclass_with_negative_values():
    _normalize_pattern.cache_clear()
    assert _normalize_dashes((1.0, 1.0)) == (1.0, 1.0)
    sneaky = _TupleSubclass((1.0, 1.0), (-1.0, 1.0))
    with pytest.raises(ValueError):
        _normalize_dashes(sneaky)


def test_warm_cache_accepts_tuple_subclass_with_exact_float_values():
    _normalize_pattern.cache_clear()
    assert _normalize_dashes((1.0, 1.0)) == (1.0, 1.0)
    sneaky = _HashGuardTuple((1.0, 1.0), (1.0, 1.0))
    assert _normalize_dashes(sneaky) == (1.0, 1.0)
    info = _normalize_pattern.cache_info()
    assert (info.hits, info.misses, info.currsize) == (1, 1, 1)


def test_invalid_inputs_do_not_populate_pattern_cache():
    _normalize_pattern.cache_clear()
    patterns = [
        (-1.0, 1.0),
        (1.0, math.nan),
        (0.0, 0.0),
        (1 + 0j, 1.0),
        ("1", 1.0),
    ]
    for pattern in patterns:
        with pytest.raises((TypeError, ValueError)):
            _normalize_dashes(pattern)
    info = _normalize_pattern.cache_info()
    assert (info.hits, info.currsize) == (0, 0)


def test_exact_float_sequences_use_cached_normalization():
    _normalize_pattern.cache_clear()
    assert _normalize_dashes((1.0, 1.0)) == (1.0, 1.0)
    assert _normalize_pattern.cache_info().misses == 1
    assert _normalize_dashes([1.0, 1.0]) == (1.0, 1.0)
    info = _normalize_pattern.cache_info()
    assert (info.hits, info.misses) == (1, 1)


def test_exact_int_sequences_use_cached_normalization():
    _normalize_pattern.cache_clear()
    assert _normalize_dashes((1, 1)) == (1.0, 1.0)
    assert _normalize_pattern.cache_info().misses == 1
    assert _normalize_dashes((1.0, 1.0)) == (1.0, 1.0)
    info = _normalize_pattern.cache_info()
    assert (info.hits, info.misses) == (1, 1)


def test_accepts_arbitrary_iterable(ltr_class):
    pattern = (value for value in (1.0, 1.0))
    ltr = ltr_class(pattern)
    result = list(ltr.line_segment((0, 0), (4, 0)))
    assert result == [((0, 0), (1, 0)), ((2, 0), (3, 0))]


def test_input_mutation_does_not_change_pattern(ltr_class):
    pattern = [1.0, 1.0]
    ltr = ltr_class(pattern)
    pattern[0] = 10.0
    pattern[1] = 10.0
    result = list(ltr.line_segment((0, 0), (4, 0)))
    assert result == [((0, 0), (1, 0)), ((2, 0), (3, 0))]


@pytest.mark.parametrize("pattern", [tuple(), (1.0, 1.0)])
@pytest.mark.parametrize(
    ("start", "end"),
    [
        ((math.nan, 0, 0), (1, 0, 0)),
        ((0, 0, 0), (math.inf, 0, 0)),
        ((0, -math.inf, 0), (1, 0, 0)),
        ((0, 0, 0), (1, 0, math.nan)),
    ],
)
def test_rejects_non_finite_coordinates(ltr_class, pattern, start, end):
    ltr = ltr_class(pattern)
    with pytest.raises(ValueError):
        list(ltr.line_segment(start, end))


def test_lazy_iteration_state(ltr_class):
    ltr = ltr_class(dashes=(1.0, 1.0))
    generator = ltr.line_segment((0, 0), (5, 0))
    assert next(generator) == ((0, 0), (1, 0))
    # Only the first dash is consumed; the next line continues with the gap.
    result = list(ltr.line_segment((10, 0), (12, 0)))
    assert result == [((11, 0), (12, 0))]
    generator.close()


def test_reinitialization_replaces_pattern(ltr_class):
    ltr = ltr_class(dashes=(1.0, 1.0))
    assert ltr.is_solid is False
    ltr.__init__(tuple())
    assert ltr.is_solid is True
    assert list(ltr.line_segment((0, 0), (2, 0))) == [((0, 0), (2, 0))]
    ltr.__init__(dashes=(2.0, 2.0))
    assert ltr.is_solid is False
    result = list(ltr.line_segment((0, 0), (4, 0)))
    assert result == [((0, 0), (2, 0))]


@pytest.mark.skipif(not USE_C_EXT, reason="Cython extension is not available")
@pytest.mark.parametrize(
    ("pattern", "start", "end"),
    [
        ((1.0, 1.0), (0, 0), (1e-9, 0)),
        ((0.1, 0.05), (0, 0), (1, 1)),
        ((1.0, 1.0), (0.25, -0.5), (3.0, 4.0)),
    ],
)
def test_python_and_cython_geometry_parity(pattern, start, end):
    py_renderer = _LineTypeRenderer(pattern)
    cy_renderer = CLineTypeRenderer(pattern)
    assert list(py_renderer.line_segment(start, end)) == list(
        cy_renderer.line_segment(start, end)
    )


@pytest.mark.skipif(not USE_C_EXT, reason="Cython extension is not available")
def test_python_and_cython_lazy_state_parity():
    py_renderer = _LineTypeRenderer((1.0, 1.0))
    cy_renderer = CLineTypeRenderer((1.0, 1.0))
    py_generator = py_renderer.line_segment((0, 0), (5, 0))
    cy_generator = cy_renderer.line_segment((0, 0), (5, 0))
    assert next(py_generator) == next(cy_generator)
    assert list(py_renderer.line_segment((10, 0), (12, 0))) == list(
        cy_renderer.line_segment((10, 0), (12, 0))
    )
    py_generator.close()
    cy_generator.close()


def test_oversized_segment_raises(ltr_class):
    ltr = ltr_class(dashes=(1.0, 1.0))
    with pytest.raises(ValueError):
        list(ltr.line_segment((0, 0), (1e12, 0)))


def test_piece_limit_does_not_affect_solid_renderer(ltr_class):
    ltr = ltr_class(dashes=tuple())
    result = list(ltr.line_segment((0, 0), (1e12, 0)))
    assert result == [((0, 0), (1e12, 0))]


def test_huge_dash_lengths_do_not_overflow_limit_estimate(ltr_class):
    ltr = ltr_class(dashes=(1e308, 1e308))
    result = list(ltr.line_segment((0, 0), (1, 0)))
    assert result == [((0, 0), (1, 0))]


def test_piece_limit_is_configurable_in_python(monkeypatch):
    monkeypatch.setattr(_linetypes, "MAX_DASH_PIECES", 10)
    ltr = _LineTypeRenderer(dashes=(1.0, 1.0))
    assert list(ltr.line_segment((0, 0), (2, 0))) == [((0, 0), (1, 0))]
    ltr = _LineTypeRenderer(dashes=(1.0, 1.0))
    with pytest.raises(ValueError):
        list(ltr.line_segment((0, 0), (10, 0)))


def test_render_dashes_guards_empty_pattern():
    ltr = _LineTypeRenderer(dashes=tuple())
    with pytest.raises(RuntimeError):
        next(ltr._render_dashes(1.0))


def test_line_segments(ltr_class):
    ltr = ltr_class(dashes=(1.0, 1.0))
    vertices = [(0, 0), (2, 0), (2, 2)]
    result = list(LineTypeRenderer.line_segments(ltr, vertices))
    assert result == [((0, 0), (1, 0)), ((2, 0), (2, 1))]
    assert list(LineTypeRenderer.line_segments(ltr, [])) == []
    assert list(LineTypeRenderer.line_segments(ltr, [(0, 0)])) == []


if __name__ == "__main__":
    pytest.main([__file__])
