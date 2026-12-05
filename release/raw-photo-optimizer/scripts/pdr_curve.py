"""Load per-camera sensor PDR calibration and interpolate measured values."""
import json
import math
import re
from functools import lru_cache
from pathlib import Path

from profile_paths import get_profile_category_dir, get_profiles_root


def _normalize_camera_name(value: str) -> str:
    return re.sub(r"[^a-z0-9]", "", value.casefold())


@lru_cache(maxsize=8)
def _load_camera_profiles(pdr_dir: str) -> tuple[dict, ...]:
    directory = Path(pdr_dir)
    if not directory.is_dir():
        return ()

    profiles = []
    for profile_path in sorted(
        (
            path for path in directory.iterdir()
            if path.is_file() and path.suffix.casefold() == ".json"
        ),
        key=lambda path: path.name.casefold(),
    ):
        with profile_path.open("r", encoding="utf-8") as profile_file:
            try:
                profile = json.load(profile_file)
            except json.JSONDecodeError as error:
                raise ValueError(
                    f"Invalid PDR JSON profile {profile_path}: {error}"
                ) from error
        if not isinstance(profile, dict):
            raise ValueError(f"PDR profile must contain a JSON object: {profile_path}")
        profile["_source_path"] = str(profile_path)
        profiles.append(profile)
    return tuple(profiles)


def resolve_camera_profile(
    camera_model: str | None,
    camera_make: str | None = None,
    profiles_root: str | Path | None = None,
) -> dict:
    """Resolve EXIF make/model against PDR profile metadata."""
    model = str(camera_model or "").strip()
    make = str(camera_make or "").strip()
    if not model:
        raise ValueError("Camera model is missing from EXIF and no camera override is configured")

    model_key = _normalize_camera_name(model)
    make_key = _normalize_camera_name(make)
    pdr_dir = get_profile_category_dir("PDR", get_profiles_root(profiles_root))
    matches = []
    for profile in _load_camera_profiles(str(pdr_dir)):
        if not all(key in profile for key in ("make", "model", "base_iso", "pdr_points")):
            raise ValueError(
                f"PDR profile {profile['_source_path']} must define make, model, "
                "base_iso, and pdr_points"
            )
        if not isinstance(profile["make"], str) or not isinstance(profile["model"], str):
            raise ValueError(
                f"PDR profile {profile['_source_path']} must use string make/model values"
            )
        for alias_key in ("make_aliases", "aliases"):
            aliases = profile.get(alias_key, [])
            if not isinstance(aliases, list) or not all(
                isinstance(alias, str) for alias in aliases
            ):
                raise ValueError(
                    f"PDR profile {profile['_source_path']} field {alias_key!r} "
                    "must be an array of strings"
                )
        profile_makes = {
            _normalize_camera_name(profile["make"]),
            *(
                _normalize_camera_name(alias)
                for alias in profile.get("make_aliases", ())
            ),
        }
        candidate_model = model_key
        if make_key:
            if make_key not in profile_makes:
                continue
        for profile_make in sorted(profile_makes, key=len, reverse=True):
            if candidate_model.startswith(profile_make):
                candidate_model = candidate_model[len(profile_make):]
                break

        aliases = (profile["model"], *profile.get("aliases", ()))
        if candidate_model not in {
            _normalize_camera_name(alias) for alias in aliases
        }:
            continue
        try:
            points = _build_monotonic_table(profile["pdr_points"])
            base_iso = float(profile["base_iso"])
        except (TypeError, ValueError) as error:
            raise ValueError(
                f"Invalid camera calibration in {profile['_source_path']}: {error}"
            ) from error
        if base_iso <= 0 or base_iso not in {point[0] for point in points}:
            raise ValueError(
                f"Camera calibration {profile['model']!r} must use a positive "
                "base_iso present in pdr_points"
            )
        matches.append(profile)

    if len(matches) == 1:
        return matches[0]
    if len(matches) > 1:
        profile_paths = ", ".join(profile["_source_path"] for profile in matches)
        raise ValueError(
            f"Multiple PDR profiles match camera {make!r} {model!r}: {profile_paths}"
        )

    camera_label = " ".join(part for part in (make, model) if part)
    raise ValueError(
        f"No PDR calibration is configured for camera {camera_label!r}; "
        f"add a matching JSON profile under {pdr_dir}"
    )


def _build_monotonic_table(points):
    """
    Enforce non-increasing PDR with rising ISO to smooth upward measurement noise.
    """
    fixed = []
    running_min = float("inf")
    previous_iso = 0.0
    for raw_iso, raw_pdr in points:
        iso = float(raw_iso)
        pdr = float(raw_pdr)
        if not math.isfinite(iso) or not math.isfinite(pdr) or iso <= previous_iso or pdr <= 0:
            raise ValueError("Camera PDR points must have increasing positive ISO and PDR values")
        running_min = min(running_min, pdr)
        fixed.append((iso, running_min))
        previous_iso = iso
    if len(fixed) < 2:
        raise ValueError("A camera PDR calibration requires at least two ISO points")
    return fixed


def sensor_pdr_ceiling(
    iso,
    camera_model: str,
    camera_make: str | None = None,
    profiles_root: str | Path | None = None,
) -> float:
    """Interpolated photographic DR ceiling (EV) for a given ISO (log2-scale interpolation)."""
    profile = resolve_camera_profile(camera_model, camera_make, profiles_root)
    table = _build_monotonic_table(profile["pdr_points"])
    try:
        iso = float(iso)
    except (TypeError, ValueError):
        iso = profile["base_iso"]
    if not math.isfinite(iso) or iso <= 0:
        iso = profile["base_iso"]

    if iso <= table[0][0]:
        return table[0][1]
    if iso >= table[-1][0]:
        return table[-1][1]
    for (iso_lo, dr_lo), (iso_hi, dr_hi) in zip(table, table[1:]):
        if iso_lo <= iso <= iso_hi:
            t = (math.log2(iso) - math.log2(iso_lo)) / (math.log2(iso_hi) - math.log2(iso_lo))
            return dr_lo + t * (dr_hi - dr_lo)
    return table[-1][1]


def pdr_delta_ev(
    iso,
    camera_model: str,
    camera_make: str | None = None,
    profiles_root: str | Path | None = None,
) -> float:
    """How many EV of PDR have been lost relative to base ISO (always >= 0)."""
    profile = resolve_camera_profile(camera_model, camera_make, profiles_root)
    base_iso = profile["base_iso"]
    return max(
        0.0,
        sensor_pdr_ceiling(base_iso, profile["model"], profile["make"], profiles_root)
        - sensor_pdr_ceiling(iso, profile["model"], profile["make"], profiles_root),
    )


def dr_headroom_ratio(
    dr_ev,
    iso,
    camera_model: str,
    camera_make: str | None = None,
    profiles_root: str | Path | None = None,
) -> float:
    """
    Measured scene DR as a fraction of the sensor's ceiling at this ISO.
    Values approaching/exceeding 1.0 mean the scene's contrast is at or beyond
    what the sensor can capture cleanly at this ISO — the signal to lean on
    DRC/highlight recovery harder, regardless of what the absolute EV number is.
    """
    ceiling = sensor_pdr_ceiling(iso, camera_model, camera_make, profiles_root)
    try:
        dr_ev = float(dr_ev)
    except (TypeError, ValueError):
        return 0.0
    if not math.isfinite(dr_ev):
        return 0.0
    if ceiling <= 0:
        return 0.0
    return dr_ev / ceiling


def interp_control_points(points, x):
    """
    Generic linear interpolation over a list of (x, y1, y2, ...) control points,
    clamped at the ends. Used to turn a continuous driver (e.g. delta_ev) into
    smoothly-varying output parameters instead of stepped thresholds.
    """
    if x <= points[0][0]:
        return points[0][1:]
    if x >= points[-1][0]:
        return points[-1][1:]
    for p0, p1 in zip(points, points[1:]):
        x0, x1 = p0[0], p1[0]
        if x0 <= x <= x1:
            t = (x - x0) / (x1 - x0)
            return tuple(y0 + t * (y1 - y0) for y0, y1 in zip(p0[1:], p1[1:]))
    return points[-1][1:]
