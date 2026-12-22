---
title: "Проверить установку через curl из SETUP.md"
status: next
priority: 35
created: 2026-11-26
milestone: template-base
---

# Проверить установку через curl из SETUP.md

Тесты `scripts/tests/install-docs.sh` и `scripts/tests/install-update.sh` проверяют
установку для трех профилей, обновление и удаление из локального клона. Не проверены
команды `SETUP.md`, которые скачивают `install.sh` и `uninstall.sh` через curl из
`main`.

Нужно: проверить эти команды в пустом репозитории. Расхождения исправить.
