---
title: "install.sh: не удалять docs/ владельца"
status: in-progress
priority: 1
created: 2026-12-16
---

# install.sh: не удалять docs/ владельца

Установщик обещает сохранить `docs/product.md` и `docs/decisions/`, но в двух профилях
удаляет файлы владельца:

- `contribution` выполняет `rm -rf docs` и удаляет весь каталог `docs/`;
- `own-oss` выполняет `rm -rf docs/decisions` и удаляет все ADR владельца.

Ошибка воспроизведена 2026-12-16 в тестовых репозиториях для обоих профилей. Установка
завершается с кодом 0 и не сообщает об удалении.

Нужно:

- Установщик не удаляет файлы, которые были в репозитории до установки. Если профиль
  не использует `docs/` или `docs/decisions/`, установщик не копирует туда файлы
  шаблона.
- `scripts/tests/install-docs.sh` проверяет профили `contribution` и `own-oss` с
  файлами владельца в `docs/`.

## Plan

### Context

`scripts/install.sh` сначала копирует `template/docs/` без перезаписи, а затем удаляет
лишнее для профиля командой `rm -rf`. Удаление не отличает файлы шаблона от файлов
владельца.
Depends on: –

### What to implement

1. В `scripts/install.sh` выбирай файлы `docs/` по профилю во время копирования:
   `contribution` не копирует ничего из `template/docs/`, `own-oss` не копирует
   `template/docs/decisions/`, `project` копирует все. Удали `rm -rf docs/decisions` и
   `rm -rf docs`.
2. В `scripts/install.sh` перепиши `sed_inplace` без файла `.bak` рядом с документом.
   Сейчас `sed -i.bak` и `rm -f "$f.bak"` уничтожают файл владельца `<имя>.md.bak`.
   Результат `sed` пиши во временный файл в `$TMPDIR_WT`, затем записывай в документ
   через `cat`: права файла и символическая ссылка сохраняются.
3. Подставляй плейсхолдеры только в `.md`, которые скопировал установщик. Сейчас
   поиск берет все `.md` репозитория и переписывает документы владельца с текстом
   `{PROJECT_NAME}`. Это нарушает принцип из `docs/product.md`: «Установка не трогает
   чужие файлы».
4. В предупреждении установщика замени «docs/product.md, docs/decisions/» на файлы в
   `docs/`: сохраняется весь каталог.
5. В `scripts/tests/install-docs.sh` добавь случаи для `own-oss` и `contribution`: с
   файлами владельца в `docs/` и в пустом репозитории. Добавь случай с файлами
   `CLAUDE.md.bak`, `docs/product.md.bak` и с документом владельца, в котором есть
   `{PROJECT_NAME}`. Тест собирает ошибки всех случаев и завершается с кодом 1 в
   конце, а не на первой ошибке.

### Files

Edit:

- `scripts/install.sh` – копирование `docs/`, `sed_inplace`, настройки профилей,
  предупреждение
- `scripts/tests/install-docs.sh` – новые случаи
- `.context/tasks/installer-docs-data-loss.md` – изменения по ходу работы

### Constraints

- Не добавляй в установщик удаление файлов в репозитории владельца.
- Не меняй вопросы установщика и значения в `.claude/workflow.conf`.
- Код работает в bash 3.2 и с BSD-утилитами: это версии в macOS.

### Verification

- `bash -n scripts/install.sh && bash -n scripts/tests/install-docs.sh` завершается с
  кодом 0.
- `bash scripts/tests/install-docs.sh` завершается с кодом 0. Для `own-oss` и
  `contribution` тест проверяет: файлы владельца `docs/product.md`,
  `docs/decisions/<ADR>.md` и посторонний файл не изменились; в `contribution` в `docs/`
  не появились файлы шаблона; в `own-oss` не появился `docs/decisions/README.md`. В
  пустом репозитории `contribution` не создает `docs/`, а `own-oss` создает
  `docs/product.md` и не создает `docs/decisions/`. Файлы `.bak` и документ владельца с
  `{PROJECT_NAME}` не изменились.
- Тест со старым установщиком из `origin/main` (путь – первый аргумент) завершается с
  кодом не 0 и печатает `FAIL` отдельно для `own-oss`, `contribution` и случая с
  файлами `.bak` и `{PROJECT_NAME}`.
- Прогон на macOS выполняет владелец.

### Changes along the way

- –
