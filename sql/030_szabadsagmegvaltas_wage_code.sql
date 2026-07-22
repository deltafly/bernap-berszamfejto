-- ============================================================================
-- Szabadságmegváltás jogcím (Mt. 125. §) — kilépéskor a ki nem vett, időarányos
-- szabadság pénzbeli megváltása.
-- ============================================================================
-- Nem rendszeres jövedelem (SZJA + tb-járulék + szocho), mint a jutalom (0400),
-- DE `is_pro_rated = false`: a megváltás egy kész (kilépésig számolt) összeg, amit
-- a motor NEM arányosíthat a worked_days-szel — a kilépő hónap jellemzően csonka,
-- így a proráció hibás eredményt adna.
-- A pay_run_service a kilépő pay-runba automatikusan beinjektálja ezt a jogcímet a
-- maradék szabadságnapok × napi távolléti díj összeggel (services/vacation_payout).
--
-- A jogcímet MINDEN tenant-hoz felvesszük (a __SYSTEM_TEMPLATE__ sablonhoz is, így
-- az onboarding az új tenantokhoz is átmásolja), `NOT EXISTS` guarddal idempotensen.
-- ============================================================================

BEGIN;

INSERT INTO wage_code (
  tenant_id, company_id, employment_kind, code, name, group_kind, is_system,
  rate_percent, tax_base_percent, is_pro_rated, is_fixed_amount, taxation_kind, regularity,
  applies_szocho, applies_tbj, applies_pension_contribution,
  applies_health_insurance_in_kind, applies_health_insurance_cash, applies_labor_market_contribution,
  is_payable, included_in_payroll_export
)
SELECT
  t.id, NULL, 'foglalkozas_fo', '0402', 'Szabadságmegváltás (kilépéskor)', 'non_regular_income', true,
  100, 100, false, true, 'consolidated', 'non_regular',
  true, true, true, true, true, true,
  true, true
FROM tenant t
WHERE NOT EXISTS (
  SELECT 1 FROM wage_code wc
   WHERE wc.tenant_id = t.id AND wc.code = '0402'
);

COMMIT;
