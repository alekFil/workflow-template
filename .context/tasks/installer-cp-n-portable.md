---
title: "install.sh: убрать cp -n"
status: in-progress
priority: 10
created: 2026-11-27
---

# install.sh: убрать cp -n

`scripts/install.sh` копирует `docs/` командой `cp -Rn`. Новый GNU coreutils печатает
`cp: warning: behavior of -n is non-portable and may change in future`. Будущая
версия может изменить поведение `-n`, и установщик перезапишет `docs/` владельца.

Нужно: копировать `docs/` без `-n` с явной проверкой существования файла. Поведение
на GNU и BSD одинаковое.

## Plan

### Context

`scripts/install.sh` ставит шаблон в репозиторий владельца. Файлы процесса он заменяет,
а существующие файлы в `docs/` сохраняет. Сохранение держится на `cp -Rn`.
Depends on: –

### What to implement

1. В `scripts/install.sh` замени `cp -Rn` циклом по файлам `template/docs/`. Цикл
   пропускает путь, который уже есть в `docs/`. Битая символическая ссылка тоже
   считается существующим путем. Для остальных файлов цикл создает каталог и
   копирует файл через `cp` без `-n`.
2. В `scripts/install.sh` добавь `-type f` в поиск `.md` для плейсхолдеров. Без него
   `sed` получает битую ссылку `docs/product.md`, и установщик может прерваться.
3. Добавь тест `scripts/tests/install-docs.sh`. Первый аргумент теста – путь к
   установщику, по умолчанию `scripts/install.sh`. Тест запускает установщик с
   `WT_SOURCE` во временных репозиториях и проверяет `docs/`.
   - Тест отключает терминал через `setsid` из perl и передает ответы через канал.
     Иначе установщик читает ответы из `/dev/tty`.
   - Подставной `cp` в `PATH` отклоняет `--no-clobber` и `n` в любой группе коротких
     ключей. Он печатает метку `FORBIDDEN_CP`. Остальные вызовы получает настоящий
     `cp`.

### Files

Create:

- `scripts/tests/install-docs.sh`

Edit:

- `scripts/install.sh` – блок копирования `docs/` и поиск `.md` для плейсхолдеров
- `.context/tasks/installer-cp-n-portable.md` – изменения по ходу работы

### Constraints

- Не используй `cp -n`, `cp --update` и другие ключи, которых нет в POSIX.
- Код работает в bash 3.2: это версия в macOS.
- Не меняй копирование файлов процесса и вопросы установщика.

### Verification

- `bash -n scripts/install.sh && bash -n scripts/tests/install-docs.sh` завершается
  с кодом 0.
- `bash scripts/tests/install-docs.sh` завершается с кодом 0. Тест проверяет случаи:
  пустой репозиторий получает все файлы `template/docs/`; существующий
  `docs/product.md` не меняется, а недостающий `docs/decisions/README.md` появляется;
  посторонний файл в `docs/` не меняется; битая ссылка `docs/product.md` остается
  ссылкой. В каждом случае установщик завершается с кодом 0 и печатает `Done!`.
- `git show origin/main:scripts/install.sh > "$TMP/old.sh"`, затем
  `bash scripts/tests/install-docs.sh "$TMP/old.sh"`: код не 0, в выводе есть
  `FORBIDDEN_CP`.
- Прогон на macOS с BSD `cp` выполняет владелец.

### Changes along the way

- Поиск `.md` для плейсхолдеров отбрасывает битые ссылки проверкой `[ -f ]`, а не
  ключом `-type f`. С `-type f` установщик не заполнял плейсхолдеры в `CLAUDE.md`,
  если это символическая ссылка. Тест проверяет этот случай.
