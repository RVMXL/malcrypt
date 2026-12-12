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
    data = b"payload"
    box1 = engine.encrypt_bytes(data, "pw")
    box2 = engine.encrypt_bytes(data, "pw")
    assert box1[:4] == MAGIC
    assert box1[4] == 1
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
