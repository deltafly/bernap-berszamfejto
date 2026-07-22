-- ============================================================================
-- 014_rota_geofence.sql
-- ----------------------------------------------------------------------------
-- Beosztás-tervező (rota) és geofence a clock-in-en.
-- ============================================================================

-- ============================================================================
-- 1. Geofence — munkahelyek földrajzi határai a clock-in-validáláshoz
-- ============================================================================

CREATE TABLE work_location (
  id              uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id       uuid NOT NULL REFERENCES tenant(id),
  company_id      uuid NOT NULL REFERENCES company(id) ON DELETE CASCADE,

  name            varchar(200) NOT NULL,         -- "Központi iroda", "II-es építkezés"
  address         text,
  center_lat      numeric(9, 6) NOT NULL,
  center_lng      numeric(9, 6) NOT NULL,
  radius_meters   integer NOT NULL DEFAULT 100,  -- 100 m alapeset
  is_active       boolean NOT NULL DEFAULT true,

  created_at      timestamp with time zone NOT NULL DEFAULT now(),
  updated_at      timestamp with time zone NOT NULL DEFAULT now()
);

CREATE INDEX idx_work_location_tenant_company
  ON work_location (tenant_id, company_id) WHERE is_active;

ALTER TABLE work_location ENABLE ROW LEVEL SECURITY;
CREATE POLICY tenant_isolation ON work_location
  USING (tenant_id = current_tenant_id());

COMMENT ON TABLE work_location IS
  'Geofence — egy cég tényleges munkahelyei (központ, építkezés, fiók). '
  'A clock-in lokáció ellenőrzése ezekkel szemben történik.';
COMMENT ON COLUMN work_location.radius_meters IS
  'A munkahely középpontjától mekkora kör tekinthető "munkahelyen lévőnek". '
  'Default 100 m — építkezés esetén nagyobb (300-500 m), iroda esetén kisebb (50 m).';

-- A time_entry-be hozzávesszük: kapcsolódó munkahely + ellenőrzés-eredmény
ALTER TABLE time_entry
  ADD COLUMN IF NOT EXISTS work_location_id uuid REFERENCES work_location(id),
  ADD COLUMN IF NOT EXISTS geofence_distance_meters integer,
  ADD COLUMN IF NOT EXISTS geofence_status varchar(20)
    CHECK (geofence_status IS NULL OR
           geofence_status IN ('inside', 'outside', 'no_gps', 'no_location_set'));

COMMENT ON COLUMN time_entry.work_location_id IS
  'Az a munkahely, amelyhez a clock-in/out tartozik (geofence-ellenőrzés alapján).';
COMMENT ON COLUMN time_entry.geofence_status IS
  'inside = a központtól radius_meters-en belül; outside = kívül; '
  'no_gps = a mobil nem küldött lokációt; no_location_set = a cégnek nincs work_location.';


-- ============================================================================
-- 2. Beosztás-tervező (rota) — előre meghatározott műszakok
-- ============================================================================

CREATE TABLE shift_pattern (
  id              uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id       uuid NOT NULL REFERENCES tenant(id),
  company_id      uuid NOT NULL REFERENCES company(id) ON DELETE CASCADE,

  name            varchar(100) NOT NULL,         -- "Általános 8-16:30", "Délutáni"
  start_time      time NOT NULL,                 -- 08:00
  end_time        time NOT NULL,                 -- 16:30
  break_minutes   smallint NOT NULL DEFAULT 30,
  is_active       boolean NOT NULL DEFAULT true,

  created_at      timestamp with time zone NOT NULL DEFAULT now()
);

ALTER TABLE shift_pattern ENABLE ROW LEVEL SECURITY;
CREATE POLICY tenant_isolation ON shift_pattern
  USING (tenant_id = current_tenant_id());

COMMENT ON TABLE shift_pattern IS
  'Műszak-sablonok: kezdő- és záróidő, ebéd-szünet hossza. '
  'A rota-tervezésnél hivatkozni lehet ezekre.';


-- A tényleges beosztás (egy adott napra egy adott dolgozó adott műszakja)
CREATE TABLE shift_assignment (
  id                uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id         uuid NOT NULL REFERENCES tenant(id),
  employee_id       uuid NOT NULL REFERENCES employee(id) ON DELETE CASCADE,
  shift_pattern_id  uuid REFERENCES shift_pattern(id),
  work_location_id  uuid REFERENCES work_location(id),

  shift_date        date NOT NULL,
  start_time        time NOT NULL,
  end_time          time NOT NULL,
  break_minutes     smallint NOT NULL DEFAULT 30,
  notes             text,

  is_published      boolean NOT NULL DEFAULT false,
  -- Csak a publikált beosztás látszik a dolgozónak a mobile-on

  assigned_by_user_id uuid REFERENCES app_user(id),
  created_at          timestamp with time zone NOT NULL DEFAULT now(),
  updated_at          timestamp with time zone NOT NULL DEFAULT now()
);

CREATE UNIQUE INDEX uq_shift_assignment_unique
  ON shift_assignment (employee_id, shift_date);
CREATE INDEX idx_shift_assignment_period
  ON shift_assignment (tenant_id, shift_date) WHERE is_published;

ALTER TABLE shift_assignment ENABLE ROW LEVEL SECURITY;
CREATE POLICY tenant_isolation ON shift_assignment
  USING (tenant_id = current_tenant_id());

COMMENT ON TABLE shift_assignment IS
  'Beosztás (rota) — egy munkavállaló egy adott napra rendelt műszakja. '
  'A clock-in pontosságát ezzel lehet összevetni.';
COMMENT ON COLUMN shift_assignment.is_published IS
  'A nem publikált beosztás csak a HR-nek látható (tervezés alatt). '
  'A publikálás után a dolgozó látja a mobile-on.';
