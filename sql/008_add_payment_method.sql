-- ============================================================================
-- 008_add_payment_method.sql
-- ----------------------------------------------------------------------------
-- A magyar bérszámfejtésben a kifizetés módja jogviszonyonként eltérhet:
--   - bank_transfer: a leggyakoribb, banki átutalás
--   - cash:          készpénzes (alkalmi munka, kis cégek, idős dolgozók)
--   - postal:        posta utalvány (ritka, idős/vidéki dolgozók)
-- A bankszámlaszám csak akkor kötelező, ha bank_transfer.
-- ============================================================================

DO $$ BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_type WHERE typname='payment_method') THEN
    CREATE TYPE payment_method AS ENUM ('bank_transfer', 'cash', 'postal');
  END IF;
END $$;

-- A `bank_transfer` lenne a logikus default, DE: amíg nincs számlaszám, a
-- cash a biztonságos állapot. A könyvelő majd átállítja, amikor megadja
-- a számlaszámot.
ALTER TABLE employment
  ADD COLUMN IF NOT EXISTS payment_method payment_method
    NOT NULL DEFAULT 'cash';

ALTER TABLE employment
  ADD COLUMN IF NOT EXISTS bank_account_number varchar(34);

-- Validáció: ha bank_transfer, a számlaszám kötelező
ALTER TABLE employment
  DROP CONSTRAINT IF EXISTS employment_bank_account_required;
ALTER TABLE employment
  ADD CONSTRAINT employment_bank_account_required
    CHECK (
      payment_method <> 'bank_transfer'
      OR (bank_account_number IS NOT NULL AND bank_account_number <> '')
    );
