# Bérszámfejtő SaaS — Telepítési útmutató

> **Verzió:** v0.4 · **Dátum:** 2026.05.10. · **Célközönség:** rendszergazdák, fejlesztők

Ez az útmutató lépésről lépésre végigvezet a Bérszámfejtő SaaS alkalmazás telepítésén egy üres Linux szerverre. A telepítés átlagos esetben **30–60 perc**.

---

## 1. Rendszerkövetelmények

### Hardver

| Komponens | Minimum | Ajánlott (5–20 ügyfél, 100–500 dolgozó) |
|---|---|---|
| CPU | 2 mag | 4 mag |
| RAM | 4 GB | 8 GB |
| Tárhely | 40 GB SSD | 80 GB SSD |
| Sávszélesség | 100 Mbps | 1 Gbps |

### Operációs rendszer

- **Ubuntu Server 22.04 LTS** vagy újabb (ajánlott)
- Debian 12, RHEL 9, vagy bármilyen modern Linux
- Windows nem támogatott szerverként (csak fejlesztéshez)

### Hálózat

- Statikus publikus IP-cím
- DNS-rekordok: `app.app.example.hu` → szerver IP
- Nyitva: 80/tcp, 443/tcp (HTTPS)

---

## 2. Kétféle telepítési mód

### **A — Docker Compose (ajánlott, gyorsabb)**

Ez a legegyszerűbb és legmegbízhatóbb, mivel minden komponens (PostgreSQL + API + admin-frontend + nginx) egyetlen `docker-compose up` paranccsal indítható.

### **B — Bare-metal (manuális rendszer-szintű telepítés)**

Külön telepítjük a PostgreSQL-t, Python-t, Node.js-t. Több munka, de fínomabb kontroll. Csak akkor válaszd ezt, ha okod van rá.

A 3-4. fejezet az A-módot, az 5. fejezet a B-módot mutatja.

---

## 3. Telepítés Docker Compose-szal

### 3.1 Docker és Docker Compose telepítése

```bash
# Régebbi Docker eltávolítása
sudo apt remove docker docker-engine docker.io containerd runc 2>/dev/null

# Docker hivatalos repo
sudo apt update
sudo apt install -y ca-certificates curl gnupg lsb-release
sudo mkdir -p /etc/apt/keyrings
curl -fsSL https://download.docker.com/linux/ubuntu/gpg | \
  sudo gpg --dearmor -o /etc/apt/keyrings/docker.gpg

echo "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.gpg] \
  https://download.docker.com/linux/ubuntu $(lsb_release -cs) stable" | \
  sudo tee /etc/apt/sources.list.d/docker.list

sudo apt update
sudo apt install -y docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin

# A jelenlegi felhasználó hozzáadása a docker csoporthoz
sudo usermod -aG docker $USER
newgrp docker

# Teszt
docker run hello-world
```

### 3.2 Csomag kicsomagolása

```bash
sudo mkdir -p /opt/payroll-saas
sudo chown $USER:$USER /opt/payroll-saas
cd /opt/payroll-saas

# A payroll_saas_complete.tar.gz feltöltése után:
tar -xzf payroll_saas_complete.tar.gz
mv complete/* .
rmdir complete
```

A struktúra most ez:

```
/opt/payroll-saas/
├── api/               (FastAPI + Dockerfile)
├── admin/             (Next.js admin)
├── mobile/            (Capacitor app forrás)
├── sql/               (12 migráció)
├── deploy/            (nginx.conf)
├── bin/               (backup.sh, seed-tenant.py)
├── docker-compose.yml
├── .env.example
└── README.md
```

### 3.3 Konfiguráció

```bash
cp .env.example .env
nano .env
```

**Kötelezően cserélendő mezők:**

```bash
# DB-jelszó — minimum 16 karakter, generáld ezzel:
#   python3 -c "import secrets; print(secrets.token_urlsafe(24))"
POSTGRES_PASSWORD=  # → másold ide a generált értéket

# JWT-titok — generáld ezzel:
#   python3 -c "import secrets; print(secrets.token_urlsafe(48))"
JWT_SECRET=  # → másold ide a generált értéket

# Domain
API_BASE_URL=https://app.app.example.hu
NEXT_PUBLIC_API_URL=https://app.app.example.hu
CORS_ORIGINS=https://app.app.example.hu

# Email-riasztásokhoz (opcionális)
SMTP_HOST=smtp.gmail.com
SMTP_USER=...
SMTP_PASSWORD=...
```

### 3.4 SSL-tanúsítvány (Let's Encrypt)

```bash
sudo apt install -y certbot

# Stoppoljuk a 80-as portot ha valami foglalja
sudo systemctl stop nginx 2>/dev/null
sudo systemctl stop apache2 2>/dev/null

# Certifikát igénylés
sudo certbot certonly --standalone \
  -d app.app.example.hu \
  --email admin@app.example.hu \
  --agree-tos --no-eff-email

# Tanúsítvány másolása a deploy mappába
sudo mkdir -p /opt/payroll-saas/deploy/ssl
sudo cp /etc/letsencrypt/live/app.app.example.hu/fullchain.pem /opt/payroll-saas/deploy/ssl/
sudo cp /etc/letsencrypt/live/app.app.example.hu/privkey.pem /opt/payroll-saas/deploy/ssl/
sudo chown -R $USER:$USER /opt/payroll-saas/deploy/ssl

# Auto-megújítás cron-ba
echo "0 3 * * * certbot renew --quiet --deploy-hook 'docker-compose -f /opt/payroll-saas/docker-compose.yml restart nginx'" | sudo crontab -
```

### 3.5 Indítás

```bash
cd /opt/payroll-saas

# Build és indítás
docker-compose up -d --build

# Logok követése (kilépés: Ctrl+C)
docker-compose logs -f
```

Várd meg, amíg minden konténer "healthy" státuszba kerül:

```bash
docker-compose ps
```

### 3.6 Adatbázis-migrációk lefuttatása

```bash
# A 12 migráció sorrendben lefuttatása
for f in 001 002 003 004 007 008 009 010 011 012 014 015 016; do
  echo "── Migration $f ──"
  docker-compose exec -T db psql -U $POSTGRES_USER -d $POSTGRES_DB \
    -f /sql/${f}_*.sql -v ON_ERROR_STOP=1
done
```

A 005-ös és 006-os szándékosan hiányzik (skipped, nem kritikus). A 013-as is — a 014-es viszont **kötelező**, az tartalmazza a rota és geofence táblákat.

### 3.7 Első tenant onboarding-ja

#### A. Demó-adatokkal (ajánlott első telepítéshez)

A leggyorsabb módja kipróbálni a rendszert: a **bootstrap profile**-lal egyetlen paranccsal feltöltjük az összes demó-adatot.

```bash
# Egyetlen parancs — minden adatot feltölt
docker-compose --profile bootstrap up bootstrap
```

A bootstrap eredménye:
- **1 demó tenant**: Bornemissza Demo Iroda
- **2 cég**: Eger-Ép Demó Kft. (építőipar) + Egri Csillag Vendéglő Kft. (vendéglátás)
- **8 dolgozó** jogviszonnyal
- **12 munkahely** geofence-paraméterekkel
- **6 cafeteria-elem** katalógus cégenként (SZÉP-kártya, otthontámogatás, sportbérlet stb.)
- **8 SZÉP-kártya allokáció** (250 000 Ft/dolgozó/év)
- **2 bérelőleg** (1 aktív + 1 függőben)

**Login** demo-tenanthoz:
```
URL:    https://app.app.example.hu/login
Email:  admin@demo.hu
Jelszó: test1234
Szerep: tenant_admin + hr_manager + accountant
```

A bootstrap **idempotens** — ha már fut volt, nem duplikálja az adatokat.

#### B. Production tenant (üres, valódi ügyfélnek)

Valódi ügyfél felvételéhez interaktív szkripttel:

```bash
docker-compose exec api python /app/bin/seed-tenant.py
```

A kérdéssorra adott válaszok alapján létrehoz egy üres tenantot, egy céget, és egy admin felhasználót.

### 3.8 Health check

```bash
# API válaszol?
curl https://app.app.example.hu/api/health
# {"status":"ok","version":"0.4"}

# DB-kapcsolat
docker-compose exec db psql -U $POSTGRES_USER -d $POSTGRES_DB -c "SELECT count(*) FROM tenant;"
```

### 3.9 Backup-cron beállítása

```bash
# Backup-script futtathatóvá tétele
sudo chmod +x /opt/payroll-saas/bin/backup.sh

# Cron — napi backup hajnali 2-kor
( crontab -l 2>/dev/null; echo "0 2 * * * cd /opt/payroll-saas && bash bin/backup.sh >> /var/log/payroll-backup.log 2>&1" ) | crontab -

# NAV-szabályzatra (Art. 78. § 8 év) érdemes a BACKUP_RETENTION_DAYS-t legalább
# 2920-ra (8 év) emelni a .env-ben:
#   BACKUP_RETENTION_DAYS=2920
```

### 3.10 Frissítés (új verzió)

```bash
cd /opt/payroll-saas

# Mentés
bash bin/backup.sh

# Új csomag kibontása (felülírja a kódot, megőrzi az adatokat)
tar -xzf payroll_saas_complete_v0.5.tar.gz --overwrite

# Új migrációk lefuttatása (csak a hiányzók)
docker-compose exec -T db psql -U $POSTGRES_USER -d $POSTGRES_DB \
  -f /sql/015_new_migration.sql

# Konténerek újraépítése
docker-compose up -d --build
```

---

## 4. Telepítés Bare-metal módon (B-mód)

Csak akkor válaszd, ha kifejezetten okod van rá.

### 4.1 PostgreSQL 16

```bash
sudo apt install -y postgresql-16 postgresql-contrib-16
sudo -u postgres createuser payroll -P  # interaktív jelszó
sudo -u postgres createdb -O payroll payroll

# Csak localhost-ról elérhető legyen
sudo nano /etc/postgresql/16/main/postgresql.conf
# listen_addresses = 'localhost'
sudo systemctl restart postgresql
```

### 4.2 Python 3.12 + WeasyPrint függőségei

```bash
sudo apt install -y python3.12 python3.12-venv python3-pip \
  build-essential libcairo2 libpango-1.0-0 libpangocairo-1.0-0 \
  libgdk-pixbuf-2.0-0 libffi-dev libssl-dev fonts-dejavu fonts-liberation
```

### 4.3 Node.js 20 (admin frontend-hez)

```bash
curl -fsSL https://deb.nodesource.com/setup_20.x | sudo -E bash -
sudo apt install -y nodejs
```

### 4.4 Backend telepítése

```bash
cd /opt/payroll-saas/api
python3.12 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

# Ellenőrzés
python -c "from payroll_api.main import app; print('OK')"
```

### 4.5 Migrációk

```bash
cd /opt/payroll-saas
for f in 001 002 003 004 007 008 009 010 011 012 014; do
  PGPASSWORD=$POSTGRES_PASSWORD psql -h localhost -U payroll -d payroll \
    -f sql/${f}_*.sql -v ON_ERROR_STOP=1
done
```

### 4.6 Systemd service

```bash
sudo tee /etc/systemd/system/payroll-api.service > /dev/null << 'EOF'
[Unit]
Description=Berszamfejto SaaS API
After=network.target postgresql.service

[Service]
Type=exec
User=payroll
WorkingDirectory=/opt/payroll-saas/api
EnvironmentFile=/opt/payroll-saas/.env
ExecStart=/opt/payroll-saas/api/.venv/bin/uvicorn payroll_api.main:app \
  --host 127.0.0.1 --port 8000 --workers 2
Restart=always
RestartSec=10

[Install]
WantedBy=multi-user.target
EOF

sudo systemctl daemon-reload
sudo systemctl enable --now payroll-api
sudo systemctl status payroll-api
```

### 4.7 Admin frontend

```bash
cd /opt/payroll-saas/admin
npm install
npm run build

# Systemd
sudo tee /etc/systemd/system/payroll-admin.service > /dev/null << 'EOF'
[Unit]
Description=Berszamfejto SaaS Admin
After=network.target

[Service]
Type=exec
User=payroll
WorkingDirectory=/opt/payroll-saas/admin
EnvironmentFile=/opt/payroll-saas/.env
ExecStart=/usr/bin/npm start
Restart=always

[Install]
WantedBy=multi-user.target
EOF

sudo systemctl enable --now payroll-admin
```

### 4.8 Nginx + SSL

A 3.4-ben leírt módon. Az `nginx.conf` ugyanaz; csak a docker-szolgáltatás-nevek helyett localhost-portokat (8000, 3000) használ.

---

## 5. Mobile app build (Android / iOS)

A `mobile/` mappa egy Capacitor-projekt. Ez **opcionális**: a clock-in böngészőből is működik, de a mobil-app jobb élmény.

### Android APK build

```bash
cd /opt/payroll-saas/mobile
npm install
npm run build

# Capacitor sync
npx cap sync android

# Android Studio megnyitása build-eléshez
npx cap open android
# → Android Studio: Build → Generate Signed Bundle / APK
```

Az APK feltölthető a Google Play Console-ba (saját magán szerveren is megosztható az ügyfelekkel).

### iOS

Csak macOS-ről, Xcode-dal:
```bash
npx cap open ios
# Xcode: Product → Archive → Distribute App
```

---

## 6. Hibakeresés

### "Connection refused" az API-ra

```bash
# Konténerek futnak?
docker-compose ps

# API logok
docker-compose logs api --tail=100

# Health endpoint
docker-compose exec api curl http://localhost:8000/health
```

### "FATAL: password authentication failed" PG hiba

A `.env` jelszava nem egyezik a már létrehozott DB-jelszóval. Vagy:
- újra kell generálni a DB-konténert: `docker-compose down -v && docker-compose up -d`
- vagy módosítani: `docker-compose exec db psql -U postgres -c "ALTER USER payroll WITH PASSWORD 'new_password';"`

### PDF-generálás nem megy (WeasyPrint hiba)

Általában fontok hiányoznak. Bare-metal módon:
```bash
sudo apt install -y fonts-dejavu fonts-liberation fonts-noto-cjk
fc-cache -fv
```

### Migráció errort dob

Mindig a sorrendet ellenőrizd: 001 → 002 → 003 → 004 → 007 → 008 → 009 → 010 → 011 → 012 → 014. **Ne hagyj ki egyet sem.**

---

## 7. Karbantartás

| Feladat | Gyakoriság | Parancs |
|---|---|---|
| DB-backup | Naponta | `bash bin/backup.sh` (cron) |
| Backup-tesztelés (restore próba) | Havonta | `gunzip -c backup.sql.gz \| psql ...` |
| OS-frissítés | Havonta | `sudo apt update && sudo apt upgrade` |
| Docker-image frissítés | Negyedévente | `docker-compose pull && docker-compose up -d` |
| SSL-megújítás ellenőrzés | Havonta | `sudo certbot certificates` |
| Naplók ellenőrzése | Hetente | `docker-compose logs --since 7d` |
| Disk-használat | Hetente | `df -h /var/lib/docker` |

---

## 8. Frissítések és változás-követés

A változások a `CHANGELOG.md`-ben. Mielőtt új verzióra frissítenél:

1. **Olvasd el a CHANGELOG-ot** a megjelenő breaking change-ekért
2. **Backup**-olj
3. **Teszt-környezetben** próbáld ki a frissítést
4. **Csak utána** menj élesbe

---

## 9. Támogatás

- Dokumentáció: `README.md`, `USER_GUIDE.md`
- Issue-tracker: (saját GitLab/GitHub)
- Email: support@app.example.hu

---

## 10. Melléklet — NAV M2M-regisztráció

A NAV 2024 vége óta lehetővé teszi bizonyos bevallások **közvetlen beküldését** ÁNYK használata nélkül. Ez gyorsabb és egyszerűbb a végfelhasználónak.

### 10.1 Fejlesztői kliensprogram-azonosító kérés (egyszer)

A Bérszámfejtő SaaS üzemeltetője a NAV-tól szerez kliensprogram-azonosítót:

1. **Kapcsolatfelvétel a NAV-val** szoftverfejlesztőként
2. A NAV küld egy **kliensprogram-azonosítót**
3. Ezt az azonosítót **mindenki használja**, aki a Bérszámfejtő SaaS-t üzemelteti

### 10.2 Felhasználói (könyvelő) regisztráció

Minden új tenant számára egyszer:

1. Bejelentkezés a **NAV Ügyfélportál**-ra (Ügyfélkapun keresztül)
2. **További ügyintézési lehetőségek → Regisztráció kezelése**
3. **Új kliensprogram-regisztráció**
4. **Kliensprogram azonosító** mezőbe: a fenti azonosító
5. **Regisztráció elnevezése**: pl. `Bérszámfejtő SaaS - {cégnév}`
6. Beküldés
7. A NAV az **értesítési tárhelyre** küld egy **aktiváló kódot** PDF-ben (1-3 órán belül)
8. A kódot a könyvelő beilleszti a Bérszámfejtő SaaS-ba (Beállítások → NAV M2M)
9. Az M2M-beküldés engedélyezve

### 10.3 Mit küldhet M2M-mel

- ✅ **T1041** biztosítottak bejelentése
- ✅ **T1042E** egyszerűsített foglalkoztatottak bejelentése
- ✅ **'01** egyéb adó
- ✅ **'58** járulékbevallás
- ⚠ **'08 (2608M)** havi járulékbevallás — egyelőre ÁNYK kötelező

### 10.4 Fallback

Ha M2M-beküldés sikertelen, a Bérszámfejtő SaaS **automatikusan visszaesik** ÁNYK-export módra.

---

**Telepítve, megy minden**? Lépj át a `USER_GUIDE.md`-be a használati útmutatóért.

## v0.9 üzemeltetési kiegészítések

### Sentry

A backend automatikusan inicializálja a Sentry SDK-t, ha a környezetben van DSN:

```bash
SENTRY_DSN=https://... \
ENVIRONMENT=production \
docker-compose up -d
```

### Rate limit

A `slowapi` opcionálisan aktív. Ha telepítve van a requirements alapján, a következő endpointok limitezettek:

- `POST /v1/auth/login` — 10 kérés / perc / IP
- `POST /v1/pay-runs` — 6 kérés / perc / IP
- `POST /v1/pay-runs/run` — 3 kérés / perc / IP

### Audit-log IP és User-Agent

Az `audit_log` tábla már az alapsémában szerepel. Az új `sql/018_audit_context.sql` migráció frissíti a trigger-függvényt, hogy a FastAPI RLS dependency által beállított `app.current_ip` és `app.current_user_agent` session-változókat is rögzítse.

### GDPR export

A belépett felhasználó ZIP exportja:

```bash
GET /v1/me/gdpr-export
Authorization: Bearer <token>
```

A ZIP tartalma:

- `manifest.json`
- `user.json`
- `employee.json`
- `payslip_pay_runs.json`
- `time_entry.json`
- `time_off_request.json`
- `cafeteria_allocation.json`

### Playwright admin E2E

```bash
cd admin
npm ci
npx playwright install chromium
PLAYWRIGHT_BASE_URL=http://localhost:3000 npx playwright test
```

A tesztek a bootstrap demóadatokra építenek, ezért előtte fusson a backend, DB és bootstrap profil.
