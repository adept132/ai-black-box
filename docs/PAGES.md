# Website and releases · Сайт и релизы

## Local preview / Локальная проверка

Run from the source repository with Python 3.13 and uv. Use a fresh output directory each time. Open build/pages/index.html or build/pages/ru/index.html directly.

Выполняйте из исходного репозитория с Python 3.13 и uv. Выберите пустую папку для сборки. Откройте build/pages/ru/index.html с диска.

~~~sh
uv run --locked pytest -q tests/unit/test_site.py tests/unit/test_localization.py
uv run --locked python site/build.py build/pages
~~~

The site uses a synthetic demo and selected public assets. Never add real session logs, local reports or private maps. Without --base-url the preview requests no indexing and has no sitemap entries. For a production build use the actual HTTPS Pages URL including its project prefix and pass --repo OWNER/REPO. Add --release only for an existing release with verified files.

Сайт содержит встроенное демо и разрешённые публичные материалы. Личные отчёты, журналы и карты проектов на сайт не добавлять. Без --base-url страницы закрыты от индексации и карта сайта пуста. Для публичной сборки укажите реальный HTTPS-адрес Pages с путём проекта и --repo OWNER/REPO. Указывайте --release только для опубликованного комплекта с проверенными файлами.

## GitHub Actions

Both workflows are manual. Configure reviewers for github-pages and github-release where available. First run with publication disabled. Review third-party notices, signing and the repository history before publication.

1. Windows release builds and tests the application, packages Windows x64 and committed sources and verifies SHA-256. Enable publish only on the matching existing version tag. Candidates are marked as prereleases.
2. Select GitHub Actions in Settings → Pages. Run Pages on the default branch with deploy enabled only after reviewing the preview. Leave release empty until the Windows ZIP and checksum file are public. Verify both languages, links, downloads and metadata on the real domain. GitHub may log visitor IP addresses.

## Порядок публикации

Оба процесса запускаются вручную. Где доступно, настройте подтверждение для окружений github-pages и github-release. Сначала выполните проверку с выключенной публикацией. Проверьте уведомления о компонентах, подпись и историю репозитория.

1. Windows release проверит приложение, соберёт Windows x64 и исходники коммита, проверит SHA-256. Включайте publish только для существующего тега соответствующей версии. Кандидаты помечаются как предварительные выпуски.
2. В Settings → Pages выберите GitHub Actions. Запускайте Pages с deploy из основной ветки после проверки макета. Оставьте release пустым до публикации ZIP и контрольных сумм. На рабочем домене проверьте оба языка, ссылки, скачивание и метаданные. GitHub может регистрировать IP посетителей.

[GitHub Pages workflows](https://docs.github.com/en/pages/getting-started-with-github-pages/using-custom-workflows-with-github-pages) · [GitHub Pages privacy](https://docs.github.com/en/pages/getting-started-with-github-pages/what-is-github-pages)

## Независимый снимок Git

Из внутреннего репозитория выполнить `uv run --locked python tools/public_snapshot.py ../public --email ID+LOGIN@users.noreply.github.com`, заменив ID и LOGIN на сведения из настроек GitHub. Нужен новый каталог вне исходного репозитория. Используется только HEAD. При несовпадении дерева файлов остановиться. Проверить один корневой коммит, адрес автора и коммитера, пустой список тегов, отсутствие remote и результат git fsck. Снимок не наследует прошлые коммиты. В исходном архиве публичной сборки должен быть SHA публичного коммита.

Для первого облачного прогона после отдельного разрешения использовать только проверенную копию. Оба workflow_dispatch должны находиться в основной ветке. В Pages задать deploy=false и пустой release. В Windows release задать publish=false. Проверить логи и артефакты, отсутствие публикации и соответствие хешей. Настроить приватные сообщения об уязвимостях и GitHub Issues. Для стабильного выпуска отдельно подтвердить решение о подписи и публичный тег.
