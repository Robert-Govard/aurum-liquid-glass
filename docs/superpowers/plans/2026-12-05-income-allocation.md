# Распределение дохода — план реализации

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Страница «Распределение»: вводишь сумму, получаешь раскладку по счетам-конвертам по набору правил («до плана месяца» или «проценты») и одной кнопкой превращаешь её в переводы и взносы в цели.

**Architecture:**
- Две новые таблицы (`allocation_profiles`, `allocation_rules`) и сервис `allocation_service.py`. Сервис отвечает за CRUD наборов, расчёт раскладки и применение.
- Применение создаёт обычные TRANSFER-транзакции и GoalContribution в одной транзакции БД.
- Фронтенд — новая страница по образцу `BudgetPage`/`GoalsPage`.

**Tech Stack:** FastAPI, SQLAlchemy 2 async, Alembic, Pydantic v2, pytest + httpx (тесты на реальном Postgres `aurum_test`), React 19, TypeScript, TanStack Query, Tailwind 4, lucide-react.

**Spec:** `docs/superpowers/specs/2026-12-05-income-allocation-design.md`

## Global Constraints

- Никаких личных сумм, названий счетов или правил пользователя в коде, тестах и сидерах. Данные пользователя вносятся только в БД после деплоя.
- Существующие комментарии не удалять, можно только актуализировать.
- Интерфейс сразу адаптирован под мобильную ширину (`<lg`).
- Все запросы к таблицам пользователя идут через `scoped`/`get_owned_or_404` (`app/services/scoped.py`).
- Enum-колонки: `Enum(..., native_enum=False, length=…)`, как в `models/recurring.py`. В API значения в нижнем регистре: `plan_fill`, `percent`.
- Деньги: `Numeric(14,2)` / `Decimal`. Проценты: `Numeric(5,2)`.
- Версия приложения: `frontend/package.json` 1.2.1 → 1.3.0. Запись в `UPDATES.md` (создать файл) с датой 2026-12-05.
- В сообщении коммита никаких упоминаний модели или сессии.
- Ограничений тарифа Free нет: роуты на `get_current_user`.

## Review Focus

- «Уже внесено» должно вычитать исходящие переводы с конверта, иначе после перекладки между конвертами план врёт. Тест: `test_plan_fill_counts_net_transfers` (Task 2).
- Архивированный или чужой счёт в правилах или в `apply` → 404, а не тихая запись. Тест: `test_apply_rejects_foreign_account` (Task 3).
- Удаление счёта или цели, на которые ссылается правило, не ломает чтение наборов: правило исчезает (CASCADE), а `goal_id` обнуляется (SET NULL). Тест: `test_deleting_goal_unlinks_rule` (Task 1).
- Перевод самому себе (источник = конверт) → 400. Тест: `test_apply_rejects_source_in_lines` (Task 3).
- Сумма ≤ 0 в `preview` → 422. Тест: `test_preview_rejects_non_positive_amount` (Task 2).

---

### Task 1: Модель, миграция, схемы и CRUD наборов

**Files:**
- Create: `backend/app/models/allocation.py`
- Modify: `backend/app/models/enums.py` (добавить `AllocationKind`), `backend/app/models/__init__.py`
- Create: `backend/alembic/versions/c7a1d5e93f20_add_allocation_profiles.py` (down_revision `b2f6c3d8e451`)
- Create: `backend/app/schemas/allocation.py`, `backend/app/services/allocation_service.py`, `backend/app/api/routes/allocation.py`
- Modify: `backend/app/main.py` (подключить роутер), `backend/app/api/routes/__init__.py`, если там есть список роутеров
- Test: `backend/tests/test_allocation.py`

**Interfaces:**
- Produces:
  - `AllocationKind(str, Enum)`: `PLAN_FILL="plan_fill"`, `PERCENT="percent"`.
  - Модели `AllocationProfile` (поле `rules` — relationship, порядок по `sort_order`, `cascade="all, delete-orphan"`) и `AllocationRule`.
  - Схемы:
    - `AllocationRuleInput{account_id:int, goal_id:int|None=None, amount:Decimal|None=None, percent:Decimal|None=None}`;
    - `AllocationProfileInput{name:str(1..100), kind:AllocationKind, remainder_account_id:int|None=None, rules:list[AllocationRuleInput]}`;
    - `AllocationRuleRead` (+ `id`, `sort_order`, `account_name`, `goal_name|None`);
    - `AllocationProfileRead{id, name, kind, remainder_account_id, sort_order, rules}`.
  - Роуты `GET/POST /allocation/profiles`, `PUT/DELETE /allocation/profiles/{id}`. `sort_order` правил = индекс в массиве `rules`.

- [ ] **Step 1: Write the failing tests** в `tests/test_allocation.py`:
  - `test_create_and_list_plan_fill_profile`: два счёта, POST набора `plan_fill` с amount 100 и 50 → 201. GET возвращает правила в порядке ввода, с `account_name`.
  - `test_plan_fill_rule_requires_amount`: правило без amount → 400.
  - `test_percent_total_cannot_exceed_100`: 60 + 50 → 400. 60 + 40 → 201.
  - `test_duplicate_account_in_profile_rejected` → 400.
  - `test_put_replaces_rules`: PUT с одним правилом → GET показывает одно.
  - `test_user_cannot_see_or_use_others_profile`: второй пользователь (`register_user`) получает 404 на PUT и DELETE, а его GET пустой. Чужой account_id в правилах → 404.
  - `test_deleting_goal_unlinks_rule`: правило с goal_id, удаляем цель → GET отдаёт правило с `goal_id is None`.
- [ ] **Step 2: Run** `docker compose exec backend pytest tests/test_allocation.py -v` → FAIL (404 на `/allocation/profiles`).
- [ ] **Step 3: Implement** модели, миграцию (две таблицы, индексы на `user_id` и `profile_id`, FK как в спеке), схемы, сервис (`list_profiles`, `create_profile`, `replace_profile`, `delete_profile`) с валидацией из спеки, роуты.
- [ ] **Step 4: Run** те же тесты → PASS, затем весь `pytest -q` → без новых падений.
- [ ] **Step 5: Commit** `Распределение: модель и CRUD наборов правил`

### Task 2: Расчёт раскладки (`POST /allocation/preview`)

**Files:** Modify `allocation_service.py`, `schemas/allocation.py`, `routes/allocation.py`. Test: `tests/test_allocation.py`.

**Interfaces:**
- Consumes: модели из Task 1.
- Produces:
  - `AllocationPreviewRequest{profile_id:int, amount:Decimal(gt=0), year:int|None, month:int|None}`. Если месяц не задан, берётся текущий.
  - `AllocationPreviewLine{account_id, account_name, goal_id, planned:Decimal|None, percent:Decimal|None, already:Decimal, suggested:Decimal}`.
  - `AllocationPreviewResponse{profile_id, kind, amount, lines, remainder_account_id, remainder:Decimal, unallocated:Decimal}`.
  - `async def preview_allocation(session, payload, user_id) -> AllocationPreviewResponse`.

Алгоритм:
- `already(account)` = Σ TRANSFER, где `transfer_account_id=account`, минус Σ TRANSFER, где `account_id=account`, по датам месяца, только пользователь.
- `plan_fill`:
  - по правилам в порядке `sort_order`: `need=max(0, planned-already)`, `give=min(need, left)`;
  - остаток `left` идёт на `remainder_account_id`, если он задан (`remainder=left`), иначе в `unallocated=left`.
- `percent`:
  - `give=floor(amount*percent/100)` до рубля (`Decimal.quantize(Decimal("1"), ROUND_FLOOR)`);
  - `left=amount-Σgive` уходит на счёт для остатка или в `unallocated`.
- Если счёт для остатка совпадает со счётом одного из правил, `remainder` прибавляется к `suggested` этой строки, а `remainder=0`. Тогда во фронте одна строка на счёт.

- [ ] **Step 1: Write the failing tests:**
  - `test_plan_fill_fills_in_priority_order`: планы 300/200/100, amount 400 → suggested 300/100/0, unallocated 0.
  - `test_plan_fill_counts_net_transfers`: перевод 250 на A и перевод 100 с A на B в этом месяце → already A=150, B=100. План A=300, amount 1000 → suggested A 150.
  - `test_plan_fill_surplus_goes_to_remainder_account`: планы 100, amount 150, счёт для остатка = A (A в правилах) → suggested A 150, remainder 0. Без счёта для остатка → unallocated 50.
  - `test_percent_split_floors_and_remainder`: 65/23/12, amount 1001 → 650/230/120, без счёта для остатка unallocated 1.
  - `test_preview_rejects_non_positive_amount` → 422.
  - `test_preview_other_users_profile_404`.
- [ ] **Step 2: Run** → FAIL. **Step 3: Implement.** **Step 4: Run** → PASS.
- [ ] **Step 5: Commit** `Распределение: расчёт раскладки по наборам правил`

### Task 3: Применение (`POST /allocation/apply`)

**Files:** те же, что в Task 2.

**Interfaces:**
- Produces:
  - `AllocationApplyLine{account_id:int, amount:Decimal(ge=0), goal_id:int|None=None}`.
  - `AllocationApplyRequest{source_account_id:int, date:date, note:str|None(max 200), lines:list[AllocationApplyLine](min 1)}`.
  - `AllocationApplyResult{transfers_created:int, contributions_created:int}`.
  - `async def apply_allocation(session, payload, user_id) -> AllocationApplyResult`.
- Перевод: `Transaction(type=TRANSFER, account_id=source, transfer_account_id=line.account_id, amount, description="Распределение: <имя счёта>" или note, date)`.
- Взнос: `GoalContribution(goal_id, amount, date, note="Распределение")`.
- Строки с amount 0 пропускаются. Всё одним `commit`.

- [ ] **Step 1: Write the failing tests:**
  - `test_apply_creates_transfers_and_goal_contribution`: две строки (одна с goal) и одна нулевая → result 2/1. Балансы счетов (`GET /accounts`) изменились. `current_amount` цели вырос.
  - `test_apply_rejects_source_in_lines` → 400, транзакций нет.
  - `test_apply_rejects_foreign_account` → 404, ничего не создано.
  - `test_apply_all_zero_lines_rejected` → 400.
- [ ] **Step 2–4:** FAIL → implement → PASS (и весь набор тестов).
- [ ] **Step 5: Commit** `Распределение: применение раскладки переводами и взносами в цели`

### Task 4: Наборы в бэкапе

**Files:** Modify `backend/app/schemas/backup.py`, `backend/app/services/backup_service.py`. Test: `backend/tests/test_backup.py`.

- `AllocationProfileBackup` и `AllocationRuleBackup` добавляются в `BackupPayload` полями с `default=[]`, чтобы старые бэкапы импортировались. Комментарий в стиле соседних полей.
- Экспорт идёт по `user_id`. В restore:
  - удаление профилей (правила уходят каскадом) до удаления счетов;
  - вставка после счетов и целей;
  - проверка ссылок в `_validate_references`;
  - `_reset_sequence` для обеих таблиц.
- [ ] **Step 1:** тест `test_backup_roundtrip_keeps_allocation_profiles`: создать набор, экспорт, удалить набор, импорт → набор с правилами на месте. Плюс `test_old_backup_without_allocation_imports`.
- [ ] **Step 2–4:** FAIL → implement → PASS (весь набор тестов).
- [ ] **Step 5: Commit** `Распределение: наборы правил входят в бэкап`

### Task 5: Фронтенд-страница «Распределение»

**Files:**
- Create:
  - `frontend/src/api/allocation.ts`;
  - `frontend/src/pages/AllocationPage.tsx`;
  - `frontend/src/components/allocation/AllocationLines.tsx` (строки с полосками и полями);
  - `frontend/src/components/allocation/AllocationProfileModal.tsx` (редактор набора).
- Modify:
  - `frontend/src/types/index.ts` (типы из Interfaces Task 1–3);
  - `frontend/src/App.tsx` (роут `/allocate`);
  - `frontend/src/lib/navigation.ts` (пункт `nav.allocation` после `nav.budget`, иконка `Split`);
  - `frontend/src/lib/i18n.ts` (ключи `nav.allocation` и `allocation.*` на ru и en);
  - `frontend/package.json` (версия 1.3.0).

Поведение:
- Сумма, сегменты наборов, `Select` счёта-источника (по умолчанию первый неархивный CHECKING).
- Preview запрашивается при изменении суммы или набора (debounce ~300 мс).
- Строки:
  - имя счёта;
  - для `plan_fill` полоска `already/planned` (заливка ограничена 100%), для `percent` — `%`;
  - `Input` «сколько положить», заполненный `suggested`, редактируемый.
- Итог: «Распределено X из Y, осталось Z».
- Кнопка «Распределить» вызывает `apply` с текущими значениями полей (`goal_id` из строки). После успеха инвалидирует запросы `accounts`, `goals`, `transactions`, `allocation`, очищает сумму и показывает сообщение.
- «Правила»: модалка создания и редактирования (имя, вид, строки: счёт, план или %, цель, ↑↓, удалить; счёт для остатка) и удаление набора.
- Пустое состояние: «Создайте первый набор правил».
- Мобильная вёрстка: строки в одну колонку, поле суммы на всю ширину, кнопки во всю ширину.

- [ ] **Step 1:** `cd frontend && npm ci && npm run build` → PASS (tsc + vite).
- [ ] **Step 2:** проверка вживую на локальном стеке или после деплоя: создать набор, preview, apply; мобильная ширина 390px.
- [ ] **Step 3: Commit** `Распределение: страница с расчётом и редактором правил`

### Task 6: UPDATES.md, деплой, данные пользователя

- [ ] **Step 1:** создать `UPDATES.md` с записью `## 1.3.0 — 2026-12-05` (что добавлено, без личных сумм). Commit: `Добавить UPDATES.md: распределение дохода (1.3.0)`.
- [ ] **Step 2:** `git push origin main`.
- [ ] **Step 3: Деплой на сервере `/opt/aurum`:**
  - `pg_dump` в `/root/aurum-backup-before-allocation-*.sql.gz`;
  - `git pull`;
  - `docker compose up -d --build`;
  - миграции применяются при старте; проверить `alembic current` = `c7a1d5e93f20`.
- [ ] **Step 4:** `docker compose exec backend pytest -q` → всё зелёное.
- [ ] **Step 5: Заполнить наборы правил пользователя** только в БД, через API. Конкретные суммы и счета берутся из разговора с пользователем и в репозиторий не попадают. Проверить preview на реальной сумме.
