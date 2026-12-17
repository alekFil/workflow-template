---
title: "Подсказка окружения Python: uv"
status: next
priority: 11
created: 2026-11-27
---

# Подсказка окружения Python: uv

На Ubuntu без пакета `python3.12-venv` команда `python3 -m venv .venv` падает:
нет `ensurepip`. Для установки пакета нужен `sudo`. `uv venv` создает окружение без
`sudo`.

Исходная просьба карточки: «пример `{RUNTIME_SETUP}` в `template/WORKFLOW.md` и
подсказки для Python-проектов предлагают `uv venv` и `uv pip install`».

Состояние на 2026-12-16: `template/CLAUDE.md` и `template/WORKFLOW.md` уже предлагают
`uv sync` и `uv run pytest`. Эти команды подходят проекту с `pyproject.toml` и сами
создают окружение. Для проекта с `requirements.txt` подсказки нет.

Нужно:

- В `template/CLAUDE.md`, раздел «Environment and commands», есть пример для
  Python-проекта без `pyproject.toml`: `uv venv` и
  `uv pip install -r requirements.txt`, в этом порядке, строками таблицы, как в
  соседних примерах. Из текста понятно, какой пример когда брать.
- Там же коротко сказано, почему не `python3 -m venv`: без системного пакета нет
  `ensurepip`, а для установки пакета нужен `sudo`.
- Строка `{RUNTIME_SETUP}` в `template/WORKFLOW.md` сохраняет `uv sync` и
  `uv run pytest` и добавляет `uv venv` и `uv pip install` как второй вариант.
- Примеры `uv sync` и Node остаются. Каждая строка подсказки, в том числе объяснение,
  стоит в своих фигурных скобках, как в остальном файле. Плейсхолдеры на месте.
- Добавка короткая, не больше 15 строк в двух файлах: Claude читает `CLAUDE.md` в каждой
  сессии.
- Текст на английском, как весь файл.

Других подсказок об окружении Python в шаблоне нет, остальные файлы не меняются.

Вне задачи: установщик, скрипты, настройки.
