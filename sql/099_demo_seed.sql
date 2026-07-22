-- ============================================================================
--  099_demo_seed.sql — Demó adatok telepítés után
-- ----------------------------------------------------------------------------
--  Egyetlen demó-tenant gazdag tartalommal hogy minden UI-funkció működjön
--  telepítés után azonnal.
--
--  Login: admin@demo.hu / test1234
-- ============================================================================

-- Idempotens: ha már létezik, nem ütközik
DO $$
DECLARE
    v_tenant_id uuid;
    v_admin_id uuid;
    v_eger_ep_id uuid;
    v_csillag_id uuid;
BEGIN
    -- 1. Tenant
    SELECT id INTO v_tenant_id FROM tenant WHERE name = 'Bornemissza Demo Iroda';
    IF v_tenant_id IS NULL THEN
        INSERT INTO tenant (name, kind, subscription_tier, max_employees)
        VALUES ('Bornemissza Demo Iroda', 'accounting_office'::tenant_kind, 'pro'::subscription_tier, 100)
        RETURNING id INTO v_tenant_id;
    END IF;

    -- 2. Admin user
    SELECT id INTO v_admin_id FROM app_user 
     WHERE tenant_id = v_tenant_id AND email = 'admin@demo.hu';
    IF v_admin_id IS NULL THEN
        INSERT INTO app_user (tenant_id, email, password_hash, display_name, language, is_active)
        VALUES (v_tenant_id, 'admin@demo.hu', '$argon2id$v=19$m=65536,t=3,p=4$3T+zdiDpuJ2zZvhZfO3NPQ$+qgHGm2Tx8xOP4qjjj7dxqLOELzR9dTsv8xFSBAm8QM', 'Demo Admin', 'hu', true)
        RETURNING id INTO v_admin_id;

        INSERT INTO user_role (user_id, tenant_id, role) VALUES
          (v_admin_id, v_tenant_id, 'tenant_admin'::app_role),
          (v_admin_id, v_tenant_id, 'hr_manager'::app_role),
          (v_admin_id, v_tenant_id, 'accountant'::app_role);
    END IF;

    -- 3. Két cég
    SELECT id INTO v_eger_ep_id FROM company 
     WHERE tenant_id = v_tenant_id AND tax_number = '98765434-2-10';
    IF v_eger_ep_id IS NULL THEN
        INSERT INTO company (
          tenant_id, name, tax_number, company_registry_number,
          address_postal_code, address_city, address_street_name, address_house_number,
          email, phone, bank_account, representative_name, representative_title, is_active
        )
        VALUES (
          v_tenant_id, 'Eger-Ép Demó Kft.', '98765434-2-10', '01-09-987654',
          '3300', 'Eger', 'Vár utca', '12',
          'iroda@eger-ep-demo.hu', '+36 36 555 1234',
          '11737007-12345678-00000000', 'Bornemissza Gergely', 'ügyvezető', true
        ) RETURNING id INTO v_eger_ep_id;
    END IF;

    SELECT id INTO v_csillag_id FROM company 
     WHERE tenant_id = v_tenant_id AND tax_number = '12345678-2-10';
    IF v_csillag_id IS NULL THEN
        INSERT INTO company (
          tenant_id, name, tax_number, company_registry_number,
          address_postal_code, address_city, address_street_name, address_house_number,
          email, phone, bank_account, representative_name, representative_title, is_active
        )
        VALUES (
          v_tenant_id, 'Egri Csillag Vendéglő Kft.', '12345678-2-10', '01-09-123456',
          '3300', 'Eger', 'Dobó tér', '5',
          'info@egricsillag.hu', '+36 36 555 5678',
          '11737007-87654321-00000000', 'Cecey Éva', 'ügyvezető', true
        ) RETURNING id INTO v_csillag_id;
    END IF;
    
    -- A többi (employees, employments, work_locations, cafeteria_*, wage_advance)
    -- a bin/seed-demo.py szkripten keresztül töltődik fel (Python-tól függő logika).
    
    RAISE NOTICE 'Tenant + admin + 2 cég létrejött. A többi seed-adathoz futtassuk: python bin/seed-demo.py';
END$$;
