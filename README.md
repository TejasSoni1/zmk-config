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

[zmk-nice-oled](https://github.com/mctechnology17/zmk-nice-oled) (`zmk-v0.3` branch).
Left: WPM bongo cat, layer, BT profile, USB/BLE, both batteries, modifiers. Right: nyan
cat. Both blank after 30 s idle.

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
