# MalCrypt 1.1.7 — startup reliability: per-user WebView2 data folder, clean exit, startup log

English | [Русский](RELEASE-1.1.7.ru.md)

Follow-up on 1.1.6 installer reports: the first launch was fine, later launches hung. 1.1.7 hardens the startup path and makes any remaining hang diagnosable from a log file. The crypto, the container format and the UI flow are untouched — 1.1.7 reads and writes the same files as 1.1.6.

## Changed

- **WebView2 data folder: `%LOCALAPPDATA%\MalCrypt\webview`.** Previously the browser data folder was a per-launch system temp folder — something permissions or a leftover process could block, and the app would never come up. It now lives in a per-user writable location and is wiped on every exit (private mode), so each launch starts from a clean browser state.
- **Clean exit is enforced.** When the window closes and the GUI loop returns, the process force-exits: no hidden background process can survive the window and interfere with the next launch.

## Added

- **Startup log: `%LOCALAPPDATA%\MalCrypt\malcrypt.log`.** Timestamped launch sequence — process start, window creation, VM warm-up, UI load, exit or crash. **If a launch still hangs, send the last lines of this file** — they pinpoint the exact stage it stopped at, even in windowed builds without a console.

## Upgrading

- Reinstall from the new installer, or drop in the new portable zip. Linux and macOS builds are unchanged.
- 1.1.7 reads and writes the same containers as 1.1.3–1.1.6 (container v3, HMAC-SHA256) — no re-encryption needed.
