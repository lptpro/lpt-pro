# SPDX-License-Identifier: GPL-3.0-or-later
"""What kind of drive a folder is on, so PC-to-PC copies can pick a sensible pace.

kind(path) -> "ssd", "hdd", "usb", "network" or "unknown". Only asks the system; never
reads or writes any files. Anything that can't be found out is "unknown".
"""
from __future__ import annotations

import logging
import os
import sys

log = logging.getLogger(__name__)

SLOW = ("hdd", "usb", "network")


def kind(path: str) -> str:
    try:
        if sys.platform == "win32":
            return _windows(path)
        if sys.platform.startswith("linux"):
            return _linux(path)
    except Exception:
        log.debug("drive kind of %s", path, exc_info=True)
    return "unknown"


# -- Windows ----------------------------------------------------------------
def _windows(path: str) -> str:
    import ctypes
    from ctypes import wintypes

    full = os.path.abspath(path)
    if full.startswith("\\\\"):
        return "network"
    root = os.path.splitdrive(full)[0] + "\\"
    k32 = ctypes.windll.kernel32
    k32.GetDriveTypeW.argtypes = [wintypes.LPCWSTR]
    t = k32.GetDriveTypeW(root)
    if t == 4:          # DRIVE_REMOTE
        return "network"
    if t == 2:          # DRIVE_REMOVABLE (USB sticks, SD cards)
        return "usb"
    if t != 3:          # not DRIVE_FIXED
        return "unknown"

    k32.CreateFileW.restype = wintypes.HANDLE
    k32.CreateFileW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p,
                                wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE]
    k32.DeviceIoControl.argtypes = [wintypes.HANDLE, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD,
                                    ctypes.c_void_p, wintypes.DWORD, ctypes.POINTER(wintypes.DWORD),
                                    ctypes.c_void_p]
    k32.CloseHandle.argtypes = [wintypes.HANDLE]
    # no access rights needed just to ask about the device
    h = k32.CreateFileW("\\\\.\\" + root[:2], 0, 3, None, 3, 0, None)
    if h in (None, wintypes.HANDLE(-1).value):
        return "unknown"
    try:
        IOCTL_STORAGE_QUERY_PROPERTY = 0x2D1400

        def query(prop_id: int, size: int) -> bytes | None:
            q = (ctypes.c_uint32 * 3)(prop_id, 0, 0)       # PropertyId, PropertyStandardQuery
            out = ctypes.create_string_buffer(size)
            got = wintypes.DWORD()
            ok = k32.DeviceIoControl(h, IOCTL_STORAGE_QUERY_PROPERTY, q, ctypes.sizeof(q),
                                     out, size, ctypes.byref(got), None)
            return out.raw[:got.value] if ok else None

        dev = query(0, 1024)                # StorageDeviceProperty: BusType at offset 28
        if dev and len(dev) >= 32:
            bus = int.from_bytes(dev[28:32], "little")
            if bus in (7, 0xC):             # USB, SD
                return "usb"
            if bus in (0x11,):              # NVMe
                return "ssd"
        seek = query(7, 12)                 # StorageDeviceSeekPenaltyProperty
        if seek and len(seek) >= 9:
            return "hdd" if seek[8] else "ssd"
        return "unknown"
    finally:
        k32.CloseHandle(h)


# -- Linux ------------------------------------------------------------------
_NETWORK_FS = ("nfs", "nfs4", "cifs", "smb3", "smbfs", "fuse.sshfs", "fuse.rclone", "9p", "davfs")


def _linux(path: str) -> str:
    full = os.path.realpath(path)
    best, fstype = "", ""
    with open("/proc/self/mounts") as f:
        for line in f:
            parts = line.split()
            if len(parts) >= 3:
                mnt = parts[1].replace("\\040", " ")
                if (full == mnt or full.startswith(mnt.rstrip("/") + "/")) and len(mnt) >= len(best):
                    best, fstype = mnt, parts[2]
    if fstype in _NETWORK_FS or fstype.startswith("fuse.gvfs"):
        return "network"
    st = os.stat(full)
    sys_dev = os.path.realpath(f"/sys/dev/block/{os.major(st.st_dev)}:{os.minor(st.st_dev)}")
    if not os.path.isdir(sys_dev):
        return "unknown"
    if "/usb" in sys_dev:
        return "usb"
    disk = sys_dev if os.path.exists(os.path.join(sys_dev, "queue")) else os.path.dirname(sys_dev)
    try:
        with open(os.path.join(disk, "removable")) as f:
            if f.read().strip() == "1":
                return "usb"
    except OSError:
        pass
    try:
        with open(os.path.join(disk, "queue", "rotational")) as f:
            return "hdd" if f.read().strip() == "1" else "ssd"
    except OSError:
        return "unknown"


def slowest(*paths: str) -> str:
    """The slower of several drives (a copy only goes as fast as its slowest end)."""
    kinds = [kind(p) for p in paths if p]
    for k in ("network", "usb", "hdd", "unknown", "ssd"):
        if k in kinds:
            return k
    return "unknown"
