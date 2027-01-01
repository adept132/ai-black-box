# 1.0 · Матрица приёмки / Acceptance matrix

База — [0.16.10](https://github.com/adept132/ai-black-box/tree/d49cb1bf8b806a4ad1e2351b73aeae5c511196b5). Проверяемая сборка — 1.0.0-rc.3 (Python 1.0.0rc3). Матрица задаёт требования. Фактические результаты формируются заново для каждой сборки.

The matrix defines checks, not a claim of completion. Each build needs its own report. auto requires every mapped test variant to pass. mixed requires separate manual evidence too. snapshot requires the original unchanged dataset. live requires a separately approved isolated model session.

## Граница заморозки / Freeze

Включены локальные scan и demo, профили импорта, аналитика, автономный HTML RU/EN, экспорт, CLI, навык, управление правилами и экспериментами, полевые сравнения и существующие способы установки. Новые функции и форматы отложены. Допускаются исправления дефектов с воспроизведением, регрессионным тестом и повтором связанных строк. Изменение публичной семантики требует отдельного решения, новой версии схемы и плана миграции. Не обновляйте эталон только ради прохождения проверки.

The freeze covers shipped features, flags, data formats, local state and consent semantics. Research scripts, generated aliases and internal HTML representation remain outside the public API. The [snapshot](contracts-1.0.json) records the CLI arguments (action, destination, required, arity, converter, default, choices), option groups, native report structure, CSV header, profiles and study fields. [Compatibility rules](COMPATIBILITY.md) also apply to exit codes and recovery. The snapshot does not cover every semantic rule.

## T01–T22

Сценарии соответствуют § ТЗ с идентификаторами T01–T22. Последняя колонка содержит ссылки вида модуль.функция в tests/unit без префиксов test_. Пропуск или отсутствие проверки не считается успехом. При mixed автоматическая часть не закрывает ручную.

| ID | Mode | Критерий приёмки / Evidence | Tests |
|---|---|---|---|
| T01 | auto | 7 вызовов, 2 хода, U 316 001, вход 594 000, кеш 277 999, выход 650, reasoning 70 | metrics.reference reliability.public_contract |
| T02 | auto | Дубликат и наследование исключены, дочерний U 1 000 учтён один раз | metrics.reference |
| T03 | auto | Сохранить отчёт при повреждении, частичное покрытие и код 3 | metrics.reference regression.export |
| T04 | auto | Суммы A–D, приоритет сжатия и флаги | detectors.expected |
| T05 | auto | Пороги кеша, времени и U, нулевой вход | detectors.thresholds |
| T06 | auto | Исключительная правая граница, начало до окна | compatibility.exact_millisecond_boundaries compatibility.old_file_and_out_of_window_conflict |
| T07 | auto | Неполная строка, Zstandard, старый формат | scan.frames_and_partial compatibility.mixed_window reliability.damage_does_not_consume_following_records |
| T08 | auto | Сироты, циклы, повторы и конфликты без двойного счёта | regression.cycles_conflicts_orphans metrics.reference reliability.deep_and_broken_trees |
| T09 | auto | Маркеры не попадают в отчёт, экспорт или ошибки. Нет сетевых запросов | reliability.private_offline_contract overview.private_exports cli.usage_errors_are_redacted |
| T10 | auto | Фильтры, соседи, возврат, CSV по выборке | overview.navigation_and_return overview.private_exports overview.project_filter_routes |
| T11 | auto | Когорты, пустая база, размеры недель, модели | overview.week_filters_and_medians overview.periods_match_scans_and_empty_baseline projects.profile_boundaries_and_progress actions.action_cases |
| T12 | snapshot | Только неизменный месячный снимок §2 с исходными границами и объяснением расхождений | - |
| T13 | mixed | Проверить вручную перенос промпта из Action Center и поведение без CLI. Файлы не меняются | overview.transfer_feedback overview.project_preview_text actions.preview actions.private_preview_and_refusal skill.unknown_scope |
| T14 | live | Временный trim-output сохраняет обязательные проверки и не пишет правило или состояние | - |
| T15 | auto | Отказ, устаревший preview, чужой проект, идемпотентный apply | actions.lifecycle actions.expiry_and_manual actions.private_preview_and_refusal |
| T16 | auto | Сохранить соседний текст и остановить откат при конфликте внутри блока | actions.lifecycle actions.recovery actions.new_file_and_link |
| T17 | auto | Повторное открытие, границы проекта и неизменность базы | actions.lifecycle observation.read_only_window observation.changed_baseline projects.history_scope_and_status |
| T18 | auto | Срок, пороги 9 и 10, нулевая база, ухудшение качества | actions.action_cases actions.weekly_observation |
| T19 | auto | Восстановление после прерывания записи и повторного запуска | actions.recovery reliability.interrupted_atomic_write reliability.future_experiment_is_immutable |
| T20 | auto | Ограничения демо, данных из журналов, жёстких и символических ссылок | overview.demo_disclosure_and_manual_note overview.transfer_feedback actions.external_instructions_links actions.symlink_instructions regression.log_guard |
| T21 | live | Два изолированных диалога Codex, согласованный diff, проверка состояния и откат | - |
| T22 | auto | Независимая ветка после handoff входит в знаменатель | regression.handoff |

## Проверки вне матрицы / Additional gates

- **RC1** — сверка с эталоном, полный pytest, Ruff, аудит адаптеров, контроль точности и производительности, навык без вызовов модели, wheel и sdist, ZIP, doctor и демо. Учитывайте каждый пропуск отдельно. Для теста символьной ссылки требуется среда с разрешённым созданием ссылок.
- **RC2** — независимая чистая установка, обновление и понижение версии, повторный анализ, восстановление и откат. Проверить Windows x64, Linux и macOS Intel/ARM, Python 3.12 и 3.13. Включить переход с 0.16.10. Результаты предыдущей версии не переносятся.
- **RC3** — повторить проверки исправленных дефектов. Проверить клавиатуру, NVDA, сенсорное управление, языки и путь нового пользователя. Зафиксировать версию, платформу и обезличенный итог каждой ручной проверки.
- **1.0** — подтвердить отсутствие блокирующих дефектов учёта, приватности, согласия, миграции и сохранности правок. Любой такой дефект блокирует выпуск. Открытые проверки требуют доказательства либо явного решения владельца об остаточном риске. Перед публикацией сверить архивы, лицензии, документацию, сайт и суммы.

No production data is needed for the automated suite. A new model session, access to private history or changes to project instructions require separate scope and approval. Never publish the local test XML. A green test run alone does not authorize a stable release.
