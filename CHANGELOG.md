# Changelog

English | [Русский](CHANGELOG.ru.md)

All notable changes to MalCrypt are documented here; the order is reverse-chronological, and the version date is the date of the release commit in git.

## [1.1.7] — 2026-12-17

A startup-reliability round after reports of 1.1.6 installer launches hanging on second and later runs; the crypto, the container format and the UI flow are untouched.

- Windows: **The WebView2 browser data folder moved out of the system temp directory.** It now lives in a per-user writable location (`%LOCALAPPDATA%\MalCrypt\webview`) instead of a per-launch temp folder that permissions or a leftover process could block. In private mode it is wiped on every exit, so each launch starts from a clean browser state — this removes the whole class of hangs caused by an inaccessible or locked browser data folder.
- All platforms: **Clean exit is enforced.** When the window closes and the GUI loop returns, the process force-exits — no hidden background process can survive the window and interfere with the next launch.
- All platforms: **Startup log.** `malcrypt.log` in the app data folder (`%LOCALAPPDATA%\MalCrypt` on Windows) records the launch sequence with timestamps — process start, window creation, VM warm-up, UI load, exit or crash — so a hang in a windowed build can now be diagnosed from the file: the last line pinpoints the exact stage it stopped at.

## [1.1.6] — 2026-12-17

A startup-speed round for Windows; the crypto, the container format and the UI flow are untouched.

- Windows: **Fixed: the app took ~20–22 s to start.** The Windows build was a single self-extracting EXE that unpacked the whole runtime into a temp directory on every launch, and that extraction dominated the startup time. Windows builds now ship as a regular folder layout, so launches skip the extraction.
- Windows: **Two editions.** An **installer** (Program Files, Start-menu and optional desktop shortcuts, clean uninstall) and a **portable** ZIP (unpack anywhere, run `malcrypt.exe`). Both start in seconds.
- All platforms: **The boot note "startup may take 10–15 s" is removed** — it described the self-unpacking builds; the boot overlay now shows only the VM initialization status.

## [1.2.1] — 2026-12-18

Root cause found — and it was ours. The 1.2.0 instrumentation paid for itself: every boot ran an attribute storm right after navigation, and the wedged runs showed it starting exactly 20 seconds late. The storm was pywebview's inject_pywebview walking dir() of the js_api object and recursing into every non-callable attribute — and our MalCryptApi carried public `window` and `eng` attributes, so the walk descended into the whole pywebview/WinForms/WebView2 graph: hundreds of thousands of marshaled attribute reads, RecursionError floods (`Bounds.Empty.Empty.Empty…`, `DialogResult.Abort.Abort…`), UI-thread COM exceptions, boots taking 0.5–20 s, and in the worst case a full wedge with the watchdog starved along with it. The crypto, the container format and the file flow are untouched.

- All platforms: **the js_api surface is closed.** The window reference is private (`_window`), and MalCryptApi defines `__dir__` exposing only the API methods — the pywebview enumeration now finishes in milliseconds, deterministically, on every machine.
- All platforms: forwarded pywebview log records are truncated to 2 KB, so a pathological chain can no longer bloat malcrypt.log.
- Honesty note: the 1.2.0 orphan sweep killed 0 processes on the affected machine — the orphan theory was wrong (the user had already checked msedgewebview2.exe themselves). The sweep stays as cheap hygiene; the deterministic profiles and the boot instrumentation stay exactly as valuable as 1.2.0 proved them to be.

## [1.2.0] — 2026-12-18

The 1.1.9 log pinned the wedge down: the window opens, the UI thread pumps, and evaluate_js is never called — the stall sits in the WebView2 environment/navigation stage, before the bridge even exists. pywebview reports an environment failure only to its internal logger and returns silently, leaving a blank window with no trace. A Task-Manager kill of a wedged window also leaves msedgewebview2.exe orphans behind, which are the prime suspect for poisoning the next launch. The crypto, the container format and the file flow are untouched.

- All platforms: **the WebView2 boot is now fully traced.** Every stage — environment creation start, environment ready or **INIT FAILED (with the exception text)**, navigation start/completed — lands in malcrypt.log with a timestamp, and pywebview's internal logger is forwarded into the same file. A stalled boot now names its stage instead of disappearing.
- Windows: **the app recovers on its own.** If the environment fails or the boot stalls past 30 s, the window is recreated with a fresh WebView2 profile (one automatic attempt); a Task-Manager kill is no longer the only way out.
- Windows: **startup sweep.** Orphaned WebView2 browser processes left by killed runs (identified by the --webview-exe-name=malcrypt.exe marker, only with a dead parent) are terminated, and stale profile dirs older than a day are removed. Profiles are now deterministic per-run folders under %LOCALAPPDATA%\MalCrypt instead of pywebview's created-then-deleted temp dirs.

## [1.1.9] — 2026-12-18

A follow-up to the 1.1.8 startup round, driven by a new log. Three 1.1.8 launches booted cleanly with the new JS boot confirmation working; then two launches wedged at a different stage — the page-load event never fired and the log stayed silent until the watchdog. The remaining wedge lives inside pywebview itself: its evaluate_js blocks a thread forever when a script evaluation faults, and the bridge injection uses it during boot. The crypto, the container format and the file flow are untouched.

- All platforms: **pywebview's evaluate_js is now fault-safe and bounded.** MalCrypt replaces it (pywebview is pinned, so the copy matches) with a version that releases the caller when an evaluation faults and waits at most 20 s instead of forever: one lost continuation can no longer wedge a thread — or the whole boot — permanently. Every fault lands in malcrypt.log.
- All platforms: **RETRY reboots the page, not just the boot loop.** The button now reloads the UI, forcing a fresh bridge-injection attempt; re-running boot() against a dead bridge could never recover.
- All platforms: **The boot watchdog reports every 15 s** and names the exact stage it is still waiting for (window shown → page loaded → JS boot confirmed); the window-shown event is logged too, so a copied log always carries a trace.
- All platforms: **The startup log reports the real pywebview version and the installed WebView2 runtime version** — read from the EdgeUpdate registry, because the 1.1.8 pythonnet probe returned "n/a".

## [1.1.8] — 2026-12-18

A startup-reliability round driven by a log from a wedged 1.1.7 launch. The bridge between Python and the embedded browser routes every call through the WinForms UI thread, and a round-trip that faults during the fragile boot window can hang that thread forever: the boot overlay never cleared and the log fell silent after "UI loaded". The crypto, the container format and the file flow are untouched.

- All platforms: **Fixed: VM readiness can no longer be delayed by the UI.** The VM-ready event is now set before any status push, so a busy or wedged UI thread can no longer make an initialized VM look uninitialized (visible in 1.1.7 logs as "UI loaded - VM still loading" after "VM ready").
- All platforms: **Fixed: no Python->JS pushes during boot.** pywebview's evaluate_js blocks until the WinForms UI thread releases it; our boot-time status push raced the bridge injection on that same thread. Pushes are now disabled until JavaScript explicitly confirms the boot finished (ui_ready), and the boot sequence re-polls the VM state once afterwards.
- All platforms: **Every boot-time bridge call has a deadline.** The JS side wraps the calls in a 10 s timeout: a wedged round-trip now degrades to the explicit "UI bridge is not responding" screen with RETRY instead of an eternal overlay.
- All platforms: **The core listing loads lazily.** The Malbolge source is fetched on first open of the code modal, removing the heaviest round-trip from the boot path.
- All platforms: **One-shot boot watchdog.** If the UI does not finish booting within 120 s, the startup log names the stalled stage (WebView2 environment/navigation vs bridge return path vs JS boot) instead of leaving a hang with no trace.
- All platforms: **The startup log records the pywebview and WebView2 runtime versions** — runtime updates land independently of our releases and were the prime suspect behind "worked yesterday, hangs today".
- Windows: **The WebView2 profile is unique per run again.** The shared %LOCALAPPDATA% profile of 1.1.7 could be locked by WebView2 child processes left over from a killed run, stalling every subsequent launch the same way; a private-mode temp profile makes cross-run locking impossible.
- Build: **pywebview is pinned** (>=6.2.1,<6.3) so release binaries stop tracking a moving target.

## [1.1.5] — 2026-12-17

A startup round: the VM initializes on its own thread and reports its status; the crypto, the container format and the file flow are untouched.

- All platforms: **The VM warms up on its own thread.** The 59049-word Malbolge memory template is built in a background thread started the moment the window is created: the interface and the VM no longer share the startup path, and the first encrypt/decrypt no longer pays the lazy load cost.
- All platforms: **Explicit startup status in the console.** The console now narrates the start — "initializing VM in the background..." right away, an explicit line after the window loads ("UI loaded - VM is still loading in the background..." or "UI loaded - VM ready"), and a final report with the measured initialization time ("VM ready in 0.12s").
- All platforms: **The in-app Live VM log shows the same status** ("VM initializing in the background…" → "VM ready · 0.12s"), so windowed builds run without a console stay equally transparent.
- All platforms: **Operations started before initialization completes wait for it** (up to 30 s) and report a clear error if it failed, instead of racing the lazy template build that used to happen on the first operation.

## [1.1.4] — 2026-12-13

A data-safety round around the file flow; the crypto, the container format and the CLI are untouched.

- All platforms: **Fixed: STOP on one tab cancelled an operation running on the other tab.** The text and files tabs shared a single cancellation event, so pressing STOP on the text tab silently killed a long file operation (and vice versa). Each tab now has its own event.
- All platforms: **Fixed: decrypting no longer silently overwrites an existing file.** When the auto-derived output name already exists, the result is written next to it as "name (1).ext" instead of replacing it.
- All platforms: **Written files are verified.** Encrypted containers and decrypted results are fsynced and read back after writing; an incompletely persisted file (cloud sync, removable drive, abrupt shutdown) is now caught immediately with an explicit message instead of surfacing later as a decryption failure.
- All platforms: **The wrong-password message names the second suspect.** Any damage to an `.mlb` container (truncation in transfer/sync, a flipped bit) produces exactly the same error as a wrong password. The message now reads "wrong password — or the container is damaged (truncated in transfer/sync)".

## [1.1.3] — 2026-12-13

Container authentication release; the keystream pipeline and the Malbolge core are untouched.

- All platforms: **Fixed: a wrong password could silently "decrypt" short messages to garbage (~0.07 % of attempts).** Wrong-password detection rested on framing-prefix + crc32 heuristics, while the VM keystream changes only in a few bits when the key changes. Container **v3** now authenticates the entire container (header + ciphertext) with an **HMAC-SHA256** tag derived from the same PBKDF2 seed: any wrong password or tampering is rejected deterministically — and instantly, before the Malbolge VM even starts, so a mistyped password no longer burns a full VM run. Old v1 and v2 containers remain fully readable.

## [1.1.2] — 2026-12-13

A packaging and polish release driven by real-usage feedback; the crypto and the container format are untouched.

- All platforms: **Fixed: the elapsed-seconds counter could tick forever after a finished operation.** A late progress event arriving from the UI bridge after completion restarted the timer with nobody left to stop it. Late events are now ignored once an operation is finished, and a new operation can no longer inherit a live interval.
- All platforms: **App icon.** A neon "M" glitch on the terminal-dark tile, in the social-preview style; `icons/malcrypt.png/.ico/.icns`, embedded into the Windows and macOS builds, PNG on Linux.
- All platforms: **Boot-screen wording.** The slow-start note no longer says "first launch" — any launch may take 10–15 s; a transient "not responding" window is normal.

## [1.1.1] — 2026-12-13

Interface polish round driven by first-run feedback; the crypto and the container format are untouched.

- All platforms: **Themed scrollbars.** Scrollbars follow the terminal palette now (dark track, neon-cyan thumb on hover) instead of the white OS default.
- All platforms: **Live VM panel shows activity, not the raw core dump.** The widget keeps a running console: core load report, one green line per VM run (cycles, keystream bytes, A/C/D registers, last op) and 10 % progress milestones. The full core code remains available behind the "Show Malbolge core code" modal.
- All platforms: **Show-password (eye) button added to the Files tab** — it was text-tab only.
- All platforms: **Honest slow-start messaging.** The boot screen explains that the first launch may take 10–15 s and that a transient "not responding" window is normal; the bridge wait window grew from 10 s to 30 s, so the retry/error screen can no longer appear during a slow but healthy start.
- All platforms: **i18n module.** Every UI string moved to a dedicated `ui/i18n.js` table (English primary, Russian secondary); the boot screen is fully localized too. Auto-pick unchanged: an OS language starting with "ru" selects Russian, anything else selects English; a manual choice is remembered.

## [1.1.0] — 2026-12-12

The "it actually works" release: fixes the frozen interface of 1.0.0, hardens the runtime, and adds language switching, progress reporting and cancellation.

- All platforms: **Fixed: UI froze at startup with an "endless encryption" state.** The JS bridge object was captured before pywebview injected it, so the app rendered but stayed dead — the core viewer hung on «loading…», the core-code modal was empty, and an encrypt attempt disabled the buttons forever. The bridge is now resolved dynamically with a boot screen, retry button and explicit error if it never appears.
- All platforms: **Fixed: a broken call path could still fail encryption** (`_step` callback signature mismatch surfaced as a TypeError); the bridge now reports every failure as a readable status message.
- All platforms: **VM watchdog.** Every core run is bounded (400k steps ≈ 40× a normal run), so a stalled or corrupt VM run raises a clear error instead of hanging the app forever.
- All platforms: **Cancel + progress.** Long operations show a live progress bar with percentage and elapsed time, plus a STOP button that interrupts the job between VM runs and inside the core's input loop.
- All platforms: **In-app language switcher (EN/RU)** in the header, remembered between sessions; defaults follow the OS language. All labels, placeholders and statuses are localized; counters use the active locale.
- All platforms: **Hardened container format v2.** Password seed derivation moved to PBKDF2-HMAC-SHA256 (120k iterations); plaintexts are framed with a fixed prefix and XORed against the tail of the 512-byte VM output. This closes a v1 weakness where some wrong-password attempts on short texts silently succeeded (the core's first output bytes barely depend on the key). Containers from 1.0.0 (v1) remain decryptable.
- All platforms: **Parallel block execution.** Multi-block messages distribute their VM runs across a process pool (~an order of magnitude faster on large files), with a transparent fallback to sequential execution where pools are unavailable. Fixed a memory-template sharing bug that corrupted pool runs.
- All platforms: **Files tab reworked.** Drag-and-drop now only selects the file (with a name chip); encrypt/decrypt run on explicit button press, and dropped files save through a save dialog. Decryption no longer overwrites the pasted payload in the text tab.
- All platforms: **Crash diagnostics.** In windowed builds, startup failures are written to `malcrypt_crash.log` in the temp directory and reported in a native message box instead of dying silently; `--version` added to the CLI.
- Windows: first-launch freeze reduced by bundling the core into the package (embedded fallback + `--add-data`) and by initializing multiprocessing correctly under PyInstaller (`freeze_support`).

## [1.0.0] — 2026-12-13

The first release: a text & file encryptor with a cryptographic core written in Malbolge, executed by an embedded virtual machine.

- All platforms: **Malbolge crypto core.** The `cipher_core.mal` core is synthesized by the `tools/forge_malbolge.py` tool and executed by a full Malbolge VM (ternary memory of 59049 words, A/C/D registers, xlat1/xlat2 tables, the crz operation, instruction self-encryption). All keystream byte transforms happen inside the machine; the shell only overlays the keystream onto the data.
- All platforms: **MTSC-1 stream cipher.** For every 512-byte block the VM receives the salt, the SHA-256 of the key and the block counter, and emits the keystream in an `out_i = crz(out_{i-1}, cell)` chain. Changing the key, salt or block counter changes the keystream completely (verified on the VM). The `.mlb` container carries the salt and a crc32 of the plaintext; wrong keys are detected.
- All platforms: **Terminal interface.** Text and Files tabs (drag-and-drop), a "Show Malbolge core code" button, and a Live Malbolge VM widget with the ternary cycle counter, crz/in/out operations and A/C/D registers.
- All platforms: **CLI and self-test.** `--cli encrypt/decrypt`, `--selftest` (roundtrip on Russian/English/Unicode/binary data, wrong-key detection), `--show-core`.
- All platforms: prebuilt release binaries for Windows, Linux and macOS.
