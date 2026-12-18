"""Startup regression tests: background VM init, readiness guard,
status, and the v1.1.8 push gating / readiness ordering."""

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


def test_push_gated_until_ui_ready():
    """Python->JS pushes must stay silent until JS confirms boot (1.1.8):
    an early evaluate_js wedges the WinForms UI thread."""
    api = main_api()
    calls = []

    class FakeWin:
        def evaluate_js(self, script):
            calls.append(script)

    api._window = FakeWin()
    api._push("vmstatus", {"state": "ready"})
    assert calls == []                     # gated: boot not confirmed yet
    api.ui_ready()
    api._push("vmstatus", {"state": "ready", "secs": 0.03})
    assert len(calls) == 1 and "vmstatus" in calls[0]


def test_vm_done_set_before_push():
    """The VM-ready event must be set before any status push fires, so a
    busy UI thread can never make a ready VM look uninitialized."""
    import main as m

    api = m.MalCryptApi()
    seen = {}
    orig_push = api._push

    def spy(event, data):
        seen["vm_done"] = api._vm_done.is_set()
        return orig_push(event, data)

    api._push = spy                        # plain attr: instance-level override
    api.init_vm()
    assert seen.get("vm_done") is True
    assert api.vm_ready()


def test_harden_bridge_is_platform_safe():
    """_harden_bridge must never raise, with or without the .NET bridge:
    on non-Windows runs it simply logs 'hardening skipped' (1.1.9)."""
    import main as m

    m._harden_bridge()     # no-op + log on Linux, patch on Windows


def test_use_fresh_profile_noop_off_windows():
    """_use_fresh_profile must quietly no-op where WebView2 does not exist."""
    import main as m

    m._use_fresh_profile()


def test_sweep_debris_noop_off_windows():
    import main as m

    m._sweep_webview_debris()


def test_instrument_webview_noop_off_windows():
    import main as m

    m._instrument_webview()      # handler attached, EdgeChrome skipped


def test_remove_stale_profiles_sweeps_old_dirs(monkeypatch, tmp_path):
    import os as _os
    import time as _time

    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    base = tmp_path / "MalCrypt"
    old = base / "webview-profile-old"
    new = base / "webview-profile-new"
    old.mkdir(parents=True)
    new.mkdir(parents=True)
    past = _time.time() - 2 * 86400
    _os.utime(old, (past, past))

    import main as m

    removed, _freed = m._remove_stale_profiles()
    assert removed == 1
    assert not old.exists()
    assert new.exists()


def test_js_api_dir_is_closed_surface():
    """pywebview's inject_pywebview walks dir() of the js_api object and
    recurses into every non-callable attribute: public `window`/`eng`
    pulled in the whole WinForms/WebView2 graph - the 1.2.0 attribute
    storms and 0.5-20 s boot stalls. The surface must stay closed."""
    import main as m

    api = m.MalCryptApi()
    names = dir(api)
    assert "window" not in names
    assert "eng" not in names
    assert not any(n.startswith("_") for n in names)   # closed surface
    callables = [n for n in names if callable(getattr(api, n))]
    assert len(callables) >= 5                         # JS API intact


def test_pywebview_style_walk_terminates_cleanly():
    """Mirror pywebview's get_functions walk over the js_api: it must stay
    flat (no descent into foreign object graphs)."""
    import inspect
    import main as m

    api = m.MalCryptApi()
    seen = []

    def walk(obj, base=""):
        for name in dir(obj):
            if name.startswith("_"):
                continue
            full = f"{base}.{name}" if base else name
            attr = getattr(obj, name)
            seen.append(full)
            if inspect.isclass(attr) or (
                isinstance(attr, object) and not callable(attr)
                and hasattr(attr, "__module__")
            ):
                walk(attr, full)

    walk(api)
    assert len(seen) <= 60
    assert all("." not in s for s in seen)             # no descent at all
