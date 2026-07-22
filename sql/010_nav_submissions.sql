-- ============================================================================
-- 010_nav_submissions.sql
-- ----------------------------------------------------------------------------
-- Már elküldött NAV-bevallások követése. Eddig minden generálás új IMP-fájlt
-- készített — a könyvelő nehezen tudta nyomon követni mit, mikor, melyik
-- státuszban adott be. Ez a tábla erre megoldás.
--
-- Életciklus:
--   draft → submitted → accepted (NAV elfogadta)
--                    → rejected (NAV visszadobta — javítás kell)
-- ============================================================================

CREATE TYPE nav_submission_status AS ENUM (
  'draft',       -- Generálva, de még nem adták be NAV-nak
  'submitted',   -- Beadva ÁNYK-n keresztül
  'accepted',    -- NAV által elfogadott
  'rejected'     -- NAV által visszadobott (hibás bevallás)
);

CREATE TYPE nav_form_code AS ENUM (
  'form_2608m',  -- 2608M havi adó-, járulék- és egyéb adatszolgáltatási bevallás
  'form_26t1041' -- 26T1041 belépő/kilépő bejelentés
);

CREATE TABLE nav_submission (
  id                    uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id             uuid NOT NULL REFERENCES tenant(id),
  company_id            uuid NOT NULL REFERENCES company(id) ON DELETE CASCADE,

  -- Mit jelentünk be
  form_code             nav_form_code NOT NULL,
  period_year           smallint,  -- 2608M esetén kötelező; 26T1041 esetén NULL is lehet
  period_month          smallint CHECK (period_month BETWEEN 1 AND 12),

  -- Generált fájl + tartalom-hash (verziókövetés)
  imp_filename          varchar(200) NOT NULL,
  imp_content_hash      char(64) NOT NULL,  -- SHA-256 hex
  employee_count        integer NOT NULL DEFAULT 0,
  total_amount          numeric(14, 2),     -- 2608M esetén az össz NAV-fizetés

  -- Életciklus
  status                nav_submission_status NOT NULL DEFAULT 'draft',
  generated_at          timestamp with time zone NOT NULL DEFAULT now(),
  generated_by_user_id  uuid REFERENCES app_user(id),
  submitted_at          timestamp with time zone,
  submitted_by_user_id  uuid REFERENCES app_user(id),
  nav_acknowledgement_id varchar(50),   -- ÁNYK által visszaadott NAV-iktatószám
  nav_acceptance_at     timestamp with time zone,
  rejection_reason      text,

  -- Megjegyzés (a könyvelő saját megjegyzései)
  notes                 text,

  -- Audit
  created_at            timestamp with time zone NOT NULL DEFAULT now(),
  updated_at            timestamp with time zone NOT NULL DEFAULT now()
);

-- Indexek
CREATE INDEX idx_nav_submission_tenant_company
  ON nav_submission (tenant_id, company_id);
CREATE INDEX idx_nav_submission_period
  ON nav_submission (company_id, form_code, period_year, period_month);
CREATE INDEX idx_nav_submission_status
  ON nav_submission (status, generated_at)
  WHERE status IN ('draft', 'submitted');

-- RLS — a tenant nem láthatja más tenant adatait
ALTER TABLE nav_submission ENABLE ROW LEVEL SECURITY;
CREATE POLICY tenant_isolation ON nav_submission
  USING (tenant_id = current_tenant_id());

-- Egy adott (cég, form, év, hónap)-ra csak egy AKCEPTÁLT bevallás lehet
-- (a draft-ok nem ütköznek — több próbálkozás is lehet)
CREATE UNIQUE INDEX uq_nav_submission_accepted
  ON nav_submission (company_id, form_code, period_year, period_month)
  WHERE status = 'accepted' AND form_code = 'form_2608m';

COMMENT ON TABLE nav_submission IS
  'Az ÁNYK-be feltöltött NAV-bevallások (2608M, 26T1041) követése. '
  'Generálás után draft, submitted/accepted/rejected statuszra mehet.';
COMMENT ON COLUMN nav_submission.imp_content_hash IS
  'A generált IMP-fájl tartalmi SHA-256 hash-e. Két bevallás akkor egyezik, '
  'ha a hash azonos. Ha a könyvelő re-generálja, új hash → új sor.';
COMMENT ON COLUMN nav_submission.nav_acknowledgement_id IS
  'A NAV által visszaadott iktatószám (~"NAV-2026/02/12-XYZ123"). '
  'Az ÁNYK-feltöltés után a könyvelő manuálisan rögzíti.';
