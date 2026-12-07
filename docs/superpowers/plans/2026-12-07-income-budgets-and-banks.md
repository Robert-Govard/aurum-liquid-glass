# Бюджеты от дохода и счета по банкам — план реализации

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Aurum 1.7.0: доход в месяц в настройках, бюджеты в процентах от него, правила распределения с суммой из бюджета, поле «Банк» у счёта и группировка счетов по банкам.

**Architecture:** Хранимый `budgets.monthly_limit` остаётся главным числом: сервер пересчитывает его из `percent × monthly_income`, поэтому статус бюджетов и подсказки не меняются. Правило распределения с `amount_from_budget` берёт план из бюджета своего счёта в момент предпросмотра. Банк — свободная строка у счёта, а группировка делается на фронтенде.

**Tech Stack:** FastAPI + SQLAlchemy async + Alembic + Postgres, pytest (интеграционные тесты через `client`); React + TypeScript + TanStack Query, i18n в `frontend/src/lib/i18n.ts`.

**Spec:** `docs/superpowers/specs/2026-12-07-income-budgets-and-banks-design.md`

## Global Constraints

- Версия 1.7.0: `frontend/package.json` и `backend/app/core/config.py: APP_VERSION`.
- В коде, тестах, миграциях и коммитах нет реальных сумм пользователя. Данные пользователя ставятся SQL-ом на сервере после деплоя (Task 8).
- Существующие комментарии не удаляем, только уточняем (CLAUDE.md).
- Любой новый интерфейс сразу адаптируется под мобильную ширину (≤ 390 px).
- Тексты интерфейса на ru и en (оба словаря в `i18n.ts`).
- В сообщениях коммитов нет упоминаний модели или сессии.
- Если дохода нет, всё работает как в 1.6.1: бюджеты в рублях.
- Новые поля резервной копии имеют значения по умолчанию, чтобы старые бэкапы восстанавливались.

## Review Focus

1. **Доход очищен (null) при процентных бюджетах.** Лимиты сохраняют последние значения, `percent` остаётся. Страница показывает рубли без деления на ноль. Тест — в Task 2.
2. **Округление.** 33,33% от 10 000 = 3 333,00 (ROUND_HALF_UP до копеек). `planned_total` — это сумма сохранённых лимитов, а не доход × сумма процентов. Тест — в Task 2.
3. **Изоляция пользователей.** Смена дохода у одного пользователя не трогает бюджеты другого. Тест — в Task 2.
4. **Два бюджета привязаны к одному счёту.** Правило с `amount_from_budget` берёт бюджет с наименьшим id. Если бюджета нет или его удалили, берётся `rule.amount`, а если и его нет, то 0. Предпросмотр при этом не падает. Тесты — в Task 3.
5. **Банк с пробелами или в другом регистре.** Сервер обрезает пробелы, пустая строка становится null (тест в Task 4). Фронтенд группирует без учёта регистра и показывает написание первого счёта (Task 7).

---

### Task 1: Миграция, модели, резервная копия

**Files:**
- Create: `backend/alembic/versions/e1a7c3f5b902_add_income_budget_percent_and_bank.py` (revision `e1a7c3f5b902`, down_revision `c6e9f2a4b738`)
- Modify: `backend/app/models/settings.py`, `backend/app/models/budget.py`, `backend/app/models/allocation.py`, `backend/app/models/account.py`, `backend/app/schemas/backup.py`
- Test: `backend/tests/test_backup.py`

**Interfaces:**
- Produces (колонки ORM):
  - `AppSettings.monthly_income: Decimal | None` (Numeric(14,2));
  - `Budget.percent: Decimal | None` (Numeric(5,2));
  - `AllocationRule.amount_from_budget: bool` (NOT NULL, server_default false);
  - `Account.bank: str | None` (String(60)).
- В бэкап-схемах те же поля со значениями по умолчанию `None` / `False`.

- [ ] **Step 1: Тест `test_backup_roundtrip_keeps_income_percent_bank`.** Через API создать счёт, отключить ему `include_in_total`, задать `bank` и выставить `monthly_income`. Создать бюджет с `percent` и PLAN_FILL-профиль с правилом `amount_from_budget=true`. Сделать export → import. Проверить, что `GET /settings`, `/budgets`, `/accounts`, `/allocation/profiles` возвращают те же `monthly_income`, `percent`, `bank`, `amount_from_budget`. Тест опирается на API из Tasks 2–4: напиши его сейчас и запусти после Task 4.
- [ ] **Step 2: Миграция и поля моделей.** В миграции `add_column` ×4 и `downgrade` с `drop_column`. У каждого поля комментарий, зачем оно нужно.
- [ ] **Step 3: Поля в бэкап-схемах:**
  - `AccountBackup.bank: str | None = None`;
  - `BudgetBackup.percent: Decimal | None = None`;
  - `AllocationRuleBackup.amount_from_budget: bool = False`;
  - `AppSettingsBackup.monthly_income: Decimal | None = None`.

  Проверь, как `backup_service` восстанавливает AppSettings. Если поля там перечислены явно, добавь `monthly_income`.
- [ ] **Step 4: Проверка.** `alembic upgrade head`, затем `alembic downgrade -1`, затем снова `upgrade head` — всё проходит без ошибок. `pytest tests/test_backup.py -q` — PASS, кроме нового теста.

### Task 2: Доход и процентные бюджеты (backend)

**Files:**
- Modify: `backend/app/schemas/settings.py`, `backend/app/schemas/budget.py`, `backend/app/services/budget_service.py`, `backend/app/api/routes/settings.py`, `backend/app/api/routes/budgets.py`
- Test: `backend/tests/test_budgets.py`, `backend/tests/test_settings.py`

**Interfaces:**
- Consumes: колонки из Task 1.
- Produces:
  - `AppSettingsRead.monthly_income: Decimal | None`;
  - `AppSettingsUpdate.monthly_income: Decimal | None = Field(None, gt=0, max_digits=14, decimal_places=2)` (null очищает);
  - `BudgetCreate`: `monthly_limit: Decimal | None = Field(None, gt=0)`, `percent: Decimal | None = Field(None, gt=0, le=100, max_digits=5, decimal_places=2)`;
  - `BudgetUpdate`: те же два поля, оба необязательные. `percent` из `model_fields_set` со значением null переводит бюджет в фиксированный, и тогда нужен `monthly_limit`;
  - `BudgetRead.percent`, `BudgetStatus.percent_of_income: Decimal | None` (имя `percent` в статусе уже занято под «% потрачено»);
  - `BudgetStatusResponse.monthly_income: Decimal | None`, `BudgetStatusResponse.planned_total: Decimal` (сумма `monthly_limit` всех бюджетов);
  - `budget_service.limit_from_percent(income: Decimal, percent: Decimal) -> Decimal` (quantize 0.01, ROUND_HALF_UP);
  - `budget_service.recalc_percent_budgets(session, user_id: int, income: Decimal) -> None`.

- [ ] **Step 1: Тесты.** Доход ставится через `PATCH /settings`.
  - `test_percent_budget_limit_follows_income`: доход 10000, POST с percent 25 → `monthly_limit` 2500.00. PATCH доход 30000 → `GET /budgets` даёт 7500.00.
  - `test_percent_budget_requires_income`: дохода нет, POST с percent → 400.
  - `test_budget_requires_limit_or_percent`: POST без обоих полей → 400 или 422.
  - `test_budget_percent_over_100_rejected`: percent 100.01 → 422.
  - `test_percent_rounding`: доход 10000, percent 33.33 → 3333.00. Доход 10001, percent 50 → 5000.50.
  - `test_switch_percent_budget_to_fixed`: PATCH `{"percent": null, "monthly_limit": "500.00"}` → percent null, лимит 500. Потом смена дохода лимит не меняет.
  - `test_clearing_income_keeps_last_limits`: доход 10000, percent 10 → 1000. PATCH доход null → лимит 2000, percent 10. `GET /budgets/status` → 200, `monthly_income` null.
  - `test_status_reports_income_and_planned_total`: два бюджета (процентный и фиксированный 1000) → `planned_total` = сумма лимитов, `monthly_income` = доход, `percent_of_income` у процентного.
  - `test_income_change_does_not_touch_other_users`: второй пользователь (`register_user` + `auth_headers`) с процентным бюджетом. Смена дохода первым не меняет лимит второго.
- [ ] **Step 2: Запусти тесты.** `pytest tests/test_budgets.py -q` → новые тесты FAIL.
- [ ] **Step 3: Реализация.**
  - `create_budget` / `update_budget`: если пришёл percent, лимит = `limit_from_percent(settings.monthly_income, percent)`. Без дохода — `HTTPException(400, "Set monthly income first")`. Без percent обязателен `monthly_limit`, иначе 400.
  - Маршрут `PATCH /settings`: если `monthly_income` пришёл и не null, после присвоения вызвать `recalc_percent_budgets`. Коммит общий, один.
  - `get_budget_status` заполняет новые поля ответа.
  - Маршрут `_to_read` отдаёт percent.
- [ ] **Step 4: Запусти тесты.** `pytest tests/test_budgets.py tests/test_settings.py -q` → PASS.
- [ ] **Step 5: Коммит.** `git commit -m "Бюджеты: доход в месяц и лимит в процентах от него"`

### Task 3: Правило распределения «сумма из бюджета» (backend)

**Files:**
- Modify: `backend/app/schemas/allocation.py`, `backend/app/services/allocation_service.py`
- Test: `backend/tests/test_allocation.py`

**Interfaces:**
- Consumes: `Budget.account_id`, `Budget.monthly_limit`.
- Produces:
  - `AllocationRuleInput.amount_from_budget: bool = False`, `AllocationRuleRead.amount_from_budget: bool`;
  - `AllocationPreviewLine.planned_from_budget: bool`;
  - `allocation_service._budget_plans(session, user_id: int) -> dict[int, Decimal]`: счёт → лимит бюджета с наименьшим id.

- [ ] **Step 1: Тесты.**
  - `test_plan_fill_rule_takes_amount_from_budget`: бюджет на счёт A с лимитом 600 и правило A с `amount_from_budget=true` без amount. Предпросмотр 1000 → `planned` 600, `suggested` 600, `planned_from_budget` true.
  - `test_budget_plan_follows_income`: бюджет percent 50, доход 1000. В предпросмотре planned 500. После смены дохода на 2000 → 1000.
  - `test_budget_rule_falls_back_to_amount`: бюджета на счёт нет, у правила amount 300 → planned 300, `planned_from_budget` false.
  - `test_budget_rule_without_budget_or_amount_gets_nothing`: suggested 0, остаток уходит дальше, ответ 200.
  - `test_budget_rule_two_budgets_same_account_uses_lowest_id`.
  - `test_plan_fill_rule_without_amount_still_rejected_unless_from_budget`: без amount и без флага → 400, как раньше.
- [ ] **Step 2: Запусти тесты.** `pytest tests/test_allocation.py -q` → новые тесты FAIL.
- [ ] **Step 3: Реализация.**
  - `_validate`: в PLAN_FILL `amount` обязателен, только если `amount_from_budget` false.
  - `_build_rules` переносит флаг. Для PERCENT флаг всегда false.
  - `preview_allocation`: эффективный план = бюджет счёта, если флаг стоит и бюджет найден, иначе `rule.amount or 0`. В `planned` отдаётся эффективный план.
  - `to_read` отдаёт флаг.
- [ ] **Step 4: Запусти тесты.** `pytest tests/test_allocation.py tests/test_backup.py -q` → PASS.
- [ ] **Step 5: Коммит.** `git commit -m "Распределение: план конверта из его бюджета"`

### Task 4: Поле «Банк» у счёта (backend)

**Files:**
- Modify: `backend/app/schemas/account.py`, `backend/app/services/account_service.py` (только если поля там копируются явно)
- Test: `backend/tests/test_accounts.py`

**Interfaces:**
- Produces: `AccountBase.bank: str | None = Field(None, max_length=60)` и `AccountUpdate.bank`. Валидатор обрезает пробелы, `""` превращает в None. Поле есть в `AccountRead` и `AccountWithBalance`.

- [ ] **Step 1: Тесты.**
  - `test_account_bank_is_trimmed_and_optional`: POST с bank `"  Альфа-Банк "` → `"Альфа-Банк"`. POST без bank → null.
  - `test_account_bank_blank_becomes_null`: PATCH с `""` → null. PATCH с null → null.
  - `test_account_bank_max_length`: 61 символ → 422.
- [ ] **Step 2: Реализация.** После неё `pytest tests/test_accounts.py tests/test_backup.py -q` → PASS, включая тест из Task 1.
- [ ] **Step 3: Полный прогон.** `pytest -q` → всё PASS.
- [ ] **Step 4: Коммит.** `git commit -m "Счета: поле «Банк»"`

### Task 5: Страница «Бюджеты» — доход и проценты (frontend)

**Files:**
- Create: `frontend/src/components/budget/IncomeSummaryCard.tsx`
- Modify: `frontend/src/types/index.ts`, `frontend/src/pages/BudgetPage.tsx`, `frontend/src/components/budget/BudgetFormModal.tsx`, `frontend/src/components/budget/BudgetList.tsx`, `frontend/src/hooks/useSettings.ts` (после сохранения дохода инвалидировать `budgets` и `budgets/status`), `frontend/src/lib/i18n.ts`

**Interfaces:**
- Consumes: API из Task 2.
- Produces:
  - типы: `AppSettings.monthly_income: string | null`, `Budget.percent: string | null`, `BudgetStatus.percent_of_income: string | null`, `BudgetStatusResponse.monthly_income`, `BudgetStatusResponse.planned_total`;
  - компонент `IncomeSummaryCard({ income, plannedTotal })`.

- [ ] **Step 1: Карточка `IncomeSummaryCard` над списком бюджетов.**
  - Дохода нет: подсказка «Укажите доход в месяц — бюджеты будут считаться от него» и кнопка «Указать».
  - Доход есть: «Доход в месяц N ₽» с кнопкой изменения (поле ввода в карточке, Enter или ✓ сохраняет PATCH `/settings`). Ниже полоса «Распределено X% · Y ₽» и строка «Свободно Z ₽» или красным «Не хватает Z ₽».
  - На мобильном строки переносятся в столбик.
- [ ] **Step 2: `BudgetFormModal`.**
  - Доход есть: поле «Процент от дохода» и подпись «= N ₽». Значение подставляется из `budget.percent`, а если его нет — из `monthly_limit / income × 100`, округлённого до 2 знаков. Отправляется `{percent}`.
  - Дохода нет: поле в рублях, как сейчас, отправляется `{monthly_limit}`.
- [ ] **Step 3: `BudgetList`.** У процентных бюджетов рядом с лимитом подпись «32,5%».
- [ ] **Step 4: Проверка.** `npm run lint` и `npm run build` проходят без ошибок. Вручную в dev: указать доход, создать процентный бюджет, сменить доход и увидеть пересчёт. Посмотреть ширины 390 px и 1280 px.
- [ ] **Step 5: Коммит.** `git commit -m "Бюджеты: карточка дохода и ввод в процентах"`

### Task 6: Модалка профиля распределения — «из бюджета» (frontend)

**Files:**
- Modify: `frontend/src/components/allocation/AllocationProfileModal.tsx`, `frontend/src/components/allocation/AllocationLines.tsx` (метка «из бюджета» у строки предпросмотра), `frontend/src/types/index.ts`, `frontend/src/lib/i18n.ts`

**Interfaces:**
- Consumes: `amount_from_budget`, `planned_from_budget` из Task 3; `useBudgets()` — бюджет счёта ищется по `account_id`.

- [ ] **Step 1: Переключатель у правила PLAN_FILL.** Подпись «Из бюджета». Он активен, только если у счёта правила есть бюджет. Когда включён, поле суммы только для чтения и показывает лимит бюджета. При сохранении уходят `amount_from_budget: true` и `amount: null`.
- [ ] **Step 2: Проверка.** `npm run lint` и `npm run build` проходят. Вручную: профиль с правилом «из бюджета» → предпросмотр показывает сумму бюджета. Ширина 390 px.
- [ ] **Step 3: Коммит.** `git commit -m "Распределение: правило берёт сумму из бюджета"`

### Task 7: Счета по банкам (frontend)

**Files:**
- Create: `frontend/src/lib/banks.ts`, `frontend/src/components/accounts/AccountBankGroups.tsx`
- Modify: `frontend/src/types/index.ts` (`bank: string | null`), `frontend/src/components/accounts/AccountFormModal.tsx`, `frontend/src/pages/AccountsPage.tsx`, `frontend/src/lib/i18n.ts`

**Interfaces:**
- Produces:
  - `KNOWN_BANKS: { name: string; color: string }[]` — Альфа-Банк `#EF3124`, Сбер `#21A038`, Т-Банк `#FFDD2D`, ВТБ `#0A2896`, Газпромбанк `#0F3B82`, Райффайзенбанк `#FFE600`, Озон Банк `#005BFF`, Яндекс Банк `#FC3F1D`, МТС Банк `#E30611`, Почта Банк `#2F2A8A`;
  - `bankColor(name: string | null): string` — известный банк без учёта регистра, иначе `var(--text-muted)`;
  - `groupAccountsByBank(items: AccountWithBalance[]): BankGroup[]`, где `BankGroup = { key: string; bank: string | null; accounts: AccountWithBalance[]; total: number; hasExcluded: boolean }`. Ключ — `bank.trim().toLowerCase()`, отображается написание первого счёта. В `total` идут только счета не в архиве и с `include_in_total`. Сортировка по `total` по убыванию, группа без банка последней.

- [ ] **Step 1: `AccountFormModal`.** Поле «Банк» (`<input list>` + `<datalist>` из `KNOWN_BANKS`, можно вписать своё) и цветная точка `bankColor` рядом.
- [ ] **Step 2: `AccountBankGroups`.**
  - Заголовок группы: точка цвета банка, название или «Другое», сумма группы. Если в группе есть исключённые счета, рядом пометка «не всё в итоге».
  - Под заголовком прежний `AccountList` со счетами группы.
  - Если у всех счетов банк не указан, показывать одним списком без заголовка, как сейчас.
- [ ] **Step 3: `AccountsPage`.** Заменить `AccountList` на `AccountBankGroups`. «Всего на счетах» и переключатель «Показать архив» работают как раньше: архивные счета попадают в группу своего банка, но в сумму не идут.
- [ ] **Step 4: Проверка.** `npm run lint` и `npm run build` проходят. Вручную: счета «альфа-банк» и «Альфа-Банк » попадают в одну группу. Ширины 390 px и 1280 px.
- [ ] **Step 5: Коммит.** `git commit -m "Счета: группировка по банкам с итогом"`

### Task 8: Выпуск 1.7.0 и данные пользователя

**Files:**
- Modify: `frontend/package.json`, `backend/app/core/config.py`, `DOCS.md` (разделы «Бюджеты» и «Счета»), `UPDATES.md` (локальный, в gitignore)

- [ ] **Step 1: Версия и документация.** Версия 1.7.0. В UPDATES.md запись от 2026-12-07 со списком функций. В DOCS.md описание дохода, процентов, «из бюджета», банков.
- [ ] **Step 2: Финальная проверка.**
  - `pytest -q` в colima: Postgres 16 + образ python:3.12 с requirements-dev, AURUM_POSTGRES_HOST указывает на контейнер базы.
  - `npm run build` во frontend.
- [ ] **Step 3: Коммит и пуш в main.** `git commit -m "Aurum 1.7.0: бюджеты от дохода и счета по банкам"`, затем push с `credential.helper='!gh auth git-credential'`.
- [ ] **Step 4: Деплой на 177.202.65.168.**
  - Бэкап: `pg_dump | gzip > /root/aurum-backup-<ts>-before-1.7.0.sql.gz`.
  - `cd /opt/aurum && git pull && docker compose up -d --build backend web`.
  - `alembic current` = `e1a7c3f5b902`.
- [ ] **Step 5: Данные владельца инстанса — SQL на сервере, значения только там, не в репозитории.**
  - `monthly_income` = доход по схеме конвертов.
  - `percent` = `monthly_limit / доход × 100` для 5 бюджетов. Лимиты при этом не меняются, сумма процентов может быть больше 100.
  - `bank` у каждого счёта — по тому, в каком банке он открыт.
  - `amount_from_budget = true` у правил его PLAN_FILL-профиля для регулярного дохода, если у счёта правила есть бюджет.
- [ ] **Step 6: Проверка на живом сервере.**
  - API: `/settings` возвращает доход.
  - `/budgets/status` возвращает `planned_total` и `monthly_income`.
  - `/allocation/preview` по этому профилю показывает суммы из бюджетов.
  - Страница «Счета» показывает группы по банкам, и сумма совпадает с прежним «Всего на счетах».
