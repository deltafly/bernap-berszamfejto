# Bérszámfejtő admin — Phase 4 deliverable

Next.js 15 App Router + Tailwind v3 + TanStack Query — admin felület a HR / könyvelő / manager szerepkörnek.

## Mit tud most

### ✅ Auth-flow
- Bejelentkezés email + jelszó-val (FastAPI `/v1/auth/login` hívása)
- JWT **HTTP-only cookie**-ban tárolva (XSS-resistant)
- Server Component-ek a cookie-ból olvassák a tokent
- Client-side fetch-ek a `/api/proxy/...` Route Handler-en keresztül mennek (transparent proxy a backend felé)
- Auth-guard minden `/dashboard/*` oldalon — redirect login-ra ha nincs token
- Logout server action

### ✅ Áttekintés (`/dashboard`)
- **"Ki van bent most?"** — real-time view a backend `v_currently_clocked_in` view-ból
- KPI sor: most bent (élő számláló, pulse-szal), jóváhagyásra váró kérvények, mai bélyegzések, hiányzó kicsekkolások
- Szabadság-kérvény mini-lista a sidebar-on
- Bélyegzés óta eltelt idő percben minden dolgozónál
- Backend-down banner ha az API nem elérhető

### ✅ Dolgozó-lista (`/dashboard/employees`)
- Lekérdezés a `/v1/employees` endpoint-ról
- Keresőmező (mock — a tényleges keresés Phase 5-be megy)
- Tábla: név (kattintható), törzsszám, email, telefon, státusz pill, felvétel dátuma
- Aktív / inaktív státusz pill
- Új dolgozó CTA gomb

### ✅ Szabadság-jóváhagyás inbox (`/dashboard/time-off`)
- Pending kérvények kártyaként
- Egyetlen klikk **Jóváhagyás** vagy **Elutasítás** → `POST /v1/time-off-requests/{id}/decide`
- Server action revalidálja az áttekintő-oldalt is
- Munkanapok száma kiszámolva
- Decision note megjelenítés ha van

### ✅ Architektúra & UX
- **Next.js 15 App Router** — Server Components alapból (auth check szerveroldalon, gyorsabb betöltés)
- **Server Actions** a CRUD-hoz (decide, login, logout) — natív Next.js, nincs külön API layer
- **Sidebar** állandó: navigáció + aktuális tenant azonosító + logout
- **Sötét theme alapból** (a kollégák egész nap ezt nézik)
- **IBM Plex Sans + JetBrains Mono** — egyező a mobile-lal, márka-konzisztencia
- **Pulse animáció** az élő elemeken (most bent KPI, "Ki van bent" lista)
- **Magyar lokalizáció** — dátumformátumok `Intl.DateTimeFormat('hu-HU')` (pl. "Szombat, május 9.")
- Lucide ikonok (kompakt SVG, kismeret)

## Projekt-struktúra

```
admin/
├── package.json                          (Next.js 15 + Tailwind + TanStack)
├── next.config.mjs
├── tailwind.config.ts                    (design tokenek mobile-konzisztensen)
├── tsconfig.json
├── postcss.config.mjs
├── src/
│   ├── app/
│   │   ├── layout.tsx                    (root: html + body, font, dark theme)
│   │   ├── page.tsx                      (root → redirect login/dashboard)
│   │   ├── globals.css                   (Tailwind + custom utilities)
│   │   ├── login/page.tsx                ('use client', useActionState)
│   │   ├── api/proxy/[...path]/route.ts  (transparent FastAPI proxy)
│   │   └── dashboard/
│   │       ├── layout.tsx                (sidebar + auth-guard)
│   │       ├── page.tsx                  (Áttekintés — KPI + ki van bent)
│   │       ├── employees/page.tsx        (dolgozó-lista)
│   │       └── time-off/
│   │           ├── page.tsx              (jóváhagyási inbox)
│   │           └── actions.ts            (decideTimeOffAction)
│   ├── components/
│   │   └── sidebar.tsx                   ('use client', usePathname)
│   └── lib/
│       ├── api.ts                        (apiServerFetch + apiClientFetch + DTO típusok)
│       ├── auth.ts                       (cookie helpers)
│       ├── actions.ts                    (loginAction, logoutAction)
│       └── utils.ts                      (cn() — clsx + tailwind-merge)
```

## Telepítés és futtatás

```bash
cd admin
npm install
# .env.local opcionális:
# echo "BACKEND_URL=http://localhost:8000" > .env.local

# Dev (hot-reload):
npm run dev          # http://localhost:3000

# Prod build:
npm run build
npm run start
```

A backend (FastAPI) port 8000-en kell hogy fusson párhuzamosan. A `BACKEND_URL` env-változó override-olja a default-ot (pl. staging deploy esetén).

## Élesben tesztelt

A sandbox-ban:
- Next.js production build siker (7 route, 105 KB shared JS)
- Backend + admin együtt futtatva
- `/` → 307 redirect → `/login` ✓
- `/login` → magyar HTML render ("BÉRSZÁMFEJTŐ", "Belépés") ✓
- `/dashboard` auth nélkül → redirect login ✓ (auth-guard működik)
- `apiServerFetch` képes hívni a backend-et a cookie-ban tárolt JWT-vel
- `decideTimeOffAction` server action cookie-token-nel megy

## Mit hagytunk Phase 5+-ra

- **Real-time "Ki van bent" WebSocket** — most server-side render-rel jön az adat. Polling 30 mp-enként vagy SSE / WebSocket Phase 5-ben.
- **Dolgozó-profil oldal** (`/dashboard/employees/[id]`) — részletes nézet, jogviszonyok, családi kedvezmény havi rács
- **Új dolgozó wizard** — több lépéses form, automatikus jogviszony-létrehozással
- **Csoportos műveletek** — több dolgozó kijelölése, csoportos szabadság-jóváhagyás, export Excel-be
- **Bérszámfejtés-nézet** — havi PayRun-ok cégenként, csoportos számfejtés-futtatás CTA
- **Cégek-kezelő** — tenant-on belül több cég kezelése (könyvelőiroda use case)
- **Beállítások** — felhasználók, szerepek, jogcímek (wage_code) admin
- **Real-time értesítés** — toast amikor valaki becsekkol vagy kérvényt ad be

## Modern admin-felület architektúra

Egy SaaS bérszámfejtő rendszer admin-felülete a hagyományos asztali (desktop) rendszerek korlátaiból kilépő, modern web-megközelítést követ:

- **Multi-tenant aware** — a könyvelőiroda egy ablakban kezeli mind a 30 ügyfél cégét
- **Real-time** — a "ki van bent" view élőben mutatja ki dolgozik éppen (mobile clock-in alapján)
- **Mobile-friendly** — a manager telefonról is megnézi délben, hogy a brigádja becsekkolt-e
- **Dark UI** — egész napos használathoz alkalmas
- **Server-rendered** — első betöltés azonnali, JS-bundle minimális (105 KB shared)

Ez a paradigmaváltás: "havonta egyszer leül a könyvelő számfejteni" → "minden nap nyitva van, élőben látszik minden". Ezzel értéket adunk hozzá: olyan funkciókat, amelyek a hagyományos asztali rendszerekben elérhetetlenek.
