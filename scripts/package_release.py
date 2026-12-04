import argparse
import csv
import os
import shutil
import stat
import subprocess
import sys
import sysconfig
import tarfile
import tempfile
import zipfile
from importlib.metadata import distribution
from pathlib import Path


ROOT = Path(__file__).resolve().parent.parent
PLATFORMS = (
    "macos-arm64",
    "macos-x64",
    "linux-arm64",
    "linux-x64",
    "windows-arm64",
    "windows-x64",
)


def copy_templates(destination):
    for category, pattern in (("PP3", "*.pp3"), ("PDR", "*.json")):
        target = destination / category
        target.mkdir(parents=True)
        for path in (ROOT / "templates" / category).glob(pattern):
            shutil.copy2(path, target / path.name)
    for category in ("DCP", "LCP"):
        (destination / category).mkdir()


def copy_licenses(destination):
    for name in ("numpy", "rawpy", "pyinstaller"):
        dist = distribution(name)
        copied = 0
        for item in dist.files or []:
            parts = item.parts
            if len(parts) < 3 or not parts[0].endswith(".dist-info") or parts[1] != "licenses":
                continue
            target = destination / name / Path(*parts[2:])
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(dist.locate_file(item), target)
            copied += 1
        if not copied:
            raise RuntimeError(f"No license files found for {name}")
    license_paths = (
        Path(sysconfig.get_path("stdlib")) / "LICENSE.txt",
        Path(sys.base_prefix) / "LICENSE.txt",
        Path(sys.base_prefix) / "LICENSE",
    )
    python_license = next((path for path in license_paths if path.is_file()), None)
    if python_license is None:
        raise RuntimeError(f"Python license not found in {license_paths}")
    destination.mkdir(parents=True, exist_ok=True)
    shutil.copy2(python_license, destination / "Python-LICENSE.txt")


def package_binary(platform, executable, output):
    with tempfile.TemporaryDirectory(prefix="raw-photo-build-") as tmp:
        root = Path(tmp)
        binary_dir = root / "bin" / platform
        binary_dir.parent.mkdir(parents=True)
        shutil.copytree(executable.parent, binary_dir, symlinks=True)
        binary = binary_dir / executable.name
        copy_templates(root / "templates")

        subprocess.run([str(binary), "--help"], check=True, timeout=60)
        raw_dir = root / "test-input"
        raw_dir.mkdir()
        (raw_dir / "invalid.dng").write_bytes(b"not a RAW file")
        output_dir = root / "test-output"
        env = os.environ.copy()
        env.pop("RAW_PHOTO_PROFILES_DIR", None)
        result = subprocess.run(
            [str(binary), str(raw_dir), str(output_dir), "--log"],
            env=env, capture_output=True, text=True, timeout=120, check=True,
        )
        reports = list(output_dir.glob("_report *.csv"))
        if len(reports) != 1:
            raise RuntimeError(f"Expected a report from frozen process pool: {result.stdout} {result.stderr}")
        with reports[0].open(encoding="utf-8", newline="") as file:
            rows = list(csv.DictReader(file))
        if len(rows) != 1 or rows[0]["status"] != "failed" or not rows[0]["reason"]:
            raise RuntimeError(f"Invalid RAW did not produce the expected failure report: {rows}")

        licenses = root / "third-party-licenses" / platform
        copy_licenses(licenses)
        output.parent.mkdir(parents=True, exist_ok=True)
        with tarfile.open(output, "w:gz") as archive:
            archive.add(binary_dir, arcname=f"bin/{platform}")
            archive.add(licenses, arcname=f"third-party-licenses/{platform}")


def assemble(artifacts, output):
    with tempfile.TemporaryDirectory(prefix="raw-photo-release-") as tmp:
        root = Path(tmp) / "raw-photo-optimizer"
        root.mkdir()
        copy_templates(root / "templates")
        for name in ("SKILL.md", "README.md", "README.ru.md", "requirements-release.txt"):
            shutil.copy2(ROOT / name, root / name)
        shutil.copytree(ROOT / "docs", root / "docs")
        (root / "scripts").mkdir()
        for path in (ROOT / "scripts").glob("*.py"):
            shutil.copy2(path, root / "scripts" / path.name)

        sources = root / "third-party-sources"
        sources.mkdir()
        for name in ("rawpy", "libraw", "libraw-cmake", "lcms", "jpeg", "jasper"):
            shutil.copy2(artifacts / "sources" / f"{name}.tar.gz", sources)

        for platform in PLATFORMS:
            package = artifacts / f"platform-{platform}" / f"{platform}.tar.gz"
            with tarfile.open(package, "r:gz") as archive:
                for member in archive.getmembers():
                    if not (member.name == f"bin/{platform}"
                            or member.name.startswith(f"bin/{platform}/")
                            or member.name == f"third-party-licenses/{platform}"
                            or member.name.startswith(f"third-party-licenses/{platform}/")):
                        raise ValueError(f"Unexpected archive member: {member.name}")
                archive.extractall(root, filter="data")
            executable = root / "bin" / platform / (
                "raw-photo-optimizer.exe" if platform.startswith("windows") else "raw-photo-optimizer"
            )
            if not executable.is_file():
                raise RuntimeError(f"Missing executable: {executable}")
        if any(path.suffix.lower() in {".dcp", ".lcp"} for path in root.rglob("*")):
            raise RuntimeError("DCP/LCP files must not be included in the release")

        output.parent.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(output, "w", zipfile.ZIP_DEFLATED, strict_timestamps=False) as archive:
            for path in sorted(root.rglob("*")):
                name = path.relative_to(root.parent).as_posix()
                if path.is_symlink():
                    info = zipfile.ZipInfo(name)
                    info.create_system = 3
                    info.external_attr = (stat.S_IFLNK | 0o777) << 16
                    archive.writestr(info, os.readlink(path))
                else:
                    archive.write(path, name)


def main():
    parser = argparse.ArgumentParser()
    subparsers = parser.add_subparsers(dest="command", required=True)
    binary = subparsers.add_parser("binary")
    binary.add_argument("platform", choices=PLATFORMS)
    binary.add_argument("executable", type=Path)
    binary.add_argument("output", type=Path)
    combined = subparsers.add_parser("assemble")
    combined.add_argument("artifacts", type=Path)
    combined.add_argument("output", type=Path)
    args = parser.parse_args()
    if args.command == "binary":
        package_binary(args.platform, args.executable.resolve(), args.output.resolve())
    else:
        assemble(args.artifacts.resolve(), args.output.resolve())


if __name__ == "__main__":
    main()
