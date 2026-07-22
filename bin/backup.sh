#!/usr/bin/env bash
# ════════════════════════════════════════════════════════════════════
#  Bérszámfejtő SaaS — DB-backup script
#  ────────────────────────────────────────────────────────────────────
#  NAV-szabályzat: a számfejtési és bejelentési adatokat
#                  legalább 8 évig meg kell őrizni (Art. 78. §).
#
#  Beállítás cron-ba (napi backup hajnali 2-kor):
#    0 2 * * * /opt/berszoft/bin/backup.sh >> /var/log/berszoft/backup.log 2>&1
# ════════════════════════════════════════════════════════════════════

set -euo pipefail

# ─── Beállítások (.env-ből vagy felülírható env-vel) ──────────────
BACKUP_DIR="${BACKUP_DIR:-/var/lib/berszoft/backups}"
RETENTION_DAYS="${BACKUP_RETENTION_DAYS:-90}"
POSTGRES_USER="${POSTGRES_USER:-berszoft}"
POSTGRES_DB="${POSTGRES_DB:-berszoft}"
POSTGRES_HOST="${POSTGRES_HOST:-localhost}"

# ─── Backup-fájl neve ──────────────────────────────────────────────
TIMESTAMP=$(date +%Y%m%d_%H%M%S)
BACKUP_FILE="${BACKUP_DIR}/berszoft_${TIMESTAMP}.sql.gz"

mkdir -p "$BACKUP_DIR"

# ─── Backup ────────────────────────────────────────────────────────
echo "[$(date -Is)] Backup indul: $BACKUP_FILE"

if command -v docker-compose &>/dev/null; then
    # Docker-Compose környezet
    docker-compose exec -T db pg_dump \
      -U "$POSTGRES_USER" \
      -d "$POSTGRES_DB" \
      --clean --if-exists --quote-all-identifiers \
      | gzip > "$BACKUP_FILE"
else
    # Bare-metal Postgres
    PGPASSWORD="${POSTGRES_PASSWORD:-}" pg_dump \
      -h "$POSTGRES_HOST" \
      -U "$POSTGRES_USER" \
      -d "$POSTGRES_DB" \
      --clean --if-exists --quote-all-identifiers \
      | gzip > "$BACKUP_FILE"
fi

echo "[$(date -Is)] Backup kész: $(du -h "$BACKUP_FILE" | cut -f1)"

# ─── Régi mentések tisztítása ──────────────────────────────────────
echo "[$(date -Is)] Tisztítás: $RETENTION_DAYS napnál régebbi mentések törlése..."
find "$BACKUP_DIR" -name "berszoft_*.sql.gz" -mtime +$RETENTION_DAYS -delete -print

# ─── Összegzés ─────────────────────────────────────────────────────
echo "[$(date -Is)] Aktuális mentések:"
ls -lh "$BACKUP_DIR"/berszoft_*.sql.gz | tail -10

echo "[$(date -Is)] Backup befejezve."
