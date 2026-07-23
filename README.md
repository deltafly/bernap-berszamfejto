# Bérszámfejtő SaaS — magyar bérszámfejtő rendszer KKV-knek

**Status**: production-ready · 11 magyar bér-zárás dokumentum + 3 NAV-ÁNYK bevallás (2608M, 26T1041, M30) + **23 HR-dokumentum sablon** + jelenléti ív + multi-company + geofence + bérpótlékok + auto-szabadság-egyenleg + bérelőleg-követés + **2026-os cafeteria-modul** · jogszabály-alapú implementáció

---

## Mit tud a rendszer

A magyar bérszámfejtés **teljes havi és életciklus-flow-ját** lefedi B2B SaaS-ként, multi-tenant architektúrával, integrált mobile clock-in-nel és Next.js admin-felülettel.

### Magyar bér-zárás (egyetlen pay_run-számfejtés után automatikus)

```
1. Bérlap PDF / dolgozó                      .pdf
2. Bérjegyzék (cég-mátrix)                   .pdf
3. Banki átutalási lista + magyar bank-CSV   .pdf + .csv
4. Készpénzes kifizetési jegyzék             .pdf
5. Levonási jegyzék (letiltások, gyermektartás) .pdf
6. NAV adó-átutalási bizonylat               .pdf
7. Számfejtett dolgozók listája              .pdf
8. Főkönyvi feladás (RLB-Win, OCTOPUS, NTAX) .csv + .xlsx
9. 2608M ÁNYK-importálható bevallás          .imp
10. 26T1041 belépő/kilépő bejelentés         .imp
11. Havi jelenléti ív (Mt. 134. §)           .pdf
```

### HR-dokumentum-engine (23 sablon, bővíthető)

| Életciklus | Sablon | Jogszabály |
|---|---|---|
| **Belépéskor** | Munkaszerződés | Mt. 42–46. § |
| **Belépéskor** | GDPR adatkezelési tájékoztató | GDPR 13. cikk + Mt. 9–10. § |
| **Belépéskor** | Munkavédelmi oktatás aláírólap | Mvt. 55. § |
| **Belépéskor** | Tűzvédelmi oktatás aláírólap | Ttv. 22. § + 54/2014. BM |
| **Belépéskor** | Kollektív szerződés-elfogadás | Mt. 277. § |
| **Belépéskor** | Alkalmassági orvosi vizsgálatra utalás | 33/1998. NM rendelet |
| Próbaidő végén | Próbaidős értékelés | Mt. 45. § (5) |
| Folyamatosan | Munkáltatói igazolás (bank/vízum) | (általános) |
| Folyamatosan | Jövedelemigazolás (bankhitel) | (általános) |
| Folyamatosan | TB-jogviszony igazolás | Tbj. 5. § |
| **Adóelőleg** | NY29 családi kedvezmény nyilatkozat | Szja tv. 29/A. § |
| **Adóelőleg** | NY30 első házasok kedvezménye | Szja tv. 29/C. § |
| **Adóelőleg** | NY32 25 év alattiak kedvezménye | Szja tv. 29/F. § |
| **Adóév vége** | M30 munkáltatói éves jövedelemigazolás | Szja tv. 49/B. § |
| Igénylés | Bérelőleg-igénylés | Mt. 161. § |
| Igénylés | Szabadság-engedélyező lap | Mt. 122–125. § |
| Fegyelmi | Igazolatlan távollét-figyelmeztetés | Mt. 56. §, 78. § |
| Vagyonkezelés | Vagyonnyilatkozat (kötelezett) | 2007. évi CLII. tv. |
| **Megszűnés** | Felmondási értesítő (munkáltatói) | Mt. 65–66., 69. § |
| **Megszűnés** | Felmondási értesítő (munkavállalói) | Mt. 67., 69. § |
| **Megszűnés** | Közös megegyezéses megszüntetés | Mt. 64. § (1) a) |
| **Megszűnés** | Felmentés a munkavégzés alól | Mt. 70. § (3) |
| **Kilépéskor** | Kilépő igazolás (YTD-jövedelemmel) | Mt. 80. § |

Új sablon hozzáadása: 1 új HTML-fájl + 1 új sor a `DOCUMENT_REGISTRY`-ben — Python-kód-bővítés nem kell.

---

## Architektúra

- **Backend**: Python 3.12, FastAPI, SQLAlchemy 2.0 (async), asyncpg, WeasyPrint (PDF), openpyxl (XLSX), Jinja2
- **DB**: PostgreSQL 16 + Row-Level Security (multi-tenant izoláció)
- **Admin UI**: Next.js 15 + React + TailwindCSS
- **Mobile**: Capacitor (iOS/Android, clock-in)
- **Auth**: JWT (refresh token rotation)
- **Multi-tenancy**: shared schema + `tenant_id` + RLS-policies

### Modulok

```
api/
  src/payroll_api/
    api/v1/                    # REST végpontok (16+)
      auth.py, employees.py, time_entries.py, time_off.py,
      onboarding.py, pay_runs.py, payroll_lists.py,
      nav.py, documents.py, me.py
    services/
      payroll_engine.py        # tisztán-funkcionális számfejtés
      pay_run_service.py       # engine ↔ DB glue
      onboarding.py            # tenant bootstrap
      nav_export/              # ÁNYK 2608M + 26T1041 IMP-generátor
      payslips/                # 9 magyar lista + bérlap
      documents/               # HR-dokumentum-engine
admin/                         # Next.js dashboard
mobile/                        # Capacitor clock-in
sql/                           # 8 migráció
```

---

## Quick start (Docker)

A leggyorsabb módja kipróbálni — egyetlen `.env` fájllal és `docker-compose up`-pal.

```bash
# 1. Klónozd, állítsd be az env-et
cp .env.example .env
nano .env   # adj értelmes JWT_SECRET-et és POSTGRES_PASSWORD-öt

# 2. Indítsd el a stack-et
docker-compose up -d

# 3. Adatbázis-migrációk + demó-adatok feltöltése (egyetlen parancs)
docker-compose --profile bootstrap up bootstrap

# 4. Login
# Nyisd meg: http://localhost:3000/login
# Email:    admin@demo.hu
# Jelszó:   test1234
```

A bootstrap eredménye: **1 demó-tenant + 2 cég + 8 dolgozó + 12 munkahely + cafeteria-katalógus + 8 SZÉP-kártya allokáció + 2 bérelőleg**. Minden admin UI-funkció rögtön lát adatot.

A bootstrap **idempotens** — duplikáció nélkül lefuttatható többször is.

## Deployment

### 1. Adatbázis

```bash
createdb payroll

# Migrációk sorrendben
psql payroll -f sql/001_initial_schema.sql
psql payroll -f sql/002_seed_tax_constants.sql
psql payroll -f sql/003_seed_wage_codes.sql
psql payroll -f sql/004_update_for_2026.sql
psql payroll -f sql/007_remove_demo_seed.sql
psql payroll -f sql/008_add_payment_method.sql
psql payroll -f sql/009_schema_enrichment.sql
psql payroll -f sql/010_nav_submissions.sql
psql payroll -f sql/011_ekho_efo_flags.sql
psql payroll -f sql/012_ekho_efo_constants.sql
psql payroll -f sql/014_rota_geofence.sql
psql payroll -f sql/015_wage_advance.sql
psql payroll -f sql/016_cafeteria.sql
```

### 2. Backend

```bash
cd api
pip install -e .
pip install --break-system-packages weasyprint jinja2 openpyxl asyncpg sqlalchemy fastapi

export DATABASE_URL="postgresql+asyncpg://user:pass@host:5432/payroll"
export JWT_SECRET="<min 32 char secret>"
export ENV=production

uvicorn payroll_api.main:app --host 0.0.0.0 --port 8000
```

### 3. Admin (Next.js)

```bash
cd admin
npm install
NEXT_PUBLIC_API_URL=https://api.your-domain.com npm run build
npm run start
```

### 4. Mobile (Capacitor)

```bash
cd mobile
npm install
npx cap sync ios
npx cap sync android
```

### 5. Onboarding új cég — egyetlen REST hívás

```bash
curl -X POST https://api.your-domain.com/v1/onboarding/bootstrap \
  -H "Content-Type: application/json" \
  -d '{
    "tenant_name": "Példa KFT",
    "company_name": "Példa KFT",
    "company_tax_number": "12345678-1-23",
    "admin_email": "admin@pelda.hu",
    "admin_password": "..."
  }'
```

A hívás atomi módon hozza létre: tenant + cég + admin + 20 wage_code + 13 time_off_type + 46 tax_constant.

---

## Magyar bérszámfejtés 2026 — beépített konstansok

| Tétel | Érték |
|---|---:|
| Minimálbér | 322 800 Ft |
| Garantált bérminimum | 373 200 Ft |
| SZJA | 15% |
| TBJ (egységes) | 18.5% |
| SZHO | 13% |

### NAV-számlaszámok 2026

| Adónem | Kód | Számla |
|---|:---:|---|
| SZJA-előleg | 290 | 10032000-06055950 |
| TBJ | 188 | 10032000-06055688 |
| SZHO | 258 | 10032000-06055912 |

Bevallási és fizetési határidő: tárgyhónapot követő hó **12-éig**.

### Túlóra (rendkívüli munkaidő) szabályozása 2026

**Mt. 109. § és 135. § (3) bek. alapján:**

| Eset | Évi felső határ |
|---|:---:|
| Alapeset | 250 óra |
| Kollektív szerződés | 300 óra |
| Önként vállalt túlmunka (ÖRM) — alapesethez | +150 óra (250+150 = **400 óra**) |
| Önként vállalt túlmunka (ÖRM) — koll. szerz.-hez | +100 óra (300+100 = **400 óra**) |
| **Abszolút maximum / év** | **400 óra** |

**Napi maximum**: 12 óra (rendkívülivel együtt) · **Heti maximum**: 48 óra (rendkívülivel együtt).

**"Nem korlátozott" eset** (Mt. 109. § (4) bek.): csak **baleset, elemi csapás, súlyos kár, az egészséget vagy a környezetet fenyegető közvetlen és súlyos veszély** megelőzése-elhárítása. Általános üzemi terhelés-növekedésre **nem alkalmazható**.

**Tilalmak (Mt. 113. §)** — rendkívüli munkaidő egyáltalán nem rendelhető el:
- várandós nőnek (a várandósság megállapításától)
- gyermekét egyedül nevelő munkavállalónak (a gyermek 3 éves koráig)
- 18 év alatti munkavállalónak
- egészségkárosító kockázat esetén

---

## REST API — végpontok

```
# Authentikáció
POST   /v1/auth/login
GET    /v1/me

# Onboarding
POST   /v1/onboarding/bootstrap

# Dolgozók
GET    /v1/employees
POST   /v1/employees
GET    /v1/employees/{id}
PATCH  /v1/employees/{id}

# Idő-rögzítés
POST   /v1/time-entries/clock
POST   /v1/time-off-requests

# Bérszámfejtés
POST   /v1/pay-runs

# Magyar bér-zárás dokumentumok
GET    /v1/payroll/payslip/{eid}/{y}/{m}.pdf
GET    /v1/payroll/register/{cid}/{y}/{m}.pdf
GET    /v1/payroll/bank-transfer/{cid}/{y}/{m}.pdf|.csv
GET    /v1/payroll/cash-payout/{cid}/{y}/{m}.pdf
GET    /v1/payroll/deductions/{cid}/{y}/{m}.pdf
GET    /v1/payroll/nav-payment/{cid}/{y}/{m}.pdf
GET    /v1/payroll/settled-employees/{cid}/{y}/{m}.pdf
GET    /v1/payroll/ledger-feed/{cid}/{y}/{m}.csv|.xlsx

# NAV ÁNYK-export
POST   /v1/nav/2608/preview
POST   /v1/nav/t1041/preview

# Jelenléti ív (Mt. 134. §)
GET    /v1/timesheets/{employee_id}/{year}/{month}.pdf

# HR-dokumentumok (23 típus)
GET    /v1/documents/types
POST   /v1/documents/{doc_code}.pdf
       # Belépéskor:    munkaszerzodes, gdpr-tajekoztato, munkavedelmi-oktatas,
       #                tuzvedelmi-oktatas, kollektiv-szerzodes-elfogadas, alkalmassagi-vizsgalat
       # Próbaidő:      probaidos-ertekeles
       # Folyamatosan:  munkaltatoi-igazolas, jovedelem-igazolas, tb-jogviszony-igazolas
       # Adóelőleg:     ny29-csaladi-kedvezmeny, ny30-elso-hazasok, ny32-fiatalok-kedvezmenye
       # Adóév vége:    m30-jovedelem-igazolas
       # Igénylés:      berelolg-igenyles, szabadsag-engedelyezo
       # Fegyelmi:      igazolatlan-figyelmeztetes
       # Vagyonkezelés: vagyonnyilatkozat
       # Megszűnés:     felmondas-munkaltatoi, felmondas-munkavallaloi,
       #                kozos-megegyezes, felmentes-munkavegzes-alol
       # Kilépéskor:    kilepo-igazolas
```

---

## Tesztelés

```bash
cd api
DATABASE_URL="postgresql+asyncpg://postgres:postgres@127.0.0.1:5432/payroll_test" \
JWT_SECRET="test_secret_at_least_32_chars_long_xxxxxxxx" \
python -m pytest tests/

# 35 passed, 1 skipped
```

A teszt-DB egy sample céget tartalmaz (Eger-Ép Kft.) 5 dolgozóval. A teszt-flow teljes havi zárást futtat: számfejtés → 9 dokumentum → 2 NAV-bevallás. **Háromszög-konzisztencia** automatikusan ellenőrzött (bérjegyzék = kifizetési listák = NAV-bizonylat = 2608M, 1 Ft kerekítési szóródással).

---

## Hátralevő munka

- Üzleti finomhangolások (ügyfél-onboarding, support folyamatok)
- Esetleges további speciális HR-sablonok (EFO-igazolás, M30 melléklet stb.) — a sablon-engine kész, csak HTML-fájlokat kell hozzáadni
- Bétaüzem visszacsatolása alapján kisebb javítások

---

## Csomag-tartalom

```
api/                       Backend
admin/                     Next.js admin dashboard
mobile/                    Capacitor clock-in
sql/                       8 SQL migráció
deliverables/              22 demo PDF + 2 NAV IMP + 2 CSV/XLSX
README.md                  ez a fájl
```

---

## Magyar bérszámfejtés-funkciók

| Funkció | Státusz |
|---|:---:|
| Magyar 2026 számfejtés | ✅ |
| 2 és 3 gyermekes anyák kedvezménye | ✅ |
| Bérjegyzék mátrix | ✅ |
| Banki + készpénzes kifizetés | ✅ |
| Magyar bank-import CSV | ✅ |
| Levonási jegyzék | ✅ |
| NAV-átutalási bizonylat | ✅ |
| Főkönyvi feladás | ✅ |
| 2608M ÁNYK-IMP | ✅ |
| 26T1041 ÁNYK-IMP | ✅ |
| M30 (éves + részleges) | ✅ |
| HR-dokumentumok (23 sablon) | ✅ |
| Havi jelenléti ív (Mt. 134. §) | ✅ |
| Mobile clock-in | ✅ |
| Multi-tenant SaaS | ✅ |
| REST API minden funkciónak | ✅ |
| Generikus dokumentum-engine | ✅ |
| Geofence + rota-tervező | ✅ |
| Bérpótlékok (Mt. 140-145) | ✅ |
| Auto-szabadság-egyenleg (Mt. 116-120) | ✅ |
| Bérelőleg-követés és auto-levonás | ✅ |
| Mt. 161. § levonási limit | ✅ |

---

**Jogszabályi háttér**: 2012. évi I. tv. (Mt.) · 1995. évi CXVII. tv. (Szja) · 1997. évi LXXX. tv. (Tbj.) · 2018. évi LII. tv. (Szocho) · 1993. évi XCIII. tv. (Mvt.) · GDPR (EU 2016/679) · NAV 2608M és 26T1041 kitöltési útmutatók 2026

**Verzió**: v1.0.1 · 2026.05.10. · 23 HR-sablon

## v0.9 stabilizációs kiegészítések

A jelen csomagban a backend és az admin UI több production-readiness javítást kapott:

- Új service/unit tesztcsomagok a dokumentum-, bérlap-, jelenlétiív-, konszolidációs és bérlista-generátorokhoz.
- Új `api/tests/integration/test_pay_run_e2e.py` E2E számfejtési smoke teszt valós PostgreSQL ellen. DB nélküli sandboxban automatikusan skip-el, Dockeres környezetben végigfuttatja a fresh tenant → pay-run → bérlap PDF → NAV 2608M → banki CSV láncot.
- Admin UI által használt CRUD endpointok kiegészítve: cégek, dolgozók, munkahelyek, cafeteria elemek/allokációk, bérelőleg jóváhagyás/elutasítás/kifizetés.
- `/v1/pay-runs` lista és `/v1/pay-runs/run` cégszintű havi számfejtés endpoint az admin havi számfejtési oldalához.
- `/v1/me/gdpr-export` ZIP export a belépett userhez kapcsolt dolgozói adatokkal.
- Opcionális Sentry inicializálás `SENTRY_DSN` alapján.
- Opcionális slowapi rate limit a login és számfejtés endpointokon.
- Audit-log session context kiegészítés IP és User-Agent adatokkal: `sql/018_audit_context.sql`.
- Admin oldali API-válasz normalizáló helper (`items` wrapper és tömb válasz egyaránt támogatott), Playwright E2E tesztek, sikeres TypeScript ellenőrzés és production build.

### Validációs parancsok

Backend unit/pure tesztek PostgreSQL nélkül:

```bash
cd api
PYTHONPATH=src python -m pytest \
  tests/test_service_registries_and_generators.py \
  tests/test_report_services_without_db.py \
  tests/integration/test_pay_run_e2e.py \
  -q --tb=short
```

Teljes backend teszt Dockeres PostgreSQL-lel:

```bash
docker-compose up -d
docker-compose --profile bootstrap up bootstrap
docker-compose exec api python -m pytest tests/ -v --tb=line
```

Admin ellenőrzés:

```bash
cd admin
npm ci
npx tsc --noEmit
npm run build
npx playwright install chromium
npx playwright test
```

## Szerző

**Molnár Barna** — [LinkedIn](https://www.linkedin.com/in/barna-molnár-01b7b41b0)

## Licenc

MIT — lásd a [LICENSE](LICENSE) fájlt. © 2026 Molnár Barna
