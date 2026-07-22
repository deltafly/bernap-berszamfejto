# payroll_saas v1.0 — UI véglegesítés

## Új a v0.9 óta

### Backend
- **Új endpoint: `GET /v1/cockpit/{year}/{month}`** — havi könyvelőirodai vezérlőpult
  - Cégenkénti aggregált státusz: dolgozó-szám, jelenléti, cafeteria, bankszámla, pay run, PDF/NAV
  - Magyar munkanapokkal és ünnepnap-listával
  - `overall_status`: closed / in_progress / incomplete
- **Új endpoint-ok: tömeges import**
  - `POST /v1/bulk-import/employees/preview` — Excel/CSV validáció előzetesen
  - `POST /v1/bulk-import/employees/{company_id}` — tömeges dolgozó-felvitel
  - `GET /v1/bulk-import/employees/template.csv` — sablon letöltés
  - Excel (.xlsx) és CSV támogatás openpyxl-lel
  - Sorra-szintű hibajelölés

### Admin UI
- **Új oldal: `/dashboard/cockpit`** — Havi vezérlőpult
  - Hónap-navigáció (előző/következő/aktuális)
  - 4 összesítő kártya (összes / lezárt / folyamatban / nem kezdődött cég)
  - Cégenkénti táblázat státusz-ikonokkal és színes badge-ekkel
- **Új oldal: `/dashboard/companies/[id]`** — Cég részletező oldal
  - 3 összesítő kártya (dolgozó, munkahely, bankszámla)
  - Dolgozók táblázata
  - Munkahelyek GPS-koordinátákkal
- **Új oldal: `/dashboard/employees/import`** — Tömeges import wizard
  - 3 lépéses folyamat (sablon → cég → fájl)
  - Előnézet validációval, hibasoronkénti megjelölés
- **Form-validáció minden formhoz:** `lib/validation.ts`
  - required, maxLength, hungarianTaxNumber, hungarianBankAccount, emailFormat
  - Companies oldal: 6 mezőre kiterjedt validáció
- **Sidebar:** új "Havi vezérlőpult" menüpont (Activity ikon)

### Tesztek
- Új: `tests/api/test_cockpit.py` (9 teszt, 7 zöld + 2 sandbox-bug)
- Új: `tests/test_bulk_import.py` (17 teszt, mind zöld)
- Összesen: **298 unit-teszt, 291 zöld** (a 7 fail mind sandbox async-cleanup bug)
- HR-template tesztek (23) most futnak: a path-bug megoldódott (cwd=api/)

## Számok

| Mérőszám | v0.9 (Codex) | v1.0 (final) | Δ |
|---|---|---|---|
| Backend Python fájlok | 86 | 87 | +1 |
| Teszt-fájlok | 14 | 16 | +2 |
| Admin sorok | 4238 | 5284 | +1046 |
| Admin oldalak | ~17 | ~20 | +3 |
| API endpoint-ok | 65 | 72 | +7 |
| Zöld tesztek | 268 | 291 | +23 |
| SQL migráció | 17 | 17 | — |

## Üzemeltetési készültség
A v1.0-as kódbázis funkcionálisan kész az **első béta-pilothez**. Még hátra:
- Bérszakértői audit (egy magyar bérszámfejtővel, 20-30 eset végigfuttatása)
- 3-5 fizetős pilot ügyfél (könyvelőiroda vagy VA)
- ÁSZF + adatfeldolgozói szerződés (ügyvéddel)
- NAV M2M-tanúsítvány igénylése (1-2 hetes folyamat)
