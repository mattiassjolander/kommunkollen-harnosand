<!--
Användarmanualen för redaktionen (#241). Visas på /redaktion/hjalp, bara för redaktörer och utgivare.
Skriv utifrån koden och docs/*.md, GLOSSARY.md och docs/adr/, och använd ordlistans termer.
Länka bara till plattformens egna sidor (sökvägar som börjar med /). Inga e-postadresser eller andra hemligheter.
Skärmbilderna tas med Playwright mot testdata: SKARMBILDER=1 npx playwright test hjalp (i frontend/).
-->

Manualen beskriver hur redaktionen arbetar i Kommunkollen: vem som gör vad, vad varje sida under Redaktion används till och vad som kräver administratören. Begreppen är desamma som i plattformens ordlista. Skärmbilderna är tagna mot testdata.

## Roller och granskningsflödet

Kommunkollen har tre roller.

| Roll | Vad rollen gör |
|---|---|
| Läsare | Läser det som är publicerat. Läsningen är öppen utan inloggning. |
| Redaktör | Registrerar och redigerar: skriver rättelser, bekräftar kopplingar och namnvarianter, registrerar partitillhörighet och rättar budgetutkast. |
| Utgivare | Godkänner en redaktörs registrering för publicering, och kan återkalla och kassera. |

En person kan ha både rollen redaktör och rollen utgivare. Rollen utgivare är inte samma sak som ansvarig utgivare, som är den person som bär det juridiska ansvaret enligt utgivningsbeviset.

Du loggar in med Google via **Logga in** längst ner i sidomenyn. Bara konton som en utgivare har lagt in under [Redaktionen](/redaktion/redaktionen) kommer in, och där står också rollerna. En ändring gäller direkt.

### Utkast, granskad och publicerad

Allt som redaktionen registrerar går samma väg:

1. **Utkast.** En redaktör registrerar uppgiften, eller en skill läser in den. Utkastet syns bara för redaktionen, och redaktören kan ändra och ta bort sitt eget utkast.
2. **Granskad.** En utgivare kontrollerar uppgiften mot källan och markerar den som granskad.
3. **Publicerad.** En utgivare publicerar den, och läsaren ser den.

**Ingen godkänner sin egen registrering.** En utgivare som har skrivit, läst in eller ändrat en uppgift kan inte granska eller publicera den. Det gäller också den som har båda rollerna. Sidan visar då "Din egen rättelse. En annan utgivare godkänner den." eller en liknande text. Regeln kommer ur principen att AI föreslår och en människa bekräftar: inget som plattformen eller en skill har tagit fram publiceras förrän en redaktör har bekräftat det och en utgivare har godkänt det.

**Ett godkännande gäller den version du såg.** Har uppgiften ändrats sedan du öppnade den, av en redaktör eller av en ny inläsning, går den inte att granska, publicera, återkalla eller kassera. Sidan säger "Uppgiften har ändrats sedan du öppnade den. Läs igenom den igen." och visar den nya versionen. Knappen gäller därefter den. En batch med partitillhörigheter nekas i sin helhet om någon period har ändrats, och beskedet anger vilka personer det gäller.

**Två redaktörer samtidigt.** Samma sak gäller när du sparar ett budgetutkast eller planförutsättningar som någon annan har ändrat. Det du har skrivit finns kvar i formuläret, och den sparade versionen visas ovanför. Spara igen för att ersätta den med dina uppgifter, eller utgå från den sparade.

### Ändra, återkalla och kassera

- **Ny version.** En granskad eller publicerad uppgift ändras inte på plats. Redaktören skapar en ny version, som går igenom granskning och publicering och ersätter den gamla när den publiceras. Läsaren ser markeringen *Ändrad efter publicering* och kan öppna den förra versionen. Bara en ny version åt gången kan vänta på granskning.
- **Återkalla.** En utgivare tar bort en publicerad uppgift från visning, med en motivering, därför att den innehåller fel. Läsaren ser en notis om att uppgiften är tillbakadragen för rättning.
- **Kassera.** En utgivare tar bort ett utkast eller en granskad uppgift som inte ska publiceras, till exempel en dubblett, med en motivering. Det är inget godkännande, så utgivaren får kassera sin egen registrering. Den kasserade uppgiften finns kvar i historiken.

Ersatta, återkallade och kasserade versioner visas som historik på redaktionssidorna.

## Redaktionens sidor

Sidorna finns under **Redaktion** i sidomenyn, i grupperna Granska, Registrera och Konfiguration. Siffran vid en sida är antalet som väntar.

| Sida | Används till | Vem ser sidan |
|---|---|---|
| [Rättelser](/redaktion/rattelser) | Granska och publicera rättelser av automatiskt tolkade uppgifter | Redaktör och utgivare |
| [Kopplingar](/redaktion/kopplingar) | Bekräfta eller avvisa kopplingsförslag mellan behandlingar | Redaktör |
| [Namnvarianter](/redaktion/namnvarianter) | Slå ihop namn som är samma person | Redaktör |
| [Partitillhörighet](/redaktion/partitillhorighet) | Fastställa en persons parti för en period | Redaktör och utgivare |
| [Motstridigheter](/redaktion/motstridigheter) | Granska förslag till motstridigheter i styrande dokument | Redaktör och utgivare |
| [Processer](/redaktion/processer) | Lägga till och granska processer ur styrande dokument | Redaktör och utgivare |
| [Revisionen](/redaktion/revision) | Granska och publicera analyser av revisionens granskningar | Redaktör och utgivare |
| [Att anmäla](/redaktion/att-anmala) | Följa upp protokollavvikelser som kan anmälas till kommunen | Redaktör och utgivare |
| [Lagvarningar](/redaktion/lagvarningar) | Bedöma uppgifter som kan avvika från kommunallagen | Redaktör och utgivare |
| [Tidningsartiklar](/redaktion/tidningsartiklar) | Granska och publicera länkar till tidningsartiklar | Redaktör och utgivare |
| [Sammanträdesplaner](/redaktion/sammantradesplaner) | Jämföra planerna på webbsidan med organens beslut | Redaktör |
| [Budgetutkast](/redaktion/budgetutkast) | Kontrollera, rätta och publicera planförutsättningar, budgetförslag och budget och utfall | Redaktör och utgivare |
| [Redaktionen](/redaktion/redaktionen) | Lägga till, ändra och ta bort konton, roller och jävsdeklarationer | Utgivare |
| [Inloggningar](/redaktion/inloggningar) | Se vem som har loggat in och när | Utgivare |

En del redaktionellt arbete görs på de vanliga sidorna, där redaktionen ser extra rutor: rättelseformuläret längst ner på en behandling, rutan Tidningsartiklar på ett sammanträde och en behandling, granskningen av protokollet och lagvarningarna på sammanträdet och behandlingen, sammanslagning och partiperioder på en ledamots sida och kön och födelseår under [Sammansättning](/politik/sammansattning).

### Nytt sedan senast

När du har loggat in visar klockan i sidhuvudet, notisikonen, hur många saker som är nya. Klicka på den för att se **Nytt sedan senast**: vad som har hänt sedan din förra inloggning: sammanträden med nytt protokoll, kallelser, beslut, voteringar, nyheter från kommunen och det som redaktionen har publicerat, till exempel tidningslänkar. Som redaktör eller utgivare ser du också nya förslag som väntar i redaktionen och nya lagvarningar. Panelen visar de tre senaste i varje grupp, och **Visa allt nytt** öppnar en sida med allt. Klicka **Rensa alla** när du har sett det, så visas bara det som kommer efter det. Att öppna panelen eller sidan rensar ingenting.

## Rättelser

En rättelse är en redaktörs ändring av en automatiskt tolkad uppgift, med en motivering. Tolkningen ändras inte. Rättelsen sparas bredvid den och läggs på när uppgiften visas, så den finns kvar vid nästa insamling och vid omtolkning. Läsaren ser den rättade uppgiften med markeringen "Rättad av redaktionen" och kan se vad tolkningen sa.

Det här kan rättas: en behandlings rubrik, beslut, diarienummer och typ, en röst i en votering, partiet för en person i närvarolistan och en motions motionärer.

![Formuläret Rätta en uppgift längst ner på en behandling](/api/redaktion/hjalp/bilder/rattelseformular.png)

### Så skriver du en rättelse (redaktör)

1. Öppna behandlingen under Politik och beslut → Sammanträden → sammanträdet → paragrafen.
2. Längst ner på sidan, under **Rätta en uppgift**, välj uppgiften och skriv det rättade värdet.
3. Ange **var felet finns**: *i protokollet* (protokollet saknar eller anger fel uppgift) eller *i inläsningen* (plattformen läste eller tolkade fel). Valet är obligatoriskt.
4. Skriv en motivering, till exempel var i protokollet uppgiften står.
5. Välj **Spara som utkast**. Rättelsen hamnar under [Rättelser](/redaktion/rattelser).

Partiet kan också rättas från sammanträdet, för alla i närvarolistan, under *Rätta parti i närvarolistan*. Motionärerna rättas på motionens behandling, och de kan också skrivas av en utgivare.

### Så publicerar du en rättelse (utgivare)

1. Öppna [Rättelser](/redaktion/rattelser). Rättelserna är grupperade efter status.
2. Jämför tolkningen, det rättade värdet och motiveringen med originalprotokollet.
3. Välj **Markera som granskad** och sedan **Publicera**.

### Vanliga fall

- **Felet är i själva protokollet.** Välj *i protokollet*. När rättelsen är publicerad märks protokollet *Innehåller felaktigheter* och rättelsen står i listan över felaktigheter under [Avvikelser](/politik/avvikelser). Ett fel i inläsningen ger ingen markering.
- **En publicerad rättelse är fel.** Redaktören skapar en ny version från den. Är den fel och ska bort direkt återkallar utgivaren den med en motivering, och tolkningen gäller igen.
- **Två rättelser av samma uppgift.** En ny rättelse av en uppgift som redan har en väntande rättelse avvisas. Kassera dubbletten.
- **En publicerad rättelse av en rubrik eller ett diarienummer** räknar om kopplingarna mellan behandlingarna direkt.

## Granska ett protokoll

En redaktör eller utgivare kan markera ett helt protokoll som granskat, efter att ha jämfört tolkningen med protokollet utan att hitta några fel. En person räcker, eftersom tolkningen är plattformens arbete. Läsaren ser då *Granskad av redaktionen* med datumet i stället för *Automatiskt tolkad, ej granskad*, men inte vem som granskade.

![Rutan Granskning för redaktionen på ett sammanträde](/api/redaktion/hjalp/bilder/protokollgranskning.png)

1. Öppna sammanträdet och rutan **Granskning för redaktionen**.
2. Jämför närvarolistan, paragraferna med beslut, yrkanden, voteringar och reservationer med originalprotokollet.
3. Rätta det som är fel med rättelser och vänta tills de är publicerade. Ett protokoll med rättelser som inte är publicerade kan inte granskas.
4. Kontrollera avvikelserna som rutan visar. De stoppar inte granskningen.
5. Välj **Markera protokollet som granskat**.

Granskningen upphör om en omtolkning ändrar någon uppgift, och rutan visar *Tolkningen har ändrats efter granskningen*. Granska då protokollet igen. En granskning kan tas tillbaka med en motivering.

## Kopplingar

En koppling betyder att två behandlingar hör till samma ärende, på grund av samma diarienummer, en hänvisning i beslutsunderlaget eller samma motionstitel. De säkra kopplingarna görs automatiskt. Kopplingar som plattformen inte kunnat göra säkert blir kopplingsförslag, och de ingår inte i ärendet förrän en redaktör har bekräftat dem.

![Kopplingsförslag med knapparna Bekräfta koppling och Avvisa](/api/redaktion/hjalp/bilder/kopplingar.png)

1. Öppna [Kopplingar](/redaktion/kopplingar), fliken **Förslag**.
2. Läs skälet till förslaget och öppna behandlingarna om det behövs.
3. Välj **Bekräfta koppling** om behandlingarna hör till samma ärende, annars **Avvisa**.

Flikarna *Bekräftade* och *Avvisade* visar tidigare kopplingsbeslut med vem som beslutade och när. Ett beslut ändras med **Ändra beslut** och en motivering, och alla beslut sparas i kopplingens historik. Kopplingar beslutas av en redaktör och går inte via en utgivare.

### Detaljplaner

Under rubriken *Detaljplaner* på [Kopplingar](/redaktion/kopplingar) står förslagen att koppla en detaljplan eller ett planprogram till en behandling. Skälet står på kortet: samma diarienummer, planens namn i rubriken eller fastighetsbeteckningen i rubriken. Namn och fastighetsbeteckning föreslås bara när rubriken handlar om en plan, till exempel *Detaljplan för …* eller *Planprogram …*. Bekräfta om behandlingen gäller planen. En bekräftad koppling visas på planens sida under [Detaljplaner](/politik/detaljplaner) och på behandlingen. Beslutet ändras på samma sätt som för andra kopplingar.

### Revision

Under rubriken *Revision*, längst ned på [Kopplingar](/redaktion/kopplingar), står behandlingar som ser ut att vara en nämnds svar på en av revisionens granskningar. Skälet står på kortet: granskningen nämns i rubriken eller i beslutet.

1. Öppna behandlingen och kontrollera att nämnden svarar på just den granskningen. Samma titel kan återkomma olika år.
2. Välj **Bekräfta koppling** om det stämmer, annars **Avvisa**.

Flera nämnder kan svara på samma granskning, och en nämnd kan svara flera gånger, till exempel med en komplettering. Bekräfta varje svar för sig. En bekräftad koppling visas på granskningens sida under [Revision](/politik/revision) och på behandlingen. Tills dess ser läsarna bara att ett möjligt svar granskas av redaktionen.

Står det *rapporten finns inte på kommunens sida* på kortet bygger granskningen bara på protokollet, och den blir synlig för läsarna först när kopplingen är bekräftad. Läggs rapporten upp senare kommer ett nytt förslag till den. När det bekräftas avvisas den gamla kopplingen automatiskt, så att svaret bara står på ett ställe.

## Namnvarianter

Samma ledamot kan skrivas på flera sätt i protokollen. Namn som bara skiljer sig i bindestreck eller mellanslag slås ihop automatiskt. Andra skillnader, som ett mellannamn eller en annan stavning, blir förslag: samma förnamn och efternamn eller en liten skillnad i stavningen, samma parti och aldrig i samma närvarolista.

1. Öppna [Namnvarianter](/redaktion/namnvarianter).
2. Jämför namnen, partiet och sammanträdena.
3. Välj **Slå ihop** om det är samma person, annars **Avvisa**. Namnet som förekommer oftast blir huvudnamn. Ett avvisat förslag kommer inte tillbaka.

En redaktör kan också slå ihop namn för hand och dela upp en sammanslagning, på ledamotens sida under Politik och beslut → Ledamöter. En automatisk sammanslagning delar aldrig upp det en redaktör har slagit ihop, och slår aldrig ihop det en redaktör har delat upp.

## Partitillhörighet

Partiet vid ett sammanträde tas från protokollet. Många närvarolistor saknar parti, och när protokollet anger fel parti skulle varje förekomst behöva rättas för sig. Redaktionen kan därför fastställa en persons parti, eller partilös, för en period: från och med ett datum och till och med ett datum eller tills vidare, med en motivering. En publicerad period gäller före protokollets uppgift men efter en rättelse av en enskild förekomst. Läsaren ser "Fastställt av redaktionen" och vad protokollet anger.

![Sidan Partitillhörighet med listan över personer, filtrerad på dem som saknar fastställd period](/api/redaktion/hjalp/bilder/partitillhorighet.png)

Listan *Personer* överst visar vilka som saknar fastställd period, har krockar eller väntar på granskning.

### Från förslagen (redaktör)

1. Öppna [Partitillhörighet](/redaktion/partitillhorighet) och avsnittet **Förslag**. Förslagen räknas fram ur partiet som närvarolistorna anger, för personer som ännu inte har någon period.
2. Välj förslagen som stämmer. Skriv en gemensam motivering, eller en egen för ett förslag.
3. Välj **Spara som utkast**. Förslagen blir utkast i en batch.

### För en person (redaktör)

Öppna personens sida under Politik och beslut → Ledamöter och avsnittet *Fastställd partitillhörighet*. Ange partiets förkortning, eller - för partilös, och datumen. Lämna slutdatumet tomt för tills vidare.

### Publicera (utgivare)

En batch kan granskas och publiceras på en gång eller rad för rad. En batch publiceras helt eller inte alls. Två publicerade perioder för samma person får inte överlappa, och det kontrolleras när perioden registreras och när den publiceras.

### Vanliga fall

- **Krock.** Ett sammanträde där närvarolistan uttryckligen anger ett annat parti än personens period. Perioden gäller, men krocken visas under *Krockar* tills den är bekräftad. Bekräfta den med var felet finns, så blir den en rättelse av partiet som går igenom samma granskning. Ett sammanträde där protokollet saknar parti är ingen krock.
- **En rättelse och en period anger olika parti.** En publicerad rättelse av partiet gäller före en publicerad period. Skiljer de sig åt visas det också under *Krockar*, med länk till båda. Raden går inte att bekräfta. Ändra eller återkalla den som är fel, så försvinner raden när de stämmer överens.
- **Ett riktigt partibyte.** Välj *Det är ett partibyte – ändra perioderna* och registrera en ny version av perioden med slutdatum, och en ny period för det nya partiet.
- **En period är fel.** Ändra den genom en ny version. Ska den bort direkt återkallar utgivaren den, och protokollens uppgifter gäller igen.

## Att anmäla

Plattformens kontroller hittar uppgifter i ett protokoll som inte stämmer med andra uppgifter i samma protokoll: röster som inte går ihop med antalet beslutande, olika parti för samma person, en ersättare för någon som själv är beslutande, paragrafer som saknas eller upprepas, parti som saknas i närvarolistan och namn som stavas olika. De är protokollavvikelser, möjliga fel i källan som kan anmälas till kommunen. Det som tolkningen inte kunde läsa är tolkningens avvikelser och står i stället under [Avvikelser](/politik/avvikelser).

![Sidan Att anmäla med filter och protokollavvikelser](/api/redaktion/hjalp/bilder/att-anmala.png)

1. Öppna [Att anmäla](/redaktion/att-anmala) och filtrera på organ, år, typ och status.
2. Öppna originalprotokollet från avvikelsen och kontrollera den.
3. Välj **Ändra status**: *anmäld till kommunen*, *rättad av kommunen* eller *inte ett fel*, med datum och anteckning. Statusen finns kvar vid omtolkning.
4. För att anmäla: öppna **Sammanställning till nämndsekreteraren** vid sammanträdet, välj **Kopiera** och skicka texten till kommunen. Sätt sedan statusen *anmäld till kommunen*.

När kommunen publicerar ett nytt protokoll där uppgifterna stämmer märks avvikelsen *Reviderad av källan*. En protokollavvikelse som du har bekräftat kan rättas med en rättelse där felet finns i protokollet.

## Lagvarningar

En lagvarning visar att uppgifterna tyder på att något *kan* avvika från en bestämd paragraf i kommunallagen. Plattformen gör ingen rättslig bedömning, och varningen kan bero på en ofullständig uppgift. Kontrollerna är regelbaserade och körs efter varje insamling och omtolkning:

- **Jävig ledamot röstar** (5 kap. 47 §, nämnder 6 kap. 30 §): närvarolistan anger en ledamot som jävig i en paragraf, och voteringslistan anger en röst från samma ledamot i paragrafen.
- **Högst hälften av ledamöterna närvarande** (5 kap. 45 §): närvarolistan anger högst hälften så många beslutande som kommunfullmäktige har ledamöter enligt Valmyndigheten. Nämnderna kontrolleras inte, eftersom deras antal ledamöter saknas.
- **Motion inte besvarad inom ett år** (5 kap. 35 §): en motion som fullmäktige överlämnade för beredning har inte besvarats inom ett år, eller besvarades senare. Plattformen ser inte om fullmäktige har fått en anmälan om att motionen inte kunde beredas i tid.

Det som inte säkert har lästs in kontrolleras inte, till exempel ett protokoll som läses med OCR eller en närvarolista som tolkningen har flaggat.

1. Öppna [Lagvarningar](/redaktion/lagvarningar) och filtrera på lagrum, organ och status. Lagvarningarna syns också i en ruta på sammanträdet och paragrafen, bara för redaktionen.
2. Läs förklaringen och öppna underlaget: sammanträdet, paragrafen och sidan i protokollet.
3. Välj **Ändra status** (redaktör): *bedömd som avvikelse*, *inte en avvikelse* eller *anmäld*, med datum och anteckning. Statusen finns kvar vid omtolkning. En varning med status som kontrollen inte längre hittar står kvar med texten att den inte längre hittas.

Lagvarningar visas aldrig för läsare. En bedömning som ska publiceras går genom samma flöde som annat innehåll: utkast, granskad och publicerad.

## Tidningsartiklar

Tidningarna samlas inte in automatiskt. En redaktör lägger till en länk till en tidningsartikel på det sammanträde eller den behandling som artikeln handlar om, och länken går igenom samma flöde som en rättelse.

### Så lägger du till en länk (redaktör)

1. Öppna behandlingen, eller sammanträdet om artikeln handlar om hela mötet.
2. Välj **Lägg till en tidningsartikel** i rutan Tidningsartiklar.
3. Klistra in artikelns adress och skriv titeln som den står i tidningen, källan (tidningens namn) och artikelns datum.
4. Välj **Spara som utkast**.

Samma artikel kan bara läggas till en gång på samma ställe. Har du skrivit fel tar du bort ditt utkast under [Tidningsartiklar](/redaktion/tidningsartiklar) och lägger till länken igen.

### Så publicerar du en länk (utgivare)

Under [Tidningsartiklar](/redaktion/tidningsartiklar) väljer du **Markera som granskad** och sedan **Publicera**. Kontrollera att adressen går till artikeln och att titel och datum stämmer. Ingen godkänner sin egen länk. En publicerad länk visas på sammanträdet eller behandlingen, och en länk på en behandling också på ärendet. **Kassera** tar bort ett utkast eller en granskad länk som inte ska publiceras, och **Återkalla** tar bort en publicerad länk. Båda kräver en motivering.

## Sammanträdesplaner

[Sammanträdesplaner](/redaktion/sammantradesplaner) visar planerna så som de står på kommunens webbsidor för organen, med ändringarna som versioner. Varje plan jämförs med organets beslut om sammanträdesplanen i protokollet, och skillnaderna visas här.

- **Webbsidan stämmer med beslutet.** Inget behöver göras.
- **Skillnader mellan webbsidan och beslutet.** Kontrollera datumen i protokollet. En skillnad kan vara ett senare beslut om ändrade datum eller ett fel på webbsidan.
- **Ingen plan på webbsidan än.** Sammanträdena kommer från organets beslut i protokollet och ersätts när kommunen publicerar tabellen.
- **Okänd text.** En rad i tabellen som insamlingen inte kunde läsa. Den visas med texten så att den kan kontrolleras.

Sidan är till för kontroll. Planerna hämtas av insamlingen och ändras inte här.

## Budgetutkast

[Budgetutkast](/redaktion/budgetutkast) samlar det som har lästs in och väntar på publicering: planförutsättningar, partiernas budgetförslag och budget och utfall. Varje värde har en källa med länk till sidan i originalet.

![Sidan Budgetutkast med planförutsättningarna och kontrollsummorna](/api/redaktion/hjalp/bilder/budgetutkast.png)

### Kontrollera och rätta (redaktör)

1. Kontrollera varje siffra mot sidan i originalet.
2. Titta på kontrollsummorna: det angivna beloppet minus summan av posterna. ±0 betyder att tabellen går ihop.
3. Rätta ett budgetförslag med **Rätta**. En ram kan anges i mnkr eller som förändring mot planförutsättningarna. Lägg till åtgärderna under varje ram, nära originalets text, och kryssa i **Avläst** när förslaget inte anger några åtgärder för nämnden. Läs av investeringarna per nämnd på samma sätt, med investeringsprojekten under varje nämnd och förslagets totalsumma, och kryssa i **Investeringarna är avlästa** när förslaget inte ändrar dem. Utan krysset visas "Investeringarna är inte avlästa" för läsaren.
4. Ange behandlingen där förslaget ställdes: organ, datum och paragraf. Yrkandet och voteringarna kopplas sedan automatiskt ur protokollet.
5. Fyll i summeringen: samma frågor för alla förslag, nära texten och utan värdering, med sidorna där det står.

Planförutsättningar och budget och utfall rättas i filen och läses in igen.

### En ny årsplan för samma budgetår

Ett budgetår kan ha flera budgetbehandlingar, till exempel när en ny majoritet lägger fram en ny årsplan efter ett val. Förslagen i den nya behandlingen står med **Budgetbehandling** och namnet på undermappen, till exempel *november*. Den nya årsplanen läses in som ett vanligt förslag som inte är antaget. När fullmäktige har antagit den skapar redaktören en ny version av den med fullmäktiges behandling som motivering, kryssar i **Antagen** och sparar. När den är publicerad blir den den gällande årsplanen, och den tidigare märks "Tidigare årsplan". Inget byts automatiskt efter ett datum.

### Publicera (utgivare)

En utgivare som inte har läst in eller ändrat uppgifterna väljer **Granska** och sedan **Publicera**. Ändras ett granskat förslag blir det utkast igen. Avsnittet *Publicerade* visar det läsaren ser nu, och där kan en utgivare återkalla en uppgift som innehåller fel.

## Motstridigheter

En motstridighet är något i eller mellan styrande dokument som inte går ihop: en motsägelse, en felaktig hänvisning eller flera gällande versioner. Den är redaktionens analys och märks Analys för läsaren. Förslagen kommer från insamlingen, som hittar kandidater till flera gällande versioner, och från skillen för styrande dokument, som läser reglementena och delegationsordningarna tillsammans.

1. Öppna [Motstridigheter](/redaktion/motstridigheter) och filtrera på typ och dokument.
2. Kontrollera citaten mot dokumenten.
3. En utgivare som inte har läst in förslaget väljer **Granskad** och sedan **Publicera**, eller **Avvisa** med en motivering om förslaget inte håller.

Det publicerade finns under [Styrande dokument → Motstridigheter](/politik/styrande-dokument/motstridigheter). Där sätter en redaktör statusen *Ny*, *Anmäld till kommunen* eller *Åtgärdad av kommunen*.

**Dokumentet har ändrats.** När ett berört dokument får en ny version körs analysen inte om av sig själv. Läs den nya versionen. Håller motstridigheten fortfarande väljer du **Håller fortfarande**, och märkningen tas bort. Annars återkallar en utgivare den.

## Processer

En process är en arbetsgång som redaktionen har valt att beskriva ur reglementena och delegationsordningarna, till exempel justering av protokoll. AI hittar inte processer på egen hand: redaktionen bestämmer listan, och skillen fyller i stegen med vem, vad, när, citat och källa.

1. En redaktör lägger till processen under [Processer](/redaktion/processer) med **Lägg till en process**. Den blir ett utkast utan steg.
2. Skillen läser in stegen (se *Inläsning med skill* nedan).
3. En utgivare som varken lade till processen eller läste in stegen väljer **Granskad** och sedan **Publicera**, eller avvisar den med en motivering. En process utan steg kan inte granskas.

Det publicerade finns under [Styrande dokument → Processer](/politik/styrande-dokument/processer). När ett dokument som ett steg citerar får en ny version märks steget *Dokumentet har ändrats*. Står citatet kvar och håller steget, välj **Håller fortfarande**. Annars återkallar en utgivare processen och skillen körs för den igen.

## Revisionen

[Revisionen](/redaktion/revision) visar analyserna av revisionens granskningar: syftet och revisionens bedömning, rekommendationerna per organ och vad organen har svarat och gjort. Allt utom den korta sammanfattningen, som är märkt *Analys*, är ordagranna citat med sida.

1. En redaktör bekräftar först nämndernas svar på granskningen under [Kopplingar](/redaktion/kopplingar). Utan en bekräftad koppling godtas inte nämndens yttrande som källa.
2. Skillen läser in analysen som ett utkast (se *Inläsning med skill* nedan).
3. En utgivare som inte läste in analysen följer länkarna till rapporten och handlingarna, kontrollerar att varje rekommendation har rätt organ och att statusen stämmer med citatet, och väljer **Granskad** och sedan **Publicera**. Annars avvisas den med en motivering.

Uppföljningsstatusen räknas ut ur åtgärderna. *Ingen uppgift* betyder att plattformen inte har någon källa om en åtgärd, inte att nämnden inte har gjort något.

Har en nämnd gjort något nytt kör du skillen för granskningen igen. Den publicerade analysen ligger kvar tills den nya har publicerats. När rapporten eller ett citerat svar får en ny version märks analysen *Dokumentet har ändrats*. Står citaten kvar och håller analysen, välj **Håller fortfarande**. Det publicerade finns under [Revision](/politik/revision).

## Redaktionen

[Redaktionen](/redaktion/redaktionen) visar alla konton som får logga in, även rena läsare. Bara utgivare ser sidan, och bara här syns e-postadresserna.

- **Lägg till konto.** Ange namn, e-postadressen till personens Google-konto och roller. För en redaktör eller utgivare fyller du också i jävsdeklarationen: partimedlemskap, valt ur listan eller *Inget parti*, politiska uppdrag och anställning eller uppdrag i kommunen. Alla fält krävs. Skriv *Inga* när svaret är inga.
- **Ändra** och **Ta bort.** En ändring gäller direkt, utan granskning, eftersom granskningsflödet gäller uppgifter och inte behörigheter. En borttagen person förlorar åtkomsten vid nästa anrop.
- **Skydd mot utelåsning.** Du kan inte ändra dina egna roller eller din egen e-postadress, och inte ta bort dig själv. Be en annan utgivare om det. Den sista utgivaren kan inte tas bort och kan inte förlora rollen utgivare.
- **Ansvarig utgivare.** Markeringen sitter på exakt en person. Sätter du den på någon flyttas den dit.
- **Om-sidan.** Redaktörer och utgivare står direkt i jävsdeklarationen på [Om-sidan](/om#om-jav), med namn och roll men utan e-postadress. Läsare står inte där. Ett fält som inte är ifyllt visas som en platshållare, och raden har etiketten *Jävsuppgifter saknas* på Redaktionen.
- **Historik.** Varje ändring sparas med vem som gjorde den, när och vad, med namn och utan e-postadress.
- **Senaste inloggning och senast aktiv.** Senast aktiv är när kontot senast använde plattformen, uppdaterat högst var femte minut. Bara tidpunkten sparas, aldrig vad kontot gjorde, och den gallras efter 3 månader.

Kontona lästes in från serverns tillåtelselista `AUTH_ANVANDARE` vid den första starten, utan namn och jävsuppgifter. Fyll i dem här.

## Inloggningar

[Inloggningar](/redaktion/inloggningar) visar vem som har loggat in och när, de senaste 3 månaderna, och nekade försök per dag, och för varje konto när det senast var aktivt. Bara utgivare ser sidan. Loggen sparar inga e-postadresser. Ett konto känns igen på sin pseudonyma kod, som är densamma även om namnet ändras. Använd sidan för att upptäcka inloggningar som inte borde finnas, och ta bort kontot under [Redaktionen](/redaktion/redaktionen).

## Kön och födelseår

Under [Sammansättning](/politik/sammansattning) har redaktionen rutan *För redaktionen*. Där bekräftas eller avvisas kopplingsförslag mellan Valmyndighetens filer och ledamotsregistret, och där registreras kön och födelseår. Ange bara uppgifter som står i en källa, till exempel partiets kandidatlista, med länk eller dokument och sida. Att gissa kön utifrån namn eller bild är inte tillåtet. Uppgiften publiceras först när en utgivare som inte är du har granskat den. Läsare ser bara den sammanställda statistiken.

## Inläsning med skill

Budgetförslag, planförutsättningar och analysen av styrande dokument läses in med Claude Code-skills, inte i insamlingen. Plattformen anropar ingen AI-tjänst.

| Skill | Läser in |
|---|---|
| `harnosandskollen-budgetforslag` | Planförutsättningar per budgetår och partiernas budgetförslag |
| `harnosandskollen-styrande-dokument` | Motstridigheter och stegen i processerna |
| `harnosandskollen-revision` | Revisionens bedömning, rekommendationerna och nämndernas åtgärder |

**Det här gör redaktören:**

1. Lämnar originalet (PDF, Word eller Excelfilen med planförutsättningarna) till den som kör skillen, eller kör skillen själv i en arbetskopia av repot.
2. Kontrollerar det skillen har tolkat, lokalt, innan det läses in på servern.
3. Efter inläsningen: kontrollerar och rättar utkasten under [Budgetutkast](/redaktion/budgetutkast), [Motstridigheter](/redaktion/motstridigheter), [Processer](/redaktion/processer) eller [Revisionen](/redaktion/revision).

**Det här kräver administratören:**

- Inläsningen på servern. Den körs med ett kommando på servern, och den som läser in räknas som redaktör och kan inte själv granska eller publicera.
- Omtolkning av de lagrade protokollen efter en förbättrad tolkning.
- En manuell insamling utanför webben och ändringar av schemat.
- Ändringar i tillåtelselistan: nya konton, roller och borttagna konton.

En ny inläsning med samma uppgifter ändrar ingenting. Har något ändrats uppdateras ett öppet utkast, och det som är publicerat får ett nytt utkast som ersätter det när det publiceras. En kasserad inläsning ger ingen notis till läsaren, och nästa inläsning av filen skapar ett nytt utkast.

## Datainsamlingen

Plattformen kontrollerar alla datakällor varje dag kl 03:00 svensk tid. En körning hämtar bara nya och ändrade dokument och tar några minuter. Statusindikatorn i sidhuvudet visar senaste och nästa insamling, och [Datakällor](/datakallor) visar när varje källa senast kontrollerades och hämtades och körningsloggen.

![Sidan Datakällor och uppdateringsstatus](/api/redaktion/hjalp/bilder/datakallor.png)

### När en källa har fel

- **Inga nya uppgifter** är inget fel. En lyckad kontroll betyder inte att det fanns något nytt.
- **Misslyckad.** Ett fel hos en källa stoppar inte de andra. Felmeddelandet står på [Datakällor](/datakallor). En redaktör kan köra om källan med **Kör om**. Kvarstår felet, till exempel för att kommunen har ändrat sin webbsida, kontakta administratören.
- **Delvis fel.** En del av uppgifterna gick att hämta, men inte allt. Ett protokoll som inte går att tolka sparas och visas ändå, och felmeddelandet anger vilket protokoll det gäller.
- **Avbruten körning**, till exempel vid en omstart, återupptas vid nästa insamling utan att något dubbleras.

Två insamlingar körs aldrig samtidigt. Kör du om en källa medan en insamling pågår får du beskedet att en insamling pågår.

### När källan ändrar sig

- En uppgift som källan har publicerat på nytt med ett annat värde blir en reviderad uppgift. Det nya värdet blir en ny version, och de tidigare versionerna finns kvar.
- Ett protokoll som kommunen har publicerat på nytt tolkas om. Rättelser och statusen på protokollavvikelser finns kvar, men granskningen av protokollet upphör om tolkningen ändras.
- Ett styrande dokument som får en ny version märker berörda motstridigheter och processteg *Dokumentet har ändrats*.
- En nyhet från kommunen som kommunen ändrar i sitt nyhetsflöde uppdateras, och en nyhet som inte längre står i flödet finns kvar. En nyhet i flödet som saknar titel, datum eller länk sparas inte och ger *Delvis fel*.
- En detaljplan vars skede inte går att läsa på kommunens sida får en avvikelse och behåller sitt senast lästa skede. En plan som försvinner från kommunens lista märks *Inte längre under framtagande*. Försvinner fler än hälften av planerna, och fler än fem, på en gång avbryts kontrollen med ett fel, eftersom det troligen är kommunens sida som har ändrats.
