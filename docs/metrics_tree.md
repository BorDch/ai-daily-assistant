# Дерево метрик AI Daily Assistant

## 📊 Диаграмма метрик

```mermaid
graph TD
    NSM["🎯 NORTH STAR METRIC<br/>% команд с полным дайджестом<br/>(100% отчитались вовремя)"]
    
    NSM --> A["📈 Adoption<br/>(Охват)"]
    NSM --> E["💫 Engagement<br/>(Вовлечённость)"]
    NSM --> Q["✅ Quality<br/>(Качество)"]
    NSM --> B["💰 Business<br/>(Бизнес-эффект)"]
    
    %% Adoption branch
    A --> A1["👥 Users"]
    A --> A2["🏢 Teams"]
    A --> A3["📥 Onboarding"]
    
    A1 --> A1a["DAU / WAU / MAU"]
    A1 --> A1b["New Users / Week"]
    A1 --> A1c["Churn Rate"]
    
    A2 --> A2a["Active Teams"]
    A2 --> A2b["Team Size Distribution"]
    A2 --> A2c["Teams with Jira %"]
    
    A3 --> A3a["/start → Join Rate"]
    A3 --> A3b["Join → First Daily"]
    A3 --> A3c["Retention D7"]
    
    %% Engagement branch
    E --> E1["📝 Reports"]
    E --> E2["⏰ Response"]
    E --> E3["📊 Digest"]
    
    E1 --> E1a["Reports / Day"]
    E1 --> E1b["On-Time Rate %"]
    E1 --> E1c["Skip Rate %"]
    
    E2 --> E2a["Time to First Response"]
    E2 --> E2b["Median Response Time"]
    E2 --> E2c["% < 1 hour"]
    
    E3 --> E3a["Digest Open Rate"]
    E3 --> E3b["Drill-down CTR"]
    E3 --> E3c["Member Card Views"]
    
    %% Quality branch
    Q --> Q1["🤖 Parser"]
    Q --> Q2["🔗 Jira"]
    Q --> Q3["⚡ Performance"]
    
    Q1 --> Q1a["Parse Success Rate"]
    Q1 --> Q1b["Confidence (median)"]
    Q1 --> Q1c["LLM Fallback Rate"]
    
    Q2 --> Q2a["Sync Success Rate"]
    Q2 --> Q2b["Task Match Rate"]
    Q2 --> Q2c["API Error Rate"]
    
    Q3 --> Q3a["Latency p50/p95"]
    Q3 --> Q3b["Uptime %"]
    Q3 --> Q3c["Telegram Error Rate"]
    
    %% Business branch
    B --> B1["⏱️ Time Saved"]
    B --> B2["📈 Productivity"]
    B --> B3["🎯 Alignment"]
    
    B1 --> B1a["Avg Report Time"]
    B1 --> B1b["TL Digest Prep Saved"]
    B1 --> B1c["Meeting Time Reduction"]
    
    B2 --> B2a["Tasks Completed"]
    B2 --> B2b["Velocity Trend"]
    B2 --> B2c["Blocker Density"]
    
    B3 --> B3a["Sprint Tasks in Reports %"]
    B3 --> B3b["Blocker Resolution Time"]
    B3 --> B3c["Status Accuracy"]
    
    %% Styling
    classDef nsm fill:#ff6b6b,stroke:#c92a2a,color:#fff,font-weight:bold
    classDef level1 fill:#4dabf7,stroke:#1971c2,color:#fff,font-weight:bold
    classDef level2 fill:#69db7c,stroke:#2f9e44,color:#000
    classDef level3 fill:#ffd43b,stroke:#f59f00,color:#000
    
    class NSM nsm
    class A,E,Q,B level1
    class A1,A2,A3,E1,E2,E3,Q1,Q2,Q3,B1,B2,B3 level2
    class A1a,A1b,A1c,A2a,A2b,A2c,A3a,A3b,A3c level3
    class E1a,E1b,E1c,E2a,E2b,E2c,E3a,E3b,E3c level3
    class Q1a,Q1b,Q1c,Q2a,Q2b,Q2c,Q3a,Q3b,Q3c level3
    class B1a,B1b,B1c,B2a,B2b,B2c,B3a,B3b,B3c level3
```

---

## 📋 Описание метрик

### 🎯 North Star Metric
**% команд с полным ежедневным дайджестом** — доля команд, где все участники отчитались вовремя.

---

### 📈 Adoption (Охват)

| Метрика | Описание | Формула |
|---------|----------|---------|
| **DAU/WAU/MAU** | Активные пользователи | Уникальные user_id с активностью за период |
| **New Users / Week** | Новые пользователи | COUNT(/start) за неделю |
| **Churn Rate** | Отток | (Ушедшие / Всего) × 100% |
| **Active Teams** | Активные команды | Команды с отчётами за 7 дней |
| **Teams with Jira** | Интеграция Jira | Команды с jira_config / Всего |
| **/start → Join** | Конверсия онбординга | Присоединившиеся / Начавшие |
| **Retention D7** | Удержание 7 дней | Активные через 7 дней / Новые |

---

### 💫 Engagement (Вовлечённость)

| Метрика | Описание | Формула |
|---------|----------|---------|
| **Reports / Day** | Отчётов в день | COUNT(daily_reports) за день |
| **On-Time Rate** | Вовремя | Отчёты до дедлайна / Всего |
| **Skip Rate** | Пропуски | Пропущенные / Ожидаемые |
| **Time to Response** | Время ответа | Отчёт - Опрос (медиана) |
| **Digest Open Rate** | Открытие дайджеста | Просмотры / Отправленные |
| **Drill-down CTR** | Клики на детали | Клики / Просмотры дайджеста |

---

### ✅ Quality (Качество)

| Метрика | Описание | Формула |
|---------|----------|---------|
| **Parse Success** | Успешный парсинг | (valid + heuristic) / Всего |
| **Confidence** | Уверенность | Медиана confidence |
| **LLM Fallback** | Fallback на эвристику | Fallback / LLM вызовов |
| **Jira Sync Success** | Синхронизация | Успешных / Попыток |
| **Task Match Rate** | Сопоставление задач | Найденных / Всего task_id |
| **Latency p95** | Задержка 95-й перцентиль | p95 времени обработки |
| **Uptime** | Доступность | (1 - Downtime / Total) × 100% |

---

### 💰 Business (Бизнес-эффект)

| Метрика | Описание | Формула |
|---------|----------|---------|
| **Avg Report Time** | Время отчёта | Медиана сессии отчёта |
| **TL Time Saved** | Время тимлида | Оценка vs ручной сбор |
| **Tasks Completed** | Выполненные задачи | Из отчётов за период |
| **Velocity Trend** | Тренд скорости | Tasks/week vs прошлая неделя |
| **Blocker Resolution** | Решение блокеров | Время от создания до закрытия |
| **Sprint Alignment** | Соответствие спринту | Задачи спринта / Все в отчётах |

---

## 🎯 Целевые значения по фазам

```
┌─────────────────┬────────────────┬────────────────┬────────────────┐
│     Метрика     │   Phase 1 MVP  │  Phase 2 Growth │ Phase 3 Scale │
├─────────────────┼────────────────┼────────────────┼────────────────┤
│ Active Teams    │      5+        │      25+       │     100+       │
│ Report Rate     │     >70%       │     >80%       │     >90%       │
│ On-Time Rate    │     >60%       │     >75%       │     >85%       │
│ Parse Success   │     >85%       │     >92%       │     >95%       │
│ Jira Sync       │     >80%       │     >90%       │     >95%       │
│ Latency p95     │     <5s        │     <3s        │     <2s        │
│ Retention D7    │     >40%       │     >55%       │     >70%       │
└─────────────────┴────────────────┴────────────────┴────────────────┘
```

---

*Документ создан: 2025-12-17*
