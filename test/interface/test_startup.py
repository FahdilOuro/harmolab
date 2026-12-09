"""Start-up screen (interface/gui/startup.py): shown at once, maximized, with
the logo, while the slow part of the start happens behind it."""

import os
import subprocess
import sys
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_API", "pyside6")
pytest.importorskip("PySide6.QtWidgets")

from PySide6.QtCore import QSize  # noqa: E402
from PySide6.QtGui import QColor  # noqa: E402
from PySide6.QtWidgets import QApplication, QWidget  # noqa: E402

from interface.gui import brand, startup  # noqa: E402
from interface.gui.theme import THEMES  # noqa: E402

REPO = Path(__file__).resolve().parents[2]


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


def test_the_entry_point_loads_nothing_slow_before_the_screen():
    """The screen must be up before Matplotlib, VTK and the solver are loaded:
    importing the entry point must not import them."""
    code = ("import sys, interface.gui.__main__; "
            "print([m for m in ('matplotlib', 'vtk', 'pyvista', 'pyvistaqt', 'harmolab', "
            "'interface.gui.main_window') if m in sys.modules])")
    env = dict(os.environ, QT_QPA_PLATFORM="offscreen")
    out = subprocess.run([sys.executable, "-c", code], cwd=REPO, env=env,
                         capture_output=True, text=True, check=True)
    assert out.stdout.strip() == "[]"


def test_font_lists_resolve_to_an_installed_family(app, monkeypatch):
    installed = {"Arial"}
    monkeypatch.setattr(startup.QFontDatabase, "hasFamily", staticmethod(lambda name: name in installed))
    svg = '<text font-family="Inter,Montserrat,Arial,sans-serif">a</text><text font-family="Inter">b</text>'
    out = startup._resolve_font_families(svg)
    assert 'font-family="Arial"' in out
    # nothing installed: the application font, never the missing family
    assert f'font-family="{QApplication.font().family()}"' in out
    assert "Inter" not in out


@pytest.mark.parametrize("theme", ["Light", "Dark"])
def test_outline_is_dimmed_and_sized(app, theme):
    image = startup.outline_image(QSize(1200, 700), theme)
    assert (image.width(), image.height()) == (1200, 700)
    # bottom-right corner: the status bar, darker than the theme's colour
    corner = image.pixelColor(1195, 695)
    assert corner.lightness() < QColor(THEMES[theme]["AlternateBase"]).lightness()


@pytest.mark.parametrize("theme", ["Light", "Dark"])
def test_screen_shows_the_logo_in_the_middle(app, theme):
    screen = startup.StartupScreen(theme)
    screen.resize(1400, 900)
    image = screen.grab().toImage()
    # top centre of the card: the background of the logo file
    x, y = 700, (900 - startup.CARD_SIZE) // 2 + 8
    expected = "#FFFFFF" if theme == "Light" else brand.NIGHT
    assert image.pixelColor(x, y).name().upper() == expected


def test_hand_over_closes_the_screen_and_maximizes_the_window(app):
    screen = startup.StartupScreen("Light")
    screen.show_now(timeout=0.5)
    window = QWidget()
    screen.hand_over(window, settle=0.0, timeout=0.5)
    assert not screen.isVisible()
    assert window.isVisible() and window.isMaximized()
    window.close()
