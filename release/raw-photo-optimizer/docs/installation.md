# Installation and first run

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

## Install as an agent skill

After extraction, place the whole `raw-photo-optimizer` directory, including `SKILL.md`, `bin/`, `templates/`, and `scripts/`, in a skills directory supported by your agent. For example, for a VS Code workspace use `.github/skills/raw-photo-optimizer/`. Ensure the file is directly at `.github/skills/raw-photo-optimizer/SKILL.md`, without an extra nested `raw-photo-optimizer/` directory.

Open the workspace in the agent and request the `raw-photo-optimizer` skill, providing an input RAW or directory and a separate output directory. The agent needs access to ExifTool, RawTherapee, `RAWTHERAPEE_BIN`, and permission to execute the appropriate file in `bin/`. If the agent runs in a container or remotely, dependencies and the matching build must be available there. Skill locations and activation vary by agent; consult its documentation.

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
