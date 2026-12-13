---
name: harnosandskollen-revision
description: Analyserar revisionens granskningar i Kommunkollen. Tar fram syftet, revisionens samlade bedömning, rekommendationerna per organ och organens svar och åtgärder, med ordagranna citat, och läser in dem som utkast, lokalt eller på servern. Använd när användaren vill analysera en revisionsrapport, följa upp revisionens rekommendationer eller lägga till vad en nämnd har svarat eller gjort.
---

# Revisionens bedömning, rekommendationer och uppföljning

Skillen läser en granskning från kommunens revisorer och organens svar på den (#337). Resultatet skrivs till en fil, kontrolleras och läses in som **utkast**. En utgivare som inte läst in det granskar och publicerar det (utkast → granskad → publicerad, ADR-0002). Claude läser in och lämnar granskningen till utgivaren.

Filformatet, källorna, kontrollerna och hur uppföljningsstatusen räknas ut står i `docs/revision.md`. Begreppen är de i `GLOSSARY.md`, avsnitt *Revision*. Läs båda innan du skriver något.

Gör en granskning i taget. Bara fördjupade och uppföljande granskningar analyseras.

## 1. Hämta underlaget

Allt läggs i `data/revision/` i huvudmappen för repot. Mappen versionshanteras inte och finns därför inte i en worktree, så använd sökvägen till huvudmappen. Underlaget är bara läsning:

```bash
ssh kommunkollen 'cd /opt/kommunkollen && docker compose exec -T backend /app/.venv/bin/python -m app.revisionsanalys --underlag' > data/revision/lista.json
ssh kommunkollen 'cd /opt/kommunkollen && docker compose exec -T backend /app/.venv/bin/python -m app.revisionsanalys --underlag 18.RAPPORTENS_ID' > data/revision/underlag.json
```

Listan har alla granskningar som kan analyseras, med:

- `rapport`: rapportens id, och `analys`: status för en analys som redan finns,
- `dokument_andrat`: den publicerade analysen citerar ett dokument som har ändrats,
- `svar_i_protokollen`: organets bekräftade behandlingar av granskningen, med adresserna till `handlingar`,
- `publicerade_svar`: svar som kommunen har lagt på sidan Revisionen,
- `obekraftade_forslag`: kopplingar som en redaktör inte har tagit ställning till.

Den andra filen har också sidornas text, i ordning (`sidor`), både för rapporten och de publicerade svaren. Första sidan i listan är sidan 1.

Har granskningen obekräftade förslag, be användaren bekräfta eller avvisa dem under Redaktion → Kopplingar först. Utan en bekräftad koppling godtas inte organets yttrande som källa.

Hämta handlingarna till varje sammanträde i `svar_i_protokollen`. De kan vara flera hundra MB, så hämta bara dem som behövs och ta bort dem efteråt.

Klart när du har rapportens sidor och varje bekräftat svar, eller kan säga vilket svar som saknas.

## 2. Läs rapporten

Läs hela rapporten. Syftet, bedömningen och rekommendationerna står ofta både i sammanfattningen och i slutet. Jämför ställena: skiljer sig texten eller organen åt, ta det ställe som är fullständigt och nämn skillnaden i rapporten till användaren.

- **Syftet:** meningen som säger vad granskningen skulle bedöma.
- **Bedömningen:** revisionens samlade svar på syftet, oftast "Vår samlade bedömning utifrån granskningens syfte är att …". Saknas den formuleringen, ta meningen där revisionen sammanfattar sin bedömning.
- **Rekommendationerna:** en per punkt, i rapportens ordning. Dela inte upp och slå inte ihop punkter.
- **Organen:** vem rapporten riktar rekommendationen till, inte vem du tycker borde åtgärda den. `riktad_till` är rapportens egna ord. "Samtliga nämnder" är de granskade nämnderna, som räknas upp i syftet eller följebrevet. Samma rekommendation till flera organ är **en** rekommendation med flera organ. Har rapporten en lucka där ett organ borde stå, ta bara med dem som nämns och säg det i rapporten.
- **Uppföljande granskning:** ange den tidigare granskningen i `tidigare` om den finns i listan. Vad revisionen säger om att de tidigare rekommendationerna har följts är en källa av typen `rapport` till åtgärderna i analysen av den tidigare granskningen. Föreslå för användaren att den också läses in på nytt.

Klart när varje rekommendation i rapporten finns med, med sida och organ.

## 3. Läs svaren

Leta upp yttrandet i handlingarna: sök på granskningens titel och "yttrande". Det ligger efter tjänsteskrivelsen och rapporten. Para ihop varje svar med rekommendationen.

- **Svar:** den mening som bäst återger organets svar på just den rekommendationen.
- **Åtgärd:** något som organet säger att det gör, har gjort eller inte har gjort. Ett yttrande som bara håller med har ingen åtgärd.

| Källan säger | Status |
|---|---|
| Organet ska, avser att eller planerar att göra något | `beslutad` |
| Arbetet pågår | `paborjad` |
| Det är gjort, infört eller antaget | `genomford` |
| Det blev inte av eller har avbrutits, enligt en senare källa | `ej_genomford` |

Gissa aldrig. Säger källan inget om en rekommendation lämnas listorna tomma, och plattformen visar *Ingen uppgift*. Har en åtgärd fått en ny status i en senare källa, lägg till en uppgift i samma åtgärd.

Tjänsteskrivelser och förslag är ingen källa. Bara ett yttrande som organet har antagit, ett protokoll eller en rapport från revisionen räknas.

Klart när varje organ i varje rekommendation har ett svar, en åtgärd eller ett medvetet tomt fält.

## 4. Skriv filen

Skriv `data/revision/NAMN.json` enligt `docs/revision.md`.

- Citaten är ordagranna, hela meningar och så korta som möjligt. Ett skrivfel i källan behålls.
- Sidan är sidan i PDF:en räknat från 1, inte det tryckta sidnumret.
- Sammanfattningen återger vad rapporten säger, i högst två meningar. Den värderar inte och använder inte ord som *fel*, *brist* eller *bra*, inte heller när rapporten gör det.
- Namnge inga revisorer, tjänstepersoner, konsulter eller politiker. Välj ett annat citat om namnet står i meningen. Plattformen behandlar alla partier lika.

## 5. Kontrollera

Prova filen mot servern utan att spara. Kommandot läser filen, gör alla kontroller och rullar tillbaka:

```bash
ssh kommunkollen 'cd /opt/kommunkollen && docker compose exec -T backend /app/.venv/bin/python -m app.revisionsanalys - --redaktor EPOST --prova' < data/revision/NAMN.json
```

Handlingarna hämtas från kommunen, så provet kan ta någon minut. Ett fel anger rekommendationens nummer. Rätta filen efter källan, aldrig tvärtom, och prova igen. Lokalt fungerar samma kommando med `uv run --directory backend python -m app.revisionsanalys`, om den lokala databasen har rapporterna.

Klart när provet går igenom och anger antalet nya utkast.

## 6. Läs in på servern

Gör det bara när användaren uttryckligen har sagt ja till just den här inläsningen. Fråga efter redaktörens e-post: den som läser in räknas som redaktör och kan inte själv granska eller publicera.

```bash
ssh kommunkollen 'cd /opt/kommunkollen && docker compose exec -T backend /app/.venv/bin/python -m app.revisionsanalys - --redaktor EPOST' < data/revision/NAMN.json
```

## Rapporten till användaren

Avsluta med:

- granskningen, antalet rekommendationer och hur de fördelar sig på organen,
- vilka svar och åtgärder som finns, och vilka organ som saknar uppgift,
- det du var osäker på, till exempel skillnader mellan ställen i rapporten eller en status som går att tolka på flera sätt,
- vad provet och inläsningen gav,
- att en utgivare som inte läst in analysen nu granskar och publicerar den under Redaktion → Revisionen.
