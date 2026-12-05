"""Corne clock sync: sends this PC's local time to the keyboard's screens.

The left half exposes a vendor raw HID interface (usage page 0xFF60, usage 0x61,
32-byte reports) over USB and Bluetooth; it shows up on Windows as an extra HID
device either way. This script finds it, sends the time as soon as it appears, then
once a minute (just after each minute flips), and again after the PC wakes up or the
clock jumps. The left half passes the time on to the right half, which shows it.

    pythonw tools/clock_sync.pyw            run in the background (normal mode)
    python  tools/clock_sync.pyw --list     show what it finds, send nothing
    python  tools/clock_sync.pyw --once     send the time once and exit

Needs the `hidapi` package (setup.ps1 installs it into
%LOCALAPPDATA%\\corne-cheatsheet\\venv). Log: %LOCALAPPDATA%\\corne-cheatsheet\\clock_sync.log

Message (output report, no report ID, 32 bytes, rest zero):
    [0] 'T'  [1] version 1  [2..5] seconds since local midnight (uint32 LE)  [6] weekday (0 = Monday)
"""
import argparse
import ctypes
import ctypes.wintypes as wt
import datetime as dt
import logging
import logging.handlers
import os
import struct
import sys
import time

VID, PID = 0x1D50, 0x615E          # ZMK defaults, used over USB and in the BLE PnP ID
USAGE_PAGE, USAGE = 0xFF60, 0x61   # screens/src/cs_raw_hid.c
REPORT_SIZE = 32
SCAN_S = 5                         # how often to look for the keyboard
DATA = os.path.join(os.environ.get("LOCALAPPDATA", os.path.expanduser("~")), "corne-cheatsheet")
LOG_PATH = os.path.join(DATA, "clock_sync.log")

log = logging.getLogger("clock_sync")


def time_message(now=None):
    now = now or dt.datetime.now()
    secs = now.hour * 3600 + now.minute * 60 + now.second
    body = b"T" + bytes([1]) + struct.pack("<I", secs) + bytes([now.weekday()])
    return body.ljust(REPORT_SIZE, b"\0")


def find_interfaces(hid):
    """Raw HID interfaces of the Corne (one per USB / Bluetooth connection)."""
    return [d for d in hid.enumerate(VID, PID)
            if d.get("usage_page") == USAGE_PAGE and d.get("usage") == USAGE]


def send(hid, info, msg):
    h = hid.device()
    try:
        h.open_path(info["path"])
        n = h.write(b"\0" + msg)  # leading 0 = no report ID
        if n < 0:
            raise OSError(h.error())
        return True
    finally:
        h.close()


def describe(info):
    p = info["path"].decode(errors="replace") if isinstance(info["path"], bytes) else str(info["path"])
    low = p.lower()
    kind = "Bluetooth" if ("00001812" in low or "bthle" in low or "_dev_vid" in low) else "USB"
    return f"{kind} ({info.get('product_string') or '?'})"


def setup_logging(console):
    os.makedirs(DATA, exist_ok=True)
    h = logging.handlers.RotatingFileHandler(LOG_PATH, maxBytes=256_000, backupCount=1, encoding="utf-8")
    h.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
    log.addHandler(h)
    if console:
        log.addHandler(logging.StreamHandler(sys.stdout))
    log.setLevel(logging.INFO)


def single_instance():
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.CreateMutexW.argtypes = [ctypes.c_void_p, wt.BOOL, wt.LPCWSTR]
    kernel32.CreateMutexW.restype = wt.HANDLE
    handle = kernel32.CreateMutexW(None, False, "Local\\corne-clock-sync")
    if ctypes.get_last_error() == 183:  # ERROR_ALREADY_EXISTS
        return None
    return handle


def sync_all(hid, devices, why):
    msg = time_message()
    for info in devices:
        try:
            send(hid, info, msg)
            log.info("sent %s to %s (%s)", dt.datetime.now().strftime("%H:%M:%S"), describe(info), why)
        except Exception as e:  # unplugged mid-write, BT dropped, ...
            log.warning("send to %s failed: %s", describe(info), e)


def run(hid):
    known = set()
    last_minute = None
    wall0, mono0 = time.time(), time.monotonic()
    while True:
        try:
            devices = find_interfaces(hid)
        except Exception as e:
            log.warning("enumerate failed: %s", e)
            devices = []
        paths = {d["path"] for d in devices}
        new = [d for d in devices if d["path"] not in known]
        if new:
            time.sleep(1)  # let a fresh connection settle
            sync_all(hid, new, "appeared")
        for gone in known - paths:
            log.info("keyboard interface gone")
        known = paths

        now = dt.datetime.now()
        minute = (now.hour, now.minute)
        # wall clock jumped against the monotonic one: resume from sleep, manual change, DST
        jumped = abs((time.time() - wall0) - (time.monotonic() - mono0)) > 90
        if jumped:
            wall0, mono0 = time.time(), time.monotonic()
        if devices and (minute != last_minute or jumped):
            if last_minute is not None or jumped:
                sync_all(hid, devices, "clock jumped" if jumped else "minute")
            last_minute = minute
        # wake just after the next minute flips, or after SCAN_S, whichever is sooner
        to_minute = 60 - now.second - now.microsecond / 1e6 + 0.2
        time.sleep(max(0.2, min(SCAN_S, to_minute)))


def main():
    ap = argparse.ArgumentParser(description="Send the PC's time to the Corne's screens")
    ap.add_argument("--list", action="store_true", help="show the keyboard interfaces found, send nothing")
    ap.add_argument("--once", action="store_true", help="send the time once and exit")
    args = ap.parse_args()
    setup_logging(console=args.list or args.once)

    try:
        import hid
    except ImportError:
        log.error("the 'hidapi' package is missing (setup.ps1 installs it)")
        return 1

    if args.list:
        corne = [d for d in hid.enumerate(VID, PID)]
        print(f"Corne HID interfaces (VID {VID:04X} PID {PID:04X}): {len(corne)}")
        for d in corne:
            print(f"  usage page {d.get('usage_page', 0):04X} usage {d.get('usage', 0):02X}  {describe(d)}")
        raw = find_interfaces(hid)
        print(f"raw HID clock interface (page {USAGE_PAGE:04X} usage {USAGE:02X}): "
              + (", ".join(describe(d) for d in raw) if raw else "not found (firmware without clock sync?)"))
        return 0

    if args.once:
        devices = find_interfaces(hid)
        if not devices:
            log.info("keyboard raw HID interface not found")
            return 1
        sync_all(hid, devices, "--once")
        return 0

    mutex = single_instance()
    if mutex is None:
        log.info("already running")
        return 0
    log.info("started")
    try:
        run(hid)
    except Exception:
        log.exception("crashed")
        raise
    return 0


if __name__ == "__main__":
    sys.exit(main())
