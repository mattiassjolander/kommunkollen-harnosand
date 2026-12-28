# Drift

Kommunkollen körs på Proxmox-servern i hemnätverket.

| Vad | Värde |
| --- | --- |
| Container | LXC 107 `kommunkollen`, Debian 13, unprivileged, nesting + keyctl |
| Resurser | 2 kärnor, 4 GB RAM, 1 GB swap, 32 GB disk (`local-lvm`) |
| Adress | http://192.168.1.11 (bara hemnätverket) |
| SSH | `ssh kommunkollen` (root, nyckel `id_ed25519_pve`) |
| App | `/opt/kommunkollen`: `docker-compose.yaml` och `.env` (slumpat databaslösenord) |
| Runner | `kommunkollen-lxc`, etikett `kommunkollen`, körs som användaren `runner` |

## Så deployas appen

1. Push till `main` kör CI: söm 1 och söm 2 testas.
2. Jobbet `images` bygger `kommunkollen-backend` och `kommunkollen-frontend` och publicerar dem på ghcr.io, taggade med commitens sha och `latest`.
3. Jobbet `deploy` körs på runnern i containern. Det kopierar `docker-compose.yaml` till `/opt/kommunkollen`, hämtar de nya images och startar om, och kontrollerar sedan att `/api/halsa` svarar.

Deploy är avstängt tills repo-variabeln `DEPLOY_ENABLED` är `true` (Settings → Secrets and variables → Actions → Variables).

Databasen ligger i Docker-volymen `kommunkollen_db-data` och finns kvar mellan deployer. Migreringarna körs när backend startar.

## Inloggning på servern

**Nuvarande läge:** läsning är öppen för alla (`ANONYM_LASNING` är `true` som standard). Servern kör dessutom med `TESTENV=true`, så inloggningssidan visar testknappar för redaktör och utgivare och alla i hemnätverket kan logga in som dem utan lösenord. Det duger så länge servern bara nås från hemnätverket. Stäng av testinloggningen (`TESTENV=false`) innan servern görs nåbar utifrån.

Google godkänner bara redirect-adresser på `localhost` eller https, så `http://192.168.1.11` kan inte användas för Google-inloggning. Tills servern har https och ett eget namn nås den med Google-inloggning via en SSH-tunnel:

```bash
ssh -N -L 8080:127.0.0.1:80 kommunkollen
```

Öppna sedan http://localhost:8080. Sätt `PUBLIK_URL=http://localhost:8080` i `/opt/kommunkollen/.env` och lägg `http://localhost:8080/api/auth/google/callback` som redirect-URI i Google-klienten.

Ändringar i `.env` (till exempel tillåtelselistan) börjar gälla när backend startas om:

```bash
ssh kommunkollen "cd /opt/kommunkollen && TAG=\$(docker inspect kommunkollen-backend-1 --format '{{.Config.Image}}' | cut -d: -f2) docker compose up -d --no-build backend"
```

`TAG` måste anges när tjänsterna skapas på nytt med `docker compose up`. Utan den letar compose efter taggen `latest`, som inte finns på servern, och försöker bygga från källkod som inte heller finns där. Kommandot ovan hämtar taggen från den backend som körs. `docker compose restart` och `stop` behöver ingen tagg.

## Läsning efter inloggning

Appen nås på `https://kommunkollen.mattiastech.se` via en Cloudflare-tunnel (#220). Tunneln körs redan på en annan maskin i hemnätverket och pekar på servern via `http://192.168.1.11:80`. Ingen port öppnas i routern, och ingen tunnel körs i appens compose-fil.

Beslut 2026-12-26 (#367): alla ska kunna använda Kommunkollen, men läsaren loggar in med sitt Google-konto. Läsningen är alltså stängd utan inloggning (`ANONYM_LASNING=false`), och nya läsare får ett läsarkonto (`LASARKONTON=true`). Tills öppningen är gjord är `LASARKONTON=false`, och då kan bara den som har ett konto logga in. Stegen står under *Öppna för alla med Google-konto*.

**Hur det fungerar**

- Med `ANONYM_LASNING=false` kräver alla läsande endpoints inloggning, även `/api/kalender` och `/api/status`. Undantaget är kalenderflödena `/kalender/{flöde}.ics` och ics-filen för ett sammanträde, `/kalender/sammantraden/{id}.ics`, som är öppna oavsett `ANONYM_LASNING` (#291). Kalenderappar kan inte logga in, och flödena innehåller bara uppgifter som kommunen själv publicerar. Adresserna har ingen personlig token. Prenumerationen visas alltid på sidan Kalender. Jävsdeklarationen, `/api/redaktionen`, är också öppen (#367), eftersom Om-sidan visar den. Den har inga e-postadresser. Testet `backend/tests/test_oppna_routes.py` anropar varje route utan inloggning och fallerar om någon annan route än de som står i listan är öppen.
- nginx skickar `X-Robots-Tag: noindex, nofollow` och `robots.txt` med `Disallow: /` medan läsningen är stängd. Värdet kommer från `ANONYM_LASNING`, som compose ger både backend och frontend. Tjänsterna som hämtar förhandsvisningar av delade länkar får ändå hämta sidorna och delningsbilden, men inte `/api` (se Delning i sociala medier nedan).
- Den som inte är inloggad ser den öppna startsidan, som beskriver Kommunkollen och har inloggningen. Om, Integritet och Tillgänglighet går också att läsa utan inloggning (`oppen` i `frontend/src/main.ts`). En djuplänk till en annan sida visar startsidan.
- Efter inloggningen kommer läsaren till sidan i djuplänken. Målet skickas med till `/api/auth/google/start?mal=…`, kontrolleras på servern (bara en sökväg på den egna webbplatsen godtas) och sparas i sessionskakan tills inloggningen är klar. nginx loggar inte den adressen, eftersom målet kan vara en sökning.
- Redaktionsarbetet kräver två olika Google-konton, ett med rollen `redaktor` och ett med `utgivare` (ADR-0002). E-postadresserna står bara i `.env` på servern.

**Gräns för inloggningsförsök**

nginx släpper igenom högst 10 inloggningsförsök i minuten per besökare, och 5 extra direkt efter varandra (`limit_req` i `frontend/nginx.conf`). Starten (`/api/auth/google/start`) och återkomsten från Google (`/api/auth/google/callback`) räknas var för sig. Den som når gränsen får svaret 429 och sidan `frontend/public/for-manga-forsok.html`, som ber läsaren vänta en minut och försöka igen. Målet i djuplänken är kvar. Nekade försök når aldrig backend, så de ger varken en rad i inloggningsloggen eller ett anrop till Google.

- **Vem som är en besökare:** nginx läser `CF-Connecting-IP`, som Cloudflare sätter, och annars adressen som anslöt till nginx. `X-Forwarded-For` från besökaren används aldrig, eftersom [Cloudflare behåller det som redan står där](https://developers.cloudflare.com/fundamentals/reference/http-headers/) (läst 2026-12-26). nginx skriver över den med besökarens adress innan anropet går till backend, så sökgränsen (`SOK_FRAGOR_PER_MINUT`) räknar på samma adress. För inloggningen räknas ett IPv6-nät (/64) som en besökare.
- **Förutsättning:** servern får bara nås via tunneln och hemnätverket. Den som når port 80 direkt kan sätta `CF-Connecting-IP` själv. Öppna därför ingen port i routern. Slå inte heller på *Remove visitor IP headers* i Cloudflare: då delar alla besökare på en gräns.
- **Många bakom samma adress**, till exempel på ett kontor eller en skola, delar gräns. Räcker den inte höjs `rate` och `burst` i `nginx.conf`.
- **Kontrollera via Cloudflare** efter driftsättningen, med förfalskade adresser. De sista svaren ska inte vara 302 (429 från nginx, eller ett fel från Cloudflare om den stoppar rubriken):

  ```bash
  for i in $(seq 12); do curl -s -o /dev/null -w '%{http_code}\n' -H "CF-Connecting-IP: 198.51.100.$i" -H "X-Forwarded-For: 198.51.100.$i" https://kommunkollen.mattiastech.se/api/auth/google/start; done
  ```

- Nekade försök syns som 429 i frontend-containerns logg, utan målet i djuplänken.

**Läsarkonton (#306)**

Med `LASARKONTON=true` får varje Google-konto som klarar inloggningen och inte redan har ett konto ett läsarkonto med rollen `lasare`. Läsaren behöver då inte stå bland kontona. Standard är `false`, och då släpps bara kontona i tabellen in, som förut.

- **Testanvändarna i Google stoppar ingen.** Listan över testanvändare gäller inte appar som bara begär `openid`, `email` och `profile`, och det är allt Kommunkollen begär. Det står i [Googles hjälp](https://support.google.com/cloud/answer/15549945) (läst 2026-12-26, inte provat). Räkna därför med att `LASARKONTON=true` släpper in alla med ett Google-konto direkt, också medan appen har publiceringsstatusen *Testing*. Det är `LASARKONTON` och kontona i tabellen som styr vem som kommer in, inte Google.
- **Stoppa nya läsare** med `LASARKONTON=false` och en omstart. Läsarkonton som redan finns kan fortfarande logga in. Ett läsarkonto tar läsaren själv bort på sidan Mitt konto, och det gallras annars efter 12 månader utan inloggning.
- Läsningen kräver fortfarande inloggning (`ANONYM_LASNING=false`).
- Om ett läsarkonto sparas e-postadressen och namnet från Google, när kontot skapades och när det senast loggade in (datum). Läsaren tar bort kontot på sidan Mitt konto (`/konto`), och då raderas kontot och läsmarkeringen direkt. Inloggningsloggen behåller sina rader med den pseudonyma koden och gallras efter 3 månader.
- Schemaläggaren gallrar läsarkonton som inte har loggat in på 12 månader, också när schemat för insamlingen är avstängt.
- Följda organ, bevakade ärenden (#307) och notisinställningar (#308, tabellen `avstangd_notis`) sparas med kontots pseudonyma kod och raderas med kontot, också när det gallras. Schemaläggaren tar dessutom bort val vars kod inte hör till något konto, till exempel efter en ändrad e-postadress eller ett nytt `SESSION_SECRET`. Ett nytt `SESSION_SECRET` raderar alltså alla val. Valen står i anropens innehåll, inte i adressen, så de hamnar inte i serverloggen. Enheterna med notiser (#376, tabellen `notisenhet`) raderas och gallras på samma sätt.
- Sidan Redaktionen visar bara redaktionens konton och antalet läsarkonton, aldrig läsarnas e-postadresser eller val. Utgivaren ger en läsare rollen redaktör genom att lägga till ett konto med läsarens e-postadress. Läsarkontot blir då redaktionens och räknas inte längre som läsarkonto. Med `LASARKONTON=false` syns läsarna på sidan Redaktionen som förut, eftersom utgivaren själv hanterar dem där.

**Grundinstallationen (i Cloudflare och Google)**

1. Cloudflare Zero Trust → Networks → Tunnels: lägg till det publika hostnamnet `kommunkollen.mattiastech.se` i den befintliga tunneln, med tjänsten `http://192.168.1.11:80`.
2. Cloudflare → `mattiastech.se` → SSL/TLS → Edge Certificates: slå på *Always Use HTTPS* och HSTS.
3. Google Cloud Console: skapa en OAuth-klient av typen *Webbapplikation* med återkomstadressen `https://kommunkollen.mattiastech.se/api/auth/google/callback` (se README, Inloggning).
4. Bestäm platsen för säkerhetskopian utanför servern (se Säkerhetskopiering nedan).
5. Sätt upp webhooken och kontrollen av sajten i Home Assistant (se Övervakning nedan).
6. Slå på besöksstatistiken i Cloudflare Web Analytics och lägg token i `.env` (se Besöksstatistik nedan).

**På servern**

1. Installera säkerhetskopieringen (se Säkerhetskopiering nedan) och ta en säkerhetskopia: `ssh kommunkollen "systemctl start kommunkollen-backup"`.
   Installera sedan vakten och lägg `LARM_WEBHOOK` i `.env` (se Övervakning nedan).
2. Fyll i `/opt/kommunkollen/.env`:

   ```
   GOOGLE_CLIENT_ID=<id>
   GOOGLE_CLIENT_SECRET=<hemlighet>
   AUTH_ANVANDARE=<epost>=redaktor; <epost>=utgivare; <epost>=lasare
   PUBLIK_URL=https://kommunkollen.mattiastech.se
   SESSION_HTTPS_ONLY=true
   ANONYM_LASNING=false
   LASARKONTON=false   # true släpper in alla med Google-konto, se Öppna för alla med Google-konto nedan
   TESTENV=false
   BACKUP_MAL=<plats utanför servern>
   ```

   Använd domänen även på hemnätverket: med `SESSION_HTTPS_ONLY=true` skickas sessionskakan bara över https, så inloggningen fungerar inte på `http://192.168.1.11`.
3. Starta om med taggen som körs, så att backend och frontend får de nya värdena:

   ```bash
   ssh kommunkollen "cd /opt/kommunkollen && TAG=\$(docker inspect kommunkollen-backend-1 --format '{{.Config.Image}}' | cut -d: -f2) docker compose up -d --no-build"
   ```

4. Kontrollera:
   - `https://kommunkollen.mattiastech.se/api/halsa` svarar via tunneln.
   - Inloggning med Google fungerar, och med `LASARKONTON=false` får ett konto som inte står i listan beskedet att det saknar åtkomst.
   - Utan inloggning: `curl -s -o /dev/null -w '%{http_code}\n' https://kommunkollen.mattiastech.se/api/status` ger 401. `/api/halsa`, `/api/redaktionen` och `/kalender/alla.ics` ger 200.
   - `curl -sI https://kommunkollen.mattiastech.se/ | grep -i x-robots-tag` ger `noindex, nofollow`, och `/robots.txt` innehåller `Disallow: /` för `User-agent: *`.
   - Säkerhetsheaders: `curl -sI https://kommunkollen.mattiastech.se/` har bland annat `content-security-policy` och `strict-transport-security` (från Cloudflare).
   - Testinloggningen finns inte: `curl -s -o /dev/null -w '%{http_code}\n' -X POST https://kommunkollen.mattiastech.se/api/auth/test/lasare` ger 404.
   - Säkerhetskopian körs och går att läsa tillbaka (se nedan).

### Öppna för alla med Google-konto

Görs i den här ordningen (#200, #367). Steg 2–5 gör användaren själv eller säger ja till.

1. Personnummer i protokollstext (#360) och den öppna startsidan (#367) är driftsatta. Kontrollera i ett privat fönster att `/`, `/om`, `/integritet` och `/tillganglighet` går att läsa utan inloggning, och att `/politik` visar startsidan.
2. Ta en säkerhetskopia: `ssh kommunkollen "systemctl start kommunkollen-backup"`.
3. Publicera OAuth-appen i [Google Cloud Console](https://console.cloud.google.com/auth/branding):
   - *Branding*: appens namn, supportadress, startsidan `https://kommunkollen.mattiastech.se/`, integritetspolicyn `https://kommunkollen.mattiastech.se/integritet` och den auktoriserade domänen `mattiastech.se`.
   - *Data access*: bara `openid`, `email` och `profile`. Med fler scopes gäller Googles krav på granskning och varningar.
   - *Audience*: *External*, och *Publish app* så att statusen blir *In production*.
   - Ska Google visa appens namn och logotyp krävs varumärkesverifiering. Då ska domänen vara verifierad i Google Search Console med samma Google-konto, och startsidan ska gå att nå utan inloggning, beskriva appen och länka till integritetspolicyn ([Googles krav](https://developers.google.com/identity/protocols/oauth2/production-readiness/brand-verification)). Inloggningen fungerar utan verifieringen, men då visar Google domänen i stället för namnet.
4. Sätt `LASARKONTON=true` i `/opt/kommunkollen/.env`, låt `ANONYM_LASNING=false` stå kvar och starta om backend (kommandot under Inloggning på servern).
5. Prova med ett Google-konto som inte har något konto i Kommunkollen. Öppna en djuplänk, till exempel `/politik/kalender`, i ett privat fönster och logga in. Du ska komma till kalendern med rollen läsare, och sidan Redaktionen ska räkna ett läsarkonto till. Ta sedan bort kontot på Mitt konto.
6. Följ larmen om nekade inloggningar första dagarna (gränsen är 30 i timmen). Höj `LARM_NEKADE_PER_TIMME` om vanliga avbrutna inloggningar ger larm.

**Tillbaka:** sätt `LASARKONTON=false` och starta om backend.

Sökmotorerna ska fortfarande inte indexera sajten. `noindex` och `robots.txt` följer `ANONYM_LASNING=false` och ligger kvar.

**Läsning helt utan inloggning** (`ANONYM_LASNING=true`) finns kvar i koden men används inte. Den skulle också ta bort `noindex`.

## Besöksstatistik

Besöken räknas med Cloudflare Web Analytics, utan kakor och utan personuppgifter (#242). Det som räknas är sidvisningar, populära sidor, varifrån besökarna kommer (hänvisande webbplats och land), webbläsare och enhetstyp samt hur snabbt sidorna laddas. Ingenting sparas i besökarens webbläsare. Statistiken finns bara i Cloudflare: Analytics & Logs → Web Analytics.

**Hur det fungerar**

- `frontend/index.html` har markeringen `<!--webbanalys-->`. När `WEBBANALYS_TOKEN` är satt byter nginx den mot `<meta name="webbanalys" content="cloudflare">` och beacon-skriptet `https://static.cloudflareinsights.com/beacon.min.js` med token. Skriptet skickar mätningarna till `https://cloudflareinsights.com/cdn-cgi/rum`.
- CSP:n släpper igenom de två domänerna bara när token är satt (`$csp` i `frontend/nginx.conf`). Utan token, eller med ett värde som inte ser ut som en token, läggs inget in och CSP:n är som förut.
- Sidorna under `/redaktion` räknas inte. nginx lägger bara in meta-markeringen där, inte skriptet. Skriptet räknar också byten av vy inne i appen, så ett byte till eller från `/redaktion` laddar om sidan (`frontend/src/webbanalys.ts`).
- Integritetspolicyn (`/integritet`) läser meta-markeringen och säger om statistiken är på.
- Token är inte hemlig: den står i sidans källkod. Den läses ändå från `.env`, så att samma image fungerar med och utan statistik. Den får bara innehålla bokstäver och siffror (16–64 tecken), annars ignoreras den.

**Slå på statistiken (i Cloudflare och på servern)**

1. Cloudflare → Analytics & Logs → Web Analytics → *Add a site*. Ange `kommunkollen.mattiastech.se`. Välj den manuella installationen (JS-snippet), inte den automatiska.
2. Kopiera token ur snippeten, värdet i `data-cf-beacon='{"token": "…"}'`. Resten av snippeten behövs inte, nginx lägger in den.
3. Kontrollera att den automatiska injiceringen är av: Web Analytics → sajten → *Manage site* (eller zonens *Web Analytics*-inställning). Annars lägger Cloudflare in ett andra skript som inte syns i koden, som rapporterar till `/cdn-cgi/rum` på vår egen domän och som CSP:n stoppar.
4. Lägg in token i `/opt/kommunkollen/.env`:

   ```
   WEBBANALYS_TOKEN=<token>
   ```

5. Starta om frontend med taggen som körs:

   ```bash
   ssh kommunkollen "cd /opt/kommunkollen && TAG=\$(docker inspect kommunkollen-frontend-1 --format '{{.Config.Image}}' | cut -d: -f2) docker compose up -d --no-build frontend"
   ```

6. Kontrollera:
   - `curl -s https://kommunkollen.mattiastech.se/ | grep cloudflareinsights` visar skriptet med token, och `curl -s https://kommunkollen.mattiastech.se/redaktion | grep -c beacon.min.js` ger 0.
   - `curl -sI https://kommunkollen.mattiastech.se/ | grep -i content-security-policy` innehåller `static.cloudflareinsights.com` och `cloudflareinsights.com`.
   - `/integritet` säger "Vi räknar besöken med Cloudflare Web Analytics".
   - Webbläsarens konsol visar inga CSP-fel, och efter några minuter syns besöken i Cloudflare.

**Stäng av statistiken:** töm `WEBBANALYS_TOKEN` i `.env` och starta om frontend som ovan. Ta gärna bort sajten i Web Analytics också.

## Delning i sociala medier

En länk till Kommunkollen som delas i sociala medier visar ett gemensamt kort för hela sajten: bilden `frontend/public/delning.png` (1200 × 630 px), titeln "Kommunkollen Härnösand" och beskrivningen (#305). Kortet är detsamma för alla sidor, eftersom ett kort per sida skulle visa innehåll som ligger bakom inloggningen.

**Hur det fungerar**

- Taggarna (`og:*` och `twitter:card`) står i `frontend/index.html`, inuti kommentaren `<!--delning … delning-->`. `og:url` och `og:image` måste vara fullständiga adresser, så där står platshållaren `DELNING_BAS`.
- När containern startar läser nginx `PUBLIK_URL`. Är den en https-adress utan sökväg tar nginx bort kommentaren och byter platshållaren mot adressen (ett avslutande `/` tas bort). Saknas `PUBLIK_URL`, eller är den något annat, till exempel en http-adress, förblir taggarna en kommentar och ingen delningstagg läggs in. Samma `PUBLIK_URL` används av backend, och compose ger den till båda.
- `<meta name="description">` står alltid i sidan, med samma beskrivning.
- Medan läsningen är stängd släpper `robots.txt` in tjänsterna som hämtar förhandsvisningar: `facebookexternalhit`, `Facebot`, `LinkedInBot`, `Twitterbot`, `Slackbot`, `Slackbot-LinkExpanding`, `Discordbot`, `TelegramBot` och `WhatsApp`. De får hämta alla sidor, så att också en djuplänk som `/sammantraden/123` får kortet, och `/delning.png` (`Allow: /`), men inte `/api` (`Disallow: /api/`). Varje sida är samma `index.html`, och under `/api` kräver allt inloggning ändå. Övriga stoppas med `Disallow: /`. Med öppen läsning får alla hämta allt. `X-Robots-Tag: noindex, nofollow` ligger kvar, så sidan indexeras fortfarande inte.
- Tjänsterna får ingen data: allt under `/api` kräver inloggning. Inga kakor, ingen lagring och inga externa resurser tillkommer, och CSP:n är oförändrad.
- Bilden görs med `frontend/scripts/delningsbild.mjs` (Inter 600 och platsvarumärkets vita logotyp på sidhuvudets blå, se `docs/design.md`). Kör `node scripts/delningsbild.mjs` i `frontend/` efter `npm ci` och `npx playwright install chromium`, och checka in den nya PNG:n.
- CI-jobbet nginx kontrollerar `robots.txt`, taggarna med och utan `PUBLIK_URL` och att bilden svarar 200 utan inloggning (`frontend/e2e-nginx/delning.spec.ts`).

**Kontrollera efter driftsättning**

- `curl -s https://kommunkollen.mattiastech.se/ | grep 'og:image"'` visar `https://kommunkollen.mattiastech.se/delning.png`.
- `curl -s -o /dev/null -w '%{http_code}
' https://kommunkollen.mattiastech.se/delning.png` ger 200.
- Facebooks verktyg för delade länkar (Sharing Debugger) och LinkedIns (Post Inspector) visar bild, titel och beskrivning. Stoppas de av Cloudflares skydd mot botar, ändra inte Cloudflare utan att fråga.

Bilden cachas hårt av tjänsterna. Byts bilden ut kan förhandsvisningen behöva hämtas om i verktygen ovan.

## Kommunkollen som app

Webbplatsen går att installera som app i mobilen (#375). Inget behöver ställas in på servern.

- **Service workern** (`frontend/public/sw.js`) registreras bara i den installerade appen och när läsaren slår på notiser (#376). Den sparar bara sidan `utan-internet.html` och filerna `tema.js` och `fristaende.css` som den behöver. Ändras någon av dem ska `VERSION` i `sw.js` ändras. Testet `frontend/e2e/app.spec.ts` säger vad den ska vara.
- **Ny version:** sidorna hämtas alltid från servern, så appen får den nya versionen när den öppnas. Har den legat öppen i mer än fyra timmar laddas den om vid nästa byte av sida.
- **Cachning** (`$cachning` i `frontend/nginx.conf`): sidorna, `tema.js`, `fristaende.css` och manifestet har `no-cache`, `sw.js` har `no-store` och filerna i `/assets` sparas i ett år, eftersom namnet ändras med innehållet. En fil i `/assets` som inte finns ger 404. Cloudflare sparar annars `.js`-filer i fyra timmar.
- **Öppet utan inloggning:** manifestet, ikonerna, service workern och sidan utan internet. De innehåller inga uppgifter.

**Kontrollera efter driftsättning**

```bash
curl -sI https://kommunkollen.mattiastech.se/sw.js | grep -i 'cache-control\|cf-cache-status'
```

Svaret ska ha `no-store` och inte `HIT`.

## Notiser till enheten

Påminnelsen kl. 17.00 dagen före ett sammanträde (#376), och nya kallelser, bevakade ärenden och rättelser kl. 08.00 (#377). Funktionen är avstängd, och knappen på Mitt konto syns inte, tills `NOTIS_PRIVAT_NYCKEL` finns i `.env` och `PUBLIK_URL` är en https-adress. Inga andra variabler behövs: den publika nyckeln räknas fram ur den privata.

**Skapa nyckeln** (en gång, på servern). Kommandona skriver nyckeln direkt i `.env` utan att visa den. Finns raden redan med ett värde: gör inget, se nedan.

```bash
ssh kommunkollen
cd /opt/kommunkollen
grep -q '^NOTIS_PRIVAT_NYCKEL=.' .env && echo "Nyckeln finns redan, gör inget mer"
```

Finns den inte:

```bash
umask 077
printf '\nNOTIS_PRIVAT_NYCKEL=%s\n' "$(openssl genpkey -algorithm EC -pkeyopt ec_paramgen_curve:P-256 -outform DER | base64 -w0 | tr '+/' '-_' | tr -d '=')" >> .env
grep -c '^NOTIS_PRIVAT_NYCKEL=.' .env
```

Den sista raden ska svara `1`. Starta sedan om med samma version (`TAG`, se Vanliga åtgärder), och läs loggen:

```bash
docker compose up -d
docker compose logs insamlare | grep -i notiser
```

Där ska stå "Notiser till enheten är påslagna". Går nyckeln inte att läsa, eller saknas https i `PUBLIK_URL`, står det i stället varför de är avstängda, aldrig vad som står i nyckeln.

- **Nyckeln är hemlig.** Den får bara finnas i `.env` på servern, aldrig i repot, i en issue eller i en chatt. Spara en kopia på samma sätt som resten av `.env`.
- **Byt den inte i onödan.** Med en ny nyckel slutar alla notiser att komma fram, och varje läsare måste slå på dem igen. Har nyckeln läckt: ta bort raden, skapa en ny, starta om och töm sedan tabellen `notisenhet`.
- **Stänga av allt:** töm `NOTIS_PRIVAT_NYCKEL` och starta om. Enheterna finns kvar i databasen tills läsaren stänger av notiserna eller kontot tas bort.
- **Utskicket** görs av tjänsten `insamlare` i en egen tråd (`backend/app/enhetsnotiser.py`), så en pågående insamling fördröjer det inte. Var tjänsten nere kl. 17.00 skickas påminnelsen när den är uppe igen, men aldrig efter kl. 21.00. Notiserna kl. 08.00 skickas på samma sätt till kl. 12.00. Var tjänsten nere hela förmiddagen kommer nya kallelser och bevakade ärenden nästa dag. Avbryts tjänsten precis när en notis skickas uteblir den notisen, så att ingen får samma två gånger.
- **Kända händelser:** tabellen `notishandelse` har alla kallelser och behandlingar som utskicket känner till. Den fylls när tjänsten startar första gången, och det som finns då skickas aldrig. Töm den inte: då räknas allt som känt på nytt och dagens nyheter uteblir.
- **Utgående trafik:** servern anropar bara Google (`fcm.googleapis.com`, `jmt17.google.com`), Mozilla (`updates.push.services.mozilla.com`), Apple (`*.push.apple.com`) och Microsoft (`*.notify.windows.com`), på port 443. Listan står i `TJANSTER` och `TJANSTEDOMANER`. Slutar en webbläsare att fungera med "Webbläsarens notistjänst stöds inte" kan tillverkaren ha bytt adress.
- **Loggen** har bara antalet per utfall och svarskoderna, till exempel "Påminnelser inför 2026-12-08: 1 borta, 14 skickad (410: 1)". Enheternas adresser, nycklar och koder loggas aldrig. Många `403` betyder oftast att nyckeln har bytts.

**Prova efter driftsättning:** slå på notiserna på Mitt konto på en egen enhet före kl. 17.00 dagen före ett sammanträde i ett organ som du följer. Den som slår på dem efter kl. 17.00 får sin första påminnelse nästa gång.

## Schemalagd insamling

Tjänsten `insamlare` (samma image som backend) startar insamlingen varje dag kl 03:00 svensk tid, efter säkerhetskopian kl 02:15. En körning hämtar bara nya och ändrade dokument och tar några minuter. Schemat ändras med `INSAMLING_DAGAR` och `INSAMLING_KLOCKAN` i `.env`, följt av `docker compose up -d` med `TAG` (se ovan). Tomt `INSAMLING_DAGAR` stänger av schemat.

- Var tjänsten nere vid en planerad tidpunkt körs insamlingen när den startar igen, en gång.
- Två insamlingar körs aldrig samtidigt. En manuell insamling under en schemalagd körning (eller tvärtom) får beskedet att en insamling pågår.
- Statusindikatorn visar nästa planerade körning.

Se schemaläggarens logg:

```bash
ssh kommunkollen "cd /opt/kommunkollen && docker compose logs --tail 50 insamlare"
```

## Fel under insamlingen

- Ett fel hos en källa stoppar inte de andra. Källan får status Misslyckad med felmeddelandet i vyn Datakällor.
- Nätverksfel, timeout (30 s) och svar 429 eller 5xx försöks igen två gånger, efter 2 och 4 sekunder.
- Anropen mot varje källa begränsas av `KOLADA_ANROP_PER_SEKUND`, `SCB_ANROP_PER_SEKUND` och `PROTOKOLL_ANROP_PER_SEKUND`.
- Protokollen hämtas från organens sidor och arkivmapparna från 2022. Den första insamlingen hämtar alla, cirka 270 filer och 200 MB som sparas i databasen, och tar några minuter. Därefter hämtas arkivets filer inte igen. `PROTOKOLL_URVAL` sätts inte i drift.
- Kommunens styrande dokument hämtas från sidan Kommunens styrande dokument. Den första insamlingen hämtar alla, 138 filer och cirka 190 MB som sparas i databasen. Därefter hämtas bara nya eller ändrade filer. Försvinner fler än hälften av dokumenten (och fler än 10) från sidan på en gång avbryts källan med status Misslyckad, så att en ändrad sida inte markerar allt som borttaget. `STYRANDE_URVAL` sätts inte i drift.
- Revisionens rapporter och nämndernas publicerade svar hämtas från sidan Revisionen. Den första insamlingen hämtar alla, 48 filer och cirka 26 MB som sparas i databasen. Därefter hämtas bara nya eller utbytta filer. Försvinner fler än hälften av filerna (och fler än 5) på en gång avbryts källan med status Misslyckad. Ett publicerat svar vars rapport inte finns på sidan ger status Delvis fel. `REVISION_URVAL` sätts inte i drift.
- Kommunens nyheter hämtas ur nyhetsflödet (RSS) Kommun & styrning, ett anrop per körning. Flödet har bara de senaste nyheterna, och äldre nyheter finns kvar i databasen. En nyhet utan titel, datum eller länk sparas inte och ger status Delvis fel. Tidningsartiklar samlas inte in.
- Ett protokoll som inte går att tolka sparas och visas ändå. Källan får status Delvis fel, och felmeddelandet anger vilket protokoll det gäller.
- Avbryts en körning (t.ex. vid omstart) återupptas den vid nästa insamling. Källor som redan var klara hoppas över, och inga uppgifter dubbleras.
- En redaktör kan köra om en enskild källa med knappen Kör om i vyn Datakällor.

## Vanliga åtgärder

Köra en insamling manuellt (utan inloggning, direkt i backend-containern):

```bash
ssh kommunkollen "cd /opt/kommunkollen && docker compose exec backend /app/.venv/bin/python -m app.insamla"
```

Tolka om de lagrade protokollen efter en förbättrad tolkning (hämtar inget från kommunen):

```bash
ssh kommunkollen "cd /opt/kommunkollen && docker compose exec backend /app/.venv/bin/python -m app.tolka_om"
```

Sammanträden som visar sig vara samma slås ihop, och redaktionens beslut följer med (#327). Kommandot skriver ut en
sammanfattning per sammanslagning: det gamla och det nya id:t, antalet flyttade beslut per sort, vilka beslut som
ersattes och varningar:

```text
1 sammanträden slogs ihop med ett annat, och deras adresser leder dit (#229).
  Samhällsnämnden 2026-11-26: 167 → 162. Flyttade beslut: 2 rättelser, 1 koppling.
    Ersatt: rättelse 12 av 15.
    Varning: Rättelse 14 gäller § 99, som inte finns i det sammanslagna sammanträdet.
```

En varning betyder att beslutet är flyttat oförändrat men inte har någon verkan så länge paragrafen saknas. En
redaktör eller utgivare avgör vad som ska göras. Raden "Båda har en plan" betyder att det ena sammanträdet är kvar som
planerat, utan protokoll. Samma sammanfattningar sparas i tabellen `sammanslagning`, också när sammanslagningen görs
vid en insamling:

```bash
ssh kommunkollen "cd /opt/kommunkollen && docker compose exec db psql -U kommunkollen -d kommunkollen -c 'SELECT * FROM sammanslagning ORDER BY id DESC LIMIT 10'"
```

Med `--prov` görs omtolkningen i en transaktion som rullas tillbaka, och inget sparas. Kommandot skriver ut vad
som skulle ändras i ledamotsregistret (#165): nya namn, namn som tas bort, namnvarianter som slås ihop automatiskt
och nya förslag till redaktionen, sammanfattningen av varje sammanslagning av sammanträden och vilka granskningar av
protokoll som skulle upphöra (#176). Databasen migreras inte, så kör det efter att den nya versionen startats.
Omtolkningen håller transaktionen öppen i några minuter.

```bash
ssh kommunkollen "cd /opt/kommunkollen && docker compose exec backend /app/.venv/bin/python -m app.tolka_om --prov"
```

Vid omtolkningen 2026-12-12 upphörde alla granskningar av protokoll, eftersom kolumnen för olästa tabeller (#321)
räknades med i deras fingeravtryck. Det här kommandot låter granskningarna gälla igen där tolkningen är densamma som
när protokollet granskades, och listar dem där den har ändrats. Kör det en gång, före nästa omtolkning. Utan `--utfor`
visas bara vad som skulle göras:

```bash
ssh kommunkollen "cd /opt/kommunkollen && docker compose exec backend /app/.venv/bin/python -m app.aterstall_granskningar"
```

Lagvarningarna (#243) räknas om efter varje insamling och omtolkning. För att se vad kontrollerna hittar utan att
spara något (antal per kontroll och några exempel):

```bash
ssh kommunkollen "cd /opt/kommunkollen && docker compose exec backend /app/.venv/bin/python -m app.lagvarningar"
```

Med `--spara` sparas resultatet direkt, med redaktörens status bevarad, utan att vänta på nästa insamling.

Slå ihop planerade sammanträden med protokollet samma dag, när mötet började mer än en timme senare än
planerat och protokollet lästes in före #107. Redaktionens beslut följer med, och det planerade sammanträdets adress
leder till protokollets (#327). Utan `--utfor` visas bara paren och sammanfattningarna. Ta en säkerhetskopia först:

```bash
ssh kommunkollen "cd /opt/kommunkollen && docker compose exec backend /app/.venv/bin/python -m app.sla_ihop_planer"
```

Se status och loggar:

```bash
ssh kommunkollen "cd /opt/kommunkollen && docker compose ps && docker compose logs --tail 50 backend"
```

Det besökaren söker efter står aldrig i loggarna. nginx (`log_format utan_fraga` i `frontend/nginx.conf`) och uvicorn (`UtanSokfragor` i `backend/app/sokindex.py`) loggar adressen utan frågan, och nginx också Referer utan frågan. nginx fellogg skriver annars hela adressen, så fel i enskilda anrop loggas inte där. Svarar inte backend syns det som 502 eller 504 i `docker compose logs frontend`, och orsaken får sökas i backendens logg. CI-jobbet nginx kontrollerar loggen (`frontend/e2e-nginx/sokord-i-loggen.spec.ts`).

Loggarna innehåller IP-adresser och roteras därför (#198): `x-loggning` i `docker-compose.yaml` ger varje tjänst högst 3 filer på 5 MB, vilket räcker cirka 14 dagar. Loggen tas också bort när containern skapas på nytt vid deploy. Integritetspolicyn på `/integritet` anger samma lagringstid. Kontrollera storleken om trafiken ändras mycket, och ändra gränserna och sidan tillsammans:

```bash
ssh kommunkollen "cd /opt/kommunkollen && for c in \$(docker compose ps -q); do docker inspect --format '{{.Name}} {{.HostConfig.LogConfig}}' \$c; ls -l \$(dirname \$(docker inspect --format '{{.LogPath}}' \$c)); done"
```

Starta om appen:

```bash
ssh kommunkollen "cd /opt/kommunkollen && docker compose restart"
```

Gå tillbaka till en tidigare version (sha från en tidigare lyckad deploy):

```bash
ssh kommunkollen "cd /opt/kommunkollen && TAG=<sha> docker compose up -d"
```

Starta om runnern:

```bash
ssh kommunkollen "systemctl restart actions.runner.mattiassjolander-kommunkollen-harnosand.kommunkollen-lxc.service"
```

## Sökningen

Sökindexet uppdateras i insamlingen, efter omtolkning och när rättelser publiceras. Bygg ut det med det som saknas, eller bygg om allt (läser om protokollens text). Båda kan avbrytas och återupptas:

```bash
ssh kommunkollen "cd /opt/kommunkollen && docker compose exec backend /app/.venv/bin/python -m app.sokindex"
ssh kommunkollen "cd /opt/kommunkollen && docker compose exec backend /app/.venv/bin/python -m app.sokindex --bygg-om"
```

Kommandot räknar också vektorerna för sökning på betydelse (#69, ADR-0008) för alla enheter som väntar: nya, ändrade, eller räknade med en annan modell. Första gången tar det cirka 80 minuter på de två kärnorna (cirka 200 enheter i minuten). Vyn Datakällor visar hur många enheter som har vektorer och hur många som väntar.

Sökmodellen är inbyggd i backend-bilden och laddas i minnet (cirka 0,5 GB) i den process som behöver den: backend vid första sökningen, insamlaren vid första insamlingen med nya protokoll och kommandot ovan. `SOKMODELL=av` i `.env` stänger av sökningen på betydelse. `SOK_FRAGOR_PER_MINUT` (standard 30) är gränsen per IP-adress.

### Byte av databasbild till pgvector

Sökning på betydelse kräver tillägget pgvector. Databasen körs med `postgres:17-alpine` tills bilden byts. **Bytet görs bara efter användarens godkännande, och databasen säkerhetskopieras först.**

Den nya bilden bygger på Debian i stället för Alpine. Sorteringsreglerna för text (glibc i stället för musl) skiljer sig, så den gamla datakatalogen återanvänds inte. Databasen dumpas och läses in i en ny volym. Den gamla volymen `kommunkollen_db-data` lämnas orörd och är vägen tillbaka.

1. Kontrollera att det finns diskutrymme för dumpen och den nya volymen (ungefär dubbla databasens storlek):

   ```bash
   ssh kommunkollen "df -h / && cd /opt/kommunkollen && docker compose exec db psql -U kommunkollen -d kommunkollen -Atc \"SELECT pg_size_pretty(pg_database_size('kommunkollen'))\""
   ```

2. Notera taggen för den version som körs. Stoppa sedan backend och insamlaren, så att inget skrivs under bytet, och ta en säkerhetskopia:

   ```bash
   ssh kommunkollen "docker inspect kommunkollen-backend-1 --format '{{.Config.Image}}' | cut -d: -f2"
   ssh kommunkollen "cd /opt/kommunkollen && docker compose stop backend insamlare frontend"
   ssh kommunkollen "cd /opt/kommunkollen && docker compose exec -T db pg_dump -U kommunkollen -d kommunkollen -Fc > /opt/kommunkollen/fore-pgvector-\$(date +%Y%m%d).dump && ls -lh /opt/kommunkollen/*.dump"
   ```

3. Byt bild och volym i `.env` och starta den nya databasen (tom):

   ```bash
   ssh kommunkollen "cd /opt/kommunkollen && printf 'DB_IMAGE=pgvector/pgvector:0.8.7-pg17\nDB_VOLYM=db-data-pgvector\n' >> .env && docker compose up -d db"
   ```

4. Läs in säkerhetskopian:

   ```bash
   ssh kommunkollen "cd /opt/kommunkollen && docker compose exec -T db pg_restore -U kommunkollen -d kommunkollen --no-owner < /opt/kommunkollen/fore-pgvector-<datum>.dump"
   ```

5. Starta allt. Backend skapar tillägget och tabellen `sokstycke` när den startar:

   ```bash
   ssh kommunkollen "cd /opt/kommunkollen && TAG=<taggen från steg 2> docker compose up -d --no-build && curl -s http://localhost/api/halsa"
   ```

6. Räkna vektorerna, i bakgrunden (cirka 80 minuter). Loggen skrivs till `/tmp/sokindex.log` i backend-containern:

   ```bash
   ssh kommunkollen "cd /opt/kommunkollen && docker compose exec -d backend sh -c '/app/.venv/bin/python -m app.sokindex > /tmp/sokindex.log 2>&1'"
   ```

   En driftsättning under tiden startar om backend och avbryter beräkningen. Kör då kommandot igen. Det fortsätter med de enheter som återstår.

7. Kontrollera antalen i vyn Datakällor och sök på till exempel "skolnedläggning".

**Tillbaka till den gamla databasen:** ta bort raderna `DB_IMAGE` och `DB_VOLYM` ur `.env` och kör `docker compose up -d --no-build` med `TAG`. Det som ändrats efter bytet finns då bara i den nya volymen.

## Säkerhetskopiering

Databasen säkerhetskopieras varje natt kl 02:15 med `pg_dump` i custom format (#220). Skripten och systemd-filerna finns i `deploy/backup/` och provas i CI (jobbet *Säkerhetskopia och återläsning*).

- `kommunkollen-backup.sh` dumpar databasen till `BACKUP_KATALOG` (standard `/opt/kommunkollen/backup`) som `kommunkollen-ÅÅÅÅ-MM-DD.dump`, kontrollerar dumpen med `pg_restore --list` och kopierar den till `BACKUP_MAL` utanför servern. Dumpar äldre än `BACKUP_DAGAR` dagar (standard 14) tas bort på båda ställena.
- `BACKUP_MAL` är en monterad katalog (`/mnt/nas/kommunkollen`) eller `värd:katalog` över SSH (`backup@nas:/volume1/kommunkollen`, med nyckeln i `BACKUP_SSH_NYCKEL`). Saknas `BACKUP_MAL` misslyckas körningen, så att det syns i `systemctl status`.
- Inställningarna läses ur `/opt/kommunkollen/.env`.

**Installera på servern** (från en utcheckning av repot):

```bash
scp deploy/backup/kommunkollen-backup.sh kommunkollen:/usr/local/bin/kommunkollen-backup
scp deploy/backup/kommunkollen-aterlas.sh kommunkollen:/usr/local/bin/kommunkollen-aterlas
scp deploy/backup/kommunkollen-backup.service deploy/backup/kommunkollen-backup.timer kommunkollen:/etc/systemd/system/
ssh kommunkollen "chmod 755 /usr/local/bin/kommunkollen-backup /usr/local/bin/kommunkollen-aterlas && systemctl daemon-reload && systemctl enable --now kommunkollen-backup.timer"
```

Med `BACKUP_MAL` över SSH: skapa en nyckel på servern (`ssh-keygen -t ed25519 -f /root/.ssh/kommunkollen-backup -N ''`), lägg den publika nyckeln hos mottagaren och kör `ssh -i /root/.ssh/kommunkollen-backup <värd>` en gång så att värdnyckeln sparas.

**Kör och kontrollera:**

```bash
ssh kommunkollen "systemctl start kommunkollen-backup && journalctl -u kommunkollen-backup -n 20 --no-pager"
ssh kommunkollen "systemctl list-timers kommunkollen-backup.timer"
```

**Prova återläsningen** (läser in den senaste dumpen i en tillfällig databas, räknar tabeller och rader och tar bort den; den riktiga databasen rörs inte):

```bash
ssh kommunkollen "/usr/local/bin/kommunkollen-aterlas --prov"
```

En annan dump, till exempel en kopia från platsen utanför servern: `kommunkollen-aterlas --prov /sökväg/kommunkollen-ÅÅÅÅ-MM-DD.dump`.

**Läs tillbaka på riktigt** (stoppar backend och insamlaren, sparar först den nuvarande databasen som `fore-aterlasning-*.dump` i `BACKUP_KATALOG`, ersätter databasen och startar dem igen):

```bash
ssh kommunkollen "/usr/local/bin/kommunkollen-aterlas --utfor /opt/kommunkollen/backup/kommunkollen-ÅÅÅÅ-MM-DD.dump"
```

Dumpen har samma version av databasschemat som när den togs. Kör den version av appen som var i drift då, eller en senare, som migrerar vidare när backend startar.

Vakten (se Övervakning nedan) larmar om säkerhetskopian misslyckas eller om den senaste dumpen är äldre än 26 timmar.

Containern ingår **inte** i Proxmox nattliga backupjobb `nattlig-backup` än. Lägg till den på Proxmox-värden:

```bash
ssh pve "pvesh set /cluster/backup/nattlig-backup --vmid 101,103,105,106,107"
```

## Övervakning

Larm går som push till mobilen via Home Assistant (#240). Två delar:

- **Sajten är nere:** Home Assistant frågar `https://kommunkollen.mattiastech.se/api/halsa` utifrån var 5:e minut, via Cloudflare och tunneln. Ingen kod på servern.
- **Vakten:** systemd-timern `kommunkollen-vakt.timer` på servern kör `deploy/vakt/kommunkollen-vakt.sh` var 5:e minut. Skriptet samlar uppgifterna om disken, SSH och säkerhetskopian och kör `python -m app.vakt` i backend-containern, som kontrollerar alla fall och skickar larmen till en webhook i Home Assistant.

Misslyckade deployer syns redan i e-post från GitHub.

Gränsen för nekade inloggningar är 30 i timmen, eftersom avbrutna inloggningar också räknas och blir fler när alla kan logga in. Det finns inga lösenord att gissa, så några få nekade i timmen är inget angrepp. En ensam besökare som försöker automatiskt når 30 på ungefär tre minuter trots gränsen för inloggningsförsök, så det ger fortfarande larm.

| Fall | Larm när | Inställning i `.env` (standard) |
| --- | --- | --- |
| Insamlingen | den senaste körningen av en datakälla (senaste veckan) misslyckades eller fick delvis fel. Larmet anger källorna och felen. | |
| Säkerhetskopian | `kommunkollen-backup` misslyckades senast, det finns ingen dump eller den senaste dumpen i `BACKUP_KATALOG` är för gammal | `LARM_BACKUP_TIMMAR` (26) |
| Nekade inloggningar | minst så många nekade inloggningar den senaste timmen (inloggningsloggen) | `LARM_NEKADE_PER_TIMME` (30) |
| SSH | minst så många rader om misslyckade inloggningar i SSH-loggen under perioden. Ungefärligt: ett försök kan ge mer än en rad. | `LARM_SSH_FORSOK` (20), `LARM_SSH_MINUTER` (10) |
| Disken | rotfilsystemet är minst så fullt, i procent | `LARM_DISK_PROCENT` (85) |
| Vakten själv | vakten kunde inte köras, till exempel när backend eller databasen är nere | |

**Hur larmen skickas**

- Ett nytt problem ger ett larm. Samma larm skickas inte igen förrän problemet har varit löst, och när det löses kommer ett meddelande som börjar med "Åtgärdat:". Pågående problem finns i tabellen `larm` (vakten själv: en fil i `/var/lib/kommunkollen-vakt`).
- Larmet är en POST med JSON till `LARM_WEBHOOK`: `{"lage": "larm" | "atgardat", "nyckel": "disk", "rubrik": "Disken är nästan full", "meddelande": "Disken på servern är 91 % full (gränsen är 85 %)."}`. Nycklarna är `insamling`, `sakerhetskopia`, `inloggningar`, `ssh`, `disk` och `vakten`.
- Går det inte att nå Home Assistant försöker vakten igen vid nästa kontroll.
- Utan `LARM_WEBHOOK` skickas inga larm, men varningarna loggas (`journalctl -u kommunkollen-vakt`).
- Webhookens adress är en hemlighet: den som känner till den kan skicka push till mobilen. Den står bara i `.env` på servern, och vakten skriver aldrig ut den. Inställningarna läses ur `.env` vid varje körning, så ingen omstart behövs.
- Larmen innehåller inga IP-adresser eller e-postadresser, bara antal.

### Uppsättning i Home Assistant

1. **Webhooken och pushen.** Skapa en automation (Inställningar → Automationer → Skapa → Redigera i YAML). Välj ett långt slumpat webhook-id, till exempel med `openssl rand -hex 24`, och byt `mobile_app_din_telefon` mot tjänsten för din telefon (Utvecklarverktyg → Åtgärder, sök på `notify.mobile_app`):

   ```yaml
   alias: Kommunkollen larm
   triggers:
     - trigger: webhook
       webhook_id: <slumpat webhook-id>
       allowed_methods: [POST]
       local_only: true
   actions:
     - action: notify.mobile_app_din_telefon
       data:
         title: "Kommunkollen: {{ trigger.json.rubrik }}"
         message: "{{ trigger.json.meddelande }}"
         data:
           tag: "kommunkollen-{{ trigger.json.nyckel }}"
   mode: queued
   ```

   `local_only: true` gör att webhooken bara tar emot anrop från hemnätverket. Taggen gör att "Åtgärdat" ersätter larmet på telefonen.

2. **Sajten är nere.** Lägg till en sensor i `configuration.yaml` och starta om Home Assistant:

   ```yaml
   binary_sensor:
     - platform: rest
       name: Kommunkollen
       resource: https://kommunkollen.mattiastech.se/api/halsa
       scan_interval: 300
       timeout: 20
       device_class: connectivity
       value_template: "{{ value_json.status == 'ok' }}"
   ```

   Och en automation som larmar när sensorn inte är `on` (svaret är fel eller saknas helt) och när den kommer tillbaka:

   ```yaml
   alias: Kommunkollen nere
   triggers:
     - trigger: state
       entity_id: binary_sensor.kommunkollen
       to: ["off", "unavailable"]
       for: "00:05:00"
       id: nere
     - trigger: state
       entity_id: binary_sensor.kommunkollen
       from: ["off", "unavailable"]
       to: "on"
       id: uppe
   actions:
     - action: notify.mobile_app_din_telefon
       data:
         title: >-
           {{ 'Kommunkollen: Sajten är nere' if trigger.id == 'nere' else 'Kommunkollen: Åtgärdat: Sajten är nere' }}
         message: >-
           {{ 'https://kommunkollen.mattiastech.se/api/halsa svarar inte.' if trigger.id == 'nere' else 'Sajten svarar igen.' }}
         data:
           tag: kommunkollen-sajten
   mode: queued
   ```

   Kontrollen går utifrån, via Cloudflare och tunneln, så den märker också om tunneln är nere.

### Installation på servern

Görs efter användarens ja. Från en utcheckning av repot:

```bash
scp deploy/vakt/kommunkollen-vakt.sh kommunkollen:/usr/local/bin/kommunkollen-vakt
scp deploy/vakt/kommunkollen-vakt.service deploy/vakt/kommunkollen-vakt.timer kommunkollen:/etc/systemd/system/
ssh kommunkollen "chmod 755 /usr/local/bin/kommunkollen-vakt && systemctl daemon-reload"
```

Lägg till webhooken i `/opt/kommunkollen/.env` på servern (redigera filen, till exempel med `ssh -t kommunkollen nano /opt/kommunkollen/.env`, så att adressen inte hamnar i skalets historik):

```
LARM_WEBHOOK=http://<Home Assistants adress>:8123/api/webhook/<slumpat webhook-id>
# Valfritt, standardvärdena räcker oftast:
# LARM_NEKADE_PER_TIMME=30
# LARM_SSH_FORSOK=20
# LARM_SSH_MINUTER=10
# LARM_DISK_PROCENT=85
# LARM_BACKUP_TIMMAR=26
```

Kör vakten en gång och se resultatet, och slå sedan på timern:

```bash
ssh kommunkollen "systemctl start kommunkollen-vakt; journalctl -u kommunkollen-vakt -n 20 --no-pager"
ssh kommunkollen "systemctl enable --now kommunkollen-vakt.timer && systemctl list-timers kommunkollen-vakt.timer"
```

Vakten kräver den version av backend som har tabellen `larm` (migreringen körs när backend startar).

**Prova larmet:** sänk tillfälligt `LARM_DISK_PROCENT` till 1 i `.env` och kör `systemctl start kommunkollen-vakt`. Ett larm om disken ska komma till telefonen. Ta bort raden och kör igen: då kommer "Åtgärdat". Kommer inget, se `journalctl -u kommunkollen-vakt` och automationens spårning i Home Assistant.

**Se pågående larm:**

```bash
ssh kommunkollen "cd /opt/kommunkollen && docker compose exec db psql -U kommunkollen -d kommunkollen -c 'select nyckel, rubrik, sedan from larm'"
```
