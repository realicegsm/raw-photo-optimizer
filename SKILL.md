---
name: "raw-photo-optimizer"
description: "Camera-configurable RAW development pipeline: sensor-level analysis, calibrated PDR-relative decisions, per-file RawTherapee .pp3 generation, parallel rendering, and CSV audit logging. Only Sony ILCE-6100 currently has a measured PDR curve."
status: proposal
version: "v7"
date: "2026-10-19"
---

# Raw Photo Optimizer 📸

Automated pipeline for developing camera RAW files with RawTherapee CLI. Each file goes through: **Analysis → Decision → Profile (.pp3) generation → Render → Audit log**. Decisions use the measured PDR curve configured for the camera; uncalibrated camera models are rejected rather than processed with another camera's curve.

## 🛠 Technical Stack
- **RawTherapee CLI** (`rawtherapee-cli`): rendering engine.
- **rawpy + NumPy**: linear sensor analysis (black-level subtraction and green-channel mean across the camera's CFA tile).
- **ExifTool**: camera make/model, ISO, and lens model.
- **PDR curves** (`scripts/pdr_curve.py`): per-camera measured data, interpolated in log2(ISO); currently only the Sony ILCE-6100 is calibrated.

ImageMagick is **not** required (the old preview-based fallback no longer exists; if sensor analysis fails the file is processed with neutral stats).

## ⚙️ How decisions are made
Core quantities (all computed in `pdr_curve.py` / `analyze_raw.py`):
- `mean_green`, `under_pct`, `estimated_shift_ev` — exposure analysis against a smooth target (0.04 → 0.15).
- `dynamic_range_ev` — `log2(p99.9 / p0.1)` over normalized sensor values strictly between 0 and 0.98; black-clipped and near-saturated pixels are excluded.
- `delta_ev` — PDR lost versus base ISO (drives denoise and high-ISO dampening).
- `headroom_ratio` — measured scene DR ÷ sensor PDR ceiling at the shot's ISO (drives DRC and shadow lift).

Resulting settings (all tunable in `CONFIG` inside `optimize_profile.py`):
- **Exposure Compensation**: positive `estimated_shift_ev` is reduced by 0.15 EV without going below 0; the result is clamped to [-1.2, +0.9] EV. Negative shifts are unchanged.
- **Dynamic Range Compression** (RawTherapee section `[FattalToneMapping]`): `Amount` tiers 15 / 10 / 5 by `headroom_ratio` (0.92 / 0.80 / 0.65), with fallback tiers capped at the same values; `Anchor=85`. `Threshold` is deliberately left at RawTherapee's default. Existing DRC triggers are unchanged because `headroom_ratio` alone did not reliably reproduce manual enable/disable decisions.
- **Contrast and saturation**: `Contrast=10` on every generated profile. `Saturation=10` by default, raised to 20 when `headroom_ratio > 1.45` (an empirical heuristic from 58 paired profiles); `Vibrance=50` is unchanged. White balance is not modified.
- **DRC dampening**: set to 0 when `delta_ev > 3.0` (high ISO); when `under_pct > 30%` and exposure shift `> +0.4 EV` → 0 at ISO ≥ 2000, residual `Amount=8` below.
- **Shadow Lift** (`[Shadows & Highlights]`): ramps from `headroom_ratio` 1.15 to 1.6 up to Shadows=33 / Highlights=24 (narrow tonal widths 30/70); disabled when `delta_ev > 3.0`. The section is written explicitly for every file.
- **Highlight Recovery**: enabled when clipping > 0.005% (Hlth 0.85, or 0.90 above 0.5%).
- **Noise reduction**: continuous ramp by `delta_ev` (Luma ≤ 35, Chroma ≤ 50), ×1.2–1.5 for dark scenes, `Ldetail` 45→65, `Median` only above `delta_ev` 6.0.
- **Lens correction**: a unique user-provided LCP match is selected from the EXIF lens model; missing or ambiguous matches use RawTherapee `lfauto`. `[RAW] CA=true` always.
- **Colour and lens profiles**: DCP/LCP files are not published for licensing reasons; users obtain them and place them in `templates/DCP/` and `templates/LCP/` (or corresponding subdirectories under `RAW_PHOTO_PROFILES_DIR`). See `docs/camera-setup.md` for sources and setup.

## 📋 User Request Template
To trigger this skill, the user should provide:
- **Skill to use**: `raw-photo-optimizer`
- **Input Directory**: `[Path to folder with supported RAW files]`
- **Output Directory**: `[Path to save processed JPGs]`
- **Task**: "Run RAW optimization pipeline using the raw-photo-optimizer skill" (optionally add `--keep` to preserve profiles or `--log` for a detailed CSV report).

## 🚀 Execution Guide for Agents
**CRITICAL: EXECUTION METHOD**
The scripts are NOT standalone executables. They MUST be executed via the Python 3 interpreter. Do not attempt to use `chmod +x`.

1. **Dependency Check**: verify that `rawtherapee-cli` and `exiftool` are installed, and that Python has `rawpy` and `numpy`. The RawTherapee binary path is set in `scripts/process_raw.py` (`RAWTHERAPEE_BIN`, default `/usr/local/bin/rawtherapee-cli`).
2. **Command Execution**:
   `python3 scripts/process_raw.py [input_dir] [output_dir]`

   Process one RAW file:
   `python3 scripts/process_raw.py /path/to/file.ARW [output_dir]`

   Preserve generated profiles for analysis:
   `python3 scripts/process_raw.py [input_dir] [output_dir] --keep`

   Write a detailed CSV report into the output directory:
   `python3 scripts/process_raw.py [input_dir] [output_dir] --log`

   Choose one black-and-white conversion mode:
   `-BW` (channel mixer), `--BW_AVG` (desaturation), or `--BW_LAB` (Luminance Curve chromaticity adjustment).

3. **Defaults**: if directories are not specified, the script falls back to `DEFAULT_RAW_DIR` / `DEFAULT_OUTPUT_DIR` defined at the top of `process_raw.py`.

## 📂 Tooling Architecture
- `scripts/pdr_curve.py`: loads per-camera JSON calibrations from `templates/PDR/`; cameras without an explicit calibration are rejected.
- `scripts/analyze_raw.py`: EXIF extraction and sensor-level exposure statistics.
- `scripts/optimize_profile.py`: processing settings, user DCP/LCP lookup, per-file `.pp3` generation, and exact applied values.
- `scripts/process_raw.py`: orchestrator — parallel rendering (`ProcessPoolExecutor`), decision logic for exposure/DRC, CSV audit log.
- `scripts/profile_paths.py`: resolves the profile root and its `PP3/`, `DCP/`, `LCP/`, and `PDR/` subdirectories.
- `templates/`: profile assets are organized under `PP3/`, `DCP/`, `LCP/`, and `PDR/`; `RAW_PHOTO_PROFILES_DIR` can point to another root with the same layout.

## 📦 Release Management
The `release/` directory contains published release artifacts. Do not edit or synchronize its contents during routine development. Update the release bundle only through a separately requested, dedicated release-update command.

## ⚠️ Profile Management
- **Default mode**: profiles are ephemeral — created in `/tmp`, used for the render, deleted afterwards.
- **Keep mode (`--keep`)**: two copies are preserved:
  - the *input* profile as `<filename>.ARW.pp3` next to the RAW (what the pipeline generated; overwritten on every `--keep` run);
  - the *applied* profile as `<output>.pp3` next to the output JPG, copied by RawTherapee itself (`-O`) — includes RawTherapee's own defaults for unset keys. Diffing the two reveals parameters silently ignored after RawTherapee renames sections or keys.

## 🧾 CSV Report (`--log`)
One row per file: raw statistics (`dynamic_range_ev`, `mean_green`, `headroom_ratio`, `percentile_low_0_1`…), every applied value (`exposure_compensation_ev`, `drc_amount`, `drc_anchor`, `drc_dampened`, `exposure_contrast`, `vibrance_strength`, `saturation_strength`, `denoise_*`, `shadow_lift_*`, `lens_profile_applied`…), the selected black-and-white option (`black_and_white_mode`) and its PP3 settings as JSON (`black_and_white_parameters`) when a black-and-white mode is active, a human-readable `decisions_summary` and output paths. Profile settings in the report match the values written to the generated profile.

## ⚠️ Known Limitations
- Calibrated for one sensor (A6100) and two lenses; thresholds come from a small manually-graded sample.
- Global statistics cannot distinguish intentionally dark scenes (twilight/night) from underexposed ones, or front-lit from back-lit scenes; such frames may need manual correction.
- White balance and `Brightness` are never adjusted automatically.
