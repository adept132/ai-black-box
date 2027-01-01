# Compatibility / Совместимость

These guarantees cover the documented interfaces from 0.16.10 through the 1.0 release candidates. Additive JSON fields are allowed. Removing a required field or changing its meaning requires a new schema and migration notes. Check the command, schema, rules and exit status before consuming data. Ignore unknown fields, reject unknown major schemas, keep null distinct from zero. UI internals, generated aliases across scans and research scripts under tools have no compatibility guarantee.

До завершения этапа кандидатов 1.0 сохраняются документированные команды и значения полей. Дополнительные поля JSON допустимы. Удаление обязательного поля или изменение смысла требует новой схемы и инструкции по переходу. Проверяйте команду, версию, правила и код завершения. Пропускайте новые поля, отклоняйте неизвестную схему, отличайте null от нуля. Псевдонимы действуют в пределах снимка. Внутренний формат HTML и исследовательские скрипты в tools могут измениться.

## CLI

```sh
ai-black-box --version
ai-black-box scan --input tests/fixtures --from 2026-01-01T00:00:00Z --to 2026-01-01T01:00:00Z --tz UTC --out example.html --json example.json
ai-black-box import-profiles --lang en
ai-black-box field-study --project .
```

Run the scan from the source tree with fresh output names. This deliberately imperfect fixture returns 3. The numeric report is the JSON file. Standard output contains coverage and totals, diagnostics go to standard error.

Пример запускается из корня исходников со свободными именами файлов. Набор намеренно содержит ошибки, ожидается код 3. Полный отчёт записывается в JSON. stdout содержит покрытие и итоги, stderr содержит диагностику.

| Code | scan / import-usage | Meaning / Значение |
|---|---|---|
| 0 | OK | Completed / Завершено |
| 2 | Usage | Invalid options or arguments / Ошибка параметров |
| 3 | Partial | Check coverage before use / Проверить полноту |
| 4 | Empty | No readable logs for scan or no importable data / Нет доступных журналов или данных импорта |
| 5 | I/O | Read, preparation or output error / Ошибка чтения, подготовки или записи |

For action and experiment commands also inspect status even on exit 0. A conflict, an expired preview or an observation in progress cannot confirm success. field-study returns 2 for rejected input and 3 for incomplete history. Review warnings are data, including budget overruns.

Для action и experiment проверяйте status даже при коде 0. Конфликт, истёкший предпросмотр и незавершённый опыт не подтверждают успех. У field-study код 2 означает отклонённые данные, код 3 означает неполную историю. Результаты парной проверки включают warnings.

## JSON

scan schema_version 2, rules_version 1. For growth metrics check growth_version 1 when present. Period is half-open in UTC milliseconds. Input already includes cache. Uncached equals input minus cached. Reasoning is part of output. child_uncached is included in uncached. Totals for the fixture above follow.

У scan схема 2, правила 1. Для метрик роста сверяйте growth_version 1 при наличии. Интервал задан в миллисекундах UTC без правой границы. Кеш включён во вход, рассуждения включены в выход. Дочерний расход уже учтён. Контрольные суммы для примера выше приведены ниже.

```json
{"calls":7,"input":594000,"cached":277999,"uncached":316001,"output":650,"reasoning":70,"root_turns":2,"child_uncached":1000}
```

field-study schema_version 1 covers history and review. Distinguish mode before reading projects. See [paired example](versions/v0.15.9.md). import-profiles uses import-profiles-v1. Do not treat other command envelopes as scan data.

У field-study схема 1. Выберите структуру projects по mode. Варианты history и review описаны в [примере](versions/v0.15.9.md). У import-profiles схема import-profiles-v1. Не смешивайте отчёты разных команд.

## calls.csv v1

UTF-8, comma, UTC ISO 8601, flags separated by |, blank for missing values. Exports the filtered view. Verify the exact header. The version is documented here and no preamble is added.

UTF-8, разделитель запятая, отметки времени ISO 8601 в UTC. Флаги разделены вертикальной чертой. Отсутствующие значения пусты. Экспортируется текущая выборка. Версию определяйте по точному заголовку.

```text
project_alias,project_source,log_alias,group_alias,call_index,task_alias,timestamp_iso,model,input,cached,uncached,output,reasoning,gap_ms,new_turn,compacted,tool_chars,has_image,child,class,flags,pause_bin,low
```

## Recovery / Восстановление

- RC2 install and downgrade baselines are 0.8.7, 0.9.8, 0.15.9, 0.16.10 and 1.0.0-rc.1. State checks cover 0.15.9 and the two newer baselines (schema 1, scope 2, rules 1). No destructive conversion is required. Other 0.x combinations remain unverified.
- Stop running processes. Back up the project instructions and the private ai-black-box application data directory together. Keep old reports. Install the new version separately. Check doctor and experiment check --read-only with the original source and session scope. A read-only check does not recover pending writes.
- On conflict stop changes, inspect the current file and restore a consistent backup only with approval. Restore the previous binary or environment separately. Never overwrite edits made since backup. Verify the rule and baseline again before resuming.

Для RC2 проверяются установка, обновление и возврат для 0.8.7, 0.9.8, 0.15.9, 0.16.10 и 1.0.0-rc.1. Состояние экспериментов проверяется для трёх последних версий со схемой 1, областью 2 и правилами 1. Перезапись данных для перехода не требуется. Остальные версии 0.x не проверены.

Остановите процессы. Вместе сохраните резервные копии инструкций проекта и локальной папки данных ai-black-box. Сохраните отчёты. Установите новую версию отдельно. Запустите doctor и experiment check --read-only с исходной областью сеансов. Этот режим не завершает прерванную запись. При конфликте остановитесь, сверьте изменения и согласуйте восстановление пары файлов. Не затирайте последующие правки. При необходимости верните прежнюю сборку и повторите сверку правила и исходного периода.
