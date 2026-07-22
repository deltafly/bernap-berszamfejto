-- ============================================================================
-- Munkaerő-nyilvántartó & Bérszámfejtő SaaS
-- Initial schema — Phase 1+2 (Identity, Master Data, Time Attendance, Payroll core)
-- PostgreSQL 16+
-- ============================================================================
-- Convention:
--   * snake_case oszlopnevek
--   * angol nevek mindenhol, kivéve magyar-specifikus üzleti enum-értékek
--   * minden timestamp UTC-ben (timestamptz)
--   * minden pénz numeric(15,2)
--   * minden százalék numeric(7,4) — 18.5000 = 18.5%
--   * minden táblán: id, tenant_id, created_at, updated_at, deleted_at
-- ============================================================================

BEGIN;

-- ------------------------------------------------------------
-- Extensions
-- ------------------------------------------------------------
CREATE EXTENSION IF NOT EXISTS "pgcrypto";          -- gen_random_uuid()
CREATE EXTENSION IF NOT EXISTS "btree_gist";        -- exclusion constraints
CREATE EXTENSION IF NOT EXISTS "pg_trgm";           -- fuzzy name search

-- ------------------------------------------------------------
-- Helper: updated_at trigger function
-- ------------------------------------------------------------
CREATE OR REPLACE FUNCTION trg_set_updated_at() RETURNS TRIGGER
LANGUAGE plpgsql AS $$
BEGIN
  NEW.updated_at := now();
  RETURN NEW;
END;
$$;

-- ============================================================================
-- 1. IDENTITY & TENANCY
-- ============================================================================

CREATE TYPE tenant_kind AS ENUM ('direct_company', 'accounting_office');
CREATE TYPE subscription_tier AS ENUM ('free', 'starter', 'pro', 'enterprise');
CREATE TYPE app_role AS ENUM (
  'super_admin',     -- a SaaS üzemeltetője
  'tenant_admin',    -- tenant-szintű admin (egész könyvelőiroda)
  'hr_manager',      -- HR-feladatok, szabadság-jóváhagyás
  'accountant',      -- könyvelő, csak bér adatokat lát
  'manager',         -- csapatvezető, saját csapatát látja
  'employee'         -- dolgozó, saját adatait
);
CREATE TYPE language AS ENUM ('hu', 'en');

CREATE TABLE tenant (
  id                          uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  name                        varchar(200) NOT NULL,
  kind                        tenant_kind NOT NULL,
  subscription_tier           subscription_tier NOT NULL DEFAULT 'free',
  subscription_active_until   date,
  max_employees               integer NOT NULL DEFAULT 5,
  created_at                  timestamptz NOT NULL DEFAULT now(),
  updated_at                  timestamptz NOT NULL DEFAULT now()
);
CREATE TRIGGER trg_tenant_updated BEFORE UPDATE ON tenant FOR EACH ROW EXECUTE FUNCTION trg_set_updated_at();

CREATE TABLE app_user (
  id                  uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id           uuid NOT NULL REFERENCES tenant(id),
  email               varchar(200),
  phone_e164          varchar(20),
  password_hash       varchar(255),  -- argon2id; null ha csak SMS OTP-vel jön be
  display_name        varchar(200) NOT NULL,
  language            language NOT NULL DEFAULT 'hu',
  is_active           boolean NOT NULL DEFAULT true,
  last_login_at       timestamptz,
  failed_login_count  integer NOT NULL DEFAULT 0,
  created_at          timestamptz NOT NULL DEFAULT now(),
  updated_at          timestamptz NOT NULL DEFAULT now(),
  deleted_at          timestamptz,
  CONSTRAINT chk_user_contact CHECK (email IS NOT NULL OR phone_e164 IS NOT NULL)
);
CREATE UNIQUE INDEX idx_user_tenant_email ON app_user(tenant_id, lower(email)) WHERE email IS NOT NULL AND deleted_at IS NULL;
CREATE UNIQUE INDEX idx_user_tenant_phone ON app_user(tenant_id, phone_e164) WHERE phone_e164 IS NOT NULL AND deleted_at IS NULL;
CREATE TRIGGER trg_user_updated BEFORE UPDATE ON app_user FOR EACH ROW EXECUTE FUNCTION trg_set_updated_at();

-- User-role mapping (sok-a-sokhoz)
CREATE TABLE user_role (
  id          uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id     uuid NOT NULL REFERENCES app_user(id) ON DELETE CASCADE,
  tenant_id   uuid NOT NULL REFERENCES tenant(id),
  company_id  uuid,                  -- nullable, ha tenant-szintű
  role        app_role NOT NULL,
  created_at  timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX idx_user_role_user ON user_role(user_id);
CREATE INDEX idx_user_role_tenant ON user_role(tenant_id);

-- ============================================================================
-- 2. COMPANY MASTER DATA
-- ============================================================================

CREATE TABLE company (
  id                         uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id                  uuid NOT NULL REFERENCES tenant(id),
  name                       varchar(200) NOT NULL,
  tax_number                 varchar(13),                          -- 12345678-1-23
  tax_id                     varchar(10),                          -- egyéni vállalkozónál
  social_security_id         varchar(20),                          -- TB törzsszám
  contribution_id            varchar(20),                          -- járulékazonosító
  ksh_number                 varchar(20),
  teaor_code                 varchar(10),
  company_registry_number    varchar(30),                          -- cégjegyzékszám
  -- cím
  address_postal_code        varchar(10),
  address_city               varchar(100),
  address_street_type        varchar(50),                          -- "utca", "tér", "út"
  address_street_name        varchar(200),
  address_house_number       varchar(20),
  address_building           varchar(20),
  address_staircase          varchar(20),
  address_floor              varchar(20),
  address_door               varchar(20),
  --
  bank_account               varchar(34),                          -- bér-átutaláshoz
  email                      varchar(200),
  phone                      varchar(50),
  is_active                  boolean NOT NULL DEFAULT true,        -- inaktív cég nem kerül csoportos számfejtésbe
  is_self_employed           boolean NOT NULL DEFAULT false,       -- "Vállalkozó" flag
  is_accounting_office       boolean NOT NULL DEFAULT false,
  default_pdf_directory      text,
  notes                      text,
  created_at                 timestamptz NOT NULL DEFAULT now(),
  updated_at                 timestamptz NOT NULL DEFAULT now(),
  deleted_at                 timestamptz
);
CREATE INDEX idx_company_tenant ON company(tenant_id) WHERE deleted_at IS NULL;
CREATE INDEX idx_company_name ON company USING gin(name gin_trgm_ops);
CREATE TRIGGER trg_company_updated BEFORE UPDATE ON company FOR EACH ROW EXECUTE FUNCTION trg_set_updated_at();

CREATE TABLE cost_center (
  id          uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id   uuid NOT NULL REFERENCES tenant(id),
  company_id  uuid NOT NULL REFERENCES company(id),
  code        varchar(20) NOT NULL,
  name        varchar(200) NOT NULL,
  is_active   boolean NOT NULL DEFAULT true,
  created_at  timestamptz NOT NULL DEFAULT now(),
  deleted_at  timestamptz
);
CREATE UNIQUE INDEX idx_cost_center_company_code ON cost_center(company_id, code) WHERE deleted_at IS NULL;

CREATE TABLE bank (
  id          uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id   uuid NOT NULL REFERENCES tenant(id),
  code        varchar(20) NOT NULL,
  name        varchar(200) NOT NULL,
  swift_bic   varchar(11),
  is_active   boolean NOT NULL DEFAULT true,
  created_at  timestamptz NOT NULL DEFAULT now()
);
CREATE UNIQUE INDEX idx_bank_tenant_code ON bank(tenant_id, code);

CREATE TYPE pension_fund_kind AS ENUM (
  'mandatory_pension',     -- kötelező nyugdíjpénztár (MNYP)
  'voluntary_pension',     -- önkéntes nyugdíjpénztár
  'voluntary_health',      -- önkéntes kölcsönös eg.bizt. pénztár
  'voluntary_aid'          -- önkéntes önsegélyező pénztár
);

CREATE TABLE pension_fund (
  id            uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id     uuid NOT NULL REFERENCES tenant(id),
  kind          pension_fund_kind NOT NULL,
  name          varchar(200) NOT NULL,
  bank_account  varchar(34),
  is_active     boolean NOT NULL DEFAULT true,
  created_at    timestamptz NOT NULL DEFAULT now()
);

-- ============================================================================
-- 3. WORKFORCE MASTER DATA
-- ============================================================================

CREATE TYPE gender AS ENUM ('male', 'female');
CREATE TYPE education_level AS ENUM (
  'primary', 'secondary_general', 'vocational', 'high_school', 
  'college', 'university', 'phd'
);

CREATE TABLE employee (
  id                    uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id             uuid NOT NULL REFERENCES tenant(id),
  company_id            uuid NOT NULL REFERENCES company(id),
  user_id               uuid REFERENCES app_user(id),  -- csak ha bejelentkezik
  personnel_number      varchar(20),                   -- "törzsszám"
  -- személyes
  last_name             varchar(100) NOT NULL,
  first_name            varchar(100) NOT NULL,
  middle_name           varchar(100),
  birth_name            varchar(200),
  mother_name           varchar(200),
  birth_place           varchar(100),
  birth_date            date,
  gender                gender,
  -- azonosítók
  tax_id                varchar(10),                   -- adóazonosító jel
  social_security_id    varchar(11),                   -- TAJ szám (formázott: 123-456-789)
  id_card_number        varchar(20),
  passport_number       varchar(20),
  pension_id            varchar(20),                   -- nyugdíjas törzsszám
  nationality_2012      varchar(3),
  education             education_level,
  -- állandó lakcím
  permanent_postal_code     varchar(10),
  permanent_city            varchar(100),
  permanent_street_type     varchar(50),
  permanent_street_name     varchar(200),
  permanent_house_number    varchar(20),
  permanent_building        varchar(20),
  permanent_staircase       varchar(20),
  permanent_floor           varchar(20),
  permanent_door            varchar(20),
  -- ideiglenes lakcím
  temporary_postal_code     varchar(10),
  temporary_city            varchar(100),
  temporary_street_type     varchar(50),
  temporary_street_name     varchar(200),
  temporary_house_number    varchar(20),
  -- kapcsolat & banki
  bank_id                   uuid REFERENCES bank(id),
  bank_account              varchar(34),
  email                     varchar(200),
  phone_e164                varchar(20),
  payslip_email_enabled     boolean NOT NULL DEFAULT false,
  --
  is_active                 boolean NOT NULL DEFAULT true,
  notes                     text,
  created_at                timestamptz NOT NULL DEFAULT now(),
  updated_at                timestamptz NOT NULL DEFAULT now(),
  deleted_at                timestamptz
);
CREATE UNIQUE INDEX idx_employee_company_personnel ON employee(company_id, personnel_number) WHERE personnel_number IS NOT NULL AND deleted_at IS NULL;
CREATE INDEX idx_employee_tenant_company ON employee(tenant_id, company_id) WHERE deleted_at IS NULL;
CREATE INDEX idx_employee_full_name ON employee USING gin((last_name || ' ' || first_name) gin_trgm_ops);
CREATE INDEX idx_employee_tax_id ON employee(tax_id) WHERE tax_id IS NOT NULL;
CREATE TRIGGER trg_employee_updated BEFORE UPDATE ON employee FOR EACH ROW EXECUTE FUNCTION trg_set_updated_at();

-- Eltartottak
CREATE TYPE dependent_kind AS ENUM (
  'child_eligible',          -- kedvezményezett gyermek
  'child_non_eligible',      -- nem kedvezményezett (de eltartott — pl. 25 év feletti)
  'disabled_dependent',      -- súlyos fogyatékos eltartott
  'other'
);

CREATE TABLE dependent (
  id                      uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id               uuid NOT NULL REFERENCES tenant(id),
  employee_id             uuid NOT NULL REFERENCES employee(id) ON DELETE CASCADE,
  last_name               varchar(100) NOT NULL,
  first_names             varchar(200) NOT NULL,
  tax_id                  varchar(10),
  birth_place             varchar(100),
  birth_date              date,
  kind                    dependent_kind NOT NULL,
  eligibility_title_code  varchar(20),     -- NAV-listából
  eligibility_quality_code varchar(20),    -- NAV-listából (eltartotti minőség)
  created_at              timestamptz NOT NULL DEFAULT now(),
  deleted_at              timestamptz
);
CREATE INDEX idx_dependent_employee ON dependent(employee_id) WHERE deleted_at IS NULL;

-- Családi kedvezmény havi rácson (havonta változhat)
CREATE TABLE family_allowance_setting (
  id                       uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id                uuid NOT NULL REFERENCES tenant(id),
  employee_id              uuid NOT NULL REFERENCES employee(id) ON DELETE CASCADE,
  tax_year                 smallint NOT NULL,
  month                    smallint NOT NULL CHECK (month BETWEEN 1 AND 12),
  eligible_count           smallint NOT NULL DEFAULT 0,
  non_eligible_count       smallint NOT NULL DEFAULT 0,
  shared_used_amount       numeric(12,2) NOT NULL DEFAULT 0,
  actual_used_amount       numeric(12,2) NOT NULL DEFAULT 0,
  partner_name             varchar(200),
  partner_tax_id           varchar(10),
  decline_contribution_credit boolean NOT NULL DEFAULT false,
  created_at               timestamptz NOT NULL DEFAULT now(),
  updated_at               timestamptz NOT NULL DEFAULT now()
);
CREATE UNIQUE INDEX idx_family_allowance_unique ON family_allowance_setting(employee_id, tax_year, month);
CREATE TRIGGER trg_family_allowance_updated BEFORE UPDATE ON family_allowance_setting FOR EACH ROW EXECUTE FUNCTION trg_set_updated_at();

-- Egyéb személyes adójogi kedvezmények (25 alatt, anyák, első házasok, súlyos fogyatékos)
CREATE TYPE personal_credit_kind AS ENUM (
  'young_under_25',
  'young_mother_under_30',
  'mother_of_four',
  'newlywed',
  'severely_disabled'
);

CREATE TABLE personal_tax_credit (
  id           uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id    uuid NOT NULL REFERENCES tenant(id),
  employee_id  uuid NOT NULL REFERENCES employee(id) ON DELETE CASCADE,
  kind         personal_credit_kind NOT NULL,
  valid_from   date NOT NULL,
  valid_to     date,
  notes        text,
  created_at   timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX idx_personal_credit_employee ON personal_tax_credit(employee_id);

-- Pénztári tagság
CREATE TABLE pension_fund_membership (
  id              uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id       uuid NOT NULL REFERENCES tenant(id),
  employee_id     uuid NOT NULL REFERENCES employee(id) ON DELETE CASCADE,
  pension_fund_id uuid NOT NULL REFERENCES pension_fund(id),
  joined_at       date NOT NULL,
  left_at         date,
  created_at      timestamptz NOT NULL DEFAULT now()
);

-- Jogviszony — központi entitás
CREATE TYPE employment_kind AS ENUM (
  'foglalkozas_fo',                    -- főfoglalkozású alkalmazott
  'foglalkozas_resz',                  -- részmunkaidő
  'foglalkozas_mellek',                -- mellékfoglalkozás
  'nyugdijas_alkalmazott',             -- nyugdíjas alkalmazott
  'megbizas',                          -- megbízási jogviszony
  'tag',                               -- tag (társas vállalkozó)
  'egyeni_vallalkozo',
  'eva_vallalkozo',
  'kieg_tev',                          -- kiegészítő tevékenységű
  'mellek_36ora',                      -- 36 órás melletti
  'ekho_15',
  'ekho_111',
  'alkalmi_munka',
  'egyszerusitett_foglalkoztatas'
);
CREATE TYPE income_type AS ENUM ('monthly_salary', 'hourly_wage', 'entrepreneur_withdrawal');
CREATE TYPE contract_type AS ENUM ('fixed_term', 'indefinite');

CREATE TABLE employment (
  id                                    uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id                             uuid NOT NULL REFERENCES tenant(id),
  employee_id                           uuid NOT NULL REFERENCES employee(id),
  kind                                  employment_kind NOT NULL,
  start_date                            date NOT NULL,
  end_date                              date,
  termination_reason_code               varchar(20),
  income_type                           income_type NOT NULL,
  classification_code                   varchar(20),
  employment_form_code                  varchar(20),
  contract_type                         contract_type,
  qualification_kind_code               varchar(20),                  -- "alkalmazás minősége"
  pension_status_code                   varchar(20),
  insurance_employment_t1041_code       varchar(20),
  mnyp_employment_code                  varchar(10),
  cost_center_id                        uuid REFERENCES cost_center(id),
  feor_code                             varchar(8),
  feor08_code                           varchar(8),
  teaor_code                            varchar(10),
  professional_code                     varchar(10),
  agreed_wage                           numeric(12,2),
  weekly_hours                          numeric(5,2),
  -- viselkedés-flag-ek
  non_5plus2_schedule                   boolean NOT NULL DEFAULT false,
  pay_separately                        boolean NOT NULL DEFAULT false,
  pay_via_transfer                      boolean NOT NULL DEFAULT true,
  apply_minimum_wage                    boolean NOT NULL DEFAULT true,  -- false = garantált bérminimum
  early_retirement_contribution         boolean NOT NULL DEFAULT false,
  deduction_full_net_limit              boolean NOT NULL DEFAULT false,
  worked_hours_correction_wage_code_id  uuid,                          -- FK később
  notes                                 text,
  created_at                            timestamptz NOT NULL DEFAULT now(),
  updated_at                            timestamptz NOT NULL DEFAULT now(),
  deleted_at                            timestamptz,
  CONSTRAINT chk_employment_dates CHECK (end_date IS NULL OR end_date >= start_date)
);
CREATE INDEX idx_employment_employee ON employment(employee_id) WHERE deleted_at IS NULL;
CREATE INDEX idx_employment_active ON employment(employee_id, start_date) WHERE end_date IS NULL AND deleted_at IS NULL;
CREATE TRIGGER trg_employment_updated BEFORE UPDATE ON employment FOR EACH ROW EXECUTE FUNCTION trg_set_updated_at();

-- Hozott adatok (kilépő adatlap előző munkahelyről)
CREATE TYPE carryover_category AS ENUM (
  'regular_wage_income',            -- 1: rendszeres bérjövedelem
  'wage_related_cost_reimb',        -- 2: munkaviszonnyal kapcsolatos költségtérítés
  'foreign_service_pay',            -- 3: külszolgálatért kapott összeg
  'other_wage_income',              -- 4: más bérjövedelem
  'other_non_independent',          -- 5: más nem önálló tevékenység
  'non_independent_cost_reimb',     -- 6: nem önálló tev. költségtérítés
  'independent_activity_income',    -- 7: önálló tevékenység jövedelem
  'other_titled_income',            -- 13: egyéb jogcímen
  'foreign_taxable_doubletax',      -- 15: kettős adóztatás kizáró egyezmény
  'foreign_taxable_no_treaty',      -- 16: egyezmény hiányában külföldi adózott
  'family_allowance_per_declaration' -- 21: nyilatkozat alapján családi kedvezmény
);

CREATE TABLE carryover_data (
  id                  uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id           uuid NOT NULL REFERENCES tenant(id),
  employment_id       uuid NOT NULL REFERENCES employment(id) ON DELETE CASCADE,
  category            carryover_category NOT NULL,
  nav_line_number     smallint,
  gross_amount        numeric(12,2) NOT NULL DEFAULT 0,
  deductible_cost     numeric(12,2) NOT NULL DEFAULT 0,
  tax_advance_base    numeric(12,2) NOT NULL DEFAULT 0,
  created_at          timestamptz NOT NULL DEFAULT now()
);

-- Eg.bizt.pénztári saját kifizetés
CREATE TYPE health_payout_kind AS ENUM ('gyed', 'gyes', 'gyas', 'other_taxable_benefit');

CREATE TABLE health_insurance_payout (
  id                          uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id                   uuid NOT NULL REFERENCES tenant(id),
  employment_id               uuid NOT NULL REFERENCES employment(id) ON DELETE CASCADE,
  kind                        health_payout_kind NOT NULL,
  period_start                date NOT NULL,
  period_end                  date NOT NULL,
  gross_amount                numeric(12,2) NOT NULL DEFAULT 0,
  tax_advance_withheld        numeric(12,2) NOT NULL DEFAULT 0,
  paid_amount                 numeric(12,2) NOT NULL DEFAULT 0,
  reimbursed_amount           numeric(12,2) NOT NULL DEFAULT 0,
  pension_contribution_withheld numeric(12,2) NOT NULL DEFAULT 0,
  mnyp_membership_fee_withheld  numeric(12,2) NOT NULL DEFAULT 0,
  exit_form_sequence          smallint,
  created_at                  timestamptz NOT NULL DEFAULT now()
);

-- ============================================================================
-- 4. WAGE CODE CATALOG (Jogcím-rendszer)
-- ============================================================================

CREATE TYPE wage_code_group AS ENUM (
  'regular_income',           -- Jövedelmek (rendszeres)
  'overtime_supplement',      -- Túlórák, pótlékok
  'non_regular_income',       -- Nem rendszeres jövedelmek
  'other_taxable_payment',    -- Egyéb adóköteles kifizetések
  'non_taxable_payment',      -- Nem adóköteles kifizetések
  'withholding_tax_income',   -- Forrásadós (külön adózó)
  'commission_fee',           -- Megbízási díj
  'deduction'                 -- Levonások, letiltások
);

CREATE TYPE taxation_kind AS ENUM ('consolidated', 'withholding', 'tax_exempt');
CREATE TYPE regularity AS ENUM ('regular', 'non_regular', 'tax_exempt');
CREATE TYPE calculation_basis AS ENUM ('hourly_rate', 'absence_pay');

CREATE TABLE wage_code (
  id                                       uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id                                uuid NOT NULL REFERENCES tenant(id),
  company_id                               uuid REFERENCES company(id),  -- null = tenant-szintű
  employment_kind                          employment_kind NOT NULL,
  code                                     varchar(4) NOT NULL,           -- "0100" formátumban
  name                                     varchar(200) NOT NULL,
  group_kind                               wage_code_group NOT NULL,
  is_system                                boolean NOT NULL DEFAULT false,
  -- számolási paraméterek
  rate_percent                             numeric(7,4) NOT NULL DEFAULT 100,
  tax_base_percent                         numeric(7,4) NOT NULL DEFAULT 100,
  is_pro_rated                             boolean NOT NULL DEFAULT true,
  is_fixed_amount                          boolean NOT NULL DEFAULT false,
  calculation_basis                        calculation_basis NOT NULL DEFAULT 'hourly_rate',
  taxation_kind                            taxation_kind NOT NULL DEFAULT 'consolidated',
  withholding_rate_percent                 numeric(7,4),
  regularity                               regularity NOT NULL DEFAULT 'regular',
  -- adóalap és járulék-flag-ek (magyar jogszabály-kompatibilis)
  applies_szocho                           boolean NOT NULL DEFAULT false,
  applies_tbj                              boolean NOT NULL DEFAULT false,
  applies_pension_contribution             boolean NOT NULL DEFAULT false,
  applies_health_insurance_in_kind         boolean NOT NULL DEFAULT false,
  applies_health_insurance_cash            boolean NOT NULL DEFAULT false,
  applies_labor_market_contribution        boolean NOT NULL DEFAULT false,
  applies_vocational_contribution          boolean NOT NULL DEFAULT false,
  applies_health_contribution              boolean NOT NULL DEFAULT false,
  applies_personal_health_contribution     boolean NOT NULL DEFAULT false,
  applies_early_retirement_contribution    boolean NOT NULL DEFAULT false,
  is_in_kind_benefit                       boolean NOT NULL DEFAULT false,
  is_szep_card                             boolean NOT NULL DEFAULT false,
  is_ekho_15                               boolean NOT NULL DEFAULT false,
  is_ekho_111                              boolean NOT NULL DEFAULT false,
  is_personal_szocho                       boolean NOT NULL DEFAULT false,
  applies_elevated_basis_supplement        boolean NOT NULL DEFAULT false,
  included_in_wage_supplement_basis        boolean NOT NULL DEFAULT false,
  excluded_from_four_children_benefit_base boolean NOT NULL DEFAULT false,
  gov_decree_47_2020_exempt                boolean NOT NULL DEFAULT false,
  -- kifizetés és viselkedés
  is_payable                               boolean NOT NULL DEFAULT true,
  is_deductible_from_payable               boolean NOT NULL DEFAULT false,
  is_in_absence_pay_basis                  boolean NOT NULL DEFAULT false,
  included_in_payroll_export               boolean NOT NULL DEFAULT true,
  payroll_export_per_cost_center           boolean NOT NULL DEFAULT false,
  -- kontírozás
  accounting_debit                         varchar(20),
  accounting_credit                        varchar(20),
  -- NAV-form sorhivatkozások
  exit_form_line                           smallint,
  nav_form_2508_line                       smallint,
  nav_form_2558_line                       smallint,
  --
  is_active                                boolean NOT NULL DEFAULT true,
  notes                                    text,
  created_at                               timestamptz NOT NULL DEFAULT now(),
  updated_at                               timestamptz NOT NULL DEFAULT now()
);
CREATE UNIQUE INDEX idx_wage_code_unique 
  ON wage_code(tenant_id, COALESCE(company_id, '00000000-0000-0000-0000-000000000000'::uuid), employment_kind, code);
CREATE INDEX idx_wage_code_group ON wage_code(tenant_id, group_kind);
CREATE TRIGGER trg_wage_code_updated BEFORE UPDATE ON wage_code FOR EACH ROW EXECUTE FUNCTION trg_set_updated_at();

-- A workforce-fk visszacsatolás
ALTER TABLE employment 
  ADD CONSTRAINT fk_employment_correction_wage_code 
  FOREIGN KEY (worked_hours_correction_wage_code_id) REFERENCES wage_code(id);

-- Bértörzs (jogviszonyhoz rendelt jogcímek)
CREATE TABLE wage_code_assignment (
  id                uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id         uuid NOT NULL REFERENCES tenant(id),
  employment_id     uuid NOT NULL REFERENCES employment(id) ON DELETE CASCADE,
  wage_code_id      uuid NOT NULL REFERENCES wage_code(id),
  default_amount    numeric(12,2),
  default_hours     numeric(5,2),
  valid_from        date NOT NULL,
  valid_to          date,
  display_order     smallint NOT NULL DEFAULT 0,
  created_at        timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX idx_wage_code_assignment_employment ON wage_code_assignment(employment_id, valid_from);

-- ============================================================================
-- 5. TAX CONSTANTS (évenkénti adójogi konstansok)
-- ============================================================================

CREATE TYPE tax_constant_kind AS ENUM (
  'minimum_wage_gross',
  'guaranteed_minimum_wage_gross',
  'tbj_rate_percent',
  'pension_contribution_rate_percent',
  'health_insurance_in_kind_rate_percent',
  'health_insurance_cash_rate_percent',
  'labor_market_contribution_rate_percent',
  'szocho_rate_percent',
  'vocational_contribution_rate_percent',
  'tax_advance_rate_percent',
  'family_allowance_per_eligible_child_1',
  'family_allowance_per_eligible_child_2',
  'family_allowance_per_eligible_child_3plus',
  'young_under_25_tax_exempt_cap_monthly',
  'young_mother_under_30_tax_exempt_cap_monthly',
  'mother_of_four_tax_credit_cap_monthly',
  'newlywed_tax_credit_monthly',
  'severely_disabled_tax_credit_monthly',
  'eho_threshold_yearly',
  'rounding_unit',                              -- 5 vagy 10 Ft
  'standard_monthly_workdays',                   -- pl. 21
  'standard_monthly_workhours',                  -- 174
  'sick_leave_max_days_yearly',                  -- 15
  'ekho_15_rate_percent',
  'ekho_111_rate_percent',
  'kiva_rate_percent'
);

CREATE TABLE tax_constants (
  id            uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  kind          tax_constant_kind NOT NULL,
  valid_from    date NOT NULL,
  valid_to      date,                            -- nullable, ha még nyitott
  value_numeric numeric(15,4) NOT NULL,
  value_text    text,
  notes         text,
  created_at    timestamptz NOT NULL DEFAULT now(),
  EXCLUDE USING gist (kind WITH =, daterange(valid_from, COALESCE(valid_to, 'infinity'::date)) WITH &&)
);
CREATE INDEX idx_tax_constants_lookup ON tax_constants(kind, valid_from);

-- Helper: aktuális tax constant lekérdezése
CREATE OR REPLACE FUNCTION get_tax_constant(p_kind tax_constant_kind, p_date date)
RETURNS numeric LANGUAGE sql STABLE AS $$
  SELECT value_numeric FROM tax_constants 
  WHERE kind = p_kind 
    AND p_date >= valid_from 
    AND (valid_to IS NULL OR p_date <= valid_to)
  LIMIT 1
$$;

-- ============================================================================
-- 6. TIME & ATTENDANCE
-- ============================================================================

-- Munkarend
CREATE TABLE work_schedule (
  id              uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id       uuid NOT NULL REFERENCES tenant(id),
  employment_id   uuid NOT NULL REFERENCES employment(id) ON DELETE CASCADE,
  valid_from      date NOT NULL,
  valid_to        date,
  pattern         jsonb NOT NULL,                 -- {mon:{start,end},...}
  daily_hours     numeric(5,2) NOT NULL,
  is_5plus2       boolean NOT NULL DEFAULT true,
  created_at      timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX idx_work_schedule_employment ON work_schedule(employment_id, valid_from);

-- Időbélyegzés
CREATE TYPE time_entry_direction AS ENUM ('clock_in', 'clock_out');
CREATE TYPE time_entry_kind AS ENUM (
  'mobile_nfc',
  'mobile_qr',
  'mobile_manual',
  'web_admin_manual',
  'system_inferred',     -- pl. ha elfelejtett kicsekkolni, nap végén feltételezett
  'correction'
);

CREATE TABLE nfc_tag (
  id              uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id       uuid NOT NULL REFERENCES tenant(id),
  company_id      uuid NOT NULL REFERENCES company(id),
  tag_uid         varchar(64) NOT NULL,
  location_label  varchar(100),
  is_active       boolean NOT NULL DEFAULT true,
  created_at      timestamptz NOT NULL DEFAULT now()
);
CREATE UNIQUE INDEX idx_nfc_tag_uid ON nfc_tag(tenant_id, tag_uid);

CREATE TYPE qr_rotation AS ENUM ('static', 'daily', 'hourly');

CREATE TABLE qr_code (
  id                          uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id                   uuid NOT NULL REFERENCES tenant(id),
  company_id                  uuid NOT NULL REFERENCES company(id),
  location_label              varchar(100),
  secret_rotation             qr_rotation NOT NULL DEFAULT 'daily',
  current_secret              varchar(64),
  current_secret_valid_until  timestamptz,
  is_active                   boolean NOT NULL DEFAULT true,
  created_at                  timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE time_entry (
  id                  uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id           uuid NOT NULL REFERENCES tenant(id),
  employee_id         uuid NOT NULL REFERENCES employee(id),
  direction           time_entry_direction NOT NULL,
  kind                time_entry_kind NOT NULL,
  recorded_at         timestamptz NOT NULL,
  effective_at        timestamptz NOT NULL,           -- ha korrekció, ez a "valódi" időpont
  device_id           varchar(100),
  gps_lat             numeric(9,6),
  gps_lng             numeric(9,6),
  gps_accuracy_meters numeric(8,2),
  nfc_tag_id          uuid REFERENCES nfc_tag(id),
  qr_code_id          uuid REFERENCES qr_code(id),
  notes               text,
  replaces_entry_id   uuid REFERENCES time_entry(id),
  created_by_user_id  uuid REFERENCES app_user(id),
  created_at          timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX idx_time_entry_employee_recorded ON time_entry(employee_id, recorded_at DESC);
CREATE INDEX idx_time_entry_tenant_recorded ON time_entry(tenant_id, recorded_at DESC);

-- Materializált napi jelenlét összegzés
CREATE TYPE absence_kind AS ENUM (
  'vacation',                    -- éves szabadság
  'extra_vacation',              -- pótszabadság (gyermek után stb.)
  'sick_leave_paid',             -- 15 nap betegszabadság (munkáltató fizet)
  'sick_pay',                    -- táppénz (TB fizet)
  'accident_sick_pay',           -- baleseti táppénz
  'maternity_leave_gyed',        -- GYED
  'gyes',                        -- GYES
  'gyas',                        -- GYÁS
  'gyet',                        -- GYET
  'nursing_pay',                 -- ápolási díj
  'unpaid_leave',                -- fizetés nélküli szabadság
  'military_service',            -- katonai szolgálat
  'bereavement',                 -- temetési szabadság
  'public_holiday_unworked',     -- nem ledolgozott ünnepnap
  'study_leave',                 -- tanulmányi szabadság
  'other_paid',
  'other_unpaid'
);

CREATE TABLE time_sheet_day (
  id                       uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id                uuid NOT NULL REFERENCES tenant(id),
  employee_id              uuid NOT NULL REFERENCES employee(id),
  date                     date NOT NULL,
  scheduled_hours          numeric(5,2) NOT NULL DEFAULT 0,
  worked_hours             numeric(5,2) NOT NULL DEFAULT 0,
  overtime_hours           numeric(5,2) NOT NULL DEFAULT 0,
  paid_absence_hours       numeric(5,2) NOT NULL DEFAULT 0,
  unpaid_absence_hours     numeric(5,2) NOT NULL DEFAULT 0,
  effective_absence_kind   absence_kind,
  is_anomaly               boolean NOT NULL DEFAULT false,
  recalculated_at          timestamptz NOT NULL DEFAULT now()
);
CREATE UNIQUE INDEX idx_time_sheet_day_unique ON time_sheet_day(employee_id, date);
CREATE INDEX idx_time_sheet_day_anomaly ON time_sheet_day(tenant_id, date) WHERE is_anomaly;

-- Szabadság-egyenleg
CREATE TABLE time_off_type (
  id                              uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id                       uuid NOT NULL REFERENCES tenant(id),
  code                            varchar(20) NOT NULL,
  name                            varchar(200) NOT NULL,
  is_pro_rated_for_partial_year   boolean NOT NULL DEFAULT true,
  requires_doctor_note            boolean NOT NULL DEFAULT false,
  is_paid                         boolean NOT NULL DEFAULT true,
  affects_seniority               boolean NOT NULL DEFAULT true,
  is_active                       boolean NOT NULL DEFAULT true,
  created_at                      timestamptz NOT NULL DEFAULT now()
);
CREATE UNIQUE INDEX idx_time_off_type_code ON time_off_type(tenant_id, code);

CREATE TABLE time_off_entitlement (
  id                  uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id           uuid NOT NULL REFERENCES tenant(id),
  employment_id       uuid NOT NULL REFERENCES employment(id) ON DELETE CASCADE,
  tax_year            smallint NOT NULL,
  time_off_type_id    uuid NOT NULL REFERENCES time_off_type(id),
  entitled_days       numeric(5,2) NOT NULL,
  pro_rated_days      numeric(5,2),
  carried_over_days   numeric(5,2) NOT NULL DEFAULT 0,
  notes               text,
  created_at          timestamptz NOT NULL DEFAULT now()
);
CREATE UNIQUE INDEX idx_time_off_entitlement_unique ON time_off_entitlement(employment_id, tax_year, time_off_type_id);

-- Szabadság-kérvény
CREATE TYPE time_off_request_state AS ENUM (
  'draft', 'submitted', 'approved', 'rejected', 'cancelled', 'cancellation_requested'
);

CREATE TABLE time_off_request (
  id                    uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id             uuid NOT NULL REFERENCES tenant(id),
  employee_id           uuid NOT NULL REFERENCES employee(id),
  time_off_type_id      uuid NOT NULL REFERENCES time_off_type(id),
  start_date            date NOT NULL,
  end_date              date NOT NULL,
  working_days_count    numeric(5,2),
  state                 time_off_request_state NOT NULL DEFAULT 'draft',
  requested_by_user_id  uuid REFERENCES app_user(id),
  requested_at          timestamptz,
  decided_by_user_id    uuid REFERENCES app_user(id),
  decided_at            timestamptz,
  decision_note         text,
  attachment_url        text,
  created_at            timestamptz NOT NULL DEFAULT now(),
  updated_at            timestamptz NOT NULL DEFAULT now(),
  CONSTRAINT chk_request_dates CHECK (end_date >= start_date),
  CONSTRAINT chk_request_decision CHECK (
    state NOT IN ('approved', 'rejected') OR (decided_by_user_id IS NOT NULL AND decided_at IS NOT NULL)
  )
);
CREATE INDEX idx_time_off_request_employee ON time_off_request(employee_id, start_date DESC);
CREATE INDEX idx_time_off_request_pending ON time_off_request(tenant_id) WHERE state = 'submitted';
CREATE TRIGGER trg_time_off_request_updated BEFORE UPDATE ON time_off_request FOR EACH ROW EXECUTE FUNCTION trg_set_updated_at();

-- Tényleges távollét (jelenléti ívre alkalmazva)
CREATE TABLE absence (
  id                       uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id                uuid NOT NULL REFERENCES tenant(id),
  employee_id              uuid NOT NULL REFERENCES employee(id),
  date                     date NOT NULL,
  kind                     absence_kind NOT NULL,
  is_paid                  boolean NOT NULL,
  request_id               uuid REFERENCES time_off_request(id),
  recorded_after_event     boolean NOT NULL DEFAULT false,    -- pl. utólagos táppénz
  medical_certificate_url  text,
  notes                    text,
  created_at               timestamptz NOT NULL DEFAULT now(),
  deleted_at               timestamptz                          -- felülíráskor "lezárás"
);
CREATE UNIQUE INDEX idx_absence_unique_active ON absence(employee_id, date) WHERE deleted_at IS NULL;
CREATE INDEX idx_absence_period ON absence(tenant_id, date);

-- ============================================================================
-- 7. PAYROLL (Számfejtés)
-- ============================================================================

CREATE TYPE pay_run_state AS ENUM (
  'draft', 'calculated', 'reviewed', 'finalized', 'paid', 'archived', 'cancelled'
);

CREATE TABLE pay_run (
  id                    uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id             uuid NOT NULL REFERENCES tenant(id),
  company_id            uuid NOT NULL REFERENCES company(id),
  employment_id         uuid NOT NULL REFERENCES employment(id),
  period_year           smallint NOT NULL,
  period_month          smallint NOT NULL CHECK (period_month BETWEEN 1 AND 12),
  payment_date          date,
  revision              smallint NOT NULL DEFAULT 1,
  state                 pay_run_state NOT NULL DEFAULT 'draft',
  notes                 text,
  is_supplemental       boolean NOT NULL DEFAULT false,
  created_by_user_id    uuid REFERENCES app_user(id),
  finalized_by_user_id  uuid REFERENCES app_user(id),
  finalized_at          timestamptz,
  created_at            timestamptz NOT NULL DEFAULT now(),
  updated_at            timestamptz NOT NULL DEFAULT now()
);
CREATE UNIQUE INDEX idx_pay_run_unique ON pay_run(employment_id, period_year, period_month, revision);
CREATE INDEX idx_pay_run_company_period ON pay_run(company_id, period_year, period_month);
CREATE TRIGGER trg_pay_run_updated BEFORE UPDATE ON pay_run FOR EACH ROW EXECUTE FUNCTION trg_set_updated_at();

-- Tételek — egy közös wide tábla helyett külön táblák, mert a viselkedés különbözik

-- Rendes jövedelmek
CREATE TABLE pay_run_income (
  id                  uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id           uuid NOT NULL REFERENCES tenant(id),
  pay_run_id          uuid NOT NULL REFERENCES pay_run(id) ON DELETE CASCADE,
  wage_code_id        uuid NOT NULL REFERENCES wage_code(id),
  original_amount     numeric(12,2) NOT NULL DEFAULT 0,
  calculated_amount   numeric(12,2) NOT NULL DEFAULT 0,
  tax_base_amount     numeric(12,2) NOT NULL DEFAULT 0,
  created_at          timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX idx_pay_run_income_run ON pay_run_income(pay_run_id);

-- Túlóra/órakorrekció
CREATE TABLE pay_run_overtime (
  id                  uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id           uuid NOT NULL REFERENCES tenant(id),
  pay_run_id          uuid NOT NULL REFERENCES pay_run(id) ON DELETE CASCADE,
  wage_code_id        uuid NOT NULL REFERENCES wage_code(id),
  hours               numeric(7,2) NOT NULL,
  calculated_amount   numeric(12,2) NOT NULL DEFAULT 0,
  created_at          timestamptz NOT NULL DEFAULT now()
);

-- Pótlékok (műszak, nyelvi, vezetői)
CREATE TABLE pay_run_supplement (
  id                  uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id           uuid NOT NULL REFERENCES tenant(id),
  pay_run_id          uuid NOT NULL REFERENCES pay_run(id) ON DELETE CASCADE,
  wage_code_id        uuid NOT NULL REFERENCES wage_code(id),
  original_amount     numeric(12,2) NOT NULL DEFAULT 0,
  calculated_amount   numeric(12,2) NOT NULL DEFAULT 0,
  tax_base_amount     numeric(12,2) NOT NULL DEFAULT 0,
  created_at          timestamptz NOT NULL DEFAULT now()
);

-- Nem rendszeres jövedelmek (jutalom, prémium)
CREATE TABLE pay_run_non_regular (
  id                  uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id           uuid NOT NULL REFERENCES tenant(id),
  pay_run_id          uuid NOT NULL REFERENCES pay_run(id) ON DELETE CASCADE,
  wage_code_id        uuid NOT NULL REFERENCES wage_code(id),
  original_amount     numeric(12,2) NOT NULL DEFAULT 0,
  calculated_amount   numeric(12,2) NOT NULL DEFAULT 0,
  tax_base_amount     numeric(12,2) NOT NULL DEFAULT 0,
  created_at          timestamptz NOT NULL DEFAULT now()
);

-- Egyéb adóköteles kifizetések / nem adóköteles / forrásadós / megbízási — egy táblában (kind-dal)
CREATE TYPE special_payment_kind AS ENUM (
  'other_taxable', 'non_taxable', 'withholding', 'commission_fee'
);

CREATE TABLE pay_run_special_payment (
  id                  uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id           uuid NOT NULL REFERENCES tenant(id),
  pay_run_id          uuid NOT NULL REFERENCES pay_run(id) ON DELETE CASCADE,
  payment_kind        special_payment_kind NOT NULL,
  wage_code_id        uuid NOT NULL REFERENCES wage_code(id),
  original_amount     numeric(12,2) NOT NULL DEFAULT 0,
  calculated_amount   numeric(12,2) NOT NULL DEFAULT 0,
  tax_base_amount     numeric(12,2) NOT NULL DEFAULT 0,
  created_at          timestamptz NOT NULL DEFAULT now()
);

-- Levonások
CREATE TABLE pay_run_deduction (
  id                  uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id           uuid NOT NULL REFERENCES tenant(id),
  pay_run_id          uuid NOT NULL REFERENCES pay_run(id) ON DELETE CASCADE,
  wage_code_id        uuid NOT NULL REFERENCES wage_code(id),
  fixed_amount        numeric(12,2),
  percent_of_net      numeric(7,4),
  calculated_amount   numeric(12,2) NOT NULL DEFAULT 0,
  priority            smallint NOT NULL DEFAULT 100,
  target_account      varchar(34),
  transfer_note       text,
  previous_amount_ytd numeric(12,2) NOT NULL DEFAULT 0,
  created_at          timestamptz NOT NULL DEFAULT now()
);

-- Fizetett távollét napjai (denormalizálva — snapshot konzisztencia)
CREATE TABLE pay_run_paid_absence_day (
  id                  uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id           uuid NOT NULL REFERENCES tenant(id),
  pay_run_id          uuid NOT NULL REFERENCES pay_run(id) ON DELETE CASCADE,
  date                date NOT NULL,
  absence_kind        absence_kind NOT NULL,
  hours               numeric(5,2) NOT NULL DEFAULT 8,
  paid_amount         numeric(12,2) NOT NULL DEFAULT 0,
  created_at          timestamptz NOT NULL DEFAULT now()
);

-- Számfejtés végeredmény (snapshot — verziózott!)
CREATE TABLE pay_run_calculation (
  id                                       uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id                                uuid NOT NULL REFERENCES tenant(id),
  pay_run_id                               uuid NOT NULL REFERENCES pay_run(id) ON DELETE CASCADE,
  revision                                 smallint NOT NULL DEFAULT 1,
  -- bevételek
  wage_income                              numeric(12,2) NOT NULL DEFAULT 0,
  other_income                             numeric(12,2) NOT NULL DEFAULT 0,
  paid_absence_amount                      numeric(12,2) NOT NULL DEFAULT 0,
  in_kind_benefit                          numeric(12,2) NOT NULL DEFAULT 0,
  consolidated_income                      numeric(12,2) NOT NULL DEFAULT 0,
  regular_income                           numeric(12,2) NOT NULL DEFAULT 0,
  non_regular_income                       numeric(12,2) NOT NULL DEFAULT 0,
  withholding_income                       numeric(12,2) NOT NULL DEFAULT 0,
  ekho_income                              numeric(12,2) NOT NULL DEFAULT 0,
  -- adóalapok
  consolidated_tax_base                    numeric(12,2) NOT NULL DEFAULT 0,
  regular_tax_base                         numeric(12,2) NOT NULL DEFAULT 0,
  non_regular_tax_base                     numeric(12,2) NOT NULL DEFAULT 0,
  withholding_tax_base                     numeric(12,2) NOT NULL DEFAULT 0,
  -- kedvezmények (alkalmazási sorrendben!)
  severely_disabled_credit                 numeric(12,2) NOT NULL DEFAULT 0,
  newlywed_credit                          numeric(12,2) NOT NULL DEFAULT 0,
  family_allowance_used                    numeric(12,2) NOT NULL DEFAULT 0,
  family_contribution_credit_used          numeric(12,2) NOT NULL DEFAULT 0,
  mother_of_four_credit                    numeric(12,2) NOT NULL DEFAULT 0,
  young_under_25_credit                    numeric(12,2) NOT NULL DEFAULT 0,
  young_mother_under_30_credit             numeric(12,2) NOT NULL DEFAULT 0,
  other_credits                            numeric(12,2) NOT NULL DEFAULT 0,
  -- levont SZJA
  total_tax_advance                        numeric(12,2) NOT NULL DEFAULT 0,
  withheld_tax_advance                     numeric(12,2) NOT NULL DEFAULT 0,
  -- egyéni járulékok
  mandatory_pension_fund                   numeric(12,2) NOT NULL DEFAULT 0,
  mandatory_pension_fund_supplement        numeric(12,2) NOT NULL DEFAULT 0,
  pension_contribution                     numeric(12,2) NOT NULL DEFAULT 0,
  health_insurance_in_kind                 numeric(12,2) NOT NULL DEFAULT 0,
  health_insurance_cash                    numeric(12,2) NOT NULL DEFAULT 0,
  labor_market_contribution                numeric(12,2) NOT NULL DEFAULT 0,
  personal_eho_14                          numeric(12,2) NOT NULL DEFAULT 0,
  ekho_personal                            numeric(12,2) NOT NULL DEFAULT 0,
  early_retirement_contribution_personal   numeric(12,2) NOT NULL DEFAULT 0,
  -- foglalkoztatói járulékok
  szocho                                   numeric(12,2) NOT NULL DEFAULT 0,
  vocational_contribution                  numeric(12,2) NOT NULL DEFAULT 0,
  eho_27                                   numeric(12,2) NOT NULL DEFAULT 0,
  ekho_employer                            numeric(12,2) NOT NULL DEFAULT 0,
  total_employer_contributions             numeric(12,2) NOT NULL DEFAULT 0,
  -- nettó
  total_deductions                         numeric(12,2) NOT NULL DEFAULT 0,
  non_payable_amount                       numeric(12,2) NOT NULL DEFAULT 0,
  rounding_5_10                            numeric(8,2) NOT NULL DEFAULT 0,
  net_payable                              numeric(15,2) NOT NULL DEFAULT 0,
  -- audit
  tax_constants_snapshot                   jsonb,
  calculated_at                            timestamptz NOT NULL DEFAULT now(),
  calculated_by_engine_version             varchar(20)
);
CREATE INDEX idx_pay_run_calculation_run ON pay_run_calculation(pay_run_id);

-- Figyelmeztetések
CREATE TYPE warning_kind AS ENUM (
  'wage_code_zero_amount',
  'multiple_tax_credit_in_month',
  'tax_credit_threshold_exceeded',
  'sick_leave_exceeds_15_days',
  'worked_hours_mismatch',
  'health_insurance_threshold_exceeded',
  'family_allowance_partner_missing',
  'foreign_address_missing'
);
CREATE TYPE warning_severity AS ENUM ('info', 'warning', 'error');

CREATE TABLE pay_run_warning (
  id              uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id       uuid NOT NULL REFERENCES tenant(id),
  pay_run_id      uuid NOT NULL REFERENCES pay_run(id) ON DELETE CASCADE,
  kind            warning_kind NOT NULL,
  severity        warning_severity NOT NULL DEFAULT 'warning',
  message         text NOT NULL,
  wage_code_id    uuid REFERENCES wage_code(id),
  created_at      timestamptz NOT NULL DEFAULT now()
);

-- ============================================================================
-- 8. PAYSLIPS
-- ============================================================================

CREATE TABLE payslip (
  id                  uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id           uuid NOT NULL REFERENCES tenant(id),
  pay_run_id          uuid NOT NULL REFERENCES pay_run(id) ON DELETE CASCADE,
  revision            smallint NOT NULL DEFAULT 1,
  pdf_storage_url     text,
  pdf_sha256          varchar(64),
  language            language NOT NULL DEFAULT 'hu',
  generated_at        timestamptz NOT NULL DEFAULT now()
);
CREATE UNIQUE INDEX idx_payslip_unique ON payslip(pay_run_id, revision);

CREATE TYPE delivery_channel AS ENUM ('email', 'mobile_app_push', 'print');
CREATE TYPE delivery_state AS ENUM ('pending', 'sent', 'delivered', 'opened', 'failed');

CREATE TABLE payslip_delivery (
  id                  uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id           uuid NOT NULL REFERENCES tenant(id),
  payslip_id          uuid NOT NULL REFERENCES payslip(id) ON DELETE CASCADE,
  channel             delivery_channel NOT NULL,
  recipient           varchar(200),
  state               delivery_state NOT NULL DEFAULT 'pending',
  sent_at             timestamptz,
  opened_at           timestamptz,
  failure_reason      text,
  created_at          timestamptz NOT NULL DEFAULT now()
);

-- ============================================================================
-- 9. AUDIT LOG (general-purpose)
-- ============================================================================

CREATE TYPE audit_action AS ENUM ('insert', 'update', 'delete');

CREATE TABLE audit_log (
  id              bigserial PRIMARY KEY,
  tenant_id       uuid NOT NULL,
  entity_type     varchar(80) NOT NULL,
  entity_id       uuid NOT NULL,
  action          audit_action NOT NULL,
  before_state    jsonb,
  after_state     jsonb,
  user_id         uuid,
  ip              inet,
  user_agent      text,
  occurred_at     timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX idx_audit_entity ON audit_log(entity_type, entity_id, occurred_at DESC);
CREATE INDEX idx_audit_tenant_time ON audit_log(tenant_id, occurred_at DESC);

-- Generic audit trigger function
CREATE OR REPLACE FUNCTION trg_audit_log() RETURNS TRIGGER LANGUAGE plpgsql AS $$
DECLARE
  v_user_id uuid;
BEGIN
  -- A user_id-t a session-config-ból olvassuk (FastAPI middleware állítja)
  BEGIN
    v_user_id := current_setting('app.current_user_id', true)::uuid;
  EXCEPTION WHEN OTHERS THEN
    v_user_id := NULL;
  END;

  IF (TG_OP = 'INSERT') THEN
    INSERT INTO audit_log (tenant_id, entity_type, entity_id, action, after_state, user_id)
    VALUES (NEW.tenant_id, TG_TABLE_NAME, NEW.id, 'insert', to_jsonb(NEW), v_user_id);
    RETURN NEW;
  ELSIF (TG_OP = 'UPDATE') THEN
    INSERT INTO audit_log (tenant_id, entity_type, entity_id, action, before_state, after_state, user_id)
    VALUES (NEW.tenant_id, TG_TABLE_NAME, NEW.id, 'update', to_jsonb(OLD), to_jsonb(NEW), v_user_id);
    RETURN NEW;
  ELSIF (TG_OP = 'DELETE') THEN
    INSERT INTO audit_log (tenant_id, entity_type, entity_id, action, before_state, user_id)
    VALUES (OLD.tenant_id, TG_TABLE_NAME, OLD.id, 'delete', to_jsonb(OLD), v_user_id);
    RETURN OLD;
  END IF;
  RETURN NULL;
END;
$$;

-- Aktiváljuk a kritikus táblákon
CREATE TRIGGER aud_employee AFTER INSERT OR UPDATE OR DELETE ON employee FOR EACH ROW EXECUTE FUNCTION trg_audit_log();
CREATE TRIGGER aud_employment AFTER INSERT OR UPDATE OR DELETE ON employment FOR EACH ROW EXECUTE FUNCTION trg_audit_log();
CREATE TRIGGER aud_pay_run AFTER INSERT OR UPDATE OR DELETE ON pay_run FOR EACH ROW EXECUTE FUNCTION trg_audit_log();
CREATE TRIGGER aud_wage_code AFTER INSERT OR UPDATE OR DELETE ON wage_code FOR EACH ROW EXECUTE FUNCTION trg_audit_log();
CREATE TRIGGER aud_family_allowance AFTER INSERT OR UPDATE OR DELETE ON family_allowance_setting FOR EACH ROW EXECUTE FUNCTION trg_audit_log();
CREATE TRIGGER aud_absence AFTER INSERT OR UPDATE OR DELETE ON absence FOR EACH ROW EXECUTE FUNCTION trg_audit_log();
CREATE TRIGGER aud_time_off_request AFTER INSERT OR UPDATE OR DELETE ON time_off_request FOR EACH ROW EXECUTE FUNCTION trg_audit_log();

-- ============================================================================
-- 10. ROW-LEVEL SECURITY (multi-tenant izoláció)
-- ============================================================================
-- A FastAPI middleware minden request elején:
--   SET LOCAL app.current_tenant_id = '<uuid>';
--   SET LOCAL app.current_user_id = '<uuid>';
--   SET LOCAL app.current_role = 'tenant_admin' | 'employee' | ...

CREATE OR REPLACE FUNCTION current_tenant_id() RETURNS uuid LANGUAGE sql STABLE AS $$
  SELECT current_setting('app.current_tenant_id', true)::uuid
$$;

-- A tenant-szintű izoláció minden üzleti táblán
DO $$ DECLARE t text; BEGIN
  FOR t IN SELECT unnest(ARRAY[
    'company','cost_center','bank','pension_fund',
    'employee','dependent','family_allowance_setting','personal_tax_credit','pension_fund_membership',
    'employment','carryover_data','health_insurance_payout',
    'wage_code','wage_code_assignment',
    'work_schedule','nfc_tag','qr_code','time_entry','time_sheet_day',
    'time_off_type','time_off_entitlement','time_off_request','absence',
    'pay_run','pay_run_income','pay_run_overtime','pay_run_supplement',
    'pay_run_non_regular','pay_run_special_payment','pay_run_deduction',
    'pay_run_paid_absence_day','pay_run_calculation','pay_run_warning',
    'payslip','payslip_delivery'
  ])
  LOOP
    EXECUTE format('ALTER TABLE %I ENABLE ROW LEVEL SECURITY', t);
    EXECUTE format('CREATE POLICY tenant_isolation ON %I USING (tenant_id = current_tenant_id())', t);
  END LOOP;
END $$;

-- ============================================================================
-- 11. VIEWS for common queries
-- ============================================================================

-- "Ki van bent most?" — valós idejű admin nézet
CREATE OR REPLACE VIEW v_currently_clocked_in AS
SELECT DISTINCT ON (e.id)
  e.id AS employee_id,
  e.tenant_id,
  e.company_id,
  e.last_name || ' ' || e.first_name AS full_name,
  te.recorded_at AS last_clock_at,
  te.direction AS last_direction
FROM employee e
JOIN time_entry te ON te.employee_id = e.id
WHERE e.deleted_at IS NULL
  AND te.recorded_at > now() - interval '24 hours'
ORDER BY e.id, te.recorded_at DESC;

-- Aktív jogviszonyok
CREATE OR REPLACE VIEW v_active_employments AS
SELECT 
  emp.id AS employment_id,
  emp.tenant_id,
  e.company_id,
  e.id AS employee_id,
  e.last_name || ' ' || e.first_name AS full_name,
  emp.kind AS employment_kind,
  emp.start_date,
  emp.weekly_hours
FROM employment emp
JOIN employee e ON e.id = emp.employee_id
WHERE emp.deleted_at IS NULL
  AND e.deleted_at IS NULL
  AND emp.end_date IS NULL;

COMMIT;
