#!/bin/bash
# ============================================================================
#  bin/bootstrap.sh — Telepítés utáni teljes rendszer-feltöltés
# ----------------------------------------------------------------------------
#  Egyetlen szkript ami:
#    1. Lefut minden SQL-migrációt
#    2. Lefuttatja a demó-seed-et (8 dolgozó, 2 cég, cafeteria stb.)
#  
#  Telepítés után, Docker Compose-szal:
#    docker-compose up -d
#    docker-compose exec api bash bin/bootstrap.sh
#  
#  Vagy közvetlen Python-tól:
#    DATABASE_URL=... bash bin/bootstrap.sh
# ============================================================================

set -e

GREEN='\033[0;32m'
YELLOW='\033[0;33m'
RED='\033[0;31m'
NC='\033[0m'

cd "$(dirname "$0")/.."

if [ -z "$DATABASE_URL" ]; then
    echo -e "${RED}DATABASE_URL nincs beállítva${NC}"
    exit 1
fi

# DATABASE_URL-ből kihalászzuk a psql-paramétereket
# postgresql+asyncpg://user:pass@host:port/db → user, pass, host, port, db
PG_REGEX='postgresql\+asyncpg://([^:]+):([^@]+)@([^:]+):([0-9]+)/(.+)'
if [[ "$DATABASE_URL" =~ $PG_REGEX ]]; then
    PGUSER="${BASH_REMATCH[1]}"
    PGPASSWORD="${BASH_REMATCH[2]}"
    PGHOST="${BASH_REMATCH[3]}"
    PGPORT="${BASH_REMATCH[4]}"
    PGDATABASE="${BASH_REMATCH[5]}"
    export PGUSER PGPASSWORD PGHOST PGPORT PGDATABASE
else
    echo -e "${RED}DATABASE_URL parsolási hiba: $DATABASE_URL${NC}"
    exit 1
fi

echo -e "${GREEN}═══ 1. SQL-migrációk futtatása ═══${NC}"
SQL_DIR="${SQL_DIR:-./sql}"
[ ! -d "$SQL_DIR" ] && SQL_DIR="."

for sql in "$SQL_DIR"/0*.sql; do
    [ -f "$sql" ] || continue
    name=$(basename "$sql")
    # Skip 099 (demo) — későb futtatjuk a Python-szkripten keresztül
    if [[ "$name" == "099_"* ]]; then continue; fi
    echo -e "  ${YELLOW}$name${NC}"
    psql -v ON_ERROR_STOP=0 -q -f "$sql" 2>&1 | grep -E "^(ERROR|FATAL)" || true
done

echo ""
echo -e "${GREEN}═══ 2. Demó-seed futtatása (Python) ═══${NC}"
python bin/seed-demo.py

echo ""
echo -e "${GREEN}═══ KÉSZ ═══${NC}"
echo ""
echo -e "${GREEN}  Login URL:${NC}     http://localhost:3000/login"
echo -e "${GREEN}  Email:${NC}         admin@demo.hu"
echo -e "${GREEN}  Jelszó:${NC}        test1234"
echo ""
