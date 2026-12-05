import hashlib
import io
import json
import os
import select
import shutil
import signal
import stat
import subprocess
import sys
import tarfile
import time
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

    executable("curl", 'while [ "$#" -gt 0 ]; do case "$1" in -o) out=$2; shift 2 ;; *example.invalid*) cat "$TEST_INSTALLER"; exit ;; *api.github.com*) api=1; shift ;; *) shift ;; esac; done\nif [ "${api:-0}" = 1 ]; then cp "$TEST_METADATA" "$out"; else cp "$TEST_ARCHIVE" "$out"; fi')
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

    def run(os_name, choice, answers="", bad_digest=False, via_pipe=False):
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
        env["TEST_INSTALLER"] = str(script)
        if via_pipe:
            pid, master = pty.fork()
            if pid == 0:
                os.execvpe("bash", ["bash", "-c", "curl -fsSL https://example.invalid/installer.sh | bash"], env)
            output = bytearray()
            try:
                os.write(master, (choice + "\n" + answers).encode())
                deadline = time.monotonic() + 30
                while True:
                    if time.monotonic() >= deadline:
                        os.kill(pid, signal.SIGKILL)
                        os.waitpid(pid, 0)
                        raise AssertionError(f"Installer timed out: {output.decode(errors='replace')}")
                    if select.select([master], [], [], 0.1)[0]:
                        try:
                            chunk = os.read(master, 65536)
                        except OSError:
                            chunk = b""
                        if not chunk:
                            _, status = os.waitpid(pid, 0)
                            break
                        output.extend(chunk)
            finally:
                os.close(master)
            return os.waitstatus_to_exitcode(status), output.decode(errors="replace"), env

        master, slave = pty.openpty()
        try:
            process = subprocess.Popen(
                ["bash", str(script)],
                stdin=slave, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, env=env,
            )
            os.close(slave)
            os.write(master, (choice + "\n" + answers).encode())
            try:
                output, _ = process.communicate(timeout=30)
            except subprocess.TimeoutExpired as exc:
                process.kill()
                raise AssertionError(f"Installer timed out: {exc.output!r}") from exc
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
def test_piped_installer_reads_all_prompts_from_terminal(installer, os_name):
    home, run = installer
    old = home / ".copilot/skills/raw-photo-optimizer"
    old.mkdir(parents=True)
    (old / "user-profile").write_text("preserved")
    status, output, _ = run(os_name, "2", "1\n\ny\n", via_pipe=True)
    assert status == 0, output
    assert old.is_symlink()
    assert old.resolve() == home / ".agents/skills/raw-photo-optimizer"
    backups = list((home / ".copilot/.raw-photo-optimizer-backups").glob("raw-photo-optimizer.backup-*"))
    assert len(backups) == 1
    assert (backups[0] / "user-profile").read_text() == "preserved"


@pytest.mark.parametrize("os_name", ["linux", "macos"])
def test_piped_installer_requires_terminal(tmp_path, os_name):
    uname = tmp_path / "uname"
    uname.write_text(f"#!/bin/sh\nprintf '%s\\n' {'Linux' if os_name == 'linux' else 'Darwin'}\n")
    uname.chmod(0o755)
    env = os.environ.copy()
    env["PATH"] = f"{tmp_path}:{os.environ['PATH']}"
    result = subprocess.run(
        ["bash"],
        input=(ROOT / f"install-{os_name}.sh").read_text(),
        text=True,
        capture_output=True,
        start_new_session=True,
        env=env,
    )
    assert "Run the installer from an interactive terminal" in result.stderr
    assert result.returncode != 0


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


def test_powershell_native_architecture_detection():
    pwsh = os.environ.get("INSTALLER_TEST_PWSH") or shutil.which("pwsh")
    if not pwsh:
        pytest.skip("PowerShell is unavailable")
    env = os.environ.copy()
    env["TEST_INSTALLER"] = str(ROOT / "install-windows.ps1")
    script = r"""
$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest
$ast = [System.Management.Automation.Language.Parser]::ParseFile($env:TEST_INSTALLER, [ref]$null, [ref]$null)
$definition = $ast.FindAll({ param($node) $node -is [System.Management.Automation.Language.FunctionDefinitionAst] -and $node.Name -eq 'Get-WindowsPlatform' }, $true)[0]
Invoke-Expression $definition.Extent.Text
Add-Type -TypeDefinition @'
namespace RawPhotoOptimizerInstaller {
    public static class NativeSystemInfo {
        public static ushort Architecture;
        public static ushort GetArchitecture() { return Architecture; }
    }
}
'@
[RawPhotoOptimizerInstaller.NativeSystemInfo]::Architecture = 0x8664
if ((Get-WindowsPlatform) -ne 'windows-x64') { throw 'Incorrect x64 detection' }
[RawPhotoOptimizerInstaller.NativeSystemInfo]::Architecture = 0xAA64
if ((Get-WindowsPlatform) -ne 'windows-arm64') { throw 'Incorrect ARM64 detection' }
[RawPhotoOptimizerInstaller.NativeSystemInfo]::Architecture = 0
try { Get-WindowsPlatform; throw 'Unsupported architecture was accepted' }
catch { if ($_.Exception.Message -notmatch 'Unsupported Windows architecture: 0') { throw } }
exit 0
"""
    result = subprocess.run([pwsh, "-NoProfile", "-Command", script], env=env, text=True, capture_output=True)
    assert result.returncode == 0, result.stdout + result.stderr

    compile_script = r"""
$ErrorActionPreference = 'Stop'
$ast = [System.Management.Automation.Language.Parser]::ParseFile($env:TEST_INSTALLER, [ref]$null, [ref]$null)
$definition = $ast.FindAll({ param($node) $node -is [System.Management.Automation.Language.FunctionDefinitionAst] -and $node.Name -eq 'Get-WindowsPlatform' }, $true)[0]
$source = $definition.FindAll({ param($node) $node -is [System.Management.Automation.Language.StringConstantExpressionAst] -and $node.Value.StartsWith('using System;') }, $true)[0]
Add-Type -TypeDefinition $source.Value
"""
    result = subprocess.run([pwsh, "-NoProfile", "-Command", compile_script], env=env, text=True, capture_output=True)
    assert result.returncode == 0, result.stdout + result.stderr


def test_powershell_rawtherapee_discovery(tmp_path):
    pwsh = os.environ.get("INSTALLER_TEST_PWSH") or shutil.which("pwsh")
    if not pwsh:
        pytest.skip("PowerShell is unavailable")
    program_files = tmp_path / "Program Files"
    executable = program_files / "RawTherapee/5.13/rawtherapee-cli.exe"
    executable.parent.mkdir(parents=True)
    executable.touch()
    custom = tmp_path / "custom/rawtherapee-cli.exe"
    custom.parent.mkdir()
    custom.touch()
    local_appdata = tmp_path / "LocalAppData"
    local_appdata.mkdir()
    env = os.environ.copy()
    env.update(
        TEST_INSTALLER=str(ROOT / "install-windows.ps1"),
        ProgramFiles=str(program_files),
        LOCALAPPDATA=str(local_appdata),
        TEST_CUSTOM=str(custom),
    )
    env.pop("RAWTHERAPEE_BIN", None)
    env.pop("ProgramFiles(x86)", None)
    script = r"""
$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest
$script:RawTherapeeSelectedPath = $null
$script:registered = $null
$script:reads = 0
function Get-RawTherapeeRegisteredPaths { if ($script:registered) { $script:registered } }
function Read-Host([string] $Prompt) { $script:reads++; return '2' }
$ast = [System.Management.Automation.Language.Parser]::ParseFile($env:TEST_INSTALLER, [ref]$null, [ref]$null)
$definition = $ast.FindAll({ param($node) $node -is [System.Management.Automation.Language.FunctionDefinitionAst] -and $node.Name -eq 'Find-RawTherapee' }, $true)[0]
Invoke-Expression $definition.Extent.Text
$expected = Join-Path $env:ProgramFiles 'RawTherapee/5.13/rawtherapee-cli.exe'
if ((Find-RawTherapee) -ne $expected -or $script:reads -ne 0) { throw 'Versioned installation was not detected automatically' }
$second = Join-Path $env:ProgramFiles 'RawTherapee/5.12/rawtherapee-cli.exe'
New-Item -ItemType Directory -Force -Path (Split-Path -Parent $second) | Out-Null
New-Item -ItemType File -Path $second | Out-Null
if ((Find-RawTherapee) -ne $expected -or (Find-RawTherapee) -ne $expected -or $script:reads -ne 1) { throw 'Multiple-version selection was not retained' }
$script:RawTherapeeSelectedPath = $null
$script:registered = $env:TEST_CUSTOM
if ((Find-RawTherapee) -ne $env:TEST_CUSTOM) { throw 'Registered installation was not detected' }
$env:RAWTHERAPEE_BIN = $expected
if ((Find-RawTherapee) -ne $expected) { throw 'RAWTHERAPEE_BIN did not take precedence' }
"""
    result = subprocess.run([pwsh, "-NoProfile", "-Command", script], env=env, text=True, capture_output=True)
    assert result.returncode == 0, result.stdout + result.stderr
