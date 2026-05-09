# AI Daily Assistant

**Telegram-бот для ежедневных отчётов (Daily Stand-up) с интеграцией Jira и AI-парсингом**

Дата актуализации: 2025‑12‑17

---

## 🎯 Основные возможности

- 📝 **Ежедневные отчёты** — сбор daily stand-up через Telegram
- 🤖 **AI-парсинг** — автоматическое извлечение задач и блокеров из свободного текста
- 🔗 **Jira-интеграция** — автоматическая синхронизация задач и комментариев
- 👥 **Командная работа** — роли (teamlead/dev/qa), инвайты, настройки расписания
- ⏰ **Авто-опросы** — напоминания по расписанию с учётом таймзоны
- 🚨 **Эскалация** — автоматическое уведомление тимлида о критичных блокерах
- ⚡ **Параллельная обработка** — до 10 пользователей одновременно

📖 **[Подробная инструкция пользователя](docs/user_guide.md)**

---

## Быстрый старт

### Вариант 1: Docker (рекомендуется)

Самый простой способ запустить весь проект:

```bash
# 1. Клонировать репозиторий
git clone https://github.com/<your-username>/ai-daily-assistant.git
cd ai-daily-assistant

# 2. Скопировать и заполнить .env
cp .env.example .env
# Отредактируйте .env, указав TELEGRAM_BOT_TOKEN и другие настройки

# 3. Запустить всё одной командой
docker-compose up -d

# Посмотреть логи бота
docker-compose logs -f bot

# Остановить
docker-compose down
```

**Что запускается:**
- `postgres` — PostgreSQL 16 с автоматическим healthcheck
- `bot` — Telegram-бот с парсером и Jira-интеграцией

**Полезные команды:**
```bash
# Пересобрать образ после изменений кода
docker-compose up -d --build

# Перезапустить только бота
docker-compose restart bot

# Посмотреть статус
docker-compose ps

# Очистить данные БД
docker-compose down -v
```

---

### Вариант 2: Локальная установка

#### Требования
- Python 3.10+
- PostgreSQL 16+

#### Установка

```bash
# Клонировать репозиторий
git clone https://github.com/<your-username>/ai-daily-assistant.git
cd ai-daily-assistant

# Создать виртуальное окружение
python -m venv .venv
.venv\Scripts\activate  # Windows
# source .venv/bin/activate  # Linux/Mac

# Установить зависимости
pip install -r requirements.txt
```

#### Настройка окружения

Скопируйте `.env.example` в `.env` и заполните:

```env
# Telegram
TELEGRAM_BOT_TOKEN=your_bot_token
TELEGRAM_BOT_USERNAME=YourBotName
TELEGRAM_ALLOWED_USERS=123456789,987654321  # опционально

# База данных
DB_HOST=localhost
DB_PORT=5432
DB_NAME=ai_daily_assistant
DB_USER=postgres
DB_PASSWORD=your_password

# Jira (опционально)
JIRA_BASE_URL=https://your-company.atlassian.net
JIRA_USER=your@email.com
JIRA_API_TOKEN=your_api_token
JIRA_PROJECT_KEY=PROJ

# LLM (опционально)
PARSER_USE_LLM=true
QWEN_API_TOKEN=your_token
```

#### Запуск

```bash
# Запустить только PostgreSQL (через Docker)
docker-compose up -d postgres

# Запустить бота локально
python scripts/run_bot.py
```

---

## Содержание

1. [Текущий функционал](#1-текущий-функционал)
2. [Архитектура и слои](#2-архитектура-и-слои)
3. [Полный путь сообщений (runtime flow)](#3-полный-путь-сообщений-runtime-flow)
4. [Структура репозитория и назначение файлов](#4-структура-репозитория-и-назначение-файлов)
5. [Ограничения и зоны роста](#5-ограничения-и-зоны-роста)
6. [Документация](#8-документация)

---

## 1. Текущий функционал

### 1.1. Telegram‑бот для ежедневных отчётов

Бот работает в режиме long polling с **параллельной обработкой** (ThreadPoolExecutor, 10 workers) и предоставляет пользователю:

- главное меню с inline‑кнопками и нижним “постоянным” меню;
- отправку daily‑отчёта в свободной форме;
- предпросмотр распарсенного отчёта перед записью в Jira;
- подтверждение отправки (`confirm`) или редактирование (`edit`);
- пропуск опроса “сегодня” (`skip`);
- просмотр своего статуса (роль, команда, участие в опросах, время/таймзона);
- настройку времени и таймзоны ежедневных опросов;
- включение/выключение участия в опросах;
- присоединение к команде по инвайт‑ссылке;
- **ролевую видимость задач Jira** (участники видят только свои, тимлиды — все);
- **эскалацию критичных блокеров** тимлиду.

#### Архитектура "одного окна" (Single Window)

Все inline‑действия работают через редактирование одного сообщения (`editMessageText`), а не создание новых. Это обеспечивает:

- **Чистый чат** — пользователь не видит "мусор" из старых сообщений;
- **Контекстную навигацию** — кнопка "Назад" возвращает к предыдущему экрану;
- **Постоянное нижнее меню** — reply keyboard с кнопками `🏠 Меню`, `📝 Daily`, `❓ Связь и правила` устанавливается один раз при `/start` и не затирается.

**Ключевые файлы UI:**

- `src/integrations/telegram/constants.py` — константы действий, состояний FSM, таймзон;
- `src/integrations/telegram/screens.py` — функции‑билдеры UI‑экранов (payload);
- `src/integrations/telegram/handlers.py` — FSM/роутинг/бизнес‑логика;
- `src/integrations/telegram/bot.py` — роутер Telegram update (сообщения и callback'и);
- `scripts/run_bot.py` — long polling и отправка сообщений в Telegram API.

### 1.2. Парсинг daily‑текста

Парсер превращает “сырой” текст отчёта в структуру:

```json
{
  "tasks_yesterday": [{ "title": "...", "task_id": "ABC-123|null", "status": "completed" }],
  "tasks_today":     [{ "title": "...", "task_id": "ABC-123|null", "status": "in_progress" }],
  "blockers":        [{ "description": "...", "related_task": "ABC-123|null", "severity": "critical|high|medium|low" }],
  "confidence": 0.0-1.0,
  "parse_status": "valid|heuristic|invalid"
}
```

Доступны две стратегии:

1. **Эвристический парсер (rule‑based)**  
   - ищет секции “Вчера/Сегодня/Блокеры” (или `Yesterday/Today/Blockers`) по маркерам и двоеточиям;
   - делит текст на пункты, извлекает ключи задач `ABC-123`;
   - оценивает confidence и присваивает статус:
     - `valid` — есть секции “вчера/сегодня” и результат уверенный;
     - `heuristic` — смысловые задачи/блокеры найдены без строгого шаблона;
     - `invalid` — текст слишком короткий/шумовой или задач не выделено.

   Файлы: `src/parsers/heuristic_parser.py`, модели — `src/domain/models.py`.

2. **LLM‑парсер Qwen**  
   - формирует строгий промпт, требующий “чистый JSON”;
   - вызывает OpenAI‑совместимый endpoint Qwen;
   - валидирует/нормализует JSON, пост‑обрабатывает отрицания блокеров и короткие тексты;
   - при ошибках/некорректном JSON делает fallback на эвристику.

   Файлы: `src/parsers/llm_parser.py`, клиент — `src/integrations/qwen/client.py`.

Выбор стратегии и fallback задаются флагами:

- `PARSER_USE_LLM=true|false`
- `PARSER_LLM_FIRST=true|false`

Маршрутизация: `src/application/daily/parser_router.py`.

### 1.3. Синхронизация в Jira

После подтверждения пользователем:

- по задачам с `task_id` добавляется комментарий к существующим Jira issue;
- по “сегодняшним” задачам без `task_id` создаются новые issue (тип по умолчанию `Task`);
- тело комментария/описания формируется в ADF (Atlassian Document Format);
- **ролевая видимость**: участники видят только свои задачи, тимлиды — все задачи команды;
- **грациозная деградация**: если Jira не подключен, отчёт сохраняется без предупреждений.

Файлы:

- `src/integrations/jira/client.py` — минимальный REST‑клиент Jira.
- `src/integrations/jira/mappers.py` — маппинг ParseResult → ADF payload.
- `src/integrations/jira/service.py` — сервис синхронизации daily.
- `src/services/jira_integration_service.py` — управление конфигами Jira по командам.

### 1.4. Хранение в PostgreSQL

Используются таблицы:

- `teams`, `team_configs` — команды и настройки опросов;
- `team_members` — участники с ролями `teamlead/dev/qa`, статусом и участием;
- `invites` — инвайт‑токены (TTL, лимит использований);
- `daily_reports` — история отчётов (raw, parsed_json, статус Jira).

Файлы:

- `db/models.py` — SQLAlchemy модели.
- `db/repositories.py` — репозитории CRUD.
- `db/session.py` — engine/session factory и `session_scope`.
- `db/migrations/001_init.sql` — исходная схема.

### 1.5. Авто‑опросы по расписанию

Фоновый поток раз в 30 секунд:

- проверяет, не наступило ли командное время daily с учётом таймзоны;
- шлёт напоминания всем активным участникам, не отвечавшим сегодня.

Файлы: `src/services/scheduler.py`, запуск из `scripts/run_bot.py`.

### 1.6. Оценка качества парсера

CLI для проверки качества на датасете:

- прогоняет `data/llm_test_dataset.json`;
- считает accuracy/F1/Brier и пишет JSONL‑лог.

Файлы: `src/evaluation/evaluate.py`, `src/evaluation/metrics.py`, entrypoint `scripts/evaluate_dataset.py`.

---

## 2. Архитектура и слои

Система следует простому layered/hexagonal‑подходу:

1. **Config слой**  
   `config/settings.py` — загрузка `.env` и dataclass‑настроек (Telegram/Jira/Qwen/Parser/DB).

2. **Domain слой (чистые модели)**  
   `src/domain/models.py` — `Task`, `Blocker`, `ParseResult`, `ParserConfig`.

3. **Parsers слой**  
   `src/parsers/heuristic_parser.py` — эвристика.  
   `src/parsers/llm_parser.py` — LLM‑парсер + fallback.

4. **Application слой (use‑cases)**  
   `src/application/daily/pipeline.py` — оркестрация “парсинг → Jira → сохранение → ответ”.  
   `src/application/daily/parser_router.py` — выбор стратегии парсинга.  
   `src/application/daily/dto.py`, `src/application/daily/ports.py` — DTO и протоколы портов.

5. **Integrations слой**  
   Telegram: `src/integrations/telegram/*`.  
   Jira: `src/integrations/jira/*`.  
   Qwen: `src/integrations/qwen/client.py`.

6. **Сервисный слой вокруг БД**  
   `src/services/schedule_service.py` — команды/участники/настройки.  
   `src/services/invite_service.py` — инвайты.  
   `src/services/scheduler.py` — рассылка опросов.

7. **DB слой**  
   `db/*` — сессии, модели, репозитории, миграции.

8. **Scripts/CLI**  
   `scripts/run_bot.py` — сборка DI‑графа и запуск бота.  
   `scripts/evaluate_dataset.py` — запуск оценки.

> Примечание: в проекте присутствует scaffolding для Clean Architecture (`src/bootstrap.py`, `src/container.py`, `src/presentation/`, `src/infrastructure/`, `src/application/use_cases/`), который пока не интегрирован в основной runtime. Текущий бот работает через `src/integrations/telegram/handlers/`.

---

## 3. Полный путь сообщений (runtime flow)

Ниже сквозной сценарий “сообщение → парсинг → Jira → ответ → БД”.

1. **Запуск** — `python scripts/run_bot.py`:
   - загружает `.env`;
   - читает настройки через `load_settings()`;
   - поднимает SQLAlchemy engine и сессии, создаёт таблицы;
   - создаёт `DailyParser` и (при наличии токена и включённом флаге) `LLMDailyParser`;
   - собирает `ParserRouter`, `JiraService`, `ScheduleService`, `InviteService`;
   - создаёт `DailyReportPipeline` и `TelegramHandlers/TelegramBot`;
   - стартует `DailySurveyScheduler`;
   - включает long polling Telegram.

2. **Приём update** — `_poll_updates()` получает `getUpdates`, для каждого:
   - вызывает `TelegramBot.process_update(update)`.

3. **Маршрутизация** (`src/integrations/telegram/bot.py`):
   - `callback_query` → `TelegramHandlers.handle_action(...)`;
   - обычный текст → `TelegramHandlers.handle_message(...)`.

4. **FSM/меню** (`src/integrations/telegram/handlers.py`):
   - команды меню и `/start`;
   - при состоянии `UI_AWAIT_DAILY` текст трактуется как отчёт:
     - определяется команда через `ScheduleService.list_user_teams`;
     - вызывается `pipeline.process_report(..., skip_jira=True)` для предпросмотра;
     - черновик кладётся в `_pending[user_id]`;
     - пользователю отправляется предпросмотр с кнопками `confirm/edit/skip`.

5. **Подтверждение**:
   - нажатие `confirm` → `handle_confirm()`:
     - достаёт черновик;
     - вызывает `pipeline.process_report(..., skip_jira=False)` (Jira + сохранение);
     - обновляет `last_report_at` в БД;
     - возвращает итоговый ответ.
   - `edit` → сбрасывает черновик и снова ждёт текст.
   - `skip` → отмечает отчёт как пропущенный на сегодня.

6. **Pipeline** (`src/application/daily/pipeline.py`):
   - `ParserRouter.parse` выбирает парсер и, при необходимости, fallback;
   - при `parse_status != invalid` вызывает `JiraService.sync_daily_report`;
   - сохраняет отчёт в `daily_reports`;
   - строит текст ответа пользователю.

7. **Отправка в Telegram**:
   - если пришёл `message_id` — редактируется inline‑сообщение;
   - иначе отправляется новое (`sendMessage`).

8. **Фоновые опросы** (`src/services/scheduler.py`):
   - по расписанию шлёт пользователям вопросник daily;
   - пользователь отвечает обычным текстом, и цикл повторяется с шага 2.

---

## 4. Структура репозитория и назначение файлов

### Корень

- `README.md` — этот отчёт (единая точка входа).
- `.env` — локальные настройки (токены/URL).
- `docker-compose.yml` — PostgreSQL 16.
- `requirements.txt` — `sqlalchemy`, `psycopg[binary]`, `tzdata`.
- `qwen_client.py`, `evaluate.py` — реэкспорты/entrypoints для удобства и обратной совместимости.
- `tasks/main_tasks.md` — постановка задачи проекта.

### config/

- `config/settings.py` — dataclass‑настройки и `load_settings()`.

### src/

- `src/domain/models.py` — доменные типы (`Task`, `Blocker`, `ParseResult`, `ParserConfig`).
- `src/parsers/*` — эвристический и LLM‑парсеры.
- `src/application/daily/*` — основной use‑case daily и выбор парсера.
- `src/integrations/telegram/*` — Telegram интерфейс и логика бота.
- `src/integrations/jira/*` — Jira клиент/мапперы/сервис.
- `src/integrations/qwen/client.py` — Qwen HTTP‑клиент.
- `src/services/*` — сервисы команд/инвайтов/расписания.
- `src/evaluation/*` — оценка качества парсера.
- `src/core/*` — базовые утилиты (логгер/ошибки/Result).
- `src/bootstrap.py`, `src/container.py` — scaffolding для Clean Architecture (DI-контейнер, не используется в runtime).
- `src/presentation/telegram/*` — контроллеры и роутеры Clean Architecture (не интегрированы).
- `src/infrastructure/*` — адаптеры репозиториев Clean Architecture (не интегрированы).
- `src/application/use_cases/*` — use-cases Clean Architecture (не интегрированы).

### db/

- `db/session.py` — SQLAlchemy engine/session + транзакционный контекст.
- `db/models.py` — модели таблиц.
- `db/repositories.py` — репозитории.
- `db/migrations/001_init.sql` — схема БД.

### scripts/

- `scripts/run_bot.py` — реальный запуск Telegram‑бота (DI‑сборка + polling).
- `scripts/evaluate_dataset.py` — запуск CLI‑оценки.

### data/

- `data/llm_test_dataset.json` — датасет для оценки качества парсинга.

### reports/

Директория для логов и отчётов (создаётся автоматически при запуске бота).

---

## 5. Ограничения и зоны роста

- нет веб‑панели/админки для просмотра отчётов, конфигурирования и ручного подтверждения;
- поддерживаются только Telegram + Jira + Qwen;
- планировщик встроенный, без внешнего job‑сервиса;
- scaffolding Clean Architecture (`src/bootstrap.py`, `src/container.py`, `src/presentation/`, `src/infrastructure/`, `src/application/use_cases/`) не интегрирован — требуется решение о миграции или удалении;
- для 100+ пользователей рекомендуется миграция на async (см. `docs/async_analysis.md`).

---

## 6. Тестирование

### Запуск тестов

```bash
python -m pytest tests/ -v
```

### Smoke tests (UI)

Файл `tests/test_telegram_ui.py` содержит тесты для:

- парсинга callback_data;
- маршрутизации действий;
- детерминированного выбора команды;
- рендеринга UI‑экранов (payload).

---

## 7. Чеклист ручной проверки

1. **Запуск бота** — `python scripts/run_bot.py` должен стартовать без ошибок
2. **Команда /start** — должна показать приветствие и установить reply keyboard
3. **Кнопка "🏠 Меню"** — должна показать главное меню с inline‑кнопками
4. **Настройки → Время опроса** — должен открыться time picker с пагинацией
5. **Настройки → Таймзона** — должен открыться timezone picker (без `/` в callback_data)
6. **Все inline‑действия** — должны редактировать то же сообщение, не создавая новые
7. **Reply keyboard** — должна оставаться видимой после любых inline‑действий
8. **Инвайт‑ссылка** — должна содержать человекочитаемую дату и кнопки управления

---

## 8. Документация

| Файл | Описание |
|------|----------|
| `docs/user_guide.md` | Подробная инструкция пользователя |
| `docs/user_flows.md` | User Flow диаграммы (Mermaid) |
| `docs/digest_improvements.md` | План улучшений дайджеста и UX |
| `docs/async_analysis.md` | Анализ асинхронности и масштабируемости |
| `docs/async_improvements_applied.md` | Применённые улучшения производительности |
| `docs/jira_task_visibility.md` | Ролевая видимость задач Jira |


## 9. ⚠️ Важное юридическое уведомление

Этот репозиторий содержит только клиентский код, SDK и интеграционный код с открытым исходным кодом.

Производственный ИИ-бэкенд, алгоритмы, подсказки, логика оценки и модели принятия решений являются собственностью RedWhale.

Доступ к бэкенд-сервису регулируется отдельным коммерческим соглашением. Подробнее, ознакомиться в [NOTICE](./NOTICE) и [LICENSE](./LICENSE).

Для коммитов, ознакомиться в [CONTRIBUTING](./CONTRIBUTING.md).
"# ai-daily-assistant" 
