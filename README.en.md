# Ekran Senkron

[Türkçe](README.md) | **English**

A Windows tray app that mirrors the wallpaper playing on your main monitor in **Wallpaper Engine** to a
**Thermalright USB LCD** (1280×480) — live and animated — and fills the empty sides with a live
**CPU / RAM / GPU** panel. No TRCC needed: it talks to the screen directly over USB.

<p align="center">
  <img src="docs/lcd-ornek.png" width="720" alt="LCD view: wallpaper in the middle, system panels on the sides">
</p>

## Features

- **Live wallpaper:** Wallpaper Engine also plays the same wallpaper in a hidden off-screen window and only
  that window is captured — desktop icons and open windows never show up. The LCD follows wallpaper changes
  within seconds.
- **Video wallpapers** are played directly with FFmpeg.
- **Fit without cropping:** the 16:9 image fits the LCD completely; the gaps are filled with the image's edge
  color (or black / blurred). A "fill (crop)" mode is available too.
- **System panel:** CPU and RAM on the left, GPU load and temperature (NVIDIA) on the right; 60-second
  sparklines, accent color taken from the wallpaper, Bahnschrift typeface.
- **Loop while gaming:** while a fullscreen game runs on the main monitor, the LCD loops the last 6 seconds
  (video decoding stops, so the game is not affected) and goes back to live when you leave the game.
- **Clips:** a 6-second clip of every wallpaper is saved automatically (up to 200). Preview them in the
  "Clips" window and pin one to play on the LCD permanently; the choice survives restarts.
- Mutes Wallpaper Engine (so the audio doesn't play twice), single `.exe`, starts with Windows.

## How it works

| Source | Method |
| --- | --- |
| Scene / web wallpaper | Hidden window via `wallpaper64.exe -control openWallpaper ... -playInWindow` + Windows.Graphics.Capture |
| Video wallpaper | FFmpeg raw frames → JPEG with Pillow |
| If capture fails | Still image composited from the layers inside `scene.pkg` |
| LCD | JPEG frames over HID (protocol below) |

### LCD protocol

Worked out for interoperability with Thermalright's own software (VID `0416`, PID `5302`):

- HID interface 0; every report is 513 bytes (report ID `0` + 512 bytes of data).
- Handshake: `DA DB DC DD`, `[12]=1`; the reply contains the device serial.
- Frame: `DA DB DC DD | u32 2 | u16 width | u16 height | u32 2 | u32 jpeg_length` + JPEG, split into
  512-byte reports.
- The device needs ~20 ms to decode after each frame and cannot decode FFmpeg's mjpeg layout; JPEGs are
  encoded with Pillow.

## Setup

Requirements: Windows 10/11, Wallpaper Engine, a Thermalright 1280×480 USB LCD, Python 3.13, FFmpeg
(`winget install Gyan.FFmpeg`).

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt pyinstaller
.\.venv\Scripts\python.exe -m PyInstaller --noconfirm --onefile --noconsole --name "Ekran Senkron" --icon ekran_senkron.ico --hidden-import hid --hidden-import pynvml --collect-all windows_capture --collect-submodules comtypes --collect-submodules pycaw ekran_senkron.pyw
```

`tools\kur.ps1` (run as administrator) copies the exe to `uygulama\`, adds it to Startup and disables TRCC's
`TRCCAppStartup` task (both can't drive the LCD at the same time). To bring TRCC back:

```powershell
Enable-ScheduledTask -TaskName TRCCAppStartup
```

Settings live in `uygulama\ayarlar.json`, the log in `uygulama\gunluk.log`, clips in `uygulama\klipler\`.
The user interface is in Turkish.

## Tray menu

Sync now · Pause · Clips… · Save the current 6 seconds · Auto-save every wallpaper · Back to live ·
LCD view (fit with edge color / black / blurred, fill) · System panel · Open log · Quit

To record the clip of a specific wallpaper by name:

```powershell
.\.venv\Scripts\python.exe -I tools\record_clip.py "jinx"
```

## License

[MIT](LICENSE). Thermalright, HYTE and Wallpaper Engine are trademarks of their respective owners; this
project is not affiliated with them.
