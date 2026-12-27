# Проверка сторонних компонентов · 0.1.0

[Apache 2.0](../LICENSE) относится к собственным материалам AI Black Box. Эта проверка учитывает заявленные условия и файлы уведомлений в локальной сборке Windows x64. Юридическая проверка распространения встроенных компонентов остаётся открытой.

## Прямые зависимости

| Пакет | Версия | Условия по метаданным и текстам | Что входит в ZIP |
|---|---|---|---|
| filelock | 4.7.0 | MIT | LICENSE |
| orjson | 3.13.0 | MPL-2.0 AND (Apache-2.0 OR MIT) | Все три текста и ссылка на исходники |
| platformdirs | 4.16.0 | MIT | LICENSE |
| tzdata | 2026.6 | Apache-2.0 | LICENSE и LICENSE_APACHE |
| tzlocal | 5.4.5 | MIT | LICENSE.txt |
| zstandard | 0.26.0 | BSD-3-Clause | LICENSE |

Проверена [исходная поставка orjson 3.13.0](https://files.pythonhosted.org/packages/f2/72/380b97dc45bd162d23afe5194721ef678d9eac7cfaa549fe2873f7f0a518/orjson-3.13.0.tar.gz) по SHA-256 из uv.lock — d1de5eb04485110c5da4c657e49168995d55e076b1ce60f1a042e254f4186c4f. В сборке используется готовый пакет без собственных изменений. Ссылка и сумма доступны в THIRD-PARTY.md. При смене версии повторить сверку доступности исходников и встроенных зависимостей. См. [MPL 2.0, §3.2](https://www.mozilla.org/en-US/MPL/2.0/).

## Сборка Windows

- CPython 3.13.18. В licenses/Python.txt включён исходный комплект уведомлений Python, в том числе текст для libffi. Перед публикацией сверить соответствие фактически поставляемым библиотекам.
- [PyInstaller 6.22.3](https://pyinstaller.org/en/stable/license.html). Включён COPYING.txt. Для загрузчика действует специальное исключение. Инструменты разработки и тестирования не являются прямыми зависимостями CLI.
- Копии из [OpenSSL 3.5.10](https://github.com/openssl/openssl/blob/openssl-3.5.10/LICENSE.txt), [Expat 2.9.0](https://github.com/libexpat/libexpat/blob/R_2_9_0/expat/COPYING) и [Zstandard 1.6.0](https://github.com/facebook/zstd/blob/v1.6.0/LICENSE) хранятся в third_party исходного репозитория. Сборщик выбирает тексты по версии используемой библиотеки. Для неизвестной версии он отмечает REVIEW REQUIRED в THIRD-PARTY.md.
- SQLite 3.55.0. См. [заявление проекта о статусе поставляемого кода](https://sqlite.org/copyright.html).
- CPython получен через uv 0.14.0, python-build-standalone 20261215 для x86_64-pc-windows-msvc.
- В rc.8 библиотеки VC Runtime исключены из поставки. Для EXE требуется системный [Visual C++ Redistributable x64](https://learn.microsoft.com/en-us/cpp/windows/latest-supported-vc-redist?view=msvc-170) версии 14.44.35211.0 или новее. Проверка читает регистрацию x64 и версии обеих DLL в System32. Она не скачивает и не устанавливает пакет. Вопрос о правах включения этих DLL в собственную поставку не закрыт и не относится к новому составу ZIP.
- Сборка изолирует PATH на время PyInstaller. В rc.6 сторонний каталог в PATH добавлял 43 файла UCRT и api-ms-win-* из другой программы. В контрольном комплекте rc.7 их нет. Используется [системный UCRT Windows 10 и новее](https://learn.microsoft.com/en-us/cpp/windows/universal-crt-deployment?view=msvc-170). Проверка на чистой пользовательской машине перенесена в план после выпуска 0.1.0.
- Пофайловый список SHA-256 в third_party/windows-x64.json фиксирует 27 DLL и PYD. Исходники сверки — корень и DLLs дистрибутива Python, а также пакеты orjson и zstandard из окружения uv.lock. Любое добавление, удаление или изменение останавливает упаковку.
- Файл orjson-3.13.0-cargo.txt включает уведомления 22 пакетов Rust, включая itoap, zmij и xxhash-rust, а также заголовок yyjson.c. Включены и инструменты сборки. Наличие уведомления не означает, что библиотека связана с модулем. Для повторения сохраните архив по ссылке выше и выполните `uv run --locked python tools/rust_notices.py orjson-3.13.0.tar.gz`. Инструмент сверяет SHA-256 с uv.lock до чтения архива. Проверьте изменения текстов и условий вручную.

## Как повторить

Соберите ZIP по [инструкции](DEVELOPMENT.md). В распакованном ZIP сравните THIRD-PARTY.md, licenses/ и FILES.sha256. Проверьте список DLL и PYD. Сверьте версии с uv.lock и метаданными установленного окружения. Для Python-пакетов запустите сборку и проверку из каталога исходников.

~~~powershell
uv build --out-dir build/python
uv run --locked python tools/verify_python_package.py build/python
~~~

Наличие файлов и корректные суммы подтверждают состав сборки. Решение о публикации принимает владелец после сверки условий каждого компонента.
