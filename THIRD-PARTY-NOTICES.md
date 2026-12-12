# Third-party components and notices

MalCrypt is licensed under [Apache-2.0](LICENSE), but it is built on top of and with the help of third-party software. This file lists those components, their licenses and what they are used for. Where the license requires shipping its full text with the distribution, it is reproduced below or linked.

## Components distributed inside the packaged binaries

### pywebview

- **Used for:** the desktop GUI (native WebView window with the Python↔JS bridge).
- **Version:** 5.x (`requirements.txt` pins `pywebview>=5.0`).
- **License:** BSD 3-Clause ("New BSD").
- **Source:** https://github.com/r0x0r/pywebview
- **Terms:**

> Copyright (c) Roman Sirokov and pywebview contributors.
>
> Redistribution and use in source and binary forms, with or without modification, are permitted provided that the following conditions are met:
>
> 1. Redistributions of source code must retain the above copyright notice, this list of conditions and the following disclaimer.
> 2. Redistributions in binary form must reproduce the above copyright notice, this list of conditions and the following disclaimer in the documentation and/or other materials provided with the distribution.
> 3. Neither the name of the copyright holder nor the names of its contributors may be used to endorse or promote products derived from this software without specific prior written permission.
>
> THIS SOFTWARE IS PROVIDED BY THE COPYRIGHT HOLDERS AND CONTRIBUTORS "AS IS" AND ANY EXPRESS OR IMPLIED WARRANTIES, INCLUDING, BUT NOT LIMITED TO, THE IMPLIED WARRANTIES OF MERCHANTABILITY AND FITNESS FOR A PARTICULAR PURPOSE ARE DISCLAIMED. IN NO EVENT SHALL THE COPYRIGHT HOLDER OR CONTRIBUTORS BE LIABLE FOR ANY DIRECT, INDIRECT, INCIDENTAL, SPECIAL, EXEMPLARY, OR CONSEQUENTIAL DAMAGES (INCLUDING, BUT NOT LIMITED TO, PROCUREMENT OF SUBSTITUTE GOODS OR SERVICES; LOSS OF USE, DATA, OR PROFITS; OR BUSINESS INTERRUPTION) HOWEVER CAUSED AND ON ANY THEORY OF LIABILITY, WHETHER IN CONTRACT, STRICT LIABILITY, OR TORT (INCLUDING NEGLIGENCE OR OTHERWISE) ARISING IN ANY WAY OUT OF THE USE OF THIS SOFTWARE, EVEN IF ADVISED OF THE POSSIBILITY OF SUCH DAMAGE.

### PyInstaller

- **Used for:** building the standalone executables (Windows/Linux/macOS release artifacts).
- **Version:** 6.x, build-time only.
- **License:** GPL-2.0-or-later, **with the PyInstaller bootloader exception**: the bootloader bundled into generated executables is exempt, so **executables produced by PyInstaller (including MalCrypt releases) may be distributed under any license** — for MalCrypt that is Apache-2.0.
- **Source & exception text:** https://pyinstaller.org → License, https://github.com/pyinstaller/pyinstaller/blob/develop/COPYING.txt

### CPython (Python runtime)

- **Used for:** the language runtime embedded in the packaged binaries by PyInstaller (the app itself runs on Python 3.10+).
- **License:** Python Software Foundation License Version 2 (PSF-2.0), plus contributions under other permissive licenses; see the full list in the Python source tree (`LICENSE` file).
- **Source:** https://www.python.org/

### Malbolge reference interpreter (Ben Olmstead, 1998)

- **Used for:** `malcrypt/malbolge_vm.py` is a faithful port of the semantics of the original 1998 Malbolge interpreter (`malbolge.c`); the translation tables XLAT1/XLAT2 and the nonary `crz` table are taken verbatim from that public-domain reference.
- **License:** Public domain (stated by the author in the original source and documentation).
- **Reference:** Ben Olmstead, "malbolge.c", 1998; http://www.malbolge.doleczek.150m.com/ (mirror), spec: https://esolangs.org/wiki/Malbolge

## Referenced at runtime, not distributed

### JetBrains Mono

- **Used for:** the UI font stack (`ui/style.css`) names it as the preferred monospace font; it is used only if already installed on the user's system. **No font files are bundled** — the fallback chain ends in system fonts.
- **License (if installed separately):** SIL Open Font License 1.1.
- **Source:** https://www.jetbrains.com/lp/mono/

## Build-time / development only (not distributed)

| Component | Purpose | License |
|---|---|---|
| actions/checkout, actions/setup-python, actions/upload-artifact, actions/download-artifact | GitHub Actions workflow steps | MIT |
| softprops/action-gh-release | Publishing GitHub releases from CI | MIT |
| pytest | Local test suite | MIT |

## Cryptography note

All cryptographic primitives (SHA-256, HMAC, PBKDF2-HMAC-SHA256, CRC-32) come from the Python standard library (`hashlib`, `binascii`) — no third-party crypto libraries are used. The cipher core itself is Malbolge code executed by the embedded VM (`malcrypt/data/cipher_core.mal`), part of MalCrypt under Apache-2.0.
