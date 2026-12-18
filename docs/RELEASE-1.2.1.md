# MalCrypt 1.2.1 — root cause: the API object led the injector through the whole UI framework

English | [Русский](RELEASE-1.2.1.ru.md)

The 1.2.0 logs cracked the wedge open. Every boot carried an attribute storm right after navigation, and the wedged runs showed it starting exactly 20 seconds late. The storm was pywebview's inject_pywebview: it walks dir() of the js_api object and recurses into every non-callable attribute to build the JS API list. Our MalCryptApi carried public `window` and `eng` attributes — so the walk descended into the whole pywebview/WinForms/WebView2 graph: hundreds of thousands of marshaled attribute reads, RecursionError floods (`Bounds.Empty.Empty.Empty…`, `DialogResult.Abort.Abort…`), UI-thread COM exceptions, boots taking 0.5–20 s, and in the worst case a full wedge with the watchdog starved along with it. That variance — fast on some runs, wedged on others — was the machine-dependent cost of marshaling a UI framework object graph. The crypto, the container format and the file flow are untouched.

## Fixed

- **The js_api surface is closed.** The window reference is private (`_window`), and MalCryptApi defines `__dir__` exposing only the API methods. The pywebview enumeration now sees exactly the API surface and finishes in milliseconds, deterministically — the storms, the stalls and the wedge mechanism are gone at the root, on every machine.

- **Forwarded log records are capped** at 2 KB so a pathological chain can no longer bloat malcrypt.log.

- **Honesty note:** the 1.2.0 orphan sweep killed 0 processes on the affected machine — the orphan theory was wrong (the user had already checked msedgewebview2.exe themselves). The sweep stays as cheap hygiene; the deterministic profiles and the boot instrumentation proved to be exactly the right tools: it was their trace that turned three days of wedges into a one-line root cause.

What to expect: boots complete in about a second every time, no attribute storms in the log, and the recovery/watchdog machinery of 1.2.0 stays as defense in depth.
