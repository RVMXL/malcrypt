# MalCrypt 1.0.0 — first release: a Malbolge cipher core inside a desktop encryptor

[Русский](RELEASE-1.0.0.md) | English

MalCrypt 1.0.0 is the first release of the project: a desktop text & file encryptor whose cryptographic core is written in the esoteric language **Malbolge** and executed by an embedded virtual machine — every keystream byte transform happens inside the ternary machine, the shell only routes bytes and overlays the keystream onto the data.

## What's inside

- **A full Malbolge VM** (`malcrypt/malbolge_vm.py`) — Ben Olmstead's 1998 specification: ternary memory of 59049 words, A/C/D registers, the xlat1/xlat2 tables, the ternary crz operation, instruction self-encryption after execution. The interpreter is verified against the canonical programs: Hello world and cat produce the exact reference output.
- **The real cipher core** (`malcrypt/data/cipher_core.mal`) — a valid Malbolge program that reads bytes via `/`, mixes them with the non-linear ternary crz operation and emits the keystream via `<`. The core is synthesized by `tools/forge_malbolge.py` and validated on the VM (load, in/out matching, key/salt/counter sensitivity).
- **The MTSC-1 stream cipher** — the VM keystream is XORed onto the data; every 512-byte block uses its own salt and counter; the `.mlb` container carries a crc32 for wrong-key detection.
- **A terminal-style interface** — "Text" and "Files" tabs (drag-and-drop), a "Show Malbolge core code" button, and a Live Malbolge VM widget: the ternary cycle counter, crz/in/out ops and the A/C/D registers in real time.
- **CLI** — `--cli encrypt/decrypt`, `--selftest`, `--show-core`.

## Honest limitations

MTSC-1 is an educational esoteric cipher: the keystream fully changes when the key, salt or block counter changes, but the crz operation inherently contracts differences — there is no avalanche effect on single-bit differences and no cryptanalysis has been performed. Use proven primitives for real secrets.

## Artifacts

| Artifact | Platform |
|---|---|
| `malcrypt-1.0.0-win64.exe` | Windows 10/11 (x86_64) |
| `malcrypt-1.0.0-linux64` | Linux (x86_64) |
| `malcrypt-1.0.0-macos` | macOS (arm64) |

The GUI requires WebView2 (Windows 10/11 ships it). Portable builds, no installation; SHA-256 checksums are in `SHA256SUMS.txt` in the release.

## Building from source

```bash
pip install pywebview pytest
python main.py --selftest
python -m pytest tests/ -q
```
