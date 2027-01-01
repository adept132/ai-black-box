"""Curated action evidence. Scope describes the cited pilot, never local history."""

import json
from functools import lru_cache
from pathlib import Path

FIELDS = ("applies", "text", "quality", "tokens", "risk", "check", "scope_limit")


def _card(projects, tasks, pairs, study, *labels):
    scope = (
        "Результат пилота пока не подтверждён на другом проекте."
        if study
        else "Эффективность этого действия пока не проверена."
    )
    return dict(
        level="pilot" if study else "observation",
        projects=projects,
        tasks=tasks,
        pairs=pairs,
        study=study,
        savings_confirmed=False,
        external_replication=False,
        **dict(zip(FIELDS, (*labels, scope), strict=True)),
    )


CARDS = {
    "trim-output": _card(
        1,
        27,
        54,
        "0.11.14",
        "Длинный вывод инструмента. Пилот охватывал только журналы тестов.",
        "После 22 раскрытий объём снизился на 5,3%.",
        "Принято 14 из 54 решений против 18 с полным журналом.",
        "Вход вне кеша вырос на 12,4%, выход на 16,9%.",
        "Можно пропустить причину сбоя. Сохраните полный журнал.",
        "Сверьте падения и расход со всеми раскрытиями.",
    ),
    "handoff": _card(
        1,
        3,
        3,
        "0.11.8",
        "Передача задачи в новый сеанс. Проверялась краткая сводка.",
        "Сводка сократила текст на 86,8%.",
        "Ни один режим не решил ни одной из трёх задач.",
        "Вход вне кеша снизился на 0,5%.",
        "В сводке могут потеряться ограничения.",
        "Сверьте требования, тесты и вход вне кеша за всю задачу.",
    ),
    "split-work": _card(
        1,
        2,
        3,
        "0.11.6",
        "Есть субагенты. Сначала проверьте пересечение работы.",
        "Объём текста не сравнивали отдельно.",
        "Принято 2 из 3 решений против 0 у одного агента. Обе победы на одной задаче.",
        "Общий вход вырос с 42 527 до 143 081 токена.",
        "Похожие чтения могут быть независимой проверкой.",
        "Сравните качество и расход всего дерева сеансов.",
    ),
    "checkpoints": _card(
        0,
        0,
        0,
        None,
        "После сжатия контекста приходится восстанавливать решения.",
        "Объём записей не измерен.",
        "Отдельной проверки качества не было.",
        "Изменение расхода неизвестно.",
        "Записи устаревают и занимают контекст.",
        "Сверьте решения, число повторных чтений и расход на задачу.",
    ),
    "issue-draft": _card(
        0,
        0,
        0,
        None,
        "Необъяснимый пик входа или резкое изменение кеша.",
        "Только описание наблюдения.",
        "Исправление не проверяется.",
        "Экономия не оценивается.",
        "В черновике могут остаться личные данные.",
        "Сверьте соседние вызовы и удалите личные данные до отправки.",
    ),
}


@lru_cache(maxsize=1)
def translations():
    return json.loads((Path(__file__).parent / "ui" / "en.json").read_text("utf8"))


def card(action, lang="ru", *, compact=False):
    item = CARDS[action]
    if compact:
        return {k: v for k, v in item.items() if k not in FIELDS}
    if lang == "en":
        return {k: translations()[v] if k in FIELDS else v for k, v in item.items()}
    return item.copy()
