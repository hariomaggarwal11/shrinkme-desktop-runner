# ShrinkMe Desktop Runner

Desktop Camoufox runner with dark UI, Evomi proxy panel, and double-click .exe support.

## Features (upgraded from PixelStealthPilot reference)

- Dark dashboard / proxy / logs UI
- Local config vault (`~/.shrinkme_runner/config.json`)
- Evomi server / user / pass / session format / geo mode
- Proxy test button
- Log-normal dwell + humanize
- One-chain launch (follow server redirects, zero token forgery)
- PyInstaller path for double-click `.exe`

## Setup

```bash
pip install -r requirements.txt
python -m runner.gui
```

## Build double-click .exe

```bash
pyinstaller --onefile --windowed --name ShrinkMeRunner runner/gui.py
```

The binary lands in `dist/ShrinkMeRunner.exe`. Place it anywhere and double-click.

## Bounds

Same as prior analysis: single-session coherence partially controllable; cohort, side-channel, and attribution labels remain empirical.
