# Partiernas budgetförslag

Partiernas budgetförslag till kommunfullmäktige läses in i en gemensam budgetmodell för budgetåret (kravspec 17A, #48, #58). Alla förslag för ett budgetår utgår från samma **planförutsättningar**. Ett förslag anger bara sina politiska prioriteringar: ram per nämnd, en ändrad skattesats, sitt budgeterade resultat och sin investeringsbudget per nämnd. Läsaren jämför förslagen med varandra, med planförutsättningarna och med den antagna budgeten.

## Filerna

Förslagen läggs i `data/budgetforslag/<budgetår>/`, som inte versionshanteras. Budgetåret är året budgeten gäller, inte året förslaget lades fram. Planförutsättningarna ligger i `data/budgetforslag/planforutsattningar.xlsx`.

- Filnamnet är partiförkortningarna bakom förslaget i alfabetisk ordning: `C.pdf`, `L+M.pdf`, `KD+MP+S+V.docx`.
- Ett förslag till tilläggsbudget eller reviderad budget får ett eget namn, till exempel `S-tillagg.pdf`.
- Majoritetens förslag heter `majoritet.pdf` från 2023. Det är kommunens årsplan: majoriteten lägger fram den och fullmäktige antar den. Partierna anges då i `budget.json`. Den behandlas som övriga förslag.
- Filerna är PDF eller Word (`.docx`) och ligger kvar i originalformatet som källa.

### Flera budgetbehandlingar (#247)

Årsmappen är budgetårets första **budgetbehandling**. Behandlar fullmäktige budgeten för samma budgetår igen, till exempel när en ny majoritet lägger fram en ny årsplan efter ett val, får den nya budgetbehandlingen en undermapp med små bokstäver: `data/budgetforslag/2027/november/`.

- Undermappen har en egen `budget.json` i samma format, med `behandling` för fullmäktiges sammanträde.
- En egen `planforutsattningar.xlsx` läggs i undermappen bara om förutsättningarna har ändrats. Bara fliken för budgetåret läses. Annars gäller budgetårets planförutsättningar.
- Nyckeln får undermappen som prefix (`november/M+S`), så att samma partier i olika budgetbehandlingar inte krockar. Filerna i årsmappen behåller sina namn.
- Undermappen `uppfoljning/` är uppföljningens dokument och ingen budgetbehandling.

Budgetbehandlingarna ordnas med årsmappen först och sedan efter fullmäktiges datum. Den **gällande årsplanen** är den antagna budgeten i den senaste budgetbehandlingen som har en. En ny årsplan läses in med `antagen: false` och blir gällande först när en redaktör markerar den som antagen i en ny version, med hänvisning till fullmäktiges behandling, och en utgivare publicerar den. Inget byts automatiskt efter ett datum.

## planforutsattningar.xlsx

En flik per budgetår, och fliken heter året (`2027`). Andra flikar, till exempel en översikt, läses inte. Kolumnerna är:

| Kolumn | Innehåll |
|---|---|
| A | Tabell: `Resultatbudget`, `Nämnder`, `Investeringar`, `Balansbudget` eller `Kassaflöde` |
| B | Post, till exempel `Skatteintäkter` eller `Skolnämnden` |
| C | Belopp i mnkr |
| D | Källa: förslag och sida, till exempel `L s. 8` eller `C s. 3, M s. 7` |

Rubrikrader, rader med formler (resultatprocent, kontrollsummor), tomma belopp och anteckningarna längst ner läses inte. Skattesatsen står på raden `Skattesats (%)` i resultatbudgeten. Resultatbudgeten måste ha `Skatteintäkter`, `Generella bidrag och utjämning` och `Årets resultat`, och tabellen Nämnder minst en ram. Raden `Totalt` är en summa, inte en nämnd. Ett fel i filen avbryter hela inläsningen med flik och rad.

Ett år utan flik (2022) har inga planförutsättningar. Förslagen för året visas med sina faktiska ramar, utan förändring och utan beräknat resultat.

## budget.json

Bredvid förslagen beskriver `budget.json` varje förslag. Filen tas fram en gång per år genom att läsa dokumenten, eftersom förslagen har olika tabelluppläggning och en del är inskannade. Varje siffra är det som står i dokumentet, med sidan där den står (sidan i PDF:en, inte det tryckta sidnumret). Ett Word-dokument har inga fasta sidor, så där anges ingen sida och siffran visas utan sidlänk.

```json
{
  "behandling": {"organ": "KF", "datum": "2026-06-15", "paragraf": 108},
  "forslag": {
    "majoritet.pdf": {
      "partier": ["KD", "MP", "S"],
      "titel": "Årsplan 2027",
      "antagen": true,
      "resultat": {"procent": 2.3, "sida": 17},
      "ramar": [{"organ": "Kommunstyrelsen", "mnkr": 191.3, "sida": 18}]
    },
    "M.pdf": {
      "titel": "Moderaternas budgetförslag för Härnösands kommun 2027",
      "skattesats": {"ore": -10, "sida": 4},
      "resultat": {"procent": 2.5, "sida": 3},
      "ramar": [{"organ": "Skolnämnden", "forandring": 15, "sida": 4, "atgarder": [
        {"text": "Mindre barngrupper, stödundervisning och elevhälsoteam.", "mnkr": 15, "sida": 4}
      ]}]
    }
  }
}
```

| Fält | Innehåll |
|---|---|
| `partier` | Partiförkortningarna. Utelämnas när de står i filnamnet. |
| `titel` | Förslagets rubrik som i dokumentet. |
| `typ` | `budget` eller `tillagg`. Utelämnas för en budget. |
| `antagen` | `true` för det förslag kommunfullmäktige antog. |
| `ramar` | Per nämnd för budgetåret: `mnkr` eller `forandring` mot planförutsättningen. En förändring räknas om till mnkr. En ram kan ha `atgarder`, se nedan. |
| `skattesats` | Förändringen: `ore` (−10 för "10 öre lägre") eller `forandring` i procentenheter (−0.10). En skattesats i `procent` räknas om till förändring. Utelämnas om förslaget inte ändrar skatten. |
| `resultat` | `procent` av skatteintäkter och generella bidrag och utjämning, eller `mnkr`, som räknas om till procent. |
| `behandling` | `{organ, datum, paragraf}` för behandlingen där förslaget ställdes. Organet är `KF` om det utelämnas. En `behandling` överst i filen gäller alla förslag som inte anger en egen. |
| `summering` | Ett svar per fråga i mallen, se *Summering*. |
| `investeringar` | Investeringsbudgeten per nämnd, med investeringsprojekt (#266), se *Investeringar per nämnd*. Utan fältet är investeringarna inte avlästa. |
| `anmarkning` | Det läsaren behöver veta om hur förslaget redovisar siffrorna, till exempel att det räknat från en annan version av planförutsättningarna eller ändrar upplåningen eller kassaflödet. |

### Åtgärder per nämnd

En ram kan ha en lista `atgarder` med de besparingar och satsningar förslaget anger för nämnden (#57). Varje åtgärd har:

| Fält | Innehåll |
|---|---|
| `text` | Ett citat eller en kort sammanfattning av det som står i förslaget. Texten ligger nära originalet och värderas inte. |
| `mnkr` | Ramens förändring i mnkr för åtgärden, när förslaget anger ett belopp. Utelämnas annars. Negativt för en besparing. |
| `sida` | Sidan i PDF:en. Krävs för en PDF och anges inte för ett Word-dokument. |

**Avläst eller inte.** `"atgarder": []` betyder att redaktören har läst förslaget och att det inte anger några åtgärder för nämnden. Saknas fältet är åtgärderna inte avlästa, och det står så för läsaren. Läs därför av varje nämnd som förslaget tar upp, också en oförändrad.

Åtgärderna står oftare i löptext än i tabeller, så avläsningen är mer tolkning än för ramarna. Därför krävs sidan. Står det inte i dokumentet vilken nämnd en åtgärd hör till, eller om den är en besparing eller en satsning, avgör redaktionen det utifrån hur kommunen är organiserad. En åtgärd som gäller flera nämnder utan belopp per nämnd, till exempel en avgiftshöjning i alla verksamheter, tas inte med. En ogiltig åtgärd (utan text, med okänt fält, utan sida i en PDF) stoppar inläsningen med fil och fel.

### Investeringar per nämnd

Planförutsättningarna har en investeringsbudget per nämnd (tabellen `Investeringar`). Fältet `investeringar` är förslagets (#266):

```json
"investeringar": {
  "namnder": [{"organ": "Samhällsnämnden", "forandring": -6, "sida": 5, "projekt": [
    {"text": "Projektet som det står i förslaget.", "mnkr": -6, "sida": 5}
  ]}],
  "totalt": {"mnkr": 140.8, "sida": 5}
}
```

| Fält | Innehåll |
|---|---|
| `namnder` | Per nämnd: `mnkr` eller `forandring` mot planförutsättningens investeringsbudget för nämnden, och `sida`. En förändring räknas om till mnkr. Nämnderna heter som i planförutsättningarna. |
| `projekt` | Förslagets investeringsprojekt för nämnden, som åtgärderna: `text` nära originalet, `mnkr` när förslaget anger ett belopp (negativt för en minskning) och `sida`. |
| `totalt` | Förslagets egen totalsumma för investeringarna, `{mnkr, sida}`, när förslaget anger en. Den kontrolleras mot summan per nämnd. |

**Avläst eller inte, aldrig ett antagande.** Att fältet `investeringar` finns betyder att redaktören har läst av investeringarna. `{"namnder": []}` betyder att förslaget inte ändrar planförutsättningens investeringar, och de visas då som oförändrade. En avläst nämnd som förslaget inte tar upp är också oförändrad. Saknas fältet står det "Investeringarna är inte avlästa", och inget antas.

**Bara det förslaget anger räknas.** Plattformen visar investeringarna och förändringen mot planförutsättningen per nämnd och totalt. Effekter på resultat, avskrivningar, räntor, upplåning eller kassaflöde räknas inte fram. Anger förslaget själv en ändrad upplåning eller ett ändrat kassaflöde står det som `anmarkning`.

En ogiltig post (okänt fält, okänd nämnd, en förändring för en nämnd utan investeringsbudget i planförutsättningarna, saknad sida i en PDF) stoppar inläsningen med fil och fel.

### Summering

Varje förslag kan summeras med samma frågor, i samma ordning (`MALL` i `backend/app/budgetforslag.py`):

| Id | Fråga |
|---|---|
| `prioriteringar` | Vilka verksamheter prioriterar förslaget? |
| `besparingar` | Var föreslår förslaget lägre kostnader? |
| `skatt_och_avgifter` | Vad föreslår förslaget om skattesats, avgifter och taxor? |
| `resultat` | Vilket resultat budgeterar förslaget, och hur motiveras det? |
| `investeringar` | Vad föreslår förslaget om investeringar och lån? |
| `ovrigt` | Vad föreslår förslaget utöver budgetmodellen, till exempel uppdrag eller organisation? |

Ett svar är `{"text": …, "sidor": [1, 2]}`, eller `{"anges_inte": true}` när förslaget inte tar upp frågan. Sidorna krävs för en PDF och anges inte för ett Word-dokument. En summering har svar på alla frågor eller finns inte alls. Svaren återger vad förslaget säger, nära texten, och värderar det inte. Summeringen är redaktionens sammanfattning och märks **Analys** (streckad kantlinje, `docs/design.md`). Den granskas och publiceras med förslaget.

Bara budgetåret läses. Planåren tas inte med. Det tidigare formatet med listor per år (`"ar": 2027`) och `utgangslage` tas emot, och då läses bara budgetårets poster. Nämnderna skrivs med samma namn i alla förslag och i planförutsättningarna: Kommunfullmäktige, Kommunstyrelsen, Kommungemensam verksamhet, Samhällsnämnden, Skolnämnden och Socialnämnden.

## Vad som lagras och räknas fram

Ett förslag lagrar ramar i mnkr, skattesatsens förändring i öre och resultatet i procent. Omräkningarna vid inläsningen görs mot årets planförutsättningar:

- **Ram** av en förändring: planförutsättningens ram + förändringen.
- **Skatteförändring** av en skattesats: (skattesatsen − planförutsättningens) × 100 öre.
- **Resultat i procent** av mnkr: mnkr / förslagets bas. Basen är planförutsättningarnas skatteintäkter + generella bidrag och utjämning, justerat för förslagets skatteförändring.

Applikationen räknar fram:

- **Förändring** per nämnd: förslagets ram − planförutsättningens. En nämnd som förslaget inte tar upp är oförändrad.
- **Skatteintäkternas förändring:** skatteintäkterna × öre / 100 / skattesatsen. 10 öre 2027 är cirka −6,4 mnkr.
- **Resultat i mnkr:** procenten av förslagets bas.
- **Beräknat resultat:** planförutsättningarnas resultat − summan av förändringarna + skatteintäkternas förändring.
- **Investeringar** per nämnd och totalt: förslagets investeringsbudget och förändringen mot planförutsättningens, med antalet investeringsprojekt och summan av deras belopp. En nämnd som förslaget inte tar upp är oförändrad när investeringarna är avlästa. Inget annat räknas fram ur investeringarna.
- **Täckning** per nämnd: antalet åtgärder och summan av deras belopp, mot förändringen. En ram som ändras utan åtgärder, enligt avläsningen, markeras "Inga åtgärder anges". En förändring under 0,05 mnkr är avrundning och räknas inte som en ändrad ram.
- **Differens:** förslagets resultat i mnkr − det beräknade. Skiljer de sig saknar förslaget finansiering för skillnaden, eller redovisar den inte. Exempel 2027, mot kommunens planförutsättningar (resultat 50,3 mnkr, nämnderna 2 144,7 mnkr): L budgeterar cirka 80 mnkr men sparar bara 10,7 mnkr netto på ramarna (beräknat 61,0, differens 18,9), och SD räknar resultatet som skatter och bidrag minus ramar och utelämnar kostnaderna utanför nämnderna (beräknat 22,2, differens 22,2). M sänker skatten med 10 öre och går nästan ihop (differens −1,3).

## Inläsning

```bash
tar -C data -c budgetforslag | ssh kommunkollen 'cd /opt/kommunkollen && docker compose exec -T backend /app/.venv/bin/python -m app.budgetforslag - --redaktor EPOST'
```

Kommandot läser först planförutsättningarna och sedan förslagen, och skapar utkast. Allt görs i en transaktion: ett fel någonstans avbryter hela inläsningen. Den som läser in räknas som redaktör och kan inte själv granska eller publicera. En ny inläsning med samma uppgifter ändrar inget. Har något ändrats uppdateras ett öppet utkast, även redaktörens ändringar, och det som är publicerat får ett nytt utkast som ersätter det när det publiceras. Ett förslag med förändringar räknas om när planförutsättningarna ändras.

**Överföring av befintliga förslag.** Förslag som lästes in före #58 (med planår, resultat i mnkr och skattesats i procent) förs över av samma kommando, mot årets planförutsättningar: planåren tas bort, resultatet räknas om till procent och skattesatsen till förändring i öre. Redaktörens ändringar följer med. Ett öppet utkast ändras och blir utkast igen, ett publicerat förslag får ett nytt utkast och ett ersatt ändras där det står. Läs därför in planförutsättningarna samtidigt eller före.

## Redigering och publicering

Planförutsättningarna rättas i Excelfilen och läses in igen. Under Politik och beslut → Budgetutkast visas alla tabeller med källa och länk till sidan i förslaget, och kontrollsummorna: det angivna beloppet minus summan av posterna (±0 betyder att tabellen går ihop).

En redaktör rättar ett förslags utkast på samma sida. En ram kan anges i mnkr eller som förändring. Investeringarna per nämnd rättas på samma sätt, med investeringsprojekt under varje nämnd, förslagets totalsumma och krysset Investeringarna är avlästa när förslaget inte ändrar dem. Utgivaren ser dem med belopp, sidlänk och projektens täckning före granskningen. Under varje ram lägger redaktören till, ändrar och tar bort åtgärder, och kryssar i Avläst när förslaget inte anger några för nämnden, och utgivaren ser dem med belopp, sidlänk och täckning innan granskningen. En utgivare som inte läst in eller ändrat uppgifterna granskar och publicerar dem (utkast → granskad → publicerad, kravspec 18, ADR-0002). Ändras ett granskat förslag blir det utkast igen.

## Koppling till behandlingen

Förslaget hänvisar till behandlingen där det ställdes (kravspec 18). Hänvisningen är en uppgift som redaktören anger och utgivaren granskar. Ur protokollet kopplas resten automatiskt och märks ⚙ *Automatisk koppling*:

- **Yrkandet:** det yrkande vars förslagsställare tillhör något av förslagets partier, med dem som ställde sig bakom det och dem som bara yrkar bifall till samma förslag. Yrkar någon bifall med en ändring eller ett tillägg är det ett eget förslag. Majoritetens förslag är kommunstyrelsens förslag, som någon i majoriteten yrkar bifall till.
- **Voteringarna** i behandlingen, med siffrorna i voteringslistan och den sida (ja eller nej) där förslagsställarens namn står.

Fullmäktige behandlade förslagen för 2027 den 2026-06-15 i § 108 utan votering: ordföranden ställde de fem förslagen mot varandra. Då visas "Ingen votering i protokollet". Är protokollet inte insamlat visas hänvisningen utan länk.

## Jämförelse

Läsaren ser de publicerade förslagen för ett budgetår bredvid varandra, med planförutsättningarna först och den antagna budgeten som första förslag. Per nämnd visas ramen med förändringen mot planförutsättningen, och sedan skattesatsen (planförutsättningen ± förändringen), resultatet i mnkr och procent, det beräknade resultatet och differensen. Planförutsättningarnas resultat-, investerings-, balans- och kassaflödesbudget visas en gång under förslagen, gemensamt för alla.

**Investeringar:** under resultatet står investeringsbudgeten per nämnd, planförutsättningarnas först, och för varje förslag beloppet med förändringen och antalet investeringsprojekt, "Oförändrad" eller "Inte avlästa", och sist investeringarna totalt.

Förändringar och beräknat resultat visas först när årets planförutsättningar är publicerade. Dessförinnan, och för ett år utan planförutsättningar, visas förslagens egna ramar, skattesats och resultat i procent.

**Behandling och summering:** sist i tabellen står behandlingen med länk till paragrafen, yrkandet och voteringarna. Under tabellen visas summeringarna bredvid varandra, en rad per fråga, märkta Analys.

**Åtgärder:** varje nämnd kan öppnas, en i taget eller alla på en gång med Visa alla åtgärder. Per förslag visas åtgärderna uppdelade i besparingar (negativt belopp), satsningar (positivt belopp) och åtgärder utan belopp, med länk till sidan i originalet, och täckningen, till exempel "åtgärder för −3,0 av −3,0 mnkr". Annars står varför det saknas åtgärder:

| Text | Betyder |
|---|---|
| Inga åtgärder anges | Förslaget ändrar ramen men anger inga åtgärder för den. |
| Inga besparingar eller satsningar anges | Förslaget anger inga åtgärder för nämnden och ändrar inte ramen. |
| Åtgärderna är inte avlästa | Redaktionen har inte läst av åtgärderna för nämnden. |
| Tar inte upp nämnden | Förslaget har ingen ram för nämnden. |

**Differensanalys:** när den antagna budgeten för året finns visas skillnaden mot den per nämnd i kronor och procent, för resultatet i mnkr och för skattesatsen i öre.

## Två förslag mot varandra

Läsaren väljer två förslag för samma budgetår, A och B, på en egen sida med delbar adress: `/politik/budget/2027/jamfor?a=C&b=SD` (#266). Sidan nås från översikten (Jämför två förslag) och från varje förslags sida (Jämför med …). Ett förslag i en ytterligare budgetbehandling har nyckeln med undermappen (`b=november%2FM%2BS`).

Planförutsättningarna står först, sedan A och B med belopp och förändring mot planförutsättningen, för ramar och investeringar per nämnd och totalt, skattesatsen och det budgeterade resultatet. Den sista kolumnen är skillnaden B − A. Planförutsättningarna är grunden, och B − A är ett tillägg.

Förslag från olika budgetbehandlingar kan jämföras. Varje förslag mäts mot sin egen budgetbehandlings planförutsättningar. Skiljer de sig visas en kolumn för varje och notisen "Förslagen utgår från olika planförutsättningar". B − A är då skillnaden mellan förslagens egna belopp. Jämförelser mellan budgetår ingår inte. En nämnd som ett förslag inte tar upp räknas med planförutsättningens belopp (oförändrad), och investeringar som inte är avlästa har ingen skillnad.

API: `GET /api/budget/{år}/jamfor?a=…&b=…`. En nyckel som inte är ett publicerat förslag står i `saknas`.

## Jämfört med SKR:s prognoser

Sidan för budgetåret har ett avsnitt "Jämfört med SKR:s prognoser" (#62). Där står planförutsättningarnas
skatteintäkter och generella bidrag och utjämning (summan av de två posterna i resultatbudgeten, i mnkr)
bredvid raden "Summa intäkter (inkl avräkning och fastighetsavgift)" för budgetåret i varje
[skatteunderlagsprognos](skatteunderlag.md), omräknad från tkr till mnkr.

- En rad per prognos som har en siffra för året, sorterade efter publiceringsdatum, med cirkulär, datum och länk
  till filen.
- Differensen är SKR − planförutsättningar, i mnkr (en decimal) och procent. Ingen prognos pekas ut som den rätta.
- Bara summorna jämförs, eftersom kommunen och SKR delar upp posterna olika. En fast text förklarar att
  kommunen kan räkna in generella statsbidrag som SKR:s underlag inte innehåller, och tvärtom.
- Bara publicerade planförutsättningar jämförs. Saknas de, eller har ingen prognos en siffra för året, står
  det kort varför (SKR:s prognoser finns från 2026). Budgetförslagen påverkas inte.

API: fältet `skr` i `GET /api/budget/{år}`.
