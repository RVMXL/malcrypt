"""MalCrypt engine tests: MTSC-1 roundtrips and container handling."""

import base64

import pytest

from malcrypt.cipher_engine import MalCryptEngine, CipherError, MAGIC, BLOCK


@pytest.fixture(scope="module")
def engine():
    return MalCryptEngine()


SAMPLES = [
    "Hello, World! The quick brown fox jumps over the lazy dog 0123456789.",
    "Съешь же ещё этих мягких французских булок, да выпей чаю. Тест 123!",
    "Привет / Hello / Привіт — mixed юникод ✓ émoji 🚀 test",
    "x" * (BLOCK * 2 + 17),            # multi-block
]


def test_roundtrip_text(engine):
    for s in SAMPLES:
        ct = engine.encrypt_text(s, "пароль-Password-123")
        assert engine.decrypt_text(ct, "пароль-Password-123") == s


def test_roundtrip_empty(engine):
    ct = engine.encrypt_text("", "pw")
    assert engine.decrypt_text(ct, "pw") == ""


def test_roundtrip_binary(engine):
    data = bytes(range(256)) * 3 + b"\x00\xff\x10"
    box = engine.encrypt_bytes(data, "pw")
    assert engine.decrypt_bytes(box, "pw") == data


def test_wrong_password_detected(engine):
    ct = engine.encrypt_text("secret", "right")
    with pytest.raises(CipherError):
        engine.decrypt_text(ct, "wrong")


def test_container_structure_and_random_salt(engine):
    from malcrypt.cipher_engine import VERSION
    data = b"payload"
    box1 = engine.encrypt_bytes(data, "pw")
    box2 = engine.encrypt_bytes(data, "pw")
    assert box1[:4] == MAGIC
    assert box1[4] == VERSION                  # current container version
    assert box1[6:22] != box2[6:22]            # random salt
    assert box1[26:] != box2[26:]              # different ciphertext


def test_deterministic_keystream(engine):
    salt = bytes(range(16))
    kdf = bytes(range(32))
    ks1 = engine.keystream(salt, kdf, 0)
    ks2 = engine.keystream(salt, kdf, 0)
    assert ks1 == ks2
    ks3 = engine.keystream(salt, kdf, 1)
    assert ks3 != ks1                          # counter changes keystream


def test_corrupted_container_detected(engine):
    box = bytearray(engine.encrypt_bytes(b"important data", "pw"))
    box[-1] ^= 0xFF
    with pytest.raises(CipherError):
        engine.decrypt_bytes(bytes(box), "pw")


def test_file_roundtrip(engine, tmp_path):
    src = tmp_path / "note.txt"
    src.write_text("Файл — файл, data is data 📦", encoding="utf-8")
    box = tmp_path / "note.txt.mlb"
    engine.encrypt_file(str(src), str(box), "ключ123")
    out = tmp_path / "restored.txt"
    engine.decrypt_file(str(box), str(out), "ключ123")
    assert out.read_text(encoding="utf-8") == src.read_text(encoding="utf-8")


def test_text_armored_base64(engine):
    ct = engine.encrypt_text("armor test", "pw")
    raw = base64.b64decode(ct)
    assert raw[:4] == MAGIC
    assert engine.decrypt_text("  " + ct + "\n", "pw") == "armor test"


def test_core_source_available(engine):
    src = engine.core_source
    assert len(src) > 500
    assert all(33 <= ord(c) <= 126 or c == "\n" for c in src)


# ------------------------------------------------- 1.1.0 additions

def test_v1_container_still_decryptable(engine):
    """Containers written by 1.0.0 (sha256 seed, ver=1) must keep working."""
    import hashlib
    import struct
    from malcrypt.cipher_engine import MAGIC
    pw, data = "old-key", "legacy payload с кириллицей".encode("utf-8")
    salt = bytes(range(16))
    kdf = hashlib.sha256(pw.encode("utf-8")).digest()
    ks = engine.keystream(salt, kdf, 0, len(data) or 1)[:len(data)]
    body = bytes(a ^ b for a, b in zip(data, ks))
    import binascii
    box = (MAGIC + struct.pack("<BB", 1, 0) + salt
           + struct.pack("<I", binascii.crc32(data) & 0xFFFFFFFF) + body)
    assert engine.decrypt_bytes(box, pw) == data


def test_unicode_passwords(engine):
    for pw in ("пароль", "ключ🔑phrase", "密码", "p@$$w0rd !#"):
        ct = engine.encrypt_text("secret текст 🚀", pw)
        assert engine.decrypt_text(ct, pw) == "secret текст 🚀"


def test_cyrillic_multibyte_boundaries(engine):
    """UTF-8 multibyte chars spanning 512-byte block edges must survive."""
    s = "ж" * 600                                   # 1200 bytes, 3 blocks
    ct = engine.encrypt_text(s, "pw")
    assert engine.decrypt_text(ct, "pw") == s


def test_progress_callback(engine):
    seen = []
    # 3 blocks of data + the 6-byte v2 framing prefix -> 4 blocks total
    ct = engine.encrypt_text("x" * (BLOCK * 3), "pw",
                             on_progress=lambda d, n: seen.append((d, n)))
    assert seen[-1] == (4, 4)
    assert engine.decrypt_text(ct, "pw") == "x" * (BLOCK * 3)


def test_cancel(engine):
    import threading
    ev = threading.Event()
    ev.set()
    with pytest.raises(CipherError):
        engine.keystream(bytes(range(16)), bytes(range(32)), 0, BLOCK, None, ev)


def test_vm_watchdog_stops_runaway(engine, monkeypatch):
    import malcrypt.cipher_engine as ce
    monkeypatch.setattr(ce, "MAX_STEPS", 64)
    with pytest.raises(CipherError, match="watchdog"):
        engine.keystream(bytes(range(16)), bytes(range(32)), 0, BLOCK)


def test_embedded_core_matches_file():
    """The frozen-build fallback must never drift from cipher_core.mal."""
    from malcrypt.cipher_engine import _CORE_PATH, _load_core
    from malcrypt.data.cipher_core_embedded import CORE
    assert _CORE_PATH.read_text(encoding="utf-8") == CORE
    assert _load_core() == CORE


def test_parallel_path_matches_sequential(engine):
    """Pool-produced keystream bytes are identical to in-process runs."""
    from malcrypt.cipher_engine import _pool_init, _pool_run
    salt, kdf = bytes(range(16)), bytes(range(32))
    _pool_init(engine.core_source)
    for ctr in range(3):
        ks_pool, stats = _pool_run((salt, kdf, ctr))
        assert ks_pool == engine.keystream(salt, kdf, ctr, BLOCK)
        assert stats["steps"] > 0


def test_multiblock_pool_roundtrip(engine, monkeypatch):
    """>=4 blocks exercise the process pool; decrypt must still be exact."""
    data = bytes((i * 7 + 13) % 256 for i in range(BLOCK * 5 + 9))
    box = engine.encrypt_bytes(data, "pool-pw")
    monkeypatch.setattr(engine, "_mp_ok", False)   # force sequential decrypt
    assert engine.decrypt_bytes(box, "pool-pw") == data


def test_wrong_password_short_messages(engine):
    """Short texts must NEVER decrypt under a wrong password.

    Regression: v1 XORed plaintexts against the *first* VM output bytes,
    which barely depend on the key - some wrong-password attempts on short
    texts silently succeeded.  v2 used the tail of the 512-byte output
    plus a plaintext prefix plus crc32; since 1.1.3 (v3) the HMAC-SHA256
    tag makes the rejection deterministic.
    """
    import os
    for i in range(25):
        msg = os.urandom(1 + i % 12).hex()[:1 + i % 10]
        box = engine.encrypt_text(msg, f"pw{i}")
        for bad in ("wrong", "", "PW" + str(i)):
            with pytest.raises(CipherError):
                engine.decrypt_text(box, bad)


def test_framing_prefix(engine):
    """v2+ plaintexts are framed; decrypt strips the prefix transparently."""
    from malcrypt.cipher_engine import PREFIX, VERSION
    box = engine.encrypt_bytes(b"tiny", "pw")
    assert box[4] == VERSION
    assert engine.decrypt_bytes(box, "pw") == b"tiny"
    assert PREFIX != b"" and len(PREFIX) == 6


# ------------------------------------------------- 1.1.3 additions

def test_v3_tag_authenticates(engine):
    """v3 containers carry an HMAC-SHA256 tag; the body stays v2-compatible."""
    import struct
    from malcrypt.cipher_engine import HEADER, TAG_LEN
    box = engine.encrypt_bytes(b"authenticated", "pw")
    assert len(box) >= HEADER + TAG_LEN
    v2 = box[:4] + struct.pack("<B", 2) + box[5:-TAG_LEN]
    assert engine.decrypt_bytes(v2, "pw") == b"authenticated"


def test_v3_wrong_password_rejected_deterministically(engine):
    """Same container, many wrong passwords: rejection must never slip."""
    box = engine.encrypt_text("tiny", "right")
    for bad in ("wrong", "", "Wrong", "rignt", "password", "1234"):
        for _ in range(5):
            with pytest.raises(CipherError):
                engine.decrypt_text(box, bad)


def test_v3_wrong_password_skips_vm(engine, monkeypatch):
    """A wrong password must fail on the tag - before any VM run."""
    box = engine.encrypt_bytes(b"secret", "pw")
    calls = []
    monkeypatch.setattr(engine, "keystream",
                        lambda *a, **k: calls.append(1))
    with pytest.raises(CipherError):
        engine.decrypt_bytes(box, "wrong")
    assert calls == []


def test_v3_tampering_detected(engine):
    """Any flipped bit in header, body or tag must break authentication."""
    from malcrypt.cipher_engine import HEADER, TAG_LEN
    base = engine.encrypt_bytes(b"integrity matters", "pw")
    for pos in (10, HEADER, len(base) - TAG_LEN // 2, len(base) - 1):
        box = bytearray(base)
        box[pos] ^= 0x01
        with pytest.raises(CipherError, match="authentication"):
            engine.decrypt_bytes(bytes(box), "pw")
