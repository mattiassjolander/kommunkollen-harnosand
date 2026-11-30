#!/usr/bin/env bash
# Läser tillbaka en säkerhetskopia från kommunkollen-backup.sh (#220).
#
#   kommunkollen-aterlas.sh --prov [DUMPFIL]
#       Läser in dumpen i en tillfällig databas (kommunkollen_prov), räknar tabeller och rader och tar bort
#       databasen igen. Den riktiga databasen rörs inte. Utan DUMPFIL används den senaste i BACKUP_KATALOG.
#
#   kommunkollen-aterlas.sh --utfor DUMPFIL
#       Ersätter den riktiga databasen med dumpen. Backend och insamlaren stoppas under tiden, och en
#       säkerhetskopia av den nuvarande databasen sparas först i BACKUP_KATALOG (fore-aterlasning-*.dump).
#
# Körs på servern, i KOMMUNKOLLEN_KATALOG (standard /opt/kommunkollen). Se docs/drift.md.
set -euo pipefail

KATALOG=${KOMMUNKOLLEN_KATALOG:-/opt/kommunkollen}
cd "$KATALOG"

las_env() {
  local varde
  varde=$(grep -E "^$1=" .env 2>/dev/null | tail -n 1 | cut -d= -f2-) || true
  varde=${varde%\"}; varde=${varde#\"}; varde=${varde%\'}; varde=${varde#\'}
  printf '%s' "${varde:-${2:-}}"
}
LOKAL=$(las_env BACKUP_KATALOG "$KATALOG/backup")

anvandning() {
  sed -n '3,11p' "$0" | sed 's/^# \{0,1\}//' >&2
  exit 2
}

lage=${1:-}
fil=${2:-}
case $lage in
  --prov) [[ -n $fil ]] || fil=$(ls -1 "$LOKAL"/kommunkollen-*.dump 2>/dev/null | sort | tail -n 1) ;;
  --utfor) [[ -n $fil ]] || anvandning ;;
  *) anvandning ;;
esac
if [[ ! -s $fil ]]; then
  echo "Hittar ingen dump: ${fil:-ingen i $LOKAL}" >&2
  exit 1
fi

# Kör ett kommando i db-containern som databasens användare. SQL läses från stdin.
db() { docker compose exec -T db sh -c "$1"; }
psql_i() { db "psql -U \"\$POSTGRES_USER\" -d $1 -v ON_ERROR_STOP=1 -Atq"; }

tabeller_i_dumpen=$(db 'pg_restore --list' < "$fil" | grep -c ' TABLE DATA ' || true)

# Antal tabeller och rader i schemat public.
rakna() {
  psql_i "$1" <<'SQL'
select count(*) || ' tabeller, ' || coalesce(sum((xpath('/row/n/text()',
  query_to_xml(format('select count(*) as n from %I.%I', table_schema, table_name), false, true, '')))[1]::text::bigint), 0)
  || ' rader'
from information_schema.tables where table_schema = 'public' and table_type = 'BASE TABLE';
SQL
}

if [[ $lage == --prov ]]; then
  echo "Provar att läsa in $fil i databasen kommunkollen_prov"
  db 'dropdb -U "$POSTGRES_USER" --if-exists kommunkollen_prov && createdb -U "$POSTGRES_USER" kommunkollen_prov'
  trap "db 'dropdb -U \"\$POSTGRES_USER\" --if-exists kommunkollen_prov'" EXIT
  db 'pg_restore -U "$POSTGRES_USER" -d kommunkollen_prov --no-owner --exit-on-error' < "$fil"
  resultat=$(rakna kommunkollen_prov)
  tabeller=${resultat%% *}
  echo "Inläst: $resultat (dumpen har data för $tabeller_i_dumpen tabeller)."
  if [[ $tabeller -lt $tabeller_i_dumpen ]]; then
    echo "Färre tabeller än i dumpen." >&2
    exit 1
  fi
  echo "Återläsningen fungerar."
  exit 0
fi

# --utfor
echo "Ersätter databasen med $fil."
mkdir -p "$LOKAL"
fore="$LOKAL/fore-aterlasning-$(date +%Y%m%d-%H%M%S).dump"
db 'pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" -Fc' > "$fore"
chmod 600 "$fore"
echo "Den nuvarande databasen är sparad i $fore"

# Backend och insamlaren skriver i databasen. De som körde startas igen efteråt.
igang=$(docker compose ps --services --status running | grep -Ex 'backend|insamlare' || true)
[[ -n $igang ]] && docker compose stop $igang
db 'dropdb -U "$POSTGRES_USER" --force "$POSTGRES_DB" && createdb -U "$POSTGRES_USER" "$POSTGRES_DB"'
db 'pg_restore -U "$POSTGRES_USER" -d "$POSTGRES_DB" --no-owner --exit-on-error' < "$fil"
echo "Inläst: $(rakna '"$POSTGRES_DB"')."
[[ -n $igang ]] && docker compose start $igang
echo "Klart."
