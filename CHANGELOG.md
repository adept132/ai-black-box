# История изменений

## [1.0.0](docs/versions/v1.0.0.md) · First stable release / Первый стабильный выпуск

Local Codex usage analysis, offline reports and reversible project guidance. The analyzer and data formats match RC3. See [compatibility](docs/COMPATIBILITY.md) for backup and recovery. The Windows executable is unsigned.

Локальный анализ Codex, автономные отчёты и обратимые рекомендации для проектов. Анализатор и форматы сохранены с RC3. [Установка и ограничения](docs/versions/v1.0.0.md). Windows EXE без подписи.

## 1.0.0-rc.3 · Итоговая приёмка

[RC3](docs/versions/v1.0.0-rc.3.md) separates candidate checks from the stable release decision. Stable publishing requires evidence for outstanding scenarios, accessibility and known risks.

Публикация стабильной версии блокируется при незакрытых дефектах или отсутствии решения по открытым проверкам. Правила анализа и форматы отчётов сохранены.

## 1.0.0-rc.2 · Проверка переходов между версиями

[RC2](docs/versions/v1.0.0-rc.2.md) tests fresh installs, repeat scans, interrupted state recovery and rollback against four 0.x baselines and RC1.

Расширена матрица установки. Проверяется сохранность локальных данных при обновлении, восстановлении, возврате к прежней версии и удалении.

## 1.0.0-rc.1 · Заморозка функциональности

[RC1](docs/versions/v1.0.0-rc.1.md) freezes the 0.16.10 interfaces. The acceptance matrix separates automated checks from live sessions and manual review.

Добавлены контроль контрактов, матрица T01–T22 и реестр ограничений. Форматы данных и поведение анализатора сохранены.

## 0.16.10 · Надёжность и совместимость

[0.16.0–0.16.10](docs/versions/v0.16.10.md) adds compatibility checks against 0.15.9, safer recovery after failed writes and release checks for numeric and performance regressions.

Проверены обновление с 0.15.9 и откат на синтетических данных. Добавлены защита от несовместимого состояния и проверка регрессий перед выпуском.

## 0.15.9 · Единое обновление серии 0.15

[Field studies](docs/versions/v0.15.9.md) include a 30-day local review, paired costs including failures and warnings in the experiment calendar. Outcomes require independent assessment.

В одном выпуске собраны проверка без записи, сравнение проектов за месяц, расчёт затрат с учётом отказов и персональные предупреждения. История сеансов не подтверждает успешность решения.

## 0.15.0 · Проверка рабочего наблюдения

[Read-only review](docs/versions/v0.15.0.md) checks the rule and replays baseline metrics without saving state. A changed baseline blocks interpretation.

Команда experiment check --read-only проверяет правило и повторяет расчёт исходной недели. При расхождении изменение показателей не интерпретируется. Неполная неделя не подтверждает пользу.

## 0.14.8 · Сквозная проверка отчёта

[Verify the report journey in both languages on desktop and narrow screens](docs/versions/v0.14.8.md)

## 0.14.7 · Повторные исправления за две недели

[Compare rework rates alongside weekly usage and quality](docs/versions/v0.14.7.md)

## 0.14.6 · Передача в Codex

[Prepare a review-only Codex request from a project recommendation](docs/versions/v0.14.6.md)

## 0.14.5 · Факт, оценка и гипотеза

[Separate measured usage, illustrative scenarios and unverified effects](docs/versions/v0.14.5.md)

## 0.14.4 · Следующий шаг для проекта

[Tailor the next check to project coverage and recurring signals](docs/versions/v0.14.4.md)

## 0.14.3 · Очередь проверки

[Add an optional review order based on recurrence, risk and measured usage](docs/versions/v0.14.3.md)

## 0.14.2 · Основания диагностики

[Explain signals and plausible alternatives beside the selected call](docs/versions/v0.14.2.md)

## 0.14.1 · Первый экран

[Show the peak share and a clear next step on the first screen](docs/versions/v0.14.1.md)

## 0.14.0 · Аудит первого запуска

[Audit the first run in Edge. Timings measure scripted interactions, not user comprehension.](docs/versions/v0.14.0.md)

## 0.13.8 · Решение по дополнению контекста

[Diagnostic code selection](docs/versions/v0.13.8.md) stays disabled. The CLI, report and Codex skill explain the pilot and held-out results in both languages.

Подбор кода по диагностике остаётся отключённым. Добавили справку о результатах пилота и независимой проверки без возможности применить режим или начать наблюдение.

## 0.13.7 · Проверка одного вызова

[Single-call diagnostic retrieval](docs/versions/v0.13.7.md) compares two 6,000-character strategies and scores the frozen reserve separately from the pilot.

Добавили подбор фрагмента по координатам из диагностики до первого вызова. Локальный анализатор отдельно проверяет качество, регрессии, токены и время на каждой выборке. Поиск по умолчанию сохранён.

## 0.13.6 · Живое сравнение трёх стратегий

[Live context pilot](docs/versions/v0.13.6.md) scores reversed three-arm runs with hidden tests, control tasks, follow-up costs and rejected edits. The source tool works offline.

Локальный инструмент сравнивает три режима с обратным порядком, учитывает скрытые тесты, регрессии на контрольных задачах, переходы от пустого ответа к ошибке и расход обоих шагов.

## 0.13.5 · Слепое сравнение поиска

[Blind retrieval](docs/versions/v0.13.5.md) freezes three strategies before scoring. All three reached the same six of sixteen new tasks. A single 6,000-character budget covered the most historical edit regions. No live model calls were used.

Локальный инструмент разделяет выбор кода и проверку по эталону. На 16 новых задачах все режимы нашли участки исправления в одних и тех же шести задачах. Экономия токенов не установлена.

## 0.13.4 · Один дополнительный шаг

[One follow-up](docs/versions/v0.13.4.md) lets local trials add up to two verified excerpts within a shared 2,000-character allowance. Both steps count toward usage and latency. The CLI replays receipts offline.

В локальном эксперименте после запроса контекста можно добавить до двух проверенных фрагментов в пределах 2 000 символов. Считаются затраты обоих шагов и повторная передача исходной выборки.

## 0.13.3 · Связи между файлами

[Cross-file links](docs/versions/v0.13.3.md) follow one named import to a declaration or call site on explicit request. Replay on four familiar tasks found no additional historical edit regions. Default retrieval is unchanged.

Локальный инструмент по запросу переходит через именованный импорт к объявлению или вызову. На четырёх знакомых задачах новых пересечений с историческими правками нет. Поиск по умолчанию сохранён.

## 0.13.2 · Точечное дополнение контекста

[Targeted context](docs/versions/v0.13.2.md) retrieves one bounded excerpt from a supplied source snapshot after checking the request. The source tool reports skip reasons and excludes previously shown lines.

Локальный инструмент выбирает один фрагмент по координате, началу оборванной функции или определению символа. Он исключает уже показанные строки и объясняет пропуски.

## 0.13.1 · Проверка запроса контекста

[Context requests](docs/versions/v0.13.1.md) can now be checked offline against a supplied pre-edit snapshot and the original visible context. No additional source is delivered.

Локальная проверка запроса недостающего факта отклоняет неподтверждённые координаты и неоднозначные имена. Автоматического дочитывания кода нет.

## 0.13.0 · Причины пустых ответов

[Trial outcomes](docs/versions/v0.13.0.md) separate requests for context, unnecessary or unsafe changes, malformed responses, invalid edits and infrastructure failures from test results. Legacy empty responses keep an unknown reason unless reviewed separately.

Локальная оценка экспериментов различает причины пустых ответов и отдельно учитывает прохождение тестов. Для старых записей доступна отдельная разметка без изменения оригиналов.

## 0.12.6 · Независимая приёмка серии

[Series acceptance](docs/versions/v0.12.6.md) documents the diagnostic search pilot and shows replication limits in CLI and HTML. Согласованы ограничения рекомендаций в навыке и интерфейсе. Подтверждения на другом проекте пока нет.

## 0.12.5 · Поиск по диагностике

[Diagnostic search](docs/versions/v0.12.5.md) compares log coordinates and function boundaries under a shared context budget. Локальная проверка учитывает промахи и объём выдачи. Режим по умолчанию сохранён.

## 0.12.4 · Происхождение результатов

[Result provenance](docs/versions/v0.12.4.md) checks the separately pinned protocol, controls and input files before accepting a signal. Калибровка, неполная выборка и ухудшения отмечены отдельно. Старые отчёты сохраняют метрики без повышения уровня.

## 0.12.3 · Сохранность диагностики

[Diagnostic integrity](docs/versions/v0.12.3.md) preserves distinct paths and replays missing lines locally. Повторные запросы учитываются отдельно. Синтаксические дефекты правки при рабочем контроле остаются в сравнении.

## 0.12.2 · Персональная проверка

[Personal evaluation](docs/versions/v0.12.2.md) separates weekly usage from the action metric and checks quality and comparability. В календаре и CLI показаны покрытие обеих недель и ограничения вывода об экономии.

## 0.12.1 · Приоритеты и повторы

[Recommendation priorities](docs/versions/v0.12.1.md) groups signals by project and action and ranks them by measured uncached input. Сценарные проценты больше не меняют порядок. Для каждой группы доступны частота и до трёх примеров.

## 0.12.0 · Основания рекомендаций

[Recommendation evidence](docs/versions/v0.12.0.md) shows the scope, results and limits of each action in the report and CLI. Отделили повторяемость и сценарные оценки от результатов проверки качества и расхода.

## 0.11.15 · Новая независимая проверка

[Independent evaluation](docs/versions/v0.11.15.md) scores a frozen panel of previously unused tasks. Отдельные критерии для качества решений и экономии учитывают порядок запусков, регрессии, разброс и неопределённость.

## 0.11.14 · Фильтрация диагностики в работе агента

[Diagnostic filtering](docs/versions/v0.11.14.md) compares full and compact test logs, including reveals, and measures sequential source delivery separately. Сравнение учитывает приёмку, пропуски диагностики, повторные чтения, время и токены.

## 0.11.13 · Проверка решений с адаптивным поиском

[Live search](docs/versions/v0.11.13.md) compares fixes under fixed and on-demand retrieval with equal source budgets. Раздельно учитываются приёмка, регрессии, пустые ответы, ошибки выбора подсистемы, сбои и расход токенов.

## 0.11.12 · Сравнение стратегий и бюджета

[Search budgets](docs/versions/v0.11.12.md) compare fixed and adaptive retrieval under four limits. Учтены стоимость шагов, задержки, новые и потерянные попадания.

## 0.11.11 · Адаптивное получение контекста

[Adaptive context](docs/versions/v0.11.11.md) follows definitions, callers, types and error handlers in a supplied snapshot. Пошаговое чтение учитывает заголовки, исключает повторы строк и показывает причину остановки.

## 0.11.10 · Диагностика промахов поиска

[Search diagnostics](docs/versions/v0.11.10.md) replay one and five windows under a shared character cap. Оценщик различает промахи по файлу, символу и строкам и сохраняет основания для запроса следующего фрагмента.

## 0.11.9 · Независимая перепроверка

[Holdout trials](docs/versions/v0.11.9.md) separate retrieval, full acceptance and costs for pairs with two successful solutions. Учитываются исключения, порядок, потери качества и разброс по задачам.

## 0.11.8.2 · Контракты данных

[Contract trials](docs/versions/v0.11.8.2.md) compare short tasks and explicit constraints under fixed retrieval. Добавлено парное сравнение качества и расхода с разделением по источнику требований.

## 0.11.8.1 · Частичный прогресс

[Failure analysis](docs/versions/v0.11.8.1.md) separates acceptance from independent checks and changes in failing assertions. Добавлена локальная оценка частичных исправлений и регрессий без изменения исходной приёмки.

## 0.11.8 · Инструкции и контекст

[Context trials](docs/versions/v0.11.8.md) measure repeated instruction effects, tool availability and handoff retention. Добавлены раздельные сравнения инструкций, доступности поиска и переноса контекста с контрольной точкой.

## 0.11.7 · Индексы кода

[Search trials](docs/versions/v0.11.7.md) separate fixed excerpts from optional lookup and compare local retrieval methods. Добавлены сравнение индексов, проверка обновления и учёт неполных серий.

## 0.11.6 · Субагенты

[Delegation trials](docs/versions/v0.11.6.md) compare whole-session trees and independent grades. Добавлена локальная проверка расхода, повторов и качества в сопоставимых группах.

## 0.11.5 · Тесты и диагностика

[Tests and diagnostics](docs/versions/v0.11.5.md) compares selected tests against full controls and measures diagnostic retention. Добавлены проверка пропущенных падений и фильтр с возвратом к исходному выводу при неполных данных.

## 0.11.4 · Сравнение ревью

[Review pairs](docs/versions/v0.11.4.md) adds offline scoring for paired, independently labelled reviews. В исходниках доступны проверка актуальности фрагментов после сжатия и подсчёт пропущенных дефектов, ложных замечаний и повторных чтений.

## 0.11.3 · Проверка качества

[Quality checks](docs/versions/v0.11.3.md) compare baseline and patched results on open and hidden tests. Добавлена проверка границ правки и результатов четырёх запусков с отдельным учётом ошибок окружения.

## 0.11.2 · Исторические задачи

[Historical tasks](docs/versions/v0.11.2.md) adds a source-only verifier for private, versioned task sets. Верификатор сверяет входные данные, зависимости и разделение основной и отложенной выборок.

## 0.11.1 · Ретроспектива Codex

[Project retrospective](docs/versions/v0.11.1.md) groups local usage by root turn and reports coverage gaps. В исходниках доступен анализ повторных выводов, контекста и расхода субагентов.

## 0.11.0 · Изолированный стенд

[Offline lab](docs/versions/v0.11.0.md) adds a local consistency check for two runs from the same clean snapshot. Проверка сверяет отметки об изоляции, восстановлении, тестовых данных и контракте клиента с сервером. Код частного проекта и его журналы в дистрибутив не входят.

## 0.10.4 · Проверка рекомендаций по типу задачи

[Task trials](docs/versions/v0.10.4.md) compare paired Codex sessions on four synthetic tasks. Добавлена отдельная проверка T07 и T12 с контрольными задачами T06 и T08. Отчёт разделяет качество решения, видимые результаты тестов, расход токенов и время.

## 0.10.3 · Быстродействие фильтров

[Performance audit](docs/versions/v0.10.3.md) covers narrowing and restoring the period with the review queue open and closed. Отчёт повторно использует статистику потоков и пауз. Замеры показывают длительность первой фильтрации отдельно от медианы повторений.

## 0.10.2 · Автономные отчёты

[Offline reports](docs/versions/v0.10.2.md) show totals before decoding large snapshots. Для отчётов от 50 000 вызовов используется встроенное сжатие gzip. Для открытия подробностей нужен браузер с DecompressionStream.

## 0.10.1 · Ресурсы анализа

[Scan performance](docs/versions/v0.10.1.md) covers one-shot scans, task-level endpoint counts and batched HTML encoding. При создании автономного отчёта анализатор освобождает обработанные записи и собирает HTML блоками UTF-8.

## 0.10.0 · Фильтры очереди

[Queue filters](docs/versions/v0.10.0.md) reuse overlap fragments and sorted calls. На 100 тыс. вызовов медианы фильтрации с открытой очередью снизились с 786 до 125 мс и с 1 401 до 142 мс.

## 0.9.9 · Аудит готовности

[Readiness audit](docs/versions/v0.9.9.md) checks trial claims and scale budgets, extends upgrade and downgrade coverage. Проверка ограничений эксперимента, производительности, приватности и сохранности отчётов при смене версии.

## 0.9.8 · Синтетические задачи и контроль расхода

[ParcelTown](docs/versions/v0.9.8.md) compares code changes, quality and token usage in paired CLI runs. Контрольные расхождения после сжатия с нулевой записью и прежним итогом выделены отдельно. Подсчёт токенов сохранён.

## 0.9.7 · Проверяемые результаты

[Evidence report](docs/versions/v0.9.7.md) separates offline filtering, synthetic trials and actual weekly outcomes. Агрегированный отчёт показывает пропуски диагностики, отсутствие эффекта и ограничения проверки.

## 0.9.6 · Недельное наблюдение

[Weekly observation](docs/versions/v0.9.6.md) adds a read-only baseline check, rule integrity checks and verified rollback. Перед применением можно проверить пригодность базы. При нарушении целостности правила итог не выводится.

## 0.9.5 · Качество и побочные эффекты

[Trial quality](docs/versions/v0.9.5.md) separates failures, cache effects and graph preparation from paired results. В исходниках доступна проверка качества с учётом повторов и разброса результатов.

## 0.9.4 · SpannerCG

[Four conditions](docs/versions/v0.9.4.md) compare baseline, targeted reading, fixed MCP context and both. В исходники включены синтетическая выдача SpannerCG, проверка контрольных сумм и локальная оценка сравнений.

## 0.9.3 · Проверка рекомендаций

[Paired trials](docs/versions/v0.9.3.md) compare three recommendations in AB and BA order. Offline grading preserves failures. В исходниках доступны парные проверки фильтрации, выборочного чтения и краткой передачи результата.

## 0.9.2 · Воспроизводимые задачи

[12 practical tasks](docs/versions/v0.9.2.md) with fixed inputs and JSON grading. Audit tool text size against input growth. В исходники добавлены 12 задач, проверка ответов и расхода. В audit-metrics добавлена связь объёма вывода инструментов с ростом входа.

## 0.9.1 · Сверка метрик

[Audit exported Codex metrics](docs/versions/v0.9.1.md) with audit-metrics. Compare totals, growth and eligibility coverage offline. Команда сверяет итоги, рост входа и охват по вызовам и расходу. Эффект рекомендаций остаётся неизвестным.

## 0.9.0 · Установка из исходников

[Platform checks](docs/versions/v0.9.0.md) cover fresh installs, upgrades from 0.8.7, offline CLI scans, bilingual HTML and JSON exports and uninstall.

[Матрица проверок](docs/versions/v0.9.0.md) охватывает установку, обновление с 0.8.7, автономный запуск CLI, экспорт HTML и JSON на двух языках и удаление.

## 0.8.7 · Приёмка импорта

[Check all 24 profiles](docs/versions/v0.8.7.md) offline with `import-profiles`. Synthetic coverage only. All profiles remain experimental.

[Реестр 24 профилей](docs/versions/v0.8.7.md) доступен через `import-profiles`. Уровень проверки виден отдельно от статуса импорта в терминале, JSON и HTML.

## 0.8.6 · Большие выгрузки

[Import limits](docs/versions/v0.8.6.md), longer CSV fields, incomplete JSONL tail diagnostics and safer HTML writes.

[Пределы импорта](docs/versions/v0.8.6.md), длинные поля CSV, диагностика незавершённой строки JSONL и запись отчёта через временный файл.

## 0.8.5 · Охват импорта

[Review coverage](docs/versions/v0.8.5.md) in CLI and HTML. Check file contributions, record units, ID coverage and empty selections.

[Проверка охвата](docs/versions/v0.8.5.md) в терминале и HTML. Корректная пустая выборка возвращает 0. Пустой файл, неподдерживаемая структура, повреждение и превышение размера различаются в диагностике.

## 0.8.4 · Совместимость выгрузок

[Supported shapes](docs/versions/v0.8.4.md) for IDE logs, proxy usage and OTLP. Added Kilo CLI and Copilot shutdown snapshots, format hints and nested span checks.

[Матрица форматов](docs/versions/v0.8.4.md) охватывает десять профилей. Добавлены подсказки на двух языках, проверка повторов и исключение пересекающихся родительских операций.

## 0.8.3 · Учёт токенов API

Show how uncached input is calculated, why it may be unavailable, and which counts overlap. Preserve large totals as decimal strings alongside JSON v1 numbers.

[Правила расчёта](docs/versions/v0.8.3.md) для девяти API-профилей. Отдельно показаны мысли, кандидаты, рассуждения и тарифицируемые токены.

## 0.8.2 · История агентов

Replay Gemini CLI revisions and rewinds. Scope repeated IDs to sessions and distinguish Pi usage from snapshots.

[Импорт истории](docs/versions/v0.8.2.md) учитывает перемотку и замену сообщений Gemini CLI, версии Pi, границы сессий и конфликты идентификаторов.

## 0.8.1 · Проверка итогов импорта

Validate usage totals, handle revisions and report reasons for exclusions in JSON and localized HTML.

[Импорт расхода](docs/versions/v0.8.1.md) учитывает дополнительные события Pi, редакции Gemini CLI и повторы ответов OpenAI. Проверяются суммы, кеш, снимки и структура выгрузки.

## 0.8.0 · Импорт расхода

Use `import-usage` with one of 24 explicit export profiles for a separate numeric summary and optional HTML. Codex scan remains independent.

Добавлена [локальная сводка по внешним выгрузкам](docs/versions/v0.8.0.md). Видны покрытие и недоступные показатели. [Проверки делегирования](docs/versions/v0.7.6.md) проведены без отдельного выпуска 0.7.6.

## 0.7.5 · Результаты проверки

Assign one of five verdicts to an overlap fragment and filter the queue by review status. Verdicts stay in the open report.

Добавлены ручные оценки и счётчики по результатам проверки. [Сравнение двух вариантов отбора на синтетических задачах](docs/versions/v0.7.5.md).

## 0.7.4 · Очередь проверки пересечений

Review filtered overlaps by duration, U or local matches. Inspect either stream and return to the same card.

Добавлена очередь с фильтрами, сортировкой, переходом по страницам и возвратом к каждой из четырёх границ фрагмента. [Методика](docs/versions/v0.7.4.md).

## 0.7.3 · Сходство в паре

Use `--similarity` to compare requests and outputs within a task and by fragment. Wait operations are counted separately.

Добавлена локальная проверка по запросу. В паре видны доступность данных, совпадения обращений и вывода, серии и ожидания. [Методика](docs/versions/v0.7.3.md).

## 0.7.2 · Сравнение ветвей

Compare stream relationships at snapshot, conversation and task level. Shared time and ending calls count once in each total.

В «Делегировании» появились время объединения интервалов, пик одновременных потоков и U уникальных завершающих вызовов. Итоги рассчитаны отдельно для каждого типа связи и для их объединения. [Методика](docs/versions/v0.7.2.md).

## 0.7.1 · История пересечений

Inspect every continuous overlap for a stream pair, navigate from the task summary to the longest interval and reopen the original 0.7.0 example.

В «Делегировании» доступны сводка по задачам, полная длительность пересечений каждой пары и переходы к границам участков и отдельных фрагментов. [Методика](docs/versions/v0.7.1.md).

## 0.7.0 · Делегирование

Inspect parent links, trace each branch to its root, and open both intervals of a shared task. The report distinguishes overlap from evidence of duplication.

Раздел «Делегирование» показывает связи потоков и пересечения внутри задачи. Для каждого примера доступны четыре граничных вызова. [Методика](docs/versions/v0.7.0.md).

## 0.6.5 · Проверка достоверности

Reproduce paired source attribution errors and measure open-panel filtering, CSV consistency and keyboard return at up to 500,000 calls. Event signals remain observations.

Добавлены парные проверки ошибок разметки, контроль без известных источников и замеры открытого раздела роста на трёх размерах истории. [Методика и результаты](docs/versions/v0.6.5.md).

## 0.6.4 · Рост в выборке

Switch between the full snapshot and filtered pairs. Browse every input increase and compare similar episodes without losing your place.

В разделе «Рост контекста» можно разделить основные вызовы и субагентов, увидеть границы выборки и сравнить похожие эпизоды. [Методика](docs/versions/v0.6.4.md).

## 0.6.3 · Объём вывода инструментов

Compare growth, uncached input and mixed events across six tool output groups in Context growth. Replay older numeric snapshots offline.

В «Росте контекста» можно сравнить частоту и величину роста, расход вне кеша и направление его изменения для шести групп. [Методика](docs/versions/v0.6.3.md).

## 0.6.2 · Расход вне кеша

Find expensive calls even when adjacent inputs cannot be compared. View coverage by calls and U, filter the ranking by exclusion reason and return to the selected peak.

Раздел «Расход вне кеша» показывает пики U и долю расхода, охваченную сравнением. В карточке исключённого вызова показана причина исключения. [Методика](docs/versions/v0.6.2.md).

## 0.6.1 · Проверка роста по JSON

Rebuild context growth offline with `replay-growth --input history.json`. The report separates tool events from the subset with nonempty text.

В JSON добавлены сведения о сопоставимости, изображениях, типах событий и разметке. [Как проверить снимок](docs/versions/v0.6.1.md).

## 0.6.0 · Рост контекста

Inspect positive input growth, cache changes, preceding events and the five largest increases. Optional input spans provide source estimates. Unexplained growth stays unknown.

В отчёт добавлены рост контекста, оценки источников и неизвестная часть. [Методика и погрешность](docs/versions/v0.6.0.md).

## 0.5.5 · Навигация и аудит отчёта

Jump to priorities, scenarios and the calendar from the selection menu. Keyboard focus follows new recommendations when the list expands.

Добавлены переходы к трём разделам и возврат в меню. Исправлен фокус при раскрытии рекомендаций. [Аудит, замеры и методика для 0.6.0](docs/versions/v0.5.5.md).

## 0.5.4 · Приоритеты рекомендаций

Rank project actions in the current selection. Inspect the largest matching call, the assumptions behind each estimate and the criteria for testing and reversing a change.

Рекомендации текущей выборки сгруппированы по проекту и действию. Добавлены настраиваемые оценки экономии, проверка и откат. [Методика](docs/versions/v0.5.4.md).

## 0.5.3 · Сценарии по источникам расхода

Compare conservative, base and optimistic assumptions for repeated calls, tool output, other context and cache. The original percentage calculator remains available.

Калькулятор сравнивает три сценария. Изменение кеша применяется к остатку после сокращений. [Методика и пример](docs/versions/v0.5.3.md).

## 0.5.2 · Динамика эксперимента

The experiment calendar now compares daily usage, cache share and subagent activity on a shared scale. It shows median, P75, P90 and P95 for both tasks and calls and flags incomplete days and small samples.

В календаре можно сравнить два семидневных окна по дням. Добавлены доля кеша, активность субагентов, медиана и верхние перцентили U по задачам и вызовам. [Методика](docs/versions/v0.5.2.md).

## 0.5.1 · Достоверность сравнения

- [Проверка моделей, интенсивности и структуры задач](docs/versions/v0.5.1.md) перед оценкой изменения.
- Ручная проверка сохраняет промежуточные показатели. В календаре указаны причины ограничений и контрольные метрики.

## 0.5.0 · Эксперименты и сценарии

- [Календарь](docs/versions/v0.5.0.md) активных, отменённых и завершённых опытов с измерениями до и после по флагу `--include-experiments`. Команда demo поддерживает синтетический календарь.
- Калькулятор пересчитывает сценарий по текущей выборке. При ранней проверке, нехватке данных или ухудшении качества команда check возвращает пустые значения изменения.

## 0.4.1 · Сравнение результатов инструментов

- В режиме `--episodes` совпадения проверяются по нормализованному тексту в памяти. Добавлены переходы к повторным вызовам с промежутками.
- [Парная проверка на 34 синтетических сценариях](docs/versions/v0.4.1.md) показывает ограничения правил. По умолчанию разбор отключён.

## 0.4.0 · Проверка эпизодов в отчёте

- По флагу `--episodes` команды demo и scan показывают [эпизоды с переходом к вызовам](docs/versions/v0.4.0.md).
- Добавлены 12 проверочных сценариев. Ограничения каждого сигнала доступны в отчёте на русском и английском.

## 0.3.3 · Аналитические эпизоды

- [Описаны связи задач, потоков, вызовов и результатов инструментов](docs/versions/v0.3.3.md).
- В исходниках появился воспроизводимый эксперимент с тремя правилами и 18 размеченными примерами. По умолчанию анализ выключен.

## 0.3.2 · Большие отчёты

- [Переход по номеру страницы и просмотр сохранённых фильтров](docs/versions/v0.3.2.md) в обоих языках отчёта.
- Ускорено открытие HTML и повторное применение фильтров. Сравнение недель в больших отчётах строится при переходе к разделу.

## 0.3.1 · Повторное сканирование

- [Упрощена обработка времени и текстового вывода инструментов](docs/versions/v0.3.1.md). Формат отчётов и расчёт расхода сохранены.
- В исходниках добавлены эксперименты с параллельной распаковкой и обработкой дописанных журналов.

## 0.3.0 · Компактные отчёты

- [Уменьшен размер автономных отчётов](docs/versions/v0.3.0.md). Форматы JSON и CSV сохранены.
- Сокращено число создаваемых объектов при обработке времени. Прототип SQLite оставлен в инструментах разработчика.

## 0.2.2 · Полное сканирование

- [Разбор без промежуточного копирования целых строк](docs/versions/v0.2.2.md) и освобождение внутренних записей перед созданием HTML.
- В исходники добавлен инструмент для раздельного измерения этапов сканирования.

## 0.2.1 · Периоды разной длины

- [Сравнение среднесуточного расхода](docs/versions/v0.2.1.md) с учётом календарных дней, нулевой базы и неполных суток.
- В отчёте уточнены правила хранения и переноса фильтров.

## 0.2.0 · Повторный анализ

- [Сохранение фильтров и сравнение периодов проекта](docs/versions/v0.2.0.md) в автономном отчёте на русском и английском языках.

## 0.1.4 · Подготовка сравнений

- [Недельные итоги](docs/versions/v0.1.4.md) по вызовам и входу вне кеша. Предупреждение о неполном снимке видно в обоих сравнениях.
- Исправлено округление временных меток на границах миллисекунд. Тесты Edge используют отдельные контексты.

## 0.1.3 · Совместимость журналов

- Отчёт показывает неполное покрытие, когда подробные записи смешанного журнала лежат вне периода, а внутри есть только token_count.
- [Примеры расчёта для JSONL и Zstandard](docs/versions/v0.1.3.md). Накопительные значения в сумму не входят.

## 0.1.2 · Доступность отчёта

- В карточке можно открыть соседний вызов того же потока и вернуться к исходному. Вызовы за пределами фильтра отмечены явно.
- Добавлены описания пика и карточки для экранных дикторов. Исправлен фокус при переходе в Action Center. На сенсорных устройствах увеличены области нажатия.
- [Сценарий EN и RU](docs/versions/v0.1.2.md). Правила учёта не изменились.

## 0.1.1 · Первый запуск Windows x64

- Исправлен вывод CHECK-INSTALL.ps1 при запуске отдельным процессом. Теперь stdout содержит один JSON при успехе.
- Добавлена диагностика неполной распаковки и несовпадения версии EXE. Для систем с ограничениями PowerShell в [инструкции EN и RU](docs/versions/v0.1.1.md) добавлена ручная проверка.
- Проверка Windows ZIP разбирает вывод отдельного процесса и сверяет метрики двух демо.

## 0.1.0 · Первый стабильный выпуск

- Локальный анализ журналов Codex в JSONL и JSONL.ZST. Отчёт показывает охват данных, вход вне кеша, сравнение вызовов и вклад субагентов.
- Автономный HTML на русском и английском, экспорт CSV, JSON и карточек Markdown. Синтетическое демо доступно без Codex.
- Отдельный навык Codex поддерживает диагностику, предварительный просмотр, проверку и отмену согласованного правила.
- Сборка Windows x64 без цифровой подписи. Требуется системный Microsoft Visual C++ Redistributable v14 x64. [Инструкция и ограничения](docs/versions/v0.1.0.md).
- Формат данных и точные тексты правил сохранены относительно rc.8. Ручная приёмка на чистой Windows, с NVDA, физическим сенсорным экраном и владельцем перенесена на период после выпуска.

## 0.1.0-rc.8 · Приёмка публичной поставки

- Исправлены сопоставление коротких имён путей Windows с полными и вывод UTF-8 при перенаправлении справки.
- Независимый снимок Git с одним коммитом и адресом noreply. Исходная история остаётся локальной.
- Убраны две DLL VC Runtime. Для запуска EXE требуется системный пакет x64. Добавлен CHECK-RUNTIME.ps1 и обновлены инструкции установки.
- Добавлены проверки состава ZIP и лист ручной приёмки. Публикация не выполнялась.

## 0.1.0-rc.7 · Подготовка к выпуску

- CPython 3.13.18, OpenSSL 3.5.10, Expat 2.9.0 и SQLite 3.55.0 в локальной сборке.
- В ZIP исключены служебные метаданные установки с локальным путём к исходникам.
- Проверка нативных библиотек по SHA-256, изоляция PATH, уведомления вложенных зависимостей orjson.
- Двуязычная справка, диагностика синтаксиса и локальный предпросмотр. Уточнён язык блока AGENTS.md. Переключатель EN/RU получил доступное имя с видимым текстом.
- Добавлено английское руководство первого запуска, исправлено обозначение версии CLI.

## 0.1.0-rc.6 · Website & Distribution

- Отчёты EN/RU, выбор языка в demo и scan, две версии демо в ZIP и английская анимация.
- 14 страниц сайта с демо, руководством, методикой, FAQ и условиями приватности.
- Раздельные ручные процессы GitHub Actions для Pages и Releases. Публикация по умолчанию выключена.

## 0.1.0-rc.5 · Brand & Showcase

- Новый знак и иконка Windows, брендбук, цветовые токены и обложки GitHub и Open Graph.
- В обзоре выделен максимум входа вне кеша, рядом показан фрагмент потока с учётом фильтров. В высоких окнах при прокрутке диалога доступны заголовок и закрытие.
- Добавлены README на английском и русском, четыре снимка и анимация синтетического демо. [Проверки](docs/versions/v0.1.0-rc.5.md).

## 0.1.0-rc.4 · Open Source Foundation

- Принята Apache License 2.0. LICENSE и NOTICE.md включены в Windows ZIP, wheel и sdist. Добавлены проверки лицензии в CI.
- Подготовлены документы участия, поведения и безопасности, шаблоны Issues и pull request на русском и английском.
- Дополнены [сведения о зависимостях](docs/DEPENDENCIES.md), тексты встроенных библиотек и ссылка на исходники orjson.
- В [дорожной карте](ROADMAP.md) закреплены оформление репозитория в rc.5 и GitHub Pages в rc.6. [Протокол](docs/versions/v0.1.0-rc.4.md).

## 0.1.0-rc.3 · Проверка комплекта

- Сборка использует явный список документов и ресурсов навыка. В ZIP добавлен индекс SHA-256 по файлам.
- Проверка после распаковки выявляет изменение состава до запуска EXE. Расширен перечень нативных компонентов, проверяются ссылки на тексты уведомлений.
- Повторены регрессия, тесты навыка и нагрузка. [Протокол](docs/versions/v0.1.0-rc.3.md). Данных об эффекте правил в рабочих проектах нет.

## 0.1.0-rc.2 · Индивидуальная проверка

- Добавлены параметры повторного сканирования в диагностике личного отчёта и [сценарий самопроверки](docs/SELF-TEST.md).
- Исправлено определение первых неполных суток на границе миллисекунд.
- Выполнена локальная проверка 30-дневного интервала и экспорта. Пилот перенесён на период после публикации. [Протокол](docs/versions/v0.1.0-rc.2.md).

## 0.1.0-rc.1 · Локальный кандидат

- Добавлены задания, инструкция ведущего и автономный журнал на пять участников с недельным наблюдением и переносом данных через JSON.
- Проверка архива требует комплект пилота. В CI добавлена распаковка артефакта на отдельной машине. Добавлены тесты ссылок на внешние инструкции.
- Повторены проверки навыка в Codex и нагрузка на 52 632 вызовах. [Результаты и ограничения](docs/versions/v0.1.0-rc.1.md). Публичного выпуска нет.

## 0.0.15 · Подготовка дистрибутива

- Конфигурация и пути вывода проверяются до сканирования. Назначения проверяются повторно перед записью. CLI объясняет причину отказа без вывода личных путей.
- В шапке видны режим приватности и наличие имён проектов. Рядом с CSV указаны состав экспорта и переход к предварительному просмотру Markdown.
- Ускорены применение и сброс фильтров. Неизменные блоки проекта, недель и строк таблицы сохраняются. Нагрузочный тест измеряет оба направления и хеши CSV.
- Добавлены инструкция первого запуска, комплект сторонних уведомлений, SHA-256 и проверка установки из архива. Выбор лицензии проекта отложен. Публичного выпуска нет.

## 0.0.14 · Действия и эксперименты

- Action Center показывает текст запроса и сообщает об успехе копирования или необходимости скопировать вручную.
- Ручная заметка отделена от стандартного правила. Флаг action preview --local-preview выводит в личном терминале корень проекта и точное добавление.
- В отчёте с --include-experiments видны срок проверки, состояние истории, размеры выборок, единицы метрики и оценка качества. Для старых результатов без размера второй выборки нужен повторный check.
- Проверены отсутствие CLI, временное правило, отказ, применение и отмена в новом чате на синтетическом проекте.

## 0.0.13 · Доступность и адаптивность

- График получил один вход по Tab, выбор стрелками, видимую подпись дня, таблицу и возврат к исходному периоду.
- В карточке сразу видны три значения U по времени. Подробные таблицы доступны с клавиатуры. Навигация по пикам показывает место в рейтинге.
- У запроса для Codex есть видимая подпись. При смене эпизода обновляется краткий статус для экранного диктора.
- Увеличены подписи и области нажатия. Фильтры на телефоне расположены в два столбца. Технические счётчики проекта вынесены в раскрываемый раздел. Встроенный знак SVG работает автономно.

## 0.0.12 · Информационная архитектура

- График и классы показаны перед рейтингом. Добавлены переходы к разделам и объяснение U.
- Диагностика разделяет отклонённые записи по периоду и расшифровывает счётчики. Неверные даты можно исправить без сброса остальных фильтров.
- Обе точки выбора проекта сохраняют условия. Конфликт диалога можно устранить отдельно. В дереве выбирается весь диалог.
- У недельных таблиц подписаны выборки, интервалы и исключения. Подвижная граница не меняет страницу вызовов.
- Смена страницы, сортировки и фильтров возвращает таблицу к началу. Закрытие карточки сохраняет положение.

## 0.0.11 · Достоверность и первый экран

- Разделены отсутствие событий, неизвестный расход, неполное покрытие, пустая выборка фильтра и ошибка периода.
- Старые файлы без детальных измерений сгруппированы по времени. Архив сохраняет предупреждение CLI.
- Итоги и переходы к вызовам показаны перед проектами. Отдельно обозначены единичный максимум и вклад класса. Действия сохраняют адрес вызова.
- В ROADMAP добавлены 23 замечания аудита и план версий до 0.1.0.

## 0.0.10 · Project Intelligence

- Каталог хода имеет приоритет над заголовком. Общий корень Git объединяет диалоги. Выборка диагностики и эксперимент ограничены вызовами проекта.
- Добавлены рейтинг проектов, профиль, рекомендации, черновики и сравнение двух недель. Схема отчёта 2.
- Названия и результаты проверок включаются явными флагами --local-names и --include-experiments. Настраиваемые подписи и профили доступны через --project-config.

## 0.0.9 · Release Candidate

Добавлены Windows x64 ZIP, нагрузочный стенд, регрессионные проверки, демонстрационный отчёт и протокол приёмки. Исправлены чтение больших окон Zstandard, защита путей экспорта и исключение незавершённых задач.

## 0.0.8 · Skill

Навык для Codex, описание временного режима и локальная проверка обнаружения.

## 0.0.7 · Experiments

Локальные эксперименты, применение, проверка и откат.

## 0.0.6 · ActionCenter

Рекомендации, диагностика и предпросмотр правил.

## 0.0.5 · Dashboard

Автономный отчёт, фильтры, карточки и экспорт.

## 0.0.4 · Diagnostics

Классы A–D, метки и когорты для сравнения.

## 0.0.3 · Analytics

Учёт ответов, дедупликация, дерево и обезличенный JSON.

## 0.0.2 · Scanner

Чтение JSONL и Zstandard, временные границы и диагностика неполного покрытия.

## 0.0.1 · Foundation

- Добавлен устанавливаемый пакет Python с командами --help, --version и doctor.
- Реализованы JSON-вывод, журналирование в stderr и обработка ошибок аргументов.
- Добавлены тесты CLI, проверки Ruff, матрица GitHub Actions для Windows, документация и синтетические данные из ТЗ.
