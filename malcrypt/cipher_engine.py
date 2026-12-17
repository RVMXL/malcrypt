"""MalCrypt cipher engine (MTSC-1 - Malbolge Ternary Stream Cipher v1).

All byte mixing happens inside the embedded Malbolge VM executing the real
forged core ``cipher_core.mal``; the host only routes bytes, packs the
container and XORs the data with the VM-produced keystream.

Container format (``.mlb`` file / base64 payload for text)::

    offset  size  field
    0       4     magic  b"MLBC"
    4       1     version (1 = legacy, 2 = PBKDF2 seed + framed payload,
                          3 = v2 + HMAC-SHA256 authentication tag)
    5       1     flags   = 0
    6       16    salt (random per message)
    22      4     crc32 of the plaintext (little endian)
    26      ...   ciphertext blocks
    end     32    HMAC-SHA256 tag over header+ciphertext (v3 only)

Keystream per block: the VM is fed

    sweep x [ kdf[j %% 32], salt[j %% 16], ctr4(j %% 4) ]   (j = 0..95)

where ``kdf`` derives from the password (see ``_derive_kdf``) and
``ctr4 = be32((i+1) * 2654435761 mod 2^32)``; the 512 bytes it prints are
aligned against the plaintext block.  Every byte transform except the final
XOR happens inside the Malbolge machine.

Wrong-password detection: the forged core's first output bytes depend only
weakly on the absorbed key, so v1's head-aligned XOR could sometimes
reproduce short plaintexts under a wrong password.  v2 therefore
  * XORs each block against the TAIL of the 512-byte VM output (all 864
    input bytes have been absorbed by then),
  * frames the plaintext with a fixed 6-byte prefix (``PREFIX``) that is
    checked before the CRC, and
  * keeps the crc32 check.
Those layers are still probabilistic: keystream differences are sparse, so
on short texts a wrong password could rarely slip past prefix+crc32.
v3 (1.1.3) closes this with a real authenticator - Encrypt-then-MAC: the
whole header+ciphertext is covered by an HMAC-SHA256 tag whose key derives
from the same PBKDF2 seed, so a wrong password (or any tampering) is
rejected deterministically and instantly, BEFORE the VM runs.  v1/v2
containers remain readable.

Robustness (added in 1.1.0):
  * every VM run is bounded by ``MAX_STEPS`` (normal run ~10k steps), so a
    corrupt/foreign program can never hang the app;
  * an optional ``threading.Event`` cancels long jobs between VM runs and
    inside the core's input loop;
  * blocks of multi-block messages are executed in a process pool (the VM
    itself stays single-threaded and spec-faithful).
"""

from __future__ import annotations

import base64
import binascii
import hashlib
import hmac
import os
import struct
from pathlib import Path
from typing import Callable, Optional

from .malbolge_vm import MalbolgeVM, MalbolgeError

MAGIC = b"MLBC"
VERSION = 3                      # containers written by this engine
HEADER = 26                      # magic + ver + flags + salt + crc32
TAG_LEN = 32                     # HMAC-SHA256 authentication tag (v3)
MAC_LABEL = b"MLBC3-MAC"         # domain separation for the tag key
BLOCK = 512                      # keystream bytes per VM run
GROUPS = 96                      # [kdf, salt, ctr] groups per absorb sweep
SWEEPS = 3                       # absorb sweeps (must match the forged core)
PREFIX = b"MLBC2:"               # plaintext framing for v2 (wrong-key tripwire)
PBKDF2_ITERS = 120_000           # container v2 seed derivation
MAX_STEPS = 400_000              # watchdog: ~40x a normal core run (~10k)

_CORE_PATH = Path(__file__).resolve().parent / "data" / "cipher_core.mal"

try:                              # embedded fallback for frozen/broken runs
    from .data.cipher_core_embedded import CORE as _EMBEDDED_CORE
except ImportError:               # pragma: no cover - generated at build time
    _EMBEDDED_CORE = None


class CipherError(Exception):
    """Container / key problems raised by the engine."""


def _load_core() -> str:
    """Locate cipher_core.mal; always succeeds thanks to the embedded copy."""
    for path in (_CORE_PATH,):
        try:
            return path.read_text(encoding="utf-8")
        except OSError:
            pass
    if _EMBEDDED_CORE:
        return _EMBEDDED_CORE
    raise CipherError("cipher_core.mal not found and no embedded copy")  # pragma: no cover


def _ctr4(i: int) -> bytes:
    return ((i + 1) * 2654435761 & 0xFFFFFFFF).to_bytes(4, "big")


def _derive_kdf(version: int, password: str, salt: bytes) -> bytes:
    pw = password.encode("utf-8")
    if version == 1:
        return hashlib.sha256(pw).digest()
    if version in (2, 3):
        return hashlib.pbkdf2_hmac("sha256", pw, salt, PBKDF2_ITERS)
    raise CipherError(f"unsupported container version {version}")


def _mac_key(kdf: bytes) -> bytes:
    """HMAC key for the v3 tag, derived from the same PBKDF2 seed."""
    return hmac.new(kdf, MAC_LABEL, hashlib.sha256).digest()


# --------------------------------------------------------------- vm workers
# Module-level helpers so a process pool can pickle them (Windows spawn-safe).

_WORKER_MEM: Optional[list[int]] = None


def _pool_init(core_source: str) -> None:
    global _WORKER_MEM
    _WORKER_MEM = MalbolgeVM.build_memory(core_source)


def _pool_run(job: tuple) -> tuple:
    """Run one keystream job: (salt, kdf, ctr). Returns (512 bytes, stats)."""
    salt, kdf, ctr = job
    # the VM encrypts memory in place, so every job gets its own copy
    vm = MalbolgeVM(_load_core(), memory=_WORKER_MEM.copy())
    _pump(vm, salt, kdf, ctr, BLOCK)
    return bytes(vm.out_bytes[:BLOCK]), vm.snapshot()   # type: ignore[attr-defined]


def _pump(vm: MalbolgeVM, salt: bytes, kdf: bytes, ctr: int, n: int,
          cancel_event=None) -> None:
    """Feed the core its absorb payload and collect n output bytes."""
    c4 = _ctr4(ctr)
    payload = bytes(b for _ in range(SWEEPS)
                    for j in range(GROUPS)
                    for b in (kdf[j % 32], salt[j % 16], c4[j % 4]))
    inp = iter(payload)
    out = bytearray()

    def in_fn():
        if cancel_event is not None and cancel_event.is_set():
            raise _Cancelled()
        try:
            return next(inp)
        except StopIteration:
            return None

    def out_fn(b: int) -> bool:
        out.append(b)
        return len(out) < n

    vm.out_bytes = out
    vm.run(input_fn=in_fn, output_fn=out_fn, max_steps=MAX_STEPS)
    if len(out) < n:
        raise CipherError(
            f"core stopped early ({len(out)}/{n} bytes after "
            f"{vm.steps} steps) - VM watchdog triggered")


class _Cancelled(Exception):
    """Internal: raised inside the VM when a job is cancelled."""


class MalCryptEngine:
    """Text/file encryptor backed by the embedded Malbolge VM."""

    def __init__(self, core_source: Optional[str] = None):
        self.core_source = core_source if core_source is not None else _load_core()
        self._template = None          # built lazily (59049-word memory)
        self._mp_ok = True             # flipped off if the pool is unavailable
        self.last_stats: dict = {}

    # ------------------------------------------------------------- keystream
    def warm_up(self) -> None:
        """Pre-build the 59049-word VM memory template.

        The GUI calls this once from a background thread the moment the
        window is created (1.1.5): the UI never waits for the VM, and the
        first encrypt/decrypt no longer pays the lazy load cost.
        """
        self._memory()

    def _memory(self) -> list[int]:
        if self._template is None:
            self._template = MalbolgeVM.build_memory(self.core_source)
        return self._template.copy()

    def keystream(self, salt: bytes, kdf: bytes, ctr: int,
                  n: int = BLOCK,
                  on_step: Optional[Callable[[dict], None]] = None,
                  cancel_event=None) -> bytes:
        """Run the Malbolge core once and return ``n`` keystream bytes."""
        if len(salt) != 16:
            raise CipherError("salt must be 16 bytes")
        if len(kdf) != 32:
            raise CipherError("kdf must be 32 bytes")
        vm = MalbolgeVM(self.core_source, memory=self._memory())
        try:
            _pump(vm, salt, kdf, ctr, n, cancel_event)
        except _Cancelled:
            raise CipherError("cancelled")
        self.last_stats = vm.snapshot()
        if on_step is not None:
            on_step(self.last_stats)
        return bytes(vm.out_bytes[:n])            # type: ignore[attr-defined]

    # --------------------------------------------------------- block batches
    @staticmethod
    def _align(ks: bytes, n: int, ver: int) -> bytes:
        """Pick the n keystream bytes that guard a plaintext block.

        v1 (legacy): the first n bytes of the VM output (original behavior).
        v2: the last n bytes - by then all 864 absorbed input bytes have
        diffused into the machine state, so a wrong password produces
        essentially unrelated bytes (the core's *first* outputs do not).
        """
        if n <= 0:
            return b""
        if ver == 1:
            return ks[:n]
        return ks[BLOCK - n:]

    def _run_blocks(self, sizes: list[int], salt: bytes, kdf: bytes, ver: int,
                    on_step: Optional[Callable[[dict], None]] = None,
                    on_progress: Optional[Callable[[int, int], None]] = None,
                    cancel_event=None) -> list[bytes]:
        """Aligned keystream for each block size in ``sizes``."""
        n_blocks = len(sizes)
        done = 0

        def tick(stats: Optional[dict] = None) -> None:
            nonlocal done
            done += 1
            if on_progress is not None:
                on_progress(done, n_blocks)
            if stats is not None and on_step is not None:
                on_step(stats)

        def sequential() -> list[bytes]:
            out = []
            for i in range(n_blocks):
                if cancel_event is not None and cancel_event.is_set():
                    raise CipherError("cancelled")
                ks = self.keystream(salt, kdf, i, BLOCK, on_step, cancel_event)
                out.append(self._align(ks, sizes[i], ver))
                tick()
            return out

        # Parallel path: worth it from ~4 blocks.  The first block always runs
        # in this process so the Live VM widget shows real register activity.
        if n_blocks >= 4 and self._mp_ok:
            try:
                from concurrent.futures import (
                    CancelledError, ProcessPoolExecutor, as_completed)
                workers = min(os.cpu_count() or 1, n_blocks - 1, 16)
                ks0 = self.keystream(salt, kdf, 0, BLOCK, on_step, cancel_event)
                tick()
                out = [None] * n_blocks                    # type: ignore
                out[0] = self._align(ks0, sizes[0], ver)
                jobs = [(salt, kdf, i) for i in range(1, n_blocks)]
                ex = ProcessPoolExecutor(workers, initializer=_pool_init,
                                         initargs=(self.core_source,))
                with ex:
                    futs = {ex.submit(_pool_run, j): k + 1
                            for k, j in enumerate(jobs)}
                    for fut in as_completed(futs):
                        if cancel_event is not None and cancel_event.is_set():
                            try:
                                ex.shutdown(wait=False, cancel_futures=True)
                            except TypeError:              # py<3.9
                                ex.shutdown(wait=False)
                            for f in futs:
                                f.cancel()
                            raise CipherError("cancelled")
                        try:
                            ks, stats = fut.result()
                        except CancelledError:
                            continue
                        out[futs[fut]] = self._align(ks, sizes[futs[fut]], ver)
                        tick(stats)
                return out                                  # type: ignore
            except CipherError:
                raise
            except Exception:          # noqa: BLE001
                # pool unavailable/flaky (spawn limits, sandbox, frozen exe):
                # keystream is deterministic, so redoing all blocks serially
                # can only cost time, never correctness
                self._mp_ok = False
        return sequential()

    # ------------------------------------------------------------ block ops
    @staticmethod
    def _xor(data: bytes, ks: bytes) -> bytes:
        return bytes(a ^ b for a, b in zip(data, ks))

    def encrypt_bytes(self, data: bytes, password: str,
                      on_step: Optional[Callable[[dict], None]] = None,
                      on_progress: Optional[Callable[[int, int], None]] = None,
                      cancel_event=None) -> bytes:
        salt = os.urandom(16)
        kdf = _derive_kdf(VERSION, password, salt)
        crc = binascii.crc32(data) & 0xFFFFFFFF
        padded = PREFIX + data
        chunks = [padded[i:i + BLOCK] for i in range(0, len(padded), BLOCK)]
        sizes = [len(c) for c in chunks]
        keys = self._run_blocks(sizes, salt, kdf, VERSION,
                                on_step, on_progress, cancel_event)
        body = b"".join(self._xor(c, ks) for c, ks in zip(chunks, keys))
        header = (MAGIC + struct.pack("<BB", VERSION, 0) + salt
                  + struct.pack("<I", crc))
        tag = hmac.new(_mac_key(kdf), header + body,
                       hashlib.sha256).digest()
        return header + body + tag

    def decrypt_bytes(self, container: bytes, password: str,
                      on_step: Optional[Callable[[dict], None]] = None,
                      on_progress: Optional[Callable[[int, int], None]] = None,
                      cancel_event=None) -> bytes:
        if len(container) < HEADER:
            raise CipherError("container too short")
        if container[:4] != MAGIC:
            raise CipherError("not a MalCrypt container")
        ver, flags = struct.unpack("<BB", container[4:6])
        if ver not in (1, 2, 3):
            raise CipherError(f"unsupported container version {ver}")
        if ver >= 3 and len(container) < HEADER + TAG_LEN:
            raise CipherError("container too short (missing "
                              "authentication tag)")
        salt = container[6:22]
        (crc,) = struct.unpack("<I", container[22:26])
        if ver >= 3:
            tag = container[-TAG_LEN:]
            body = container[26:-TAG_LEN]
        else:
            body = container[26:]
        kdf = _derive_kdf(ver, password, salt)
        if ver >= 3:                     # Encrypt-then-MAC: verify first
            expected = hmac.new(_mac_key(kdf), container[:HEADER] + body,
                                hashlib.sha256).digest()
            if not hmac.compare_digest(expected, tag):
                raise CipherError("wrong password or corrupted data "
                                  "(authentication failed)")
        n_blocks = (len(body) + BLOCK - 1) // BLOCK or 1
        sizes = [BLOCK] * n_blocks
        sizes[-1] = len(body) - (n_blocks - 1) * BLOCK
        keys = self._run_blocks(sizes, salt, kdf, ver,
                                on_step, on_progress, cancel_event)
        out = bytearray()
        for i in range(n_blocks):
            chunk = body[i * BLOCK:(i + 1) * BLOCK]
            out += self._xor(chunk, keys[i])
        padded = bytes(out)
        if ver >= 2:
            if not padded.startswith(PREFIX):
                raise CipherError("wrong password or corrupted data "
                                  "(framing mismatch)")
            padded = padded[len(PREFIX):]
        data = padded
        if binascii.crc32(data) & 0xFFFFFFFF != crc:
            raise CipherError("wrong password or corrupted data "
                              "(checksum mismatch)")
        return data

    # ------------------------------------------------------------ text API
    def encrypt_text(self, text: str, password: str,
                     on_step: Optional[Callable[[dict], None]] = None,
                     on_progress: Optional[Callable[[int, int], None]] = None,
                     cancel_event=None) -> str:
        raw = self.encrypt_bytes(text.encode("utf-8"), password,
                                 on_step, on_progress, cancel_event)
        return base64.b64encode(raw).decode("ascii")

    def decrypt_text(self, b64: str, password: str,
                     on_step: Optional[Callable[[dict], None]] = None,
                     on_progress: Optional[Callable[[int, int], None]] = None,
                     cancel_event=None) -> str:
        try:
            raw = base64.b64decode("".join(b64.split()), validate=True)
        except (binascii.Error, ValueError) as e:
            raise CipherError("invalid base64 payload") from e
        return self.decrypt_bytes(raw, password,
                                  on_step, on_progress,
                                  cancel_event).decode("utf-8")

    # ------------------------------------------------------------ file API
    @staticmethod
    def _write_verified(dst: Path, data: bytes) -> None:
        """Write, fsync and read the file back.

        A container must survive the gap between "encrypted OK" on screen
        and the moment it gets decrypted: cloud-sync clients, removable
        drives and abrupt shutdowns can persist a file incompletely, and a
        damaged container later reports as "wrong password or corrupted
        data".  Reading the file back right after the write turns that
        silent, delayed failure into an immediate, explicit one.
        """
        dst = Path(dst)
        with open(dst, "wb") as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        if dst.read_bytes() != data:
            try:
                dst.unlink()
            except OSError:                               # pragma: no cover
                pass
            raise CipherError(
                "written file failed read-back verification - the disk or "
                "a sync client stored it incompletely; the target was "
                "removed, please repeat the operation")

    def encrypt_file(self, src: str, dst: str, password: str,
                     on_step: Optional[Callable[[dict], None]] = None,
                     on_progress: Optional[Callable[[int, int], None]] = None,
                     cancel_event=None) -> int:
        data = Path(src).read_bytes()
        box = self.encrypt_bytes(data, password,
                                 on_step, on_progress, cancel_event)
        self._write_verified(Path(dst), box)
        return len(data)

    def decrypt_file(self, src: str, dst: str, password: str,
                     on_step: Optional[Callable[[dict], None]] = None,
                     on_progress: Optional[Callable[[int, int], None]] = None,
                     cancel_event=None) -> int:
        box = Path(src).read_bytes()
        data = self.decrypt_bytes(box, password,
                                  on_step, on_progress, cancel_event)
        self._write_verified(Path(dst), data)
        return len(data)

    def core_info(self) -> dict:
        return {
            "source": self.core_source,
            "length": len(self.core_source.replace("\n", "").strip()),
            "block": BLOCK,
            "steps": self.last_stats.get("steps", 0),
            "ops": self.last_stats.get("op_counts", {}),
            "version": VERSION,
            "pbkdf2_iters": PBKDF2_ITERS,
            "max_steps": MAX_STEPS,
        }
