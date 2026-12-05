from pathlib import Path

from kameleon.daemon import parse_plasma_wallpaper


def test_parse_standard_plasma_appletsrc(tmp_path: Path) -> None:
    appletsrc = tmp_path / "plasma-org.kde.plasma.desktop-appletsrc"
    appletsrc.write_text(
        "[Containments][1]\n"
        "activityId=abc\n"
        "wallpaperplugin=org.kde.image\n\n"
        "[Containments][1][Wallpaper][org.kde.image][General]\n"
        "Image=file:///home/user/Pictures/My%20Wallpaper.png\n"
        "PreviewImage=/tmp/other.png\n",
        encoding="utf-8",
    )

    assert parse_plasma_wallpaper(appletsrc) == "/home/user/Pictures/My Wallpaper.png"


def test_parse_plasma_wallpaper_package_directory(tmp_path: Path) -> None:
    pkg_dir = tmp_path / "Next"
    images_dir = pkg_dir / "contents" / "images"
    images_dir.mkdir(parents=True)
    small = images_dir / "1024x768.png"
    large = images_dir / "3840x2160.png"
    small.write_bytes(b"x" * 100)
    large.write_bytes(b"x" * 500)

    appletsrc = tmp_path / "plasma-org.kde.plasma.desktop-appletsrc"
    appletsrc.write_text(
        "[Containments][2][Wallpaper][org.kde.image][General]\n"
        f"Image={pkg_dir}\n",
        encoding="utf-8",
    )

    assert parse_plasma_wallpaper(appletsrc) == str(large)


def test_parse_appletsrc_fallback_wallpaper_section(tmp_path: Path) -> None:
    appletsrc = tmp_path / "plasma-org.kde.plasma.desktop-appletsrc"
    appletsrc.write_text(
        "[Containments][1][Wallpaper][org.kde.slideshow][General]\n"
        "Image=/home/user/wallpapers/slide1.jpg\n",
        encoding="utf-8",
    )

    assert parse_plasma_wallpaper(appletsrc) == "/home/user/wallpapers/slide1.jpg"


def test_parse_missing_appletsrc_returns_none(tmp_path: Path) -> None:
    assert parse_plasma_wallpaper(tmp_path / "missing-file") is None
