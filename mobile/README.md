# Bérszámfejtő mobile — Phase 3 deliverable

Capacitor + React + Vite csontváz a dolgozói clock-in mobile alkalmazáshoz.
Egyetlen kódbázisból native iOS + Android.

## Működés egy mondatban

A dolgozó megérkezik a munkahelyre, megnyomja a nagy narancssárga gombot, a telefon
beolvassa a fali NFC-tag-et vagy a QR-kódot, az alkalmazás elküldi a backendnek
("`POST /v1/time-entries/clock`") — ha nincs net, lokálba menti és később
automatikusan synceli. Délután ugyanaz, csak akkor a gomb piros és "KI"-t mond.

## Mit lefed Phase 3

### ✅ UI / UX
- **Egyetlen óriási gomb** — fő képernyőn 240px magas, csekkold be / ki
- **Industrial / utilitárius design** — sötét háttér, narancs accent, IBM Plex Sans + JetBrains Mono
- **Status-bar fent**: dolgozó neve, cég, idő, dátum, "Bent vagy / Nincs bent" pill
- **Mai bélyegzések listája** — utolsó események, NFC/QR/manual jelzéssel
- **4 olvasási mód** váltó: Auto / NFC / QR / Kézi
- **Banner-rendszer** info / warning / error visszajelzéshez
- **Magyar nyelv mindenhol**

### ✅ Funkcionalitás
- **Auth**: email + jelszó → JWT token Capacitor Preferences-ben (titkosított)
- **API hívás**: a Phase 2-ben épített FastAPI backbone-hoz csatlakozik
- **NFC-olvasás** (wrapper kész, plugin-választás Phase 4-be — capacitor-nfc-plugin vagy @capgo/capacitor-nfc)
- **QR-olvasás**: `@capacitor-mlkit/barcode-scanning` (Google ML Kit, gyors)
- **GPS** (best-effort, opcionális — Capacitor Geolocation)
- **Haptic feedback**: tap-re medium impact, sikerre success-pattern, hibára error-pattern
- **Offline-first queue**: ha nincs net, lokálba menti, network-listener-rel auto-sync
- **30 mp-enkénti retry** a queue-zott bélyegzésekre
- **API-cím konfigurálás** a login-on (dev/staging/prod URL-ek)

### ✅ Cross-platform stratégia
- Capacitor `Platform.isNativePlatform()` ellenőrzés mindenütt
- Web-fallback minden plugin-hez (manual prompt = pontosan akkor jó, amikor a
  fejlesztő böngészőben tesztel)
- TypeScript strict mode
- Vite production build (~167 KB JS, ~55 KB gzip)

## Projekt-struktúra

```
mobile/
├── package.json                (Capacitor 6 + Vite + React 18 + TS)
├── capacitor.config.ts         (appId, appName, plugin-konfig)
├── vite.config.ts
├── tsconfig.json
├── index.html
├── src/
│   ├── main.tsx                (React entry)
│   ├── App.tsx                 (state machine: loading → unauthed → authed)
│   ├── styles.css              (design tokenek, dark/industrial)
│   ├── lib/
│   │   ├── api.ts              (fetch wrapper, login(), clock(), getTodayEntries())
│   │   ├── storage.ts          (Capacitor Preferences abstraction)
│   │   ├── offline.ts          (queue + auto-sync network-state-listener-rel)
│   │   ├── qr.ts               (BarcodeScanner wrapper, web-fallback)
│   │   ├── nfc.ts              (NFC wrapper — plugin Phase 4)
│   │   └── device.ts           (Geolocation + Haptics)
│   ├── components/
│   │   ├── BigButton.tsx       (a fő nagy gomb)
│   │   └── StatusBar.tsx       (felső infó-sáv)
│   └── pages/
│       ├── LoginPage.tsx
│       └── ClockPage.tsx
└── (android/, ios/             — `npx cap add` után generálódik)
```

## Telepítés és futtatás

### Webes preview (Vite dev server, gyors fejlesztéshez)

```bash
cd mobile
npm install
npm run dev          # http://localhost:5173
# vagy:
npm run build        # Vite production build → dist/
npm run preview      # static server a dist-ből
```

Web-en a NFC/QR plugin-ek manual-prompt fallback-et adnak, így a flow tesztelhető
böngészőben backend nélkül is.

### Native build (Android / iOS)

```bash
# Egyszer-installálás
npx cap add android
npx cap add ios

# Minden buildkor:
npm run build
npx cap sync

# IDE megnyitás (Android Studio / Xcode):
npx cap open android
npx cap open ios
```

Az NFC plugin-t a `package.json`-ba kell adni:
```bash
npm install capacitor-nfc-plugin
# vagy
npm install @capgo/capacitor-nfc
npx cap sync
```

És az NFC capability-t engedélyezni kell (iOS-en Apple Developer fiók is kell).

## Élesben tesztelt

A sandbox-ban Vite dev-server lefutott:
- TypeScript fordítás OK
- Vite build siker (54 modul transzformálva)
- Bundle: 167 KB JS, 6 KB CSS, gzippelve 55 KB
- HTTP-szolgáltatás működik

## Mit hagytunk Phase 4-re

- **SMS OTP login** (jelenleg email + jelszó van — a dolgozók telefonszámmal jönnek be)
- **Tényleges NFC-plugin integráció** és tesztelés Android-on
- **WebSocket** a real-time admin nézet támogatására (dolgozó becsekkol → admin azonnal látja)
- **Push notifications** (FCM / APNS) — pl. "Elfelejtettél kicsekkolni"
- **App-ikon és splash-screen** (jelenleg defaults)
- **iOS App Store + Google Play submission flow**

## Design philosophy

A clock-in app **nem szépnek kell lennie, hanem gyorsnak**. Egy hulladékpiacos
munkás zsebében, kesztyűben, vakító napsütésben kell működnie reggel 6:00-kor.
Ezért:

- **Egyetlen tap-target** — nem kell scrollozni, navigálni, menüzni.
- **Erős színek** — a narancs/vörös kontraszt láthatóvá teszi a gombot kintről is.
- **Mono font az időkijelzésen** — gyors leolvasás, nincs kerning-ingadozás.
- **Csak magyar** — semmi felesleges nyelvi opció.
- **Offline robosztusság** — egy raktárban nincs LTE, de a bélyegzés akkor is megy.

A klasszikus desktop-bérszámfejtő rendszerekkel szemben itt nem séma-szintű különbségről, hanem **paradigmaváltásról** beszélünk: a hagyományos rendszerek
a *könyvelőnek* szólnak (hónap végén papírlapokat ír be), a mi appunk a *dolgozónak*
(napi 2 tap, sosem hazudható meg, sosem felejtődik el).
