# Changelog

English | [Русский](CHANGELOG.md)

All notable changes to MalCrypt are recorded here; newest first, the version date = the release commit date in git.

## [1.0.0] — 2026-12-13

First release: a text & file encryptor with a cryptographic core written in Malbolge, executed by an embedded virtual machine.

- All platforms: **Malbolge cipher core.** The `cipher_core.mal` core is synthesized by the `tools/forge_malbolge.py` tool and executed by a full Malbolge VM (ternary memory of 59049 words, A/C/D registers, xlat1/xlat2 tables, the crz operation, instruction self-encryption). All keystream byte transforms happen inside the machine; the shell only overlays the keystream onto the data.
- All platforms: **MTSC-1 stream cipher.** Per 512-byte block the VM receives the salt, the SHA-256 of the key and the block counter, and emits the keystream chained as `out_i = crz(out_{i-1}, cell)`. Changing the key, salt or block counter fully changes the keystream (verified on the VM). The `.mlb` container carries the salt and the crc32 of the plaintext; a wrong key is detected.
- All platforms: **terminal interface.** "Text" and "Files" tabs (drag-and-drop), a "Show Malbolge core code" button, and a Live Malbolge VM widget with the ternary cycle counter, crz/in/out operation counters and A/C/D registers.
- All platforms: **CLI and self-test.** `--cli encrypt/decrypt`, `--selftest` (reversibility on Russian/English/Unicode/binary data, wrong-key detection), `--show-core`.
- Build: CI running the VM and engine tests (19 tests), release binaries for Windows/Linux/macOS built with PyInstaller in GitHub Actions.
