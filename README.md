# WT BR Monitor

A little Windows tool for Air RB players who would rather fly than calculate their uptier.

You can work out the match BR yourself by checking aircraft on the scoreboard. It's not exactly rocket science. I just wanted a way to hold Tab, get the answer, and get on with the match.

## Download

[Download WT BR Monitor 1.1.1 for Windows](https://github.com/Chirooon/wt-br-monitor/releases/latest)

Grab the setup EXE, pick a voice and you're good to go. No Python installation or admin rights needed. The installer is unsigned; the release includes a SHA-256 checksum so you can verify the file.

![Settings](docs/settings.png)

![Choose a voice](docs/installer.png)

## How it works

1. Open War Thunder in borderless or windowed mode and join an Air RB match.
2. Start WT BR Monitor. It runs quietly in the tray.
3. Hold Tab for about two seconds, then let go. You'll hear the result and, if enabled, see a small result card.

![Sample result card](docs/result.png)

Double-click the tray icon to change your voice or result display. You can use the second monitor, a small overlay, or just the voice. The installer includes previews of all five voices, from a radio copilot to a very reassuring ASMR voice for when the matchmaker isn't on your side.

## What changed in 1.1.1

- Fixed an issue where announcements could become much quieter after restarting War Thunder while BR Monitor stayed open.
- The voice now has its own Windows audio session and resets its own volume before every announcement. Game audio still fades down and back up smoothly.
- No changes to the voices or how BR is calculated.

See the [changelog](CHANGELOG.md) for previous changes.

## What changed in 1.1.0

- Faster and more reliable scoreboard reading, especially with cropped names, dim text and special aircraft icons.
- Custom/loadout-dependent BRs and ambiguous aircraft variants now contribute possible rating ranges instead of being thrown away.
- The scanner waits until the captured frames are processed before speaking.
- A clearer result card shows how many aircraft were used, the observed highest BR and the possible match ceiling.
- Launches in the background. Updates preserve your existing settings.

## A quick note on accuracy

Air RB normally has a 1.0 BR spread. The match ceiling, not the team average, determines your uptier. For example, 12.7 in a 13.3 match is a +0.7 uptier.

The tool reads visible friendly aircraft names and gets your own aircraft type from the game's local 8111 interface. It does not get the actual lobby BR directly. Some aircraft have multiple possible BRs and the other team may contain an aircraft you haven't seen. If the evidence only proves a range, it says so rather than making up an exact result. Poorly readable text can still cause missed rows.

The revised scanner recognized all 16 rows in a local test fixture and in one live scan, with no skipped rows. The match solver passed 30,000 simulated normal matchups. Neither means every live scan will be perfect.

No game memory access, client modification, simulated game inputs, hidden contacts, or screenshot uploads. Screen images are processed transiently in memory using Windows OCR. Preferences and numeric diagnostics stay on your PC. This is an unofficial community project, not endorsed by Gaijin; there is no guarantee of anti-cheat approval. Check the current game rules before using an overlay.

## Source

Windows x64, Python 3.12. Install dependencies with `python -m pip install -r requirements.txt`, then run `python launcher.py`. Use `python test_matchmaking.py` and `python test_reliability.py` to run the regression tests. Run `python test_voice_output.py --device` to check the isolated audio session with a silent test clip. `build.ps1` builds the portable app and, if NSIS is installed, the installer. See [Third-party notices](THIRD-PARTY-NOTICES.md) for licenses and source information. Shared Qt libraries are replaceable.

Aircraft BRs and custom ranges come from the [official aircraft list](https://wiki.warthunder.com/aviation?v=l), snapshot January 1, 2027. See also [matchmaking](https://wiki.warthunder.com/mechanics/matchmaking). War Thunder is a trademark of its owner.

I also made [TarmacWT](https://github.com/Chirooon/wt-skin-studio), a free skin manager for War Thunder.
