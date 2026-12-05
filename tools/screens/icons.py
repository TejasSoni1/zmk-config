"""New 1-bit icons drawn for the custom screens ('#' = lit).  Ported to C as
LV_IMG_CF_INDEXED_1BIT arrays (or raw row bytes) in phase 2."""

ICONS_ASCII = {
    # Bluetooth rune, 5x7
    "bt": [
        "..##.",
        "#.#.#",
        ".###.",
        "..#..",
        ".###.",
        "#.#.#",
        "..##.",
    ],
    # USB plug, 5x7 (prongs, body, cable)
    "usb": [
        ".#.#.",
        ".#.#.",
        "#####",
        "#####",
        "#####",
        ".###.",
        "..#..",
    ],
    # padlock, 5x6
    "lock": [
        ".###.",
        "#...#",
        "#####",
        "##.##",
        "##.##",
        "#####",
    ],
    # lightning bolt 3x5 (USB power present), drawn right of the battery nub
    "bolt": [
        "..#",
        ".#.",
        "###",
        ".#.",
        "#..",
    ],
    # chain link (connected), 9x5
    "link": [
        ".##...##.",
        "#..#.#..#",
        "#..###..#",
        "#..#.#..#",
        ".##...##.",
    ],
    # broken chain (lost), 9x5
    "unlink": [
        ".##...##.",
        "#..#.#..#",
        "#.......#",
        "#..#.#..#",
        ".##...##.",
    ],
    # "searching" dots after a BT name (advertising, not connected), 5x1
    "dots": ["#.#.#"],
    # little heart for "best"? (unused for now)
    "zz": [
        "####",
        "..#.",
        ".#..",
        "####",
    ],
    # one-pixel-tall right pointing marker for the active layer row (unused)
    "tri": [
        "#..",
        "##.",
        "###",
        "##.",
        "#..",
    ],
}


def icon(name):
    rows = ICONS_ASCII[name]
    return [[1 if ch == "#" else 0 for ch in r] for r in rows]
