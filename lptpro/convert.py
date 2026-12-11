# SPDX-License-Identifier: GPL-3.0-or-later
"""MP4 copies of the videos in the backup ("Make MP4 copies" in Album mode).

The original MOV is never changed, moved or deleted. Each MP4 is made in the backup's hidden
temp folder, checked (it must open, have the right length, and its start and end must
decode), and only then put next to its MOV, under a name that doesn't overwrite anything.

What has been converted is written down in <backup>/.lptpro/mp4.json, together with the
list of videos still waiting. That list is saved before the first video starts and after
each one, so a Stop, a closed app or a power cut loses at most the video that was being
worked on; LPT Pro offers to continue next time.

The work is done by the FFmpeg command-line tool (bundled with the Windows version; on
Linux the system's). Videos are written as H.264 + AAC, the format practically every TV,
computer, phone and browser plays. iPhone HDR videos are tone-mapped so they look right on
ordinary screens.
"""
from __future__ import annotations

import datetime as dt
import json
import logging
import os
import shutil
import subprocess
import sys
import threading
import time
from dataclasses import dataclass, field

from PySide6.QtCore import QThread, Signal

from . import BACKUP_META_DIR, TEMP_DIR_NAME
from .backup_index import hide_folder
from .media import set_file_times, video_duration_ms

log = logging.getLogger("transfer")

QUALITIES = {
    "full": "Full size",
    "small": "Smaller (1080p)",
}
SOURCE_EXT = (".mov",)
LIVE_MAX_MS = 4000          # shorter than this: treated as a Live Photo clip, not converted
WORK_DIR = "mp4"            # inside the backup's hidden temp folder


class ConvertError(Exception):
    pass


class ToolsMissing(ConvertError):
    pass


# ---------------------------------------------------------------------------
# Finding the converter
# ---------------------------------------------------------------------------
def _exe(name: str) -> str:
    return name + ".exe" if sys.platform == "win32" else name


def find_tools() -> tuple[str, str] | None:
    """(ffmpeg, ffprobe): bundled with the app first, then the system's."""
    places = []
    env = os.environ.get("LPTPRO_FFMPEG_DIR")
    if env:
        places.append(env)
    if getattr(sys, "frozen", False):
        base = os.path.dirname(sys.executable)
        places += [os.path.join(base, "ffmpeg"), os.path.join(base, "_internal", "ffmpeg"), base]
    places.append(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "ffmpeg"))
    for d in places:
        f, p = os.path.join(d, _exe("ffmpeg")), os.path.join(d, _exe("ffprobe"))
        if os.path.isfile(f) and os.path.isfile(p):
            return f, p
    f, p = shutil.which("ffmpeg"), shutil.which("ffprobe")
    return (f, p) if f and p else None


def child_env() -> dict | None:
    """Surroundings for a program LPT Pro starts. The packaged Linux version points the library
    search at its own bundled libraries; the system's FFmpeg needs the system's instead."""
    if not getattr(sys, "frozen", False) or sys.platform == "win32":
        return None
    env = dict(os.environ)
    for var in ("LD_LIBRARY_PATH", "LD_PRELOAD"):
        orig = env.pop(var + "_ORIG", None)
        if orig is not None:
            env[var] = orig
        else:
            env.pop(var, None)
    return env


def _popen_kwargs() -> dict:
    kw = {"stdin": subprocess.DEVNULL, "env": child_env()}
    if sys.platform == "win32":
        # no console window; below normal priority so the PC (and video playback) stays smooth
        kw["creationflags"] = 0x08000000 | 0x00004000
    return kw


def _run(cmd: list[str], timeout: float = 60) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, capture_output=True, timeout=timeout, **_popen_kwargs())


class Tools:
    """The converter programs, and what this PC can do with them (found out once)."""

    # graphics-card encoders first (much faster), the processor last
    CANDIDATES = (["h264_nvenc", "h264_qsv", "h264_amf", "libx264"] if sys.platform == "win32"
                  else ["h264_nvenc", "libx264"])

    def __init__(self, ffmpeg: str, ffprobe: str):
        self.ffmpeg, self.ffprobe = ffmpeg, ffprobe
        self._encoder = None
        self._zscale = None

    @classmethod
    def find(cls) -> "Tools | None":
        t = find_tools()
        return cls(*t) if t else None

    @property
    def encoder(self) -> str:
        if self._encoder is None:
            self._encoder = "libx264"
            for enc in self.CANDIDATES:
                if self._works(enc):
                    self._encoder = enc
                    break
            log.info("MP4: video encoder %s (%s)", self._encoder, self.ffmpeg)
        return self._encoder

    @property
    def gpu(self) -> bool:
        return self.encoder != "libx264"

    @property
    def can_tonemap(self) -> bool:
        if self._zscale is None:
            try:
                out = _run([self.ffmpeg, "-hide_banner", "-filters"], 20).stdout.decode(errors="replace")
                self._zscale = " zscale " in out and " tonemap " in out
            except Exception:
                self._zscale = False
            if not self._zscale:
                log.warning("MP4: this converter can't tone-map HDR videos; they'll be converted as they are")
        return self._zscale

    def _works(self, enc: str) -> bool:
        try:
            r = _run([self.ffmpeg, "-hide_banner", "-v", "error", "-f", "lavfi", "-i",
                      "color=c=black:s=640x360:r=30:d=0.3", "-frames:v", "5", "-c:v", enc,
                      "-pix_fmt", "yuv420p", "-f", "null", "-"], 30)
            return r.returncode == 0
        except Exception:
            return False


# ---------------------------------------------------------------------------
# One video
# ---------------------------------------------------------------------------
@dataclass
class Probe:
    duration: float = 0.0
    width: int = 0
    height: int = 0
    fps: float = 0.0
    transfer: str = ""
    primaries: str = ""
    matrix: str = ""
    audio: int | None = None          # index among the audio streams
    audio_codec: str = ""
    location: str = ""
    tags: dict = field(default_factory=dict)

    @property
    def hdr(self) -> bool:
        return self.transfer in ("arib-std-b67", "smpte2084")


# sound formats FFmpeg can't decode (newer iPhones add a "spatial audio" track like this)
_UNPLAYABLE_AUDIO = {"", "none", "apac", "unknown"}


def probe(tools: Tools, path: str) -> Probe:
    r = _run([tools.ffprobe, "-v", "error", "-print_format", "json", "-show_streams", "-show_format", path], 60)
    if r.returncode != 0:
        raise ConvertError("This video can't be opened (it may be damaged).")
    info = json.loads(r.stdout or b"{}")
    p = Probe()
    try:
        p.duration = float(info.get("format", {}).get("duration") or 0)
    except ValueError:
        pass
    p.tags = {k.lower(): v for k, v in (info.get("format", {}).get("tags") or {}).items()}
    p.location = p.tags.get("com.apple.quicktime.location.iso6709") or p.tags.get("location") or ""
    video = [s for s in info.get("streams", []) if s.get("codec_type") == "video"
             and not (s.get("disposition") or {}).get("attached_pic")]
    if not video:
        raise ConvertError("This file has no picture to convert.")
    v = video[0]
    p.width, p.height = int(v.get("width") or 0), int(v.get("height") or 0)
    try:
        n, d = (v.get("avg_frame_rate") or "0/1").split("/")
        p.fps = float(n) / float(d) if float(d) else 0.0
    except ValueError:
        pass
    p.transfer = v.get("color_transfer") or ""
    p.primaries = v.get("color_primaries") or ""
    p.matrix = v.get("color_space") or ""
    audio = [s for s in info.get("streams", []) if s.get("codec_type") == "audio"]
    for k, s in enumerate(audio):              # a normal AAC track first, as the player does
        if s.get("codec_name") == "aac":
            p.audio, p.audio_codec = k, "aac"
            break
    else:
        for k, s in enumerate(audio):
            if s.get("codec_name") not in _UNPLAYABLE_AUDIO:
                p.audio, p.audio_codec = k, s.get("codec_name")
                break
    return p


def _video_filters(tools: Tools, p: Probe, quality: str) -> str:
    chain = []
    if p.hdr and tools.can_tonemap:
        tin = p.transfer
        pin = p.primaries or "bt2020"
        mi = p.matrix or "bt2020nc"
        chain += [f"zscale=tin={tin}:pin={pin}:min={mi}:t=linear:npl=100",
                  "format=gbrpf32le", "zscale=p=bt709",
                  "tonemap=tonemap=hable:desat=0",
                  "zscale=t=bt709:m=bt709:r=tv"]
    if quality == "small":
        # the long side at most 1920, the short side follows (even sizes, as H.264 needs)
        chain.append("scale=w='if(gte(iw,ih),min(1920,iw),-2)':h='if(gte(iw,ih),-2,min(1920,ih))'")
    chain.append("format=yuv420p")
    return ",".join(chain)


def _encoder_args(enc: str, quality: str) -> list[str]:
    small = quality == "small"
    if enc == "h264_nvenc":
        return ["-c:v", enc, "-preset", "p5", "-tune", "hq", "-rc", "vbr", "-cq", "25" if small else "19",
                "-b:v", "0", "-profile:v", "high"]
    if enc == "h264_qsv":
        return ["-c:v", enc, "-preset", "medium", "-global_quality", "25" if small else "19", "-profile:v", "high"]
    if enc == "h264_amf":
        q = ["-qp_i", "22", "-qp_p", "24"] if small else ["-qp_i", "17", "-qp_p", "19"]
        return ["-c:v", enc, "-quality", "quality", "-rc", "cqp", *q, "-profile:v", "high"]
    return ["-c:v", "libx264", "-preset", "medium", "-crf", "22" if small else "18", "-profile:v", "high"]


def build_command(tools: Tools, src: str, dst: str, p: Probe, quality: str, enc: str) -> list[str]:
    cmd = [tools.ffmpeg, "-hide_banner", "-nostdin", "-y", "-v", "error", "-progress", "pipe:1", "-nostats",
           "-i", src, "-map", "0:v:0"]
    if p.audio is not None:
        cmd += ["-map", f"0:a:{p.audio}"]
    cmd += ["-vf", _video_filters(tools, p, quality), "-fpsmax", "60"]
    cmd += _encoder_args(enc, quality)
    if p.hdr and tools.can_tonemap:
        cmd += ["-color_primaries", "bt709", "-color_trc", "bt709", "-colorspace", "bt709"]
    if p.audio is not None:
        if p.audio_codec == "aac":
            cmd += ["-c:a", "copy"]
        else:
            cmd += ["-c:a", "aac", "-b:a", "192k"]
    # keep the date taken and the place (also as the common "location" tag)
    cmd += ["-map_metadata", "0", "-movflags", "+faststart+use_metadata_tags"]
    if p.location:
        cmd += ["-metadata", f"location={p.location}"]
    cmd += ["-dn", "-sn", "-f", "mp4", dst]
    return cmd


def verify(tools: Tools, path: str, p: Probe) -> None:
    """The MP4 must open, have the right length, and its start and end must decode."""
    r = _run([tools.ffprobe, "-v", "error", "-print_format", "json", "-show_streams", "-show_format", path], 60)
    if r.returncode != 0:
        raise ConvertError("The new MP4 doesn't open")
    info = json.loads(r.stdout or b"{}")
    streams = info.get("streams", [])
    if not any(s.get("codec_type") == "video" and s.get("codec_name") == "h264" for s in streams):
        raise ConvertError("The new MP4 has no H.264 picture")
    if p.audio is not None and not any(s.get("codec_type") == "audio" for s in streams):
        raise ConvertError("The new MP4 has no sound")
    try:
        got = float(info.get("format", {}).get("duration") or 0)
    except ValueError:
        got = 0.0
    if p.duration and abs(got - p.duration) > max(1.0, p.duration * 0.02):
        raise ConvertError(f"The new MP4 is {got:.1f} s long instead of {p.duration:.1f} s")
    for where in (["-t", "2"], ["-sseof", "-2"]):
        args = [tools.ffmpeg, "-hide_banner", "-v", "error", "-nostdin"]
        args += (where if where[0] == "-sseof" else []) + ["-i", path] + (where if where[0] == "-t" else [])
        r = _run(args + ["-map", "0:v:0", "-f", "null", "-"], 120)
        if r.returncode != 0 or r.stderr.strip():
            raise ConvertError("Part of the new MP4 doesn't play: " + r.stderr.decode(errors="replace")[:200])


# ---------------------------------------------------------------------------
# What has been converted, and what's waiting
# ---------------------------------------------------------------------------
class Mp4Record:
    """<backup>/.lptpro/mp4.json. Paths are relative to the backup folder ("/2024/05/IMG_1.MOV")."""

    def __init__(self, root: str):
        self.root = root
        self.path = os.path.join(root, BACKUP_META_DIR, "mp4.json")
        self.done: dict[str, dict] = {}
        self.failed: dict[str, str] = {}
        self.queue: list[str] = []
        self.quality_of: dict[str, str] = {}     # the size chosen for each waiting video
        self._lock = threading.Lock()
        try:
            with open(self.path, encoding="utf-8") as f:
                d = json.load(f)
            self.done = d.get("done", {})
            self.failed = d.get("failed", {})
            for e in d.get("queue", []):
                self.queue.append(e["path"])
                self.quality_of[e["path"]] = e.get("quality", "full")
        except (OSError, ValueError):
            pass

    def local(self, rel: str) -> str:
        return os.path.join(self.root, rel.lstrip("/").replace("/", os.sep))

    def mp4_of(self, rel: str) -> str | None:
        """The MP4 made from this video, if it's still there."""
        e = self.done.get(rel)
        if e and os.path.isfile(self.local(e["mp4"])):
            return e["mp4"]
        return None

    def add(self, rels: list[str], quality: str) -> int:
        """Put videos on the waiting list (saved right away). Returns how many were new."""
        n = 0
        with self._lock:
            for r in rels:
                if r not in self.queue:
                    self.queue.append(r)
                    n += 1
                self.quality_of[r] = quality
                self.failed.pop(r, None)
        self.save()
        return n

    def forget_queue(self) -> None:
        with self._lock:
            self.queue.clear()
            self.quality_of.clear()
        self.save()

    def finish(self, rel: str) -> None:
        if rel in self.queue:
            self.queue.remove(rel)
        self.quality_of.pop(rel, None)

    def save(self) -> None:
        with self._lock:
            data = {"version": 1, "done": self.done, "failed": self.failed,
                    "queue": [{"path": r, "quality": self.quality_of.get(r, "full")} for r in self.queue]}
            try:
                os.makedirs(os.path.dirname(self.path), exist_ok=True)
                hide_folder(os.path.dirname(self.path))
                tmp = self.path + ".tmp"
                with open(tmp, "w", encoding="utf-8") as f:
                    json.dump(data, f, indent=0)
                    f.flush()
                    os.fsync(f.fileno())
                os.replace(tmp, self.path)
            except OSError:
                log.exception("could not save the MP4 list")


def video_ms(path: str) -> int:
    try:
        with open(path, "rb") as f:
            return video_duration_ms(f)
    except OSError:
        return 0


def mark_mp4_status(root: str, items: list) -> list:
    """Album scan: for each MOV, note its MP4 (extra["mp4"]) and its length; MP4s that are
    copies of a MOV are left out of the list (the MOV's tile stands for both).
    An MP4 with the same name next to a MOV and the same length counts too (made earlier, or
    with another program). Returns the items to show."""
    rec = Mp4Record(root)
    by_dir = {}
    for it in items:
        by_dir.setdefault((it.path.rsplit("/", 1)[0], it.stem.upper()), []).append(it)
    hide = set()
    for e in rec.done.values():
        hide.add(e.get("mp4"))
    for it in items:
        if it.kind != "video" or it.ext not in SOURCE_EXT:
            continue
        ms = video_ms(os.path.join(root, it.path.lstrip("/")))
        if ms:
            it.extra["duration_ms"] = ms
            it.extra.setdefault("duration", ms / 1000)
        mp4 = rec.mp4_of(it.path)
        if not mp4:
            for twin in by_dir.get((it.path.rsplit("/", 1)[0], it.stem.upper()), []):
                if twin.ext == ".mp4":
                    tms = video_ms(os.path.join(root, twin.path.lstrip("/")))
                    if ms and tms and abs(tms - ms) <= 1500:
                        mp4 = twin.path
                        break
        if mp4:
            it.extra["mp4"] = mp4
            hide.add(mp4)
        elif it.path in rec.queue:
            it.extra["mp4_waiting"] = True
    return [i for i in items if i.path not in hide]


def is_live_clip(it) -> bool:
    return bool(it.extra.get("live")) or 0 < it.extra.get("duration_ms", 0) < LIVE_MAX_MS


def wanted(it) -> bool:
    """A video that can get an MP4 copy: a MOV, not a Live Photo clip, not converted yet."""
    return (it.kind == "video" and it.ext in SOURCE_EXT and not is_live_clip(it)
            and not it.extra.get("mp4"))


def rough_estimate(items, gpu: bool, quality: str) -> tuple[int, float]:
    """(bytes, seconds): rough space and time, before anything has been measured."""
    secs = sum(i.extra.get("duration_ms", 0) for i in items) / 1000
    if quality == "small":
        space = sum(min(i.size, i.extra.get("duration_ms", 0) / 1000 * 1_100_000) for i in items)
        speed = 6.0 if gpu else 1.5          # seconds of video per second
    else:
        space = sum(i.size for i in items) * 1.6     # H.264 needs more room than the iPhone's HEVC
        speed = 2.5 if gpu else 0.5
    return int(space), secs / speed


# ---------------------------------------------------------------------------
# The worker
# ---------------------------------------------------------------------------
class ConvertWorker(QThread):
    """Makes MP4 copies of the videos waiting in the record's queue, one or two at a time."""

    progress = Signal(int, int, str, float, float)   # done, total, current name, fraction of it, eta sec
    item_done = Signal(str, str)                     # MOV path, MP4 path (relative to the backup)
    item_failed = Signal(str, str)                   # MOV path, reason
    item_started = Signal(str)                       # MOV path
    finished_all = Signal(int, int, int, bool)       # converted, failed, left, stopped

    MIN_FREE = 2 * 1024 ** 3

    def __init__(self, tools: Tools, root: str, record: Mp4Record):
        super().__init__()
        self.tools, self.root, self.rec = tools, root, record
        self._stop = False
        self._paused = threading.Event()
        self._paused.set()                 # set = running
        self._held = False                 # paused because a video is playing
        self._user_paused = False
        self._procs: dict[int, object] = {}
        self._plock = threading.Lock()
        self._fraction: dict[str, float] = {}
        self._place_lock = threading.Lock()
        self.reason = ""

    # -- controls (from the window) -----------------------------------------------------
    def pause(self, on: bool):
        self._user_paused = on
        self._apply_pause()

    def hold_for_playback(self, on: bool):
        self._held = on
        self._apply_pause()

    @property
    def paused(self) -> bool:
        return self._user_paused

    def _apply_pause(self):
        on = self._user_paused or self._held
        (self._paused.clear if on else self._paused.set)()
        import psutil
        with self._plock:
            for proc in self._procs.values():
                try:
                    p = psutil.Process(proc.pid)
                    p.suspend() if on else p.resume()
                except Exception:
                    pass

    def stop(self):
        self._stop = True
        self._paused.set()
        import psutil
        with self._plock:
            for proc in self._procs.values():
                try:
                    psutil.Process(proc.pid).resume()
                except Exception:
                    pass
                try:
                    proc.kill()
                except Exception:
                    pass

    # -- work ---------------------------------------------------------------------------
    def run(self):
        from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
        work = os.path.join(self.root, TEMP_DIR_NAME, WORK_DIR)
        os.makedirs(work, exist_ok=True)
        hide_folder(os.path.dirname(work))
        _clear(work)                        # unfinished files from a stop or a power cut
        try:
            enc = self.tools.encoder
        except Exception as e:
            enc = "libx264"
            log.warning("MP4: encoder check failed: %s", e)
        at_once = 2 if enc != "libx264" else 1
        lengths: dict[str, float] = {}
        seen: set[str] = set()
        pending: list[str] = []
        done_n = converted = failed = 0
        busy_secs, t_last = 0.0, time.monotonic()
        video_done = 0.0
        running = {}

        def refill():
            # the waiting list can grow while this runs ("add these too")
            with self.rec._lock:
                new = [r for r in self.rec.queue if r not in seen]
            for r in new:
                seen.add(r)
                lengths[r] = video_ms(self.rec.local(r)) / 1000
            pending[:0] = list(reversed(new))
            return len(new)

        refill()
        log.info("MP4: %d videos, %s, %d at a time", len(seen), enc, at_once)
        pool = ThreadPoolExecutor(max_workers=at_once, thread_name_prefix="mp4")
        try:
            while True:
                if not pending and not self._stop:
                    refill()
                while pending and len(running) < at_once and not self._stop:
                    self._paused.wait()
                    if self._stop:
                        break
                    free = _free(self.root)
                    if free is not None and free < self.MIN_FREE:
                        self.reason = "The backup drive is almost full, so making MP4 copies has stopped."
                        log.warning("MP4: stopped, only %d MB free", free // 2 ** 20)
                        self._stop = True
                        break
                    rel = pending.pop()
                    q = self.rec.quality_of.get(rel, "full")
                    running[pool.submit(self._one, rel, work, q, enc)] = (rel, q)
                    self.item_started.emit(rel)
                if not running:
                    break
                finished, _ = wait(list(running), timeout=0.5, return_when=FIRST_COMPLETED)
                now = time.monotonic()
                if self._paused.is_set():
                    busy_secs += now - t_last
                t_last = now
                for fut in finished:
                    rel, quality = running.pop(fut)
                    self._fraction.pop(rel, None)
                    try:
                        mp4 = fut.result()
                    except _Stopped:
                        continue                         # stays in the queue for next time
                    except Exception as e:
                        done_n += 1
                        failed += 1
                        why = str(e) or e.__class__.__name__
                        log.warning("MP4 failed %s: %s", rel, why)
                        with self.rec._lock:
                            self.rec.failed[rel] = why
                            self.rec.finish(rel)
                        self.rec.save()
                        self.item_failed.emit(rel, why)
                        continue
                    done_n += 1
                    converted += 1
                    with self.rec._lock:
                        self.rec.done[rel] = {"mp4": mp4, "quality": quality,
                                              "size": os.path.getsize(self.rec.local(rel)),
                                              "when": dt.datetime.now().isoformat(timespec="seconds")}
                        self.rec.failed.pop(rel, None)
                        self.rec.finish(rel)
                    self.rec.save()
                    video_done += lengths.get(rel, 0)
                    self.item_done.emit(rel, mp4)
                # progress: how far, and how long is left at the speed so far
                part = sum(self._fraction.get(r, 0) * lengths.get(r, 0) for r, _ in running.values())
                did = video_done + part
                rate = did / busy_secs if busy_secs > 5 and did > 0 else 0
                eta = (sum(lengths.values()) - did) / rate if rate else 0
                total = len(seen)
                current = next(iter(running.values()), ("", ""))[0]
                frac = self._fraction.get(current, 0)
                self.progress.emit(done_n, total, os.path.basename(current), frac, max(0.0, eta))
        finally:
            pool.shutdown(wait=True, cancel_futures=True)
            _clear(work)
            for d in (work, os.path.dirname(work)):     # leave no empty working folders behind
                try:
                    os.rmdir(d)
                except OSError:
                    pass
        left = len(self.rec.queue)
        log.info("MP4: %d made, %d failed, %d left%s", converted, failed, left, " (stopped)" if self._stop else "")
        self.finished_all.emit(converted, failed, left, self._stop)

    def _one(self, rel: str, work: str, quality: str, enc: str) -> str:
        src = self.rec.local(rel)
        if not os.path.isfile(src):
            raise ConvertError("The video isn't in the backup folder any more")
        p = probe(self.tools, src)
        stem = os.path.splitext(os.path.basename(src))[0]
        part = os.path.join(work, f"{threading.get_ident()}-{stem}.mp4.part")
        cmd = build_command(self.tools, src, part, p, quality, enc)
        try:
            self._encode(rel, cmd, p, enc != "libx264")
        except ConvertError:
            if enc != "libx264" and not self._stop:
                # the graphics card refused this one: do it on the processor instead
                log.info("MP4: %s failed with %s, trying the processor", rel, enc)
                cmd = build_command(self.tools, src, part, p, quality, "libx264")
                self._encode(rel, cmd, p, False)
            else:
                raise
        try:
            self._paused.wait()                 # paused: don't start the check either
            if self._stop:
                raise _Stopped()
            verify(self.tools, part, p)
            folder = os.path.dirname(src)
            with self._place_lock:
                dest = _free_name(folder, stem + ".MP4")
                shutil.move(part, dest)
            try:
                set_file_times(dest, dt.datetime.fromtimestamp(os.stat(src).st_mtime))
            except Exception:
                log.debug("could not set dates on %s", dest, exc_info=True)
            return "/" + os.path.relpath(dest, self.root).replace(os.sep, "/")
        finally:
            if os.path.exists(part):
                os.remove(part)                 # our own unfinished file, never the user's

    def _encode(self, rel: str, cmd: list[str], p: Probe, gpu: bool) -> None:
        if self._stop:
            raise _Stopped()
        log.debug("MP4: %s", " ".join(cmd))
        proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, **_popen_kwargs())
        with self._plock:
            self._procs[id(proc)] = proc
        if sys.platform != "win32":
            try:
                import psutil
                psutil.Process(proc.pid).nice(10)
            except Exception:
                pass
        if not self._paused.is_set():
            self._apply_pause()
        err = []
        t = threading.Thread(target=lambda: err.append(proc.stderr.read()), daemon=True)
        t.start()
        try:
            for line in proc.stdout:
                line = line.decode(errors="replace").strip()
                if line.startswith("out_time_us=") or line.startswith("out_time_ms="):
                    try:
                        secs = int(line.split("=", 1)[1]) / 1e6
                    except ValueError:
                        continue
                    if p.duration:
                        self._fraction[rel] = min(1.0, max(0.0, secs / p.duration))
            proc.wait()
        finally:
            with self._plock:
                self._procs.pop(id(proc), None)
            t.join(5)
        if self._stop:
            raise _Stopped()
        if proc.returncode != 0:
            msg = (err[0] if err else b"").decode(errors="replace").strip().splitlines()
            raise ConvertError("The converter stopped with an error" + (f": {msg[-1][:200]}" if msg else ""))


class _Stopped(Exception):
    pass


def _free(path: str) -> int | None:
    try:
        return shutil.disk_usage(path).free
    except OSError:
        return None


def _free_name(folder: str, name: str) -> str:
    stem, ext = os.path.splitext(name)
    cand, k = os.path.join(folder, name), 1
    while os.path.exists(cand):
        cand = os.path.join(folder, f"{stem} ({k}){ext}")
        k += 1
    return cand


def _clear(work: str) -> None:
    try:
        for n in os.listdir(work):
            if n.endswith(".part"):
                try:
                    os.remove(os.path.join(work, n))
                except OSError:
                    pass
    except OSError:
        pass
