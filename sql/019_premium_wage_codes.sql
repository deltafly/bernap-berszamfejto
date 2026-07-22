-- ============================================================================
-- Migration 019: Hiányzó bérpótlék-jogcímek (Mt. 140-145 §)
-- ============================================================================
-- A v1.0-as wage_code-katalógus nem tartalmazta a következő, jogszabály által
-- előírt pótlékokat. Bár a kalkulátor-logika (services/wage_premiums.py)
-- létezett, a jogcím-katalógusban nem volt mappolt érték — ezért a havi
-- számfejtés ezeket nem tudta automatikusan rögzíteni.
--
-- Új jogcímek:
--   0204  Vasárnapi pótlék         (Mt. 140 § — 50%, áltl. üzemek)
--   0205  Műszakpótlék             (Mt. 143 § — 30%, du./éjjeli műszak)
--   0206  Készenléti díj           (Mt. 144 § — 25%)
--   0207  Ügyeleti díj             (Mt. 144 § — 50%)
--   0208  Túlóra-átalány           (Mt. 145 §)
--
-- Megjegyzés: a `rate_percent` itt nem a pótlék-mértéket jelöli, hanem a
-- pótlék-számítás bázis-órabérre vetített szorzóját, ahogy a katalógusban
-- a 0200–0203 sornál is megszokott. A tényleges pótlék-számolást a
-- `services/wage_premiums.py` modul végzi; ezek a jogcímek a kalkuláció
-- eredményének könyvelésére szolgálnak.
--
-- A migráció idempotens (`ON CONFLICT DO NOTHING`-gel), nem fail-el
-- újra-futtatáskor.
-- ============================================================================

BEGIN;

-- 0204: Vasárnapi pótlék (Mt. 140 §, általános szabályok szerint 50%)
INSERT INTO wage_code (
  tenant_id, company_id, employment_kind, code, name, group_kind, is_system,
  rate_percent, tax_base_percent, taxation_kind, regularity,
  applies_szocho, applies_tbj, applies_pension_contribution,
  applies_health_insurance_in_kind, applies_health_insurance_cash, applies_labor_market_contribution,
  is_payable, included_in_payroll_export
) VALUES (
  '00000000-0000-0000-0000-000000000001', NULL, 'foglalkozas_fo',
  '0204', 'Vasárnapi pótlék', 'overtime_supplement', true,
  150, 100, 'consolidated', 'regular',
  true, true, true, true, true, true,
  true, true
) ON CONFLICT DO NOTHING;

-- 0205: Műszakpótlék (Mt. 143 § — délutáni/éjjeli műszak, 30%)
INSERT INTO wage_code (
  tenant_id, company_id, employment_kind, code, name, group_kind, is_system,
  rate_percent, tax_base_percent, taxation_kind, regularity,
  applies_szocho, applies_tbj, applies_pension_contribution,
  applies_health_insurance_in_kind, applies_health_insurance_cash, applies_labor_market_contribution,
  is_payable, included_in_payroll_export
) VALUES (
  '00000000-0000-0000-0000-000000000001', NULL, 'foglalkozas_fo',
  '0205', 'Műszakpótlék', 'overtime_supplement', true,
  130, 100, 'consolidated', 'regular',
  true, true, true, true, true, true,
  true, true
) ON CONFLICT DO NOTHING;

-- 0206: Készenléti díj (Mt. 144 § — 25%)
INSERT INTO wage_code (
  tenant_id, company_id, employment_kind, code, name, group_kind, is_system,
  rate_percent, tax_base_percent, taxation_kind, regularity,
  applies_szocho, applies_tbj, applies_pension_contribution,
  applies_health_insurance_in_kind, applies_health_insurance_cash, applies_labor_market_contribution,
  is_payable, included_in_payroll_export
) VALUES (
  '00000000-0000-0000-0000-000000000001', NULL, 'foglalkozas_fo',
  '0206', 'Készenléti díj', 'overtime_supplement', true,
  125, 100, 'consolidated', 'regular',
  true, true, true, true, true, true,
  true, true
) ON CONFLICT DO NOTHING;

-- 0207: Ügyeleti díj (Mt. 144 § — munkahelyen tartózkodás-igényes, 50%)
INSERT INTO wage_code (
  tenant_id, company_id, employment_kind, code, name, group_kind, is_system,
  rate_percent, tax_base_percent, taxation_kind, regularity,
  applies_szocho, applies_tbj, applies_pension_contribution,
  applies_health_insurance_in_kind, applies_health_insurance_cash, applies_labor_market_contribution,
  is_payable, included_in_payroll_export
) VALUES (
  '00000000-0000-0000-0000-000000000001', NULL, 'foglalkozas_fo',
  '0207', 'Ügyeleti díj', 'overtime_supplement', true,
  150, 100, 'consolidated', 'regular',
  true, true, true, true, true, true,
  true, true
) ON CONFLICT DO NOTHING;

-- 0208: Túlóra-átalány (Mt. 145 § — havi átalány, fix tételes elszámolással)
INSERT INTO wage_code (
  tenant_id, company_id, employment_kind, code, name, group_kind, is_system,
  rate_percent, tax_base_percent, taxation_kind, regularity,
  applies_szocho, applies_tbj, applies_pension_contribution,
  applies_health_insurance_in_kind, applies_health_insurance_cash, applies_labor_market_contribution,
  is_payable, included_in_payroll_export
) VALUES (
  '00000000-0000-0000-0000-000000000001', NULL, 'foglalkozas_fo',
  '0208', 'Túlóra-átalány', 'overtime_supplement', true,
  100, 100, 'consolidated', 'regular',
  true, true, true, true, true, true,
  true, true
) ON CONFLICT DO NOTHING;

COMMIT;
