# payroll_saas v1.0.2 — Béta UX hibajavító kiadás

**Kiadás dátuma**: 2026-05-16
**Forrás**: béta-teszt UX/hibajelentés az `admin.app.example.hu` admin-felületre (9 hiba)

## Összefoglaló

Az első béta-teszt egy blokkoló hibát (cég-létrehozás POST 404) és 8 további
UX/helyességi problémát talált az admin-felületen. A v1.0.2 ezeket mind lezárja.
Backend-érintettség nincs — kizárólag a Next.js admin réteg módosul (5 fájl).

## Javítások

### 🔴 Blokkoló

- **Cég-létrehozás POST 404** (`/api/proxy/[...path]/route.ts`): a proxy minden
  HTTP-metódust egyetlen `export { handle as GET, handle as POST, ... }`
  alias-mintával exportált. A Next 15 route-loader ezt nem-determinisztikusan
  kezelte, és a nem-GET metódusoknál (POST/PATCH/DELETE) 404/405-öt adott —
  ezért volt lehetetlen céget felvenni, és ezért bukott a cég-lista GET is.
  Mostantól minden metódus külön nevesített `async function`-ként van
  exportálva, közös `handle()`-re delegálva. (Bug #1, #2)

### 🟠 Űrlap-helyesség

- **Validációs hibák nem tűntek el** javítás után: a mező-`onChange` csak az
  értéket frissítette, a piros hibaüzenet a következő mentésig bent maradt.
  Új `setField()` helper az adott mező hibáját azonnal törli. (Bug #3)
- **Modal X-gomb `type="submit"`**: a megosztott `Button` primitív mostantól
  alapból `type="button"`, és a Modal bezáró gombja explicit `type="button"`.
  Csak az kifejezetten submit-szándékú gomb submitol. (Bug #4)
- **„Adószám” kötelező, de nem volt jelölve**: a címke most `Adószám *`, és a
  kötelező mezők (`name`, `tax_number`) valódi `required` + `aria-required`
  attribútumot kapnak a DOM-ban. (Bug #5)
- **Kétféle felvétel-belépő**: az üres-állapot CTA most ugyanazt a `+ Új cég`
  feliratot/ikont használja, mint a fejléc — ugyanaz a (lg) modal. (Bug #6)
- **Rejtett „ügyvezető” alapérték**: a „Képviselő pozíciója” mező már nem
  előtöltött értéket, hanem placeholder-t használ. (Bug #7)

### 🟡 Fejlécen látszó dev-szövegek

- A Dashboard „Mai bélyegzések” / „Hiányzó kicsekkolás” kártyákról eltávolítva
  a fejlesztői placeholder szöveg (`API endpoint még nincs`,
  `Anomália-detekció Phase 5`). (Bug #8, #9)

### Egyéb (DOM-megfigyelések)

- Az `Input`/`Select`/`Textarea`/`Checkbox` mezők `Math.random()` helyett
  React `useId()`-t használnak — stabil, hidratáció-biztos DOM-azonosítók.
- A cég-modal valódi `<form>` elembe került `onSubmit`-tel (Enter-re ment),
  a mezők `name` + `autoComplete` attribútumot kaptak.

## Alkalmazás

A patch egyetlen `patch -p1`-gyel alkalmazható a v1.0.1 forrásra
(`fixes/v1.0.2-ux-fixes.patch`), 5 fájlt érint. Backend-migráció nincs.
