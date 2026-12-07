# Режим накопления — план реализации

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Сохраняемый режим накопления, который сам ставит проценты бюджетам «бизнес/подушка/жизнь».

**Architecture:** Таблица `savings_plans` (одна строка на пользователя). Чистая функция `compute_shares` считает доли; `assign_plan_percents` записывает их в ролевые бюджеты внутри `budget_service.redistribute` (до пересчёта лимитов). Режим «Цель» обновляется ещё и при чтении статуса и превью распределения.

**Tech Stack:** FastAPI, async SQLAlchemy, Alembic, Postgres; React + TS + TanStack Query.

**Spec:** docs/superpowers/specs/2026-12-07-savings-plan-design.md

## Global Constraints

- Пресеты: `no_cushion` = (35, 45, 20), `has_cushion` = (40, 25, 35) — порядок (бизнес, подушка, жизнь).
- Цель с датой: доля подушки ⌈нужно/база×100⌉ в пределах 25…60, база 0 → 60; остальное 40:35.
- Цель без даты: подушка round(45 − 20p), бизнес round(35 + 5p), жизнь — остаток.
- Ни комментариев не удалять, ни реальных сумм пользователя в тестах/коде.
- UI сразу адаптивный (390 px).

## Review Focus

- Ролевой бюджет удалён → роль NULL → режим молча бездействует, не 500.
- Доход очищен при активном режиме → пересчёт не идёт, не падает.
- Накоплено больше цели / отрицательный баланс → доли корректны (100 в сумме).
- Дата цели в прошлом → месяцев = 1, подушка ≤ 60.
- Правка процента ролевого бюджета при активном режиме → 400; правка неролевого — как раньше.

---

### Task 1: Backend

**Files:** Create `backend/app/models/savings_plan.py`, `backend/app/schemas/savings_plan.py`, `backend/app/services/savings_plan_service.py`, `backend/app/api/routes/savings_plan.py`, `backend/alembic/versions/a3d5f7b9c1e2_add_savings_plans.py`, `backend/tests/test_savings_plan.py`. Modify `budget_service.py` (`_redistribute` → `redistribute`, вызывает `assign_plan_percents`; 400 на правку ролевого), `routes/settings.py` (вызов `redistribute`), `routes/budgets.py` и `routes/allocation.py` (обновление режима «Цель» при чтении), регистрация роутера, `models/__init__.py`.

**Interfaces — Produces:**
- `compute_shares(mode, *, goal_amount, goal_date, saved, base, today) -> tuple[int, int, int] | None`
- `assign_plan_percents(session, user_id) -> None` (caller пересчитывает лимиты и коммитит)
- `refresh_goal_plan(session, user_id) -> None` (коммитит, только в режиме goal)
- `GET /savings-plan` → `SavingsPlanRead {mode, business_budget_id, cushion_budget_id, life_budget_id, goal_amount, goal_date, shares: {business, cushion, life} | null, saved | null, monthly_to_cushion | null}`; `PUT /savings-plan` с `SavingsPlanUpdate` (все поля, mode обязателен).

- [ ] Тесты: юнит `compute_shares` (пресеты; без даты p=0 → 35/45/20, p=0.5 → 38/35/27, p≥1 → 40/25/35; с датой: остаток 12000, 4 месяца, база 10000 → подушка 30, бизнес 37, жизнь 33; нижняя граница 25, верхняя 60, база 0 → 60, дата в прошлом). API: PUT no_cushion → лимиты по долям; без дохода/ролей → 400; одинаковые роли → 400; goal без счёта подушки → 400; goal пересчитывается после перевода на счёт подушки при GET status; PATCH percent ролевого → 400; удаление ролевого бюджета → роль null, GET работает.
- [ ] Запустить — FAIL.
- [ ] Реализация.
- [ ] Полный прогон бэкенда — PASS.
- [ ] Commit.

### Task 2: Frontend

**Files:** Create `frontend/src/api/savingsPlan.ts`, `frontend/src/hooks/useSavingsPlan.ts`, `frontend/src/components/budget/SavingsPlanCard.tsx`. Modify `types/index.ts`, `pages/BudgetPage.tsx`, `components/budget/BudgetFormModal.tsx` (prop `managed`), `lib/i18n.ts` (ru/en).

- [ ] Карточка: 4 режима (сетка 2×2 на телефоне), три выбора ролей, для «Цели» сумма+дата, итог долей и прогресс цели; сохранение инвалидирует budgets/budget-status/allocation-preview.
- [ ] `tsc` + `vite build` PASS; Playwright-прогон на 390 px и десктопе.
- [ ] Commit.

### Task 3: Версия, документация, выкладка

- [ ] 1.9.0 в `frontend/package.json` и `backend/app/core/config.py`; DOCS.md; UPDATES.md.
- [ ] Commit, push, бэкап БД, деплой, проверка живого API.
