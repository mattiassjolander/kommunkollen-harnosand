# Ett ärende identifieras inte av sitt diarienummer

I Härnösand har nämnderna egna diarieserier. När ett ärende går vidare till kommunstyrelsen får det ett nytt nummer, som kommunfullmäktige sedan återanvänder (Samhällsnämnden `SAM/2026-131` → KS och KF `KS/2026-386`). Nämndens nummer nämns inte i KS-paragrafen. Ett ärende är därför plattformens egen entitet, med ett eller flera diarienummer som egenskaper. Behandlingar kopplas samman via hänvisningarna i beslutsunderlaget ("Protokollsutdrag samhällsnämnden 20260521 §61"). Kopplingar som inte kan göras säkert läggs i en kö för manuell koppling av en redaktör.

## Considered Options

- Diarienummer som nyckel: enkelt, men delar varje nämnd→KS-kedja i två ärenden, och då fungerar inte ärendespårningen.

## Tillägg: kopplingar bygger på publicerade rättelser (#101)

Kopplingarna räknas på behandlingarna med publicerade rättelser (ADR-0002), inte på den råa tolkningen. En redaktör som rättar ett felläst diarienummer eller en rubrik ändrar därmed också vilka behandlingar som hör till samma ärende. Kopplingarna och ärendena räknas om när en sådan rättelse publiceras. Redaktörernas kopplingsbeslut står kvar, och ärendena behåller sina id. Alla listor läser behandlingarna genom samma modul (`behandlingar.py`), så att en publicerad rättelse gäller överallt.

## Tillägg: samma rubrik och koppling för hand (#347)

Diarienumren räcker allt sämre. Våren 2026 fick pågående ärenden nya nummer i ett nytt diariesystem, och sedan augusti 2026 saknar protokollen dem oftast. Två sätt att koppla har därför lagts till:

- **Samma rubrik ger ett kopplingsförslag**, aldrig en automatisk koppling. Samma rubrik kan vara två olika ärenden, så en redaktör avgör (ADR-0002). Regeln är snäv: exakt samma rubrik, högst 12 månader, samma organ eller uppåt, och inte rubriker som återkommer av sig själva.
- **En redaktör kan koppla två behandlingar för hand**, med en motivering. Det är den kö för manuell koppling som beslutet ovan förutsatte, men för par som ingen regel hittar. Kopplingen är bekräftad direkt, eftersom kopplingar beslutas av en redaktör ensam. Den ligger kvar när kopplingarna räknas om, och varje beslut sparas i historiken. Läsaren ser att kopplingen är gjord för hand men inte av vem.

Att koppla automatiskt på rubriken övervägdes och valdes bort: ett felaktigt ihopkopplat ärende är svårare att upptäcka än ett förslag som väntar.
