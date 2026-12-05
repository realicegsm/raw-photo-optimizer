# Installation and first run

## Interactive installers

Run the standalone installer for your operating system (no checkout is required):

#### macOS

```bash
curl -fsSL https://raw.githubusercontent.com/realicegsm/raw-photo-optimizer/generalized-camera-lens-release/install-macos.sh | bash
```

#### Linux / WSL2

```bash
curl -fsSL https://raw.githubusercontent.com/realicegsm/raw-photo-optimizer/generalized-camera-lens-release/install-linux.sh | bash
```

#### Windows (native)

Run in PowerShell:

```powershell
iex (irm https://raw.githubusercontent.com/realicegsm/raw-photo-optimizer/generalized-camera-lens-release/install-windows.ps1)
```

Alternatively, run the corresponding file from a checkout. Choose the CLI, an agent skill, or both; the installer detects x64/ARM64, downloads the latest matching GitHub release and verifies its SHA-256. It asks before installing missing dependencies: Homebrew on macOS, apt/dnf/pacman on Debian/Ubuntu, Fedora or Arch, and WinGet on Windows. Administrator approval may be needed. If a package manager is missing, follow the prompted instructions. Linux requires glibc 2.35 or newer.

On Windows, the installer locates RawTherapee through its registered path, `PATH`, or standard installation directories. If several unregistered installations are found, select one from the displayed list.

The CLI is installed in `~/.local/share/raw-photo-optimizer` on macOS/Linux or `%LOCALAPPDATA%\raw-photo-optimizer` on Windows; the installer offers to add its launcher to your user PATH. The skill is installed once in `~/.agents/skills/raw-photo-optimizer`. The installer detects GitHub Copilot, Claude Code, OpenAI Codex, Gemini CLI, Cursor, OpenClaw and Hermes by their standard home configuration directories and displays a checkbox-style menu: enter numbers to toggle agents, then press Enter. It links the shared skill into each selected agent's `skills` directory. Custom agent homes and workspaces are not detected. Windows tries a directory junction if a symbolic link cannot be created.

When input and output paths are omitted, the program uses `Documents/Raw` and `Documents/Raw/Processed` under the current user's home directory. This is the literal `Documents` folder, not a redirected system Documents location. If only the input is specified, the output still defaults to the home directory location; provide both paths to use different locations. Create the input folder before running.

Existing installations and launchers require confirmation and are backed up; existing `templates/` files are preserved. Skill backups are kept in `.raw-photo-optimizer-backups` beside the corresponding `skills` directory, outside agent discovery. Conflicting agent skills are replaced only with confirmation and retained as backups; their templates are not automatically merged. The installed runner configures `RAWTHERAPEE_BIN` and ExifTool's PATH for that installation. Obtain DCP/LCP profiles separately as described below.

## Release archives

Download the archive for your operating system and architecture from the [releases page](https://github.com/realicegsm/raw-photo-optimizer/releases). Separate standalone builds are available for macOS, Linux and Windows on x64 and ARM64; running them does not require Python. Install RawTherapee CLI and ExifTool separately. This is a command-line program, not a graphical application.

The separate `raw-photo-optimizer-v0.3-python.zip` contains Python scripts without binaries. It requires Python 3.10+ and compatible `numpy` and `rawpy`; see the installation instructions inside that archive.

Extract the entire archive and keep its layout: executables are in `bin/<platform>/` and shared profiles in `templates/`. Do not move an executable without the other directories. Replace the example paths below with your own.

Licenses for bundled components are in `third-party-licenses/`; rawpy, LibRaw and supporting library sources are in `third-party-sources/`.

### macOS

1. Install [RawTherapee](https://rawtherapee.com/downloads/) and [ExifTool](https://exiftool.org/). With Homebrew:

   ```bash
   brew install --cask rawtherapee
   brew install exiftool
   ```

2. Extract the archive and open its directory. This example uses Apple Silicon; for Intel use `raw-photo-optimizer-v0.3-macos-x64.zip`:

   ```bash
   unzip raw-photo-optimizer-v0.3-macos-arm64.zip
   cd raw-photo-optimizer
   ```

3. Check ExifTool and configure the RawTherapee CLI path. The default is `/usr/local/bin/rawtherapee-cli`; the program does not search `PATH` for it:

   ```bash
   exiftool -ver
   command -v rawtherapee-cli
   export RAWTHERAPEE_BIN="$(command -v rawtherapee-cli)"
   "$RAWTHERAPEE_BIN" -v
   ```

   If the CLI is not found, specify its full path, for example `/Applications/RawTherapee.app/Contents/MacOS/rawtherapee-cli`. `-v` displays help and version but may return a nonzero exit code.

4. Select `bin/macos-arm64/raw-photo-optimizer` for Apple Silicon or `bin/macos-x64/raw-photo-optimizer` for Intel. Example for Apple Silicon:

   ```bash
   ./bin/macos-arm64/raw-photo-optimizer --help
   ./bin/macos-arm64/raw-photo-optimizer "/path/to/test-copy.raw" "/path/to/output" --keep --log
   ```

   The build is not notarized by Apple; macOS may warn about an unknown developer.

### Linux

1. Install RawTherapee CLI and ExifTool. For example, on Ubuntu:

   ```bash
   sudo apt update
   sudo apt install rawtherapee libimage-exiftool-perl unzip
   ```

2. Extract the TGZ archive, check dependencies, and set the CLI path. This example uses x64; for ARM64 use `raw-photo-optimizer-v0.3-linux-arm64.tgz`:

   ```bash
   tar -xzf raw-photo-optimizer-v0.3-linux-x64.tgz
   cd raw-photo-optimizer
   exiftool -ver
   command -v rawtherapee-cli
   export RAWTHERAPEE_BIN="$(command -v rawtherapee-cli)"
   "$RAWTHERAPEE_BIN" -v
   ```

   If the CLI is not found, set its full path in `RAWTHERAPEE_BIN`. Repeat `export` in each new shell.

3. Select `bin/linux-x64/raw-photo-optimizer` for x86-64 or `bin/linux-arm64/raw-photo-optimizer` for ARM64. Example for x86-64:

   ```bash
   ./bin/linux-x64/raw-photo-optimizer --help
   ./bin/linux-x64/raw-photo-optimizer "/path/to/test-copy.raw" "/path/to/output" --keep --log
   ```

   Builds use Ubuntu 22.04 and glibc 2.35; compatibility with every distribution is not guaranteed. If extraction loses the executable bit, use `chmod +x` on the selected file.

### Windows

1. Install [RawTherapee](https://rawtherapee.com/downloads/) and [ExifTool](https://exiftool.org/). Add the ExifTool directory to `PATH` and ensure its executable is named `exiftool.exe`. Install versions compatible with your system.
2. In PowerShell, extract the archive and open its directory. This example uses x64; for ARM64 use `raw-photo-optimizer-v0.3-windows-arm64.zip`:

   ```powershell
   Expand-Archive .\raw-photo-optimizer-v0.3-windows-x64.zip -DestinationPath .
   Set-Location .\raw-photo-optimizer
   Get-Command exiftool
   $env:RAWTHERAPEE_BIN = "C:\Program Files\RawTherapee\rawtherapee-cli.exe"
   & $env:RAWTHERAPEE_BIN -v
   ```

   The CLI path is an example; check your installation. The variable applies to the current PowerShell window.
3. Select `bin\windows-x64\raw-photo-optimizer.exe` for x64 or `bin\windows-arm64\raw-photo-optimizer.exe` for ARM64. Example for x64:

   ```powershell
   .\bin\windows-x64\raw-photo-optimizer.exe --help
   .\bin\windows-x64\raw-photo-optimizer.exe "C:\path\to\test-copy.raw" "C:\path\to\output" --keep --log
   ```

   The executables are not signed with a publisher certificate; Windows may display a warning.

## Profiles and result verification

`templates/PDR/` contains measurements for Sony ILCE-6100 and Canon EOS R50. For another camera, create a PDR JSON using [Camera and lens setup](camera-setup.md). DCP and LCP files are not published for licensing reasons: obtain them yourself and place them in `templates/DCP/` and `templates/LCP/`.

The supplied PDR JSON files name specific DCP files, and Canon also names an LCP. Install files with those names or edit the JSON: remove `dcp_profile` for `(embedded)` and an unavailable `preferred_lcp` for automatic matching. `lfauto` does not guarantee a correction is available. The setup guide lists profile sources and detailed steps.

Test on a **copy** of a RAW file: `--keep` writes a PP3 next to it and may overwrite an existing sidecar. Open the JPEG and check `status` and `reason` in the CSV report. The process exit code alone does not confirm that every file succeeded.

## Python source archive

The Python archive does not contain `bin/` or bundled Python dependencies. After extracting it, use Python 3.10+ and install `numpy` and `rawpy` for your OS and architecture. For macOS or Linux:

```bash
unzip raw-photo-optimizer-v0.3-python.zip
cd raw-photo-optimizer
python3 -m venv "$HOME/.venvs/raw-photo-optimizer"
source "$HOME/.venvs/raw-photo-optimizer/bin/activate"
python -m pip install -r requirements.txt
export RAWTHERAPEE_BIN="/path/to/rawtherapee-cli"
python scripts/process_raw.py "/path/to/test-copy.raw" "/path/to/output" --keep --log
```

In Windows PowerShell, extract the ZIP, enter `raw-photo-optimizer`, and use:

```powershell
py -3 -m venv "$env:USERPROFILE\.venvs\raw-photo-optimizer"
& "$env:USERPROFILE\.venvs\raw-photo-optimizer\Scripts\python.exe" -m pip install -r requirements.txt
$env:RAWTHERAPEE_BIN = "C:\Program Files\RawTherapee\rawtherapee-cli.exe"
& "$env:USERPROFILE\.venvs\raw-photo-optimizer\Scripts\python.exe" scripts/process_raw.py "C:\path\to\test-copy.raw" "C:\path\to\output" --keep --log
```

Set `RAWTHERAPEE_BIN` to your actual RawTherapee CLI path and ensure ExifTool is in `PATH`. Dependency availability depends on the OS and architecture.

## Install as an agent skill

After extraction, place the whole `raw-photo-optimizer` directory, including `SKILL.md`, `templates/`, `scripts/`, and `bin/` when using a standalone build, in a skills directory supported by your agent. For example, for a VS Code workspace use `.github/skills/raw-photo-optimizer/`. Ensure the file is directly at `.github/skills/raw-photo-optimizer/SKILL.md`, without an extra nested `raw-photo-optimizer/` directory.

Open the workspace in the agent and request the `raw-photo-optimizer` skill, providing an input RAW or directory and a separate output directory. The agent needs access to ExifTool, RawTherapee, `RAWTHERAPEE_BIN`, and either the appropriate executable in `bin/` or Python with the installed dependencies. If the agent runs in a container or remotely, dependencies and the matching build or Python environment must be available there. Skill locations and activation vary by agent; consult its documentation.

## Development from source

For the current development branch instead of the archive:

```bash
git clone --branch generalized-camera-lens-release https://github.com/realicegsm/raw-photo-optimizer.git
cd raw-photo-optimizer
python3 -m venv "$HOME/.venvs/raw-photo-optimizer"
source "$HOME/.venvs/raw-photo-optimizer/bin/activate"
python -m pip install numpy rawpy
python scripts/process_raw.py "/path/to/test-copy.raw" "/path/to/output" --keep --log
```

Source execution requires Python 3.10+ and compatible dependency versions. RawTherapee, ExifTool and profile setup are the same; in PowerShell create and activate the environment using `py -3 -m venv .venv` and `.\.venv\Scripts\Activate.ps1`. See also [Troubleshooting](troubleshooting.md).
