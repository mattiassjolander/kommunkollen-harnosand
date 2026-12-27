# Grafisk profil – Kommunkollen Härnösand

Kommunkollen behandlar alla partier lika och är inte en kanal för något parti (kravspec avsnitt 18). Profilen ska därför se ut som ett **sakligt, oberoende granskningsverktyg**: lugn, informationstät och utan färger eller former som associerar till något parti. Datan ska vara det som syns.

Ramen runt datan hämtar accentens blå, logotyperna och bilden på Översikt ur **Härnösands platsvarumärke** "Härnösand Höga Kusten" (se *Platsvarumärket*). Platsvarumärket är fritt att använda för den som vill visa stolthet över platsen. Det är inte kommunens organisationslogotyp, och plattformen anger alltid att den är oberoende av kommunen.

## Principer

1. **Neutral avsändare.** Ingen partifärg används som profilfärg, accent eller dekor. Partifärger förekommer bara där de märker ut ett parti (se *Partifärger*). Accenten är platsvarumärkets blå, som ligger nära Liberalernas och Moderaternas färger. Därför står ett parti alltid med förkortning, och partifärg visas aldrig i samma roll som accenten (länk, knapp, vald flik).
2. **Data före dekor.** Inga gradienter eller illustrationer. Ytor är plana, linjer tunna, och färg används bara när den bär information. Undantaget är en bild ur platsvarumärket som sidhuvud på Översikt och på den öppna startsidan, med fotokredit.
3. **Källan syns alltid.** Varje värde, diagram och tabell har en synlig källrad (källa, avsedd period, hämtad). Källhänvisningen är en del av designen, inte en fotnot som göms.
4. **Osäkerhet syns visuellt.** Det ska gå att se på ett ögonkast om något är belagt, uppskattat eller AI-analys (se *Säkerhetsmarkeringar*).
5. **Desktop-first och informationstät**, men aldrig trång: tydlig hierarki, generösa marginaler runt sektioner och kompakt inuti tabeller.
6. **Reducerad rörelse respekteras.** Med `prefers-reduced-motion: reduce` stängs animationer, övergångar och mjuk skrollning av helt (`tokens.css`, #261).

## Färger

Alla färger definieras som CSS-variabler (tokens) i `:root`, med egna värden för mörkt läge. Komponenter refererar till roller, aldrig till rå hex.

### Gränssnitt

| Roll | Ljust | Mörkt | Användning |
|---|---|---|---|
| `--page` | `#f3f6f9` | `#0c1014` | Sidans bakgrund |
| `--surface` | `#ffffff` | `#151b21` | Kort, paneler, diagramyta |
| `--surface-raised` | `#ffffff` | `#1e252d` | Menyer, tooltips, dialoger |
| `--ink` | `#0b0d10` | `#eef2f6` | Brödtext, rubriker, siffror |
| `--ink-secondary` | `#46505b` | `#c0c9d3` | Underrubriker, etiketter |
| `--ink-muted` | `#5a6470` | `#98a3af` | Axlar, källrader, metadata |
| `--line` | `#dfe5ec` | `#26303a` | Hårlinjer, rutnät, tabellrader |
| `--line-strong` | `#c0c9d3` | `#36424e` | Kantlinjer, baslinjer |
| `--accent` | `#0070b3` | `#6cb6ea` | Länkar, fokusring, vald flik, primärknapp, vyrubrik på Översikt |
| `--accent-wash` | `#e4eff9` | `#1b2b39` | Markerad rad, vald yta |
| `--nav` | `#eef1f4` | `#111820` | Navigeringens bakgrund |
| `--sidhuvud` | `#0c3a5e` | `#0a2a45` | Sidhuvudet med statusindikatorn |
| `--sidhuvud-ink` | `#ffffff` | `#ffffff` | Text i sidhuvudet |
| `--sokfalt` | `#ffffff` | `#ffffff` | Sökrutan i sidhuvudet |
| `--sokfalt-ink` | `#0b0b0b` | `#0b0b0b` | Text i sökrutan |
| `--sokfalt-ink-muted` | `#5a6470` | `#5a6470` | Platshållare, förstoringsglas och /-markering i sökrutan |

**Accenten** är platsvarumärkets blå (#0070B3). I mörkt läge används en ljusare blå med samma kulör. Den används för interaktion och markering, aldrig i diagram. Resten av ramen är neutral (#260): sidhuvudet är djupblått i accentens kulör, navigeringen ljusgrå och gråtonerna kalla, så att accenten är den enda tydliga färgen i ramen. Sidhuvudet ligger närmast Liberalernas färg men är tydligt mörkare, och det ligger långt från Kristdemokraternas mörkblå. Platsvarumärkets gula (#F2B219) och korallröda (#F56365) används inte, eftersom de ligger nära SD:s respektive S:s och V:s färger och inte behövs för någon roll.

Kontrast (WCAG): accenten mot vit yta 5,3:1, mot sidans bakgrund 4,9:1, mot navigeringen 4,7:1 och mot markeringen 4,5:1. I mörkt läge mot kort 7,9:1, mot sidans bakgrund 8,6:1, mot navigeringen 8,1:1 och mot markeringen 6,6:1. Vit text på sidhuvudet 11,8:1 (mörkt läge 14,7:1), och den vita sökrutan mot sidhuvudet lika mycket. Platshållaren i sökrutan 6,0:1. `--ink-muted` mot sidans bakgrund, kort, navigeringen och markeringen minst 5,2:1 (mörkt läge minst 5,7:1), och `--ink-secondary` minst 7,0:1 (8,6:1). Markeringen skiljer sig knappt från navigeringen (1,03:1, mörkt läge 1,23:1). Därför har den valda vyn i navigeringen också en kantlinje i accenten till vänster (se *Navigering*), som mot navigeringen har 4,7:1 (8,1:1).

### Diagram

Diagramfärgerna följer dataviz-metodens validerade referenspalett. Ordningen är en del av färgblindhetsskyddet och får inte ändras.

**Kategorisk** (identitet, t.ex. verksamhetsområden i Sankey):

| Plats | Ljust | Mörkt |
|---|---|---|
| 1 | `#2a78d6` | `#3987e5` |
| 2 | `#eb6834` | `#d95926` |
| 3 | `#1baf7a` | `#199e70` |
| 4 | `#eda100` | `#c98500` |
| 5 | `#e87ba4` | `#d55181` |
| 6 | `#008300` | `#008300` |
| 7 | `#6250d6` | `#9085e9` |
| 8 | `#e34948` | `#e66767` |

- Färger tilldelas i fast ordning och följer entiteten, inte rangordningen. Ett verksamhetsområde har alltid samma färg i alla vyer och år.
- Fler än åtta kategorier slås ihop till "Övrigt" eller visas som småmultiplar.
- Spridnings- och kartdiagram använder bara de tre första platserna.

**Sekventiell** (storlek): en blå skala från `#cde2fb` till `#0d366b`.

**Divergerande** (ökning/minskning, avvikelse mot budget): blå ↔ röd med grå mittpunkt (`#f0efec` / `#383835`). Röd betyder "lägre än jämförelsen", inte "dåligt". Tokens: `--diverg-hogre` (`#2a78d6` / `#3987e5`) och `--diverg-lagre` (`#e34948` / `#e66767`). Brodiagrammet för årets resultat använder dem för tillskott och avdrag, och summan är grå (`--ink-muted`).

**Status** (datakällornas uppdateringsstatus), alltid tillsammans med ikon och text:

| Status | Färg | Ikon |
|---|---|---|
| Lyckad | `#0ca30c` | ✓ |
| Inga nya uppgifter | `--ink-muted` | – |
| Delvis fel | `#fab219` | ! |
| Misslyckad | `#d03b3b` (mörkt läge `#e66767`, ikonen svart) | ✕ |

### Partifärger

Partifärger används **bara** för att märka ut ett parti: i voteringar, i ledamotslistor och vid jämförelse av partiernas budgetförslag. De används aldrig i ekonomivyer och aldrig i samma diagram som den kategoriska paletten.

- Partiet visas **alltid med förkortning** (S, M, SD, C, V, KD, L, MP). Färgen är ett komplement och bär aldrig betydelse ensam.
- Partifärgerna klarar **inte** färgblindhetskontrollen: S och V är båda röda och går inte att skilja åt (se Validering nedan). Därför är förkortningen obligatorisk, inte valfri.
- Partifärg visas som en liten markering (prick eller kantlinje vid förkortningen), aldrig som stor fyllyta.
- Lokala partier och partier utan etablerad färg visas i `--ink-muted` med förkortning.
- Partilogotyper används inte (varumärken, se kravspec avsnitt 18).
- Markeringen är en prick på 8 px med en tunn ring i `--line-strong`. Ringen gör att ljusa färger (SD, MP) syns mot ljus yta och mörka (KD) mot mörk yta.
- Partilös ("(-)" i protokollet) visas som texten *partilös* utan prick. Saknas parti visas *parti anges inte i protokollet* utan prick.

| Parti | Förkortning | Token | Färg |
|---|---|---|---|
| Socialdemokraterna | S | `--parti-s` | `#e8112d` |
| Moderaterna | M | `--parti-m` | `#52bdec` |
| Sverigedemokraterna | SD | `--parti-sd` | `#dddd00` |
| Centerpartiet | C | `--parti-c` | `#009933` |
| Vänsterpartiet | V | `--parti-v` | `#da291c` |
| Kristdemokraterna | KD | `--parti-kd` | `#000077` |
| Liberalerna | L | `--parti-l` | `#006ab3` |
| Miljöpartiet | MP | `--parti-mp` | `#83cf39` |
| Norrlandspartiet | NP | ingen | neutral prick i `--ink-muted` |

Färgerna är närmevärden till partiernas etablerade profilfärger, så som de brukar återges i valrapportering. De är inte hämtade ur partiernas grafiska manualer och kan bytas mot exakta värden utan att något annat ändras. Samma värden används i ljust och mörkt läge.

Norrlandspartiet skriver sig "NorrP" i protokollen. Plattformen förkortar det NP, som de andra partiernas förkortningar med versaler. Partiet har ännu ingen egen färg och visas med den neutrala pricken.

**Validering** (dataviz-metodens `validate_palette.js`, alla par, november 2026):

| Kontroll | Ljust läge | Mörkt läge |
|---|---|---|
| Färgblindhet (deutan/protan) | Underkänd: S–V ΔE 1,8 | Underkänd: S–V ΔE 1,8 |
| Normalt seende | Underkänd: S–V ΔE 3,3 | Underkänd: S–V ΔE 3,3 |
| Kontrast mot yta | Under 3:1 för M, SD och MP | Under 3:1 för KD |

Paletten klarar alltså inte kontrollerna, och det går inte att rätta utan att överge partiernas färger: S och V är båda röda. Därför bär färgen aldrig information. Förkortningen står alltid bredvid, och ringen ger pricken kontrast.

### Organfärger

De sju organen har varsin färg, så att det syns vilket organ som sammanträder, till exempel i kalendern. Färgerna är den kategoriska paletten i fast ordning, och de följer organet i alla vyer. Det finns inga ikoner för organen, och partifärger blandas aldrig in.

| Organ | Förkortning | Token | Palettplats |
|---|---|---|---|
| Kommunfullmäktige | KF | `--organ-kf` | `--series-1` |
| Kommunstyrelsen | KS | `--organ-ks` | `--series-2` |
| Samhällsnämnden | SAM | `--organ-sam` | `--series-3` |
| Socialnämnden | SOC | `--organ-soc` | `--series-4` |
| Skolnämnden | SKOL | `--organ-skol` | `--series-5` |
| Valnämnden | VAL | `--organ-val` | `--series-6` |
| Överförmyndarnämnden | OFN | `--organ-ofn` | `--series-7` |

- Organtokens pekar på palettplatserna och får därför mörka lägets värden av sig själva.
- **Förkortningen eller det fulla namnet står alltid bredvid färgen.** Färgen bär aldrig betydelse ensam.
- Färgen visas bara som kantlinje eller prick, aldrig som stor fyllyta. Texten bredvid står i `--ink`, inte i accentblått, så att KF:s blå inte förväxlas med en länk.
- Där utrymmet är litet, som i kalenderns chips och block, står förkortningen. Det fulla namnet finns då i `title` och i text för skärmläsare. Där det finns plats, som i listor och kalenderns dagvy, står det fulla namnet.
- I kalendern är färgen en kantlinje på 3 px till vänster om chippet eller blocket, som har neutral bakgrund, eller en prick på mobil (se *Kalendern*).
- Ett okänt organ (inte ett av de sju) får markeringen i `--ink-muted`, och förkortningen är organets id i versaler.
- Färgerna och förkortningarna finns på ett ställe i koden (`frontend/src/organ.ts`).
- **Överförmyndarnämnden är gemensam med Kramfors kommun (#355).** Där nämnden är vald eller visas för sig står en förklarande rad (`GemensamNamnd.vue`). Där alla organ räknas ihop står att nämnden inte räknas in (`UtanforSummor.vue`). Båda är 14 px i `--ink-secondary`, utan statusfärg.
- **Sekretess (#355).** En paragraf som omfattas av sekretess visas med kommunens rubrik och raden *Ärendet omfattas av sekretess* där beslutet annars står. Det är ingen varning och har ingen statusfärg.
- **Paragraf utan text (#355).** Där beslutet annars står finns raden *Paragrafens text visas inte här. Den finns i kommunens protokoll.* med en länk. Den ser ut som raden om sekretess. Källraden saknar då *Sparad kopia*.

## Typografi

- **Typsnitt:** Inter (öppen licens, självhostat) med `system-ui, "Segoe UI", sans-serif` som reserv. Ett enda typsnitt i hela gränssnittet, inget display- eller serift typsnitt.
- **Siffror:** `font-variant-numeric: tabular-nums` i tabeller, på axlar och i alla kolumner som ska linjera. Stora enstaka nyckeltal använder proportionella siffror.
- **Talformat:** svensk standard med mellanslag som tusentalsavgränsare och komma som decimaltecken (`1 234,5 mnkr`). Enheten anges alltid (kr, tkr, mnkr, %, kr/inv).
- **Datum:** `15 nov 2026` i löptext och statusrader, `2026-11-15` i tabeller och export.

| Nivå | Storlek / vikt | Användning |
|---|---|---|
| Nyckeltal | 32 px / 600 | Stora siffror på översikt och stat-kort |
| H1 | 24 px / 600 | Vyrubrik |
| H2 | 18 px / 600 | Sektionsrubrik |
| H3 | 15 px / 600 | Kortrubrik, diagramtitel |
| Brödtext | 14 px / 400 | Standard |
| Tabell | 13 px / 400 | Tabellceller |
| Liten | 12 px / 400 | Källrader, metadata, axlar |

Under 900 px har inmatningsfält (`input`, `select` och `textarea`, som sökrutor och filter) 16 px text, så att iOS Safari inte zoomar in när fältet får fokus. Regeln ligger globalt i `tokens.css` (#261).

## Layout

- Desktop-first. Innehållets maxbredd är 1440 px, och en vänsterställd navigering listar huvudvyerna (kravspec avsnitt 14).
- Sidhuvudets innehåll, `main` och sidfoten delar en behållare (`.behallare` i `App.vue`): samma maxbredd, 1440 px, och samma sidmarginal, 48 px och 16 px under 900 px. Behållaren är vänsterställd mot navigeringen, inte centrerad, så att vänster- och högerkanterna linjerar på alla bredder. Bakgrunderna, som sidhuvudets blå, går över hela bredden. Bilden på Översikt går kant i kant. Den är 200 px hög, och under 900 px 120 px hög med marginalen `-16px -16px 16px`, samma som sidmarginalen och innehållets överkant, så att den varken gör sidan bredare eller täcker sökrutan (#261).
- **Översikt.** Ordningen är bilden, rubriken med ingressen, *Nyheter från kommunen* i full bredd, *Nyckeltal* och sist *Datainsamling* och genvägarna. Nyheterna hämtas och visas för sig, med egen laddningstext och eget felmeddelande, så att ett fel i nyckeltalen inte döljer dem och tvärtom (#276).
- **Målstorlek.** Alla klickbara mål utom länkar i löptext, till exempel knappar, fält, chips och länkar i listor, är minst 24 × 24 px eller har 24 px avstånd till nästa mål (WCAG 2.2 AA, 2.5.8). axe kontrollerar det med regeln `target-size` i alla e2e-tester, med taggarna i `frontend/e2e/wcag.ts` (#264). Under 900 px, på pekskärm, är sidhuvudets knappar och menyns stängknapp 44 × 44 px (#261).

### Sidhuvudet

Sidhuvudet är djupblått (`--sidhuvud`) med vit text och sätter sökningen i fokus (#251).

- **Ordning.** Brett: sökrutan längst till vänster (flexibel, högst 560 px), fritt utrymme, den korta statusraden, notisikonen (bara för den som är inloggad) och temaknappen. Under 900 px: rad 1 är knappen *Meny*, statusikonen, notisikonen och temaknappen, rad 2 är sökrutan i full bredd.
- **Storlek under 900 px.** Knappen *Meny*, statusikonen, notisikonen, temaknappen och menyns stängknapp är 44 × 44 px (*Meny* är bredare för texten). Sökfältet är 44 px högt med 16 px text, och sökknappen 40 px. Sidhuvudet på bred skärm är oförändrat: tema- och notisknappen är 36 px, och sökfältet 36 px högt med 14 px text (#261).
- **Sökrutan** är ett vitt fält (`--sokfalt`) med förstoringsglaset i fältet. Förstoringsglaset är skicka-knappen, med `aria-label="Sök"`, och Enter söker. Snabbtangenten `/` sätter fokus i rutan när fokus inte redan står i ett textfält, och en liten `/`-markering står i fältets högerkant tills man skriver (den visas inte under 900 px). Sökrutan föreslår sidor (se *Sökförslag*). På sidan Sök visas den inte, eftersom sidans egen ruta har fokus där.
- **Statusraden** för datainsamlingen syns alltid. Den är en rad, "✓ Uppdaterad 2 dec 03:05", eller "! Delvis inaktuell" när något fallerat, med färg, ikon och text som andra statusar. Raden är en knapp med `aria-expanded` som öppnar en panel med senaste insamling, senast lyckad, nästa insamling, datakällor ("13 av 13 utan fel") och länken *Visa datakällor*. Panelen är ett flytande lager med ytans färger. Den stängs med Esc, och fokus går då tillbaka till knappen, vid klick utanför och när man byter sida. Under 900 px visas bara ikonen, med samma panel, och texten finns kvar för skärmläsare.
- **Temaknappen** står längst till höger: en måne eller sol utan text, med `aria-label` och tooltip ("Byt till mörkt läge", "Byt till ljust läge"). Utan eget val följer sidan systemets inställning. Valet sparas i webbläsaren.
- **Högtidsraden** och nedräkningen till Härnösands dag står på en egen tunn rad direkt under sidhuvudets rad, vit på blått och linjerad med samma behållare (se *Högtidsteman*).

### Navigering

- Vänsternavigeringen listar huvudvyerna. Den står still när sidan skrollar. Logotypen, avsändartexten och användarrutan (inloggning, namn, roller) syns alltid längst ner i fönstret, och bara länklistan skrollar om den inte får plats.
- Under avsändartexten står länkraden *Om · Integritet · Tillgänglighet* i 12 px. Sidorna i raden anges med `lankrad` i `navigering.ts`.
- Ordningen är *Översikt · Ekonomi · Politik och beslut · Kommunen i jämförelse · Om Kommunkollen · Redaktion*.
  - **Ekonomi:** Nyckeltal, Skatteunderlagsprognos, Budget och utfall, Ekonomiska flöden.
  - **Politik och beslut**, med underrubriker: *Sammanträden* (Sammanträden, Kommande ärenden, Kalender, Nyheter från kommunen), *Förtroendevalda* (Ledamöter, Sammansättning), *Dokument* (Budgetförslag, Styrande dokument, Detaljplaner) och *Uppföljning* (Revision, Statistik, Topplistor, Voteringar, Avvikelser).
  - **Kommunen i jämförelse:** Rankningar, Undersökningar.
  - **Om Kommunkollen** är en diskret rad längre ner, med mindre text: Om, Datakällor, Integritet och Tillgänglighet. Statuspanelen i sidhuvudet länkar till Datakällor.
- En huvudvy med undervyer är en grupp. Gruppens namn leder till dess första undervy och fäller ut gruppen. Bredvid namnet står en pil, ▸ när gruppen är stängd och ▾ när den är öppen. Pilen är en knapp med `aria-expanded` och `aria-controls`. Den fäller ut eller in gruppen utan att byta sida och nås med tangentbordet. Den grupp man är i är alltid utfälld. Undervyerna är indragna länkar, och underrubrikerna står i `--ink-muted` med 12 px. Den valda vyn markeras med `--accent-wash`, `--accent` och en kantlinje på 3 px i `--accent` till vänster (#260), som klarar 3:1 mot navigeringen. Det finns inga flikrader.
- **Redaktion** är en egen huvudvy för redaktör och utgivare. Den står sist i navigeringen, avskild med en linje, och samlar redaktionens verktyg i grupperna *Granska* (Rättelser, Kopplingar, Partitillhörighet, Motstridigheter, Processer, Att anmäla och Tidningsartiklar, med antal som väntar) och *Registrera* (Sammanträdesplaner, Budgetutkast), och för utgivare *Konfiguration* (Redaktionen, Inloggningar). Varje verktyg visas bara för de roller som har tillgång till det. Att anmäla, protokollavvikelser att lämna till kommunen, är inte publik, och API:t kräver också rollen redaktör eller utgivare.
- **Redaktionen** (#270, bara utgivare) har en tabell med konton: namn, e-postadress, roll, senaste inloggning, senast aktiv och knapparna *Ändra* och *Ta bort*. Det egna kontot har etiketten *Du* och ingen *Ta bort*, och i formuläret är rollerna och e-postadressen låsta. En redaktör eller utgivare som saknar jävsuppgifter får etiketten *Jävsuppgifter saknas* med samma streckade ram i `--status-warning` som en platshållare. *Ta bort* bekräftas i raden med en knapp i `--status-critical`, utan dialogruta. Historiken står under tabellen, nyast först. På Om-sidan visas rollen som *Redaktör*, *Utgivare*, *Redaktör och utgivare* eller *Ansvarig utgivare*, och ett fält som inte är ifyllt som platshållare (`Redaktionsuppgift`).
- En vy som byter adress styrs om från den gamla adressen, med frågan kvar (`FLYTTADE` i `navigering.ts`).
- Vyns rubrik (`h1`) är undervyns namn. Ovanför står en brödsmula med huvudvyn, och på en detaljsida också undervyn: *Politik och beslut › Ledamöter ›*. Dokumentets titel följer samma ordning: *Statistik · Politik och beslut · Kommunkollen Härnösand*.
- Varje sida har en enda brödsmula, och den ritas bara av `Brodsmula` i `App.vue` (#262). En vy har ingen egen `nav` för brödsmulor. Brödsmulan visar var sidan ligger i strukturen, inte vägen dit, och sidans eget namn står inte med eftersom det står i `h1`. Undervyn följer `navigering.ts`.
- En detaljvy kan lägga till led efter huvudvyn och undervyn med `useBrodsmula(() => [{ namn, till }])` från `frontend/src/brodsmula.ts`. Paragrafsidan lägger till sammanträdet: *Politik och beslut › Kommunfullmäktige 2026-10-26 ›*. Leden gäller bara sidan som satte dem och rensas vid sidbyte.
- Katalogen över huvudvyer och undervyer finns på ett ställe (`frontend/src/navigering.ts`). En ny undervy läggs till där, inte som en egen flikrad.
- Under 900 px bredd fälls navigeringen ihop till knappen *Meny* i sidhuvudet. Menyn öppnas från vänster med samma innehåll, med logotypen och användarrutan i nederkant. Den stängs med Esc, med knappen ✕, vid klick utanför och när man väljer en vy, och fokus går tillbaka till knappen.
- Under högtider står en tunn rad under sidhuvudet och en liten symbol vid ordmärket (se *Högtidsteman*). Sidfoten har länken "Visa inte teman".
- Filter (år, period, organ, verksamhetsområde) ligger samlade i en rad ovanför diagrammen de påverkar och speglas i URL:en.
- Avståndsskala med bas 4 px: 4, 8, 12, 16, 24, 32, 48.
- Hörnradie: 6 px på kort och knappar, 4 px på datamarkeringar.
- Inga skuggor på kort, bara hårlinjekant (`--line`). Svag skugga endast på flytande lager (tooltip, meny, dialog).

## Diagram

Följ dataviz-metodens regler. Det viktigaste:

- Aldrig dubbla y-axlar. Två mått med olika skala blir två diagram eller indexeras.
- Tunna markeringar: 2 px linjer och 2 px mellanrum mellan fyllda ytor.
- Tooltip vid hover på alla diagram, med värde, enhet, period och källa.
- Teckenförklaring alltid vid två eller fler serier, och direktetiketter när det är fyra eller färre.
- Varje diagram har en tabellvy och CSV-export.
- Mandatperioder markeras som diskreta bakgrundsband i tidsdiagram, utan partifärg.
- Mörkt läge använder egna, validerade steg och är inte en automatisk invertering.

### Jämför två budgetförslag

Jämför två förslag (`/politik/budget/<år>/jamfor?a=…&b=…`, `TvaBudgetforslagView.vue`, #266, #283) har två diagram överst, sedan tabellen och sist *Åtgärder per nämnd*. Diagrammen och åtgärdsavsnittet visas när båda förslagen är valda. Tabellen är diagrammens tabellvy och textalternativ, och det finns ingen flik för att växla.

- **Diagrammet med två serier** (`Tvaseriediagram.vue`) har samma divergerande form som förändringsdiagrammet på förslagets sida: per nämnd en liggande stapel från en nollinje, åt höger för en ökning och åt vänster för en minskning, på samma skala för A och B. Det ena visar ramförändringen och det andra investeringarna per nämnd, båda mot förslagets egna planförutsättningar. Skattesats och resultat står bara i tabellen.
- **A och B** skiljs åt med två neutrala toner, `--accent` för A och `--ink-secondary` (mörkgrått, ljusgrått i mörkt läge) för B, aldrig med partifärger eller den divergerande blå–röda skalan. Tecknet och stapelns riktning bär ökning eller minskning. Varje stapel har en etikett med bokstaven och beloppet, "A −37,0 mnkr", så att färgen inte bär informationen ensam. En förklaring ovanför diagrammen visar A = förslagets titel och B = förslagets titel.
- **Saknade uppgifter** står som text i etiketten och utan stapel, aldrig som noll: "Anges inte", "Oförändrad" eller "Inte avlästa", samma texter som i tabellen.
- Diagrammet är en lista med `aria-label` (namn, år och enhet), och varje nämnd är en listpost med namnet och båda etiketterna. Vid hover visar tipset nämnd, år, båda förslagens förändring och källan. Under 560 px står nämndens namn över staplarna.
- **Åtgärder per nämnd** har en H3 per nämnd i tabellens ordning, med ramförändringen för A och B. Under rubriken står två kolumner, A och B, som staplas under varandra under 700 px. Varje kolumn grupperar åtgärderna i Besparingar, Satsningar och Utan belopp med belopp och sidlänk, som utfällningen i översikten (`budgetatgarder.ts` delas av båda), och slutar med täckningen. Investeringsprojekten står på en egen rad, *Investeringsprojekt*, med samma två kolumner, för de nämnder som har några. Åtgärderna i A och B paras aldrig ihop. Saknade uppgifter har översiktens texter: "Åtgärderna är inte avlästa", "Inga besparingar eller satsningar anges" och "Investeringarna är inte avlästa". Sidlänkarna är minst 24 × 24 px.

## Säkerhetsmarkeringar

Visuellt språk för hur säker en uppgift är. Det används konsekvent i tabeller, diagram och kort.

| Typ | Markering |
|---|---|
| Hämtad ur källa | Normal visning med källrad |
| Reviderad av källan | Liten ikon ↻ vid värdet, och tooltip med tidigare värde och datum |
| Dokumenterad kostnad | Hel fyllning |
| Uppskattad kostnad | Diagonal skraffering (45°) i samma färg, och texten "uppskattad" |
| Automatiskt tolkad uppgift (ur protokoll, ej granskad) | Prickad kantlinje, ikonen ⚙ och texten "Automatiskt tolkad, ej granskad". Ett protokoll som inte gick att tolka får varningsikonen ! och texten "Kunde inte tolkas automatiskt" |
| Paragraf på en bildsida (#358) | Etiketten "Läst med OCR" vid paragrafen i sammanträdets lista, och "Läst med OCR, ej granskad" på paragrafens sida |
| Oläst paragraf (#358) | En rad på paragrafens plats i listan, i sekundär textfärg, med numret, "Paragrafen kan inte läsas" och en länk till sidan i kommunens PDF. Aldrig rubriken ur ärendelistan |
| Granskat protokoll (#176) | Hel kantlinje i stället för prickad, ikonen ✓ och texten "Granskad av redaktionen ÅÅÅÅ-MM-DD", med " · läst med OCR" för ett protokoll läst med OCR. Den ersätter "Automatiskt tolkad, ej granskad". I listor bara "Granskad". Vem som granskade visas inte för läsaren |
| Rättad av redaktionen | Ikonen ✎ och texten "Rättad av redaktionen" vid uppgiften. Den fälls ut och visar vad tolkningen sa, motiveringen och när rättelsen publicerades |
| Protokoll med felaktigheter (publicerade rättelser av fel i protokollet, #74) | Varningsikonen ! och texten "Innehåller felaktigheter" i en ram, på sammanträdessidan och i protokollistan. Den länkar till listan över felaktigheterna under Avvikelser. Tonen är saklig: markeringen beskriver vad som står i protokollet, inte vem som gjort fel |
| Protokollavvikelse att anmäla (#47) | Listan "Att anmäla" under Politik och beslut. Varje avvikelse har typ, paragraf, en länk till sidan i protokollet och statusen i en ram: Ny, Anmäld till kommunen, Rättad av kommunen eller Inte ett fel, med datum och anteckning. En avvikelse som inte finns i kommunens nya version av protokollet får ↻ och texten "Reviderad av källan". Tonen är saklig: texten återger vad som står i protokollet, inte vem som gjort fel |
| Lagvarning (#243, bara redaktionen) | Sidan Lagvarningar under Redaktion › Granska, med lagrummet ("KL 5 kap. 45 §"), kontrollen, statusen i en ram (Ny, Bedömd som avvikelse, Inte en avvikelse eller Anmäld), en kort förklaring av vad lagen kräver och underlaget med länkar till sammanträdet, paragrafen och sidan i protokollet. På sammanträdet och paragrafen en ruta med streckad kantlinje i `--line-strong`, ikonen § och texten "Visas bara för redaktionen". Ingen statusfärg eller röd varningsfärg. Tonen är saklig: texten återger uppgifterna och säger att något *kan* avvika, aldrig att lagen har brutits |
| Härlett parti (närvarolistan anger inget) | Ikonen ≈ och texten "Härlett" med prickad kantlinje vid partiet. Den fälls ut och visar källan: samma protokoll, eller vilket sammanträde partiet hämtades från |
| Fastställd partitillhörighet (#100, ADR-0006) | Ikonen ◆ och texten "Fastställt av redaktionen" i en hel ram vid partiet, bara när perioden ändrar partiet som protokollet anger. Den fälls ut och visar vad protokollet anger, perioden och motiveringen |
| Diarienummer ur kallelsen (protokollet saknar det, #109) | Ikonen ↗ och texten "ur kallelsen" med prickad kantlinje vid diarienumret. Den fälls ut och länkar till kallelsen och sidan i föredragningslistan där numret står. Ett diarienummer i protokollet eller en publicerad rättelse går före och visas utan markering |
| Koppling mellan behandlingar i ett ärende | Ikonen ⚙ och "Automatisk koppling", ? och "Förslag, inte bekräftat", ✓ och "Bekräftad av redaktör" eller × och "Avvisad av redaktör", alltid med grunden: "samma diarienummer", hänvisningen i beslutsunderlaget, eller "Samma motionstitel" med motionens titel när ett svar på en motion kopplas till fullmäktiges beslut att väcka den (#108), eller "samma rubrik" med rubriken (#347). En koppling som en redaktör har gjort själv har texten "Bekräftad av redaktör, kopplad för hand" |
| Länk till tidningsartikel (#238) | Rutan Tidningsartiklar med artikelns titel som extern länk, källan och datumet, och texten att länkarna är tillagda av redaktionen och kan ligga bakom betalvägg. Länken öppnas i en ny flik utan referens (`noopener noreferrer`). Inga bilder eller annat innehåll hämtas från tidningen |
| AI-analys (ej bekräftad) | Streckad kantlinje och etiketten **Analys**, aldrig samma stil som fakta |
| Ofullständigt underlag | Grå skraffering och texten "Ofullständigt underlag" |
| Tabell som inte kunde läsas ut (#321) | Ikonen ! och texten "Tabellen kunde inte läsas ut ur dokumentet" med streckad kantlinje i `--line-strong`, och länken "Se tabellen i protokollet, s. N" (eller i kallelsen) till sidan i kommunens PDF. Tabellens rader står som löptext, aldrig som en gissad tabell |
| Saknas | Tomt med texten "Uppgift saknas", aldrig noll |

## Märkningar

Märkningar (#162) är regelbaserade uppgifter om en behandling eller ett ärende, till exempel votering eller reservation (se GLOSSARY.md). De visas som små chips där behandlingar och ärenden listas: på sammanträdet, behandlingen, ärendet, ledamotens röster, Kommande ärenden och träffarna i Sök.

- Chipet är 11 px text med hörnradie 4 px. Ett chip som är en länk eller knapp är minst 24 px högt, med texten centrerad lodrätt. Regeln är gemensam för alla chips, `:is(a, button):is(.chip, .tidningsartikelchip)` i `tokens.css`, så komponenten sätter bara `padding-inline` (#264). Ett chip som bara är text är 20 px högt. Texten står alltid på chipet, t.ex. "Votering 26–24" eller "Reservation C, M", så färgen bär aldrig betydelse ensam.
- **Votering**, **Reservation** och **Oenighet** har var sin ljusa fyllning med mörk text i samma kulör (#174): Votering violett, Reservation turkos och Oenighet sandbrun. Tokens: `--markning-votering`, `--markning-reservation` och `--markning-oenighet` för fyllningen och `--markning-votering-text`, `--markning-reservation-text` och `--markning-oenighet-text` för texten, med egna värden i mörkt läge (mörk fyllning, ljus text). Texten har minst 4,5:1 mot fyllningen i båda lägena. Kulörerna ligger långt från partifärgerna (röd, blå, grön, gul) och organfärgerna (palettplats 1–5).
- Övriga märkningar (Återremitterad, Bordlagd, Jäv, behandlingstypen, Lång beredning och Återkommande) är konturchips med `--line-strong` och texten i `--ink`.
- Varje chip länkar till Sök med märkningen förvald, `/sok?markning=<id>`, så att läsaren får alla behandlingar och ärenden med märkningen. Vid hover blir kantlinjen textens färg och texten understruken, och fokus har den vanliga fokusringen. Där chipet står i en knapp eller en annan länk (raderna i Kommande ärenden) är det text utan länk.
- Inga partifärger, inte heller när reservationen anger partier. Partierna står som förkortningar, alfabetiskt.
- På ett ärende har en märkning som finns vid flera behandlingar antalet, "Votering (2)".
- Filtret *Märkning* ligger i filterraden ovanför listan och speglas i URL:en (`markning=`). Det har samma etikett, kontroll och höjd som de andra filtren i raden. I Sök står hjälptexten "Välj en märkning och lämna sökrutan tom för att se alla." under filterraden så länge sökrutan är tom.

### Tidningsartiklar

Tidningsartiklarna (#273) kopplas för hand av redaktionen och följer granskningsflödet. De är inte en märkning ur protokollet och visas inte som en sådan (`Tidningsartikelchip.vue`).

- **Chippet** har en tidningsikon i linjestil (12 px), som är dold för skärmläsare, och texten "1 tidningsartikel" eller "3 tidningsartiklar". Det har samma storlek som märkningarnas chips (11 px text, hörnradie 4 px, minst 24 px högt). Kantlinjen och texten står i `--accent` och chippet har ingen fyllnad, så att det inte förväxlas med de fyllda märkningarna eller konturchipsen i `--line-strong`. Accenten har minst 4,9:1 mot ytorna i båda lägena. Vid hover blir texten understruken, och fokus har den vanliga fokusringen.
- **Antalet** är sammanträdets publicerade artiklar, både de som gäller hela sammanträdet och de som gäller en paragraf. En artikel räknas en gång per adress, även om den är kopplad på flera ställen.
- **I sammanträdeslistan** på `/politik` står chippet i kolumnen Sammanställning efter märkningarna, också när protokollet inte kunde tolkas. Det länkar till avsnittet Tidningsartiklar på sammanträdet (`#tidningsartiklar`).
- **På sammanträdet** visar avsnittet Tidningsartiklar alla artiklar, en per adress, så att listan stämmer med chippet. En artikel som gäller en paragraf har raden "Om § 121 Budget 2027" med en länk till behandlingen. Varje behandling i listan har ett eget chip med sitt antal, som länkar till behandlingens avsnitt Tidningsartiklar.
- **Filtret.** Märkningsfiltret på `/politik` och på sammanträdet har valet *Har tidningsartiklar* med antalet, i en egen grupp *Tillagt av redaktionen* under märkningarna. Det speglas i URL:en som de andra (`markning=tidningsartiklar`), och visas bara när något har artiklar.

### I korthet

Rutan *I korthet* (#293, `IKorthet.vue`) står på sammanträdets sida mellan sammanställningen och Behandlingar, för alla organ, men bara när protokollet är tolkat. Den listar paragraferna med märkningen Oenighet, Återremitterad eller Bordlagd. Urvalet och raderna räknas i backend (`protokollsammanstallning.py`).

- Under rubriken står "Ärenden med oenighet, återremiss eller bordläggning." Ordet "viktigaste" används inte, eftersom plattformen inte värderar.
- En rad per paragraf i protokollets ordning, högst 8. Paragrafnumret och rubriken är en länk till paragrafen, minst 24 px hög. Ingen beslutstext.
- Under länken står märkningarnas detaljer som chips som bara är text (20 px), utan partifärg: "Votering 8–5" följt av "Bifölls: …" när ordförandens konstaterande anger förslaget, "Reservation: MP, V", "Yrkanden från: S, SD" när yrkandena går isär, "Återremitterad" och "Bordlagd". Partierna står som förkortningar i alfabetisk ordning. "Oenighet" står som eget chip bara när inget annat chip visar oenigheten.
- Färgerna är märkningarnas (#319): Votering, Reservation och Oenighet har sin fyllning, och "Yrkanden från" har Oenighetens, eftersom det är oenigheten chipet visar. Återremitterad och Bordlagd är konturchips.
- Har protokollet fler än 8 visas knappen "Visa alla N", minst 24 px hög. Den filtrerar Behandlingar till samma urval (`visa=i_korthet` i URL:en) och rullar dit.
- Utan någon sådan paragraf står "Protokollet visar ingen oenighet, återremiss eller bordläggning." Rutan påstår aldrig att besluten var eniga, eftersom det inte finns någon märkning "Enig". Sammanställningens rad Oenighet säger på samma sätt "Protokollet visar ingen oenighet".

## Ärendets väg på paragrafsidan

Ärende-rutan på paragrafsidan (#294) visar ärendets behandlingar som en kort tidslinje: en lodrät linje i `--line` med en punkt per behandling, som på ärendesidan. Stegen, utfallen och avkortningen kommer från backend (`arenden.arendets_vag`) med samma regler och samma kopplingar (automatiska och bekräftade) som ärendesidan.

- **Varje steg** är en länk till paragrafen, "Kommunstyrelsen, 24 feb 2026 § 31", följd av utfallet i `--ink-secondary`: "Förslag till kommunfullmäktige", "Återremitterad", "Bordlagd" eller "Beslut". Punkten är tom (`--surface` med kant i `--accent`).
- **Den här behandlingen** har en fylld punkt i `--accent`, länken i 600 med `aria-current="page"` och texten "Den här behandlingen" i 12 px `--ink-muted`, så att färgen inte bär markeringen ensam.
- **Långa ärenden.** Högst 6 behandlingar visas alla. Fler än så visar den första, de två före och de två efter den aktuella och den sista. Luckorna blir "… N behandlingar till", som länkar till ärendesidan.
- **Under tidslinjen** står "Slutligt beslut: Kommunfullmäktige 23 mars 2026 § 38" med länk, eller "Inget slutligt beslut i protokollen än", och sist länken "Ärendets väg ›".
- **Bevaka ärendet** (#307): för den som är inloggad står knappen *Bevaka ärendet* (*Sluta bevaka* när ärendet bevakas) under länken, samma knapp (`Bevakaknapp.vue`) som på ärendesidan. Beskedet efter ett klick länkar till *Mitt konto*. Ett ärende utan diarienummer får texten "Ärendet har inget diarienummer och kan inte bevakas".
- Ett ärende med en enda behandling har ingen tidslinje, bara "Ingen annan behandling är kopplad till ärendet än."
- Länkarna i tidslinjen är minst 24 px höga (#264).

## Sammanträdessidan före protokollet

Ett planerat sammanträde med en läst kallelse har sidan `/politik/sammantraden/:id` (#314, `KommandeSammantrade.vue`). När protokollet kommer är det samma sida, och den visar behandlingarna.

- **Överst** står organet (H1), datum, tid och plats, markeringen "Kommande sammanträde, enligt kallelsen" (prickad kantlinje som de andra säkerhetsmarkeringarna) och länken till kallelsen på sidan 1 med filstorlek och sidantal, "Handlingarna: … (PDF, 54 MB, 312 sidor)". Sedan tre nyckeltal: punkter i kallelsen, med underlag och ärenden med tidigare behandlingar. *Med underlag* visas inte när föredragningslistan bara delvis är läst.
- **En rad per punkt** med den preliminära paragrafen och rubriken, diarienumret i `--ink-muted`, "Underlag s. 142–159 (PDF, 54 MB)" och länken *Ärendet*. Under raden en ruta i `--page`, *Tidigare behandlingar*, med "Kommunstyrelsen 2026-12-01 § 180: …" som länk till paragrafen, utfallet inom parentes och behandlingens märkningar som chips (#319, Märkningar). En punkt utan sida har bara rubriken.
- **Förslaget till beslut** (#319) står under raden med rubriken *Förslag till beslut* (13 px, fet) och visas som besluten (`AttSatser.vue`, #296): inledningen ("Kommunstyrelsen föreslår kommunfullmäktige besluta") över en punktlista från två att-satser, annars löptext. En uppställning efter en att-sats (ledamöter och ersättare) står kvar i satsen med sina radbrytningar (`white-space: pre-line`). Högst 80 tecken bred. Förslaget visas inte när det inte kunde läsas eller när föredragningslistan bara delvis är läst.
- **Underlaget** är en länk till kommunens PDF på punktens sida (`#page=N`). Plattformen sparar ingen kopia, och ingenting laddas förrän läsaren klickar. Sidorna står i texten, eftersom `#page=` inte öppnar rätt sida i alla mobiler. Finns kallelsen inte längre hos kommunen står "Kallelsen finns inte längre på kommunens webbplats (senast sedd ÅÅÅÅ-MM-DD)", och sidorna visas utan länkar.
- **Efter protokollet** får en behandling som paras ihop med en punkt länken "Underlag ur kallelsen, s. 13–18 (PDF, 17 MB)".
- Länkarna är minst 24 px höga (#264).

## Yrkanden och att-satser

Yrkandena (#284) visas på paragrafsidan under rubriken Yrkanden, ett block per yrkande i den ordning de står i protokollet. Blocken skiljs åt med en linje i `--line`.

- **Inledningen** står först som löptext, till exempel "Jonas Bergström (S) yrkar". Ett yrkande utan att-satser har bara inledningen, som då är hela texten.
- **Att-satserna** står som en punktlista (`ul`) under inledningen, en punkt per att-sats, med texten som i protokollet. Också ett avslutande "samt" står kvar. Punkten i protokollets lista (•, – eller *) visas inte, eftersom listan har egna punkter. Ett "att" mitt i en mening ("lägga till att-satsen att under 2027 …") är löptext och ingen punkt i listan.
- **Personerna** står under, i 13 px `--ink-muted`, med länk till ledamotens sida och partiets förkortning som text, som i dag. Inga partifärger.
- Beslutet och förslaget till beslut visas med en rad per att-sats (`white-space: pre-line`) på paragrafsidan, sammanträdet och ärendet, och propositionsordningen som löptext. De ändras inte.
- Sammanträdet och ärendet visar inte yrkandena, bara beslutet. Där läsaren ser ett yrkande ser det likadant ut.

### Skäl för återremiss

Skälen för en återremiss (#347) står i beslutets kort på paragrafsidan, direkt under beslutet, eftersom de förklarar det. De är inte en del av beslutet: en linje i `--line` skiljer dem åt, och de har underrubriken *Skäl för återremiss* (H3). Texten står som i protokollet, en rad per stycke eller numrerad punkt (`white-space: pre-line`), högst 80 tecken bred. Under texten står "Lämnat av Knapp Britta Thyr (MP)" i 13 px `--ink-muted`, med personerna som under ett yrkande. Anger protokollet ingen person utelämnas raden. Flera skäl står efter varandra. Sammanträdet och ärendet visar bara beslutet.

### Koppla till ett annat ärende

Rutan visas bara för redaktörer, längst ner på paragrafsidan före *Rätta en uppgift* (#347, `Kopplingsformular.vue`). Överst en sökning på rubrik, organ och datum, sedan högst 20 träffar som radioknappar i en `fieldset` med paragraf, rubrik, organ, datum och diarienummer, och sist motiveringen och primärknappen *Koppla ihop*. Antalet träffar läses upp (`role="status"`), och fel står med `role="alert"`. Efter kopplingen flyttas fokus till beskedet, som länkar till kopplingen under Redaktion › Kopplingar, och ärendets väg högre upp på sidan uppdateras.

### Revision

Sidan Revision (`/politik/revision`, #337) listar revisionens granskningar med kolumnerna Granskning, Typ, Publicerad och Svar i protokollen, och filter på år, organ, typ och uppföljning som speglas i URL:en. Det senaste året visas först. Finns det publicerade analyser i urvalet står också kolumnen Uppföljning och antalet rekommendationer, utan rangordning av nämnderna.

- **Ett svar** är organets förkortning med organfärgen som kantlinje (`Organetikett.vue`), datum och paragraf med länk till behandlingen. Bara kopplingar som en redaktör har bekräftat visas.
- **Saknat svar** är en neutral etikett med streckad kantlinje i `--line-strong` (`Saknatsvar.vue`): "Inget svar hittat i protokollen". Har redaktionen ett möjligt svar att ta ställning till står "Ett möjligt svar granskas av redaktionen", och för ett organ vars protokoll inte läses "Kommunkollen läser inte organets protokoll". Raden "Ett svar kan finnas utan att det syns i ett protokoll som Kommunkollen har läst" står alltid under.
- **Inga statusfärger.** Varken ett saknat svar, ett svar efter sista svarsdag eller en uppföljningsstatus färgas rött, gult eller grönt, och plattformen värderar det inte i text.
- **Granskningens sida** har korten *Om granskningen*, *Revisionens bedömning*, *Nämndernas svar* och *N rekommendationer*. Nämndernas svar har en rad per granskat organ, och beslutet återges ordagrant.
- **Citat ur rapporten** (`Revisionsbedomning.vue`, `Rekommendationer.vue`) står med citattecken och en kantlinje i `--line-strong`, följda av "Ordagrant ur rapporten, s. N" med länk till sidan. Plattformens egen sammanfattning står för sig med streckad kantlinje och etiketten *Analys*.
- **Rekommendationerna** grupperas under rapportens ord om vem de är riktade till. Citatet står till vänster, och till höger en rad per organ med organetiketten och uppföljningsstatusen. Svar och åtgärder fälls ut under organet, med citat, datum och källa.
- **Uppföljningsstatus** (`Uppfoljningsstatus.vue`) är en etikett med fyllning i `--accent-wash` och kantlinje i `--accent`, lika för alla statusar. *Ingen uppgift* har streckad kantlinje i `--line-strong` och ingen fyllning.
- **På en smal skärm** blir varje rad ett block. Tabellhuvudet döljs men finns kvar för skärmläsare.

### Tabeller i beslut och förslag till beslut

En tabell i ett beslut eller förslag till beslut (#321), till exempel ersättarnas tjänstgöringsordning, visas som en tabell där den står i texten (`Beslutstabell.vue`), på paragrafsidan, sammanträdet, ärendet och sammanträdessidan före protokollet.

- **En riktig `table`.** Den första raden är rubriker (`th scope="col"`, 13 px fet i `--ink-secondary`), och den första kolumnen blir inte radrubriker. Cellerna är 13 px med hårlinjer i `--line` mellan raderna, som andra tabeller. Streck och tomma celler visas som i dokumentet. Inga partifärger, partierna står som förkortningar.
- **På en smal skärm** rullar tabellen i sidled i en ram som går att fokusera med tangentbordet (`tabindex="0"`, `role="region"`) och har en etikett för skärmläsare, "Tabell i beslutet § 186" eller "Tabell i förslaget § 210". Texten krymper inte, och sidan rullar inte i sidled.
- **En tabell som inte kunde läsas ut** visas aldrig gissad. Raderna står som löptext, och under texten står rutan "Tabellen kunde inte läsas ut ur dokumentet. Se tabellen i protokollet, s. 30" (eller i kallelsen) med ikonen ! och streckad kantlinje i `--line-strong` (`OlastTabell.vue`). Länken går till kommunens PDF på sidan (`#page=N`), och sidan står i texten. Finns dokumentet inte kvar står sidan utan länk. Rutan visas på paragrafsidan, sammanträdet och sammanträdessidan före protokollet, men inte när redaktionen har rättat beslutet.

## Begreppsförklaringar

Svåra ord i ekonomi, politik och planering förklaras på klarspråk utan att läsaren lämnar sidan (#236).

- Förklaringarna står i `frontend/src/begrepp.ts`. Varje begrepp har en förklaring på en eller två meningar, en källa (till exempel SKR, Kolada, kommunallagen eller plan- och bygglagen) och de ordformer som märks i text. De granskas i PR:en, och det finns inget redaktionsflöde för dem.
- Text med begrepp skrivs med `BegreppText`. Bara hela ord märks, och bara **första förekomsten i en vy**. Den får en prickad understrykning i textens egen färg, och markören blir ett frågetecken.
- Förklaringen är en tooltip på `--surface-raised` med hårlinjekant och svag skugga, 13 px text och källan i 12 px `--ink-muted` under. Den visas vid hover, vid tangentbordsfokus och vid tryck på mobil, och stängs med Esc, när fokus lämnar ordet och vid tryck utanför. Pekaren kan flyttas in över förklaringen utan att den stängs (WCAG 1.4.13).
- Utanför en länk är ordet en knapp med `aria-describedby` till förklaringen. I en länk, som stat-kortens rubriker, kan ordet inte vara en egen knapp: förklaringen beskriver då länken och visas när länken får fokus, och första trycket på en pekskärm visar förklaringen i stället för att följa länken.
- Förklaringen innehåller inga länkar. Sidan `/begrepp`, med en länk från sidfoten, listar alla begrepp i bokstavsordning med källa, och varje begrepp har ett ankare (`/begrepp#soliditet`).
- Ett ord med flera betydelser märks inte automatiskt. *Granskning* är revisionens granskning i GLOSSARY.md, så planens granskning märks bara som *granskningsskede* eller *granskningstid*.

## Sökförslag

Sökrutan i sidhuvudet och rutan på sidan Sök föreslår sidor medan man skriver (#246, `Sokfalt.vue`).

- Förslagen är genvägar till ledamöter, organ, styrande dokument och ärenden, högst 8, grupperade i den ordningen under rubriker i 12 px `--ink-muted`. Sista raden är *Sök på ”x” i allt*, i `--accent`, som kör den vanliga sökningen.
- Listan är ett flytande lager på `--surface-raised` med hårlinjekant och svag skugga, 13 px text. Den matchade delen står i fetstil. Ett ärende har diarienummer och datum i 12 px `--ink-muted` under rubriken.
- Det markerade förslaget får `--accent-wash` och en kantlinje i `--accent` till vänster. I sidhuvudet använder listan ytans färger (`--ink-yta`, `--accent-yta`), inte sidhuvudets vita.
- WAI-ARIA combobox: pil upp och pil ned flyttar, Enter öppnar det markerade förslaget (utan markering söker den), Esc stänger. Antalet förslag meddelas i en live-region.

## Nytt sedan senast

Den som är inloggad ser det som är nytt sedan förra gången via en notisikon i sidhuvudet (#239, #258, `Notisikon.vue`) och på sidan Nytt sedan senast (`/nytt`, `NyttView.vue`). Inget läggs på befintliga sidor.

- **Notisikonen** är en klocka i linjestil (18 px, streck 1,75) i en knapp med samma form som temaknappen, mellan statusraden och temaknappen. Antalet nya saker står i en liten vit etikett med `--sidhuvud` som text uppe till höger, "99+" över 99. Utan nytt syns ikonen utan siffra. `aria-label` säger antalet: "Nytt sedan senast: 12 nya" eller "Nytt sedan senast: inget nytt". Utloggade ser ingen ikon.
- **Panelen** är ett flytande lager med ytans färger, som statuspanelen, och bara en av sidhuvudets paneler är öppen åt gången. Den har rubriken *Nytt sedan senast* (H2), tiden den räknar från i 12 px `--ink-muted` och grupperna med rubrik (13 px, 600), antalet i en liten etikett på `--accent-wash` och de 3 senaste posterna. Längst ner står länken *Visa allt nytt* och knappen *Rensa alla*. Utan nytt står "Inget nytt sedan …". Panelen stängs med Esc (fokus tillbaka till ikonen), vid klick utanför och när man byter sida.
- **Sidan** har rubriken *Nytt sedan senast* (H1) och *Rensa alla* till höger om tiden. Varje grupp är en sektion med H2 och de 10 senaste posterna. Finns fler står knappen *Visa alla N* under, som fäller ut resten (`aria-expanded`). Sidan finns inte i navigeringen. Utloggade får veta att den kräver inloggning.
- Grupperna står i ordningen sammanträden med nytt protokoll, kallelser, beslut, voteringar, nyheter från kommunen, publicerat av redaktionen och, för redaktör och utgivare, nya förslag som väntar i redaktionen och nya lagvarningar.
- En post är organets namn och datumet i dämpad text och en länk: till sidan på plattformen, eller till kommunens dokument för en kallelse och till kommunens sida för en nyhet. Inga organ- eller partifärger.
- **Notisinställningar** (#308): på sidan *Mitt konto* står rutan *Notisikonen* med en kryssruta per grupp under rubriken *Räknas som nytt*: protokoll och beslut i nämnderna du följer, voteringar, kallelser, bevakade ärenden, nyheter från kommunen och redaktionens publicerade uppgifter, och för redaktör och utgivare förslag som väntar och lagvarningar. Allt är ikryssat som standard. En avstängd grupp räknas inte i notisikonens antal och syns inte i panelen. På sidan står de avstängda grupperna sist, under en hopfälld rad (H2 med en knapp, ▸/▾ och `aria-expanded`): *Dolt enligt dina inställningar (N)*, där N är antalet poster. Utfälld visar den en rad med länk till *Mitt konto* och grupperna med H3. Notiser till enheten är en egen ruta, se *Notiser till enheten*.
- Bara *Rensa alla* nollställer, också det som är dolt. Efteråt försvinner siffran och fokus går till notisikonen. Att öppna panelen eller sidan rensar ingenting.
- Antalet hämtas när sidan laddas, vid inloggning och när panelen öppnas. Det uppdateras inte i bakgrunden.

## Kalendern

Kalendern (`/politik/kalender`, `KalenderView.vue`, #68, #269) visar när organen sammanträder. Sidan Sammanträden visar vad som beslutades, och varje sammanträde i kalendern med protokoll länkar dit.

- **Fyra vyer:** Månad, Vecka, Dag och Lista, i en knappgrupp (`aria-pressed`) under toppraden. Månad är standard på dator och Lista under 640 px. Listan är bäst på mobil och för skärmläsare.
- **Toppraden** har `‹ Idag ›`, periodens rubrik (H2, `aria-live`) och knapparna *‹ Föregående sammanträde* och *Nästa sammanträde ›*. Rubriken är "December 2026", "Vecka 50 · 7–13 december 2026" eller "Onsdag 9 december 2026", med veckonummer enligt ISO 8601. Pilarna stegar en period och stannar vid det första och det sista sammanträdet. Hoppknapparna går till närmaste sammanträde före och efter perioden som visas, med hänsyn till organfiltret, och har sammanträdet i `title`. Under raden står vyväljaren, organfiltret och knappen *Prenumerera* (`aria-expanded`), som fäller ut prenumerationen. Valnämnden publicerar ingen sammanträdesplan och har ingen egen prenumeration, och rutan säger det (#355). Knappen visas alltid, eftersom flödena är öppna även när läsningen kräver inloggning (#291). Lista har ingen topprad, bara flikarna.
- **Teckenförklaringen** står över rutnätet i Månad, Vecka och Dag: en knapp per organ med förkortning, namn och organfärg. Ett klick filtrerar, ett nytt klick tar bort filtret.
- **Månad** är en månad i full bredd och alltid 6 veckorader med fast radhöjd, så att den är lika hög varje månad. Dagar från grannmånaderna har `--page` som bakgrund och dagnumret i `--ink-muted`. Dagens datum har en fylld rund markering i `--accent` och `aria-current="date"`. Dagnumret är en knapp som öppnar dagvyn.
- **Chippet** är "13:00 KF": starttid och förkortning i 12 px `--ink`, neutral bakgrund (`--page`, `--surface` på grå dagar) och en kantlinje på 3 px i organets färg till vänster. En helfärgad bakgrund används inte, eftersom vit text inte klarar 4,5:1 mot alla organfärger. Organets namn, datum, tid och status står i `title` och i text för skärmläsare. Inställda sammanträden är överstrukna i `--ink-muted`. En liten dokumentikon visar att protokollet är publicerat. Högst tre chips per dag, sedan "+N till" i accentblått, som öppnar dagvyn. Chippen, dagnumret och "+N till" är minst 24 px höga, och dagrutan är därför 136 px hög (#264).
- **Vecka och Dag** har ett tidsrutnät kl. 07–21 med 44 px per timme. Ett block går från start- till sluttid med samma neutrala bakgrund och kantlinje som chippet. Sammanträden som krockar delar bredden bredvid varandra. En ungefärlig sluttid ger ett streckat slut (2 px, `--ink-muted`), och saknas sluttiden får blocket 3 timmar och samma streckade slut. Sammanträden utan starttid står i en rad *Utan tid* överst. Dagens kolumn har `--accent-wash`. I Vecka är dagens rubrik en knapp som öppnar dagvyn. Dag har samma rutnät i en kolumn och detaljkort bredvid (under på mobil).
- **Detaljpanelen** öppnas av ett klick på ett chip eller block: en popover på 340 px bredvid sammanträdet på dator och ett blad nerifrån på mobil, med `--surface-raised` och svag skugga. Den visar organ, status, datum, tid, plats, kallelse, handlingar, webbsändning, länken *Sammanträdets sida med protokollet* (före protokollet *Sammanträdets sida med kallelsens ärenden*, när kallelsen är läst, #314) och *Lägg till i kalendern (.ics)*. Panelen är en dialog: fokus flyttas in, stannar i panelen och går tillbaka till chippet när den stängs med Esc, stängknappen eller ett klick utanför.
- **Lista** har flikarna *Kommande* och *Tidigare* (WAI-ARIA Tabs, piltangenterna byter flik). Tidigare står med de senaste först och visas 20 i taget med knappen *Visa 20 till*. Sammanträdena grupperas per månad.
- **Mobil** (under 640 px): månaden har en färgad prick per sammanträde i stället för chips (ofylld ring för inställda), och hela dagen är en knapp. Ett tryck visar dagens sammanträden som kort under rutnätet.
- **URL:en** är `?vy=manad|vecka|dag|lista&datum=ÅÅÅÅ-MM-DD&organ=…&flik=kommande|tidigare&sammantrade=id`. Utan datum visas dagens datum, eller sammanträdets datum när `sammantrade` är angivet. Gamla adresser med `vy=manad&manad=ÅÅÅÅ-MM` skrivs om till `datum=ÅÅÅÅ-MM-01`.

## Översikt

Startsidan (`/`, `OversiktView.vue`) är en översikt över hela plattformen, inte bara ekonomin (#263).

- **Ordningen** är rutan om appen (#375, bara på mobil, se *Kommunkollen som app*), bilden ur platsvarumärket, rubriken och ingressen, raden *Visar* (#307, bara när den inloggade följer några organ), *Kommande sammanträden* (#307), *Nyheter från kommunen* (#276), *Hitta i Kommunkollen*, *Nyckeltal* och *Datainsamling*.
- **Raden Visar** (`Urvalsrad.vue`) står också överst i Nytt sedan senast, i kalendern och i notispanelen: "Visar: Kommunstyrelsen, Skolnämnden · Visa allt · Ändra på Mitt konto". Organen står med namn i appens ordning. *Visa allt* är en knapp som ser ut som en länk och gäller bara för stunden, tills sidan laddas om. Den byts då mot "Visar: alla organ · Visa bara …". Raden har `--surface`, hårlinjekant och en vänsterkant i `--accent`, och klickytorna är minst 24 px höga.
- **Kommande sammanträden** är en ruta med de högst fem närmaste sammanträdena ur kalendern, utan borttagna, och länken *Hela kalendern*. Varje rad har organets namn med organfärgen som vänsterkant, datumet som länk till sammanträdet i kalenderns lista och tiden (13 px, `--ink-secondary`), eller *Inställt*. Följer den inloggade några organ visas bara deras sammanträden.
- **Länkarna till ärenden och handlingar** (#331) står till höger på raden på dator och på en egen rad under datumet på mobil (högst 640 px).
  - **Huvudlänken** går till sammanträdets sida (*Sammanträdessidan före protokollet*) och visas när sidan finns, alltså när föredragningslistan är läst. Den heter *Ärenden och handlingar*, eller *Ärendena* när bara en kungörelse är läst.
  - **Kommunens dokument** är en sekundär länk efter den, *Hela dokumentet (PDF, 53 MB)* (13 px), eller *Hela dokumentet (PDF)* när storleken inte är känd. Handlingar är dokument av typen `handlingar`, ett per länk, och annars nämndernas `kallelse`. En kungörelse är inte handlingar och får ingen länk.
  - **Inget att visa:** har inget kommit står ingenting, och ett inställt sammanträde får inga länkar.
  - **Namnen** i skärmläsare har organ och datum, "Ärenden och handlingar, Kommunfullmäktige 14 december 2026". Har organet flera sammanträden samma dag tillkommer klockslaget, och vid flera dokument dokumentets titel. Klickytorna är minst 24 px höga.
- **Ingressen** beskriver plattformen: "Insyn i hur kommunpolitiken i Härnösand bedrivs: sammanträden, beslut, budget och ekonomi, hämtat ur kommunens egna och offentliga källor."
- **Hitta i Kommunkollen** är en `nav` med rubriken som H2 och en lista med åtta kort i den här ordningen: Sammanträden, Kommande ärenden, Kalender, Ledamöter, Budgetförslag, Styrande dokument, Ekonomi och Kommunen i jämförelse. Sök ingår inte, eftersom sökrutan står i sidhuvudet. Detaljplaner, Sammansättning, Revision, Statistik, Topplistor, Voteringar och Avvikelser nås via menyn.
- **Korten** har namnet i `--accent` (600) följt av ›, och en rad text (13 px, `--ink-secondary`) under. Inga ikoner, inga färger utöver accenten och inga siffror. Hela kortet är länken och klickytan, minst 44 px hög. Vid hovring får kortet kanten `--accent` och bakgrunden `--accent-wash`.
- **Rutnätet** är 4 × 2 på dator, två kolumner under 1200 px och en kolumn under 600 px.
- **Nyckeltalen** har en egen ingress: "Senaste värdet för de viktigaste nyckeltalen och förändringen mot året före, i löpande priser." Under korten står länken *Se hur pengarna fördelas i Ekonomiska flöden*.
- **Datainsamling** är en panel med länken *Status per datakälla*. Det finns ingen separat genvägsrad: Ekonomi är ett kort i katalogen, Ekonomiska flöden en länk under nyckeltalen och Datakällor länken i panelen.

## Den öppna startsidan

Den som inte är inloggad möter den öppna startsidan (`OppenStartsida.vue`) när läsningen kräver inloggning (#367), också på en länk till en stängd sida.

- **Ramen** (`OppenRam.vue`) är gemensam med Om, Integritet och Tillgänglighet före inloggningen: det blå sidhuvudet med namnet, *Logga in* (inte på startsidan) och temaknappen, innehållet i högst 1120 px, och sidfoten med avsändartexten och länkarna till de tre sidorna. Den har ingen meny, sökruta eller statusrad, eftersom de leder till stängda sidor.
- **Ordningen** är bilden ur platsvarumärket, rubriken och ingressen, rutan *Logga in för att läsa*, *Det här kan du göra* och tre kort: *Vem står bakom?*, *Varför behöver jag logga in?* och *Vad sparas om mig?* Rutan står till höger på dator, och under 900 px direkt efter ingressen.
- **Inga uppgifter ur protokollen** visas, varken på sidan eller i dokumentets titel. På en länk till en stängd sida säger rutan att läsaren kommer dit efter inloggningen.

## Kommunkollen som app

Kommunkollen går att lägga på mobilens hemskärm (#375).

- **Ikonen** är en lupp över raderna i ett protokoll: vit lupp och rader i ljusblått (`#6cb6ea`) på sidhuvudets djupblå. Beställaren valde den 2026-12-27. Den är Kommunkollens egen och har varken kommunens märke, platsvarumärket eller något partis form eller färg. Motivet ligger inom Androids säkra yta, så att det syns helt också i en rund ikon. Bilderna görs med `frontend/scripts/appikon.mjs`. Under ikonen står *Kommunkollen*.
- **Rutan** (`Apprutan.vue`) står överst på Översikten med rubriken *Kommunkollen som app* (H2, 15 px), en mening och länken *Så gör du*, som leder till avsnittet på Mitt konto. Den har `--surface`, hårlinjekant och en vänsterkant i `--accent`, som raden *Visar*. Länken och stängknappen är minst 44 px höga och breda. Rutan visas bara på en pekskärm som är högst 900 px bred, bara för inloggade och aldrig i den installerade appen. Stängs den kommer den inte tillbaka på enheten, och fokus flyttas till innehållet.
- **Instruktionen** (`Appinstruktion.vue`) är ett kort på Mitt konto som alltid visas, med stegen för iPhone och Android som numrerade listor, i två kolumner på dator och en på mobil. Knappen *Installera appen* (fylld med `--accent`, 44 px) visas bara när webbläsaren har en egen installationsfråga. I appen står också "Du använder appen nu."
- **Utan internet** visar appen en fristående sida (`utan-internet.html`) i samma form som beskedet om för många inloggningsförsök, med knappen *Försök igen*.
- **Telefonens statusrad** har sidhuvudets blå (`theme-color`), och startbilden har samma blå bakom ikonen.

## Notiser till enheten

Kortet *Notiser till enheten* (#376, `Enhetsnotiser.vue`) står på Mitt konto mellan *Notisikonen* och *Kommunkollen som app*. Det visas inte när funktionen är avstängd på servern.

- **Sorterna** (#377) väljs med kryssrutor: *Påminnelse dagen före*, *Nya kallelser* och *Bevakade ärenden*, var och en med en förklarande rad i `--ink-secondary`, och knappen *Spara valen*. De gäller alla enheter och är skilda från rutan *Notisikonen*. Bara påminnelsen är vald från början.
- **Avstängt:** en mening om samtycket med länk till integritetspolicyn, och knappen *Slå på notiser på den här enheten* (fylld med `--accent`, 44 px). Webbläsarens fråga ställs först när läsaren trycker på knappen, aldrig när sidan öppnas.
- **I stället för knappen** står en mening med en länk när något saknas: den som varken följer något organ eller bevakar något ärende får först göra det, och på iPhone utanför appen leder länken till stegen under *Kommunkollen som app*. En webbläsare utan stöd får veta det.
- **Påslaget:** "Notiserna är på på den här enheten." i fetstil och knappen *Stäng av på den här enheten*.
- **Längst ner**, under en hårlinje, står hur många enheter som har notiser, med knappen *Stäng av på alla enheter* när det finns någon. Alla knappar är minst 44 px höga.
- **Besked** står i texten med `role="status"` och fel med `role="alert"`. När knappen byts ut går fokus till rubriken.
- **Notisen** har rubriken *Påminnelse om sammanträde* (eller *sammanträden*) och texten "I morgon: Skolnämnden kl. 13.00, Socialnämnden kl. 13.15", i tidsordning. Saknas starttid står bara organet. Ett tryck öppnar sammanträdet, eller dagen i kalendern när det är flera.
- **Notiserna kl. 08.00:** *Ny kallelse* med "Skolnämnden 15 december", *Nytt i ett ärende du bevakar* utan rubrik eller diarienummer, och *Ändrat sammanträde* med till exempel "Skolnämnden: sammanträdet i dag är inställt." Rättelsen säger bara vad som har ändrats, aldrig varför.
- **Alla notiser** har Kommunkollens ikon och inga partier, färger eller värderande ord.

## Nyhetslistan

Nyheter från kommunen (#238, #271) visas med samma komponent på sidan `/politik/nyheter` och på översikten (`Nyhetslista.vue`).

- **Datumblocket** står till vänster om varje nyhet och ger listan en jämn vänsterkant: dagen (18 px, 600) över den förkortade månaden ("dec", 12 px `--ink-secondary`), i en ruta på 44 × 48 px med `--page` som bakgrund, hårlinjekant och `--radius`. Det är ett `<time datetime>`. Dagen och månaden är dolda för skärmläsare, som i stället läser hela datumet, "3 december 2026".
- **Rubriken** (15 px) är alltid länken till nyheten hos kommunen och öppnas i ny flik.
- **Uppdaterad** står bredvid rubriken när kommunen har ändrat nyheten efter publiceringen (`andrad`). Det är ett konturchip som märkningarna (11 px, `--line-strong`, texten i `--ink`), med ändringsdatumet i `title` och i text för skärmläsare.
- **Beskrivningen** står i `--ink-secondary` och avkortas efter 280 tecken, vid ett ordslut och med "…". Hela texten sparas. Bara när texten är avkortad står länken *Läs mer på harnosand.se* (13 px, ny flik) under, med nyhetens rubrik som dold text för skärmläsare.
- **Nyhetssidan** har antalet totalt som rubrik (H2), en rubrik per månad (H3, "December 2026", 14 px `--ink-secondary`) och nyheternas rubriker som H4. Den visar de 20 senaste, och knappen *Visa 20 till* visar fler, som Tidigare i kalendern. Källraden står sist.
- **Översikten** har de fem senaste, utan månadsrubriker, med nyheternas rubriker som H3 och gränsen 140 tecken. Gränsen är en parameter till komponenten.
- **Inga bilder.** Bilderna i kommunens nyheter tillhör kommunen, fotografer eller bildbyråer och visas inte. Att länka till dem vore dessutom en extern resurs.

## Ton i text

- Saklig och beskrivande. Skriv vad datan visar, inte vad läsaren ska tycka.
- Använd begreppen i [GLOSSARY.md](../GLOSSARY.md), till exempel "kostnadshändelse", inte "slöseri".
- Inga värdeladdade ord som "skandal", "misslyckande" eller "slöseri" i gränssnittstext.
- Partier omnämns alltid i samma form och ordning, alfabetiskt efter förkortning om ingen annan ordning är motiverad.

## Logotyp

Överst i navigeringen står platsvarumärkets primära logotyp "Härnösand Höga Kusten" (blå i ljust läge, vit i mörkt) och under den ordmärket **Kommunkollen** i Inter 600 i `--ink`. Längst ned i navigeringen står den runda sekundära logotypen och texten "Oberoende granskning. Inte en kanal för Härnösands kommun."

## Platsvarumärket

Härnösands platsvarumärke (grafisk profil, logotyper, ikoner, mönster och bilder) är fritt att använda för samprofilering. Plattformen använder:

- den primära logotypen (blå och vit) och den runda sekundära logotypen (blå), beskurna och nedskalade, i `frontend/public/platsvarumarke/`,
- ikonerna stjärnan och vågen (linjevarianten), nedskalade på samma ställe, i högtidstemana (se *Högtidsteman*),
- den blå #0070B3 som accent (se *Gränssnitt*), och den blå, ljusrosa #FCE8EC och ljusgröna #E6F1E0 i högtidssymbolerna (se *Högtidsteman*). Ljusrosa och ljusgrönt används inte längre i ramen (#260),
- bilden "Kväll i Härnösand" (upplysta hus och en bro som speglas i isen en vinterkväll) som sidhuvud på Översikt, med texten "Foto: Härnösands platsvarumärke".

Platsvarumärkets egna regler gäller: logotyperna används som de är och görs aldrig om. Det enda undantaget är tomteluvan på H i *Härnösand*, i logotypen överst i navigeringen 1–24 december (#332, se *Högtidsteman*). Luvan är ett eget lager ovanpå bilden, och filerna ändras inte. Undantaget gäller inte den runda logotypen, delningsbilden eller någon annan plats. Originalfilerna ligger i `platsvarumarke/` i projektmappen och checkas inte in, eftersom bilderna är stora.

## Högtidsteman

På några svenska högtidsdagar och på Härnösands dag får ramen ett diskret tema (#70). Det är ett begränsat undantag från *Data före dekor*.

**Vad ett tema får ändra.** Bara ramen:

- en liten symbol vid ordmärket i navigeringen, högst 24 px och dold för skärmläsare (adventsljusstaken är 40 × 32 px),
- en kort rad på en egen tunn rad under sidhuvudet (se *Sidhuvudet*),
- i december en tomteluva på logotypen (se *Advent och jul* nedan).

Diagram, datafärger, partifärger, statusfärger, `--accent`, navigeringens bakgrund och säkerhetsmarkeringar ändras aldrig. Inget rör sig: temana har inga animationer eller övergångar.

**Färger.** Bara platsvarumärkets blå, ljusrosa, ljusgröna och vita. Inga röda, gula eller gröna fyllytor, eftersom de ligger nära partifärgerna. Undantagen är två: Sverigeflaggan på nationaldagen, som är en officiell flaggdag och visas som en liten symbol, och korall och guldgult ur platsvarumärkets palett i tomteluvan, adventsljusstaken och paketen (#332). De färgerna används ingen annanstans.

| Token | Ljust | Mörkt | Användning |
|---|---|---|---|
| `--hogtid-linje` | `#0070b3` | `#6cb6ea` | Symbolernas linjer, 1,5 px. Mot navigeringen 4,7:1 (mörkt läge 8,1:1) |
| `--hogtid-rosa` | `#fce8ec` | `#fce8ec` | Påskägget och ett paket |
| `--hogtid-gron` | `#e6f1e0` | `#e6f1e0` | Blommorna i midsommarkransen |
| `--hogtid-vit` | `#ffffff` | `#ffffff` | Valsedeln, ljusen, luvans päls och ett band |
| `--hogtid-korall` | `#f56365` | `#f56365` | Bara tomteluvan och ett paket |
| `--hogtid-korall-linje` | `#b8343c` | `#b8343c` | Bara luvans kantlinje, så att den syns mot navigeringen och logotypen |
| `--hogtid-guld` | `#f2b219` | `#f2b219` | Bara ljuslågorna och ett band |
| `--hogtid-bla` | `#0070b3` | `#0070b3` | Bara ett paket och ett band |
| `--flagga-bla`, `--flagga-gul` | `#006aa7`, `#fecc02` | samma | Bara Sverigeflaggan |

Raden i sidhuvudet är vit på sidhuvudets blå (11,8:1, mörkt läge 14,7:1). Ljusa fyllningar har alltid en linje i `--hogtid-linje`, så att symbolen syns mot den ljusgrå navigeringen.

**Symboler.** Stjärnan och vågen är platsvarumärkets ikoner (linjevarianten), nedskalade i `frontend/public/platsvarumarke/`. Formen används som den är och fylls med `--hogtid-linje`. Övriga symboler är enkla egna SVG:er med tunna linjer och utan gradienter.

| Tema | Period (svensk tid) | Symbol | Rad i sidhuvudet |
|---|---|---|---|
| Nyår | 31 dec–1 jan | Gnistor | Gott nytt år |
| Påsk | Skärtorsdag–annandag påsk (gregoriansk påskberäkning) | Ägg i ljusrosa | Glad påsk |
| Nationaldagen | 6 juni | Sverigeflaggan | Sveriges nationaldag |
| Midsommar | Midsommarafton (fredagen 19–25 juni) och midsommardagen | Blomkrans i ljusgrönt | Glad midsommar |
| Valdagen | Andra söndagen i september valåren (2026, 2030 …) | Valsedel | I dag är det val – val.se |
| Härnösands dag | 11 mars | Vågen | Härnösand fick sina stadsprivilegier i dag för N år sedan (1585) |
| Lucia | 13 dec | Adventsljusstaken | Glad lucia, eller Glad lucia och tredje advent |
| Julafton | 24 dec | Adventsljusstaken | Paketen och God jul |
| Juldagen och annandag jul | 25–26 dec | Stjärnan | God jul |
| Advent | Första advent–24 dec, luvan från 1 dec | Adventsljusstaken | Första, Andra, Tredje eller Fjärde advent, bara på söndagen |

**Advent och jul** (#332). Utöver symbolen och raden:

- **Tomteluvan** sitter på H i *Härnösand* i logotypen 1–24 december. Den är 15 procent av logotypens bredd (24 px vid 160 px och 18 px vid 120 px i menyn på mobil), lutar 12 grader åt vänster och når strax utanför logotypens övre vänstra hörn. H:et ska gå att läsa. Logotypen och *Kommunkollen* står på samma ställe med och utan luva.
- **Adventsljusstaken** har fyra ljus och står till höger om *Kommunkollen* varje dag från första advent till och med 24 december. Antalet tända ljus är antalet adventssöndagar som har infallit. Fjärde advent är den sista söndagen före 25 december, och de andra ligger en, två och tre veckor före. Ljusen brinner ner: ett tänt ljus är ett steg lägre för varje advent som gått sedan det tändes, medan det senast tända och de otända har full höjd. Höjden ändras bara på adventssöndagarna. Måttet är 40 × 32 px, och ordmärkets rad behåller sin höjd.
- **Paketen**, tre små (41 × 22 px), står före *God jul* i raden den 24 december.
- **Under 900 px** syns luvan och ljusstaken vid ordmärket i den öppna menyn. Raden visar dessutom ljusstaken (34 × 27 px) på adventssöndagarna, lucia och julafton. Dagar utan rad visas inget i sidhuvudet.
- I raden är ljusstakens och paketens linjer vita. Luvan, ljusstaken och paketen är dekor och dolda för skärmläsare. Raden bär innebörden.

**Härnösands dag** är den 11 mars. Den 11 mars 1585 fick Härnösand sina stadsprivilegier av Johan III, och det är den dag som brukar firas. N är året minus 1585. Raden har en tooltip med källan. Andra datum som förekommer i källorna (till exempel 14 september 1585 och 8 februari 1587) används inte.

**Nedräkning.** Under de 30 dagarna före den 11 mars visar sidhuvudet en nedräkning, till exempel "12 dagar kvar till Härnösands dag – 441 år sedan stadsprivilegierna", och dagen före "I morgon är det Härnösands dag". Den är bara text, utan symbol. Dagarna räknas som skillnaden i kalenderdagar i svensk tid, så skottår hanteras rätt.

**Krockar.** Gäller flera teman samma dag vinner valdagen, därefter tabellens ordning. Ett tema går alltid före nedräkningen. I advent läggs lucia och julafton ihop med ljusstaken: den ersätter lucialjuset den 13 december och stjärnan den 24 december. Infaller lucia på tredje advent (till exempel 2026) är raden *Glad lucia och tredje advent*, och infaller fjärde advent på julafton (till exempel 2028) är den *God jul*.

**Dagar utan tema.** Dagar som står olika nära olika partier får inget tema, till exempel 1 maj, internationella kvinnodagen och Pride. Ett tema skulle ge plattformen en politisk avsändare (kravspec avsnitt 18). Allhelgona får inget tema, eftersom det är en sorgedag.

**Stänga av och förhandsvisa.** Sidfoten har länken "Visa inte teman" (och "Visa teman" när den är vald). Valet sparas i webbläsaren, och går lagringen inte att nå visas teman som vanligt. `?tema=<namn>` förhandsvisar ett tema oavsett datum (`nyar`, `pask`, `nationaldagen`, `midsommar`, `valdagen`, `harnosandsdag`, `lucia`, `jul`, `advent`, `nedrakning`), och `?tema=inget` stänger av det. `?datum=ÅÅÅÅ-MM-DD` räknar temat för en annan dag, till exempel `?tema=nedrakning&datum=2026-03-01`. `?tema=advent&datum=ÅÅÅÅ-MM-DD` visar luvan, ljusstaken, raden och paketen som de är den dagen, till och med 26 december, och ingenting övriga dagar. Utan datum gäller dagens datum, och utanför perioden visas julafton. `?tema=lucia` och `?tema=jul` visar lucialjuset och stjärnan, utan luva och ljusstake.

Logiken ligger i `frontend/src/hogtider.ts` (`temaFor`), helt i frontend.
