# MalCrypt 1.2.0 — the WebView2 boot speaks, and the app recovers itself

English | [Русский](RELEASE-1.2.0.ru.md)

The 1.1.9 log pinned the wedge down. The window opened and the UI thread pumped, but the page-load event never fired and evaluate_js was never called: the stall sits in the WebView2 environment/navigation stage, before the bridge exists. Worse, pywebview reports an environment failure only to its internal logger and returns silently — a blank window with no trace in malcrypt.log. A Task-Manager kill of a wedged window also leaves msedgewebview2.exe orphans behind, and those orphans are the prime suspect for poisoning the next launch. The crypto, the container format and the file flow are untouched — 1.2.0 reads and writes the same files as 1.1.9.

## Added

- **The WebView2 boot is fully traced.** Environment creation start, environment ready or **INIT FAILED (with the exception text)**, navigation start/completed — every stage lands in malcrypt.log with a timestamp. pywebview's internal logger is forwarded into the same file, so internal failures surface too.

- **Self-recovery.** If the environment fails or the boot stalls past 30 s, the window is recreated with a fresh WebView2 profile — one automatic attempt, no Task Manager required. The second attempt is observed by the watchdog and reported.

- **Startup sweep (Windows).** Orphaned WebView2 browser processes left by killed runs are terminated — identified by the --webview-exe-name=malcrypt.exe marker and a dead parent process only, so other apps' WebView2 instances are never touched. Stale profile dirs older than a day are removed with their sizes reported.

- **Deterministic profiles.** Each run gets its own folder under %LOCALAPPDATA%\MalCrypt\webview-profile-<pid>-<ts> instead of pywebview's created-then-deleted temp dir; the recovery window gets another fresh one, and leftovers are swept at the next start.

If a boot still wedges after the automatic recovery, malcrypt.log now contains the exact stage and — in the INIT FAILED case — the underlying WebView2 error text, which turns the next report into a direct diagnosis.
