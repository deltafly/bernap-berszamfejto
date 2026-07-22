-- ============================================================================
-- Migration 028: Táppénz-időszak (Eb. tv. 46. §) — DB-séma scaffold
-- ============================================================================
-- Forrás: 1997. évi LXXXIII. tv. (Eb. tv.) 46. § + Mt. 126. §.
--
-- A magyar betegszabadság / táppénz-szabály 2026-ban:
--   - 1-15. naptári nap: a munkáltató fizet betegszabadság-díjat (Mt. 126),
--     70% távolléti díj alapján. SZJA + járulékkötelezett mint normál bér.
--   - 16-naptól: NEAK fizet TÁPPÉNZT (Eb. tv. 46. §):
--       * 60% távolléti díj, ha a biztosítási idő ≥ 730 napos folyamatos
--       * 50% távolléti díj, ha kevesebb VAGY kórházi/fekvőbeteg
--     A munkáltató ITT NEM számfejt — a NEAK közvetlenül utal a dolgozónak.
--     A munkáltatónak `T1041` "munkaviszony szünetelése" bejelentés van.
--
-- Ez a táblát a munkáltató tartja nyilván:
--   - bejelentett betegségek időszakai (start, end, ill. continuation státusz)
--   - orvosi-igazolás-hivatkozás (külön doc-storage-modul tárolja a PDF-et)
--   - YTD-halmozó az éves 15-napos betegszabadság-keret-számoláshoz
--
-- Admin-UI még NINCS; a `services/sick_pay_engine.py` pure-funkcionális
-- számoló-modul. A flow teljes UI-bevezetése külön feature-fejlesztés.
-- ============================================================================

BEGIN;

-- Új enum a táppénz-típushoz (a tényleges 50/60/70% szabály-választáshoz)
DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_type WHERE typname = 'sick_pay_kind') THEN
        CREATE TYPE sick_pay_kind AS ENUM (
            'employer_paid_70',          -- 1-15. nap, munkáltató 70%
            'neak_paid_60',              -- 16+ nap, 730+ nap bizt., NEAK 60%
            'neak_paid_50_short_insurance', -- 16+ nap, <730 nap bizt., NEAK 50%
            'neak_paid_50_hospital'      -- kórházi/fekvőbeteg, NEAK 50%
        );
    END IF;
END$$;

CREATE TABLE IF NOT EXISTS sick_pay_period (
  id                              uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id                       uuid NOT NULL REFERENCES tenant(id) ON DELETE CASCADE,
  employee_id                     uuid NOT NULL REFERENCES employee(id) ON DELETE CASCADE,
  start_date                      date NOT NULL,
  end_date                        date,        -- NULL = még tart
  doctor_certificate_reference    varchar(120),    -- pl. "ORV-2026-123" vagy doc-id
  -- A "kontinuus biztosítás" napjai az időszak kezdetén (a 730-napos szabályhoz)
  continuous_insurance_days_at_start integer NOT NULL DEFAULT 0,
  is_hospital                     boolean NOT NULL DEFAULT false,
  -- Az automatikusan számolt sick_pay_kind a fenti paraméterek alapján
  computed_kind                   sick_pay_kind,
  -- A 15. nap utáni T1041-es bejelentés referencia
  t1041_notification_reference    varchar(120),
  notes                           text,
  created_at                      timestamptz NOT NULL DEFAULT now(),
  created_by                      uuid REFERENCES app_user(id),
  CHECK (end_date IS NULL OR end_date >= start_date)
);

-- Index — leggyakoribb lookup: dolgozó éves táppénz-időszakai
CREATE INDEX IF NOT EXISTS idx_sick_pay_employee_year
  ON sick_pay_period (tenant_id, employee_id, start_date);

-- RLS
ALTER TABLE sick_pay_period ENABLE ROW LEVEL SECURITY;
CREATE POLICY sick_pay_period_isolation ON sick_pay_period
  USING (tenant_id = current_setting('app.current_tenant_id', true)::uuid);
CREATE POLICY sick_pay_period_insert ON sick_pay_period
  FOR INSERT
  WITH CHECK (tenant_id = current_setting('app.current_tenant_id', true)::uuid);

COMMIT;
