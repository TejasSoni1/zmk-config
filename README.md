# Corne (42-key, ZMK)

![keymap](keymap-drawer/corne.svg)

Plain QWERTY (letters are only letters), one key per modifier, and five layers.
Everything you need with the right hand on the mouse opens from the left thumb.
The picture above redraws itself on every push.

## Modifiers and thumbs

Shift and Ctrl sit on the left pinky column, Esc above them.

| Key | Tap | Hold |
|---|---|---|
| Left outer | Alt | Alt |
| Left middle | Tab | NUM |
| Left inner | Space | NAV |
| Right inner | Enter | SYM |
| Right middle | Bksp | Bksp (repeats) |
| Right outer | Gui | Gui |

Layer thumbs only open a layer if you paused for 150 ms first, so fast typing
never triggers one.

## Layers

- **NAV** (hold Space): arrows on both hands (WASD left, hjkl right), Home/End/PgUp/PgDn,
  Undo/Cut/Copy/Paste/Redo on Z X C V B, media and volume under the right hand.
- **SYM** (hold Enter): grouped by meaning. Left: LaTeX `\ ^ _ $ %` on top, math
  `+ - * / =` on home, `< > ! @ #` below. Right: logic `& | ~` on the inner column;
  brackets open under the index and close under the middle finger (`[ ]` top, `( )` home,
  `{ }` bottom); quotes `` ` ' " `` on the ring finger; `? : ;` on the pinky.
- **NUM** (hold Tab): numpad under the left hand, 0 on Space.
- **FUN** (hold Space + Enter): F-keys, Bluetooth, emergency mouse keys, bootloader.

**Locks:** the bottom-right key locks NAV (or NUM while holding Tab). The left outer
thumb unlocks.

**Cheatsheet:** hold Esc (250 ms) to show the [cheatsheet overlay](#cheatsheet-windows) on
Windows; it holds F24 (Base), F23 (Nav), F22 (Sym), F21 (Num) or F20 (Fun) while held. A
quick tap is still Esc.

## Screens

Our own status screens (`screens/` in this repo; the repo is also a Zephyr module via
`zephyr/module.yml`). Both 128x32 OLEDs are read upright, 32 px wide and 128 px tall.

![all states](docs/screens/all_states.png)

**Left (central)**, top to bottom: connection (Bluetooth rune + PC / MAC / TPAD, blinking
while that host isn't connected; or a plug + USB), both batteries (bar + %, bolt while the
left half has USB power, `R LOST` when the right half is gone, low batteries blink),
the five layers with the active one inverted and a padlock on a locked (toggled) layer,
Ctrl / Shift / Alt / Gui, WPM (live 5 s, AVG = average over the seconds you actually typed
in the last 30 s, TOP = best this session) and the bongo cat, which slaps one paw per key
press, lifts both when you let go and rests after 1.5 s.

**Right (peripheral)**: link to the left half (a blinking inverted `LOST` bar when it drops),
its battery, Luna the dog (sits when idle, walks / runs while you type with the right hand,
barks when Enter is tapped, sneaks while Enter is held, hops on the first key after a pause),
the number of right-hand key presses since power-on and a 24 h clock. The clock shows `--:--`
until the PC has sent the time ([clock sync](#clock-sync-windows)); after that it keeps
running on its own, also while the PC is off, until the keyboard restarts.

**Idle:** after 30 s without typing both screens freeze on a sleep scene (cat resting,
Luna with z's, no animation), 2 minutes later they switch off. Any key wakes them.

Animations: [left](docs/screens/left_bongo.gif), [right](docs/screens/right_luna.gif).

**Changing them:** the layout lives in `tools/screens/layout_spec.py`, the small fonts in
`pixel_fonts.py`, icons in `icons.py`. After an edit run

```
uv run --no-project --with pillow python -I tools/screens/render_screens.py      # previews -> docs/screens
uv run --no-project python -I tools/screens/gen_screens.py                       # C tables -> screens/generated
uv run --no-project --with pillow --with ziglang python -I tools/screens/hosttest/run_hosttest.py
```

The last one compiles the firmware's drawing code on the PC and checks it against the
previews pixel for pixel. Bongo cat and Luna art and the 16 px Pixel Operator font come from
[zmk-nice-oled](https://github.com/mctechnology17/zmk-nice-oled) (MIT, see
`tools/screens/vendor_nice_oled/LICENSE`).

## Clock sync (Windows)

`tools/clock_sync.pyw` sends this PC's time to the keyboard: when the keyboard shows up
(USB or Bluetooth), then once a minute, and after the PC wakes up. The left half passes it
on to the right half's screen. It runs in the background from a Startup shortcut, in the
same venv as the cheatsheet, and logs to `%LOCALAPPDATA%\corne-cheatsheet\clock_sync.log`.

Install (once, from this folder in PowerShell):

```powershell
$venv = "$env:LOCALAPPDATA\corne-cheatsheet\venv"
uv pip install --python "$venv\Scripts\python.exe" hidapi
$ws = New-Object -ComObject WScript.Shell
$lnk = $ws.CreateShortcut("$([Environment]::GetFolderPath('Startup'))\Corne clock sync.lnk")
$lnk.TargetPath = "$venv\Scripts\pythonw.exe"; $lnk.Arguments = "`"$PWD\tools\clock_sync.pyw`""
$lnk.WorkingDirectory = "$PWD"; $lnk.Save()
Start-Process "$venv\Scripts\pythonw.exe" "`"$PWD\tools\clock_sync.pyw`""
```

(`setup.ps1` does the same on a fresh machine.) Check it:
`& "$env:LOCALAPPDATA\corne-cheatsheet\venv\Scripts\python.exe" tools\clock_sync.pyw --list`
lists the keyboard's HID interfaces and whether the clock interface (usage page FF60) is
there; `--once` sends the time once.

How it gets there: the firmware adds a vendor raw HID interface (usage page 0xFF60, 32-byte
reports) on the left half, over USB and as a second HID service over Bluetooth. The message
is `'T'`, version `1`, seconds since local midnight (uint32, little endian), weekday
(0 = Monday). The left half relays it to the right half with the `cs_clock` behavior.

**Bluetooth after flashing this for the first time:** the new HID service changes what
the keyboard advertises over Bluetooth. If a computer can't see the clock interface (or the
keyboard misbehaves on it), remove the keyboard in that computer's Bluetooth settings and
pair it again on its profile (PC / Mac / ThinkPad). That's needed once per computer at most.

## Machines (FUN)

Top row on the right: **PC**, **Mac**, **ThinkPad**. Each one switches to its own
Bluetooth profile (0, 1, 2). On a Mac, Cmd is the Gui thumb.

## Flashing

1. Download the firmware zip from the latest Actions run (or let the sync helper do it).
2. Plug in the left half, double-tap its reset button, drag `corne_left-*.uf2` onto the drive.
3. Same for the right half with `corne_right-*.uf2`.
4. Open ZMK Studio and press **Restore stock settings** once so old Studio edits don't
   override this keymap. Studio locking is turned off in `build.yaml`, so no unlock is needed.

`settings_reset` wipes Bluetooth pairings too. Only use it if a half won't pair.

## Editing

Edit `config/corne.keymap`. The sync helper (`tools/keymap_sync.pyw`) pops up
after you save and offers: save to this branch, save as an experiment branch, or merge
into main. First-time setup: `powershell -ExecutionPolicy Bypass -File tools\setup.ps1`.

## Cheatsheet (Windows)

Hold Esc and an overlay appears on the monitor you're working on; let go and it's gone.
It never takes focus, so you're left exactly where you were.

- **Top:** the keymap picture, with the layer you're on shown large and the others small.
  It's read fresh from `keymap-drawer/corne.svg` each time, so it follows every pull.
- **Bottom:** keyboard shortcuts for the app in front, from the lists PowerToys' Shortcut
  Guide ships (VS Code, Office, browsers, Terminal, Explorer and ~40 more). Apps without a
  list get the Windows-wide shortcuts.

`tools/cheatsheet.pyw` runs in the background from a Startup shortcut (`setup.ps1` creates
it, plus a Python venv in `%LOCALAPPDATA%\corne-cheatsheet\venv`). Try it without the
keyboard: `%LOCALAPPDATA%\corne-cheatsheet\venv\Scripts\pythonw.exe tools\cheatsheet.pyw --test Nav --exe code.exe`.
Log: `%LOCALAPPDATA%\corne-cheatsheet\cheatsheet.log`.

**Adding shortcuts for an app:** drop a YAML file named like `Me.MyApp.en-US.yml` into
`%LOCALAPPDATA%\Microsoft\WinGet\KeyboardShortcuts` (where PowerToys keeps its lists; use
your own file name so PowerToys updates don't overwrite it), or into
`%LOCALAPPDATA%\corne-cheatsheet\shortcuts` (only the overlay reads it, and it wins over
the others). `WindowFilter` is the program's exe name (`;` separates several). Each
`Shortcut` entry is one key combo; list two for a chord such as Ctrl+K, Ctrl+S.

```yaml
PackageName: Me.Zen
Name: Zen Browser
WindowFilter: "zen.exe"
Shortcuts:
  - SectionName: Tabs
    Properties:
      - Name: New tab
        Shortcut:
          - Ctrl: true
            Keys: [T]
      - Name: Toggle sidebar
        Recommended: true        # shown in bold
        Shortcut:
          - Ctrl: true
            Alt: true
            Keys: [S]
```

Modifiers are `Win`, `Ctrl`, `Alt`, `Shift` (true/false). Keys are letters, `F5`, or names
like `<Left>`, `<Enter>`, `<Space>`, `Comma`, `PageDown`.
