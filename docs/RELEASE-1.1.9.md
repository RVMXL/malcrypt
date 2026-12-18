# MalCrypt 1.1.9 — bounded bridge: a fault can no longer wedge the boot

English | [Русский](RELEASE-1.1.9.ru.md)

A follow-up to the 1.1.8 startup round, driven by a new log. Three 1.1.8 launches booted cleanly (the JS boot confirmation from 1.1.8 works); then two launches wedged at a different stage — the page-load event never fired and the log stayed silent. The remaining wedge sits inside pywebview itself: its evaluate_js waits on a semaphore released by the UI thread, and a faulted script evaluation releases it never. The crypto, the container format and the file flow are untouched — 1.1.9 reads and writes the same files as 1.1.8.

## Fixed

- **evaluate_js is now fault-safe and bounded.** MalCrypt replaces pywebview's evaluate_js (the library is pinned, so the replacement matches) with a copy that releases the caller when an evaluation faults and waits at most 20 s instead of forever. A lost continuation — the mechanism behind both the 1.1.7 and the 1.1.8 wedges — can no longer hang a thread permanently; every fault is recorded in malcrypt.log.

## Added

- **RETRY reboots the page.** The retry button now reloads the UI, forcing a fresh bridge-injection attempt instead of re-running boot() against a possibly dead bridge.

- **A staged boot watchdog.** Every 15 s the log names the exact stage it is still waiting for — window shown, page loaded, JS boot confirmed — plus a new window-shown event in the trace, so even a quickly copied log pinpoints the stall.

- **Real runtime versions in the log.** The pywebview version and the installed WebView2 runtime now come from package metadata and the EdgeUpdate registry (the 1.1.8 probe returned "n/a").
