# Настройка Supabase + GitHub Pages для GNSS Clock Anomaly Detector 2.0

Полностью автономная бесплатная схема (0 ₽, 24/7):
1. **GitHub Actions** каждые 6 часов качает FTP ГЛОНАСС-ИАЦ и пишет в **Supabase** (не давая бесплатной БД уснуть).
2. **GitHub Pages** публикует `web/` и читает данные напрямую из Supabase PostgREST (только `SELECT` через RLS).
3. С локального ПК вы в любой момент подключаетесь по `DATABASE_URL` и запускаете `scripts/check_scv_health.py`.

---

## Шаг 1. Подготовка Supabase

1. Восстановите существующий или создайте новый проект на [supabase.com](https://supabase.com) (Free plan, 500 МБ, регион EU).
2. Откройте **SQL Editor** → вставьте содержимое [sql/supabase_rls.sql](sql/supabase_rls.sql) → нажмите **Run**.
   - Это создаст 5 таблиц, индексы и включит **Row Level Security** (`SELECT` для `anon`, запись только для `postgres`).
3. Скопируйте три значения:
   - **Project Settings → Database → Connection string (Session/Transaction Pooler URI)** → `DATABASE_URL`
   - **Project Settings → API → Project URL** → `SUPABASE_URL`
   - **Project Settings → API → anon public key** → `SUPABASE_ANON_KEY`

---

## Шаг 2. Настройка GitHub (один раз)

1. В репозитории откройте **Settings → Secrets and variables → Actions → Secrets** и добавьте:
   - `DATABASE_URL` — полный Postgres Pooler URI (с паролем).
   - `SUPABASE_URL` — `https://<project-ref>.supabase.co`.
   - `SUPABASE_ANON_KEY` — публичный `anon` ключ.
2. Откройте **Settings → Pages → Build and deployment → Source** и выберите **GitHub Actions**.
3. Перейдите в **Actions**:
   - Запустите вручную **ETL Sync (GLONASS-IAC FTP → Supabase)** (можно указать `days_back=7` для первого наполнения).
   - Запустите **Deploy Dashboard to GitHub Pages** — через 30 секунд сайт откроется по адресу `https://<user>.github.io/gnss-clock-detector/`.

---

## Шаг 3. Локальный запуск на ПК (для еженедельной проверки СЧВ)

Заполните `.env` (по шаблону [.env.example](.env.example)):
```env
DATABASE_URL=postgresql://postgres.<ref>:<password>@aws-0-<region>.pooler.supabase.com:5432/postgres?sslmode=require
SUPABASE_URL=https://<project-ref>.supabase.co
SUPABASE_ANON_KEY=<anon_key>
```

Команды на локальной машине:
```powershell
# Еженедельная диагностика СЧВ + выгрузка CSV-датасета для ML
uv run python scripts/check_scv_health.py --days 14 --export-csv scv_dataset.csv

# Локальный предпросмотр дашборда web/
uv run gnss-clock serve-web
```
