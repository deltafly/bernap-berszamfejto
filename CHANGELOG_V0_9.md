# payroll_saas v0.9 módosítási összefoglaló

## Backend

- Javítva: `user.tenant_id` / `user.user_id` hibás hivatkozások → `user.tid` / `user.sub`.
- Javítva: `pay_run_service.py` hibás `INSERT INTO pay_run` SQL zárójelezés.
- Javítva: `load_wage_codes()` UUID tömb cast PostgreSQL/asyncpg kompatibilitáshoz.
- Kiegészítve: `pay_run_calculation` snapshot most menti az adó-, járulék-, szocho-, kerekítési és nettó mezőket is.
- Új: `GET /v1/pay-runs` és `POST /v1/pay-runs/run`.
- Új/kiegészített CRUD: companies, employees, work-locations, cafeteria elements/allocations, wage-advance approve/reject/pay-out.
- Új: `GET /v1/me/gdpr-export` ZIP export.
- Új: opcionális Sentry és slowapi rate limit.
- Új: `sql/018_audit_context.sql` audit IP/User-Agent context.

## Tesztek

- Új: `tests/test_service_registries_and_generators.py`.
- Új: `tests/test_report_services_without_db.py`.
- Új: `tests/integration/test_pay_run_e2e.py`.
- Sandboxban futtatott eredmény: `124 passed, 1 skipped` a DB nélküli új/service tesztcsomagon.
- Teljes backend sandbox eredmény PostgreSQL nélkül: `254 passed, 1 skipped, 10 failed, 7 errors`; a hibák DB connection refused eredetűek.

## Admin

- Új: `src/lib/api-shape.ts` API válasz-normalizáló helper.
- Javítva: admin oldalak kezelik az `{ items: [...] }` és `[...]` válaszokat is.
- Új: Playwright E2E tesztek az `admin/e2e/` mappában.
- Ellenőrizve: `npx tsc --noEmit` sikeres.
- Ellenőrizve: `npm run build` sikeres.

## Nem befejezett / külön nagyobb scope

- Valódi NAV M2M beküldés nincs implementálva; továbbra is ÁNYK/IMP export van.
- Emailes bérlapküldés SDK-s integráció nincs teljesen bekötve.
- Docker/PostgreSQL hiányában ebben a sandboxban a DB-függő backend tesztek és Playwright böngészős futtatás nem validálható teljesen.
