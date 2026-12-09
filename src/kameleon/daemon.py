from __future__ import annotations

import json
import logging
import os
import shutil
import signal
import socket
import subprocess
import sys
import threading
from pathlib import Path
from typing import Any, Literal
from urllib.parse import unquote

from watchdog.events import FileSystemEvent, FileSystemEventHandler
from watchdog.observers import Observer

from kameleon.engine import apply_mode, apply_preset, apply_wallpaper, set_auto_wallpaper
from kameleon.schema import Config, load_config, load_state
from kameleon.targets.flatpak_kde import FlatpakKdeTarget
from kameleon.targets.godot import GodotTarget, is_godot_editor_settings_filename

logger = logging.getLogger("kameleon.daemon")

APPLETSRC_FILENAME = "plasma-org.kde.plasma.desktop-appletsrc"
KDEGLOBALS_FILENAME = "kdeglobals"
_IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".avif", ".jxl"}


def default_flatpak_app_dirs(
    home: Path | None = None,
    xdg_data_home: Path | None = None,
) -> list[Path]:
    if xdg_data_home is not None:
        data_dir = xdg_data_home
    else:
        xdg = os.environ.get("XDG_DATA_HOME")
        data_dir = Path(xdg).expanduser() if xdg else (home or Path.home()) / ".local" / "share"
    candidates = [
        Path("/var/lib/flatpak/app"),
        data_dir / "flatpak" / "app",
    ]
    return [path for path in candidates if path.is_dir()]


def get_appletsrc_path() -> Path:
    xdg = os.environ.get("XDG_CONFIG_HOME")
    base = Path(xdg) if xdg else Path.home() / ".config"
    return base / APPLETSRC_FILENAME


def get_socket_path() -> Path:
    runtime_dir = os.environ.get("XDG_RUNTIME_DIR")
    if runtime_dir:
        return Path(runtime_dir) / "kameleon.sock"
    return Path(f"/tmp/kameleon-{os.getuid()}.sock")


def _resolve_wallpaper_value(raw_value: str) -> str | None:
    value = raw_value.strip()
    if not value:
        return None
    if value.startswith("file://"):
        value = unquote(value[len("file://") :])
    path = Path(value).expanduser()

    # plasma built-in wallpaper packages point to a directory containing contents/images/
    if path.is_dir():
        images_dir = path / "contents" / "images"
        search_dir = images_dir if images_dir.is_dir() else path
        candidates = [
            p for p in search_dir.iterdir()
            if p.is_file() and p.suffix.lower() in _IMAGE_EXTS
        ]
        if candidates:
            # pick largest file (usually highest resolution variant)
            best = max(candidates, key=lambda p: p.stat().st_size)
            return str(best)
    return str(path)


def parse_plasma_wallpaper(appletsrc_path: Path | None = None) -> str | None:
    target = appletsrc_path or get_appletsrc_path()
    if not target.is_file():
        return None

    try:
        lines = target.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return None

    section = ""
    preferred: str | None = None
    fallback: str | None = None

    for raw_line in lines:
        line = raw_line.strip()
        if not line or line.startswith("#") or line.startswith(";"):
            continue
        if line.startswith("[") and line.endswith("]"):
            section = line
            continue
        if "=" not in line:
            continue

        key, val = line.split("=", 1)
        if key.strip() != "Image":
            continue

        resolved = _resolve_wallpaper_value(val)
        if not resolved:
            continue

        if "[Wallpaper][org.kde.image][General]" in section:
            preferred = resolved
            break
        if "[Wallpaper]" in section and fallback is None:
            fallback = resolved

    return preferred or fallback


class DebouncedFileEventHandler(FileSystemEventHandler):
    def __init__(
        self,
        on_change: Any,
        filenames: set[str] | None = None,
        debounce_ms: int = 300,
        match_directories: bool = False,
        predicate: Any | None = None,
    ) -> None:
        super().__init__()
        self._on_change = on_change
        self._filenames = filenames
        self._predicate = predicate
        self._debounce_sec = max(debounce_ms, 50) / 1000.0
        self._match_directories = match_directories
        self._lock = threading.Lock()
        self._timer: threading.Timer | None = None

    def _matches_name(self, name: str) -> bool:
        if self._predicate is not None:
            return bool(self._predicate(name))
        if self._filenames is None:
            return True
        return name in self._filenames

    def _matches(self, event: FileSystemEvent) -> bool:
        if event.is_directory and not self._match_directories:
            return False
        if self._filenames is None and self._predicate is None:
            return True
        src_name = Path(os.fsdecode(event.src_path)).name
        if self._matches_name(src_name):
            return True
        dest = getattr(event, "dest_path", None)
        if dest and self._matches_name(Path(os.fsdecode(dest)).name):
            return True
        return False

    def _schedule(self) -> None:
        with self._lock:
            if self._timer is not None:
                self._timer.cancel()
            self._timer = threading.Timer(self._debounce_sec, self._fire)
            self._timer.daemon = True
            self._timer.start()

    def _fire(self) -> None:
        try:
            self._on_change()
        except Exception:
            logger.exception("error handling watched file change")

    def on_modified(self, event: FileSystemEvent) -> None:
        if self._matches(event):
            self._schedule()

    def on_created(self, event: FileSystemEvent) -> None:
        if self._matches(event):
            self._schedule()

    def on_moved(self, event: FileSystemEvent) -> None:
        # kconfig writes to a temp file and atomically renames over config files
        if self._matches(event):
            self._schedule()

    def cancel(self) -> None:
        with self._lock:
            if self._timer is not None:
                self._timer.cancel()
                self._timer = None


class AppletsrcEventHandler(DebouncedFileEventHandler):
    def __init__(self, on_change: Any, debounce_ms: int = 300) -> None:
        super().__init__(
            on_change=on_change,
            filenames={APPLETSRC_FILENAME},
            debounce_ms=debounce_ms,
            match_directories=False,
        )


class KameleonDaemon:
    def __init__(
        self,
        config: Config | None = None,
        appletsrc_path: Path | None = None,
        socket_path: Path | None = None,
        flatpak_target: FlatpakKdeTarget | None = None,
        flatpak_app_dirs: list[Path] | None = None,
        godot_target: GodotTarget | None = None,
    ) -> None:
        self.config = config or load_config()
        self.appletsrc_path = appletsrc_path or get_appletsrc_path()
        self.socket_path = socket_path or get_socket_path()
        self.flatpak_target = flatpak_target or FlatpakKdeTarget()
        self.flatpak_app_dirs = flatpak_app_dirs if flatpak_app_dirs is not None else default_flatpak_app_dirs()
        godot_dir = Path(self.config.godot_config_dir) if self.config.godot_config_dir else None
        self.godot_target = godot_target or GodotTarget(config_dir=godot_dir)
        self._apply_lock = threading.Lock()
        self._stop_event = threading.Event()
        self._last_wallpaper: str | None = parse_plasma_wallpaper(self.appletsrc_path)
        self._observer: Observer | None = None
        self._handler: AppletsrcEventHandler | None = None
        self._extra_handlers: list[DebouncedFileEventHandler] = []
        self._server_sock: socket.socket | None = None

    def handle_wallpaper_change(self) -> None:
        new_wallpaper = parse_plasma_wallpaper(self.appletsrc_path)
        if not new_wallpaper or new_wallpaper == self._last_wallpaper:
            return

        self._last_wallpaper = new_wallpaper
        state = load_state()
        if not state.auto_wallpaper:
            logger.info("wallpaper changed to %s, ignored (auto-wallpaper is disabled)", new_wallpaper)
            return

        if not Path(new_wallpaper).is_file():
            logger.warning("detected wallpaper path does not exist: %s", new_wallpaper)
            return

        with self._apply_lock:
            logger.info("applying dynamic wallpaper palette: %s (mode=%s)", new_wallpaper, state.mode)
            try:
                apply_wallpaper(new_wallpaper, mode=state.mode, config=self.config, auto_wallpaper=True)
            except Exception as exc:
                logger.error("failed to apply wallpaper palette: %s", exc)

    def sync_flatpak_kde(self, *, only_if_changed: bool = True) -> None:
        if not self.config.enable_flatpak_kde:
            return
        with self._apply_lock:
            try:
                res = self.flatpak_target.sync(emit_signals=True, only_if_changed=only_if_changed)
                if res.warnings:
                    for warn in res.warnings:
                        logger.warning("flatpak-kde sync warning: %s", warn)
                logger.info("flatpak-kde sync: %s", res.message)
            except Exception as exc:
                logger.error("failed to sync flatpak-kde: %s", exc)

    def sync_godot(self, *, only_if_changed: bool = True) -> None:
        if not self.config.enable_godot:
            return
        with self._apply_lock:
            try:
                res = self.godot_target.sync(only_if_changed=only_if_changed)
                if res.warnings:
                    for warn in res.warnings:
                        logger.warning("godot sync warning: %s", warn)
                if res.applied:
                    logger.info("godot sync: %s", res.message)
            except Exception as exc:
                logger.error("failed to sync godot: %s", exc)

    def sync_wallpaper_on_startup(self) -> None:
        state = load_state()
        if not state.auto_wallpaper:
            return
        current = parse_plasma_wallpaper(self.appletsrc_path)
        if not current or current == state.wallpaper:
            return
        if not Path(current).is_file():
            return
        self._last_wallpaper = current
        with self._apply_lock:
            logger.info("syncing active wallpaper palette on startup: %s (mode=%s)", current, state.mode)
            try:
                apply_wallpaper(current, mode=state.mode, config=self.config, auto_wallpaper=True)
            except Exception as exc:
                logger.error("failed to sync wallpaper palette on startup: %s", exc)

    def _handle_ipc_request(self, payload: dict[str, Any]) -> dict[str, Any]:
        action = payload.get("action")
        if action == "ping":
            return {"ok": True, "pid": os.getpid()}

        if action == "status":
            state = load_state()
            return {
                "ok": True,
                "pid": os.getpid(),
                "state": state.model_dump(),
                "detected_wallpaper": self._last_wallpaper,
            }

        with self._apply_lock:
            if action == "preset":
                name = str(payload.get("name", ""))
                _, state, results = apply_preset(name, config=self.config)
                self._last_wallpaper = parse_plasma_wallpaper(self.appletsrc_path)
                return {
                    "ok": True,
                    "state": state.model_dump(),
                    "results": [r.__dict__ for r in results],
                }
            if action == "wallpaper":
                path = payload.get("path") or parse_plasma_wallpaper(self.appletsrc_path)
                if not path:
                    return {"ok": False, "error": "could not determine wallpaper path"}
                self._last_wallpaper = str(path)
                _, state, results = apply_wallpaper(path, mode=payload.get("mode"), config=self.config)
                return {
                    "ok": True,
                    "state": state.model_dump(),
                    "results": [r.__dict__ for r in results],
                }
            if action == "mode":
                mode_arg = payload.get("mode", "toggle")
                _, state, results = apply_mode(mode_arg, config=self.config)
                self._last_wallpaper = parse_plasma_wallpaper(self.appletsrc_path)
                return {
                    "ok": True,
                    "state": state.model_dump(),
                    "results": [r.__dict__ for r in results],
                }
            if action == "auto":
                target = payload.get("target", "toggle")
                current_wall = parse_plasma_wallpaper(self.appletsrc_path)
                _, state, results = set_auto_wallpaper(
                    target,
                    wallpaper_path=current_wall,
                    mode=payload.get("mode"),
                    config=self.config,
                )
                if current_wall:
                    self._last_wallpaper = str(current_wall)
                return {
                    "ok": True,
                    "state": state.model_dump(),
                    "results": [r.__dict__ for r in results],
                }
            if action == "reload":
                self.config = load_config()
                godot_dir = Path(self.config.godot_config_dir) if self.config.godot_config_dir else None
                self.godot_target = GodotTarget(config_dir=godot_dir)
                self._last_wallpaper = parse_plasma_wallpaper(self.appletsrc_path)
                return {"ok": True}

        return {"ok": False, "error": f"unknown action: {action!r}"}

    def _ipc_loop(self) -> None:
        if self.socket_path.exists():
            self.socket_path.unlink()
        self.socket_path.parent.mkdir(parents=True, exist_ok=True)

        sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        sock.bind(str(self.socket_path))
        sock.listen(8)
        sock.settimeout(0.5)
        self._server_sock = sock

        while not self._stop_event.is_set():
            try:
                conn, _ = sock.accept()
            except TimeoutError:
                continue
            except OSError:
                break

            with conn:
                try:
                    raw = conn.recv(65536).decode("utf-8").strip()
                    if not raw:
                        continue
                    request = json.loads(raw)
                    response = self._handle_ipc_request(request)
                except Exception as exc:
                    response = {"ok": False, "error": str(exc)}
                try:
                    conn.sendall((json.dumps(response) + "\n").encode("utf-8"))
                except OSError:
                    pass

    def start(self) -> None:
        watch_dir = self.appletsrc_path.parent
        watch_dir.mkdir(parents=True, exist_ok=True)

        self._handler = AppletsrcEventHandler(
            on_change=self.handle_wallpaper_change,
            debounce_ms=self.config.debounce_ms,
        )
        self._observer = Observer()
        self._observer.schedule(self._handler, str(watch_dir), recursive=False)

        self._extra_handlers = []
        if self.config.enable_flatpak_kde:
            kdeglobals_handler = DebouncedFileEventHandler(
                on_change=lambda: self.sync_flatpak_kde(only_if_changed=True),
                filenames={KDEGLOBALS_FILENAME},
                debounce_ms=max(self.config.debounce_ms, 300),
                match_directories=False,
            )
            self._extra_handlers.append(kdeglobals_handler)
            self._observer.schedule(kdeglobals_handler, str(watch_dir), recursive=False)

            for app_dir in self.flatpak_app_dirs:
                if not app_dir.is_dir():
                    continue
                flatpak_handler = DebouncedFileEventHandler(
                    on_change=lambda: self.sync_flatpak_kde(only_if_changed=True),
                    filenames=None,
                    debounce_ms=max(self.config.debounce_ms, 500),
                    match_directories=True,
                )
                self._extra_handlers.append(flatpak_handler)
                self._observer.schedule(flatpak_handler, str(app_dir), recursive=False)

        if self.config.enable_godot and self.godot_target.config_dir.is_dir():
            godot_handler = DebouncedFileEventHandler(
                on_change=lambda: self.sync_godot(only_if_changed=True),
                predicate=is_godot_editor_settings_filename,
                debounce_ms=max(self.config.debounce_ms, 300),
                match_directories=False,
            )
            self._extra_handlers.append(godot_handler)
            self._observer.schedule(godot_handler, str(self.godot_target.config_dir), recursive=False)

        self._observer.start()

        ipc_thread = threading.Thread(target=self._ipc_loop, daemon=True)
        ipc_thread.start()

        self.sync_wallpaper_on_startup()
        self.sync_flatpak_kde(only_if_changed=True)
        self.sync_godot(only_if_changed=True)
        logger.info("kameleon daemon started (watching %s, socket %s)", self.appletsrc_path, self.socket_path)

        def _on_signal(signum: int, _frame: Any) -> None:
            logger.info("received signal %s, shutting down", signum)
            self.stop()

        if threading.current_thread() is threading.main_thread():
            signal.signal(signal.SIGINT, _on_signal)
            signal.signal(signal.SIGTERM, _on_signal)

        try:
            while not self._stop_event.is_set():
                self._stop_event.wait(0.5)
        finally:
            self.stop()

    def stop(self) -> None:
        self._stop_event.set()
        if self._handler is not None:
            self._handler.cancel()
        for handler in self._extra_handlers:
            handler.cancel()
        self._extra_handlers = []
        if self._observer is not None:
            self._observer.stop()
            self._observer.join(timeout=2)
            self._observer = None
        if self._server_sock is not None:
            try:
                self._server_sock.close()
            except OSError:
                pass
            self._server_sock = None
        if self.socket_path.exists():
            try:
                self.socket_path.unlink()
            except OSError:
                pass


def send_ipc_command(
    payload: dict[str, Any],
    socket_path: Path | None = None,
    timeout: float = 2.0,
) -> dict[str, Any] | None:
    sock_path = socket_path or get_socket_path()
    if not sock_path.exists():
        return None
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as sock:
            sock.settimeout(timeout)
            sock.connect(str(sock_path))
            sock.sendall((json.dumps(payload) + "\n").encode("utf-8"))
            chunks: list[bytes] = []
            while True:
                data = sock.recv(65536)
                if not data:
                    break
                chunks.append(data)
                if b"\n" in data:
                    break
            if not chunks:
                return None
            return json.loads(b"".join(chunks).decode("utf-8").strip())
    except OSError:
        return None


def is_daemon_running(socket_path: Path | None = None) -> bool:
    resp = send_ipc_command({"action": "ping"}, socket_path=socket_path, timeout=0.5)
    if resp and resp.get("ok"):
        return True
    # fall back to systemd state when the service was just started and has not bound its socket yet
    if socket_path is None:
        systemctl_bin = shutil.which("systemctl")
        if systemctl_bin:
            proc = subprocess.run(
                [systemctl_bin, "--user", "is-active", "--quiet", "kameleon.service"],
                capture_output=True,
                check=False,
            )
            return proc.returncode == 0
    return False


def render_systemd_unit(exec_start: str | None = None) -> str:
    if exec_start is None:
        kameleon_bin = shutil.which("kameleon")
        exec_start = f"{kameleon_bin} daemon" if kameleon_bin else f"{sys.executable} -m kameleon daemon"

    return (
        "[Unit]\n"
        "Description=Kameleon KDE Plasma 6 Theme Daemon\n"
        "After=graphical-session.target plasma-plasmashell.service\n"
        "PartOf=graphical-session.target\n\n"
        "[Service]\n"
        "Type=simple\n"
        f"ExecStart={exec_start}\n"
        "Restart=on-failure\n"
        "RestartSec=3\n\n"
        "[Install]\n"
        "WantedBy=graphical-session.target\n"
    )


def get_systemd_unit_path(unit_dir: Path | None = None) -> Path:
    target_dir = unit_dir or (Path.home() / ".config" / "systemd" / "user")
    return target_dir / "kameleon.service"


def is_systemd_unit_installed(unit_dir: Path | None = None) -> bool:
    return get_systemd_unit_path(unit_dir).is_file()


def control_systemd_service(action: Literal["start", "stop", "restart"]) -> tuple[bool, str]:
    systemctl_bin = shutil.which("systemctl")
    if not systemctl_bin:
        return False, "systemctl not found in PATH"
    proc = subprocess.run(
        [systemctl_bin, "--user", action, "kameleon.service"],
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0:
        err = proc.stderr.strip() or proc.stdout.strip() or f"exit code {proc.returncode}"
        return False, err
    return True, f"kameleon.service {action} succeeded"


def install_systemd_service(
    unit_dir: Path | None = None,
    enable_now: bool = True,
) -> tuple[Path, list[str]]:
    unit_path = get_systemd_unit_path(unit_dir)
    unit_path.parent.mkdir(parents=True, exist_ok=True)
    unit_path.write_text(render_systemd_unit(), encoding="utf-8")

    warnings: list[str] = []
    if not enable_now:
        return unit_path, warnings

    systemctl_bin = shutil.which("systemctl")
    if not systemctl_bin:
        warnings.append("systemctl not found; wrote service file without enabling it")
        return unit_path, warnings

    for args in (
        [systemctl_bin, "--user", "daemon-reload"],
        [systemctl_bin, "--user", "enable", "kameleon.service"],
        [systemctl_bin, "--user", "restart", "kameleon.service"],
    ):
        proc = subprocess.run(args, capture_output=True, text=True, check=False)
        if proc.returncode != 0:
            err = proc.stderr.strip() or proc.stdout.strip() or f"exit code {proc.returncode}"
            warnings.append(f"{' '.join(args)} failed: {err}")

    return unit_path, warnings
