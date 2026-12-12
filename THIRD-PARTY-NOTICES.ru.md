# Сторонние компоненты и уведомления

MalCrypt распространяется по лицензии [Apache-2.0](LICENSE), но построен на стороннем программном обеспечении и собирается с его помощью. Здесь перечислены эти компоненты, их лицензии и роль в проекте. Там, где лицензия требует поставлять полный текст вместе с дистрибутивом, текст приведён ниже или дан ссылкой.

## Компоненты, распространяемые внутри собранных бинарников

### pywebview

- **Назначение:** десктопный GUI (нативное окно WebView с мостом Python↔JS).
- **Версия:** 5.x (`requirements.txt`: `pywebview>=5.0`).
- **Лицензия:** BSD 3-Clause («New BSD»).
- **Исходники:** https://github.com/r0x0r/pywebview
- **Условия:**

> Copyright (c) Roman Sirokov and pywebview contributors.
>
> Redistribution and use in source and binary forms, with or without modification, are permitted provided that the following conditions are met:
>
> 1. Redistributions of source code must retain the above copyright notice, this list of conditions and the following disclaimer.
> 2. Redistributions in binary form must reproduce the above copyright notice, this list of conditions and the following disclaimer in the documentation and/or other materials provided with the distribution.
> 3. Neither the name of the copyright holder nor the names of its contributors may be used to endorse or promote products derived from this software without specific prior written permission.
>
> THIS SOFTWARE IS PROVIDED BY THE COPYRIGHT HOLDERS AND CONTRIBUTORS "AS IS" AND ANY EXPRESS OR IMPLIED WARRANTIES, INCLUDING, BUT NOT LIMITED TO, THE IMPLIED WARRANTIES OF MERCHANTABILITY AND FITNESS FOR A PARTICULAR PURPOSE ARE DISCLAIMED. IN NO EVENT SHALL THE COPYRIGHT HOLDER OR CONTRIBUTORS BE LIABLE FOR ANY DIRECT, INDIRECT, INCIDENTAL, SPECIAL, EXEMPLARY, OR CONSEQUENTIAL DAMAGES (INCLUDING, BUT NOT LIMITED TO, PROCUREMENT OF SUBSTITUTE GOODS OR SERVICES; LOSS OF USE, DATA, OR PROFITS; OR BUSINESS INTERRUPTION) HOWEVER CAUSED AND ON ANY THEORY OF LIABILITY, WHETHER IN CONTRACT, STRICT LIABILITY, OR TORT (INCLUDING NEGLIGENCE OR OTHERWISE) ARISING IN ANY WAY OUT OF THE USE OF THIS SOFTWARE, EVEN IF ADVISED OF THE POSSIBILITY OF SUCH DAMAGE.

### PyInstaller

- **Назначение:** сборка автономных исполняемых файлов (артефакты релизов Windows/Linux/macOS).
- **Версия:** 6.x, только на этапе сборки.
- **Лицензия:** GPL-2.0-or-later, **с исключением для загрузчика (bootloader exception)**: загрузчик, встраиваемый в генерируемые исполняемые файлы, от этого условия освобождён, поэтому **исполняемые файлы, созданные PyInstaller (включая релизы MalCrypt), можно распространять под любой лицензией** — MalCrypt использует Apache-2.0.
- **Исходники и текст исключения:** https://pyinstaller.org → License, https://github.com/pyinstaller/pyinstaller/blob/develop/COPYING.txt

### CPython (среда исполнения Python)

- **Назначение:** среда исполнения, встраиваемая PyInstaller'ом в собранные бинарники (само приложение работает на Python 3.10+).
- **Лицензия:** Python Software Foundation License Version 2 (PSF-2.0) плюс сторонние вклады под разрешительными лицензиями; полный список — в файле `LICENSE` дерева исходников Python.
- **Исходники:** https://www.python.org/

### Эталонный интерпретатор Malbolge (Ben Olmstead, 1998)

- **Назначение:** `malcrypt/malbolge_vm.py` — точный порт семантики оригинального интерпретатора Malbolge 1998 года (`malbolge.c`); таблицы трансляции XLAT1/XLAT2 и нонарная таблица `crz` взяты дословно из этого эталона.
- **Лицензия:** общественное достояние (заявлено автором в исходном коде и документации).
- **Ссылки:** Ben Olmstead, "malbolge.c", 1998; спецификация: https://esolangs.org/wiki/Malbolge

## Упоминается в рантайме, но не распространяется

### JetBrains Mono

- **Назначение:** стек шрифтов UI (`ui/style.css`) называет его предпочтительным моноширинным; используется только если установлен в системе. **Файлы шрифта в комплект не входят** — цепочка завершается системными шрифтами.
- **Лицензия (при отдельной установке):** SIL Open Font License 1.1.
- **Исходники:** https://www.jetbrains.com/lp/mono/

## Только сборка / разработка (не распространяется)

| Компонент | Назначение | Лицензия |
|---|---|---|
| actions/checkout, actions/setup-python, actions/upload-artifact, actions/download-artifact | Шаги GitHub Actions | MIT |
| softprops/action-gh-release | Публикация релизов из CI | MIT |
| pytest | Локальный тестовый набор | MIT |

## Примечание о криптографии

Все криптографические примитивы (SHA-256, HMAC, PBKDF2-HMAC-SHA256, CRC-32) взяты из стандартной библиотеки Python (`hashlib`, `binascii`) — сторонние криптографические библиотеки не используются. Само ядро шифрования — код на Malbolge, исполняемый встроенной VM (`malcrypt/data/cipher_core.mal`), часть MalCrypt под Apache-2.0.
