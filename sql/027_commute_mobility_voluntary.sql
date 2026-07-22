-- ============================================================================
-- Migration 027: Munkába járás + Mobilitási támogatás + Önkéntes egészségpénztári
-- ============================================================================
-- Forrás:
--   - 39/2010. (II.26.) Korm. rend. (munkába járás térítés)
--   - Szja tv. 1. sz. melléklet 9.7 pont (mobilitási célú lakhatási támogatás)
--   - Szja tv. 71. § (cafeteria — önkéntes egészségpénztári hozzájárulás)
--
-- 2026-os értékek (322 800 Ft min.bér alapján):
--   - Saját autó térítés:    min 18 Ft/km kötelező, max 30 Ft/km adómentes
--   - Bérlet/jegy térítés:   min 86%, max 100% adómentes
--   - Mobilitási támogatás:  első 24 hó: 40% × min.bér = 129 120 Ft/hó
--                             második 24 hó: 25% × min.bér = 80 700 Ft/hó
--                             49-60. hó:    15% × min.bér = 48 420 Ft/hó
--   - Önkéntes e.p.tári:     33.04% közteher (egyes meghatározott juttatás)
-- ============================================================================

ALTER TYPE tax_constant_kind ADD VALUE IF NOT EXISTS 'commute_km_min_mandatory_huf';
ALTER TYPE tax_constant_kind ADD VALUE IF NOT EXISTS 'commute_km_max_exempt_huf';
ALTER TYPE tax_constant_kind ADD VALUE IF NOT EXISTS 'mobility_housing_first_24mo_pct';
ALTER TYPE tax_constant_kind ADD VALUE IF NOT EXISTS 'mobility_housing_second_24mo_pct';
ALTER TYPE tax_constant_kind ADD VALUE IF NOT EXISTS 'mobility_housing_followup_12mo_pct';
ALTER TYPE tax_constant_kind ADD VALUE IF NOT EXISTS 'szep_card_yearly_cap_huf';

BEGIN;

INSERT INTO tax_constants (kind, valid_from, valid_to, value_numeric, notes) VALUES
('commute_km_min_mandatory_huf', '2026-01-01', NULL, 18,
 'Saját autóval munkába járás: kötelező min. 18 Ft/km (39/2010. Korm. rend.).'),
('commute_km_max_exempt_huf', '2026-01-01', NULL, 30,
 'Saját autóval munkába járás: max 30 Ft/km adómentes. Efölött munkabérként adózik.'),
('mobility_housing_first_24mo_pct', '2026-01-01', NULL, 0.40,
 'Mobilitási támogatás 1-24. hó: min.bér 40 %-a adómentes (Szja tv. 1. sz. mell. 9.7).'),
('mobility_housing_second_24mo_pct', '2026-01-01', NULL, 0.25,
 'Mobilitási támogatás 25-48. hó: min.bér 25 %-a adómentes.'),
('mobility_housing_followup_12mo_pct', '2026-01-01', NULL, 0.15,
 'Mobilitási támogatás 49-60. hó: min.bér 15 %-a adómentes.'),
('szep_card_yearly_cap_huf', '2026-01-01', NULL, 450000,
 'SZÉP-kártya éves keret a magánszektorban (Szja tv. 71. §). 2026: 450 000 Ft/év.')
ON CONFLICT DO NOTHING;

-- 3. Új wage_code-ok
INSERT INTO wage_code (
  tenant_id, company_id, employment_kind, code, name, group_kind, is_system,
  rate_percent, tax_base_percent, taxation_kind, regularity,
  applies_szocho, applies_tbj, applies_pension_contribution,
  applies_health_insurance_in_kind, applies_health_insurance_cash, applies_labor_market_contribution,
  is_payable, included_in_payroll_export
) VALUES
-- 0701: Munkába járás térítés (saját autóval, km-alapú)
('00000000-0000-0000-0000-000000000001', NULL, 'foglalkozas_fo',
 '0701', 'Munkába járás térítés (saját autó)', 'non_taxable_payment', true,
 100, 0, 'tax_exempt', 'non_regular',
 false, false, false, false, false, false,
 true, true),
-- 0702: Bérlet/jegy térítés
('00000000-0000-0000-0000-000000000001', NULL, 'foglalkozas_fo',
 '0702', 'Bérlet-térítés (közösségi közlekedés)', 'non_taxable_payment', true,
 100, 0, 'tax_exempt', 'non_regular',
 false, false, false, false, false, false,
 true, true),
-- 0703: Mobilitási célú lakhatási támogatás
('00000000-0000-0000-0000-000000000001', NULL, 'foglalkozas_fo',
 '0703', 'Mobilitási célú lakhatási támogatás', 'non_taxable_payment', true,
 100, 0, 'tax_exempt', 'regular',
 false, false, false, false, false, false,
 true, true),
-- 0501: Önkéntes egészségpénztári hozzájárulás
('00000000-0000-0000-0000-000000000001', NULL, 'foglalkozas_fo',
 '0501', 'Önkéntes egészségpénztári hozzájárulás', 'other_taxable_payment', true,
 100, 100, 'consolidated', 'regular',
 true, false, false, false, false, false,
 true, true)
ON CONFLICT DO NOTHING;

COMMIT;
