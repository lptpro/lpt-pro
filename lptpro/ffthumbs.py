# SPDX-License-Identifier: GPL-3.0-or-later
"""Video tiles for Album mode, made by the FFmpeg command-line tool.

The files are on the PC, so a separate program can read them directly. That is quick, and
whatever goes wrong with one video (a damaged file, a graphics driver problem) stays in that
program: LPT Pro itself keeps running. Same calls as VideoThumbnailer, so Album mode can use
either one; this one is used whenever the FFmpeg tools are there.
"""
from __future__ import annotations

import collections
import logging
import os
import subprocess
import sys
import threading

from PySide6.QtCore import QObject, QThread, Signal

from .media import video_duration_ms

log = logging.getLogger("transfer")


class _Worker(QThread):
    def __init__(self, owner):
        super().__init__()
        self.owner = owner

    def run(self):
        from .jobs import background_priority
        background_priority()
        o = self.owner
        while True:
            with o._cv:
                while not o._stop and (o._paused or not (o._stack or (o._pf and not o._pf_paused))):
                    o._cv.wait()
                if o._stop:
                    return
                if o._stack:
                    item, wanted = o._stack.pop(), True
                    o._queued.discard(item.path)
                else:
                    item, wanted = o._pf.popleft(), False
            o._make(item, wanted)


class FfmpegThumbs(QObject):
    ready = Signal(str, bytes, int)        # path, JPEG bytes (b"" if none), duration ms
    prefetch_progress = Signal(int, int)   # done, total
    WORKERS = 2

    def __init__(self, ffmpeg: str, local, cache_path, parent=None):
        super().__init__(parent)
        self.ffmpeg, self.local, self.cache_path = ffmpeg, local, cache_path
        self._cv = threading.Condition()
        self._stack: list = []
        self._queued: set[str] = set()
        self._pf: collections.deque = collections.deque()
        self._pf_all: set[str] = set()
        self._pf_done: set[str] = set()
        self._pf_paused = False
        self._paused = False
        self._stop = False
        self._workers = [_Worker(self) for _ in range(self.WORKERS)]
        for w in self._workers:
            w.start()

    # -- the same calls as VideoThumbnailer ------------------------------------------------
    def request(self, item):
        with self._cv:
            if item.path in self._queued:
                self._stack = [x for x in self._stack if x.path != item.path]
            self._queued.add(item.path)
            self._stack.append(item)              # on screen now: first
            if len(self._stack) > 300:
                for old in self._stack[:-300]:
                    self._queued.discard(old.path)
                self._stack = self._stack[-300:]
            self._cv.notify()

    def prefetch(self, items):
        with self._cv:
            self._pf = collections.deque(i for i in items if i.kind == "video")
            self._pf_all = {i.path for i in self._pf}
            self._pf_done = set()
            self._cv.notify_all()
        self.prefetch_progress.emit(0, len(self._pf_all))

    def add_prefetch(self, item):
        with self._cv:
            if item.path in self._pf_all:
                return
            self._pf.append(item)
            self._pf_all.add(item.path)
            self._cv.notify()

    def pause_prefetch(self, on: bool):
        with self._cv:
            self._pf_paused = on
            self._cv.notify_all()

    def pause(self, on: bool):
        """A video is playing: make no tiles until it stops (playback comes first)."""
        with self._cv:
            self._paused = on
            self._cv.notify_all()

    def stop(self):
        with self._cv:
            self._stop = True
            self._stack.clear()
            self._pf.clear()
            self._cv.notify_all()
        for w in self._workers:
            w.wait(5000)

    # -- one tile --------------------------------------------------------------------------
    def _make(self, item, wanted):
        from .jobs import write_atomic
        cp = self.cache_path(item)
        data, duration = b"", 0
        try:
            if os.path.exists(cp):
                with open(cp, "rb") as f:
                    data = f.read()
                try:
                    with open(cp + ".dur", "rb") as f:
                        duration = int(f.read() or 0)
                except (OSError, ValueError):
                    pass
            else:
                src = self.local(item)
                with open(src, "rb") as f:
                    duration = video_duration_ms(f)
                # a moment in (the very first frame is often dark), or the start for short clips
                at = "1" if duration >= 2500 else "0"
                data = self._frame(src, at) or (self._frame(src, "0") if at != "0" else b"")
                write_atomic(cp, data)
                write_atomic(cp + ".dur", str(duration).encode())
        except Exception:
            log.debug("video tile failed for %s", item.path, exc_info=True)
        with self._cv:
            if item.path in self._pf_all and item.path not in self._pf_done:
                self._pf_done.add(item.path)
                n, total = len(self._pf_done), len(self._pf_all)
            else:
                n = total = None
        if wanted:          # on screen: show it (background ones are only saved for later)
            self.ready.emit(item.path, data, duration)
        if n is not None and (n % 5 == 0 or n == total):
            self.prefetch_progress.emit(n, total)

    def _frame(self, src: str, at: str) -> bytes:
        cmd = [self.ffmpeg, "-hide_banner", "-nostdin", "-v", "error", "-ss", at, "-i", src,
               "-frames:v", "1", "-vf", "scale=320:320:force_original_aspect_ratio=decrease",
               "-f", "image2pipe", "-c:v", "mjpeg", "-q:v", "4", "-"]
        from .convert import child_env
        kw = {"stdin": subprocess.DEVNULL, "capture_output": True, "timeout": 30, "env": child_env()}
        if sys.platform == "win32":
            kw["creationflags"] = 0x08000000 | 0x00004000      # no window, below normal priority
        try:
            r = subprocess.run(cmd, **kw)
        except (OSError, subprocess.TimeoutExpired):
            return b""
        out = r.stdout or b""
        return out if out.startswith(b"\xff\xd8") else b""
