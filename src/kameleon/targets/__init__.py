from kameleon.targets.aseprite import AsepriteTarget
from kameleon.targets.base import Target, TargetResult
from kameleon.targets.emacs import EmacsTarget
from kameleon.targets.firefox_chrome import FirefoxChromeTarget
from kameleon.targets.flatpak_kde import FlatpakKdeTarget
from kameleon.targets.fluxer import FluxerTarget
from kameleon.targets.ghostty import GhosttyTarget
from kameleon.targets.godot import GodotTarget
from kameleon.targets.gtk4 import Gtk4Target
from kameleon.targets.kate import KateTarget
from kameleon.targets.konsole import KonsoleTarget
from kameleon.targets.kwi import KwiTarget
from kameleon.targets.plasma import PlasmaTarget
from kameleon.targets.pywalfox import PywalfoxTarget
from kameleon.targets.vesktop import VesktopTarget

__all__ = [
    "Target",
    "TargetResult",
    "PlasmaTarget",
    "FlatpakKdeTarget",
    "Gtk4Target",
    "PywalfoxTarget",
    "FirefoxChromeTarget",
    "EmacsTarget",
    "VesktopTarget",
    "FluxerTarget",
    "GhosttyTarget",
    "KonsoleTarget",
    "KwiTarget",
    "KateTarget",
    "GodotTarget",
    "AsepriteTarget",
]
