# ⚡ Руководство по настройке Supabase PostgreSQL для `gnss-clock-detector`

**Supabase** предоставляет бесплатную облачную базу данных PostgreSQL (500 МБ бесплатно), к которой одновременно подключаются:
1. **Ноутбук (ETL-воркер):** записывает сырые данные и результаты расчета рисков БСЧ.
2. **Render.com (Облачный Web-сервер):** считывает данные для визуализации на дашборде и работы Telegram-бота.

---

## 🚀 Пошаговая настройка Supabase (занимает 3 минуты)

### Шаг 1: Создание проекта
1. Зарегистрируйтесь на **[supabase.com](https://supabase.com)** (через GitHub или Email).
2. Нажмите **New Project**.
3. Укажите параметры:
   * **Name:** `gnss-clock-detector`
   * **Database Password:** *Сгенерируйте и обязательно сохраните надежный пароль!*
   * **Region:** Frankfurt (eu-central-1) — ближайший к Render.com регион.
4. Нажмите **Create New Project**. Подготовка занимает около 1 минуты.

---

### Шаг 2: Получение строки подключения (Connection String)
1. В левом меню перейдите в **Project Settings** → **Database**.
2. В разделе **Connection string** выберите вкладку **URI**.
3. Скопируйте строку формата:
   ```env
   postgresql://postgres:[YOUR-PASSWORD]@db.[YOUR-PROJECT-REF].supabase.co:5432/postgres
   ```
4. Замените `[YOUR-PASSWORD]` на ваш реальный пароль от БД.

> 💡 *Совет:* Если у вас возникает ошибка SSL при подключении с Windows, добавьте в конец URI параметр: `?sslmode=require`

---

### Шаг 3: Настройка переменных окружения

#### 1. На ноутбуке в файле `C:\PhD\gnss-clock-detector\.env`:
```env
DATABASE_URL=postgresql://postgres:ВАШ_ПАРОЛЬ@db.XXXXXX.supabase.co:5432/postgres
TELEGRAM_BOT_TOKEN=123456789:ABCdefGHIjklMNOpqrsTUVwxyZ
TELEGRAM_CHAT_ID=-100123456789
```

#### 2. На Render.com в настройках Web Service:
Перейдите в **Render Dashboard** → **Environment Variables** и добавьте:
* `DATABASE_URL` = `postgresql://postgres:ВАШ_ПАРОЛЬ@db.XXXXXX.supabase.co:5432/postgres`
* `TELEGRAM_BOT_TOKEN` = `ВАШ_ТОКЕН_БОТА`
* `TELEGRAM_CHAT_ID` = `ВАШ_CHAT_ID`

---

## 🛠️ Миграция структуры БД
После установки `DATABASE_URL` запустите автоматическое создание всех таблиц:
```bash
uv run python migrate_database.py
```
Все необходимые таблицы (`satellite_risk_score`, `sat_clock`, `satellite_meta`, `etl_log`) создадутся в Supabase автоматически!
