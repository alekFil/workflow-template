---
title: "Runner: Dockerfile в файле и своя сеть"
status: in-progress
priority: 2
created: 2026-12-17
milestone: factory-project
depends: runner-docker
---

# Runner: Dockerfile в файле и своя сеть

Владелец согласился 2026-12-17 на два изменения после `runner-docker`.

Dockerfile образа по умолчанию – строка внутри `runner.py`. Проект не может добавить
свои пакеты, например Node или uv, кроме как написать свой образ с нуля. Версия
`claude` в образе не обновляется, пока образ не удалят вручную.

Нужно:

- Dockerfile лежит в `.claude/runner/Dockerfile` в обоих слоях. Runner собирает образ
  из этого файла. Тег – хэш содержимого, поэтому правка файла вызывает пересборку.
- Проект добавляет свои пакеты прямо в этот файл. `RUNNER_IMAGE` остается для
  готового образа.
- Образ по умолчанию не стареет без ограничения: способ обновить `claude` решает план.
- Контейнеры Runner работают в своей сети Docker `workflow-runner`. Контейнеры
  других проектов на сервере им недоступны.

Вне задачи: список разрешенных адресов, это карточка `runner-network`.

## Решения лидера

Владелец выбрал задачу ответом «Согласен» на предложение лидера взять
`runner-dockerfile`. Лидер уточнил:

- Контекст сборки – каталог `.claude/runner/`. Проект может положить туда файлы для
  `COPY`.
- Runner берет Dockerfile из базового коммита, как и `workflow.conf`.
- Если `RUNNER_IMAGE` задан, Dockerfile не нужен и не собирается.
- Тег образа – хэш всего каталога `.claude/runner/`: правка любого файла контекста
  вызывает пересборку.
- Сеть `workflow-runner` Runner создает сам, если ее нет. В ней работают контейнер
  агента и контейнеры проверок. Два запуска одновременно не мешают друг другу.
- `template/WORKFLOW.md`, раздел «Runner», описывает `.claude/runner/Dockerfile`, сеть
  `workflow-runner` и обновление `claude` в образе.
- В этом репозитории `RUNNER_ISOLATION=none`: его задачи меняют сам Runner, и агенту
  нужен Docker. Задача не меняет это значение.
- Вне задачи, карточка `runner-network`: контейнеры разных запусков в сети
  `workflow-runner` видят друг друга; сервисы хоста доступны через шлюз.
- Все свойства `runner-docker` остаются: что видит контейнер, токен, удаление
  контейнеров, отказы до запуска агента.
- ADR не пишет агент: кандидаты идут в отчет.

## Plan

### Context

Runner (`.claude/scripts/runner.py`) при `RUNNER_ISOLATION=docker` собирает образ по
умолчанию из строки `DOCKERFILE` и запускает контейнеры в сети Docker по умолчанию.
Задача выносит Dockerfile в файл проекта, ограничивает возраст образа и переводит
контейнеры в свою сеть.
Depends on: `runner-docker` (закрыта).

### What to implement

1. Файл `.claude/runner/Dockerfile` в обоих слоях с содержимым строки `DOCKERFILE`:
   переводы строк одним `\`. Комментарий над строкой (зачем `cp -L` из `/root`)
   переходит в файл. Комментарий в файле говорит: проект добавляет сюда свои пакеты;
   файлы для `COPY` лежат рядом.
2. `runner.py`, образ по умолчанию:
   - Тег – `workflow-runner:<первые 12 знаков id дерева .claude/runner в базовом
     коммите>` (`git rev-parse <base>:.claude/runner`). Id дерева git зависит от
     имен, режимов и содержимого всех файлов каталога.
   - Нет `.claude/runner/Dockerfile` в базовом коммите – `RunError` до запуска агента.
   - Контекст сборки – `git archive <base>:.claude/runner` во временный файл, файл
     идет в `docker build -` через stdin. Рабочая копия владельца не участвует.
   - `run()` получает параметр `stdin` (по умолчанию `DEVNULL`).
   - Возраст: образ старше `IMAGE_MAX_DAYS = 7` дней Runner собирает заново с
     `--pull --no-cache`, так `claude` и пакеты обновляются. Возраст – поле
     `Created` из `docker image inspect`. Неразборчивое поле – образ считается
     свежим. После пересборки старый образ Runner удаляет командой
     `docker image rm <id>` без `-f`; ошибка удаления не мешает запуску.
   - Пересборка старого образа не удалась – запуск идет со старым образом, журнал в
     `image-build.log`, заметка в `result["notes"]`. Сборка отсутствующего образа не
     удалась – `RunError`, как сейчас.
   - После подготовки образа Runner запускает контейнеры по id образа
     (`sha256:...`), а не по тегу. Пересборка в параллельном запуске не меняет образ
     уже идущего запуска между проверками «before» и «after».
   - `RUNNER_IMAGE` задан – поведение прежнее: `pull`, если образа нет; Dockerfile
     не нужен.
3. `runner.py`, сеть: перед первым контейнером Runner проверяет сеть
   `workflow-runner` (`docker network inspect`) и создает ее, если ее нет
   (`docker network create`). Если создание не удалось, но сеть уже есть (параллельный
   запуск) – запуск идет дальше. `contained()` добавляет `--network workflow-runner`
   каждому контейнеру: агенту, `auth status` и проверкам.
4. Удалить строку `DOCKERFILE` из `runner.py`, обновить docstring.
5. Копия `runner.py` в `template/` совпадает с корневой.
6. Комментарий `RUNNER_IMAGE` в `workflow.conf` обоих слоев называет
   `.claude/runner/Dockerfile`.
7. `template/WORKFLOW.md`, раздел «Runner» → «Isolation»: Dockerfile проекта, тег по
   хэшу, пересборка раз в 7 дней, сеть `workflow-runner`. Одна фраза: повторная
   установка шаблона заменяет `.claude/runner/`, свои правки нужно перенести.
8. Тесты в `scripts/tests/test_runner.py`:
   - фальшивый `docker` понимает `build ... -t <tag> ... -`, сохраняет контекст из
     stdin, отвечает на `image inspect --format`, `image rm`, `network inspect`,
     `network create`; поле `Created` – в формате Docker:
     `2026-12-17T10:00:00.123456789Z`;
   - `make_repo` копирует `.claude/runner/`;
   - сборка из файла базового коммита: правка в рабочей копии не меняет образ;
     коммит правки меняет тег;
   - нет Dockerfile – отказ до запуска агента;
   - старый образ пересобирается с `--pull --no-cache`, старый id удаляется;
   - неудачная пересборка старого образа – запуск идет, заметка в `notes`;
   - контейнеры запускаются по id образа;
   - сеть создается, если ее нет, и не создается повторно; все `docker run` идут с
     `--network workflow-runner`;
   - `network create` падает, повторный `network inspect` проходит – запуск идет;
     сети нет и создать ее нельзя – `RunError` до запуска агента;
   - `test_real_docker`: `PROBE_CLAUDE` записывает в `probe.json` свой IP-адрес, тест
     проверяет, что адрес входит в подсеть сети `workflow-runner`
     (`docker network inspect`).

### Files

Create:

- `.claude/runner/Dockerfile`
- `template/.claude/runner/Dockerfile`

Edit:

- `.claude/scripts/runner.py` – сборка из файла, возраст образа, сеть
- `template/.claude/scripts/runner.py` – копия корневого
- `.claude/workflow.conf`, `template/.claude/workflow.conf` – комментарий
  `RUNNER_IMAGE`
- `template/WORKFLOW.md` – раздел «Runner»
- `scripts/tests/test_runner.py` – тесты

### Constraints

- Свойства `runner-docker` не меняются: монтирования, uid, capabilities, токен только
  у агента, удаление контейнеров, отказы до запуска агента.
- `RUNNER_ISOLATION=none` в этом репозитории не меняется.
- Список разрешенных адресов не входит в задачу (`runner-network`).
- Runner не удаляет образы других тегов: их могут использовать другие проекты.
- `template/` сохраняет плейсхолдеры.

### Verification

- `python3 scripts/tests/test_runner.py` проходит.
- `WT_DOCKER_TESTS=1 python3 scripts/tests/test_runner.py RunnerTest.test_real_docker`
  проходит на этой машине.
- `bash scripts/tests/install-docs.sh` проходит.
- `diff .claude/scripts/runner.py template/.claude/scripts/runner.py` пуст,
  `diff .claude/runner/Dockerfile template/.claude/runner/Dockerfile` пуст.
- Сборка образа по умолчанию реальным Docker проходит, `claude` в образе отвечает:

  ```bash
  git archive HEAD:.claude/runner > /tmp/wt-ctx.tar
  docker build -t wt-default:check - < /tmp/wt-ctx.tar
  docker run --rm --user "$(id -u):$(id -g)" wt-default:check claude --version
  ```

### Changes along the way

- Каждая сборка образа по умолчанию идет с `--pull --no-cache`, а не только
  пересборка старого образа – находка `/code-review`. Иначе новый тег после правки
  Dockerfile берет из кэша старый слой с `claude` и получает свежее время `Created`.
- Контейнеры запускаются не по id образа, а по тегу запуска
  `workflow-runner-run:<каталог запуска>`. Runner снимает тег в конце запуска при любом
  исходе – находка `/code-review`. По id параллельный запуск мог удалить образ между
  контейнерами этого запуска. Docker не удаляет образ с тегом. Старый образ уходит
  вместе с последним тегом запуска.
- `template/WORKFLOW.md` говорит прямо: контейнеры одновременных запусков видят друг
  друга в сети `workflow-runner`. Изоляцию между запусками делает `runner-network`.

## ADR candidates

- Возраст образа по умолчанию ограничен 7 днями, пересборка с `--no-cache`.
