# workflow-template – Blueprint

> Как устроен шаблон. Отражает фактическую реализацию.
> Обновляется командой `/sync`.

---

## 1. Обзор системы

`workflow-template` – шаблонный репозиторий рабочего процесса для Claude Code. Два
слоя в одном репо: мейнтейнерский (корень) и шаблонный (`template/`), который
`scripts/install.sh` копирует в новый проект.

Назначение и принципы – `docs/product.md`. Решения – `docs/decisions/`.

---

## 2. Компоненты

### 2.1 Мейнтейнерский слой

Живет в корне репо. В новый проект не попадает.

- `CLAUDE.md` – контекст для Claude Code: два слоя, навигация, правила, мейнтейнинг.
- `CONTRIBUTION.md`, `SETUP.md`, `README.md` – документация для людей.
- `docs/product.md` – назначение шаблона, принципы, non-goals.
- `docs/decisions/` – ADR по файлу на решение и сгенерированный `README.md`.
  Решения до 2026-11-26 несут `legacy-id: ADR-NNN`.
- `.claude/workflow.conf` – `PROFILE=project`, `BRANCH_MODEL=trunk`,
  `MERGE_MODE=pr`, `LEAD=auto`, `RUNNER_ISOLATION=none`: задачи этого репозитория
  меняют сам Runner, и агенту нужен Docker.
- `.claude/rules/` – правила workflow и текста; плюс `no-placeholder-leaks.md`.
- `.claude/skills/<name>/SKILL.md` – 20 скиллов, копии шаблонных; `organize` свой,
  `lead` отличается путем к `WORKFLOW.md`.
- `.claude/scripts/workflow.sh`, `runner.py`, `session-handoff.py`,
  `.claude/runner/Dockerfile` – копии шаблонных файлов.
- `.claude/settings.json` – хук `SessionStart` передачи лидера и
  `"autoCompactWindow": 400000`.
- `.context/blueprint.md` – этот файл; `.context/tasks/` – карточки задач;
  `.context/status.md` – генерируется `/report`, не в git.
- `.context/history/retros/` – ретроспективы; `.context/notes/` – приватные заметки.
- `scripts/install.sh`, `scripts/uninstall.sh` – установка и удаление.
- `scripts/tests/` – тесты установщика, Runner и хука передачи. В
  `.claude/workflow.conf` ключ `KEPT_CHECKS` пустой: сохраненные проверки лежат в
  `scripts/tests/` среди других тестов, `RUNNER_CHECK` запускает все файлы.

### 2.2 Шаблонный слой

`template/` – то, что `install.sh` копирует в новый проект.

- `CLAUDE.md` с плейсхолдерами, `WORKFLOW.md` – справочник владельца.
- `docs/product.md` – заготовка; `docs/decisions/README.md` – пустой индекс.
- `.claude/workflow.conf` – плейсхолдеры `{BRANCH_MODEL}`, `{MERGE_MODE}`; остальные
  ключи установщик переписывает по профилю. `LEAD=manual`, `RUNNER_ISOLATION=none`.
- `.claude/rules/`: `artifacts`, `adr-discipline`, `branching`, `profiles`,
  `skill-boundaries`, `reporting`, `text-conventions`, `markdown-conventions`
  (`paths: **/*.md`), `technical-text-style`, пример `no-dead-code`.
- `.claude/skills/`: `architect`, `check-plan`, `next`, `task`, `record`, `dev`, `go`,
  `lead`, `polish` (с `rules-format.md`), `commit`, `close`, `report`, `sync`,
  `summary`, `retro`, `roadmap`, `organize`, `writing-style`, `run-script` (с
  каркасом `skeleton/` для `run/` и `.claude/stand.md` проекта), `rehearsal`. У
  скиллов, меняющих git или решения, и у переключателей режимов –
  `disable-model-invocation: true`.
  Исключение – `lead`: Claude запускает его сам только при `LEAD=auto`, git он
  меняет только после «да» владельца.
- `.claude/scripts/workflow.sh` – `tasks`, `roadmap`, `done`, `adr-index`, `bootstrap`,
  `update`, `accept-ok`; для pull request – `hosting`, `merge-state`, `watch-merge`,
  `finish-merge`.
- `.claude/scripts/runner.py` – выполняет одну карточку через `/go` в песочнице,
  проводит приемку и возвращает ветку задачи. При `RUNNER_ISOLATION=docker` агент и
  каждая проверка работают в своих контейнерах Docker. Агент входит по токену
  `claude setup-token`. `RUNNER_NETWORK=allowlist` (по умолчанию) ставит контейнеры во
  внутреннюю сеть запуска. Выход наружу идет только через прокси запуска
  (`runner.py --proxy`): API Anthropic, PyPI, npm и хосты `RUNNER_ALLOW_HOSTS`.
  Режиму нужен Docker 26 или новее. `open` дает любую сеть.
  Runner запускает скрипт приемки только с меткой `<slug>.accept.ok`
  (`workflow.sh accept-ok`). Неуспешный прогон агента оставляет работу в ветке
  `attempt/<slug>-<n>`. Статус `incomplete`: в логе нет вызова `Skill` с `polish`
  или `code-review`. Статус `kept-check-changed`: ветка изменила файл из
  `KEPT_CHECKS`. Поле `changed_tests` результата перечисляет удаленные тесты и
  тесты с измененными `assert` и `expect`.
- `.claude/scripts/session-handoff.py` – хук `SessionStart`. При `compact` и `clear`
  хук дает сессии строку `Communication:` из `CLAUDE.md` и
  `.context/notes/handoff.md`, всего не больше 10 000 символов. Режим `--settings`
  добавляет хук и `autoCompactWindow` в `.claude/settings.json` для установщика.
- `.claude/runner/Dockerfile` – образ Runner по умолчанию: bash, git, python3,
  `claude`. `runner.py` собирает его с тегом по содержимому каталога и пересобирает
  образ старше 7 дней. `RUNNER_IMAGE` задает готовый образ проекта.
- `.context/blueprint.md` – заготовка устройства; `tasks/`, `discussions/`,
  `history/`, `notes/` – пустые.
- `.gitignore` – `notes/`, `status.md`, локальные настройки.

### 2.3 Установка

`scripts/install.sh`:

1. Источник шаблона: `WT_SOURCE` (локальный клон) или архив GitHub по `WT_REF`
   (ветка или тег, по умолчанию `main`).
2. Вопросы: профиль, имя, remote, для devmeta – URL кода и upstream, языки, скрытие
   файлов (только `project`), атрибуция, первый коммит, модель ветвления и режим
   слияния (в `contribution` – всегда `trunk` и `pr`).
3. Копирует `template/`, дописывает `.gitignore`, подставляет плейсхолдеры в `.md` и
   `workflow.conf`, переписывает ключи профиля.
4. Devmeta: `code/` в `.gitignore`, `workflow.sh bootstrap` клонирует код, добавляет
   `upstream`, ставит хук против утечки.
5. Модель `dev` в профиле `project`: создает ветку `dev` после первого коммита.
6. Место ADR и продукта: `WT_DECISIONS_DIR` и `WT_PRODUCT_FILE`, по умолчанию
   `docs/decisions` и `docs/product.md`. Если в проекте есть генератор сайта
   документации (`mkdocs.yml`, `zensical.toml` и другие), установщик спрашивает оба
   пути. С `--yes` установщик останавливается до любого изменения. Путь в
   `.context/` допустим, кроме папок и файлов workflow: `tasks`, `notes`,
   `history`, `discussions`, `blueprint.md`, `status.md`.
7. `.claude/settings.json`: новый файл получает хук передачи,
   `"autoCompactWindow": 400000` и `attribution`, если владелец скрыл ассистента.
   В свой файл проекта установщик добавляет хук, а `autoCompactWindow` – только при
   отсутствии ключа. Так же работают обновление и `--take-over`. Строка манифеста
   `installer-key autoCompactWindow` отмечает порог, который добавила установка.
   Для ссылки, файла не JSON и без `python3` файл не меняется, сводка просит
   добавить хук вручную.

Обновление по манифесту и `--take-over` создают `feature/workflow-update-<дата>` от
ветки интеграции: `main`, `dev` в модели `dev`, `origin/<ветка>` при
`MERGE_MODE=pr`. Установщик переходит на основу и читает старый workflow там. Ветка
задачи остается без изменений. При ошибке установщик возвращает исходную ветку.
`--take-over` убирает `.context/status.md` из индекса git.

`scripts/uninstall.sh` удаляет `.claude/`, `.context/`, `CLAUDE.md`, `WORKFLOW.md`
и блоки шаблона в `.gitignore` и `.git/info/exclude`. ADR и продукт сохраняет.
Если они лежат в `.context/`, скрипт удаляет остальное содержимое `.context/`.
Из `.claude/settings.json` скрипт убирает хук передачи, а `autoCompactWindow` – по
строке `installer-key`, если значение 400 000. Ключи проекта остаются. Файл
установки скрипт удаляет, если в нем не осталось других ключей.

## 3. Потоки использования

### 3.1 Задача

```text
/next или /task → /architect (план в карточке на feature/<slug>) → /check-plan → /commit
→ /dev → /commit → /close (Closes-Task, merge или pull request)
короткий путь: /go
без участия владельца: /lead → карточка, *.accept.sh, второе мнение → «да» владельца
→ runner.py <slug> → клон → claude -p "/go <slug> --runner" (при docker – в контейнере)
→ KEPT_CHECKS, приемка в новом клоне (при docker – в контейнере без токена)
→ вызовы /polish и /code-review в логе → feature/<slug>
→ pull request → разбор лидером
```

### 3.2 Мейнтейнинг шаблона

Изменение затрагивает оба слоя в одной задаче. Ветка задачи идет в `main` через pull
request. Установщик берет шаблон из `main`, поэтому каждое слияние – выпуск.
Тег `v1` – workflow до редизайна 2026-11.

### 3.3 Синхронизация улучшений из рабочих проектов

```text
рабочий проект → улучшение скилла или правила
→ сессия в workflow-template → перенос в оба слоя → /commit
```

## 4. Зависимости между компонентами

```text
.claude/workflow.conf → все скиллы и workflow.sh (пути, профиль, ветки)
.claude/rules/artifacts.md → architect, dev, commit, close, report, sync, summary, task
.claude/rules/adr-discipline.md → record, sync, retro, go, summary
.claude/rules/branching.md → architect, dev, polish, close, go, summary
.claude/rules/profiles.md → commit, close, dev, record
workflow.sh adr-index → docs/decisions/README.md
workflow.sh tasks / roadmap / done → next, task, roadmap, report, retro
.claude/workflow.conf, карточка, *.accept.sh → runner.py → /go, workflow.sh hosting
LEAD в workflow.conf → CLAUDE.md, lead
Docker, ~/.config/workflow-runner/claude-token → runner.py (RUNNER_ISOLATION=docker)
.claude/runner/Dockerfile → runner.py (образ без RUNNER_IMAGE)
RUNNER_NETWORK, RUNNER_ALLOW_HOSTS, HTTPS_PROXY → прокси запуска в runner.py
scripts/install.sh → template/, workflow.sh bootstrap, session-handoff.py --settings
манифест (installer, installer-key) → scripts/uninstall.sh → .claude/settings.json
.claude/settings.json → session-handoff.py → CLAUDE.md, .context/notes/handoff.md
KEPT_CHECKS в workflow.conf базы → runner.py
```
