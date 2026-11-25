import math
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from analyze_raw import _dynamic_range_stats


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
