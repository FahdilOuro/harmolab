"""Start-up screen, as in MATLAB.

The window opens at once, maximized, while the application loads behind it:
a blurred, dimmed outline of the interface (menu bar, model tree, 3-D view,
console) with the HarmoLab logo in the middle (the loading screen of the
brand kit). The heavy part of the start (Matplotlib, VTK, the solver, the
main window and its 3-D view) happens while it is shown; then the main
window takes its place, maximized.

Only PySide6 and the light modules brand and theme are imported here: the
screen must be up before anything slow is loaded.
"""

import re
import sys
import time

from PySide6.QtCore import QByteArray, QEventLoop, QRectF, QSize, Qt
from PySide6.QtGui import QColor, QFontDatabase, QImage, QLinearGradient, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import QApplication, QWidget

from interface.gui import brand
from interface.gui.theme import THEMES

# Size of the logo card, in logical pixels (the loading SVG, 360 x 360, is scaled).
CARD_SIZE = 440
# The outline is painted this many times smaller, then enlarged smoothly: a blur.
_BLUR_FACTOR = 18
# Darkening of the outline, so that the card stands out (alpha out of 255).
_DIM_ALPHA = {"Light": 70, "Dark": 110}


_FONT_FAMILY = re.compile(r'font-family="([^"]*)"')


def _resolve_font_families(svg: str) -> str:
    """Replace each font-family list of the SVG by its first installed family.

    The logo asks for "Inter,Montserrat,Arial,sans-serif" (brand/README.md:
    whichever the viewer has). Given a family that is not installed, Qt
    searches every system font for a substitute, which takes 1.5 s on
    Windows, before the screen can be drawn; looking the names up is
    immediate. The brand file itself is not changed.
    """
    def first_installed(match):
        names = [name.strip().strip("'") for name in match.group(1).split(",")]
        for name in names:
            if name and QFontDatabase.hasFamily(name):
                return f'font-family="{name}"'
        family = QApplication.font().family()       # none installed: the app font
        return f'font-family="{family}"'
    return _FONT_FAMILY.sub(first_installed, svg)


def card_pixmap(theme_name: str, device_pixel_ratio: float = 1.0) -> QPixmap:
    """The loading screen of the brand kit (logo, name, tagline), rendered for
    the theme at the screen's pixel density, so that it stays sharp."""
    path = brand.LOADING_DARK if theme_name == "Dark" else brand.LOADING_LIGHT
    svg = _resolve_font_families(path.read_text(encoding="utf-8"))
    side = round(CARD_SIZE * device_pixel_ratio)
    pixmap = QPixmap(side, side)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    QSvgRenderer(QByteArray(svg.encode("utf-8"))).render(painter)
    painter.end()
    pixmap.setDevicePixelRatio(device_pixel_ratio)
    return pixmap


def _blurred(image: QImage, size: QSize) -> QImage:
    """Enlarge a small image to `size` in two smooth steps (softer than one)."""
    middle = QSize(max(1, size.width() // 3), max(1, size.height() // 3))
    smooth = Qt.TransformationMode.SmoothTransformation
    ignore = Qt.AspectRatioMode.IgnoreAspectRatio
    return image.scaled(middle, ignore, smooth).scaled(size, ignore, smooth)


def outline_image(size: QSize, theme_name: str) -> QImage:
    """Blurred, dimmed outline of the main window at `size` (logical pixels),
    in the colours of the theme: menu bar, model tree on the left, 3-D view,
    console at the bottom, status bar. Proportions of MainWindow."""
    c = {key: QColor(value) for key, value in THEMES[theme_name].items()}
    f = _BLUR_FACTOR
    w, h = max(1, size.width()), max(1, size.height())
    small = QImage(max(1, w // f), max(1, h // f), QImage.Format.Format_RGB32)
    small.fill(c["Window"])
    p = QPainter(small)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.scale(1 / f, 1 / f)
    menu, status, tree, console, title = 26, 24, 380, 170, 26
    p.fillRect(0, 0, w, menu, c["AlternateBase"])
    for i, width in enumerate((40, 44, 46, 62, 40)):       # menu titles
        p.fillRect(14 + i * 74, 8, width, 10, c["Mid"])
    # model tree (left dock)
    p.fillRect(4, menu + 4, tree - 8, h - menu - status - 8, c["Base"])
    p.fillRect(4, menu + 4, tree - 8, title, c["AccentBg"])
    for i in range(9):
        indent = 18 + (i % 3) * 22
        p.fillRect(4 + indent, menu + title + 22 + i * 30, 150 - (i % 4) * 20, 10, c["Mid"])
    # 3-D view (vertical gradient, as the real one)
    view = QRectF(tree, menu + 4, w - tree - 4, h - menu - status - console - 12)
    gradient = QLinearGradient(view.topLeft(), view.bottomLeft())
    gradient.setColorAt(0, c["View3DBackgroundTop"])
    gradient.setColorAt(1, c["View3DBackground"])
    p.fillRect(view, gradient)
    # console (bottom dock)
    top = h - status - console - 4
    p.fillRect(tree, top, w - tree - 4, console, c["Base"])
    p.fillRect(tree, top, w - tree - 4, title, c["AccentBg"])
    for i in range(3):
        p.fillRect(tree + 16, top + title + 18 + i * 24, 260 + 90 * (i % 2), 9, c["Mid"])
    p.fillRect(0, h - status, w, status, c["AlternateBase"])
    p.end()
    image = _blurred(small, QSize(w, h))
    p = QPainter(image)
    p.fillRect(image.rect(), QColor(0, 0, 0, _DIM_ALPHA.get(theme_name, 90)))
    p.end()
    return image


def _shadow(size: QSize) -> QImage:
    """Soft shadow of a rounded card of `size`, with a margin for the blur."""
    m = 24
    f = 6
    small = QImage((size.width() + 2 * m) // f, (size.height() + 2 * m) // f,
                   QImage.Format.Format_ARGB32_Premultiplied)
    small.fill(Qt.GlobalColor.transparent)
    p = QPainter(small)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.scale(1 / f, 1 / f)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor(0, 0, 0, 150))
    p.drawRoundedRect(QRectF(m, m, size.width(), size.height()), 24, 24)
    p.end()
    return _blurred(small, QSize(size.width() + 2 * m, size.height() + 2 * m))


class StartupScreen(QWidget):
    """The window shown at once, maximized, while the application loads."""

    def __init__(self, theme_name: str, title: str = "HarmoLab"):
        super().__init__()
        self.theme_name = theme_name if theme_name in THEMES else "Light"
        self.setWindowTitle(title)
        self._background: QImage | None = None
        self._card: QPixmap | None = None
        self._shadow = _shadow(QSize(CARD_SIZE, CARD_SIZE))
        self.setAttribute(Qt.WidgetAttribute.WA_OpaquePaintEvent, True)
        self._painted_maximized = False

    def resizeEvent(self, event):
        self._background = None          # redrawn at the new size
        super().resizeEvent(event)

    def paintEvent(self, event):
        if self._background is None or self._background.size() != self.size():
            self._background = outline_image(self.size(), self.theme_name)
        ratio = self.devicePixelRatioF()
        if self._card is None or self._card.devicePixelRatio() != ratio:
            self._card = card_pixmap(self.theme_name, ratio)
        p = QPainter(self)
        p.drawImage(0, 0, self._background)
        x = (self.width() - CARD_SIZE) // 2
        y = (self.height() - CARD_SIZE) // 2
        p.drawImage(x - 24, y - 24 + 8, self._shadow)    # shadow slightly below
        p.drawPixmap(x, y, self._card)
        p.end()
        if self.isMaximized() and self.windowHandle() is not None and self.windowHandle().isExposed():
            self._painted_maximized = True

    def show_now(self, timeout: float = 2.0) -> None:
        """Show maximized and wait until the screen is really drawn.

        The event loop is not running yet, and the slow imports come next:
        events are processed until a paint of the maximized, exposed window
        has happened (else Windows shows a blank white window until the
        imports end), then a little longer so that the compositor presents it.
        """
        self.showMaximized()
        app = QApplication.instance()
        deadline = time.monotonic() + timeout
        while not self._painted_maximized and time.monotonic() < deadline:
            app.processEvents(QEventLoop.ProcessEventsFlag.AllEvents, 20)
        settle = time.monotonic() + 0.1
        while time.monotonic() < settle:
            app.processEvents(QEventLoop.ProcessEventsFlag.AllEvents, 20)

    def _keep_on_top(self) -> None:
        """Keep the start-up screen above the other windows, without
        re-creating it (changing Qt window flags would hide and show it)."""
        if sys.platform == "win32":
            try:
                import ctypes
                hwnd_topmost, no_size_move_activate = -1, 0x0001 | 0x0002 | 0x0010
                ctypes.windll.user32.SetWindowPos(int(self.winId()), hwnd_topmost, 0, 0, 0, 0,
                                                  no_size_move_activate)
                return
            except (AttributeError, OSError):
                pass
        self.raise_()

    def hand_over(self, window: QWidget, settle: float = 0.35, timeout: float = 3.0) -> None:
        """Replace the start-up screen with `window`, maximized.

        The window is shown maximized behind the logo, which is kept in front
        until the window is on screen and drawn, its 3-D view (VTK) included,
        and until the opening animation of the system is over (`settle`
        seconds); then the start-up screen closes. Without this, the window
        would show blank for a moment.
        """
        app = QApplication.instance()
        self._keep_on_top()
        window.showMaximized()
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            handle = window.windowHandle()
            if handle is not None and handle.isExposed() and window.isMaximized():
                break
            app.processEvents(QEventLoop.ProcessEventsFlag.AllEvents, 20)
        window.repaint()
        plotter = getattr(window, "plotter", None)
        if plotter is not None:
            plotter.render()
        end = time.monotonic() + settle
        while time.monotonic() < end:
            app.processEvents(QEventLoop.ProcessEventsFlag.AllEvents, 20)
        self.close()
        window.raise_()
        window.activateWindow()
