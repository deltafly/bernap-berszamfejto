-- ============================================================================
-- 016_cafeteria.sql
-- ----------------------------------------------------------------------------
-- Cafeteria-modul (béren kívüli juttatások) — Szja tv. 70-71. §
--
-- 4 kategória:
--   tax_free       → adómentes (óvodai-bölcsődei, sportbérlet keretösszegig stb.)
--   fringe_benefit → béren kívüli (28% közteher: SZÉP, 35 alatti lakhatás)
--   specified      → egyes meghatározott juttatás (~33% közteher)
--   wage_income    → munkajövedelem (összevont adóalap)
--
-- 2026-os keretek:
--   - SZÉP-kártya: 450 000 Ft/év/fő
--   - 35 alatti lakhatás: 1 800 000 Ft/év/fő
--   - Sportbérlet (adómentes): havi minimálbér / év
--   - Csekély értékű ajándék: minimálbér 10%-a / év / fő
-- ============================================================================

CREATE TYPE cafeteria_tax_category AS ENUM (
  'tax_free',         -- adómentes
  'fringe_benefit',   -- béren kívüli juttatás (Szja tv. 71. §)
  'specified',        -- egyes meghatározott juttatás (Szja tv. 70. §)
  'wage_income'       -- munkajövedelem
);

-- A cég cafeteria-elemei — a könyvelő ezt felveheti az adott cégnél
CREATE TABLE cafeteria_element (
  id                    uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id             uuid NOT NULL REFERENCES tenant(id),
  company_id            uuid NOT NULL REFERENCES company(id) ON DELETE CASCADE,

  code                  varchar(40) NOT NULL,           -- "SZEP_KARTYA", "OVODAI_KOLTSEG", "OTTHONTAM"
  name                  varchar(120) NOT NULL,          -- "SZÉP-kártya"
  tax_category          cafeteria_tax_category NOT NULL,

  -- Keretösszegek
  yearly_limit_amount   numeric(12, 2),                 -- pl. 450000 SZÉP-re
  monthly_limit_amount  numeric(12, 2),                 -- pl. 150000 lakhatásra
  yearly_limit_kind     varchar(40),                    -- 'fix', 'min_wage', 'unlimited'

  -- Adózási kulcsok (a kategóriából származik, de override-olható)
  szja_rate             numeric(5, 4) NOT NULL DEFAULT 0.15,
  szocho_rate           numeric(5, 4) NOT NULL DEFAULT 0.13,
  multiplier            numeric(5, 4) NOT NULL DEFAULT 1.00,
    -- specified juttatásnál 1.18, többi esetben 1.00

  legal_reference       varchar(200),                   -- "Szja tv. 71. § (1) c) pont"
  effective_from        date NOT NULL DEFAULT '2026-01-01',
  effective_to          date,

  is_active             boolean NOT NULL DEFAULT true,
  notes                 text,
  created_at            timestamp with time zone NOT NULL DEFAULT now()
);

CREATE UNIQUE INDEX uq_cafeteria_element_company_code
  ON cafeteria_element (company_id, code, effective_from);

ALTER TABLE cafeteria_element ENABLE ROW LEVEL SECURITY;
CREATE POLICY tenant_isolation ON cafeteria_element
  USING (tenant_id = current_tenant_id());

COMMENT ON TABLE cafeteria_element IS
  'Cafeteria-elemek katalógusa cégenként. Pl. SZÉP-kártya, óvodai költség, '
  'csekély értékű ajándék — a cég cafeteria-szabályzatának megfelelően.';


-- A munkavállaló éves cafeteria-kerete (allokáció)
CREATE TABLE cafeteria_allocation (
  id                    uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id             uuid NOT NULL REFERENCES tenant(id),
  employee_id           uuid NOT NULL REFERENCES employee(id) ON DELETE CASCADE,
  cafeteria_element_id  uuid NOT NULL REFERENCES cafeteria_element(id),

  tax_year              smallint NOT NULL,
  allocated_amount      numeric(12, 2) NOT NULL CHECK (allocated_amount >= 0),
                                                       -- A dolgozó által választott éves összeg
  used_amount           numeric(12, 2) NOT NULL DEFAULT 0,
                                                       -- Eddig kifizetett

  status                varchar(20) NOT NULL DEFAULT 'active',
                                                       -- 'active' / 'closed' / 'cancelled'

  decision_date         date,
  notes                 text,
  created_at            timestamp with time zone NOT NULL DEFAULT now(),
  updated_at            timestamp with time zone NOT NULL DEFAULT now(),

  CONSTRAINT chk_alloc_used_in_range CHECK (used_amount <= allocated_amount)
);

CREATE INDEX idx_cafeteria_alloc_employee_year
  ON cafeteria_allocation (employee_id, tax_year, status);

ALTER TABLE cafeteria_allocation ENABLE ROW LEVEL SECURITY;
CREATE POLICY tenant_isolation ON cafeteria_allocation
  USING (tenant_id = current_tenant_id());


-- Havi cafeteria-kifizetések (a pay run részletének megfelelő bontás)
CREATE TABLE cafeteria_payment (
  id                       uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id                uuid NOT NULL REFERENCES tenant(id),
  cafeteria_allocation_id  uuid NOT NULL REFERENCES cafeteria_allocation(id) ON DELETE CASCADE,
  pay_run_id               uuid REFERENCES pay_run(id),

  payment_date             date NOT NULL,
  gross_amount             numeric(12, 2) NOT NULL CHECK (gross_amount > 0),
                                                       -- Bruttó kifizetés a dolgozónak

  -- Adóterhek bontása (kalkulálva)
  szja_amount              numeric(12, 2) NOT NULL DEFAULT 0,
  szocho_amount            numeric(12, 2) NOT NULL DEFAULT 0,
  total_employer_cost      numeric(12, 2) NOT NULL,    -- = gross + szja + szocho

  notes                    text,
  created_at               timestamp with time zone NOT NULL DEFAULT now()
);

CREATE INDEX idx_cafeteria_payment_pay_run
  ON cafeteria_payment (pay_run_id);

ALTER TABLE cafeteria_payment ENABLE ROW LEVEL SECURITY;
CREATE POLICY tenant_isolation ON cafeteria_payment
  USING (tenant_id = current_tenant_id());


-- Pay run kalkuláció bővítése — cafeteria-totál
ALTER TABLE pay_run_calculation
  ADD COLUMN IF NOT EXISTS cafeteria_gross numeric(12, 2) NOT NULL DEFAULT 0,
  ADD COLUMN IF NOT EXISTS cafeteria_szja numeric(12, 2) NOT NULL DEFAULT 0,
  ADD COLUMN IF NOT EXISTS cafeteria_szocho numeric(12, 2) NOT NULL DEFAULT 0;


-- 2026-os SZÉP-kártya alap-elemek (alapértelmezett érték, minden új cégnél automatikusan)
-- Ez egy "katalógus minta" — a tényleges allokáció a company-ra történik onboarding-kor

COMMENT ON TYPE cafeteria_tax_category IS
  'A cafeteria-juttatás 2026-os Szja-szerinti besorolása. '
  'tax_free = adómentes, fringe_benefit = 28% közteher (SZÉP), '
  'specified = ~33% közteher (csekély értékű ajándék), '
  'wage_income = összevont adóalap';
