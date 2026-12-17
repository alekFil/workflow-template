---
title: "Runner: задача в Docker-контейнере"
status: in-progress
priority: 2
created: 2026-12-16
milestone: factory-project
depends: runner-single-task
---

# Runner: задача в Docker-контейнере

Клон с локальным `origin` защищает только от обычного `git push`. Агент работает под
пользователем владельца и видит его файлы, ключи и вход в GitHub. Контейнер оставляет
агенту только то, что нужно задаче.

Нужно:

- Runner запускает `claude` в контейнере. Запуск без контейнера остается доступен.
  Способ запуска выбирает настройка в `workflow.conf`, чтобы карточка
  `runner-isolation` добавила другие способы без новой настройки.
- Контейнер видит клон задачи и каталог журнала. Домашний каталог владельца, ключи
  SSH, вход `gh` и сокет Docker в контейнер не попадают.
- Вход в Claude – токен `claude setup-token` в переменной `CLAUDE_CODE_OAUTH_TOKEN`.
  Токен хранится вне git и не попадает в образ и в журнал.
- Приемка запускается в отдельном контейнере без токена.
- Образ содержит `claude`, git и Python. Проект может указать свой образ в
  `workflow.conf`.
- При таймауте Runner останавливает и удаляет свой контейнер.

Доступ к Docker равен доступу root. На этом сервере владелец дает его Runner
сознательно. Серверы без доступа к Docker закрывает карточка `runner-isolation`.

Решить в плане: доступ в сеть. Агенту нужен API Anthropic, а задаче могут
понадобиться пакеты.

Готово, когда задача из приемки `runner-single-task` прошла в контейнере, а проверка
изнутри контейнера не нашла файлов владельца и входа в GitHub.

Вне задачи: очередь и параллельные запуски.

## Решения лидера

Владелец назвал задачу командой `/lead runner-docker`. Лидер уточнил интерфейс:

- Настройка способа запуска – `RUNNER_ISOLATION`: `none` или `docker`. Пустое
  значение или отсутствие ключа – `none`. Неизвестное значение – статус `error` до
  запуска агента.
- Настройка образа – `RUNNER_IMAGE`. Пустое значение – образ workflow по умолчанию.
  Образ проекта содержит `claude`, git, Python и bash; Runner запускает в нем
  команду `claude` из `PATH`.
- В `workflow.conf` этого репозитория `RUNNER_ISOLATION=docker`. В `template/`
  ключи есть, значение `none`.
- При `docker` Runner берет токен из переменной `CLAUDE_CODE_OAUTH_TOKEN`. Если
  переменной нет, Runner может прочитать файл вне репозитория, путь решает план.
  Без токена статус `error` до запуска агента. Без Docker – тоже `error`.
- При `docker` Runner не запускает `claude -p` на хосте.
- Переменные окружения владельца не попадают в контейнер, кроме нужных задаче:
  `GH_TOKEN`, `SSH_AUTH_SOCK` и другие остаются снаружи.
- В контейнер приемки не попадает и токен. Обе проверки, `RUNNER_CHECK` и скрипт
  задачи, до и после запуска, идут в контейнере.
- При таймауте и при остановке Runner сигналом не остается ни одного контейнера
  запуска.
- Файлы, которые контейнер создал в каталоге запуска, принадлежат владельцу: Runner
  может их удалить.
- `template/WORKFLOW.md`, раздел «Runner», описывает `RUNNER_ISOLATION`,
  `RUNNER_IMAGE` и получение токена.
- ADR не пишет агент: кандидаты идут в отчет.

## Plan

### Context

Runner (`.claude/scripts/runner.py`) запускает агента и проверки под пользователем
владельца. Агент видит домашний каталог, ключи SSH, вход `gh` и переменные окружения
владельца. Способ `docker` запускает агента и обе проверки в контейнерах. Контейнер
видит только клоны запуска.

Depends on: Runner из `runner-single-task`, `/go --runner` из `runner-go-report`.

### What to implement

1. **Настройки.** `CONF_DEFAULTS` получает `RUNNER_ISOLATION` (`none`) и
   `RUNNER_IMAGE` (пусто). Пустое значение `RUNNER_ISOLATION` равно `none`. Другое
   значение кроме `none` и `docker` дает `error` до запуска агента.
2. **Образ по умолчанию.** Текст Dockerfile лежит в `runner.py`, поэтому шаблон не
   получает новый файл. Основа – `debian:13-slim`, пакеты `bash`, `ca-certificates`,
   `curl`, `git`, `procps`, `python3`. Официальный установщик `claude` работает под
   root, затем `cp -L` копирует сам файл в `/usr/local/bin/claude` с правами 755:
   ссылка в `/root` недоступна пользователю контейнера.
   `ENV LANG=C.UTF-8 DISABLE_AUTOUPDATER=1`. Тег –
   `workflow-runner:<12 знаков sha256 текста>`. Если образа нет, Runner собирает его
   и пишет журнал сборки в `image-build.log` каталога запуска. Если задан
   `RUNNER_IMAGE` и образа нет локально, Runner выполняет `docker pull`. Сборка и
   загрузка идут с таймаутом `RUNNER_TIMEOUT` до проверки входа. Ошибка или таймаут
   сборки и загрузки дает `error` со ссылкой на `image-build.log`.
3. **Токен.** При `docker` Runner берет токен из переменной `CLAUDE_CODE_OAUTH_TOKEN`.
   Если переменной нет, Runner читает файл
   `${XDG_CONFIG_HOME:-~/.config}/workflow-runner/claude-token`. Без токена – `error`
   с подсказкой `claude setup-token`. Токен передается процессу `docker` через
   окружение и флаг `-e CLAUDE_CODE_OAUTH_TOKEN` без значения, поэтому его нет в
   аргументах команды и в образе. Агент может вывести свое окружение, поэтому после
   остановки агента Runner заменяет значение токена на `***` в `run.jsonl` и в
   `report`. Если коммиты задачи содержат значение токена, Runner не переносит ветку
   и дает `error`.
4. **Проверка перед запуском при `docker`.** Без программы `docker` или без ответа
   `docker version` – `error`. Runner не требует `claude` на хосте, не проверяет
   `FOREIGN_AUTH` на хосте и выполняет `claude auth status` в контейнере с токеном.
   Код 127 значит, что в образе нет `claude`. `ps` нужен в обоих способах.
5. **Запуск в контейнере.** Один метод строит команду для обоих способов. При `none`
   команда и окружение остаются прежними. При `docker`:
   `docker run --rm --init --name workflow-runner-<pid>-<n> --label workflow-runner
   --user <uid>:<gid> --cap-drop ALL --security-opt no-new-privileges
   --tmpfs /home/runner:rw,exec,mode=1777 -e HOME=/home/runner -w <каталог>
   -v <путь>:<путь> ... <образ> <команда>`. Каталоги монтируются по тому же пути,
   поэтому адрес `origin` в клоне работает без изменений. Окружение владельца в
   контейнер не попадает: в контейнере есть только `HOME` и, для агента, токен.
   Код 125 от `docker run` – ошибка самого Docker. Для проверки и для агента он дает
   `error`, а не отказ проверки и не `stopped`.
6. **Что видит контейнер.** Агент: `work/` и `origin.git/` каталога запуска.
   Журнал `run.jsonl` пишет Runner из вывода `docker run`. Проверка: свой клон
   `check-<stage>/` и каталог со скриптом задачи только для чтения. В контейнер
   проверки токен не попадает.
7. **Остановка.** После каждого запуска в контейнере, при таймауте, при ошибке и
   после сигнала, Runner выполняет `docker rm -f <имя>`. Сначала Runner
   останавливает процесс `docker run`, затем удаляет контейнер.
8. **Сеть.** Контейнеры используют сеть Docker по умолчанию (`bridge`): агенту нужен
   API Anthropic, задаче и проверкам – пакеты. Сеть хоста (`--network host`) Runner
   не использует.
9. **Тесты.** `scripts/tests/test_runner.py`:
   - поддельный `docker` в `PATH`: выполняет команду контейнера на хосте только с
     переменными из `-e` (плюс служебные `FAKE_*` теста) и `PATH` образа, где лежит
     поддельный `claude`; записывает вызовы и живые контейнеры;
   - успешный запуск при `docker` без `claude` на хосте; проверки и агент идут
     через `docker run`; токен есть только в запуске агента; `GH_TOKEN`,
     `SSH_AUTH_SOCK` и `HOME` владельца до агента не доходят; тома – только
     каталоги запуска и временный каталог скрипта;
   - токен из файла; отказ без токена, без Docker, с неизвестным
     `RUNNER_ISOLATION`; отказ, если в образе нет `claude`;
   - код 125 от `docker run` в проверке до запуска и у агента дает `error`;
   - значение токена в выводе агента заменено в `run.jsonl` и `report`; токен в
     коммите задачи дает `error`;
   - таймаут и `SIGTERM` при `docker`: для каждого контейнера был `docker rm -f`,
     живых контейнеров нет;
   - `RUNNER_IMAGE`: Runner не собирает образ и запускает указанный;
   - образ по умолчанию: Runner собирает его один раз, при втором запуске берет
     готовый;
   - тест с настоящим Docker, только при `WT_DOCKER_TESTS=1`. Без Docker тест падает,
     а не пропускается. Образ теста – `debian:13-slim` с `bash`, `git`, `procps`,
     `python3` и поддельным `claude`. Тест задает фиктивный `HOME` с `.ssh`,
     `.config/gh` и `.claude`; каталог запуска лежит в его `.cache`, как в реальном
     запуске. Поддельный `claude` изнутри контейнера проверяет: под `HOME` владельца
     нет ничего, кроме пути к каталогу запуска; нет `.ssh`, `.config/gh`, `.claude`,
     `/var/run/docker.sock`, переменных `GH_TOKEN` и `SSH_AUTH_SOCK`. Приемка
     проверяет, что в ее контейнере нет токена. Таймаут не оставляет контейнеров.
10. **Документация и настройки.** `template/WORKFLOW.md`, раздел «Runner»:
    `RUNNER_ISOLATION`, `RUNNER_IMAGE`, получение токена `claude setup-token`, файл
    токена, обновление образа по умолчанию, доступ к сети. `.claude/workflow.conf`:
    `RUNNER_ISOLATION=docker`, `RUNNER_IMAGE=`. `template/.claude/workflow.conf`:
    `RUNNER_ISOLATION=none`, `RUNNER_IMAGE=`, с комментарием.

### Files

Edit:

- `.claude/scripts/runner.py` – способ `docker`, токен, образ, удаление контейнеров
- `template/.claude/scripts/runner.py` – копия, совпадает с корневой по `cmp`
- `scripts/tests/test_runner.py` – поддельный `docker`, тесты способа `docker`
- `.claude/workflow.conf` – `RUNNER_ISOLATION=docker`, `RUNNER_IMAGE=`
- `template/.claude/workflow.conf` – `RUNNER_ISOLATION=none`, `RUNNER_IMAGE=`
- `template/WORKFLOW.md` – раздел «Runner»

### Constraints

- Obvious bug or tech debt directly on the path: fix and document in "Changes along the way".
- Non-obvious or affects architecture: stop, describe options, wait for owner's choice.
- При `none` поведение Runner не меняется: все прежние тесты проходят без правок
  проверок.
- Нет монтирования домашнего каталога владельца, `~/.ssh`, `~/.config/gh`,
  `/var/run/docker.sock`, репозитория владельца. Нет `--privileged` и
  `--network host`.
- Токен не пишется в файл, в аргументы команды и в `result.json`.
- Runner удаляет только свои контейнеры: по имени, которое он создал. Чужие
  контейнеры и образы Runner не трогает.
- Очередь и параллельные запуски – вне задачи.

### Verification

- `python3 scripts/tests/test_runner.py` – `OK`.
- `bash scripts/tests/install-docs.sh` – без `FAIL`.
- `WT_DOCKER_TESTS=1 python3 scripts/tests/test_runner.py` на этом сервере – `OK`,
  тест с Docker выполнен, а не пропущен.
- `cmp .claude/scripts/runner.py template/.claude/scripts/runner.py` – без вывода.
- `RUNNER_CHECK` этого репозитория проходит в образе по умолчанию той же командой
  `docker run`, которую строит Runner: скрипт вызывает метод Runner для клона
  репозитория, код 0.
- `grep -rnP '\x{2014}'` по измененным файлам – пусто.
- Запуск настоящего `/go` в контейнере с токеном владельца – выполняет владелец: в
  песочнице нет токена.

### Changes along the way

- `/check-plan`: код 125 Docker, замена токена в журнале и проверка коммитов,
  установка `claude` через `cp -L`, таймаут сборки, тест с Docker не пропускается,
  проверка образа командой Runner, раскладка `HOME` в тесте с Docker.
- `/code-review`: Runner ищет токен в коммитах до приемки, а не после. Иначе
  контейнеры проверки получают закоммиченный токен. Поиск идет по `git log -p -m
  --text`: он видит коммиты слияния и двоичные файлы.
- `/code-review`: при `docker` Runner берет имя и почту автора из
  `git var GIT_AUTHOR_IDENT`, если их нет в `git config`. В контейнере нет
  переменных владельца и записи в `/etc/passwd`, поэтому `git commit` агента
  без этого падает.
- `/polish`: `check_login` проверяет вход одной командой для обоих способов;
  подготовку токена и образа выполняет отдельный шаг `prepare_isolation`.
- `.context/blueprint.md` описывает поток Runner без Docker. Файл курируемый: правка
  идет через `/sync` после задачи.

## ADR candidates

- Изоляция Runner в Docker и доступ контейнера в сеть без ограничений.
- Runner читает токен `claude setup-token` – отход от правила `runner-single-task`
  «Runner не читает и не копирует токены».
