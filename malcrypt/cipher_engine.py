"""MalCrypt cipher engine (MTSC-1 - Malbolge Ternary Stream Cipher v1).

All byte mixing happens inside the embedded Malbolge VM executing the real
forged core ``cipher_core.mal``; the host only routes bytes, packs the
container and XORs the data with the VM-produced keystream.

Block format (``.mlb`` container / base64 payload for text)::

    offset  size  field
    0       4     magic  b"MLBC"
    4       1     version = 1
    5       1     flags   = 0
    6       16    salt (random per message)
    22      4     crc32 of the plaintext (little endian)
    26      ...   ciphertext blocks

Keystream per 512-byte block ``i``: the VM is fed

    sweep x [ kdf[j %% 32], salt[j %% 16], ctr4(j %% 4) ]   (j = 0..95)

where ``kdf = sha256(password)`` and ``ctr4 = le32((i+1) * 2654435761 mod
2^32)``; the 512 bytes it prints are XORed with the plaintext block.  Every
byte transform except the final XOR happens inside the Malbolge machine.
"""

from __future__ import annotations

import base64
import binascii
import hashlib
import os
import struct
from pathlib import Path
from typing import Callable, Optional

from .malbolge_vm import MalbolgeVM, MalbolgeError

MAGIC = b"MLBC"
VERSION = 1
HEADER = 26                      # magic + ver + flags + salt + crc32
BLOCK = 512                      # keystream bytes per VM run
GROUPS = 96                      # [kdf, salt, ctr] groups per absorb sweep
SWEEPS = 3                       # absorb sweeps (must match the forged core)

_CORE_PATH = Path(__file__).resolve().parent / "data" / "cipher_core.mal"


class CipherError(Exception):
    """Container / key problems raised by the engine."""


def _load_core() -> str:
    return _CORE_PATH.read_text(encoding="utf-8")


def _ctr4(i: int) -> bytes:
    return ((i + 1) * 2654435761 & 0xFFFFFFFF).to_bytes(4, "big")


class MalCryptEngine:
    """Text/file encryptor backed by the embedded Malbolge VM."""

    def __init__(self, core_source: Optional[str] = None):
        self.core_source = core_source if core_source is not None else _load_core()
        self._template = None          # built lazily (59049-word memory)
        self.last_stats: dict = {}

    # ------------------------------------------------------------- keystream
    def _memory(self) -> list[int]:
        if self._template is None:
            self._template = MalbolgeVM.build_memory(self.core_source)
        return self._template.copy()

    def _payload(self, salt: bytes, kdf: bytes, ctr: int) -> bytes:
        c4 = _ctr4(ctr)
        out = bytearray()
        for _ in range(SWEEPS):
            for j in range(GROUPS):
                out.append(kdf[j % 32])
                out.append(salt[j % 16])
                out.append(c4[j % 4])
        return bytes(out)

    def keystream(self, salt: bytes, kdf: bytes, ctr: int,
                  n: int = BLOCK, on_step: Optional[Callable[[dict], None]] = None
                  ) -> bytes:
        """Run the Malbolge core once and return ``n`` keystream bytes."""
        if len(salt) != 16:
            raise CipherError("salt must be 16 bytes")
        if len(kdf) != 32:
            raise CipherError("kdf must be 32 bytes")
        vm = MalbolgeVM(self.core_source, memory=self._memory())
        inp = iter(self._payload(salt, kdf, ctr))
        out = bytearray()

        def in_fn():
            try:
                return next(inp)
            except StopIteration:
                return None

        def out_fn(b: int) -> bool:
            out.append(b)
            return len(out) < n

        vm.run(input_fn=in_fn, output_fn=out_fn)
        self.last_stats = vm.snapshot()
        if on_step is not None:
            on_step(self.last_stats)
        if len(out) < n:
            raise CipherError("core produced too few keystream bytes")
        return bytes(out[:n])

    # ------------------------------------------------------------ block ops
    def _xor(self, data: bytes, ks: bytes) -> bytes:
        return bytes(a ^ b for a, b in zip(data, ks))

    def encrypt_bytes(self, data: bytes, password: str,
                      on_step: Optional[Callable[[dict], None]] = None) -> bytes:
        salt = os.urandom(16)
        kdf = hashlib.sha256(password.encode("utf-8")).digest()
        crc = binascii.crc32(data) & 0xFFFFFFFF
        blocks = [data[i:i + BLOCK] for i in range(0, len(data), BLOCK)] or [b""]
        body = bytearray()
        for i, chunk in enumerate(blocks):
            ks = self.keystream(salt, kdf, i, len(chunk) if len(chunk) < BLOCK
                                else BLOCK, on_step)
            body += self._xor(chunk, ks)
        return (MAGIC + struct.pack("<BB", VERSION, 0) + salt
                + struct.pack("<I", crc) + bytes(body))

    def decrypt_bytes(self, container: bytes, password: str,
                      on_step: Optional[Callable[[dict], None]] = None) -> bytes:
        if len(container) < HEADER:
            raise CipherError("container too short")
        if container[:4] != MAGIC:
            raise CipherError("not a MalCrypt container")
        ver, flags = struct.unpack("<BB", container[4:6])
        if ver != VERSION:
            raise CipherError(f"unsupported container version {ver}")
        salt = container[6:22]
        (crc,) = struct.unpack("<I", container[22:26])
        body = container[26:]
        kdf = hashlib.sha256(password.encode("utf-8")).digest()
        out = bytearray()
        for i in range(0, len(body), BLOCK):
            chunk = body[i:i + BLOCK]
            ks = self.keystream(salt, kdf, i // BLOCK, len(chunk), on_step)
            out += self._xor(chunk, ks)
        data = bytes(out)
        if binascii.crc32(data) & 0xFFFFFFFF != crc:
            raise CipherError("wrong password or corrupted data "
                              "(checksum mismatch)")
        return data

    # ------------------------------------------------------------ text API
    def encrypt_text(self, text: str, password: str,
                     on_step: Optional[Callable[[dict], None]] = None) -> str:
        raw = self.encrypt_bytes(text.encode("utf-8"), password, on_step)
        return base64.b64encode(raw).decode("ascii")

    def decrypt_text(self, b64: str, password: str,
                     on_step: Optional[Callable[[dict], None]] = None) -> str:
        try:
            raw = base64.b64decode("".join(b64.split()), validate=True)
        except (binascii.Error, ValueError) as e:
            raise CipherError("invalid base64 payload") from e
        return self.decrypt_bytes(raw, password, on_step).decode("utf-8")

    # ------------------------------------------------------------ file API
    def encrypt_file(self, src: str, dst: str, password: str,
                     on_step: Optional[Callable[[dict], None]] = None) -> int:
        data = Path(src).read_bytes()
        box = self.encrypt_bytes(data, password, on_step)
        Path(dst).write_bytes(box)
        return len(data)

    def decrypt_file(self, src: str, dst: str, password: str,
                     on_step: Optional[Callable[[dict], None]] = None) -> int:
        box = Path(src).read_bytes()
        data = self.decrypt_bytes(box, password, on_step)
        Path(dst).write_bytes(data)
        return len(data)

    def core_info(self) -> dict:
        return {
            "source": self.core_source,
            "length": len(self.core_source.replace("\n", "").strip()),
            "block": BLOCK,
            "steps": self.last_stats.get("steps", 0),
            "ops": self.last_stats.get("op_counts", {}),
        }
