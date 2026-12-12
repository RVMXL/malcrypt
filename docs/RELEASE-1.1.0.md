# MalCrypt 1.1.0 — the frozen-UI fix: watchdog, progress, cancel, EN/RU switch, hardened v2 format

English | [Русский](RELEASE-1.1.0.ru.md)

This release fixes the critical startup bugs of 1.0.0 — the interface could freeze at boot with the core stuck on «loading…» and an "endless encryption" state — and hardens the runtime: VM runs are now bounded, long operations can be cancelled, and the container format gained real wrong-password protection.

## Fixed

- **Frozen interface / endless encryption.** The JS bridge object was captured before pywebview injected it, so the app rendered but stayed dead: the Live VM widget hung on «loading core…» with all counters at zero, the "Show Malbolge core code" modal opened empty, and an encrypt attempt left the buttons disabled forever. The bridge is now resolved dynamically, with a boot screen, a retry button, and an explicit error if the bridge never appears.
- **Broken call path.** A callback signature mismatch could abort encryption with a TypeError even when the bridge worked; all failures now reach the UI as readable status messages.
- **Infinite hangs are impossible now.** Every VM run is bounded by a 400k-step watchdog (a normal run takes ~10k steps); a stalled run raises a clear error instead of freezing the app.

## Added

- **In-app language switcher (EN/RU)** in the header, remembered between sessions; defaults to the OS language. All labels, placeholders and statuses are localized.
- **Progress bar + STOP button** for every long operation: live percentage, elapsed time, cancellation between VM runs and inside the core's input loop.
- **Parallel block execution**: multi-block messages distribute VM runs across a process pool — large files encrypt several times faster on multi-core machines; falls back to sequential automatically.
- **Crash diagnostics**: windowed builds write `malcrypt_crash.log` to the temp directory and show a native message box instead of dying silently. `--version` added to the CLI.
- **Files tab rework**: drag-and-drop selects the file (name chip shown), encrypt/decrypt run on explicit press, dropped files save through a dialog; text decryption no longer overwrites the pasted payload.

## Changed

- **Container format v2** (still `.mlb`, magic `MLBC`):
  - password seed: PBKDF2-HMAC-SHA256, 120,000 iterations (was single SHA-256);
  - plaintext framed with a fixed 6-byte prefix, checked before the crc32;
  - each block is XORed against the **tail** of the 512-byte VM output instead of the head — this closes a v1 weakness where ~7% of wrong-password attempts on short texts silently succeeded, because the core's first output bytes barely depend on the absorbed key.
- Containers written by 1.0.0 (version 1) remain decryptable; new files require MalCrypt ≥ 1.1.0.

## Verification

- 30 VM/engine tests: roundtrips on English, Russian, mixed Unicode with emoji, block-boundary Cyrillic, binary data, empty input; wrong-password detection (100/100 rejections on short texts); watchdog; cancellation; v1 containers; embedded core consistency; the parallel path.
- `--selftest` passes 7/7 checks; the UI was additionally driven headless against a simulated delayed bridge to reproduce and verify the fix for the startup race.

## Artifacts

| Artifact | Platform |
|---|---|
| `malcrypt-1.1.0-win64.exe` | Windows 10/11 (x86_64) |
| `malcrypt-1.1.0-linux64` | Linux (x86_64) |
| `malcrypt-1.1.0-macos` | macOS (arm64) |

Portable builds, no installation; the GUI needs WebView2 (Windows 10/11 ships it). SHA-256 checksums are in `SHA256SUMS.txt` in the release.

## Build from source

```bash
pip install pywebview pytest
python main.py --selftest
python -m pytest tests/ -q
python main.py            # GUI
```
