-- ============================================================================
-- Seed: Magyar bérszámfejtési alap-jogcímek
-- ============================================================================
-- Egy minta tenant alá feltöltjük a leggyakrabban használt jogcímeket.
-- A magyar bér-számfejtési jogcím-paraméterezésnek megfelelő (4 jegyű kód, csoport, flag-ek).
-- A főfoglalkozású alkalmazottra fókuszálunk; a többi jogviszony hasonló mintát követ.
-- ============================================================================

BEGIN;

-- DEMO tenant + DEMO cég létrehozása teszteléshez
INSERT INTO tenant (id, name, kind, subscription_tier) VALUES
  ('00000000-0000-0000-0000-000000000001', 'DEMO Tenant', 'direct_company', 'starter');

INSERT INTO company (id, tenant_id, name, tax_number, is_active) VALUES
  ('00000000-0000-0000-0000-000000000010', 
   '00000000-0000-0000-0000-000000000001', 
   'Demo KKV Kft.', '12345678-2-13', true);

-- ============================================================================
-- Jogcímek főfoglalkozású alkalmazottra
-- ============================================================================

-- 0100: Havi bér — a legfontosabb jogcím
INSERT INTO wage_code (
  tenant_id, company_id, employment_kind, code, name, group_kind, is_system,
  rate_percent, tax_base_percent, is_pro_rated, is_fixed_amount, taxation_kind, regularity,
  applies_szocho, applies_tbj, applies_pension_contribution,
  applies_health_insurance_in_kind, applies_health_insurance_cash,
  applies_labor_market_contribution,
  is_payable, is_in_absence_pay_basis, included_in_payroll_export
) VALUES (
  '00000000-0000-0000-0000-000000000001', NULL, 'foglalkozas_fo',
  '0100', 'Havi bér - főfoglalkozású alkalmazott', 'regular_income', true,
  100, 100, true, false, 'consolidated', 'regular',
  true, true, true, true, true, true,
  true, true, true
);

-- 0103: Órabér
INSERT INTO wage_code (
  tenant_id, company_id, employment_kind, code, name, group_kind, is_system,
  rate_percent, tax_base_percent, is_pro_rated, taxation_kind, regularity, calculation_basis,
  applies_szocho, applies_tbj, applies_pension_contribution,
  applies_health_insurance_in_kind, applies_health_insurance_cash, applies_labor_market_contribution,
  is_payable, is_in_absence_pay_basis, included_in_payroll_export
) VALUES (
  '00000000-0000-0000-0000-000000000001', NULL, 'foglalkozas_fo',
  '0103', 'Órabér - főfoglalkozású alkalmazott', 'regular_income', true,
  100, 100, true, 'consolidated', 'regular', 'hourly_rate',
  true, true, true, true, true, true,
  true, true, true
);

-- 0001: Szabadság (fizetett távollét — bérjogcím-funkcióval)
INSERT INTO wage_code (
  tenant_id, company_id, employment_kind, code, name, group_kind, is_system,
  rate_percent, tax_base_percent, taxation_kind, regularity, calculation_basis,
  applies_szocho, applies_tbj, applies_pension_contribution,
  applies_health_insurance_in_kind, applies_health_insurance_cash, applies_labor_market_contribution,
  is_payable, is_in_absence_pay_basis, included_in_payroll_export
) VALUES (
  '00000000-0000-0000-0000-000000000001', NULL, 'foglalkozas_fo',
  '0001', 'Szabadság', 'regular_income', true,
  100, 100, 'consolidated', 'regular', 'absence_pay',
  true, true, true, true, true, true,
  true, false, true
);

-- 0002: Betegszabadság (70%-kal!)
INSERT INTO wage_code (
  tenant_id, company_id, employment_kind, code, name, group_kind, is_system,
  rate_percent, tax_base_percent, taxation_kind, regularity, calculation_basis,
  applies_szocho, applies_tbj, applies_pension_contribution,
  applies_health_insurance_in_kind, applies_health_insurance_cash, applies_labor_market_contribution,
  is_payable, included_in_payroll_export
) VALUES (
  '00000000-0000-0000-0000-000000000001', NULL, 'foglalkozas_fo',
  '0002', 'Betegszabadság', 'regular_income', true,
  70, 100, 'consolidated', 'regular', 'absence_pay',
  true, true, true, true, true, true,
  true, true
);

-- 0003: Ünnepnap (fizetett, ledolgozatlan)
INSERT INTO wage_code (
  tenant_id, company_id, employment_kind, code, name, group_kind, is_system,
  rate_percent, taxation_kind, regularity, calculation_basis,
  applies_szocho, applies_tbj, applies_pension_contribution,
  applies_health_insurance_in_kind, applies_health_insurance_cash, applies_labor_market_contribution,
  is_payable, included_in_payroll_export
) VALUES (
  '00000000-0000-0000-0000-000000000001', NULL, 'foglalkozas_fo',
  '0003', 'Ünnepnap', 'regular_income', true,
  100, 'consolidated', 'regular', 'absence_pay',
  true, true, true, true, true, true,
  true, true
);

-- 0200: Munkaszüneti napi pótlék
INSERT INTO wage_code (
  tenant_id, company_id, employment_kind, code, name, group_kind, is_system,
  rate_percent, tax_base_percent, taxation_kind, regularity,
  applies_szocho, applies_tbj, applies_pension_contribution,
  applies_health_insurance_in_kind, applies_health_insurance_cash, applies_labor_market_contribution,
  is_payable, included_in_payroll_export
) VALUES (
  '00000000-0000-0000-0000-000000000001', NULL, 'foglalkozas_fo',
  '0200', 'Munkaszüneti napi pótlék', 'overtime_supplement', true,
  100, 100, 'consolidated', 'regular',
  true, true, true, true, true, true,
  true, true
);

-- 0201: Éjszakai pótlék (15%)
INSERT INTO wage_code (
  tenant_id, company_id, employment_kind, code, name, group_kind, is_system,
  rate_percent, tax_base_percent, taxation_kind, regularity,
  applies_szocho, applies_tbj, applies_pension_contribution,
  applies_health_insurance_in_kind, applies_health_insurance_cash, applies_labor_market_contribution,
  is_payable, included_in_payroll_export
) VALUES (
  '00000000-0000-0000-0000-000000000001', NULL, 'foglalkozas_fo',
  '0201', 'Éjszakai pótlék', 'overtime_supplement', true,
  115, 100, 'consolidated', 'regular',
  true, true, true, true, true, true,
  true, true
);

-- 0202: Túlóra 50%
INSERT INTO wage_code (
  tenant_id, company_id, employment_kind, code, name, group_kind, is_system,
  rate_percent, tax_base_percent, taxation_kind, regularity,
  applies_szocho, applies_tbj, applies_pension_contribution,
  applies_health_insurance_in_kind, applies_health_insurance_cash, applies_labor_market_contribution,
  is_payable, included_in_payroll_export
) VALUES (
  '00000000-0000-0000-0000-000000000001', NULL, 'foglalkozas_fo',
  '0202', 'Túlóra 50%', 'overtime_supplement', true,
  150, 100, 'consolidated', 'regular',
  true, true, true, true, true, true,
  true, true
);

-- 0203: Túlóra 100% (ünnepnapon)
INSERT INTO wage_code (
  tenant_id, company_id, employment_kind, code, name, group_kind, is_system,
  rate_percent, tax_base_percent, taxation_kind, regularity,
  applies_szocho, applies_tbj, applies_pension_contribution,
  applies_health_insurance_in_kind, applies_health_insurance_cash, applies_labor_market_contribution,
  is_payable, included_in_payroll_export
) VALUES (
  '00000000-0000-0000-0000-000000000001', NULL, 'foglalkozas_fo',
  '0203', 'Túlóra 100% (ünnepnap)', 'overtime_supplement', true,
  200, 100, 'consolidated', 'regular',
  true, true, true, true, true, true,
  true, true
);

-- 0300: Nyelvpótlék
INSERT INTO wage_code (
  tenant_id, company_id, employment_kind, code, name, group_kind, is_system,
  rate_percent, tax_base_percent, taxation_kind, regularity,
  applies_szocho, applies_tbj, applies_pension_contribution,
  applies_health_insurance_in_kind, applies_health_insurance_cash, applies_labor_market_contribution,
  is_payable, included_in_payroll_export
) VALUES (
  '00000000-0000-0000-0000-000000000001', NULL, 'foglalkozas_fo',
  '0300', 'Nyelvpótlék', 'overtime_supplement', true,
  100, 100, 'consolidated', 'regular',
  true, true, true, true, true, true,
  true, true
);

-- 0301: Veszélyességi pótlék
INSERT INTO wage_code (
  tenant_id, company_id, employment_kind, code, name, group_kind, is_system,
  rate_percent, taxation_kind, regularity,
  applies_szocho, applies_tbj, applies_pension_contribution,
  applies_health_insurance_in_kind, applies_health_insurance_cash, applies_labor_market_contribution,
  is_payable, included_in_payroll_export
) VALUES (
  '00000000-0000-0000-0000-000000000001', NULL, 'foglalkozas_fo',
  '0301', 'Veszélyességi pótlék', 'overtime_supplement', true,
  100, 'consolidated', 'regular',
  true, true, true, true, true, true,
  true, true
);

-- 0400: Jutalom (nem rendszeres jövedelem!)
INSERT INTO wage_code (
  tenant_id, company_id, employment_kind, code, name, group_kind, is_system,
  rate_percent, tax_base_percent, taxation_kind, regularity,
  applies_szocho, applies_tbj, applies_pension_contribution,
  applies_health_insurance_in_kind, applies_health_insurance_cash, applies_labor_market_contribution,
  is_payable, included_in_payroll_export
) VALUES (
  '00000000-0000-0000-0000-000000000001', NULL, 'foglalkozas_fo',
  '0400', 'Jutalom', 'non_regular_income', true,
  100, 100, 'consolidated', 'non_regular',
  true, true, true, true, true, true,
  true, true
);

-- 0401: Prémium
INSERT INTO wage_code (
  tenant_id, company_id, employment_kind, code, name, group_kind, is_system,
  rate_percent, tax_base_percent, taxation_kind, regularity,
  applies_szocho, applies_tbj, applies_pension_contribution,
  applies_health_insurance_in_kind, applies_health_insurance_cash, applies_labor_market_contribution,
  is_payable, included_in_payroll_export
) VALUES (
  '00000000-0000-0000-0000-000000000001', NULL, 'foglalkozas_fo',
  '0401', '13. havi prémium', 'non_regular_income', true,
  100, 100, 'consolidated', 'non_regular',
  true, true, true, true, true, true,
  true, true
);

-- 0500: Étkezési utalvány (béren kívüli juttatás — NEM kifizetendő pénzben!)
INSERT INTO wage_code (
  tenant_id, company_id, employment_kind, code, name, group_kind, is_system,
  rate_percent, taxation_kind, regularity,
  is_in_kind_benefit, is_payable, included_in_payroll_export,
  applies_szocho, applies_health_contribution
) VALUES (
  '00000000-0000-0000-0000-000000000001', NULL, 'foglalkozas_fo',
  '0500', 'SZÉP-kártya juttatás', 'other_taxable_payment', true,
  100, 'consolidated', 'non_regular',
  true, false, true,
  true, true
);

-- 0600: Albérleti hozzájárulás
INSERT INTO wage_code (
  tenant_id, company_id, employment_kind, code, name, group_kind, is_system,
  rate_percent, taxation_kind, regularity,
  is_payable, included_in_payroll_export,
  applies_szocho, applies_tbj, applies_pension_contribution,
  applies_health_insurance_in_kind, applies_health_insurance_cash, applies_labor_market_contribution
) VALUES (
  '00000000-0000-0000-0000-000000000001', NULL, 'foglalkozas_fo',
  '0600', 'Albérleti hozzájárulás', 'other_taxable_payment', true,
  100, 'consolidated', 'regular',
  true, true,
  true, true, true, true, true, true
);

-- ============================================================================
-- Levonások / letiltások
-- ============================================================================

-- 0900: Gyermektartás
INSERT INTO wage_code (
  tenant_id, company_id, employment_kind, code, name, group_kind, is_system,
  is_payable, is_deductible_from_payable, included_in_payroll_export
) VALUES (
  '00000000-0000-0000-0000-000000000001', NULL, 'foglalkozas_fo',
  '0900', 'Gyermektartás', 'deduction', true,
  false, true, true
);

-- 0901: Érdekképviseleti tagdíj
INSERT INTO wage_code (
  tenant_id, company_id, employment_kind, code, name, group_kind, is_system,
  is_payable, is_deductible_from_payable, included_in_payroll_export
) VALUES (
  '00000000-0000-0000-0000-000000000001', NULL, 'foglalkozas_fo',
  '0901', 'Érdekképviseleti tagdíj', 'deduction', true,
  false, true, true
);

-- 0909: Letiltás (általános)
INSERT INTO wage_code (
  tenant_id, company_id, employment_kind, code, name, group_kind, is_system,
  is_payable, is_deductible_from_payable, included_in_payroll_export
) VALUES (
  '00000000-0000-0000-0000-000000000001', NULL, 'foglalkozas_fo',
  '0909', 'Letiltás', 'deduction', true,
  false, true, true
);

-- 0957: Bérelőleg levonása
INSERT INTO wage_code (
  tenant_id, company_id, employment_kind, code, name, group_kind, is_system,
  is_payable, is_deductible_from_payable, included_in_payroll_export
) VALUES (
  '00000000-0000-0000-0000-000000000001', NULL, 'foglalkozas_fo',
  '0957', 'Bérelőleg levonása', 'deduction', true,
  false, true, true
);

-- 0999: Kerekítés 5/10 Ft-ra (rendszer-jogcím — nem manuálisan rögzítendő!)
INSERT INTO wage_code (
  tenant_id, company_id, employment_kind, code, name, group_kind, is_system,
  is_payable, is_deductible_from_payable, included_in_payroll_export
) VALUES (
  '00000000-0000-0000-0000-000000000001', NULL, 'foglalkozas_fo',
  '0999', 'Kerekítés 5 Ft-ra és 10 Ft-ra', 'deduction', true,
  false, true, true
);

-- ============================================================================
-- Szabadság-típusok (time_off_type)
-- ============================================================================

INSERT INTO time_off_type (tenant_id, code, name, is_pro_rated_for_partial_year, is_paid) VALUES
  ('00000000-0000-0000-0000-000000000001', 'EVES_ALAP',     'Éves alapszabadság',                            true,  true),
  ('00000000-0000-0000-0000-000000000001', 'POT_GYERMEK',   'Pótszabadság gyermek után',                     false, true),
  ('00000000-0000-0000-0000-000000000001', 'POT_KOR',       'Életkor szerinti pótszabadság',                 false, true),
  ('00000000-0000-0000-0000-000000000001', 'POT_FIATAL',    'Pótszabadság fiatal munkavállalónak',           false, true),
  ('00000000-0000-0000-0000-000000000001', 'POT_FOGY',      'Pótszabadság fogyatékos munkavállalónak',       false, true),
  ('00000000-0000-0000-0000-000000000001', 'BETEGSZ',       'Betegszabadság (max 15 nap)',                   false, true),
  ('00000000-0000-0000-0000-000000000001', 'TAPPENZ',       'Táppénz',                                       false, false),
  ('00000000-0000-0000-0000-000000000001', 'GYED',          'GYED',                                          false, false),
  ('00000000-0000-0000-0000-000000000001', 'GYES',          'GYES',                                          false, false),
  ('00000000-0000-0000-0000-000000000001', 'APASZ',         'Apa szabadság',                                 false, true),
  ('00000000-0000-0000-0000-000000000001', 'TEMETESI',      'Temetési szabadság',                            false, true),
  ('00000000-0000-0000-0000-000000000001', 'TANULM',        'Tanulmányi szabadság',                          false, true),
  ('00000000-0000-0000-0000-000000000001', 'FIZNELKULI',    'Fizetés nélküli szabadság',                     false, false);

-- ============================================================================
-- Példa dolgozó és jogviszony (DEMO)
-- ============================================================================
INSERT INTO employee (
  id, tenant_id, company_id, personnel_number,
  last_name, first_name, mother_name,
  birth_place, birth_date, gender,
  tax_id, social_security_id,
  permanent_postal_code, permanent_city, permanent_street_name, permanent_house_number,
  email, payslip_email_enabled
) VALUES (
  '00000000-0000-0000-0000-000000000100',
  '00000000-0000-0000-0000-000000000001',
  '00000000-0000-0000-0000-000000000010',
  '0001',
  'Kovács', 'József', 'Szabó Erzsébet',
  'Budapest', '1985-06-09', 'male',
  '8372123454', '123-456-789',
  '1234', 'Budapest', 'Petőfi Sándor utca', '48',
  'kovacs.jozsef@example.hu', true
);

INSERT INTO employment (
  id, tenant_id, employee_id, kind, start_date,
  income_type, contract_type, weekly_hours, agreed_wage,
  apply_minimum_wage, pay_via_transfer
) VALUES (
  '00000000-0000-0000-0000-000000000200',
  '00000000-0000-0000-0000-000000000001',
  '00000000-0000-0000-0000-000000000100',
  'foglalkozas_fo', '2024-01-01',
  'monthly_salary', 'indefinite', 40, 450000,
  true, true
);

-- Hozzárendeljük a havi bér jogcímet a bértörzshöz
INSERT INTO wage_code_assignment (tenant_id, employment_id, wage_code_id, default_amount, valid_from)
SELECT 
  '00000000-0000-0000-0000-000000000001',
  '00000000-0000-0000-0000-000000000200',
  id,
  450000,
  '2024-01-01'
FROM wage_code 
WHERE code = '0100' AND tenant_id = '00000000-0000-0000-0000-000000000001';

COMMIT;
