# Bérszámfejtő SaaS — Használati útmutató

> **Verzió:** v0.4 · **Dátum:** 2026.05.10. · **Célközönség:** könyvelők, HR-felelősök, dolgozók

Ez az útmutató kétféle felhasználóra van bontva:
- **A. rész** — könyvelők és HR-felelősök (a webes admin-felület)
- **B. rész** — dolgozók (a mobile-app és webes self-service)

---

# A. RÉSZ — Könyvelő / HR-felelős

## 1. Bejelentkezés

Nyissa meg a böngészőben a webes admin-felületet:
```
https://app.app.example.hu
```

Adja meg az emailcímét és jelszavát, amit az onboarding-kor kapott. **Első bejelentkezés után kötelezően változtassa meg a jelszót** a Profil menüpontban.

## 2. Áttekintés (Dashboard)

A bejelentkezés után az áttekintő-oldalon a következő mutatók láthatók:
- Aktív cégek és dolgozók száma
- Az aktuális hónap bér-státusza (számfejtve / kifizetésre vár / kész)
- Lejáró határidők (NAV-bevallás, próbaidő-vége, szabadság-egyenlegek)
- Riasztások (igazolatlan távollétek, geofence-szabálysértés, túlóra-figyelmeztetés)

## 3. Cégek kezelése (Companies)

### 3.1 Új cég felvitele

Egy tenant-on belül több cég is lehet. Új cég felviteléhez:

1. **Cégek** menüpont → **+ Új cég** gomb
2. Töltsd ki:
   - Cégnév, adószám (8-1-2 formátum, pl. `12345678-1-43`)
   - Cégjegyzékszám (pl. `01-09-123456`)
   - Cégcím (irányítószám, város, utca, házszám)
   - Cég-email és telefon
   - Bankszámlaszám (3×8 számjegy)
   - **Cég képviselője** (név + pozíció — ez jelenik meg minden HR-doc aláírás-blokkjában)
3. **Mentés**

### 3.2 Adat-módosítás

A cégadatok bármikor szerkeszthetők. **Figyelem**: ha az adószámot módosítod, a már elkészült NAV-bevallások szempontjából ütközés lehet — egyeztess előbb a NAV-val.

## 4. Dolgozók kezelése (Employees)

### 4.1 Új dolgozó felvétele

1. **Dolgozók** menüpont → **+ Új dolgozó**
2. Adatcsoportok:
   - **Személyes adatok**: név, szül. hely/idő, anyja neve, lakcím, TAJ, adóazonosító
   - **Jogviszony**: kezdő dátum, munkakör, FEOR-08 kód, próbaidő (max 3 hónap), határozott/határozatlan
   - **Bér**: havi bruttó, kifizetési mód (banki / készpénz), banki esetén bankszámla
   - **Szabadság**: alap (Mt. szerint min. 20 nap), pótszabadság (kor, gyermek, fogyatékosság alapján)
   - **Kedvezmények**: családi kedv. gyermekek száma, első házasok, 25 év alatti
3. **Mentés**

A felvétel után automatikusan generálható:
- Munkaszerződés
- GDPR-tájékoztató
- Munkavédelmi és tűzvédelmi oktatás aláírólap
- Alkalmassági orvosi vizsgálatra utalás (ha a munkakör megköveteli)
- Kollektív szerződés-elfogadás (ha a cégnél van)

A 23 HR-sablon a **Dolgozó adatlap → Dokumentumok** fülön egy gombnyomással PDF-ben generálható.

### 4.2 Belépő bejelentés a NAV-nak (26T1041)

Az új dolgozó adatainak rögzítése után **automatikusan generálódik** a 26T1041 ÁNYK-import fájl:
1. **NAV-bejelentések** → **+ Új T1041 belépő**
2. Válaszd ki a dolgozó(ka)t és a belépés időpontját
3. **IMP-fájl letöltése** → ÁNYK-be feltöltés → Beadás NAV-nak

A bevallás-státuszt utána az **NAV-bejelentések** listában tudod követni: `draft` → `submitted` → `accepted`.

### 4.3 Dolgozó kilépése

1. Dolgozó adatlap → **Jogviszony megszüntetés**
2. Válaszd ki a megszüntetés módját:
   - Munkáltatói felmondás (Mt. 65–66. §)
   - Munkavállalói felmondás (Mt. 67. §)
   - Közös megegyezés (Mt. 64. § (1) a))
   - Próbaidő alatti azonnali (Mt. 79. § (1) a))
   - Azonnali hatályú (Mt. 78. §)
3. Add meg a szükséges adatokat (felmondási idő, indok, utolsó munkanap)
4. **Generál**: a megfelelő felmondási értesítő, kilépő-igazolás, jövedelemigazolás, M30, és — ha kell — felmentés a munkavégzés alól (Mt. 70. §)

A kilépéskor a 26T1041 kilépő-bejelentést is kötelezően meg kell csinálni.

## 5. Havi számfejtés (Pay run)

Ez a fő havi munkamenet. **Ajánlott napra**: a tárgyhónap utolsó napja után 5–8 munkanapon belül.

### 5.1 Pay run indítása

1. **Számfejtés** menüpont → **+ Új havi számfejtés**
2. Válaszd ki:
   - **Cég**
   - **Tárgyhónap** (pl. 2026 / április)
   - **Dolgozói kör** (alapból mindenki, de szűrhető)
3. **Adatok ellenőrzése**: a rendszer kilistázza:
   - Jelenléti ívek (Mt. 134. §) — ha hiányos, jelzi
   - Engedélyezett szabadságok és táppénz-igazolások
   - Túlóra-keret (250 / 300 / 400 óra alapján)
   - Bérelőlegek (visszafizetés-ütemezés szerint)
4. **Számfejtés futtatása** — perceken belül kész

### 5.2 Eredmény-ellenőrzés

A pay run elkészülte után a következő dokumentumok automatikusan letölthetők egyetlen "Letöltés mind ZIP-ben" gombbal:

| # | Dokumentum | Cél |
|:-:|---|---|
| 1 | **Bérlap** dolgozónként | A dolgozónak átadva (postán/email-ben) |
| 2 | **Bérjegyzék** (cég-mátrix) | Belső archívum |
| 3 | **Banki átutalási lista + CSV** | A cégbankba feltöltés |
| 4 | **Készpénzes kifizetési jegyzék** | Pénztáros kifizetéshez |
| 5 | **Levonási jegyzék** | Letiltások, gyermektartás követése |
| 6 | **NAV adó-átutalási bizonylat** | NAV-számlákra utaláshoz |
| 7 | **Számfejtett dolgozók listája** | Belső riport |
| 8 | **Főkönyvi feladás** (CSV + XLSX) | Könyvelő-rendszerbe import |
| 9 | **2608M ÁNYK-importálható bevallás** | NAV-bejelentés |
| 10 | **Havi jelenléti ív** dolgozónként | Mt. 134. § archívum |

### 5.3 NAV-bejelentés (2608M)

A pay run végén:
1. **NAV-bejelentések** → **+ Új 2608M**
2. Válaszd ki a tárgyhónapot és a céget
3. **IMP-fájl letöltése** → ÁNYK-be feltöltés
4. NAV elfogadás után a státuszt frissítsd: `submitted` → `accepted` (a NAV-iktatószámmal)

**Határidő**: a tárgyhó+1 hónap **12-éig**.

## 5.3 NAV-bejelentés (2608M)

A pay run végén:
1. **NAV-bejelentések** → **+ Új 2608M**
2. Válaszd ki a tárgyhónapot és a céget
3. **IMP-fájl letöltése** → ÁNYK-be feltöltés
4. NAV elfogadás után a státuszt frissítsd: `submitted` → `accepted` (a NAV-iktatószámmal)

**Határidő**: a tárgyhó+1 hónap **12-éig**.

### NAV M2M közvetlen beküldés (opcionális, gyorsabb)

A NAV 2024-ben elindította az M2M-szolgáltatást: a 2608, T1041 és néhány másik bevallás közvetlenül beküldhető **ÁNYK nélkül**.

A működéshez **előzetes regisztráció** szükséges:

1. **Kliensprogram-azonosító kérés** a NAV-tól (a Bérszámfejtő SaaS fejlesztője ezt megszerzi)
2. A felhasználó (könyvelő) a **NAV Ügyfélportálon** regisztrálja a szoftvert
3. Kap egy **aktiváló kódot**, beállítja a Bérszámfejtő SaaS-ban
4. Innentől a 2608M és T1041 bevallások egy gombnyomásra beküldhetők

A regisztrációs lépéseket az **INSTALL.md M2M-fejezete** tartalmazza részletesen.

## 6. Cafeteria-modul

A **Beállítások → Cafeteria** menüpont alatt a könyvelő:

1. **Cég cafeteria-szabályzatának felvétele**: az alap-katalógusból (SZÉP-kártya, Otthontámogatás, Sportbérlet stb.) kiválasztja, mit ad a cég
2. **Dolgozónkénti allokáció**: minden dolgozónak megadja az éves keretet (pl. SZÉP-kártya 350 000 Ft)
3. **Havi kifizetés rögzítése**: minden hónapban a tényleges felhasznált összeg

A rendszer **automatikusan** számolja:
- A dolgozó éves keretösszegét és a felhasználható maradékot
- Az adótehert kategória szerint (28% / 33% / adómentes / munkajövedelem)
- A cég összes havi cafeteria-költségét

### A 2026-os cafeteria-elemek (alap-katalógus)

| Elem | Kategória | Éves keret 2026 | Adóteher |
|---|---|---|:---:|
| **SZÉP-kártya** | béren kívüli | 450 000 Ft | 28% |
| **Otthontámogatás (35 alatti)** | béren kívüli | 1 800 000 Ft | 28% |
| **Óvodai-bölcsődei** | adómentes | korlátlan (számla alapján) | 0% |
| **Sportbérlet** | adómentes | havi minimálbér × 12 | 0% |
| **Kulturális bérlet** | adómentes | havi minimálbér × 12 | 0% |
| **Csekély értékű ajándék** | egyes meghat. | minimálbér 10%-a | ~33% |

### Mt. 161. § levonási limit

A rendszer automatikusan ellenőrzi a havi levonások felső határát:
- **Gyermektartás**: max nettó 50%
- **Bírósági letiltás**: max nettó 33%
- **Bérelőleg**: max nettó 33%
- **Önkéntes levonás (tagdíj stb.)**: max 33%
- **Mindezek együtt**: max 50% (gyermektartással együtt 66% Vht. 65/A. §)

Ha egy dolgozónál a tervezett levonás túllépi a határt, a rendszer **automatikusan csonkolja** prioritás-sorrendben (gyermektartás → letiltás → bérelőleg → önkéntes), és figyelmeztetést jelenít meg. A maradék összeg a következő hónapra automatikusan átkerül.

## 7. Multi-cég konszolidáció

Ha egy tenant alatt több cég van:

1. **Konszolidáció** menüpont → **Havi áttekintés**
2. Tárgyhónap kiválasztása
3. **PDF letöltése** — a riport tartalmazza:
   - Cégcsoport-szintű KPI-k (összes dolgozó, össz bruttó, össz nettó, össz NAV)
   - Cégenkénti bontás
   - Előző havi összehasonlítás (növekedés/csökkenés)
   - Átlag bruttó/fő cégenként

## 8. Beosztás-tervezés (rota)

### 8.1 Műszak-sablonok

1. **Beállítások** → **Műszak-sablonok**
2. Létrehozhatsz olyan sablonokat mint "Általános 8–16:30", "Délutáni 14–22", "Hétvégi"

### 8.2 Beosztás készítése

1. **Beosztás** menüpont → **Heti / havi nézet**
2. Egérrel húzd a műszak-sablonokat a dolgozó-naptárba
3. **Publikálás** — a publikált beosztást a dolgozó látja a mobile-on

### 8.3 Geofence

1. **Beállítások** → **Munkahelyek (work_location)**
2. Vidd fel a cég tényleges munkahelyeit:
   - Központi iroda (50–100 m sugár)
   - Építkezési helyszín (200–500 m sugár)
   - Boltok (50 m sugár)
3. Mindegyik mellé GPS-koordináta + sugár
4. A clock-in-ek innentől **automatikusan ellenőrzöttek**: a rendszer rögzíti `inside`/`outside` státuszt, és figyelmeztet ha a dolgozó a munkahelyen kívül jelentkezett be.

## 9. HR-dokumentumok generálása

### 9.1 A 23 elérhető sablon

| Életciklus-fázis | Sablon |
|---|---|
| **Belépéskor (kötelező)** | Munkaszerződés, GDPR-tájékoztató, Munkavédelmi és tűzvédelmi oktatás, Kollektív szerződés-elfogadás (ha van), Alkalmassági vizsgálatra utalás |
| Próbaidő végén | Próbaidős értékelés |
| Folyamatosan | Munkáltatói igazolás, Jövedelemigazolás, TB-jogviszony igazolás |
| **Adóelőlegre** | NY29 családi kedvezmény, NY30 első házasok, NY32 25 év alattiak |
| **Adóév végén** | M30 munkáltatói éves jövedelemigazolás (jan 31-ig) |
| Kérelmek | Bérelőleg-igénylés, Szabadság-engedélyező |
| Fegyelmi | Igazolatlan távollét-figyelmeztetés |
| Vagyonkezelés | Vagyonnyilatkozat (kötelezett munkavállalóknak) |
| **Megszűnéskor** | Felmondási értesítő (munkáltatói/munkavállalói), Közös megegyezés, Felmentés a munkavégzés alól |
| **Kilépéskor** | Kilépő igazolás (YTD-jövedelemmel) |

### 9.2 Generálás

A dolgozó adatlapon a **Dokumentumok** fülön:
1. Válaszd ki a sablon típusát
2. Töltsd ki a kötelező mezőket (a rendszer alapból a profil-adatokkal)
3. **PDF generálás** — a fájl rögtön letölthető és kinyomtatható

## 10. Riportok és export

| Riport | Hol | Formátum |
|---|---|---|
| Bér-totál (havi/éves) | Számfejtés → Riportok | PDF + XLSX |
| NAV-fizetési előrejelzés | NAV → Esedékes fizetés | PDF |
| Cégcsoport-konszolidáció | Konszolidáció | PDF |
| Jelenléti ív | Dolgozó → Jelenléti | PDF |
| Főkönyvi feladás | Pay run → Feladás | CSV + XLSX |
| Banki átutalási lista | Pay run → Banki | CSV (magyar bank-formátum) |
| Egyéni dolgozó adatlap | Dolgozó → Export | PDF |

---

# B. RÉSZ — Dolgozó

## 11. Mobile app — Clock-in / Clock-out

### 11.1 Telepítés

A munkáltatótól kapsz egy **APK-fájlt** (Android) vagy **TestFlight-meghívót** (iOS), vagy **böngészőből** is használható: `https://app.app.example.hu/m`.

### 11.2 Bejelentkezés

A munkáltatótól kapod meg az emailcímet és kezdő-jelszót. **Első belépés után változtasd meg.**

### 11.3 Munkakezdéskor

1. Nyisd meg a mobile-appot
2. **Bejelentkezem (clock-in)** gomb — a rendszer rögzíti az időpontot és a GPS-koordinátát
3. Ha a munkahelyen kívül jelentkezel be, figyelmeztetést kapsz — a HR-felelős külön igazolást kérhet
4. **Ha nincs internet**: az app offline rögzít, és amikor visszajön a kapcsolat, szinkronizál

### 11.4 Munkanap végén

1. **Kijelentkezem (clock-out)** gomb
2. Az app megmutatja a mai ledolgozott órát
3. Heti és havi összegzés is megnézhető a **Jelenléti ív** menüpontban

### 11.5 Szabadság-kérelem

1. **Szabadság** menüpont → **+ Új kérelem**
2. Válaszd ki:
   - Kezdő dátum, záró dátum
   - Szabadság típusa (alap, pótszabadság, fizetetlen, BSZ stb.)
   - Indoklás (opcionális)
3. **Beküldés** — a HR-felelős megkapja az értesítést, és jóváhagyja vagy elutasítja
4. Az állapotot ("Várakozik / Jóváhagyva / Elutasítva") a kérelem-listában tudod követni

### 11.6 Bérlap-letöltés

A számfejtés után a bérlapod automatikusan elérhető a **Bérlapok** menüpontban. Letöltheted PDF-ben.

---

# C. RÉSZ — Gyakran ismételt kérdések

## C.1 "A clock-in nem ment, mert nem volt internetem"

Az app offline tárolja, és visszajött kapcsolatkor szinkronizál. A HR-felelős utólagosan is rögzítheti a webes admin-felületen.

## C.2 "A számfejtés rossz adatot mutat"

1. Nézd meg a dolgozó adatlapot — a havi bruttó tényleg az aktuális?
2. Nézd meg a jelenléti ívet — a clock-in-ek tényleg helyesek?
3. Ha hiba van, a számfejtést **vissza tudod vonni** és újra futtatni: Számfejtés → Adott pay run → Visszavonás → Újra futtatás
4. **Figyelem**: ha már beadtad a 2608M-bevallást NAV-nak, akkor új korrekciós bevallást is be kell adni (`-K` jelű)

## C.3 "A NAV elutasította a 2608M-et"

1. NAV-bejelentések → kérdéses bevallás → **státusz: Rejected**
2. Az **rejection_reason** mezőben lesz az indok
3. Korrigáld a hibát (általában adóazonosító- vagy TAJ-szám-elgépelés), és csinálj új bevallást — a régi marad rejected státuszban, az új lesz az aktív

## C.4 "Mt. 161. § levonási limit miatt nem fért be a teljes gyermektartás"

A maradékot a következő hónapra automatikusan átviszi a rendszer. Ha sürgős, a könyvelő manuálisan is fizetheti az érintett összeget — de ez kívül esik a számfejtésen.

## C.5 "Hogyan változtatom meg a kollektív szerződést, ha új verzió van?"

1. **Beállítások** → **Kollektív szerződés** → új verzió feltöltése
2. Az érvénybelépés napjától kezdve automatikusan ezzel számol a rendszer
3. **Minden dolgozónak újra alá kell írnia** az elfogadó nyilatkozatot — ezt egy gombnyomással ki tudod generálni mindenkinek (Tömeges → Kollektív szerződés-elfogadás)

## C.6 "Hogyan vihetek át adatot a régi a régi rendszerből?"

A v0.4-ben még **kézi import**: a régi a régi rendszerből Excel-be exportálhatod a dolgozó-listát, majd a webes adminon **Tömeges import** → CSV/XLSX feltöltés. A pay run-történet importálása nincs automatizálva.

## C.7 "Lehet-e otthonról belépni a clock-inra?"

Csak ha:
- Home-office munkavégzésben dolgozol és a munkáltatód a `Munkahelyek` listához hozzáadta az otthoni címedet, **vagy**
- a HR-felelős manuálisan rögzít egy clock-in-t a webes adminon (te jelented neki)

A geofence ellenőrzést a HR-felelős kikapcsolhatja egy adott munkavállalónak.

## C.8 "Elfelejtettem a jelszavam"

A login-oldalon **Elfelejtett jelszó** linkre kattintva új jelszót küld a rendszer a regisztrált emailcímedre. Ha az email-cím nem elérhető, kérj segítséget a könyvelőtől / HR-től.

---

# D. RÉSZ — Jogszabályi háttér

A rendszer az alábbi magyar és uniós jogszabályokra épül:

| Jogszabály | Mire vonatkozik |
|---|---|
| 2012. évi I. tv. (Mt.) | Munka Törvénykönyve — szerződés, felmondás, szabadság, túlóra, levonás, jelenléti ív |
| 1995. évi CXVII. tv. (Szja tv.) | Személyi jövedelemadó — SZJA-előleg, családi/első házas/25-alatti kedvezmény, M30 |
| 1997. évi LXXX. tv. (Tbj.) | Társadalombiztosítás — TBJ-számolás, biztosítási idő, T1041 |
| 2018. évi LII. tv. (Szocho) | Szociális hozzájárulási adó — 13% |
| 1993. évi XCIII. tv. (Mvt.) | Munkavédelmi törvény — kockázatértékelés, oktatás |
| 1996. évi XXXI. tv. (Ttv.) + 54/2014. BM | Tűzvédelem |
| 33/1998. (VI. 24.) NM | Munkaköri alkalmassági orvosi vizsgálatok |
| GDPR (EU 2016/679) | Adatvédelem |
| 2007. évi CLII. tv. | Vagyonnyilatkozat |
| 2010. évi LXXV. tv. | Egyszerűsített foglalkoztatás (EFO) |
| Vht. 65/A. § | Bírósági végrehajtás — letiltás-felső-határ |

A NAV ÁNYK-export sablonok a hivatalos NAV-2026-os kitöltési útmutatók alapján készültek (2608M, 26T1041).

---

**Kérdés? Hiba?** Lépj kapcsolatba a könyvelőddel vagy a rendszergazdával, vagy nyiss issue-t a verziókövető rendszerben (lásd `INSTALL.md`).
