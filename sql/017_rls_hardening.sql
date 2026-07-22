-- ============================================================================
--  017_rls_hardening.sql — RLS biztonsági megerősítés
-- ----------------------------------------------------------------------------
--  PROBLÉMA: A docker-compose alapból `postgres`/`payroll` user-rel csatlakozik
--  ami superuser/owner. A superuser és tábla-tulajdonos automatikusan
--  bypass-olja az RLS-t, ami biztonsági kockázat.
--
--  MEGOLDÁS:
--    1. FORCE ROW LEVEL SECURITY minden tenant-os táblán
--       → még a tábla tulajdonosa sem kerüli meg az RLS-t
--    2. Külön `payroll_app` user létrehozása RLS-bypass NÉLKÜL
--       → az alkalmazás kód innen csatlakozik
--
--  Ezt FONTOS futtatni production deployment előtt!
-- ============================================================================

DO $$
BEGIN
    -- Csak akkor csinálunk app-usert, ha még nem létezik
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'payroll_app') THEN
        EXECUTE 'CREATE ROLE payroll_app LOGIN PASSWORD ''CHANGE_ME_IN_PROD''';
        RAISE NOTICE 'payroll_app role created. CHANGE THE PASSWORD!';
    ELSE
        RAISE NOTICE 'payroll_app role already exists, skipping create';
    END IF;
END$$;

-- Granteljük a szükséges jogokat (NINCS bypass!)
GRANT USAGE ON SCHEMA public TO payroll_app;
GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO payroll_app;
GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO payroll_app;
ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO payroll_app;
ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT USAGE, SELECT ON SEQUENCES TO payroll_app;

-- Force RLS minden tenant-os táblán (a tábla-tulajdonos is RLS alatt van)
ALTER TABLE absence FORCE ROW LEVEL SECURITY;
ALTER TABLE bank FORCE ROW LEVEL SECURITY;
ALTER TABLE cafeteria_allocation FORCE ROW LEVEL SECURITY;
ALTER TABLE cafeteria_element FORCE ROW LEVEL SECURITY;
ALTER TABLE cafeteria_payment FORCE ROW LEVEL SECURITY;
ALTER TABLE carryover_data FORCE ROW LEVEL SECURITY;
ALTER TABLE company FORCE ROW LEVEL SECURITY;
ALTER TABLE cost_center FORCE ROW LEVEL SECURITY;
ALTER TABLE dependent FORCE ROW LEVEL SECURITY;
ALTER TABLE employee FORCE ROW LEVEL SECURITY;
ALTER TABLE employment FORCE ROW LEVEL SECURITY;
ALTER TABLE family_allowance_setting FORCE ROW LEVEL SECURITY;
ALTER TABLE health_insurance_payout FORCE ROW LEVEL SECURITY;
ALTER TABLE nav_submission FORCE ROW LEVEL SECURITY;
ALTER TABLE nfc_tag FORCE ROW LEVEL SECURITY;
ALTER TABLE pay_run FORCE ROW LEVEL SECURITY;
ALTER TABLE pay_run_calculation FORCE ROW LEVEL SECURITY;
ALTER TABLE pay_run_deduction FORCE ROW LEVEL SECURITY;
ALTER TABLE pay_run_income FORCE ROW LEVEL SECURITY;
ALTER TABLE pay_run_non_regular FORCE ROW LEVEL SECURITY;
ALTER TABLE pay_run_overtime FORCE ROW LEVEL SECURITY;
ALTER TABLE pay_run_paid_absence_day FORCE ROW LEVEL SECURITY;
ALTER TABLE pay_run_special_payment FORCE ROW LEVEL SECURITY;
ALTER TABLE pay_run_supplement FORCE ROW LEVEL SECURITY;
ALTER TABLE pay_run_warning FORCE ROW LEVEL SECURITY;
ALTER TABLE payslip FORCE ROW LEVEL SECURITY;
ALTER TABLE payslip_delivery FORCE ROW LEVEL SECURITY;
ALTER TABLE pension_fund FORCE ROW LEVEL SECURITY;
ALTER TABLE pension_fund_membership FORCE ROW LEVEL SECURITY;
ALTER TABLE personal_tax_credit FORCE ROW LEVEL SECURITY;
ALTER TABLE qr_code FORCE ROW LEVEL SECURITY;
ALTER TABLE shift_assignment FORCE ROW LEVEL SECURITY;
ALTER TABLE shift_pattern FORCE ROW LEVEL SECURITY;
ALTER TABLE time_entry FORCE ROW LEVEL SECURITY;
ALTER TABLE time_off_entitlement FORCE ROW LEVEL SECURITY;
ALTER TABLE time_off_request FORCE ROW LEVEL SECURITY;
ALTER TABLE time_off_type FORCE ROW LEVEL SECURITY;
ALTER TABLE time_sheet_day FORCE ROW LEVEL SECURITY;
ALTER TABLE wage_advance FORCE ROW LEVEL SECURITY;
ALTER TABLE wage_code FORCE ROW LEVEL SECURITY;
ALTER TABLE wage_code_assignment FORCE ROW LEVEL SECURITY;
ALTER TABLE work_location FORCE ROW LEVEL SECURITY;
ALTER TABLE work_schedule FORCE ROW LEVEL SECURITY;

-- A SET LOCAL app.current_tenant_id-t a payroll_app user is használhassa
-- (a current_tenant_id() függvénynek dolgoznia kell vele)

COMMENT ON ROLE payroll_app IS
  'Az alkalmazás kódjának dedikált user-e. Nincs BYPASSRLS, az RLS érvényesül rá.';
