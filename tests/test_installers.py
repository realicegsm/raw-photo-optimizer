import hashlib
import io
import json
import os
import shutil
import stat
import subprocess
import sys
import tarfile
import zipfile
from pathlib import Path

import pytest

if sys.platform != "win32":
    import pty

ROOT = Path(__file__).resolve().parents[1]
pytestmark = pytest.mark.skipif(
    sys.platform == "win32" or not shutil.which("jq"),
    reason="Bash installer tests require a Unix terminal and jq",
)


@pytest.fixture
def installer(tmp_path):
    home = tmp_path / "home"
    home.mkdir()
    tools = tmp_path / "tools"
    tools.mkdir()

    def executable(name, content):
        path = tools / name
        path.write_text("#!/bin/sh\n" + content + "\n")
        path.chmod(0o755)
        return path

    executable("curl", 'while [ "$#" -gt 0 ]; do case "$1" in -o) out=$2; shift 2 ;; *api.github.com*) api=1; shift ;; *) shift ;; esac; done\nif [ "${api:-0}" = 1 ]; then cp "$TEST_METADATA" "$out"; else cp "$TEST_ARCHIVE" "$out"; fi')
    executable("uname", 'case "$1" in -s) echo "$TEST_OS" ;; -m) echo x86_64 ;; esac')
    executable("getconf", 'echo "glibc 2.35"')
    executable("exiftool", 'echo 13.00')
    raw = executable("rawtherapee-cli", "exit 0")
    env = os.environ.copy()
    env.update(
        HOME=str(home),
        PATH=f"{home}/.local/bin:{tools}:{os.environ['PATH']}",
        RAWTHERAPEE_BIN=str(raw),
        TEST_METADATA=str(tmp_path / "metadata.json"),
        TEST_ARCHIVE=str(tmp_path / "asset"),
    )

    def run(os_name, choice, answers="", bad_digest=False):
        platform = f"{os_name}-x64"
        script = tmp_path / f"install-{os_name}.sh"
        shutil.copyfile(ROOT / script.name, script)
        suffix = "tgz" if os_name == "linux" else "zip"
        asset_name = f"raw-photo-optimizer-vtest-{platform}.{suffix}"
        binary = (
            b'#!/bin/sh\n[ "${1:-}" = --help ] && exit 0\n'
            b'printf "%s\\n%s\\n" "$RAWTHERAPEE_BIN" "$PATH"\n'
        )
        files = {
            f"raw-photo-optimizer/bin/{platform}/raw-photo-optimizer": binary,
            "raw-photo-optimizer/SKILL.md": b"skill\n",
            "raw-photo-optimizer/templates/PDR/default.json": b"new",
        }
        archive = Path(env["TEST_ARCHIVE"])
        if suffix == "zip":
            with zipfile.ZipFile(archive, "w") as bundle:
                for name, content in files.items():
                    item = zipfile.ZipInfo(name)
                    item.create_system = 3
                    item.external_attr = (stat.S_IFREG | (0o755 if name.endswith("raw-photo-optimizer") else 0o644)) << 16
                    bundle.writestr(item, content)
        else:
            with tarfile.open(archive, "w:gz") as bundle:
                for name, content in files.items():
                    item = tarfile.TarInfo(name)
                    item.mode = 0o755 if name.endswith("raw-photo-optimizer") else 0o644
                    item.size = len(content)
                    bundle.addfile(item, io.BytesIO(content))
        digest = hashlib.sha256(archive.read_bytes()).hexdigest()
        Path(env["TEST_METADATA"]).write_text(json.dumps({
            "tag_name": "vtest",
            "assets": [{
                "name": asset_name,
                "state": "uploaded",
                "browser_download_url": f"https://github.com/realicegsm/raw-photo-optimizer/releases/download/vtest/{asset_name}",
                "digest": "sha256:" + ("0" * 64 if bad_digest else digest),
            }],
        }))
        env["TEST_OS"] = "Linux" if os_name == "linux" else "Darwin"
        master, slave = pty.openpty()
        try:
            process = subprocess.Popen(
                ["bash", str(script)],
                stdin=slave, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, env=env,
            )
            os.close(slave)
            os.write(master, (choice + "\n" + answers).encode())
            output, _ = process.communicate(timeout=30)
        finally:
            os.close(master)
        return process.returncode, output.decode(errors="replace"), env

    return home, run


@pytest.mark.parametrize(("os_name", "choice"), [
    ("linux", "1"), ("macos", "2"), ("macos", "3"),
])
def test_install_selection_and_runner(installer, os_name, choice):
    home, run = installer
    status, output, env = run(os_name, choice)
    assert status == 0, output
    cli = home / ".local/share/raw-photo-optimizer"
    skill = home / ".agents/skills/raw-photo-optimizer"
    assert cli.exists() == (choice in ("1", "3"))
    assert skill.exists() == (choice in ("2", "3"))
    destination = cli if choice != "2" else skill
    result = subprocess.run([str(destination / "run.sh"), "test"], env=env, text=True, capture_output=True, check=True)
    assert result.stdout.splitlines()[0] == env["RAWTHERAPEE_BIN"]
    assert result.stdout.splitlines()[1].split(":")[0] == str(Path(env["RAWTHERAPEE_BIN"]).parent)


def test_update_preserves_profiles_and_backup(installer):
    home, run = installer
    status, output, _ = run("macos", "3")
    assert status == 0, output
    cli = home / ".local/share/raw-photo-optimizer"
    skill = home / ".agents/skills/raw-photo-optimizer"
    for destination in (cli, skill):
        for folder in ("DCP", "LCP", "PDR"):
            (destination / "templates" / folder).mkdir(exist_ok=True)
            (destination / "templates" / folder / "user").write_text(folder)
        (destination / "templates/PDR/default.json").write_text("custom")
    status, output, _ = run("macos", "3", "y\ny\ny\n")
    assert status == 0, output
    for destination in (cli, skill):
        for folder in ("DCP", "LCP", "PDR"):
            assert (destination / "templates" / folder / "user").read_text() == folder
        assert (destination / "templates/PDR/default.json").read_text() == "custom"
        backup_parent = destination.parent if destination == cli else home / ".agents/.raw-photo-optimizer-backups"
        assert len(list(backup_parent.glob(destination.name + ".backup-*"))) == 1


def test_checksum_mismatch_does_not_install(installer):
    home, run = installer
    status, output, _ = run("linux", "1", bad_digest=True)
    assert status != 0
    assert "SHA-256 mismatch" in output
    assert not (home / ".local/share/raw-photo-optimizer").exists()


@pytest.mark.parametrize("os_name", ["linux", "macos"])
def test_agent_selection_and_conflict_backup(installer, os_name):
    home, run = installer
    for name in (".copilot", ".claude", ".openclaw", ".hermes"):
        (home / name / "skills").mkdir(parents=True)
    old = home / ".claude/skills/raw-photo-optimizer"
    old.mkdir()
    (old / "user-profile").write_text("preserved")
    status, output, _ = run(os_name, "2", "1\n2\n4\n\ny\n")
    assert status == 0, output
    shared = home / ".agents/skills/raw-photo-optimizer"
    for name in (".copilot", ".claude", ".hermes"):
        link = home / name / "skills/raw-photo-optimizer"
        assert link.is_symlink()
        assert link.resolve() == shared
    assert not (home / ".openclaw/skills/raw-photo-optimizer").exists()
    backup_parent = home / ".claude/.raw-photo-optimizer-backups"
    backups = list(backup_parent.glob("raw-photo-optimizer.backup-*"))
    assert len(backups) == 1
    assert (backups[0] / "user-profile").read_text() == "preserved"

    status, output, _ = run(os_name, "2", "1\n2\n4\n\ny\n")
    assert status == 0, output
    assert output.count("Already linked:") == 3
    assert len(list(backup_parent.glob("raw-photo-optimizer.backup-*"))) == 1


def test_declined_agent_conflict_is_preserved(installer):
    home, run = installer
    old = home / ".copilot/skills/raw-photo-optimizer"
    old.mkdir(parents=True)
    (old / "user-profile").write_text("preserved")
    status, output, _ = run("macos", "2", "1\n\nn\n")
    assert status == 0, output
    assert (old / "user-profile").read_text() == "preserved"
    assert not old.is_symlink()


def test_powershell_agent_selection_and_links(tmp_path):
    pwsh = os.environ.get("INSTALLER_TEST_PWSH") or shutil.which("pwsh")
    if not pwsh:
        pytest.skip("PowerShell is unavailable")
    home = tmp_path / "home"
    for name in (".copilot", ".claude", ".hermes"):
        (home / name / "skills").mkdir(parents=True)
    shared = home / ".agents/skills/raw-photo-optimizer"
    shared.mkdir(parents=True)
    old = home / ".claude/skills/raw-photo-optimizer"
    old.mkdir()
    (old / "user-profile").write_text("preserved")
    env = os.environ.copy()
    env.update(HOME=str(home), TEST_INSTALLER=str(ROOT / "install-windows.ps1"))
    script = r"""
$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest
$ast = [System.Management.Automation.Language.Parser]::ParseFile($env:TEST_INSTALLER, [ref]$null, [ref]$null)
foreach ($name in @('Confirm-Action', 'Select-Agents', 'Link-Agents')) {
    $definition = $ast.FindAll({ param($node) $node -is [System.Management.Automation.Language.FunctionDefinitionAst] }, $true) |
        Where-Object { $_.Name -eq $name }
    Invoke-Expression $definition.Extent.Text
}
$script:answers = [System.Collections.Generic.Queue[string]]::new()
foreach ($answer in @('1', '2', '3', '', 'y')) { $script:answers.Enqueue($answer) }
function Read-Host([string] $Prompt) { return $script:answers.Dequeue() }
$agents = @(Select-Agents)
if ($agents.Count -ne 3) { throw 'Incorrect agent selection' }
$destination = Join-Path $HOME '.agents/skills/raw-photo-optimizer'
Link-Agents $agents $destination
Link-Agents $agents $destination
"""
    result = subprocess.run([pwsh, "-NoProfile", "-Command", script], env=env, text=True, capture_output=True)
    assert result.returncode == 0, result.stdout + result.stderr
    for name in (".copilot", ".claude", ".hermes"):
        assert (home / name / "skills/raw-photo-optimizer").resolve() == shared
    backups = list((home / ".claude/.raw-photo-optimizer-backups").glob("raw-photo-optimizer.backup-*"))
    assert len(backups) == 1
    assert (backups[0] / "user-profile").read_text() == "preserved"
