---
title: "Сократить run-script, rehearsal и roadmap"
status: next
priority: 5
created: 2027-01-01
depends: instructions-audit-rest
---

# Сократить run-script, rehearsal и roadmap

Аудит 2027-01-01, находка 30: `run-script` (1 710 слов), `rehearsal` (1 380) и
`roadmap` (1 260) повторяют skeleton, правила и друг друга; вместе около 1 800 слов
можно убрать. Отдельно решить, нужен ли `/next`: его работу делает `/architect` без
аргумента и `workflow.sh roadmap`. Правка идет в оба слоя.

Также – находки 19–21 карточки `instructions-audit-leftovers`: определение
готовой карточки в 3 скиллах, повторы `run-script` и `rehearsal`, `/architect`,
`/record`, `/summary`.

## Simplicity

1. **Case** – аудит 2027-01-01 по просьбе владельца: 3 скилла повторяют skeleton и
   правила, около 1 800 лишних слов.
2. **Minimum** – заменить повторы skeleton и правил ссылкой на них.
3. **Cost** – правки текста в существующих файлах; новых команд и ключей нет.
4. **Cheaper** – нет: длину текста меняет только правка текста.
5. **Known limit** – поведение модели не меняется; проверка – чтение diff владельцем.
6. **Cause** – скиллы пересказывали skeleton и правила вместо ссылки.
