-- ============================================================================
-- Migration 026: Tenant-szintű tax-constant override + audit-log
-- ============================================================================
-- Architektúra-elv (felelősség-megosztás):
--
--   1. A `tax_constants` rendszer-szintű "hivatalos magyar bérszámfejtő-default"
--      értékeket tartalmaz, amelyeket a fejlesztő/szakértő tölt be a friss
--      jogszabály-szöveg alapján.
--
--   2. Ha a tenant felhasználója azt látja, hogy egy érték a tényleges hatályos
--      jogszabályhoz képest téves, vagy egy jogszabály-változás még nem
--      került frissítésre a rendszer-defaultban, **manuálisan felülírhatja**
--      tenant-szinten. Az override:
--        - csak az adott tenant-re vonatkozik
--        - audit-naplózott (ki, mikor, mit írt felül, és MIÉRT)
--        - bármikor visszaállítható a rendszer-default-ra
--
--   3. Ezzel a felelősség egyértelműen megosztott: a szoftver helyes default-ot
--      ad, a felülírt érték helyességéért a felülíró felhasználó vállal
--      felelősséget.
--
-- Az engine TaxConstants-betöltője először az override-okat ellenőrzi a tenant
-- + valid_from szerint, majd fallback-el a `tax_constants` rendszer-default-okra.
-- ============================================================================

BEGIN;

CREATE TABLE IF NOT EXISTS tenant_tax_constant_override (
  id            uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id     uuid NOT NULL REFERENCES tenant(id) ON DELETE CASCADE,
  -- Hivatkozás a `tax_constant_kind` enum-értékre (varchar-ben tároljuk, mert
  -- az enum-bővítés bármikor megtörténhet)
  kind          varchar(80) NOT NULL,
  valid_from    date NOT NULL,
  valid_to      date,                                   -- NULL = nincs felső határ
  value_numeric numeric(18,6) NOT NULL,
  -- Audit-mezők
  reason        text NOT NULL,                          -- KÖTELEZŐ: a felülírás indoka
  created_by    uuid NOT NULL REFERENCES app_user(id),  -- a felülíró felhasználó
  created_at    timestamptz NOT NULL DEFAULT now(),
  -- Soft-delete: ha a felhasználó "reset to default"-ot nyom, NEM töröljük,
  -- hanem cleared_at-tel jelöljük (audit-trail miatt). A loader csak a
  -- cleared_at IS NULL sorokat veszi figyelembe.
  cleared_at    timestamptz,
  cleared_by    uuid REFERENCES app_user(id),
  cleared_reason text,
  UNIQUE (tenant_id, kind, valid_from, cleared_at)
);

-- Index a leggyakoribb lookup-ra (loader: tenant + kind + active)
CREATE INDEX IF NOT EXISTS idx_tax_const_override_lookup
  ON tenant_tax_constant_override (tenant_id, kind, valid_from)
  WHERE cleared_at IS NULL;

-- Row-Level Security a multi-tenant izoláció miatt
ALTER TABLE tenant_tax_constant_override ENABLE ROW LEVEL SECURITY;

CREATE POLICY tenant_tax_const_override_isolation ON tenant_tax_constant_override
  USING (tenant_id = current_setting('app.current_tenant_id', true)::uuid);

CREATE POLICY tenant_tax_const_override_insert ON tenant_tax_constant_override
  FOR INSERT
  WITH CHECK (tenant_id = current_setting('app.current_tenant_id', true)::uuid);

COMMIT;
