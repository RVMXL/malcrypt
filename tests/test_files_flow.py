"""v1.1.4 regression tests: verified writes, unique dst, per-tab cancel."""

import pytest

from malcrypt.cipher_engine import CipherError, MalCryptEngine


@pytest.fixture(scope="module")
def engine():
    return MalCryptEngine()


def test_write_verified_roundtrip(tmp_path):
    p = tmp_path / "ok.bin"
    MalCryptEngine._write_verified(p, b"container-bytes")
    assert p.read_bytes() == b"container-bytes"


def test_write_verified_detects_incomplete_write(tmp_path, monkeypatch):
    """If the disk/sync stored the file incompletely, the write must fail
    loudly instead of leaving a container that later reports as
    "wrong password or corrupted data"."""
    from malcrypt import cipher_engine as ce
    p = tmp_path / "bad.bin"
    monkeypatch.setattr(ce.Path, "read_bytes",
                        lambda self: b"container-bytes"[:5], raising=True)
    with pytest.raises(CipherError):
        MalCryptEngine._write_verified(p, b"container-bytes")
    monkeypatch.undo()
    assert not p.exists()          # the bad target is removed


def test_damaged_container_reports_clear_error(engine, tmp_path):
    src, box = tmp_path / "doc.pdf", tmp_path / "doc.pdf.mlb"
    src.write_bytes(b"%PDF-1.7\n" + bytes(range(256)) * 16)
    engine.encrypt_file(str(src), str(box), "pw-123")
    raw = box.read_bytes()
    box.write_bytes(raw[:-1])                      # truncated in transfer
    with pytest.raises(CipherError) as e:
        engine.decrypt_file(str(box), str(tmp_path / "out.pdf"), "pw-123")
    assert "wrong password or corrupted data" in str(e.value)


def test_roundtrip_file_flow(engine, tmp_path):
    src, box, out = tmp_path / "a.pdf", tmp_path / "a.pdf.mlb", tmp_path / "a.pdf"
    src.write_bytes(bytes((i * 31 + 7) % 256 for i in range(4096)))   # 8 blocks
    engine.encrypt_file(str(src), str(box), "ключ-123")
    engine.decrypt_file(str(box), str(out), "ключ-123")
    assert out.read_bytes() == src.read_bytes()


def test_unique_dst_never_overwrites(tmp_path):
    import main
    dst = tmp_path / "doc.pdf"
    dst.write_bytes(b"original")
    assert main._unique_dst(dst) == tmp_path / "doc (1).pdf"
    (tmp_path / "doc (1).pdf").write_bytes(b"x")
    assert main._unique_dst(dst) == tmp_path / "doc (2).pdf"
    assert dst.read_bytes() == b"original"          # untouched
    assert main._unique_dst(tmp_path / "fresh.pdf") == tmp_path / "fresh.pdf"


def test_cancel_events_are_per_tab():
    api = main_api()
    api.cancel_text()
    assert api._cancel_text.is_set()
    assert not api._cancel_file.is_set()            # file op unaffected
    api._cancel_text.clear()
    api.cancel_file()
    assert not api._cancel_text.is_set()
    assert api._cancel_file.is_set()
    api.cancel()                                    # compat: both
    assert api._cancel_text.is_set() and api._cancel_file.is_set()


def main_api():
    import main
    return main.MalCryptApi()
