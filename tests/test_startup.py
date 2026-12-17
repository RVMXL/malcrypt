"""v1.1.5 regression tests: background VM init, readiness guard, status."""

import threading

import pytest

from malcrypt.cipher_engine import CipherError, MalCryptEngine


def main_api():
    import main
    return main.MalCryptApi()


def test_warm_up_prebuilds_template():
    eng = MalCryptEngine()
    assert eng._template is None            # lazy before warm-up
    eng.warm_up()
    assert eng._template is not None        # 59049-word memory ready
    assert len(eng._template) == 59049


def test_encrypt_waits_for_background_init():
    """An operation started while the VM warms up must wait, not race it."""
    api = main_api()
    th = threading.Thread(target=api.init_vm, daemon=True)
    th.start()
    r = api.encrypt_text("hello background VM", "pw")
    th.join(timeout=10)
    assert r["ok"], r
    assert api.vm_ready()
    back = api.decrypt_text(r["result"], "pw")
    assert back["ok"] and back["result"] == "hello background VM"


def test_vm_state_transitions():
    api = main_api()
    assert api.vm_state()["state"] == "loading"
    api.init_vm()
    st = api.vm_state()
    assert st["state"] == "ready" and st["secs"] >= 0
    assert api.vm_ready()


def test_require_vm_timeout():
    api = main_api()                        # init_vm never started
    with pytest.raises(CipherError, match="still initializing"):
        api._require_vm(timeout=0.2)


def test_vm_init_error_surfaces():
    api = main_api()
    api.eng.warm_up = lambda: (_ for _ in ()).throw(RuntimeError("boom"))
    api.init_vm()
    assert not api.vm_ready()
    assert api.vm_state()["state"] == "error"
    with pytest.raises(CipherError, match="failed to initialize"):
        api._require_vm()
    r = api.encrypt_text("x", "pw")         # must fail cleanly, not crash
    assert not r["ok"] and "failed to initialize" in r["error"]
