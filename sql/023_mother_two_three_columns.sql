-- ============================================================================
-- Migration 023: pay_run_calculation — mother_of_two/three credit oszlopok
-- ============================================================================
-- A 004_update_for_2026.sql az enum-értékeket hozzáadta a `personal_credit_kind`
-- enumhoz, de a `pay_run_calculation` táblába a két új gyermek-szám-specifikus
-- credit-mező hozzáadása ELMARADT. Eddig az assembly_2608m.py hardcode-olva
-- 0-t használt, ami:
--
--   (a) A 2 + 3 gyermekes anya esetén a SZJA-előleg-számolásnál
--       alul-számolt levonást eredményezett (havi sok-tízezer Ft adóhiba).
--   (b) A 2608M NAV-bevallásban a kedvezmény-mező 0-t mutatott.
--
-- Két új oszlopot adunk hozzá. Default 0, hogy a régi sorok érintetlenek
-- maradjanak.
-- ============================================================================

BEGIN;

ALTER TABLE pay_run_calculation
  ADD COLUMN IF NOT EXISTS mother_of_two_credit numeric(12,2) NOT NULL DEFAULT 0,
  ADD COLUMN IF NOT EXISTS mother_of_three_credit numeric(12,2) NOT NULL DEFAULT 0;

-- Index nincs szükségünk ezekre (csak SELECT/UPDATE).

COMMIT;
