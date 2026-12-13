# MalCrypt 1.1.4 — verified writes, per-tab cancel, honest wrong-password message

English | [Русский](RELEASE-1.1.4.ru.md)

A data-safety round around the file flow, driven by a real-world report: a PDF sometimes refused to decrypt with the message "wrong password or corrupted data" although the password was correct. The crypto, the container format and the CLI are untouched — 1.1.4 reads and writes the same files as 1.1.3.

## Fixed

- **STOP on one tab cancelled an operation on the other tab.** The text and files tabs shared a single cancellation event: pressing STOP on the text tab silently killed a long-running file operation (and vice versa). Each tab now has its own event.

- **Decrypting no longer silently overwrites an existing file.** When the auto-derived output name already exists, the result is written next to it as "name (1).ext".

## Added

- **Verified writes.** Encrypted containers and decrypted results are fsynced and read back after writing. An incompletely persisted file — a cloud-sync client grabbing it mid-write, a removable drive, an abrupt shutdown — used to surface only later, as "wrong password or corrupted data" at decrypt time; it is now caught immediately at write time with an explicit message, and the bad target is removed.

## Changed

- **The wrong-password message names the second suspect.** Damage to an `.mlb` container (truncation in transfer/sync, a single flipped bit) produces exactly the same error as a wrong password — the engine cannot and should not distinguish them. The message now reads "wrong password — or the container is damaged (truncated in transfer/sync)".
