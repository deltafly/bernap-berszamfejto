-- ============================================================================
-- 028 — tax_rule: adatvezérelt adószabály-motor (FÁZIS-0 SPIKE)
-- ----------------------------------------------------------------------------
-- A tax_constants (skalár érték) mellé ez a STRUKTURÁLT szabály-definíció: MIRE,
-- MENNYIT, MILYEN FELTÉTELLEL, HOL a levonási vízesésben, és HOVA köt be. A pure
-- interpreter: services/tax_rule_engine.py. Ugyanaz a dátum-érvényes,
-- átfedést-tiltó minta, mint a tax_constants-nál.
--
-- ⚠️ SPIKE: a séma teljes, de az interpreter DB-betöltője (tax_rule -> list[TaxRule])
--    és a kimenet-routing (bérlap/NAV) még nem készült el — az a következő fázis.
-- ============================================================================

CREATE EXTENSION IF NOT EXISTS btree_gist;

CREATE TABLE tax_rule (
  id            uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  -- NULL tenant_id = rendszer-default (minden tenantra); nem-NULL = tenant-felülírás
  tenant_id     uuid REFERENCES tenant(id),
  code          varchar(40)  NOT NULL,
  name          varchar(200) NOT NULL,
  category      varchar(20)  NOT NULL
                  CHECK (category IN ('contribution','tax','credit','levy')),

  valid_from    date NOT NULL,
  valid_to      date,                       -- NULL = nyitott

  -- MIRE számol: 'consolidated_tax_base' | 'named:x' | 'sub:a-b' | 'const:N'
  base_selector varchar(80) NOT NULL,

  rate_kind     varchar(20) NOT NULL
                  CHECK (rate_kind IN ('flat_percent','tiered','fixed_amount','formula')),
  rate_value    numeric(15,4),              -- flat_percent (%) vagy fixed_amount
  tiers         jsonb,                      -- [[limit|null, percent], ...] növekvő sávok
  formula       text,                       -- ha rate_kind='formula' (sandboxolt kifejezés)

  cap           numeric(15,4),              -- eredmény felső korlát
  floor         numeric(15,4),              -- eredmény alsó korlát
  conditions    jsonb NOT NULL DEFAULT '{}'::jsonb,  -- {"employment_kind":"...","base__ge":100000}

  order_index   integer NOT NULL,           -- hol a levonási láncban
  output_name   varchar(40) NOT NULL,       -- erre hivatkoznak a fogyasztók + a láncolás
  affects       varchar(20) NOT NULL DEFAULT 'net'
                  CHECK (affects IN ('net','employer_cost','informational')),
  nav_field     varchar(20),                -- opcionális NAV-mező-kód (2608/M30) a bekötéshez
  rounds_to     numeric(15,4) NOT NULL DEFAULT 1,

  created_at    timestamptz NOT NULL DEFAULT now(),

  -- Konzisztencia: a választott rate_kind-hoz a megfelelő mező legyen kitöltve
  CONSTRAINT chk_rate_shape CHECK (
    (rate_kind = 'flat_percent'  AND rate_value IS NOT NULL) OR
    (rate_kind = 'fixed_amount'  AND rate_value IS NOT NULL) OR
    (rate_kind = 'tiered'        AND tiers     IS NOT NULL) OR
    (rate_kind = 'formula'       AND formula   IS NOT NULL)
  ),

  -- Nincs átfedő érvényesség ugyanarra a (code, tenant) párra. A NULL tenant_id-t
  -- (rendszer-default) egy sentinel-re COALESCE-oljuk, hogy a defaultok közti
  -- átfedést is elkapja. (Mint a tax_constants EXCLUDE-ja, gist + btree_gist.)
  EXCLUDE USING gist (
    code WITH =,
    (COALESCE(tenant_id, '00000000-0000-0000-0000-000000000000'::uuid)) WITH =,
    daterange(valid_from, COALESCE(valid_to, 'infinity'::date)) WITH &&
  )
);

CREATE INDEX idx_tax_rule_lookup ON tax_rule (tenant_id, valid_from, order_index);
