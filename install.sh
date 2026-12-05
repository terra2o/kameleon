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
    local missing=()

    for bin in matugen plasma-apply-colorscheme gsettings pywalfox; do
        if ! command -v "$bin" >/dev/null 2>&1; then
            missing+=("$bin")
        fi
    done

    if [ "${#missing[@]}" -eq 0 ]; then
        info "All external tools detected (matugen, plasma-apply-colorscheme, gsettings, pywalfox)."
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

main() {
    local install_widget=1
    for arg in "$@"; do
        case "$arg" in
            --no-plasmoid)
                install_widget=0
                ;;
            -h|--help)
                echo "Usage: ./install.sh [--no-plasmoid]"
                exit 0
                ;;
        esac
    done

    local distro
    distro="$(detect_distro)"
    info "Detected distro: $distro"
    check_python
    install_package
    restart_daemon_if_running
    if [ "$install_widget" -eq 1 ]; then
        install_plasmoid_widget
    fi
    check_optional_deps "$distro"
    info "Done! Make sure ~/.local/bin is in your PATH, then run:"
    info "  kameleon list"
    info "  kameleon preset catppuccin-mocha"
    info "  kameleon daemon install"
    if [ "$install_widget" -eq 1 ]; then
        info "You can also add the 'Kameleon' widget to your Plasma panel or System Tray."
    fi
}

main "$@"
