#!/usr/bin/env bash
# Daglig säkerhetskopia av Kommunkollens databas (#220). Körs på servern av kommunkollen-backup.timer.
#
# 1. pg_dump i custom format från db-containern till BACKUP_KATALOG/kommunkollen-ÅÅÅÅ-MM-DD.dump.
#    Dumpen kontrolleras med pg_restore --list innan den sparas.
# 2. Dumpen kopieras till BACKUP_MAL, en plats utanför servern: en monterad katalog (/mnt/nas/kommunkollen)
#    eller en katalog på en annan dator över SSH (backup@nas:/volume1/kommunkollen).
# 3. Dumpar äldre än BACKUP_DAGAR dagar (standard 14) tas bort, både lokalt och på BACKUP_MAL.
#
# Inställningarna läses ur .env i KOMMUNKOLLEN_KATALOG (standard /opt/kommunkollen). Filen körs inte som skript,
# eftersom AUTH_ANVANDARE innehåller semikolon. Återläsning: kommunkollen-aterlas.sh. Se docs/drift.md.
set -euo pipefail

KATALOG=${KOMMUNKOLLEN_KATALOG:-/opt/kommunkollen}
cd "$KATALOG"

# Läser en variabel ur .env, utan citattecken runt värdet. $2 är standardvärdet.
las_env() {
  local varde
  varde=$(grep -E "^$1=" .env 2>/dev/null | tail -n 1 | cut -d= -f2-) || true
  varde=${varde%\"}; varde=${varde#\"}; varde=${varde%\'}; varde=${varde#\'}
  printf '%s' "${varde:-${2:-}}"
}

LOKAL=$(las_env BACKUP_KATALOG "$KATALOG/backup")
MAL=$(las_env BACKUP_MAL)
DAGAR=$(las_env BACKUP_DAGAR 14)
SSH_NYCKEL=$(las_env BACKUP_SSH_NYCKEL)

# Namnen på dumpar som är äldre än DAGAR dagar. Läser filnamn på stdin.
gamla() {
  local grans namn datum
  grans=$(date -d "$((DAGAR - 1)) days ago" +%F)
  while read -r namn; do
    datum=${namn#kommunkollen-}
    datum=${datum%.dump}
    if [[ $datum =~ ^[0-9]{4}-[0-9]{2}-[0-9]{2}$ && $datum < $grans ]]; then
      printf '%s\n' "$namn"
    fi
  done
  return 0
}

mkdir -p "$LOKAL"
chmod 700 "$LOKAL"
fil="$LOKAL/kommunkollen-$(date +%F).dump"
tmp="$fil.tmp"
trap 'rm -f "$tmp"' EXIT

echo "Dumpar databasen till $fil"
docker compose exec -T db sh -c 'pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" -Fc' > "$tmp"
antal=$(docker compose exec -T db pg_restore --list < "$tmp" | grep -c ' TABLE DATA ' || true)
if [[ $antal -eq 0 ]]; then
  echo "Dumpen innehåller inga tabeller. Den sparas inte." >&2
  exit 1
fi
chmod 600 "$tmp"
mv "$tmp" "$fil"
echo "Klar: $(du -h "$fil" | cut -f1), $antal tabeller."

for namn in $(cd "$LOKAL" && ls -1 | gamla); do
  echo "Tar bort $LOKAL/$namn"
  rm -f -- "$LOKAL/$namn"
done

if [[ -z $MAL ]]; then
  echo "BACKUP_MAL saknas i .env. Dumpen finns bara på servern." >&2
  exit 1
fi

if [[ $MAL == *:* ]]; then
  # Över SSH: värd:katalog. Kopieras under ett tillfälligt namn och döps om när den är hel.
  vard=${MAL%%:*}
  sokvag=${MAL#*:}
  ssh_flaggor=(-o BatchMode=yes)
  [[ -n $SSH_NYCKEL ]] && ssh_flaggor+=(-i "$SSH_NYCKEL")
  namn=$(basename "$fil")
  echo "Kopierar till $vard:$sokvag"
  ssh "${ssh_flaggor[@]}" "$vard" "mkdir -p '$sokvag'"
  scp -q "${ssh_flaggor[@]}" "$fil" "$vard:$sokvag/$namn.tmp"
  ssh "${ssh_flaggor[@]}" "$vard" "mv '$sokvag/$namn.tmp' '$sokvag/$namn'"
  for gammal in $(ssh "${ssh_flaggor[@]}" "$vard" "ls -1 '$sokvag'" | gamla); do
    echo "Tar bort $vard:$sokvag/$gammal"
    ssh "${ssh_flaggor[@]}" "$vard" "rm -f -- '$sokvag/$gammal'"
  done
else
  # En monterad katalog.
  echo "Kopierar till $MAL"
  mkdir -p "$MAL"
  cp "$fil" "$MAL/$(basename "$fil").tmp"
  mv "$MAL/$(basename "$fil").tmp" "$MAL/$(basename "$fil")"
  for gammal in $(cd "$MAL" && ls -1 | gamla); do
    echo "Tar bort $MAL/$gammal"
    rm -f -- "$MAL/$gammal"
  done
fi
echo "Säkerhetskopian är klar."
