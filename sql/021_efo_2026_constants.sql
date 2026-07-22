-- ============================================================================
-- Migration 021: Egyszerűsített foglalkoztatás (EFO) 2026.01.01 konstansok
-- ============================================================================
-- Forrás: 2010. évi LXXV. törvény + a 2026.01.01 hatályos módosítás
-- (helloquick.riport.app cikk, 2026.01-i NAV-tájékoztatók).
--
-- Az EFO-szabály-rendszer 2026.01.01-től JELENTŐSEN megváltozott a régi
-- "napi 1100 Ft fix KFA"-hoz képest: a munkáltatói közteher most százalékos
-- és munka-típus szerint differenciált. A `value_numeric` decimális
-- arányszámként van tárolva (0.0075 = 0.75 %), a futtató Python-kódnak
-- kell ezt `× min_wage`-ből napi Ft-os értéket számolnia.
--
-- 322 800 Ft 2026-os minimálbér mellett az alábbi napi Ft-os értékek jönnek ki:
--   - mezőgazdasági idénymunka 1-120. nap: 0.75% × 322 800 = 2 421 Ft
--   - mezőgazdasági idénymunka 121-210. nap: 1.125% × 322 800 = 3 632 Ft
--   - turisztikai idénymunka: 0.75% × 322 800 = 2 421 Ft
--   - alkalmi munka: 1.5% × 322 800 = 4 842 Ft
--   - filmipari statiszta: 3% × 322 800 = 9 684 Ft
--
-- Az ezt a script-et futtató deploy-ban a `tax_constant_kind` enumot is
-- bővíteni kell — `IF NOT EXISTS` minta szerint, hogy az újra-futtatás
-- biztonságos legyen.
-- ============================================================================

-- 1. Enum-bővítés a tax_constant_kind-ra
ALTER TYPE tax_constant_kind ADD VALUE IF NOT EXISTS 'efo_kozteher_mezogazd_1_120_pct';
ALTER TYPE tax_constant_kind ADD VALUE IF NOT EXISTS 'efo_kozteher_mezogazd_121_210_pct';
ALTER TYPE tax_constant_kind ADD VALUE IF NOT EXISTS 'efo_kozteher_turisztikai_pct';
ALTER TYPE tax_constant_kind ADD VALUE IF NOT EXISTS 'efo_kozteher_alkalmi_pct';
ALTER TYPE tax_constant_kind ADD VALUE IF NOT EXISTS 'efo_kozteher_filmipari_pct';
ALTER TYPE tax_constant_kind ADD VALUE IF NOT EXISTS 'efo_daily_exempt_cap_unskilled';
ALTER TYPE tax_constant_kind ADD VALUE IF NOT EXISTS 'efo_daily_exempt_cap_skilled';
ALTER TYPE tax_constant_kind ADD VALUE IF NOT EXISTS 'efo_yearly_max_days_mezogazd';
ALTER TYPE tax_constant_kind ADD VALUE IF NOT EXISTS 'efo_yearly_max_days_turisztikai';
ALTER TYPE tax_constant_kind ADD VALUE IF NOT EXISTS 'efo_yearly_max_days_alkalmi';

-- 2. 2026-os konstansok
BEGIN;

-- Közteher arány (decimális, minimálbér százaléka)
INSERT INTO tax_constants (kind, valid_from, valid_to, value_numeric, notes) VALUES
('efo_kozteher_mezogazd_1_120_pct',    '2026-01-01', NULL, 0.0075,   'Mezőgazdasági idénymunka 1-120. nap, min.bér 0.75 %-a (Efo. tv. 2026 mód.)'),
('efo_kozteher_mezogazd_121_210_pct',  '2026-01-01', NULL, 0.01125,  'Mezőgazdasági idénymunka 121-210. nap, min.bér 1.125 %-a'),
('efo_kozteher_turisztikai_pct',       '2026-01-01', NULL, 0.0075,   'Turisztikai idénymunka, min.bér 0.75 %-a'),
('efo_kozteher_alkalmi_pct',           '2026-01-01', NULL, 0.015,    'Alkalmi munka, min.bér 1.5 %-a'),
('efo_kozteher_filmipari_pct',         '2026-01-01', NULL, 0.03,     'Filmipari statiszta, min.bér 3 %-a')
ON CONFLICT DO NOTHING;

-- Mentesített keretösszeg (napi maximum a SZJA-mentességhez)
-- Forrás: a napi minimálbér / garantált bérminimum 130 %-a.
-- 2026: min.bér napi 14 850 Ft × 1.3 = 19 305 Ft (kerekítve)
--       garantált bm. napi 17 160 Ft × 1.3 = 22 308 Ft
INSERT INTO tax_constants (kind, valid_from, valid_to, value_numeric, notes) VALUES
('efo_daily_exempt_cap_unskilled', '2026-01-01', NULL, 19305, 'Szakképzettséget nem igénylő, napi min.bér 130 %-a'),
('efo_daily_exempt_cap_skilled',   '2026-01-01', NULL, 22308, 'Szakképzettséget igénylő, napi garantált bm. 130 %-a')
ON CONFLICT DO NOTHING;

-- Éves napkorlát per munkavállaló (compliance-warning, ha túllépve)
INSERT INTO tax_constants (kind, valid_from, valid_to, value_numeric, notes) VALUES
('efo_yearly_max_days_mezogazd',    '2026-01-01', NULL, 210, 'Mezőgazdasági idénymunka, 2026.01.01-től bővítve 120 → 210 nap'),
('efo_yearly_max_days_turisztikai', '2026-01-01', NULL, 120, 'Turisztikai idénymunka, változatlan'),
('efo_yearly_max_days_alkalmi',     '2026-01-01', NULL, 120, 'Alkalmi munka — 90 (egy munkáltató) vagy 120 (több munkáltató) nap')
ON CONFLICT DO NOTHING;

COMMIT;
