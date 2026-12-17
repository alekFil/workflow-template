---
title: "Отчет /go под Runner не противоречит итогу Runner"
status: next
priority: 3
created: 2026-12-17
milestone: factory-project
---

# Отчет /go под Runner не противоречит итогу Runner

На задаче `runtime-setup-uv-hint` 2026-12-17 агент под Runner написал в отчете
«Pull request не создан». Runner в это время отправил ветку и открыл pull request #10.
В клоне `origin` – локальный bare-репозиторий, хостинг определяется как `other`.
Агент также запустил `watch-merge` внутри клона, и этот шаг не дал пользы.

Нужно: `/go` знает, что работает под Runner, и не пишет в отчете о pull request и
слиянии. Отправку ветки, pull request и слияние описывает JSON Runner.

Вне задачи: логика отправки и pull request в Runner.
