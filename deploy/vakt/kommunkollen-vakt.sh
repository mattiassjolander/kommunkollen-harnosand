#!/usr/bin/env bash
# Vakten (#240). Körs var 5:e minut på servern av kommunkollen-vakt.timer.
#
# 1. Samlar det som bara värden ser: hur full disken är, misslyckade SSH-inloggningar de senaste
#    LARM_SSH_MINUTER minuterna och säkerhetskopian (om den senaste körningen misslyckades, och den senaste dumpen).
# 2. Kör vakten i backend-containern (python -m app.vakt) med uppgifterna och inställningarna LARM_* som JSON
#    på stdin. Vakten kontrollerar också insamlingen och de nekade inloggningarna, och skickar larmen.
# 3. Kunde vakten inte köras (till exempel när databasen eller backend är nere) skickar skriptet själv ett larm,
#    en gång, och ett meddelande när vakten fungerar igen. Tillståndet ligger i VAKT_TILLSTAND.
#
# Inställningarna läses ur .env i KOMMUNKOLLEN_KATALOG (standard /opt/kommunkollen). LARM_WEBHOOK är en
# hemlighet: den skrivs aldrig ut och läggs aldrig på en kommandorad. Se docs/drift.md, avsnittet Övervakning.
set -euo pipefail

KATALOG=${KOMMUNKOLLEN_KATALOG:-/opt/kommunkollen}
TILLSTAND=${VAKT_TILLSTAND:-/var/lib/kommunkollen-vakt}
cd "$KATALOG"

# Läser en variabel ur .env, utan citattecken runt värdet. $2 är standardvärdet. Samma som i deploy/backup.
las_env() {
  local varde
  varde=$(grep -E "^$1=" .env 2>/dev/null | tail -n 1 | cut -d= -f2-) || true
  varde=${varde%\"}; varde=${varde#\"}; varde=${varde%\'}; varde=${varde#\'}
  printf '%s' "${varde:-${2:-}}"
}

# En sträng som JSON.
json_strang() {
  local s=${1//\\/\\\\}
  s=${s//\"/\\\"}
  printf '"%s"' "$s"
}

WEBHOOK=$(las_env LARM_WEBHOOK)
SSH_MINUTER=$(las_env LARM_SSH_MINUTER 10)
LOKAL=$(las_env BACKUP_KATALOG "$KATALOG/backup")

# Disken (procent använt av rotfilsystemet, där Docker också har sina volymer).
disk=$(df --output=pcent / | tail -n 1 | tr -dc '0-9')

# SSH: rader i loggen som visar ett misslyckat försök. Ungefärligt: ett försök kan ge mer än en rad.
ssh=null
if command -v journalctl >/dev/null; then
  ssh=$(journalctl --since "-$SSH_MINUTER min" -o cat _COMM=sshd _COMM=sshd-session 2>/dev/null \
    | grep -cE 'Failed (password|publickey|keyboard-interactive)|Invalid user|(Connection closed|Disconnected) by authenticating user|maximum authentication attempts' \
    || true)
fi

# Säkerhetskopian: om tjänsten misslyckades senast, och tiden för den senaste dumpen (sekunder sedan 1970).
misslyckad=false
systemctl is-failed --quiet kommunkollen-backup.service 2>/dev/null && misslyckad=true
senaste=$(find "$LOKAL" -maxdepth 1 -name 'kommunkollen-*.dump' -printf '%T@\n' 2>/dev/null | sort -n | tail -n 1 | cut -d. -f1)

installningar=""
for namn in LARM_WEBHOOK LARM_NEKADE_PER_TIMME LARM_SSH_FORSOK LARM_SSH_MINUTER LARM_DISK_PROCENT LARM_BACKUP_TIMMAR; do
  installningar+="${installningar:+, }\"$namn\": $(json_strang "$(las_env "$namn")")"
done
uppgifter="{\"installningar\": {$installningar}, \"disk_procent\": ${disk:-null}, \"ssh_misslyckade\": $ssh,
  \"sakerhetskopia\": {\"misslyckad\": $misslyckad, \"senaste_dump\": ${senaste:-null}}}"

# Skickar ett larm direkt till webhooken. Adressen går till curl som konfiguration, inte på kommandoraden.
skicka() {
  local lage=$1 rubrik=$2 text=$3
  echo "$rubrik: $text" >&2
  if [[ -z $WEBHOOK ]]; then
    echo "LARM_WEBHOOK saknas, så inget larm skickas" >&2
    return 0
  fi
  local konfig
  konfig=$(umask 077 && mktemp "$TILLSTAND/curl.XXXXXX")
  printf 'url = %s\n' "$(json_strang "$WEBHOOK")" > "$konfig"
  printf '{"lage": "%s", "nyckel": "vakten", "rubrik": %s, "meddelande": %s}' \
      "$lage" "$(json_strang "$rubrik")" "$(json_strang "$text")" \
    | curl -fsS -m 10 -o /dev/null -X POST -H 'Content-Type: application/json' --data-binary @- -K "$konfig"
  local utfall=$?
  rm -f "$konfig"
  return $utfall
}

mkdir -p "$TILLSTAND"
markering="$TILLSTAND/vakten-kunde-inte-koras"
if printf '%s' "$uppgifter" | docker compose exec -T backend /app/.venv/bin/python -m app.vakt; then
  if [[ -e $markering ]]; then
    skicka atgardat "Åtgärdat: Vakten kunde inte köras" "Vakten fungerar igen." && rm -f "$markering"
  fi
else
  if [[ ! -e $markering ]]; then
    skicka larm "Vakten kunde inte köras" \
      "Kontrollen av Kommunkollen misslyckades. Backend eller databasen kan vara nere. Se journalctl -u kommunkollen-vakt." \
      && touch "$markering"
  fi
  exit 1
fi
