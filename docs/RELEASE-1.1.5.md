# MalCrypt 1.1.5 — the VM warms up on its own thread, startup status on the console

English | [Русский](RELEASE-1.1.5.ru.md)

A startup round requested by real usage: the interface and the VM now load on separate threads, and the console explicitly says what is still loading. The crypto, the container format and the file flow are untouched — 1.1.5 reads and writes the same files as 1.1.4.

## Added

- **VM warm-up on its own thread.** The 59049-word Malbolge memory template is built in a background thread started the moment the window is created. The UI comes up first and never waits for the VM, and the first encrypt/decrypt is instant because the template is already warm.

- **Startup status in the console.** The console narrates the start: "initializing VM in the background..." right away, an explicit line after the window loads ("UI loaded - VM is still loading in the background..." or "UI loaded - VM ready"), and a final report with the measured initialization time ("VM ready in 0.12s").

- **The same status in the in-app VM log.** The Live Malbolge VM panel shows "VM initializing in the background…" and then "VM ready · 0.12s", so windowed builds without a console stay equally transparent.

## Changed

- **Readiness guard.** Operations started while initialization is still running now wait for it (up to 30 s) and report a clear error if it failed — instead of racing the lazy template build that used to happen on the first operation.
