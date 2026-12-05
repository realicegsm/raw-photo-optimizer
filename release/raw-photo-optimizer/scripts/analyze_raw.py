import json
import math
from pathlib import Path
import numpy as np
import rawpy

from external_process import run_external


def _dynamic_range_stats(raw_norm, clip_threshold):
    valid_values = raw_norm[
        np.isfinite(raw_norm) & (raw_norm > 0.0) & (raw_norm < clip_threshold)
    ]
    if valid_values.size == 0:
        raise ValueError("No positive, unclipped RAW pixels available for dynamic-range estimation")

    p_low, p_high = np.percentile(valid_values, (0.1, 99.9))
    dynamic_range_ev = math.log2(p_high / p_low)
    return float(p_low), float(p_high), float(dynamic_range_ev)


def _subtract_black_levels(raw_image, black_levels, cfa_pattern):
    pattern = np.asarray(cfa_pattern)
    if pattern.ndim != 2 or not pattern.size:
        raise ValueError("RAW file does not expose a supported color-filter-array pattern")

    pattern_height, pattern_width = pattern.shape
    for y_offset in range(pattern_height):
        for x_offset in range(pattern_width):
            channel = int(pattern[y_offset, x_offset])
            if channel >= len(black_levels):
                raise ValueError(
                    f"CFA channel index {channel} has no corresponding black-level value"
                )
            raw_image[y_offset::pattern_height, x_offset::pattern_width] -= black_levels[channel]


def _green_channel_mask(image_shape, cfa_pattern, color_desc):
    pattern = np.asarray(cfa_pattern)
    if pattern.ndim != 2 or not pattern.size:
        raise ValueError("RAW file does not expose a supported color-filter-array pattern")

    descriptions = (
        color_desc.encode("ascii")
        if isinstance(color_desc, str)
        else bytes(color_desc)
    )
    pattern_height, pattern_width = pattern.shape
    green_mask = np.zeros(image_shape, dtype=bool)
    for y_offset in range(pattern_height):
        for x_offset in range(pattern_width):
            channel = int(pattern[y_offset, x_offset])
            if channel >= len(descriptions):
                raise ValueError(
                    f"CFA channel index {channel} has no corresponding color description"
                )
            if chr(descriptions[channel]) == "G":
                green_mask[y_offset::pattern_height, x_offset::pattern_width] = True

    if not np.any(green_mask):
        raise ValueError("RAW file CFA pattern does not contain a green channel")
    return green_mask


def get_exif_data(file_path):
    """Extracts basic EXIF metadata using exiftool."""
    try:
        result = run_external(
            [
                'exiftool', '-j',
                '-Make', '-Model', '-ISO', '-Aperture', '-ExposureTime', '-LensID', '-LensModel',
                str(file_path)
            ],
            capture_output=True, text=True, check=True
        )
        data = json.loads(result.stdout)[0]
        return data
    except Exception as e:
        print(f"Error extracting EXIF: {e}")
        return {}

def get_sensor_exposure_stats(file_path):
    """Analyze linear sensor data before RawTherapee tone curves/WB."""
    with rawpy.imread(str(file_path)) as raw:
        # 1. Extract white and black levels
        black_levels = np.array(raw.black_level_per_channel, dtype=np.float32)
        white = float(raw.white_level)

        # 2. Use visible image area to exclude sensor borders
        raw_image = raw.raw_image_visible.astype(np.float32)

        # 3. Subtract per-channel black levels using the camera's CFA tile
        cfa_pattern = raw.raw_pattern
        _subtract_black_levels(raw_image, black_levels, cfa_pattern)

        # Use average black level for consistency across channels
        avg_black = np.mean(black_levels)
        usable_range = max(white - avg_black, 1.0)

        # Normalize to [0.0, 1.0]
        raw_norm = raw_image / usable_range
        raw_norm = np.clip(raw_norm, 0.0, 1.0)

        # 4. Clipping calculation
        clip_threshold = 0.98
        clipped_pixels = np.count_nonzero(raw_norm >= clip_threshold)
        clip_percent = float(clipped_pixels / raw_norm.size * 100.0)

        # 5. Exclude black-level and saturated pixels from the scene DR estimate.
        p_low, p_high, dynamic_range_ev = _dynamic_range_stats(raw_norm, clip_threshold)

        # 6. Green channel analysis across the full CFA tile (Bayer, X-Trans, etc.)
        green_mask = _green_channel_mask(raw_norm.shape, cfa_pattern, raw.color_desc)
        green_values = raw_norm[green_mask]
        mean_green = float(np.mean(green_values))

        # 7. Smooth target progression
        if mean_green < 0.10:
            target_green = 0.04 + (mean_green / 0.10) * (0.15 - 0.04)
        else:
            target_green = 0.15

        under_pct = max(0.0, min(100.0, (target_green - mean_green) / target_green * 100.0))
        exposure_shift_ev = float(math.log2(target_green / max(mean_green, 0.001)))

        return {
            "analysis_method": "raw_sensor",
            "overexposed_pct": clip_percent,
            "underexposed_pct": under_pct,
            "sensor_clip_percent": clip_percent,
            "dynamic_range_ev": dynamic_range_ev,
            "mean_green": mean_green,
            "target_green": target_green,
            "estimated_shift_ev": exposure_shift_ev,
            "percentile_low_0_1": p_low,
            "percentile_high_99_9": p_high,
        }

def get_exposure_stats_auto(file_path):
    """High-level entry point with fallback to preview analysis."""
    try:
        return get_sensor_exposure_stats(file_path)
    except Exception as e:
        print(f"Sensor RAW analysis failed, falling back: {e}")
        return {"overexposed_pct": 0.0, "underexposed_pct": 0.0, "analysis_method": "fallback"}

if __name__ == "__main__":
    import sys
    import json
    from pathlib import Path
    if len(sys.argv) < 2: sys.exit(1)
    file_path = Path(sys.argv[1])
    exif = get_exif_data(file_path)
    stats = get_exposure_stats_auto(file_path)
    lens = exif.get('LensID') or exif.get('LensModel', 'Unknown Lens')
    result = {
        "file": str(file_path),
        "exif": {"Make": exif.get("Make"), "ISO": exif.get("ISO"), "Aperture": exif.get("Aperture"), "ExposureTime": exif.get("ExposureTime"), "Model": exif.get("Model"), "LensModel": lens},
        "stats": stats
    }
    print(json.dumps(result, indent=2))
