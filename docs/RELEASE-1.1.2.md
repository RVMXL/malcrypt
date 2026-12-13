# MalCrypt 1.1.2 — app icon, elapsed-timer fix, third-party notices

English | [Русский](RELEASE-1.1.2.ru.md)

A packaging and polish release driven by real-usage feedback. The crypto, the container format and the CLI are untouched — 1.1.2 reads and writes exactly the same files as 1.1.0 and 1.1.1.

## Added

- **App icon.** A neon "M" glitch on the terminal-dark tile, in the social-preview style. Ships as `icons/malcrypt.png/.ico/.icns`; the Windows and macOS builds embed it automatically, Linux uses the PNG.

## Fixed

- **The elapsed-seconds counter could tick forever after a finished operation.** A late progress event arriving from the UI bridge after completion restarted the timer with nobody left to stop it. Late events are now ignored once the operation is finished, and starting a new operation can no longer inherit a live interval.

## Changed

- **Boot-screen wording.** The slow-start note no longer says "first launch": *any* launch may take 10–15 s, and a transient "not responding" window is normal — please wait.
