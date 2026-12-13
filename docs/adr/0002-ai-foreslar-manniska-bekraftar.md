# AI föreslår, människa bekräftar

AI-analys (sammanfattningar, klassificeringar, förslag på kostnadshändelser) lagras alltid som *förslag* med hänvisning till dokument, sida och textavsnitt. Ingenting som AI tagit fram publiceras som uppgift eller bedömning förrän en redaktör har bekräftat det och en utgivare har godkänt det. Plattformen ska kunna bli publik och vara partipolitiskt obunden. En felaktig AI-slutsats om en namngiven nämnd eller ett beslut skulle skada trovärdigheten och kan vara ärekränkande.

## Consequences

- Datamodellen måste skilja på uppgifter som hämtats ur källan, AI-förslag och redaktionellt bekräftade uppgifter.
- AI-sammanfattningar som visas utan bekräftelse markeras tydligt som analys.
- Ett godkännande gäller den version som utgivaren såg (#330). Granska, publicera, återkalla och kassera nekas om uppgiftens innehåll har ändrats sedan utgivaren öppnade den, oavsett om det var en redaktör eller en inläsning som ändrade den. Annars skulle något kunna publiceras som ingen har godkänt.
- Alla uppgifter med publiceringsflöde går genom samma modul, `backend/app/publicering.py`. En ny tabell med flödet ansluts där, och ett test faller om den saknas. Granskade protokoll (#176) har en egen regel och ingår inte.
