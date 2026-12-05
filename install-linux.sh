#!/usr/bin/env bash
set -euo pipefail

die() {
    printf 'Error: %s\n' "$*" >&2
    exit 1
}

confirm() {
    local answer
    while true; do
        read -r -p "$1 [y/n]: " answer <&3 || die "Input cancelled"
        case "$answer" in
            y|Y|yes|YES) return 0 ;;
            n|N|no|NO) return 1 ;;
            *) printf 'Enter y or n.\n' ;;
        esac
    done
}

choose_installation() {
    local choice
    printf 'Install: 1) command-line tool  2) agent skill  3) both\n'
    while true; do
        read -r -p 'Choice [1/2/3]: ' choice <&3 || die "Input cancelled"
        case "$choice" in
            1) install_cli=1; install_skill=0; break ;;
            2) install_cli=0; install_skill=1; break ;;
            3) install_cli=1; install_skill=1; break ;;
            *) printf 'Enter 1, 2 or 3.\n' ;;
        esac
    done
}

choose_agents() {
    local name dir index answer mark
    agent_names=() agent_roots=() agent_selected=()
    agent_count=0
    while IFS='|' read -r name dir; do
        if [ -d "$HOME/$dir" ]; then
            agent_names[agent_count]=$name
            agent_roots[agent_count]="$HOME/$dir/skills"
            agent_selected[agent_count]=0
            agent_count=$((agent_count + 1))
        fi
    done <<'AGENTS'
GitHub Copilot|.copilot
Claude Code|.claude
OpenAI Codex|.codex
Gemini CLI|.gemini
Cursor|.cursor
OpenClaw|.openclaw
Hermes|.hermes
AGENTS
    if [ "$agent_count" -eq 0 ]; then
        printf 'No agent configuration directories detected; the shared skill will still be installed.\n'
        return
    fi
    while true; do
        printf '\nSelect agents (enter a number to toggle, Enter to continue):\n'
        index=0
        while [ "$index" -lt "$agent_count" ]; do
            if [ "${agent_selected[index]}" -eq 1 ]; then mark=x; else mark=' '; fi
            printf '  %s) [%s] %s\n' "$((index + 1))" "$mark" "${agent_names[index]}"
            index=$((index + 1))
        done
        read -r -p 'Selection: ' answer <&3 || die "Input cancelled"
        [ -n "$answer" ] || break
        case "$answer" in
            [1-7]) index=$((answer - 1)) ;;
            *) printf 'Enter a displayed number or press Enter.\n'; continue ;;
        esac
        if [ "$index" -lt "$agent_count" ]; then
            agent_selected[index]=$((1 - agent_selected[index]))
        else
            printf 'Enter a displayed number or press Enter.\n'
        fi
    done
}

link_selected_agents() {
    local index=0 root link backup backup_parent
    while [ "$index" -lt "$agent_count" ]; do
        if [ "${agent_selected[index]}" -eq 1 ]; then
            root=${agent_roots[index]}
            mkdir -p "$root" || die "Cannot create agent skills directory: $root"
            root=$(CDPATH= cd -- "$root" && pwd -P)
            if [ "$root" = "$skill_parent" ]; then
                printf '%s already uses the shared skills directory.\n' "${agent_names[index]}"
                index=$((index + 1))
                continue
            fi
            link="$root/raw-photo-optimizer"
            if [ -L "$link" ] && [ "$(readlink "$link")" = "$skill_destination" ]; then
                printf 'Already linked: %s\n' "$link"
                index=$((index + 1))
                continue
            fi
            backup=''
            if [ -e "$link" ] || [ -L "$link" ]; then
                if ! confirm "Replace $link with a link? A backup will be retained"; then
                    printf 'Skipped: %s\n' "$link"
                    index=$((index + 1))
                    continue
                fi
                backup_parent="$(dirname "$root")/.raw-photo-optimizer-backups"
                mkdir -p "$backup_parent" || die "Cannot create backup directory: $backup_parent"
                backup="$backup_parent/raw-photo-optimizer.backup-$(date +%Y%m%d%H%M%S)-$$"
                [ ! -e "$backup" ] && [ ! -L "$backup" ] || die "Backup already exists: $backup"
                mv "$link" "$backup" || die "Cannot back up $link"
            fi
            if ! ln -s "$skill_destination" "$link"; then
                if [ -n "$backup" ]; then
                    mv "$backup" "$link" || die "Link creation failed; restore backup manually: $backup"
                fi
                die "Cannot create agent link: $link"
            fi
            [ -z "$backup" ] || printf 'Previous skill saved at %s\n' "$backup"
            printf 'Linked %s: %s\n' "${agent_names[index]}" "$link"
        fi
        index=$((index + 1))
    done
}

resolve_arch() {
    case "$(uname -m)" in
        x86_64|amd64) arch=x64 ;;
        arm64|aarch64) arch=arm64 ;;
        *) die "Unsupported architecture: $(uname -m)" ;;
    esac
}

find_rawtherapee() {
    rawtherapee=''
    if [ -n "${RAWTHERAPEE_BIN:-}" ]; then
        [ -x "$RAWTHERAPEE_BIN" ] || die "RAWTHERAPEE_BIN is not executable: $RAWTHERAPEE_BIN"
        rawtherapee=$RAWTHERAPEE_BIN
    elif command -v rawtherapee-cli >/dev/null 2>&1; then
        rawtherapee=$(command -v rawtherapee-cli)
    elif [ -x /Applications/RawTherapee.app/Contents/MacOS/rawtherapee-cli ]; then
        rawtherapee=/Applications/RawTherapee.app/Contents/MacOS/rawtherapee-cli
    fi
}

download_release() {
    local metadata tag asset_name asset_url digest actual entries
    metadata="$work_dir/release.json"
    curl --fail --silent --show-error --location --proto '=https' --proto-redir '=https' \
        -H 'Accept: application/vnd.github+json' \
        'https://api.github.com/repos/realicegsm/raw-photo-optimizer/releases/latest' \
        -o "$metadata" || die "Could not retrieve the latest GitHub release"
    tag=$(jq -er '.tag_name | select(type == "string")' "$metadata") || die "Release tag is missing"
    [[ "$tag" =~ ^[A-Za-z0-9][A-Za-z0-9._-]*$ ]] || die "Invalid release tag"
    asset_name="raw-photo-optimizer-${tag}-${platform}.${archive_extension}"
    asset_url=$(jq -er --arg name "$asset_name" \
        '[.assets[] | select(.name == $name and .state == "uploaded")] | if length == 1 then .[0].browser_download_url else error("expected one uploaded asset") end' \
        "$metadata") || die "Release asset is missing or ambiguous: $asset_name"
    digest=$(jq -er --arg name "$asset_name" \
        '[.assets[] | select(.name == $name and .state == "uploaded")] | if length == 1 then .[0].digest else error("expected one uploaded asset") end' \
        "$metadata") || die "Release SHA-256 is missing: $asset_name"
    [[ "$digest" =~ ^sha256:[0-9a-f]{64}$ ]] || die "Invalid release SHA-256"
    case "$asset_url" in
        https://github.com/realicegsm/raw-photo-optimizer/releases/download/*) ;;
        *) die "Unexpected release download URL" ;;
    esac
    printf 'Downloading %s from %s\n' "$asset_name" "$tag"
    curl --fail --silent --show-error --location --proto '=https' --proto-redir '=https' \
        "$asset_url" -o "$work_dir/$asset_name" || die "Release download failed"
    if [ "$platform_os" = macos ]; then
        actual=$(shasum -a 256 "$work_dir/$asset_name") || die "SHA-256 calculation failed"
    else
        actual=$(sha256sum "$work_dir/$asset_name") || die "SHA-256 calculation failed"
    fi
    actual=${actual%% *}
    [ "$actual" = "${digest#sha256:}" ] || die "Release SHA-256 mismatch"

    entries="$work_dir/entries.txt"
    if [ "$archive_extension" = tgz ]; then
        tar -tzf "$work_dir/$asset_name" >"$entries" || die "Invalid TGZ archive"
    else
        unzip -Z1 "$work_dir/$asset_name" >"$entries" || die "Invalid ZIP archive"
    fi
    awk '
        $0 !~ /^raw-photo-optimizer(\/|$)/ || $0 ~ /(^|\/)\.\.(\/|$)/ { bad = 1 }
        END { exit bad }
    ' "$entries" || die "Archive contains an unexpected path"
    if [ "$archive_extension" = tgz ]; then
        tar -xzf "$work_dir/$asset_name" -C "$work_dir" || die "TGZ extraction failed"
    else
        unzip -q "$work_dir/$asset_name" -d "$work_dir" || die "ZIP extraction failed"
    fi
    [ -x "$work_dir/raw-photo-optimizer/bin/$platform/raw-photo-optimizer" ] \
        || die "The extracted executable is missing or not executable"
    [ -f "$work_dir/raw-photo-optimizer/SKILL.md" ] || die "The extracted skill is missing"
    [ -d "$work_dir/raw-photo-optimizer/templates/PDR" ] || die "Camera templates are missing"
    "$work_dir/raw-photo-optimizer/bin/$platform/raw-photo-optimizer" --help >/dev/null \
        || die "The downloaded executable failed to start"
}

install_bundle() {
    local destination=$1 parent stage backup backup_parent
    parent=$(dirname "$destination")
    backup_parent=${2:-"$parent"}
    mkdir -p "$parent" || die "Cannot create $parent"
    [ ! -L "$destination" ] || die "Refusing to replace symbolic link: $destination"
    if [ -e "$destination" ]; then
        [ -d "$destination" ] || die "Installation path is not a directory: $destination"
        if ! confirm "Update $destination? Existing templates will be preserved and a backup retained"; then
            die "Installation cancelled; existing files were not changed"
        fi
    fi
    stage=$(mktemp -d "$parent/.raw-photo-stage.XXXXXX") || die "Cannot create staging directory"
    current_stage=$stage
    cp -R "$work_dir/raw-photo-optimizer/." "$stage/" || die "Cannot stage release"
    if [ -d "$destination/templates" ]; then
        cp -R "$destination/templates/." "$stage/templates/" || die "Cannot preserve existing templates"
    fi
    printf '%s\n' "$platform" >"$stage/.installed-platform"
    printf '%s\n' "$rawtherapee" >"$stage/.rawtherapee-path"
    printf '%s\n' "$(dirname "$exiftool")" >"$stage/.exiftool-directory"
    cat >"$stage/run.sh" <<'RUNNER'
#!/usr/bin/env bash
set -euo pipefail
root=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd -P)
platform=$(cat "$root/.installed-platform")
case "$platform" in macos-arm64|macos-x64|linux-arm64|linux-x64) ;; *) echo "Invalid installed platform" >&2; exit 1 ;; esac
export RAWTHERAPEE_BIN
RAWTHERAPEE_BIN=$(cat "$root/.rawtherapee-path")
PATH="$(cat "$root/.exiftool-directory"):$PATH"
export PATH
exec "$root/bin/$platform/raw-photo-optimizer" "$@"
RUNNER
    chmod +x "$stage/run.sh"
    cat >>"$stage/SKILL.md" <<'SKILL'

## Installed runner
For this installation, run `./run.sh` from the skill root instead of invoking a binary directly. The runner configures the RawTherapee and ExifTool paths.
SKILL
    backup=''
    if [ -e "$destination" ]; then
        mkdir -p "$backup_parent" || die "Cannot create backup directory: $backup_parent"
        backup="$backup_parent/raw-photo-optimizer.backup-$(date +%Y%m%d%H%M%S)-$$"
        [ ! -e "$backup" ] && [ ! -L "$backup" ] || die "Backup already exists: $backup"
        mv "$destination" "$backup" || die "Cannot back up $destination"
    fi
    if ! mv "$stage" "$destination"; then
        if [ -n "$backup" ]; then
            mv "$backup" "$destination" || die "Installation failed; restore backup manually: $backup"
        fi
        die "Cannot install to $destination"
    fi
    current_stage=''
    [ -z "$backup" ] || printf 'Previous installation saved at %s\n' "$backup"
    printf 'Installed: %s\n' "$destination"
}

install_launcher() {
    local launcher="$HOME/.local/bin/raw-photo-optimizer" rc backup
    mkdir -p "$(dirname "$launcher")" || die "Cannot create launcher directory"
    [ ! -L "$launcher" ] || die "Refusing to replace symbolic-link launcher: $launcher"
    if [ -e "$launcher" ]; then
        [ -f "$launcher" ] || die "Launcher path is not a regular file: $launcher"
        confirm "Replace the existing launcher $launcher? A backup will be retained" \
            || die "Launcher installation cancelled"
        backup="$launcher.backup-$(date +%Y%m%d%H%M%S)-$$"
        [ ! -e "$backup" ] || die "Launcher backup already exists: $backup"
        mv "$launcher" "$backup" || die "Cannot back up launcher"
        printf 'Previous launcher saved at %s\n' "$backup"
    fi
    cat >"$launcher" <<'LAUNCHER'
#!/usr/bin/env bash
exec "$HOME/.local/share/raw-photo-optimizer/run.sh" "$@"
LAUNCHER
    chmod +x "$launcher"
    case ":$PATH:" in
        *":$HOME/.local/bin:"*) ;;
        *)
            printf '%s is not in PATH.\n' "$HOME/.local/bin"
            if confirm 'Add it to your shell startup file?'; then
                case "${SHELL##*/}" in
                    zsh) rc="$HOME/.zprofile" ;;
                    bash) rc="$HOME/.bash_profile" ;;
                    *) printf 'Add %s to PATH manually.\n' "$HOME/.local/bin"; return ;;
                esac
                if ! grep -Fxq 'export PATH="$HOME/.local/bin:$PATH"' "$rc" 2>/dev/null; then
                    printf '\nexport PATH="$HOME/.local/bin:$PATH"\n' >>"$rc" || die "Cannot update $rc"
                fi
                printf 'Restart your shell or run: export PATH="$HOME/.local/bin:$PATH"\n'
            fi
            ;;
    esac
    printf 'Command: %s\n' "$launcher"
}

run_installation() {
    local skill_destination cli_parent cli_destination="$HOME/.local/share/raw-photo-optimizer"
    if [ -t 0 ]; then
        exec 3<&0
    elif ! { exec 3</dev/tty; } 2>/dev/null; then
        die "Run the installer from an interactive terminal"
    fi
    choose_installation
    resolve_arch
    platform="$platform_os-$arch"
    if [ "$install_skill" -eq 1 ]; then
        skill_parent="$HOME/.agents/skills"
        choose_agents
        mkdir -p "$skill_parent" "$HOME/.local/share" || die "Cannot create installation directories"
        skill_parent=$(CDPATH= cd -- "$skill_parent" && pwd -P)
        cli_parent=$(CDPATH= cd -- "$HOME/.local/share" && pwd -P)
        skill_destination="$skill_parent/raw-photo-optimizer"
        [ "$skill_destination" != "$cli_parent/raw-photo-optimizer" ] || die "Skill and CLI destinations must differ"
    fi
    prepare_dependencies <&3
    find_rawtherapee
    [ -n "$rawtherapee" ] || die "RawTherapee CLI not found; set RAWTHERAPEE_BIN to its executable"
    exiftool=$(command -v exiftool) || die "ExifTool is not available in PATH"
    rawtherapee="$(CDPATH= cd -- "$(dirname "$rawtherapee")" && pwd -P)/$(basename "$rawtherapee")"
    exiftool="$(CDPATH= cd -- "$(dirname "$exiftool")" && pwd -P)/$(basename "$exiftool")"
    "$exiftool" -ver >/dev/null || die "ExifTool failed to start"
    work_dir=$(mktemp -d "${TMPDIR:-/tmp}/raw-photo-installer.XXXXXX") || die "Cannot create temporary directory"
    current_stage=''
    trap 'if [ -n "$current_stage" ]; then rm -rf -- "$current_stage"; fi; rm -rf -- "$work_dir"' EXIT
    download_release
    if [ "$install_cli" -eq 1 ]; then
        install_bundle "$cli_destination"
        install_launcher
    fi
    if [ "$install_skill" -eq 1 ]; then
        install_bundle "$skill_destination" "$(dirname "$skill_parent")/.raw-photo-optimizer-backups"
        printf 'Agent skill: %s\n' "$skill_destination"
        link_selected_agents
    fi
    printf 'DCP/LCP profiles are not included. Configure your camera and lenses using docs/camera-setup.md.\n'
}

[ "$(uname -s)" = Linux ] || die "This installer is for Linux"
platform_os=linux
archive_extension=tgz

prepare_dependencies() {
    local missing='' manager='' glibc major minor package
    glibc=$(getconf GNU_LIBC_VERSION 2>/dev/null) || die "This build requires glibc 2.35 or later"
    glibc=${glibc#glibc }
    major=${glibc%%.*}
    minor=${glibc#*.}
    minor=${minor%%.*}
    [[ "$major" =~ ^[0-9]+$ && "$minor" =~ ^[0-9]+$ ]] || die "Cannot determine glibc version"
    (( 10#$major > 2 || (10#$major == 2 && 10#$minor >= 35) )) \
        || die "This build requires glibc 2.35 or later; detected $glibc"
    find_rawtherapee
    command -v curl >/dev/null 2>&1 || missing="$missing curl"
    command -v jq >/dev/null 2>&1 || missing="$missing jq"
    command -v tar >/dev/null 2>&1 || missing="$missing tar"
    command -v gzip >/dev/null 2>&1 || missing="$missing gzip"
    command -v exiftool >/dev/null 2>&1 || missing="$missing exiftool"
    [ -n "$rawtherapee" ] || missing="$missing rawtherapee"
    command -v sha256sum >/dev/null 2>&1 || missing="$missing coreutils"
    [ -n "$missing" ] || return 0
    printf 'Missing dependencies:%s\n' "$missing"
    while [ -z "$manager" ]; do
        if command -v apt-get >/dev/null 2>&1; then manager=apt
        elif command -v dnf >/dev/null 2>&1; then manager=dnf
        elif command -v pacman >/dev/null 2>&1; then manager=pacman
        else
            printf 'A supported package manager is required: apt, dnf or pacman.\n'
            confirm 'Install the package manager for your distribution, then retry detection?' \
                || die "Install a supported package manager and rerun this script"
        fi
    done
    local -a packages=() elevate=()
    [ "$(id -u)" -eq 0 ] || { command -v sudo >/dev/null 2>&1 || die "sudo is required"; elevate=(sudo); }
    for package in $missing; do
        case "$package:$manager" in
            exiftool:apt) packages+=(libimage-exiftool-perl) ;;
            exiftool:dnf) packages+=(perl-Image-ExifTool) ;;
            exiftool:pacman) packages+=(perl-image-exiftool) ;;
            *) packages+=("$package") ;;
        esac
    done
    confirm "Install ${packages[*]} using $manager? Administrator access may be required" \
        || die "Dependency installation cancelled"
    case "$manager" in
        apt) "${elevate[@]}" apt-get update && "${elevate[@]}" apt-get install -y "${packages[@]}" ;;
        dnf) "${elevate[@]}" dnf install -y "${packages[@]}" ;;
        pacman) "${elevate[@]}" pacman -S --needed --noconfirm "${packages[@]}" ;;
    esac || die "Dependency installation failed"
}

run_installation
