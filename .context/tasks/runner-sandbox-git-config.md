---
title: "Runner: git на хосте не читает настройки git из песочницы агента"
status: in-progress
priority: 2
created: 2026-12-20
milestone: factory-remote
---

# Runner: git на хосте не читает настройки git из песочницы агента

Находка `/code-review` задачи `runner-accept-only`, 2026-12-20.

После старта агента Runner выполняет команды git на хосте в клонах песочницы
(`work` и `origin.git`). Агент может писать в настройки git этих клонов. Некоторые
настройки запускают команду, и эта команда идет на хосте, вне контейнера
`RUNNER_ISOLATION=docker`. Лидер проверил 3 способа на опыте 2026-12-20:

- `core.fsmonitor` в `work/.git/config` выполняется при `git status`. Runner
  вызывает `git status` в `work`, когда проверяет, закрыта ли задача. Это обычный
  прогон и режим `--accept-only`.
- `diff.<драйвер>.textconv` вместе с `.gitattributes` в коммите выполняется при
  `git log -p`. Этой командой Runner ищет токен в коммитах задачи. Через `textconv`
  агент может и подменить текст коммита для этой проверки: токен в коммите
  останется, а Runner его не увидит и отправит ветку.
- Хук `post-index-change` в `work/.git/hooks` выполняется при `git status`, если
  время файла в клоне изменилось. Хуки нужны только агенту в песочнице, а сейчас
  их запускает и `git status` Runner на хосте.

## Нужно

- Команды git Runner на клонах песочницы не выполняют команды из настроек, атрибутов
  и хуков этих клонов. Второе мнение 2026-12-20 подтвердило на опыте еще пути:
  - `core.fsmonitor` через `include.path`;
  - атрибуты в `info/attributes`: для голого `origin.git` git берет атрибуты
    оттуда, а не из ветки задачи;
  - clean-фильтр (`filter.<имя>.clean`) при `git status`;
  - хуки из каталога `core.hooksPath`.

  Еще 2 пути названы, но на опыте не проверены: `log.showSignature` с
  `gpg.program` и настройки подмодуля. Требование касается обычного прогона и
  `--accept-only`, обоих `MERGE_MODE`.
- Проверка токена видит настоящее содержимое коммитов, какие бы настройки, атрибуты
  и ссылки ни оставил агент. Подтверждено на опыте: токен прячут `textconv`,
  `i18n.logOutputEncoding` и `git replace` (`refs/replace/*`). Ветка с токеном не
  уходит к владельцу и в `origin`.
- Если агент оставил такие настройки, Runner либо работает без них и доводит
  прогон до конца, либо останавливается с `error` и называет причину. Способ
  выбирает исполнитель. Песочница после `check-failed` сохраняет настройки и хуки
  агента: Runner их не удаляет и не меняет.
- `runner.py` обоих слоев одинаковый. Тесты – в `scripts/tests/test_runner.py`.

## Что остается

- Обычный прогон и `--accept-only` без таких настроек работают как сейчас, все
  тесты `test_runner.py` проходят.
- Агент в песочнице работает со своим git как раньше.

## Вне задачи

- Команды проверок: скрипт приемки и `RUNNER_CHECK` работают в свежем клоне, его
  настройки создает Runner.

Готово, когда настройки, атрибуты и хуки песочницы не запускают команды на хосте
ни в одном режиме, а спрятанный токен останавливает прогон.

## Plan

### Context

После старта агента Runner читает клоны песочницы командами git на хосте. Опыт
2026-12-20 показал: `rev-parse`, `cat-file`, `show <commit>:<path>`, `fetch` и
`clone` из клона песочницы не выполняют команд из ее настроек (`upload-pack`
читает `uploadpack.packObjectsHook` только из защищенных настроек). `git status`,
`git log -p` и проверки предков с `refs/replace`, `info/grafts` и `shallow` клона
зависят от настроек и ссылок агента.

Depends on: –

### What to implement

1. Репозиторий проверки: голый репозиторий во временном каталоге вне каталога
   прогона. Runner создает его сам при первой нужде, `objects/info/alternates`
   указывает на объекты владельца. Runner удаляет его в конце прогона. Формат
   объектов (`sha1`, `sha256`) берется из репозитория владельца, путь к объектам –
   из `--git-common-dir`.
2. `take_tip()`: Runner читает коммит ветки задачи в песочнице (`rev-parse`) и
   забирает ее командой `fetch` в репозиторий проверки. Вершина – коммит
   забранной ссылки. `unfinished()` и `load_done_card()` берут вершину так.
3. `not_closed()`: удаление карточки и предок `base` проверяются в репозитории
   проверки, не в песочнице.
4. `worktree_changes()`: `git status --porcelain` клона `work` идет с отдельным
   каталогом git во временном каталоге: копия `index` (и `sharedindex.*`), копия
   `info/exclude`, `HEAD` – коммит `HEAD` клона, `alternates` на объекты клона.
   Флаги: `-c core.fsmonitor=false -c core.untrackedCache=false
   -c status.submoduleSummary=false --ignore-submodules=dirty`. Настройки, хуки и
   `info/attributes` клона git не читает. `.gitattributes` рабочего дерева
   остается, но драйверы из настроек клона не определены.
5. `check_secret()`: вместо `git log -p` Runner ищет токен в сырых объектах задачи:
   `rev-list --objects base..tip` и `cat-file --batch` в репозитории проверки. Нет
   `textconv`, перекодировки, подписей и внешнего diff. Коммит задачи с заголовком
   `encoding` не UTF-8 останавливает прогон с `error`: в UTF-7 токен не виден в
   сырых байтах, а хостинг декодирует его обратно.
6. Все команды git Runner идут с `GIT_NO_REPLACE_OBJECTS=1`. `blob()` читает файл
   через `cat-file blob`, не через `show`.
7. Тесты в `scripts/tests/test_runner.py`: агент оставляет `core.fsmonitor` (и
   через `include.path`), `core.hooksPath`, хук `post-index-change`, clean-фильтр,
   `textconv` в `.gitattributes` и в `info/attributes` голого `origin.git`. Каждая
   команда пишет метку в файл; прогон доходит до конца, метки нет. Токен,
   спрятанный `textconv`, `i18n.logOutputEncoding` и `git replace`, останавливает
   прогон, ветки нет у владельца и в `origin`. Тесты идут для обычного прогона и
   `--accept-only`, для `MERGE_MODE=pr` и `local`. После `check-failed` настройки
   и хуки агента в песочнице на месте.
8. `template/.claude/scripts/runner.py` – копия корневого.

### Files

Edit:
- `.claude/scripts/runner.py` – пункты 1–6
- `template/.claude/scripts/runner.py` – копия
- `scripts/tests/test_runner.py` – пункт 7, режимы фальшивого агента

### Constraints

- Obvious bug or tech debt directly on the path: fix and document in "Changes along the way".
- Non-obvious or affects architecture: stop, describe options, wait for owner's choice.
- Runner не меняет и не удаляет настройки, хуки и ссылки клонов песочницы.
- Агент в песочнице работает с git как раньше: Runner не пишет в настройки клонов.
- Команды проверок (`run_checks`) не меняются: они вне задачи.

### Verification

- `python3 scripts/tests/test_runner.py` проходит.
- Новые тесты падают на коде до правки: метка команды появляется или ветка с
  токеном уходит.
- `cmp .claude/scripts/runner.py template/.claude/scripts/runner.py` молчит.
- `RUNNER_CHECK` из `.claude/workflow.conf` проходит.

### Changes along the way

- `/check-plan`: подтверждены 5 находок. В план добавлены проверка заголовка
  `encoding`, формат объектов, тест подмодуля и тест удаления временных каталогов.
- `git status` клона `work` идет с `--ignore-submodules=dirty`. Подмодуль с
  неучтенными файлами больше не дает «uncommitted changes are left»: без флага git
  запускает `git status` в подмодуле с его настройками.
- `git status` не читает настройки клона `work`: `core.autocrlf`, `core.filemode`,
  `core.excludesFile` агента. Расхождение дает «uncommitted changes are left», то
  есть остановку, а не пропуск. `info/exclude` и `index` Runner копирует.
- `blob()` читает файл через `cat-file blob`: `show` для пути-каталога выводит
  список файлов и код 0.
- `/code-review`: `rev-parse` в неполном клоне запускает ленивый fetch с
  `remote.<x>.uploadpack` агента. Runner читает ссылки песочницы через
  `ls-remote`, ставит `GIT_NO_LAZY_FETCH=1` (git 2.45+) и в `--accept-only` берет
  базу и `workflow.conf` из репозитория проверки. Тест – `test_sandbox_partial_clone`.
- `/code-review`: шаблон `git init` владельца может не иметь `info/`. Runner
  создает `info/` перед копией `info/exclude`.

## Находки

- Токен в файле в другой кодировке (UTF-16, base64) проверка не видит. Старая
  проверка `git log -p` тоже его не видела. отклонено: проверка ищет строку
  токена, а преобразованный токен не находит ни одна проверка по строке; решение
  за владельцем.
