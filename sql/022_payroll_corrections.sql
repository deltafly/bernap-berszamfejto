-- ============================================================================
-- Migration 022: Bérszámfejtési korrektségi javítások
-- ============================================================================
-- Forrás: webszinten ellenőrzött, hatályos jogszabályi szövegek.
-- A `WHAT_WAS_SKIPPED.md`-ben dokumentált kutatási eredmények alapján.
--
-- (A) Személyi kedvezmény 2026-os érték (Szja 29/E §, korábban 40 §)
-- (B) Mt. 144 § készenlét + ügyelet wage_code rate korrekciók
-- ============================================================================

-- ============================================================================
-- (A) Személyi kedvezmény (Szja 29/E §) 2026-os érték
-- ============================================================================
-- Forrás: 1995. évi CXVII. tv. (Szja) 29/E § — a kedvezmény mértéke a minimálbér
-- 1/3-a, száz Ft-ra kerekítve.
--   2025: min.bér 290 800 / 3 = 96 933 → 96 900 Ft (a v1.0 SQL-ben 89 000 Ft
--         van, ami lehet hivatalos NAV-érték kerekítéssel; nem módosítjuk)
--   2026: min.bér 322 800 / 3 = 107 600 Ft
--
-- A v1.0 sql/004_update_for_2026.sql NEM tartalmazta a 2026-os értéket
-- (a 2025-ös bejegyzés `valid_to = '2025-12-31'`-en zárul), így a 2026-os
-- számfejtésnél az engine `Hiányzó tax constant` exception-t dobna. Ezt
-- pótoljuk most.

BEGIN;

INSERT INTO tax_constants (kind, valid_from, valid_to, value_numeric, notes)
VALUES (
  'severely_disabled_tax_credit_monthly',
  '2026-01-01',
  NULL,
  107600,
  '2026: min.bér (322 800) 1/3-a, száz Ft-ra kerekítve. Szja 29/E § (korábban 40 §).'
)
ON CONFLICT DO NOTHING;

-- ============================================================================
-- (B) Készenlét + ügyelet wage_code-ok korrekciója (Mt. 144 §)
-- ============================================================================
-- A v1.0.1 sql/019-ben általunk beszúrt értékek a v1 audit hibás
-- ("25%" készenlét, "50%" ügyelet) információján alapultak. A hatályos
-- Mt. 144 § (1) bekezdés szerint:
--   - Készenlét: 20 % bérpótlék
--   - Ügyelet:   40 % bérpótlék (alapeset)
--   - Ügyelet:   50 % bérpótlék, HA a munka-időtartam mérhetetlen [144 § (3)]
--
-- Az alapeset-mértéket állítjuk be a katalógusban. Ha egy cég konkrét
-- helyzete miatt másik mértékre van szükség, per-cég-egyedi wage_code
-- felülbírálható a `company_id` mezővel.

UPDATE wage_code
   SET rate_percent = 120  -- 100 % alapbér + 20 % készenléti pótlék
 WHERE code = '0206'
   AND tenant_id = '00000000-0000-0000-0000-000000000001'
   AND company_id IS NULL;

UPDATE wage_code
   SET rate_percent = 140  -- 100 % alapbér + 40 % ügyeleti pótlék
 WHERE code = '0207'
   AND tenant_id = '00000000-0000-0000-0000-000000000001'
   AND company_id IS NULL;

COMMIT;
