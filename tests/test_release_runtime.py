import os
import io
import stat
import sys
import tarfile
import zipfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import external_process
from package_release import PLATFORMS, assemble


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


@pytest.mark.skipif(sys.platform == "win32", reason="Windows may not permit symlink creation")
def test_release_archive_preserves_executables_and_symlinks(tmp_path):
    artifacts = tmp_path / "artifacts"
    sources = artifacts / "sources"
    sources.mkdir(parents=True)
    for name in ("rawpy", "libraw", "libraw-cmake", "lcms", "jpeg", "jasper"):
        (sources / f"{name}.tar.gz").write_bytes(b"source")

    for platform in PLATFORMS:
        directory = artifacts / f"platform-{platform}"
        directory.mkdir()
        binary_name = "raw-photo-optimizer.exe" if platform.startswith("windows") else "raw-photo-optimizer"
        with tarfile.open(directory / f"{platform}.tar.gz", "w:gz") as archive:
            info = tarfile.TarInfo(f"bin/{platform}/{binary_name}")
            info.mode = 0o755
            info.size = 4
            archive.addfile(info, io.BytesIO(b"test"))
            link = tarfile.TarInfo(f"bin/{platform}/binary-link")
            link.type = tarfile.SYMTYPE
            link.linkname = binary_name
            archive.addfile(link)

    output = tmp_path / "release.zip"
    assemble(artifacts, output)
    with zipfile.ZipFile(output) as archive:
        prefix = "raw-photo-optimizer/bin/linux-x64/"
        assert archive.getinfo(prefix + "raw-photo-optimizer").external_attr >> 16 & 0o111
        link_info = archive.getinfo(prefix + "binary-link")
        assert stat.S_ISLNK(link_info.external_attr >> 16)
        assert archive.read(link_info) == b"raw-photo-optimizer"
        assert not any(name.lower().endswith((".dcp", ".lcp")) for name in archive.namelist())
