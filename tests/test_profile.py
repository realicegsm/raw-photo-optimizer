import csv
import json
import shutil
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from optimize_profile import CONFIG, determine_lens_profile, optimize_pp3
from process_raw import discover_raw_files, optimize_profile, write_report
from profile_paths import get_profiles_root


TEMPLATE_PROFILE = ROOT / "templates" / "PP3" / "OpenClaw_a6100_Adobe.pp3"
LCP_NAME = "TTARTISAN AF 50mm F1.8 Neo.lcp"


def test_frozen_profile_root_is_relative_to_executable(tmp_path, monkeypatch):
    executable = tmp_path / "bin" / "linux-arm64" / "raw-photo-optimizer"
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", str(executable))
    monkeypatch.delenv("RAW_PHOTO_PROFILES_DIR", raising=False)

    assert get_profiles_root() == tmp_path / "templates"
    assert get_profiles_root(tmp_path / "custom") == tmp_path / "custom"


@pytest.fixture(autouse=True)
def profile_root(tmp_path, monkeypatch):
    root = tmp_path / "profiles"
    shutil.copytree(ROOT / "templates" / "PDR", root / "PDR")
    shutil.copytree(ROOT / "templates" / "PP3", root / "PP3")
    dcp_dir = root / "DCP"
    lcp_dir = root / "LCP"
    dcp_dir.mkdir()
    lcp_dir.mkdir()
    for name in (
        "Sony ILCE-6100A Adobe Standard.dcp",
        "Canon EOS R50 Adobe Standard.dcp",
    ):
        (dcp_dir / name).touch()
    for name in (
        LCP_NAME,
        "TTARTISAN AF 35mm F1.8.lcp",
        "SONY (Sony E PZ 16-50mm F3.5-5.6 OSS II) - RAW.lcp",
        "Canon (Canon RF-S 18-45mm F4.5-6.3 IS STM) - RAW.lcp",
        "Canon (Canon RF-S 18-45mm F4.5-6.3 IS STM) v2 - RAW.lcp",
    ):
        (lcp_dir / name).touch()
    monkeypatch.setitem(CONFIG["general"], "profiles_dir", str(root))
    return root


def read_section_values(pp3_path: Path, section_name: str):
    values = {}
    current_section = None

    with pp3_path.open("r", encoding="utf-8") as handle:
        for raw_line in handle:
            line = raw_line.strip()
            if not line:
                continue
            if line.startswith("[") and line.endswith("]"):
                current_section = line[1:-1]
                continue
            if current_section != section_name or "=" not in line:
                continue
            key, value = line.split("=", 1)
            values[key] = value

    return values


def assert_generated_profile_matches_rt_output(input_profile: Path, output_profile: Path, expected_lens_profile: dict):
    generated = read_section_values(input_profile, "LensProfile")
    rt_output = read_section_values(output_profile, "LensProfile")

    assert generated == rt_output
    for key, expected_value in expected_lens_profile.items():
        assert generated[key] == expected_value, f"{key} mismatch: {generated.get(key)!r} != {expected_value!r}"

    exposure_in = read_section_values(input_profile, "Exposure")
    exposure_out = read_section_values(output_profile, "Exposure")
    assert exposure_in == exposure_out

    drc_in = read_section_values(input_profile, "FattalToneMapping")
    drc_out = read_section_values(output_profile, "FattalToneMapping")
    assert drc_in == drc_out


def test_lcp_profile_generation_matches_rawtherapee_sidecar(tmp_path, profile_root):
    input_dir = tmp_path / "raw"
    output_dir = tmp_path / "output"
    input_dir.mkdir()
    output_dir.mkdir()

    raw_name = "DSC05456.ARW"
    input_profile = input_dir / f"{raw_name}.pp3"
    output_profile = output_dir / f"{raw_name}.pp3"

    params = {
        "comp_val": "0.15",
        "drc_val": "25",
        "camera_model": "ILCE-6100",
        "lens_model": "TTARTISAN AF 50mm F1.8 Neo",
        "over_pct": 0.12,
        "under_pct": 18.0,
        "iso": 2000,
        "dr_ev": 9.5,
        "mean_green": 0.12,
    }

    optimize_pp3(TEMPLATE_PROFILE, input_profile, params)
    shutil.copy2(input_profile, output_profile)

    expected_lens_profile = {
        "LcMode": "lcp",
        "LCPFile": str((profile_root / "LCP" / LCP_NAME).resolve()),
        "UseDistortion": "true",
        "UseVignette": "true",
        "UseCA": "true",
        "LFCameraMake": "Sony",
        "LFCameraModel": "ILCE-6100",
        "LFLens": "TTARTISAN AF 50mm F1.8 Neo",
    }
    assert_generated_profile_matches_rt_output(input_profile, output_profile, expected_lens_profile)


def test_ttartisan_lcp_profiles_match_distinct_focal_lengths(profile_root):
    templates_dir = profile_root

    assert determine_lens_profile("TTARTISAN 35mm F1.8 ", templates_dir) == (
        templates_dir / "LCP" / "TTARTISAN AF 35mm F1.8.lcp"
    )
    assert determine_lens_profile("TTARTISAN 50mm F1.8 ", templates_dir) == (
        templates_dir / "LCP" / LCP_NAME
    )
    assert determine_lens_profile("Sony E 50mm F1.8", templates_dir) is None
    assert determine_lens_profile("TTARTISAN", templates_dir) is None


def test_lcp_model_suffix_must_match_lens_model(profile_root):
    templates_dir = profile_root
    sony_ii_profile = (
        templates_dir
        / "LCP"
        / "SONY (Sony E PZ 16-50mm F3.5-5.6 OSS II) - RAW.lcp"
    )

    assert determine_lens_profile(
        "Sony E PZ 16-50mm F3.5-5.6 OSS", templates_dir
    ) is None
    assert determine_lens_profile(
        "Sony E PZ 16-50mm F3.5-5.6 OSS II", templates_dir
    ) == sony_ii_profile


def test_preferred_lcp_resolves_ambiguous_lens_profiles(profile_root):
    templates_dir = profile_root
    lens_model = "Canon RF-S 18-45mm F4.5-6.3 IS STM"

    assert determine_lens_profile(lens_model, templates_dir) is None
    assert determine_lens_profile(
        lens_model,
        templates_dir,
        "Canon (Canon RF-S 18-45mm F4.5-6.3 IS STM) v2 - RAW.lcp",
    ) == (
        templates_dir
        / "LCP"
        / "Canon (Canon RF-S 18-45mm F4.5-6.3 IS STM) v2 - RAW.lcp"
    )


def test_missing_preferred_lcp_fails_explicitly(tmp_path):
    with pytest.raises(FileNotFoundError, match="Configured preferred LCP"):
        determine_lens_profile(
            "Canon RF-S 18-45mm F4.5-6.3 IS STM",
            tmp_path,
            "Canon RF-S 18-45mm missing.lcp",
        )


def test_canon_r50_applies_configured_lcp(tmp_path, profile_root):
    output_profile = tmp_path / "canon-r50.pp3"
    optimize_pp3(
        TEMPLATE_PROFILE,
        output_profile,
        {
            "comp_val": "0",
            "drc_val": "0",
            "camera_make": "Canon",
            "camera_model": "Canon EOS R50",
            "lens_model": "Canon RF-S 18-45mm F4.5-6.3 IS STM",
            "over_pct": 0.0,
            "under_pct": 0.0,
            "iso": 100,
            "dr_ev": 8.0,
            "mean_green": 0.15,
        },
    )

    lens_profile = read_section_values(output_profile, "LensProfile")
    expected_lcp = (
        profile_root
        / "LCP"
        / "Canon (Canon RF-S 18-45mm F4.5-6.3 IS STM) v2 - RAW.lcp"
    ).resolve()
    assert lens_profile["LcMode"] == "lcp"
    assert lens_profile["LCPFile"] == str(expected_lcp)


def test_lcp_search_is_case_insensitive_for_file_extensions(tmp_path):
    profile_path = tmp_path / "TTARTISAN AF 50mm F1.8 Neo.LCP"
    profile_path.touch()

    assert determine_lens_profile("TTARTISAN 50mm F1.8", tmp_path) == (
        profile_path.resolve()
    )


def test_unmatched_lens_uses_rawtherapee_auto_profile(tmp_path):
    input_dir = tmp_path / "raw"
    output_dir = tmp_path / "output"
    input_dir.mkdir()
    output_dir.mkdir()

    raw_name = "DSC05460.ARW"
    input_profile = input_dir / f"{raw_name}.pp3"
    output_profile = output_dir / f"{raw_name}.pp3"

    params = {
        "comp_val": "-0.30",
        "drc_val": "10",
        "camera_model": "ILCE-6100",
        "lens_model": "Sony E PZ 16-50mm f/3.5-5.6 OSS",
        "over_pct": 0.0,
        "under_pct": 12.0,
        "iso": 800,
        "dr_ev": 8.0,
        "mean_green": 0.15,
    }

    optimize_pp3(TEMPLATE_PROFILE, input_profile, params)
    shutil.copy2(input_profile, output_profile)

    expected_lens_profile = {
        "LcMode": "lfauto",
        "LFCameraMake": "Sony",
        "LFCameraModel": "ILCE-6100",
        "LFLens": "",
        "UseDistortion": "true",
        "UseVignette": "true",
        "UseCA": "true",
    }
    assert_generated_profile_matches_rt_output(input_profile, output_profile, expected_lens_profile)


def test_camera_profile_uses_its_own_dcp_and_make(tmp_path, monkeypatch):
    profile = {
        "make": "Canon",
        "model": "EOS R8",
        "aliases": (),
        "base_iso": 100,
        "pdr_points": ((100, 12.0), (200, 11.0)),
        "dcp_profile": "Canon EOS R8.dcp",
    }
    monkeypatch.setitem(CONFIG["general"], "profiles_dir", str(tmp_path))
    pdr_dir = tmp_path / "PDR"
    dcp_dir = tmp_path / "DCP"
    pdr_dir.mkdir()
    dcp_dir.mkdir()
    (pdr_dir / "canon_eos_r8.json").write_text(
        json.dumps(profile),
        encoding="utf-8",
    )
    dcp_path = dcp_dir / profile["dcp_profile"]
    dcp_path.write_bytes(b"test DCP placeholder")

    output_profile = tmp_path / "canon.pp3"
    optimize_pp3(
        TEMPLATE_PROFILE,
        output_profile,
        {
            "comp_val": "0",
            "drc_val": "0",
            "camera_make": "Canon",
            "camera_model": "EOS R8",
            "lens_model": "Canon RF 50mm F1.8",
            "over_pct": 0.0,
            "under_pct": 0.0,
            "iso": 100,
            "dr_ev": None,
            "mean_green": 0.15,
        },
    )

    assert read_section_values(output_profile, "Color Management")["InputProfile"] == (
        f"file:{dcp_path.resolve()}"
    )
    lens_profile = read_section_values(output_profile, "LensProfile")
    assert lens_profile["LFCameraMake"] == "Canon"
    assert lens_profile["LFCameraModel"] == "EOS R8"
    assert lens_profile["LcMode"] == "lfauto"


def test_unknown_camera_is_rejected_instead_of_using_a6100_settings(tmp_path):
    with pytest.raises(ValueError, match="No PDR calibration is configured"):
        optimize_pp3(
            TEMPLATE_PROFILE,
            tmp_path / "unknown.pp3",
            {
                "camera_make": "Nikon",
                "camera_model": "Z 8",
                "lens_model": "",
                "iso": 100,
            },
        )


def test_black_and_white_modes_write_expected_profile_settings(tmp_path):
    params = {
        "comp_val": "0",
        "drc_val": "0",
        "camera_model": "ILCE-6100",
        "lens_model": "",
        "over_pct": 0.0,
        "under_pct": 0.0,
        "iso": 100,
        "dr_ev": None,
        "mean_green": 0.15,
    }

    expected_modes = {
        "channel_mixer": {
            "Enabled": "true",
            "Method": "ChannelMixer",
            "Auto": "false",
            "ComplementaryColors": "true",
            "Setting": "Luminance",
            "Filter": "None",
            "MixerRed": "30",
            "MixerOrange": "33",
            "MixerYellow": "33",
            "MixerGreen": "59",
            "MixerCyan": "33",
            "MixerBlue": "11",
            "MixerMagenta": "33",
            "MixerPurple": "33",
            "GammaRed": "0",
            "GammaGreen": "0",
            "GammaBlue": "0",
            "Algorithm": "SP",
            "LuminanceCurve": "0;",
            "BeforeCurveMode": "Standard",
            "AfterCurveMode": "Standard",
            "BeforeCurve": "0;",
            "AfterCurve": "0;",
        },
        "desaturation": {
            "Enabled": "true",
            "Method": "Desaturation",
            "Auto": "false",
            "ComplementaryColors": "true",
            "Setting": "RGB-Rel",
            "Filter": "None",
            "MixerRed": "33",
            "MixerOrange": "33",
            "MixerYellow": "33",
            "MixerGreen": "33",
            "MixerCyan": "33",
            "MixerBlue": "33",
            "MixerMagenta": "33",
            "MixerPurple": "33",
            "GammaRed": "0",
            "GammaGreen": "0",
            "GammaBlue": "0",
            "Algorithm": "SP",
            "LuminanceCurve": "0;",
            "BeforeCurveMode": "Standard",
            "AfterCurveMode": "Standard",
            "BeforeCurve": "0;",
            "AfterCurve": "0;",
        },
    }

    for mode, expected_values in expected_modes.items():
        output_profile = tmp_path / f"profile_{mode}.pp3"
        applied = optimize_pp3(
            TEMPLATE_PROFILE,
            output_profile,
            {**params, "black_and_white_mode": mode},
        )

        actual_values = read_section_values(output_profile, "Black & White")
        for key, expected_value in expected_values.items():
            assert actual_values[key] == expected_value
        assert applied["black_and_white_mode"] == mode
        assert applied["black_and_white_parameters"]["Black & White"] == expected_values

    lab_profile = tmp_path / "profile_lab.pp3"
    lab_applied = optimize_pp3(
        TEMPLATE_PROFILE,
        lab_profile,
        {**params, "black_and_white_mode": "lab"},
    )
    assert read_section_values(lab_profile, "Black & White")["Enabled"] == "false"
    assert read_section_values(lab_profile, "Luminance Curve")["Enabled"] == "true"
    assert read_section_values(lab_profile, "Luminance Curve")["Chromaticity"] == "-100"
    assert read_section_values(lab_profile, "Lab Adjustments") == {}
    assert lab_applied["black_and_white_parameters"] == {
        "Black & White": {"Enabled": "false"},
        "Luminance Curve": {"Enabled": "true", "Chromaticity": "-100"},
    }

    channel_mixer_profile = tmp_path / "profile_channel_mixer.pp3"
    optimize_pp3(
        TEMPLATE_PROFILE,
        channel_mixer_profile,
        {**params, "black_and_white_mode": "channel_mixer"},
    )
    assert read_section_values(channel_mixer_profile, "Luminance Curve")["Enabled"] == "false"

    color_profile = tmp_path / "profile_color.pp3"
    optimize_pp3(TEMPLATE_PROFILE, color_profile, params)
    assert read_section_values(color_profile, "Black & White")["Enabled"] == "false"
    assert read_section_values(color_profile, "Luminance Curve")["Enabled"] == "false"


def test_color_mode_omits_black_and_white_parameters_from_report(tmp_path):
    _, _, decision_values = optimize_profile(
        tmp_path / "color.ARW",
        "color",
        {},
        "ILCE-6100",
        "",
        100,
        keep=True,
    )

    assert decision_values["black_and_white_mode"] == ""
    assert decision_values["black_and_white_parameters"] == ""
    assert decision_values["vibrance_strength"] == 50
    assert decision_values["saturation_strength"] == 10

    report_path = tmp_path / "report.csv"
    write_report(report_path, [{"file_id": "color", **decision_values}])
    with report_path.open("r", encoding="utf-8", newline="") as report_file:
        report_row = next(csv.DictReader(report_file))
    assert report_row["vibrance_strength"] == "50"
    assert report_row["saturation_strength"] == "10"


def test_raw_discovery_accepts_common_camera_formats_case_insensitively(tmp_path):
    (tmp_path / "capture.NEF").touch()
    (tmp_path / "capture.cr3").touch()
    (tmp_path / ".hidden.ARW").touch()
    (tmp_path / "preview.jpg").touch()

    assert [path.name for path in discover_raw_files(tmp_path)] == [
        "capture.cr3",
        "capture.NEF",
    ]


def test_profile_uses_calibrated_vibrance_and_conditional_highlight_recovery(tmp_path):
    params = {
        "comp_val": "0",
        "drc_val": "0",
        "camera_model": "ILCE-6100",
        "lens_model": "",
        "over_pct": 0.0,
        "under_pct": 0.0,
        "iso": 100,
        "dr_ev": None,
        "mean_green": 0.15,
    }

    profile = tmp_path / "profile.pp3"
    applied = optimize_pp3(TEMPLATE_PROFILE, profile, params)
    assert read_section_values(profile, "Vibrance")["Pastels"] == "50"
    assert read_section_values(profile, "Vibrance")["Saturated"] == "50"
    assert read_section_values(profile, "Exposure")["Contrast"] == "10"
    assert read_section_values(profile, "Exposure")["Saturation"] == "10"
    assert read_section_values(profile, "White Balance") == read_section_values(
        TEMPLATE_PROFILE, "White Balance"
    )
    assert read_section_values(profile, "HLRecovery")["Enabled"] == "false"
    assert applied["vibrance_strength"] == 50
    assert applied["saturation_strength"] == 10

    highlight_profile = tmp_path / "highlight_profile.pp3"
    optimize_pp3(
        TEMPLATE_PROFILE,
        highlight_profile,
        {**params, "over_pct": 0.01},
    )
    highlight_recovery = read_section_values(highlight_profile, "HLRecovery")
    assert highlight_recovery["Enabled"] == "true"
    assert highlight_recovery["Method"] == "Coloropp"


def test_auto_profile_uses_conservative_drc_and_exposure_adjustments(tmp_path):
    raw_path = tmp_path / "DSC00001.ARW"
    _, decisions, applied = optimize_profile(
        raw_path,
        "DSC00001",
        {
            "estimated_shift_ev": 0.8,
            "overexposed_pct": 0.0,
            "underexposed_pct": 10.0,
            "dynamic_range_ev": 16.0,
            "mean_green": 0.08,
        },
        "ILCE-6100",
        "",
        100,
        keep=True,
    )

    profile = Path(f"{raw_path}.pp3")
    exposure = read_section_values(profile, "Exposure")
    drc = read_section_values(profile, "FattalToneMapping")

    assert applied["exposure_compensation_ev"] == 0.65
    assert applied["drc_amount"] == 15
    assert applied["exposure_contrast"] == 10
    assert applied["saturation_strength"] == 20
    assert exposure["Compensation"] == "0.65"
    assert exposure["Contrast"] == "10"
    assert exposure["Saturation"] == "20"
    assert drc["Amount"] == "15"
    assert "Saturation=20" in decisions


def test_base_contrast_is_applied_when_drc_is_disabled(tmp_path):
    raw_path = tmp_path / "DSC00002.ARW"
    _, _, applied = optimize_profile(
        raw_path,
        "DSC00002",
        {
            "estimated_shift_ev": -0.1,
            "overexposed_pct": 0.0,
            "underexposed_pct": 0.0,
            "dynamic_range_ev": 5.0,
            "mean_green": 0.15,
        },
        "ILCE-6100",
        "",
        100,
        keep=True,
    )

    exposure = read_section_values(Path(f"{raw_path}.pp3"), "Exposure")

    assert applied["drc_amount"] == 0
    assert applied["exposure_contrast"] == 10
    assert applied["low_dr_contrast_enabled"] is True
    assert exposure["Contrast"] == "10"


def test_fallback_drc_uses_conservative_amount_tier(tmp_path):
    raw_path = tmp_path / "DSC00003.ARW"
    _, _, applied = optimize_profile(
        raw_path,
        "DSC00003",
        {
            "estimated_shift_ev": None,
            "overexposed_pct": 6.0,
            "underexposed_pct": 0.0,
            "dynamic_range_ev": None,
            "mean_green": 0.15,
        },
        "ILCE-6100",
        "",
        100,
        keep=True,
    )

    drc = read_section_values(
        Path(f"{raw_path}.pp3"), "FattalToneMapping"
    )

    assert applied["drc_amount"] == 15
    assert drc["Amount"] == "15"
