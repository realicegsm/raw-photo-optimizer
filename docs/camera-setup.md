# Camera and lens setup

Each camera needs its own measured **ISO → photographic dynamic range (PDR), EV** calibration. This is not an exposure settings table or EXIF metadata: use measurements for the exact camera model. Users supply their own camera DCP and lens LCP profiles.

**DCP/LCP files are not published in the repository for licensing reasons.** Obtain them yourself, check the provider's terms, and add them locally to `templates/DCP/` and `templates/LCP/`. The directories are tracked, but these files are ignored by Git.

## 1. Inspect EXIF

Choose a RAW from the camera and each lens, using the adapter you normally use. Check the names actually recorded in the files:

```bash
exiftool -Make -Model -LensModel -ISO "/path/to/photo.raw"
```

Record `Make` and `Model` for each camera and `Lens Model` for each lens, including any variations. Missing model or lens metadata can prevent automatic matching.

## 2. Find camera PDR measurements

For example, use the [Photons to Photos: Photographic Dynamic Range versus ISO Setting](https://www.photonstophotos.net/Charts/PDR.htm) chart:

1. Select the **exact camera model**. If multiple curves exist, check the shutter mode, crop and preliminary-data labels, and select the mode that matches your RAW files.
2. Hover over the chart points and record pairs of **ISO Setting** and **Photographic Dynamic Range (EV)**. Include base ISO and measurements across the ISO range you use, especially around changes in the curve.
3. Record the source URL and date checked. If the camera or mode is unavailable, find reliable measurements for that camera or obtain your own; do not substitute another camera's curve or invent missing values. Check the source's terms before copying or redistributing data.

PDR is not the scene DR measured by this program from a single image, nor necessarily equivalent to sensor DR reported under another measurement method.

## 3. Create a PDR file

Create `templates/PDR/my_camera.json` using [Canon EOS R50](../templates/PDR/canon_eos_r50.json) or [Sony ILCE-6100](../templates/PDR/sony_ilce_6100.json) as a reference. This illustration contains **only two real R50 points**, not a calibration for an arbitrary camera:

```json
{
  "make": "Canon",
  "model": "EOS R50",
  "aliases": ["Canon EOS R50"],
  "base_iso": 100,
  "source": "Photons to Photos, verified YYYY-MM-DD",
  "source_url": "https://www.photonstophotos.net/Charts/PDR.htm",
  "pdr_points": [[100, 10.57], [200, 9.85]]
}
```

Replace the model and **all points** with your own camera's data and add the remaining measurements. Required fields are `make`, `model`, `base_iso`, and `pdr_points`. Optional `aliases` and `make_aliases` are arrays of alternative EXIF names; `source` and `source_url` document provenance. Matching ignores case and punctuation and can remove a make prefix from the EXIF model.

- Each point is `[ISO, PDR_EV]`, with positive finite values and strictly increasing, non-duplicate ISO values. At least two points are required, including `base_iso`.
- Preserve the measured data even when PDR rises locally: the calculation smooths the curve to be non-increasing. Values between points are interpolated in log₂ ISO; outside the table the nearest endpoint is used, **not extrapolation**. An incomplete table therefore limits accuracy.
- Exactly one PDR file must match an EXIF camera. Unknown or ambiguous cameras are rejected.

Validate JSON syntax:

```bash
python3 -m json.tool templates/PDR/my_camera.json
```

This checks syntax, not measurement accuracy. Calibration values and camera matching are also checked when a RAW is processed.

## 4. Prepare PP3 and DCP

- **PP3:** save a suitable RawTherapee base profile in `templates/PP3/` and set its filename in the PDR JSON, for example `"base_profile": "MyCamera.pp3"`. Without this field, `OpenClaw_Base.pp3` must exist in `PP3/`. Generated settings can overwrite parameters from the base PP3.
- **DCP:** find a profile for the exact camera and place it in `templates/DCP/`. Set the exact filename, for example `"dcp_profile": "MyCamera.dcp"`. If omitted, the program selects RawTherapee's `(embedded)` input profile rather than another camera's DCP; a configured but missing file causes an error.
- Sources include camera vendors, profiles installed with RawTherapee, or [Adobe DNG Converter and other sources described by RawPedia](https://rawpedia.pixls.us/how_to_get_lcp_and_dcp_profiles/). For custom calibration see [creating DCP profiles](https://rawpedia.pixls.us/how_to_create_dcp_color_profiles/). Availability for a specific model is not guaranteed.

Check each third-party file's license: being available to download does not grant redistribution rights. Do not include third-party DCP/LCP files or measurement data in a public release without the necessary permissions.

The supplied Sony and Canon PDR JSON files already name specific DCP files. Add files with those exact names, change the names to your own files, or remove `dcp_profile` to select `(embedded)`.

## 5. Prepare lens LCPs

Look for LCPs from the lens manufacturer or among profiles available via [Adobe DNG Converter](https://rawpedia.pixls.us/how_to_get_lcp_and_dcp_profiles/). Verify the lens model, focal range, lens version and profile compatibility with the camera/RAW format. Place each `.lcp` directly in `templates/LCP/`.

The program matches the **filename** against the EXIF lens model and focal lengths; it does not select using LCP contents. If several files match the same lens, set one preferred filename in the PDR JSON: `"preferred_lcp": "Exact Lens Profile.lcp"`. It is used only when it matches the EXIF lens; other lenses still use automatic matching. Supply a filename, not a directory path.

The supplied Canon R50 JSON names a preferred LCP. Provide the named file, change the field to your own profile, or remove `preferred_lcp` if it is unavailable; a configured missing file can cause an error.

Without a unique match, RawTherapee `lfauto` is selected to search the Lensfun database; this **does not guarantee** a correction is available or applied. Check that your RawTherapee installation supports your camera and lens, and inspect a photo with straight lines. If `lfauto` was unexpected, check EXIF, the LCP filename and competing matches.

## 6. Test with a RAW copy

Run from the project root using actual paths. `--keep` writes a PP3 next to the input RAW, so use a copy to avoid overwriting your sidecar:

```bash
python3 scripts/process_raw.py "/path/to/test-copy.raw" "/path/to/output" --keep --log
```

Inspect the JPEG and CSV report in the output directory: `status`/`reason`, `camera_make`, `camera`, `lens`, `iso` and `lens_profile_applied`. In the saved PP3 inspect `[Color Management] InputProfile` and `[LensProfile] LcMode`/`LCPFile`; `lfauto` does not confirm a Lensfun profile was found. Compare multiple ISO values, lenses and scenes. Project processing thresholds and rendering style may need further tuning: PDR alone does not validate image quality for a new camera.

To keep a separate profile set, create a root containing `PP3/`, `DCP/`, `LCP/`, and `PDR/`, then set `RAW_PHOTO_PROFILES_DIR` before running. A configured `CONFIG["general"]["profiles_dir"]` in `scripts/optimize_profile.py` takes precedence over that environment variable. If a category subdirectory does not exist, the program searches the root for that category; create all four directories for predictable behavior.
