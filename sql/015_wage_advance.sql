-- ============================================================================
-- 015_wage_advance.sql
-- ----------------------------------------------------------------------------
-- Bérelőleg követés: az egyszer kifizetett bérelőleget több hónapon keresztül
-- automatikusan levonjuk a fizetésből egészen a teljes visszafizetésig.
--
-- Mt. 161. § (3) bek.: bérelőleg max nettó 33% lehet egy hónapban.
-- ============================================================================

CREATE TYPE wage_advance_status AS ENUM (
  'pending',     -- Igénylés benyújtva, még nem fizettük ki
  'paid_out',    -- Kifizetve a dolgozónak, fut a visszafizetés
  'completed',   -- Teljes visszafizetve
  'cancelled'    -- Visszamondva (még nem fizettük ki)
);

CREATE TABLE wage_advance (
  id                   uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id            uuid NOT NULL REFERENCES tenant(id),
  employee_id          uuid NOT NULL REFERENCES employee(id) ON DELETE CASCADE,
  employment_id        uuid NOT NULL REFERENCES employment(id) ON DELETE CASCADE,

  -- A bérelőleg adatai
  advance_amount       numeric(12, 2) NOT NULL CHECK (advance_amount > 0),
  purpose              varchar(200),                  -- "Lakásfelújítás", "Iskoláztatás" stb.
  request_date         date NOT NULL,
  approved_at          timestamp with time zone,
  approved_by_user_id  uuid REFERENCES app_user(id),
  paid_out_at          timestamp with time zone,
  paid_out_pay_run_id  uuid REFERENCES pay_run(id),   -- Melyik pay_run-ban fizettük ki
  paid_out_method      payment_method,                -- bank/cash

  -- Visszafizetési ütemterv
  installment_count    smallint NOT NULL CHECK (installment_count BETWEEN 1 AND 24),
  monthly_installment  numeric(12, 2) NOT NULL CHECK (monthly_installment > 0),
  start_repayment_year smallint NOT NULL,             -- Mikor kezdjük levonni
  start_repayment_month smallint NOT NULL CHECK (start_repayment_month BETWEEN 1 AND 12),

  -- Aktuális állapot
  status               wage_advance_status NOT NULL DEFAULT 'pending',
  total_repaid         numeric(12, 2) NOT NULL DEFAULT 0,
  remaining_balance    numeric(12, 2) NOT NULL,       -- = advance_amount eleinte
  completed_at         timestamp with time zone,

  notes                text,
  created_at           timestamp with time zone NOT NULL DEFAULT now(),
  updated_at           timestamp with time zone NOT NULL DEFAULT now(),

  CHECK (total_repaid + remaining_balance = advance_amount OR status = 'cancelled')
);

CREATE INDEX idx_wage_advance_employee_status
  ON wage_advance (employee_id, status)
  WHERE status IN ('paid_out', 'pending');

CREATE INDEX idx_wage_advance_active_repayment
  ON wage_advance (tenant_id, status, start_repayment_year, start_repayment_month)
  WHERE status = 'paid_out';

ALTER TABLE wage_advance ENABLE ROW LEVEL SECURITY;
CREATE POLICY tenant_isolation ON wage_advance
  USING (tenant_id = current_tenant_id());


-- A pay_run_calculation-ben jelölés hogy ebből a hónapból mennyi bérelőleg-visszavásárlás történt
ALTER TABLE pay_run_calculation
  ADD COLUMN IF NOT EXISTS wage_advance_repayment numeric(12, 2) NOT NULL DEFAULT 0;


COMMENT ON TABLE wage_advance IS
  'Bérelőleg-követés. Egy igénylés → 1-24 részletben visszafizetés '
  'automatikusan levonva a havi nettóból (max 33% Mt. 161. § szerint).';
COMMENT ON COLUMN wage_advance.installment_count IS
  'Részletek száma. Általában 3-12 hónap, max 24 hónap.';
COMMENT ON COLUMN wage_advance.monthly_installment IS
  'Havi részlet összege. = advance_amount / installment_count (kerekítve). '
  'Az utolsó részlet eltérhet a kerekítési maradék miatt.';
COMMENT ON COLUMN wage_advance.remaining_balance IS
  'Még visszafizetendő összeg. Csökken minden levonással. '
  'Ha 0-ra csökken → status=completed automatikusan.';
