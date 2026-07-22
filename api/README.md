# Magyar bérszámfejtő API — Phase 2 deliverable

FastAPI projekt-csontváz, ami REST API-t ad a bérszámfejtő SaaS-hez.

**Leszállítva**:
- ✅ FastAPI alkalmazás 12 endpoint-tal
- ✅ PostgreSQL Row-Level Security middleware (multi-tenant izoláció)
- ✅ JWT auth (argon2 jelszó-hash, OAuth2 password flow)
- ✅ Szerepkör-alapú jogosultság-kezelés (`require_role(...)`)
- ✅ Pydantic v2 schemas — request/response validáció (TAJ-szám, email, telefon, dátum)
- ✅ SQLAlchemy 2.0 async ORM modellek
- ✅ Alembic migration-ek (a `001_initial_schema.sql` futtatása)
- ✅ Pytest tesztpiramis (6 unit + 4 smoke = **10 teszt, mind PASSED**)
- ✅ Élesben futtatott + ellenőrzött (curl + OpenAPI)

## Projekt-struktúra

```
api/
├── pyproject.toml                       # FastAPI, SQLAlchemy 2.0, alembic, asyncpg, pydantic, argon2, jose
├── alembic.ini
├── alembic/
│   ├── env.py
│   └── versions/
│       └── 0001_initial.py              # a 001_initial_schema.sql-t futtatja
├── src/payroll_api/
│   ├── main.py                           # FastAPI app + CORS + router-ek
│   ├── config.py                         # pydantic-settings env-ből
│   ├── db/
│   │   ├── session.py                    # async engine + RLS-aware session
│   │   └── models/__init__.py            # Tenant, AppUser, UserRole, Company, Employee, Employment, TimeEntry, TimeOffRequest
│   ├── core/
│   │   └── auth.py                       # argon2 hash, JWT encode/decode
│   ├── api/
│   │   ├── deps.py                       # get_current_user, get_db_with_rls, require_role
│   │   └── v1/
│   │       ├── auth.py                   # POST /v1/auth/login
│   │       ├── employees.py              # CRUD /v1/employees
│   │       ├── time_entries.py           # mobile clock-in + admin "ki van bent"
│   │       └── time_off.py               # szabadság-kérvény flow
│   ├── schemas/__init__.py               # pydantic DTO-k
│   └── services/
│       └── payroll_engine.py             # a számfejtő rule engine (Phase 1 prototípus)
└── tests/
    ├── conftest.py                       # fixture-ök (DB, client, JWT token)
    ├── test_payroll_engine.py            # 6 unit teszt — családi kedv., járulékkedv., kerekítés, kedvezmények sorrendje
    └── api/test_smoke.py                 # 4 API smoke teszt
```

## Regisztrált endpoint-ok

| Method | Path | Mit csinál |
|--------|------|-----------|
| GET | `/healthz` | Health check (auth nem kell) |
| POST | `/v1/auth/login` | Email + jelszó → JWT token |
| GET | `/v1/employees` | Dolgozó-lista (admin/HR/könyvelő/manager) |
| POST | `/v1/employees` | Új dolgozó (admin/HR) |
| GET | `/v1/employees/{id}` | Egy dolgozó |
| PATCH | `/v1/employees/{id}` | Módosítás |
| POST | `/v1/time-entries/clock` | Mobile clock-in/out (dolgozó) |
| GET | `/v1/time-entries/me/today` | Saját mai bélyegzések (dolgozó) |
| GET | `/v1/time-entries/currently-clocked-in` | Real-time "ki van bent" view (admin/manager) |
| POST | `/v1/time-off-requests` | Szabadság-kérvény beadása (dolgozó) |
| GET | `/v1/time-off-requests/pending` | Jóváhagyásra várók (admin/HR/manager) |
| POST | `/v1/time-off-requests/{id}/decide` | Jóváhagyás/elutasítás |

## Architekturális döntések

### Multi-tenant via PostgreSQL RLS
Minden API-request elején a `get_db_with_rls` dependency beállítja a session-be:
```python
SELECT set_config('app.current_tenant_id', :tid, true);
SELECT set_config('app.current_user_id', :uid, true);
```
A 001_initial_schema.sql-ben minden üzleti táblán policy van:
```sql
CREATE POLICY tenant_isolation ON ... USING (tenant_id = current_tenant_id());
```
**Eredmény**: bármilyen `SELECT * FROM employee` automatikusan csak a saját tenant adatait adja vissza, kódszintű WHERE filter nélkül. Ha hiba van a backendben, a DB akkor is izolál.

### Pydantic-schemák külön a DB modellektől
Az `EmployeeOut` szerződés stabil — a `password_hash` sosem szivároghat ki, akkor sem, ha valaki figyelmetlen. A `tax_id` regex-validált a request-ben, mielőtt a DB-be érne.

### Pure-function payroll engine
A `services/payroll_engine.py` DB-független. Tesztelve van DB nélkül (6 unit teszt). Ez kritikus, mert a számfejtési logika determinisztikus kell legyen — egy adott bemenet adott napon mindig pontosan ugyanazt az eredményt adja, akármikor futtatjuk.

### JWT helyett session? Nem.
SaaS B2B + mobile use-case-ben a JWT egyértelműen jobb: stateless backend, mobile-friendly, könnyű skálázni. Refresh-token flow Phase 3-ra kerül.

## Telepítés és futtatás

```bash
# 1. PostgreSQL adatbázis
createdb payroll_dev
psql payroll_dev -f ../001_initial_schema.sql
psql payroll_dev -f ../002_seed_tax_constants.sql
psql payroll_dev -f ../003_seed_wage_codes.sql

# 2. Python environment
cd api/
cp .env.example .env
# töltsd ki a .env-et: DATABASE_URL, JWT_SECRET
pip install -e ".[dev]"

# 3. Tesztek
pytest -v
# várt: 10 passed

# 4. Indítás
make run
# vagy: uvicorn payroll_api.main:app --reload --port 8000
# OpenAPI doku: http://localhost:8000/docs
```

## Ami HIÁNYZIK / következő lépés

- **Refresh token flow** (most csak access token van, 8 órás lejárattal)
- **SMS OTP login** dolgozói mobil-app-hoz (kódváz a `core/auth.py`-ban van, az endpoint még hiányzik)
- **WebSocket** a real-time admin nézethez ("ki csekkolt be most")
- **Background workerek** (Celery + Redis) csoportos számfejtéshez, PDF-generáláshoz, NAV-ÁNYK exporthoz
- **Több ORM modell** (jelenleg csak 8 entitásnak van Python ORM modellje a 42 közül; a többi raw SQL-lel érhető el)
- **NAV-form definíciók** (2608M, T1041, M30) — Phase 4
- **Bérlap PDF-template** WeasyPrint-tel — Phase 5
- **Bérfeladás export-formátumok** (RLB, Kulcs-Soft) — Phase 5
- **Capacitor mobile app** — KÖVETKEZŐ
- **Next.js admin dashboard** — KÖVETKEZŐ

## Architektúrális választások

A teljes kód **eredeti munka**, jogszabályok alapján Pythonban írva:
- **Pure-function rule engine** — könnyen tesztelhető, deterministic, az adatbázist csak adat-forrásként használja
- **PostgreSQL 16 + Row-Level Security** — multi-tenant SaaS-séma a kezdetektől
- **REST API + mobile + web admin** — modern háromrétegű architektúra
- **Szabványosított, dokumentált adatmodell** — minden mező és enum a magyar bér-jogszabályokra hivatkozó kommentekkel

A magyar bérszámfejtés **szabályai** (Mt., Szja tv., Tbj., családi kedvezmény, kerekítés) jogszabályból jönnek = közkincs. A jogszabály-pontos implementációt a NAV publikus 2608M és 26T1041 kitöltési útmutatói és az ÁNYK-formátum-specifikációi adták.
