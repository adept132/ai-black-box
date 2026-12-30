# Приёмка релизов

## 0.9.0 · Платформы

Сверить [результаты](versions/v0.9.0.md) с логами Platform lifecycle для обеих версий Python. Указать точные ОС и архитектуры. Для повторения использовать python tools/check_platform.py с путём к исходникам 0.8.7. Проверка Windows ZIP ведётся отдельно.

## 0.8.7 · Приёмка профилей

[Реестр и условия смены статуса](versions/v0.8.7.md). Сверить `tools/accept_imports.py --exe` на двух языках, `tools/audit_import_080.py --exe`, тесты Python 3.12 и 3.13, контрольный скан Codex, расширенное демо и содержимое архивов. Для 0.8.7 проверяется локальная сборка, для 0.8.6 — публичные файлы. EXE без подписи. Живые T14/T21, NVDA и физическое касание не повторялись.

## 0.8.6 · Нагрузка и запись HTML

Опубликована [0.8.6](https://github.com/adept132/ai-black-box/releases/tag/v0.8.6). [CI](https://github.com/adept132/ai-black-box/actions/runs/52525147143), [сборка](https://github.com/adept132/ai-black-box/actions/runs/52525145998), [проверка тега](https://github.com/adept132/ai-black-box/actions/runs/52525746089), [Pages](https://github.com/adept132/ai-black-box/actions/runs/52526293181). Сверены SHA-256 всех шести файлов и 231 файл исходников с тегом. Публичный Windows ZIP — `30c8988476be9ee8b904c53d3d456baa7bc2064f7a4fc4f25f8e3c713957d35f`. На публичном EXE прошли 24 профиля, 48 проб и шесть проверок CLI. Сайт RU и EN показывает 0.8.6.

[Протокол](versions/v0.8.6.md) включает три запуска на каждый размер, контроль сумм и неизменности входа. Проверить 32 МиБ и соседние значения, незавершённую строку, длинные CSV-поля, повтор файла и ошибки сохранения. Отдельно повторить нагрузку Codex. EXE без подписи. Живые T14/T21, NVDA и физическое касание не повторялись.

## 0.8.5 · Охват и диагностика

Опубликована [0.8.5](https://github.com/adept132/ai-black-box/releases/tag/v0.8.5). [CI](https://github.com/adept132/ai-black-box/actions/runs/52483816418), [сборка](https://github.com/adept132/ai-black-box/actions/runs/52483815000), [проверка тега](https://github.com/adept132/ai-black-box/actions/runs/52484347560), [Pages](https://github.com/adept132/ai-black-box/actions/runs/52484797173). Сверены SHA-256 всех шести файлов. Публичный Windows ZIP — `4501ae1da91689a8410c6658606096e74978e2ded522584df1b0c453e703a075`. На публичном EXE прошли 24 профиля, 48 проб и шесть проверок CLI. Сайт RU и EN показывает 0.8.5.

[Контракт](versions/v0.8.5.md). Выполнить `uv run --locked pytest tests/unit/test_usage_coverage.py` и повторить аудит с EXE. Проверить коды 0/2/3/4/5, разделение stdout и stderr, вклад файлов после исключений, пустой результат и причины ошибок. Проверить переходы Tab и Enter при ширине 360 px в RU и EN. Данные синтетические. EXE без подписи. Живые T14/T21, NVDA и физическое касание не повторялись.

## 0.8.4 · Форматы импорта

Опубликована [0.8.4](https://github.com/adept132/ai-black-box/releases/tag/v0.8.4). [CI](https://github.com/adept132/ai-black-box/actions/runs/52434023940), [сборка](https://github.com/adept132/ai-black-box/actions/runs/52434022754), [проверка тега](https://github.com/adept132/ai-black-box/actions/runs/52434436053), [Pages](https://github.com/adept132/ai-black-box/actions/runs/52434724747). Сверены SHA-256 всех шести скачанных файлов. Публичный Windows ZIP — `cddc5613257d0097a7b447592c49462a5c7c02f1dbf7dc74f3c6419f5e7667d3`. На публичном EXE прошли 24 профиля, 48 проб и шесть проверок CLI. Сайт RU и EN показывает 0.8.4.

[Матрица](versions/v0.8.4.md). Выполнить `uv run --locked pytest tests/unit/test_export_shapes.py` и повторить аудит с EXE. Проверить неподходящие форматы в RU и EN, конфликты ID, промежуточные события, снимки и вложенность OTLP. Синтетические данные. EXE без подписи. Живые T14/T21, NVDA и физическое касание не повторялись.

## 0.8.3 · Метрики API

Опубликована [0.8.3](https://github.com/adept132/ai-black-box/releases/tag/v0.8.3). [CI](https://github.com/adept132/ai-black-box/actions/runs/52431972247), [сборка](https://github.com/adept132/ai-black-box/actions/runs/52431971769), [проверка тега](https://github.com/adept132/ai-black-box/actions/runs/52432435860), [Pages](https://github.com/adept132/ai-black-box/actions/runs/52432722831). Сверены SHA-256 всех шести скачанных файлов. Публичный Windows ZIP — `5cef2cff3d0b6b6e01fa322c3c477cfb7b720ebab32fff40ccb606ce28534dd8`. На публичном EXE прошли 24 профиля, 48 проб и шесть проверок CLI. Сайт RU и EN показывает 0.8.3.

[Контракт и профили](versions/v0.8.3.md). В исходниках выполнить `uv run --locked pytest tests/unit/test_usage_accounting.py` и повторить аудит 0.8.1 с новым EXE. Проверить в RU и EN три варианта учёта кеша, показатели Gemini и Cohere, различие нуля и отсутствия, точность выше 2^53 − 1. Выгрузки синтетические. EXE без подписи. Живые T14/T21, NVDA и физическое касание не повторялись.

## 0.8.2 · История агентов

Опубликована [0.8.2](https://github.com/adept132/ai-black-box/releases/tag/v0.8.2). [CI](https://github.com/adept132/ai-black-box/actions/runs/52430296111), [сборка](https://github.com/adept132/ai-black-box/actions/runs/52430297595), [проверка тега](https://github.com/adept132/ai-black-box/actions/runs/52430754722), [Pages](https://github.com/adept132/ai-black-box/actions/runs/52431145117). Сверены SHA-256 всех шести скачанных файлов. Публичный Windows ZIP — `2e3ab194cf4c3ce33231963e075785c1f296dae54f2833844be34163bbfac014`. На публичном EXE прошли 24 профиля, 48 проб и шесть проверок CLI. Сайт RU и EN показывает 0.8.2.

[Правила учёта](versions/v0.8.2.md). В исходниках запустить `uv run --locked pytest tests/unit/test_agent_history.py tests/unit/test_import_integrity.py tests/unit/test_import_usage.py`. Размеченные истории проверяют выход 11 после редакций Gemini CLI, чтение 108 и выход 22 в отдельных сценариях Pi, одинаковые числа у разных событий, конфликты и изоляцию сессий. Повторить аудит 0.8.1 с новым EXE. Истории синтетические. EXE без подписи. Живые T14/T21, NVDA и физическое касание не повторялись.

## 0.8.1 · Повторный аудит импорта

Опубликована [0.8.1](https://github.com/adept132/ai-black-box/releases/tag/v0.8.1). [CI](https://github.com/adept132/ai-black-box/actions/runs/52427355615), [сборка](https://github.com/adept132/ai-black-box/actions/runs/52427356128), [проверка тега](https://github.com/adept132/ai-black-box/actions/runs/52427875900), [Pages](https://github.com/adept132/ai-black-box/actions/runs/52428260747). Все шесть файлов скачаны без авторизации, SHA-256 совпали. Для публичного Windows ZIP SHA-256 `38d90771103f2db39858298b5bad4942839c473b90b514ead2b6c25ded1933bb`. На скачанном EXE прошли 24 профиля, 48 проб без расхождений и шесть проверок CLI. RU и EN на сайте показывают 0.8.1.

[Изменения контракта](versions/v0.8.1.md). В исходниках запустить `uv run --locked pytest tests/unit/test_import_integrity.py tests/unit/test_import_usage.py` и `uv run --locked python tools/audit_import_080.py --exe PATH_TO_EXE --scale`. Сверить 24 профиля, 48 проб, поле differences и 6 проверок CLI. Код завершения скрипта сам по себе не подтверждает совпадение ожиданий. Контроль Codex — 1 620 вызовов и 33 379 519 входных токенов вне кеша в демо. Живые T14/T21, NVDA и физическое касание не повторялись.

## 0.8.0 · Импорт расхода

[Профили и ограничения](versions/v0.8.0.md) · [Проверки 0.7.6](versions/v0.7.6.md). Синтетические примеры для каждого профиля, проверки частичного покрытия, конфликтов, недоступности кеша, отказа от перезаписи и отсутствия исходного текста в сводке. Проверка на реальных внешних выгрузках не проводилась. Живые T14/T21, NVDA и физическое касание не повторялись. Сборка локальная, EXE без подписи.

## 0.7.5 · Результаты проверки

[Методика и таблица результатов](versions/v0.7.5.md). Воспроизведение из исходников — `uv run --locked python tools/evaluate_delegation.py`. Для каждого типа связи 12 синтетических задач с заданной ролью. Проверены пять оценок, снятие и фильтрация, изоляция данных отчёта от оценок и очистка при перезагрузке. В Edge на сохранённом отчёте с неполным покрытием проверены RU/EN, переход по страницам, смена сортировки и фильтров. Тестовые оценки не сохранялись. Личные данные вне Git. Живые T14/T21, NVDA и физическое касание не повторялись. EXE без подписи.

29 декабря 2026 в 00:26 UTC опубликован [v0.7.5](https://github.com/adept132/ai-black-box/releases/tag/v0.7.5) из 7702ef4. Прошли [CI ветки](https://github.com/adept132/ai-black-box/actions/runs/52416072437), [Windows](https://github.com/adept132/ai-black-box/actions/runs/52416071332), [CI тега](https://github.com/adept132/ai-black-box/actions/runs/52416448123) и [Pages](https://github.com/adept132/ai-black-box/actions/runs/52416825388). Все 14 страниц ответили HTTP 200. SHA-256 шести файлов совпали после анонимного скачивания. Windows ZIP (SHA-256 `81b1c32c170d72b58a77bbd25f46ab3ed3289413ca1314d5ea68c8422e6384a2`) прошёл verify-package.ps1 без Python и Codex в PATH.

## 0.7.4 · Очередь проверки пересечений

[Методика](versions/v0.7.4.md). В Edge RU и EN проверены фильтры, сортировки, переход по страницам и возврат фокуса с четырёх границ фрагмента. На синтетических данных проверены скрытый промежуточный вызов, разрывы и ненадёжные связи. Для проверки большого списка локально использован сохранённый отчёт 0.7.3 с неполным покрытием. Личные данные вне Git. Живые T14/T21, NVDA и физическое касание не повторялись. EXE без подписи.

29 декабря 2026 в 00:01 UTC опубликован [v0.7.4](https://github.com/adept132/ai-black-box/releases/tag/v0.7.4) из e019faf. Прошли [CI ветки](https://github.com/adept132/ai-black-box/actions/runs/52412511382), [Windows](https://github.com/adept132/ai-black-box/actions/runs/52412511252), [CI тега](https://github.com/adept132/ai-black-box/actions/runs/52412896927) и [Pages](https://github.com/adept132/ai-black-box/actions/runs/52413326046). Все 14 страниц ответили HTTP 200. SHA-256 шести файлов совпали после анонимного скачивания. Windows ZIP (SHA-256 `d192ed3f4729138e7c4e38ae1d509dbd8184e9c2c2b51b22cd7a2efc0336e677`) прошёл verify-package.ps1 без Python и Codex в PATH.

## 0.7.3 · Сходство в паре

[Методика](versions/v0.7.3.md). Синтетические проверки различают совпадение обращения и вывода, отсутствие данных, несовпадение, совпадения в разных частях задачи, серию и один длинный вызов. Проверены ожидания, совместимость с `--episodes`, отсутствие содержимого и отпечатков в выгрузках, RU/EN в Edge. В прежнем 30-дневном окне с неполным покрытием сверены вызовы, итоги, рост и все пересечения с 0.7.2. Личные результаты вне Git. Живые T14/T21, NVDA и физическое касание не повторялись. EXE без подписи.

28 декабря 2026 в 23:40 UTC опубликован [v0.7.3](https://github.com/adept132/ai-black-box/releases/tag/v0.7.3) из 2caa56c. Прошли [CI ветки](https://github.com/adept132/ai-black-box/actions/runs/52409443733), [Windows](https://github.com/adept132/ai-black-box/actions/runs/52409442995), [CI тега](https://github.com/adept132/ai-black-box/actions/runs/52409887398) и [Pages](https://github.com/adept132/ai-black-box/actions/runs/52410237638). Все 14 страниц ответили HTTP 200. SHA-256 шести файлов совпали после анонимного скачивания. Windows ZIP (SHA-256 `d6c63288b89a157ca49d7f69daef665a939914733dbd7e6660c19d9dc93db750`) прошёл verify-package.ps1 без Python и Codex в PATH.

## 0.7.2 · Сравнение ветвей

[Методика](versions/v0.7.2.md). Проверены три одновременных потока, повтор одного завершающего вызова в раздельных участках, совпадающие границы и независимые диалоги. На прежнем 30-дневном окне с неполным покрытием сверены исходные вызовы и примеры 0.7.1. По отдельной выгрузке интервалов независимо пересчитаны время, пик и U для снимка, всех диалогов, задач с общими интервалами и отдельных пар. Проверены EN/RU, смена области и возврат фокуса в Edge. Личные результаты остаются вне Git. Живые T14/T21, NVDA и физическое касание не повторялись. EXE без подписи.

28 декабря 2026 в 23:25 UTC опубликован [v0.7.2](https://github.com/adept132/ai-black-box/releases/tag/v0.7.2) из e0ac53c. Прошли [CI ветки](https://github.com/adept132/ai-black-box/actions/runs/52407270090), [Windows](https://github.com/adept132/ai-black-box/actions/runs/52407269476), [CI тега](https://github.com/adept132/ai-black-box/actions/runs/52407671850) и [Pages](https://github.com/adept132/ai-black-box/actions/runs/52408094572). Все 14 страниц ответили HTTP 200. SHA-256 шести файлов совпали после анонимного скачивания. Windows ZIP (SHA-256 `9835144ae3f106774595ca659c781902e79c863c023f84011cc18eacebd3df2a`) прошёл verify-package.ps1 без Python и Codex в PATH.

## 0.7.1 · История пересечений

[Методика](versions/v0.7.1.md). Сверены касание интервалов двух потоков, стыковка положительных фрагментов, разрыв, смена порядка потоков и выбор самого длинного участка. На том же 30-дневном окне с неполным покрытием проверены все исходные примеры 0.7.0, вызовы, U, рост и граничные индексы каждого участка по независимой выгрузке. В Edge RU и EN проверены сводка, выбор пары и участка, число фрагментов и возврат фокуса. Личные отчёты остаются вне Git. Живые T14/T21, NVDA и физическое касание не повторялись. EXE без подписи.

28 декабря 2026 в 22:56 UTC опубликован [v0.7.1](https://github.com/adept132/ai-black-box/releases/tag/v0.7.1) из 6385483. Прошли [CI ветки](https://github.com/adept132/ai-black-box/actions/runs/52402761409), [Windows](https://github.com/adept132/ai-black-box/actions/runs/52402760052), [CI тега](https://github.com/adept132/ai-black-box/actions/runs/52403128634) и [Pages](https://github.com/adept132/ai-black-box/actions/runs/52403542766). Все 14 страниц ответили HTTP 200. SHA-256 шести файлов совпали после анонимного скачивания. Windows ZIP (SHA-256 `4e615b512e0d8ea73b3d517c681a0e23f7e22d6e539b541ff9b4138913c44035`) прошёл verify-package.ps1 без Python и Codex в PATH.

## 0.7.0 · Делегирование

[Методика](versions/v0.7.0.md). Проверены ветвление, вложенные потоки, отсутствующие родители, циклы, конфликты метаданных, граница пяти минут и касание интервалов. На прежнем 30-дневном окне с неполным покрытием сопоставлены все вызовы, расход и метрики роста. Независимо восстановлены суммы ветвей и пересечения пар потоков. Проверены граничные кнопки всех примеров на русском и английском, открытие вызовов и возврат с клавиатуры в Edge. Личные данные остаются вне Git. Живые T14/T21, NVDA и физическое касание не повторялись. EXE без подписи.

28 декабря 2026 в 22:42 UTC опубликован [v0.7.0](https://github.com/adept132/ai-black-box/releases/tag/v0.7.0) из 8a6adc8. Прошли [CI ветки](https://github.com/adept132/ai-black-box/actions/runs/52400562610), [Windows](https://github.com/adept132/ai-black-box/actions/runs/52400560825), [CI тега](https://github.com/adept132/ai-black-box/actions/runs/52400962195) и [Pages](https://github.com/adept132/ai-black-box/actions/runs/52401361474). Все 14 страниц ответили HTTP 200. SHA-256 шести файлов совпали после анонимного скачивания. Windows ZIP (SHA-256 `da72c365b3ebd4264c3557ed8f005620e0a5a091e4de40fe9ee8789e68f14568`) прошёл verify-package.ps1 без Python и Codex в PATH.

## 0.6.5 · Проверка достоверности

[Протокол, метрики и команды повторения](versions/v0.6.5.md). Сверены исходный набор 0.6.0, 40 пар в каждом режиме разметки, контроль с одинаковыми сигналами и разным истинным вкладом инструмента. Выполнены проверки на утечки тестовых маркеров в JSON и обе версии HTML. На прежнем 30-дневном снимке с неполным покрытием проверены повторный расчёт по JSON, U каждой строки CSV, три выборки, сравнение и возврат в Edge RU и EN. Личная история и результаты отдельных проектов остаются вне Git. Живые T14/T21, NVDA и физическое касание не повторялись. EXE без подписи.

28 декабря 2026 в 22:04 UTC опубликован [v0.6.5](https://github.com/adept132/ai-black-box/releases/tag/v0.6.5) из 5be6794. Прошли [CI ветки](https://github.com/adept132/ai-black-box/actions/runs/52394455545), [Windows](https://github.com/adept132/ai-black-box/actions/runs/52394454553), [CI тега](https://github.com/adept132/ai-black-box/actions/runs/52394882335) и [Pages](https://github.com/adept132/ai-black-box/actions/runs/52395300734). Все 14 страниц ответили HTTP 200. SHA-256 шести файлов совпали после анонимного скачивания. Windows ZIP (SHA-256 `df2cb0558189d54a5be3cabaa100ad76519bebe4898b9fd3fba4606db7f7be90`) прошёл verify-package.ps1 без Python и Codex в PATH.

## 0.6.4 · Рост в выборке

[Методика](versions/v0.6.4.md). Проверены границы выборки, обратная сортировка, переход на вторую страницу и возврат фокуса из сравнения. В Edge на ширине 360 и 1366 пикселей сверены EN и RU, порядок ближайших эпизодов, весь снимок и три выборки по проектам, ролям и датам. Основа проверки — прежний 30-дневный JSON с неполным покрытием. Итоги сопоставлены с независимым расчётом. Личные данные остаются вне Git. Живые T14/T21, NVDA и физическое касание не повторялись. EXE без подписи.

28 декабря 2026 в 21:52 UTC опубликован [v0.6.4](https://github.com/adept132/ai-black-box/releases/tag/v0.6.4) из 0694202. Прошли [CI ветки](https://github.com/adept132/ai-black-box/actions/runs/52392473656), [Windows](https://github.com/adept132/ai-black-box/actions/runs/52392472141), [CI тега](https://github.com/adept132/ai-black-box/actions/runs/52392936746) и [Pages](https://github.com/adept132/ai-black-box/actions/runs/52393370144). Все 14 страниц ответили HTTP 200. SHA-256 шести файлов совпали после анонимного скачивания. Windows ZIP (SHA-256 `fd1c21703e4203021711a2912135192dd225f84c25595239618e82e86b03cefb`) прошёл verify-package.ps1 без Python и Codex в PATH.

## 0.6.3 · Объём вывода инструментов

[Методика](versions/v0.6.3.md). Проверены границы групп, смешанные события, влияние кеша, отсутствие данных, малые выборки, русский и английский интерфейсы при ширине 360 пикселей. На прежнем 30-дневном снимке с неполным покрытием независимо пересчитаны все шесть групп по числовым полям пар. Личные данные остаются вне Git. Живые T14/T21, NVDA и физическое касание не повторялись. EXE без подписи.

28 декабря 2026 в 21:40 UTC опубликован [v0.6.3](https://github.com/adept132/ai-black-box/releases/tag/v0.6.3) из 519ee96. Прошли [CI ветки](https://github.com/adept132/ai-black-box/actions/runs/52390569896), [Windows](https://github.com/adept132/ai-black-box/actions/runs/52390568822), [CI тега](https://github.com/adept132/ai-black-box/actions/runs/52390910519) и [Pages](https://github.com/adept132/ai-black-box/actions/runs/52391323659). Все 14 страниц ответили HTTP 200. SHA-256 шести файлов совпали после анонимного скачивания. Windows ZIP (SHA-256 `1565280c739a799a3343521d5f8e04b83fd113bce78a279e1d5b857031af5119`) прошёл verify-package.ps1 без Python и Codex в PATH.

## 0.6.2 · Расход вне кеша

[Методика](versions/v0.6.2.md). Проверены суммы U и число вызовов по группам, потеря кеша при неизменном входе, переходы по границам, возврат фокуса и повторный расчёт из JSON 0.6.1. На прежнем 30-дневном окне с неполным покрытием независимо сверены вызовы, итоги и рейтинги доступных групп в Edge EN/RU. Личные показатели остаются вне Git. Живые T14/T21, NVDA и физическое касание не повторялись. EXE без подписи.

28 декабря 2026 в 21:24 UTC опубликован [v0.6.2](https://github.com/adept132/ai-black-box/releases/tag/v0.6.2) из 2b45b0c. Прошли [CI ветки](https://github.com/adept132/ai-black-box/actions/runs/52387805608), [Windows](https://github.com/adept132/ai-black-box/actions/runs/52387804737), [CI тега](https://github.com/adept132/ai-black-box/actions/runs/52388254889) и [Pages](https://github.com/adept132/ai-black-box/actions/runs/52388644847). Все 14 страниц ответили HTTP 200. SHA-256 шести файлов совпали после анонимного скачивания. Windows ZIP (SHA-256 `7d0e965e59164a7b6036d589426b5f2c927b47c54b99f9ebad789affb1498650`) прошёл verify-package.ps1 без Python и Codex в PATH.

## 0.6.1 · Проверка роста по JSON

[Повторный расчёт](versions/v0.6.1.md). Проверены пустой вывод, смешанные события, оба типа изображений, разрывы, сохранённые и отсутствующие сводки, старый формат и ошибки. На прежнем 30-дневном окне с неполным покрытием совпали все вызовы, итоги, группировка событий, неизвестный остаток и пики. Личные показатели и снимки хранятся локально. Живые T14/T21, NVDA и физическое касание не повторялись. EXE без подписи.

28 декабря 2026 в 21:02 UTC опубликован [v0.6.1](https://github.com/adept132/ai-black-box/releases/tag/v0.6.1) из 520d97d. Прошли [CI ветки](https://github.com/adept132/ai-black-box/actions/runs/52384057472), [Windows](https://github.com/adept132/ai-black-box/actions/runs/52384057055), [CI тега](https://github.com/adept132/ai-black-box/actions/runs/52384468026) и [Pages](https://github.com/adept132/ai-black-box/actions/runs/52384908879). Все 14 страниц ответили HTTP 200. SHA-256 шести файлов совпали после анонимного скачивания. Windows ZIP (SHA-256 `a013058555775bfdc86676f241b667f041a26bc52fa94c6c1c528dad386c1084`) прошёл verify-package.ps1 без Python и Codex в PATH.

## 0.6.0 · Рост контекста

[Методика и погрешность](versions/v0.6.0.md). В 360 синтетических примерах проверены четыре источника, неполные и ошибочные данные, повторы, сжатие и кеш. Проверены EN/RU, переход к соседним вызовам и возврат фокуса. Живые T14/T21, NVDA и физическое касание не повторялись. EXE без подписи.

28 декабря 2026 опубликован [v0.6.0](https://github.com/adept132/ai-black-box/releases/tag/v0.6.0) из 8f28695. Прошли [CI ветки](https://github.com/adept132/ai-black-box/actions/runs/52381211785), [Windows](https://github.com/adept132/ai-black-box/actions/runs/52381210970), [CI тега](https://github.com/adept132/ai-black-box/actions/runs/52381607337) и [Pages](https://github.com/adept132/ai-black-box/actions/runs/52382024368). Все 14 страниц ответили HTTP 200. SHA-256 шести файлов совпали после анонимного скачивания. Windows ZIP (SHA-256 `93234e5daeadd2d1fbdecbfb1b3f4e74d4464a8b3471b10f273f7c488febe158`) прошёл verify-package.ps1 без Python и Codex в PATH.

## 0.5.5 · Навигация и аудит отчёта

[Методика, ограничения и численные результаты](versions/v0.5.5.md). Автономный Edge, EN/RU, 360 и 1366 пикселей, синтетические данные и локальная история Codex за 30 дней с неполным покрытием. Для трёх размеров синтетического отчёта сверены класс A, вся выборка, U и SHA-256 CSV. Личные отчёты не публикуются. Живые T14/T21, NVDA и физическое касание не повторялись. EXE без подписи.

28 декабря 2026 опубликован [v0.5.5](https://github.com/adept132/ai-black-box/releases/tag/v0.5.5) из 1baed02. Прошли [CI ветки](https://github.com/adept132/ai-black-box/actions/runs/52375169875), [Windows](https://github.com/adept132/ai-black-box/actions/runs/52375167769), [CI тега](https://github.com/adept132/ai-black-box/actions/runs/52375625490) и [Pages](https://github.com/adept132/ai-black-box/actions/runs/52376091138). Все 14 страниц ответили HTTP 200. SHA-256 шести файлов совпали после анонимного скачивания. Windows ZIP (SHA-256 `351f3702707a794cb69c60b531164f50eda6040d03d298c707126042b398cb8b`) прошёл verify-package.ps1 без Python и Codex в PATH.

## 0.5.4 · Приоритеты рекомендаций

[Методика](versions/v0.5.4.md). В синтетическом отчёте проверены сортировка, смена допущений, неполное покрытие, исключение P00, фильтры, диагностика и открытие вызова с планом проверки. Живые T14/T21, NVDA и физическое касание не повторялись. EXE без подписи.

28 декабря 2026 опубликован [v0.5.4](https://github.com/adept132/ai-black-box/releases/tag/v0.5.4) из aee61ce. Прошли [CI ветки](https://github.com/adept132/ai-black-box/actions/runs/52371247484), [Windows](https://github.com/adept132/ai-black-box/actions/runs/52371246697), [CI тега](https://github.com/adept132/ai-black-box/actions/runs/52371670887) и [Pages](https://github.com/adept132/ai-black-box/actions/runs/52372035174). Все 14 страниц ответили HTTP 200. SHA-256 шести файлов совпали после анонимного скачивания. Windows ZIP (SHA-256 `e6585d465c4b5801c7d71efaade5973925a5976e496ef69a1f91400040aa5dae`) прошёл verify-package.ps1 без Python и Codex в PATH.

## 0.5.3 · Сценарии по источникам расхода

[Методика](versions/v0.5.3.md). На синтетическом отчёте проверены три набора допущений, общая граница долей, кеширование остатка, крайние значения, округление, фильтры и переключение режимов в EN/RU. Живые T14/T21, NVDA и физическое касание не повторялись. EXE без подписи.

28 декабря 2026 опубликован [v0.5.3](https://github.com/adept132/ai-black-box/releases/tag/v0.5.3) из 2aa69a3. Прошли [CI ветки](https://github.com/adept132/ai-black-box/actions/runs/52369145467), [Windows](https://github.com/adept132/ai-black-box/actions/runs/52369144972), [CI тега](https://github.com/adept132/ai-black-box/actions/runs/52369547977) и [Pages](https://github.com/adept132/ai-black-box/actions/runs/52369988483). Все 14 страниц ответили HTTP 200. SHA-256 шести файлов совпали после анонимного скачивания. Windows ZIP (SHA-256 `a6665e257540518520cfe7609d383c3426e091232a122df405c2c80b38804fd4`) прошёл verify-package.ps1 без Python и Codex в PATH.

## 0.5.2 · Динамика эксперимента

[Методика](versions/v0.5.2.md). Синтетические журналы двух недель с вызовами субагента проверены по дневным суммам и независимому расчёту через statistics.quantiles. В демо проверены границы наблюдения, пропуски и малая выборка. Живые T14/T21, NVDA и физическое касание не повторялись. EXE без подписи.

28 декабря 2026 опубликован [v0.5.2](https://github.com/adept132/ai-black-box/releases/tag/v0.5.2) из e6d0d4f. Прошли [CI ветки](https://github.com/adept132/ai-black-box/actions/runs/52367222760), [Windows](https://github.com/adept132/ai-black-box/actions/runs/52367222342), [CI тега](https://github.com/adept132/ai-black-box/actions/runs/52367575553) и [Pages](https://github.com/adept132/ai-black-box/actions/runs/52367916753). Все 14 страниц ответили HTTP 200. SHA-256 шести файлов совпали после анонимного скачивания. Windows ZIP (SHA-256 `0dff634148ebd1f445abc333ab5a2fc5c2ef83cadfca8e5d4b7ad26ff6913222`) прошёл verify-package.ps1 без Python и Codex в PATH.

## 0.5.1 · Достоверность сравнения

[Методика](versions/v0.5.1.md). Проверки охватывают смену модели при одинаковых псевдонимах отчёта, пороги распределений и нагрузки, неполные данные и промежуточные замеры. Ретроспективное сравнение соседних недель не является проверкой эффекта вмешательства. Личные результаты не публикуются. Живые T14/T21, NVDA и физическое касание не повторялись. EXE без подписи.

28 декабря 2026 опубликован [v0.5.1](https://github.com/adept132/ai-black-box/releases/tag/v0.5.1) из 20ec6e6. Прошли [CI ветки](https://github.com/adept132/ai-black-box/actions/runs/52364354962), [Windows](https://github.com/adept132/ai-black-box/actions/runs/52364354440), [CI тега](https://github.com/adept132/ai-black-box/actions/runs/52364770868) и [Pages](https://github.com/adept132/ai-black-box/actions/runs/52365210233). Все 14 страниц ответили HTTP 200. SHA-256 шести файлов совпали после анонимного скачивания. Windows ZIP (SHA-256 `9ed276764839259453c0e412586f0ff477d538a82c2f92aa9f58e84c410fc8c6`) прошёл verify-package.ps1 без Python и Codex в PATH.

## 0.5.0 · Эксперименты и сценарии

[Методика](versions/v0.5.0.md). Проверки охватывают три состояния, сохранение нескольких записей проекта, изоляцию источников, границу 168 часов, объём выборок, качество и неполное покрытие. Для EN/RU проверены фильтры и расчёт больших чисел при ширине 360 и 1366 пикселей. Использованы синтетические данные и управляемое время. Реальный недельный эксперимент не проводился. Живые T14/T21, NVDA и физическое касание повторно не проверялись. EXE без подписи.

28 декабря 2026 опубликован [v0.5.0](https://github.com/adept132/ai-black-box/releases/tag/v0.5.0) из 1aff1a8. Прошли [CI ветки](https://github.com/adept132/ai-black-box/actions/runs/52361720814), [Windows](https://github.com/adept132/ai-black-box/actions/runs/52361726913), [CI тега](https://github.com/adept132/ai-black-box/actions/runs/52362152979) и [Pages](https://github.com/adept132/ai-black-box/actions/runs/52362636227). Все 14 страниц ответили HTTP 200. SHA-256 шести файлов совпали после анонимного скачивания. Windows ZIP (SHA-256 `c48f00d466bbbdfc734f6add7355227b077fd5d51cd8bc3d767597a4d125ade9`) прошёл verify-package.ps1 без Python и Codex в PATH.

## 0.4.1 · Сопоставление вывода

[Методика и парная проверка](versions/v0.4.1.md). Личные журналы, метрики и отчёты не входят в комплект. Живые T14/T21, NVDA и физическое касание повторно не проверялись. EXE без подписи.

28 декабря 2026 опубликован [v0.4.1](https://github.com/adept132/ai-black-box/releases/tag/v0.4.1) из 6df9b6d. Прошли [CI ветки](https://github.com/adept132/ai-black-box/actions/runs/52358649236), [Windows](https://github.com/adept132/ai-black-box/actions/runs/52358651319), [CI тега](https://github.com/adept132/ai-black-box/actions/runs/52359064999) и [Pages](https://github.com/adept132/ai-black-box/actions/runs/52359485867). Все 14 страниц ответили HTTP 200. SHA-256 шести файлов совпали после анонимного скачивания. Windows ZIP (SHA-256 `a077bcdffbd45057e26ba7f756722ef0ef845ada01212e565aa253755aa03b72`) прошёл verify-package.ps1 без Python и Codex в PATH.

## 0.4.0 · Разбор эпизодов

[Сценарии и результаты](versions/v0.4.0.md). Проверки охватывают отключённый режим, пустой результат, выбор сигнала, переход к исходным вызовам и возврат без изменения фильтров на ширине 360 и 1366 пикселей в EN/RU. Живые T14/T21, NVDA и физическое касание повторно не проверялись. EXE без подписи.

28 декабря 2026 опубликован [v0.4.0](https://github.com/adept132/ai-black-box/releases/tag/v0.4.0) из 9ccf502. Прошли [CI ветки](https://github.com/adept132/ai-black-box/actions/runs/52354564319), [Windows](https://github.com/adept132/ai-black-box/actions/runs/52354562331), [CI тега](https://github.com/adept132/ai-black-box/actions/runs/52354882159) и [Pages](https://github.com/adept132/ai-black-box/actions/runs/52355309520). Все 14 страниц ответили HTTP 200. SHA-256 шести файлов совпали после анонимного скачивания. Windows ZIP (SHA-256 `44c5335f5a58cef65dd958fe70d187fcdec1dc61761584be4575ba41cd1a3562`) прошёл verify-package.ps1 без Python и Codex в PATH.

## 0.3.3 · Аналитические эпизоды

[Методика и результаты](versions/v0.3.3.md). Воспроизведение — `uv run --locked python tools/evaluate_episodes.py`. Проверки охватывают пороги, границы задач, разрывы, родство потоков, неполное покрытие и неизменность отчёта Ledger. Анализ не подключён к обычному сканированию. Живые T14/T21 не повторялись. EXE без подписи.

28 декабря 2026 опубликован [v0.3.3](https://github.com/adept132/ai-black-box/releases/tag/v0.3.3) из 20a906b. Прошли [CI ветки](https://github.com/adept132/ai-black-box/actions/runs/52351982395), [Windows](https://github.com/adept132/ai-black-box/actions/runs/52351981683), [CI тега](https://github.com/adept132/ai-black-box/actions/runs/52352360468) и [Pages](https://github.com/adept132/ai-black-box/actions/runs/52352759404). Все 14 страниц ответили HTTP 200. SHA-256 шести файлов совпали после анонимного скачивания. Windows ZIP (SHA-256 `5323aaf90848e9cee0951e94d096950b9595b596417b7012e45030f4bdd3af64`) прошёл verify-package.ps1 без Python и Codex в PATH.

## 0.3.2 · Большие отчёты

В каждой ячейке приведены результаты 0.3.1 → 0.3.2. Синтетические данные на USB, 365 дней UTC, 48 потоков, Edge без сети, окно 1366 × 768. Загрузка измерялась один раз от начала навигации до видимой кнопки разбора. Для фильтров указаны медианы трёх циклов «класс A → все». Кеш ОС не контролировался.

| Вызовы | Открытие, с | Класс A, мс | Сброс, мс |
|---:|---:|---:|---:|
| 100 000 | 1,39 → 0,92 | 97,1 → 49,3 | 187,4 → 67,6 |
| 250 000 | 2,75 → 1,58 | 145,3 → 62,5 | 413,2 → 90,3 |
| 500 000 | 5,24 → 2,82 | 275,9 → 83,2 | 882 → 132 |

На 500 000 вызовов первое применение A заняло 197,1 мс в 0.3.2. Медиана включает повторное использование выборки. Для всех шести пар совпали количество вызовов, сумма U и SHA-256 CSV. Замеры характеризуют этот набор, скорость на других устройствах и при большом числе диалогов может отличаться.

Для повторения запустите `uv run python tools/scale_filters.py <новая-папка> --days 365 --calls 500000 --cycles 3` для каждого размера в отдельной папке. В 0.3.1 для времени загрузки нужен тот же блок измерения Playwright из 0.3.2.

Автотесты Edge на демо с принудительным включением режима большого отчёта проверяют EN/RU при ширине 360 и 1366 пикселей, ввод номера с клавиатуры, фокус таблицы, сортировку, восстановление и удаление фильтров. Отдельно в отчёте на 500 000 вызовов на обеих ширинах и языках проверены сохранение и сброс класса A, переход к странице 5 000, фокус в таблице, последняя строка и открытие недель с клавиатуры. Горизонтального переполнения страницы не было. NVDA, физическое касание и живые T14/T21 для этой версии не проверены.

28 декабря 2026 опубликован [v0.3.2](https://github.com/adept132/ai-black-box/releases/tag/v0.3.2) из 3d9b82d. Прошли [CI ветки](https://github.com/adept132/ai-black-box/actions/runs/52350062752), [Windows](https://github.com/adept132/ai-black-box/actions/runs/52350061574), [CI тега](https://github.com/adept132/ai-black-box/actions/runs/52350465085) и [Pages](https://github.com/adept132/ai-black-box/actions/runs/52350875865). Все 14 страниц ответили HTTP 200. SHA-256 шести файлов совпали после анонимного скачивания. Windows ZIP (SHA-256 `7898579b047f187d56a0e149122d39bce311ec6a7b06afa1e6a650d767e0f2b3`) прошёл verify-package.ps1 без Python и Codex в PATH. EXE без подписи.

## 0.3.1 · Повторный проход

[Методика](DEVELOPMENT.md). На SSD с 52 000 синтетических вызовов медианы трёх проходов Python составили 5,96 с последовательно и 6,68 с при чтении и распаковке в рабочем потоке. На отдельном JSONL после трёх дописываний по одному вызову медиана полного разбора составила 55,54 мс, а при проверке SHA-256 предыдущей части и повторном использовании событий 94,56 мс. Структуры отчётов совпали, включая случаи незавершённой строки, замены и усечения. Оба варианта оставлены в инструментах разработчика.

На 52 000 вызовах медианы трёх запусков EXE 0.3.0 и 0.3.1 составили 6,81 и 5,50 с на SSD, 6,82 и 5,82 с на USB. Первый проход 0.3.0 на USB занял 157,83 с. Файловый кеш не контролировался. В дополнительной серии с чередованием версий и экспортом JSON разница средних составила лишь 1,9% и 1,0%. Этих данных недостаточно для вывода об устойчивом ускорении. Хеши всех восьми JSON совпали. Экспорт CSV для класса A и всей выборки совпал между версиями.

28 декабря 2026 опубликован [v0.3.1](https://github.com/adept132/ai-black-box/releases/tag/v0.3.1) из 79da95f. Прошли [CI ветки](https://github.com/adept132/ai-black-box/actions/runs/52346950869), [Windows](https://github.com/adept132/ai-black-box/actions/runs/52346949403), [CI тега](https://github.com/adept132/ai-black-box/actions/runs/52347752707) и [Pages](https://github.com/adept132/ai-black-box/actions/runs/52348222741). Все 14 страниц ответили HTTP 200. SHA-256 шести файлов после анонимного скачивания совпали. Неподписанный ZIP Windows (SHA-256 `68e38043ea5d6c53a916cef1ddee192388e2d999a5587616ae85cf0ab8f2269f`) прошёл verify-package.ps1 без Python и Codex в PATH. Живые T14/T21 повторно не проводились.

## 0.3.0 · Компактные отчёты и повторные проходы

На SSD, Windows x64 и 31,8 ГиБ RAM проверено 52 000 синтетических вызовов. [Прототип SQLite](DEVELOPMENT.md) при первичном заполнении занял 22,43 с. Медиана трёх повторов составила 9,72 с с индексом и 5,29 с без него. После добавления вызова получено 9,81 и 5,09 с соответственно. Это замеры Python до рендеринга HTML. Проверка содержимого читает все байты журнала. Индекс размером 11,54 МиБ не ускорил этот сценарий.

На синтетическом интервале 90 дней HTML уменьшился с 15,82 до 9,86 МиБ. На интервале 365 дней размер снизился с 17,95 до 11,22 МиБ. На обоих интервалах совпали хеши CSV до и после применения фильтра A между версиями. Медиана возврата к полному годовому списку в Edge составила 194,9 мс за пять циклов.

Полные структуры отчётов совпали. Автотесты охватывают дописывание, замену без изменения размера и времени, удаление, прерывание транзакции, повреждение строки базы и пересоздание индекса. Отдельно проверяется восстановление каждого поля вызова и рекомендации из HTML. Живые T14/T21 для этой сборки не повторялись.

[0.3.0 опубликована](https://github.com/adept132/ai-black-box/releases/tag/v0.3.0) 28 декабря 2026 года (UTC). Пройдены [CI тега](https://github.com/adept132/ai-black-box/actions/runs/52344407833), [сборка Windows](https://github.com/adept132/ai-black-box/actions/runs/52343980965) и [Pages](https://github.com/adept132/ai-black-box/actions/runs/52344818431). Все шесть файлов скачаны без авторизации и сверены по SHA-256. Из публичного ZIP проверены файлы, лицензии, doctor и демо EN/RU без Python и Codex в PATH. EXE без подписи. Все 14 адресов сайта ответили HTTP 200.

## 0.2.2 · Полный проход

[Как повторить](DEVELOPMENT.md). Windows x64, 31,8 ГиБ RAM, Edge 159, USB-накопитель. Это отдельный стенд, в ТЗ указан SSD и 16 ГБ. На общем синтетическом наборе 52 000 вызовов, 2551,41 МиБ JSONL и 276,09 МиБ Zstandard. Для каждого EXE три запуска. Состояние файлового кеша не контролировалось. Первый прогон 0.2.1 выполнен сразу после генерации набора.

| EXE | Первый запуск, с | Повторы, с | Медиана, с | Максимум памяти, МиБ | HTML, МиБ | Первый экран, медиана, мс |
|---|---:|---:|---:|---:|---:|---:|
| 0.2.1 | 9,88 | 7,04 / 7,09 | 7,09 | 174,92 | 8,32 | 1054 |
| 0.2.2 | 111,54 | 6,85 / 6,17 | 6,85 | 159,21 | 8,32 | 854 |

Первый запуск 0.2.2 превысил цель 90 с. В отдельном профиле Python на том же наборе вызовы чтения заняли 147,22 с из 153,46 с. Различия первого запуска нельзя приписать только коду. При пяти циклах в Edge медиана применения фильтра A составила 48,7 мс, возврата ко всем вызовам 118,1 мс. Для обеих выборок совпали числа вызовов, суммы U и SHA-256 экспорта CSV между версиями. Весь набор дал 3 370 775 409 U. SQLite не включён. Живые T14/T21 для этой сборки не повторялись.

[0.2.2 опубликована](https://github.com/adept132/ai-black-box/releases/tag/v0.2.2) 28 декабря 2026 года (UTC). Пройдены [CI тега](https://github.com/adept132/ai-black-box/actions/runs/52341339386), [сборка Windows](https://github.com/adept132/ai-black-box/actions/runs/52340993628) и [Pages](https://github.com/adept132/ai-black-box/actions/runs/52341659377). Все шесть файлов скачаны без авторизации и сверены по SHA-256. Из публичного ZIP проверены файлы, лицензии, doctor и демо EN/RU без Python и Codex в PATH. EXE без подписи. Все 14 адресов сайта ответили HTTP 200.

## 0.2.1 · Сравнение периодов разной длины

[Сценарий EN/RU](versions/v0.2.1.md). Проверены интервалы разной длины, дни без вызовов, неполные сутки и нулевая база. На синтетическом демо в Edge при переносе HTML в том же каталоге с новым именем набор восстановился. Повторная генерация HTML в том же месте даёт новый идентификатор, старый набор не применяется. Автотест проверяет отсутствие названия и псевдонима проекта в сохранённом наборе. Живые T14/T21 для этой сборки не повторялись.

[0.2.1 опубликована](https://github.com/adept132/ai-black-box/releases/tag/v0.2.1) 28 декабря 2026 года (UTC). Пройдены [CI тега](https://github.com/adept132/ai-black-box/actions/runs/52338285688), [сборка Windows](https://github.com/adept132/ai-black-box/actions/runs/52337705695) и [Pages](https://github.com/adept132/ai-black-box/actions/runs/52338657538). Все шесть файлов скачаны без авторизации и сверены по SHA-256. Из публичного ZIP проверены файлы, лицензии, doctor и демо EN/RU без Python и Codex в PATH. EXE без подписи. Все 14 адресов сайта ответили HTTP 200.

## 0.2.0 · Повторный анализ

[Сценарий EN/RU](versions/v0.2.0.md). В Edge проверены сохранение фильтров, повторное открытие, удаление и обработка повреждённого набора, недоступность хранилища, неполные сутки, пустая база и обратный порядок дат. На синтетическом журнале для интервалов 2–4 и 7–10 января обе колонки сверены с отдельными сканированиями. Живые T14/T21 для этой сборки не повторялись.

[0.2.0 опубликована](https://github.com/adept132/ai-black-box/releases/tag/v0.2.0) 28 декабря 2026 года (UTC). Пройдены [CI тега](https://github.com/adept132/ai-black-box/actions/runs/52336403499), [сборка Windows](https://github.com/adept132/ai-black-box/actions/runs/52335919256) и [Pages](https://github.com/adept132/ai-black-box/actions/runs/52336710226). Все шесть файлов скачаны без авторизации и сверены по SHA-256. Из публичного ZIP проверены файлы, лицензии, doctor и демо EN/RU без Python и Codex в PATH. EXE без подписи. Все 14 адресов сайта ответили HTTP 200.

## 0.1.4 · Подготовка сравнений

[Сценарий EN/RU](versions/v0.1.4.md). Автотесты сопоставляют две недели с отдельными сканированиями, проверяют переходы на летнее и зимнее время (167 и 169 часов), границы миллисекунд и предупреждения при неполном покрытии. В каждом браузерном сценарии отдельный контекст Edge. Лимиты ожидания действия и навигации составляют 10 и 15 секунд, автоматических повторов нет. Проверки быстродействия выполняются отдельно. Живые T14/T21 для этой сборки не повторялись.

[0.1.4 опубликована](https://github.com/adept132/ai-black-box/releases/tag/v0.1.4) 28 декабря 2026 года (UTC). Пройдены [CI тега](https://github.com/adept132/ai-black-box/actions/runs/52334365681), [сборка Windows](https://github.com/adept132/ai-black-box/actions/runs/52333954923) и [Pages](https://github.com/adept132/ai-black-box/actions/runs/52334755403). Все шесть файлов скачаны без авторизации и сверены по SHA-256. Из публичного ZIP проверены файлы, лицензии, doctor и демо EN/RU без Python и Codex в PATH. EXE без подписи. Все 14 адресов сайта ответили HTTP 200.

## 0.1.3 · Совместимость журналов

[Контрольные суммы токенов EN/RU](versions/v0.1.3.md). На момент проверки открытых Issues с примерами нет. В tests/unit/test_compatibility.py использованы синтетические данные. В исходной версии смешанный файл с подробной записью на правой границе окна давал код 0. Теперь код 3, файл учитывается один раз, а в следующем окне подробная запись доступна. В Edge проверены подсказки EN/RU и тире вместо нулевого расхода. Живые T14/T21 для этой сборки не повторялись.

[0.1.3 опубликована](https://github.com/adept132/ai-black-box/releases/tag/v0.1.3) 28 декабря 2026 года (UTC). Пройдены [CI тега](https://github.com/adept132/ai-black-box/actions/runs/52327582951), [сборка Windows](https://github.com/adept132/ai-black-box/actions/runs/52327183748) и [Pages](https://github.com/adept132/ai-black-box/actions/runs/52328023332). Все шесть файлов скачаны без авторизации и сверены по SHA-256. Из публичного ZIP проверены файлы, лицензии, doctor и демо EN/RU без Python и Codex в PATH. EXE без подписи. Все 14 адресов сайта ответили HTTP 200.

## 0.1.2 · Доступность отчёта

[Релиз 0.1.2](https://github.com/adept132/ai-black-box/releases/tag/v0.1.2) опубликован 28 декабря 2026 года (UTC). Пройдены [CI тега](https://github.com/adept132/ai-black-box/actions/runs/52279710699), [сборка Windows](https://github.com/adept132/ai-black-box/actions/runs/52279328725) и [Pages](https://github.com/adept132/ai-black-box/actions/runs/52280073509). Все шесть файлов скачаны без авторизации и сверены по SHA-256. Для публичного ZIP проверены индекс, лицензии, doctor и демо EN/RU без Python и Codex в PATH. Все 14 адресов из sitemap ответили HTTP 200. EXE без подписи. Живые диалоги T14/T21 для этой сборки не повторялись.

[Сценарий EN/RU](versions/v0.1.2.md). Данные синтетические. Время автоматизированного ввода не измеряет удобство для человека.

| Способ проверки | Результат |
|---|---|
| Windows 11, Edge, переносная NVDA 2026.3.3, без сети | Через Tab открыта карточка потока L003. В журнале речи есть название диалога, номер вызова и вход вне кеша. На EN пройден путь 15 → 14 → 15 → 16 → исходный вызов → Escape. На RU проверены переходы в обе стороны. Фокус вернулся к кнопке открытия. Произношение голосом не оценивалось. |
| График с NVDA | На RU клавишами выбрано 3 января 2026. Для 60 вызовов показано 1 106 320 U. После возврата к периоду значение совпало с таблицей по дням. |
| Клавиатура и эмуляция касаний в Edge | На EN и RU подтверждены переходы между вызовами, возврат, сохранение фильтра и фокуса. На границе потока переход наружу недоступен. |
| Физическое устройство | Сенсорный экран недоступен. Проверить нажатия, горизонтальную прокрутку графика и таблицы, закрытие окна и сброс фильтров. |
| Владелец | По решению владельца отложено. Записать время до пика, оба соседних значения, объяснение ограничения рекомендации и препятствия при возврате. |

## 0.1.1 · Первый запуск

Результат каждого шага относится к конкретной сумме ZIP. При смене файла повторить проверку. Незаполненная строка не подтверждает прохождение.

## Чистая Windows

1. Стандартная учётная запись без Python, uv и Codex. Зафиксировать версию ОС. Получить ZIP и SHA-256 из доверенного источника. Проверить по [инструкции](../START-HERE.md). При предупреждении Windows не отключать защиту. Записать точный этап остановки.
2. Распаковать весь ZIP в новую папку с пробелами и кириллицей. До запуска EXE открыть demo-en.html и demo.html без сети. В обоих отчётах 1 620 вызовов.
3. В 64-разрядном PowerShell запустить `.\CHECK-RUNTIME.ps1`. Если системного пакета нет, ожидается указание на официальный источник. Не удалять уже установленные системные библиотеки для имитации ошибки. Проверять отсутствие пакета на отдельной чистой машине. После штатной установки x64 повторить проверку.
4. Запустить `.\CHECK-INSTALL.ps1`. Нужны result = passed, версия 0.1.1, EN и RU, 33 379 519 U. Скрипт временно задаёт пустой CODEX_HOME и системный PATH, использует только demo и doctor, возвращает JSON без личных путей. В конце удаляет два сгенерированных примера. Если политика запрещает скрипты, не обходить её. Зафиксировать блокировку и проверить демо по [START-HERE](../START-HERE.md).
5. Проверить открытие через --open и обработку занятого имени файла. Зафиксировать результат, не прикладывая реальных журналов и скриншотов личных данных.

## Проверка человеком

- Владелец проходит [индивидуальный сценарий](SELF-TEST.md) до рекомендации. Применять её не требуется.
- NVDA и Edge. Пройти Tab от заголовка до переключателя EN/RU и кнопки проверки. Открыть карточку, проверить объявление заголовка, Escape и возврат фокуса. Клавишами выбрать день, сверить дату и сумму с таблицей, сбросить фильтр. Повторить на другом языке.
- Сенсорный экран. Открыть синтетическое демо, выбрать день касанием, прокрутить график и таблицу, открыть и закрыть карточку, снять фильтры. Убедиться, что основные кнопки доступны без наведения.

## Исходная проверка опубликованной версии 0.1.0

Windows 10 Home Single Language x64, сборка 19045, VC++ 14.52.37025.0 уже установлен. ZIP SHA-256 `dfea37eca51bfde0c80a9d53c0563e6ca5f94d6966d15a004141d74ae96fe812`. Проверены индекс файлов, путь с пробелом и кириллицей, системный PATH, пустой CODEX_HOME, EN/RU, контрольные суммы демо и отказ перезаписать существующий отчёт (код 5). При запуске через powershell.exe -File лишняя строка перед JSON мешала его разбору. Это рабочая система. Проверки чистой установки и SmartScreen остаются отдельными.

## Первый прогон 0.1.1

Windows 11 Enterprise Evaluation x64, 26300.9457 после локального сброса. Обычная учётная запись без Python и Codex в PATH. У пробного ZIP с SHA-256 `d67acb51e538e4fc552280d372db007b1cb594982a87221d77ca6d176d643b71` сумма совпала, распаковка с кириллицей и пробелами прошла. Ключ VC++ x64 отсутствовал. Политика Restricted остановила CHECK-RUNTIME.ps1 до проверки пакета. Политику сохранили. В инструкции добавлена ручная проверка через reg.exe, doctor и два запуска demo. Результаты для обновлённого ZIP фиксируются отдельно.

## Публикация 0.1.1 · 28 декабря 2026 (UTC)

[CI тега](https://github.com/adept132/ai-black-box/actions/runs/52214341005), [сборка Windows](https://github.com/adept132/ai-black-box/actions/runs/52213891816) и [Pages](https://github.com/adept132/ai-black-box/actions/runs/52214696358) прошли. Пять вложений релиза скачаны без авторизации и сверены по SHA-256. Скачанный ZIP прошёл проверку индекса, уведомлений, doctor и двух демо на Windows 10. Все 14 маршрутов сайта вернули HTTP 200. На главных страницах и в инструкциях EN/RU проверены ссылки на ZIP 0.1.1.

## Протокол проверенной сборки 0.1.1

Итоговый Windows ZIP SHA-256 `4ae57e013fa855e254d1fdadd965f2af779e13d5295a9299f472e43f6a2e976c`. После первого прогона обновлены руководства и индекс файлов. EXE остался прежним, SHA-256 `9c871925f78863189d8f62fa7927e0e12a6f7561d2a73e984b22567401a3ddba`. При новой упаковке повторить проверку по новой сумме.

| Проверка | Среда | Результат и замечания |
|---|---|---|
| SHA-256, распаковка и запуск | Windows 11 Enterprise Evaluation 26300.9457 после сброса, обычная учётная запись | Итоговый ZIP доставлен через ISO. SHA-256 совпал. В пути есть пробелы и кириллица. Python и Codex в PATH отсутствуют. До установки VC++ оба HTML-демо открылись в Edge. |
| CHECK-INSTALL.ps1 | Windows 11, Restricted | Заблокирован до исполнения, в том числе после установки VC++. Политику не меняли. Критерий получения JSON на чистой Windows остаётся открытым. |
| CHECK-INSTALL.ps1 | Windows 10 19045, VC++ 14.52.37025.0 | Отдельные процессы Windows PowerShell 5.1 и PowerShell 7 вернули один JSON. result = passed, 0.1.1, en/ru, 1 620 вызовов, 33 379 519 U. |
| Реакция на интернет-загрузку | Windows 11, Edge, опубликованная 0.1.0 | ZIP загружен без блокировки. SHA-256 совпал. Метка ZoneId=3 присутствовала у ZIP и распакованного EXE. Открытие через оболочку вызвало Open File — Security Warning, Unknown Publisher. Запуск отменён. Отдельного предупреждения SmartScreen не наблюдали. Для 0.1.1 проверена анонимная загрузка через curl. Поведение Edge и SmartScreen для этой версии отдельно не проверялось. |
| Пакет VC++ отсутствует, затем установлен | Windows 11 | До установки ключ x64 отсутствовал. Установлен пакет Microsoft с проверенной подписью. После установки Installed = 1, Version = v14.44.35211.00. |
| CLI без повышения прав | Windows 11, 0.1.1 | doctor вернул ok. Оба запуска demo дали по 1 620 вызовов и 33 379 519 U. Повтор с занятым именем вернул код 5. После отключения сети --open открыл новый отчёт в Edge. |
| T14 и T21 | Два сеанса Codex CLI, синтетическая папка | В первом сеансе apply вернул conflict. Согласованный предпросмотр применён из родительского процесса. Второй сеанс сам нашёл и отменил опыт. Проверка соседнего текста и строк ERROR (501 и 1002 из 1 002) выполнена отдельно. Эффект не измерялся. Полное прохождение только силами двух сеансов не подтверждено. |
| NVDA | | |
| Сенсорный экран | | |
| Индивидуальное прохождение | | |
| Pages и Release | 0.1.1 | [Релиз и файлы](https://github.com/adept132/ai-black-box/releases/tag/v0.1.1) · [Запуски Pages](https://github.com/adept132/ai-black-box/actions/workflows/pages.yml) |
| Подпись версии 0.1.1 | Решение владельца | EXE без подписи, сверить SHA-256 |

Владелец принял остаточный риск и перенёс незакрытые ручные проверки на период после выпуска. Заполняйте строки по мере фактических проверок. Не переносите результаты из эмулятора в строки для физических устройств.
