-- ============================================================================
-- Migration 025: Anyák éves szocho-cap (34.4 M Ft 2026)
-- ============================================================================
-- Forrás: Szocho-tv. 1. § (5) bek. + a 2025. évi (XIV-XVI.) anyák-kedvezmény-
-- törvénycsomag. A 2 + 3 + 4 gyermekes anyák kedvezménye alapját képező
-- jövedelem nem csak SZJA-mentes (lásd `payroll_engine.py` kedvezmény-blokk),
-- hanem **13% szocho ALÓL is mentes** a "havi átlagkereset négyszerese"
-- (= éves min.bér 24-szerese) éves cap-ig. Felette a többletre 13% szocho
-- ismét fizetendő.
--
-- 2026-os érték: havi átlagkereset 715 765 Ft × 12 × 4 = 34 356 720 Ft.
-- Megfelel a 24 × havi min.bér (322 800 × 24 ≈ 7.7 M, NEM ezt) érvénynek;
-- a NAV-hivatkozás "éves átlagkereset négyszerese" formátumot használ.
--
-- Az engine a halmozott cap-használatot a hívóra bízza:
-- `PayRunInput.motherly_szocho_cap_used_ytd`.
-- ============================================================================

-- 1. tax_constant_kind enum-bővítés
ALTER TYPE tax_constant_kind ADD VALUE IF NOT EXISTS 'motherly_yearly_szocho_cap';

-- 2. Konstans 2026-ra
BEGIN;

INSERT INTO tax_constants (kind, valid_from, valid_to, value_numeric, notes) VALUES
('motherly_yearly_szocho_cap', '2026-01-01', NULL, 34356720,
 'Anyák kedvezménye éves szocho-cap = havi átlagkereset (715 765 Ft) × 12 × 4 = 34 356 720 Ft.')
ON CONFLICT DO NOTHING;

COMMIT;
