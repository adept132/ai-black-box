# Contributing · Как участвовать

## English

1. Read the [community guidelines](CODE_OF_CONDUCT.md). Report vulnerabilities through the [private process](SECURITY.md). After publication, use GitHub Issues for ordinary bugs and feature requests.
2. Reproduce with the bundled demo or synthetic fixtures. Never attach personal logs, reports, project maps, access tokens or screenshots of private data.
3. In a source checkout, use Python 3.12 or 3.13, uv and Edge. Choose a [roadmap item](ROADMAP.md) and create a branch for one change. Run the checks below and add a regression test. Keep CLI output separate from diagnostics.
4. Describe the problem, the user-visible result, checks run and any limitations in the pull request. Explain changes to accounting, privacy, dependencies or project writes. Submit only work you can contribute under [Apache 2.0](LICENSE). Preserve third-party notices.

For a release, update CHANGELOG.md and the version report in docs/versions/.

## Русский

1. Ознакомьтесь с [правилами](CODE_OF_CONDUCT.md). Для уязвимостей используйте [приватный канал](SECURITY.md). После публикации для обычных ошибок и предложений доступны формы GitHub Issues.
2. Воспроизводите проблему на демо или синтетических данных. Не прикладывайте личные журналы, отчёты, карты проектов, токены доступа или снимки приватных данных.
3. Выберите задачу из [плана](ROADMAP.md). Работайте в отдельной ветке исходного репозитория с Python 3.12 или 3.13, uv и Edge. Добавьте проверку исправления. Разделяйте данные CLI и диагностику.
4. В pull request опишите проблему, результат, проверки и ограничения. Отметьте изменения учёта, приватности, зависимостей или записи в проект. Предлагайте только материалы, которые вправе передать по [Apache 2.0](LICENSE). Сохраняйте уведомления третьих лиц.

Для выпуска обновите CHANGELOG.md и протокол в docs/versions/.

~~~powershell
uv sync --locked --python 3.13
uv run --locked ruff check .
uv run --locked ruff format --check .
uv run --locked pytest -q
~~~

[Build and test details · Сборка и проверки](docs/DEVELOPMENT.md)
