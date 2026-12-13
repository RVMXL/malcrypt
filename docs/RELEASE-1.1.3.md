# MalCrypt 1.1.3 — authenticated containers: instant, deterministic wrong-password rejection

English | [Русский](RELEASE-1.1.3.ru.md)

A security-hardening release for the container format. The Malbolge core, the keystream pipeline and the CLI are untouched — 1.1.3 reads and writes the same files as 1.1.0/1.1.1/1.1.2 and still reads every older container.

## Fixed

- **A wrong password could silently "decrypt" short messages to garbage.** Wrong-password detection rested on the v2 framing prefix and crc32 heuristics, while the VM keystream changes only in a few bits when the key changes (the crz operation compresses differences — no avalanche). On short texts ~0.07 % of wrong-password attempts slipped through and returned plausible-looking garbage instead of an error. CI caught this as a rare flake of `test_wrong_password_short_messages`; local stress runs (1 failure in 20) confirmed it.

## Added

- **Container v3 — Encrypt-then-MAC authentication.** Every new container now ends with a 32-byte **HMAC-SHA256** tag computed over the whole header and ciphertext. The tag key is derived from the same PBKDF2-HMAC-SHA256 seed (120,000 iterations), so:

  - a wrong password is rejected **deterministically** (no more probabilistic slips) and **instantly** — before the Malbolge VM runs, so a mistyped password no longer costs a 10–15 s VM run;
  - any tampering with the header, the ciphertext or the tag is rejected with the same error;
  - old **v1 and v2 containers remain fully readable** (v2 keeps its framing + crc32 layers).

## Compatibility

- Reads: v1 (1.0.0), v2 (1.1.0–1.1.2), v3 (1.1.3). Writes: v3.
