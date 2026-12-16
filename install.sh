#!/usr/bin/env bash
set -euo pipefail

REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

info()  { printf '\033[1;34m[kameleon]\033[0m %s\n' "$*"; }
warn()  { printf '\033[1;33m[kameleon]\033[0m %s\n' "$*" >&2; }
error() { printf '\033[1;31m[kameleon]\033[0m %s\n' "$*" >&2; exit 1; }

detect_distro() {
    if [ -r /etc/os-release ]; then
        # shellcheck disable=SC1091
        . /etc/os-release
        echo "${ID:-unknown}"
    else
        echo "unknown"
    fi
}

check_python() {
    if ! command -v python3 >/dev/null 2>&1; then
        error "python3 is required (3.11+). Install it via your package manager first."
    fi
    python3 -c 'import sys; assert sys.version_info >= (3, 11)' 2>/dev/null \
        || error "Python 3.11+ is required (found: $(python3 --version))."
}

install_package() {
    if command -v pipx >/dev/null 2>&1; then
        info "Installing kameleon with pipx..."
        pipx install --force "$REPO_DIR"
        return
    fi

    if command -v uv >/dev/null 2>&1; then
        info "Installing kameleon with uv tool..."
        uv tool install --force "$REPO_DIR"
        return
    fi

    # fallback to an isolated venv in ~/.local/share/kameleon/venv
    local venv_dir="${XDG_DATA_HOME:-$HOME/.local/share}/kameleon/venv"
    local bin_dir="$HOME/.local/bin"
    info "Creating virtual environment at $venv_dir..."
    python3 -m venv --clear "$venv_dir"

    info "Installing kameleon into virtual environment..."
    "$venv_dir/bin/python" -m pip install \
        --no-input \
        --disable-pip-version-check \
        "$REPO_DIR"

    mkdir -p "$bin_dir"
    ln -sf "$venv_dir/bin/kameleon" "$bin_dir/kameleon"
    ln -sf "$venv_dir/bin/kam" "$bin_dir/kam"
    info "Linked kameleon and kam into $bin_dir"
}

check_optional_deps() {
    local distro="$1"
    local check_pywalfox="${2:-1}"
    local bins=(matugen plasma-apply-colorscheme gsettings)
    if [ "$check_pywalfox" -eq 1 ]; then
        bins+=(pywalfox)
    fi
    local missing=()

    for bin in "${bins[@]}"; do
        if ! command -v "$bin" >/dev/null 2>&1; then
            missing+=("$bin")
        fi
    done

    if [ "${#missing[@]}" -eq 0 ]; then
        info "All external tools detected (${bins[*]})."
        return
    fi

    warn "Optional/external tools not found in PATH: ${missing[*]}"
    case "$distro" in
        arch|endeavouros|cachyos|manjaro)
            warn "  Arch hints: pacman -S glib2 plasma-workspace; paru -S matugen-bin python-pywalfox"
            ;;
        fedora|nobara|bazzite)
            warn "  Fedora hints: sudo dnf install glib2 plasma-workspace; cargo install matugen; pipx install pywalfox"
            ;;
        debian|ubuntu|kubuntu|neon|pop)
            warn "  Debian/Ubuntu hints: sudo apt install libglib2.0-bin plasma-workspace; cargo install matugen; pipx install pywalfox"
            ;;
        opensuse*|tumbleweed)
            warn "  openSUSE hints: sudo zypper install glib2-tools plasma6-workspace; cargo install matugen; pipx install pywalfox"
            ;;
        *)
            warn "  Install matugen (cargo install matugen) and pywalfox (pipx install pywalfox) as needed."
            ;;
    esac
}

restart_daemon_if_running() {
    if command -v systemctl >/dev/null 2>&1 && systemctl --user is-active --quiet kameleon.service 2>/dev/null; then
        info "Restarting running kameleon.service..."
        systemctl --user restart kameleon.service || warn "Failed to restart kameleon.service; restart it manually."
    fi
}

install_plasmoid_widget() {
    local plasmoid_dir="$REPO_DIR/plasmoid"
    if [ ! -f "$plasmoid_dir/metadata.json" ]; then
        return
    fi
    if ! command -v kpackagetool6 >/dev/null 2>&1; then
        warn "kpackagetool6 not found; skipping Plasma 6 widget install."
        return
    fi

    if kpackagetool6 --type Plasma/Applet --show org.kameleon.plasmoid >/dev/null 2>&1; then
        info "Upgrading KDE Plasma 6 plasmoid (org.kameleon.plasmoid)..."
        kpackagetool6 --type Plasma/Applet -u "$plasmoid_dir" \
            || warn "Failed to upgrade plasmoid; run 'kameleon plasmoid install' manually."
    else
        info "Installing KDE Plasma 6 plasmoid (org.kameleon.plasmoid)..."
        kpackagetool6 --type Plasma/Applet -i "$plasmoid_dir" \
            || warn "Failed to install plasmoid; run 'kameleon plasmoid install' manually."
    fi
}

resolve_kameleon_bin() {
    if command -v kameleon >/dev/null 2>&1; then
        command -v kameleon
        return
    fi
    if [ -x "$HOME/.local/bin/kameleon" ]; then
        echo "$HOME/.local/bin/kameleon"
        return
    fi
    local venv_bin="${XDG_DATA_HOME:-$HOME/.local/share}/kameleon/venv/bin/kameleon"
    if [ -x "$venv_bin" ]; then
        echo "$venv_bin"
        return
    fi
    return 1
}

configure_firefox_theming() {
    local mode="${1:-}"
    local prompt_allowed="${2:-1}"
    FIREFOX_USES_PYWALFOX=1
    FIREFOX_USES_CHROME=0

    if [ -z "$mode" ]; then
        if [ "$prompt_allowed" -eq 0 ] || [ ! -t 0 ]; then
            return
        fi
        echo ""
        info "Configure Firefox theming?"
        echo "  1) Pywalfox (default, live color updates via extension)"
        echo "  2) Firefox Chrome CSS - Auto (follows KDE Breeze/Oxygen style)"
        echo "  3) Firefox Chrome CSS - Breeze"
        echo "  4) Firefox Chrome CSS - Oxygen"
        echo "  5) Both Pywalfox + Firefox Chrome CSS (Auto)"
        echo "  6) Skip (keep current config)"
        local choice=""
        read -r -p "[kameleon] Choose an option [1-6] (default: 1): " choice || true
        case "${choice:-1}" in
            1) mode="pywalfox" ;;
            2) mode="chrome-auto" ;;
            3) mode="chrome-breeze" ;;
            4) mode="chrome-oxygen" ;;
            5) mode="both" ;;
            6) mode="skip" ;;
            *)
                warn "Unknown choice '$choice'; keeping current Firefox config."
                return
                ;;
        esac
    fi

    local payload=""
    case "$mode" in
        pywalfox)
            payload='{"enable_pywalfox": true, "enable_firefox_chrome": false}'
            FIREFOX_USES_PYWALFOX=1
            FIREFOX_USES_CHROME=0
            ;;
        chrome-auto)
            payload='{"enable_pywalfox": false, "enable_firefox_chrome": true, "firefox_chrome_theme": "auto"}'
            FIREFOX_USES_PYWALFOX=0
            FIREFOX_USES_CHROME=1
            ;;
        chrome-breeze)
            payload='{"enable_pywalfox": false, "enable_firefox_chrome": true, "firefox_chrome_theme": "breeze"}'
            FIREFOX_USES_PYWALFOX=0
            FIREFOX_USES_CHROME=1
            ;;
        chrome-oxygen)
            payload='{"enable_pywalfox": false, "enable_firefox_chrome": true, "firefox_chrome_theme": "oxygen"}'
            FIREFOX_USES_PYWALFOX=0
            FIREFOX_USES_CHROME=1
            ;;
        both)
            payload='{"enable_pywalfox": true, "enable_firefox_chrome": true, "firefox_chrome_theme": "auto"}'
            FIREFOX_USES_PYWALFOX=1
            FIREFOX_USES_CHROME=1
            ;;
        skip)
            info "Keeping current Firefox configuration."
            return
            ;;
        *)
            error "Invalid --firefox value '$mode'. Expected: pywalfox, chrome-auto, chrome-breeze, chrome-oxygen, both, or skip."
            ;;
    esac

    local kam_bin=""
    if ! kam_bin="$(resolve_kameleon_bin)"; then
        warn "Could not find installed kameleon binary; configure Firefox manually in ~/.config/kameleon/config.json."
        return
    fi

    if "$kam_bin" config set --json "$payload" >/dev/null; then
        info "Saved Firefox theming mode: $mode"
    else
        warn "Failed to save Firefox theming config; edit ~/.config/kameleon/config.json manually."
    fi
}

main() {
    local install_widget=1
    local firefox_prompt=1
    local firefox_mode=""
    for arg in "$@"; do
        case "$arg" in
            --no-plasmoid)
                install_widget=0
                ;;
            --no-firefox-prompt)
                firefox_prompt=0
                ;;
            --firefox=*)
                firefox_mode="${arg#--firefox=}"
                ;;
            -h|--help)
                echo "Usage: ./install.sh [--no-plasmoid] [--no-firefox-prompt] [--firefox=pywalfox|chrome-auto|chrome-breeze|chrome-oxygen|both|skip]"
                exit 0
                ;;
        esac
    done

    local distro
    distro="$(detect_distro)"
    info "Detected distro: $distro"
    check_python
    install_package
    configure_firefox_theming "$firefox_mode" "$firefox_prompt"
    restart_daemon_if_running
    if [ "$install_widget" -eq 1 ]; then
        install_plasmoid_widget
    fi
    check_optional_deps "$distro" "$FIREFOX_USES_PYWALFOX"
    info "Done! Make sure ~/.local/bin is in your PATH, then run:"
    info "  kameleon list"
    info "  kameleon preset catppuccin-mocha"
    info "  kameleon daemon install"
    if [ "$FIREFOX_USES_CHROME" -eq 1 ]; then
        info "Firefox Chrome CSS is enabled; restart Firefox after applying a theme so it loads the new styles."
    fi
    if [ "$install_widget" -eq 1 ]; then
        info "You can also add the 'Kameleon' widget to your Plasma panel or System Tray."
    fi
}

main "$@"
