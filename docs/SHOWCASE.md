# GitHub · AI Black Box

Предлагаемые настройки для публикации. [Репозиторий на GitHub](https://github.com/adept132/ai-black-box). [Сборка и публикация сайта](PAGES.md) выполняются отдельно.

- Repository — ai-black-box
- About — Explore Codex token usage, cache misses and subagent activity by project in a local, interactive HTML report.
- Topics — codex, codex-cli, token-usage, prompt-caching, local-first, developer-tools, python, windows, data-visualization
- Homepage — заполнить после проверки действующего адреса Pages.
- Settings → General → Social preview — [github-preview.png](../assets/social/github-preview.png), 1280 × 640. Для сайта подготовлен [og-image.png](../assets/social/og-image.png), 1200 × 630. [Исходный вектор](../assets/social/cover.svg).

## Обновление материалов из репозитория

Для захвата интерфейса нужны Edge и окружение разработки. Из корня исходного репозитория выполните команду ниже. Она перезапишет по четыре PNG в assets/screenshots и assets/screenshots/ru и один GIF в assets/animations. Инструмент не принимает путь к личному отчёту. Он строит sample() и открывает только локальный HTML в отключённом от сети браузере.

~~~powershell
uv run --locked --with pillow python tools/showcase.py
~~~

Для анимации выбран сценарий обзора максимума, проверки соседей, прокрутки к рекомендации и переключения на класс A. В README по умолчанию показывается статичный кадр. Анимацию открывают по ссылке. Ролик записан на английском. Для каждого README подготовлены снимки демо на его языке.

Перед публикацией проверьте изображения, языковые переходы и ссылки в GitHub. При смене знака синхронизируйте встроенный SVG, PNG обложки и ресурсы EXE. [Брендбук](../assets/brand/BRAND.md)
