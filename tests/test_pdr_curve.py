import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from pdr_curve import (
    dr_headroom_ratio,
    pdr_delta_ev,
    resolve_camera_profile,
    sensor_pdr_ceiling,
)


def test_a6100_calibration_matches_make_and_model_aliases():
    assert sensor_pdr_ceiling(100, "ILCE-6100A", "SONY") == pytest.approx(10.54)
    assert sensor_pdr_ceiling(
        100, "ILCE-6100A", "Sony Corporation"
    ) == pytest.approx(10.54)
    assert pdr_delta_ev(100, "ILCE-6100") == pytest.approx(0.0)
    assert dr_headroom_ratio(5.27, 100, "ILCE-6100", "Sony") == pytest.approx(0.5)


def test_canon_r50_calibration_matches_exif_make_and_model():
    assert sensor_pdr_ceiling(
        100, "Canon EOS R50", "Canon"
    ) == pytest.approx(10.57)
    assert sensor_pdr_ceiling(
        32180, "EOS R50", "Canon"
    ) == pytest.approx(2.99)
    profile = resolve_camera_profile("Canon EOS R50", "Canon")
    assert profile["dcp_profile"] == "Canon EOS R50 Adobe Standard.dcp"


def test_each_camera_uses_its_own_pdr_file(tmp_path):
    profile = {
        "make": "Example",
        "model": "Camera 1",
        "aliases": (),
        "base_iso": 100,
        "pdr_points": ((100, 12.0), (200, 10.0)),
    }
    pdr_dir = tmp_path / "PDR"
    pdr_dir.mkdir()
    (pdr_dir / "example-camera-1.json").write_text(
        json.dumps(profile),
        encoding="utf-8",
    )

    assert sensor_pdr_ceiling(
        100, "Camera 1", "Example", tmp_path
    ) == pytest.approx(12.0)
    assert pdr_delta_ev(200, "Camera 1", "Example", tmp_path) == pytest.approx(2.0)


def test_unconfigured_camera_is_rejected():
    with pytest.raises(ValueError, match="No PDR calibration is configured"):
        resolve_camera_profile("EOS R8", "Canon")


def test_ambiguous_pdr_files_for_same_exif_camera_are_rejected(tmp_path):
    pdr_dir = tmp_path / "PDR"
    pdr_dir.mkdir()
    profile = {
        "make": "Example",
        "model": "Camera 1",
        "base_iso": 100,
        "pdr_points": [[100, 12.0], [200, 10.0]],
    }
    for filename in ("first.json", "second.json"):
        (pdr_dir / filename).write_text(json.dumps(profile), encoding="utf-8")

    with pytest.raises(ValueError, match="Multiple PDR profiles match"):
        resolve_camera_profile("Camera 1", "Example", tmp_path)
