$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest
$script:RawTherapeeSelectedPath = $null

if ($env:OS -ne 'Windows_NT') {
    throw 'This installer is for Windows.'
}

function Confirm-Action([string] $Message) {
    while ($true) {
        switch ((Read-Host "$Message [y/n]").Trim().ToLowerInvariant()) {
            { $_ -in 'y', 'yes' } { return $true }
            { $_ -in 'n', 'no' } { return $false }
            default { Write-Host 'Enter y or n.' }
        }
    }
}

function Find-Executable([string] $Name, [string[]] $Paths) {
    $command = Get-Command $Name -CommandType Application -ErrorAction SilentlyContinue
    if ($command) { return $command.Source }
    foreach ($path in $Paths) {
        if ($path -and (Test-Path -LiteralPath $path -PathType Leaf)) { return $path }
    }
    return $null
}

function Get-RawTherapeeRegisteredPaths {
    foreach ($hive in @([Microsoft.Win32.RegistryHive]::CurrentUser, [Microsoft.Win32.RegistryHive]::LocalMachine)) {
        foreach ($view in @([Microsoft.Win32.RegistryView]::Registry64, [Microsoft.Win32.RegistryView]::Registry32)) {
            $base = [Microsoft.Win32.RegistryKey]::OpenBaseKey($hive, $view)
            $key = $null
            try {
                $key = $base.OpenSubKey('SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\rawtherapee-cli.exe')
                if ($key) {
                    $value = $key.GetValue('')
                    if ($value -is [string] -and $value.Trim()) {
                        [Environment]::ExpandEnvironmentVariables($value.Trim().Trim('"'))
                    }
                }
            } finally {
                if ($key) { $key.Dispose() }
                $base.Dispose()
            }
        }
    }
}

function Find-RawTherapee {
    if ($env:RAWTHERAPEE_BIN) {
        if (-not (Test-Path -LiteralPath $env:RAWTHERAPEE_BIN -PathType Leaf)) {
            throw "RAWTHERAPEE_BIN does not exist: $env:RAWTHERAPEE_BIN"
        }
        return $env:RAWTHERAPEE_BIN
    }
    if ($script:RawTherapeeSelectedPath -and (Test-Path -LiteralPath $script:RawTherapeeSelectedPath -PathType Leaf)) {
        return $script:RawTherapeeSelectedPath
    }
    foreach ($path in @(Get-RawTherapeeRegisteredPaths)) {
        if (Test-Path -LiteralPath $path -PathType Leaf) { return $path }
    }
    $command = Get-Command 'rawtherapee-cli.exe' -CommandType Application -ErrorAction SilentlyContinue
    if ($command) { return $command.Source }

    $paths = @{}
    foreach ($root in @($env:ProgramFiles, $env:ProgramW6432, ${env:ProgramFiles(x86)}, (Join-Path $env:LOCALAPPDATA 'Programs'))) {
        if (-not $root) { continue }
        $directory = Join-Path $root 'RawTherapee'
        if (-not (Test-Path -LiteralPath $directory -PathType Container)) { continue }
        $candidates = @((Join-Path $directory 'rawtherapee-cli.exe'))
        foreach ($version in @(Get-ChildItem -LiteralPath $directory -Directory -ErrorAction Stop)) {
            $candidates += Join-Path $version.FullName 'rawtherapee-cli.exe'
        }
        foreach ($candidate in $candidates) {
            if (Test-Path -LiteralPath $candidate -PathType Leaf) {
                $path = (Resolve-Path -LiteralPath $candidate).Path
                $paths[$path] = $true
            }
        }
    }
    $found = @($paths.Keys | Sort-Object)
    if ($found.Count -eq 1) { return $found[0] }
    if ($found.Count -gt 1) {
        Write-Host 'Multiple RawTherapee installations found:'
        for ($i = 0; $i -lt $found.Count; $i++) {
            Write-Host "  $($i + 1)) $($found[$i])"
        }
        do {
            $choice = Read-Host "Choose RawTherapee [1-$($found.Count)]"
            $number = 0
        } until ([int]::TryParse($choice, [ref]$number) -and $number -ge 1 -and $number -le $found.Count)
        $script:RawTherapeeSelectedPath = $found[$number - 1]
        return $script:RawTherapeeSelectedPath
    }
    return $null
}

function Find-ExifTool {
    $paths = @((Join-Path $env:LOCALAPPDATA 'Programs\ExifTool\exiftool.exe'))
    foreach ($root in @($env:ProgramFiles, ${env:ProgramFiles(x86)})) {
        if ($root) { $paths += Join-Path $root 'ExifTool\exiftool.exe' }
    }
    return Find-Executable 'exiftool.exe' $paths
}

function Find-WinGet {
    return Find-Executable 'winget.exe' @(
        (Join-Path $env:LOCALAPPDATA 'Microsoft\WindowsApps\winget.exe')
    )
}

function Install-Dependencies {
    $raw = Find-RawTherapee
    $exif = Find-ExifTool
    if ($raw -and $exif) { return }
    $winget = Find-WinGet
    if (-not $winget) {
        if (-not (Confirm-Action 'WinGet is missing. Open Microsoft App Installer in Microsoft Store?')) {
            throw 'Install WinGet and rerun this script.'
        }
        Start-Process 'ms-windows-store://pdp/?productid=9NBLGGH4NNS1'
        [void](Read-Host 'Install or update App Installer, then press Enter to retry')
        $winget = Find-WinGet
        if (-not $winget) { throw 'WinGet is still unavailable; install App Installer and rerun.' }
    }
    $packages = @()
    if (-not $raw) { $packages += 'RawTherapee.RawTherapee' }
    if (-not $exif) { $packages += 'OliverBetz.ExifTool' }
    if (-not (Confirm-Action "Install $($packages -join ', ') using WinGet? Administrator approval may be required")) {
        throw 'Dependency installation cancelled.'
    }
    foreach ($package in $packages) {
        & $winget install --id $package --exact --silent --accept-package-agreements --accept-source-agreements
        if ($LASTEXITCODE -ne 0) { throw "WinGet failed to install $package (exit $LASTEXITCODE)." }
    }
    $env:Path = @(
        $env:Path,
        [Environment]::GetEnvironmentVariable('Path', 'User'),
        [Environment]::GetEnvironmentVariable('Path', 'Machine')
    ) -join ';'
}

function Get-RequiredExecutable([string] $Name, [string] $Path) {
    if (-not $Path) {
        $Path = Read-Host "Enter the full path to $Name"
    }
    if (-not (Test-Path -LiteralPath $Path -PathType Leaf)) {
        throw "$Name executable not found: $Path"
    }
    return (Resolve-Path -LiteralPath $Path).Path
}

function Get-WindowsPlatform {
    if (-not ('RawPhotoOptimizerInstaller.NativeSystemInfo' -as [type])) {
        Add-Type -TypeDefinition @'
using System;
using System.ComponentModel;
using System.Runtime.InteropServices;

namespace RawPhotoOptimizerInstaller {
    public static class NativeSystemInfo {
        [StructLayout(LayoutKind.Sequential)]
        private struct SystemInfo {
            public ushort ProcessorArchitecture;
            public ushort Reserved;
            public uint PageSize;
            public IntPtr MinimumApplicationAddress;
            public IntPtr MaximumApplicationAddress;
            public IntPtr ActiveProcessorMask;
            public uint NumberOfProcessors;
            public uint ProcessorType;
            public uint AllocationGranularity;
            public ushort ProcessorLevel;
            public ushort ProcessorRevision;
        }

        [DllImport("kernel32.dll")]
        private static extern void GetNativeSystemInfo(out SystemInfo info);

        [DllImport("kernel32.dll")]
        private static extern IntPtr GetCurrentProcess();

        [DllImport("kernel32.dll", SetLastError = true)]
        [return: MarshalAs(UnmanagedType.Bool)]
        private static extern bool IsWow64Process2(IntPtr process, out ushort processMachine, out ushort nativeMachine);

        public static ushort GetArchitecture() {
            try {
                ushort processMachine, nativeMachine;
                if (!IsWow64Process2(GetCurrentProcess(), out processMachine, out nativeMachine))
                    throw new Win32Exception(Marshal.GetLastWin32Error());
                return nativeMachine;
            } catch (EntryPointNotFoundException) {
                SystemInfo info;
                GetNativeSystemInfo(out info);
                if (info.ProcessorArchitecture == 9) return 0x8664;
                if (info.ProcessorArchitecture == 12) return 0xAA64;
                return 0;
            }
        }
    }
}
'@
    }
    $architecture = [RawPhotoOptimizerInstaller.NativeSystemInfo]::GetArchitecture()
    switch ($architecture) {
        0x8664 { return 'windows-x64' }
        0xAA64 { return 'windows-arm64' }
        default { throw "Unsupported Windows architecture: $architecture." }
    }
}

function Select-Agents {
    $agents = @(
        @{ Name = 'GitHub Copilot'; Directory = '.copilot' }
        @{ Name = 'Claude Code'; Directory = '.claude' }
        @{ Name = 'OpenAI Codex'; Directory = '.codex' }
        @{ Name = 'Gemini CLI'; Directory = '.gemini' }
        @{ Name = 'Cursor'; Directory = '.cursor' }
        @{ Name = 'OpenClaw'; Directory = '.openclaw' }
        @{ Name = 'Hermes'; Directory = '.hermes' }
    )
    $detected = @($agents | Where-Object { Test-Path -LiteralPath (Join-Path $HOME $_.Directory) -PathType Container })
    if ($detected.Count -eq 0) {
        Write-Host 'No agent configuration directories detected; the shared skill will still be installed.'
        return @()
    }
    $selected = @{}
    while ($true) {
        Write-Host "`nSelect agents (enter a number to toggle, Enter to continue):"
        for ($i = 0; $i -lt $detected.Count; $i++) {
            $mark = if ($selected.ContainsKey($i)) { 'x' } else { ' ' }
            Write-Host "  $($i + 1)) [$mark] $($detected[$i].Name)"
        }
        $answer = Read-Host 'Selection'
        if (-not $answer) { break }
        if ($answer -notmatch '^[1-7]$' -or [int]$answer -gt $detected.Count) {
            Write-Host 'Enter a displayed number or press Enter.'
            continue
        }
        $index = [int]$answer - 1
        if ($selected.ContainsKey($index)) { $selected.Remove($index) }
        else { $selected[$index] = $true }
    }
    for ($i = 0; $i -lt $detected.Count; $i++) {
        if ($selected.ContainsKey($i)) { $detected[$i] }
    }
}

function Link-Agents([object[]] $Agents, [string] $Destination) {
    foreach ($agent in $Agents) {
        $root = Join-Path (Join-Path $HOME $agent.Directory) 'skills'
        New-Item -ItemType Directory -Force -Path $root | Out-Null
        $root = (Resolve-Path -LiteralPath $root).Path
        if ($root.TrimEnd('\') -ieq (Split-Path -Parent $Destination).TrimEnd('\')) {
            Write-Host "$($agent.Name) already uses the shared skills directory."
            continue
        }
        $link = Join-Path $root 'raw-photo-optimizer'
        $existing = Get-Item -LiteralPath $link -Force -ErrorAction SilentlyContinue
        if ($existing -and ($existing.Attributes -band [IO.FileAttributes]::ReparsePoint) -and
            [string]$existing.Target -ieq $Destination) {
            Write-Host "Already linked: $link"
            continue
        }
        $backup = $null
        if ($existing) {
            if (-not (Confirm-Action "Replace $link with a link? A backup will be retained")) {
                Write-Host "Skipped: $link"
                continue
            }
            $backupParent = Join-Path (Split-Path -Parent $root) '.raw-photo-optimizer-backups'
            New-Item -ItemType Directory -Force -Path $backupParent | Out-Null
            $backup = Join-Path $backupParent "raw-photo-optimizer.backup-$(Get-Date -Format yyyyMMddHHmmss)-$PID"
            if (Get-Item -LiteralPath $backup -Force -ErrorAction SilentlyContinue) { throw "Backup already exists: $backup" }
            Move-Item -LiteralPath $link -Destination $backup
        }
        try {
            try {
                New-Item -ItemType SymbolicLink -Path $link -Target $Destination -ErrorAction Stop | Out-Null
            } catch {
                Write-Warning "Symbolic link failed for $link; trying a junction: $_"
                New-Item -ItemType Junction -Path $link -Target $Destination -ErrorAction Stop | Out-Null
            }
        } catch {
            if ($backup -and -not (Get-Item -LiteralPath $link -Force -ErrorAction SilentlyContinue)) {
                try { Move-Item -LiteralPath $backup -Destination $link }
                catch { Write-Warning "Restore the backup manually: $backup" }
            }
            throw
        }
        if ($backup) { Write-Host "Previous skill saved at $backup" }
        Write-Host "Linked $($agent.Name): $link"
    }
}

function Install-Bundle([string] $Source, [string] $Destination, [string] $Platform, [string] $Raw, [string] $Exif, [string] $BackupParent = '') {
    $parent = Split-Path -Parent $Destination
    if (-not $BackupParent) { $BackupParent = $parent }
    New-Item -ItemType Directory -Force -Path $parent | Out-Null
    if (Test-Path -LiteralPath $Destination) {
        $existing = Get-Item -LiteralPath $Destination -Force
        if (-not $existing.PSIsContainer -or ($existing.Attributes -band [IO.FileAttributes]::ReparsePoint)) {
            throw "Refusing to replace non-directory or reparse point: $Destination"
        }
        if (-not (Confirm-Action "Update $Destination? Existing templates will be preserved and a backup retained")) {
            throw 'Installation cancelled; existing files were not changed.'
        }
    }
    $stage = Join-Path $parent ('.raw-photo-stage-' + [guid]::NewGuid().ToString('N'))
    $backup = $null
    try {
        New-Item -ItemType Directory -Path $stage | Out-Null
        Get-ChildItem -LiteralPath $Source -Force | ForEach-Object {
            Copy-Item -LiteralPath $_.FullName -Destination $stage -Recurse -Force
        }
        $oldTemplates = Join-Path $Destination 'templates'
        if (Test-Path -LiteralPath $oldTemplates -PathType Container) {
            Get-ChildItem -LiteralPath $oldTemplates -Force | ForEach-Object {
                Copy-Item -LiteralPath $_.FullName -Destination (Join-Path $stage 'templates') -Recurse -Force
            }
        }
        @{
            platform = $Platform
            rawtherapee = $Raw
            exifDirectory = Split-Path -Parent $Exif
        } | ConvertTo-Json | Set-Content -LiteralPath (Join-Path $stage 'installer-config.json') -Encoding UTF8
        @'
$ErrorActionPreference = 'Stop'
$config = Get-Content -LiteralPath (Join-Path $PSScriptRoot 'installer-config.json') -Raw | ConvertFrom-Json
if ($config.platform -notin @('windows-arm64', 'windows-x64')) { throw 'Invalid installed platform.' }
$env:RAWTHERAPEE_BIN = $config.rawtherapee
$env:Path = $config.exifDirectory + ';' + $env:Path
$executable = Join-Path $PSScriptRoot "bin\$($config.platform)\raw-photo-optimizer.exe"
& $executable @args
exit $LASTEXITCODE
'@ | Set-Content -LiteralPath (Join-Path $stage 'run.ps1') -Encoding UTF8
        @'

## Installed runner
For this installation, run `.\run.ps1` from the skill root instead of invoking a binary directly. The runner configures the RawTherapee and ExifTool paths.
'@ | Add-Content -LiteralPath (Join-Path $stage 'SKILL.md') -Encoding UTF8
        if (Test-Path -LiteralPath $Destination) {
            New-Item -ItemType Directory -Force -Path $BackupParent | Out-Null
            $backup = Join-Path $BackupParent "raw-photo-optimizer.backup-$(Get-Date -Format yyyyMMddHHmmss)-$PID"
            if (Test-Path -LiteralPath $backup) { throw "Backup already exists: $backup" }
            Move-Item -LiteralPath $Destination -Destination $backup
        }
        Move-Item -LiteralPath $stage -Destination $Destination
        if ($backup) { Write-Host "Previous installation saved at $backup" }
        Write-Host "Installed: $Destination"
    } catch {
        if ($backup -and (Test-Path -LiteralPath $backup) -and -not (Test-Path -LiteralPath $Destination)) {
            try { Move-Item -LiteralPath $backup -Destination $Destination }
            catch { Write-Warning "Restore the backup manually: $backup" }
        }
        throw
    } finally {
        if (Test-Path -LiteralPath $stage) { Remove-Item -LiteralPath $stage -Recurse -Force }
    }
}

function Install-Launcher {
    $directory = Join-Path $env:LOCALAPPDATA 'Programs\raw-photo-optimizer-launcher'
    New-Item -ItemType Directory -Force -Path $directory | Out-Null
    $launcher = Join-Path $directory 'raw-photo-optimizer.cmd'
    if (Test-Path -LiteralPath $launcher) {
        $existing = Get-Item -LiteralPath $launcher -Force
        if ($existing.PSIsContainer -or ($existing.Attributes -band [IO.FileAttributes]::ReparsePoint)) {
            throw "Refusing to replace non-file or reparse-point launcher: $launcher"
        }
        if (-not (Confirm-Action "Replace the existing launcher $launcher?")) { throw 'Launcher installation cancelled.' }
        $backup = "$launcher.backup-$(Get-Date -Format yyyyMMddHHmmss)-$PID"
        if (Test-Path -LiteralPath $backup) { throw "Launcher backup already exists: $backup" }
        Move-Item -LiteralPath $launcher -Destination $backup
        Write-Host "Previous launcher saved at $backup"
    }
    @'
@echo off
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%LOCALAPPDATA%\raw-photo-optimizer\run.ps1" %*
'@ | Set-Content -LiteralPath $launcher -Encoding ASCII
    $userPath = [Environment]::GetEnvironmentVariable('Path', 'User')
    if (-not $userPath) { $userPath = '' }
    if (@($env:Path -split ';') -notcontains $directory) {
        if (Confirm-Action "Add $directory to your user PATH?") {
            if (@($userPath -split ';') -notcontains $directory) {
                [Environment]::SetEnvironmentVariable('Path', (($userPath.TrimEnd(';') + ';' + $directory).TrimStart(';')), 'User')
            }
            Write-Host 'Open a new terminal for the updated PATH.'
        }
    }
    Write-Host "Command: $launcher"
}

Write-Host 'Install: 1) command-line tool  2) agent skill  3) both'
do { $choice = Read-Host 'Choice [1/2/3]' } until ($choice -in @('1', '2', '3'))
$installCli = $choice -in @('1', '3')
$installSkill = $choice -in @('2', '3')
$cliDestination = Join-Path $env:LOCALAPPDATA 'raw-photo-optimizer'
if ($installSkill) {
    $skillParent = Join-Path $HOME '.agents\skills'
    $selectedAgents = @(Select-Agents)
    $skillDestination = Join-Path $skillParent 'raw-photo-optimizer'
    if ([IO.Path]::GetFullPath($skillDestination).TrimEnd('\') -ieq [IO.Path]::GetFullPath($cliDestination).TrimEnd('\')) {
        throw 'Skill and CLI destinations must differ.'
    }
}

$platform = Get-WindowsPlatform
Install-Dependencies
$raw = Find-RawTherapee
if (-not $raw) {
    throw 'RawTherapee CLI could not be located. Check that the WinGet installation completed successfully and rerun the installer.'
}
$raw = (Resolve-Path -LiteralPath $raw).Path
$exif = Get-RequiredExecutable 'ExifTool' (Find-ExifTool)
& $exif -ver | Out-Null
if ($LASTEXITCODE -ne 0) { throw 'ExifTool failed to start.' }

$temp = Join-Path ([IO.Path]::GetTempPath()) ('raw-photo-installer-' + [guid]::NewGuid().ToString('N'))
try {
    New-Item -ItemType Directory -Path $temp | Out-Null
    [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
    $release = Invoke-RestMethod -Uri 'https://api.github.com/repos/realicegsm/raw-photo-optimizer/releases/latest' -Headers @{ Accept = 'application/vnd.github+json' }
    if ($release.tag_name -notmatch '^[A-Za-z0-9][A-Za-z0-9._-]*$') { throw 'Invalid release tag.' }
    $assetName = "raw-photo-optimizer-$($release.tag_name)-$platform.zip"
    $assets = @($release.assets | Where-Object { $_.name -ceq $assetName -and $_.state -eq 'uploaded' })
    if ($assets.Count -ne 1) { throw "Release asset is missing or ambiguous: $assetName" }
    $asset = $assets[0]
    if ($asset.digest -cnotmatch '^sha256:[0-9a-f]{64}$') { throw 'Release SHA-256 is missing or invalid.' }
    if (-not $asset.browser_download_url.StartsWith('https://github.com/realicegsm/raw-photo-optimizer/releases/download/', [StringComparison]::Ordinal)) {
        throw 'Unexpected release download URL.'
    }
    $archive = Join-Path $temp $assetName
    Write-Host "Downloading $assetName from $($release.tag_name)"
    $ProgressPreference = 'SilentlyContinue'
    Invoke-WebRequest -Uri $asset.browser_download_url -OutFile $archive -UseBasicParsing
    if ((Get-FileHash -LiteralPath $archive -Algorithm SHA256).Hash.ToLowerInvariant() -cne $asset.digest.Substring(7)) {
        throw 'Release SHA-256 mismatch.'
    }
    Add-Type -AssemblyName System.IO.Compression.FileSystem
    $zip = [IO.Compression.ZipFile]::OpenRead($archive)
    try {
        foreach ($entry in $zip.Entries) {
            $name = $entry.FullName
            if ($name.Contains('\') -or ($name -ne 'raw-photo-optimizer' -and -not $name.StartsWith('raw-photo-optimizer/', [StringComparison]::Ordinal)) -or @($name -split '/') -contains '..') {
                throw "Unexpected archive path: $name"
            }
            if ((($entry.ExternalAttributes -shr 16) -band 0xF000) -eq 0xA000) {
                throw "ZIP symbolic links are not supported on Windows: $name"
            }
        }
    } finally { $zip.Dispose() }
    Expand-Archive -LiteralPath $archive -DestinationPath $temp
    $source = Join-Path $temp 'raw-photo-optimizer'
    $binary = Join-Path $source "bin\$platform\raw-photo-optimizer.exe"
    if (-not (Test-Path -LiteralPath $binary -PathType Leaf) -or
        -not (Test-Path -LiteralPath (Join-Path $source 'SKILL.md') -PathType Leaf) -or
        -not (Test-Path -LiteralPath (Join-Path $source 'templates\PDR') -PathType Container)) {
        throw 'The downloaded release is incomplete.'
    }
    & $binary --help | Out-Null
    if ($LASTEXITCODE -ne 0) { throw 'The downloaded executable failed to start.' }
    if ($installCli) {
        Install-Bundle $source $cliDestination $platform $raw $exif
        Install-Launcher
    }
    if ($installSkill) {
        $skillBackupParent = Join-Path (Split-Path -Parent $skillParent) '.raw-photo-optimizer-backups'
        Install-Bundle $source $skillDestination $platform $raw $exif $skillBackupParent
        Write-Host "Agent skill: $skillDestination"
        Link-Agents $selectedAgents $skillDestination
    }
    Write-Host 'DCP/LCP profiles are not included. Configure your camera and lenses using docs/camera-setup.md.'
} finally {
    if (Test-Path -LiteralPath $temp) { Remove-Item -LiteralPath $temp -Recurse -Force }
}
