# SPDX-License-Identifier: GPL-3.0-or-later
"""Making MP4 copies, the parts you see: the "Make MP4 copies" window, the progress strip
(shown in both modes, above the status bar), and "continue where you left off"."""
from __future__ import annotations

import logging
import os
import shutil
import sys

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (QButtonGroup, QDialog, QFrame, QHBoxLayout, QLabel, QMessageBox,
                               QProgressBar, QPushButton, QRadioButton, QVBoxLayout)

from . import convert as C

log = logging.getLogger("transfer")


def human_bytes(n: float) -> str:
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if n < 1024 or unit == "TB":
            return f"{n:.0f} {unit}" if unit in ("B", "KB") else f"{n:.1f} {unit}"
        n /= 1024


def human_time(secs: float) -> str:
    secs = int(secs)
    if secs < 90:
        return "about a minute" if secs > 30 else "less than a minute"
    m = round(secs / 60)
    if m < 60:
        return f"about {m} min"
    h, m = divmod(m, 60)
    if h >= 24:
        d, h = divmod(h, 24)
        return f"about {d} day{'s' if d != 1 else ''} {h} h"
    return f"about {h} h {m:02d} min"


def missing_tools_text() -> str:
    if sys.platform == "win32" and getattr(sys, "frozen", False):
        return ("The video converter that comes with LPT Pro is missing. Installing LPT Pro again "
                "puts it back.")
    if sys.platform.startswith("linux"):
        return ("LPT Pro uses the free FFmpeg video converter, which isn't installed. Install it "
                "(in a terminal: sudo apt install ffmpeg), then try again.")
    return ("LPT Pro uses the free FFmpeg video converter, which wasn't found. Install it (so that "
            "\"ffmpeg\" and \"ffprobe\" can be run), then try again.")


class Mp4Dialog(QDialog):
    """Which videos, which size, and an honest word about how long it takes."""

    def __init__(self, parent, all_items, selected_items, tools, live_skipped, free):
        super().__init__(parent)
        self.setWindowTitle("Make MP4 copies")
        self.all_items, self.selected_items, self.tools = all_items, selected_items, tools
        self.free = free
        v = QVBoxLayout(self)
        v.setContentsMargins(20, 18, 20, 16)
        v.setSpacing(10)
        head = QLabel("MP4 copies play on practically any TV, computer, phone or browser. Your MOV "
                      "originals stay exactly as they are; each MP4 is saved next to its MOV, with the "
                      "same date and place.")
        head.setWordWrap(True)
        v.addWidget(head)

        v.addWidget(QLabel("Which videos", objectName="sectionTitle"))
        self.which = QButtonGroup(self)
        self.r_all = QRadioButton(f"All videos that don’t have an MP4 yet ({len(all_items):,}"
                                  f"{', ' + _length(all_items) if all_items else ''})")
        self.r_sel = QRadioButton(f"Only the selected ones ({len(selected_items):,}"
                                  f"{', ' + _length(selected_items) if selected_items else ''})")
        for b in (self.r_sel, self.r_all):
            self.which.addButton(b)
        self.r_sel.setEnabled(bool(selected_items))
        (self.r_sel if selected_items else self.r_all).setChecked(True)
        self.r_all.setEnabled(bool(all_items))
        v.addWidget(self.r_all)
        v.addWidget(self.r_sel)
        if live_skipped:
            note = QLabel(f"Live Photo clips (and other clips under {C.LIVE_MAX_MS // 1000} seconds) are left "
                          f"as they are: {live_skipped:,} of them.", objectName="muted")
            note.setWordWrap(True)
            v.addWidget(note)

        v.addWidget(QLabel("Size", objectName="sectionTitle"))
        self.size = QButtonGroup(self)
        self.r_full = QRadioButton("Full size: same resolution and quality as the original (bigger files)")
        self.r_small = QRadioButton("Smaller (1080p): about a quarter of the space; great for TVs, "
                                    "sharing and the web")
        self.size.addButton(self.r_full)
        self.size.addButton(self.r_small)
        want = parent.settings.value("mp4_quality", "full") if hasattr(parent, "settings") else "full"
        (self.r_small if want == "small" else self.r_full).setChecked(True)
        v.addWidget(self.r_full)
        v.addWidget(self.r_small)

        self.warn = QLabel("", objectName="warnBox")
        self.warn.setWordWrap(True)
        v.addWidget(self.warn)
        self.space = QLabel("", objectName="muted")
        self.space.setWordWrap(True)
        v.addWidget(self.space)

        buttons = QHBoxLayout()
        buttons.addStretch(1)
        cancel = QPushButton("Cancel")
        cancel.clicked.connect(self.reject)
        self.go = QPushButton("Start", objectName="primary")
        self.go.setDefault(True)
        self.go.clicked.connect(self._accept)
        buttons.addWidget(cancel)
        buttons.addWidget(self.go)
        v.addLayout(buttons)
        for b in (self.r_all, self.r_sel, self.r_full, self.r_small):
            b.toggled.connect(self._update)
        self.setMinimumWidth(600)
        self._update()

    @property
    def quality(self) -> str:
        return "small" if self.r_small.isChecked() else "full"

    @property
    def items(self):
        return self.selected_items if self.r_sel.isChecked() else self.all_items

    def _update(self, *_):
        items = self.items
        space, secs = C.rough_estimate(items, self.tools.gpu, self.quality)
        how = "with the graphics card" if self.tools.gpu else "with the processor"
        self.warn.setText(
            f"⚠ Making MP4 copies takes much longer than copying: {human_time(secs)} for these "
            f"on this PC ({how}). It runs in the background at low priority and waits while you watch "
            f"a video. You can pause or stop at any time, even close LPT Pro: finished MP4s are kept, "
            f"and it continues where it left off.")
        too_big = self.free is not None and space > self.free
        self.space.setText(
            (f"⚠ Not enough space: needs about {human_bytes(space)}, and only {human_bytes(self.free)} is free "
             f"on the backup drive." if too_big else
             f"Needs about {human_bytes(space)} of extra space"
             + (f" ({human_bytes(self.free)} free on the backup drive)." if self.free is not None else ".")))
        self.go.setEnabled(bool(items) and not too_big)
        self.go.setText(f"Make {len(items):,} MP4 cop{'y' if len(items) == 1 else 'ies'}")

    def _accept(self):
        if hasattr(self.parent(), "settings"):
            self.parent().settings.setValue("mp4_quality", self.quality)
        self.accept()


def _length(items) -> str:
    secs = sum(i.extra.get("duration_ms", 0) for i in items) / 1000
    if secs < 60:
        return f"{secs:.0f} s of video"
    m = round(secs / 60)
    return f"{m} min of video" if m < 60 else f"{m // 60} h {m % 60:02d} min of video"


class Mp4Panel(QFrame):
    """The strip above the status bar while MP4 copies are being made (or are waiting)."""

    changed = Signal(str, str)        # MOV path, then: MP4 path, "" waiting, "*" being made, "-" off the list

    def __init__(self, window):
        super().__init__(objectName="mp4bar")
        self.window_ = window
        self.worker = None
        self.root = None
        self.tools = None
        self.rec = None
        self._playing = False
        h = QHBoxLayout(self)
        h.setContentsMargins(16, 6, 16, 6)
        self.label = QLabel("")
        self.bar = QProgressBar(objectName="copyBar")
        self.bar.setTextVisible(False)
        self.bar.setFixedHeight(8)
        self.bar.setFixedWidth(220)
        self.pause_btn = QPushButton("Pause")
        self.pause_btn.clicked.connect(self.toggle_pause)
        self.stop_btn = QPushButton("Stop")
        self.stop_btn.setToolTip("Stop for now. Finished MP4s are kept; the rest can be continued later.")
        self.stop_btn.clicked.connect(self.stop)
        self.go_btn = QPushButton("Continue", objectName="primary")
        self.go_btn.clicked.connect(self.resume_waiting)
        self.later_btn = QPushButton("Later")
        self.later_btn.clicked.connect(self.hide)
        self.forget_btn = QPushButton("Forget them")
        self.forget_btn.setToolTip("Take them off the list (nothing is deleted)")
        self.forget_btn.clicked.connect(self.forget)
        h.addWidget(QLabel("\U0001F39E"))
        h.addWidget(self.label, 1)
        h.addWidget(self.bar)
        for b in (self.pause_btn, self.stop_btn, self.go_btn, self.later_btn, self.forget_btn):
            h.addWidget(b)
        self.hide()

    @property
    def running(self) -> bool:
        return self.worker is not None and self.worker.isRunning()

    # -- start ------------------------------------------------------------------------
    def find_tools(self) -> bool:
        if self.tools is None:
            self.tools = C.Tools.find()
        if self.tools is None:
            QMessageBox.information(self.window_, "Video converter not found", missing_tools_text())
            return False
        return True

    def add(self, root: str, rels: list[str], quality: str) -> None:
        """Put videos on the list and start (or let the running job pick them up)."""
        if self.rec is None or self.root != root:
            self.root, self.rec = root, C.Mp4Record(root)
        self.rec.add(rels, quality)
        for r in rels:
            self.changed.emit(r, "")
        if not self.running:
            self._start()

    def _start(self):
        if not self.find_tools():
            return
        self.worker = C.ConvertWorker(self.tools, self.root, self.rec)
        self.worker.progress.connect(self._on_progress)
        self.worker.item_done.connect(lambda r, m: self.changed.emit(r, m))
        self.worker.item_failed.connect(self._on_failed)
        self.worker.item_started.connect(lambda r: self.changed.emit(r, "*"))
        self.worker.finished_all.connect(self._on_finished)
        self.failed = []
        self._show_running(f"Getting ready to make {len(self.rec.queue):,} MP4 copies…")
        self.worker.hold_for_playback(self._playing)
        self.worker.start()

    def _show_running(self, text):
        self.label.setText(text)
        self.bar.setRange(0, 0)
        self.bar.show()
        self.pause_btn.setText("Pause")
        for b, on in ((self.pause_btn, True), (self.stop_btn, True), (self.go_btn, False),
                      (self.later_btn, False), (self.forget_btn, False)):
            b.setVisible(on)
        self.show()

    # -- waiting from last time ---------------------------------------------------------
    def check_waiting(self, root: str) -> None:
        """App start (or a new backup folder): offer to continue an unfinished list."""
        if self.running or not root or not os.path.isdir(root):
            return
        self.root, self.rec = root, C.Mp4Record(root)
        left = [r for r in self.rec.queue if os.path.isfile(self.rec.local(r))]
        if len(left) != len(self.rec.queue):
            self.rec.queue = left
            self.rec.save()
        if not left:
            self.hide()
            return
        self.label.setText(f"{len(left):,} video{'s are' if len(left) != 1 else ' is'} still waiting for "
                           f"an MP4 copy (from last time). Continue where it left off?")
        self.bar.hide()
        self.later_btn.setText("Later")
        for b, on in ((self.pause_btn, False), (self.stop_btn, False), (self.go_btn, True),
                      (self.later_btn, True), (self.forget_btn, True)):
            b.setVisible(on)
        self.show()

    def resume_waiting(self):
        if self.rec and self.rec.queue and not self.running:
            self._start()

    def forget(self):
        if self.rec:
            rels = list(self.rec.queue)
            self.rec.forget_queue()
            for r in rels:
                self.changed.emit(r, "-")
        self.hide()

    # -- while running ------------------------------------------------------------------
    def toggle_pause(self):
        if not self.running:
            return
        on = not self.worker.paused
        self.worker.pause(on)
        self.pause_btn.setText("Continue" if on else "Pause")
        if on:
            self.label.setText(self.label.text().split("  ·  ")[0] + "  ·  paused")

    def hold_for_playback(self, playing: bool):
        """A video is playing: playback comes first, conversion waits."""
        self._playing = playing
        if self.running:
            self.worker.hold_for_playback(playing)

    def stop(self):
        if self.running:
            self.label.setText("Stopping… (finished MP4s are kept)")
            self.stop_btn.setEnabled(False)
            self.pause_btn.setEnabled(False)
            self.worker.stop()

    def shutdown(self) -> None:
        """Closing LPT Pro: stop the converter at once; the rest waits for next time."""
        if self.running:
            self.worker.stop()
            self.worker.wait(15000)

    def _on_progress(self, done, total, name, frac, eta):
        if self.worker is None or self.worker.paused:
            return
        self.bar.setRange(0, max(1, total * 100))
        self.bar.setValue(int((done + frac) * 100))
        text = f"Making MP4 copies: {done:,} of {total:,} done"
        if name:
            text += f"  ·  {name} {frac * 100:.0f}%"
        if eta:
            text += f"  ·  {human_time(eta)} left"
        if self._playing:
            text += "  ·  waiting while a video plays"
        self.label.setText(text)

    def _on_failed(self, rel, why):
        self.failed.append((rel, why))
        self.changed.emit(rel, "-")

    def _on_finished(self, made, failed, left, stopped):
        w, self.worker = self.worker, None
        self.stop_btn.setEnabled(True)
        self.pause_btn.setEnabled(True)
        reason = getattr(w, "reason", "")
        parts = [f"{made:,} MP4 cop{'y' if made == 1 else 'ies'} made and checked"]
        if failed:
            parts.append(f"{failed:,} couldn’t be converted (see the log)")
        if left:
            parts.append(f"{left:,} still waiting")
        self.label.setText(("Stopped: " if stopped else "Done: ") + ", ".join(parts) + "."
                           + (f"  {reason}" if reason else ""))
        self.bar.hide()
        for b, on in ((self.pause_btn, False), (self.stop_btn, False), (self.go_btn, bool(left)),
                      (self.later_btn, True), (self.forget_btn, bool(left))):
            b.setVisible(on)
        self.later_btn.setText("OK" if not left else "Later")
        for rel, why in self.failed:
            log.warning("MP4 not made for %s: %s", rel, why)
