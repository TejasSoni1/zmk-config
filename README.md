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

**Cheatsheet:** hold Esc (250 ms) to show the cheatsheet overlay on Windows; it sends
F24 while held. A quick tap is still Esc.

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
