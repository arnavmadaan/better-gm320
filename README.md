# Better GM320

An open-source replacement for the Ant Esports GM320 RGB mouse software, for Windows.

![Better GM320: buttons](docs/screenshot.png)

![Better GM320: lighting preview](docs/screenshot-lighting.png)

The official app has 4 profiles and never switches them for you. X-Mouse Button Control switches per app but only sees 5 buttons and can't touch the lighting. Better GM320 does both:

- **Unlimited profiles that switch automatically** with the app in focus, matched by `.exe` or by window title
- **All 8 buttons plus the wheel remappable**, on an accurate drawing of the GM320 with the official app's numbering. Every button has a labelled callout showing what it does. Click a button or its label, or press it on the mouse and watch it light up.
- **Per-app RGB lighting** (static, breathing, spectrum, rainbow wave, fill, loop, multicolour breathing, off) with brightness and speed. Every effect has been verified on a real GM320. It's applied live and never written to the mouse's memory.
- **X-Mouse-style simulated keys**: the same `{CTRL}{SHIFT}r` syntax and a `{ }` menu for every key (modifiers, F1–F24, numpad, media, browser, mouse-button tags, waits). Keys can fire on press, on release, while held, or on repeat. Also: typed text, media keys, mouse buttons, scrolling, launching programs/files/URLs, layers (switch, cycle, hold), disable, and pause remapping
- **Layers** per profile, scroll speed and invert per profile
- **Import from X-Mouse Button Control** (`XMBCSettings.xml`): profiles, layers, simulated keys and scroll settings come across. Anything that can't be converted is listed. JSON import/export too.
- Tray icon, a popup when the profile changes, and an option to start with Windows

> Unofficial. Not affiliated with or endorsed by Ant Esports.

## Install

Download `BetterGM320.exe` from [Releases](../../releases) (or from the latest **Actions → build** run) and run it. No installer is needed.

## One-time setup (2 minutes)

Better GM320 recognises the extra buttons by what the mouse sends, so bind them once in the **official Ant Esports app**, click **Apply**, and then close it for good:

| Button | Bind it to |
|---|---|
| 7, 8 (side) | **Forward**, **Back** |
| 4, 5, 6 | **F13**, **F14**, **F15**, or any combo you never use (e.g. `Ctrl+Alt+Shift+F9`) |

If you pick different keys, set them under **Settings → Button N sends** (or click ⏺ and press the combo). Buttons 1–3 work as they are.

## Run from source

```powershell
git clone https://github.com/arnavmadaan/better-gm320
cd better-gm320
pip install -r requirements.txt
python -m better_gm320
```

Build the exe yourself with `./build.ps1` (output goes to `dist\BetterGM320.exe`).

Check that the lighting works with `python tools\rgb_check.py`.

## Design

AMOLED black, with elevation shown by lightness rather than glow. There's one signal-red accent, taken from the GM320's scroll wheel. Chakra Petch is used sparingly for numbers and headings, IBM Plex Sans for the interface, and JetBrains Mono for key strings. The mouse drawing is vector geometry traced from the product render with `tools/trace_mouse.py` (the photo itself isn't in the repo).

## How it works

- The GM320 shows up as a normal USB HID mouse and keyboard, plus vendor configuration channels. No driver is installed.
- **Remapping** uses Windows low-level keyboard/mouse hooks (`SetWindowsHookEx`). Events from bound buttons are swallowed and replaced with the profile's action via `SendInput`.
- **Profile switching** follows the foreground window (`SetWinEventHook(EVENT_SYSTEM_FOREGROUND)`, plus a light poll for window-title profiles).
- **Lighting** is sent as 8-byte HID feature reports (report `0x07`) on the `FF01` vendor collection (VID `30FA`, PID `1440`, Instant Microelectronics controller). The protocol was documented by the [OpenRGB](https://gitlab.com/CalcProgrammer1/OpenRGB) project (`Controllers/InstantMouseController`); this is an independent implementation, written with thanks to its contributors.

## Known limitations

- Games with kernel anti-cheat (Valorant, FACEIT, etc.) may ignore or dislike software remapping. For those, bind buttons in the official app's onboard profiles.
- Remapping doesn't reach apps running as administrator unless Better GM320 also runs as administrator.
- Per-app **DPI** isn't supported yet. The DPI button keeps cycling DPI in hardware.

## Roadmap

- Per-app DPI (needs the DPI protocol captured from the official app)
- Button chording, sticky buttons, axis lock (more X-Mouse parity)
- Writing onboard profiles directly, so the official app isn't needed even for setup

## License

GPL-3.0-or-later. See [LICENSE](LICENSE).
