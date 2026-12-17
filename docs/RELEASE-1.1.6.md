# MalCrypt 1.1.6 — Windows starts in seconds: installer and portable editions

English | [Русский](RELEASE-1.1.6.ru.md)

A startup-speed round for Windows, driven by a real-usage timing (~22 s from double-click to window). The crypto, the container format and the UI flow are untouched — 1.1.6 reads and writes the same files as 1.1.5.

## Fixed

- **Windows: ~22 s startup is down to seconds.** The Windows build was a single self-extracting EXE: on every launch it unpacked the whole Python runtime and pywebview into a temp folder, and that extraction was the bulk of the startup time (made worse by antivirus re-scanning the temp files each launch). MalCrypt for Windows is now a regular folder layout — the runtime files sit on disk once, and launches skip the extraction entirely.

## Added

- **Two Windows editions** — pick either:
  - **Installer** (`malcrypt-1.1.6-win64-installer.exe`): installs to Program Files, Start-menu shortcut, optional desktop shortcut, clean uninstall.
  - **Portable** (`malcrypt-1.1.6-win64-portable.zip`): unpack anywhere and run `malcrypt.exe` — no installation, no registry changes.

## Removed

- **The "startup may take 10–15 s" boot note.** It described the self-unpacking single-file builds; with the folder layout the window appears in seconds and the boot overlay shows only the VM initialization status.

## Upgrading

- Linux and macOS builds are unchanged (single executable).
- 1.1.6 reads and writes the same containers as 1.1.3–1.1.5 (container v3, HMAC-SHA256) — no re-encryption needed.
