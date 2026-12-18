#!/usr/bin/env python3
"""MalCrypt - text & file encryptor with a real Malbolge cipher core.

Usage:
    python main.py                # desktop GUI (PyWebView)
    python main.py --cli encrypt  --in FILE --out FILE --key SECRET
    python main.py --cli decrypt  --in FILE --out FILE --key SECRET
    python main.py --selftest     # roundtrip proof (ru/en/unicode/binary)
    python main.py --show-core    # print cipher_core.mal
"""

from __future__ import annotations

import argparse
import base64
import json
import logging
import os
import shutil
import sys
import tempfile
import threading
import time
import traceback
from pathlib import Path

from malcrypt.cipher_engine import BLOCK, CipherError, MalCryptEngine

APP_VERSION = "1.2.1"


def _data_dir() -> Path:
    """Per-user writable app-data dir: %LOCALAPPDATA%\\MalCrypt on Windows,
    XDG data dir elsewhere. Created on demand."""
    if os.name == "nt" and os.environ.get("LOCALAPPDATA"):
        d = Path(os.environ["LOCALAPPDATA"]) / "MalCrypt"
    elif os.environ.get("XDG_DATA_HOME"):
        d = Path(os.environ["XDG_DATA_HOME"]) / "malcrypt"
    else:
        d = Path.home() / ".local" / "share" / "malcrypt"
    try:
        d.mkdir(parents=True, exist_ok=True)
    except OSError:
        d = Path(tempfile.gettempdir()) / "malcrypt"
    return d


_LOG_FILE: Path | None = None
_LOG_LOCK = threading.Lock()

# cross-thread GUI boot state: attempt counter and wv2 stage flags (1.2.0)
_gui_state: dict = {}


def _log(msg: str) -> None:
    """Timestamped startup trace: the only window into a hung windowed run.

    One lock for every writing thread (vm warm-up, UI events, watchdog):
    concurrent appends used to tear lines. Every write is flushed before
    returning, and logging must never raise into the caller."""
    global _LOG_FILE
    with _LOG_LOCK:
        if _LOG_FILE is None:
            _LOG_FILE = _data_dir() / "malcrypt.log"
        line = f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] {msg}"
        try:
            print(line, flush=True)
        except Exception:                                    # noqa: BLE001
            pass                       # windowed builds may lack stdout
        try:
            if _LOG_FILE.exists() and _LOG_FILE.stat().st_size > 262144:
                keep = _LOG_FILE.read_text(encoding="utf-8",
                                            errors="replace")[-65536:]
                _LOG_FILE.write_text(keep, encoding="utf-8")
            with _LOG_FILE.open("a", encoding="utf-8") as f:
                f.write(line + "\n")
        except Exception:                                    # noqa: BLE001
            pass                       # logging must never kill the app


def _unique_dst(dst: Path) -> Path:
    """GUI decrypt derives the output name automatically; if it already
    exists, write next to it as "name (1).ext" instead of overwriting."""
    if not dst.exists():
        return dst
    k = 1
    while True:
        cand = dst.with_name(f"{dst.stem} ({k}){dst.suffix}")
        if not cand.exists():
            return cand
        k += 1


class MalCryptApi:
    """JavaScript bridge for the PyWebView UI."""

    def __init__(self):
        self.eng = MalCryptEngine()
        self._window = None
        # one event per tab: STOP on the text tab must never kill a file
        # operation running in parallel on the files tab (and vice versa)
        self._cancel_text = threading.Event()
        self._cancel_file = threading.Event()
        # VM initialization runs on its own thread (1.1.5): the window and
        # the UI come up first, the Malbolge memory template (59049 words)
        # is built in the background, and the console reports the status.
        self._vm_done = threading.Event()    # set when init finished (ok/fail)
        self._vm_error: str | None = None
        self._vm_secs = 0.0
        # Python->JS pushes are gated on _js_ready: pywebview's evaluate_js
        # blocks on a semaphore released by the WinForms UI thread, and a
        # push racing the bridge injection can wedge that thread (1.1.8).
        # JS sets the flag by calling ui_ready() after boot.
        self._js_ready = threading.Event()
        self._ui_loaded = threading.Event()

    def __dir__(self):
        # pywebview's inject_pywebview walks dir() of the js_api object and
        # recurses into EVERY non-callable attribute: public `window` and
        # `eng` made it descend into the whole pywebview/WinForms/WebView2
        # graph - the attribute storms and 0.5-20 s boot stalls of 1.2.0
        # (root cause, 1.2.1). Expose only the API surface: public methods.
        out = []
        for n in dir(type(self)):
            if n.startswith("_"):
                continue
            if callable(getattr(type(self), n)):
                out.append(n)
        return out

    # -------------------------------------------------------- vm readiness
    def vm_ready(self) -> bool:
        """True once the VM finished initializing without an error."""
        return self._vm_done.is_set() and self._vm_error is None

    def vm_state(self) -> dict:
        """Init status for the UI boot sequence."""
        if not self._vm_done.is_set():
            return {"state": "loading"}
        if self._vm_error:
            return {"state": "error", "error": self._vm_error}
        return {"state": "ready", "secs": self._vm_secs}

    def ui_ready(self) -> dict:
        """Called by JS when the boot sequence finished; from then on
        Python->JS pushes are allowed (see _push)."""
        if not self._js_ready.is_set():
            self._js_ready.set()
            _log("bridge: ui ready - JS boot complete, pushes enabled")
        return {"ok": True}

    def init_vm(self) -> None:
        """Thread target: pre-build the VM memory template in background."""
        t0 = time.monotonic()
        _log("vm: warm-up started")
        try:
            self.eng.warm_up()
        except Exception as e:                                # noqa: BLE001
            self._vm_error = f"{type(e).__name__}: {e}"
            self._vm_done.set()          # readiness first (1.1.8)
            _log(f"vm: FAILED - {self._vm_error}")
            print(f"[malcrypt] VM failed to initialize: {self._vm_error}",
                  file=sys.stderr)
            self._push("vmstatus", {"state": "error", "error": self._vm_error})
        else:
            self._vm_secs = round(time.monotonic() - t0, 2)
            # readiness first: it must never depend on a UI-side call
            # succeeding (1.1.8 - the push used to run before the event
            # and could stall behind a busy UI thread)
            self._vm_done.set()
            _log(f"vm: ready in {self._vm_secs}s")
            print(f"[malcrypt] VM ready in {self._vm_secs}s")
            self._push("vmstatus", {"state": "ready", "secs": self._vm_secs})
        finally:
            self._vm_done.set()

    def _require_vm(self, timeout: float = 30.0) -> None:
        """Wait for background VM init before an operation touches it."""
        if not self._vm_done.wait(timeout):
            raise CipherError("the VM is still initializing - please try "
                              "again in a moment")
        if self._vm_error:
            raise CipherError(f"VM failed to initialize: {self._vm_error}")

    def _vm_guard(self) -> dict | None:
        """Error dict when the VM is not ready to run, else None to proceed."""
        try:
            self._require_vm()
        except CipherError as e:
            return {"ok": False, "error": str(e)}
        return None

    # ------------------------------------------------------------- plumbing
    def _push(self, event: str, data: dict) -> None:
        if self._window is None:
            return
        if not self._js_ready.is_set():
            return        # never evaluate_js during the fragile boot window
        try:
            import json
            self._window.evaluate_js(
                "window.dispatchEvent(new CustomEvent('mlc',"
                f"{json.dumps({'detail': {'event': event, 'data': data}})}))"
            )
        except Exception:
            pass

    def _step(self, stats=None) -> None:
        self._push("vm", stats if stats is not None else self.eng.last_stats)

    def _progress_factory(self, label: str):
        """Throttled progress reporter (>=120 ms between UI updates)."""
        state = {"t": 0.0}

        def report(done: int, total: int) -> None:
            now = time.monotonic()
            if now - state["t"] < 0.12 and done < total:
                return
            state["t"] = now
            self._push("progress", {
                "label": label, "done": done, "total": total,
                "pct": round(100 * done / total) if total else 100,
            })

        return report

    @staticmethod
    def _wrap(fn, *args, **kwargs) -> dict:
        try:
            return {"ok": True, "result": fn(*args, **kwargs)}
        except CipherError as e:
            return {"ok": False, "error": str(e), "cancelled": "cancelled" in str(e)}
        except Exception as e:                                # noqa: BLE001
            return {"ok": False, "error": f"{type(e).__name__}: {e}"}

    # -------------------------------------------------------------- js api
    def app_version(self) -> str:
        return APP_VERSION

    def cancel(self) -> dict:
        """Compatibility: stop whatever is running on both tabs."""
        self._cancel_text.set()
        self._cancel_file.set()
        return {"ok": True}

    def cancel_text(self) -> dict:
        self._cancel_text.set()
        return {"ok": True}

    def cancel_file(self) -> dict:
        self._cancel_file.set()
        return {"ok": True}

    def _finish(self, ev: threading.Event, res: dict) -> dict:
        """Send a final 100% progress frame so the UI bar always completes."""
        if res.get("ok"):
            self._push("progress", {"done": 1, "total": 1, "pct": 100})
        ev.clear()
        return res

    def encrypt_text(self, text: str, key: str) -> dict:
        guard = self._vm_guard()
        if guard is not None:
            return guard
        return self._finish(self._cancel_text,
                            self._wrap(self.eng.encrypt_text, text, key,
                                       self._step, self._progress_factory("text"),
                                       self._cancel_text))

    def decrypt_text(self, text: str, key: str) -> dict:
        guard = self._vm_guard()
        if guard is not None:
            return guard
        return self._finish(self._cancel_text,
                            self._wrap(self.eng.decrypt_text, text, key,
                                       self._step, self._progress_factory("text"),
                                       self._cancel_text))

    def core_source(self) -> str:
        return self.eng.core_source

    def core_info(self) -> dict:
        return self.eng.core_info()

    def pick_open(self) -> dict:
        try:
            import webview
            files = self._window.create_file_dialog(
                webview.OPEN_DIALOG, allow_multiple=False)
            if not files:
                return {"ok": False, "error": "cancelled"}
            return {"ok": True, "result": str(files[0])}
        except Exception as e:                                # noqa: BLE001
            return {"ok": False, "error": str(e)}

    def pick_save(self, default_name: str) -> dict:
        try:
            import webview
            files = self._window.create_file_dialog(
                webview.SAVE_DIALOG, save_filename=default_name)
            if not files:
                return {"ok": False, "error": "cancelled"}
            return {"ok": True, "result": str(files[0])}
        except Exception as e:                                # noqa: BLE001
            return {"ok": False, "error": str(e)}

    def encrypt_file(self, path: str, key: str) -> dict:
        guard = self._vm_guard()
        if guard is not None:
            return guard
        src = Path(path)
        dst = src.with_name(src.name + ".mlb")

        def work():
            n = self.eng.encrypt_file(str(src), str(dst), key, self._step,
                                      self._progress_factory("file"),
                                      self._cancel_file)
            return {"out": str(dst), "bytes": n}

        return self._finish(self._cancel_file, self._wrap(work))

    def decrypt_file(self, path: str, key: str) -> dict:
        guard = self._vm_guard()
        if guard is not None:
            return guard
        src = Path(path)
        name = src.name[:-4] if src.name.endswith(".mlb") else src.name + ".out"
        dst = _unique_dst(src.with_name(name))

        def work():
            n = self.eng.decrypt_file(str(src), str(dst), key, self._step,
                                      self._progress_factory("file"),
                                      self._cancel_file)
            return {"out": str(dst), "bytes": n}

        return self._finish(self._cancel_file, self._wrap(work))

    def encrypt_bytes(self, name: str, b64data: str, key: str) -> dict:
        guard = self._vm_guard()
        if guard is not None:
            return guard
        data = base64.b64decode(b64data)

        def work():
            box = self.eng.encrypt_bytes(data, key, self._step,
                                         self._progress_factory("file"),
                                         self._cancel_file)
            return {"out_b64": base64.b64encode(box).decode("ascii"),
                    "out_name": name + ".mlb", "bytes": len(data)}

        return self._finish(self._cancel_file, self._wrap(work))

    def decrypt_bytes(self, name: str, b64data: str, key: str) -> dict:
        guard = self._vm_guard()
        if guard is not None:
            return guard
        box = base64.b64decode(b64data)

        def work():
            data = self.eng.decrypt_bytes(box, key, self._step,
                                          self._progress_factory("file"),
                                          self._cancel_file)
            out_name = name[:-4] if name.endswith(".mlb") else name + ".out"
            return {"out_b64": base64.b64encode(data).decode("ascii"),
                    "out_name": out_name, "bytes": len(data)}

        return self._finish(self._cancel_file, self._wrap(work))

    def save_bytes(self, name: str, b64data: str) -> dict:
        pick = self.pick_save(name)
        if not pick.get("ok"):
            return pick
        Path(pick["result"]).write_bytes(base64.b64decode(b64data))
        return {"ok": True, "result": pick["result"]}


def _webview2_runtime_version() -> str:
    """WebView2 runtime version from the EdgeUpdate registry: the pythonnet
    probe needs the CLR loaded, which may not be the case this early."""
    if os.name != "nt":
        return "n/a"
    try:
        import winreg
    except ImportError:                                      # noqa: F401
        return "n/a"
    guid = "{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}"    # Evergreen WebView2
    for root in (winreg.HKEY_LOCAL_MACHINE, winreg.HKEY_CURRENT_USER):
        for path in (rf"SOFTWARE\WOW6432Node\Microsoft\EdgeUpdate\Clients\{guid}",
                     rf"SOFTWARE\Microsoft\EdgeUpdate\Clients\{guid}"):
            try:
                with winreg.OpenKey(root, path) as k:
                    val = winreg.QueryValueEx(k, "pv")[0]
                    if val:
                        return str(val)
            except OSError:
                continue
    return "not found in registry"


def _log_runtime_versions(webview) -> None:
    """Record what actually runs: pywebview releases and WebView2 runtime
    updates land independently of ours (1.1.8)."""
    ver = "?"
    try:
        from importlib.metadata import version as _mdver
        ver = _mdver("pywebview")
    except Exception:                                        # noqa: BLE001
        try:
            from webview import _version
            ver = _version.__version__
        except Exception:                                    # noqa: BLE001
            pass
    line = f"gui: pywebview {ver}"
    if os.name == "nt":
        line += f" / WebView2 runtime {_webview2_runtime_version()}"
    _log(line)


def _harden_bridge() -> None:
    """Close the two pywebview hang holes (6.2.1, pinned): a faulted
    ExecuteScriptAsync never released the result semaphore, and the acquire
    had no timeout - one lost continuation wedged the calling thread (and
    with it the whole boot) forever. Bounded waits and fault-safe release
    turn both into recoverable degradations (1.1.9)."""
    try:
        from webview.platforms.edgechromium import EdgeChrome
        from System import Action, Func, Object, String
        from System.Threading.Tasks import Task
    except Exception as e:                                   # noqa: BLE001
        _log(f"bridge: hardening skipped ({type(e).__name__}: {e})")
        return

    def patched_evaluate_js(self, script: str, parse_json: bool = True):
        """Copy of EdgeChrome.evaluate_js 6.2.1: fault-safe release,
        bounded wait."""
        result = None
        semaphore = threading.Semaphore(0)

        def _callback(res) -> None:
            nonlocal result
            if parse_json and res is not None:
                try:
                    result = json.loads(res)
                except Exception:                            # noqa: BLE001
                    result = res
            else:
                result = res
            semaphore.release()

        def _continuation(task) -> None:
            try:
                _callback(json.loads(task.Result))
            except Exception as e:                           # noqa: BLE001
                # a faulted task (JS error, dead renderer) used to leave
                # the caller blocked forever
                _log(f"bridge: evaluate_js faulted, caller released: "
                     f"{type(e).__name__}")
                semaphore.release()

        try:
            self.webview.Invoke(
                Func[Object](
                    lambda: self.webview.ExecuteScriptAsync(script).ContinueWith(
                        Action[Task[String]](_continuation),
                        self.syncContextTaskScheduler,
                    )
                )
            )
            if not semaphore.acquire(timeout=20.0):
                _log("bridge: evaluate_js got no result in 20s - caller "
                     "released (webview may be wedged)")
        except Exception as e:                               # noqa: BLE001
            _log(f"bridge: evaluate_js invoke failed: {e}")
            semaphore.release()
        return result

    EdgeChrome.evaluate_js = patched_evaluate_js
    _log("bridge: hardened - bounded evaluate_js, fault-safe release")



def _use_fresh_profile() -> None:
    """Give WebView2 a deterministic per-run profile instead of pywebview's
    created-then-deleted temp folder: the path is known and sweepable, and
    the recovery attempt simply takes a new one (1.2.0)."""
    if os.name != "nt":
        return
    base = Path(os.environ.get("LOCALAPPDATA", str(Path.home()))) / "MalCrypt"
    d = base / f"webview-profile-{os.getpid()}-{int(time.time())}"
    d.mkdir(parents=True, exist_ok=True)
    import webview
    webview._state["storage_path"] = str(d)
    try:
        import webview.platforms.winforms as _wf
        _wf.cache_dir = str(d)
    except Exception:                                        # noqa: BLE001
        pass
    import atexit
    atexit.register(lambda p=d: shutil.rmtree(p, ignore_errors=True))
    _log(f"wv2: profile {d}")


def _log_pywebview_handler() -> None:
    """pywebview reports internal failures (env init, injection) only to its
    own logger: a failed WebView2 environment left a blank window with no
    trace in our log (1.2.0)."""

    class _Forward(logging.Handler):
        def emit(self, record: logging.LogRecord) -> None:
            try:
                msg = f"pywebview: {record.getMessage()}"
                _log(msg[:2000])
            except Exception:                                # noqa: BLE001
                pass

    logging.getLogger("pywebview").addHandler(_Forward())


def _instrument_webview() -> None:
    """Trace the WebView2 boot stages into malcrypt.log: env creation start,
    environment ready/failed, navigation start/completed. The failure branch
    matters most - pywebview silently returns on IsSuccess=False and the app
    sits on a blank window forever (1.2.0)."""
    _log_pywebview_handler()
    if os.name != "nt":
        return
    try:
        from webview.platforms.edgechromium import EdgeChrome
    except Exception as e:                                   # noqa: BLE001
        _log(f"wv2: instrumentation skipped ({type(e).__name__}: {e})")
        return

    orig_init = EdgeChrome.__init__
    orig_ready = EdgeChrome.on_webview_ready
    orig_nav_start = EdgeChrome.on_navigation_start
    orig_nav_done = EdgeChrome.on_navigation_completed

    def init_traced(self, form, window, cache_dir):
        _log(f"wv2: env creation starting (profile {cache_dir})")
        return orig_init(self, form, window, cache_dir)

    def ready_traced(self, sender, args):
        try:
            if not args.IsSuccess:
                err = str(args.InitializationException)
                _log(f"wv2: INIT FAILED - {err}")
                _gui_state["wv2_failed"] = err
                return
        except Exception as e:                               # noqa: BLE001
            _log(f"wv2: init handler error: {e}")
        _gui_state["wv2_ready"] = True
        _log(f"wv2: environment ready after "
             f"{time.monotonic() - _gui_state.get('wv2_t0', time.monotonic()):.1f}s")
        return orig_ready(self, sender, args)

    def nav_start_traced(self, sender, args):
        _log("wv2: navigation started")
        return orig_nav_start(self, sender, args)

    def nav_done_traced(self, sender, _):
        _log(f"wv2: navigation completed after "
             f"{time.monotonic() - _gui_state.get('wv2_t0', time.monotonic()):.1f}s")
        return orig_nav_done(self, sender, _)

    EdgeChrome.__init__ = init_traced
    EdgeChrome.on_webview_ready = ready_traced
    EdgeChrome.on_navigation_start = nav_start_traced
    EdgeChrome.on_navigation_completed = nav_done_traced
    _log("wv2: instrumentation active")


def _sweep_webview_debris() -> None:
    """A Task-Manager kill of a wedged window leaves WebView2 browser
    orphans behind - they hold profile locks and are the prime suspect for
    the wedges. Sweep them (only OUR children, only dead parents) plus
    stale profile dirs at startup (1.2.0)."""
    if os.name != "nt":
        return
    killed = _kill_orphaned_webview_children()
    removed, mb = _remove_stale_profiles()
    if killed or removed:
        _log(f"wv2: sweep - killed {killed} orphaned child process(es), "
             f"removed {removed} stale profile dir(s), freed {mb:.0f} MB")
    else:
        _log("wv2: sweep - nothing to clean")


def _kill_orphaned_webview_children() -> int:
    try:
        import ctypes
        import subprocess
        ps = ("Get-CimInstance Win32_Process "
              "-Filter \"Name='msedgewebview2.exe'\" "
              "| Select-Object ProcessId,ParentProcessId,CommandLine "
              "| ConvertTo-Json -Compress")
        out = subprocess.run(["powershell", "-NoProfile", "-Command", ps],
                             capture_output=True, text=True, timeout=15)
        if out.returncode != 0 or not out.stdout.strip():
            return 0
        data = json.loads(out.stdout)
        if isinstance(data, dict):
            data = [data]
        k32 = ctypes.windll.kernel32
        killed = 0
        for p in data:
            cmdline = p.get("CommandLine") or ""
            if "--webview-exe-name=malcrypt.exe" not in cmdline:
                continue                # another app's WebView2 - hands off
            pid, ppid = int(p["ProcessId"]), int(p["ParentProcessId"])
            handle = k32.OpenProcess(0x1000, False, ppid)  # QUERY_LIMITED_INFO
            if handle:
                k32.CloseHandle(handle)
                continue                # parent alive - not an orphan
            subprocess.run(["taskkill", "/F", "/T", "/PID", str(pid)],
                           capture_output=True, timeout=15)
            _log(f"wv2: killed orphaned webview child pid={pid} "
                 f"(parent {ppid} is gone)")
            killed += 1
        return killed
    except Exception as e:                                   # noqa: BLE001
        _log(f"wv2: orphan sweep skipped ({type(e).__name__}: {e})")
        return 0


def _remove_stale_profiles() -> tuple[int, float]:
    base = Path(os.environ.get("LOCALAPPDATA", str(Path.home()))) / "MalCrypt"
    candidates = list(base.glob("webview-profile-*")) if base.is_dir() else []
    for d in Path(tempfile.gettempdir()).glob("tmp*"):
        if (d / "EBWebView").is_dir():
            candidates.append(d)
    removed, freed, now = 0, 0.0, time.time()
    for d in candidates:
        try:
            if now - d.stat().st_mtime < 86400:
                continue        # today's - may belong to a running instance
            size = sum(f.stat().st_size for f in d.rglob("*") if f.is_file())
            shutil.rmtree(d, ignore_errors=True)
            if not d.exists():
                removed += 1
                freed += size / 1e6
        except OSError:
            continue
    return removed, freed


def _bind_window_events(api) -> None:
    """loaded/shown handlers for the current api._window; called again for
    the recovery window (1.2.0)."""

    def on_loaded() -> None:
        api._ui_loaded.set()
        if api.vm_ready():
            _log("gui: UI loaded - VM ready")
            print("[malcrypt] UI loaded - VM ready")
        else:
            _log("gui: UI loaded - VM still loading in the background")
            print("[malcrypt] UI loaded - VM is still loading in the "
                  "background...")
            # no Python->JS push here (1.1.8): boot() polls vm_state and
            # re-polls once after ui_ready; the vmstatus push follows

    def on_shown() -> None:
        _log("gui: window shown - UI thread pumping")

    api._window.events.loaded += on_loaded
    api._window.events.shown += on_shown


def _start_watchdog(api, attempt: int) -> None:
    """Boot monitor (1.2.0): 1 s resolution. Attempt 1 recovers once - a
    fresh window with a fresh WebView2 profile - when the environment fails
    or the boot stalls past 30 s; attempt 2 is only observed."""

    def watchdog() -> None:
        waited = 0
        while waited < 120:
            if api._js_ready.wait(1):
                return
            if _gui_state.get("attempt") != attempt:
                return                       # a recovery replaced this run
            waited += 1
            if attempt == 1 and _gui_state.get("wv2_failed"):
                _recover_window(api, attempt)
                return
            if attempt == 1 and waited >= 30 and not api._ui_loaded.is_set():
                _recover_window(api, attempt)
                return
            if waited % 15:
                continue
            if api._ui_loaded.is_set():
                _log(f"watchdog: JS boot not confirmed after {waited}s - "
                     "bridge return path or JS side stalled")
            else:
                _log(f"watchdog: page load not fired after {waited}s - "
                     "WebView2 env, navigation or bridge injection stalled")
        if _gui_state.get("attempt") == attempt:
            _log(f"watchdog: attempt {attempt} still wedged after 120s - "
                 "close the window and attach malcrypt.log")

    threading.Thread(target=watchdog, name=f"malcrypt-watchdog-{attempt}",
                     daemon=True).start()


def _recover_window(api, attempt: int) -> None:
    reason = _gui_state.get("wv2_failed") or "boot stalled past 30s"
    _gui_state["attempt"] = attempt + 1
    _log(f"gui: recovering from a stalled boot ({reason}) - recreating the "
         "window with a fresh WebView2 profile")
    try:
        import webview
        old = api._window
        api._ui_loaded.clear()
        api._js_ready.clear()
        _gui_state.pop("wv2_failed", None)
        _gui_state.pop("wv2_ready", None)
        _gui_state["wv2_t0"] = time.monotonic()
        _use_fresh_profile()
        ui = Path(__file__).resolve().parent / "ui" / "index.html"
        api._window = webview.create_window(
            f"MalCrypt v{APP_VERSION} // Malbolge Cipher Core",
            str(ui),
            js_api=api,
            width=1180, height=780,
            min_size=(960, 640),
            background_color="#05070d",
        )
        _log("gui: recovery window created")
        _bind_window_events(api)
        _start_watchdog(api, attempt + 1)
        old.destroy()
    except Exception as e:                                   # noqa: BLE001
        _gui_state["attempt"] = attempt
        _log(f"gui: recovery failed ({e}) - the window is left as is; "
             "close it manually and attach malcrypt.log")



def run_gui() -> None:
    import webview
    _harden_bridge()
    _instrument_webview()
    _log_runtime_versions(webview)
    _sweep_webview_debris()
    api = MalCryptApi()
    # UI on the main thread, VM on its own: the window comes up first, the
    # Malbolge template warms up in the background, and the console states
    # explicitly what is still loading (1.1.5).
    _log("gui: starting - VM warm-up goes to a background thread")
    print("[malcrypt] initializing VM in the background...")
    threading.Thread(target=api.init_vm, name="malcrypt-vm",
                     daemon=True).start()
    ui = Path(__file__).resolve().parent / "ui" / "index.html"
    _gui_state["attempt"] = 1
    _gui_state["wv2_t0"] = time.monotonic()
    _use_fresh_profile()
    api._window = webview.create_window(
        f"MalCrypt v{APP_VERSION} // Malbolge Cipher Core",
        str(ui),
        js_api=api,
        width=1180, height=780,
        min_size=(960, 640),
        background_color="#05070d",
    )
    _log("gui: window created")
    _bind_window_events(api)
    _start_watchdog(api, 1)
    # deterministic per-run profile (1.2.0): webview._state['storage_path']
    # points at our own folder; init_storage re-runs per create_window and
    # picks it up, so the recovery window simply gets a new one.
    webview.start(http_server=True)
    _log("gui: loop finished")


def run_selftest() -> int:
    eng = MalCryptEngine()
    cases = [
        "Hello, World! The quick brown fox jumps over the lazy dog 0123456789.",
        "Съешь же ещё этих мягких французских булок, да выпей чаю.",
        "Привет / Hello / Привіт — mixed юникод ✓ émoji 🚀",
        "Секретное сообщение на русском: пароль ℜγξ 42!",
        "x" * (BLOCK * 4 + 17),   # > 4 blocks -> exercises the process pool
        "",
    ]
    ok = 0
    for i, s in enumerate(cases):
        ct = eng.encrypt_text(s, "ключ-пароль🔑42")
        back = eng.decrypt_text(ct, "ключ-пароль🔑42")
        good = back == s
        ok += good
        print(f"[{i}] roundtrip {'OK ' if good else 'FAIL'} len={len(s)}")
    try:
        eng.decrypt_text(eng.encrypt_text("a", "1"), "2")
        print("[!] wrong-key detection: FAIL")
    except CipherError:
        print("[+] wrong-key detection: OK")
        ok += 1
    print(f"{ok}/{len(cases) + 1} checks passed")
    return 0 if ok == len(cases) + 1 else 1


def run_cli(args) -> int:
    eng = MalCryptEngine()
    try:
        if args.mode == "encrypt":
            n = eng.encrypt_file(args.inp, args.out, args.key)
            print(f"encrypted {n} bytes -> {args.out}")
        else:
            n = eng.decrypt_file(args.inp, args.out, args.key)
            print(f"decrypted {n} bytes -> {args.out}")
        return 0
    except CipherError as e:
        print(f"error: {e}", file=sys.stderr)
        return 2


def main() -> int:
    import multiprocessing
    multiprocessing.freeze_support()   # required for pools in frozen builds
    _log(f"main: start v{APP_VERSION} "
         f"(frozen={getattr(sys, 'frozen', False)}, pid={os.getpid()})")

    ap = argparse.ArgumentParser(description="MalCrypt - Malbolge cipher")
    ap.add_argument("--cli", dest="mode", choices=["encrypt", "decrypt"],
                    help="headless file mode")
    ap.add_argument("--in", dest="inp")
    ap.add_argument("--out", dest="out")
    ap.add_argument("--key")
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--show-core", action="store_true")
    ap.add_argument("--version", action="version", version=APP_VERSION)
    args = ap.parse_args()

    if args.show_core:
        print(MalCryptEngine().core_source)
        return 0
    if args.selftest:
        return run_selftest()
    if args.mode:
        if not (args.inp and args.out and args.key):
            ap.error("--cli requires --in, --out and --key")
        return run_cli(args)
    try:
        import webview  # noqa: F401
    except ImportError:
        print("pywebview is not installed: pip install pywebview\n"
              "CLI mode is still available: python main.py --cli ...")
        return 1
    try:
        run_gui()
    except Exception:                                     # noqa: BLE001
        # windowed builds have no console: persist the traceback where the
        # user can find it and pop a native message box instead of dying quiet
        log = Path(tempfile.gettempdir()) / "malcrypt_crash.log"
        tb = traceback.format_exc()
        _log("main: CRASH\n" + tb)
        try:
            log.write_text(tb, encoding="utf-8")
        except OSError:
            pass
        print(tb, file=sys.stderr)
        try:
            import ctypes
            ctypes.windll.user32.MessageBoxW(               # noqa: PLW
                None,
                f"MalCrypt failed to start.\nTraceback saved to:\n{log}",
                "MalCrypt crash", 0x10)
        except Exception:                                 # noqa: BLE001
            pass
        return 1
    # no ghost processes: once the window is gone, exit fully - lingering
    # .NET/pool baggage must never interfere with the next launch (1.1.7)
    _log("main: clean exit")
    os._exit(0)


if __name__ == "__main__":
    sys.exit(main())
