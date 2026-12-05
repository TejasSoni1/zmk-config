"""Corne cheatsheet overlay.

Hold Esc on the keyboard and the firmware holds an F-key down (F24 Base, F23 Nav,
F22 Sym, F21 Num, F20 Fun). While it is held, a dark overlay shows the keymap with
that layer highlighted, plus the keyboard shortcuts of the app you are in (read from
PowerToys Shortcut Guide's YAML lists). Releasing Esc hides it again. The overlay
never takes focus, so you end up exactly where you were.

    pythonw tools/cheatsheet.pyw                     run in the background (normal mode)
    pythonw tools/cheatsheet.pyw --test Nav          show the Nav overlay for 6 seconds
    pythonw tools/cheatsheet.pyw --test Sym --exe code.exe --seconds 10

Needs pywebview, pynput and pyyaml (setup.ps1 builds a venv with them in
%LOCALAPPDATA%\\corne-cheatsheet\\venv). Log: %LOCALAPPDATA%\\corne-cheatsheet\\cheatsheet.log
"""
import argparse
import ctypes
import ctypes.wintypes as wt
import fnmatch
import json
import logging
import logging.handlers
import os
import queue
import re
import sys
import threading
import time

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SVG_PATH = os.path.join(REPO, "keymap-drawer", "corne.svg")
DATA = os.path.join(os.environ.get("LOCALAPPDATA", os.path.expanduser("~")), "corne-cheatsheet")
LOG_PATH = os.path.join(DATA, "cheatsheet.log")
TITLE = "Corne cheatsheet overlay"

# F-key the firmware sends while Esc is held -> layer name (same order as the keymap)
LAYER_KEYS = {0x87: "Base", 0x86: "Nav", 0x85: "Sym", 0x84: "Num", 0x83: "Fun"}  # F24..F20
LAYER_ORDER = ["Base", "Nav", "Sym", "Num", "Fun"]
SUPPRESS_TRIGGER_KEYS = True  # keep F20-F24 away from apps (terminals print junk for them)
MAX_SHOW_S = 90  # safety net if a key-up ever gets lost (e.g. lock screen while held)
OPACITY = 0.96# whole-window alpha (0..1); 1 = solid

LOCALAPPDATA = os.environ.get("LOCALAPPDATA", "")
PROGRAMFILES = os.environ.get("ProgramFiles", r"C:\Program Files")
WINGET_SHORTCUTS = os.path.join(LOCALAPPDATA, "Microsoft", "WinGet", "KeyboardShortcuts")
MANIFEST_DIRS = [  # earlier folders win when two manifests share a PackageName
    os.path.join(DATA, "shortcuts"),
    WINGET_SHORTCUTS,
    os.path.join(LOCALAPPDATA, "PowerToys", "WinUI3Apps", "Assets", "ShortcutGuide", "Manifests"),
    os.path.join(PROGRAMFILES, "PowerToys", "WinUI3Apps", "Assets", "ShortcutGuide", "Manifests"),
]

log = logging.getLogger("cheatsheet")

# ----------------------------------------------------------------------------- win32
user32 = ctypes.WinDLL("user32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

user32.GetForegroundWindow.restype = wt.HWND
user32.GetWindowThreadProcessId.argtypes = [wt.HWND, ctypes.POINTER(wt.DWORD)]
user32.GetWindowThreadProcessId.restype = wt.DWORD
user32.GetWindowTextW.argtypes = [wt.HWND, wt.LPWSTR, ctypes.c_int]
user32.MonitorFromWindow.argtypes = [wt.HWND, wt.DWORD]
user32.MonitorFromWindow.restype = wt.HMONITOR
user32.MonitorFromPoint.argtypes = [wt.POINT, wt.DWORD]
user32.MonitorFromPoint.restype = wt.HMONITOR
user32.SetWindowPos.argtypes = [wt.HWND, wt.HWND, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, wt.UINT]
user32.ShowWindow.argtypes = [wt.HWND, ctypes.c_int]
user32.GetWindowLongPtrW.argtypes = [wt.HWND, ctypes.c_int]
user32.GetWindowLongPtrW.restype = ctypes.c_ssize_t
user32.SetWindowLongPtrW.argtypes = [wt.HWND, ctypes.c_int, ctypes.c_ssize_t]
user32.SetWindowLongPtrW.restype = ctypes.c_ssize_t
user32.IsWindowVisible.argtypes = [wt.HWND]
user32.SetForegroundWindow.argtypes = [wt.HWND]
user32.SetLayeredWindowAttributes.argtypes = [wt.HWND, wt.DWORD, ctypes.c_ubyte, wt.DWORD]
user32.FindWindowW.argtypes = [wt.LPCWSTR, wt.LPCWSTR]
user32.FindWindowW.restype = wt.HWND
kernel32.OpenProcess.argtypes = [wt.DWORD, wt.BOOL, wt.DWORD]
kernel32.OpenProcess.restype = wt.HANDLE
kernel32.QueryFullProcessImageNameW.argtypes = [wt.HANDLE, wt.DWORD, wt.LPWSTR, ctypes.POINTER(wt.DWORD)]
kernel32.CloseHandle.argtypes = [wt.HANDLE]
kernel32.CreateMutexW.argtypes = [ctypes.c_void_p, wt.BOOL, wt.LPCWSTR]
kernel32.CreateMutexW.restype = wt.HANDLE

EnumChildProc = ctypes.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)
user32.EnumChildWindows.argtypes = [wt.HWND, EnumChildProc, wt.LPARAM]


class MONITORINFO(ctypes.Structure):
    _fields_ = [("cbSize", wt.DWORD), ("rcMonitor", wt.RECT), ("rcWork", wt.RECT), ("dwFlags", wt.DWORD)]


user32.GetMonitorInfoW.argtypes = [wt.HMONITOR, ctypes.POINTER(MONITORINFO)]

GWL_EXSTYLE = -20
WS_EX_TOOLWINDOW, WS_EX_APPWINDOW, WS_EX_NOACTIVATE, WS_EX_TOPMOST = 0x80, 0x40000, 0x08000000, 0x8
WS_EX_LAYERED, WS_EX_TRANSPARENT, LWA_ALPHA = 0x80000, 0x20, 0x2
SWP_NOSIZE, SWP_NOMOVE, SWP_NOZORDER, SWP_NOACTIVATE = 0x1, 0x2, 0x4, 0x10
SWP_FRAMECHANGED, SWP_SHOWWINDOW, SWP_HIDEWINDOW = 0x20, 0x40, 0x80
HWND_TOPMOST = wt.HWND(-1)
SW_HIDE = 0
PROCESS_QUERY_LIMITED_INFORMATION = 0x1000


def set_dpi_awareness():
    # Per-monitor v2 so window rectangles are real pixels on every monitor.
    try:
        user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))
    except Exception:
        pass


def window_pid(hwnd):
    pid = wt.DWORD()
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    return pid.value


def process_path(pid):
    h = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
    if not h:
        return ""
    try:
        buf = ctypes.create_unicode_buffer(1024)
        n = wt.DWORD(len(buf))
        return buf.value if kernel32.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(n)) else ""
    finally:
        kernel32.CloseHandle(h)


def window_title(hwnd):
    buf = ctypes.create_unicode_buffer(256)
    user32.GetWindowTextW(hwnd, buf, len(buf))
    return buf.value


def foreground_app():
    """(hwnd, exe name, window title) of the window the user is in."""
    hwnd = user32.GetForegroundWindow()
    if not hwnd:
        return None, "", ""
    pid = window_pid(hwnd)
    exe = os.path.basename(process_path(pid))
    if exe.lower() == "applicationframehost.exe":  # store apps: the real app is a child window
        found = []

        def cb(child, _):
            p = window_pid(child)
            if p != pid:
                found.append(p)
                return False
            return True

        user32.EnumChildWindows(hwnd, EnumChildProc(cb), 0)
        if found:
            exe = os.path.basename(process_path(found[0])) or exe
    return hwnd, exe, window_title(hwnd)


def monitor_rect(hwnd):
    if hwnd:
        mon = user32.MonitorFromWindow(hwnd, 2)  # MONITOR_DEFAULTTONEAREST
    else:
        pt = wt.POINT()
        user32.GetCursorPos(ctypes.byref(pt))
        mon = user32.MonitorFromPoint(pt, 2)
    mi = MONITORINFO()
    mi.cbSize = ctypes.sizeof(MONITORINFO)
    if not mon or not user32.GetMonitorInfoW(mon, ctypes.byref(mi)):
        return (0, 0, user32.GetSystemMetrics(0), user32.GetSystemMetrics(1))
    r = mi.rcMonitor
    return (r.left, r.top, r.right - r.left, r.bottom - r.top)


# ----------------------------------------------------------------------------- keymap svg
LAYER_RE = re.compile(r'<g\s+transform="translate\(\s*([-\d.]+)[\s,]+([-\d.]+)\s*\)"\s+class="layer-([^"]+)"\s*>')


def load_keymap():
    """Split keymap-drawer's all-layers svg into one svg per layer.

    Returns (layers, defs, signature, error). layers = [{"name", "svg"}]."""
    try:
        with open(SVG_PATH, encoding="utf-8") as f:
            text = f.read()
    except OSError as e:
        return [], "", None, f"Keymap image not found ({os.path.relpath(SVG_PATH, REPO)})"
    sig = f"{len(text)}:{hash(text)}"
    try:
        head = re.search(r"<svg\b[^>]*>", text)
        vb = re.search(r'viewBox="([-\d.\s]+)"', head.group(0))
        _, _, total_w, total_h = (float(v) for v in vb.group(1).split())
        starts = list(LAYER_RE.finditer(text))
        end = text.rfind("</svg>")
        if not starts:
            raise ValueError("no layer groups")
        defs = text[head.end():starts[0].start()]  # <style> and any <defs>, shared by all layers
        layers = []
        for i, m in enumerate(starts):
            stop = starts[i + 1].start() if i + 1 < len(starts) else end
            y = float(m.group(2))
            h = (float(starts[i + 1].group(2)) if i + 1 < len(starts) else total_h) - y
            top = 48  # skip keymap-drawer's own "Name:" label row
            svg = (f'<svg class="keymap" xmlns="http://www.w3.org/2000/svg" '
                   f'xmlns:xlink="http://www.w3.org/1999/xlink" viewBox="0 {y + top:g} {total_w:g} {h - top:g}">'
                   f"{text[m.start():stop]}</svg>")
            layers.append({"name": m.group(3), "svg": svg})
        return layers, defs, sig, None
    except Exception as e:
        log.warning("could not split keymap svg into layers (%s); showing it whole", e)
        return [{"name": "Keymap", "svg": text}], "", sig, None


# ----------------------------------------------------------------------------- shortcuts
VK_NAMES = {8: "Bksp", 9: "Tab", 13: "Enter", 19: "Pause", 20: "Caps", 27: "Esc", 32: "Space",
            33: "PgUp", 34: "PgDn", 35: "End", 36: "Home", 37: "←", 38: "↑", 39: "→", 40: "↓",
            44: "PrtSc", 45: "Ins", 46: "Del", 106: "Num *", 107: "Num +", 109: "Num -", 110: "Num .",
            111: "Num /", 186: ";", 187: "=", 188: ",", 189: "-", 190: ".", 191: "/", 192: "`",
            219: "[", 220: "\\", 221: "]", 222: "'"}
VK_NAMES.update({c: chr(c) for c in range(48, 58)})
VK_NAMES.update({c: chr(c) for c in range(65, 91)})
VK_NAMES.update({96 + i: f"Num {i}" for i in range(10)})
VK_NAMES.update({112 + i: f"F{i + 1}" for i in range(24)})
KEY_NAMES = {
    "left": "←", "right": "→", "up": "↑", "down": "↓", "left arrow": "←", "right arrow": "→",
    "up arrow": "↑", "down arrow": "↓", "arrow": "←↑→↓", "arrowlr": "← →", "arrowud": "↑ ↓",
    "arrow keys": "←↑→↓", "escape": "Esc", "backspace": "Bksp", "delete": "Del", "insert": "Ins",
    "pageup": "PgUp", "page up": "PgUp", "pagedown": "PgDn", "page down": "PgDn", "prtscr": "PrtSc",
    "comma": ",", "minus": "-", "plus": "+", "period": ".", "slash": "/", "backslash": "\\",
    "leftbracket": "[", "rightbracket": "]", "semicolon": ";", "quote": "'", "tilde": "`",
    "equals": "=", "taskbar1-9": "1–9", "caps lock": "Caps",
}


def _yaml_loader():
    import yaml
    base = getattr(yaml, "CSafeLoader", yaml.SafeLoader)

    class Loader(base):
        pass

    # Only true/false are booleans (so a key named "Y", "No" or "On" stays text), and a
    # bare "=" (YAML 1.1 'value' tag, used for the equals key) stays a string.
    Loader.yaml_implicit_resolvers = {
        k: [(tag, rx) for tag, rx in v if tag != "tag:yaml.org,2002:bool"]
        for k, v in yaml.SafeLoader.yaml_implicit_resolvers.items()}
    Loader.add_implicit_resolver("tag:yaml.org,2002:bool",
                                 re.compile(r"^(?:true|True|TRUE|false|False|FALSE)$"), list("tTfF"))
    Loader.add_constructor("tag:yaml.org,2002:value", lambda loader, node: loader.construct_scalar(node))
    return yaml, Loader


def key_label(k):
    if k is None or isinstance(k, bool):
        return None
    if isinstance(k, int):
        return VK_NAMES.get(k)  # PowerToys' own manifest uses virtual-key codes; 0 = unassigned
    s = str(k).strip()
    if not s:
        return None
    if len(s) > 2 and s[0] == "<" and s[-1] == ">":
        s = s[1:-1]
    return KEY_NAMES.get(s.lower(), s)


def combo_keys(c):
    if not isinstance(c, dict):
        return []
    out = [m for m in ("Win", "Ctrl", "Alt", "Shift") if c.get(m) is True]
    keys = c.get("Keys") or []
    if not isinstance(keys, list):
        keys = [keys]
    out += [label for label in map(key_label, keys) if label]
    return out


def parse_manifest(data, source):
    if not isinstance(data, dict):
        raise ValueError("not a mapping")
    filters = [f.strip().lower() for f in str(data.get("WindowFilter") or "").split(";") if f.strip()]
    sections = []
    for sec in data.get("Shortcuts") or []:
        if not isinstance(sec, dict):
            continue
        rows = []
        for p in sec.get("Properties") or []:
            if not isinstance(p, dict) or not p.get("Name"):
                continue
            combos = p.get("Shortcut") or []
            if isinstance(combos, dict):
                combos = [combos]
            seq = [k for k in (combo_keys(c) for c in combos) if k]
            if not seq:
                continue
            rows.append({"name": str(p["Name"]), "desc": str(p.get("Description") or ""),
                         "keys": seq, "rec": p.get("Recommended") is True})
        if rows:
            title = re.sub(r"^<[^>]*>\s*", "", str(sec.get("SectionName") or "")) or "General"  # "<TASKBAR1-9>Taskbar"
            sections.append({"name": title, "rows": rows})
    package = str(data.get("PackageName") or os.path.basename(source).split(".en-")[0])
    name = data.get("Name") or {"+WindowsNT.Shell": "Windows"}.get(package) or package.lstrip("+").split(".")[-1]
    return {"package": package, "name": str(name), "filters": filters,
            "sections": sections, "source": source}


class Shortcuts:
    """PowerToys Shortcut Guide manifests, re-parsed only when a file changes."""

    def __init__(self):
        self.cache = {}  # path -> (mtime, size, manifest or None)
        self.lock = threading.Lock()
        self.yaml = None

    def _manifests(self):
        if self.yaml is None:
            self.yaml = _yaml_loader()
        yaml, loader = self.yaml
        seen, out, live = set(), [], set()
        for d in MANIFEST_DIRS:
            try:
                entries = sorted(os.scandir(d), key=lambda e: e.name.lower())
            except OSError:
                continue
            for e in entries:
                name = e.name.lower()
                if not name.endswith((".yml", ".yaml")) or name.startswith("index."):
                    continue
                try:
                    st = e.stat()
                except OSError:
                    continue
                live.add(e.path)
                hit = self.cache.get(e.path)
                if not hit or hit[0] != st.st_mtime or hit[1] != st.st_size:
                    try:
                        with open(e.path, encoding="utf-8-sig") as f:
                            m = parse_manifest(yaml.load(f, Loader=loader), e.path)
                    except Exception as ex:
                        log.warning("skipping bad shortcut file %s: %s", e.path, str(ex).splitlines()[0])
                        m = None
                    hit = self.cache[e.path] = (st.st_mtime, st.st_size, m)
                m = hit[2]
                if m and m["package"].lower() not in seen:
                    seen.add(m["package"].lower())
                    out.append(m)
        for gone in set(self.cache) - live:
            del self.cache[gone]
        return out

    def for_exe(self, exe):
        """(title, sections, matched?) for an exe name like 'Code.exe'."""
        with self.lock:
            try:
                manifests = self._manifests()
            except Exception:
                log.exception("reading shortcut manifests failed")
                return "Shortcuts unavailable", [], False
        e = (exe or "").lower()
        hits = [m for m in manifests
                if e and any(f != "*" and fnmatch.fnmatchcase(e, f) for f in m["filters"])]
        if hits:
            return " + ".join(m["name"] for m in hits), [s for m in hits for s in m["sections"]], True
        shell = [m for m in manifests if "*" in m["filters"]]
        shell.sort(key=lambda m: m["package"] != "+WindowsNT.Shell")
        if shell:
            return f"{shell[0]['name']} shortcuts (no list for this app)", shell[0]["sections"], False
        return f"No shortcut list for {exe or 'this window'}", [], False


# ----------------------------------------------------------------------------- page
PAGE = r"""<!doctype html>
<html><head><meta charset="utf-8">
<style>
:root { --bg: #090c11; --fg: #e6edf3; --dim: #8b949e; --accent: #58a6ff;
        --key: #1c2129; --keyline: #3a414b; --kbd: #262c36; }
* { box-sizing: border-box; }
html, body { margin: 0; height: 100%; overflow: hidden; background: transparent; }
body { font: 15px/1.35 "Segoe UI Variable Text", "Segoe UI", system-ui, sans-serif; color: var(--fg);
       user-select: none; cursor: default; }
#wrap { position: absolute; inset: 0; background: var(--bg); display: flex; flex-direction: column;
        padding: 2.2vh 2.2vw 1.2vh; gap: 1.6vh; }
#kb { flex: 0 0 50%; display: flex; gap: 1.6vw; min-height: 0; }
#main { flex: 1 1 auto; display: flex; flex-direction: column; min-width: 0; }
#side { flex: 0 0 23%; display: flex; flex-direction: column; gap: 0.8vh; min-height: 0; }
.layer { position: relative; display: flex; flex-direction: column; min-height: 0; flex: 1 1 0; }
.layer .svgbox { flex: 1 1 auto; min-height: 0; display: flex; align-items: center; justify-content: center; }
.layer svg { width: 100%; height: 100%; display: block; }
.lname { font-weight: 600; letter-spacing: .08em; text-transform: uppercase; color: var(--dim);
         font-size: 12px; }
#main .lname { font-size: 20px; color: var(--accent); }
#side .layer { opacity: .5; }
#msg { color: #f0883e; font-size: 16px; }
/* recolour keymap-drawer's light theme */
#kb svg.keymap { fill: var(--fg); font-family: "Cascadia Mono", Consolas, monospace; }
#kb rect.key, #kb rect.combo { fill: var(--key); stroke: var(--keyline); }
#kb rect.held, #kb rect.combo.held { fill: #4b2530; stroke: #f47067; }
#kb rect.combo, #kb rect.combo-separate { fill: #1d3557; }
#kb text.trans { fill: #545d68; }
#kb text.hold, #kb text.shifted { fill: #9ecbff; }
#kb text.label, #kb text.footer { display: none; }
#kb path.combo { stroke: #6e7681; }
#main rect.key { stroke: #4f5b69; }
#sc { flex: 1 1 auto; display: flex; flex-direction: column; min-height: 0;
      border-top: 1px solid rgba(255,255,255,.08); padding-top: 1.2vh; }
#sc header { display: flex; align-items: baseline; gap: 12px; margin-bottom: 1vh; }
#app { font-size: 22px; font-weight: 600; }
#exe { color: var(--dim); font-size: 13px; }
#more { margin-left: auto; color: var(--dim); font-size: 13px; }
#cols { flex: 1 1 auto; min-height: 0; overflow: hidden; column-width: 330px; column-gap: 34px;
        column-fill: auto; }
.sec h3 { margin: 0 0 5px; padding-top: 4px; font-size: 12px; letter-spacing: .08em; text-transform: uppercase;
          color: var(--accent); break-after: avoid; }
.sec { margin-bottom: 12px; }
.row { display: flex; gap: 10px; align-items: baseline; padding: 2px 0; break-inside: avoid; }
.keys { flex: 0 0 auto; white-space: nowrap; }
.name { flex: 1 1 auto; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.name .d { color: var(--dim); font-size: 13px; margin-left: 6px; }
.rec .name { color: #fff; font-weight: 600; }
kbd { display: inline-block; min-width: 1.6em; text-align: center; padding: 1px 6px; margin-right: 3px;
      font: 600 13px/1.4 "Segoe UI", sans-serif; color: var(--fg); background: var(--kbd);
      border: 1px solid #444c56; border-bottom-width: 2px; border-radius: 5px; }
.then { color: var(--dim); margin: 0 4px 0 1px; font-size: 12px; }
#hint { flex: 0 0 auto; text-align: right; color: var(--dim); font-size: 12px; opacity: .8; }
#defs { position: absolute; width: 0; height: 0; overflow: hidden; }
</style></head>
<body><div id="wrap">
  <section id="kb"><div id="main"></div><div id="side"></div></section>
  <section id="sc"><header><span id="app"></span><span id="exe"></span><span id="more"></span></header>
    <div id="cols"></div></section>
  <footer id="hint"></footer>
</div><div id="defs"></div>
<script>
const $ = id => document.getElementById(id);
const pool = {};          // layer name -> .layer element (svgs are parsed once, then moved around)
let order = [];
function esc(s) { return String(s).replace(/[&<>"]/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c])); }
function setLayers(layers, defs) {
  for (const k in pool) delete pool[k];
  $('main').innerHTML = ''; $('side').innerHTML = '';
  $('defs').innerHTML = defs ? '<svg xmlns="http://www.w3.org/2000/svg">' + defs + '</svg>' : '';
  order = layers.map(l => l.name);
  for (const l of layers) {
    const d = document.createElement('div');
    d.className = 'layer';
    d.innerHTML = '<div class="lname">' + esc(l.name) + '</div><div class="svgbox">' + l.svg + '</div>';
    pool[l.name] = d;
  }
}
function render(p) {
  if (p.layers) setLayers(p.layers, p.defs || '');
  const main = $('main'), side = $('side');
  main.innerHTML = ''; side.innerHTML = '';
  if (p.error) { const m = document.createElement('div'); m.id = 'msg'; m.textContent = p.error; main.appendChild(m); }
  for (const name of order) (name === p.active ? main : side).appendChild(pool[name]);
  if (main.children.length && pool[p.active]) pool[p.active].querySelector('.lname').textContent = p.active + ' layer';
  for (const name of order) if (name !== p.active) pool[name].querySelector('.lname').textContent = name;
  $('app').textContent = p.app; $('exe').textContent = p.exe ? '(' + p.exe + ')' : '';
  const html = [];
  for (const s of p.sections) {
    html.push('<div class="sec"><h3>' + esc(s.name) + '</h3>');
    for (const r of s.rows) {
      const keys = r.keys.map(c => c.map(k => '<kbd>' + esc(k) + '</kbd>').join('')).join('<span class="then">,</span>');  // PowerToys lists chords and alternatives alike
      html.push('<div class="row' + (r.rec ? ' rec' : '') + '"><span class="keys">' + keys + '</span><span class="name">' +
                esc(r.name) + (r.desc ? '<span class="d">' + esc(r.desc) + '</span>' : '') + '</span></div>');
    }
    html.push('</div>');
  }
  $('cols').innerHTML = html.join('') || '<div class="row"><span class="name" style="color:var(--dim)">' +
      'No shortcuts to show. Drop a YAML list into %LOCALAPPDATA%\\Microsoft\\WinGet\\KeyboardShortcuts.</span></div>';
  $('hint').textContent = p.hint;
  fit();
  return true;
}
function fit() {   // count the shortcuts that did not fit on screen
  const c = $('cols'), box = c.getBoundingClientRect();
  let hidden = 0;
  for (const r of c.querySelectorAll('.row')) {
    const b = r.getBoundingClientRect();
    if (b.left >= box.right - 2 || b.bottom > box.bottom + 2) hidden++;
  }
  $('more').textContent = hidden ? '+' + hidden + ' more not shown' : '';
}
new ResizeObserver(fit).observe(document.documentElement);
</script></body></html>"""


# ----------------------------------------------------------------------------- overlay
class Overlay:
    def __init__(self, test=None):
        self.test = test
        self.prev_fg = user32.GetForegroundWindow()
        self.window = None
        self.hwnd = None
        self.rect = None
        self.sent_sig = None
        self.shown_vk = None
        self.shown_at = 0.0
        self.shortcuts = Shortcuts()
        self.events = queue.Queue()

    # runs on pywebview's helper thread once the GUI loop is up
    def start(self, window):
        self.window = window
        try:
            if not window.events.loaded.wait(60):
                log.error("overlay page did not load")
            self.hwnd = self._find_hwnd()
            log.info("overlay window ready (hwnd %s)", self.hwnd)
            self._prepare_window()
            threading.Thread(target=self.shortcuts.for_exe, args=("",), daemon=True).start()  # warm cache
            if self.test:
                self._run_test()
            else:
                self._listen()
                self._loop()
        except Exception:
            log.exception("overlay thread crashed")
            try:
                window.destroy()
            except Exception:
                pass

    def _find_hwnd(self):
        try:
            return int(self.window.native.Handle.ToInt64())
        except Exception:
            return user32.FindWindowW(None, TITLE)

    def _prepare_window(self):
        h = self.hwnd
        user32.ShowWindow(h, SW_HIDE)
        ex = user32.GetWindowLongPtrW(h, GWL_EXSTYLE)
        ex = (ex | WS_EX_TOOLWINDOW | WS_EX_NOACTIVATE) & ~WS_EX_APPWINDOW  # no taskbar / alt-tab, no focus
        if OPACITY < 1:  # see-through, and clicks fall through to the app underneath
            ex |= WS_EX_LAYERED | WS_EX_TRANSPARENT
        user32.SetWindowLongPtrW(h, GWL_EXSTYLE, ex)
        if OPACITY < 1:
            user32.SetLayeredWindowAttributes(h, 0, int(OPACITY * 255), LWA_ALPHA)
        user32.SetWindowPos(h, HWND_TOPMOST, 0, 0, 0, 0,
                            SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE | SWP_FRAMECHANGED)
        # pywebview's first Show() activates the window; hand focus back to whoever had it.
        now = user32.GetForegroundWindow()
        if self.prev_fg and (not now or now == h):
            user32.SetForegroundWindow(self.prev_fg)
            log.info("gave focus back to %s", hex(self.prev_fg))

    # ---- keyboard
    def _listen(self):
        from pynput import keyboard

        def flt(msg, data):
            vk = data.vkCode
            if vk in LAYER_KEYS:
                self.events.put((vk, msg in (0x100, 0x104)))  # WM_KEYDOWN / WM_SYSKEYDOWN
                if SUPPRESS_TRIGGER_KEYS:
                    listener.suppress_event()
                return False
            return True  # every other key passes through untouched

        listener = keyboard.Listener(win32_event_filter=flt)
        listener.daemon = True
        listener.start()
        self.listener = listener
        log.info("listening for F20-F24 (Esc hold on the Corne)")

    def _loop(self):
        while True:
            try:
                vk, down = self.events.get(timeout=1.0 if self.shown_vk else None)
            except queue.Empty:
                if self.shown_vk and time.time() - self.shown_at > MAX_SHOW_S:
                    log.warning("no key-up after %ss, hiding", MAX_SHOW_S)
                    self.hide()
                continue
            try:
                if down:
                    if vk != self.shown_vk:  # repeats of the held key are ignored
                        self.show(vk)
                elif vk == self.shown_vk:
                    self.hide()
            except Exception:
                log.exception("handling key %s failed", hex(vk))

    # ---- show / hide
    def show(self, vk, exe_override=None):
        t0 = time.perf_counter()
        fg, exe, title = foreground_app()
        if fg and fg == self.hwnd:
            fg = None
        if exe_override:
            exe = exe_override
        wanted = LAYER_KEYS.get(vk, "Base")
        layers, defs, sig, error = load_keymap()
        names = [l["name"] for l in layers]
        active = wanted if wanted in names else (
            names[LAYER_ORDER.index(wanted)] if names and LAYER_ORDER.index(wanted) < len(names) else
            (names[0] if names else wanted))
        app, sections, matched = self.shortcuts.for_exe(exe)
        payload = {"active": active, "app": app, "exe": exe, "sections": sections, "error": error,
                   "hint": f"hold Esc  ·  layer: {wanted}  ·  app: {exe or '?'}"}
        if sig != self.sent_sig or not layers:
            payload["layers"], payload["defs"] = layers, defs
        rect = monitor_rect(fg)
        if rect != self.rect:  # resize while still hidden so the page lays out for this monitor
            user32.SetWindowPos(self.hwnd, None, *rect, SWP_NOACTIVATE | SWP_NOZORDER)
            self.rect = rect
        t1 = time.perf_counter()
        try:
            self.window.evaluate_js("render(" + json.dumps(payload) + ")")
            self.sent_sig = sig
        except Exception:
            log.exception("render failed")
            self.sent_sig = None
        t2 = time.perf_counter()
        user32.SetWindowPos(self.hwnd, HWND_TOPMOST, *rect, SWP_NOACTIVATE | SWP_SHOWWINDOW)
        self.shown_vk, self.shown_at = vk, time.time()
        after = user32.GetForegroundWindow()
        log.info("show layer=%s exe=%s title=%r shortcuts=%s (%d sections, matched=%s) monitor=%s "
                 "prep=%.0fms render=%.0fms total=%.0fms focus_kept=%s",
                 active, exe, title[:60], app, len(sections), matched, rect,
                 (t1 - t0) * 1000, (t2 - t1) * 1000, (time.perf_counter() - t0) * 1000,
                 (after or 0) == (fg or 0) if fg else "n/a")

    def hide(self):
        user32.ShowWindow(self.hwnd, SW_HIDE)
        log.info("hide (shown %.1fs)", time.time() - self.shown_at)
        self.shown_vk = None

    def _run_test(self):
        vk = next((k for k, v in LAYER_KEYS.items() if v.lower() == self.test["layer"].lower()), 0x87)
        time.sleep(0.3)
        self.show(vk, exe_override=self.test.get("exe"))
        time.sleep(self.test["seconds"])
        self.hide()
        self.window.destroy()


# ----------------------------------------------------------------------------- main
def setup_logging(test):
    os.makedirs(DATA, exist_ok=True)
    h = logging.handlers.RotatingFileHandler(LOG_PATH, maxBytes=512_000, backupCount=2, encoding="utf-8")
    h.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
    root = logging.getLogger()
    root.addHandler(h)
    root.setLevel(logging.INFO)
    logging.getLogger("pywebview").setLevel(logging.WARNING)
    if sys.stderr is None or sys.stdout is None:  # pythonw: nowhere to print
        sys.stdout = sys.stderr = open(os.devnull, "w")
    sys.excepthook = lambda *a: log.critical("uncaught", exc_info=a)
    threading.excepthook = lambda a: log.critical("uncaught in %s", a.thread, exc_info=(a.exc_type, a.exc_value, a.exc_traceback))
    log.info("---- start%s (pid %s, python %s)", " (test)" if test else "", os.getpid(), sys.version.split()[0])


def main():
    ap = argparse.ArgumentParser(description="Corne cheatsheet overlay")
    ap.add_argument("--test", metavar="LAYER", help="show the overlay for LAYER (Base/Nav/Sym/Num/Fun) and exit")
    ap.add_argument("--seconds", type=float, default=6, help="how long --test shows it")
    ap.add_argument("--exe", help="pretend this exe is in the foreground (with --test)")
    args = ap.parse_args()
    setup_logging(args.test)
    set_dpi_awareness()

    if not args.test:
        kernel32.CreateMutexW(None, False, "Local\\corne-cheatsheet-overlay")
        if ctypes.get_last_error() == 183:  # ERROR_ALREADY_EXISTS
            log.info("already running, exiting")
            return

    try:
        import webview
    except Exception:
        log.exception("pywebview is missing; run tools\\setup.ps1")
        return

    overlay = Overlay({"layer": args.test, "seconds": args.seconds, "exe": args.exe} if args.test else None)
    window = webview.create_window(TITLE, html=PAGE, frameless=True, on_top=True, focus=False,
                                   shadow=False, resizable=False, easy_drag=False,
                                   x=-32000, y=-32000, width=800, height=450, background_color="#090c11")
    webview.start(overlay.start, (window,), private_mode=True,
                  storage_path=os.path.join(DATA, "webview"))
    log.info("exit")


if __name__ == "__main__":
    try:
        main()
    except Exception:
        log.exception("fatal")
