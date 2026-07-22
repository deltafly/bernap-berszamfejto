-- ============================================================================
-- 004 — 2026-os évváltó frissítés (futtatható)
-- ============================================================================

-- 1. Enum-bővítések (autocommit)
ALTER TYPE employment_kind ADD VALUE IF NOT EXISTS 'tartos_megbizas';
ALTER TYPE personal_credit_kind ADD VALUE IF NOT EXISTS 'mother_of_two';
ALTER TYPE personal_credit_kind ADD VALUE IF NOT EXISTS 'mother_of_three';
ALTER TYPE tax_constant_kind ADD VALUE IF NOT EXISTS 'mother_of_two_tax_credit_cap_monthly';
ALTER TYPE tax_constant_kind ADD VALUE IF NOT EXISTS 'mother_of_three_tax_credit_cap_monthly';
ALTER TYPE tax_constant_kind ADD VALUE IF NOT EXISTS 'efo_tax_exempt_daily_min_wage';
ALTER TYPE tax_constant_kind ADD VALUE IF NOT EXISTS 'efo_tax_exempt_daily_gmw';
ALTER TYPE tax_constant_kind ADD VALUE IF NOT EXISTS 'efo_max_paid_daily';
ALTER TYPE tax_constant_kind ADD VALUE IF NOT EXISTS 'efo_max_days_per_employee_yearly';
ALTER TYPE tax_constant_kind ADD VALUE IF NOT EXISTS 'healthcare_service_contribution_monthly';
ALTER TYPE tax_constant_kind ADD VALUE IF NOT EXISTS 'healthcare_service_contribution_daily';
ALTER TYPE tax_constant_kind ADD VALUE IF NOT EXISTS 'tax_exempt_benefit_10pct_minwage';
ALTER TYPE tax_constant_kind ADD VALUE IF NOT EXISTS 'personal_credit_application_order';

-- 2-4. Adatfrissítés
BEGIN;

-- nav_form_definition: a NAV-űrlap-definíciók katalógusa. Korábban egyetlen
-- migráció sem hozta létre, de a lenti INSERT és a /v1/nav/forms endpoint is
-- hivatkozik rá → friss DB-n hiányzott (UndefinedTableError). Idempotens.
CREATE TABLE IF NOT EXISTS nav_form_definition (
    id                 uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    form_kind          text        NOT NULL,
    form_year          integer     NOT NULL,
    form_code          text        NOT NULL,
    version            text        NOT NULL DEFAULT '1.0',
    valid_from         date        NOT NULL,
    valid_to           date,
    field_definitions  jsonb       NOT NULL DEFAULT '{}'::jsonb,
    created_at         timestamptz NOT NULL DEFAULT now(),
    UNIQUE (form_code, form_year)
);

UPDATE tax_constants SET valid_to = '2025-12-31'
 WHERE kind IN (
   'minimum_wage_gross', 'guaranteed_minimum_wage_gross',
   'family_allowance_per_eligible_child_1', 'family_allowance_per_eligible_child_2',
   'family_allowance_per_eligible_child_3plus',
   'young_under_25_tax_exempt_cap_monthly', 'young_mother_under_30_tax_exempt_cap_monthly',
   'severely_disabled_tax_credit_monthly', 'newlywed_tax_credit_monthly',
   'eho_threshold_yearly'
 ) AND valid_to IS NULL;

INSERT INTO tax_constants (kind, valid_from, valid_to, value_numeric, notes) VALUES
('minimum_wage_gross',                              '2026-01-01', '2026-12-31', 322800, '426/2025. Korm. rend.; +11%'),
('guaranteed_minimum_wage_gross',                   '2026-01-01', '2026-12-31', 373200, '426/2025. Korm. rend.; +7%'),
('family_allowance_per_eligible_child_1',           '2026-01-01', '2026-12-31',  66670, 'ELLENŐRIZD'),
('family_allowance_per_eligible_child_2',           '2026-01-01', '2026-12-31', 133330, 'ELLENŐRIZD'),
('family_allowance_per_eligible_child_3plus',       '2026-01-01', '2026-12-31', 220000, 'ELLENŐRIZD'),
('severely_disabled_tax_credit_monthly',            '2026-01-01', '2026-12-31', 107600, 'min.bér/3'),
('young_under_25_tax_exempt_cap_monthly',           '2026-01-01', '2026-12-31', 715765, '2025.júl. átlagkereset; ELLENŐRIZD'),
('young_mother_under_30_tax_exempt_cap_monthly',    '2026-01-01', '2026-12-31', 715765, 'ELLENŐRIZD'),
('mother_of_two_tax_credit_cap_monthly',            '2026-01-01', '2026-12-31', 715765, 'ÚJ — 2 gyerm.anya, lépcsőzetes 2029-ig'),
('mother_of_three_tax_credit_cap_monthly',          '2026-01-01', '2026-12-31', 715765, '3 gyerm.anya'),
('newlywed_tax_credit_monthly',                     '2026-01-01', NULL,          33335, 'ELLENŐRIZD'),
('eho_threshold_yearly',                            '2026-01-01', '2026-12-31', 7747200, 'min.bér × 24'),
('efo_tax_exempt_daily_min_wage',                   '2026-01-01', '2026-12-31',  19305, 'EFO mentes napi (min.bér × 130%)'),
('efo_tax_exempt_daily_gmw',                        '2026-01-01', '2026-12-31',  22308, 'EFO mentes napi (GBM × 130%)'),
('efo_max_paid_daily',                              '2026-01-01', '2026-12-31',  29700, 'EFO max napi munkabér'),
('efo_max_days_per_employee_yearly',                '2026-01-01', NULL,            120, 'ÚJ 2026: max EFO nap/év/dolgozó'),
('healthcare_service_contribution_monthly',         '2026-01-01', '2026-12-31',  12300, 'Eg.szolg. járulék havi'),
('healthcare_service_contribution_daily',           '2026-01-01', '2026-12-31',    410, 'Eg.szolg. járulék napi'),
('tax_exempt_benefit_10pct_minwage',                '2026-01-01', '2026-12-31',  32280, 'min.bér 10% — adómentes juttatás'),
('personal_credit_application_order',               '2026-01-01', NULL,              0, 'Sorrend: 1)4+gy.anya 2)3gy.anya 3)2gy.anya 4)30alatti anyák 5)25alattiak 6)súlyos fogy. 7)első házasok 8)családi kedv.');

INSERT INTO nav_form_definition (form_kind, form_year, form_code, version, valid_from, valid_to, field_definitions) VALUES
  ('monthly_payroll',         2025, '2508M',  '1.0', '2025-01-01', '2025-12-31', '{"note":"retro-bevalláshoz"}'::jsonb),
  ('monthly_extra_data',      2025, '2558',   '1.0', '2025-01-01', '2025-12-31', '{}'::jsonb),
  ('t1041_employment_change', 2025, '25T1041','1.0', '2025-01-01', '2025-12-31', '{}'::jsonb),
  ('m30_annual',              2025, '25M30',  '1.0', '2025-01-01', '2025-12-31', '{}'::jsonb),
  ('monthly_payroll',         2026, '2608M',  '1.0', '2026-01-01', '2026-12-31',
   '{"changes":["2 gyerm.anya kedv új sor","tartós megbízás új sor","korhatár előtti ellátás kereset-korlát mód.","08M-11 lap 800.sor szakmakód"]}'::jsonb),
  ('quarterly_self_employed', 2026, '2658',   '1.0', '2026-01-01', '2026-12-31',
   '{"frequency":"quarterly","subforms":["2658-EV","2658-OST"],"first_deadline_2026":"2026-04-12"}'::jsonb),
  ('t1041_employment_change', 2026, '26T1041','1.0', '2026-01-01', NULL, '{}'::jsonb),
  ('m30_annual',              2026, '26M30',  '1.0', '2026-01-01', NULL, '{}'::jsonb);

COMMIT;
