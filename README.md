# Kommunkollen Härnösand

Insyn i hur kommunpolitiken i Härnösand bedrivs.

Projektet samlar in protokoll, handlingar och annan offentlig data från Härnösands kommun, analyserar den och presenterar resultatet på en webbplats där man kan navigera mellan ärenden, organ, beslut och ledamöter.

- Kravspecifikation: [docs/kravspec.md](docs/kravspec.md)
- Begrepp: [GLOSSARY.md](GLOSSARY.md)
- Arkitekturbeslut: [docs/adr/](docs/adr/)
- Grafisk profil: [docs/design.md](docs/design.md)
- Drift: [docs/drift.md](docs/drift.md)

## Struktur

```
backend/    Python 3.12 + FastAPI + Postgres (uv). Insamling och API.
frontend/   Vue 3 + TypeScript + Vite. Playwright för e2e.
```

## Kom igång

Kräver [uv](https://docs.astral.sh/uv/) och Node 24. Docker eller en installerad Postgres behövs inte: utan `DATABASE_URL` startar backend en inbäddad Postgres (pgserver) i `backend/.dev-db`.

```bash
npm install && npm --prefix frontend install
```

```bash
npm run dev
```

Det startar API:t på `http://127.0.0.1:8000` och webben på `http://localhost:5173`, med testinloggning påslagen. Databasen är tom tills en insamling har körts, vilket kräver en inloggad redaktör:

```bash
curl -c .kaka -X POST http://127.0.0.1:8000/api/auth/test/redaktor && curl -b .kaka -X POST http://127.0.0.1:8000/api/insamlingar
```

Vill du köra mot inspelade källsvar i stället för nätet:

```bash
uv run --directory backend kommunkollen-dev --inspelningar tests/recordings
```

## Tester

```bash
npm test
```

- **Söm 1** (`backend/tests`): HTTP-API:t mot riktig Postgres, med externa källor utbytta mot inspelade svar i `backend/tests/recordings`. Använder `TEST_DATABASE_URL` om den är satt, annars inbäddad Postgres.
- **Söm 2** (`frontend/e2e`): Playwright mot riktig backend som hämtar från inspelningarna. Första gången: `npx --prefix frontend playwright install chromium`.

Inspelningarna uppdateras från de riktiga källorna (Kolada, SCB, SKR och protokollen på harnosand.se) med:

```bash
PROTOKOLL_URVAL=2 STYRANDE_URVAL=1 uv run --directory backend python -m app.spela_in tests/recordings
```

`PROTOKOLL_URVAL=2` begränsar protokollen till två per sida och årsmapp, vilket är vad testerna förväntar sig. Utan det hämtas alla protokoll sedan 2022 (cirka 200 MB). `STYRANDE_URVAL=1` begränsar kommunens styrande dokument till ett per rubrik. Utan det hämtas alla 138 (cirka 190 MB). Ange källans id för att bara spela in en källa, t.ex. `... tests/recordings harnosand-protokoll-kf`. Testerna av protokollen har förväntade värden som är kontrollerade för hand, så de behöver ses över när protokollen spelas in på nytt.

Användarmanualen för redaktörer och utgivare står i [backend/app/manual/hjalp.md](backend/app/manual/hjalp.md) och visas på `/redaktion/hjalp`, bara för redaktionen. Ändras en redaktionssida ska manualen ändras samtidigt. Skärmbilderna tas mot testdata, aldrig mot produktionsdata: `SKARMBILDER=1 npx playwright test hjalp` i `frontend/`.

Hur protokollen hämtas och tolkas står i [docs/protokoll.md](docs/protokoll.md).

Ledamotsregistret, partiet över tid och hur en redaktör slår ihop namn står i [docs/ledamoter.md](docs/ledamoter.md).

Kommunens styrande dokument, motstridigheterna i dem och processerna ur dem, med formaten för skillen `harnosandskollen-styrande-dokument`, står i [docs/styrande-dokument.md](docs/styrande-dokument.md).

Revisionens granskningar och rekommendationer, med formatet för skillen `harnosandskollen-revision`, står i [docs/revision.md](docs/revision.md).

Vilka ekonomiska nyckeltal som hämtas, och hur de täcker kravspecen, står i [docs/tackning-ekonomi.md](docs/tackning-ekonomi.md).

Hur SKR:s skatteunderlagsprognos hämtas och räknas om för Härnösand står i [docs/skatteunderlag.md](docs/skatteunderlag.md). Omräkningen kräver LibreOffice (`soffice`).

## Konfiguration

| Variabel | Vad |
| --- | --- |
| `DATABASE_URL` | Postgres-anslutning. Utelämnad i utveckling = inbäddad Postgres. |
| `INSPELNINGAR` | Katalog med inspelade källsvar (bara för test och utveckling). |
| `INSAMLING_DAGAR` | När insamlingen körs automatiskt: `alla` (varje dag, standard) eller dagar i månaden, t.ex. `1,15`. Tomt stänger av schemat. |
| `INSAMLING_KLOCKAN` | Klockslag för den automatiska insamlingen, svensk tid (standard `03:00`). |
| `KOLADA_ANROP_PER_SEKUND`, `SCB_ANROP_PER_SEKUND`, `SKR_ANROP_PER_SEKUND`, `PROTOKOLL_ANROP_PER_SEKUND` | Högsta anropsfrekvens mot källan (standard 5, 2, 1 respektive 1). `0` tar bort gränsen. |
| `SOFFICE` | Sökväg till LibreOffice `soffice` om den inte finns i `PATH`. |
| `PROTOKOLL_URVAL` | Högst så många protokoll per organsida och årsmapp. Bara för inspelningar och test, sätts inte i drift. |
| `STYRANDE_URVAL` | Högst så många styrande dokument per rubrik på kommunens sida. Bara för inspelningar och test, sätts inte i drift. |
| `REVISION_URVAL` | Delar av filnamn, skilda åt med `\|`: bara de av revisionens rapporter och svar hämtas. Bara för inspelningar och test, sätts inte i drift. |
| `SESSION_SECRET` | Hemlighet för sessionskakan. Krävs på servern. Saknas den blir alla utloggade vid omstart. |
| `SESSION_HTTPS_ONLY` | `true` när appen nås via https. |
| `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET` | Google-inloggning. Utan klient-id är den avstängd. |
| `AUTH_ANVANDARE` | Kontona att börja med: `epost=roll+roll; epost=roll`. Roller: `lasare`, `redaktor`, `utgivare`. Läses in en gång, när tabellen med konton är tom. Sedan hanterar utgivaren kontona på sidan Redaktionen (#270). |
| `PUBLIK_URL` | Adressen användarna når appen på, om den skiljer sig från förfrågans (styr Googles redirect-adress). Med en https-adress lägger nginx också in delningstaggarna för sociala medier (se docs/drift.md). |
| `NOTIS_PRIVAT_NYCKEL` | Privat nyckel för notiser till enheten (#376). Hemlig. Tomt = notiserna är avstängda. Kräver https i `PUBLIK_URL`. Se [docs/drift.md](docs/drift.md#notiser-till-enheten). |
| `LASARKONTON` | Standard `false`: bara kontona i tabellen släpps in. `true` ger varje Google-konto som klarar inloggningen och saknar konto ett läsarkonto med rollen `lasare` (#306). Alla med ett Google-konto kan då logga in, se [docs/drift.md](docs/drift.md#öppna-för-alla-med-google-konto). |
| `ANONYM_LASNING` | Standard `true`: läsning är öppen utan inloggning. `false` stänger allt läsande bakom inloggning, även `/api/kalender` och `/api/status`. Bara inloggningen, `/api/halsa`, jävsdeklarationen (`/api/redaktionen`, #367) och kalenderflödena (`/kalender/*.ics`, #291) är öppna, och startsidan, Om, Integritet och Tillgänglighet går att läsa. nginx skickar då `X-Robots-Tag: noindex, nofollow` och `robots.txt` med `Disallow: /`. Skrivning kräver alltid inloggning. |
| `TESTENV` | `true` ger testinloggning utan lösenord. På som standard i `npm run dev`, aldrig på en publik server. |
| `BACKUP_MAL` | Plats utanför servern för den dagliga säkerhetskopian: monterad katalog eller `värd:katalog` över SSH. Se [docs/drift.md](docs/drift.md). |
| `BACKUP_KATALOG`, `BACKUP_DAGAR`, `BACKUP_SSH_NYCKEL` | Lokal katalog för dumparna (standard `/opt/kommunkollen/backup`), antal dagar de sparas (standard 14) och SSH-nyckel för `BACKUP_MAL`. |

## Inloggning

På `https://kommunkollen.mattiastech.se` kräver läsningen inloggning med ett Google-konto (`ANONYM_LASNING=false`). Med `LASARKONTON=true` får alla nya läsare ett läsarkonto. Stegen för att öppna står i [docs/drift.md](docs/drift.md#öppna-för-alla-med-google-konto).

Som standard är läsning öppen för alla. Inloggning krävs för att skriva, till exempel starta insamling, och bara Google-konton som finns bland kontona släpps in. Kontona står i databasen. Vid den första starten, när tabellen är tom, läses de in från `AUTH_ANVANDARE`. Sedan lägger utgivaren till, ändrar och tar bort konton under Redaktion › Redaktionen. Rollerna läses vid varje förfrågan, så en ändring gäller direkt och en borttagen person loggas ut vid nästa anrop. `AUTH_ANVANDARE` finns kvar som reserv: töms tabellen läses listan in igen vid nästa start.

| Roll | Får |
| --- | --- |
| `lasare` | läsa alla vyer (behövs bara om läsning stängs med `ANONYM_LASNING=false`) |
| `redaktor` | läsa, starta insamling och (senare) registrera uppgifter |
| `utgivare` | läsa och (senare) godkänna registreringar för publicering |

Så skapas Google-klienten:

1. I [Google Cloud Console](https://console.cloud.google.com/apis/credentials): skapa ett projekt och konfigurera OAuth-samtyckesskärmen (*External*, bara `openid`, `email` och `profile`).
2. Skapa ett OAuth-klient-id av typen *Webbapplikation*.
3. Lägg till den auktoriserade omdirigerings-URI:n där appen nås, följt av `/api/auth/google/callback`, till exempel:
   - `http://localhost:5173/api/auth/google/callback` (`npm run dev`)
   - `http://localhost:8080/api/auth/google/callback` (servern via SSH-tunnel, se [docs/drift.md](docs/drift.md))
   - `https://kommunkollen.mattiastech.se/api/auth/google/callback` (servern via Cloudflare-tunneln)

   Google tillåter bara `localhost` eller https, inte en lokal IP-adress som `http://192.168.1.11`.
4. Lägg in id, hemlighet och tillåtelselistan i `.env`.

## Licens

- **Koden** är licensierad under [GNU Affero General Public License 3.0](LICENSE) (AGPL-3.0).
- **Plattformens egna sammanställningar, analyser och texter** är fria att använda enligt [CC0 1.0](https://creativecommons.org/publicdomain/zero/1.0/deed.sv).
- **Kommunens handlingar**, till exempel protokoll, är allmänna handlingar och omfattas inte av licensen. Det gäller också uppgifter från andra källor, som Kolada och SCB, som följer källans villkor, och platsvarumärket Härnösand Höga Kusten.

Om-sidan (`/om`) beskriver samma sak för läsaren. Uppgifterna om redaktionen, kontakten och finansieringen står i `frontend/src/redaktionsuppgifter.ts`.
