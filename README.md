# MalCrypt

<p align="center"><img src="icons/malcrypt.png" alt="MalCrypt icon" width="110"></p>

English | [Русский](README.ru.md)

A desktop text & file encryptor whose cryptographic core is written in the esoteric language **Malbolge** and executed by an embedded virtual machine. The actual byte mixing happens inside the ternary machine — the shell only routes bytes and overlays the keystream onto the data. The 1.1.x line fixes the frozen-UI bugs of 1.0.0 and polishes the interface (themed scrollbars, a live VM console, an app icon, an honest slow-start screen), adds an in-app language switcher, a VM watchdog, cancel & progress reporting, and a hardened container format.

## Concept

```
┌──────────────────────────┐  stdin (salt, key, counter)   ┌──────────────────────────┐
│  Shell (Python +         │ ────────────────────────────► │  Malbolge VM             │
│  PyWebView / CLI)        │                               │  cipher_core.mal:        │
│                          │ ◄──────────────────────────── │  '/' in → 'p' crz →      │
│  base64 / .mlb / XOR     │  stdout (ternary keystream)   │  '<' out → 'v' hlt       │
└──────────────────────────┘                               └──────────────────────────┘
```

- **`malcrypt/malbolge_vm.py`** — a full Malbolge interpreter per Ben Olmstead's 1998 specification: ternary memory of 59049 words, A/C/D registers, the `xlat1`/`xlat2` tables, the ternary **crz** operation, instruction self-encryption after execution. Verified against the canonical programs (Hello world, cat).
- **`malcrypt/data/cipher_core.mal`** — the real Malbolge cipher core, synthesized by the `tools/forge_malbolge.py` tool: reads bytes via `/`, mixes them through the non-linear ternary **crz** operation, emits the keystream via `<`. An embedded copy ships inside the Python package, so the frozen executable always finds its core.
- **`malcrypt/cipher_engine.py`** — the MTSC-1 stream cipher: the VM keystream is XORed onto the data; the `.mlb` container carries the salt, the format version, a checksum and (v3) an HMAC-SHA256 authentication tag.

## MTSC-1 scheme

The key seed is derived from the password with PBKDF2-HMAC-SHA256 (120,000 iterations, random 16-byte salt). Each 512-byte block gets its own counter, and the VM is fed:

```
3 sweeps × [ kdf(1) | salt(1) | counter(1) ] × 96   (every byte enters via '/')
```

The bytes are mixed by the crz operation in the ternary memory region, then the VM emits 512 keystream bytes in a `out_i = crz(out_{i-1}, cell)` chain. Each data block is XORed against the **tail** of that 512-byte output, where all absorbed input has diffused into the machine state. Decryption is identical: same sequence → same keystream → XOR → original text. Roundtrip is proven by tests on Russian, English, mixed Unicode and binary data.

Container `.mlb`: `MLBC` | version | flags | salt(16) | crc32 | ciphertext | HMAC-SHA256 tag (version 3). Text mode encodes the same container in Base64. Version 3 authenticates the whole container with an HMAC-SHA256 tag derived from the password seed — a wrong password or any tampering is rejected deterministically, before the VM even runs. Version 2 falls back to the framed-plaintext + crc32 layers; containers written by 1.0.0 (version 1) remain decryptable.

## Running

```bash
pip install pywebview        # GUI dependency only
python main.py               # desktop app
```

CLI (no GUI dependencies):

```bash
python main.py --selftest                              # roundtrip proof
python main.py --cli encrypt --in f.txt --out f.txt.mlb --key "secret"
python main.py --cli decrypt --in f.txt.mlb --out f.txt --key "secret"
python main.py --show-core                             # Malbolge core source
python main.py --version
```

## Interface

Dark terminal theme, monospaced type. **Text** tab (input/result, key, encrypt/decrypt) and **Files** tab (drag-and-drop of any file). The **"Show Malbolge core code"** button opens the real executable `cipher_core.mal`. The **Live Malbolge VM** widget shows the ternary cycle counter, operation counters (`crz`, `in`, `out`), A/C/D registers and the current machine operation while encryption runs. The UI speaks **English and Russian** — switch languages in the header; the choice is remembered. Every long operation shows a progress bar with elapsed time and a stop button; VM runs are bounded by a step watchdog, so a stalled run reports an error instead of freezing the app.

## Rebuilding the core

`tools/forge_malbolge.py` synthesizes `cipher_core.mal` from scratch: symbolic C/D-pointer tracing, op placement into position-compatible cells, XLAT2 preimages for pointer constants, verification on the real VM (loading, 1:1 input/output, key/salt/counter sensitivity). Run: `python tools/forge_malbolge.py`. After any change to the core, regenerate the embedded copy with `python tools/embed_core.py`.

## Performance and limitations

- Text encrypts instantly; files run at roughly 0.5–1 MB/min in one process and several times faster on multi-core machines (blocks are executed in a process pool since 1.1.0; every 512 bytes = one VM run of ~10k ternary cycles).
- MTSC-1 is an educational esoteric cipher: the keystream changes completely with a different key, salt or block counter, but **crz fundamentally compresses differences** (no avalanche effect on single-bit input changes) and **has not undergone cryptographic analysis**. Use proven primitives for real secrets.

## Structure

```
malcrypt/            package: VM, engine, cipher_core.mal
tools/               core synthesizer + embedded-copy generator
ui/                  interface (HTML/CSS/JS, EN/RU)
tests/               VM and engine tests
.github/workflows    CI and release builds
```

## Development

```bash
pip install pytest
python -m pytest tests/ -q
```

Changelog — [CHANGELOG.md](CHANGELOG.md).

## License

[Apache-2.0](LICENSE) © 2026 RVMXL

Third-party components and their licenses are listed in [THIRD-PARTY-NOTICES.md](THIRD-PARTY-NOTICES.md) (Russian version: [THIRD-PARTY-NOTICES.ru.md](THIRD-PARTY-NOTICES.ru.md)).

## Support

If you find the project useful, you can support the author:

* **USDT (TRC-20):** `TCq2uVAyJXj8nhA9vZuE1PPMCVq7zVKUo6`
* **TON / USDT (TON):** `UQCgJWZwDLIZ9DTHslrPIFtrx1grTxR1I9Hm1hlnnlVtkTnG`
* **Solana (SOL / USDT):** `CGEmjACKaVNMVkSmurbz9eNT2jD7eHyuA8qdwLogN5Zz`
* **Monero (XMR):** `47bFVBzXMreKg4TFyFWrS6DPGG762dDnb23a2brw7pXxAHztfBBh1EKjTbCNDmUe4i6TsiLjBVB46b9NYZhJ4hL8QhP5oRy`
* **Bitcoin (BTC):** `bc1qax6cc08q5p0l944de4kapnangzw69nuzd9f53e`
* **Ethereum (ETH):** `0x72f0d50a7b88cc10D48015135215A2b1BD81AD0E`
