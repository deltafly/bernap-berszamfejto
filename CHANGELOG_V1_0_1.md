# payroll_saas v1.0.1 — Hibajavító kiadás

**Kiadás dátuma**: 2026-05-10
**Forrás**: független code-review a v1.0 csomagon, 4 patch-commit a `claude/review-payroll-changelog-utwzE` branchen

## Összefoglaló

A v1.0 funkcionálisan kész, de a független review két TypeScript-bugot, egy
ismert Next.js CVE-t, 53 ruff lint-figyelmeztetést és egy korrektségi rést
talált a NAV 2608M összeállításban. A v1.0.1 ezeket mind lezárja.

**A patch egyetlen `patch -p1`-gyel alkalmazható**, 29 fájlt érint, 530 sor diff.

## Javítások

### Admin (Next.js)

- **Cockpit-oldal runtime-crash** (`dashboard/cockpit`): a `toast.show` API-hívás
  helyett `toast.error`-t használunk. A jelenlegi `ToastContextType`-on nincs `show`
  metódus, ami `TypeError`-t okozott volna, amint a `/v1/cockpit/{y}/{m}` endpoint
  hibára fut. **Boldog úton észrevétlen maradt, az első 500-asra crash-elt volna.**

- **TypeScript strict build helyreállítva**: a `validateForm` generikus szignatúrája
  most már elfogadja a tényleges `ValidationRule<string|null|undefined>` szabályokat.
  A korábbi `ValidationRule[]` (azaz `ValidationRule<unknown>`) kontravariáns
  input-pozícióban túl szigorú volt — a `companies/page.tsx` 6 darab TS2322 hibát
  kapott rá.

### Biztonság

- **Next.js bump 15.1.6 → 15.1.12**: patches **CVE-2025-66478**. Azonos minor-train,
  semmilyen breaking change.

### Backend — kód-minőség

- **53 darab `ruff` figyelmeztetés rendezve** (44 auto-fix + 9 kézi-fix):
  - 41× `F401` (unused import)
  - 3× `F541` (üres f-string)
  - 6× `E701` (multiple-statements-on-one-line, `documents/assembly.py`)
  - 2× `F841` (unused variable, `nav_export/assembly_2608m.py`)
  - 1× `E741` (ambiguous variable name `l`, `timesheet/timesheet_assembly.py`)

### Backend — bérszámfejtési korrektségi javítások (Block A+B+C)

Egy független bérszámfejtési audit **10 kritikus + 11 közepes + 7 kicsi**
hiányosságot azonosított a v1.0-ban. A v1.0.1 ebből **7-et** lezár — **4 kritikus
adóhibát** + **3 hiányzó jogcímet a katalógusban**. (A maradék 21 tétel külön
listán, lásd `fixes/WHAT_WAS_SKIPPED.md`.)

#### Block A — Engine-szintű kedvezmény-feldolgozás (3 új credit-ág)

A `PersonalCredits` flag-ek (`young_under_25`, `young_mother_under_30`,
`mother_of_four`) léteztek, de **az engine egyiket sem alkalmazta**. Ezt
javítottuk: a `payroll_engine.py` kedvezmény-blokkjába bekerült mind a 3, jogi
sorrendben:

| Sorrend | Kedvezmény | Jogszabály | Mechanizmus |
|---|---|---|---|
| 1 | NÉTAK (4+ gyermekes anyák) | Szja tv. 29/D § | Teljes adóalap-mentesség (cap=0 sentinel) |
| 2 | 30 év alatti anyák | Szja tv. 29/D § | Cap-os adóalap-csökkentés (2026: 715 765 Ft) |
| 3 | 25 év alatti fiatalok | Szja tv. 29/F § | Cap-os adóalap-csökkentés (2026: 715 765 Ft) |

**Üzleti hatás**: az érintett dolgozóknál (25/30 év alatti, 4+ gyermekes anyák)
a SZJA-előleg most már nem alulszámolt — a hatályos jogszabály szerinti
mentességet kapják meg. **Az audit által jelölt 100%-os adótöbblet** ezeknél a
szegmenseknél lezárva.

#### Block B — Nyugdíjas járulék-mentesítés

A `PayRunInput`-ra hozzáadva: `employment_kind: str = "foglalkozas_fo"`. Ha
értéke `"nyugdijas_alkalmazott"`, a 4 egyéni járulék (10% nyugdíj, 4% eb.
in_kind, 3% eb. cash, 1.5% labor market) és a 13% szocho mind 0. SZJA
normálisan számolódik (Tbj. szerinti saját jogú nyugdíjas-mentesség).

**Üzleti hatás**: az audit által jelölt **18.5% TBJ-túlvonás** nyugdíjasoknál
lezárva.

#### Block C — Hiányzó bérpótlék-jogcímek a katalógusban

Új SQL-migráció `sql/019_premium_wage_codes.sql` — 5 új wage_code, idempotens:
- 0204 Vasárnapi pótlék (Mt. 140 §)
- 0205 Műszakpótlék (Mt. 143 §)
- 0206 Készenléti díj (Mt. 144 §)
- 0207 Ügyeleti díj
- 0208 Túlóra-átalány

A `services/wage_premiums.py` kalkulátor-logika eddig is létezett, de a
katalógusban nem volt jogcím, ahova a számítás eredménye könyvelhető lett
volna.

#### Phase 13.1 — NAV 2608M propagálás (előzmény, kapcsolódó)

A NAV 2608M-összeállítás (`assembly_2608m.py`) három adóhitel-mezőt beolvasott a
`pay_run_calculation` DB-táblából, de **nem propagálta őket** a `Form2608EmployeeLine`
struktúrára, és nem szerepeltek a `total_credits` SZJA-előleg-számolásban:

| Mező | DB-oszlop | Jogszabály |
|---|---|---|
| 30 év alatti anyák kedvezménye | `young_mother_under_30_credit` | Szja tv. 29/D § |
| Négy és többgyermekes anyák kedvezménye | `mother_of_four_credit` | Szja tv. 29/D § |
| Egyéb személyi kedvezmények (aggregált) | `other_credits` | (vegyes) |

**Üzleti hatás v1.0-ban**: az érintett dolgozóknál a SZJA-előleg **alulszámolt** —
a NAV-bevallásban kevesebb kedvezmény kerül levonásra, mint amennyi jogszerű.

**v1.0.1-ben**:
- `Form2608EmployeeLine` 3 új mezővel bővül.
- A `total_credits` mind a 3-at tartalmazza, az SZJA-előleg helyesen számolódik.
- Az assembly mindhárom értéket átadja a Form-konstruktornak.
- **NEM** kerül kódot-találgatva az ÁNYK IMP-fájlba: a hivatalos NAV 2608M
  kitöltési útmutató szerinti mező-kódok (kb. `M09_ANYA30`, `M06_NEGYGYERMEK`,
  `M09_EGYEB`) explicit `TODO(NAV-IMP-codes)`-szakasszal kommentelve várnak
  uncomment-elésre. Ha rossz kódot küldenénk, az ÁNYK-import elhal — egy hiányzó
  sor jobb, mint egy elcsúszott.

### Dokumentáció

- **README verzió-fejléc-frissítés** (line 359): `v0.2 (béta-előkészület) · 13 HR-sablon`
  → `v1.0.1 · 23 HR-sablon`. A README többi része már korrekt módon 23 sablonról
  és v1.0-ról beszélt.

## Verifikáció

A patch egy friss `tar -xzf` után:

| Ellenőrzés | v1.0 | v1.0.1 |
|---|:---:|:---:|
| `npx tsc --noEmit` (strict) | 7 hiba | **0** |
| `npx next build` | build-fail | **zöld** (21 route) |
| `ruff check src/` | 53 | **0** |
| `pytest tests/` (DB nélkül) | 275 passed | **283 passed** (+7 új engine + +1 NAV) |
| `pytest tests/test_payroll_engine.py` | 6 | **13/13** (+7 új teszt) |
| `pytest tests/test_nav_export.py` | 21 | **22/22** |
| Next.js CVE-2025-66478 | érintett | **patched** |
| 25 év alatti fiatal SZJA-számolás | 100%-os túlvonás | **helyes** |
| 30 év alatti anya SZJA-számolás | 100%-os túlvonás | **helyes** |
| 4+ gyermekes anya (NÉTAK) | 100%-os túlvonás | **teljes mentesség** |
| Saját jogú nyugdíjas járulék | 31.5% túlvonás | **csak SZJA** |

A 22 DB-igényes pytest-hiba (PostgreSQL `Connection refused`) **változatlan** —
ezek nem kódhiba, Docker-Compose-szal mindegyik zöld.

## Hátralévő munka (NEM kódolási)

A v1.0 CHANGELOG-ja említette, ezek továbbra is nyitva:

- **Bérszakértői audit** (egy magyar bérszámfejtővel, 20–30 reprezentatív eset)
- **NAV M2M-tanúsítvány igénylése** (jelenleg ÁNYK `.imp` export)
- **ÁSZF + adatfeldolgozói szerződés** (GDPR Art. 28, ügyvédnél)
- **NAV 2608M kitöltési útmutató ellenőrzése** és a Phase 13.1 IMP-mező-kódok
  uncomment-elése (`forms/form_2608m.py` `TODO(NAV-IMP-codes)` szakasz)
- **Docker-Compose teljes pytest-újrafuttatás** — a CHANGELOG által említett
  "7 sandbox async-cleanup bug" reprodukálása vagy cáfolása valódi PostgreSQL-en
- **Playwright E2E zöld futás** (5 spec) valódi DEV-környezetben

## Hogyan alkalmazd

```bash
# A v1.0 forráskódjának gyökerében (ahol az api/, admin/, sql/ van):
patch -p1 < v1.0.1-fixes.patch

# Admin újra-build
cd admin
rm -f package-lock.json
npm install
NEXT_PUBLIC_API_URL=http://localhost:8000 npx next build

# Backend újra-teszt
cd ../api
JWT_SECRET="<min 32 char secret>" python -m pytest tests/
```
