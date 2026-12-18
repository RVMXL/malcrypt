# MalCrypt 1.1.8 — startup reliability: no more wedged boots, a log that names the stall

English | [Русский](RELEASE-1.1.8.ru.md)

A startup-reliability round driven by a real 1.1.7 log: a launch reached "UI loaded" and then hung forever — no crash, no error, an eternal boot overlay. The root cause sits in the Python↔JS bridge of the embedded browser: every round-trip waits on the WinForms UI thread, and one that faults during the fragile boot window can hang silently. The crypto, the container format and the file flow are untouched — 1.1.8 reads and writes the same files as 1.1.7.

## Fixed

- **VM readiness can no longer be delayed by the UI.** The VM-ready event is set before any status push, so a busy UI thread can no longer make an initialized VM look uninitialized (visible in 1.1.7 logs as "UI loaded - VM still loading" right after "VM ready").

- **No Python->JS pushes during boot.** The boot-time status push raced the bridge injection on the same UI thread. Pushes are disabled until JavaScript confirms the boot finished, and the UI re-polls the VM state once afterwards.

## Added

- **Deadlines on boot-time bridge calls.** A wedged round-trip now degrades to the explicit "UI bridge is not responding" screen with RETRY after 10 s instead of an eternal overlay.

- **Lazy core listing.** The Malbolge source loads on first open of the code modal, removing the heaviest round-trip from the boot path.

- **A boot watchdog in the startup log.** If the UI is not up within 120 s, the log names the exact stalled stage — WebView2 environment/navigation, bridge return path, or JS boot — so the next report pinpoints itself.

- **Runtime versions in the startup log** (pywebview + WebView2 runtime): these update independently of our releases and were the prime suspect behind "worked yesterday, hangs today".

## Changed

- **Windows: the WebView2 profile is unique per run again.** A profile shared in %LOCALAPPDATA% (1.1.7) could be locked by WebView2 child processes left over from a killed run, stalling every subsequent launch; a private-mode temp profile rules that out.

- **pywebview is pinned** (>=6.2.1,<6.3) so release binaries stop tracking a moving target.
