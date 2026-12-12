# MalCrypt

English | [Русский](README.md)

Desktop text & file encryptor whose cryptographic core is written in the esoteric language **Malbolge** and executed by an embedded virtual machine. The actual byte mixing happens inside the ternary machine — the shell only routes bytes and overlays the keystream onto the data.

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
- **`malcrypt/data/cipher_core.mal`** — the real Malbolge cipher core, synthesized by the `tools/forge_malbolge.py` tool: reads bytes via `/`, mixes them through the non-linear ternary **crz** operation, emits the keystream via `<`.
- **`malcrypt/cipher_engine.py`** — the MTSC-1 stream cipher: the VM keystream is XORed onto the data; the `.mlb` container carries the salt and a checksum.

## MTSC-1 scheme

Key: `kdf = sha256(password)`. Each message gets a random **salt** (16 bytes) and 512-byte blocks with a **counter**. Per block the VM is fed:

```
salt ×3 sweeps: [kdf(1), salt(1), ctr(1)] × 96   (each byte → '/', 'p', 'p', 'p')
```

The bytes are mixed with crz into the ternary memory region, then the VM emits 512 keystream bytes chained as `out_i = crz(out_{i-1}, cell)`. The keystream is XORed with the data block. Decryption is identical: the same sequence → the same keystream → XOR → original text. Reversibility is proven by tests on Russian, English, Unicode and binary data.

The `.mlb` container: `MLBC` | version | flags | salt(16) | crc32 | ciphertext. Text mode wraps the container in Base64.

## Running

```bash
pip install pywebview        # GUI only
python main.py               # desktop app
```

CLI (no GUI dependencies):

```bash
python main.py --selftest                              # reversibility proof
python main.py --cli encrypt --in f.txt --out f.txt.mlb --key "secret"
python main.py --cli decrypt --in f.txt.mlb --out f.txt --key "secret"
python main.py --show-core                             # print the Malbolge core
```

## Interface

Dark terminal theme, monospace font. Tabs: **Text** (input/output, key, encrypt/decrypt) and **Files** (drag-and-drop of any file). The **"Show Malbolge core code"** button opens the actual executable `cipher_core.mal`. The **Live Malbolge VM** widget shows the count of executed ternary cycles, operation counters (`crz`, `in`, `out`), the A/C/D registers and the current machine op while encrypting.

## Rebuilding the core

`tools/forge_malbolge.py` synthesizes `cipher_core.mal` from scratch: symbolic C/D pointer tracking, op placement into position-compatible cells, XLAT2 preimages for pointer constants, and validation on the real VM (load, 1:1 in/out, key/salt/counter sensitivity). Run: `python tools/forge_malbolge.py`.

## Performance & limitations

- Text encrypts instantly; files run at ~250 KB/s (each 512 bytes = one VM run, ~8k ternary cycles).
- MTSC-1 is an educational esoteric cipher: the keystream fully changes with the key, salt or block counter, but it has **no avalanche effect** on single-bit differences (the crz operation inherently contracts differences) and **has not been cryptanalyzed**. Use proven primitives for real secrets.

## Layout

```
malcrypt/            package: VM, engine, cipher_core.mal
tools/               core synthesizer
ui/                  interface (HTML/CSS/JS)
tests/               VM and engine tests
.github/workflows    CI and release builds
```

## Development

```bash
pip install pytest
python -m pytest tests/ -q
```

Changelog — [CHANGELOG.en.md](CHANGELOG.en.md).

## License

[Apache-2.0](LICENSE) © 2026 RVMXL

## Support

If you find this project useful, you can support the author:

* **USDT (TRC-20):** `TCq2uVAyJXj8nhA9vZuE1PPMCVq7zVKUo6`
* **TON / USDT (TON):** `UQCgJWZwDLIZ9DTHslrPIFtrx1grTxR1I9Hm1hlnnlVtkTnG`
* **Solana (SOL / USDT):** `CGEmjACKaVNMVkSmurbz9eNT2jD7eHyuA8qdwLogN5Zz`
* **Monero (XMR):** `47bFVBzXMreKg4TFyFWrS6DPGG762dDnb23a2brw7pXxAHztfBBh1EKjTbCNDmUe4i6TsiLjBVB46b9NYZhJ4hL8QhP5oRy`
* **Bitcoin (BTC):** `bc1qax6cc08q5p0l944de4kapnangzw69nuzd9f53e`
* **Ethereum (ETH):** `0x72f0d50a7b88cc10D48015135215A2b1BD81AD0E`
