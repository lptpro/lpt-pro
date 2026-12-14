# SPDX-License-Identifier: GPL-3.0-or-later
"""Can this PC use the graphics-card (OpenGL) video display?

On some Linux setups OpenGL can't start ("Could not initialize GLX"). Qt then ends the whole
program instead of reporting an error, so this is tried once in a separate, short-lived copy of
LPT Pro. If that copy fails, the viewer draws videos itself instead (no graphics card needed).
The answer is remembered per version.
"""
from __future__ import annotations

import logging
import os
import subprocess
import sys

from . import __version__

log = logging.getLogger("transfer")


def _command() -> list[str]:
    if getattr(sys, "frozen", False):
        return [sys.executable, "--display-check"]
    return [sys.executable, "-m", "lptpro", "--display-check"]


def gpu_display_ok(settings) -> bool:
    if sys.platform == "win32":
        return True                       # always fine there
    if os.environ.get("QT_QPA_PLATFORM") == "offscreen":
        return True                       # tests
    if os.environ.get("QT_XCB_GL_INTEGRATION") == "none":
        return False                      # OpenGL switched off for this run (Linux default)
    key = f"gpu_display_ok/{__version__}"
    known = settings.value(key, "")
    if known in ("yes", "no"):
        return known == "yes"
    try:
        env = dict(os.environ)
        env.pop("QT_XCB_GL_INTEGRATION", None)     # the check must try the real thing
        kw = {"capture_output": True, "timeout": 25, "stdin": subprocess.DEVNULL, "env": env}
        r = subprocess.run(_command(), **kw)
        ok = r.returncode == 0 and b"display ok" in r.stdout
        if not ok:
            log.warning("graphics-card video display unavailable (exit %s): %s", r.returncode,
                        (r.stderr or b"").decode(errors="replace").strip().splitlines()[-3:])
    except Exception as e:
        log.warning("display check failed to run: %s", e)
        ok = False
    settings.setValue(key, "yes" if ok else "no")
    log.info("graphics-card video display: %s", "yes" if ok else "no, the viewer draws videos itself")
    return ok


def run_check() -> int:
    """The separate copy: open the video display briefly. Crashes if OpenGL can't start."""
    from PySide6.QtCore import QTimer, QUrl
    from PySide6.QtGui import QColor
    from PySide6.QtQuick import QQuickView
    from PySide6.QtWidgets import QApplication
    app = QApplication(sys.argv[:1])
    view = QQuickView()
    view.setColor(QColor("black"))
    view.setSource(QUrl.fromLocalFile(os.path.join(os.path.dirname(__file__), "video.qml")))
    if view.status() != QQuickView.Ready:
        return 2
    view.resize(64, 64)
    view.setOpacity(0.0)
    view.show()
    done = {"ok": False}
    view.frameSwapped.connect(lambda: done.update(ok=True))
    QTimer.singleShot(2500, app.quit)
    view.frameSwapped.connect(lambda: QTimer.singleShot(50, app.quit))
    app.exec()
    view.close()
    print("display ok" if done["ok"] else "display not drawn")
    return 0 if done["ok"] else 3
