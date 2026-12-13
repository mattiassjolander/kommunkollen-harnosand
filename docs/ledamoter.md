# Ledamotsregister

Registret under Politik och beslut, Ledamöter, listar alla personer som förekommer i protokollens närvarolistor som beslutande, ersättare eller jävig. Övriga närvarande, som tjänstepersoner, är inte med. Registret byggs vid varje insamling och är automatiskt tolkat (ADR-0002).

## Person och namn

Protokollen har inget id för personer, bara namn. Varje namn som förekommer blir en egen person tills en redaktör säger något annat. Skrivs samma person på flera sätt, till exempel "Carl Fredrik Edgren" och "Carl-Fredrik Edgren", kan en redaktör slå ihop namnen. Det ena blir då en namnvariant av det andra. En sammanslagning kan delas upp igen.

Båda åtgärderna loggas med redaktör och tid. De gäller namnen och inte en viss tolkning, så de står kvar när protokollen tolkas om.

## Parti

Partiet är det som protokollet anger vid varje sammanträde (ADR-0004). Ledamotens sida visar partiet över tid, så ett partibyte syns. Registret visar partiet vid det senaste sammanträdet och vilka andra partier personen haft, utan härledda partier. Står protokollet för något fel, till exempel fel parti för en person, visas det som protokollet anger tills redaktionen har rättat förekomsten eller fastställt en period.

Redaktionen kan fastställa en persons parti för en period (ADR-0006): parti eller partilös ("-"), från och med ett datum och till och med ett datum eller tills vidare, med motivering. En redaktör registrerar perioden på ledamotens sida, och en annan person med rollen utgivare granskar och publicerar den under fliken Partitillhörighet. En publicerad period gäller vid sammanträden under perioden, före protokollets uppgift och efter en rättelse av en enskild förekomst. Ändrar den partiet som protokollet anger markeras förekomsten "Fastställt av redaktionen". Registret och filtret på parti räknar med partiet som gäller, alltså även med rättelserna. Två publicerade perioder för samma person får inte överlappa.

Fliken Partitillhörighet föreslår perioder för personer som ännu inte har någon (#100, del 2). Förslagen räknas ur partiet som närvarolistorna anger, med publicerade rättelser men utan härledda partier. Den första perioden börjar vid personens första sammanträde. Ett nytt parti blir en egen period när det står vid minst tre sammanträden i följd, eller två vid personens sista sammanträden. Den nya perioden börjar vid det första sammanträdet med det nya partiet, och den föregående slutar dagen före. Enstaka avvikelser visas som krockar. Varje förslag visar belägg: antal sammanträden per parti, hur många som saknar parti, första och sista datum, ett exempel och krockarna. Redaktören ändrar parti eller datum där det behövs och sparar de valda som utkast i en batch, med en gemensam motivering som går att ändra per rad. En utgivare som inte skapade batchen granskar och publicerar den på en gång eller rad för rad. Batchen publiceras helt eller inte alls.

Fliken visar också krockarna (#100, del 3): sammanträden där närvarolistan anger ett annat parti än personens publicerade eller väntande period. De räknas fram när de hämtas, så nya protokoll kommer med. Redaktören väljer krockar, anger om felet finns i protokollet eller i inläsningen och skriver en motivering. Varje krock blir då en rättelse av partiet i närvarolistan med periodens parti, som utkast. Rättelsen granskas under Rättelser, och ett fel i protokollet märker protokollet "Innehåller felaktigheter". En krock med en rättelse som inte är återkallad visas inte. Är det ett partibyte ändrar redaktören perioderna på personens sida. Listan visar också en publicerad rättelse av partiet, i närvarolistan eller i en votering, som anger ett annat parti än en publicerad period (#328). Raden länkar till rättelsen och till perioden och kan inte bekräftas. Rättelsen gäller tills de stämmer överens eller en av dem har återkallats. Under Personer finns filtren *saknar fastställd period*, *har krockar* och *väntar på granskning*.

Partiet visas alltid med förkortning. Partiets färg är bara en prick bredvid (design.md, Partifärger).

## Ledamotens sida

- Fastställd partitillhörighet: de publicerade perioderna, och för en redaktör ett formulär för en ny period.
- Parti över tid, som perioder av sammanträden i följd med samma parti, som protokollen anger det.
- Organ, roller och närvaro: antal sammanträden som beslutande, som ej tjänstgörande ersättare och som frånvarande.
- Alla sammanträden, senaste först, med roll, vem en ersättare tjänstgjorde för, vilka paragrafer och jäv.
- Röster i voteringar, senaste först, med länk till behandlingen och om rösten gick med det vinnande förslaget (`roster` i API:t).

Rubriker, parti och röster är de gällande uppgifterna, med markering där redaktionen har rättat partiet eller rösten.

Namn på sammanträdets och behandlingens sidor länkar till ledamotens sida.

Kön och ålder visas inte på ledamotens sida. De används bara i den sammanställda statistiken under Sammansättning (docs/sammansattning.md).

## Gällande uppgifter

`backend/app/gallande_uppgifter.py` är den gemensamma ingången för parti, röst och rubrik (#328). `narvaro` och `roster` ger raderna med parti och röst färdiga i ordningen i ADR-0006, `parti_vid` ger en persons parti vid ett sammanträde och `satt_rubriker` och `rubrik_matchar` ger den rättade rubriken i listor och sökning. En sökning på rubrik hittar både den rättade och den tolkade. Ett härlett parti räknar med rättelser och perioder också i sammanträdet som det hämtas från.

En modul som behöver det som tolkningen säger, till exempel rättelseformuläret, krockarna och förslagen på perioder, läser tabellerna `narvaro` och `rost` direkt. De modulerna står med skäl i `UNDANTAG` i `backend/tests/test_gallande_uppgifter.py`, och testet faller när en annan modul läser tabellerna.

## API

- `GET /api/ledamoter?q=&parti=&organ=`: registret.
- `GET /api/partitillhorighet?status=&ledamot_id=`: perioderna. Kräver rollen redaktör eller utgivare.
- `POST /api/partitillhorighet` med `ledamot_id`, `parti`, `fran`, `till` och `motivering`: en period som utkast. Kräver rollen redaktör. 409 om den överlappar en publicerad period.
- `GET /api/partitillhorighet/forslag`: förslagen per person, med belägg och krockar. Kräver rollen redaktör.
- `POST /api/partitillhorighet/batcher` med `motivering` och `perioder` (`ledamot_id`, `parti`, `fran`, `till` och en valfri egen `motivering`): utkast i en batch. Allt eller inget. `POST /api/partitillhorighet/batcher/{batch}/granskning` och `/publicering`: kräver rollen utgivare, och inte den som skapade batchen.
- `GET /api/partitillhorighet/krockar`: per person obekräftade krockar (`krockar`) och publicerade rättelser mot en publicerad period (`rattelser`). `POST /api/partitillhorighet/krockar/bekraftelser` med `felet_i`, `motivering` och `krockar` (`sammantrade_id`, `namn`): rättelser som utkast, allt eller inget. Kräver rollen redaktör.
- `GET /api/partitillhorighet/personer`: personerna med publicerade perioder, antal väntande och antal krockar, för filtren.
- `PATCH` och `DELETE /api/partitillhorighet/{id}`: ändrar eller tar bort ett utkast.
- `POST /api/partitillhorighet/{id}/granskning` och `/publicering`: kräver rollen utgivare, och inte den som registrerade perioden. Alla steg i flödet kräver `versionsmarkor`, som följer med perioden i svaren, och en batch `versioner` (`{id: versionsmarkor}`). Har något ändrats svarar API:t 409 med `kod: "andrad"` (#330).
- `POST /api/partitillhorighet/{id}/versioner`: en ny version av en granskad eller publicerad period, som utkast. `POST /api/partitillhorighet/{id}/aterkallelse` med `motivering`: en utgivare återkallar en publicerad period.
- `GET /api/ledamoter/{id}`: en person. Ett sammanslaget namns id ger personen och `sammanslagen_med`. De publicerade perioderna (`partitillhorighet`) har parti, period, motivering och datum, men inte vem i redaktionen som skrev, granskade eller publicerade dem.
- `POST /api/ledamoter/{id}/sammanslagningar?med={id}`: slår ihop `med` (och dess namnvarianter) med `id`. Kräver rollen redaktör. 409 om det redan är samma person.
- `POST /api/ledamoter/{id}/uppdelning`: gör namnet till en egen person igen. Kräver rollen redaktör. 409 om namnet inte är sammanslaget.
