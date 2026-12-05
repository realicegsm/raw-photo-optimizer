# raw-photo-optimizer

Automated RAW development pipeline that analyzes camera sensor data and renders RAW files to JPEG through RawTherapee CLI. The current measured PDR calibrations are for the Sony ILCE-6100 and Canon EOS R50; other cameras must be calibrated before processing.

This project combines:

- sensor-level RAW analysis through `rawpy`
- scene exposure and dynamic-range estimation
- ISO-aware PDR ceiling evaluation
- per-file `.pp3` profile generation
- batch RAW processing with CSV logging and optional profile retention

## What the project does

- reads EXIF data: camera make/model, ISO, and lens model
- analyzes raw sensor data before tone curves and WB are applied
- calculates `mean_green`, `dynamic_range_ev`, `under_pct`, `over_pct`, and `estimated_shift_ev`
- chooses development parameters based on `headroom_ratio` and `pdr_delta_ev`
- generates a `.pp3` profile for each file
- runs batch processing via RawTherapee
- writes CSV reports with applied decisions and output paths

## Project structure

The tree below describes the source checkout; release archives contain only the files needed for their distribution.

```text
raw-photo-optimizer/
├── README.md
├── README.ru.md
├── SKILL.md
├── .gitignore
├── .github/
│   └── workflows/
│       └── ci.yml
├── docs/
│   ├── architecture.md
│   ├── architecture.ru.md
│   ├── calibration.md
│   ├── calibration.ru.md
│   ├── camera-setup.md
│   ├── camera-setup.ru.md
│   ├── installation.md
│   ├── installation.ru.md
│   ├── troubleshooting.md
│   └── troubleshooting.ru.md
├── scripts/
│   ├── analyze_raw.py
│   ├── optimize_profile.py
│   ├── pdr_curve.py
│   ├── profile_paths.py
│   └── process_raw.py
├── templates/
│   ├── PP3/
│   │   ├── OpenClaw_a6100_Adobe.pp3
│   │   ├── OpenClaw_Base.pp3
│   │   └── ...
│   ├── DCP/  (place user-supplied profiles here)
│   ├── LCP/  (place user-supplied profiles here)
│   └── PDR/
│       └── sony_ilce_6100.json
├── tests/
│   ├── fixtures/
│   ├── test_analyze_raw.py
│   ├── test_pdr_curve.py
│   └── test_profile.py
├── examples/
│   ├── sample_raw/
│   └── sample_output/
├── test-output/
│   └── ...
├── release/
│   └── raw-photo-optimizer/
│       ├── SKILL.md
│       ├── scripts/
│       │   ├── analyze_raw.py
│       │   ├── optimize_profile.py
│       │   ├── pdr_curve.py
│       │   └── process_raw.py
│       └── templates/
│           └── OpenClaw_a6100_Adobe.pp3
└── .
```

## Development model

The project keeps a consistent layout for both development and release:

- `scripts/` — active development logic
- `release/raw-photo-optimizer/` — clean exportable skill bundle
- `templates/` — base `.pp3` templates and camera profile assets
- `docs/` — architecture, calibration, and troubleshooting guides

This keeps the development workflow intact while also preserving a minimal exportable package for publication and agent use.

## Requirements

Separate release archives provide standalone executables for macOS, Linux and Windows on x64 and ARM64; Python is not needed to run them. A separate Python source archive is also available. RawTherapee CLI and ExifTool must be installed separately. See [Installation and first run](docs/installation.md) for platform-specific instructions and agent skill installation.

To run the source checkout, ensure the following are available:

- Python 3.10+ (minimum required by the syntax)
- `numpy`
- `rawpy`
- `exiftool` in `PATH`
- `rawtherapee-cli`

Install dependencies:

```bash
python3 -m pip install numpy rawpy
```

## Camera and lens profiles

Each camera has a JSON calibration file in `templates/PDR/`. Its `make` and `model` fields must match ExifTool's EXIF values; the file also contains the base ISO, measured `pdr_points`, optional aliases, and that camera's base PP3/DCP names. Set `preferred_lcp` when multiple LCP files match the same lens. Unknown or uncalibrated cameras are rejected instead of inheriting another camera's curve.

Organize profile assets under `templates/PP3/`, `DCP/`, and `LCP/`. Camera DCP and lens LCP files are user-provided. Set `RAW_PHOTO_PROFILES_DIR` or `CONFIG["general"]["profiles_dir"]` to use another root with the same subdirectories. A matching `preferred_lcp` takes precedence; otherwise, a unique LCP filename match is selected automatically from the EXIF lens model. Missing or ambiguous matches use RawTherapee's `lfauto` mode.

**DCP and LCP files are not published in the repository for licensing reasons.** Obtain them yourself from your camera or lens manufacturer, profiles installed with RawTherapee, or [Adobe DNG Converter as described by RawPedia](https://rawpedia.pixls.us/how_to_get_lcp_and_dcp_profiles/), subject to their terms. Availability varies by model. Add your files locally to `templates/DCP/` and `templates/LCP/`; Git tracks the directories but ignores these profile formats.

The supplied Sony and Canon PDR JSON files name specific DCPs, and Canon also names a preferred LCP. Install matching files under those exact names or edit the corresponding JSON: remove `dcp_profile` to use RawTherapee `(embedded)`, and remove `preferred_lcp` if not available. Otherwise, a configured missing profile can cause an error. `lfauto` does not guarantee a matching Lensfun correction exists.

For step-by-step EXIF identification, ISO/PDR calibration, DCP/LCP sources and verification, see [Camera and lens setup](docs/camera-setup.md).

Directory input accepts common RAW extensions including ARW, CR2/CR3, DNG, NEF/NRW, ORF, PEF, RAF, RW2, SRW, and X3F. CFA black-level and green-channel analysis uses the camera's full CFA tile rather than assuming a 2×2 Bayer pattern.

## Usage

Process a full RAW directory:

```bash
python3 scripts/process_raw.py /path/to/raw /path/to/output
```

Process a single RAW file:

```bash
python3 scripts/process_raw.py /path/to/raw/DSC01900.ARW /path/to/output
```

Save the generated `.pp3` file and write a CSV report:

```bash
python3 scripts/process_raw.py /path/to/raw /path/to/output --keep --log
```

Choose one black-and-white conversion mode:

```bash
python3 scripts/process_raw.py /path/to/raw /path/to/output -BW       # channel mixer
python3 scripts/process_raw.py /path/to/raw /path/to/output --BW_AVG  # RGB-relative desaturation
python3 scripts/process_raw.py /path/to/raw /path/to/output --BW_LAB  # Luminance Curve chromaticity adjustment
```

Analyze a single RAW file:

```bash
python3 scripts/analyze_raw.py DSC01900.ARW
```

## Core modules

- `scripts/analyze_raw.py` — EXIF extraction and raw sensor analysis
- `scripts/pdr_curve.py` — PDR curve and ISO interpolation logic
- `scripts/optimize_profile.py` — profile generation and `.pp3` writing logic
- `scripts/process_raw.py` — orchestration, batch rendering, CSV logging

## Decision logic

The pipeline does not rely on magic fixed thresholds alone. It uses measured sensor characteristics:

- `mean_green` — global scene exposure estimate
- `dynamic_range_ev` — scene dynamic range
- `headroom_ratio` — scene DR relative to the sensor ceiling at the current ISO
- `pdr_delta_ev` — loss of PDR relative to base ISO

These values drive:

- exposure compensation
- DRC amount, anchor, and contrast
- highlight recovery
- shadow lift
- denoising
- lens correction and CA handling

## Release bundle

In the source repository, the local release bundle is stored in:

```text
release/raw-photo-optimizer/
├── SKILL.md
├── scripts/
│   ├── analyze_raw.py
│   ├── optimize_profile.py
│   ├── pdr_curve.py
│   └── process_raw.py
└── templates/
    └── OpenClaw_a6100_Adobe.pp3
```

The existing release bundle is maintained separately. DCP/LCP files must be obtained by users and are not published in Git.

## Documentation

- [docs/architecture.md](docs/architecture.md)
- [docs/calibration.md](docs/calibration.md)
- [docs/camera-setup.md](docs/camera-setup.md)
- [docs/installation.md](docs/installation.md)
- [docs/troubleshooting.md](docs/troubleshooting.md)
- [README.ru.md](README.ru.md)
- [docs/architecture.ru.md](docs/architecture.ru.md)
- [docs/calibration.ru.md](docs/calibration.ru.md)
- [docs/camera-setup.ru.md](docs/camera-setup.ru.md)
- [docs/installation.ru.md](docs/installation.ru.md)
- [docs/troubleshooting.ru.md](docs/troubleshooting.ru.md)

## Important note

The current processing calibration is tuned for Sony ILCE-6100 and RawTherapee. The configuration supports additional makes, models, and lenses once their per-camera PDR calibration and profiles are supplied.
