-- ============================================================================
-- 006_seed_pay_run_demo.sql
-- ----------------------------------------------------------------------------
-- Egy konkrét pay_run snapshot Kovács Józsefnek 2026.01-re.
-- Ezt nem hardcoded "demo bérlap"-nak szánjuk — ez egy ÉLŐ DB-rekord, amire
-- az endpoint hivatkozni tud. Élesben a payroll_engine fogja generálni.
-- ============================================================================

DO $body$
DECLARE
  v_tenant_id   uuid;
  v_company_id  uuid;
  v_employee_id uuid;
  v_employment_id uuid;
  v_pay_run_id  uuid;
  v_alapber_id  uuid;  -- 'Alapbér havi' wage_code id
  v_tulora_id   uuid;
  v_muszak_id   uuid;
BEGIN
  SELECT id INTO v_tenant_id FROM tenant WHERE name = 'DEMO Tenant';
  SELECT id INTO v_company_id FROM company WHERE tenant_id = v_tenant_id AND name = 'Demo KKV Kft.';
  SELECT id INTO v_employee_id FROM employee
    WHERE company_id = v_company_id AND personnel_number = '0001';
  SELECT id INTO v_employment_id FROM employment WHERE employee_id = v_employee_id LIMIT 1;

  IF v_employee_id IS NULL OR v_employment_id IS NULL THEN
    RAISE EXCEPTION 'Hiányzó alaprekord: tenant=%, company=%, employee=%, employment=%',
      v_tenant_id, v_company_id, v_employee_id, v_employment_id;
  END IF;

  -- A wage_code rekordok közül megkeressük az alapbér / túlóra / pótlék kódokat
  -- a 003-as seed alapján.
  SELECT id INTO v_alapber_id  FROM wage_code WHERE tenant_id = v_tenant_id AND code = '0100';  -- Havi bér
  SELECT id INTO v_tulora_id   FROM wage_code WHERE tenant_id = v_tenant_id AND code = '0202';  -- Túlóra 50%
  SELECT id INTO v_muszak_id   FROM wage_code WHERE tenant_id = v_tenant_id AND code = '0201';  -- Éjszakai pótlék

  -- Indexáló ha még nincs pay_run erre az időszakra
  PERFORM 1 FROM pay_run
    WHERE tenant_id = v_tenant_id
      AND company_id = v_company_id
      AND employment_id = v_employment_id
      AND period_year = 2026 AND period_month = 1;
  IF FOUND THEN
    RAISE NOTICE 'pay_run már létezik 2026.01-re Kovács Józsefre, kihagyom';
    RETURN;
  END IF;

  -- 1) pay_run létrehozása
  INSERT INTO pay_run (
    tenant_id, company_id, employment_id, period_year, period_month,
    payment_date, state, notes
  ) VALUES (
    v_tenant_id, v_company_id, v_employment_id, 2026, 1,
    DATE '2026-02-10', 'finalized',
    'Bemutató pay_run a payslip-PDF endpoint integrációs tesztjéhez.'
  )
  RETURNING id INTO v_pay_run_id;

  -- 2) pay_run_income — a jogcímek tételei
  IF v_alapber_id IS NOT NULL THEN
    INSERT INTO pay_run_income (tenant_id, pay_run_id, wage_code_id,
                                 original_amount, calculated_amount, tax_base_amount)
      VALUES (v_tenant_id, v_pay_run_id, v_alapber_id, 450000, 450000, 450000);
  END IF;
  IF v_tulora_id IS NOT NULL THEN
    INSERT INTO pay_run_income (tenant_id, pay_run_id, wage_code_id,
                                 original_amount, calculated_amount, tax_base_amount)
      VALUES (v_tenant_id, v_pay_run_id, v_tulora_id, 30910, 30910, 30910);
  END IF;
  IF v_muszak_id IS NOT NULL THEN
    INSERT INTO pay_run_income (tenant_id, pay_run_id, wage_code_id,
                                 original_amount, calculated_amount, tax_base_amount)
      VALUES (v_tenant_id, v_pay_run_id, v_muszak_id, 18000, 18000, 18000);
  END IF;

  -- 3) pay_run_calculation aggregátum
  -- 498 910 bruttó, családi kedv. 266 660, adóalap 232 250
  -- SZJA 15% = 34 838 (lekerek 34 840)
  -- TBJ 18.5% × 498 910 = 92 298
  -- SZHO 13% × 498 910 = 64 858
  -- Nettó = 498 910 - 34 838 - 92 298 = 371 774
  INSERT INTO pay_run_calculation (
    tenant_id, pay_run_id, revision,
    wage_income, other_income, paid_absence_amount, in_kind_benefit,
    consolidated_income, regular_income, non_regular_income,
    consolidated_tax_base, regular_tax_base,
    family_allowance_used, family_contribution_credit_used
  ) VALUES (
    v_tenant_id, v_pay_run_id, 1,
    498910, 0, 0, 0,
    498910, 498910, 0,
    232250, 232250,
    266660, 0
  );

  RAISE NOTICE 'Pay_run snapshot létrehozva: %', v_pay_run_id;
END
$body$ LANGUAGE plpgsql;
