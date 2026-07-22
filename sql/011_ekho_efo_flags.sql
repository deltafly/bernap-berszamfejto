-- ============================================================================
-- 011_ekho_efo_flags.sql
-- ----------------------------------------------------------------------------
-- EKHO (Egyszerűsített Közteherviselési Hozzájárulás) — 1995. évi CXVII. tv.
-- EFO (Egyszerűsített Foglalkoztatás) — 2010. évi LXXV. tv.
--
-- Mindkettő speciális magyar adózási mód; az általános TBJ + SZJA helyett
-- egyösszegű, alacsonyabb adóterhet jelent egyes szakmák / foglalkoztatási
-- formák számára. Az employment-en flag-ekkel jelöljük, és a
-- pay_run_calculation-ben aux mezők számolják.
-- ============================================================================

-- 1. Employment-flag-ek
ALTER TABLE employment
  ADD COLUMN IF NOT EXISTS is_ekho boolean NOT NULL DEFAULT false,
  ADD COLUMN IF NOT EXISTS ekho_employee_rate numeric(5, 4) DEFAULT NULL,
    -- 2026: alapértelmezett 15%, vagy nyugdíjas 9.5%, vagy szellemi munka 11.1%
  ADD COLUMN IF NOT EXISTS is_simplified_employment boolean NOT NULL DEFAULT false,
  ADD COLUMN IF NOT EXISTS efo_kind varchar(30);
    -- 'mezogazdasagi_idenymunka' / 'turisztikai_idenymunka' / 'alkalmi_munka'

COMMENT ON COLUMN employment.is_ekho IS
  'EKHO szerinti adózás (1995. évi CXVII. tv. alapján). '
  'Ha igaz, az általános SZJA + TBJ helyett egyösszegű EKHO-t fizet.';
COMMENT ON COLUMN employment.ekho_employee_rate IS
  '2026-os EKHO-kulcsok: 15% alapeset, 9.5% nyugdíjas, 11.1% szellemi munka. '
  'NULL = a default (15%) alkalmazandó.';
COMMENT ON COLUMN employment.is_simplified_employment IS
  'Egyszerűsített foglalkoztatás (EFO). 2010. évi LXXV. tv. szerint napi '
  'fix összegű közteherrel terhelt foglalkoztatási forma.';
COMMENT ON COLUMN employment.efo_kind IS
  'EFO típusa: mezogazdasagi_idenymunka (500 Ft/nap), turisztikai_idenymunka '
  '(500 Ft/nap), alkalmi_munka (1000 Ft/nap a 2026-os értékek szerint).';

-- 2. Pay-run-calculation aux-mezők
ALTER TABLE pay_run_calculation
  ADD COLUMN IF NOT EXISTS ekho_employee_amount numeric(12, 2) NOT NULL DEFAULT 0,
  ADD COLUMN IF NOT EXISTS ekho_employer_amount numeric(12, 2) NOT NULL DEFAULT 0,
  ADD COLUMN IF NOT EXISTS efo_daily_charge numeric(12, 2) NOT NULL DEFAULT 0,
  ADD COLUMN IF NOT EXISTS efo_days_count smallint NOT NULL DEFAULT 0;

COMMENT ON COLUMN pay_run_calculation.ekho_employee_amount IS
  'A munkavállaló által fizetett EKHO összege. Alapeset 15%.';
COMMENT ON COLUMN pay_run_calculation.ekho_employer_amount IS
  'A munkáltató által fizetett EKHO összege. 2026: 13%.';
COMMENT ON COLUMN pay_run_calculation.efo_daily_charge IS
  'Egyszerűsített foglalkoztatás napi közteherje × ledolgozott napok.';
COMMENT ON COLUMN pay_run_calculation.efo_days_count IS
  'Az EFO szerint ledolgozott napok száma a tárgyhónapban.';

-- Megjegyzés: az EKHO/EFO-konstansok (15%, 9.5%, 11.1%, 13%, 500/1000 Ft napi)
-- a `tax_constants` táblába tax_constant_kind enum-bővítéssel kerülnek
-- a Phase 12 engine-implementációkor (külön migráció: 012_ekho_efo_constants.sql).
