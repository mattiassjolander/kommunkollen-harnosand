# Revisionens granskningar

Vad plattformen hämtar, och filen som skillen `harnosandskollen-revision` skriver (#337). Begreppen står i `GLOSSARY.md`, avsnittet *Revision*.

## Rapporterna och svaren

Den dagliga insamlingen hämtar rapporterna och de publicerade svaren från kommunens sida Revisionen och sparar dem som kopior med versioner (`app.revision`). Uppgifterna i följebrevet läses ur rapporten efter fasta regler. Svar i protokollen blir förslag på kopplingar, som en redaktör bekräftar under Redaktion → Kopplingar.

## Analysen

Analysen av en granskning innehåller revisionens bedömning, rekommendationerna och vad organen har svarat och gjort. Skillen tar fram den, en redaktör läser in den som utkast, och en utgivare som inte har läst in den granskar och publicerar den (ADR-0002, ADR-0009). Backend anropar ingen AI.

Bara **fördjupade** och **uppföljande** granskningar analyseras i den första versionen.

En ny analys av samma granskning ersätter ett väntande utkast. Finns det en publicerad analys ligger den kvar tills den nya har publicerats.

### Filen

Skillen skriver en fil per granskning i `data/revision/` i huvudmappen för repot. Mappen versionshanteras inte.

```json
{
  "analyser": [
    {
      "rapport": "18.4c2f7a2d1a0a6426b2639f1a",
      "syfte": {"sida": 4, "text": "Syftet med granskningen har varit att …"},
      "bedomning": {"sida": 4, "text": "Vår samlade bedömning utifrån granskningens syfte är att …"},
      "sammanfattning": "Revisionen skriver att … Revisorerna nämner …",
      "tidigare": [],
      "rekommendationer": [
        {
          "text": "Förtydliga delegationsordningarna så att det framgår vem som har delegation att genomföra direktupphandlingar.",
          "sida": 5,
          "riktad_till": "kommunstyrelsen och samtliga nämnder",
          "organ": ["KS", "SAM", "SKOL", "SOC"],
          "svar": [
            {"organ": "KS", "kalla": {"typ": "handlingar", "url": "https://harnosand.se/download/…/Handlingar.pdf", "sida": 511,
                                      "text": "Kommunstyrelsen har identifierat att delegationsordningen behöver ses över."}}
          ],
          "atgarder": [
            {"organ": "KS", "uppgifter": [
              {"status": "beslutad", "kalla": {"typ": "handlingar", "url": "https://harnosand.se/download/…/Handlingar.pdf", "sida": 511,
                                               "text": "Kommunstyrelsen avser att revidera delegationsordningen …"}}
            ]}
          ]
        }
      ]
    }
  ]
}
```

| Fält | Innehåll |
|---|---|
| `rapport` | Rapportens id på kommunens sida (`18.…`). |
| `syfte` | Granskningens syfte, ordagrant med sida. |
| `bedomning` | Revisionens samlade bedömning, ordagrant med sida. |
| `sammanfattning` | Plattformens egna ord, högst två meningar utan värderande ord. Visas märkt **Analys**. Kan utelämnas. |
| `tidigare` | Id för de tidigare granskningar som en uppföljande granskning följer upp. Tom lista om den tidigare rapporten inte finns på plattformen. |
| `rekommendationer` | Rekommendationerna i rapportens ordning. Minst en. |
| `text`, `sida` | Rekommendationen ordagrant, och sidan i PDF:en räknat från 1. |
| `riktad_till` | Rapportens egna ord om vem rekommendationen är riktad till. |
| `organ` | Organen som rekommendationen är riktad till: `KS`, `SAM`, `SKOL`, `SOC`, `ALN`, `OFN` och de andra i `ORGANNAMN`. |
| `svar` | Vad ett organ svarade på rekommendationen: organ och källa. |
| `atgarder` | Åtgärderna, en per sak som organet gör: organ och `uppgifter`. Varje uppgift har en status och en källa. Flera uppgifter om samma åtgärd vid olika tillfällen står i samma åtgärd. |
| `status` | `beslutad`, `paborjad`, `genomford` eller `ej_genomford`. |

### Källorna

Varje svar och åtgärd har en källa med ett ordagrant citat och sida. Datumet anges inte i filen: det är alltid källans.

| `typ` | Fält utöver `sida` och `text` | Datum |
|---|---|---|
| `rapport` | `dokument`: en rapports id, till exempel en uppföljande granskning | rapportens |
| `svar` | `dokument`: id för ett svar som kommunen har publicerat på sidan Revisionen | när svaret publicerades |
| `protokoll` | `organ` och `datum`: sammanträdet | sammanträdets |
| `handlingar` | `url`: kallelsen eller handlingarna till sammanträdet, en adress som plattformen känner till | sammanträdets |

Yttrandena står oftast bara i **handlingarna**, som bilagor till ärendet. Protokollet säger bara att yttrandet antogs. Plattformen sparar ingen kopia av handlingarna (#314), så inläsningen hämtar filen från kommunen, kontrollerar citatet och sparar citatet och adressen. Ett yttrande i handlingarna är ett förslag tills organet har antagit det. Därför krävs att en redaktör har bekräftat kopplingen mellan granskningen och organets behandling vid det sammanträdet.

### Kontrollerna vid inläsningen

Hela filen läses in i en transaktion. Avvisas något läses inget in, och felet anger var, till exempel "Analys 1 (Granskning av konsultinköp), rekommendation 8, åtgärd 1, källan: citatet står inte ordagrant på sidan 511 i handlingarna". Inläsningen avvisar:

- ett citat som inte står ordagrant på den angivna sidan. Radbrytningar, avstavningar och olika streck och citattecken spelar ingen roll, och citatet får fortsätta på nästa sida,
- en analys utan syfte, bedömning eller rekommendationer,
- en rekommendation utan organ, eller med andra organ än dem som rapporten riktar den till,
- ett svar eller en åtgärd utan källa, eller för ett organ som rekommendationen inte är riktad till,
- en sammanfattning med värderande ord eller fler än två meningar,
- handlingar som plattformen inte känner till eller som inte är kopplade till granskningen,
- andra granskningar än fördjupade och uppföljande.

### Uppföljningsstatusen

Uppföljningsstatusen räknas ut per rekommendation och organ och lagras inte. För varje åtgärd gäller den senaste uppgiften. Sedan gäller:

| Åtgärderna | Uppföljningsstatus |
|---|---|
| Inga | Ingen uppgift |
| Alla har samma status | Den statusen |
| Någon är påbörjad eller genomförd, men inte alla genomförda | Påbörjad |
| Annars, till exempel en beslutad och en ej genomförd | Beslutad |

*Ingen uppgift* betyder att plattformen inte har någon källa om en åtgärd, inte att inget har gjorts.

### När ett dokument ändras

Får rapporten, eller ett svar som analysen citerar, en ny version märks analysen **Dokumentet har ändrats**. Den förblir publicerad. En redaktör läser den nya versionen. Står alla citat kvar trycker hen på *Håller fortfarande*, annars läses en ny analys in.
