-- Investeringsbudget per nämnd i budgetförslagen (#266).
--
-- Ett förslag kan ha `investeringar` i uppgifterna: {namnder: [{organ, mnkr, sida, projekt}], totalt: {mnkr, sida}}.
-- Beloppen lagras i mnkr. En förändring mot planförutsättningens investeringsbudget räknas om vid inläsningen och
-- rättningen, som ramarna. `projekt` är förslagets investeringsprojekt för nämnden ({text, mnkr, sida}).
--
-- Att fältet finns betyder att redaktören har läst av investeringarna, och en tom lista att förslaget inte ändrar
-- dem. Saknas fältet är investeringarna inte avlästa, och inget antas. Befintliga förslag saknar fältet.
--
-- Uppgifterna valideras i applikationen. Spärren här hindrar att något annat än ett objekt lagras.

ALTER TABLE budgetforslag ADD CONSTRAINT budgetforslag_investeringar_objekt
    CHECK (NOT (uppgifter ? 'investeringar') OR jsonb_typeof(uppgifter -> 'investeringar') = 'object');

COMMENT ON COLUMN budgetforslag.uppgifter IS
    'Förslagets uppgifter för budgetåret: skattesats, resultat, ramar (med atgarder), behandling, summering och '
    'investeringar (#266, med projekt). Se docs/budgetforslag.md.';
