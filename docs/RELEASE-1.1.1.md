# MalCrypt 1.1.1 — interface polish: themed scrollbars, live VM console, files-tab eye, honest boot screen

English | [Русский](RELEASE-1.1.1.ru.md)

A small interface round driven by first-run feedback. The crypto, the container format and the CLI are untouched — 1.1.1 reads and writes exactly the same files as 1.1.0.

## Changed

- **Themed scrollbars.** Scrollbars now follow the terminal palette (dark track, neon-cyan thumb on hover) instead of the white OS default that stood out on dark panels.
- **Live Malbolge VM panel is a console now.** Instead of the static core dump it reports activity: core load, one line per VM run (ternary cycles, keystream bytes out, A/C/D registers, last op) and 10 % progress milestones. The full core source is still one click away in the "Show Malbolge core code" modal.

## Added

- **Show-password (eye) button on the Files tab**, matching the text tab.

## Fixed

- **Slow first launch is communicated honestly.** The boot screen says the first launch may take 10–15 s and that a transient "not responding" is normal — please wait. The bridge wait window grew from 10 s to 30 s, so the retry/error screen no longer appears during a slow but healthy start.
- **i18n module.** All UI strings live in a dedicated `ui/i18n.js` table; the boot screen is localized too. Language auto-pick: OS language starting with "ru" → Russian, any other → English; a manual choice is remembered.
