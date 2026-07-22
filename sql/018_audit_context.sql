-- ============================================================================
-- 018_audit_context.sql
-- ----------------------------------------------------------------------------
-- Audit-log kiegészítés: az API request IP-címét és User-Agent fejlécét is
-- rögzítjük, ha a FastAPI RLS-dependency beállította a session-változókat.
-- A core audit_log tábla és a kritikus táblák trigger-ei az initial schema-ban
-- már léteznek; itt a trigger-függvényt frissítjük visszafelé kompatibilisen.
-- ============================================================================

CREATE OR REPLACE FUNCTION trg_audit_log() RETURNS TRIGGER LANGUAGE plpgsql AS $$
DECLARE
  v_user_id uuid;
  v_ip inet;
  v_user_agent text;
BEGIN
  BEGIN
    v_user_id := current_setting('app.current_user_id', true)::uuid;
  EXCEPTION WHEN OTHERS THEN
    v_user_id := NULL;
  END;

  BEGIN
    v_ip := NULLIF(current_setting('app.current_ip', true), '')::inet;
  EXCEPTION WHEN OTHERS THEN
    v_ip := NULL;
  END;

  BEGIN
    v_user_agent := NULLIF(current_setting('app.current_user_agent', true), '');
  EXCEPTION WHEN OTHERS THEN
    v_user_agent := NULL;
  END;

  IF (TG_OP = 'INSERT') THEN
    INSERT INTO audit_log (tenant_id, entity_type, entity_id, action, after_state, user_id, ip, user_agent)
    VALUES (NEW.tenant_id, TG_TABLE_NAME, NEW.id, 'insert', to_jsonb(NEW), v_user_id, v_ip, v_user_agent);
    RETURN NEW;
  ELSIF (TG_OP = 'UPDATE') THEN
    INSERT INTO audit_log (tenant_id, entity_type, entity_id, action, before_state, after_state, user_id, ip, user_agent)
    VALUES (NEW.tenant_id, TG_TABLE_NAME, NEW.id, 'update', to_jsonb(OLD), to_jsonb(NEW), v_user_id, v_ip, v_user_agent);
    RETURN NEW;
  ELSIF (TG_OP = 'DELETE') THEN
    INSERT INTO audit_log (tenant_id, entity_type, entity_id, action, before_state, user_id, ip, user_agent)
    VALUES (OLD.tenant_id, TG_TABLE_NAME, OLD.id, 'delete', to_jsonb(OLD), v_user_id, v_ip, v_user_agent);
    RETURN OLD;
  END IF;
  RETURN NULL;
END;
$$;
