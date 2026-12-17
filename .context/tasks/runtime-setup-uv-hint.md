---
title: "Подсказка окружения Python: uv"
status: in-progress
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

## Plan

### Context
`template/CLAUDE.md`, раздел «Environment and commands», и строка `{RUNTIME_SETUP}` в
`template/WORKFLOW.md` подсказывают команды окружения новому проекту. Сейчас подсказка
есть только для проекта с `pyproject.toml` (`uv sync`). Проект с `requirements.txt`
подсказки не имеет.
Depends on: –

### What to implement
1. `template/CLAUDE.md`: подпись первого примера уточняет случай: Python/uv с
   `pyproject.toml`. Строки `uv sync` и `uv run pytest` остаются.
2. `template/CLAUDE.md`: после первого примера идет второй пример «Python/uv with
   `requirements.txt` only»: строки таблицы `uv venv` и
   `uv pip install -r requirements.txt`, в этом порядке, без заголовка таблицы, как
   пример Node. Каждая строка в своих фигурных скобках.
3. `template/CLAUDE.md`: одна или две строки объясняют, почему не `python3 -m venv`:
   без системного пакета `python3-venv` нет `ensurepip`, установка пакета требует
   `sudo`. Каждая строка в своих фигурных скобках и не длиннее 88 символов.
4. `template/WORKFLOW.md`: колонка примера строки `{RUNTIME_SETUP}` сохраняет
   `uv sync` / `uv run pytest` и добавляет второй вариант `uv venv` /
   `uv pip install -r requirements.txt`.

### Files
Edit:
- `template/CLAUDE.md` – раздел «Environment and commands»
- `template/WORKFLOW.md` – строка `{RUNTIME_SETUP}` таблицы плейсхолдеров

### Constraints
- Obvious bug or tech debt directly on the path: fix and document in "Changes along the way".
- Non-obvious or affects architecture: stop, describe options, wait for owner's choice.
- Текст на английском. Плейсхолдер `{RUNTIME_SETUP}` и пример Node на месте.
- Добавка не больше 15 строк в двух файлах.
- Установщик, скрипты, настройки и корневой слой не меняются.

### Verification
- `git diff --numstat main -- template/ | awk '{s+=$1} END{print s}'` печатает число
  не больше 15.
- `grep -n '{RUNTIME_SETUP}' template/WORKFLOW.md` находит одну строку. Строка содержит
  `uv sync`, `uv run pytest`, `uv venv` и `uv pip install -r requirements.txt`.
- В `template/CLAUDE.md` номер строки `uv venv` меньше номера строки
  `uv pip install -r requirements.txt` (`grep -n`).
- `grep -c '{RUNTIME_SETUP}' template/CLAUDE.md` возвращает 1. Строки `uv sync`,
  `uv run pytest`, `npm install`, `npm test` на месте.
- `git diff main -U0 -- template/CLAUDE.md | grep '^+[^+]' | grep -v '^+{.*}$'` ничего
  не печатает.
- `git diff main -U0 -- template/ | grep '^+[^+]' | awk 'length>89'` ничего не печатает.
- `git diff main -U0 -- template/ | grep '^+' | grep '—\|ё'` ничего не печатает.
- `bash scripts/tests/install-docs.sh && python3 scripts/tests/test_runner.py` проходят.

### Changes along the way
- Проверка длины строк исключает строки таблиц: `markdown-conventions.md` не
  переносит таблицы. Строка `{RUNTIME_SETUP}` в `template/WORKFLOW.md` длиннее
  88 символов, как 21 строка этого файла до задачи.
