# REST API Справочник (Supabase PostgREST, v2.0)

В версии **2.0** отдельный Flask-сервер удалён. Публичный фронтенд на **GitHub Pages** (`web/`) обращается напрямую к встроенному REST API Supabase (`/rest/v1/<table>`) с публичным `SUPABASE_ANON_KEY`.

Безопасность обеспечивается политиками **Row Level Security (RLS)** из [supabase_rls.sql](../sql/supabase_rls.sql): для роли `anon` разрешён исключительно `SELECT`.

## Основные таблицы и запросы

Базовый URL: `<SUPABASE_URL>/rest/v1`  
Заголовки: `apikey: <SUPABASE_ANON_KEY>`, `Authorization: Bearer <SUPABASE_ANON_KEY>`

- `GET /satellite_meta?select=*&order=sat_id.asc` — список всех КА ГЛОНАСС и их паспорта.
- `GET /satellite_daily_features?select=*&sat_id=eq.R11&order=date.asc` — вся накопленная история суточных признаков СЧВ (ADEV, HDEV, дрейф, аномалии, минуты `HLT != 0`).
- `GET /sat_clock?select=epoch,clock_bias&sat_id=eq.R11&product_type=eq.rapid&and=(epoch.gte.2026-12-01T00:00:00,epoch.lte.2026-12-07T23:59:59)&order=epoch.asc` — сырой 5-минутный временной ряд часов за произвольный период (скользящий MAD пересчитывается в браузере в `web/supabase.js`).
- `GET /satellite_status_history?select=*&sat_id=eq.R11&order=start_epoch.desc` — официальная история статусов `.hlt`.
- `GET /etl_log?select=*&order=started_at.desc&limit=30` — последние 30 прогонов ETL.
