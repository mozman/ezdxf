# Copyright (c) 2026, Manfred Moitzi
# License: MIT License
import numpy as np
import pytest

np_support = pytest.importorskip("ezdxf.acc.np_support")


class TestHasClockwiseOrientation:
    @pytest.mark.parametrize(
        "vertices",
        [
            [(0.0, 0.0), (1.0, 0.0), (1.0, 1.0)],
            [(0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0)],
        ],
    )
    def test_accepts_c_contiguous_float64_arrays(self, vertices):
        array = np.array(vertices, dtype=np.float64)
        assert np_support.has_clockwise_orientation(array) is False
        assert np_support.has_clockwise_orientation(array[::-1].copy()) is True

    def test_accepts_read_only_array(self):
        array = np.array([(0, 0), (0, 1), (1, 1), (1, 0)], dtype=np.float64)
        array.flags.writeable = False
        assert np_support.has_clockwise_orientation(array) is True

    def test_ignores_extra_columns(self):
        array = np.array([(0, 0, 10), (1, 0, 20), (1, 1, 30)], dtype=np.float64)
        assert np_support.has_clockwise_orientation(array) is False

    def test_open_polygon_with_close_endpoints_far_from_origin(self):
        local = [(0.0, 0.0), (1.0, 0.8), (0.5, 0.5)]
        for offset in (1e9, 1e12):
            array = np.array(
                [(offset + x, offset + y) for x, y in local], dtype=np.float64
            )
            assert np_support.has_clockwise_orientation(array) is False

    @pytest.mark.parametrize(
        "vertices",
        [
            [(0, 0), (1, 0), (1, 1)],
            ((0, 0), (1, 0), (1, 1)),
            "not an array",
            None,
        ],
    )
    def test_rejects_non_ndarray(self, vertices):
        with pytest.raises(TypeError):
            np_support.has_clockwise_orientation(vertices)

    @pytest.mark.parametrize("shape", [(3,), (2, 3), (3, 0), (3, 1), (0, 2), (3, 2, 1)])
    def test_rejects_invalid_shapes(self, shape):
        array = np.zeros(shape, dtype=np.float64)
        with pytest.raises(ValueError):
            np_support.has_clockwise_orientation(array)

    @pytest.mark.parametrize("dtype", [np.int32, np.int64, np.float32])
    def test_rejects_wrong_dtype(self, dtype):
        array = np.array([(0, 0), (1, 0), (1, 1)], dtype=dtype)
        with pytest.raises(ValueError):
            np_support.has_clockwise_orientation(array)

    def test_rejects_fortran_order_and_non_contiguous_arrays(self):
        fortran = np.asfortranarray(
            np.array([(0, 0), (1, 0), (1, 1)], dtype=np.float64)
        )
        assert not fortran.flags.c_contiguous
        with pytest.raises(ValueError):
            np_support.has_clockwise_orientation(fortran)

        non_contiguous = np.zeros((6, 2), dtype=np.float64)[::2]
        assert not non_contiguous.flags.c_contiguous
        with pytest.raises(ValueError):
            np_support.has_clockwise_orientation(non_contiguous)
