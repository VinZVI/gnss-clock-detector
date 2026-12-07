-- =============================================================================
-- GNSS Clock Anomaly Detector 2.0 — схема БД + Row Level Security (Supabase)
-- Выполните один раз в Supabase → SQL Editor → Run
-- =============================================================================

-- 1. Паспорта КА ГЛОНАСС (.glo)
CREATE TABLE IF NOT EXISTS public.satellite_meta (
    sat_id           VARCHAR(10) PRIMARY KEY,
    sat_num          VARCHAR(10),
    sat_type         VARCHAR(50),
    system           VARCHAR(20) NOT NULL DEFAULT 'GLONASS',
    plane            INTEGER,
    slot             INTEGER,
    launch_date      DATE,
    in_service_date  DATE,
    commission_date  DATE,
    assessment_date  DATE,
    updated_at       TIMESTAMP NOT NULL DEFAULT NOW()
);

-- 2. Официальная история статусов здоровья (.hlt) — хранится бессрочно
CREATE TABLE IF NOT EXISTS public.satellite_status_history (
    id          SERIAL PRIMARY KEY,
    sat_id      VARCHAR(10) NOT NULL REFERENCES public.satellite_meta(sat_id),
    start_epoch TIMESTAMP NOT NULL,
    end_epoch   TIMESTAMP NOT NULL,
    status_code INTEGER NOT NULL,
    created_at  TIMESTAMP NOT NULL DEFAULT NOW(),
    CONSTRAINT uix_sat_status_period UNIQUE (sat_id, start_epoch, end_epoch)
);

-- 3. Сырые 5-минутные смещения часов ГЛОНАСС (скользящее окно, напр. 60 дней)
CREATE TABLE IF NOT EXISTS public.sat_clock (
    id           SERIAL PRIMARY KEY,
    sat_id       VARCHAR(10) NOT NULL,
    epoch        TIMESTAMP NOT NULL,
    clock_bias   DOUBLE PRECISION NOT NULL,
    product_type VARCHAR(10) NOT NULL DEFAULT 'ultra',
    created_at   TIMESTAMP NOT NULL DEFAULT NOW(),
    CONSTRAINT uix_sat_epoch_product UNIQUE (sat_id, epoch, product_type)
);

-- 4. Суточные метрологические признаки СЧВ (ADEV/HDEV) — хранятся бессрочно
CREATE TABLE IF NOT EXISTS public.satellite_daily_features (
    id                    SERIAL PRIMARY KEY,
    sat_id                VARCHAR(10) NOT NULL REFERENCES public.satellite_meta(sat_id),
    date                  DATE NOT NULL,
    product_type          VARCHAR(10) NOT NULL DEFAULT 'rapid',
    samples_count         INTEGER NOT NULL DEFAULT 0,
    health_index          DOUBLE PRECISION,
    adev_300              DOUBLE PRECISION,
    adev_900              DOUBLE PRECISION,
    adev_1800             DOUBLE PRECISION,
    adev_3600             DOUBLE PRECISION,
    hdev_300              DOUBLE PRECISION,
    hdev_900              DOUBLE PRECISION,
    hdev_1800             DOUBLE PRECISION,
    hdev_3600             DOUBLE PRECISION,
    drift_linear          DOUBLE PRECISION,
    drift_quad            DOUBLE PRECISION,
    noise_rms             DOUBLE PRECISION,
    max_jump              DOUBLE PRECISION,
    mad_anomalies         INTEGER NOT NULL DEFAULT 0,
    hidden_anomalies      INTEGER NOT NULL DEFAULT 0,
    hlt_unhealthy_minutes INTEGER NOT NULL DEFAULT 0,
    updated_at            TIMESTAMP NOT NULL DEFAULT NOW(),
    CONSTRAINT uix_sat_daily_feature UNIQUE (sat_id, date)
);

-- 5. Журнал загруженных файлов FTP (дедупликация)
CREATE TABLE IF NOT EXISTS public.etl_log (
    id             SERIAL PRIMARY KEY,
    started_at     TIMESTAMP NOT NULL DEFAULT NOW(),
    finished_at    TIMESTAMP,
    ftp_file       VARCHAR(120),
    processed_sats TEXT,
    records_raw    INTEGER NOT NULL DEFAULT 0,
    records_new    INTEGER NOT NULL DEFAULT 0,
    status         VARCHAR(20) NOT NULL DEFAULT 'running',
    message        TEXT
);

-- Индексы для быстрых запросов с GitHub Pages (PostgREST)
CREATE INDEX IF NOT EXISTS ix_sat_clock_sat_prod_epoch
    ON public.sat_clock (sat_id, product_type, epoch);
CREATE INDEX IF NOT EXISTS ix_sat_clock_epoch
    ON public.sat_clock (epoch);
CREATE INDEX IF NOT EXISTS ix_daily_features_sat_date
    ON public.satellite_daily_features (sat_id, date DESC);
CREATE INDEX IF NOT EXISTS ix_status_history_sat_start
    ON public.satellite_status_history (sat_id, start_epoch DESC);
CREATE INDEX IF NOT EXISTS ix_etl_log_started_at
    ON public.etl_log (started_at DESC);

-- =============================================================================
-- Row Level Security: публичное чтение (SELECT) для anon, запись только postgres
-- =============================================================================
ALTER TABLE public.satellite_meta            ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.satellite_status_history  ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.sat_clock                 ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.satellite_daily_features  ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.etl_log                   ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS "public_read_meta"     ON public.satellite_meta;
DROP POLICY IF EXISTS "public_read_status"   ON public.satellite_status_history;
DROP POLICY IF EXISTS "public_read_clock"    ON public.sat_clock;
DROP POLICY IF EXISTS "public_read_features" ON public.satellite_daily_features;
DROP POLICY IF EXISTS "public_read_etl_log"  ON public.etl_log;

CREATE POLICY "public_read_meta"
    ON public.satellite_meta FOR SELECT TO anon USING (true);
CREATE POLICY "public_read_status"
    ON public.satellite_status_history FOR SELECT TO anon USING (true);
CREATE POLICY "public_read_clock"
    ON public.sat_clock FOR SELECT TO anon USING (true);
CREATE POLICY "public_read_features"
    ON public.satellite_daily_features FOR SELECT TO anon USING (true);
CREATE POLICY "public_read_etl_log"
    ON public.etl_log FOR SELECT TO anon USING (true);

GRANT USAGE ON SCHEMA public TO anon;
GRANT SELECT ON public.satellite_meta,
                public.satellite_status_history,
                public.sat_clock,
                public.satellite_daily_features,
                public.etl_log TO anon;
