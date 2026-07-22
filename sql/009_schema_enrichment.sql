-- ============================================================================
-- 009_schema_enrichment.sql
-- ----------------------------------------------------------------------------
-- A HR-dokumentum-engine által igényelt mezők hozzáadása a meglévő sémához:
--   - company.representative_*  → a cég képviselőjének adatai (aláírás-blokkba)
--   - employment.job_title       → munkakör megnevezése (munkaszerződés)
--   - employment.workplace_address → munkavégzés tényleges helye
--   - employment.probation_period_months → próbaidő (Mt. 45. § (5) bek.)
-- ============================================================================

-- 1. Cég képviselője (cégszerű aláírás)
ALTER TABLE company
  ADD COLUMN IF NOT EXISTS representative_name varchar(200),
  ADD COLUMN IF NOT EXISTS representative_title varchar(100) DEFAULT 'ügyvezető';

COMMENT ON COLUMN company.representative_name IS
  'A cég képviseletére jogosult személy neve — pl. ügyvezető, igazgató. '
  'A HR-dokumentumok és számfejtési listák aláírás-blokkjában jelenik meg.';
COMMENT ON COLUMN company.representative_title IS
  'A képviselő pozíciója — pl. "ügyvezető", "elnök-vezérigazgató". '
  'Default: ügyvezető.';

-- 2. Munkakör (jogviszonyonként)
ALTER TABLE employment
  ADD COLUMN IF NOT EXISTS job_title varchar(200);

COMMENT ON COLUMN employment.job_title IS
  'A munkavállaló munkaköre — pl. "műszaki előadó", "értékesítési csoportvezető". '
  'A munkaszerződés és a munkáltatói igazolás kötelezően szerepelteti.';

-- 3. Munkavégzés helye (jogviszonyonként eltérhet a cég-székhelytől)
ALTER TABLE employment
  ADD COLUMN IF NOT EXISTS workplace_address text;

COMMENT ON COLUMN employment.workplace_address IS
  'A tényleges munkavégzés helye, ha eltér a cég-székhelytől. '
  'Pl. cég-fióktelep, építkezési helyszín. NULL = a cég mindenkori székhelye.';

-- 4. Próbaidő (Mt. 45. § (5) bek.: max 3 hónap, ill. kollektív szerződéssel max 6)
ALTER TABLE employment
  ADD COLUMN IF NOT EXISTS probation_period_months smallint
    CHECK (probation_period_months IS NULL OR
           (probation_period_months >= 0 AND probation_period_months <= 6));

COMMENT ON COLUMN employment.probation_period_months IS
  'Próbaidő hossza hónapban. Mt. 45. § (5) bek. szerint max 3 hónap, '
  'kollektív szerződéssel max 6 hónap. NULL = nincs próbaidő.';
