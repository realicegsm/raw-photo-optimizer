import os
import sys
from pathlib import Path


PROFILE_CATEGORIES = {"PP3", "DCP", "LCP", "PDR"}


def get_profiles_root(configured_root: str | Path | None = None) -> Path:
    root = configured_root or os.environ.get("RAW_PHOTO_PROFILES_DIR")
    if root:
        return Path(root).expanduser().resolve()
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent.parent.parent / "templates"
    return Path(__file__).resolve().parent.parent / "templates"


def get_profile_category_dir(
    category: str,
    profiles_root: str | Path | None = None,
) -> Path:
    if category not in PROFILE_CATEGORIES:
        raise ValueError(f"Unknown profile category: {category}")

    root = get_profiles_root(profiles_root)
    category_dir = root / category
    return category_dir if category_dir.is_dir() else root
