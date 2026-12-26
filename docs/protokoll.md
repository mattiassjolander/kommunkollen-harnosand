# Protokoll: hämtning och tolkning

Kravspec avsnitt 7, ticket #28 (kommunfullmäktige), #29 (övriga organ och arkivet) och #355 (valnämnden och överförmyndarnämnden). Begrepp enligt [GLOSSARY.md](../GLOSSARY.md).

## Organ

Kommunfullmäktige (KF), kommunstyrelsen (KS), samhällsnämnden (SAM), socialnämnden (SOC), skolnämnden (SKOL), valnämnden (VAL) och överförmyndarnämnden (OFN). Utskott och beredningar är egna organ och ingår inte än.

Överförmyndarnämnden är gemensam med Kramfors kommun. `Organ` i `app/sources/harnosand.py` anger vad som skiljer organen åt: `i_summor=False` för överförmyndarnämnden (se *Statistik*) och `sammantradesplan=False` för valnämnden, vars sida bara har protokoll.

## Hämtning

- Varje organ är en egen datakälla, t.ex. `harnosand-protokoll-sam`, så att varje organ har en egen kontroll i vyn Datakällor och kan köras om för sig.
- Organets sida på harnosand.se listar innevarande års protokoll som PDF-länkar. De hämtas vid varje insamling, så att ändrat innehåll under samma adress upptäcks.
- Under rubriken "… arkiverade protokoll" finns en mapp per år. Mapparna från 2022 och framåt hämtas. Valnämndens sida har alla år i samma lista utan mappar, så årsgränsen gäller också datumet i filnamnet, och 2021 hoppas över (#355). En fil i arkivet hämtas bara en gång: Sitevision ger en utbytt fil en ny adress.
- Som protokoll räknas filer vars namn innehåller "Protokoll" och organets namn. Filer från utskott och beredningar tas inte med.
- Varje protokoll sparas som plattformens egen kopia med SHA-256. Nytt innehåll under samma adress blir en ny version, och den tidigare finns kvar. Samma innehåll under en ny adress sparas inte igen.
- Den första insamlingen hämtar alla protokoll sedan 2022, ungefär 270 filer och 200 MB. Med standardgränsen ett anrop per sekund tar det några minuter.

## Sammanträdesplaner

Datakällan "Sammanträdesplaner" (`harnosand-sammantradesplaner`, #68) läser tabellerna med sammanträdesdagar
på organens sidor, utom valnämndens som saknar plan. Varje tabell har kolumnerna Månad, Datum och Tid, och året står i tabellens rubrik
eller i rubriken ovanför. Kommunstyrelsen har två tabeller (2026 och 2027).

Fritexten i tabellerna tolkas:

| Text | Tolkning |
| --- | --- |
| "Inställt" eller "Inställd" i Tid | Sammanträdet är inställt |
| "Inställd" i Datum, utan dag | Månadens sammanträde är inställt. Har sammanträdet tidigare haft ett datum behåller det datumet |
| "OBS tiden: 11.00" | Ändrad starttid |
| "(8/9 ställs in) 15, 29" | 8 september är inställt, 15 och 29 är planerade |
| "5, 26" | Två sammanträden i månaden |
| "09.30-12.00" i Tid (överförmyndarnämnden) | Starttiden 09.30 |
| Annan text | Sparas som en anmärkning på raden och ger *delvis fel* |

Varje rad blir ett planerat sammanträde i tabellen `sammantrade`, med plan_*-kolumnerna ifyllda och utan
protokoll. Raden identifieras av organet och datumet. En ändrad tid eller status blir en ny version i
`planversion` (en reviderad uppgift) och sammanträdet behåller sitt id. Ett sammanträde som försvinner från
sidan, för ett år som sidan fortfarande visar, markeras som borttaget ur planen och finns kvar.

**Koppling till protokollen.** När ett protokoll läses in kopplas det till det planerade sammanträdet med
samma organ och datum, i stället för att skapa ett nytt. Har organet ett planerat sammanträde och ett
protokoll den dagen kopplas de oavsett starttid, eftersom ett möte kan börja senare än planerat (#107).
Skolnämnden planerade till exempel 2026-10-01 kl. 08.15, och protokollet anger 11.05. Finns flera sammanträden
samma dag avgör tiden: det sammanträde vars tid ligger närmast, högst 60 minuter ifrån. Fullmäktige hade
till exempel två sammanträden 2026-10-26: planens 11.00 gäller protokollet som började 11.10, och protokollet
från 13.15 blir ett eget sammanträde. Kopplades planen till dagens enda protokoll och kommer sedan ett
protokoll som passar planens tid, flyttas planen dit. Finns protokollet redan när planen läses kopplas planen
till det på samma sätt. Ett hållet sammanträde visar protokollets tid, också i kalendern, och planens tid
finns kvar i planens versioner.

Dubbletter från före #107 (ett planerat sammanträde utan protokoll och protokollet samma dag) slås ihop med
`python -m app.sla_ihop_planer` (docs/drift.md).

**Jämförelse med besluten.** Organen beslutar om planen i protokollen, med rubriker som "Sammanträdestider
2027" eller "Socialnämndens sammanträdesdagar 2026". Ur besluten läses att-satser om organets egna sammanträden:

- "att kommunstyrelsen sammanträder 08.15 följande datum: 2 februari, 6 april …" ger hela planen för året.
  Förslag till ett annat organ och arbetsutskottets datum räknas inte.
- "att sammanträdet den 17 juni ställs in" tar bort ett datum.
- "att kommunstyrelsens sammanträde 8 september 2026 senareläggs till 15 september 2026" (även "flyttas" och
  "tidigareläggs") flyttar ett datum.

Besluten gäller i datumordning. Webbsidans planerade sammanträden jämförs med datumen enligt besluten, och
skillnaderna (bara på webbsidan, bara i beslutet och annan tid) visas på sidan Planer för redaktionen. De visas
inte publikt. Anger inget beslut datumen, t.ex. "att anta förslag till sammanträdestider", jämförs planen inte.

**Planen ur besluten när webbsidan saknar tabell (#99).** Kommunen publicerar ofta tabellen för nästa år
först i december, men organet har beslutat om sammanträdestiderna tidigare (fullmäktige 2026-09-28 § 130 om
2027). För år från och med i år som webbsidan inte har någon plan för blir datumen enligt besluten planerade
sammanträden, med källan `beslut` och en hänvisning till paragrafen (`plan_kalla`,
`plan_beslut_sammantrade_id` och `plan_beslut_paragraf`). Samma regler gäller som i jämförelsen: senare beslut
flyttar eller ställer in, och ett flyttat sammanträde behåller sitt id med ett nytt datum. Planen ur besluten
räknas om efter insamling, omtolkning och när en rättelse av ett beslut publiceras. Ingen granskning behövs,
eftersom beslutet redan är publicerat.

När webbsidan publicerar tabellen för året tar den över: samma sammanträde (samma UID i kalendern, högre
SEQUENCE) får en ny version med källan `webbsidan`, och datum som bara fanns i beslutet blir borttagna ur
planen. Därefter läses inte besluten för året. Tidigare år påverkas inte.

Kalendern och ics-flödet märker sådana sammanträden "Enligt beslut i protokollet (kommunfullmäktige
2026-09-28 § 130)" med länk till paragrafen. Sidan Planer visar källan per sammanträde och "Ingen plan på
webbsidan än" för år som bara har beslut.

Planerade sammanträden räknas inte i statistiken och listas inte bland sammanträdena med protokoll.

## Kalender och ics-flöden

Sidan **Kalender** (`/kalender`, #68) visar sammanträdena för organen:
- kommande sammanträden i en lista, och de senaste 12 månaderna under "Tidigare sammanträden";
- en månadsvy;
- filter per organ;
- inställda och borttagna sammanträden överstrukna.

Organ, vy, månad och valt sammanträde står i URL:en.

**Flöden** (`app/kalender.py`), öppna utan inloggning eftersom kalenderappar inte kan logga in:

| Adress | Innehåll |
| --- | --- |
| `/kalender/alla.ics` | Alla organ, också valnämnden och överförmyndarnämnden |
| `/kalender/kommunfullmaktige.ics`, `kommunstyrelsen`, `samhallsnamnden`, `socialnamnden`, `skolnamnden`, `overformyndarnamnden` | Ett organ. Valnämnden har inget eget flöde, eftersom den inte publicerar någon plan (#355) |
| `/kalender/sammantraden/<id>.ics` | Ett sammanträde, som fil att ladda ner |

Flödena innehåller de kommande sammanträdena och de senaste 12 månaderna. Ett sammanträde utan datum (en
månad som bara anges som inställd) ingår inte. Händelserna:

- **UID:** `sammantrade-<id>@kommunkollen-harnosand`, stabilt eftersom sammanträdet behåller sitt id när
  planen ändras och när protokollet kopplas.
- **SEQUENCE:** planens version minus ett, plus ett när protokollet har kommit. En ändrad tid ger alltså ny
  DTSTART och högre SEQUENCE med samma UID.
- **Tid:** DTSTART och DTEND med `TZID=Europe/Stockholm` och en VTIMEZONE. Ett hållet sammanträde har
  protokollets start- och sluttid. Ett planerat sammanträde har planens starttid, och sluttiden är starttiden
  plus organets standardlängd: 8 timmar för kommunstyrelsen, 2,5 timmar för överförmyndarnämnden
  (tiden i nämndens plan) och 4 timmar för övriga organ, enligt hur länge sammanträdena normalt pågår (#304). Sluttiden går inte förbi 23.59. Beskrivningen säger då att sluttiden är
  ungefärlig. Utan starttid blir det en heldag.
- **Plats:** protokollets, annars kallelsens, annars platsen i organets senaste protokoll. I det sista fallet
  säger beskrivningen att platsen är antagen.
- **Status:** ett inställt eller borttaget sammanträde finns kvar med `STATUS:CANCELLED` och "Inställt:" eller
  "Borttaget ur planen:" i titeln.
- **Beskrivning och URL:** beskrivningen har länkar till
  - protokollet i Kommunkollen efter sammanträdet, annars till sammanträdet i kalendern;
  - kallelsen eller kungörelsen och handlingarna;
  - för fullmäktige webb-tv före sammanträdet och inspelningen efter;
  - sammanträdesplanen på harnosand.se.

Raderna avslutas med CRLF och viks vid 75 oktetter utan att dela ett UTF-8-tecken. Testerna läser flödena med
biblioteket icalendar. I e2e-tester och lokalt låser `KOMMUNKOLLEN_IDAG` dagens datum. nginx och Vite skickar
`/kalender/….ics` till backend.

## Kallelser och webbsändningar

Datakällan Sammanträdesplaner läser också kallelserna på organens sidor och fullmäktiges sida för webb-tv
(`app/sources/kallelser.py`, #68).

- **Kallelser:** länkarna till kungörelser (fullmäktige), kallelser (nämnderna) och handlingar
  (kommunstyrelsen och fullmäktige). Datum och klockslag läses ur filnamnet, t.ex. "Kungörelse
  kommunfullmäktige 2026-10-26 kl. 11.00" och "Handlingar kommunfullmäktige 2026-10-26, 11 00", och
  filstorleken ur länktexten. Utskott och beredningar ingår inte.
- **Plats:** läses ur kallelsens första sida ("… kallas härmed till sammanträde 2026-10-26 kl. 11:00 - i
  Rådhuset - KF-salen."). Bara kallelser på högst 2 MB hämtas, eftersom kallelser med handlingar kan vara
  flera hundra MB. En läst kallelse hämtas inte igen. En kallelse som byts ut får en ny adress och läses då.
- **Koppling:** kallelser kopplas till sammanträdena när kalendern läses: samma organ och datum. Har organet
  flera sammanträden samma dag går en kallelse med klockslag till det närmaste (fullmäktige 2026-10-26).
  Den senast publicerade kallelsen gäller.
- **Webbsändningar:** sidan för webb-tv har en länk per sammanträde i fullmäktige ("Sammanträde
  2026-10-26"), till qcnl.tv från 2026 och play.quickchannel.com för 2024–2025. Länken kopplas till
  fullmäktiges sammanträden samma datum. Före sammanträdet länkar kalendern till sidan för webb-tv.

**Överförmyndarnämndens kallelser** har ett eget format (#355): "Överförmyndarnämnden Härnösand Kramfors kallas till
sammanträde den 18 december 2026 kl. 09.30 …". Plats och tid läses ur alla 30 kallelser som fanns i december 2026.
Föredragningslistan läses ur kallelserna sedan 2026-05-29. De äldre har numrerade punkter utan paragrafnummer, och ur dem
läses ingen lista. Nämndens egna diarienummer (ÖFN) är en egen serie och blandas inte med kommunstyrelsens.

Ett extra sammanträde som bara finns som kallelse, utan plan eller protokoll, visas inte i kalendern än.

## Paragrafprotokoll

Ett paragrafprotokoll (filnamn med §, "utdrag", "direktjustering" eller "omedelbar justering") innehåller de paragrafer som justerades direkt. Hela protokollet är det primära:

- Finns bara paragrafprotokollet visas sammanträdet ur det, med en markering om att hela protokollet blir källan när det publiceras.
- När hela protokollet finns blir det sammanträdets huvudkälla. Sammanträdet behåller sitt id, så länkar fortsätter att fungera.
- Paragrafprotokollet hänger kvar på sammanträdet (#229). Sammanträdessidan länkar till alla dokumenten: "Protokoll", "Paragrafprotokoll § 155".
- En behandling som bara finns i paragrafprotokollet tolkas in i sammanträdet med paragrafprotokollet som källa, och med närvaron i paragrafprotokollet. Behandlingen visar vilket dokument den kommer ifrån. Protokollet för hela sammanträdet tar ibland inte med direktjusterade paragrafer (samhällsnämnden 2026-11-26 saknar § 155).
- Finns paragrafen i båda gäller protokollet, och paragrafprotokollet blir bara en länk. Innehållet jämförs inte.

### Flera dokument för ett sammanträde

Ett sammanträde kan ha flera dokument (#229): protokollet, paragrafprotokoll och delar av protokollet.

- **En del av protokollet** är en PDF som har färre sidor än protokollet anger och inga behandlingar, till exempel den justerade första sidan ("…justerat.pdf", sida 1 av 58). Den hängs på sammanträdet med länktexten "Protokoll, sida 1 av 58". Den tolkas inte och ger inga egna avvikelser.
- **Matchningen gissar inte.** Ett paragrafprotokoll eller en del hängs på sammanträdet med samma organ, datum och starttid, annars på organets sammanträde samma datum om det finns exakt ett. Ett planerat sammanträde räknas, men inte ett inställt eller borttaget utan dokument. Finns flera samma dag, till exempel ett extra sammanträde, förblir dokumentet ett eget sammanträde med avvikelsen "Organet har 2 sammanträden …, så dokumentet har inte kopplats till något av dem".
- **Ordningen spelar ingen roll.** Ett paragrafprotokoll eller en del som kommer före protokollet hängs på det planerade sammanträdet, eller blir ett eget sammanträde om inget är planerat. Protokollet hamnar sedan på samma ställe: samma nyckel, det planerade sammanträdet, eller organets enda sammanträde den dagen.
- **Omtolkning** (`python -m app.tolka_om`) slår ihop sammanträden som tidigare blev dubbletter. Det sammanslagna sammanträdets gamla adresser (`/politik/sammantraden/<id>` och paragrafsidorna, och kalenderfilen) omdirigeras, så att länkar fortsätter att fungera.

### Sammanslagning av sammanträden

När två sammanträden visar sig vara samma slås de ihop av modulen `app.sammanslagning` (#327). Det gäller både inläsning, omtolkning och `app.sla_ihop_planer`. Vilka som är samma avgör reglerna ovan. Modulen avgör vad som flyttas:

- **Allt som redaktionen har beslutat följer med, med historik**: rättelser, kopplingsbeslut, plankopplingar, protokollgranskningar, tidningsartiklar och status på protokollavvikelser och lagvarningar. Det som räknas fram ur protokollet räknas om.
- **Två publicerade rättelser av samma uppgift**: den senast publicerade gäller, den andra blir `ersatt`. Väntande rättelser behålls båda, och utgivaren kasserar den ena.
- **Protokollgranskning**: en gällande granskning av sammanträdet som försvinner flyttas till historiken. Granskningen av det kvarvarande gäller så länge tolkningen är oförändrad.
- **Samma koppling eller plankoppling på båda**: en redaktörs beslut går före en automatisk koppling eller ett förslag, och det senaste beslutet gäller. En koppling från en paragraf till samma paragraf tas bort.
- **Samma protokollavvikelse eller lagvarning på båda**: den status som en person satte senast gäller, och en satt status går före *ny*.
- **Ett beslut vars paragraf saknas** i det sammanslagna sammanträdet flyttas oförändrat, har ingen verkan så länge paragrafen saknas och ger en varning. Det flyttas aldrig till en annan paragraf.
- **Har båda en egen plan** blir det ena kvar som planerat sammanträde, utan protokoll och utan omdirigering. Dokumenten, besluten och tidningsartiklarna flyttas.

Varje sammanslagning sparas i tabellen `sammanslagning` med tid och en sammanfattning, som `python -m app.tolka_om` skriver ut (docs/drift.md). Databasen vägrar ta bort ett sammanträde som har beslut kvar. En ny tabell som pekar på `sammantrade` måste få en regel i `sammanslagning.REGLER`, annars faller ett test.

## Tolkning

Tolkningen är reglerbaserad (ADR-0002) och gissar aldrig. Det som inte går att läsa ut lämnas tomt.

- **Sammanträdet**: datum ur sidhuvudet, plats och tid ur "Plats och tid". Ett organ kan sammanträda två gånger samma dag, så sammanträdet identifieras av datum och starttid.
- **Närvaro**, i någon av tre former:
  - en lista på första sidan med kolumner: "Namn (Parti)  Roll  Tjänstgörande för …", "Jäv § N" eller "§§ N–M". Namnkolumnen kan sakna parti och bära roll, paragrafer och ersättning, radbrutet över flera rader: "Glenn Sehlin, §§ 131-138, 140-143", "Hans Rosengren, ersätter Ann Kristine Elfvendal § 138 samt Monica Fällström § 139",
  - en lista på första sidan med en rad per person under rubrikerna "Ledamöter", "Tjänstgörande ersättare" och "Ersättare": "Namn (Parti), ordförande", "Namn (Parti) tjänstgörande ersättare för Annan (Parti)",
  - tabellerna "Närvaro- och voteringslista" (ledamöter) och "Närvaro- och tjänstgöringslista" (ersättare), där namn och paragrafer kan vara radbrutna och kolumnrubrikerna avstavade. Tabellen kan fortsätta på nästa sida utan rubrik.
- Paragrafer vid namnet ("Andreas Sjölander §§ 57-61, 63-68, 70-76") är de paragrafer personen var beslutande vid. En ersättare som tjänstgjorde för flera ledamöter vid olika paragrafer får en post per tjänstgöring. Ledamotssidan slår ihop dem till en rad per sammanträde.
- Övriga närvarande tas med när de står med parti eller i en egen kolumn med roll. Tjänstepersoner i löptext ("Namn, förvaltningschef, …") tas inte med.
- **Partitillhörighet** är den protokollet anger vid sammanträdet (ADR-0004). "(-)" visas som partilös. Saknas parti, eller står det "()", härleds partiet och markeras "Härlett" med källan: i första hand samma protokoll (voteringslistan eller "för Namn (S)"), annars närvarolistan i det närmaste sammanträdet där personen har ett parti. Går det inte att härleda visas "parti anges inte i protokollet". En publicerad rättelse går före det härledda partiet. En publicerad fastställd partitillhörighet (ADR-0006, docs/ledamoter.md) gäller före protokollets uppgift och efter en rättelse, och då härleds inget parti. Ändrar den protokollets uppgift markeras det "Fastställt av redaktionen".
- **Behandlingar**: paragrafraden "§ N" med eventuellt diarienummer ("KS/2026-584" eller "Dnr 2026-000025"), rubriken och beslutet under "…s beslut" eller "… beslutar". Innehållsförteckningen räknas inte som behandlingar.
- **"§ N" som inte är en paragraf** (#357): rader ur protokollets inledning ska inte bli behandlingar utan beslut (skuggrader).
  - *Innehållsförteckningen* kan fortsätta på nästa sida utan rubrik, eller börja under anslaget. En sida direkt efter förteckningen, eller raderna under dess rubrik, räknas dit bara när varje "§ N" med sin rubrik slutar med en punktlinje eller ett sidnummer, minst en har en punktlinje och ingen underrubrik ("… beslut", "Bakgrund") förekommer.
  - *Närvaro- och voteringslistan* och *underskrifterna ovanför anslaget*: en "§ N"-rad före innehållsförteckningen, eller mellan "Plats och tid" och "ANSLAG/BEVIS", räknas bort när samma paragraf börjar längre fram. Finns den inte längre fram men i förteckningen, med en senare sida, läses raden inte in och det blir en avvikelse. Annars behålls raden, så att en paragraf aldrig försvinner.
- **Samma paragraf flera gånger**: avvikelsen "Samma paragraf förekommer flera gånger" skrivs, och raden med beslut gäller före en rad utan beslut, annars den första. Regeln står i `app/radval.py` och används av all SQL som väljer en rad per paragraf. Sammanträdet, sökningen och Nytt visar inte en rad utan beslut när paragrafen har en med beslut. Två rader med var sitt beslut visas båda.
- **Läsordning** (#88): en ensam "§ N"-rad som står sist på en sida i löptexten men direkt före rubriken i layouttexten är lagrad sist i PDF:ens textflöde. Raden flyttas till sidans början innan paragraferna delas upp. Inget annat flyttas.
- **Paragrafnumret på fel sida**: i samhällsnämndens protokoll 2026-09-24 (§ 94) och 2026-10-29 (§ 121) står "§ N" under ärendelistan och rubriken överst på nästa sida, utan nummer. Paragrafen läses när ärendelistan anger sidan, sidans första rader är samma rubrik och numret inte inleder en rad någon annanstans än på ärendelistans sidor. Annars läses den inte. Det gäller inte OCR-text. En avvikelse säger att numret är hämtat ur ärendelistan.
- **Motkontroll mot ärendelistan** (#88): när protokollet har en ärendelista eller innehållsförteckning jämförs varje rubrik med den, utan hänsyn till mellanslag, radbrytningar, skiljetecken, bindestreck mot tankstreck och versaler. Saknas rubriken i paragrafen tas den ur ärendelistan och märks "Rubriken hämtad ur ärendelistan". Skiljer sig rubrikerna åt skrivs en avvikelse: är paragrafens rubrik längre eller kortare än ärendelistans, eller liknar den inte alls, har inläsningen troligen fel. Liknar den ärendelistans men skiljer sig på något ställe står det så i protokollet. Protokoll som lästs med OCR kontrolleras inte, eftersom OCR ofta läser "§ 45" som "845".
- **Rubriken avgränsas med ärendelistan** (#124): när ingen känd underrubrik följer rubriken (paragrafen saknar underrubriker, eller de fyra första raderna räckte inte) och paragrafens första rader tillsammans är ärendelistans rubrik, på en radgräns, blir de raderna rubriken. Det rättar både en rubrik som fått med paragrafens text ("Allmänhetens frågestund … Inga frågor har inkommit …") och en rubrik som fortsätter på nästa rad. Har paragrafen inga underrubriker alls sparas resten som paragrafens text (`paragraftext`) och visas på behandlingen, utan understreck. Det är inget beslut. Rubriker där protokollet har fler ord än ärendelistan och en underrubrik följer ändras inte. "Beslut" räknas som underrubrik.
- **Beslutande vid en paragraf** räknas fram ur närvaron: beslutande, minus jäv vid paragrafen, och ersättare som bara tjänstgjorde vid vissa paragrafer räknas bara där.

- **Protokollets sidor**: en kallelse före protokollet tolkas inte, och inte heller ett protokollsutdrag eller bilagor efter det. De börjar med en ny förstasida, med "Plats och tid", "Beslutande" och sidnummer 1. En andra sittning samma dag fortsätter sidnumreringen och hör till protokollet.
- **Diarienummer** där textlagret delat förkortningen ("S AM/2026-131") läses som "SAM/2026-131".

Av de 274 protokoll som fanns i november 2026 tolkas 271. Tre visas som ej tolkade:

- Samhällsnämnden 2026-04-30 och 2026-05-28 är inskannade och saknar text. En PDF räknas som inskannad när första sidan saknar text, även om enstaka senare sidor har det.
- Samhällsnämnden 2022-06-16: kommunens fil har bara första sidan av protokollets 58. Det står i avvikelserna ("PDF:en har 1 av protokollets 58 sidor").

### Överförmyndarnämnden och valnämnden (#355)

Reglerna gäller bara de här nämnderna, så de andra organens tolkning är oförändrad.

- **Beslutsrubriken** i överförmyndarnämndens protokoll skrivs på flera sätt: med och utan kommunernas namn, delad på två rader och med eller utan "beslut". Alla varianter räknas som beslutsrubrik, och beslutet hamnar inte i ärendets rubrik.
- **Närvaro**: personer under "Föredragande" och andra roller som inte är ledamöter är övriga närvarande. I formatet sedan 2026-05-29 avgör rollen vid namnet. En ersättare räknas som beslutande bara när protokollet anger vem ersättaren tjänstgör för. Saknar listan parti hanteras det som i övriga protokoll.
- **Ersättare i vissa ärenden**: står det i texten att en ersättare tjänstgjorde bara vid vissa ärenden skrivs en avvikelse, eftersom närvaron då inte går att räkna per paragraf.
- **Sekretess**: en paragraf som bara har en rubrik och uppgiften att ärendet omfattas av sekretess får `sekretess` i tabellen `behandling`. Den visas med kommunens rubrik och raden "Ärendet omfattas av sekretess", utan beslut och utan avvikelse. Kolumnen ingår i granskningens fingeravtryck bara när den är satt, så äldre granskningar gäller fortfarande.
- **Hänvisningar** ("Protokollsutdrag överförmyndarnämnden 2026-04-24 § 25") till de här nämnderna läses inte än i de andra organens protokoll, eftersom det skulle ändra deras tolkning.
- **Punkter utan beslut**, som information och övriga frågor, sparas med paragrafens text och är ingen avvikelse.
- **Sammanslagning av personer**: protokollen sedan 2026-05-29 har fullständiga förnamn. En ledamot kan därför få en ny post i ledamotsregistret tills redaktionen har slagit ihop namnen (docs/ledamoter.md).

**Uppgifter som utelämnas.** Reglerna finns i `backend/app/utelamnanden.py` och läggs på texten direkt när den har lästs ur PDF:en, före tolkningen, avvikelserna och sökindexet. Uppgifterna finns därför inte i någon annan tabell än `dokument`, som har själva PDF:en, och reglerna gäller även vid en omtolkning och för nya versioner och nya protokoll.

- **Personnummer** ersätts med "[nummer utelämnat]" i alla organs protokoll och kallelser (#360). En enskild firmas organisationsnummer är ägarens personnummer.
  - Ett nummer räknas som personnummer när datumet är giltigt och kontrollsiffran stämmer. Det gäller med och utan sekel (tio eller tolv siffror), med och utan bindestreck, med `+` för den som är över 100 år, och momsregistreringsnummer (`SE…01`). Samordningsnummer, där dagen är 60 högre, räknas också.
  - Juridiska personers organisationsnummer har minst 20 på månadens plats och behålls. Diarie-, avtals- och ärendenummer behålls när datumet eller kontrollsiffran inte stämmer.
  - Ett nummer där kommunen har skrivit fel siffra, eller där OCR har läst fel, har oftast fel kontrollsiffra och hittas då inte. Omvänt klarar ungefär vart tionde annat nummer med samma form och ett giltigt datum kontrollen och utelämnas.
  - Samma regel läggs på övriga sökbara texter när de läses in: budgetförslag, styrande dokument, revisionens rapporter och svar samt kommunens nyheter.
- **Aktnummer** ersätts med "[aktnummer utelämnat]", i protokollen och i kallelsernas punkter. Rubriker utan sitt aktnummer eller personnummer används inte för att föreslå kopplingar mellan ärenden, eftersom samma rubrik då kan gälla olika ärenden.
- **Praktikanter, studerande och sommarjobbare** bland de närvarande visas med sin roll, utan namn. Namnet utelämnas i hela protokollet. Tjänstepersoner i löptext visas inte i närvarolistan, som i övriga protokoll, och då står rollen bara i protokollets text i sökningen. Kan namnet inte skiljas ut utelämnas raden, och det blir en avvikelse.
- **Paragrafer utan text**: paragraferna i `PARAGRAFER` visas med nummer, rubrik och en länk till kommunens protokoll. Behandlingen har `text_utelamnad` i API:t. Plattformens kopia av protokollet lämnas inte ut: `kopia` är null och `/api/dokument/{id}` leder till kommunens fil. Nämns paragrafen men går inte att hitta i texten används inte protokollets text alls, och det blir en avvikelse. Efter en ändring i listan behövs `python -m app.tolka_om` och `python -m app.sokindex --bygg-om`.

- **Känns nämnden inte igen** på protokollets första sida, till exempel efter ett nytt format eller ett läsfel i OCR, används inte protokollets text, varken i tolkningen, sökindexet eller revisionsanalysen. Sammanträdet visas då utan tolkning, med en avvikelse. Det avgörs av dokumentets organ (`dokument.organ`).
- **Citat i revisionsanalysen** jämförs med texten efter reglerna, både i protokoll och i nämndernas handlingar.

I övrigt lämnas PDF-kopiorna ut oförändrade.

**Äldre kopior.** Kommunens webbplats har kvar tre äldre filer för sammanträden som har en nyare. De länkas inte från nämndernas sidor och hämtas därför inte. Skulle en sådan fil hämtas hör den till samma sammanträde, eftersom organ, datum och starttid är desamma.

Ett protokoll tolkas när det är nytt eller ändrat. Efter en förbättrad tolkning tolkas de lagrade protokollen om med `python -m app.tolka_om` (docs/drift.md). Sammanträdena behåller sina id.

## Yrkanden, voteringar och reservationer

Läses per behandling ur avsnitten "Yrkanden", "Propositionsordning" och "Reservation(er)" och ur voteringslistorna. Allt visas på behandlingens sida och i `GET /api/sammantraden/{id}/behandlingar/{paragraf}` (`yrkanden`, `propositionsordning`, `voteringar`, `reservationer`, `aterremisskal`).

- **Yrkanden**: en mening per yrkande, med de personer som står med parti ("Namn (SD) yrkar …").
- **Att-satser**: en rad som börjar med "att" är en ny att-sats, utom när raden före slutar med en preposition ("… presidium för" / "att inleda dialog"), för då fortsätter meningen. Ett yrkande- eller beslutsverb före prepositionen ("yrkar på", "besluta om") inleder i stället listan.
- **Förslag under "Överläggning" eller "Överläggande"** (#347): sedan våren 2026 skriver några protokoll förslagen där i stället. De läses som yrkanden när paragrafen saknar rubriken Yrkanden: raderna där någon med parti föreslår, yrkar eller ställer sig bakom ett förslag. "Ordförande ställer/konstaterar/frågar/finner …" är propositionsordningen. Finns inga sådana förslag, till exempel när avsnittet bara säger vilka som talat, blir det varken yrkanden eller propositionsordning.
- **Budgetdebatten** (#366): KF 2026-12-14 § 229 har rubrikerna "Partiernas inledande anföranden och yrkanden", "Yttranden under debatten" och "Yrkanden under debatten". Beslutet slutar vid den första. Yrkandena läses ur den första och den sista, i protokollets ordning. Den som "yttrar sig" utan att yrka något har inget yrkande.
- **Reservationer**: personer med parti, och partier som reserverar sig ("Sverigedemokraterna reserverar sig" → SD).
- **Voteringar**, i protokollets ordning: ja- och nejförslaget ur propositionen ("Ja för X och nej för Y", "Ja = X. Nej = Y.", "den som vill att X röstar ja", "den som inte vill röstar nej"), siffrorna som texten anger och ordförandens konstaterande ("finner att …").
- **Voteringslistan** ger varje röst. Den läses i fyra former:
  - kryss under Ja/Nej/Avstår med parti och tjänstgörande ersättare i egna kolumner, ibland med flera voteringar bredvid varandra i närvaro- och voteringslistan ("Vot § 96", "Vot § 98"),
  - en tabell med "Ledamot/tjänstgörande ersättare" och paragrafkolumner,
  - en numrerad lista "Namn och parti, Röst" med "X ersatt av Y",
  - en lista "Namn, Röst" med JA och NEJ och "tjänstgörande ersättare för Y".

  Listor efter paragrafen eller i en bilaga knyts till paragrafen genom "§ N" i tabellhuvudet.
- **Kolumnerna** läses ur kryssen, inte ur rubrikerna. Rubrikerna kan stå flera tecken vid sidan av kryssen, vara avstavade ("Part"/"i", "När"/"var"/"o") eller stå på flera rader. Kryssen samlas i klungor som tilldelas kolumnerna i ordning. På en ny sida kan indragningen vara en annan, så klungorna räknas ur raderna på tabellens vanligaste indragning.
- Den som röstade är den tjänstgörande ersättaren när en sådan står för paragrafen ("Tom stol §§ 1–4" och paragrafintervall avgör). En ruta kan ha flera ersättare vid olika paragrafer ("Brendan Mc Carthy §§ 57-61", "Hans Rosengren § 66"). En ersättare som tjänstgjorde på en vakant plats visas utan ersatt ledamot. En ersättare från ett annat parti står med sitt eget parti ("Keith Bryant (V)" på en plats för S).
- En tom stol är **frånvarande**, även om listan har ett kryss på raden: protokollets text räknar platsen som tom. "Ej röstat" är frånvarande.
- Ett streck utan kryss är **avstår** i en lista utan Avstår-kolumn och **frånvarande** i en lista med Avstår-kolumn.
- **Vinnaren** (`ja`/`nej`) läses ur ordförandens konstaterande genom att jämföra det med förslagen. Den räknas aldrig fram ur siffrorna: en minoritet kan begära återremiss och vinna med färre röster. Går den inte att avgöra visas konstaterandet, på paragrafen och i listan över voteringar.
  - Konstaterandet får använda andra ord än förslaget (#359): "återremiss" och "remitteras åter", "bifall till X" och "bifalla X", samma persons "yrkande" och "förslag". Avslås ett av förslagen vann det andra. Vinnaren anges bara när exakt ett förslag stämmer.
  - "Liggande förslag" tolkas inte som förvaltningens förslag, och två organs förslag blandas inte ihop.
- Röster per parti summeras ur listan och visas med förkortning och siffror, aldrig bara med färg.
- När listan och texten anger olika siffror visas listan som den står, och skillnaden står i avvikelserna: "§ 112, votering 1: voteringslistan har 20 ja, 18 nej, protokollets text 21 ja, 18 nej". Avstår och frånvarande jämförs bara när texten anger dem.

I hela arkivet (november 2026, 116 voteringar) stämmer listan med texten i 104. I sex anger protokollet olika siffror i texten och listan, eller har kryss under både Ja och Nej för samma ledamot. Sex saknar lista i protokollet: en sluten omröstning, ett digitalt sammanträde där bara utfallet antecknades, och listor som inte finns i PDF:ens textlager.

### Återremiss och skälen för den

Ett beslut är en återremiss när det säger "återremittera", "remitteras åter", "remittera ärendet åter" eller "remitterar ärendet åter" (#347). Regeln står på ett ställe, `aterremiss.py`, och används av märkningen, I korthet, sammanställningen, ärendets väg, återkommande och kommande ärenden och motionernas utfall. Beslut *om* en tidigare återremiss räknas inte: "återremissens frågeställningar … ses som besvarade", "anta återremissvar".

Skälen läses när beslutet är en återremiss:

- ur rubrikerna "Skäl för återremiss" och "Motivering till återremiss",
- ur "Anteckning" och "Votering" när någon med parti "lämnar följande motivering/skäl till återremiss", eller när anteckningen börjar med "Att återremittera".

Varje skäl sparas i tabellen `aterremisskal` med texten som i protokollet, en rad per stycke eller numrerad punkt, och personerna som lämnade det. Anger protokollet ingen person är listan tom. Flera personer kan ha lämnat var sitt skäl. Skälen är inte en del av beslutets text. De visas under beslutet på paragrafens sida och är sökbara tillsammans med paragrafen. Rubriken "Motivering" i samhällsnämndens protokoll gäller beslutet och läses inte som ett skäl. Ett skäl till en återremiss som röstades ned sparas inte.

Rösterna knyts till ledamotsregistret på namn. Namn som bara förekommer i voteringslistor, eller stavas annorlunda där än i närvarolistan, länkas inte.

## Protokoll som bara innehåller bilder (OCR)

Vissa protokoll publiceras som en PDF där varje sida är en bild, utan text (inskannade, eller digitala protokoll som plattats till bilder). Då renderas sidorna i 400 dpi och läses med Tesseract och svensk språkdata (`ocr.py`). Ur ordens placering byggs samma löptext och layouttext som ur en vanlig PDF, och resten av tolkningen är densamma.

Vanliga läsfel rättas bara i OCR-text: paragraftecknet läses som 8, 5, 3, & eller $ ("(SD) 8 45", "$8 43 — 60"). En paragrafrubrik på egen rad ("843", "5849 SAM/2026-116") rättas bara när protokollets paragrafintervall är känt från första sidan, och numret blir den del av siffrorna som ligger inom intervallet. Intervallet läses trots dubbla bindestreck och siffror som lästs som bokstäver ("Paragrafer 62 –- TT" blir §§ 62–77).

Sammanträdet märks "Läst med OCR, ej granskad". Avvikelsen "PDF:en saknar text och har lästs med OCR" står kvar på avvikelsesidan, så att kommunen kan ombes publicera en PDF med text. Finns inte Tesseract blir protokollet ej tolkat, som tidigare.

Lokalt: installera Tesseract (Windows: `winget install UB-Mannheim.TesseractOCR`) och lägg `swe.traineddata` från tessdata_best i en mapp som `TESSDATA_PREFIX` pekar på. Imagen och CI hämtar samma fil, låst med kontrollsumma.

### Bildsidor i ett protokoll med text, och paragrafer som inte kan läsas (#358)

Samhällsnämndens protokoll 2022–2025 har enstaka sidor som är bilder, oftast för att kommunen har maskerat uppgifter om enskilda. Sidorna läses med OCR var för sig (`bildsidor.py`), och resten av protokollet läses som vanligt.

- **Bara det som syns läses.** Kommunens svarta rutor blir "[maskat]".
- **Ärendelistans rubrik används inte** för en paragraf som börjar på en bildsida. Rubriken kan vara maskerad i paragrafen men inte i listan.
- **Märkning:** paragrafer med text från en bildsida märks "Läst med OCR" (`sammantrade.ocr_paragrafer`). Tabeller läses inte ut därifrån, och namnens stavning kontrolleras inte.
- **Inte OCR:** överförmyndarnämnden och valnämnden, eftersom ett läsfel kan göra att en uppgift som ska utelämnas inte känns igen, och inte heller bilagor och utdrag efter protokollet.

En paragraf som står i ärendelistan men ändå inte hittades sparas i `sammantrade.olasta_paragrafer`. Den visas på sin plats bland behandlingarna med bara numret, texten "Paragrafen kan inte läsas" och en länk till sidan i kommunens PDF. Rubriken i ärendelistan visas inte, eftersom den kan peka ut en fastighet. Paragrafen är ingen behandling och räknas inte i statistiken, men antalet står i underlaget på Statistik och Topplistor. Finns den i ett paragrafprotokoll visas den därifrån.

**Text från en paragraf som saknas hamnar inte på paragrafen före.** Saknas en paragraf mellan två andra räknas texten inte till någon från och med den första sidan som är en bild, kommer efter ett hopp i sidnumren eller är den som ärendelistan anger. Det gäller också röstlistor.

I SAM 2022-04-13 (§ 72, sidorna 15–18) och 2022-12-15 (§ 210, sida 26) saknas sidorna helt i kommunens PDF. Vid paragrafen står "Sidan N saknas i kommunens PDF". Ett paragrafprotokoll har bara en del av paragraferna och får inga olästa.

## Avvikelser

Det som inte stämmer med protokollets egna uppgifter visas på sammanträdet, t.ex. när paragraferna inte stämmer med protokollets paragrafintervall. Ett protokoll utan sammanträdesdatum eller behandlingar räknas som ej tolkat: det visas med länk till protokollet, och kontrollen för organet får status Delvis fel.

En paragraf utan beslut (t.ex. en informationspunkt) är ingen avvikelse.

Fliken Avvikelser samlar alla protokoll med avvikelser eller publicerade rättelser, per organ och årsintervall, med länk till originalprotokollet och CSV-export. Avvikelserna delas in så här (`avvikelser.py`):

| Kategori | Avvikelser | Var felet troligen finns |
|---|---|---|
| Motsägelse i protokollet | Voteringslistan stämmer inte med protokollets text, eller en paragrafs rubrik skiljer sig från ärendelistan | I protokollet |
| Felskrivet i protokollet | En paragrafrubrik är felskriven, t.ex. "Ko§ 168", eller paragrafnumret står på fel sida | I protokollet |
| Ofullständigt dokument | PDF:en saknar sidor eller text, eller bara paragrafprotokoll finns | I protokollet |
| Paragraferna stämmer inte | Paragraferna stämmer inte med paragrafintervallet, eller samma paragraf förekommer flera gånger | I protokollet eller i tolkningen |
| Kunde inte läsas av plattformen | Övrigt, t.ex. att närvarolistan eller en rubrik inte hittades, eller att en rubrik troligen är fel läst enligt ärendelistan | I tolkningen |

Indelningen är en hjälp att välja vad som ska kontrolleras mot originalet, inte ett påstående om att kommunens protokoll är fel. API:t: `/api/avvikelser?fran=&till=&organ=`.

Varje publicerad rättelse listas för sig under protokollet (#74): vad som rättats, paragrafen, vad protokollet eller tolkningen sa, det rättade värdet och motiveringen. Listan filtreras på var felet finns: i protokollet, i inläsningen eller inte angivet (filtret `felet` i URL:en). Rättelser av fel i protokollet är felaktigheter i protokollet, och de räknas också som avvikelser i protokollet. CSV-exporten har en rad per rättelse.

## Ärenden

Behandlingar i olika organ kopplas till samma ärende (ADR-0003). Ärendet är plattformens egen entitet, och diarienumren är egenskaper hos det. Reglerna är framtagna ur hela arkivet:

- **Diarienummer.** Samma diarienummer i samma diarieserie kopplar automatiskt. Serien är prefixet (`KS/2026-113`), och utan prefix organets egen serie. Kommunfullmäktige använder kommunstyrelsens serie. Ett diarienummer som återkommer vid sex eller fler sammanträden i ett organ är stående och kopplar ingenting.
- **Hänvisning i beslutsunderlaget** ("Protokollsutdrag kommunstyrelsen 2026-02-24 § 31"). En hänvisning uppåt, från KS till en nämnd eller från KF till KS, kopplar automatiskt när rubrikerna liknar varandra. Annars blir den ett förslag.
- **Övriga hänvisningar**, till samma nivå, nedåt eller utan organ, blir förslag.
- **Samma rubrik** (#347, grunden `rubrik`) ger alltid ett förslag, aldrig en automatisk koppling. Våren 2026 fick pågående ärenden nya diarienummer, och sedan augusti 2026 saknar protokollen dem oftast. Rubriken ska vara exakt densamma, utan hänsyn till versaler, mellanslag och avslutande punkt, och den tidigare behandlingen ska vara högst 12 månader äldre, på ett annat sammanträde i samma organ eller i ett organ på en lägre nivå (nämnd → kommunstyrelsen → kommunfullmäktige). En nämnd kopplas inte till en annan nämnd. Regeln körs sist och ger ett förslag per par av ärenden, från den senaste tidigare behandlingen. Rubriker som återkommer av sig själva ger inget förslag: de som finns vid sex eller fler sammanträden i ett organ, har ett stående diarienummer eller innehåller ord som budgetuppföljning, delårsrapport, sammanträdestider, val av eller tillsyn (`arenden._ATERKOMMANDE_RUBRIK`). Det gör inte heller rubriker som inte säger vilket ärende det är: "Ärendet publiceras inte" och "Inkomna motioner".
- **För hand** (#347, grunden `manuell`). Hittar ingen regel kopplingen kan en redaktör göra den på paragrafens sida, under *Koppla till ett annat ärende*: sök upp den andra behandlingen på rubrik, diarienummer, organ eller datum och skriv en motivering. Kopplingen är bekräftad direkt, sparas i samma historik och ändras under Redaktion › Kopplingar. Finns redan ett förslag för paret bekräftas det i stället. Samlingspunkter och behandlingar som redan hör till samma ärende går inte att koppla.
- **Samlingspunkter och fasta punkter** (delegationsbeslut, meddelanden, ärenden för kännedom, val av justerare, valärenden, frågestund …) kopplas aldrig.

Förslagen ligger i en kö (`/redaktion/kopplingar`), där en redaktör bekräftar eller avvisar dem (ADR-0002). Vyn har flikarna Förslag, Bekräftade och Avvisade och filtret Mina beslut. En redaktör kan ändra ett beslut åt alla håll, också tillbaka till förslag, med obligatorisk motivering. Ingen andra granskning behövs, eftersom kopplingar beslutas av en redaktör ensam. Varje beslut sparas i en historik som aldrig skrivs över (`kopplingsbeslut`, #77), och beslut från före historiken blev dess första post. Ärendevyn länkar redaktören från en koppling till dess beslut. Automatiska kopplingar bygger på diarienumret och beslutas inte. Kopplingarna och ärendena räknas om efter varje insamling som gav nya eller ändrade protokoll, och efter `python -m app.tolka_om`. Redaktörens beslut står kvar, också kopplingar som gjorts för hand och förslag som en redaktör har lagt tillbaka, och ett ärende behåller sitt id. Kopplingarna pekar ut behandlingen med sammanträde och paragraf, eftersom behandlingarna skapas om vid omtolkning.

Slutligt beslut är det senaste beslutet i ärendet, om det inte föreslår kommunfullmäktige eller kommunstyrelsen något.

API:t: `/api/arenden/{id}`, ärendet på `/api/sammantraden/{id}/behandlingar/{paragraf}` (`arende`), `/api/kopplingar?status=forslag` (med `&mina=true` bara egna beslut) samt `POST /api/kopplingar/{id}/bekraftelse`, `/avvisning` och `/beslut` med `{status, motivering}` för att ändra ett beslut (redaktör). `POST /api/kopplingar` med `{fran, till, motivering}` kopplar för hand, där `fran` och `till` är `{sammantrade_id, paragraf}` i valfri ordning. Varje koppling i `/api/kopplingar` har `redaktor`, `beslutad` och `historik`. Ärendet är öppet för läsare och lämnar inte de uppgifterna, eftersom redaktören sparas med e-postadress.

## Rättelser

En redaktör kan rätta en automatiskt tolkad uppgift: en behandlings rubrik, beslut, diarienummer eller typ, en röst i en votering, partiet för en person i närvarolistan, eller en motions motionärer (som också en utgivare kan skriva, se Motioner nedan). Formuläret finns längst ned på behandlingen. Partiet kan också rättas från sammanträdet, för alla i närvarolistan. Rättelsen kräver en motivering, till exempel var i protokollet uppgiften står.

Statusflödet är utkast → granskad → publicerad (kravspec 18). En utgivare som inte skrev rättelsen granskar och publicerar den under fliken Rättelser. Det gäller också den som har båda rollerna. Redaktören kan ändra och ta bort sitt eget utkast. En granskad eller publicerad rättelse ändras inte på plats (#74): redaktören skapar en ny version från den, förifylld med värdet och var felet finns och med en motivering till ändringen. Den nya versionen går igenom granskning och publicering som vanligt, och en annan person med rollen utgivare godkänner den. När den publiceras ersätter den den gamla, som får status ersatt och bevaras. Bara en ny version åt gången kan vänta på granskning. En rättelse utan valet av var felet finns kompletteras på samma sätt, och avvikelsesidan länkar redaktören dit. En utgivare kan återkalla en publicerad rättelse direkt, med obligatorisk motivering (status återkallad). Då gäller tolkningen igen. Fliken Rättelser visar ersatta och återkallade versioner som historik, och läsaren ser tidigare publicerade versioner när markeringen fälls ut. En ny publicerad rättelse av samma uppgift ersätter den tidigare. API: `POST /api/rattelser/{id}/versioner` med `{nytt, motivering, felet_i}` och `POST /api/rattelser/{id}/aterkallelse` med `{motivering}`. Alla listor (statistik, ärenden, motioner, återkommande och kommande ärenden, jämförelsen med sammanträdesplanerna) läser behandlingarna med publicerade rättelser genom `behandlingar.py`. En publicerad rättelse av en rubrik eller ett diarienummer räknar om kopplingarna direkt (ADR-0003).

Redaktören anger i varje rättelse var felet finns (#74): **i protokollet** (protokollet saknar eller anger fel uppgift) eller **i inläsningen** (plattformen läste eller tolkade fel). Valet är obligatoriskt. Saknas partiet i närvarolistan är förvalet "i protokollet". Utgivaren ser valet när rättelsen granskas, och redaktören kan ändra det i sitt utkast. Ett protokoll med minst en publicerad rättelse av fel i protokollet märks *Innehåller felaktigheter* på sammanträdessidan och i protokollistan, med länk till listan över felaktigheterna under Avvikelser (`felaktigheter` i API:t för sammanträdena). Rättelser av fel i inläsningen ger ingen markering. Rättelser från före #74 saknar valet, visas som *Inte angivet* och ger ingen markering förrän det har angetts.

Rättelsen sparas bredvid tolkningen och läggs på när uppgiften läses. Därför bevaras den vid en ny insamling och vid omtolkning. Den pekar ut uppgiften med sammanträde och paragraf, och med namn och votering för en röst. Läsaren ser den rättade uppgiften på behandlingen, sammanträdet och ärendet, med markeringen "Rättad av redaktionen" och vad tolkningen sa. Röstsiffrorna per parti räknas med den rättade rösten. Ledamotssidorna visar också rättade partier. Sökningen och kopplingen av ärenden använder tolkningen.

API:t: `GET /api/rattelser?status=` (redaktör eller utgivare), `POST /api/rattelser`, `PATCH` och `DELETE /api/rattelser/{id}` (redaktören som skrev utkastet), `POST /api/rattelser/{id}/granskning` och `/publicering` (utgivare). Granskning, publicering, återkallelse och kassering kräver `versionsmarkor`, som följer med varje rättelse i svaren. Har rättelsen ändrats sedan den hämtades svarar API:t 409 med `kod: "andrad"` (#330). Testinloggningen tar flera roller, t.ex. `/api/auth/test/redaktor+utgivare`.

## Granskade protokoll

En redaktör eller utgivare kan markera ett helt protokoll som granskat (#176), efter att ha jämfört tolkningen med protokollet utan att hitta några fel. En person räcker, eftersom tolkningen är plattformens arbete och inte en människas. Läsaren ser *Granskad av redaktionen ÅÅÅÅ-MM-DD* i stället för *Automatiskt tolkad, ej granskad*, med *· läst med OCR* för ett protokoll läst med OCR. Listan över sammanträden visar *Granskad*. Vem som granskade visas bara för redaktionen.

- Protokollet går inte att granska när det har rättelser som är utkast eller väntar på publicering. Avvikelserna i protokollet visas som en varning men stoppar inte granskningen. Ett protokoll som inte kunde tolkas kan inte granskas.
- En redaktör eller utgivare kan ta tillbaka granskningen med en motivering.
- Granskningen upphör om en omtolkning ändrar någon uppgift. Regeln är ett fingeravtryck (sha256) av tolkningen: det sparas när protokollet granskas och räknas om efter varje tolkning. Fingeravtrycket täcker sammanträdets datum, tider, plats och tolkningsstatus, sittningarna, närvarolistan och behandlingarna med yrkanden, reservationer, hänvisningar, voteringar och röster. Avvikelserna, tidpunkten för tolkningen, sidorna med olästa tabeller (#321) och rättelserna ingår inte. Skälen för återremiss (#347) ingår bara i granskningar som gjorts efter att de började läsas (`skal_ingar`), så ett nytt skäl avslutar inte en äldre granskning. En ny kolumn i tabellerna ska undantas, annars upphör alla granskningar vid nästa omtolkning. Redaktionen ser då *Tolkningen har ändrats efter granskningen*. Ändrar omtolkningen ingenting ligger granskningen kvar. `python -m app.tolka_om` skriver ut vilka granskningar som upphör, också med `--prov`.

Varje granskning är en rad i `protokollgranskning`, och raderna är loggen med person och datum för granskningen, återtagandet och motiveringen. API: `GET`/`POST /api/sammantraden/{id}/granskning` och `POST /api/sammantraden/{id}/granskning/aterkallelse`, bara för redaktör och utgivare. `granskad` i API:t för sammanträdena är datumet, eller null.

## Protokollsammanställning

Sammanträdessidan har ett kort högst upp med vad som hände på sammanträdet (#195), och listan över sammanträden har en kompakt rad: *4 ärenden · 2 beslut · 1 förslag vidare*, med chips för Votering, Reservation och Oenighet, eller *Enigt*. Sammanträdessidan har också rutan *I korthet* (#293) med paragraferna som har oenighet, återremiss eller bordläggning. Allt räknas i `protokollsammanstallning.py` ur tolkningen med publicerade rättelser, och reglerna står där. Listan räknas med ett fast antal frågor, oavsett hur många sammanträden den har.

- **Ärenden** är paragraferna utan formalia, informationsärenden och samlingspunkter. **Beslut** och **förslag vidare** räknas för sig med `arenden.forslag_till` (#182). En paragraf utan beslut räknas inte.
- **Oenighet**: paragrafer med märkningen Oenighet, antal voteringar och antal reservationer med partierna i alfabetisk ordning.
- **Beslutsgång**: återremitterade, bordlagda, anmälda jäv och nya motioner, medborgarförslag och interpellationer. **Sammanträdet**: längd (när både start- och sluttid finns), beslutande, tjänstgörande ersättare och informationsärenden.
- **Skickas vidare** listar förslagen vidare per organ, med länk till Kommande ärenden. **Kallelsen mot protokollet** räknar punkterna i kallelsen som inte behandlades (#121).
- Varje tal på kortet visar bara sina paragrafer i listan nedanför, och valet står i URL:en (`visa=`). Listan över sammanträden filtreras på märkning (`markning=`).
- Kortet har samma markering som protokollet (#176). Ett protokoll som inte kunde tolkas har ingen sammanställning: sidan säger det och listan visar ett streck.

API: `sammanstallning` i `GET /api/sammantraden/{id}` (med `filter`, paragraferna bakom varje tal) och i kort form i `GET /api/sammantraden`.

## Statistik

Fliken Statistik visar hur många behandlingar protokollen innehåller per år, organ och behandlingstyp, för ett valt organ och årsintervall (till exempel 2024–2025 eller 2025–2025). Organ och år speglas i adressen. Diagrammet staplar typerna per år, tabellen visar år och organ, och tabellen går att ladda ned som CSV.

Typen läses ut med regler ur rubrik och beslut (`behandlingstyper.py`), i den här ordningen:

| Typ | Regel |
|---|---|
| Motion | Rubriken börjar med "Motion", "Svar på motion" eller "Svar på remiss angående motion" |
| Medborgarförslag | Rubriken börjar med "E-förslag" eller "Medborgarförslag". I Härnösand heter medborgarförslag e-förslag |
| Formalia | Val av justerare, dagordning, föredragningslista, "Eventuellt tillkommande ärende", "Tillkommande motioner, interpellationer och frågor", "Övrigt" |
| Interpellation eller fråga | Interpellationer, "Korta frågor", allmänhetens frågestund, inkomna frågor |
| Informationsärende | Informationsärenden, ärenden för kännedom, anmälda delegationsbeslut, delgivningar, meddelanden, "… rapporterar", eller ett beslut som bara lägger något till handlingarna |
| Förslag till annat organ | Beslutet börjar med att organet föreslår ett annat organ ("Kommunstyrelsen föreslår kommunfullmäktige besluta") |
| Beslut | Annars, när beslutstexten säger att organet beslutar |
| Kunde inte klassas | Ingen regel passar och beslutstext saknas |

Typen räknas fram när behandlingen läses, ur rubrik och beslut efter eventuella rättelser, och kan själv rättas. **Överförmyndarnämnden räknas inte in när alla organ räknas** (#355), eftersom den är gemensam med Kramfors kommun. Det gäller Statistik (även motioner och återkommande ärenden), Topplistor och Voteringar. API:t anger det i `utanfor`, och sidan säger det. Nämnden går att välja för sig, utom i Topplistor som inte har något val av organ. Listorna Avvikelser och Protokollavvikelser har kvar nämnden, eftersom de visar enskilda protokoll och inte jämför organ. En paragraf med sekretess blir "Kunde inte klassas" när rubriken inte räcker.

Underlaget redovisas bredvid siffrorna: antalet sammanträden, protokoll som inte gick att tolka (deras behandlingar saknas), sammanträden som bara finns som paragrafprotokoll och protokoll utan datum. Finns sådana visas "Ofullständigt underlag".

Varje typ i nyckeltalen och teckenförklaringen går att välja. Då listas behandlingarna bakom siffran, med länk till varje behandling, och typen speglas i adressen (`typ=motion`).

API:t: `/api/statistik/behandlingar?fran=&till=&organ=` och `/api/statistik/behandlingar/{typ}?fran=&till=&organ=` (typen eller `okand`). Utan år gäller hela arkivet. Startår efter slutår ger 422.

### Motioner och medborgarförslag

En motion följs genom ärendespårningen (`motioner.py`):

- **Väckt**: kommunfullmäktiges beslut att överlämna motionen till kommunstyrelsen för beredning. Motioner som väcks i samlingspunkten "Tillkommande motioner, interpellationer och frågor" kopplas med diarienumret i beslutet ("Motion – Titel (KS2022-206)"), annars med rubriken. En koppling på rubriken visas som förslag (≈).
- **Remissvar** i nämnderna har ofta nämndens eget diarienummer. Ett sådant ärende utan behandling i fullmäktige kopplas till den motion som har mest lik rubrik och väcktes före. Kopplingen visas som förslag.
- **Besvarad**: fullmäktiges beslut i sak. Utfallet läses ur beslutet: delvis bifall (flera att-satser eller "delvis"), avslag, bifall, besvarad, annars annat beslut. Återremiss och bordläggning besvarar inte motionen men räknas.
- **Motionärer**: personerna eller partiet före "har lämnat in en motion" (och liknande) under Bakgrund, Sammanfattning eller Ärendebeskrivning. "X och Y (SD)" ger båda partiet SD. Saknas motionär eller har tolkningen läst fel kan en redaktör eller en utgivare rätta motionärerna i motionstabellen (#78). Rättelsen anger hela listan: personer ur ledamotsregistret (namnvarianter är ihopslagna, och namnet blir personens huvudnamn) och deras parti, eller ett parti utan namn när en partigrupp står bakom motionen. Partiet förifylls ur personens närvaro vid sammanträdet där motionen väcktes, annars härlett som för närvarolistan (`gallande_uppgifter.parti_vid`), och källan visas. Rättelsen hör till ärendets behandling i fullmäktige där motionen väcktes, annars till ärendets första behandling, och följer samma flöde som andra rättelser. Publicerade motionärer visas med rättelsemarkering och länk till personsidan, och partifördelningen räknas med dem. Redaktören har filtret *Motioner utan motionär*. API: `GET /api/motionarer/parti?person_id=…&sammantrade_id=…`, och rättelsen med `falt: "motionarer"`.
- **Ledtid**: dagar från väckt till besvarad. Över ett år, obesvarad eller besvarad, markeras (kommunallagen 5 kap. 35 §).

Väckta räknas på året de väcktes och besvarade på året de besvarades. Ett medborgarförslag (e-förslag) besvaras av nämnden eller kommunstyrelsen. När det lämnades står inte i protokollen, så tiden räknas från den första behandlingen.

API:t: `/api/statistik/motioner?fran=&till=&organ=`.

### Återkommande ärenden

Ett ärende är återkommande när minst två av dess behandlingar, vid olika sammanträden, ligger inom urvalet (år och organ). Samlingspunkter räknas inte. Ärendena sorteras efter antal behandlingar. Återremisser ("återremittera", "remitteras åter") och bordläggningar ("bordlägga", "bordläggs") läses ur besluten och räknas per ärende. Kopplingar som bara är föreslagna ingår inte i ärendet, men antalet visas med ≈ (`aterkommande.py`).

API:t: `/api/statistik/aterkommande?fran=&till=&organ=`.

## Filter och sökning

Vyn Politik och beslut filtrerar sammanträdena på organ och år och söker bland behandlingarna på rubrik eller diarienummer. Allt speglas i adressen, så en vy går att dela. API:t: `/api/sammantraden?organ=&ar=` och `/api/behandlingar?q=&organ=&ar=&datum=` (med ett datum behövs ingen söktext, högst 200 träffar, senaste först).

## Inspelningar och test

Inspelningarna har två protokoll per sida och årsmapp (`PROTOKOLL_URVAL=2`), så att de hålls små. Testerna och utvecklingsservern med `--inspelningar` sätter samma urval. I överförmyndarnämndens och valnämndens inspelade sidor är listorna nedkortade till de protokoll och kallelser som finns inspelade (#355). Protokoll där en enskild kan pekas ut, till exempel med aktnummer, används inte som inspelning eller fixtur. Testerna av kommunfullmäktiges protokoll för 2026 läser hela organets sida utan arkivet.
