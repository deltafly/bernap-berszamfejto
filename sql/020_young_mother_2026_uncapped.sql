-- ============================================================================
-- Migration 020: 30 év alatti anyák kedvezménye 2026.01.01-től cap NÉLKÜL
-- ============================================================================
-- Forrás: 2025. évi XIII. törvény (egyes adótörvények módosítása), valamint
-- NAV 2026.01.01-i tájékoztatók (PwC, NAV.gov.hu, Csalad.hu megerősíti).
--
-- A v1.0 sql/004_update_for_2026.sql:42 sora a `young_mother_under_30_tax_exempt_cap_monthly`
-- 2026-os értékét HELYTELENÜL 715 765 Ft/hó cap-pel állította be (`'ELLENŐRIZD'`
-- kommenttel — a fejlesztő érezte, hogy nem stimmel). Két hibát hordozott:
--
--   (a) Téves szám: a 715 765 Ft a 25 év alatti FIATALOK kedvezménye 2026-os
--       értéke, NEM a 30 év alatti anyáké.
--   (b) Téves logika: 2026.01.01-től a 30 év alatti anyák kedvezménye
--       FELSŐ KORLÁT NÉLKÜLI, a teljes bérjövedelem adómentes.
--
-- A javítást a `cap == 0 sentinel = teljes mentesség` mintán keresztül végezzük
-- (a `payroll_engine.py` `_apply_capped_credit` segédfüggvényével), ezért
-- KÓDOT NEM KELL VÁLTOZTATNI — csak az SQL konstanst.
--
-- A 2025-ös 656 785 Ft-os érték HELYES (átlagbér-cap a 2025-ös szabály szerint),
-- ezt érintetlenül hagyjuk.
-- ============================================================================

BEGIN;

UPDATE tax_constants
   SET value_numeric = 0,
       notes = 'cap=0 sentinel: 2025. évi XIII. tv. → 2026.01.01-től teljes mentesség, cap NÉLKÜL'
 WHERE kind = 'young_mother_under_30_tax_exempt_cap_monthly'
   AND valid_from = '2026-01-01';

-- Sanity check: a 2025-ös cap maradjon érintetlen
-- (ez nem update, csak dokumentáció a futtató fejlesztőnek)
-- SELECT kind, valid_from, valid_to, value_numeric, notes
--   FROM tax_constants
--  WHERE kind = 'young_mother_under_30_tax_exempt_cap_monthly';

COMMIT;
