# WT BR Monitor

An unofficial local Windows companion for War Thunder Air Realistic Battles. Hold Tab for about two seconds to read visible aircraft names on the scoreboard, estimate the match BR range, and hear a short English callout.

## Download

Download **WT-BR-Monitor-1.0.1-Setup.exe** from [Releases](https://github.com/Chirooon/wt-br-monitor/releases). Run the per-user installer, listen to and choose your preferred voice, then open WT BR Monitor from the Start menu. No Python installation or administrator privileges required. The installer is unsigned; verify the SHA-256 checksum provided in the release before running.

![Settings preview](docs/settings.png)

![Installer voice selection](docs/installer.png)

## How to use

1. Start War Thunder in borderless/windowed mode and enter Air RB.
2. Open WT BR Monitor; choose a voice and where results appear (second monitor, in-game overlay, or hidden).
3. Hold Tab with the visible scoreboard for roughly two seconds; release it to hear the estimate.
4. Double-click the tray icon for settings. Right-click it to quit.

Five locally stored synthetic voice styles, a scanning bar, a brief result card, and smoothly restored audio ducking. No hover interaction or automatic game controls.

## Accuracy and privacy

The app reads the visible friendly scoreboard only while you hold Tab and uses localhost:8111 to identify your own aircraft. Air RB has a maximum 1.0 BR spread and normally at most four top-BR players on each team. The app preserves duplicate aircraft rows and requires the same top-BR count in two individual captures before ruling out a bracket. The own aircraft and catalog ceiling constrain possible match maxima. It does not assume the highest aircraft on the friendly team is necessarily the overall match maximum. When evidence cannot establish an exact tier, the app announces a lower bound or reports unknown. Custom/loadout-dependent BRs and ambiguous reads are skipped. Requires Windows OCR and a readable scoreboard; the bundled catalog may need updating as the game changes. The team average is diagnostic, not the matchmaking rule.

The app does not read or write game memory, inject code, simulate input, read hidden contacts, or upload screenshots. Screen images are processed transiently in memory using Windows OCR. It stores preferences and numeric scan diagnostics locally. The tool is unofficial, not endorsed by Gaijin, and no guarantee of anti-cheat approval is made. Check current game rules before using any overlay.

## Build from source

Windows x64, Python 3.12. Install dependencies with python -m pip install -r requirements.txt; run python launcher.py. Run python test_matchmaking.py for the deterministic solver regression suite. Use build.ps1 to build the portable Windows application and, if NSIS is installed, its installer. Shared Qt libraries are replaceable; see THIRD-PARTY-NOTICES.md for license and source information. Third-party components retain their own licenses.

Aircraft ratings are factual values from the [official aircraft list](https://wiki.warthunder.com/aviation?v=l), snapshot 2026-12-31. See [matchmaking](https://wiki.warthunder.com/mechanics/matchmaking). The original icon is independent of Gaijin branding. War Thunder is a trademark of its owner.


