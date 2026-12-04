import math
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from analyze_raw import (
    _dynamic_range_stats,
    _green_channel_mask,
    _subtract_black_levels,
)


def test_dynamic_range_excludes_black_and_clipped_pixels():
    raw_norm = np.concatenate(
        (
            np.zeros(100),
            np.linspace(0.001, 0.9, 10_000),
            np.ones(100),
        )
    )

    p_low, p_high, dynamic_range_ev = _dynamic_range_stats(raw_norm, 0.98)

    assert 0 < p_low < p_high < 0.98
    assert dynamic_range_ev == pytest.approx(math.log2(p_high / p_low))
    assert dynamic_range_ev < 15


def test_dynamic_range_requires_unsaturated_sensor_values():
    with pytest.raises(ValueError, match="No positive, unclipped RAW pixels"):
        _dynamic_range_stats(np.array([0.0, 0.98, 1.0]), 0.98)


def test_cfa_tile_processing_supports_non_bayer_pattern_sizes():
    cfa_pattern = np.tile(
        np.array(
            [
                [0, 1, 2],
                [1, 2, 0],
                [2, 0, 1],
            ]
        ),
        (2, 2),
    )
    raw_image = np.full((12, 12), 1000.0, dtype=np.float32)

    _subtract_black_levels(
        raw_image,
        np.array([100.0, 200.0, 300.0]),
        cfa_pattern,
    )
    green_mask = _green_channel_mask(raw_image.shape, cfa_pattern, b"RGB")

    assert cfa_pattern.shape == (6, 6)
    assert np.all(raw_image[0::6, 0::6] == 900.0)
    assert np.all(raw_image[0::6, 1::6] == 800.0)
    assert np.all(raw_image[0::6, 2::6] == 700.0)
    assert np.all(green_mask[0::6, 1::6])
    assert not np.any(green_mask[0::6, 0::6])


def test_cfa_without_green_channel_is_rejected():
    with pytest.raises(ValueError, match="does not contain a green channel"):
        _green_channel_mask((4, 4), np.zeros((2, 2), dtype=int), b"RGB")
