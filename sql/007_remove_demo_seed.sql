-- ============================================================================
-- 007_remove_demo_seed.sql
-- ----------------------------------------------------------------------------
-- Eltávolítja a 003-as seedből származó "DEMO Tenant + Demo KKV Kft. + Kovács
-- József" fixture-rekordokat. Üzleti adatot nem hagyunk a DB-ben — az első
-- ügyfél a /v1/onboarding/bootstrap endpoint-tal hozza létre a saját
-- rekordjait.
--
-- A wage_code, time_off_type, deduction_type törzsadatok megmaradnak — ezek
-- jogszabály-szerű master-adatok, ÉS minden tenant-hoz külön példányban kell
-- hogy létezzen, tehát ezeket az onboarding flow másolja át a sablon-tenantból.
--
-- A "DEMO Tenant" maradt törzsadat-szolgáltató SABLON-ként: új tenant
-- létrehozásakor a wage_code-jait átmásoljuk az új tenant-hoz, de a céges
-- adatokat nem.
-- ============================================================================

BEGIN;

-- 1. A "Demo KKV Kft."-hez kötődő mindenféle rekord törlése (cascade-elve)
DELETE FROM pay_run_calculation
 WHERE pay_run_id IN (
   SELECT pr.id FROM pay_run pr
     JOIN company c ON c.id = pr.company_id
    WHERE c.name = 'Demo KKV Kft.'
 );
DELETE FROM pay_run_income
 WHERE pay_run_id IN (
   SELECT pr.id FROM pay_run pr
     JOIN company c ON c.id = pr.company_id
    WHERE c.name = 'Demo KKV Kft.'
 );
DELETE FROM pay_run
 WHERE company_id IN (SELECT id FROM company WHERE name = 'Demo KKV Kft.');

DELETE FROM time_entry
 WHERE employee_id IN (
   SELECT e.id FROM employee e
     JOIN company c ON c.id = e.company_id
    WHERE c.name = 'Demo KKV Kft.'
 );
DELETE FROM time_off_request
 WHERE employee_id IN (
   SELECT e.id FROM employee e
     JOIN company c ON c.id = e.company_id
    WHERE c.name = 'Demo KKV Kft.'
 );
DELETE FROM employment
 WHERE employee_id IN (
   SELECT e.id FROM employee e
     JOIN company c ON c.id = e.company_id
    WHERE c.name = 'Demo KKV Kft.'
 );
DELETE FROM employee
 WHERE company_id IN (SELECT id FROM company WHERE name = 'Demo KKV Kft.');
DELETE FROM company WHERE name = 'Demo KKV Kft.';

-- 2. A DEMO Tenant TÖRZSADATAIT (wage_code, time_off_type, etc.) MEGTARTJUK,
--    mint sablon-katalógust az onboarding flow számára. De a tenant-rekord
--    nevét átírjuk, hogy ne lássák a felhasználók "Demo" névvel.
UPDATE tenant
   SET name = '__SYSTEM_TEMPLATE__'
 WHERE name = 'DEMO Tenant';

COMMIT;
