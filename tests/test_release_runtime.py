import os
import io
import stat
import subprocess
import sys
import tarfile
import zipfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import external_process
import package_release
from package_release import PLATFORMS, assemble, package_python


def test_frozen_linux_restores_library_path(monkeypatch):
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "platform", "linux")
    monkeypatch.setenv("LD_LIBRARY_PATH", "/bundled:/system")
    monkeypatch.setenv("LD_LIBRARY_PATH_ORIG", "/system")
    captured = {}

    def run(command, **kwargs):
        captured.update(kwargs["env"])
        return command

    monkeypatch.setattr(external_process.subprocess, "run", run)
    assert external_process.run_external(["exiftool"]) == ["exiftool"]
    assert captured["LD_LIBRARY_PATH"] == "/system"
    assert os.environ["LD_LIBRARY_PATH"] == "/bundled:/system"


def make_artifacts(tmp_path, platform, *, symlink=False, unexpected=False):
    artifacts = tmp_path / "artifacts"
    sources = artifacts / "sources"
    sources.mkdir(parents=True)
    for name in ("rawpy", "libraw", "libraw-cmake", "lcms", "jpeg", "jasper"):
        (sources / f"{name}.tar.gz").write_bytes(b"source")

    directory = artifacts / f"platform-{platform}"
    directory.mkdir()
    binary_name = "raw-photo-optimizer.exe" if platform.startswith("windows") else "raw-photo-optimizer"
    with tarfile.open(directory / f"{platform}.tar.gz", "w:gz") as archive:
        info = tarfile.TarInfo(f"bin/{platform}/{binary_name}")
        info.mode = 0o755
        info.size = 4
        archive.addfile(info, io.BytesIO(b"test"))
        license_info = tarfile.TarInfo(f"third-party-licenses/{platform}/LICENSE")
        license_info.size = 7
        archive.addfile(license_info, io.BytesIO(b"license"))
        if symlink:
            link = tarfile.TarInfo(f"bin/{platform}/binary-link")
            link.type = tarfile.SYMTYPE
            link.linkname = binary_name
            archive.addfile(link)
        if unexpected:
            info = tarfile.TarInfo("bin/other-platform/executable")
            archive.addfile(info)
    return artifacts, binary_name


@pytest.mark.parametrize("platform", PLATFORMS)
def test_release_archive_contains_only_selected_platform(tmp_path, platform):
    artifacts, binary_name = make_artifacts(tmp_path, platform)
    output = tmp_path / ("release.tgz" if platform.startswith("linux-") else "release.zip")
    assemble(artifacts, output, platform)
    if platform.startswith("linux-"):
        with tarfile.open(output, "r:gz") as archive:
            names = archive.getnames()
    else:
        with zipfile.ZipFile(output) as archive:
            names = [name.rstrip("/") for name in archive.namelist()]
    assert f"raw-photo-optimizer/bin/{platform}/{binary_name}" in names
    assert f"raw-photo-optimizer/third-party-licenses/{platform}/LICENSE" in names
    assert all(
        not name.startswith("raw-photo-optimizer/bin/")
        or name == f"raw-photo-optimizer/bin/{platform}"
        or name.startswith(f"raw-photo-optimizer/bin/{platform}/")
        for name in names
    )
    assert "raw-photo-optimizer/templates/PDR/sony_ilce_6100.json" in names
    assert "raw-photo-optimizer/scripts/process_raw.py" in names
    assert "raw-photo-optimizer/third-party-sources/libraw.tar.gz" in names
    assert not any(name.lower().endswith((".dcp", ".lcp")) for name in names)


@pytest.mark.skipif(sys.platform == "win32", reason="Windows may not permit symlink creation")
@pytest.mark.parametrize("platform", ("linux-x64", "macos-arm64"))
def test_release_archive_preserves_executables_and_symlinks(tmp_path, platform):
    artifacts, _ = make_artifacts(tmp_path, platform, symlink=True)
    output = tmp_path / ("release.tgz" if platform.startswith("linux-") else "release.zip")
    assemble(artifacts, output, platform)
    prefix = f"raw-photo-optimizer/bin/{platform}/"
    if platform.startswith("linux-"):
        with tarfile.open(output, "r:gz") as archive:
            assert archive.getmember(prefix + "raw-photo-optimizer").mode & 0o111
            link = archive.getmember(prefix + "binary-link")
            assert link.issym()
            assert link.linkname == "raw-photo-optimizer"
    else:
        with zipfile.ZipFile(output) as archive:
            assert archive.getinfo(prefix + "raw-photo-optimizer").external_attr >> 16 & 0o111
            link = archive.getinfo(prefix + "binary-link")
            assert stat.S_ISLNK(link.external_attr >> 16)
            assert archive.read(link) == b"raw-photo-optimizer"


def test_release_archive_rejects_other_platform_files(tmp_path):
    artifacts, _ = make_artifacts(tmp_path, "linux-x64", unexpected=True)
    with pytest.raises(ValueError, match="Unexpected archive member"):
        assemble(artifacts, tmp_path / "release.tgz", "linux-x64")


@pytest.mark.parametrize(("platform", "filename"), [
    ("linux-x64", "release.zip"),
    ("macos-arm64", "release.tgz"),
])
def test_release_archive_rejects_wrong_extension(tmp_path, platform, filename):
    with pytest.raises(ValueError, match="extension"):
        assemble(tmp_path, tmp_path / filename, platform)


def test_python_archive_runs_without_binaries_or_user_profiles(tmp_path):
    output = tmp_path / "python.zip"
    package_python(output)
    with zipfile.ZipFile(output) as archive:
        names = archive.namelist()
        assert "raw-photo-optimizer/SKILL.md" in names
        assert "raw-photo-optimizer/requirements.txt" in names
        assert "raw-photo-optimizer/scripts/process_raw.py" in names
        assert "raw-photo-optimizer/templates/PDR/sony_ilce_6100.json" in names
        assert not any(
            "/bin/" in name or name.lower().endswith((".dcp", ".lcp", ".exe", ".dll", ".so", ".dylib", ".pyd"))
            for name in names
        )
        archive.extractall(tmp_path / "extracted")
    subprocess.run(
        [sys.executable, str(tmp_path / "extracted/raw-photo-optimizer/scripts/process_raw.py"), "--help"],
        check=True, capture_output=True, text=True, timeout=60,
    )


def test_python_archive_excludes_supplied_profiles(tmp_path, monkeypatch):
    source = tmp_path / "source"
    source.mkdir()
    for name in ("SKILL.md", "README.md", "README.ru.md", "requirements.txt"):
        (source / name).write_text("test", encoding="utf-8")
    (source / "docs").mkdir()
    (source / "scripts").mkdir()
    for category, name in (("PP3", "base.pp3"), ("PDR", "camera.json"),
                           ("DCP", "private.dcp"), ("LCP", "private.lcp")):
        directory = source / "templates" / category
        directory.mkdir(parents=True)
        (directory / name).write_text("test", encoding="utf-8")
    monkeypatch.setattr(package_release, "ROOT", source)
    output = tmp_path / "python.zip"
    package_python(output)
    with zipfile.ZipFile(output) as archive:
        names = archive.namelist()
        assert "raw-photo-optimizer/templates/PP3/base.pp3" in names
        assert "raw-photo-optimizer/templates/PDR/camera.json" in names
        assert not any(name.lower().endswith((".dcp", ".lcp")) for name in names)
    (source / "docs" / "unexpected.DCP").write_text("test", encoding="utf-8")
    with pytest.raises(RuntimeError, match="DCP/LCP files must not be included"):
        package_python(tmp_path / "unsafe.zip")
