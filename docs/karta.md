# Karta över koden

Var saker finns i koden, för agenter (#349). Kartan säger **var**, inte **hur**. Hur något ska se ut eller fungera står i [design.md](design.md), [kravspec.md](kravspec.md), [ADR:erna](adr/) och [GLOSSARY.md](../GLOSSARY.md). Tabellerna står i [databas.md](databas.md).

- Filvägar i `kod` räknas från repots rot. Testet `backend/tests/test_karta.py` fallerar om någon av dem saknas.
- Den som lägger till en sida, en datakälla eller ett nytt designbegrepp, eller flyttar något som står här, ändrar kartan i samma PR.

## 1. Sidor

Kedjan är adress → vy → API → modul i backend.

- **Adresser:** alla står i `frontend/src/main.ts`. Navigeringens katalog (grupper, undervyer, roller, `FLYTTADE`, `lankrad`) står i `frontend/src/navigering.ts`.
- **API-anrop:** alla går genom `frontend/src/api.ts`, en funktion per anrop.
- **API-vägar:** alla står i `backend/app/main.py`, utom inloggningen (`/api/auth/…`) i `backend/app/auth.py`. Varje väg anropar en modul i `backend/app/`.
- Vyer ligger i `frontend/src/views/` och för Politik och Redaktion i `frontend/src/views/politik/`. Komponenter ligger i `frontend/src/components/`.

### Namn som skiljer sig mellan sidan och koden

| På sidan | I koden |
|---|---|
| Sammanträden (`/politik`) | `frontend/src/views/politik/PolitikView.vue`, `backend/app/protokoll.py` |
| Paragrafsidan | behandling: `frontend/src/views/politik/BehandlingView.vue` |
| Nyckeltal (`/ekonomi`) | `frontend/src/views/EkonomiView.vue`, `backend/app/ekonomi.py` |
| Budget och utfall | uppföljning: `backend/app/uppfoljning.py` |
| Tidningsartiklar | artikellänkar: `backend/app/artikellankar.py` |
| Att anmäla | protokollavvikelser: `frontend/src/views/politik/ProtokollavvikelserView.vue`, `backend/app/protokollavvikelser.py`, kontrollerna i `backend/app/protokollkontroller.py` |
| Avvikelser i protokollen (publik) | `backend/app/avvikelser.py` |
| Redaktion › Revisionen | revisionsanalys: `frontend/src/views/politik/RevisionsanalysView.vue`, `backend/app/revisionsanalys.py` |
| Redaktionen, Om-sidans redaktion | konton: `backend/app/konton.py`, uppgifter för hand i `frontend/src/redaktionsuppgifter.ts` |
| Följ nämnder, bevaka ärenden, notiser | läsarval: `backend/app/lasarval.py`, `frontend/src/lasarval.ts` |
| Nytt sedan senast, notisikonen | `backend/app/nytt.py`, `frontend/src/nytt.ts` |
| Kommande sammanträde enligt kallelsen | `backend/app/kallelseunderlag.py` |
| Diarienummer ur kallelsen | `backend/app/kallelsepunkter.py`, `backend/app/sources/foredragningslista.py` |
| Fastställd partitillhörighet | `backend/app/partitillhorighet.py`, förslagen i `backend/app/partiforslag.py`, krockarna i `backend/app/krockar.py` |
| Gällande uppgift (rättelser pålagda) | `backend/app/gallande_uppgifter.py` |
| Användarmanual | `backend/app/hjalp.py`, texten i `backend/app/manual/hjalp.md` |
| Statusraden, Datakällor | `backend/app/status.py` |

### Översikt, ekonomi och jämförelse

- `/` → `frontend/src/views/OversiktView.vue` → `/api/ekonomi`, `/api/kalender`, `/api/nyheter`, `/api/status`.
- `/ekonomi` → `/api/ekonomi`, `/api/ekonomi/resultatbro` → `backend/app/ekonomi.py`, `backend/app/resultatbro.py`.
- `/ekonomi/skatteunderlag` → `frontend/src/views/SkatteunderlagView.vue` → `/api/skatteunderlagsprognoser` → `backend/app/skatteunderlag.py`. Revideringarna räknas i `frontend/src/revideringar.ts`.
- `/ekonomi/budget-och-utfall` → `frontend/src/views/BudgetOchUtfallView.vue` → `/api/budget-och-utfall` → `backend/app/uppfoljning.py`.
- `/ekonomi/floden` → `frontend/src/views/FlodenView.vue` → `/api/floden` → `backend/app/floden.py`.
- `/rankningar`, `/rankningar/:id` → `frontend/src/views/RankningarView.vue`, `frontend/src/views/RankningView.vue` → `backend/app/rankningar.py`.
- `/undersokningar` → `frontend/src/views/UndersokningarView.vue` → `backend/app/undersokningar.py`.

### Politik och beslut

- `/politik/sammantraden/:id` → `frontend/src/views/politik/SammantradeView.vue` → `/api/sammantraden/{id}` → `backend/app/protokoll.py`, före protokollet `backend/app/kallelseunderlag.py`. Sammanställningen och I korthet: `backend/app/protokollsammanstallning.py`.
- `/politik/sammantraden/:id/paragraf/:paragraf` → `frontend/src/views/politik/BehandlingView.vue` → `/api/sammantraden/{id}/behandlingar/{paragraf}` → `backend/app/protokoll.py`.
- `/politik/arenden/:id` → `frontend/src/views/politik/ArendeView.vue` → `/api/arenden/{id}` → `backend/app/arenden.py`.
- `/politik/kommande` → `frontend/src/views/KommandeView.vue` → `/api/kommande` → `backend/app/kommande.py`.
- `/politik/kalender` → `frontend/src/views/KalenderView.vue` → `/api/kalender` och `.ics`-flödena → `backend/app/kalender.py`. Datumlogiken i `frontend/src/kalender.ts`.
- `/politik/nyheter` → `frontend/src/views/politik/NyheterView.vue` → `/api/nyheter` → `backend/app/nyheter.py`.
- `/politik/ledamoter`, `/politik/ledamoter/:id` → `backend/app/ledamoter.py`. Se [ledamoter.md](ledamoter.md).
- `/politik/sammansattning` → `backend/app/sammansattning.py`. Se [sammansattning.md](sammansattning.md).
- `/politik/budget` med undersidor → `frontend/src/views/politik/BudgetforslagView.vue`, `frontend/src/views/politik/BudgetforslagetView.vue`, `frontend/src/views/politik/TvaBudgetforslagView.vue`, `frontend/src/views/politik/TidigareBudgetView.vue` → `/api/budget/…` → `backend/app/budgetforslag.py`, `backend/app/planforutsattningar.py`. Åtgärderna per nämnd i `frontend/src/budgetatgarder.ts`.
- `/politik/styrande-dokument` med motstridigheter och processer → `backend/app/styrande_dokument.py`, `backend/app/motstridigheter.py`, `backend/app/processer.py`.
- `/politik/detaljplaner` → `backend/app/detaljplaner.py`.
- `/politik/revision`, `/politik/revision/:id` → `backend/app/revision.py`.
- `/politik/statistik` → `backend/app/statistik.py`, `backend/app/motioner.py`, `backend/app/aterkommande.py`.
- `/politik/topplistor` → `backend/app/topplistor.py`.
- `/politik/voteringar` → `backend/app/voteringsoversikt.py`.
- `/politik/avvikelser` → `backend/app/avvikelser.py`.

### Redaktion

Vyerna ligger i `frontend/src/views/politik/`, adresserna under `/redaktion/`.

- `/redaktion/rattelser` → `backend/app/rattelser.py`.
- `/redaktion/kopplingar` → `frontend/src/views/politik/KopplingarView.vue`: ärendekopplingar (`backend/app/arenden.py`), och även detaljplanernas och revisionens kopplingar (`backend/app/detaljplaner.py`, `backend/app/revision.py`).
- `/redaktion/partitillhorighet` → `backend/app/partitillhorighet.py`.
- `/redaktion/motstridigheter`, `/redaktion/processer` → `backend/app/motstridigheter.py`, `backend/app/processer.py`.
- `/redaktion/att-anmala` → `backend/app/protokollavvikelser.py`.
- `/redaktion/lagvarningar` → `backend/app/lagvarningar.py`.
- `/redaktion/tidningsartiklar` → `backend/app/artikellankar.py`.
- `/redaktion/namnvarianter` → `backend/app/namnvarianter.py`.
- `/redaktion/sammantradesplaner` → `backend/app/sammantradesplan.py`.
- `/redaktion/budgetutkast` → `frontend/src/views/politik/BudgetutkastView.vue`: budgetförslag, planförutsättningar och uppföljning (`frontend/src/components/Uppfoljningsutkast.vue`).
- `/redaktion/revision` → `backend/app/revisionsanalys.py`.
- `/redaktion/redaktionen` → `backend/app/konton.py`. `/redaktion/inloggningar` → `backend/app/inloggningslogg.py`.
- `/redaktion/hjalp` → `backend/app/hjalp.py`.

### Övriga sidor

- `/sok` → `frontend/src/views/SokView.vue` → `/api/sok` → `backend/app/sokindex.py`, vektorerna i `backend/app/sokvektorer.py`. Sökförslagen: `frontend/src/sokforslag.ts`.
- `/nytt` → `backend/app/nytt.py`. `/konto` → `backend/app/konton.py`, `backend/app/lasarval.py`.
- `/datakallor` → `backend/app/status.py`.
- `/begrepp` → förklaringarna i `frontend/src/begrepp.ts`.
- `/om` → `/api/redaktionen` → `backend/app/konton.py`, och uppgifterna för hand i `frontend/src/redaktionsuppgifter.ts`.
- Gränsen för inloggningsförsök: `limit_req` i `frontend/nginx.conf`, och beskedet `frontend/public/for-manga-forsok.html`. Testet: `frontend/e2e-nginx/inloggningsgrans.spec.ts`.
- Före inloggningen, när läsningen kräver den (#367): startsidan `frontend/src/views/OppenStartsida.vue` i ramen `frontend/src/components/OppenRam.vue`. Sidor med `oppen` i `frontend/src/main.ts` går att läsa. Knapparna och beskeden: `frontend/src/components/Inloggningsval.vue`. Målet efter inloggningen: `frontend/src/inloggning.ts`, kontrollen i `backend/app/auth.py`.
- Kommunkollen som app (#375): `frontend/src/app-i-mobilen.ts` (installerad eller inte, installationsfrågan, omladdning av en gammal app), rutan `frontend/src/components/Apprutan.vue`, instruktionen `frontend/src/components/Appinstruktion.vue`, manifestet `frontend/public/manifest.webmanifest`, service workern `frontend/public/sw.js` och dess sida `frontend/public/utan-internet.html`. Sidan och beskedet om för många inloggningsförsök har sin stil i `frontend/public/fristaende.css`. Ikonerna i `frontend/public/ikoner/` görs med `frontend/scripts/appikon.mjs`. Cachehuvudena: `$cachning` i `frontend/nginx.conf`. Testerna: `frontend/e2e/app.spec.ts` och `frontend/e2e-nginx/app.spec.ts`.
- Notiser till enheten (#376, #377): sorterna, texterna, valen och registret över kända händelser i `backend/app/notissorter.py`. Utskicket, enheterna och de kända notistjänsterna i `backend/app/enhetsnotiser.py`, som startas av `backend/app/schemalaggare.py`. I webbläsaren `frontend/src/enhetsnotiser.ts`, kortet `frontend/src/components/Enhetsnotiser.vue` på Mitt konto och händelserna `push` och `notificationclick` i `frontend/public/sw.js`. API: `/api/konto/enheter`. Testerna: `backend/tests/test_enhetsnotiser.py`, `backend/tests/test_fler_notiser.py` och `frontend/e2e/enhetsnotiser.spec.ts`. Notisikonen är en annan sak: `frontend/src/components/Notisikon.vue`.
- Innehållspolicyn (CSP): `$csp` i `frontend/nginx.conf`. Varken skript eller stilar får stå i HTML:en, men Vues `:style` fungerar (#385). Testet: `frontend/e2e-nginx/stilar.spec.ts`.
- `/integritet`, `/tillganglighet` → vyer utan API. Kakor, lagring och loggar beskrivs i `frontend/src/views/IntegritetView.vue`.

## 2. Design i koden

Reglerna står i [design.md](design.md). Här står bara var de finns.

- **Tokens:** `frontend/src/styles/tokens.css`, ljust och mörkt läge (`data-theme` på `<html>`, satt av `frontend/src/components/Temavaljare.vue`). Rollerna heter till exempel `--accent`, `--ink` och `--line`. Se [Färger](design.md#färger).
- **Gemensamma CSS-regler** i `frontend/src/styles/tokens.css`: `.tal` och chipsens målstorlek (`.chip`, `.tidningsartikelchip`). Behållaren `.behallare` står i `frontend/src/App.vue`. Se [Layout](design.md#layout).
- **Organfärger:** tokens `--organ-kf`, `--organ-ks`, `--organ-sam`, `--organ-skol`, `--organ-soc`, `--organ-val`, `--organ-ofn`, och förkortningarna i `frontend/src/organ.ts`. Se [Organfärger](design.md#organfärger).
- **Partifärger:** tokens `--parti-*`, används bara av `frontend/src/components/Partimarkering.vue`. Se [Partifärger](design.md#partifärger).
- **Diagramfärger:** tokens `--series-1`…`--series-8`, `--seq-1`…`--seq-4`, `--diverg-hogre`, `--diverg-lagre`. Se [Diagram under Färger](design.md#diagram).
- **Diagram:** `frontend/src/components/Linjediagram.vue`, `frontend/src/components/Stapeldiagram.vue`, `frontend/src/components/Sankey.vue`, `frontend/src/components/Brodiagram.vue` och de divergerande `frontend/src/components/Forandringsdiagram.vue`, `frontend/src/components/Avvikelsediagram.vue`, `frontend/src/components/Drivkraftsdiagram.vue`, `frontend/src/components/Tvaseriediagram.vue`. Processdiagrammet: `frontend/src/components/Processdiagram.vue`. Analys och CSV-export: `frontend/src/analys.ts`. Se [Diagram](design.md#diagram-1).
- **Säkerhetsmarkeringar** (en komponent per rad i tabellen i [Säkerhetsmarkeringar](design.md#säkerhetsmarkeringar)):
  - Reviderad av källan ↻: `frontend/src/components/Revisionsmarkering.vue`.
  - Automatiskt tolkad, granskat protokoll: `frontend/src/components/Tolkningsmarkering.vue`.
  - Rättad av redaktionen: `frontend/src/components/Rattelsemarkering.vue`.
  - Innehåller felaktigheter: `frontend/src/components/Felaktighetsmarkering.vue`.
  - Lagvarning: `frontend/src/components/Lagvarningsmarkering.vue`.
  - Härlett parti: `frontend/src/components/Harledningsmarkering.vue`. Fastställt parti: `frontend/src/components/Periodmarkering.vue`.
  - Diarienummer ur kallelsen: `frontend/src/components/Kallelsemarkering.vue`.
  - Koppling: `frontend/src/components/Kopplingsmarkering.vue`.
  - Tabell som inte kunde läsas ut: `frontend/src/components/OlastTabell.vue`.
  - Giltighet för styrande dokument: `frontend/src/components/Giltighetsmarkering.vue`.
  - Insamlingsstatus (färg, ikon och text): `frontend/src/components/StatusMarkering.vue`.
- **Märkningar:** reglerna i backend i `backend/app/markningar.py`. Chipsen i `frontend/src/components/Markningar.vue`, filtret i `frontend/src/components/Markningsfilter.vue`, I korthet i `frontend/src/components/IKorthet.vue`. Tokens `--markning-votering`, `--markning-reservation`, `--markning-oenighet` och `-text`-varianterna. Tidningsartiklarnas chip: `frontend/src/components/Tidningsartikelchip.vue`. Se [Märkningar](design.md#märkningar).
- **Navigering:** katalogen i `frontend/src/navigering.ts`, länklistan i `frontend/src/components/Huvudnavigering.vue`, brödsmulan i `frontend/src/components/Brodsmula.vue` med detaljleden från `frontend/src/brodsmula.ts`. Se [Navigering](design.md#navigering).
- **Sidhuvud:** layouten i `frontend/src/App.vue` (tokens `--sidhuvud`, `--sidhuvud-ink`, `--sokfalt`). Statusraden `frontend/src/components/Statusindikator.vue`, notisikonen `frontend/src/components/Notisikon.vue`, sökrutan `frontend/src/components/Sokruta.vue` med fältet och förslagen i `frontend/src/components/Sokfalt.vue`. Att bara en panel är öppen styrs av `frontend/src/sidhuvudpanel.ts`. Se [Sidhuvudet](design.md#sidhuvudet).
- **Högtidsteman:** datumlogiken i `frontend/src/hogtider.ts`, valet av tema (`?tema=`, `?datum=`, "Visa inte teman") i `frontend/src/hogtidstema.ts`. Raden `frontend/src/components/Hogtidsrad.vue`, symbolen `frontend/src/components/Hogtidssymbol.vue`, och adventens `frontend/src/components/Tomteluva.vue`, `frontend/src/components/Adventsljusstake.vue`, `frontend/src/components/Julpaket.vue`. Tokens `--hogtid-*` och `--flagga-*`. Se [Högtidsteman](design.md#högtidsteman).
- **Begreppsförklaringar:** `frontend/src/begrepp.ts`, `frontend/src/components/BegreppText.vue`, `frontend/src/components/Begrepp.vue`. Se [Begreppsförklaringar](design.md#begreppsförklaringar).
- **Rutan och instruktionen om appen:** se [Kommunkollen som app](design.md#kommunkollen-som-app).
- **Kortet Notiser till enheten:** se [Notiser till enheten](design.md#notiser-till-enheten).
- **Talformat:** `frontend/src/format.ts`.
- **Tillgänglighet i e2e:** axe-taggarna i `frontend/e2e/wcag.ts`.

## 3. Datakällor och insamling

- **Källorna:** en adapter per källa i `backend/app/sources/`, gränssnittet i `backend/app/sources/base.py`. Listan över källor som körs står i `backend/app/main.py`. Organen och deras sidor står i `backend/app/sources/harnosand.py`.
  - Protokoll: `backend/app/sources/harnosand.py`, tolkningen i `backend/app/protokolltolkning.py`, OCR i `backend/app/ocr.py`, enstaka bildsidor i `backend/app/bildsidor.py`, uppgifter som utelämnas (personnummer i alla sökbara texter, aktnummer och namn i två nämnder) i `backend/app/utelamnanden.py`, lagringen i `backend/app/protokoll.py`, valet av rad när en paragraf finns flera gånger i `backend/app/radval.py`. Se [protokoll.md](protokoll.md).
  - Sammanträdesplaner, kallelser och webbsändningar: `backend/app/sources/sammantradesplaner.py`, `backend/app/sources/kallelser.py`. Föredragningslistan: `backend/app/sources/foredragningslista.py`.
  - Kolada, SCB och SKR: `backend/app/sources/kolada.py`, `backend/app/sources/scb.py`, `backend/app/sources/skr.py`. Vilka mått som hämtas står i `backend/app/ekonomi.py`, `backend/app/floden.py` och `backend/app/undersokningar.py`. Se [tackning-ekonomi.md](tackning-ekonomi.md) och [skatteunderlag.md](skatteunderlag.md).
  - Rankningar: `backend/app/sources/foretagsklimat.py`, `backend/app/sources/miljobarometern.py`. Valmyndigheten: `backend/app/sources/valmyndigheten.py`.
  - Styrande dokument, detaljplaner, revisionen och kommunens nyheter: `backend/app/sources/styrande_dokument.py`, `backend/app/sources/detaljplaner.py`, `backend/app/sources/revision.py`, `backend/app/sources/nyheter.py`. Se [styrande-dokument.md](styrande-dokument.md) och [revision.md](revision.md).
  - Budgetförslagen hämtas inte. De läses in med en skill (avsnitt 4). Se [budgetforslag.md](budgetforslag.md) och [budget-mot-utfall.md](budget-mot-utfall.md).
- **Insamlingsmotorn:** `backend/app/insamling.py`. Den lagrar observationer och skickar dokumenten vidare till modulerna. Omförsök och anropsgräns: `backend/app/robust.py`.
- **Schemaläggaren:** `backend/app/schemalaggare.py`, schemat i `backend/app/schema.py`. Den körs som tjänsten `insamlare` i `docker-compose.yaml`, och gallrar också inloggningsloggen och läsarkonton. En körning för hand: `backend/app/insamla.py`.
- **Status för läsaren:** `backend/app/status.py`. Larm till Home Assistant: `backend/app/vakt.py` och `deploy/vakt/`.
- **Omtolkning** av lagrade dokument, kommandon som körs på servern efter en ändrad tolkning:
  - Protokollen: `backend/app/tolka_om.py`.
  - Tabeller i beslut: `backend/app/tabellomtolkning.py`.
  - Diarienummer ur lagrade kallelser: `backend/app/las_kallelser.py`.
  - Engångsrättningar: `backend/app/sla_ihop_planer.py`, `backend/app/aterstall_granskningar.py`. Sammanslagning av sammanträden: `backend/app/sammanslagning.py`.
- **Inspelade svar** för tester och lokal utveckling: `backend/app/recorded.py`, inspelningen görs med `backend/app/spela_in.py`, och svaren ligger i `backend/tests/recordings/` och `backend/tests/fixtures/`.
- **Databasen:** migreringarna i `backend/app/migrations/`, körs av `backend/app/db.py`. ER-diagrammet: [databas.md](databas.md).

## 4. Redaktionens flöde

AI föreslår och människan bekräftar ([ADR-0002](adr/0002-ai-foreslar-manniska-bekraftar.md)). AI-analys görs som skill ([ADR-0009](adr/0009-ai-analys-som-skill.md)).

- **Utkast → granskad → publicerad**, och sedan återkallad eller ersatt: gemensamt i `backend/app/publicering.py`. Varje typ har ett eget flöde i sin modul: `backend/app/rattelser.py`, `backend/app/partitillhorighet.py`, `backend/app/budgetforslag.py`, `backend/app/planforutsattningar.py`, `backend/app/uppfoljning.py`, `backend/app/artikellankar.py`, `backend/app/motstridigheter.py`, `backend/app/processer.py`, `backend/app/revisionsanalys.py`, `backend/app/sammansattning.py`. API-vägarna för stegen (`/api/<typ>/{id}/granskning`, `/publicering` med flera) skapas för alla typer på ett ställe i `backend/app/main.py`. Kasserad eller återkallad: `backend/app/kassering.py`.
- **Bekräfta eller avvisa** (inget publiceringsflöde): ärendekopplingar i `backend/app/arenden.py`, namnvarianter i `backend/app/namnvarianter.py`.
- **Granskat protokoll:** `backend/app/protokollgranskning.py`, i vyn `frontend/src/components/Protokollgranskning.vue`.
- **Roller:** `backend/app/auth.py` och `backend/app/konton.py`. Vilka vyer en roll ser står i `frontend/src/navigering.ts`.
- **Versionsmarkören** (uppgiften har ändrats sedan den öppnades) skickas från `frontend/src/api.ts`.
- **Tester:** `backend/tests/test_publiceringsflode.py`, `frontend/e2e/publiceringsflode.spec.ts`.
- **Skills** i `.claude/skills/`. De skriver en fil som en redaktör läser in som utkast:
  - `.claude/skills/harnosandskollen-budgetforslag/SKILL.md` → `backend/app/budgetforslag.py`, `backend/app/planforutsattningar.py`, `backend/app/uppfoljning.py`.
  - `.claude/skills/harnosandskollen-styrande-dokument/SKILL.md` → `backend/app/motstridigheter.py`, `backend/app/processer.py`.
  - `.claude/skills/harnosandskollen-revision/SKILL.md` → `backend/app/revisionsanalys.py`.

## 5. Drift

Se [drift.md](drift.md).
